#!/usr/bin/env python3
"""
ワードタイムスタンプから文を結合するスクリプト
Whisper出力のセグメントを文単位に再構成

【改善版】句読点がなくても以下の条件で分割:
1. 単語間ギャップ > 0.3秒（話者の間）
2. 文字数 > 15文字
3. 句読点（。！？）

使い方:
    python scripts/combine_sentences.py transcripts/video.json
    python scripts/combine_sentences.py transcripts/video.json -o public/video.sentences.json
"""

import argparse
import json
import re
from pathlib import Path


# 分割設定
MAX_CHARS = 12          # 最大文字数（10〜12文字目標）
SOFT_LIMIT = 10         # この文字数を超えたら助詞で区切る
GAP_THRESHOLD = 0.3     # 単語間ギャップ閾値（秒）
MIN_DURATION = 0.5      # 最小表示時間（秒）

# 日本語の助詞・接続助詞（この直後で区切ると自然）
SPLIT_SUFFIXES = re.compile(r'(ので|けど|から|ても|って|ては|ると|たら|のに|まで|ながら|して|した|する|です|ます|ました|ません|した|ない|って|ので|けど|から|ては|ても|ると|たら|のに|まで|ながら|して|する|です|ます)$')
# 単語末尾が助詞で終わるパターン
PARTICLE_ENDINGS = re.compile(r'(は|が|を|に|で|と|も|の|へ|や|か|な|て|ね|よ|わ|さ|ぞ|ぜ)$')


def should_split(current_text: str, gap_to_next: float, word_text: str) -> bool:
    """
    分割すべきかを判定

    Args:
        current_text: 現在の文テキスト
        gap_to_next: 次の単語までのギャップ（秒）
        word_text: 現在の単語テキスト

    Returns:
        分割すべきならTrue
    """
    text_len = len(current_text)

    # 条件1: 句読点で終わる
    if re.search(r'[。！？!?…]$', word_text):
        return True

    # 条件2: 単語間ギャップが閾値を超える
    if gap_to_next > GAP_THRESHOLD:
        return True

    # 条件3: SOFT_LIMIT超えで助詞・接続詞の後なら分割
    if text_len >= SOFT_LIMIT:
        if SPLIT_SUFFIXES.search(current_text) or PARTICLE_ENDINGS.search(word_text):
            return True

    # 条件4: MAX_CHARSを超えたら強制分割
    if text_len >= MAX_CHARS:
        return True

    return False


