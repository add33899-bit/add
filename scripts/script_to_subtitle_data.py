#!/usr/bin/env python3
"""
台本（script.txt）の改行構造とWhisperワードタイムスタンプを統合して
subtitleData.ts を生成

使い方:
    python scripts/script_to_subtitle_data.py public/script.txt public/main-video.sentences.json --fps 30
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import List, Dict, Any, Optional


def load_script(script_path: str) -> List[str]:
    """台本を読み込んで行のリストを返す"""
    with open(script_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    # "→" プレフィックスを削除し、空行以外を抽出
    result = []
    for line in lines:
        cleaned = line.strip()
        if cleaned.startswith('→'):
            cleaned = cleaned[1:]
        if cleaned:  # 空行は除外
            result.append(cleaned)

    return result


def load_word_timestamps(json_path: str) -> List[Dict[str, Any]]:
    """ワードタイムスタンプJSONを読み込む"""
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # sentences.json の形式を想定
    sentences = data.get('sentences', [])

    # 全ワードを平坦化
    all_words = []
    for sentence in sentences:
        words = sentence.get('words', [])
        for word_obj in words:
            all_words.append({
                'word': word_obj.get('word', ''),
                'start': word_obj.get('start', 0),
                'end': word_obj.get('end', 0)
            })

    return all_words


def normalize_text(text: str) -> str:
    """テキストを正規化（空白・記号を削除）"""
    # 全角スペース、半角スペースを削除
    text = text.replace(' ', '').replace('　', '')
    # 特定の記号を削除
    text = re.sub(r'[、。！？,.!?\[\]【】「」『』・…]', '', text)
    return text


def find_word_timing(script_line: str, all_words: List[Dict], start_search_idx: int = 0) -> Optional[tuple]:
    """
    台本の行に対応するワードタイムスタンプを探す（順次検索）

    Returns:
        (start_time, end_time, next_search_idx) または None
    """
    normalized_line = normalize_text(script_line)

    if not normalized_line:
        return None

    # ワード単位でマッチングを試みる
    line_chars = list(normalized_line)
    match_start_idx = None
    match_end_idx = None
    matched_count = 0
    current_line_pos = 0

    for i in range(start_search_idx, len(all_words)):
        word_obj = all_words[i]
        word = normalize_text(word_obj['word'])

        # 現在の行位置から始まる部分文字列がワードと一致するか確認
        remaining_line = ''.join(line_chars[current_line_pos:])

        if remaining_line.startswith(word):
            if match_start_idx is None:
                match_start_idx = i
            match_end_idx = i
            current_line_pos += len(word)
            matched_count += len(word)

            # すべての文字がマッチしたら終了
            if matched_count >= len(line_chars):
                break

    if match_start_idx is not None and match_end_idx is not None:
        start_time = all_words[match_start_idx]['start']
        end_time = all_words[match_end_idx]['end']
        next_idx = match_end_idx + 1
        return (start_time, end_time, next_idx)

    return None


def seconds_to_frames(seconds: float, fps: int) -> int:
    """秒をフレームに変換"""
    return round(seconds * fps)


def determine_style(text: str) -> str:
    """テキストの内容からスタイルを判定"""
    # 【】で囲まれたタイトル
    if text.startswith('【') and text.endswith('】'):
        return 'title'

    # 箇条書き（・で始まる）
    if text.startswith('・'):
        return 'emphasis'

    # 数字で始まる
    if re.match(r'^[0-9]+', text):
        return 'emphasis'

    # 疑問文
    if '？' in text or '?' in text:
        return 'question'

    # 強調ワード
    emphasis_keywords = ['結論', '注意', '重要', '危険', '絶対', '必ず', 'マジで', 'ヤバい', '地雷', '違います', '炎上覚悟']
    for keyword in emphasis_keywords:
        if keyword in text:
            return 'emphasis'

    # ネガティブ
    negative_keywords = ['ダメ', 'いけない', '無理', '失敗', 'ゼロ', '稼げない', '消える', '溶ける', '大損']
    for keyword in negative_keywords:
        if keyword in text:
            return 'negative'

    return 'normal'


def extract_highlight_words(text: str) -> List[str]:
    """ハイライトすべき単語を抽出"""
    highlights = []

    # 数字+単位
    patterns = [
        r'\d+万円?',
        r'\d+[%％]',
        r'\d+[時間日週月年]',
        r'\d+[つ個人選名]',
    ]
    for pattern in patterns:
        matches = re.findall(pattern, text)
        highlights.extend(matches)

    # 強調ワード
    emphasis_words = ['AI', '副業', '地雷', '危険', '重要', '注意', '結論', 'ポイント', '大損', 'マジで']
    for word in emphasis_words:
        if word in text:
            highlights.append(word)

    return list(set(highlights))


def format_text_for_typescript(text: str) -> str:
    """TypeScript文字列用にエスケープ"""
    text = text.replace("'", "\\'")
    text = text.replace('"', '\\"')
    return text


def generate_subtitle_data(
    script_lines: List[str],
    all_words: List[Dict],
    fps: int
) -> List[Dict]:
    """台本とワードタイムスタンプから字幕データを生成"""
    subtitles = []
    next_search_idx = 0

    for idx, line in enumerate(script_lines):
        result = find_word_timing(line, all_words, next_search_idx)

        if result is None:
            print(f"⚠️ 警告: 行 {idx+1} のタイミングが見つかりません: {line[:30]}...")
            continue

        start_time, end_time, next_search_idx = result
        start_frame = seconds_to_frames(start_time, fps)
        end_frame = seconds_to_frames(end_time, fps)

        # 最小表示時間を確保（10フレーム = 約0.33秒）
        if end_frame - start_frame < 10:
            end_frame = start_frame + 10

        style = determine_style(line)
        highlights = extract_highlight_words(line)

        subtitle = {
            'id': f's{idx + 1}',
            'text': line,
            'startFrame': start_frame,
            'endFrame': end_frame,
            'style': style
        }

        if highlights:
            subtitle['highlight'] = highlights

        subtitles.append(subtitle)

    return subtitles


def generate_typescript(subtitles: List[Dict], fps: int) -> str:
    """TypeScriptファイルを生成"""
    lines = [
        "import { SubtitleSegment } from './types';",
        "",
        f"// Generated from script.txt + word timestamps",
        f"// FPS: {fps}",
        f"// Total segments: {len(subtitles)}",
        "",
        "export const subtitleData: SubtitleSegment[] = ["
    ]

    for sub in subtitles:
        highlight_str = ""
        if 'highlight' in sub and sub['highlight']:
            highlight_str = f", highlight: {json.dumps(sub['highlight'], ensure_ascii=False)}"

        text = format_text_for_typescript(sub['text'])

        lines.append(
            f"  {{ id: '{sub['id']}', text: '{text}', "
            f"startFrame: {sub['startFrame']}, endFrame: {sub['endFrame']}, "
            f"style: '{sub['style']}'{highlight_str} }},"
        )

    lines.append("];")
    lines.append("")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="台本とワードタイムスタンプから subtitleData.ts を生成"
    )
    parser.add_argument("script", help="台本ファイルパス (script.txt)")
    parser.add_argument("words_json", help="ワードタイムスタンプJSON (sentences.json)")
    parser.add_argument("--fps", type=int, default=30, help="フレームレート (デフォルト: 30)")
    parser.add_argument("--output", help="出力ファイルパス (デフォルト: src/Subtitles/subtitleData.ts)")

    args = parser.parse_args()

    output_path = args.output or "/Applications/seminarbefore/src/Subtitles/subtitleData.ts"

    print(f"台本: {args.script}")
    print(f"ワードJSON: {args.words_json}")
    print(f"FPS: {args.fps}")

    # ファイル読み込み
    script_lines = load_script(args.script)
    all_words = load_word_timestamps(args.words_json)

    print(f"台本行数: {len(script_lines)}")
    print(f"総ワード数: {len(all_words)}")

    # 字幕データ生成
    subtitles = generate_subtitle_data(script_lines, all_words, args.fps)

    print(f"\n生成された字幕数: {len(subtitles)}")

    # 最初と最後の字幕を表示
    if subtitles:
        first = subtitles[0]
        last = subtitles[-1]
        print(f"最初の字幕: {first['startFrame']/args.fps:.2f}秒 - {first['text'][:30]}...")
        print(f"最後の字幕: {last['startFrame']/args.fps:.2f}秒 - {last['text'][:30]}...")

    # TypeScript生成
    typescript_content = generate_typescript(subtitles, args.fps)

    # ファイル書き込み
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(typescript_content)

    print(f"\n✅ 出力ファイル: {output_path}")
    print("完了!")

    return 0


if __name__ == "__main__":
    sys.exit(main())
