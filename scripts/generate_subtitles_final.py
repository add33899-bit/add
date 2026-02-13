#!/usr/bin/env python3
"""
最終版: ワード直接マッピング + セグメント境界認識

特徴:
1. Whisperワードの開始/終了時間を直接使用
2. セグメント境界（ギャップ）を認識して視覚専用行を配置
3. テキスト照合ではなく順序ベースでマッピング
"""

import json
import re
from pathlib import Path

FPS = 30
BASE_DIR = Path('/Applications/project-C')
SCRIPT_PATH = BASE_DIR / 'public' / 'script.txt'
WHISPER_PATH = BASE_DIR / 'src' / 'transcripts' / 'whisper.json'
OUTPUT_TS_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitleData.ts'
OUTPUT_JSON_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitles.json'

# 視覚専用行のパターン（発話されない）
VISUAL_ONLY_PATTERNS = [
    '【完全保存版】',
    '【Sティア】',
    '【Aティア】',
    '【Bティア】',
    '【Cティア】',
    '【Dティア】',
]


def load_whisper_data():
    """Whisperデータを読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = []
    all_words = []

    for seg in data.get('segments', []):
        words = seg.get('words', [])
        valid_words = []
        for w in words:
            if 'start' in w and 'end' in w:
                word_data = {
                    'word': w.get('word', '').strip(),
                    'start': w['start'],
                    'end': w['end']
                }
                valid_words.append(word_data)
                all_words.append(word_data)

        if valid_words:
            segments.append({
                'text': seg.get('text', '').strip(),
                'start': seg.get('start', 0),
                'end': seg.get('end', 0),
                'words': valid_words
            })

    return segments, all_words


def parse_script():
    """台本を行単位でパース"""
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    return [line.strip() for line in content.split('\n') if line.strip()]


def clean_for_count(text):
    """文字数カウント用に正規化"""
    return re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', text)


def is_visual_only(line):
    """視覚専用行（発話されない）かどうか判定"""
    return line in VISUAL_ONLY_PATTERNS


def determine_style(text):
    """スタイル判定"""
    if text.startswith('【') and '】' in text:
        return 'gold'

    warning = ['損', '怖い', '難しい', '厳しい', '削られ', '折れ', '失敗',
               '消耗', '地獄', '詰み', '埋もれ', '切られ', '重い', '弱']
    for w in warning:
        if w in text:
            return 'blue'

    positive = ['強い', '稼げる', 'おすすめ', '最強', '伸び', '早い',
                '簡単', '青天井', '再現性', '資産', 'メリット']
    for w in positive:
        if w in text:
            return 'gold'

    return 'normal'


def extract_highlights(text):
    """ハイライト抽出"""
    hl = []
    nums = re.findall(r'\d+[万円個本件日秒分%]?', text)
    hl.extend(nums)
    for kw in ['副業', 'AI', 'おすすめ']:
        if kw in text and kw not in hl:
            hl.append(kw)
    return hl[:3]


def generate_subtitles():
    """メイン処理"""
    print("=" * 60)
    print("最終版: ワード直接マッピング + セグメント境界認識")
    print("=" * 60)

    # データ読み込み
    print("\n[1/5] データ読み込み...")
    segments, all_words = load_whisper_data()
    script_lines = parse_script()
    print(f"  - Whisperセグメント数: {len(segments)}")
    print(f"  - Whisperワード数: {len(all_words)}")
    print(f"  - 台本行数: {len(script_lines)}")

    # ギャップ（セグメント間の無音区間）を特定
    print("\n[2/5] ギャップ分析...")
    gaps = []
    for i in range(len(segments) - 1):
        gap_start = segments[i]['end']
        gap_end = segments[i + 1]['start']
        gap_duration = gap_end - gap_start
        if gap_duration > 0.5:  # 0.5秒以上のギャップ
            gaps.append({
                'start': gap_start,
                'end': gap_end,
                'duration': gap_duration,
                'after_segment': i
            })
    print(f"  - 0.5秒以上のギャップ: {len(gaps)}件")

    # 視覚専用行を特定
    visual_only_indices = [i for i, line in enumerate(script_lines) if is_visual_only(line)]
    print(f"  - 視覚専用行: {len(visual_only_indices)}件")

    # 発話行のみを抽出
    spoken_lines = [(i, script_lines[i]) for i in range(len(script_lines)) if i not in visual_only_indices]
    print(f"  - 発話行: {len(spoken_lines)}件")

    # ワードの文字数累積を計算
    print("\n[3/5] ワードタイムライン構築...")
    word_char_positions = []
    total_word_chars = 0
    for w in all_words:
        char_count = len(clean_for_count(w['word']))
        word_char_positions.append({
            'start_char': total_word_chars,
            'end_char': total_word_chars + char_count,
            'start': w['start'],
            'end': w['end']
        })
        total_word_chars += char_count

    print(f"  - Whisper総文字数: {total_word_chars}")

    # 発話行の文字数累積を計算
    spoken_char_positions = []
    total_spoken_chars = 0
    for i, line in spoken_lines:
        char_count = len(clean_for_count(line))
        spoken_char_positions.append({
            'line_idx': i,
            'start_char': total_spoken_chars,
            'end_char': total_spoken_chars + char_count,
            'char_count': char_count
        })
        total_spoken_chars += char_count

    print(f"  - 台本発話文字数: {total_spoken_chars}")

    char_ratio = total_word_chars / total_spoken_chars if total_spoken_chars > 0 else 1
    print(f"  - 文字数比率: {char_ratio:.4f}")

    # 発話行をワードタイムスタンプにマッピング
    print("\n[4/5] 発話行マッピング...")

    def find_time_at_char_position(target_char):
        """文字位置に対応するタイムスタンプを二分探索で見つける"""
        if target_char <= 0:
            return all_words[0]['start'] if all_words else 0

        if target_char >= total_word_chars:
            return all_words[-1]['end'] if all_words else 0

        left, right = 0, len(word_char_positions) - 1
        while left < right:
            mid = (left + right) // 2
            if word_char_positions[mid]['end_char'] <= target_char:
                left = mid + 1
            else:
                right = mid

        pos = word_char_positions[left]
        # 単語内での位置を線形補間
        if pos['end_char'] > pos['start_char']:
            ratio = (target_char - pos['start_char']) / (pos['end_char'] - pos['start_char'])
        else:
            ratio = 0
        return pos['start'] + (pos['end'] - pos['start']) * ratio

    subtitles = []

    for scp in spoken_char_positions:
        line_idx = scp['line_idx']
        line = script_lines[line_idx]

        # 台本文字位置をWhisper文字位置に変換
        whisper_start_char = scp['start_char'] * char_ratio
        whisper_end_char = scp['end_char'] * char_ratio

        # タイムスタンプを取得
        start_time = find_time_at_char_position(whisper_start_char)
        end_time = find_time_at_char_position(whisper_end_char)

        # 最小表示時間確保
        if end_time - start_time < 0.3:
            end_time = start_time + 0.3

        subtitles.append({
            'line_idx': line_idx,
            'text': line,
            'start': start_time,
            'end': end_time,
            'style': determine_style(line),
            'highlight': extract_highlights(line),
            'type': 'spoken'
        })

    # 視覚専用行をギャップに配置
    print("  - 視覚専用行を配置中...")
    for line_idx in visual_only_indices:
        line = script_lines[line_idx]

        # この行の直前の発話行を探す
        prev_spoken = [s for s in subtitles if s['line_idx'] < line_idx]
        if prev_spoken:
            prev_sub = max(prev_spoken, key=lambda x: x['line_idx'])
            base_time = prev_sub['end']
        else:
            base_time = all_words[0]['start'] if all_words else 0

        # この行の直後の発話行を探す
        next_spoken = [s for s in subtitles if s['line_idx'] > line_idx]
        if next_spoken:
            next_sub = min(next_spoken, key=lambda x: x['line_idx'])
            available_time = next_sub['start'] - base_time
        else:
            available_time = 3.0

        # ギャップ内で適切な表示時間を設定
        duration = min(2.5, max(1.0, available_time * 0.6))

        subtitles.append({
            'line_idx': line_idx,
            'text': line,
            'start': base_time,
            'end': base_time + duration,
            'style': determine_style(line),
            'highlight': extract_highlights(line),
            'type': 'visual'
        })

    print(f"  - 生成字幕数: {len(subtitles)}")

    # line_idx順にソート
    subtitles.sort(key=lambda x: x['line_idx'])

    # ID付与とフレーム計算
    for i, sub in enumerate(subtitles):
        sub['id'] = f's{i + 1}'
        sub['startFrame'] = round(sub['start'] * FPS)
        sub['endFrame'] = round(sub['end'] * FPS)

    # タイミング調整
    print("\n[5/5] タイミング調整...")

    # 重複解消
    adjusted = 0
    for i in range(1, len(subtitles)):
        prev = subtitles[i - 1]
        curr = subtitles[i]

        if prev['endFrame'] >= curr['startFrame']:
            # 重複：前の字幕を短くする
            prev['endFrame'] = max(prev['startFrame'] + 9, curr['startFrame'] - 1)
            prev['end'] = prev['endFrame'] / FPS
            adjusted += 1

        # 最小表示時間確保
        if curr['endFrame'] - curr['startFrame'] < 9:
            curr['endFrame'] = curr['startFrame'] + 9
            curr['end'] = curr['endFrame'] / FPS

    print(f"  - 重複調整: {adjusted}件")

    # 統計
    style_counts = {}
    type_counts = {}
    durations = []
    for sub in subtitles:
        style_counts[sub['style']] = style_counts.get(sub['style'], 0) + 1
        type_counts[sub.get('type', 'unknown')] = type_counts.get(sub.get('type', 'unknown'), 0) + 1
        durations.append(sub['end'] - sub['start'])

    print("  タイプ分布:")
    for t, count in sorted(type_counts.items()):
        print(f"    - {t}: {count}")
    print("  スタイル分布:")
    for style, count in sorted(style_counts.items()):
        print(f"    - {style}: {count} ({count/len(subtitles)*100:.1f}%)")
    print(f"  表示時間: 平均{sum(durations)/len(durations):.2f}秒, 最短{min(durations):.2f}秒, 最長{max(durations):.2f}秒")

    # 出力
    print("\n[6/6] ファイル出力...")

    # TypeScript
    ts_lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// 最終版: ワード直接マッピング",
        f"// 自動生成: {len(subtitles)}セグメント",
        "",
        "export const subtitleData: SubtitleSegment[] = [",
    ]

    for sub in subtitles:
        hl = json.dumps(sub['highlight'], ensure_ascii=False)
        text_esc = sub['text'].replace('"', '\\"')
        ts_lines.append(f"  {{")
        ts_lines.append(f'    id: \'{sub["id"]}\',')
        ts_lines.append(f'    text: "{text_esc}",')
        ts_lines.append(f'    startFrame: {sub["startFrame"]},')
        ts_lines.append(f'    endFrame: {sub["endFrame"]},')
        ts_lines.append(f'    style: "{sub["style"]}",')
        ts_lines.append(f'    highlight: {hl},')
        ts_lines.append(f"  }},")

    ts_lines.append("];")
    ts_lines.append("")

    with open(OUTPUT_TS_PATH, 'w', encoding='utf-8') as f:
        f.write("\n".join(ts_lines))
    print(f"  - {OUTPUT_TS_PATH}")

    # JSON
    json_data = [{
        'id': sub['id'],
        'text': sub['text'],
        'startFrame': sub['startFrame'],
        'endFrame': sub['endFrame'],
        'style': sub['style'],
        'highlight': sub['highlight'],
        'animation': 'fadeOnly'
    } for sub in subtitles]

    with open(OUTPUT_JSON_PATH, 'w', encoding='utf-8') as f:
        json.dump(json_data, f, ensure_ascii=False, indent=2)
    print(f"  - {OUTPUT_JSON_PATH}")

    # 完了
    final_time = subtitles[-1]['end'] if subtitles else 0
    print("\n" + "=" * 60)
    print("完了!")
    print("=" * 60)
    print(f"  - 生成セグメント数: {len(subtitles)}")
    print(f"  - 最終フレーム: {subtitles[-1]['endFrame']}")
    print(f"  - 総時間: {final_time:.1f}秒 ({final_time/60:.1f}分)")

    # 最初の40セグメントを表示
    print("\n最初の40セグメント:")
    for sub in subtitles[:40]:
        text_preview = sub['text'][:25] + "..." if len(sub['text']) > 25 else sub['text']
        t = sub.get('type', '?')[0]
        duration = sub['end'] - sub['start']
        print(f"  {sub['id']}: {sub['start']:.2f}s-{sub['end']:.2f}s ({duration:.2f}s) [{t}] \"{text_preview}\"")


if __name__ == '__main__':
    generate_subtitles()
