#!/usr/bin/env python3
"""
MeCab形態素解析を使ったWhisperワードタイムスタンプの再分割

【重要】
- Whisperのワードタイムスタンプをそのまま使用（タイミング正確）
- MeCabで単語境界を特定
- 単語境界を尊重しながら12文字程度で分割

使い方:
    python scripts/mecab_split.py transcripts/main-video-cut.json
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
    print("Warning: fugashi not installed")

# 分割設定
MAX_CHARS = 12
MIN_CHARS = 4
MIN_DURATION = 0.3  # 最小表示時間（秒）


def is_word_boundary(text: str, pos: int) -> bool:
    """
    指定位置が単語境界かどうかを判定
    MeCabでトークン化して境界を特定
    """
    if not HAS_MECAB or pos <= 0 or pos >= len(text):
        return False

    # MeCabでトークン化
    tokens = list(tagger(text))

    # 各トークンの終了位置を計算
    boundaries = set()
    current_pos = 0
    for token in tokens:
        current_pos += len(token.surface)
        boundaries.add(current_pos)

    return pos in boundaries


def find_best_split_point(text: str, target_pos: int, max_search: int = 5) -> int:
    """
    target_pos付近で最適な分割点を見つける
    単語境界を優先
    """
    if not HAS_MECAB:
        return target_pos

    # MeCabでトークン化して境界を取得
    tokens = list(tagger(text))
    boundaries = []
    current_pos = 0
    for token in tokens:
        current_pos += len(token.surface)
        boundaries.append(current_pos)

    # target_posに最も近い境界を探す
    best_boundary = target_pos
    min_distance = float('inf')

    for boundary in boundaries:
        distance = abs(boundary - target_pos)
        if distance < min_distance and distance <= max_search:
            min_distance = distance
            best_boundary = boundary

    return best_boundary


def split_whisper_words(whisper_data: dict, max_chars: int = MAX_CHARS) -> list[dict]:
    """
    Whisperのワードタイムスタンプを使って分割

    【アルゴリズム】
    1. 全ワードを順番に処理
    2. 現在のセグメントに追加
    3. 以下の条件で分割:
       - 句読点で終わる
       - 文字数が上限を超える（単語境界で分割）
       - ギャップが0.3秒以上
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
        print("Error: No word timestamps found")
        return []

    print(f"Total words from Whisper: {len(all_words)}")

    sentences = []
    current = {
        "text": "",
        "start": None,
        "end": None,
        "words": []
    }

    for i, word in enumerate(all_words):
        word_text = word.get("word", "").strip()
        if not word_text:
            continue

        word_start = word.get("start", 0)
        word_end = word.get("end", 0)

        # セグメント開始
        if current["start"] is None:
            current["start"] = word_start

        # 次のワードまでのギャップを計算
        gap_to_next = 0
        if i + 1 < len(all_words):
            gap_to_next = all_words[i + 1].get("start", 0) - word_end

        # テキストを追加
        new_text = current["text"] + word_text

        # 分割判定
        should_split = False
        split_reason = ""

        # 条件1: 句読点で終わる
        if re.search(r'[。！？!?…]$', word_text):
            should_split = True
            split_reason = "punctuation"

        # 条件2: ギャップが大きい（0.3秒以上）
        elif gap_to_next >= 0.3:
            should_split = True
            split_reason = "gap"

        # 条件3: 文字数が上限を超える
        elif len(new_text) >= max_chars:
            # 単語境界で分割を試みる
            if HAS_MECAB and len(current["text"]) >= MIN_CHARS:
                # 現在のセグメントで分割
                should_split = True
                split_reason = "length"
                # 次のワードは新しいセグメントへ
                new_text = current["text"]  # 現在のワードは含めない
            else:
                # MeCabがないか、短すぎる場合はそのまま追加
                pass

        # テキストと終了時間を更新
        if split_reason == "length" and len(current["text"]) >= MIN_CHARS:
            # 文字数超過の場合、現在のワードは含めない
            pass
        else:
            current["text"] = new_text
            current["end"] = word_end
            current["words"].append(word)

        # 分割実行
        if should_split and current["text"]:
            duration = current["end"] - current["start"]

            # 最小表示時間チェック
            if duration >= MIN_DURATION:
                sentences.append({
                    "id": len(sentences) + 1,
                    "text": current["text"].strip(),
                    "start": round(current["start"], 3),
                    "end": round(current["end"], 3)
                })

                # リセット
                if split_reason == "length":
                    # 文字数超過の場合、現在のワードから新しいセグメント開始
                    current = {
                        "text": word_text,
                        "start": word_start,
                        "end": word_end,
                        "words": [word]
                    }
                else:
                    current = {
                        "text": "",
                        "start": None,
                        "end": None,
                        "words": []
                    }
            else:
                # 短すぎる場合は次と結合
                pass

    # 最後のセグメント
    if current["text"]:
        sentences.append({
            "id": len(sentences) + 1,
            "text": current["text"].strip(),
            "start": round(current["start"], 3),
            "end": round(current["end"], 3)
        })

    return sentences


