#!/usr/bin/env python3
"""
台本ベースの字幕生成

【アプローチ】
台本（script.txt）の行をそのまま字幕として使用。
Whisperのタイムスタンプと照合してタイミングを取得。

台本の行はすでに自然な日本語の区切りになっている:
- "頑張ったのに稼げず" (10文字)
- "疲労感だけが残ります。" (11文字)
- "夜更かしして作業" (8文字)

これをそのまま使えば、意味の通らない分割は発生しない。
"""

import argparse
import json
import re
from pathlib import Path
from difflib import SequenceMatcher

# 設定
MAX_CHARS = 20  # これ以上は分割を検討
MIN_CHARS = 3   # これ以下は次の行と結合


def normalize_text(text: str) -> str:
    """テキストを正規化（比較用）"""
    text = text.lower()
    text = re.sub(r'[\s　・「」『』【】（）()、。！？!?…\n]', '', text)
    # よくある表記揺れを統一
    text = text.replace('ai', 'AI')
    text = text.replace('bgm', 'BGM')
    text = text.replace('解ける', '溶ける')
    text = text.replace('5000', '5選')
    return text


def load_script_lines(script_path: str) -> list[str]:
    """台本を読み込み、字幕用の行リストを作成"""
    with open(script_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    result = []
    current = ""

    for line in lines:
        line = line.strip()

        # 空行はスキップ
        if not line:
            if current:
                result.append(current)
                current = ""
            continue

        # 見出し行（【】で囲まれた行）の処理
        if line.startswith("【") and line.endswith("】"):
            if current:
                result.append(current)
                current = ""

            # スキップする見出しパターン
            # 1. 番号見出し: 【1】【2】【①】など
            # 2. セクション見出し: 【地雷①｜...】【前提｜...】など
            # 3. タイトル行: 【知らないと大損】時間と... のような長いもの
            inner = line[1:-1]  # 【】を除去

            # 番号のみの見出しはスキップ
            if re.match(r'^[0-9０-９①-⑩]+$', inner):
                continue

            # セクション見出し（｜を含む）はスキップ
            if "｜" in inner or "|" in inner:
                continue

            # タイトル見出し（特定キーワード）はスキップ
            if any(keyword in inner for keyword in ["ここで質問", "前提", "代わりにやるなら", "絶対やるな", "共通ルール", "最後に回収"]):
                continue

            # 長いタイトル（15文字以上）でかつ最初の方の行はスキップ
            if len(inner) > 15 and len(result) < 3:
                continue

            # それ以外の【】行は字幕として使用（【】を除去）
            current = inner
            continue

        # 箇条書きの・を除去
        if line.startswith("・"):
            line = line[1:].strip()
        if line.startswith("　"):
            line = line.strip()

        # 短い行は次と結合
        if len(line) < MIN_CHARS and current:
            current += line
        elif current and len(current) < MIN_CHARS:
            current += line
        else:
            if current:
                result.append(current)
            current = line

    if current:
        result.append(current)

    return result


def find_timestamp_for_text(target_text: str, whisper_words: list, start_idx: int = 0) -> tuple:
    """
    テキストに対応するWhisperのタイムスタンプを見つける

    Returns:
        (start_time, end_time, next_start_idx)
    """
    target_normalized = normalize_text(target_text)
    target_len = len(target_normalized)

    if not target_normalized or not whisper_words:
        return None, None, start_idx

    # Whisperテキストを構築
    whisper_text = ""
    word_positions = []  # [(char_pos, word_idx), ...]

    for i, word in enumerate(whisper_words):
        word_text = word.get("word", "").strip()
        if word_text:
            word_positions.append((len(whisper_text), i))
            whisper_text += word_text

    whisper_normalized = normalize_text(whisper_text)

    # start_idx以降の文字位置を計算
    start_char_pos = 0
    for char_pos, word_idx in word_positions:
        if word_idx >= start_idx:
            start_char_pos = char_pos
            break

    # 検索範囲（start_idx以降 + 前後バッファ）
    search_start = max(0, start_char_pos - 50)
    search_end = min(len(whisper_normalized), start_char_pos + 200)

    best_match_pos = -1
    best_similarity = 0

    # スライディングウィンドウで最良マッチを探す
    for pos in range(search_start, search_end):
        candidate = whisper_normalized[pos:pos + target_len]
        if len(candidate) < target_len * 0.5:
            continue

        sim = SequenceMatcher(None, target_normalized, candidate).ratio()
        if sim > best_similarity:
            best_similarity = sim
            best_match_pos = pos

    if best_similarity < 0.4 or best_match_pos < 0:
        return None, None, start_idx

    # マッチ位置から開始・終了ワードインデックスを特定
    start_word_idx = 0
    for char_pos, word_idx in word_positions:
        if char_pos <= best_match_pos:
            start_word_idx = word_idx
        else:
            break

    end_char_pos = best_match_pos + target_len
    end_word_idx = start_word_idx
    for char_pos, word_idx in word_positions:
        if char_pos < end_char_pos:
            end_word_idx = word_idx

    # タイムスタンプを取得
    start_time = whisper_words[start_word_idx].get("start", 0)
    end_time = whisper_words[min(end_word_idx, len(whisper_words) - 1)].get("end", 0)

    # 【重要】end_time < start_time の場合は修正
    if end_time < start_time:
        end_time = start_time + len(target_text) * 0.12  # 1文字0.12秒で推定

    return start_time, end_time, end_word_idx + 1


def create_subtitles_from_script(script_path: str, whisper_path: str, output_path: str):
    """台本とWhisperタイムスタンプから字幕を生成"""

    # 台本読み込み
    script_lines = load_script_lines(script_path)
    print(f"Script lines: {len(script_lines)}")

    # Whisper JSON読み込み
    with open(whisper_path, "r", encoding="utf-8") as f:
        whisper_data = json.load(f)

    # 全ワードを収集
    all_words = []
    if "words" in whisper_data and whisper_data["words"]:
        all_words = whisper_data["words"]
    else:
        for segment in whisper_data.get("segments", []):
            if "words" in segment:
                all_words.extend(segment["words"])

    print(f"Whisper words: {len(all_words)}")

    # 字幕を生成
    subtitles = []
    word_idx = 0
    last_end_time = 0

    for i, line in enumerate(script_lines):
        # 長すぎる行は分割
        if len(line) > MAX_CHARS:
            # 【】で囲まれた部分があれば、その後で分割
            bracket_match = re.match(r'(【[^】]+】)(.*)', line)
            if bracket_match:
                part1 = bracket_match.group(1)  # 【...】部分
                part2 = bracket_match.group(2)  # 残り
                if part2.strip():
                    lines_to_process = [part1, part2.strip()]
                else:
                    lines_to_process = [part1]
            else:
                # 句読点で分割を試みる
                parts = re.split(r'([。、！？])', line)
                merged_parts = []
                current_part = ""
                for p in parts:
                    if p in "。、！？":
                        current_part += p
                    elif current_part:
                        merged_parts.append(current_part)
                        current_part = p
                    else:
                        current_part = p
                if current_part:
                    merged_parts.append(current_part)

                # それでも長い場合は文字数で分割
                final_parts = []
                for part in merged_parts:
                    if len(part) > MAX_CHARS:
                        # 中間点で分割
                        mid = len(part) // 2
                        final_parts.append(part[:mid])
                        final_parts.append(part[mid:])
                    else:
                        final_parts.append(part)

                lines_to_process = [p for p in final_parts if p.strip()]
        else:
            lines_to_process = [line]

        for line_part in lines_to_process:
            start_time, end_time, next_idx = find_timestamp_for_text(
                line_part, all_words, word_idx
            )

            if start_time is not None:
                # 前の字幕との重複を避ける
                if start_time < last_end_time:
                    start_time = last_end_time

                # end < start の場合は修正
                if end_time <= start_time:
                    end_time = start_time + len(line_part) * 0.12

                subtitles.append({
                    "id": len(subtitles) + 1,
                    "text": line_part,
                    "start": round(start_time, 3),
                    "end": round(end_time, 3)
                })
                word_idx = next_idx
                last_end_time = end_time
            else:
                # マッチしなかった場合、前の字幕の直後に配置
                estimated_duration = len(line_part) * 0.12  # 1文字0.12秒
                start_time = last_end_time + 0.1
                end_time = start_time + estimated_duration

                subtitles.append({
                    "id": len(subtitles) + 1,
                    "text": line_part,
                    "start": round(start_time, 3),
                    "end": round(end_time, 3),
                    "estimated": True
                })
                last_end_time = end_time

    # 統計
    matched = sum(1 for s in subtitles if not s.get("estimated"))
    estimated = sum(1 for s in subtitles if s.get("estimated"))
    total_chars = sum(len(s["text"]) for s in subtitles)
    avg_chars = total_chars / len(subtitles) if subtitles else 0

    print(f"\n✅ Script-based subtitles generated!")
    print(f"   Total: {len(subtitles)}")
    print(f"   Matched: {matched}")
    print(f"   Estimated: {estimated}")
    print(f"   Average chars: {avg_chars:.1f}")

    # サンプル表示
    print(f"\n   First 15 subtitles:")
    for s in subtitles[:15]:
        est = " (est)" if s.get("estimated") else ""
        print(f"     [{s['start']:.2f}-{s['end']:.2f}] ({len(s['text'])}字){est} {s['text']}")

    # 結果を保存
    result = {
        "language": whisper_data.get("language", "ja"),
        "duration": whisper_data.get("duration", 0),
        "sentence_count": len(subtitles),
        "matched": matched,
        "estimated": estimated,
        "sentences": subtitles
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n   Saved to: {output_path}")

    return result


def main():
    parser = argparse.ArgumentParser(
        description="台本ベースの字幕生成"
    )
    parser.add_argument("whisper_path", help="Whisper出力JSONのパス")
    parser.add_argument("-s", "--script", help="台本ファイルのパス")
    parser.add_argument("-o", "--output", help="出力JSONファイルのパス")

    args = parser.parse_args()

    whisper_path = Path(args.whisper_path)
    if not whisper_path.exists():
        print(f"Error: File not found: {args.whisper_path}")
        return

    # 台本パス
    if args.script:
        script_path = Path(args.script)
    else:
        script_path = whisper_path.parent.parent / "public" / "script.txt"

    if not script_path.exists():
        print(f"Error: Script not found: {script_path}")
        return

    # 出力パス
    if args.output:
        output_path = Path(args.output)
    else:
        output_path = whisper_path.parent / f"{whisper_path.stem}.script.json"

    create_subtitles_from_script(
        str(script_path),
        str(whisper_path),
        str(output_path)
    )


if __name__ == "__main__":
    main()
