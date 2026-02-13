#!/usr/bin/env python3
"""
Sync script lines with Whisper word-level timestamps.

Strategy:
1. Read script lines and Whisper segments with word timestamps
2. Match script lines to Whisper segments using sequence matching
3. Use word timestamps to assign precise timing to each script line
4. Output both sentences.json and subtitleData.ts

Key improvements:
- Use word-level timestamps for accuracy
- Normalize both script and Whisper text
- Implement proper gap handling
- Split long subtitles (>16 chars)
"""

import json
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import List, Dict, Tuple, Optional
import sys

# Configuration
FPS = 30
MIN_DISPLAY_TIME = 0.3  # seconds
MAX_DISPLAY_TIME = 2.5  # seconds
SUBTITLE_GAP = 0.1  # minimum gap between subtitles
MAX_CHARS_PER_LINE = 16

# Keyword lists for styling
KEYWORDS = {
    'warning': [
        '注意', '危険', '失敗', '地雷', 'ダメ', 'やめ', 'NG', '大損', '溶け', '地獄',
        '撃沈', '消え', '怖い', '最悪', '疲労', '無理', '苦行', 'アウト', '禁止', '注意点'
    ],
    'gold': [
        '万円', '稼げ', '稼ぐ', '稼い', '収入', '報酬', '単価', '売れ', '受注', 'リピート',
        '安定', '実績', '評価', '納品', '案件', '出品', '依頼', '時給'
    ],
    'success': [
        '簡単', '放置', 'すごい', '需要', '分かり', '守る', '大丈夫', 'おすすめ', '最強', '成功',
        'ウマ', 'チャンス', '喜ば', 'だけ', 'できる', '終わります', 'OK', '動ける', '使える', '作れ'
    ],
    'emphasis': [
        '結論', '質問', '重要', 'ハッキリ', '違います', 'ポイント', 'まとめ', 'コツ', '秘訣', 'ステップ',
        '【', 'やり方', '手順', '理由', '条件', '大事'
    ]
}

HIGHLIGHT_KEYWORDS = [
    'Canva', 'AI', 'SNS', 'ChatGPT', 'ココナラ', 'note', 'PNG', 'Illustrator',
    'クラウドワークス', 'ランサーズ', 'ハローワーク', 'ママワークス'
]

# Normalization map
NORMALIZE_MAP = [
    # Multi-character patterns (apply first)
    ('キャンバー', 'canva'),
    ('キャンバ', 'canva'),
    ('キャンヴァ', 'canva'),
    ('手風間', 'しゅふうま'),
    ('主婦馬', 'しゅふうま'),
    ('主婦ウマ', 'しゅふうま'),
    ('チャットgpt', 'chatgpt'),
    ('ココナラ', 'ここなら'),
    ('こことなら', 'ここなら'),

    # Number patterns
    ('一つ目', '1つめ'),
    ('二つ目', '2つめ'),
    ('1つ目', '1つめ'),
    ('2つ目', '2つめ'),
    ('一つは', '1つは'),
    ('二つは', '2つは'),

    # Synonyms
    ('速勤', 'そっきん'),
    ('即金', 'そっきん'),
    ('背景10日', '背景とうか'),
    ('背景透過', '背景とうか'),

    # Reading variations
    ('上手い', 'うまい'),
    ('ウマい', 'うまい'),
    ('馬い', 'うまい'),
]

def normalize(text: str) -> str:
    """Normalize text for matching."""
    result = text.lower()
    # Remove punctuation and spaces
    result = re.sub(r'[「」『』【】（）()、。！？!?.,\s　]', '', result)
    # Apply normalization map
    for wrong, correct in NORMALIZE_MAP:
        result = result.replace(wrong.lower(), correct)
    return result

def load_script(path: str) -> List[str]:
    """Load script lines, filter empty lines."""
    with open(path, 'r', encoding='utf-8') as f:
        lines = [line.rstrip('\n') for line in f.readlines()]
    return [line for line in lines if line.strip()]

def load_whisper(path: str) -> Dict:
    """Load Whisper JSON with segments and word timestamps."""
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def extract_whisper_text(whisper_data: Dict) -> str:
    """Extract full Whisper text by concatenating all segments."""
    return ' '.join(seg['text'] for seg in whisper_data['segments'])

