#!/usr/bin/env python3
"""
Whisperの文字単位タイムスタンプを単語単位にグループ化して分割

【アルゴリズム】
1. Whisperのテキスト全体をMeCabで形態素解析
2. 形態素（単語）ごとにタイムスタンプを集約
3. 単語単位で12文字程度に分割
4. 句読点・ポーズで区切る

これにより「知らないと」「大損」「時間と」「お金が」「溶ける」のような
自然な単語境界で分割できる。
"""

import argparse
import json
import re
from pathlib import Path

try:
    import fugashi
    tagger = fugashi.Tagger()
    HAS_MECAB = True
except ImportError:
    HAS_MECAB = False
    print("Error: fugashi required. pip install fugashi unidic-lite")
    exit(1)

# 分割設定
MAX_CHARS = 12
MIN_DURATION = 0.3
GAP_THRESHOLD = 0.3  # ポーズとみなすギャップ（秒）


def group_chars_to_words(all_words: list) -> list[dict]:
    """
    Whisperの文字単位タイムスタンプをMeCab形態素単位にグループ化

    Returns:
        [{"word": "知らない", "start": 0.0, "end": 0.52}, ...]
    """
    # 全テキストを結合
    full_text = "".join(w.get("word", "").strip() for w in all_words)

    if not full_text:
        return []

    # MeCabで形態素解析
    morphemes = []
    for token in tagger(full_text):
        surface = token.surface
        if surface.strip():
            morphemes.append(surface)

    print(f"MeCab morphemes: {len(morphemes)}")

    # 形態素ごとにタイムスタンプを集約
    grouped_words = []
    char_idx = 0  # 文字位置
    word_idx = 0  # Whisperワード位置

    for morpheme in morphemes:
        morpheme_len = len(morpheme)

        # この形態素に対応するWhisperワードを収集
        morpheme_start = None
        morpheme_end = None
        collected_chars = 0

        while collected_chars < morpheme_len and word_idx < len(all_words):
            w = all_words[word_idx]
            w_text = w.get("word", "").strip()

            if not w_text:
                word_idx += 1
                continue

            if morpheme_start is None:
                morpheme_start = w.get("start", 0)

            morpheme_end = w.get("end", 0)
            collected_chars += len(w_text)
            word_idx += 1

        if morpheme_start is not None:
            grouped_words.append({
                "word": morpheme,
                "start": morpheme_start,
                "end": morpheme_end
            })

    return grouped_words


def is_good_break_point(word_text: str, next_word: str = "") -> bool:
    """
    この単語の後で区切るのが自然かどうかを判定

    良い区切り位置:
    - 句読点の後
    - 文末表現の後（です、ます、だ、など）
    - 助詞「は」「が」「を」「に」「で」「と」「も」の後（主語・目的語の区切り）
    - 接続詞の前
    """
    # 句読点
    if re.search(r'[。！？!?、]$', word_text):
        return True

    # 文末表現
    if re.search(r'(です|ます|だ|である|ない|ある|いる|れる|られる|せる|させる)$', word_text):
        return True

    # 終助詞
    if word_text in ['よ', 'ね', 'な', 'か', 'わ', 'さ']:
        return True

    # 助詞の後（次の単語が名詞・動詞で始まる場合）
    if word_text in ['は', 'が', 'を', 'に', 'で', 'と', 'も', 'へ', 'から', 'まで', 'より']:
        return True

    return False


def split_into_sentences(grouped_words: list[dict], max_chars: int = MAX_CHARS) -> list[dict]:
    """
    単語単位のタイムスタンプを文単位に分割

    分割戦略:
    1. 句読点・文末表現で必ず分割
    2. ギャップ（ポーズ）で分割
    3. 文字数が上限に近づいたら、良い区切り位置を探して分割
    """
    sentences = []
    current = {
        "text": "",
        "start": None,
        "end": None,
        "last_good_break": None  # 最後の良い区切り位置
    }

    for i, word in enumerate(grouped_words):
        word_text = word["word"]
        word_start = word["start"]
        word_end = word["end"]

        # 次の単語
        next_word = grouped_words[i + 1]["word"] if i + 1 < len(grouped_words) else ""

        # 次の単語までのギャップ
        gap_to_next = 0
        if i + 1 < len(grouped_words):
            gap_to_next = grouped_words[i + 1]["start"] - word_end

        # 単語を追加
        if current["start"] is None:
            current["start"] = word_start

        current["text"] += word_text
        current["end"] = word_end

        # この位置が良い区切りかチェック
        if is_good_break_point(word_text, next_word):
            current["last_good_break"] = {
                "text": current["text"],
                "end": current["end"]
            }

        # 分割判定
        should_split = False
        split_at_good_break = False

        # 条件1: 句読点で終わる（強制分割）
        if re.search(r'[。！？!?]$', word_text):
            should_split = True

        # 条件2: ギャップが大きい（ポーズ）
        elif gap_to_next >= GAP_THRESHOLD:
            should_split = True

        # 条件3: 文字数が上限に近い
        elif len(current["text"]) >= max_chars:
            # 良い区切り位置があればそこで分割
            if current["last_good_break"] and len(current["last_good_break"]["text"]) >= 6:
                split_at_good_break = True
                should_split = True
            else:
                # 良い区切りがなければ現在位置で分割
                should_split = True

        # 分割実行
        if should_split and current["text"]:
            if split_at_good_break and current["last_good_break"]:
                # 良い区切り位置で分割
                save_text = current["last_good_break"]["text"]
                save_end = current["last_good_break"]["end"]
                remaining_text = current["text"][len(save_text):]
            else:
                save_text = current["text"]
                save_end = current["end"]
                remaining_text = ""

            duration = save_end - current["start"]
            if duration >= MIN_DURATION and save_text:
                sentences.append({
                    "id": len(sentences) + 1,
                    "text": save_text,
                    "start": round(current["start"], 3),
                    "end": round(save_end, 3)
                })

            # リセット
            if remaining_text:
                # 残りのテキストで新しいセグメント開始
                # 開始時間を推定（比例配分）
                ratio = len(remaining_text) / len(current["text"])
                new_start = current["end"] - (current["end"] - current["start"]) * ratio
                current = {
                    "text": remaining_text,
                    "start": new_start,
                    "end": current["end"],
                    "last_good_break": None
                }
            else:
                current = {"text": "", "start": None, "end": None, "last_good_break": None}

    # 最後のセグメント
    if current["text"]:
        sentences.append({
            "id": len(sentences) + 1,
            "text": current["text"],
            "start": round(current["start"], 3),
            "end": round(current["end"], 3)
        })

    return sentences


