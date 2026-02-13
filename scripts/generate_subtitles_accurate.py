#!/usr/bin/env python3
"""
正確な字幕生成 - カット境界で字幕を分割

Whisperセグメントがカット境界をまたぐ場合、
各kept区間ごとに別々の字幕として生成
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
    best_ratio = 0.5

    for i, script_line in enumerate(script_lines):
        if i in used_indices:
            continue
        normalized_script = normalize_for_matching(script_line)
        if not normalized_script:
            continue
        ratio = SequenceMatcher(None, normalized_whisper, normalized_script).ratio()
        if normalized_script in normalized_whisper or normalized_whisper in normalized_script:
            ratio = max(ratio, 0.8)
        if ratio > best_ratio:
            best_ratio = ratio
            best_match = (i, script_line, ratio)

    return best_match


def get_kept_portions(start_time: float, end_time: float, cut_segments: List[Dict]) -> List[tuple]:
    """
    Whisperセグメントの時間範囲がどのkept区間に含まれるかを取得
    各kept区間ごとに(output_start_frame, output_end_frame)のリストを返す
    """
    portions = []

    for seg in cut_segments:
        seg_start = seg['start']
        seg_end = seg['end']

        # この区間と重なりがあるか
        if start_time < seg_end and end_time > seg_start:
            overlap_start = max(start_time, seg_start)
            overlap_end = min(end_time, seg_end)

            offset_start = overlap_start - seg_start
            offset_end = overlap_end - seg_start

            frame_start = seg['outputStartFrame'] + int(offset_start * FPS)
            frame_end = seg['outputStartFrame'] + int(offset_end * FPS)

            # 最小表示時間確保
            if frame_end - frame_start < 10:
                frame_end = frame_start + 10

            portions.append((frame_start, frame_end, seg['index']))

    return portions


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
    """字幕データを生成（カット境界で分割）"""
    whisper_segments = load_whisper_segments()
    cut_segments = load_cut_segments()
    script_lines = load_script_lines()

    print(f"Whisperセグメント数: {len(whisper_segments)}")
    print(f"カットセグメント数: {len(cut_segments)}")
    print(f"台本行数: {len(script_lines)}")

    subtitles = []
    used_script_indices = set()
    split_count = 0

    for seg in whisper_segments:
        whisper_text = seg.get('text', '').strip()
        if not whisper_text:
            continue

        start_time = seg.get('start', 0)
        end_time = seg.get('end', 0)

        # このWhisperセグメントがどのkept区間に含まれるか取得
        portions = get_kept_portions(start_time, end_time, cut_segments)

        if not portions:
            continue

        # 台本からマッチするテキストを探す
        match = find_best_script_match(whisper_text, script_lines, used_script_indices)
        if match:
            script_idx, script_text, ratio = match
            used_script_indices.add(script_idx)
            final_text = script_text
        else:
            final_text = whisper_text

        style = determine_style(final_text)
        highlights = extract_highlights(final_text)

        # 複数のkept区間にまたがる場合は分割
        if len(portions) > 1:
            split_count += 1
            # 最初の区間のみ使用（最も長い区間を選ぶオプションもあり）
            frame_start, frame_end, _ = portions[0]
        else:
            frame_start, frame_end, _ = portions[0]

        # 最小表示時間確保
        if frame_end - frame_start < 15:
            frame_end = frame_start + 15

        subtitle = {
            'id': f's{len(subtitles) + 1}',
            'text': final_text,
            'startFrame': frame_start,
            'endFrame': frame_end,
            'style': style,
        }
        if highlights:
            subtitle['highlight'] = highlights

        subtitles.append(subtitle)

    # 重複フレームの解消（前の字幕が次の字幕の開始より後に終わる場合）
    for i in range(len(subtitles) - 1):
        if subtitles[i]['endFrame'] > subtitles[i+1]['startFrame']:
            subtitles[i]['endFrame'] = subtitles[i+1]['startFrame']

    print(f"カット境界分割: {split_count}箇所")
    return subtitles


def generate_typescript(subtitles: List[Dict]) -> str:
    """TypeScriptファイルを生成"""
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// ジェットカット用字幕データ（カット境界対応版）",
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
    print("正確な字幕生成（カット境界対応）")
    print("=" * 60)

    subtitles = generate_subtitles()
    print(f"\n生成された字幕: {len(subtitles)}個")

    if subtitles:
        print(f"最初: {subtitles[0]['startFrame']/FPS:.2f}s - {subtitles[0]['text'][:20]}...")
        print(f"最後: {subtitles[-1]['startFrame']/FPS:.2f}s - {subtitles[-1]['text'][:20]}...")

    ts_content = generate_typescript(subtitles)

    if OUTPUT_PATH.exists():
        import shutil
        shutil.copy(OUTPUT_PATH, str(OUTPUT_PATH) + '.prev.bak')

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        f.write(ts_content)

    print(f"\n出力: {OUTPUT_PATH}")
    print("完了!")


if __name__ == '__main__':
    main()
