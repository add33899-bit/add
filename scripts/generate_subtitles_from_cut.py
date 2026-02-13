#!/usr/bin/env python3
"""
カット後音声から字幕生成

カット後の音声から取得したWhisperタイムスタンプを使用
台本のテキストを参照して誤認識を修正
5〜10文字で自然に分割
"""

import json
import re
from pathlib import Path
from difflib import SequenceMatcher

FPS = 30
MIN_CHARS = 5
MAX_CHARS = 10
PROJECT_ROOT = Path('/Applications/project-C')

def load_files():
    with open(PROJECT_ROOT / 'src/transcripts/whisper_cut.json', 'r') as f:
        whisper = json.load(f)
    with open(PROJECT_ROOT / 'public/script.txt', 'r') as f:
        script_lines = [l.strip() for l in f.readlines() if l.strip()]
    return whisper, script_lines

def normalize(text):
    text = text.translate(str.maketrans(
        'アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲンー！？',
        'あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをんー!?'
    ))
    text = re.sub(r'[【】「」（）、。\s]', '', text)
    return text.lower()

def correct_text(whisper_text, script_lines):
    norm_whisper = normalize(whisper_text)
    best_match = None
    best_ratio = 0

    for line in script_lines:
        norm_line = normalize(line)
        if not norm_line:
            continue
        ratio = SequenceMatcher(None, norm_whisper, norm_line).ratio()
        if norm_whisper in norm_line or norm_line in norm_whisper:
            ratio = max(ratio, 0.7)
        if ratio > best_ratio:
            best_ratio = ratio
            best_match = line

    if best_ratio > 0.6 and best_match:
        return best_match

    text = whisper_text
    corrections = {
        '服業': '副業', 'オススメ': 'おすすめ', '集入': '収入',
        '30戦': '30選', '手ィア': 'ティア', 'ティアー': 'ティア',
    }
    for wrong, correct in corrections.items():
        text = text.replace(wrong, correct)
    return text

def split_text(text):
    if len(text) <= MAX_CHARS:
        return [text]
    if text.startswith('【') and text.endswith('】'):
        return [text]

    result = []
    remaining = text

    while remaining:
        if len(remaining) <= MAX_CHARS:
            result.append(remaining)
            break

        best_pos = MAX_CHARS

        # 句読点
        for i in range(min(MAX_CHARS, len(remaining)), MIN_CHARS - 1, -1):
            if remaining[i-1] in '、。！？':
                best_pos = i
                break

        # カッコ
        if best_pos == MAX_CHARS:
            for i in range(min(MAX_CHARS, len(remaining)), MIN_CHARS - 1, -1):
                if remaining[i-1] in '」）】':
                    best_pos = i
                    break

        # 動詞語尾
        if best_pos == MAX_CHARS:
            endings = ['です', 'ます', 'した', 'ない', 'ある', 'いる', 'れる', 'する', 'こと', 'もの', 'ので', 'から', 'けど', 'ても', 'って', 'のは']
            for i in range(min(MAX_CHARS, len(remaining)), MIN_CHARS - 1, -1):
                for end in endings:
                    if remaining[:i].endswith(end):
                        best_pos = i
                        break
                if best_pos != MAX_CHARS:
                    break

        # 助詞
        if best_pos == MAX_CHARS:
            for i in range(min(MAX_CHARS, len(remaining)), MIN_CHARS - 1, -1):
                if remaining[i-1] in 'はがをにでとのもへや':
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
    if any(kw in text for kw in ['怖い', '損', '失敗', '削られ', '厳しい', '難しい', '重い', '弱い']):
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
    print("=== カット後音声から字幕生成 ===\n")

    whisper, script_lines = load_files()
    print(f"Whisperセグメント: {len(whisper['segments'])}")

    subtitles = []
    subtitle_id = 1

    for seg in whisper['segments']:
        start_sec = seg['start']
        end_sec = seg['end']
        whisper_text = seg['text'].strip()

        text = correct_text(whisper_text, script_lines)
        parts = split_text(text)

        total_duration = end_sec - start_sec
        total_chars = sum(len(p) for p in parts)

        if total_chars == 0:
            continue

        current_sec = start_sec
        for part in parts:
            if not part.strip():
                continue

            part_duration = max(total_duration * len(part) / total_chars, 0.2)
            part_end_sec = min(current_sec + part_duration, end_sec)

            start_frame = int(current_sec * FPS)
            end_frame = int(part_end_sec * FPS)

            if end_frame <= start_frame:
                end_frame = start_frame + 6

            subtitles.append({
                'id': f's{subtitle_id}',
                'text': part,
                'startFrame': start_frame,
                'endFrame': end_frame,
                'style': determine_style(part),
                'highlight': extract_highlight(part)
            })
            subtitle_id += 1
            current_sec = part_end_sec

    print(f"生成セグメント: {len(subtitles)}")

    lengths = [len(s['text']) for s in subtitles]
    print(f"平均文字数: {sum(lengths)/len(lengths):.1f}")
    print(f"最大: {max(lengths)}, 最小: {min(lengths)}")

    print("\n文字数分布:")
    for min_l, max_l in [(1,5), (6,10), (11,15), (16,100)]:
        count = sum(1 for l in lengths if min_l <= l <= max_l)
        print(f"  {min_l:2d}-{max_l:2d}文字: {count:3d}件 ({count/len(lengths)*100:.1f}%)")

    gaps = [subtitles[i+1]['startFrame'] - subtitles[i]['endFrame'] for i in range(len(subtitles)-1)]
    large_gaps = [g for g in gaps if g > 30]
    print(f"\n1秒以上のギャップ: {len(large_gaps)}箇所")

    print("\n最初の15セグメント:")
    for s in subtitles[:15]:
        print(f"  {s['id']}: {s['startFrame']/FPS:.1f}s ({len(s['text'])}字) \"{s['text']}\"")

    # TypeScript生成
    lines = [
        "import type { SubtitleSegment } from './types';",
        "", "// カット後音声から生成", f"// 自動生成: {len(subtitles)}セグメント", "",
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

    output_path = PROJECT_ROOT / 'src/Subtitles/subtitleData.ts'
    backup_path = output_path.with_suffix('.ts.before_cut_gen')
    import shutil
    shutil.copy(output_path, backup_path)
    print(f"\nバックアップ: {backup_path}")

    with open(output_path, 'w') as f:
        f.write('\n'.join(lines))
    print(f"保存: {output_path}")
    print("\n完了！")

if __name__ == '__main__':
    main()
