#!/usr/bin/env python3
"""
台本ベース字幕再生成スクリプト

1. 台本のテキストを使用（正確な日本語）
2. Whisperのワードタイムスタンプでタイミングを取得
3. 5〜10文字で自然な日本語の区切りに分割
4. カット編集後のフレームにマッピング
"""

import json
import re
from pathlib import Path
from difflib import SequenceMatcher

# 設定
FPS = 30
MIN_CHARS = 5
MAX_CHARS = 10
PROJECT_ROOT = Path('/Applications/project-C')

# ファイルパス
WHISPER_PATH = PROJECT_ROOT / 'src/transcripts/whisper.json'
CUTS_PATH = PROJECT_ROOT / 'src/cuts/cut_segments.json'
SCRIPT_PATH = PROJECT_ROOT / 'public/script.txt'
OUTPUT_PATH = PROJECT_ROOT / 'src/Subtitles/subtitleData.ts'

# 日本語の自然な区切りポイント
BREAK_AFTER = ['、', '。', '！', '？', '」', '）', 'です', 'ます', 'した', 'ない', 'ある', 'いる', 'れる', 'する', 'こと', 'もの', 'ので', 'から', 'けど', 'ても', 'たら', 'なら', 'ば']
BREAK_BEFORE = ['「', '（', '【']

def load_files():
    """ファイル読み込み"""
    with open(WHISPER_PATH, 'r') as f:
        whisper = json.load(f)

    with open(CUTS_PATH, 'r') as f:
        cuts = json.load(f)

    with open(SCRIPT_PATH, 'r') as f:
        script_lines = [l.strip() for l in f.readlines() if l.strip()]

    return whisper, cuts, script_lines

def collect_whisper_words(whisper):
    """Whisperのワードを収集"""
    words = []
    for seg in whisper['segments']:
        if 'words' in seg:
            for w in seg['words']:
                words.append({
                    'word': w['word'],
                    'start': w['start'],
                    'end': w['end']
                })
    return words

def original_to_output_frame(cuts, original_sec):
    """元動画の秒数をカット後のフレームに変換"""
    for seg in cuts['segments']:
        if seg['start'] <= original_sec <= seg['end']:
            offset = original_sec - seg['start']
            return seg['outputStartFrame'] + int(offset * FPS)

    # カット外の場合、最も近いセグメントを探す
    closest = None
    min_dist = float('inf')
    for seg in cuts['segments']:
        dist = min(abs(seg['start'] - original_sec), abs(seg['end'] - original_sec))
        if dist < min_dist:
            min_dist = dist
            closest = seg

    if closest:
        if original_sec < closest['start']:
            return closest['outputStartFrame']
        else:
            return closest['outputEndFrame']

    return None

def normalize_text(text):
    """テキストを正規化（比較用）"""
    # カタカナをひらがなに
    text = text.translate(str.maketrans(
        'アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲン',
        'あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをん'
    ))
    # 記号を除去
    text = re.sub(r'[【】「」（）、。！？\s]', '', text)
    return text.lower()

def align_script_to_whisper(script_lines, whisper_words):
    """台本とWhisperのワードを照合"""
    # 台本全体のテキスト
    script_text = ''.join(script_lines)
    script_norm = normalize_text(script_text)

    # Whisperのテキスト
    whisper_text = ''.join(w['word'] for w in whisper_words)
    whisper_norm = normalize_text(whisper_text)

    # 文字位置→ワードインデックスのマッピング
    char_to_word_idx = []
    char_pos = 0
    for i, w in enumerate(whisper_words):
        norm_word = normalize_text(w['word'])
        for _ in norm_word:
            char_to_word_idx.append(i)

    # SequenceMatcherでアラインメント
    matcher = SequenceMatcher(None, script_norm, whisper_norm)

    # 台本の各文字に対応するWhisperワードを見つける
    script_char_to_word = {}

    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == 'equal':
            for k, script_idx in enumerate(range(i1, i2)):
                whisper_idx = j1 + k
                if whisper_idx < len(char_to_word_idx):
                    script_char_to_word[script_idx] = char_to_word_idx[whisper_idx]

    return script_char_to_word, script_text

def find_natural_break(text, start_idx, min_len=MIN_CHARS, max_len=MAX_CHARS):
    """自然な日本語の区切り位置を見つける"""
    end_idx = min(start_idx + max_len, len(text))

    # 最大長から逆順に自然な区切りを探す
    for i in range(end_idx, start_idx + min_len - 1, -1):
        if i >= len(text):
            continue

        # 区切り文字の後
        substr = text[start_idx:i]
        for pattern in BREAK_AFTER:
            if substr.endswith(pattern):
                return i

        # 次の文字が区切り文字の前
        if i < len(text):
            for pattern in BREAK_BEFORE:
                if text[i:].startswith(pattern):
                    return i

    # 見つからない場合は最大長
    return min(start_idx + max_len, len(text))

