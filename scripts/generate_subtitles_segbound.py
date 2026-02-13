#!/usr/bin/env python3
"""
セグメント境界尊重版

アプローチ:
1. Whisperセグメントの実発話区間のみを使用
2. 台本を文字数比率でセグメントに分配
3. セグメント境界でのタイムスタンプ飛びを回避
4. ギャップには視覚専用行を配置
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

VISUAL_ONLY = ['【完全保存版】']


def load_whisper_segments():
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = []
    for seg in data.get('segments', []):
        text = seg.get('text', '').strip()
        if text:
            segments.append({
                'text': text,
                'start': seg.get('start', 0),
                'end': seg.get('end', 0),
                'chars': len(re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', text))
            })
    return segments


def parse_script():
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    return [line.strip() for line in content.split('\n') if line.strip()]


def clean_text(text):
    return re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', text)


def determine_style(text):
    if text.startswith('【') and '】' in text:
        return 'gold'
    for w in ['損', '怖い', '難しい', '厳しい', '削られ', '折れ', '失敗', '消耗', '地獄', '詰み', '埋もれ', '切られ', '重い', '弱']:
        if w in text:
            return 'blue'
    for w in ['強い', '稼げる', 'おすすめ', '最強', '伸び', '早い', '簡単', '青天井', '再現性', '資産', 'メリット']:
        if w in text:
            return 'gold'
    return 'normal'


def extract_highlights(text):
    hl = []
    nums = re.findall(r'\d+[万円個本件日秒分%]?', text)
    hl.extend(nums)
    for kw in ['副業', 'AI', 'おすすめ']:
        if kw in text and kw not in hl:
            hl.append(kw)
    return hl[:3]


def generate_subtitles():
    print("=" * 60)
    print("セグメント境界尊重版")
    print("=" * 60)

    # データ読み込み
    segments = load_whisper_segments()
    script_lines = parse_script()
    print(f"\n[1/4] Whisperセグメント: {len(segments)}, 台本行: {len(script_lines)}")

    # 発話専用行と視覚専用行を分離
    spoken_lines = []
    visual_lines = []
    for i, line in enumerate(script_lines):
        if line in VISUAL_ONLY:
            visual_lines.append((i, line))
        else:
            spoken_lines.append((i, line, len(clean_text(line))))

    print(f"  発話行: {len(spoken_lines)}, 視覚専用行: {len(visual_lines)}")

    # 総文字数
    total_whisper_chars = sum(seg['chars'] for seg in segments)
    total_script_chars = sum(item[2] for item in spoken_lines)
    print(f"  Whisper文字数: {total_whisper_chars}, 台本文字数: {total_script_chars}")

    # セグメントごとに台本行を割り当て
    print("\n[2/4] セグメントへの台本行割り当て...")

    # 各セグメントに何文字分の台本を割り当てるか計算
    char_ratio = total_script_chars / total_whisper_chars if total_whisper_chars > 0 else 1

    subtitles = []
    script_char_cursor = 0  # 台本の文字カーソル
    spoken_line_idx = 0  # 発話行のインデックス

    for seg_i, seg in enumerate(segments):
        seg_start = seg['start']
        seg_end = seg['end']
        seg_duration = seg_end - seg_start
        seg_chars = seg['chars']

        # このセグメントに割り当てる台本の文字数
        target_chars = int(seg_chars * char_ratio)

        # このセグメントに含める台本行を収集
        seg_lines = []
        chars_in_seg = 0

        while spoken_line_idx < len(spoken_lines) and chars_in_seg < target_chars:
            line_idx, line_text, line_chars = spoken_lines[spoken_line_idx]

            # この行を含めるかどうか判断
            if chars_in_seg + line_chars <= target_chars * 1.5 or not seg_lines:
                seg_lines.append((line_idx, line_text, line_chars))
                chars_in_seg += line_chars
                spoken_line_idx += 1
            else:
                break

        # セグメント内で時間配分
        if seg_lines:
            t = seg_start
            for line_idx, line_text, line_chars in seg_lines:
                # 文字数比率で時間配分
                duration = seg_duration * (line_chars / chars_in_seg) if chars_in_seg > 0 else seg_duration / len(seg_lines)
                duration = max(duration, 0.3)  # 最小0.3秒

                subtitles.append({
                    'line_idx': line_idx,
                    'text': line_text,
                    'start': t,
                    'end': min(t + duration, seg_end),
                    'style': determine_style(line_text),
                    'highlight': extract_highlights(line_text),
                    'type': 'spoken'
                })
                t = min(t + duration, seg_end)

    # 残りの発話行を最後のセグメントに追加
    if spoken_line_idx < len(spoken_lines):
        remaining = len(spoken_lines) - spoken_line_idx
        print(f"  残り発話行: {remaining}行を末尾に追加")
        last_end = subtitles[-1]['end'] if subtitles else segments[-1]['end']
        for line_idx, line_text, line_chars in spoken_lines[spoken_line_idx:]:
            duration = max(line_chars * 0.1, 0.5)
            subtitles.append({
                'line_idx': line_idx,
                'text': line_text,
                'start': last_end,
                'end': last_end + duration,
                'style': determine_style(line_text),
                'highlight': extract_highlights(line_text),
                'type': 'spoken_remaining'
            })
            last_end += duration

    # 視覚専用行を適切なギャップに配置
    print("\n[3/4] 視覚専用行を配置...")
    for vis_idx, vis_text in visual_lines:
        # この視覚専用行の直前の発話行を見つける
        prev_subs = [s for s in subtitles if s['line_idx'] < vis_idx]
        next_subs = [s for s in subtitles if s['line_idx'] > vis_idx]

        if prev_subs:
            prev_end = max(prev_subs, key=lambda x: x['line_idx'])['end']
        else:
            prev_end = segments[0]['start'] if segments else 0

        if next_subs:
            next_start = min(next_subs, key=lambda x: x['line_idx'])['start']
            available = next_start - prev_end
        else:
            available = 3.0

        duration = min(2.0, max(1.0, available * 0.5))

        subtitles.append({
            'line_idx': vis_idx,
            'text': vis_text,
            'start': prev_end,
            'end': prev_end + duration,
            'style': determine_style(vis_text),
            'highlight': extract_highlights(vis_text),
            'type': 'visual'
        })

    # 行順にソート
    subtitles.sort(key=lambda x: x['line_idx'])

    # ID付与とフレーム計算
    for i, sub in enumerate(subtitles):
        sub['id'] = f's{i + 1}'
        sub['startFrame'] = round(sub['start'] * FPS)
        sub['endFrame'] = round(sub['end'] * FPS)

    print(f"  生成字幕数: {len(subtitles)}")

    # 重複解消
    print("\n[4/4] タイミング調整...")
    adjusted = 0
    for i in range(1, len(subtitles)):
        prev = subtitles[i - 1]
        curr = subtitles[i]
        if prev['endFrame'] >= curr['startFrame']:
            prev['endFrame'] = max(prev['startFrame'] + 9, curr['startFrame'] - 1)
            prev['end'] = prev['endFrame'] / FPS
            adjusted += 1
        if curr['endFrame'] - curr['startFrame'] < 9:
            curr['endFrame'] = curr['startFrame'] + 9
            curr['end'] = curr['endFrame'] / FPS

    print(f"  重複調整: {adjusted}件")

    # 統計
    durations = [s['end'] - s['start'] for s in subtitles]
    print(f"  表示時間: 平均{sum(durations)/len(durations):.2f}秒, 最短{min(durations):.2f}秒, 最長{max(durations):.2f}秒")

    # 出力
    ts_lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// セグメント境界尊重版",
        f"// 自動生成: {len(subtitles)}セグメント",
        "",
        "export const subtitleData: SubtitleSegment[] = [",
    ]
    for sub in subtitles:
        hl = json.dumps(sub['highlight'], ensure_ascii=False)
        text_esc = sub['text'].replace('"', '\\"')
        ts_lines.extend([
            f"  {{",
            f'    id: \'{sub["id"]}\',',
            f'    text: "{text_esc}",',
            f'    startFrame: {sub["startFrame"]},',
            f'    endFrame: {sub["endFrame"]},',
            f'    style: "{sub["style"]}",',
            f'    highlight: {hl},',
            f"  }},"
        ])
    ts_lines.extend(["];", ""])

    with open(OUTPUT_TS_PATH, 'w', encoding='utf-8') as f:
        f.write("\n".join(ts_lines))

    json_data = [{'id': s['id'], 'text': s['text'], 'startFrame': s['startFrame'],
                  'endFrame': s['endFrame'], 'style': s['style'], 'highlight': s['highlight'],
                  'animation': 'fadeOnly'} for s in subtitles]
    with open(OUTPUT_JSON_PATH, 'w', encoding='utf-8') as f:
        json.dump(json_data, f, ensure_ascii=False, indent=2)

    # 完了
    final_time = subtitles[-1]['end'] if subtitles else 0
    print(f"\n{'=' * 60}")
    print(f"完了! セグメント数: {len(subtitles)}, 総時間: {final_time:.1f}秒 ({final_time/60:.1f}分)")

    # 最初の40セグメント
    print("\n最初の40セグメント:")
    for sub in subtitles[:40]:
        text = sub['text'][:20] + "..." if len(sub['text']) > 20 else sub['text']
        d = sub['end'] - sub['start']
        t = sub['type'][0]
        print(f"  {sub['id']}: {sub['start']:.2f}-{sub['end']:.2f}s ({d:.2f}s) [{t}] \"{text}\"")


if __name__ == '__main__':
    generate_subtitles()
