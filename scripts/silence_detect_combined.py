#!/usr/bin/env python3
"""
統合無音検出スクリプト

FFmpeg振幅検出 + Whisperセグメント保護:
1. FFmpegで無音区間を検出
2. Whisperセグメント内の無音はカットしない
3. セグメント間の長い無音のみカット
"""

import subprocess
import json
import re
from pathlib import Path

BASE = Path('/Applications/project-C')
VIDEO_PATH = BASE / 'public' / 'main-video.mp4'
WHISPER_PATH = BASE / 'src' / 'transcripts' / 'whisper.json'
OUTPUT_PATH = BASE / 'src' / 'cuts' / 'cut_segments.json'

CONFIG = {
    'FPS': 30,
    # FFmpeg無音検出
    'SILENCE_THRESHOLD': -40,  # dB
    'SILENCE_DURATION': 0.3,   # 秒
    # セグメント保護
    'SEGMENT_PADDING': 0.2,    # セグメント前後の保護マージン
    # 出力
    'PRE_PADDING': 0.08,
    'POST_PADDING': 0.05,
    'MIN_SPEECH': 0.15,
    'MERGE_GAP': 0.1,
}


def get_video_duration() -> float:
    cmd = ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(VIDEO_PATH)]
    return float(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())


def detect_silence_ffmpeg() -> list:
    """FFmpegで無音区間を検出"""
    cmd = [
        'ffmpeg', '-i', str(VIDEO_PATH),
        '-af', f'silencedetect=noise={CONFIG["SILENCE_THRESHOLD"]}dB:d={CONFIG["SILENCE_DURATION"]}',
        '-f', 'null', '-'
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)

    silence_regions = []
    current_start = None

    for line in result.stderr.split('\n'):
        if 'silence_start:' in line:
            match = re.search(r'silence_start:\s*([\d.]+)', line)
            if match:
                current_start = float(match.group(1))
        elif 'silence_end:' in line and current_start is not None:
            match = re.search(r'silence_end:\s*([\d.]+)', line)
            if match:
                silence_regions.append({'start': current_start, 'end': float(match.group(1))})
                current_start = None

    return silence_regions