def split_script_into_subtitles(script_text, script_char_to_word, whisper_words, cuts):
    """台本を字幕セグメントに分割"""
    subtitles = []
    idx = 0
    subtitle_id = 1

    # 記号のみの行をスキップするための正規化テキスト
    while idx < len(script_text):
        # 空白・改行をスキップ
        while idx < len(script_text) and script_text[idx] in ' \n\t':
            idx += 1

        if idx >= len(script_text):
            break

        # 自然な区切り位置を見つける
        end_idx = find_natural_break(script_text, idx)

        # テキストを抽出
        text = script_text[idx:end_idx].strip()

        # 空または記号のみはスキップ
        if not text or not re.search(r'[ぁ-んァ-ンー一-龯a-zA-Z0-9]', text):
            idx = end_idx
            continue

        # タイムスタンプを取得
        # 正規化された位置を使用
        norm_idx = len(normalize_text(script_text[:idx]))
        norm_end_idx = len(normalize_text(script_text[:end_idx]))

        start_word_idx = script_char_to_word.get(norm_idx)
        end_word_idx = script_char_to_word.get(norm_end_idx - 1)

        if start_word_idx is not None and end_word_idx is not None:
            start_sec = whisper_words[start_word_idx]['start']
            end_sec = whisper_words[end_word_idx]['end']

            start_frame = original_to_output_frame(cuts, start_sec)
            end_frame = original_to_output_frame(cuts, end_sec)

            if start_frame is not None and end_frame is not None and start_frame < end_frame:
                # スタイルを決定
                style = determine_style(text)
                highlight = extract_highlight(text)

                subtitles.append({
                    'id': f's{subtitle_id}',
                    'text': text,
                    'startFrame': start_frame,
                    'endFrame': end_frame,
                    'style': style,
                    'highlight': highlight
                })
                subtitle_id += 1

        idx = end_idx

    return subtitles

def determine_style(text):
    """テキストに応じたスタイルを決定"""
    if text.startswith('【') and text.endswith('】'):
        return 'gold'
    if '副業' in text or 'おすすめ' in text or 'ティア' in text:
        return 'gold'
    if '注意' in text or '怖い' in text or '損' in text or '失敗' in text:
        return 'blue'
    return 'normal'

def extract_highlight(text):
    """ハイライトすべき単語を抽出"""
    highlights = []
    keywords = ['副業', 'おすすめ', 'ティア', 'AI', '30', 'S', 'A', 'B', 'C', 'D', 'E']
    for kw in keywords:
        if kw in text:
            highlights.append(kw)
    return highlights

def generate_typescript(subtitles):
    """TypeScriptコードを生成"""
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// 台本ベース再生成版",
        f"// 自動生成: {len(subtitles)}セグメント",
        "",
        "export const subtitleData: SubtitleSegment[] = ["
    ]

    for sub in subtitles:
        highlight_str = json.dumps(sub['highlight'], ensure_ascii=False)
        lines.append(f"""  {{
    id: '{sub['id']}',
    text: "{sub['text']}",
    startFrame: {sub['startFrame']},
    endFrame: {sub['endFrame']},
    style: "{sub['style']}",
    highlight: {highlight_str},
  }},""")

    lines.append("];")
    lines.append("")

    return '\n'.join(lines)

def main():
    print("=== 台本ベース字幕再生成 ===\n")

    # ファイル読み込み
    print("ファイル読み込み中...")
    whisper, cuts, script_lines = load_files()

    # Whisperワード収集
    print("Whisperワード収集中...")
    whisper_words = collect_whisper_words(whisper)
    print(f"  ワード数: {len(whisper_words)}")

    # 台本とWhisperの照合
    print("台本とWhisperの照合中...")
    script_char_to_word, script_text = align_script_to_whisper(script_lines, whisper_words)
    print(f"  マッピング成功: {len(script_char_to_word)}文字")

    # 字幕分割
    print("字幕分割中...")
    subtitles = split_script_into_subtitles(script_text, script_char_to_word, whisper_words, cuts)
    print(f"  生成セグメント: {len(subtitles)}個")

    # 統計
    lengths = [len(s['text']) for s in subtitles]
    print(f"\n=== 統計 ===")
    print(f"  平均文字数: {sum(lengths)/len(lengths):.1f}")
    print(f"  最大文字数: {max(lengths)}")
    print(f"  最小文字数: {min(lengths)}")

    # TypeScript生成
    print("\nTypeScript生成中...")
    ts_code = generate_typescript(subtitles)

    # バックアップ
    backup_path = OUTPUT_PATH.with_suffix('.ts.before_regenerate')
    if OUTPUT_PATH.exists():
        import shutil
        shutil.copy(OUTPUT_PATH, backup_path)
        print(f"  バックアップ: {backup_path}")

    # 保存
    with open(OUTPUT_PATH, 'w') as f:
        f.write(ts_code)
    print(f"  保存: {OUTPUT_PATH}")

    print("\n完了！")

if __name__ == '__main__':
    main()
