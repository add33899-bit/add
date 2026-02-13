#!/usr/bin/env python3
"""
カットセグメントから直接字幕を生成

原理:
1. カットセグメントは発話区間のみを含む
2. カットセグメントの出力タイムラインに台本を順番に配置
3. 各カットセグメント内で文字数比率で時間配分
"""

import json
import re
from pathlib import Path

FPS = 30
BASE_DIR = Path('/Applications/project-C')
SCRIPT_PATH = BASE_DIR / 'public' / 'script.txt'
CUT_SEGMENTS_PATH = BASE_DIR / 'src' / 'cuts' / 'cut_segments.json'
OUTPUT_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitles_shifted.json'
OUTPUT_TS_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitleData.ts'

VISUAL_ONLY = {'【完全保存版】'}


def clean_text(text):
    return re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', text)


def parse_script():
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    return [line.strip() for line in content.split('\n') if line.strip()]


def load_cut_segments():
    with open(CUT_SEGMENTS_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get('segments', [])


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
    print("カットセグメントから直接字幕生成")
    print("=" * 60)

    # データ読み込み
    script_lines = parse_script()
    cut_segments = load_cut_segments()
    
    print(f"\n台本行数: {len(script_lines)}")
    print(f"カットセグメント数: {len(cut_segments)}")
    
    # 発話行と視覚専用行を分離
    spoken_lines = []
    visual_lines = []
    
    for i, line in enumerate(script_lines):
        if line in VISUAL_ONLY:
            visual_lines.append((i, line))
        else:
            spoken_lines.append((i, line, len(clean_text(line))))
    
    print(f"発話行: {len(spoken_lines)}, 視覚専用行: {len(visual_lines)}")

    # 出力タイムラインの総時間と総文字数を計算
    total_output_duration = sum(seg['outputEnd'] - seg['outputStart'] for seg in cut_segments)
    total_script_chars = sum(item[2] for item in spoken_lines)
    
    print(f"出力総時間: {total_output_duration:.1f}秒")
    print(f"台本総文字数: {total_script_chars}")
    
    # 1秒あたりの文字数（平均発話速度）
    chars_per_second = total_script_chars / total_output_duration if total_output_duration > 0 else 5
    print(f"平均発話速度: {chars_per_second:.2f}文字/秒")

    # カットセグメントに台本行を順番に配置
    print("\n[1/3] 台本をカットセグメントに配置...")
    
    subtitles = []
    spoken_cursor = 0
    last_visual_placed = set()
    
    for seg_idx, seg in enumerate(cut_segments):
        seg_output_start = seg['outputStart']
        seg_output_end = seg['outputEnd']
        seg_duration = seg_output_end - seg_output_start
        
        if seg_duration < 0.05:  # 非常に短いセグメントはスキップ
            continue
        
        # このセグメントに配置する文字数
        target_chars = seg_duration * chars_per_second
        
        # セグメントに台本行を割り当て
        assigned = []
        assigned_chars = 0
        
        while spoken_cursor < len(spoken_lines):
            line_idx, line_text, line_chars = spoken_lines[spoken_cursor]
            
            # この行の前に視覚専用行があれば配置
            for vis_idx, vis_text in visual_lines:
                if vis_idx < line_idx and vis_idx not in last_visual_placed:
                    # 視覚専用行をこのセグメントの開始直前に配置
                    if subtitles:
                        vis_start = subtitles[-1]['end']
                    else:
                        vis_start = max(0, seg_output_start - 1.5)
                    
                    vis_duration = min(1.5, seg_output_start - vis_start) if seg_output_start > vis_start else 1.0
                    
                    subtitles.append({
                        'line_idx': vis_idx,
                        'text': vis_text,
                        'start': vis_start,
                        'end': vis_start + vis_duration,
                        'style': determine_style(vis_text),
                        'highlight': extract_highlights(vis_text),
                    })
                    last_visual_placed.add(vis_idx)
            
            # セグメントに行を追加するか判断
            if assigned_chars == 0:
                # 最初の行は必ず追加
                assigned.append((line_idx, line_text, line_chars))
                assigned_chars += line_chars
                spoken_cursor += 1
            elif assigned_chars + line_chars <= target_chars * 1.2:
                # 余裕があれば追加
                assigned.append((line_idx, line_text, line_chars))
                assigned_chars += line_chars
                spoken_cursor += 1
            else:
                break
        
        # 割り当てた行をセグメント内で時間配分
        if assigned:
            t = seg_output_start
            for line_idx, line_text, line_chars in assigned:
                duration = seg_duration * (line_chars / assigned_chars) if assigned_chars > 0 else seg_duration / len(assigned)
                duration = max(duration, 0.2)  # 最小0.2秒
                end_t = min(t + duration, seg_output_end)
                
                subtitles.append({
                    'line_idx': line_idx,
                    'text': line_text,
                    'start': t,
                    'end': end_t,
                    'style': determine_style(line_text),
                    'highlight': extract_highlights(line_text),
                })
                t = end_t
        
        if (seg_idx + 1) % 100 == 0:
            print(f"  {seg_idx + 1}/{len(cut_segments)} セグメント処理完了")

    # 残りの発話行を末尾に追加
    if spoken_cursor < len(spoken_lines):
        remaining = len(spoken_lines) - spoken_cursor
        print(f"  残り発話行: {remaining}行を末尾に追加")
        last_time = subtitles[-1]['end'] if subtitles else cut_segments[-1]['outputEnd']
        for line_idx, line_text, line_chars in spoken_lines[spoken_cursor:]:
            duration = max(line_chars / chars_per_second, 0.3)
            subtitles.append({
                'line_idx': line_idx,
                'text': line_text,
                'start': last_time,
                'end': last_time + duration,
                'style': determine_style(line_text),
                'highlight': extract_highlights(line_text),
            })
            last_time += duration

    # 残りの視覚専用行を配置
    for vis_idx, vis_text in visual_lines:
        if vis_idx not in last_visual_placed:
            # 直前の字幕の後に配置
            prev_subs = [s for s in subtitles if s['line_idx'] < vis_idx]
            if prev_subs:
                vis_start = max(s['end'] for s in prev_subs)
            else:
                vis_start = 0
            
            subtitles.append({
                'line_idx': vis_idx,
                'text': vis_text,
                'start': vis_start,
                'end': vis_start + 1.5,
                'style': determine_style(vis_text),
                'highlight': extract_highlights(vis_text),
            })

    print(f"  生成字幕数: {len(subtitles)}")

    # 行順にソート
    subtitles.sort(key=lambda x: x['line_idx'])

    # ID付与とフレーム計算
    print("\n[2/3] フレーム計算...")
    for i, sub in enumerate(subtitles):
        sub['id'] = str(i + 1)
        sub['startFrame'] = round(sub['start'] * FPS)
        sub['endFrame'] = round(sub['end'] * FPS)

    # 重複解消
    print("\n[3/3] タイミング調整...")
    adjusted = 0
    for i in range(1, len(subtitles)):
        prev = subtitles[i - 1]
        curr = subtitles[i]
        
        if prev['endFrame'] >= curr['startFrame']:
            prev['endFrame'] = max(prev['startFrame'] + 6, curr['startFrame'] - 1)
            prev['end'] = prev['endFrame'] / FPS
            adjusted += 1
        
        if curr['endFrame'] - curr['startFrame'] < 6:
            curr['endFrame'] = curr['startFrame'] + 6
            curr['end'] = curr['endFrame'] / FPS

    print(f"  重複調整: {adjusted}件")

    # 統計
    durations = [s['end'] - s['start'] for s in subtitles]
    print(f"  表示時間: 平均{sum(durations)/len(durations):.2f}秒, 最短{min(durations):.2f}秒, 最長{max(durations):.2f}秒")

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
    
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(json_data, f, ensure_ascii=False, indent=2)
    
    print(f"\n出力: {OUTPUT_PATH}")

    # 完了
    final_time = subtitles[-1]['end']
    print(f"\n{'=' * 60}")
    print(f"完了! セグメント数: {len(subtitles)}, 総時間: {final_time:.1f}秒 ({final_time/60:.1f}分)")

    # 最初の20セグメント
    print("\n最初の20セグメント:")
    for sub in subtitles[:20]:
        text = sub['text'][:22] + "..." if len(sub['text']) > 22 else sub['text']
        d = sub['end'] - sub['start']
        print(f"  {sub['id']}: {sub['start']:6.2f}s - {sub['end']:6.2f}s ({d:.2f}s) \"{text}\"")


if __name__ == '__main__':
    main()
