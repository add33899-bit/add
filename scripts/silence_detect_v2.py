#!/usr/bin/env python3
"""
無音検出 v2 - より積極的なカット

改善点:
1. Whisperセグメント単位で保護（ワード単位だと0秒ワードを見逃す）
2. より低いdB閾値（-60dB）で本当の無音のみ検出
3. 短い無音もカット（0.25秒以上）
4. パディングを最小化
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
    # FFmpeg無音検出（より厳しく）
    'SILENCE_THRESHOLD': -60,  # dB（非常に低い音のみ無音）
    'SILENCE_DURATION': 0.25,  # 0.25秒以上の無音をカット
    # Whisperセグメント保護
    'SEGMENT_PADDING': 0.15,   # セグメント前後の保護マージン
    # カット時の余白
    'KEEP_BEFORE': 0.05,       # 無音開始後に残す
    'KEEP_AFTER': 0.05,        # 無音終了前に残す
    # マージ
    'MERGE_GAP': 0.03,
}


def get_video_duration() -> float:
    cmd = ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(VIDEO_PATH)]
    return float(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())


def detect_silence_ffmpeg() -> list:
    """FFmpegで無音区間を検出"""
    print(f"\n[1] FFmpeg無音検出...")
    print(f"    閾値: {CONFIG['SILENCE_THRESHOLD']}dB, 継続: {CONFIG['SILENCE_DURATION']}秒")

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
                silence_regions.append({
                    'start': current_start,
                    'end': float(match.group(1))
                })
                current_start = None

    if current_start is not None:
        silence_regions.append({'start': current_start, 'end': get_video_duration()})

    print(f"    検出: {len(silence_regions)}区間")
    return silence_regions


def load_whisper_segments() -> list:
    """Whisperセグメント（文単位）を読み込み"""
    print(f"\n[2] Whisperセグメント読み込み...")

    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = []
    for seg in data.get('segments', []):
        if 'start' in seg and 'end' in seg:
            # パディング付きで保護区間を作成
            segments.append({
                'start': max(0, seg['start'] - CONFIG['SEGMENT_PADDING']),
                'end': seg['end'] + CONFIG['SEGMENT_PADDING'],
                'text': seg.get('text', '')[:30]
            })

    # 重なり合うセグメントをマージ
    if segments:
        segments.sort(key=lambda x: x['start'])
        merged = [segments[0].copy()]
        for seg in segments[1:]:
            if seg['start'] <= merged[-1]['end']:
                merged[-1]['end'] = max(merged[-1]['end'], seg['end'])
            else:
                merged.append(seg.copy())
        segments = merged

    print(f"    セグメント: {len(segments)}")
    return segments


def subtract_speech_from_silence(silence_regions: list, speech_regions: list) -> list:
    """無音区間から発話区間を除外"""
    print(f"\n[3] 発話区間を無音から除外...")

    if not silence_regions:
        return []
    if not speech_regions:
        return silence_regions

    result = []

    for silence in silence_regions:
        remaining = [{'start': silence['start'], 'end': silence['end']}]

        for speech in speech_regions:
            new_remaining = []
            for r in remaining:
                if speech['end'] <= r['start'] or speech['start'] >= r['end']:
                    new_remaining.append(r)
                else:
                    if speech['start'] > r['start']:
                        new_remaining.append({'start': r['start'], 'end': speech['start']})
                    if speech['end'] < r['end']:
                        new_remaining.append({'start': speech['end'], 'end': r['end']})
            remaining = new_remaining

        result.extend(remaining)

    # 短すぎる無音を除外
    min_cut = CONFIG['KEEP_BEFORE'] + CONFIG['KEEP_AFTER'] + 0.05
    result = [r for r in result if r['end'] - r['start'] >= min_cut]

    print(f"    フィルタ後: {len(result)}区間")
    return result


def trim_silence(silence_regions: list) -> list:
    """無音区間の前後を少し残す"""
    trimmed = []
    for s in silence_regions:
        new_start = s['start'] + CONFIG['KEEP_BEFORE']
        new_end = s['end'] - CONFIG['KEEP_AFTER']
        if new_end > new_start:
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
    print("無音検出 v2 - より積極的なカット + セグメント保護")
    print("=" * 60)

    total_duration = get_video_duration()
    print(f"\n動画長: {total_duration:.1f}秒 ({total_duration/60:.1f}分)")

    # FFmpeg無音検出
    silence_ffmpeg = detect_silence_ffmpeg()
    if silence_ffmpeg:
        total_silence = sum(s['end'] - s['start'] for s in silence_ffmpeg)
        print(f"    合計: {total_silence:.1f}秒 ({total_silence/total_duration*100:.1f}%)")

    # Whisperセグメント読み込み（文単位で保護）
    speech_regions = load_whisper_segments()

    # 無音から発話を除外
    filtered_silence = subtract_speech_from_silence(silence_ffmpeg, speech_regions)

    if filtered_silence:
        filtered_total = sum(s['end'] - s['start'] for s in filtered_silence)
        print(f"    カット対象: {filtered_total:.1f}秒 ({filtered_total/total_duration*100:.1f}%)")

    # 無音区間をトリム
    print(f"\n[4] 無音区間をトリム...")
    trimmed = trim_silence(filtered_silence)
    print(f"    トリム後: {len(trimmed)}区間")

    # キープ区間計算
    print(f"\n[5] キープ区間計算...")
    keep_segs = silence_to_keep(trimmed, total_duration)

    # マージ
    print(f"\n[6] セグメントマージ...")
    final_segs = merge_segments(keep_segs)
    print(f"    最終セグメント: {len(final_segs)}")

    # タイムライン追加
    final_segs = add_output_timeline(final_segs)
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

    # 紹介します付近を確認
    print(f"\n=== 紹介します付近 (38-48s) ===")
    print("KEEP segments:")
    for seg in final_segs:
        if 38 <= seg['start'] <= 48 or 38 <= seg['end'] <= 48:
            print(f"  [{seg['start']:.2f}s - {seg['end']:.2f}s]")
    print("CUT regions:")
    for cut in cut_regions:
        if 38 <= cut['start'] <= 48 or 38 <= cut['end'] <= 48:
            print(f"  [{cut['start']:.2f}s - {cut['end']:.2f}s] ({cut['duration']:.2f}s)")

    print("\n完了！")


if __name__ == '__main__':
    main()
