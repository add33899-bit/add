#!/usr/bin/env python3
"""
カットマッピング対応版

Whisperのタイムスタンプ（オリジナル動画基準）を
ジェットカット後の動画タイムラインに変換して字幕を生成
"""

import json
import re
from pathlib import Path

FPS = 30
BASE_DIR = Path('/Applications/project-C')
SCRIPT_PATH = BASE_DIR / 'public' / 'script.txt'
WHISPER_PATH = BASE_DIR / 'src' / 'transcripts' / 'whisper.json'
CUT_SEGMENTS_PATH = BASE_DIR / 'src' / 'cuts' / 'cut_segments.json'
OUTPUT_TS_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitleData.ts'
OUTPUT_JSON_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitles.json'

VISUAL_ONLY_LINES = {'【完全保存版】'}


def clean_text(text):
    return re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', text)


def load_cut_segments():
    """カットセグメントのマッピングを読み込み"""
    with open(CUT_SEGMENTS_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get('segments', [])


def original_to_cut_time(original_time, cut_segments):
    """
    オリジナル動画のタイムスタンプをカット後の時間に変換
    
    Returns: (cut_time, is_in_cut_segment)
    """
    for seg in cut_segments:
        if seg['start'] <= original_time <= seg['end']:
            # このセグメント内にある
            offset = original_time - seg['start']
            cut_time = seg['outputStart'] + offset
            return cut_time, True
    
    # カットされた部分（セグメント間のギャップ）にある
    # 直前のセグメントの終了時間を返す
    for i, seg in enumerate(cut_segments):
        if seg['start'] > original_time:
            if i > 0:
                return cut_segments[i-1]['outputEnd'], False
            else:
                return 0, False
    
    # 最後のセグメントより後
    if cut_segments:
        return cut_segments[-1]['outputEnd'], False
    return 0, False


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
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    return [line.strip() for line in content.split('\n') if line.strip()]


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
    print("カットマッピング対応版")
    print("=" * 60)

    # データ読み込み
    cut_segments = load_cut_segments()
    whisper_segments = load_whisper_segments()
    script_lines = parse_script()
    
    print(f"\nカットセグメント: {len(cut_segments)}")
    print(f"Whisperセグメント: {len(whisper_segments)}")
    print(f"台本行数: {len(script_lines)}")
    
    # カット後の動画長
    if cut_segments:
        cut_video_duration = cut_segments[-1]['outputEnd']
        print(f"カット後の動画長: {cut_video_duration:.1f}秒 ({cut_video_duration/60:.1f}分)")

    # Whisperセグメントをカット後のタイムラインに変換
    print("\n[1/4] Whisperタイムスタンプをカット後に変換...")
    
    converted_segments = []
    skipped = 0
    
    for seg in whisper_segments:
        start_cut, start_in_segment = original_to_cut_time(seg['start'], cut_segments)
        end_cut, end_in_segment = original_to_cut_time(seg['end'], cut_segments)
        
        if start_in_segment or end_in_segment:
            # セグメント全体がカットされていなければ使用
            if end_cut > start_cut:
                converted_segments.append({
                    'text': seg['text'],
                    'start': start_cut,
                    'end': end_cut,
                    'chars': seg['chars'],
                    'original_start': seg['start'],
                    'original_end': seg['end'],
                })
            else:
                skipped += 1
        else:
            skipped += 1
    
    print(f"  変換済みセグメント: {len(converted_segments)}")
    print(f"  スキップ（カットされた部分）: {skipped}")

    # 発話行と視覚専用行を分離
    spoken_lines = []
    visual_lines = []
    last_spoken_idx = -1
    
    for i, line in enumerate(script_lines):
        if line in VISUAL_ONLY_LINES:
            visual_lines.append((i, line, last_spoken_idx))
        else:
            spoken_lines.append((i, line, len(clean_text(line))))
            last_spoken_idx = i

    print(f"  発話行: {len(spoken_lines)}, 視覚専用行: {len(visual_lines)}")

    # セグメントに台本行を割り当て
    print("\n[2/4] 台本行をセグメントに割り当て...")
    
    total_whisper_chars = sum(seg['chars'] for seg in converted_segments)
    total_script_chars = sum(item[2] for item in spoken_lines)
    char_ratio = total_script_chars / total_whisper_chars if total_whisper_chars > 0 else 1
    
    print(f"  Whisper文字数: {total_whisper_chars}, 台本文字数: {total_script_chars}")
    print(f"  文字比率: {char_ratio:.4f}")

    segment_assignments = []
    spoken_cursor = 0
    
    for seg_idx, seg in enumerate(converted_segments):
        target_chars = seg['chars'] * char_ratio
        assigned = []
        chars_so_far = 0
        
        while spoken_cursor < len(spoken_lines):
            line_idx, line_text, line_chars = spoken_lines[spoken_cursor]
            
            if chars_so_far == 0:
                assigned.append((line_idx, line_text, line_chars))
                chars_so_far += line_chars
                spoken_cursor += 1
            elif chars_so_far + line_chars <= target_chars * 1.3:
                assigned.append((line_idx, line_text, line_chars))
                chars_so_far += line_chars
                spoken_cursor += 1
            else:
                break
        
        if assigned:
            segment_assignments.append((seg_idx, assigned))

    # 字幕生成
    print("\n[3/4] 字幕生成...")
    subtitles = []
    
    for seg_idx, assigned in segment_assignments:
        seg = converted_segments[seg_idx]
        seg_start = seg['start']
        seg_end = seg['end']
        seg_duration = seg_end - seg_start
        total_chars = sum(item[2] for item in assigned) or 1
        
        t = seg_start
        for line_idx, line_text, line_chars in assigned:
            duration = seg_duration * (line_chars / total_chars)
            duration = max(duration, 0.3)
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

    # 残りの発話行
    if spoken_cursor < len(spoken_lines):
        remaining = len(spoken_lines) - spoken_cursor
        print(f"  残り発話行: {remaining}行を末尾に追加")
        last_time = subtitles[-1]['end'] if subtitles else cut_video_duration
        for line_idx, line_text, line_chars in spoken_lines[spoken_cursor:]:
            duration = max(line_chars * 0.08, 0.4)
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
    print("  視覚専用行を配置中...")
    for vis_idx, vis_text, after_spoken_idx in visual_lines:
        # 直前の発話字幕を探す
        prev_subs = [s for s in subtitles if s['line_idx'] <= after_spoken_idx]
        next_subs = [s for s in subtitles if s['line_idx'] > vis_idx]
        
        if prev_subs:
            prev_end = max(s['end'] for s in prev_subs)
        else:
            prev_end = 0
        
        if next_subs:
            next_start = min(s['start'] for s in next_subs)
            available = next_start - prev_end
        else:
            available = 3.0
        
        if available > 0.5:
            duration = min(2.0, available * 0.6)
            vis_start = prev_end + (available - duration) / 2
        else:
            duration = 1.5
            vis_start = prev_end
        
        subtitles.append({
            'line_idx': vis_idx,
            'text': vis_text,
            'start': vis_start,
            'end': vis_start + duration,
            'style': determine_style(vis_text),
            'highlight': extract_highlights(vis_text),
        })
        print(f"    {vis_text} → {vis_start:.2f}s - {vis_start+duration:.2f}s")

    # 行順にソート
    subtitles.sort(key=lambda x: x['line_idx'])

    # ID付与とフレーム計算
    for i, sub in enumerate(subtitles):
        sub['id'] = f's{i + 1}'
        sub['startFrame'] = round(sub['start'] * FPS)
        sub['endFrame'] = round(sub['end'] * FPS)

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
    ts_content = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// カットマッピング対応版",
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

    final_time = subtitles[-1]['end']
    print(f"\n{'=' * 60}")
    print(f"完了! セグメント数: {len(subtitles)}, 総時間: {final_time:.1f}秒 ({final_time/60:.1f}分)")

    # 最初の30セグメント
    print("\n最初の30セグメント:")
    for sub in subtitles[:30]:
        text = sub['text'][:22] + "..." if len(sub['text']) > 22 else sub['text']
        d = sub['end'] - sub['start']
        print(f"  {sub['id']}: {sub['start']:6.2f}s - {sub['end']:6.2f}s ({d:.2f}s) \"{text}\"")


if __name__ == '__main__':
    main()