def combine_words_to_sentences(input_path: str, output_path: str = None) -> dict:
    """
    Whisper出力のセグメントを文単位に再構成

    【重要】句読点がなくても、ギャップと文字数で分割する

    Args:
        input_path: Whisper出力JSONのパス
        output_path: 出力JSONのパス（省略時は自動生成）

    Returns:
        文単位に再構成されたdict
    """
    input_file = Path(input_path)
    if not input_file.exists():
        print(f"Error: File not found: {input_path}")
        return None

    # 出力パス生成
    if output_path is None:
        output_path = input_file.parent / f"{input_file.stem}.sentences.json"
    else:
        output_path = Path(output_path)

    # JSON読み込み
    with open(input_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    print(f"Processing: {input_path}")
    print(f"Settings: MAX_CHARS={MAX_CHARS}, GAP_THRESHOLD={GAP_THRESHOLD}s")

    # 全ワードを収集
    all_words = []
    if "words" in data and data["words"]:
        all_words = data["words"]
    else:
        # セグメントからワードを収集
        for segment in data.get("segments", []):
            if "words" in segment:
                all_words.extend(segment["words"])

    if not all_words:
        print("Error: No word timestamps found")
        print("Falling back to segment-based processing")
        # フォールバック: セグメントを使用
        sentences = []
        for i, seg in enumerate(data.get("segments", [])):
            sentences.append({
                "id": i + 1,
                "text": seg["text"].strip(),
                "start": seg["start"],
                "end": seg["end"],
                "words": seg.get("words", [])
            })
        result = {
            "language": data.get("language", "ja"),
            "duration": data.get("duration", 0),
            "sentence_count": len(sentences),
            "sentences": sentences
        }
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        return result

    print(f"Total words: {len(all_words)}")

    # ワードタイムスタンプベースで文を構築
    sentences = []
    current_sentence = {
        "text": "",
        "words": [],
        "start": None,
        "end": None
    }

    for i, word in enumerate(all_words):
        word_text = word.get("word", "").strip()
        if not word_text:
            continue

        # 文の開始
        if current_sentence["start"] is None:
            current_sentence["start"] = word["start"]

        # テキストとワードを追加
        current_sentence["text"] += word_text
        current_sentence["words"].append(word)
        current_sentence["end"] = word["end"]

        # 次の単語までのギャップを計算
        if i + 1 < len(all_words):
            gap_to_next = all_words[i + 1]["start"] - word["end"]
        else:
            gap_to_next = 0  # 最後の単語

        # 分割判定
        if should_split(current_sentence["text"], gap_to_next, word_text):
            # 最小表示時間チェック
            duration = current_sentence["end"] - current_sentence["start"]
            if duration >= MIN_DURATION or i + 1 >= len(all_words):
                sentences.append({
                    "id": len(sentences) + 1,
                    "text": current_sentence["text"].strip(),
                    "start": current_sentence["start"],
                    "end": current_sentence["end"],
                    "words": current_sentence["words"]
                })
                current_sentence = {
                    "text": "",
                    "words": [],
                    "start": None,
                    "end": None
                }

    # 最後の文（残りがあれば）
    if current_sentence["text"]:
        sentences.append({
            "id": len(sentences) + 1,
            "text": current_sentence["text"].strip(),
            "start": current_sentence["start"],
            "end": current_sentence["end"],
            "words": current_sentence["words"]
        })

    # 統計情報
    total_chars = sum(len(s["text"]) for s in sentences)
    avg_chars = total_chars / len(sentences) if sentences else 0
    avg_duration = sum(s["end"] - s["start"] for s in sentences) / len(sentences) if sentences else 0

    print(f"\n✅ Sentences combined!")
    print(f"   Input words: {len(all_words)}")
    print(f"   Output sentences: {len(sentences)}")
    print(f"   Average chars/sentence: {avg_chars:.1f}")
    print(f"   Average duration: {avg_duration:.2f}s")
    print(f"   Output: {output_path}")

    # 結果を構成
    result = {
        "language": data.get("language", "ja"),
        "duration": data.get("duration", 0),
        "sentence_count": len(sentences),
        "settings": {
            "max_chars": MAX_CHARS,
            "gap_threshold": GAP_THRESHOLD,
            "min_duration": MIN_DURATION
        },
        "sentences": sentences
    }

    # JSON保存
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    return result


def main():
    global MAX_CHARS, GAP_THRESHOLD

    parser = argparse.ArgumentParser(
        description="ワードタイムスタンプから文を結合（改善版）"
    )
    parser.add_argument("input_path", help="Whisper出力JSONのパス")
    parser.add_argument("-o", "--output", help="出力JSONファイルのパス")
    parser.add_argument("--max-chars", type=int, default=MAX_CHARS,
                        help=f"最大文字数（デフォルト: {MAX_CHARS}）")
    parser.add_argument("--gap", type=float, default=GAP_THRESHOLD,
                        help=f"ギャップ閾値（秒）（デフォルト: {GAP_THRESHOLD}）")

    args = parser.parse_args()

    # グローバル設定を更新
    MAX_CHARS = args.max_chars
    GAP_THRESHOLD = args.gap

    combine_words_to_sentences(
        input_path=args.input_path,
        output_path=args.output
    )


if __name__ == "__main__":
    main()
