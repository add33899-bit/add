#!/usr/bin/env python3
"""
ジェットカット用字幕生成

台本（script.txt）+ Whisperワードタイムスタンプ → ジェットカット出力フレームにマッピング

使い方:
    python scripts/generate_subtitles_jetcut.py
"""

import json
import re
from pathlib import Path
from typing import List, Dict, Optional, Tuple

BASE = Path('/Applications/project-C')
SCRIPT_PATH = BASE / 'public' / '台本' / 'script.txt'
WHISPER_PATH = BASE / 'src' / 'transcripts' / 'whisper.json'
CUT_SEGMENTS_PATH = BASE / 'src' / 'cuts' / 'cut_segments.json'
OUTPUT_PATH = BASE / 'src' / 'Subtitles' / 'subtitleData.ts'

FPS = 30


def load_script() -> List[str]:
    """台本を読み込み"""
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    result = []
    for line in lines:
        cleaned = line.strip()
        # "→" プレフィックスを削除
        if cleaned.startswith('→'):
            cleaned = cleaned[1:].strip()
        if cleaned:
            result.append(cleaned)
    return result


def load_whisper_words() -> List[Dict]:
    """Whisperワードを読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for seg in data.get('segments', []):
        for w in seg.get('words', []):
            if 'start' in w and 'end' in w:
                words.append({
                    'word': w.get('word', ''),
                    'start': w['start'],
                    'end': w['end']
                })
    return words


def load_cut_segments() -> List[Dict]:
    """カットセグメントを読み込み"""
    with open(CUT_SEGMENTS_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get('segments', [])


def normalize_text(text: str) -> str:
    """テキストを正規化"""
    text = text.replace(' ', '').replace('　', '')
    text = re.sub(r'[、。！？,.!?\[\]【】「」『』・…\n]', '', text)
    return text


def find_word_timing(line: str, words: List[Dict], start_idx: int = 0) -> Optional[Tuple[float, float, int]]:
    """行に対応するワードタイミングを見つける"""
    normalized_line = normalize_text(line)
    if not normalized_line:
        return None

    line_chars = list(normalized_line)
    match_start_idx = None
    match_end_idx = None
    current_pos = 0

    for i in range(start_idx, len(words)):
        word = normalize_text(words[i]['word'])
        remaining = ''.join(line_chars[current_pos:])

        if remaining.startswith(word):
            if match_start_idx is None:
                match_start_idx = i
            match_end_idx = i
            current_pos += len(word)

            if current_pos >= len(line_chars):
                break

    if match_start_idx is not None and match_end_idx is not None:
        return (words[match_start_idx]['start'], words[match_end_idx]['end'], match_end_idx + 1)
    return None


def original_time_to_output_frame(time_sec: float, cut_segments: List[Dict]) -> Optional[int]:
    """
    元動画の秒数 → ジェットカット出力フレームに変換

    元動画の時刻がどのセグメントに含まれるかを探し、
    そのセグメント内でのオフセットを計算して出力フレームを返す
    """
    for seg in cut_segments:
        if seg['start'] <= time_sec < seg['end']:
            # このセグメント内にある
            offset_sec = time_sec - seg['start']
            output_frame = seg['outputStartFrame'] + int(offset_sec * FPS)
            return output_frame

    # カット区間に入っている（見つからない）場合
    # 最も近いセグメントの境界を返す
    for i, seg in enumerate(cut_segments):
        if time_sec < seg['start']:
            # このセグメントの前でカットされている
            return seg['outputStartFrame']

    # 最後のセグメントより後ろ
    if cut_segments:
        last = cut_segments[-1]
        return last['outputEndFrame']

    return None


def determine_style(text: str) -> str:
    """テキストからスタイルを判定"""
    # 【】タイトル
    if text.startswith('【') or '【' in text:
        return 'gold'

    # 警告・ネガティブ
    negative = ['大損', '溶ける', '失敗', '危険', '地雷', 'ダメ', '無理', '稼げない', '削られ', '怖い']
    for w in negative:
        if w in text:
            return 'red'

    # ポジティブ・強調
    positive = ['簡単', '放置', '完成', '稼げ', 'すごい', 'OK', 'おすすめ', '最短', '収入']
    for w in positive:
        if w in text:
            return 'gold'

    # 質問
    if '？' in text or '?' in text:
        return 'blue'

    # 数字強調
    if re.search(r'\d+[万円%]', text):
        return 'gold'

    return 'normal'


def extract_highlights(text: str) -> List[str]:
    """ハイライトワードを抽出"""
    highlights = []

    # 数字パターン
    patterns = [r'\d+万円?', r'\d+[%％]', r'\d+[つ個人選]']
    for p in patterns:
        highlights.extend(re.findall(p, text))

    # キーワード
    keywords = ['AI', '副業', '地雷', '危険', '重要', 'ポイント', '大損', '最短', 'おすすめ']
    for kw in keywords:
        if kw in text:
            highlights.append(kw)

    return list(set(highlights))


def generate_subtitles() -> List[Dict]:
    """字幕データを生成"""
    script_lines = load_script()
    words = load_whisper_words()
    cut_segments = load_cut_segments()

    print(f"台本行数: {len(script_lines)}")
    print(f"Whisperワード数: {len(words)}")
    print(f"カットセグメント数: {len(cut_segments)}")

    subtitles = []
    next_word_idx = 0

    for idx, line in enumerate(script_lines):
        # ワードタイミングを取得
        timing = find_word_timing(line, words, next_word_idx)

        if timing is None:
            print(f"⚠️ タイミング不明: {line[:30]}...")
            continue

        start_time, end_time, next_word_idx = timing

        # ジェットカット出力フレームに変換
        start_frame = original_time_to_output_frame(start_time, cut_segments)
        end_frame = original_time_to_output_frame(end_time, cut_segments)

        if start_frame is None or end_frame is None:
            print(f"⚠️ フレーム変換失敗: {line[:30]}...")
            continue

        # 最小表示時間確保（15フレーム = 0.5秒）
        if end_frame <= start_frame:
            end_frame = start_frame + 15
        elif end_frame - start_frame < 15:
            end_frame = start_frame + 15

        style = determine_style(line)
        highlights = extract_highlights(line)

        subtitle = {
            'id': f's{idx + 1}',
            'text': line,
            'startFrame': start_frame,
            'endFrame': end_frame,
            'style': style,
        }
        if highlights:
            subtitle['highlight'] = highlights

        subtitles.append(subtitle)

    return subtitles


def generate_typescript(subtitles: List[Dict]) -> str:
    """TypeScriptファイルを生成"""
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        f"// ジェットカット用字幕データ",
        f"// 自動生成: {len(subtitles)}セグメント",
        f"// FPS: {FPS}",
        "",
        "export const subtitleData: SubtitleSegment[] = ["
    ]

    for sub in subtitles:
        text = sub['text'].replace("'", "\\'").replace('"', '\\"')
        highlight_str = ""
        if 'highlight' in sub and sub['highlight']:
            hl = json.dumps(sub['highlight'], ensure_ascii=False)
            highlight_str = f", highlight: {hl}"

        lines.append(f"  {{")
        lines.append(f"    id: '{sub['id']}',")
        lines.append(f"    text: \"{text}\",")
        lines.append(f"    startFrame: {sub['startFrame']},")
        lines.append(f"    endFrame: {sub['endFrame']},")
        lines.append(f"    style: \"{sub['style']}\"{highlight_str},")
        lines.append(f"  }},")

    lines.append("];")
    lines.append("")

    return "\n".join(lines)


def main():
    print("=" * 60)
    print("ジェットカット用字幕生成")
    print("=" * 60)

    subtitles = generate_subtitles()

    print(f"\n生成された字幕: {len(subtitles)}個")

    if subtitles:
        first = subtitles[0]
        last = subtitles[-1]
        print(f"最初: {first['startFrame']/FPS:.2f}s - {first['text'][:30]}...")
        print(f"最後: {last['startFrame']/FPS:.2f}s - {last['text'][:30]}...")

    # TypeScript生成
    ts_content = generate_typescript(subtitles)

    # バックアップ
    if OUTPUT_PATH.exists():
        backup = str(OUTPUT_PATH) + '.bak'
        OUTPUT_PATH.rename(backup)
        print(f"\nバックアップ: {backup}")

    # 書き込み
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        f.write(ts_content)

    print(f"出力: {OUTPUT_PATH}")
    print("\n完了!")


if __name__ == '__main__':
    main()