def apply_corrections(sentences: list[dict]) -> list[dict]:
    """
    よくある誤認識を修正
    """
    corrections = {
        r'\bai\b': 'AI',
        r'\bbgm\b': 'BGM',
        r'\bsns\b': 'SNS',
        r'\blp\b': 'LP',
        r'チャットgpt': 'ChatGPT',
        r'クロードコード': 'Claude Code',
        r'ユーチューブ': 'YouTube',
        r'youtube': 'YouTube',
        r'解ける': '溶ける',
        r'激陳': '撃沈',
        r'5000': '5選',
        r'発電': '発言',
        r'プログ': 'ブログ',
        r'復習現': '収入源',
        r'方資産': '型資産',
    }

    for sentence in sentences:
        text = sentence["text"]
        for pattern, replacement in corrections.items():
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
        sentence["text"] = text

    return sentences


def main():
    parser = argparse.ArgumentParser(
        description="Whisper文字タイムスタンプを単語単位にグループ化して分割"
    )
    parser.add_argument("input_path", help="Whisper出力JSONのパス")
    parser.add_argument("-o", "--output", help="出力JSONファイルのパス")
    parser.add_argument("--max-chars", type=int, default=MAX_CHARS,
                        help=f"最大文字数（デフォルト: {MAX_CHARS}）")

    args = parser.parse_args()

    input_file = Path(args.input_path)
    if not input_file.exists():
        print(f"Error: File not found: {args.input_path}")
        return

    output_path = Path(args.output) if args.output else \
        input_file.parent / f"{input_file.stem}.grouped.json"

    print(f"Input: {args.input_path}")
    print(f"Output: {output_path}")
    print(f"Max chars: {args.max_chars}")

    # Whisper JSON読み込み
    with open(input_file, "r", encoding="utf-8") as f:
        whisper_data = json.load(f)

    # 全ワードを収集
    all_words = []
    if "words" in whisper_data and whisper_data["words"]:
        all_words = whisper_data["words"]
    else:
        for segment in whisper_data.get("segments", []):
            if "words" in segment:
                all_words.extend(segment["words"])

    print(f"Whisper words (chars): {len(all_words)}")

    # 文字をMeCab形態素にグループ化
    grouped_words = group_chars_to_words(all_words)
    print(f"Grouped words: {len(grouped_words)}")

    # 文に分割
    sentences = split_into_sentences(grouped_words, args.max_chars)
    print(f"Sentences: {len(sentences)}")

    # 誤認識修正
    sentences = apply_corrections(sentences)

    # 統計
    if sentences:
        total_chars = sum(len(s["text"]) for s in sentences)
        avg_chars = total_chars / len(sentences)
        avg_duration = sum(s["end"] - s["start"] for s in sentences) / len(sentences)

        total_duration = whisper_data.get("duration", sentences[-1]["end"])
        covered = sum(s["end"] - s["start"] for s in sentences)
        coverage = (covered / total_duration * 100) if total_duration > 0 else 0

        # ギャップ分析
        gaps = []
        for i in range(1, len(sentences)):
            gap = sentences[i]["start"] - sentences[i-1]["end"]
            if gap > 0.5:
                gaps.append((i, round(gap, 2)))

        print(f"\n✅ Word-grouped split complete!")
        print(f"   Sentences: {len(sentences)}")
        print(f"   Average chars: {avg_chars:.1f}")
        print(f"   Average duration: {avg_duration:.2f}s")
        print(f"   Coverage: {coverage:.1f}%")
        print(f"   Gaps > 0.5s: {len(gaps)}")

        # サンプル表示
        print(f"\n   First 10 sentences:")
        for s in sentences[:10]:
            print(f"     [{s['start']:.2f}-{s['end']:.2f}] ({len(s['text'])}字) {s['text']}")

    # 結果を保存
    result = {
        "language": whisper_data.get("language", "ja"),
        "duration": whisper_data.get("duration", 0),
        "sentence_count": len(sentences),
        "settings": {
            "max_chars": args.max_chars,
            "gap_threshold": GAP_THRESHOLD,
            "min_duration": MIN_DURATION
        },
        "sentences": sentences
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n   Saved to: {output_path}")


if __name__ == "__main__":
    main()
