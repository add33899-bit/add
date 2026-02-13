#!/usr/bin/env python3
"""
Whisperセグメントから直接字幕を生成

Whisper JSONのセグメント → ジェットカット出力フレームにマッピング
台本マッチング不要の直接変換アプローチ
"""

import json
import re
from pathlib import Path
from typing import List, Dict, Optional

BASE = Path('/Applications/project-C')
WHISPER_PATH = BASE / 'src' / 'transcripts' / 'whisper.json'
CUT_SEGMENTS_PATH = BASE / 'src' / 'cuts' / 'cut_segments.json'
OUTPUT_PATH = BASE / 'src' / 'Subtitles' / 'subtitleData.ts'

FPS = 30


def load_whisper_segments() -> List[Dict]:
    """Whisperセグメントを読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get('segments', [])


def load_cut_segments() -> List[Dict]:
    """カットセグメントを読み込み"""
    with open(CUT_SEGMENTS_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get('segments', [])


def original_time_to_output_frame(time_sec: float, cut_segments: List[Dict]) -> Optional[int]:
    """
    元動画の秒数 → ジェットカット出力フレームに変換

    カットされた区間に入っている場合はNoneを返す
    """
    for seg in cut_segments:
        if seg['start'] <= time_sec <= seg['end']:
            # このセグメント内にある
            offset_sec = time_sec - seg['start']
            output_frame = seg['outputStartFrame'] + int(offset_sec * FPS)
            return output_frame

    # カット区間に入っている（見つからない）
    return None


def find_output_range(start_time: float, end_time: float, cut_segments: List[Dict]) -> Optional[tuple]:
    """
    元動画の時間範囲 → 出力フレーム範囲を取得

    カット区間をまたぐ場合は、保持されている部分のみを返す
    """
    start_frame = None
    end_frame = None

    for seg in cut_segments:
        seg_start = seg['start']
        seg_end = seg['end']

        # このセグメントと重なっているか確認
        if start_time < seg_end and end_time > seg_start:
            # 重なっている部分を計算
            overlap_start = max(start_time, seg_start)
            overlap_end = min(end_time, seg_end)

            # 出力フレームに変換
            offset_start = overlap_start - seg_start
            offset_end = overlap_end - seg_start

            frame_start = seg['outputStartFrame'] + int(offset_start * FPS)
            frame_end = seg['outputStartFrame'] + int(offset_end * FPS)

            if start_frame is None or frame_start < start_frame:
                start_frame = frame_start
            if end_frame is None or frame_end > end_frame:
                end_frame = frame_end

    if start_frame is not None and end_frame is not None:
        return (start_frame, end_frame)
    return None


def determine_style(text: str) -> str:
    """テキストからスタイルを判定"""
    # 【】タイトル
    if '【' in text or '】' in text:
        return 'gold'

    # 警告・ネガティブ
    negative = ['大損', '溶ける', '失敗', '危険', '地雷', 'ダメ', '無理', '稼げない', '削られ', '怖い', '損']
    for w in negative:
        if w in text:
            return 'red'

    # ポジティブ・強調
    positive = ['簡単', '放置', '完成', '稼げ', 'すごい', 'OK', 'おすすめ', 'オススメ', '最短', '収入', '重要']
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
    keywords = ['AI', '副業', '地雷', '危険', '重要', 'ポイント', '大損', '最短', 'おすすめ', 'オススメ']
    for kw in keywords:
        if kw in text:
            highlights.append(kw)

    return list(set(highlights))


def generate_subtitles() -> List[Dict]:
    """字幕データを生成"""
    whisper_segments = load_whisper_segments()
    cut_segments = load_cut_segments()

    print(f"Whisperセグメント数: {len(whisper_segments)}")
    print(f"カットセグメント数: {len(cut_segments)}")

    subtitles = []
    skipped = 0

    for idx, seg in enumerate(whisper_segments):
        text = seg.get('text', '').strip()
        if not text:
            continue

        start_time = seg.get('start', 0)
        end_time = seg.get('end', 0)

        # 出力フレーム範囲を取得
        frame_range = find_output_range(start_time, end_time, cut_segments)

        if frame_range is None:
            skipped += 1
            continue

        start_frame, end_frame = frame_range

        # 最小表示時間確保（15フレーム = 0.5秒）
        if end_frame <= start_frame:
            end_frame = start_frame + 15
        elif end_frame - start_frame < 15:
            end_frame = start_frame + 15

        style = determine_style(text)
        highlights = extract_highlights(text)

        subtitle = {
            'id': f's{len(subtitles) + 1}',
            'text': text,
            'startFrame': start_frame,
            'endFrame': end_frame,
            'style': style,
        }
        if highlights:
            subtitle['highlight'] = highlights

        subtitles.append(subtitle)

    print(f"スキップ（カット区間内）: {skipped}")
    return subtitles


def generate_typescript(subtitles: List[Dict]) -> str:
    """TypeScriptファイルを生成"""
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        f"// ジェットカット用字幕データ（Whisper直接変換）",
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
    print("Whisperセグメントから字幕生成")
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
        backup = str(OUTPUT_PATH) + '.whisper.bak'
        import shutil
        shutil.copy(OUTPUT_PATH, backup)
        print(f"\nバックアップ: {backup}")

    # 書き込み
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        f.write(ts_content)

    print(f"出力: {OUTPUT_PATH}")
    print("\n完了!")


if __name__ == '__main__':
    main()