def load_whisper_segments() -> list:
    """Whisperセグメントを読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = []
    for seg in data.get('segments', []):
        if 'start' in seg and 'end' in seg:
            segments.append({
                'start': seg['start'] - CONFIG['SEGMENT_PADDING'],
                'end': seg['end'] + CONFIG['SEGMENT_PADDING'],
            })
    return segments


def is_in_segment(time: float, segments: list) -> bool:
    """指定時間がセグメント内かどうか"""
    for seg in segments:
        if seg['start'] <= time <= seg['end']:
            return True
    return False


def filter_silence_outside_segments(silence_regions: list, whisper_segments: list) -> list:
    """Whisperセグメント外の無音のみを返す"""
    filtered = []

    for silence in silence_regions:
        # 無音の開始と終了がセグメント外かチェック
        start_in_seg = is_in_segment(silence['start'], whisper_segments)
        end_in_seg = is_in_segment(silence['end'], whisper_segments)

        if not start_in_seg and not end_in_seg:
            # 完全にセグメント外 - カット対象
            # ただし、間にセグメントがあるかチェック
            has_overlap = False
            for seg in whisper_segments:
                if seg['start'] < silence['end'] and seg['end'] > silence['start']:
                    has_overlap = True
                    break

            if not has_overlap:
                filtered.append(silence)

    return filtered


def silence_to_keep(silence_regions: list, total_duration: float) -> list:
    """無音区間からキープ区間を計算"""
    if not silence_regions:
        return [{'start': 0, 'end': total_duration, 'duration': total_duration}]

    silence_sorted = sorted(silence_regions, key=lambda x: x['start'])
    keep = []
    prev_end = 0

    for silence in silence_sorted:
        if silence['start'] > prev_end:
            keep.append({
                'start': prev_end,
                'end': silence['start'],
                'duration': silence['start'] - prev_end
            })
        prev_end = silence['end']

    if prev_end < total_duration:
        keep.append({
            'start': prev_end,
            'end': total_duration,
            'duration': total_duration - prev_end
        })

    return keep


def apply_padding_merge(segments: list, total_dur: float) -> list:
    """パディングとマージ"""
    if not segments:
        return []

    padded = []
    for seg in segments:
        if seg['duration'] < CONFIG['MIN_SPEECH']:
            continue
        padded.append({
            'start': max(0, seg['start'] - CONFIG['PRE_PADDING']),
            'end': min(total_dur, seg['end'] + CONFIG['POST_PADDING']),
        })

    if not padded:
        return []

    merged = [padded[0].copy()]
    for seg in padded[1:]:
        if seg['start'] - merged[-1]['end'] <= CONFIG['MERGE_GAP']:
            merged[-1]['end'] = max(merged[-1]['end'], seg['end'])
        else:
            merged.append(seg.copy())

    for seg in merged:
        seg['start'] = round(seg['start'], 4)
        seg['end'] = round(seg['end'], 4)
        seg['duration'] = round(seg['end'] - seg['start'], 4)

    return merged


def add_output_timeline(segments: list) -> list:
    output_time = 0
    output_frame = 0
    result = []

    for i, seg in enumerate(segments):
        dur_frames = round(seg['duration'] * CONFIG['FPS'])
        result.append({
            'index': i,
            'start': seg['start'], 'end': seg['end'], 'duration': seg['duration'],
            'startFrame': round(seg['start'] * CONFIG['FPS']),
            'endFrame': round(seg['end'] * CONFIG['FPS']),
            'outputStart': round(output_time, 4),
            'outputEnd': round(output_time + seg['duration'], 4),
            'outputStartFrame': output_frame,
            'outputEndFrame': output_frame + dur_frames,
        })
        output_time += seg['duration']
        output_frame += dur_frames

    return result


def calc_cut_regions(segments: list, total_dur: float) -> list:
    cuts = []
    prev_end = 0
    for seg in segments:
        if seg['start'] > prev_end:
            cuts.append({
                'start': round(prev_end, 4),
                'end': round(seg['start'], 4),
                'duration': round(seg['start'] - prev_end, 4)
            })
        prev_end = seg['end']
    if prev_end < total_dur:
        cuts.append({
            'start': round(prev_end, 4),
            'end': round(total_dur, 4),
            'duration': round(total_dur - prev_end, 4)
        })
    return cuts


def main():
    print("=" * 60)
    print("統合無音検出（FFmpeg + Whisperセグメント保護）")
    print("=" * 60)

    total_duration = get_video_duration()
    print(f"\n動画長: {total_duration:.1f}秒")

    print("\n[1] FFmpeg無音検出...")
    silence_ffmpeg = detect_silence_ffmpeg()
    print(f"  検出: {len(silence_ffmpeg)}区間")

    print("\n[2] Whisperセグメント読み込み...")
    whisper_segs = load_whisper_segments()
    print(f"  セグメント: {len(whisper_segs)}")

    print("\n[3] セグメント外の無音をフィルタ...")
    filtered_silence = filter_silence_outside_segments(silence_ffmpeg, whisper_segs)
    print(f"  カット対象: {len(filtered_silence)}区間")

    if filtered_silence:
        total_cut = sum(s['end'] - s['start'] for s in filtered_silence)
        print(f"  カット時間: {total_cut:.1f}秒 ({total_cut/total_duration*100:.1f}%)")

    print("\n[4] キープ区間計算...")
    keep_segs = silence_to_keep(filtered_silence, total_duration)

    print("\n[5] パディング・マージ...")
    final_segs = apply_padding_merge(keep_segs, total_duration)
    print(f"  最終セグメント: {len(final_segs)}")

    final_segs = add_output_timeline(final_segs)
    cut_regions = calc_cut_regions(final_segs, total_duration)

    kept = sum(s['duration'] for s in final_segs)
    cut = total_duration - kept
    pct = cut / total_duration * 100

    print(f"\n[統計]")
    print(f"  元: {total_duration:.1f}秒 → カット後: {kept:.1f}秒")
    print(f"  削減: {cut:.1f}秒 ({pct:.1f}%)")
    print(f"  出力フレーム: {final_segs[-1]['outputEndFrame'] if final_segs else 0}")

    output = {
        'segments': final_segs,
        'cutRegions': cut_regions,
        'stats': {
            'original_duration_sec': round(total_duration, 4),
            'kept_duration_sec': round(kept, 4),
            'cut_duration_sec': round(cut, 4),
            'cut_percentage': round(pct, 2),
            'segment_count': len(final_segs),
            'cut_region_count': len(cut_regions),
            'total_output_frames': final_segs[-1]['outputEndFrame'] if final_segs else 0,
        },
        'config': CONFIG,
    }

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n[出力] {OUTPUT_PATH}")

    print(f"\n最初の10セグメント:")
    for seg in final_segs[:10]:
        print(f"  [{seg['start']:.2f}s - {seg['end']:.2f}s] → [{seg['outputStart']:.2f}s - {seg['outputEnd']:.2f}s]")

    print("\n完了！")


if __name__ == '__main__':
    main()
