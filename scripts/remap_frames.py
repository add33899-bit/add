#!/usr/bin/env python3
"""
Remap frame numbers from original video to jump-cut video.

This script converts all timing data (subtitles, titles, images, SE)
from original video frame numbers to the new frame numbers after jump cutting.
"""

import json
import re
from pathlib import Path

FPS = 30

def load_keep_segments(cut_list_path: str) -> list:
    """Load keep_segments from cut_list.json"""
    with open(cut_list_path, 'r') as f:
        data = json.load(f)
    return data['keep_segments']

def build_frame_mapper(keep_segments: list):
    """
    Build a function that maps original frame to new frame.

    Returns:
        mapper function and total new frames
    """
    # Sort segments by start time
    segments = sorted(keep_segments, key=lambda x: x['start'])

    # Calculate cumulative new time for each segment
    cumulative_times = []
    cumulative = 0.0
    for seg in segments:
        cumulative_times.append({
            'orig_start': seg['start'],
            'orig_end': seg['end'],
            'new_start': cumulative,
            'duration': seg['end'] - seg['start']
        })
        cumulative += seg['end'] - seg['start']

    total_new_duration = cumulative
    total_new_frames = int(total_new_duration * FPS)

    def map_frame(orig_frame: int) -> int:
        """Map original frame to new frame. Returns -1 if frame was cut."""
        orig_time = orig_frame / FPS

        for seg in cumulative_times:
            if seg['orig_start'] <= orig_time <= seg['orig_end']:
                # This frame is in a kept segment
                offset_in_segment = orig_time - seg['orig_start']
                new_time = seg['new_start'] + offset_in_segment
                return int(new_time * FPS)

        # Frame was cut - find nearest kept segment
        for i, seg in enumerate(cumulative_times):
            if orig_time < seg['orig_start']:
                # Before first segment or in a gap
                if i == 0:
                    return 0
                # Use end of previous segment
                prev_seg = cumulative_times[i-1]
                return int((prev_seg['new_start'] + prev_seg['duration']) * FPS)

        # After all segments
        return total_new_frames

    return map_frame, total_new_frames

def remap_typescript_file(filepath: str, mapper, total_frames: int):
    """Remap startFrame and endFrame in TypeScript data file."""
    with open(filepath, 'r') as f:
        content = f.read()

    # Find all startFrame: NUMBER and endFrame: NUMBER patterns
    def replace_frame(match):
        frame_type = match.group(1)  # startFrame or endFrame
        orig_frame = int(match.group(2))
        new_frame = mapper(orig_frame)
        # Ensure new_frame is within bounds
        new_frame = max(0, min(new_frame, total_frames))
        return f'{frame_type}: {new_frame}'

    # Replace all frame references
    new_content = re.sub(
        r'(startFrame|endFrame):\s*(\d+)',
        replace_frame,
        content
    )

    # Update any TOTAL_FRAMES constant
    new_content = re.sub(
        r'TOTAL_FRAMES\s*=\s*\d+',
        f'TOTAL_FRAMES = {total_frames}',
        new_content
    )

    with open(filepath, 'w') as f:
        f.write(new_content)

    return new_content

def main():
    base_dir = Path('/Applications/seminarbefore')

    # Load keep_segments
    print("Loading keep_segments...")
    keep_segments = load_keep_segments(base_dir / 'cuts/cut_list_fixed.json')
    print(f"  Found {len(keep_segments)} segments")

    # Build mapper
    print("Building frame mapper...")
    mapper, total_frames = build_frame_mapper(keep_segments)
    print(f"  Total new frames: {total_frames}")
    print(f"  Total new duration: {total_frames/FPS:.2f}s")

    # Test mapping
    print("\nTesting frame mapping:")
    test_frames = [0, 100, 500, 1000, 5000, 10000]
    for orig in test_frames:
        new = mapper(orig)
        print(f"  Frame {orig} ({orig/FPS:.2f}s) -> {new} ({new/FPS:.2f}s)")

    # Remap files
    files_to_remap = [
        'src/Subtitles/subtitleData.ts',
        'src/Subtitles/index.ts',
        'src/Title/titleData.ts',
        'src/InsertImage/insertImageData.ts',
        'src/SoundEffects/seData.ts',
    ]

    print("\nRemapping files...")
    for filepath in files_to_remap:
        full_path = base_dir / filepath
        if full_path.exists():
            print(f"  Remapping {filepath}...")
            remap_typescript_file(str(full_path), mapper, total_frames)
            print(f"    Done")
        else:
            print(f"  Skipping {filepath} (not found)")

    print(f"\n✓ All files remapped to {total_frames} frames ({total_frames/FPS:.2f}s)")

if __name__ == '__main__':
    main()
