#!/usr/bin/env python3
"""
台本ベース字幕再生成スクリプト v3

アプローチ:
1. Whisperのセグメント単位でタイムスタンプを使用
2. テキストは台本から取得（誤認識を修正）
3. 長いテキストは自然な位置で分割
"""

import json
import re
from pathlib import Path
from difflib import SequenceMatcher

# 設定
FPS = 30
MAX_CHARS = 12
PROJECT_ROOT = Path('/Applications/project-C')

# ファイルパス
WHISPER_PATH = PROJECT_ROOT / 'src/transcripts/whisper.json'
CUTS_PATH = PROJECT_ROOT / 'src/cuts/cut_segments.json'
SCRIPT_PATH = PROJECT_ROOT / 'public/script.txt'
OUTPUT_PATH = PROJECT_ROOT / 'src/Subtitles/subtitleData.ts'

def load_files():
    with open(WHISPER_PATH, 'r') as f:
        whisper = json.load(f)
    with open(CUTS_PATH, 'r') as f:
        cuts = json.load(f)
    with open(SCRIPT_PATH, 'r') as f:
        script_lines = [l.strip() for l in f.readlines() if l.strip()]
    return whisper, cuts, script_lines

def original_to_output_frame(cuts, original_sec):
    """元動画の秒数をカット後のフレームに変換"""
    for seg in cuts['segments']:
        if seg['start'] <= original_sec <= seg['end']:
            offset = original_sec - seg['start']
            return seg['outputStartFrame'] + int(offset * FPS)
    return None

def normalize(text):
    """比較用にテキストを正規化"""
    text = text.translate(str.maketrans(
        'アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲンー',
        'あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをんー'
    ))
    text = re.sub(r'[【】「」（）、。！？\s\n]', '', text)
    return text.lower()

def find_best_script_match(whisper_text, script_lines):
    """Whisperテキストに最も近い台本行を見つける"""
    norm_whisper = normalize(whisper_text)
    best_match = None
    best_ratio = 0

    for line in script_lines:
        norm_line = normalize(line)
        if not norm_line:
            continue

        # 部分一致を試みる
        ratio = SequenceMatcher(None, norm_whisper, norm_line).ratio()

        # Whisperが台本の一部の場合
        if norm_whisper in norm_line:
            ratio = max(ratio, len(norm_whisper) / len(norm_line))

        # 台本がWhisperの一部の場合
        if norm_line in norm_whisper:
            ratio = max(ratio, len(norm_line) / len(norm_whisper))

        if ratio > best_ratio:
            best_ratio = ratio
            best_match = line

    return best_match if best_ratio > 0.3 else None, best_ratio

def split_text_naturally(text, max_chars=MAX_CHARS):
    """テキストを自然な位置で分割"""
    if len(text) <= max_chars:
        return [text]

    # 【】で囲まれた部分は分割しない
    if text.startswith('【') and text.endswith('】'):
        return [text]

    result = []
    remaining = text

    while remaining:
        if len(remaining) <= max_chars:
            result.append(remaining)
            break

        # 分割位置を探す（優先順位順）
        best_pos = max_chars

        # 1. 句読点
        for i in range(min(max_chars, len(remaining)), 4, -1):
            if remaining[i-1] in '、。！？':
                best_pos = i
                break

        # 2. カッコの後
        if best_pos == max_chars:
            for i in range(min(max_chars, len(remaining)), 4, -1):
                if remaining[i-1] in '」）】':
                    best_pos = i
                    break

        # 3. 助詞の後（次が漢字/ひらがなの場合）
        if best_pos == max_chars:
            particles = 'はがをにでとのもへや'
            for i in range(min(max_chars, len(remaining)), 4, -1):
                if remaining[i-1] in particles and i < len(remaining):
                    next_char = remaining[i]
                    if re.match(r'[ぁ-んァ-ン一-龯]', next_char):
                        best_pos = i
                        break

        result.append(remaining[:best_pos])
        remaining = remaining[best_pos:]

    return [r for r in result if r.strip()]

def determine_style(text):
    if text.startswith('【') and '】' in text:
        return 'gold'
    if any(kw in text for kw in ['副業', 'おすすめ', 'ティア', 'Sティア', 'Aティア', 'Bティア']):
        return 'gold'
    if any(kw in text for kw in ['注意', '怖い', '損', '失敗', '弱い', '削られ', '厳しい', '難しい']):
        return 'blue'
    return 'normal'