def apply_script_corrections(sentences: list[dict], script_path: str) -> list[dict]:
    """
    台本を使って誤認識を修正（テキストのみ、タイミングは変更しない）
    """
    if not Path(script_path).exists():
        print(f"Script not found: {script_path}")
        return sentences

    with open(script_path, "r", encoding="utf-8") as f:
        script_text = f.read()

    # よくある誤認識パターン
    corrections = {
        "ai": "AI",
        "AI副業": "AI副業",
        "チャットgpt": "ChatGPT",
        "chatgpt": "ChatGPT",
        "クロードコード": "Claude Code",
        "claude code": "Claude Code",
        "bgm": "BGM",
        "sns": "SNS",
        "lp": "LP",
        "youtube": "YouTube",
        "ユーチューブ": "YouTube",
        "解ける": "溶ける",  # 文脈依存
        "激陳": "撃沈",
        "5000": "5選",  # 文脈依存
        "ノート": "note",
    }

    for sentence in sentences:
        text = sentence["text"]
        for wrong, correct in corrections.items():
            # 大文字小文字を無視して置換
            pattern = re.compile(re.escape(wrong), re.IGNORECASE)
            text = pattern.sub(correct, text)
        sentence["text"] = text

    return sentences


def main():
    parser = argparse.ArgumentParser(
        description="MeCab形態素解析を使ったWhisper分割"
    )
    parser.add_argument("input_path", help="Whisper出力JSONのパス")
    parser.add_argument("-o", "--output", help="出力JSONファイルのパス")
    parser.add_argument("-s", "--script", help="台本ファイルのパス（誤認識修正用）")
    parser.add_argument("--max-chars", type=int, default=MAX_CHARS,
                        help=f"最大文字数（デフォルト: {MAX_CHARS}）")

    args = parser.parse_args()

    input_file = Path(args.input_path)
    if not input_file.exists():
        print(f"Error: File not found: {args.input_path}")
        return

    # 出力パス
    if args.output:
        output_path = Path(args.output)
    else:
        output_path = input_file.parent / f"{input_file.stem}.mecab.json"

    # 台本パス
    script_path = args.script
    if not script_path:
        project_root = input_file.parent.parent
        script_path = project_root / "public" / "script.txt"

    print(f"Input: {args.input_path}")
    print(f"Output: {output_path}")
    print(f"Script: {script_path}")
    print(f"MeCab available: {HAS_MECAB}")
    print(f"Max chars: {args.max_chars}")

    # Whisper JSON読み込み
    with open(input_file, "r", encoding="utf-8") as f:
        whisper_data = json.load(f)

    # 分割
    sentences = split_whisper_words(whisper_data, args.max_chars)
    print(f"Split into {len(sentences)} sentences")

    # 台本で誤認識修正
    sentences = apply_script_corrections(sentences, str(script_path))

    # 統計
    if sentences:
        total_chars = sum(len(s["text"]) for s in sentences)
        avg_chars = total_chars / len(sentences)
        avg_duration = sum(s["end"] - s["start"] for s in sentences) / len(sentences)

        # カバレッジ
        total_duration = whisper_data.get("duration", sentences[-1]["end"])
        covered = sum(s["end"] - s["start"] for s in sentences)
        coverage = (covered / total_duration * 100) if total_duration > 0 else 0

        # ギャップ分析
        gaps = []
        for i in range(1, len(sentences)):
            gap = sentences[i]["start"] - sentences[i-1]["end"]
            if gap > 0.5:
                gaps.append((i, gap))

        print(f"\n✅ MeCab split complete!")
        print(f"   Sentences: {len(sentences)}")
        print(f"   Average chars: {avg_chars:.1f}")
        print(f"   Average duration: {avg_duration:.2f}s")
        print(f"   Coverage: {coverage:.1f}%")
        print(f"   Gaps > 0.5s: {len(gaps)}")

        if gaps and len(gaps) <= 10:
            print(f"   Gap locations: {gaps}")

    # 結果を保存
    result = {
        "language": whisper_data.get("language", "ja"),
        "duration": whisper_data.get("duration", 0),
        "sentence_count": len(sentences),
        "settings": {
            "max_chars": args.max_chars,
            "min_chars": MIN_CHARS,
            "min_duration": MIN_DURATION,
            "mecab_available": HAS_MECAB
        },
        "sentences": sentences
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"   Saved to: {output_path}")


if __name__ == "__main__":
    main()
