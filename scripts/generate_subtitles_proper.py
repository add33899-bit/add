#!/usr/bin/env python3
"""
正確なアライメント版

原理:
1. 台本の行をWhisperセグメントに順番にマッピング
2. 各セグメント内で文字数比率で時間を配分
3. 視覚専用行は「その行の後」のギャップに配置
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

# 発話されない視覚専用行
VISUAL_ONLY_LINES = {'【完全保存版】'}


def clean_text(text):
    """文字数カウント用に記号除去"""
    return re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', text)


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
                'chars': len(clean_text(text))
            })
    return segments


def parse_script():
    """台本を行単位でパース（空行除去）"""
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    lines = []
    for line in content.split('\n'):
        stripped = line.strip()
        if stripped:
            lines.append(stripped)
    return lines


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


def main():
    print("=" * 60)
    print("正確なアライメント版")
    print("=" * 60)

    segments = load_whisper_segments()
    script_lines = parse_script()
    
    print(f"\nWhisperセグメント: {len(segments)}")
    print(f"台本行数: {len(script_lines)}")

    # 発話行と視覚専用行を分離
    spoken_lines = []  # (idx, text, chars)
    visual_lines = []  # (idx, text, after_spoken_idx)
    
    last_spoken_idx = -1
    for i, line in enumerate(script_lines):
        if line in VISUAL_ONLY_LINES:
            visual_lines.append((i, line, last_spoken_idx))
        else:
            spoken_lines.append((i, line, len(clean_text(line))))
            last_spoken_idx = i

    print(f"発話行: {len(spoken_lines)}, 視覚専用行: {len(visual_lines)}")

    # 総文字数を計算
    total_whisper_chars = sum(seg['chars'] for seg in segments)
    total_script_chars = sum(item[2] for item in spoken_lines)
    
    print(f"Whisper総文字数: {total_whisper_chars}")
    print(f"台本総文字数: {total_script_chars}")
    
    # 各セグメントに割り当てる台本行を決定
    print("\n[1/3] セグメントへの台本行割り当て...")
    
    # セグメントごとの「台本文字数の目安」を計算
    char_ratio = total_script_chars / total_whisper_chars if total_whisper_chars > 0 else 1
    
    segment_assignments = []  # [(seg_idx, [(line_idx, line_text, line_chars), ...]), ...]
    spoken_cursor = 0
    
    for seg_idx, seg in enumerate(segments):
        target_chars = seg['chars'] * char_ratio
        assigned = []
        chars_so_far = 0
        
        while spoken_cursor < len(spoken_lines):
            line_idx, line_text, line_chars = spoken_lines[spoken_cursor]
            
            # この行を含めるか判断
            if chars_so_far == 0:
                # セグメントに最低1行は含める
                assigned.append((line_idx, line_text, line_chars))
                chars_so_far += line_chars
                spoken_cursor += 1
            elif chars_so_far + line_chars <= target_chars * 1.3:
                # まだ余裕があれば含める
                assigned.append((line_idx, line_text, line_chars))
                chars_so_far += line_chars
                spoken_cursor += 1
            else:
                # 次のセグメントへ
                break
        
        segment_assignments.append((seg_idx, assigned))

    # 残りの発話行があれば最後のセグメントに追加
    if spoken_cursor < len(spoken_lines):
        remaining = spoken_lines[spoken_cursor:]
        print(f"警告: {len(remaining)}行が未割り当て - 最後に追加")

    # 字幕を生成
    print("\n[2/3] 字幕生成...")
    subtitles = []
    
    # セグメントごとの発話行
    segment_end_times = {}  # seg_idx -> (end_time, last_line_idx)
    
    for seg_idx, assigned in segment_assignments:
        if not assigned:
            continue
            
        seg = segments[seg_idx]
        seg_start = seg['start']
        seg_end = seg['end']
        seg_duration = seg_end - seg_start
        total_chars = sum(item[2] for item in assigned) or 1
        
        t = seg_start
        for line_idx, line_text, line_chars in assigned:
            # 文字数比率で時間配分
            duration = seg_duration * (line_chars / total_chars)
            duration = max(duration, 0.3)  # 最小0.3秒
            end_t = min(t + duration, seg_end)
            
            subtitles.append({
                'line_idx': line_idx,
                'text': line_text,
                'start': t,
                'end': end_t,
                'style': determine_style(line_text),
                'highlight': extract_highlights(line_text),
            })
            t = end_t
        
        # このセグメントの終了情報を記録
        segment_end_times[seg_idx] = (seg_end, assigned[-1][0])

    # 未割り当て行を末尾に追加
    if spoken_cursor < len(spoken_lines):
        last_time = subtitles[-1]['end'] if subtitles else segments[-1]['end']
        for line_idx, line_text, line_chars in spoken_lines[spoken_cursor:]:
            duration = max(line_chars * 0.1, 0.5)
            subtitles.append({
                'line_idx': line_idx,
                'text': line_text,
                'start': last_time,
                'end': last_time + duration,
                'style': determine_style(line_text),
                'highlight': extract_highlights(line_text),
            })
            last_time += duration

    # 視覚専用行を配置
    print(f"\n視覚専用行を配置中...")
    for vis_idx, vis_text, after_spoken_idx in visual_lines:
        # この視覚行の直前の発話行のセグメントを見つける
        prev_seg_idx = None
        for seg_idx, assigned in segment_assignments:
            for line_idx, _, _ in assigned:
                if line_idx == after_spoken_idx:
                    prev_seg_idx = seg_idx
                    break
        
        if prev_seg_idx is not None and prev_seg_idx + 1 < len(segments):
            # 次のセグメントとの間のギャップに配置
            gap_start = segments[prev_seg_idx]['end']
            gap_end = segments[prev_seg_idx + 1]['start']
            gap_duration = gap_end - gap_start
            
            if gap_duration > 0.5:
                # ギャップの中央に配置
                vis_duration = min(2.5, gap_duration * 0.6)
                vis_start = gap_start + (gap_duration - vis_duration) / 2
                
                subtitles.append({
                    'line_idx': vis_idx,
                    'text': vis_text,
                    'start': vis_start,
                    'end': vis_start + vis_duration,
                    'style': determine_style(vis_text),
                    'highlight': extract_highlights(vis_text),
                })
                print(f"  {vis_text} → {vis_start:.2f}s-{vis_start+vis_duration:.2f}s (gap {gap_start:.2f}-{gap_end:.2f})")
            else:
                # ギャップが短い場合は前のセグメントの直後
                subtitles.append({
                    'line_idx': vis_idx,
                    'text': vis_text,
                    'start': gap_start,
                    'end': gap_start + 1.5,
                    'style': determine_style(vis_text),
                    'highlight': extract_highlights(vis_text),
                })
        else:
            # フォールバック: 直前の字幕の後に配置
            prev_subs = [s for s in subtitles if s['line_idx'] < vis_idx]
            if prev_subs:
                last_end = max(s['end'] for s in prev_subs)
            else:
                last_end = segments[0]['start']
            
            subtitles.append({
                'line_idx': vis_idx,
                'text': vis_text,
                'start': last_end,
                'end': last_end + 2.0,
                'style': determine_style(vis_text),
                'highlight': extract_highlights(vis_text),
            })

    # 行順にソート
    subtitles.sort(key=lambda x: x['line_idx'])

    # ID付与とフレーム計算
    for i, sub in enumerate(subtitles):
        sub['id'] = f's{i + 1}'
        sub['startFrame'] = round(sub['start'] * FPS)
        sub['endFrame'] = round(sub['end'] * FPS)

    # 重複解消
    print("\n[3/3] タイミング調整...")
    adjusted = 0
    for i in range(1, len(subtitles)):
        prev = subtitles[i - 1]
        curr = subtitles[i]
        
        if prev['endFrame'] >= curr['startFrame']:
            # 重複: 前の字幕を短縮
            prev['endFrame'] = max(prev['startFrame'] + 9, curr['startFrame'] - 1)
            prev['end'] = prev['endFrame'] / FPS
            adjusted += 1
        
        # 最小表示時間確保
        if curr['endFrame'] - curr['startFrame'] < 9:
            curr['endFrame'] = curr['startFrame'] + 9
            curr['end'] = curr['endFrame'] / FPS

    print(f"重複調整: {adjusted}件")

    # 統計
    durations = [s['end'] - s['start'] for s in subtitles]
    avg_dur = sum(durations) / len(durations)
    print(f"表示時間: 平均{avg_dur:.2f}秒, 最短{min(durations):.2f}秒, 最長{max(durations):.2f}秒")

    # TypeScript出力
    ts_content = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// 正確なアライメント版",
        f"// 自動生成: {len(subtitles)}セグメント",
        "",
        "export const subtitleData: SubtitleSegment[] = [",
    ]
    
    for sub in subtitles:
        hl = json.dumps(sub['highlight'], ensure_ascii=False)
        text_esc = sub['text'].replace('"', '\\"')
        ts_content.extend([
            "  {",
            f"    id: '{sub['id']}',",
            f'    text: "{text_esc}",',
            f"    startFrame: {sub['startFrame']},",
            f"    endFrame: {sub['endFrame']},",
            f'    style: "{sub["style"]}",',
            f"    highlight: {hl},",
            "  },",
        ])
    
    ts_content.extend(["];", ""])
    
    with open(OUTPUT_TS_PATH, 'w', encoding='utf-8') as f:
        f.write('\n'.join(ts_content))

    # JSON出力
    json_data = [{
        'id': s['id'],
        'text': s['text'],
        'startFrame': s['startFrame'],
        'endFrame': s['endFrame'],
        'style': s['style'],
        'highlight': s['highlight'],
        'animation': 'fadeOnly'
    } for s in subtitles]
    
    with open(OUTPUT_JSON_PATH, 'w', encoding='utf-8') as f:
        json.dump(json_data, f, ensure_ascii=False, indent=2)

    print(f"\n出力:")
    print(f"  - {OUTPUT_TS_PATH}")
    print(f"  - {OUTPUT_JSON_PATH}")

    # 完了
    final_time = subtitles[-1]['end']
    print(f"\n{'=' * 60}")
    print(f"完了! セグメント数: {len(subtitles)}, 総時間: {final_time:.1f}秒 ({final_time/60:.1f}分)")

    # 最初の30セグメント表示
    print("\n最初の30セグメント:")
    for sub in subtitles[:30]:
        text = sub['text'][:22] + "..." if len(sub['text']) > 22 else sub['text']
        d = sub['end'] - sub['start']
        print(f"  {sub['id']}: {sub['start']:6.2f}s - {sub['end']:6.2f}s ({d:.2f}s) \"{text}\"")


if __name__ == '__main__':
    main()
