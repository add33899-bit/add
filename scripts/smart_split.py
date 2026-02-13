#!/usr/bin/env python3
"""
形態素解析を使った日本語自然分割スクリプト

【機能】
- MeCab（fugashi）で日本語を単語単位に分割
- 単語境界を尊重しながら12文字程度に分割
- 台本の自然な区切りを活用
- Whisperタイムスタンプと照合

使い方:
    python scripts/smart_split.py transcripts/main-video-cut.json
    python scripts/smart_split.py transcripts/main-video-cut.json -o public/smart.sentences.json
"""

import argparse
import json
import re
from pathlib import Path
from difflib import SequenceMatcher

try:
    import fugashi
    HAS_MECAB = True
except ImportError:
    HAS_MECAB = False
    print("Warning: fugashi not installed. Using character-based fallback.")

# 分割設定
MAX_CHARS = 12          # 最大文字数
MIN_CHARS = 6           # 最小文字数（これより短いと次と結合）
GAP_THRESHOLD = 0.3     # 単語間ギャップ閾値（秒）
MIN_DURATION = 0.5      # 最小表示時間（秒）


def tokenize_japanese(text: str) -> list[str]:
    """
    日本語テキストを単語単位にトークン化

    Returns:
        単語のリスト
    """
    if not HAS_MECAB:
        # フォールバック: 文字単位
        return list(text)

    tagger = fugashi.Tagger()
    words = []
    for word in tagger(text):
        surface = word.surface
        if surface.strip():
            words.append(surface)
    return words


def split_text_by_words(text: str, max_chars: int = MAX_CHARS) -> list[str]:
    """
    単語境界を尊重しながらテキストを分割

    Args:
        text: 分割するテキスト
        max_chars: 最大文字数

    Returns:
        分割されたテキストのリスト
    """
    words = tokenize_japanese(text)
    if not words:
        return [text] if text.strip() else []

    chunks = []
    current_chunk = ""

    for i, word in enumerate(words):
        # 句読点は前のチャンクに付ける
        is_punctuation = word in "。、！？!?…」』"

        if is_punctuation:
            current_chunk += word
            continue

        # 現在のチャンク + 単語が最大文字数を超える場合
        if len(current_chunk) + len(word) > max_chars and current_chunk:
            chunks.append(current_chunk)
            current_chunk = word
        else:
            current_chunk += word

    # 最後のチャンクを追加
    if current_chunk:
        chunks.append(current_chunk)

    # 短すぎるチャンクを結合（句読点だけ、2文字以下など）
    merged_chunks = []
    for chunk in chunks:
        # 句読点のみ、または2文字以下は前のチャンクに結合
        if merged_chunks and (len(chunk) <= 2 or re.match(r'^[。、！？!?…」』]+$', chunk)):
            merged_chunks[-1] += chunk
        elif merged_chunks and len(merged_chunks[-1]) < MIN_CHARS:
            # 前のチャンクが短すぎる場合は結合
            merged_chunks[-1] += chunk
        else:
            merged_chunks.append(chunk)

    # 最終チェック: 最後のチャンクが短すぎたら前に結合
    if len(merged_chunks) >= 2 and len(merged_chunks[-1]) <= 3:
        merged_chunks[-2] += merged_chunks[-1]
        merged_chunks.pop()

    return merged_chunks


