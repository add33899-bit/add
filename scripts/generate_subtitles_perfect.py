#!/usr/bin/env python3
"""
Generate perfect subtitle data by combining script text with Whisper word-level timestamps.

Strategy:
1. Read script from public/script.txt (truth for text content)
2. Read Whisper word timestamps from transcripts/main-video-cut-audio.json
3. For each script line, find corresponding Whisper words and extract timing
4. Use text normalization and fuzzy matching to handle discrepancies
5. Split long subtitles (>16 chars) at appropriate points
6. Apply 0.1s gaps between subtitles for natural switching
7. Output: transcripts/main-video-cut-audio.sentences.json
"""

import json
import re
from pathlib import Path
from difflib import SequenceMatcher
from typing import List, Dict, Tuple, Optional
import sys

# Configuration
MIN_MATCH_RATIO = 0.4
MIN_DISPLAY_TIME = 0.3
MAX_DISPLAY_TIME = 2.5
SUBTITLE_GAP = 0.1  # Gap between subtitles for natural switching
MAX_CHARS_PER_LINE = 16
WORD_SEARCH_RANGE = 200  # Characters to search for matching words

# Normalization map (tuples preserve order)
NORMALIZE_MAP = [
    # Multi-character patterns first
    ('りょうま', 'りゅうま'),  # 龍馬 variations
    ('きゃんばー', 'canva'),
    ('きゃんば', 'canva'),
    ('ちゃっとgpt', 'chatgpt'),
    ('ここなら', 'coconala'),
]

def normalize(text: str) -> str:
    """Normalize text for matching."""
    result = text.lower()
    # Remove symbols and spaces
    result = re.sub(r'[「」『』【】（）()、。！？!?.,\s　]', '', result)
    # Apply normalization map
    for wrong, correct in NORMALIZE_MAP:
        result = result.replace(wrong.lower(), correct)
    return result

def load_script(path: str) -> List[str]:
    """Load script lines, excluding empty lines."""
    with open(path, 'r', encoding='utf-8') as f:
        lines = [line.rstrip('\n') for line in f]
    return [line for line in lines if line.strip()]

def load_whisper_data(path: str) -> Dict:
    """Load Whisper JSON data."""
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def flatten_words(segments: List[Dict]) -> List[Dict]:
    """Flatten all words from segments into a single list with context."""
    words = []
    for seg in segments:
        if 'words' in seg and seg['words']:
            for word in seg['words']:
                words.append({
                    'word': word['word'],
                    'start': word['start'],
                    'end': word['end'],
                    'segment_text': seg['text']
                })
    return words

def find_word_sequence(script_line: str, words: List[Dict], start_idx: int = 0) -> Optional[Tuple]:
    """
    Find a sequence of Whisper words that matches the script line.

    Returns: (start_word_idx, end_word_idx, start_time, end_time, ratio) or None
    """
    script_norm = normalize(script_line)
    if not script_norm:
        return None

    # Search within a reasonable range
    search_end = min(start_idx + WORD_SEARCH_RANGE, len(words))

    best_match = None
    best_ratio = 0

    for i in range(start_idx, search_end):
        # Try to match starting from word i
        accumulated_text = ""
        for j in range(i, search_end):
            accumulated_text += words[j]['word']
            accumulated_norm = normalize(accumulated_text)

            ratio = SequenceMatcher(None, script_norm, accumulated_norm).ratio()

            if ratio >= MIN_MATCH_RATIO:
                if ratio > best_ratio:
                    best_ratio = ratio
                    best_match = (i, j, words[i]['start'], words[j]['end'], ratio)

    return best_match

def split_long_subtitle(text: str, start_time: float, end_time: float, max_chars: int = MAX_CHARS_PER_LINE) -> List[Dict]:
    """
    Split a long subtitle into multiple parts if it exceeds max_chars.

    Returns list of dicts with 'text', 'start', 'end'
    """
    if len(text) <= max_chars:
        return [{'text': text, 'start': start_time, 'end': end_time}]

    # Split points priority: punctuation > particles > center
    parts = []

    # Try splitting at Japanese punctuation
    for punct in ['。', '、', '！', '？']:
        if punct in text:
            temp = text.split(punct)
            if all(len(p) <= max_chars for p in temp if p):
                parts = [p + punct if p else p for p in temp]
                break

    # If no punctuation split, try particles
    if not parts:
        particles = ['を', 'は', 'が', 'に', 'で', 'と', 'も', 'の', 'て', 'から']
        for particle in particles:
            for i, char in enumerate(text):
                if char == particle and i > max_chars // 2:
                    part1 = text[:i+1]
                    part2 = text[i+1:]
                    if len(part1) <= max_chars and len(part2) <= max_chars:
                        parts = [part1, part2]
                        break
            if parts:
                break

    # If still no split, split at center
    if not parts:
        mid = max_chars
        while mid < len(text) and text[mid] not in ' 　':
            mid += 1
        parts = [text[:mid], text[mid:]]

    # Distribute time proportionally by character count
    duration = end_time - start_time
    total_chars = sum(len(p) for p in parts if p)

    results = []
    current_time = start_time

    for part in parts:
        if not part:
            continue
        char_ratio = len(part) / total_chars if total_chars else 0.5
        part_duration = duration * char_ratio
        part_duration = max(part_duration, MIN_DISPLAY_TIME)

        results.append({
            'text': part,
            'start': current_time,
            'end': current_time + part_duration
        })
        current_time += part_duration

    return results

