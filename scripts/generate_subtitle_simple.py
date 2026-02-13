#!/usr/bin/env python3
"""
Whisperの結果から字幕データを生成（シンプル版）
誤変換を辞書で修正
"""

import json
import re
from typing import List, Dict

FPS = 30

# 誤変換修正辞書
CORRECTIONS = {
    '解ける': '溶ける',
    '解けます': '溶けます',
    '党の本人': '当の本人',
    '時代の見分け方': '地雷の見分け方',
    '5000': '5選',
    '5選マジ': '5選\nマジ',
    'ノーとか': 'noteとか',
    'ライブとか': '',  # 削除
    '再生が取れる': '再生数を取る',
    '選んでるだけ': '踏んだだけ',
}

def load_whisper(json_path: str) -> Dict:
    """Whisper出力を読み込む"""
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def correct_text(text: str) -> str:
    """誤変換を修正"""
    for wrong, correct in CORRECTIONS.items():
        text = text.replace(wrong, correct)
    return text

def determine_style(text: str) -> str:
    """テキストの内容からスタイルを判定"""
    # 数字や箇条書き
    if text.startswith('・') or text.startswith('「'):
        return 'emphasis'

    # 疑問文
    if '？' in text or '?' in text:
        return 'question'

    # 強調ワード
    emphasis_keywords = ['注意', '重要', '危険', '絶対', '必ず', 'マジで', 'ヤバい', '地雷', '違います', '大損', '炎上', '結論']
    for keyword in emphasis_keywords:
        if keyword in text:
            return 'emphasis'

    # ネガティブ
    negative_keywords = ['ダメ', 'いけない', '無理', '失敗', 'ゼロ', '稼げない', '消える', '溶ける', '地獄', '消えていき']
    for keyword in negative_keywords:
        if keyword in text:
            return 'negative'

    return 'normal'

def extract_highlights(text: str) -> List[str]:
    """ハイライトすべき単語を抽出"""
    highlights = []

    # 数字+単位
    patterns = [
        r'\d+万円?',
        r'\d+[%％]',
        r'\d+[時間日週月年]',
        r'\d+[つ個人名選]',
    ]
    for pattern in patterns:
        matches = re.findall(pattern, text)
        highlights.extend(matches)

    # 強調ワード
    emphasis_words = ['AI', '副業', '地雷', '危険', '重要', '注意', '結論', 'ポイント', '大損', '100万']
    for word in emphasis_words:
        if word in text:
            highlights.append(word)

    return list(set(highlights))

def seconds_to_frames(seconds: float) -> int:
    """秒をフレームに変換"""
    return round(seconds * FPS)

def generate_subtitle_data(whisper_data: Dict) -> List[Dict]:
    """Whisperデータから字幕データを生成"""
    segments = whisper_data.get('segments', [])
    subtitles = []

    for i, seg in enumerate(segments):
        text = seg.get('text', '').strip()
        if not text:
            continue

        # 誤変換を修正
        text = correct_text(text)

        # タイミング
        start_time = seg.get('start', 0)
        end_time = seg.get('end', 0)

        start_frame = seconds_to_frames(start_time)
        end_frame = seconds_to_frames(end_time)

        # 最小表示時間を確保（15フレーム = 0.5秒）
        if end_frame - start_frame < 15:
            end_frame = start_frame + 15

        # スタイル判定
        style = determine_style(text)

        # ハイライト抽出
        highlights = extract_highlights(text)

        subtitle = {
            'id': f's{len(subtitles) + 1}',
            'text': text,
            'startFrame': start_frame,
            'endFrame': end_frame,
            'style': style
        }

        if highlights:
            subtitle['highlight'] = highlights

        subtitles.append(subtitle)

    return subtitles

def generate_typescript(subtitles: List[Dict]) -> str:
    """TypeScriptファイルを生成"""
    lines = [
        "import { SubtitleSegment } from './types';",
        "",
        "// Generated from Whisper (main-video-cut.mp4)",
        f"// FPS: {FPS}",
        f"// Total segments: {len(subtitles)}",
        "",
        "export const subtitleData: SubtitleSegment[] = ["
    ]

    for sub in subtitles:
        highlight_str = ""
        if 'highlight' in sub:
            highlight_str = f", highlight: {json.dumps(sub['highlight'], ensure_ascii=False)}"

        # エスケープ処理
        text = sub['text'].replace("'", "\\'").replace('\n', '\\n')

        lines.append(f"  {{ id: '{sub['id']}', text: '{text}', startFrame: {sub['startFrame']}, endFrame: {sub['endFrame']}, style: '{sub['style']}'{highlight_str} }},")

    lines.append("];")
    lines.append("")

    return "\n".join(lines)

def main():
    whisper_path = "/Applications/seminarbefore/transcripts/main-video-cut.json"
    output_path = "/Applications/seminarbefore/src/Subtitles/subtitleData.ts"

    print("Loading Whisper output...")
    whisper_data = load_whisper(whisper_path)
    print(f"  Segments: {len(whisper_data.get('segments', []))}")

    print("Generating subtitle data...")
    subtitles = generate_subtitle_data(whisper_data)
    print(f"  Generated: {len(subtitles)} subtitles")

    print("Generating TypeScript...")
    typescript = generate_typescript(subtitles)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(typescript)

    print(f"\nOutput: {output_path}")

    # 最初と最後の字幕を表示
    if subtitles:
        first = subtitles[0]
        last = subtitles[-1]
        print(f"First: {first['startFrame']/FPS:.2f}s - {first['text'][:30]}")
        print(f"Last: {last['startFrame']/FPS:.2f}s - {last['text'][:30]}")

if __name__ == "__main__":
    main()
