#!/usr/bin/env python3
"""
台本（script.txt）とWhisperの結果を照合して字幕データを生成

台本の改行をそのまま字幕の区切りとして使用し、
Whisperのタイムスタンプでタイミングを決定する
"""

import json
import re
from typing import List, Dict, Tuple
from difflib import SequenceMatcher

FPS = 30

def load_script(script_path: str) -> List[str]:
    """台本を読み込み、空行でない行をリストで返す"""
    with open(script_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    # 空行を除去し、各行をトリム
    result = []
    for line in lines:
        line = line.strip()
        if line and not line.startswith('【'):  # セクションタイトルは除外
            result.append(line)
    return result

def load_whisper(json_path: str) -> Dict:
    """Whisper出力を読み込む"""
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def normalize_text(text: str) -> str:
    """比較用にテキストを正規化"""
    # 句読点、空白、記号を除去
    text = re.sub(r'[、。！？!?・\s　]', '', text)
    # 全角→半角数字
    text = text.translate(str.maketrans('０１２３４５６７８９', '0123456789'))
    return text.lower()

def find_matching_segment(script_line: str, segments: List[Dict], used_indices: set) -> Tuple[int, Dict]:
    """台本の行に最もマッチするWhisperセグメントを見つける"""
    normalized_script = normalize_text(script_line)

    best_match = None
    best_score = 0
    best_idx = -1

    for idx, seg in enumerate(segments):
        if idx in used_indices:
            continue

        normalized_seg = normalize_text(seg['text'])

        # 類似度を計算
        score = SequenceMatcher(None, normalized_script, normalized_seg).ratio()

        # 部分一致も考慮
        if normalized_script in normalized_seg or normalized_seg in normalized_script:
            score += 0.3

        if score > best_score:
            best_score = score
            best_match = seg
            best_idx = idx

    return best_idx, best_match

def determine_style(text: str) -> str:
    """テキストの内容からスタイルを判定"""
    # 数字や箇条書き
    if re.match(r'^[①②③④⑤⑥⑦⑧⑨⑩・]', text) or re.match(r'^[1-9][0-9]*[.、]', text):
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
    negative_keywords = ['ダメ', 'いけない', '無理', '失敗', 'ゼロ', '稼げない', '消える', '溶ける', '地獄']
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

def generate_subtitle_data(script_lines: List[str], whisper_data: Dict) -> List[Dict]:
    """台本とWhisperデータから字幕データを生成"""
    segments = whisper_data.get('segments', [])
    subtitles = []
    used_indices = set()
    current_seg_idx = 0

    for i, line in enumerate(script_lines):
        # 最もマッチするセグメントを見つける
        seg_idx, seg = find_matching_segment(line, segments, used_indices)

        if seg is None:
            # マッチしない場合は次のセグメントを使用
            while current_seg_idx in used_indices and current_seg_idx < len(segments):
                current_seg_idx += 1
            if current_seg_idx < len(segments):
                seg = segments[current_seg_idx]
                seg_idx = current_seg_idx
            else:
                continue

        used_indices.add(seg_idx)

        # 台本のテキストを使用（Whisperの誤変換を修正）
        text = line

        # タイミングはWhisperから取得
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
            'id': f's{i + 1}',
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
        "// Generated from script.txt with Whisper timestamps",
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
    script_path = "/Applications/seminarbefore/public/script.txt"
    whisper_path = "/Applications/seminarbefore/transcripts/main-video-cut.json"
    output_path = "/Applications/seminarbefore/src/Subtitles/subtitleData.ts"

    print("Loading script...")
    script_lines = load_script(script_path)
    print(f"  Lines: {len(script_lines)}")

    print("Loading Whisper output...")
    whisper_data = load_whisper(whisper_path)
    print(f"  Segments: {len(whisper_data.get('segments', []))}")

    print("Generating subtitle data...")
    subtitles = generate_subtitle_data(script_lines, whisper_data)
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
