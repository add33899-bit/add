#!/usr/bin/env python3
"""
セグメントマッチング版

Whisperの各セグメントに対応する台本行を見つけ、
セグメント内で台本行を時間配分する。

アプローチ:
1. Whisperセグメントを順番に処理
2. 各セグメントの正規化テキストと台本行を照合
3. マッチした台本行をセグメント時間内で配分
"""

import json
import re
from pathlib import Path
from difflib import SequenceMatcher

FPS = 30
BASE_DIR = Path('/Applications/project-C')
SCRIPT_PATH = BASE_DIR / 'public' / 'script.txt'
WHISPER_PATH = BASE_DIR / 'src' / 'transcripts' / 'whisper.json'
OUTPUT_TS_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitleData.ts'
OUTPUT_JSON_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitles.json'


def load_whisper_segments():
    """Whisperセグメントを読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = []
    for seg in data.get('segments', []):
        text = seg.get('text', '').strip()
        if text:
            words = seg.get('words', [])
            segments.append({
                'text': text,
                'start': seg.get('start', 0),
                'end': seg.get('end', 0),
                'words': words
            })
    return segments


def parse_script():
    """台本を行単位でパース"""
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    return [line.strip() for line in content.split('\n') if line.strip()]


def normalize(text):
    """比較用に正規化"""
    # Whisperの誤認識を補正
    corrections = {
        '服業': '副業',
        'オススメ': 'おすすめ',
        '集入': '収入',
        '工座': '口座',
        '総': 'そう',
        '戦': '選',
    }
    for wrong, correct in corrections.items():
        text = text.replace(wrong, correct)

    # 記号・空白を除去
    text = re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', text)
    return text.lower()


def find_matching_lines(seg_text, script_lines, start_idx):
    """
    セグメントテキストにマッチする台本行を見つける

    Returns: (マッチした行インデックスのリスト, 次の開始インデックス)
    """
    seg_norm = normalize(seg_text)
    if not seg_norm:
        return [], start_idx

    matched_indices = []
    accumulated = ""
    search_end = min(start_idx + 20, len(script_lines))  # 最大20行先まで探索

    for i in range(start_idx, search_end):
        line = script_lines[i]
        line_norm = normalize(line)

        if not line_norm:
            continue

        # この行がセグメントに含まれるかチェック
        test_accumulated = accumulated + line_norm

        # セグメントテキストに含まれているか
        if line_norm in seg_norm or seg_norm in test_accumulated:
            matched_indices.append(i)
            accumulated = test_accumulated

            # 蓄積がセグメントの長さを超えたら終了
            if len(accumulated) >= len(seg_norm):
                break
        elif accumulated:
            # すでにマッチが始まっていて、この行がマッチしなければ終了
            break

    if matched_indices:
        return matched_indices, matched_indices[-1] + 1
    else:
        # マッチしない場合、1行だけ進める（フォールバック）
        return [start_idx], start_idx + 1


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
    print("セグメントマッチング版")
    print("=" * 60)

    # データ読み込み
    print("\n[1/4] データ読み込み...")
    segments = load_whisper_segments()
    script_lines = parse_script()
    print(f"  - Whisperセグメント数: {len(segments)}")
    print(f"  - 台本行数: {len(script_lines)}")

    # セグメントごとにマッチング
    print("\n[2/4] セグメント-台本マッチング...")
    subtitles = []
    script_idx = 0
    total_matched = 0

    for seg_i, seg in enumerate(segments):
        if script_idx >= len(script_lines):
            break

        seg_text = seg['text']
        seg_start = seg['start']
        seg_end = seg['end']
        seg_duration = seg_end - seg_start

        # マッチする台本行を見つける
        matched_indices, new_script_idx = find_matching_lines(
            seg_text, script_lines, script_idx
        )

        if not matched_indices:
            continue

        matched_lines = [script_lines[i] for i in matched_indices]
        total_matched += len(matched_lines)

        # ワードタイムスタンプがあれば使用
        words = seg.get('words', [])

        if len(matched_lines) == 1:
            # 1行のみ：セグメント全体を使用
            subtitles.append({
                'text': matched_lines[0],
                'start': seg_start,
                'end': seg_end,
                'style': determine_style(matched_lines[0]),
                'highlight': extract_highlights(matched_lines[0]),
            })
        else:
            # 複数行：ワードタイムスタンプまたは文字数で配分
            if words:
                # ワードタイムスタンプを使用した精密配分
                total_chars = sum(len(normalize(line)) for line in matched_lines)
                char_positions = []
                cumulative = 0
                for line in matched_lines:
                    char_positions.append(cumulative)
                    cumulative += len(normalize(line))

                # 台本行ごとに対応するワード範囲を計算
                word_texts = ''.join(normalize(w.get('word', '')) for w in words)
                total_word_chars = len(word_texts)

                for j, line in enumerate(matched_lines):
                    line_start_ratio = char_positions[j] / total_chars if total_chars > 0 else 0
                    line_end_ratio = (char_positions[j] + len(normalize(line))) / total_chars if total_chars > 0 else 1

                    # 時間を計算
                    t_start = seg_start + seg_duration * line_start_ratio
                    t_end = seg_start + seg_duration * line_end_ratio

                    # 最小表示時間確保
                    if t_end - t_start < 0.2:
                        t_end = t_start + 0.2

                    subtitles.append({
                        'text': line,
                        'start': t_start,
                        'end': t_end,
                        'style': determine_style(line),
                        'highlight': extract_highlights(line),
                    })
            else:
                # 文字数比率で配分
                total_chars = sum(len(line) for line in matched_lines) or 1
                t = seg_start
                for line in matched_lines:
                    ratio = len(line) / total_chars
                    duration = seg_duration * ratio
                    duration = max(duration, 0.2)
                    t_end = min(t + duration, seg_end)

                    subtitles.append({
                        'text': line,
                        'start': t,
                        'end': t_end,
                        'style': determine_style(line),
                        'highlight': extract_highlights(line),
                    })
                    t = t_end

        script_idx = new_script_idx

        if (seg_i + 1) % 50 == 0:
            print(f"  - {seg_i + 1}/{len(segments)} セグメント処理 (台本: {script_idx}/{len(script_lines)})")

    # 残りの台本行を追加
    if script_idx < len(script_lines):
        remaining = len(script_lines) - script_idx
        print(f"  - 残り台本行: {remaining}行を末尾に追加")

        last_end = subtitles[-1]['end'] if subtitles else 0
        for line in script_lines[script_idx:]:
            duration = max(len(line) * 0.08, 0.5)
            subtitles.append({
                'text': line,
                'start': last_end,
                'end': last_end + duration,
                'style': determine_style(line),
                'highlight': extract_highlights(line),
            })
            last_end += duration
            total_matched += 1

    print(f"  - マッチ済み台本行: {total_matched}/{len(script_lines)}")

    # ID付与とフレーム計算
    print("\n[3/4] タイミング調整...")
    for i, sub in enumerate(subtitles):
        sub['id'] = f's{i + 1}'
        sub['startFrame'] = round(sub['start'] * FPS)
        sub['endFrame'] = round(sub['end'] * FPS)

    # 重複解消
    adjusted = 0
    for i in range(1, len(subtitles)):
        prev = subtitles[i - 1]
        curr = subtitles[i]

        if prev['endFrame'] > curr['startFrame']:
            prev['endFrame'] = curr['startFrame']
            prev['end'] = prev['endFrame'] / FPS
            adjusted += 1

        if curr['endFrame'] - curr['startFrame'] < 9:
            curr['endFrame'] = curr['startFrame'] + 9
            curr['end'] = curr['endFrame'] / FPS

    print(f"  - 重複調整: {adjusted}件")
    print(f"  - 生成字幕数: {len(subtitles)}")

    # 統計
    style_counts = {}
    for sub in subtitles:
        style_counts[sub['style']] = style_counts.get(sub['style'], 0) + 1
    print("  スタイル分布:")
    for style, count in sorted(style_counts.items()):
        print(f"    - {style}: {count} ({count/len(subtitles)*100:.1f}%)")

    # 出力
    print("\n[4/4] ファイル出力...")

    # TypeScript
    ts_lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// セグメントマッチング版",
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

    # 最初の20セグメントを表示
    print("\n最初の20セグメント:")
    for sub in subtitles[:20]:
        text_preview = sub['text'][:30] + "..." if len(sub['text']) > 30 else sub['text']
        print(f"  {sub['id']}: {sub['start']:.2f}s-{sub['end']:.2f}s \"{text_preview}\"")


if __name__ == '__main__':
    generate_subtitles()
