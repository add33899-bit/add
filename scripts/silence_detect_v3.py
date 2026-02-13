#!/usr/bin/env python3
"""
無音検出 v3 - Whisperタイムスタンプを正確に保護

戦略:
1. FFmpegで長い無音（0.8秒以上）を検出（-45dB）
2. Whisperセグメントの正確なタイムスタンプを保護
3. 無音区間内でもWhisperセグメントがあれば保護
4. 結果として「セグメント間の長い無音」のみカット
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
    'SILENCE_THRESHOLD': -45,  # dB
    'MIN_SILENCE_TO_CUT': 0.8, # これより長い無音のみカット対象
    # Whisper保護
    'SEGMENT_PRE_PADDING': 0.15,   # セグメント開始前の保護
    'SEGMENT_POST_PADDING': 0.15,  # セグメント終了後の保護
    # カット
    'KEEP_SILENCE': 0.2,       # カット後に残す無音の長さ
}


def get_video_duration() -> float:
    cmd = ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(VIDEO_PATH)]
    return float(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())


def detect_silence_ffmpeg() -> list:
    """FFmpegで無音区間を検出"""
    print(f"\n[1] FFmpeg無音検出...")
    print(f"    閾値: {CONFIG['SILENCE_THRESHOLD']}dB")

    cmd = [
        'ffmpeg', '-i', str(VIDEO_PATH),
        '-af', f'silencedetect=noise={CONFIG["SILENCE_THRESHOLD"]}dB:d=0.2',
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
                duration = end - current_start
                if duration >= CONFIG['MIN_SILENCE_TO_CUT']:
                    silence_regions.append({
                        'start': current_start,
                        'end': end,
                        'duration': duration
                    })
                current_start = None

    print(f"    長い無音（>{CONFIG['MIN_SILENCE_TO_CUT']}秒）: {len(silence_regions)}区間")
    return silence_regions


def load_whisper_segments() -> list:
    """Whisperセグメントを読み込み"""
    print(f"\n[2] Whisperセグメント読み込み...")

    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = []
    for seg in data.get('segments', []):
        if 'start' in seg and 'end' in seg:
            segments.append({
                'start': seg['start'],
                'end': seg['end'],
                'protected_start': max(0, seg['start'] - CONFIG['SEGMENT_PRE_PADDING']),
                'protected_end': seg['end'] + CONFIG['SEGMENT_POST_PADDING'],
                'text': seg.get('text', '')[:40]
            })

    print(f"    セグメント: {len(segments)}")
    return segments


def calculate_cuttable_regions(silence_regions: list, whisper_segments: list, total_duration: float) -> list:
    """カット可能な領域を計算（Whisperセグメントを避ける）"""
    print(f"\n[3] カット可能領域を計算...")

    cuttable = []

    for silence in silence_regions:
        # この無音区間内でカット可能な部分を見つける
        remaining = [{'start': silence['start'], 'end': silence['end']}]

        for seg in whisper_segments:
            new_remaining = []
            for r in remaining:
                # 保護区間と重なるかチェック
                if seg['protected_end'] <= r['start'] or seg['protected_start'] >= r['end']:
                    # 重なりなし
                    new_remaining.append(r)
                else:
                    # 重なりあり - 分割
                    if seg['protected_start'] > r['start']:
                        new_remaining.append({'start': r['start'], 'end': seg['protected_start']})
                    if seg['protected_end'] < r['end']:
                        new_remaining.append({'start': seg['protected_end'], 'end': r['end']})
            remaining = new_remaining

        # カット可能な部分を追加（最小長以上のみ）
        for r in remaining:
            duration = r['end'] - r['start']
            if duration >= CONFIG['MIN_SILENCE_TO_CUT']:
                # カット時に少し無音を残す
                cut_start = r['start'] + CONFIG['KEEP_SILENCE'] / 2
                cut_end = r['end'] - CONFIG['KEEP_SILENCE'] / 2
                if cut_end > cut_start:
                    cuttable.append({
                        'start': cut_start,
                        'end': cut_end,
                        'duration': cut_end - cut_start
                    })

    print(f"    カット可能: {len(cuttable)}区間")
    return cuttable


def cuts_to_keep_segments(cut_regions: list, total_duration: float) -> list:
    """カット区間からキープ区間を計算"""
    if not cut_regions:
        return [{'start': 0, 'end': total_duration, 'duration': total_duration}]

    cut_sorted = sorted(cut_regions, key=lambda x: x['start'])
    keep = []
    prev_end = 0

    for cut in cut_sorted:
        if cut['start'] > prev_end:
            keep.append({
                'start': prev_end,
                'end': cut['start'],
                'duration': cut['start'] - prev_end
            })
        prev_end = max(prev_end, cut['end'])

    if prev_end < total_duration:
        keep.append({
            'start': prev_end,
            'end': total_duration,
            'duration': total_duration - prev_end
        })

    return keep


def add_output_timeline(segments: list) -> list:
    """出力タイムライン情報を追加"""
    output_time = 0
    output_frame = 0
    result = []

    for i, seg in enumerate(segments):
        seg['start'] = round(seg['start'], 4)
        seg['end'] = round(seg['end'], 4)
        seg['duration'] = round(seg['end'] - seg['start'], 4)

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


def main():
    print("=" * 60)
    print("無音検出 v3 - Whisperタイムスタンプ正確保護")
    print("=" * 60)

    total_duration = get_video_duration()
    print(f"\n動画長: {total_duration:.1f}秒 ({total_duration/60:.1f}分)")

    # FFmpeg無音検出
    silence_regions = detect_silence_ffmpeg()
    if silence_regions:
        total_silence = sum(s['duration'] for s in silence_regions)
        print(f"    合計: {total_silence:.1f}秒 ({total_silence/total_duration*100:.1f}%)")

    # Whisperセグメント読み込み
    whisper_segments = load_whisper_segments()

    # カット可能領域を計算
    cut_regions = calculate_cuttable_regions(silence_regions, whisper_segments, total_duration)
    if cut_regions:
        cut_total = sum(c['duration'] for c in cut_regions)
        print(f"    カット量: {cut_total:.1f}秒 ({cut_total/total_duration*100:.1f}%)")

    # キープ区間を計算
    print(f"\n[4] キープ区間計算...")
    keep_segments = cuts_to_keep_segments(cut_regions, total_duration)
    print(f"    セグメント: {len(keep_segments)}")

    # タイムライン追加
    final_segments = add_output_timeline(keep_segments)

    # 統計
    kept = sum(s['duration'] for s in final_segments)
    cut = total_duration - kept
    pct = cut / total_duration * 100

    print(f"\n[統計]")
    print(f"  元: {total_duration:.1f}秒 → カット後: {kept:.1f}秒")
    print(f"  削減: {cut:.1f}秒 ({pct:.1f}%)")
    print(f"  出力フレーム: {final_segments[-1]['outputEndFrame'] if final_segments else 0}")

    # 出力
    output = {
        'segments': final_segments,
        'cutRegions': [{'start': round(c['start'], 4), 'end': round(c['end'], 4), 'duration': round(c['duration'], 4)} for c in cut_regions],
        'stats': {
            'original_duration_sec': round(total_duration, 4),
            'kept_duration_sec': round(kept, 4),
            'cut_duration_sec': round(cut, 4),
            'cut_percentage': round(pct, 2),
            'segment_count': len(final_segments),
            'cut_region_count': len(cut_regions),
            'total_output_frames': final_segments[-1]['outputEndFrame'] if final_segments else 0,
        },
        'config': CONFIG,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n[出力] {OUTPUT_PATH}")

    # 紹介します付近を確認
    print(f"\n=== 紹介します付近 (38-50s) ===")
    print("Whisperセグメント:")
    for seg in whisper_segments:
        if 38 <= seg['start'] <= 50 or 38 <= seg['end'] <= 50:
            print(f"  [{seg['start']:.2f}s - {seg['end']:.2f}s] (保護: {seg['protected_start']:.2f}-{seg['protected_end']:.2f}) {seg['text']}")

    print("\nKEEP segments:")
    for seg in final_segments:
        if 38 <= seg['start'] <= 50 or 38 <= seg['end'] <= 50:
            print(f"  [{seg['start']:.2f}s - {seg['end']:.2f}s]")

    print("\nCUT regions:")
    for cut in cut_regions:
        if 35 <= cut['start'] <= 55 or 35 <= cut['end'] <= 55:
            print(f"  [{cut['start']:.2f}s - {cut['end']:.2f}s] ({cut['duration']:.2f}s)")

    print("\n完了！")


if __name__ == '__main__':
    main()