def find_word_timing(whisper_data: Dict, start_char: int, end_char: int) -> Tuple[float, float]:
    """
    Find word timing for a character range in Whisper text.

    Returns (start_time, end_time) for the character range.
    """
    segments = whisper_data['segments']
    text_pos = 0
    start_time = None
    end_time = None

    for seg in segments:
        seg_start = text_pos
        seg_text = seg['text'] + ' '  # Add space between segments
        seg_end = seg_start + len(seg_text)

        # Check if this segment contains any part of our target range
        if seg_end > start_char and seg_start < end_char:
            words = seg['words']
            word_pos = seg_start

            for word in words:
                word_len = len(word['word'])
                word_start = word_pos
                word_end = word_pos + word_len

                # Check if this word overlaps with our target range
                if word_end > start_char and word_start < end_char:
                    if start_time is None:
                        start_time = word['start']
                    end_time = word['end']

                word_pos = word_end

        text_pos = seg_end

    # Fallback to average speech rate if exact match fails
    if start_time is None:
        # Assume 8 chars per second
        start_time = start_char / 8.0
        end_time = end_char / 8.0

    return (start_time or 0.0, end_time or start_time or 0.0)

def match_script_to_whisper(script_lines: List[str], whisper_data: Dict) -> List[Dict]:
    """
    Match script lines to Whisper segments.

    Returns list of dicts with:
    {
        'id': line_num,
        'text': script_line,
        'start': time_in_seconds,
        'end': time_in_seconds,
        'matched': bool
    }
    """
    whisper_text = extract_whisper_text(whisper_data)
    normalized_whisper = normalize(whisper_text)

    results = []
    whisper_pos = 0  # Position in normalized Whisper text

    for line_id, script_line in enumerate(script_lines, 1):
        normalized_line = normalize(script_line)

        # Try to find this line in Whisper text
        match_pos = normalized_whisper.find(normalized_line, whisper_pos)

        if match_pos >= 0:
            # Found exact match
            whisper_pos = match_pos + len(normalized_line)

            # Get timing from word-level timestamps
            start_time, end_time = find_word_timing(whisper_data, match_pos, whisper_pos)

            results.append({
                'id': line_id,
                'text': script_line,
                'start': start_time,
                'end': end_time,
                'matched': True
            })
        else:
            # Try fuzzy matching
            best_match_ratio = 0.0
            best_pos = whisper_pos
            best_len = len(normalized_line)

            # Search in a window (200 chars = ~6-7 seconds)
            search_start = max(0, whisper_pos - 100)
            search_end = min(len(normalized_whisper), whisper_pos + 200)

            for i in range(search_start, search_end):
                substring = normalized_whisper[i:i + len(normalized_line)]
                if len(substring) == len(normalized_line):
                    ratio = SequenceMatcher(None, normalized_line, substring).ratio()
                    if ratio > best_match_ratio:
                        best_match_ratio = ratio
                        best_pos = i

            # Use fuzzy match if ratio > 50%
            if best_match_ratio >= 0.50:
                whisper_pos = best_pos + len(normalized_line)
                start_time, end_time = find_word_timing(whisper_data, best_pos, whisper_pos)

                results.append({
                    'id': line_id,
                    'text': script_line,
                    'start': start_time,
                    'end': end_time,
                    'matched': True
                })
            else:
                # No match - interpolate from surrounding lines
                if results:
                    prev_end = results[-1]['end']
                    # Estimate duration: 8 chars per second
                    estimated_duration = len(script_line) / 8.0
                    estimated_duration = max(estimated_duration, MIN_DISPLAY_TIME)
                    estimated_duration = min(estimated_duration, MAX_DISPLAY_TIME)

                    results.append({
                        'id': line_id,
                        'text': script_line,
                        'start': prev_end,
                        'end': prev_end + estimated_duration,
                        'matched': False
                    })
                else:
                    results.append({
                        'id': line_id,
                        'text': script_line,
                        'start': 0.0,
                        'end': 1.0,
                        'matched': False
                    })

    return results

