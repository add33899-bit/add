#!/usr/bin/env python3
"""
ジェットカット - ノイズ除去後の音声で無音検出

ワークフロー:
1. ノイズ除去済み音声（audio_denoised.wav）を使用
2. FFmpegで本当の無音を検出
3. 積極的にカット
"""

import subprocess
import json
import re
from pathlib import Path

BASE = Path('/Applications/project-C')
AUDIO_PATH = BASE / 'public' / 'audio_denoised.wav'
VIDEO_PATH = BASE / 'public' / 'main-video.mp4'
OUTPUT_PATH = BASE / 'src' / 'cuts' / 'cut_segments.json'

CONFIG = {
    'FPS': 30,
    # 無音検出（ノイズ除去後なので積極的に）
    'SILENCE_THRESHOLD': -35,  # dB
    'SILENCE_DURATION': 0.2,   # 0.2秒以上の無音をカット
    # カット設定
    'KEEP_BEFORE': 0.05,       # 無音開始後に残す
    'KEEP_AFTER': 0.05,        # 無音終了前に残す
    # マージ
    'MERGE_GAP': 0.03,
}


def get_audio_duration() -> float:
    cmd = ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(AUDIO_PATH)]
    return float(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())


def detect_silence() -> list:
    """ノイズ除去済み音声で無音検出"""
    print(f"\n[1] 無音検出（ノイズ除去済み音声）...")
    print(f"    閾値: {CONFIG['SILENCE_THRESHOLD']}dB, 継続: {CONFIG['SILENCE_DURATION']}秒")

    cmd = [
        'ffmpeg', '-i', str(AUDIO_PATH),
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
                end = float(match.group(1))
                silence_regions.append({
                    'start': current_start,
                    'end': end,
                    'duration': end - current_start
                })
                current_start = None

    if current_start is not None:
        total = get_audio_duration()
        silence_regions.append({
            'start': current_start,
            'end': total,
            'duration': total - current_start
        })

    print(f"    検出: {len(silence_regions)}区間")
    return silence_regions


def trim_silence(silence_regions: list) -> list:
    """無音区間の前後を少し残す"""
    trimmed = []
    for s in silence_regions:
        new_start = s['start'] + CONFIG['KEEP_BEFORE']
        new_end = s['end'] - CONFIG['KEEP_AFTER']
        if new_end > new_start + 0.05:
            trimmed.append({
                'start': new_start,
                'end': new_end,
                'duration': new_end - new_start
            })
    return trimmed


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
        prev_end = max(prev_end, silence['end'])

    if prev_end < total_duration:
        keep.append({
            'start': prev_end,
            'end': total_duration,
            'duration': total_duration - prev_end
        })

    return keep


def merge_segments(segments: list) -> list:
    """近接セグメントをマージ"""
    if not segments:
        return []

    merged = [segments[0].copy()]
    for seg in segments[1:]:
        gap = seg['start'] - merged[-1]['end']
        if gap <= CONFIG['MERGE_GAP']:
            merged[-1]['end'] = seg['end']
            merged[-1]['duration'] = merged[-1]['end'] - merged[-1]['start']
        else:
            merged.append(seg.copy())

    for seg in merged:
        seg['start'] = round(seg['start'], 4)
        seg['end'] = round(seg['end'], 4)
        seg['duration'] = round(seg['end'] - seg['start'], 4)

    return merged


def add_output_timeline(segments: list) -> list:
    """出力タイムライン情報を追加"""
    output_time = 0
    output_frame = 0
    result = []

    for i, seg in enumerate(segments):
        dur_frames = round(seg['duration'] * CONFIG['FPS'])
        result.append({
            'index': i,
            'start': seg['start'],
            'end': seg['end'],
            'duration': seg['duration'],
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
    """カット区間を計算"""
    cuts = []
    prev_end = 0
    for seg in segments:
        if seg['start'] > prev_end + 0.01:
            cuts.append({
                'start': round(prev_end, 4),
                'end': round(seg['start'], 4),
                'duration': round(seg['start'] - prev_end, 4)
            })
        prev_end = seg['end']
    if prev_end < total_dur - 0.01:
        cuts.append({
            'start': round(prev_end, 4),
            'end': round(total_dur, 4),
            'duration': round(total_dur - prev_end, 4)
        })
    return cuts


def main():
    print("=" * 60)
    print("ジェットカット - ノイズ除去後音声で無音検出")
    print("=" * 60)

    total_duration = get_audio_duration()
    print(f"\n音声長: {total_duration:.1f}秒 ({total_duration/60:.1f}分)")

    # 無音検出
    silence_regions = detect_silence()
    if silence_regions:
        total_silence = sum(s['duration'] for s in silence_regions)
        print(f"    合計無音: {total_silence:.1f}秒 ({total_silence/total_duration*100:.1f}%)")

    # トリム
    print(f"\n[2] 無音区間をトリム...")
    trimmed = trim_silence(silence_regions)
    print(f"    トリム後: {len(trimmed)}区間")
    if trimmed:
        trimmed_total = sum(s['duration'] for s in trimmed)
        print(f"    カット対象: {trimmed_total:.1f}秒 ({trimmed_total/total_duration*100:.1f}%)")

    # キープ区間
    print(f"\n[3] キープ区間計算...")
    keep_segs = silence_to_keep(trimmed, total_duration)
    keep_segs = merge_segments(keep_segs)
    print(f"    セグメント: {len(keep_segs)}")

    # タイムライン
    final_segs = add_output_timeline(keep_segs)
    cut_regions = calc_cut_regions(final_segs, total_duration)

    # 統計
    kept = sum(s['duration'] for s in final_segs)
    cut = total_duration - kept
    pct = cut / total_duration * 100

    print(f"\n[統計]")
    print(f"  元: {total_duration:.1f}秒 → カット後: {kept:.1f}秒")
    print(f"  削減: {cut:.1f}秒 ({pct:.1f}%)")
    print(f"  出力フレーム: {final_segs[-1]['outputEndFrame'] if final_segs else 0}")

    # 出力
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

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n[出力] {OUTPUT_PATH}")

    # サンプル
    print(f"\n最初の15セグメント:")
    for seg in final_segs[:15]:
        print(f"  [{seg['start']:.2f}s - {seg['end']:.2f}s] → 出力[{seg['outputStart']:.2f}s - {seg['outputEnd']:.2f}s]")

    print("\n完了！")


if __name__ == '__main__':
    main()
