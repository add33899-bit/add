#!/usr/bin/env python3
"""
字幕生成スクリプト（出力タイムライン対応 v2）

アプローチ:
1. main-video.json の Whisper ワードを取得
2. cut_segments.json を使って出力タイムラインのワードストリーム構築
3. SequenceMatcherで台本とWhisperテキストをマッチング（アンカー生成）
4. アンカー間を線形補間して全台本テキストに時間を割り当て
5. 字幕エントリを生成
"""

import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

FPS = 30
BASE = Path('/Applications/project-C')


def load_whisper_words():
    """main-video.json からワードレベルタイムスタンプを取得"""
    with open(BASE / 'temp_whisper/main-video.json', 'r') as f:
        data = json.load(f)

    words = []
    for seg in data['segments']:
        for w in seg.get('words', []):
            words.append({
                'word': w['word'].strip(),
                'start': w['start'],
                'end': w['end'],
            })
    return words


def load_cut_segments():
    """cut_segments.json を読み込み"""
    with open(BASE / 'src/cuts/cut_segments.json', 'r') as f:
        data = json.load(f)
    return data['segments']


def source_to_output_time(source_time, segments):
    """ソース時間を出力時間に変換"""
    for seg in segments:
        if seg['start'] <= source_time < seg['end']:
            offset = source_time - seg['start']
            return seg['outputStart'] + offset
    return None


def build_output_word_stream(whisper_words, cut_segments):
    """
    Whisperワードを出力タイムラインにマッピング
    """
    output_words = []

    for word in whisper_words:
        if not word['word']:
            continue

        word_center = (word['start'] + word['end']) / 2
        output_time = source_to_output_time(word_center, cut_segments)

        if output_time is not None:
            out_start = source_to_output_time(word['start'], cut_segments)
            out_end = source_to_output_time(word['end'], cut_segments)

            if out_start is None:
                out_start = output_time
            if out_end is None:
                out_end = output_time + (word['end'] - word['start'])

            output_words.append({
                'word': word['word'],
                'output_start': out_start,
                'output_end': out_end,
            })

    output_words.sort(key=lambda w: w['output_start'])
    return output_words


def build_char_time_array(output_words):
    """
    出力ワードから文字ごとの時間配列を構築
    returns: [(char, time), ...]
    """
    char_times = []
    for word in output_words:
        word_text = word['word']
        if not word_text:
            continue
        duration = word['output_end'] - word['output_start']
        char_dur = duration / len(word_text) if len(word_text) > 0 else 0

        for i, ch in enumerate(word_text):
            t = word['output_start'] + i * char_dur
            char_times.append((ch, t))

    return char_times


def load_script():
    """台本を読み込み"""
    with open(BASE / 'public/script.txt', 'r') as f:
        lines = f.readlines()

    script_lines = []
    for line in lines:
        text = line.strip()
        if text:
            script_lines.append(text)

    return script_lines


def find_anchors_with_sequencematcher(script_text, whisper_text, char_times):
    """
    SequenceMatcherでマッチングブロックを見つけ、アンカーポイントを生成
    """
    # SequenceMatcherでマッチング
    matcher = SequenceMatcher(None, script_text, whisper_text, autojunk=False)
    matching_blocks = matcher.get_matching_blocks()

    anchors = []  # (script_pos, output_time)

    for block in matching_blocks:
        if block.size < 3:  # 短すぎるマッチは無視
            continue

        script_pos = block.a
        whisper_pos = block.b
        size = block.size

        # マッチの中心位置を使用
        script_center = script_pos + size // 2
        whisper_center = whisper_pos + size // 2

        if whisper_center < len(char_times):
            output_time = char_times[whisper_center][1]
            anchors.append((script_center, output_time))

    # 単調増加でフィルタ
    filtered = []
    last_time = -1
    for pos, time in sorted(anchors, key=lambda x: x[0]):
        if time > last_time:
            filtered.append((pos, time))
            last_time = time

    return filtered


def interpolate_time(script_pos, anchors, script_total, max_output_time):
    """
    アンカー間を線形補間して台本位置の出力時間を計算
    """
    if not anchors:
        # フォールバック: 比率マッピング
        return script_pos / script_total * max_output_time

    # 最初のアンカーより前
    if script_pos <= anchors[0][0]:
        if anchors[0][0] == 0:
            return anchors[0][1]
        ratio = script_pos / anchors[0][0]
        return ratio * anchors[0][1]

    # 最後のアンカーより後
    if script_pos >= anchors[-1][0]:
        remaining_ratio = (script_pos - anchors[-1][0]) / max(1, script_total - anchors[-1][0])
        remaining_time = max_output_time - anchors[-1][1]
        return anchors[-1][1] + remaining_ratio * remaining_time

    # アンカー間を補間
    for i in range(len(anchors) - 1):
        pos_a, time_a = anchors[i]
        pos_b, time_b = anchors[i + 1]

        if pos_a <= script_pos <= pos_b:
            if pos_b == pos_a:
                return time_a
            ratio = (script_pos - pos_a) / (pos_b - pos_a)
            return time_a + ratio * (time_b - time_a)

    return script_pos / script_total * max_output_time


