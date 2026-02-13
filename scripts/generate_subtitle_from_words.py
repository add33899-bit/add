#!/usr/bin/env python3
"""
Whisperの単語タイムスタンプから subtitleData.ts を生成

重要: 単語の「開始」タイミングを使用して字幕を表示
これにより、話し始めと字幕表示が同期する
"""

import json
import sys
import re
from typing import List, Dict, Any

def load_whisper_output(json_path: str) -> Dict[str, Any]:
    """Whisper出力を読み込む"""
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def seconds_to_frames(seconds: float, fps: int = 30) -> int:
    """秒をフレームに変換"""
    return round(seconds * fps)

def determine_style(text: str) -> str:
    """テキストの内容からスタイルを判定"""
    # 数字や箇条書き
    if re.match(r'^[①②③④⑤⑥⑦⑧⑨⑩]', text) or re.match(r'^[1-9][0-9]*[.、]', text):
        return 'emphasis'

    # 疑問文
    if '？' in text or '?' in text:
        return 'question'

    # 強調ワード
    emphasis_keywords = ['注意', '重要', '危険', '絶対', '必ず', 'マジで', 'ヤバい', '地雷', '違います']
    for keyword in emphasis_keywords:
        if keyword in text:
            return 'emphasis'

    # ネガティブ
    negative_keywords = ['ダメ', 'いけない', '無理', '失敗', 'ゼロ', '稼げない', '消える', '溶ける']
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
        r'\d+[つ個人名]',
    ]
    for pattern in patterns:
        matches = re.findall(pattern, text)
        highlights.extend(matches)

    # 強調ワード
    emphasis_words = ['AI', '副業', '地雷', '危険', '重要', '注意', '結論', 'ポイント']
    for word in emphasis_words:
        if word in text:
            highlights.append(word)

    return list(set(highlights))

def format_text(text: str) -> str:
    """テキストを1行に整形（改行なし）"""
    # 改行を除去して1行に
    return text.replace('\n', '').strip()

def generate_subtitle_data(whisper_data: Dict, fps: int = 30) -> List[Dict]:
    """Whisperデータから字幕データを生成"""
    subtitles = []
    segments = whisper_data.get('segments', [])

    for seg_idx, segment in enumerate(segments):
        text = segment.get('text', '').strip()
        if not text:
            continue

        words = segment.get('words', [])

        if words:
            # 単語がある場合、最初の単語の開始時間を使用
            start_time = words[0].get('start', segment.get('start', 0))
            # 最後の単語の終了時間を使用
            end_time = words[-1].get('end', segment.get('end', 0))
        else:
            # 単語がない場合はセグメントのタイミングを使用
            start_time = segment.get('start', 0)
            end_time = segment.get('end', 0)

        start_frame = seconds_to_frames(start_time, fps)
        end_frame = seconds_to_frames(end_time, fps)

        # 最小表示時間を確保（10フレーム = 約0.33秒）
        if end_frame - start_frame < 10:
            end_frame = start_frame + 10

        # スタイル判定
        style = determine_style(text)

        # ハイライト抽出
        highlights = extract_highlight_words(text)

        # 改行挿入
        formatted_text = format_text(text)

        subtitle = {
            'id': f's{seg_idx + 1}',
            'text': formatted_text,
            'startFrame': start_frame,
            'endFrame': end_frame,
            'style': style
        }

        if highlights:
            subtitle['highlight'] = highlights

        subtitles.append(subtitle)

    return subtitles

def generate_typescript(subtitles: List[Dict], fps: int = 30) -> str:
    """TypeScriptファイルを生成"""
    lines = [
        "import { SubtitleSegment } from './types';",
        "",
        f"// Generated from Whisper word timestamps",
        f"// FPS: {fps}",
        f"// Total segments: {len(subtitles)}",
        "",
        "export const subtitleData: SubtitleSegment[] = ["
    ]

    for sub in subtitles:
        highlight_str = ""
        if 'highlight' in sub:
            highlight_str = f", highlight: {json.dumps(sub['highlight'], ensure_ascii=False)}"

        # エスケープ処理
        text = sub['text'].replace("'", "\\'")

        lines.append(f"  {{ id: '{sub['id']}', text: '{text}', startFrame: {sub['startFrame']}, endFrame: {sub['endFrame']}, style: '{sub['style']}'{highlight_str} }},")

    lines.append("];")
    lines.append("")

    return "\n".join(lines)

def main():
    if len(sys.argv) < 2:
        print("使用方法: python generate_subtitle_from_words.py <whisper_output.json> [fps]")
        print("例: python generate_subtitle_from_words.py transcripts/audio.json 30")
        return 1

    json_path = sys.argv[1]
    fps = int(sys.argv[2]) if len(sys.argv) > 2 else 30

    output_path = sys.argv[3] if len(sys.argv) > 3 else "src/Subtitles/subtitleData.ts"

    print(f"入力ファイル: {json_path}")
    print(f"FPS: {fps}")

    # Whisper出力を読み込み
    whisper_data = load_whisper_output(json_path)

    # 字幕データ生成
    subtitles = generate_subtitle_data(whisper_data, fps)

    print(f"生成された字幕数: {len(subtitles)}")

    # 最初と最後の字幕を表示
    if subtitles:
        first = subtitles[0]
        last = subtitles[-1]
        print(f"最初の字幕: {first['startFrame']/fps:.2f}秒 - {first['text'][:30]}...")
        print(f"最後の字幕: {last['startFrame']/fps:.2f}秒 - {last['text'][:30]}...")

    # TypeScript生成
    typescript_content = generate_typescript(subtitles, fps)

    # ファイル書き込み
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(typescript_content)

    print(f"\n出力ファイル: {output_path}")
    print("完了!")

    return 0

if __name__ == "__main__":
    sys.exit(main())