def extract_highlight(text):
    highlights = []
    keywords = ['副業', 'AI', '30', 'Sティア', 'Aティア', 'Bティア', 'Cティア', 'Dティア', 'Eティア', '2026']
    for kw in keywords:
        if kw in text:
            highlights.append(kw)
    return highlights

def main():
    print("=== 台本ベース字幕再生成 v3 ===\n")

    whisper, cuts, script_lines = load_files()

    print(f"Whisperセグメント数: {len(whisper['segments'])}")
    print(f"台本行数: {len(script_lines)}")

    # 台本のインデックスを作成
    script_used = [False] * len(script_lines)

    subtitles = []
    subtitle_id = 1
    skipped = 0

    for seg in whisper['segments']:
        start_sec = seg['start']
        end_sec = seg['end']
        whisper_text = seg['text'].strip()

        # カット後のフレームに変換
        start_frame = original_to_output_frame(cuts, start_sec)
        end_frame = original_to_output_frame(cuts, end_sec)

        if start_frame is None or end_frame is None:
            skipped += 1
            continue

        if end_frame <= start_frame:
            end_frame = start_frame + 15

        # 台本からマッチするテキストを探す
        script_text, ratio = find_best_script_match(whisper_text, script_lines)

        # マッチした台本を使用、なければWhisperのテキストを使用
        if script_text and ratio > 0.5:
            text = script_text
        else:
            # Whisperの誤認識を修正
            text = whisper_text
            text = text.replace('服業', '副業')
            text = text.replace('オススメ', 'おすすめ')
            text = text.replace('集入', '収入')
            text = text.replace('30戦', '30選')

        # 長いテキストを分割
        segments = split_text_naturally(text)

        # 各分割セグメントにタイミングを割り当て
        total_duration = end_frame - start_frame
        char_count = sum(len(s) for s in segments)

        current_frame = start_frame
        for seg_text in segments:
            if not seg_text.strip():
                continue

            # 文字数に応じてフレームを配分
            seg_duration = int(total_duration * len(seg_text) / char_count)
            seg_end_frame = current_frame + max(seg_duration, 10)

            subtitles.append({
                'id': f's{subtitle_id}',
                'text': seg_text,
                'startFrame': current_frame,
                'endFrame': seg_end_frame,
                'style': determine_style(seg_text),
                'highlight': extract_highlight(seg_text)
            })
            subtitle_id += 1
            current_frame = seg_end_frame

    print(f"生成セグメント: {len(subtitles)}個")
    print(f"スキップ: {skipped}個")

    # 統計
    lengths = [len(s['text']) for s in subtitles]
    print(f"\n=== 統計 ===")
    print(f"  平均文字数: {sum(lengths)/len(lengths):.1f}")
    print(f"  最大文字数: {max(lengths)}")
    print(f"  最小文字数: {min(lengths)}")

    # 文字数分布
    print("\n=== 文字数分布 ===")
    ranges = [(1,5), (6,10), (11,15), (16,20), (21,100)]
    for min_len, max_len in ranges:
        count = sum(1 for l in lengths if min_len <= l <= max_len)
        pct = count / len(lengths) * 100
        print(f"  {min_len:2d}-{max_len:2d}文字: {count:3d}件 ({pct:.1f}%)")

    # サンプル
    print("\n=== 最初の20セグメント ===")
    for s in subtitles[:20]:
        time_s = s['startFrame'] / FPS
        print(f"  {s['id']}: {time_s:.1f}s ({len(s['text'])}字) \"{s['text']}\"")

    # TypeScript生成
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// 台本ベース再生成版 v3",
        f"// 自動生成: {len(subtitles)}セグメント",
        "",
        "export const subtitleData: SubtitleSegment[] = ["
    ]

    for sub in subtitles:
        highlight_str = json.dumps(sub['highlight'], ensure_ascii=False)
        text = sub['text'].replace('"', '\\"')
        lines.append(f"""  {{
    id: '{sub['id']}',
    text: "{text}",
    startFrame: {sub['startFrame']},
    endFrame: {sub['endFrame']},
    style: "{sub['style']}",
    highlight: {highlight_str},
  }},""")

    lines.append("];")
    lines.append("")

    ts_code = '\n'.join(lines)

    with open(OUTPUT_PATH, 'w') as f:
        f.write(ts_code)
    print(f"\n保存: {OUTPUT_PATH}")

    print("\n完了！")

if __name__ == '__main__':
    main()
