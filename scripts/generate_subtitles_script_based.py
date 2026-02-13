#!/usr/bin/env python3
"""
台本ベース字幕生成

台本の各行をWhisperタイムスタンプにマッピング
台本のテキストを優先的に使用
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
MIN_FRAMES = 15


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


def load_whisper_words() -> List[Dict]:
    """Whisperワードを読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    words = []
    for seg in data.get('segments', []):
        for w in seg.get('words', []):
            if 'start' in w and 'end' in w:
                words.append({
                    'word': w['word'],
                    'start': w['start'],
                    'end': w['end']
                })
    return words


def load_cut_segments() -> List[Dict]:
    """カットセグメントを読み込み"""
    with open(CUT_SEGMENTS_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get('segments', [])


def normalize(text: str) -> str:
    """正規化（比較用）"""
    text = text.replace(' ', '').replace('　', '')
    text = re.sub(r'[、。！？,.!?\[\]【】「」『』・…\n]', '', text)
    # Whisperの誤変換を正規化
    replacements = {
        '服業': '副業', 'オススメ': 'おすすめ', '戦': '選',
        '集入': '収入', '工座': '口座', 'ススメ': 'すすめ',
        '総': 'そう', 'さ': 'そん'  # 知らないとさ → 知らないと損
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text.lower()


def find_timing_for_script_line(script_line: str, words: List[Dict], start_idx: int) -> Optional[Tuple[float, float, int]]:
    """
    台本行に対応するWhisperワードのタイミングを見つける
    """
    norm_script = normalize(script_line)
    if not norm_script:
        return None
    
    # ワードを連結して台本行を探す
    for i in range(start_idx, len(words)):
        accumulated = ""
        start_time = words[i]['start']
        end_time = words[i]['end']
        last_idx = i
        
        for j in range(i, min(i + 50, len(words))):  # 最大50ワード先まで
            word_norm = normalize(words[j]['word'])
            accumulated += word_norm
            end_time = words[j]['end']
            last_idx = j
            
            # 完全一致
            if accumulated == norm_script:
                return (start_time, end_time, last_idx + 1)
            
            # 台本が含まれている
            if norm_script in accumulated:
                return (start_time, end_time, last_idx + 1)
            
            # 蓄積が台本より長くなったら次へ
            if len(accumulated) > len(norm_script) * 1.5:
                break
    
    return None


def get_output_frame_range(start_time: float, end_time: float, cuts: List[Dict]) -> Optional[Tuple[int, int]]:
    """元動画の時間範囲を出力フレーム範囲に変換"""
    best_start = None
    best_end = None
    
    for seg in cuts:
        if start_time < seg['end'] and end_time > seg['start']:
            overlap_start = max(start_time, seg['start'])
            overlap_end = min(end_time, seg['end'])
            
            offset_s = overlap_start - seg['start']
            offset_e = overlap_end - seg['start']
            
            frame_s = seg['outputStartFrame'] + int(offset_s * FPS)
            frame_e = seg['outputStartFrame'] + int(offset_e * FPS)
            
            if best_start is None or frame_s < best_start:
                best_start = frame_s
            if best_end is None or frame_e > best_end:
                best_end = frame_e
    
    if best_start is not None and best_end is not None:
        return (best_start, best_end)
    return None


def determine_style(text: str) -> str:
    if '【' in text or '】' in text:
        return 'gold'
    for w in ['大損', '失敗', '危険', '地雷', 'ダメ', '無理', '稼げない', '削られ', '怖い', '損']:
        if w in text:
            return 'red'
    for w in ['簡単', '放置', '完成', '稼げ', 'すごい', 'OK', 'おすすめ', '最短', '収入', '重要']:
        if w in text:
            return 'gold'
    if '？' in text or '?' in text:
        return 'blue'
    if re.search(r'\d+[万円%]', text):
        return 'gold'
    return 'normal'


def extract_highlights(text: str) -> List[str]:
    hl = []
    for p in [r'\d+万円?', r'\d+[%％]', r'\d+[つ個人選]']:
        hl.extend(re.findall(p, text))
    for kw in ['AI', '副業', '地雷', '危険', '重要', 'ポイント', '大損', '最短', 'おすすめ']:
        if kw in text:
            hl.append(kw)
    return list(set(hl))


def generate_subtitles() -> List[Dict]:
    """台本ベースで字幕を生成"""
    script_lines = load_script_lines()
    words = load_whisper_words()
    cuts = load_cut_segments()
    
    print(f"台本行数: {len(script_lines)}")
    print(f"Whisperワード数: {len(words)}")
    print(f"カットセグメント数: {len(cuts)}")
    
    subs = []
    word_idx = 0
    matched = 0
    skipped = 0
    
    for line in script_lines:
        # タイミングを探す
        timing = find_timing_for_script_line(line, words, word_idx)
        
        if timing is None:
            skipped += 1
            continue
        
        start_time, end_time, next_idx = timing
        word_idx = next_idx
        matched += 1
        
        # 出力フレームに変換
        frame_range = get_output_frame_range(start_time, end_time, cuts)
        if frame_range is None:
            skipped += 1
            continue
        
        frame_s, frame_e = frame_range
        if frame_e - frame_s < MIN_FRAMES:
            frame_e = frame_s + MIN_FRAMES
        
        style = determine_style(line)
        hl = extract_highlights(line)
        
        sub = {
            'id': f's{len(subs)+1}',
            'text': line,  # 台本のテキストをそのまま使用
            'startFrame': frame_s,
            'endFrame': frame_e,
            'style': style,
        }
        if hl:
            sub['highlight'] = hl
        subs.append(sub)
    
    print(f"マッチ成功: {matched}")
    print(f"スキップ: {skipped}")
    
    # ソートと重複解消
    subs.sort(key=lambda x: x['startFrame'])
    for i in range(len(subs)-1):
        if subs[i]['endFrame'] > subs[i+1]['startFrame']:
            subs[i]['endFrame'] = subs[i+1]['startFrame']
    
    # ID振り直し
    for i, s in enumerate(subs):
        s['id'] = f's{i+1}'
    
    return subs


def generate_ts(subs: List[Dict]) -> str:
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// 台本ベース字幕データ",
        f"// 自動生成: {len(subs)}セグメント",
        f"// FPS: {FPS}",
        "",
        "export const subtitleData: SubtitleSegment[] = ["
    ]
    
    for s in subs:
        text = s['text'].replace('\\', '\\\\').replace('"', '\\"')
        hl_str = ""
        if s.get('highlight'):
            hl_str = f", highlight: {json.dumps(s['highlight'], ensure_ascii=False)}"
        
        lines.extend([
            "  {",
            f"    id: '{s['id']}',",
            f'    text: "{text}",',
            f"    startFrame: {s['startFrame']},",
            f"    endFrame: {s['endFrame']},",
            f'    style: "{s["style"]}"{hl_str},',
            "  },"
        ])
    
    lines.extend(["];", ""])
    return "\n".join(lines)


def main():
    print("=" * 60)
    print("台本ベース字幕生成")
    print("=" * 60)
    
    subs = generate_subtitles()
    print(f"\n生成: {len(subs)}個")
    
    if subs:
        print(f"最初: {subs[0]['text'][:25]}")
        print(f"最後: {subs[-1]['text'][:25]}")
    
    content = generate_ts(subs)
    
    if OUTPUT_PATH.exists():
        import shutil
        shutil.copy(OUTPUT_PATH, str(OUTPUT_PATH) + '.script.bak')
    
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        f.write(content)
    
    print(f"\n出力: {OUTPUT_PATH}")
    print("完了!")


if __name__ == '__main__':
    main()
