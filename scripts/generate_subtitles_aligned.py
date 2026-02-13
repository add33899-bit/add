#!/usr/bin/env python3
"""
アライメント最適化版

台本の行順序とWhisperセグメントの対応を維持しながら、
視覚専用行を適切なギャップに配置する。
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

# 視覚専用（発話されない）行のパターン
VISUAL_ONLY = ['【完全保存版】', '【Sティア】', '【Aティア】', '【Bティア】', '【Cティア】', '【Dティア】']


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
    print("アライメント最適化版")
    print("=" * 60)

    # データ読み込み
    segments = load_whisper_segments()
    script_lines = parse_script()
    print(f"\n[1/5] Whisperセグメント: {len(segments)}, 台本行: {len(script_lines)}")

    # 発話行と視覚専用行を分離
    spoken_lines = []  # (original_idx, text, chars)
    visual_lines = []  # (original_idx, text)
    
    for i, line in enumerate(script_lines):
        if line in VISUAL_ONLY:
            visual_lines.append((i, line))
        else:
            spoken_lines.append((i, line, len(clean_text(line))))

    print(f"  発話行: {len(spoken_lines)}, 視覚専用行: {len(visual_lines)}")

    # 総文字数計算
    total_whisper_chars = sum(seg['chars'] for seg in segments)
    total_script_chars = sum(item[2] for item in spoken_lines)
    char_ratio = total_script_chars / total_whisper_chars if total_whisper_chars > 0 else 1
    print(f"  Whisper文字数: {total_whisper_chars}, 台本文字数: {total_script_chars}")
    print(f"  文字比率: {char_ratio:.4f}")

    # Step 1: 各セグメントに発話行を割り当て
    print("\n[2/5] セグメントへの発話行割り当て...")
    
    segment_assignments = []  # [(seg_idx, [(line_idx, text, chars), ...])]
    spoken_idx = 0
    
    for seg_idx, seg in enumerate(segments):
        # このセグメントに割り当てる台本文字数
        target_script_chars = seg['chars'] * char_ratio
        
        assigned_lines = []
        assigned_chars = 0
        
        while spoken_idx < len(spoken_lines):
            line_idx, line_text, line_chars = spoken_lines[spoken_idx]
            
            # この行を含めるか判断
            remaining = target_script_chars - assigned_chars
            if line_chars <= remaining * 1.5 or not assigned_lines:
                assigned_lines.append((line_idx, line_text, line_chars))
                assigned_chars += line_chars
                spoken_idx += 1
            else:
                break
        
        if assigned_lines:
            segment_assignments.append((seg_idx, assigned_lines))

    # 残りの発話行
    remaining_spoken = spoken_lines[spoken_idx:]
    print(f"  割り当て済み: {spoken_idx}行, 残り: {len(remaining_spoken)}行")

    # Step 2: 発話行の字幕を生成
    print("\n[3/5] 発話字幕生成...")
    subtitles = []
    
    for seg_idx, assigned_lines in segment_assignments:
        seg = segments[seg_idx]
        seg_start = seg['start']
        seg_end = seg['end']
        seg_duration = seg_end - seg_start
        total_chars = sum(item[2] for item in assigned_lines) or 1
        
        t = seg_start
        for line_idx, line_text, line_chars in assigned_lines:
            duration = seg_duration * (line_chars / total_chars) if total_chars > 0 else seg_duration / len(assigned_lines)
            duration = max(duration, 0.3)
            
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

    # 残りの発話行を末尾に追加
    if remaining_spoken:
        last_end = segments[-1]['end'] if segments else 0
        for line_idx, line_text, line_chars in remaining_spoken:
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

    # Step 3: セグメント間のギャップを計算
    print("\n[4/5] 視覚専用行を配置...")
    gaps = []
    for i in range(len(segments) - 1):
        gap_start = segments[i]['end']
        gap_end = segments[i + 1]['start']
        if gap_end - gap_start > 0.5:
            # このギャップの直前のセグメントに含まれる最後の台本行を特定
            last_line_in_prev_seg = -1
            for seg_i, assigned in segment_assignments:
                if seg_i == i and assigned:
                    last_line_in_prev_seg = assigned[-1][0]
            
            gaps.append({
                'start': gap_start,
                'end': gap_end,
                'after_line_idx': last_line_in_prev_seg
            })

    # 視覚専用行をギャップに配置
    for vis_idx, vis_text in visual_lines:
        # この視覚行の直前にある台本行インデックスを見つける
        prev_line_idx = vis_idx - 1
        while prev_line_idx >= 0 and script_lines[prev_line_idx] in VISUAL_ONLY:
            prev_line_idx -= 1
        
        # 適切なギャップを探す
        best_gap = None
        for gap in gaps:
            if gap['after_line_idx'] == prev_line_idx or \
               (gap['after_line_idx'] < vis_idx and (best_gap is None or gap['after_line_idx'] > best_gap['after_line_idx'])):
                best_gap = gap
        
        if best_gap:
            gap_duration = best_gap['end'] - best_gap['start']
            duration = min(2.5, gap_duration * 0.4)
            duration = max(duration, 1.0)
            
            subtitles.append({
                'line_idx': vis_idx,
                'text': vis_text,
                'start': best_gap['start'] + 0.2,  # ギャップ開始から少し後
                'end': best_gap['start'] + 0.2 + duration,
                'style': determine_style(vis_text),
                'highlight': extract_highlights(vis_text),
                'type': 'visual'
            })
        else:
            # ギャップが見つからない場合、直前の字幕の後に配置
            prev_subs = [s for s in subtitles if s['line_idx'] < vis_idx]
            if prev_subs:
                prev_end = max(prev_subs, key=lambda x: x['line_idx'])['end']
            else:
                prev_end = segments[0]['start'] if segments else 0
            
            subtitles.append({
                'line_idx': vis_idx,
                'text': vis_text,
                'start': prev_end,
                'end': prev_end + 2.0,
                'style': determine_style(vis_text),
                'highlight': extract_highlights(vis_text),
                'type': 'visual_fallback'
            })

    # 行順にソート
    subtitles.sort(key=lambda x: x['line_idx'])

    # ID付与とフレーム計算
    for i, sub in enumerate(subtitles):
        sub['id'] = f's{i + 1}'
        sub['startFrame'] = round(sub['start'] * FPS)
        sub['endFrame'] = round(sub['end'] * FPS)

    print(f"  生成字幕数: {len(subtitles)}")

    # Step 4: 重複解消
    print("\n[5/5] タイミング調整...")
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
        "// アライメント最適化版",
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

    print(f"  - {OUTPUT_TS_PATH}")
    print(f"  - {OUTPUT_JSON_PATH}")

    # 完了
    final_time = subtitles[-1]['end'] if subtitles else 0
    print(f"\n{'=' * 60}")
    print(f"完了! セグメント数: {len(subtitles)}, 総時間: {final_time:.1f}秒 ({final_time/60:.1f}分)")

    # 最初の40セグメント表示
    print("\n最初の40セグメント:")
    for sub in subtitles[:40]:
        text = sub['text'][:20] + "..." if len(sub['text']) > 20 else sub['text']
        d = sub['end'] - sub['start']
        t = sub['type'][0]
        print(f"  {sub['id']}: {sub['start']:.2f}-{sub['end']:.2f}s ({d:.2f}s) [{t}] \"{text}\"")


if __name__ == '__main__':
    generate_subtitles()