def generate_subtitles(script_lines, anchors, script_total, max_output_time):
    """
    台本行ごとに字幕エントリを生成
    raw_duration を保持してカット判定に使用
    """
    subtitles = []
    pos = 0

    for line in script_lines:
        start_pos = pos
        end_pos = pos + len(line)

        start_time = interpolate_time(start_pos, anchors, script_total, max_output_time)
        end_time = interpolate_time(end_pos, anchors, script_total, max_output_time)

        raw_duration = end_time - start_time  # カット判定用に保持

        # 最低表示時間（カットされていない場合のみ適用）
        if raw_duration < 0.4:
            end_time = start_time + max(0.4, len(line) * 0.06)

        start_frame = int(start_time * FPS)
        end_frame = int(end_time * FPS)

        if start_frame < 0:
            start_frame = 0

        subtitles.append({
            'text': line,
            'startFrame': start_frame,
            'endFrame': end_frame,
            'raw_duration': raw_duration,  # カット判定用
            'style': 'gold' if line.startswith('【') and line.endswith('】') else 'normal',
            'highlight': [],
            'animation': 'fadeOnly',
        })

        pos = end_pos

    return subtitles


def remove_cut_content(subtitles):
    """
    ジェットカットで削除されたコンテンツを検出・除去

    判定基準: raw_duration（補間で計算された本来の時間幅）が
    テキスト長に対して極端に短い場合、カットされたと判断
    """
    MIN_SEC_PER_CHAR = 0.04  # 1文字あたり最低0.04秒

    kept = []
    removed = []

    for sub in subtitles:
        raw_dur = sub.get('raw_duration', (sub['endFrame'] - sub['startFrame']) / FPS)
        chars = len(sub['text'])
        sec_per_char = raw_dur / chars if chars > 0 else 0

        if sec_per_char < MIN_SEC_PER_CHAR and raw_dur < 0.5:
            # カットされたコンテンツと判断
            removed.append(sub['text'])
            continue

        # raw_durationフィールドを削除
        sub.pop('raw_duration', None)
        kept.append(sub)

    if removed:
        print(f"   カット除去: {len(removed)}字幕を除去")
        for t in removed[:5]:
            print(f"     - \"{t}\"")
        if len(removed) > 5:
            print(f"     ... 他{len(removed)-5}件")
    else:
        print(f"   カット除去: 0字幕")

    return kept


def fix_overlaps(subtitles):
    """重複修正（endFrameが次のstartFrameを超えないよう）"""
    for i in range(len(subtitles) - 1):
        if subtitles[i]['endFrame'] > subtitles[i + 1]['startFrame']:
            subtitles[i]['endFrame'] = subtitles[i + 1]['startFrame']

        # 小さなギャップ（1秒以内）は埋める
        gap = subtitles[i + 1]['startFrame'] - subtitles[i]['endFrame']
        if 0 < gap <= 30:
            subtitles[i]['endFrame'] = subtitles[i + 1]['startFrame']

    # endFrame <= startFrame を修正
    for sub in subtitles:
        if sub['endFrame'] <= sub['startFrame']:
            sub['endFrame'] = sub['startFrame'] + max(12, len(sub['text']) * 2)

    return subtitles


def assign_ids(subtitles):
    """IDを振り直す"""
    for i, sub in enumerate(subtitles):
        sub['id'] = f's{i + 1}'
    return subtitles