def generate_sentences(script_lines: List[str], whisper_data: Dict) -> List[Dict]:
    """
    Generate sentence objects with timing information.
    """
    segments = whisper_data['segments']
    words = flatten_words(segments)

    sentences = []
    word_idx = 0
    matched_count = 0

    for line_idx, script_line in enumerate(script_lines):
        if not script_line.strip():
            continue

        # Try to find matching Whisper words
        match_result = find_word_sequence(script_line, words, word_idx)

        if match_result:
            start_idx, end_idx, start_time, end_time, ratio = match_result
            word_idx = end_idx + 1
            matched_count += 1

            # Ensure minimum display time
            duration = end_time - start_time
            if duration < MIN_DISPLAY_TIME:
                end_time = start_time + MIN_DISPLAY_TIME
            if duration > MAX_DISPLAY_TIME:
                end_time = start_time + MAX_DISPLAY_TIME
        else:
            # Interpolation: use average speech rate (8 chars/second)
            duration = max(len(script_line) / 8.0, MIN_DISPLAY_TIME)
            duration = min(duration, MAX_DISPLAY_TIME)

            if sentences:
                # Place after previous sentence with gap
                start_time = sentences[-1]['end'] + SUBTITLE_GAP
            else:
                start_time = 0.0

            end_time = start_time + duration

        # Split if too long
        parts = split_long_subtitle(script_line, start_time, end_time)

        for part_idx, part in enumerate(parts):
            sentence = {
                'id': len(sentences) + 1,
                'text': part['text'],
                'start': part['start'],
                'end': part['end'],
                'matched': match_result is not None,
            }
            sentences.append(sentence)

    print(f"Matched: {matched_count}/{len(script_lines)} ({100*matched_count/len(script_lines):.1f}%)")
    print(f"Generated sentences: {len(sentences)}")

    # Calculate coverage
    total_duration = whisper_data['duration']
    covered_time = 0
    for sent in sentences:
        covered_time = max(covered_time, sent['end'])

    coverage = 100 * covered_time / total_duration
    print(f"Coverage: {coverage:.1f}% (up to {covered_time:.1f}s of {total_duration:.1f}s)")

    return sentences

def apply_gap_constraints(sentences: List[Dict], gap: float = SUBTITLE_GAP) -> List[Dict]:
    """
    Apply gap constraints between subtitles for natural switching.
    """
    if not sentences:
        return sentences

    adjusted = [sentences[0]]

    for i in range(1, len(sentences)):
        current = sentences[i].copy()
        prev = adjusted[-1]

        gap_actual = current['start'] - prev['end']

        if 0 < gap_actual < gap:
            # Too close: create gap
            current['start'] = prev['end'] + gap
            current['end'] = max(current['end'], current['start'] + MIN_DISPLAY_TIME)
        elif gap_actual < 0:
            # Overlapping: push forward
            current['start'] = prev['end'] + gap
            current['end'] = current['start'] + MAX_DISPLAY_TIME

        adjusted.append(current)

    return adjusted

def save_sentences(sentences: List[Dict], output_path: str, total_duration: float):
    """Save sentences to JSON file."""
    output_data = {
        'language': 'japanese',
        'duration': total_duration,
        'sentence_count': len(sentences),
        'sentences': sentences
    }

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    print(f"Saved: {output_path}")

def main():
    # Paths
    script_path = 'public/script.txt'
    whisper_path = 'transcripts/main-video-cut-audio.json'
    output_path = 'transcripts/main-video-cut-audio.sentences.json'

    # Load data
    print("Loading data...")
    script_lines = load_script(script_path)
    whisper_data = load_whisper_data(whisper_path)

    print(f"Script lines: {len(script_lines)}")
    print(f"Whisper duration: {whisper_data['duration']:.2f}s")
    print(f"Whisper segments: {len(whisper_data['segments'])}")

    # Generate sentences with timing
    print("\nGenerating sentences...")
    sentences = generate_sentences(script_lines, whisper_data)

    # Apply gap constraints
    print("\nApplying gap constraints...")
    sentences = apply_gap_constraints(sentences, SUBTITLE_GAP)

    # Analyze results
    print("\n=== Analysis ===")
    gap_count = 0
    long_lines = 0

    for i, sent in enumerate(sentences):
        if len(sent['text']) > MAX_CHARS_PER_LINE:
            long_lines += 1
        if i > 0:
            gap = sent['start'] - sentences[i-1]['end']
            if gap >= SUBTITLE_GAP:
                gap_count += 1

    print(f"Subtitles with gap >= {SUBTITLE_GAP}s: {gap_count}")
    print(f"Subtitles exceeding {MAX_CHARS_PER_LINE} chars: {long_lines}")

    # Save
    print("\nSaving...")
    save_sentences(sentences, output_path, whisper_data['duration'])

    print("\nDone!")
    return sentences

if __name__ == '__main__':
    main()