def split_long_subtitles(sentences: List[Dict], max_chars: int = MAX_CHARS_PER_LINE) -> List[Dict]:
    """Split subtitles longer than max_chars."""
    result = []
    next_id = max(s['id'] for s in sentences) + 1

    for sentence in sentences:
        text = sentence['text']

        if len(text) <= max_chars:
            result.append(sentence)
        else:
            # Split by sentence breaks
            parts = []
            current = ""

            for char in text:
                current += char
                if len(current) >= max_chars and char in '、。！？':
                    parts.append(current)
                    current = ""

            if current:
                parts.append(current)

            # If no break found, split at max_chars
            if len(parts) == 1:
                parts = [text[i:i+max_chars] for i in range(0, len(text), max_chars)]

            # Distribute time proportionally
            duration = sentence['end'] - sentence['start']
            total_chars = len(text)
            start_time = sentence['start']

            for i, part in enumerate(parts):
                part_ratio = len(part) / total_chars
                part_duration = duration * part_ratio
                part_duration = max(part_duration, MIN_DISPLAY_TIME)

                result.append({
                    'id': next_id,
                    'text': part,
                    'start': start_time,
                    'end': start_time + part_duration,
                    'matched': sentence.get('matched', False)
                })

                start_time += part_duration
                next_id += 1

    return result

def apply_subtitle_gaps(sentences: List[Dict], gap: float = SUBTITLE_GAP) -> List[Dict]:
    """Ensure minimum gap between subtitles."""
    result = []

    for i, sent in enumerate(sentences):
        if i == 0:
            result.append(sent)
        else:
            prev_sent = result[-1]

            if sent['start'] < prev_sent['end'] + gap:
                # Overlap - adjust current subtitle
                sent['start'] = prev_sent['end'] + gap
                sent['end'] = max(sent['end'], sent['start'] + MIN_DISPLAY_TIME)

            result.append(sent)

    return result

def determine_style(text: str) -> Optional[str]:
    """Determine subtitle style based on keywords."""
    for style in ['warning', 'gold', 'success', 'emphasis']:
        for keyword in KEYWORDS[style]:
            if keyword in text:
                return style
    return None

def extract_highlights(text: str) -> Optional[List[Dict]]:
    """Extract highlights from text."""
    highlights = []

    # Extract fixed keywords
    for keyword in HIGHLIGHT_KEYWORDS:
        if keyword in text:
            start = text.find(keyword)
            highlights.append({
                'type': 'keyword',
                'text': keyword,
                'startChar': start,
                'endChar': start + len(keyword)
            })

    # Extract money amounts
    for match in re.finditer(r'\d+[,，]?\d*万?円', text):
        highlights.append({
            'type': 'money',
            'text': match.group(),
            'startChar': match.start(),
            'endChar': match.end()
        })

    # Extract numbers with units
    for match in re.finditer(r'\d+[分秒時間日週月年枚件個%倍]+', text):
        if match.group() not in [h['text'] for h in highlights]:
            highlights.append({
                'type': 'number',
                'text': match.group(),
                'startChar': match.start(),
                'endChar': match.end()
            })

    # Extract quoted text
    for match in re.finditer(r'「([^」]+)」', text):
        quoted = match.group(1)
        if len(quoted) <= 10:
            highlights.append({
                'type': 'quoted',
                'text': quoted,
                'startChar': match.start() + 1,
                'endChar': match.end() - 1
            })

    return highlights if highlights else None

def time_to_frame(time_seconds: float, fps: int = FPS) -> int:
    """Convert time in seconds to frame number."""
    return round(time_seconds * fps)

def generate_typescript(segments: List[Dict], output_path: str):
    """Generate TypeScript subtitleData.ts file."""
    ts_code = '''/**
 * 字幕データ
 * 自動生成: sync_whisper_script_v10.py
 */

export interface SubtitleSegment {
  id: number;
  text: string;
  startFrame: number;
  endFrame: number;
  style?: "normal" | "warning" | "gold" | "success" | "emphasis";
  highlights?: Array<{
    type: "keyword" | "money" | "number" | "quoted";
    text: string;
    startChar: number;
    endChar: number;
  }>;
}

export const subtitleData: SubtitleSegment[] = [
'''

    for seg in segments:
        ts_code += f'''  {{
    id: {seg['id']},
    text: "{seg['text'].replace('"', '\\"')}",
    startFrame: {seg['startFrame']},
    endFrame: {seg['endFrame']},'''

        if 'style' in seg:
            ts_code += f"\n    style: '{seg['style']}',"

        if 'highlights' in seg:
            ts_code += '\n    highlights: [\n'
            for h in seg['highlights']:
                ts_code += f'''      {{
        type: '{h['type']}',
        text: "{h['text'].replace('"', '\\"')}",
        startChar: {h['startChar']},
        endChar: {h['endChar']},
      }},
'''
            ts_code += '    ],\n'

        ts_code += '  },\n'

    ts_code += '];\n'

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(ts_code)

    print(f"Generated: {output_path}")