def main():
    print("=== 出力タイムライン対応字幕生成 v2 (SequenceMatcher + 補間) ===\n")

    # 1. Whisperワードを読み込み
    print("1. Whisperワード読み込み...")
    whisper_words = load_whisper_words()
    print(f"   ワード数: {len(whisper_words)}")

    # 2. カットセグメント読み込み
    print("2. カットセグメント読み込み...")
    cut_segments = load_cut_segments()
    max_output_time = cut_segments[-1]['outputEnd']
    print(f"   セグメント数: {len(cut_segments)}, 出力時間: {max_output_time:.1f}s")

    # 3. 出力ワードストリーム構築
    print("3. 出力ワードストリーム構築...")
    output_words = build_output_word_stream(whisper_words, cut_segments)
    print(f"   出力ワード数: {len(output_words)}")

    # 4. 文字時間配列構築
    print("4. 文字時間マップ構築...")
    char_times = build_char_time_array(output_words)
    whisper_text = ''.join(ch for ch, _ in char_times)
    print(f"   Whisper文字数: {len(whisper_text)}")

    # 5. 台本読み込み
    print("5. 台本読み込み...")
    script_lines = load_script()
    script_text = ''.join(script_lines)
    print(f"   台本文字数: {len(script_text)}, 行数: {len(script_lines)}")

    # 6. SequenceMatcherでアンカー生成
    print("6. SequenceMatcherでアンカー生成...")
    anchors = find_anchors_with_sequencematcher(script_text, whisper_text, char_times)
    print(f"   アンカー数: {len(anchors)}")

    if anchors:
        print(f"   最初: 台本pos={anchors[0][0]}, time={anchors[0][1]:.1f}s")
        print(f"   最後: 台本pos={anchors[-1][0]}, time={anchors[-1][1]:.1f}s")

        # アンカー密度を確認
        gaps = []
        for i in range(len(anchors) - 1):
            gap_chars = anchors[i + 1][0] - anchors[i][0]
            gap_time = anchors[i + 1][1] - anchors[i][1]
            gaps.append((gap_chars, gap_time))

        if gaps:
            max_gap = max(gaps, key=lambda x: x[1])
            print(f"   最大時間ギャップ: {max_gap[1]:.1f}s ({max_gap[0]}文字)")

    # 7. 字幕生成
    print("7. 字幕生成...")
    subtitles = generate_subtitles(script_lines, anchors, len(script_text), max_output_time)
    print(f"   生成数: {len(subtitles)}")

    # 8. カットされたコンテンツを除去
    print("8. カットコンテンツ除去...")
    subtitles = remove_cut_content(subtitles)
    print(f"   残り: {len(subtitles)}")

    # 9. 重複修正
    print("9. 重複修正...")
    subtitles = fix_overlaps(subtitles)
    subtitles = assign_ids(subtitles)

    # 9. 出力
    output_path = BASE / 'src/Subtitles/subtitles_shifted.json'
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(subtitles, f, ensure_ascii=False, indent=2)

    # 10. 長い字幕を分割 + 検証
    print("10. 長い字幕を分割...")
    from split_long_subtitles import process_subtitles as split_subtitles, MAX_CHARS
    split_stats = split_subtitles(output_path, output_path)
    print(f"   分割: {split_stats['split_count']}件 → 最終: {split_stats['final_count']}件")

    if split_stats['long_remaining'] > 0:
        with open(output_path, 'r', encoding='utf-8') as f:
            final_data = json.load(f)
        print(f"\n❌ エラー: {MAX_CHARS}文字超の字幕が{split_stats['long_remaining']}件残っています:")
        for s in final_data:
            if len(s['text']) > MAX_CHARS:
                print(f"  {s['id']}: [{len(s['text'])}文字] {s['text']}")
        sys.exit(1)

    print(f"   ✅ 全字幕{MAX_CHARS}文字以下")

    # 最終データ読み込み
    with open(output_path, 'r', encoding='utf-8') as f:
        subtitles = json.load(f)

    print(f"\n=== 完了 ===")
    print(f"字幕数: {len(subtitles)}")
    print(f"時間範囲: {subtitles[0]['startFrame']/FPS:.1f}s - {subtitles[-1]['endFrame']/FPS:.1f}s")

    # サンプル表示
    print("\n--- 最初の15個 ---")
    for sub in subtitles[:15]:
        print(f"  [{sub['startFrame']:5d}-{sub['endFrame']:5d}] ({sub['startFrame']/FPS:6.1f}s-{sub['endFrame']/FPS:6.1f}s) {sub['text']}")

    # チェックポイント
    print("\n--- チェックポイント ---")
    check_times = [1, 3, 5, 10, 15, 20, 30, 50, 80, 100, 150, 200, 300, 400, 500, 600, 700, 800, 900, 950, 980]
    for t in check_times:
        frame = t * FPS
        found = None
        for sub in subtitles:
            if sub['startFrame'] <= frame < sub['endFrame']:
                found = sub
                break
        if found:
            print(f"  {t:4d}s: \"{found['text']}\"")
        else:
            print(f"  {t:4d}s: (字幕なし)")


if __name__ == '__main__':
    main()
