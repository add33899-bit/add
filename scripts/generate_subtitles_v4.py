#!/usr/bin/env python3
"""
セグメント区間内マッピング版 V4

アプローチ:
1. Whisperセグメントの発話区間のみを使用（ギャップを除外）
2. 台本を文字数比率で発話区間にマッピング
3. 視覚専用行はセグメント間ギャップに配置

特徴:
- ギャップ（無音区間）を除外した正確なマッピング
- 台本の全625行を確実に配置
- セグメント内では文字数比率で時間配分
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


def load_whisper_data():
    """Whisperデータを読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = []
    for seg in data.get('segments', []):
        text = seg.get('text', '').strip()
        words = seg.get('words', [])
        if text and words:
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


def clean_for_count(text):
    """文字数カウント用に正規化"""
    return re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', text)


def is_visual_only(line):
    """視覚専用行（発話されない）かどうか判定"""
    if line.startswith('【') and line.endswith('】'):
        content = line[1:-1]
        # 「完全保存版」「Sティア」などの短い見出し
        if len(content) <= 8:
            return True
        # 具体的なパターン
        if content in ['完全保存版', 'Sティア', 'Aティア', 'Bティア', 'Cティア', 'Dティア']:
            return True
    return False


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
    print("セグメント区間内マッピング版 V4")
    print("=" * 60)

    # データ読み込み
    print("\n[1/5] データ読み込み...")
    segments = load_whisper_data()
    script_lines = parse_script()
    print(f"  - Whisperセグメント数: {len(segments)}")
    print(f"  - 台本行数: {len(script_lines)}")

    # 発話区間の総時間と文字数を計算
    print("\n[2/5] 発話区間分析...")
    total_speech_duration = sum(seg['end'] - seg['start'] for seg in segments)
    total_whisper_chars = sum(len(clean_for_count(seg['text'])) for seg in segments)
    
    print(f"  - 発話総時間: {total_speech_duration:.1f}秒")
    print(f"  - Whisper総文字数: {total_whisper_chars}")

    # 台本の総文字数（視覚専用行を除く）
    script_chars_spoken = 0
    visual_lines = []
    spoken_lines = []
    
    for i, line in enumerate(script_lines):
        if is_visual_only(line):
            visual_lines.append(i)
        else:
            spoken_lines.append(i)
            script_chars_spoken += len(clean_for_count(line))
    
    print(f"  - 台本発話文字数: {script_chars_spoken}")
    print(f"  - 視覚専用行数: {len(visual_lines)}")
    
    char_ratio = total_whisper_chars / script_chars_spoken if script_chars_spoken > 0 else 1
    print(f"  - 文字数比率: {char_ratio:.3f}")

    # 連続発話タイムラインを構築（ギャップを除外）
    print("\n[3/5] 連続発話タイムライン構築...")
    
    # 各セグメントの開始位置（連続時間軸上）
    continuous_timeline = []
    continuous_time = 0
    
    for seg in segments:
        duration = seg['end'] - seg['start']
        continuous_timeline.append({
            'seg_start': seg['start'],
            'seg_end': seg['end'],
            'cont_start': continuous_time,
            'cont_end': continuous_time + duration,
            'duration': duration,
            'text': seg['text'],
            'chars': len(clean_for_count(seg['text']))
        })
        continuous_time += duration
    
    print(f"  - 連続タイムライン長: {continuous_time:.1f}秒")

    # 台本行を連続タイムラインにマッピング
    print("\n[4/5] 台本→タイムラインマッピング...")
    subtitles = []
    
    # 発話行の累積文字位置を計算
    spoken_char_positions = []
    cumulative = 0
    for i in spoken_lines:
        line = script_lines[i]
        char_count = len(clean_for_count(line))
        spoken_char_positions.append({
            'line_idx': i,
            'start_char': cumulative,
            'end_char': cumulative + char_count,
            'char_count': char_count
        })
        cumulative += char_count
    
    # 連続タイムラインの文字累積位置
    timeline_char_positions = []
    cumulative = 0
    for tl in continuous_timeline:
        timeline_char_positions.append({
            'start_char': cumulative,
            'end_char': cumulative + tl['chars'],
            'tl_idx': len(timeline_char_positions)
        })
        cumulative += tl['chars']
    
    def cont_time_to_real_time(cont_time):
        """連続時間を実時間に変換"""
        for tl in continuous_timeline:
            if tl['cont_start'] <= cont_time <= tl['cont_end']:
                # このセグメント内での位置
                offset = cont_time - tl['cont_start']
                return tl['seg_start'] + offset
        # 範囲外の場合は最後のセグメントの終了時間
        return continuous_timeline[-1]['seg_end'] if continuous_timeline else 0

    def char_to_cont_time(char_pos):
        """文字位置を連続時間に変換"""
        for i, tlc in enumerate(timeline_char_positions):
            if tlc['start_char'] <= char_pos < tlc['end_char']:
                tl = continuous_timeline[i]
                # セグメント内での文字位置
                char_offset = char_pos - tlc['start_char']
                char_ratio_in_seg = char_offset / tl['chars'] if tl['chars'] > 0 else 0
                return tl['cont_start'] + (tl['duration'] * char_ratio_in_seg)
        # 範囲外
        return continuous_timeline[-1]['cont_end'] if continuous_timeline else 0

    # 発話行をマッピング
    for pos in spoken_char_positions:
        line_idx = pos['line_idx']
        line = script_lines[line_idx]
        
        # 台本文字位置をWhisper文字位置に変換
        whisper_start_char = pos['start_char'] * char_ratio
        whisper_end_char = pos['end_char'] * char_ratio
        
        # 連続時間に変換
        cont_start = char_to_cont_time(whisper_start_char)
        cont_end = char_to_cont_time(whisper_end_char)
        
        # 実時間に変換
        real_start = cont_time_to_real_time(cont_start)
        real_end = cont_time_to_real_time(cont_end)
        
        # 最小表示時間確保
        if real_end - real_start < 0.3:
            real_end = real_start + 0.3
        
        subtitles.append({
            'line_idx': line_idx,
            'text': line,
            'start': real_start,
            'end': real_end,
            'style': determine_style(line),
            'highlight': extract_highlights(line),
            'type': 'spoken'
        })

    # 視覚専用行をギャップに配置
    for line_idx in visual_lines:
        line = script_lines[line_idx]
        
        # 直前の字幕を探す
        prev_subs = [s for s in subtitles if s['line_idx'] < line_idx]
        if prev_subs:
            prev_sub = max(prev_subs, key=lambda x: x['line_idx'])
            start_time = prev_sub['end']
        else:
            start_time = segments[0]['start'] if segments else 0
        
        # 次の字幕を探す
        next_subs = [s for s in subtitles if s['line_idx'] > line_idx]
        if next_subs:
            next_sub = min(next_subs, key=lambda x: x['line_idx'])
            available_time = next_sub['start'] - start_time
            duration = min(2.0, available_time * 0.8)
        else:
            duration = 2.0
        
        duration = max(duration, 0.5)
        
        subtitles.append({
            'line_idx': line_idx,
            'text': line,
            'start': start_time,
            'end': start_time + duration,
            'style': determine_style(line),
            'highlight': extract_highlights(line),
            'type': 'visual'
        })

    # line_idx順にソート
    subtitles.sort(key=lambda x: x['line_idx'])
    
    # ID付与とフレーム計算
    for i, sub in enumerate(subtitles):
        sub['id'] = f's{i + 1}'
        sub['startFrame'] = round(sub['start'] * FPS)
        sub['endFrame'] = round(sub['end'] * FPS)

    print(f"  - 生成字幕数: {len(subtitles)}")

    # タイミング調整
    print("\n[5/5] タイミング調整...")
    
    # 重複解消
    adjusted = 0
    for i in range(1, len(subtitles)):
        prev = subtitles[i - 1]
        curr = subtitles[i]

        if prev['endFrame'] > curr['startFrame']:
            prev['endFrame'] = curr['startFrame']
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
        "// セグメント区間内マッピング版 V4",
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

    # 最初の30セグメントを表示
    print("\n最初の30セグメント:")
    for sub in subtitles[:30]:
        text_preview = sub['text'][:25] + "..." if len(sub['text']) > 25 else sub['text']
        t = sub.get('type', '?')[0]
        duration = sub['end'] - sub['start']
        print(f"  {sub['id']}: {sub['start']:.2f}s-{sub['end']:.2f}s ({duration:.2f}s) [{t}] \"{text_preview}\"")


if __name__ == '__main__':
    generate_subtitles()
