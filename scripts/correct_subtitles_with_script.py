#!/usr/bin/env python3
"""
台本を使ってWhisper字幕の誤変換を修正

Whisperの字幕タイミングを保持しつつ、テキストを台本で補正
"""

import json
import re
from pathlib import Path
from typing import List, Dict, Optional
from difflib import SequenceMatcher

BASE = Path('/Applications/project-C')
SCRIPT_PATH = BASE / 'public' / '台本' / 'script.txt'
WHISPER_PATH = BASE / 'src' / 'transcripts' / 'whisper.json'
CUT_SEGMENTS_PATH = BASE / 'src' / 'cuts' / 'cut_segments.json'
OUTPUT_PATH = BASE / 'src' / 'Subtitles' / 'subtitleData.ts'

FPS = 30


def load_script_lines() -> List[str]:
    """台本を読み込み"""
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    result = []
    for line in lines:
        cleaned = line.strip()
        if cleaned.startswith('→'):
            cleaned = cleaned[1:].strip()
        if cleaned:
            result.append(cleaned)
    return result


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


def normalize_for_matching(text: str) -> str:
    """マッチング用にテキストを正規化"""
    text = text.replace(' ', '').replace('　', '')
    text = re.sub(r'[、。！？,.!?\[\]【】「」『』・…\n]', '', text)
    # よくある誤変換を正規化
    text = text.replace('服業', '副業')
    text = text.replace('オススメ', 'おすすめ')
    text = text.replace('戦', '選')
    text = text.replace('集入', '収入')
    text = text.replace('工座', '口座')
    return text.lower()


def find_best_script_match(whisper_text: str, script_lines: List[str], used_indices: set) -> Optional[tuple]:
    """Whisperテキストに最もマッチする台本行を見つける"""
    normalized_whisper = normalize_for_matching(whisper_text)
    if not normalized_whisper:
        return None

    best_match = None
    best_ratio = 0.6  # 最低マッチ率

    for i, script_line in enumerate(script_lines):
        if i in used_indices:
            continue

        normalized_script = normalize_for_matching(script_line)
        if not normalized_script:
            continue

        # 類似度を計算
        ratio = SequenceMatcher(None, normalized_whisper, normalized_script).ratio()

        # 部分一致も考慮
        if normalized_script in normalized_whisper or normalized_whisper in normalized_script:
            ratio = max(ratio, 0.85)

        if ratio > best_ratio:
            best_ratio = ratio
            best_match = (i, script_line, ratio)

    return best_match


def find_output_range(start_time: float, end_time: float, cut_segments: List[Dict]) -> Optional[tuple]:
    """元動画の時間範囲 → 出力フレーム範囲を取得"""
    start_frame = None
    end_frame = None

    for seg in cut_segments:
        seg_start = seg['start']
        seg_end = seg['end']

        if start_time < seg_end and end_time > seg_start:
            overlap_start = max(start_time, seg_start)
            overlap_end = min(end_time, seg_end)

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
    if '【' in text or '】' in text:
        return 'gold'

    negative = ['大損', '溶ける', '失敗', '危険', '地雷', 'ダメ', '無理', '稼げない', '削られ', '怖い', '損']
    for w in negative:
        if w in text:
            return 'red'

    positive = ['簡単', '放置', '完成', '稼げ', 'すごい', 'OK', 'おすすめ', '最短', '収入', '重要']
    for w in positive:
        if w in text:
            return 'gold'

    if '？' in text or '?' in text:
        return 'blue'

    if re.search(r'\d+[万円%]', text):
        return 'gold'

    return 'normal'


def extract_highlights(text: str) -> List[str]:
    """ハイライトワードを抽出"""
    highlights = []

    patterns = [r'\d+万円?', r'\d+[%％]', r'\d+[つ個人選]']
    for p in patterns:
        highlights.extend(re.findall(p, text))

    keywords = ['AI', '副業', '地雷', '危険', '重要', 'ポイント', '大損', '最短', 'おすすめ']
    for kw in keywords:
        if kw in text:
            highlights.append(kw)

    return list(set(highlights))


def generate_subtitles() -> List[Dict]:
    """字幕データを生成（台本で補正）"""
    whisper_segments = load_whisper_segments()
    cut_segments = load_cut_segments()
    script_lines = load_script_lines()

    print(f"Whisperセグメント数: {len(whisper_segments)}")
    print(f"カットセグメント数: {len(cut_segments)}")
    print(f"台本行数: {len(script_lines)}")

    subtitles = []
    skipped = 0
    corrected = 0
    used_script_indices = set()

    for idx, seg in enumerate(whisper_segments):
        whisper_text = seg.get('text', '').strip()
        if not whisper_text:
            continue

        start_time = seg.get('start', 0)
        end_time = seg.get('end', 0)

        frame_range = find_output_range(start_time, end_time, cut_segments)

        if frame_range is None:
            skipped += 1
            continue

        start_frame, end_frame = frame_range

        if end_frame <= start_frame:
            end_frame = start_frame + 15
        elif end_frame - start_frame < 15:
            end_frame = start_frame + 15

        # 台本からマッチするテキストを探す
        match = find_best_script_match(whisper_text, script_lines, used_script_indices)

        if match:
            script_idx, script_text, ratio = match
            used_script_indices.add(script_idx)
            final_text = script_text
            corrected += 1
        else:
            final_text = whisper_text

        style = determine_style(final_text)
        highlights = extract_highlights(final_text)

        subtitle = {
            'id': f's{len(subtitles) + 1}',
            'text': final_text,
            'startFrame': start_frame,
            'endFrame': end_frame,
            'style': style,
        }
        if highlights:
            subtitle['highlight'] = highlights

        subtitles.append(subtitle)

    print(f"スキップ（カット区間内）: {skipped}")
    print(f"台本で補正: {corrected}/{len(subtitles)}")
    return subtitles


def generate_typescript(subtitles: List[Dict]) -> str:
    """TypeScriptファイルを生成"""
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        f"// ジェットカット用字幕データ（台本補正版）",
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
    print("台本補正版 字幕生成")
    print("=" * 60)

    subtitles = generate_subtitles()

    print(f"\n生成された字幕: {len(subtitles)}個")

    if subtitles:
        first = subtitles[0]
        last = subtitles[-1]
        print(f"最初: {first['startFrame']/FPS:.2f}s - {first['text'][:30]}...")
        print(f"最後: {last['startFrame']/FPS:.2f}s - {last['text'][:30]}...")

    ts_content = generate_typescript(subtitles)

    if OUTPUT_PATH.exists():
        backup = str(OUTPUT_PATH) + '.corrected.bak'
        import shutil
        shutil.copy(OUTPUT_PATH, backup)
        print(f"\nバックアップ: {backup}")

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        f.write(ts_content)

    print(f"出力: {OUTPUT_PATH}")
    print("\n完了!")


if __name__ == '__main__':
    main()
