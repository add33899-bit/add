#!/usr/bin/env python3
"""
台本ベース字幕再生成スクリプト v2

改善点:
- 台本の行単位で処理（自然な文の区切りを尊重）
- 長い行のみ5〜10文字で分割
- 【】の間は分割しない
"""

import json
import re
from pathlib import Path
from difflib import SequenceMatcher

# 設定
FPS = 30
MIN_CHARS = 5
MAX_CHARS = 12  # やや緩めに
PROJECT_ROOT = Path('/Applications/project-C')

# ファイルパス
WHISPER_PATH = PROJECT_ROOT / 'src/transcripts/whisper.json'
CUTS_PATH = PROJECT_ROOT / 'src/cuts/cut_segments.json'
SCRIPT_PATH = PROJECT_ROOT / 'public/script.txt'
OUTPUT_PATH = PROJECT_ROOT / 'src/Subtitles/subtitleData.ts'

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

def build_whisper_index(whisper_words):
    """Whisperテキストの文字位置→ワードインデックスのマッピング"""
    char_to_word = {}
    pos = 0
    for i, w in enumerate(whisper_words):
        for char in w['word']:
            char_to_word[pos] = i
            pos += 1
    return char_to_word, ''.join(w['word'] for w in whisper_words)

def find_timing_for_text(text, whisper_text, whisper_words, char_to_word):
    """テキストに対応するWhisperのタイミングを取得"""
    norm_text = normalize_text(text)
    norm_whisper = normalize_text(whisper_text)

    # テキストを検索
    pos = norm_whisper.find(norm_text)
    if pos == -1:
        # 部分一致を試みる
        best_pos = -1
        best_len = 0
        for i in range(len(norm_whisper) - len(norm_text) // 2):
            for j in range(len(norm_text), len(norm_text) // 2, -1):
                if norm_whisper[i:i+j] == norm_text[:j]:
                    if j > best_len:
                        best_len = j
                        best_pos = i
                    break
        pos = best_pos

    if pos == -1:
        return None, None

    # 元のテキストでの位置を計算
    # 正規化前の位置を推定
    orig_pos = 0
    norm_count = 0
    for i, char in enumerate(whisper_text):
        if norm_count >= pos:
            orig_pos = i
            break
        if normalize_text(char):
            norm_count += 1

    # ワードインデックスを取得
    start_word_idx = None
    end_word_idx = None

    for k in range(orig_pos, min(orig_pos + len(text) * 2, len(whisper_text))):
        if k in char_to_word:
            if start_word_idx is None:
                start_word_idx = char_to_word[k]
            end_word_idx = char_to_word[k]

    if start_word_idx is not None and end_word_idx is not None:
        return whisper_words[start_word_idx]['start'], whisper_words[end_word_idx]['end']

    return None, None

def split_long_line(text):
    """長い行を自然な位置で分割"""
    if len(text) <= MAX_CHARS:
        return [text]

    # 【】で囲まれた部分は分割しない
    if text.startswith('【') and text.endswith('】'):
        return [text]

    result = []
    remaining = text

    while len(remaining) > MAX_CHARS:
        # 分割位置を探す
        best_pos = MAX_CHARS

        # 句読点で区切る
        for i in range(min(MAX_CHARS, len(remaining)), MIN_CHARS - 1, -1):
            char = remaining[i-1] if i > 0 else ''
            if char in '、。！？」）':
                best_pos = i
                break

        # 助詞・助動詞の後で区切る
        patterns = ['は', 'が', 'を', 'に', 'で', 'と', 'の', 'も', 'て', 'た', 'だ', 'な', 'へ', 'や', 'し']
        for i in range(min(MAX_CHARS, len(remaining)), MIN_CHARS - 1, -1):
            if remaining[i-1] in patterns:
                # 次の文字が漢字やひらがなの開始でないか確認
                if i < len(remaining):
                    next_char = remaining[i]
                    if next_char not in 'はがをにでとのもてただなへやし':
                        best_pos = i
                        break

        result.append(remaining[:best_pos])
        remaining = remaining[best_pos:]

    if remaining:
        result.append(remaining)

    return result

def determine_style(text):
    """テキストに応じたスタイルを決定"""
    if text.startswith('【') and text.endswith('】'):
        return 'gold'
    if any(kw in text for kw in ['副業', 'おすすめ', 'ティア', 'Sティア', 'Aティア']):
        return 'gold'
    if any(kw in text for kw in ['注意', '怖い', '損', '失敗', '弱い', '削られ']):
        return 'blue'
    return 'normal'

def extract_highlight(text):
    """ハイライトすべき単語を抽出"""
    highlights = []
    keywords = ['副業', 'おすすめ', 'ティア', 'AI', '30', 'Sティア', 'Aティア', 'Bティア', 'Cティア', 'Dティア', 'Eティア']
    for kw in keywords:
        if kw in text:
            highlights.append(kw)
    return highlights

def generate_typescript(subtitles):
    """TypeScriptコードを生成"""
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// 台本ベース再生成版 v2",
        f"// 自動生成: {len(subtitles)}セグメント",
        "",
        "export const subtitleData: SubtitleSegment[] = ["
    ]

    for sub in subtitles:
        highlight_str = json.dumps(sub['highlight'], ensure_ascii=False)
        # テキスト内の特殊文字をエスケープ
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

    return '\n'.join(lines)

def main():
    print("=== 台本ベース字幕再生成 v2 ===\n")

    # ファイル読み込み
    print("ファイル読み込み中...")
    whisper, cuts, script_lines = load_files()

    # Whisperワード収集
    print("Whisperワード収集中...")
    whisper_words = collect_whisper_words(whisper)
    char_to_word, whisper_text = build_whisper_index(whisper_words)
    print(f"  ワード数: {len(whisper_words)}")

    # 台本の各行を処理
    print("字幕生成中...")
    subtitles = []
    subtitle_id = 1
    last_end_frame = 0

    for line in script_lines:
        # 空行や記号のみスキップ
        if not line or not re.search(r'[ぁ-んァ-ンー一-龯a-zA-Z0-9]', line):
            continue

        # 長い行は分割
        segments = split_long_line(line)

        for seg_text in segments:
            if not seg_text.strip():
                continue

            # タイミングを取得
            start_sec, end_sec = find_timing_for_text(seg_text, whisper_text, whisper_words, char_to_word)

            if start_sec is None:
                # タイミングが取れない場合はスキップまたは前のセグメントから推定
                continue

            start_frame = original_to_output_frame(cuts, start_sec)
            end_frame = original_to_output_frame(cuts, end_sec)

            if start_frame is None or end_frame is None:
                continue

            # フレームの妥当性チェック
            if end_frame <= start_frame:
                end_frame = start_frame + 15  # 最低0.5秒

            # 重複を避ける
            if start_frame < last_end_frame:
                start_frame = last_end_frame

            if end_frame <= start_frame:
                continue

            subtitles.append({
                'id': f's{subtitle_id}',
                'text': seg_text,
                'startFrame': start_frame,
                'endFrame': end_frame,
                'style': determine_style(seg_text),
                'highlight': extract_highlight(seg_text)
            })
            subtitle_id += 1
            last_end_frame = end_frame

    print(f"  生成セグメント: {len(subtitles)}個")

    # 統計
    lengths = [len(s['text']) for s in subtitles]
    print(f"\n=== 統計 ===")
    print(f"  平均文字数: {sum(lengths)/len(lengths):.1f}")
    print(f"  最大文字数: {max(lengths)}")
    print(f"  最小文字数: {min(lengths)}")

    # サンプル表示
    print("\n=== 最初の15セグメント ===")
    for s in subtitles[:15]:
        time_s = s['startFrame'] / FPS
        print(f"  {s['id']}: {time_s:.1f}s ({len(s['text'])}字) \"{s['text']}\"")

    # TypeScript生成
    print("\nTypeScript生成中...")
    ts_code = generate_typescript(subtitles)

    # 保存
    with open(OUTPUT_PATH, 'w') as f:
        f.write(ts_code)
    print(f"  保存: {OUTPUT_PATH}")

    print("\n完了！")

if __name__ == '__main__':
    main()