def load_script(script_path: str) -> list[str]:
    """
    台本を読み込み、空行以外の行をリストで返す
    """
    with open(script_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    # 空行を除去し、トリムする
    return [line.strip() for line in lines if line.strip()]


def split_script_lines(script_lines: list[str], max_chars: int = MAX_CHARS) -> list[str]:
    """
    台本の各行を単語境界で分割
    """
    all_chunks = []
    for line in script_lines:
        # 【】で囲まれた見出しはスキップ
        if line.startswith("【") and line.endswith("】"):
            continue
        # ・で始まる箇条書きは先頭の・を除去
        if line.startswith("・"):
            line = line[1:].strip()
        if line.startswith("　"):
            line = line.strip()

        chunks = split_text_by_words(line, max_chars)
        all_chunks.extend(chunks)

    return all_chunks


def similarity(a: str, b: str) -> float:
    """
    2つの文字列の類似度を計算（0-1）
    """
    return SequenceMatcher(None, a, b).ratio()


def match_chunks_to_timestamps(chunks: list[str], whisper_data: dict) -> list[dict]:
    """
    分割されたテキストチャンクをWhisperのタイムスタンプと照合

    Args:
        chunks: 分割されたテキストチャンク
        whisper_data: Whisper出力JSON

    Returns:
        タイムスタンプ付きのセンテンスリスト
    """
    # 全ワードを収集
    all_words = []
    if "words" in whisper_data and whisper_data["words"]:
        all_words = whisper_data["words"]
    else:
        for segment in whisper_data.get("segments", []):
            if "words" in segment:
                all_words.extend(segment["words"])

    if not all_words:
        print("Error: No word timestamps found in Whisper data")
        return []

    # Whisperの全テキストを結合
    whisper_text = "".join(w.get("word", "").strip() for w in all_words)
    print(f"Whisper text length: {len(whisper_text)} chars")

    sentences = []
    whisper_pos = 0  # Whisperテキスト内の現在位置
    word_idx = 0     # 現在のワードインデックス

    for i, chunk in enumerate(chunks):
        # チャンクの正規化（空白除去）
        chunk_normalized = chunk.replace(" ", "").replace("　", "")

        # Whisperテキスト内でチャンクを探す
        best_match_pos = -1
        best_similarity = 0

        # 現在位置から前後50文字の範囲で検索
        search_start = max(0, whisper_pos - 30)
        search_end = min(len(whisper_text), whisper_pos + 100)

        for pos in range(search_start, search_end):
            candidate = whisper_text[pos:pos + len(chunk_normalized)]
            sim = similarity(chunk_normalized, candidate)
            if sim > best_similarity:
                best_similarity = sim
                best_match_pos = pos

        if best_similarity < 0.5:
            # 類似度が低い場合は前のセンテンスの後に続けて配置
            if sentences:
                start_time = sentences[-1]["end"]
                # 次のチャンクとの間隔を推定
                estimated_duration = len(chunk_normalized) * 0.15  # 1文字0.15秒と推定
                end_time = start_time + estimated_duration
            else:
                start_time = 0
                end_time = len(chunk_normalized) * 0.15
        else:
            # マッチした位置からワードインデックスを特定
            char_count = 0
            start_word_idx = 0
            for idx, word in enumerate(all_words):
                word_text = word.get("word", "").strip()
                if char_count >= best_match_pos:
                    start_word_idx = idx
                    break
                char_count += len(word_text)

            # 終了ワードインデックスを特定
            end_char_pos = best_match_pos + len(chunk_normalized)
            char_count = 0
            end_word_idx = len(all_words) - 1
            for idx, word in enumerate(all_words):
                word_text = word.get("word", "").strip()
                char_count += len(word_text)
                if char_count >= end_char_pos:
                    end_word_idx = idx
                    break

            start_time = all_words[start_word_idx]["start"]
            end_time = all_words[end_word_idx]["end"]
            whisper_pos = best_match_pos + len(chunk_normalized)

        sentences.append({
            "id": i + 1,
            "text": chunk,
            "start": round(start_time, 3),
            "end": round(end_time, 3),
            "similarity": round(best_similarity, 2)
        })

    return sentences


def smart_split_sentences(input_path: str, script_path: str = None, output_path: str = None) -> dict:
    """
    形態素解析を使って日本語を自然に分割

    Args:
        input_path: Whisper出力JSONのパス
        script_path: 台本のパス（省略時は自動検出）
        output_path: 出力JSONのパス（省略時は自動生成）

    Returns:
        分割結果のdict
    """
    input_file = Path(input_path)
    if not input_file.exists():
        print(f"Error: File not found: {input_path}")
        return None

    # 台本パスを自動検出
    if script_path is None:
        project_root = input_file.parent.parent
        script_path = project_root / "public" / "script.txt"
    else:
        script_path = Path(script_path)

    if not script_path.exists():
        print(f"Error: Script not found: {script_path}")
        return None

    # 出力パス生成
    if output_path is None:
        output_path = input_file.parent / f"{input_file.stem}.smart.json"
    else:
        output_path = Path(output_path)

    print(f"Input: {input_path}")
    print(f"Script: {script_path}")
    print(f"Output: {output_path}")
    print(f"MeCab available: {HAS_MECAB}")
    print(f"Settings: MAX_CHARS={MAX_CHARS}, MIN_CHARS={MIN_CHARS}")

    # Whisper JSON読み込み
    with open(input_file, "r", encoding="utf-8") as f:
        whisper_data = json.load(f)

    # 台本読み込み
    script_lines = load_script(script_path)
    print(f"Script lines: {len(script_lines)}")

    # 台本を単語境界で分割
    chunks = split_script_lines(script_lines, MAX_CHARS)
    print(f"Split chunks: {len(chunks)}")

    # タイムスタンプと照合
    sentences = match_chunks_to_timestamps(chunks, whisper_data)
    print(f"Matched sentences: {len(sentences)}")

    # 統計情報
    if sentences:
        total_chars = sum(len(s["text"]) for s in sentences)
        avg_chars = total_chars / len(sentences)
        avg_duration = sum(s["end"] - s["start"] for s in sentences) / len(sentences)
        avg_similarity = sum(s.get("similarity", 0) for s in sentences) / len(sentences)

        # カバレッジ計算
        total_duration = whisper_data.get("duration", sentences[-1]["end"])
        covered_duration = sum(s["end"] - s["start"] for s in sentences)
        coverage = (covered_duration / total_duration * 100) if total_duration > 0 else 0

        print(f"\n✅ Smart split complete!")
        print(f"   Sentences: {len(sentences)}")
        print(f"   Average chars: {avg_chars:.1f}")
        print(f"   Average duration: {avg_duration:.2f}s")
        print(f"   Average similarity: {avg_similarity:.2f}")
        print(f"   Coverage: {coverage:.1f}%")

    # 結果を構成
    result = {
        "language": whisper_data.get("language", "ja"),
        "duration": whisper_data.get("duration", 0),
        "sentence_count": len(sentences),
        "settings": {
            "max_chars": MAX_CHARS,
            "min_chars": MIN_CHARS,
            "mecab_available": HAS_MECAB
        },
        "sentences": sentences
    }

    # JSON保存
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"   Output: {output_path}")

    return result


def main():
    global MAX_CHARS, MIN_CHARS

    parser = argparse.ArgumentParser(
        description="形態素解析を使った日本語自然分割"
    )
    parser.add_argument("input_path", help="Whisper出力JSONのパス")
    parser.add_argument("-s", "--script", help="台本ファイルのパス")
    parser.add_argument("-o", "--output", help="出力JSONファイルのパス")
    parser.add_argument("--max-chars", type=int, default=MAX_CHARS,
                        help=f"最大文字数（デフォルト: {MAX_CHARS}）")
    parser.add_argument("--min-chars", type=int, default=MIN_CHARS,
                        help=f"最小文字数（デフォルト: {MIN_CHARS}）")

    args = parser.parse_args()

    # グローバル設定を更新
    MAX_CHARS = args.max_chars
    MIN_CHARS = args.min_chars

    smart_split_sentences(
        input_path=args.input_path,
        script_path=args.script,
        output_path=args.output
    )


if __name__ == "__main__":
    main()
