#!/usr/bin/env python3
"""
シンプル字幕生成

原理:
1. 台本の総文字数と出力タイムラインの総時間から発話速度を計算
2. 各台本行の開始文字位置から開始時間を計算
3. 視覚専用行は前の字幕の直後に配置
"""

import json
import re
from pathlib import Path

FPS = 30
BASE_DIR = Path('/Applications/project-C')
SCRIPT_PATH = BASE_DIR / 'public' / 'script.txt'
CUT_SEGMENTS_PATH = BASE_DIR / 'src' / 'cuts' / 'cut_segments.json'
OUTPUT_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitles_shifted.json'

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
    print("シンプル字幕生成")
    print("=" * 60)

    # データ読み込み
    script_lines = parse_script()
    cut_segments = load_cut_segments()
    
    print(f"\n台本行数: {len(script_lines)}")
    print(f"カットセグメント数: {len(cut_segments)}")
    
    # 出力タイムラインの総時間
    total_output_time = cut_segments[-1]['outputEnd'] if cut_segments else 0
    print(f"出力総時間: {total_output_time:.1f}秒 ({total_output_time/60:.1f}分)")

    # 発話行の情報を収集
    spoken_lines = []  # (idx, text, chars, cumulative_start_char)
    visual_lines = []  # (idx, text, after_spoken_idx)
    
    cumulative_chars = 0
    last_spoken_idx = -1
    
    for i, line in enumerate(script_lines):
        if line in VISUAL_ONLY:
            visual_lines.append((i, line, last_spoken_idx))
        else:
            chars = len(clean_text(line))
            spoken_lines.append((i, line, chars, cumulative_chars))
            cumulative_chars += chars
            last_spoken_idx = i
    
    total_chars = cumulative_chars
    print(f"発話行: {len(spoken_lines)}, 視覚専用行: {len(visual_lines)}")
    print(f"総文字数: {total_chars}")
    
    # 発話速度（文字/秒）
    chars_per_second = total_chars / total_output_time if total_output_time > 0 else 5
    print(f"発話速度: {chars_per_second:.2f}文字/秒")

    # 各発話行の開始・終了時間を計算
    print("\n[1/3] タイムスタンプ計算...")
    subtitles = []
    
    for idx, line, chars, start_char in spoken_lines:
        # 開始時間：累積文字位置から計算
        start_time = start_char / chars_per_second
        # 終了時間：次の行の開始まで（またはこの行の文字数分）
        end_time = (start_char + chars) / chars_per_second
        
        # 最小表示時間確保
        if end_time - start_time < 0.3:
            end_time = start_time + 0.3
        
        subtitles.append({
            'line_idx': idx,
            'text': line,
            'start': start_time,
            'end': end_time,
            'style': determine_style(line),
            'highlight': extract_highlights(line),
        })

    # 視覚専用行を配置
    print("[2/3] 視覚専用行を配置...")
    for vis_idx, vis_text, after_spoken_idx in visual_lines:
        # 直前の発話行の終了時間を見つける
        prev_spoken = [s for s in subtitles if s['line_idx'] == after_spoken_idx]
        if prev_spoken:
            vis_start = prev_spoken[0]['end']
        else:
            vis_start = 0
        
        # 直後の発話行の開始時間を見つける
        next_spoken = [s for s in subtitles if s['line_idx'] > vis_idx]
        if next_spoken:
            next_start = min(s['start'] for s in next_spoken)
            available = next_start - vis_start
            vis_duration = min(2.0, available * 0.8) if available > 0.5 else 1.5
        else:
            vis_duration = 2.0
        
        subtitles.append({
            'line_idx': vis_idx,
            'text': vis_text,
            'start': vis_start,
            'end': vis_start + vis_duration,
            'style': determine_style(vis_text),
            'highlight': extract_highlights(vis_text),
        })
        print(f"  {vis_text} → {vis_start:.2f}s - {vis_start + vis_duration:.2f}s")

    # 行順にソート
    subtitles.sort(key=lambda x: x['line_idx'])

    # ID付与とフレーム計算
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

    # 最初の25セグメント
    print("\n最初の25セグメント:")
    for sub in subtitles[:25]:
        text = sub['text'][:22] + "..." if len(sub['text']) > 22 else sub['text']
        d = sub['end'] - sub['start']
        print(f"  {sub['id']:>3}: {sub['start']:6.2f}s - {sub['end']:6.2f}s ({d:.2f}s) \"{text}\"")


if __name__ == '__main__':
    main()