def main():
    script_path = 'public/script.txt'
    whisper_path = 'transcripts/main-video-cut-audio.json'
    output_sentences = 'transcripts/main-video-cut-audio.synced.json'
    output_ts = 'src/Subtitles/subtitleData.ts'

    print("=== Step 1: Load Data ===")
    print(f"Loading script: {script_path}")
    script_lines = load_script(script_path)
    print(f"  Loaded {len(script_lines)} lines")

    print(f"Loading Whisper: {whisper_path}")
    whisper_data = load_whisper(whisper_path)
    print(f"  Duration: {whisper_data['duration']:.2f}s")
    print(f"  Segments: {len(whisper_data['segments'])}")

    print("\n=== Step 2: Match Script to Whisper ===")
    matched_sentences = match_script_to_whisper(script_lines, whisper_data)

    matched_count = sum(1 for s in matched_sentences if s['matched'])
    match_rate = 100 * matched_count / len(matched_sentences)
    print(f"Match rate: {matched_count}/{len(matched_sentences)} ({match_rate:.1f}%)")

    print("\n=== Step 3: Split Long Subtitles ===")
    split_sentences = split_long_subtitles(matched_sentences, MAX_CHARS_PER_LINE)
    print(f"Subtitles after splitting: {len(split_sentences)}")

    long_count = sum(1 for s in split_sentences if len(s['text']) > MAX_CHARS_PER_LINE)
    print(f"Still long (>16 chars): {long_count}")

    print("\n=== Step 4: Apply Gaps ===")
    gapped_sentences = apply_subtitle_gaps(split_sentences, SUBTITLE_GAP)
    print(f"Gap check complete")

    # Save synced JSON
    print(f"\n=== Step 5: Save Synced JSON ===")
    synced_data = {
        'language': whisper_data['language'],
        'duration': whisper_data['duration'],
        'sentence_count': len(gapped_sentences),
        'sentences': gapped_sentences
    }

    with open(output_sentences, 'w', encoding='utf-8') as f:
        json.dump(synced_data, f, ensure_ascii=False, indent=2)
    print(f"Saved: {output_sentences}")

    # Generate TypeScript
    print(f"\n=== Step 6: Generate TypeScript ===")

    ts_segments = []
    for sent in gapped_sentences:
        seg = {
            'id': sent['id'],
            'text': sent['text'],
            'startFrame': time_to_frame(sent['start']),
            'endFrame': time_to_frame(sent['end']),
        }

        # Add style
        style = determine_style(sent['text'])
        if style:
            seg['style'] = style

        # Add highlights
        highlights = extract_highlights(sent['text'])
        if highlights:
            seg['highlights'] = highlights

        ts_segments.append(seg)

    generate_typescript(ts_segments, output_ts)

    # Quality checks
    print(f"\n=== Quality Checks ===")

    # Coverage
    covered_end = max(s['end'] for s in gapped_sentences)
    coverage = 100 * covered_end / whisper_data['duration']
    print(f"Coverage: 0.00s - {covered_end:.2f}s ({coverage:.1f}%)")

    # Gaps
    gaps = []
    for i in range(len(gapped_sentences) - 1):
        gap = gapped_sentences[i+1]['start'] - gapped_sentences[i]['end']
        if gap > 0.05:
            gaps.append(gap)

    print(f"Gaps >= 0.05s: {len(gaps)}")
    if gaps:
        max_gap = max(gaps)
        print(f"  Max gap: {max_gap:.2f}s")

    # Timing issues
    too_short = sum(1 for s in gapped_sentences if s['end'] - s['start'] < MIN_DISPLAY_TIME)
    too_long = sum(1 for s in gapped_sentences if s['end'] - s['start'] > MAX_DISPLAY_TIME)
    print(f"Too short (<{MIN_DISPLAY_TIME}s): {too_short}")
    print(f"Too long (>{MAX_DISPLAY_TIME}s): {too_long}")

    # Style distribution
    styles = {}
    for seg in ts_segments:
        style = seg.get('style', 'normal')
        styles[style] = styles.get(style, 0) + 1

    print(f"\nStyle distribution:")
    for style in ['normal', 'warning', 'gold', 'success', 'emphasis']:
        count = styles.get(style, 0)
        pct = 100 * count / len(ts_segments)
        print(f"  {style}: {count} ({pct:.1f}%)")

    print("\nDone!")

if __name__ == '__main__':
    main()
