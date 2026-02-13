#!/usr/bin/env python3
"""
順序維持版：Whisperセグメント順序を維持しながら台本テキストを割り当て

アプローチ:
1. Whisperセグメントを順番に処理
2. 各セグメントのタイミングを使用
3. 台本行を順番に割り当て
4. 台本行数 > セグメント数の場合、セグメント内で分割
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


def load_whisper_segments():
    """Whisperセグメントを読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = []
    for seg in data.get('segments', []):
        text = seg.get('text', '').strip()
        if text:
            segments.append({
                'text': text,
                'start': seg.get('start', 0),
                'end': seg.get('end', 0)
            })
    return segments


def parse_script():
    """台本を行単位でパース"""
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    return [line.strip() for line in content.split('\n') if line.strip()]


def normalize(text):
    """比較用に正規化"""
    text = re.sub(r'[、。！？「」『』【】・\s\u3000\n]', '', text)
    return text.lower()


def calculate_lines_per_segment(script_lines, segments):
    """
    各Whisperセグメントに何行の台本を割り当てるか計算
    """
    total_lines = len(script_lines)
    total_segments = len(segments)

    # 基本的な割り当て
    base_lines = total_lines // total_segments
    extra_lines = total_lines % total_segments

    # 各セグメントの文字数に基づいて調整
    seg_char_counts = [len(normalize(seg['text'])) for seg in segments]
    total_seg_chars = sum(seg_char_counts) or 1

    allocations = []
    remaining_lines = total_lines

    for i, seg in enumerate(segments):
        if i == len(segments) - 1:
            # 最後のセグメントには残り全部
            allocations.append(remaining_lines)
        else:
            # 文字数比率で割り当て
            ratio = seg_char_counts[i] / total_seg_chars
            lines_for_seg = max(1, round(total_lines * ratio))
            lines_for_seg = min(lines_for_seg, remaining_lines - (len(segments) - i - 1))
            allocations.append(lines_for_seg)
            remaining_lines -= lines_for_seg

    return allocations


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
    print("順序維持版：Whisperタイミング + 台本テキスト")
    print("=" * 60)

    # データ読み込み
    print("\n[1/4] データ読み込み...")
    segments = load_whisper_segments()
    script_lines = parse_script()
    print(f"  - Whisperセグメント数: {len(segments)}")
    print(f"  - 台本行数: {len(script_lines)}")

    # 割り当て計算
    print("\n[2/4] 行割り当て計算...")
    allocations = calculate_lines_per_segment(script_lines, segments)
    print(f"  - 割り当て例（最初の5セグメント）: {allocations[:5]}")

    # 字幕生成
    print("\n[3/4] 字幕生成...")
    subtitles = []
    script_idx = 0

    for seg_i, seg in enumerate(segments):
        seg_start = seg['start']
        seg_end = seg['end']
        seg_duration = seg_end - seg_start

        # このセグメントに割り当てる台本行数
        num_lines = allocations[seg_i]

        if num_lines == 0:
            continue

        # 割り当てる台本行を取得
        lines_for_seg = script_lines[script_idx:script_idx + num_lines]
        script_idx += num_lines

        if not lines_for_seg:
            continue

        # 時間を行数で分割
        if len(lines_for_seg) == 1:
            subtitles.append({
                'text': lines_for_seg[0],
                'start': seg_start,
                'end': seg_end,
                'style': determine_style(lines_for_seg[0]),
                'highlight': extract_highlights(lines_for_seg[0]),
            })
        else:
            # 文字数に応じて時間を配分
            total_chars = sum(len(line) for line in lines_for_seg) or 1
            t = seg_start

            for line in lines_for_seg:
                char_ratio = len(line) / total_chars
                duration = seg_duration * char_ratio
                duration = max(duration, 0.2)  # 最低0.2秒

                end_t = min(t + duration, seg_end)

                subtitles.append({
                    'text': line,
                    'start': t,
                    'end': end_t,
                    'style': determine_style(line),
                    'highlight': extract_highlights(line),
                })
                t = end_t

        if (seg_i + 1) % 50 == 0:
            print(f"  - {seg_i + 1}/{len(segments)} セグメント処理")

    # 残りの台本行があれば追加
    if script_idx < len(script_lines):
        remaining = len(script_lines) - script_idx
        print(f"  - 残り台本行: {remaining}行を末尾に追加")

        last_end = subtitles[-1]['end'] if subtitles else 0
        for line in script_lines[script_idx:]:
            duration = max(len(line) * 0.06, 0.3)
            subtitles.append({
                'text': line,
                'start': last_end,
                'end': last_end + duration,
                'style': determine_style(line),
                'highlight': extract_highlights(line),
            })
            last_end += duration

    # ID付与とフレーム計算
    for i, sub in enumerate(subtitles):
        sub['id'] = f's{i + 1}'
        sub['startFrame'] = round(sub['start'] * FPS)
        sub['endFrame'] = round(sub['end'] * FPS)

    print(f"  - 生成字幕数: {len(subtitles)}")

    # タイミング調整
    for i in range(1, len(subtitles)):
        prev = subtitles[i - 1]
        curr = subtitles[i]

        if prev['endFrame'] > curr['startFrame']:
            prev['endFrame'] = curr['startFrame']
            prev['end'] = prev['endFrame'] / FPS

        if curr['endFrame'] - curr['startFrame'] < 6:
            curr['endFrame'] = curr['startFrame'] + 6
            curr['end'] = curr['endFrame'] / FPS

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
        "// 順序維持版：Whisperタイミング + 台本テキスト",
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

    # 最初の15セグメントを表示
    print("\n最初の15セグメント:")
    for sub in subtitles[:15]:
        text_preview = sub['text'][:25] + "..." if len(sub['text']) > 25 else sub['text']
        print(f"  {sub['id']}: {sub['start']:.2f}s-{sub['end']:.2f}s \"{text_preview}\"")


if __name__ == '__main__':
    generate_subtitles()
