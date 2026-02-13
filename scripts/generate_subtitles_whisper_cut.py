#!/usr/bin/env python3
"""
Whisper + カットマッピング版

原理:
1. Whisperセグメントから各台本行の発話時間（オリジナル）を特定
2. オリジナル時間をカット出力時間に変換
3. 変換できない行（カットされた部分）は前の行の直後に配置
"""

import json
import re
from pathlib import Path

FPS = 30
BASE_DIR = Path('/Applications/project-C')
SCRIPT_PATH = BASE_DIR / 'public' / 'script.txt'
WHISPER_PATH = BASE_DIR / 'src' / 'transcripts' / 'whisper.json'
CUT_SEGMENTS_PATH = BASE_DIR / 'src' / 'cuts' / 'cut_segments.json'
OUTPUT_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitles_shifted.json'

VISUAL_ONLY = {'【完全保存版】'}


def clean_text(text):
    return re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', text)


def parse_script():
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    return [line.strip() for line in content.split('\n') if line.strip()]


def load_whisper_segments():
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get('segments', [])


def load_cut_segments():
    with open(CUT_SEGMENTS_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get('segments', [])


def original_to_output_time(original_time, cut_segments):
    """オリジナル時間をカット出力時間に変換"""
    for seg in cut_segments:
        if seg['start'] <= original_time <= seg['end']:
            offset = original_time - seg['start']
            return seg['outputStart'] + offset, True
    
    # カットされた部分：直前のセグメントの終了時間を返す
    for i, seg in enumerate(cut_segments):
        if seg['start'] > original_time:
            if i > 0:
                return cut_segments[i-1]['outputEnd'], False
            return 0, False
    
    if cut_segments:
        return cut_segments[-1]['outputEnd'], False
    return 0, False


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
    print("Whisper + カットマッピング版")
    print("=" * 60)

    # データ読み込み
    script_lines = parse_script()
    whisper_segments = load_whisper_segments()
    cut_segments = load_cut_segments()
    
    print(f"\n台本行数: {len(script_lines)}")
    print(f"Whisperセグメント数: {len(whisper_segments)}")
    print(f"カットセグメント数: {len(cut_segments)}")

    # Whisperセグメントの総文字数と台本の総文字数を計算
    total_whisper_chars = sum(len(clean_text(seg.get('text', ''))) for seg in whisper_segments)
    
    # 発話行と視覚専用行を分離、文字位置を計算
    spoken_lines = []
    visual_lines = []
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
    
    total_script_chars = cumulative_chars
    char_ratio = total_whisper_chars / total_script_chars if total_script_chars > 0 else 1
    
    print(f"発話行: {len(spoken_lines)}, 視覚専用行: {len(visual_lines)}")
    print(f"Whisper総文字数: {total_whisper_chars}, 台本総文字数: {total_script_chars}")
    print(f"文字比率: {char_ratio:.4f}")

    # Whisperの文字位置→時間のマッピングを構築
    print("\n[1/4] Whisperタイムライン構築...")
    whisper_char_timeline = []  # (cumulative_char, time)
    cumulative = 0
    
    for seg in whisper_segments:
        seg_start = seg.get('start', 0)
        seg_end = seg.get('end', 0)
        seg_text = clean_text(seg.get('text', ''))
        seg_chars = len(seg_text)
        
        if seg_chars > 0:
            # セグメント開始
            whisper_char_timeline.append((cumulative, seg_start))
            cumulative += seg_chars
            # セグメント終了
            whisper_char_timeline.append((cumulative, seg_end))
    
    print(f"  タイムライン点数: {len(whisper_char_timeline)}")

    def char_pos_to_original_time(char_pos):
        """台本の文字位置からオリジナル動画の時間を推定"""
        whisper_char_pos = char_pos * char_ratio
        
        # 二分探索で該当する時間を見つける
        for i in range(len(whisper_char_timeline) - 1):
            c1, t1 = whisper_char_timeline[i]
            c2, t2 = whisper_char_timeline[i + 1]
            
            if c1 <= whisper_char_pos <= c2:
                # 線形補間
                if c2 > c1:
                    ratio = (whisper_char_pos - c1) / (c2 - c1)
                else:
                    ratio = 0
                return t1 + (t2 - t1) * ratio
        
        # 範囲外
        if whisper_char_timeline:
            return whisper_char_timeline[-1][1]
        return 0

    # 各発話行のタイムスタンプを計算
    print("\n[2/4] 発話行タイムスタンプ計算...")
    subtitles = []
    converted_count = 0
    
    for idx, line, chars, start_char in spoken_lines:
        # オリジナル時間を推定
        original_start = char_pos_to_original_time(start_char)
        original_end = char_pos_to_original_time(start_char + chars)
        
        # カット出力時間に変換
        output_start, start_ok = original_to_output_time(original_start, cut_segments)
        output_end, end_ok = original_to_output_time(original_end, cut_segments)
        
        if start_ok or end_ok:
            converted_count += 1
        
        # 最小表示時間確保
        if output_end <= output_start:
            output_end = output_start + 0.5
        elif output_end - output_start < 0.3:
            output_end = output_start + 0.3
        
        subtitles.append({
            'line_idx': idx,
            'text': line,
            'start': output_start,
            'end': output_end,
            'style': determine_style(line),
            'highlight': extract_highlights(line),
            'converted': start_ok or end_ok,
        })
    
    print(f"  変換成功: {converted_count}/{len(spoken_lines)}")

    # 視覚専用行を配置
    print("\n[3/4] 視覚専用行を配置...")
    for vis_idx, vis_text, after_spoken_idx in visual_lines:
        # 直前の発話行を見つける
        prev_sub = next((s for s in subtitles if s['line_idx'] == after_spoken_idx), None)
        
        if prev_sub:
            vis_start = prev_sub['end']
        else:
            vis_start = 0
        
        # 直後の発話行を見つける
        next_subs = [s for s in subtitles if s['line_idx'] > vis_idx]
        if next_subs:
            next_sub = min(next_subs, key=lambda x: x['line_idx'])
            available = next_sub['start'] - vis_start
            vis_duration = min(2.0, max(0.5, available * 0.5))
        else:
            vis_duration = 2.0
        
        subtitles.append({
            'line_idx': vis_idx,
            'text': vis_text,
            'start': vis_start,
            'end': vis_start + vis_duration,
            'style': determine_style(vis_text),
            'highlight': extract_highlights(vis_text),
            'converted': True,
        })
        print(f"  {vis_text} → {vis_start:.2f}s - {vis_start + vis_duration:.2f}s")

    # 時間順にソート（重要！）
    subtitles.sort(key=lambda x: (x['start'], x['line_idx']))

    # ID付与とフレーム計算
    for i, sub in enumerate(subtitles):
        sub['id'] = str(i + 1)
        sub['startFrame'] = round(sub['start'] * FPS)
        sub['endFrame'] = round(sub['end'] * FPS)

    # 重複解消（時間順で処理）
    print("\n[4/4] タイミング調整...")
    adjusted = 0
    for i in range(1, len(subtitles)):
        prev = subtitles[i - 1]
        curr = subtitles[i]
        
        if prev['end'] > curr['start']:
            # 前の字幕の終了を調整
            prev['end'] = curr['start'] - 0.03  # 1フレーム分の隙間
            prev['endFrame'] = round(prev['end'] * FPS)
            if prev['endFrame'] <= prev['startFrame']:
                prev['endFrame'] = prev['startFrame'] + 9
                prev['end'] = prev['endFrame'] / FPS
            adjusted += 1
        
        # 最小表示時間確保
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

    # 最初の30セグメント（時間順）
    print("\n最初の30セグメント（時間順）:")
    for sub in subtitles[:30]:
        text = sub['text'][:22] + "..." if len(sub['text']) > 22 else sub['text']
        d = sub['end'] - sub['start']
        c = "✓" if sub.get('converted') else "×"
        print(f"  {sub['id']:>3}: {sub['start']:6.2f}s - {sub['end']:6.2f}s ({d:.2f}s) {c} \"{text}\"")


if __name__ == '__main__':
    main()
