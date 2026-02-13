#!/usr/bin/env python3
"""
無音検出 v8 - セグメント内カット対応

戦略:
1. Whisperワードを保護（0秒ワードはセグメント境界まで拡張）
2. セグメント内の長いギャップもカット対象
3. FFmpeg無音検出と組み合わせ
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
    'SILENCE_THRESHOLD': -40,
    'SILENCE_DURATION': 0.15,
    # ワード保護
    'WORD_PADDING': 0.08,      # ワード前後の保護
    'MIN_WORD_DURATION': 0.05, # 0秒ワードの最小長
    # カット設定
    'MIN_CUT_DURATION': 0.15,  # 最小カット長
    'KEEP_GAP': 0.06,          # カット前後に残すギャップ
    # マージ
    'MERGE_GAP': 0.02,
}


def get_video_duration() -> float:
    cmd = ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(VIDEO_PATH)]
    return float(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())


def detect_silence_ffmpeg() -> list:
    """FFmpegで無音区間を検出"""
    print(f"\n[1] FFmpeg無音検出...")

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
                end = float(match.group(1))
                silence_regions.append({'start': current_start, 'end': end})
                current_start = None

    if current_start is not None:
        silence_regions.append({'start': current_start, 'end': get_video_duration()})

    print(f"    検出: {len(silence_regions)}区間")
    return silence_regions


def load_whisper_words_and_segments() -> tuple:
    """Whisperワードとセグメントを読み込み"""
    print(f"\n[2] Whisperデータ読み込み...")

    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for seg in data.get('segments', []):
        seg_start = seg.get('start', 0)
        seg_end = seg.get('end', 0)

        for w in seg.get('words', []):
            if 'start' in w and 'end' in w:
                start = w['start']
                end = w['end']

                # 0秒ワードは最小長を確保
                if end - start < CONFIG['MIN_WORD_DURATION']:
                    end = start + CONFIG['MIN_WORD_DURATION']

                words.append({
                    'start': max(0, start - CONFIG['WORD_PADDING']),
                    'end': end + CONFIG['WORD_PADDING'],
                })

    # 重なりをマージ
    if words:
        words.sort(key=lambda x: x['start'])
        merged = [words[0].copy()]
        for w in words[1:]:
            if w['start'] <= merged[-1]['end']:
                merged[-1]['end'] = max(merged[-1]['end'], w['end'])
            else:
                merged.append(w.copy())
        words = merged

    print(f"    保護区間: {len(words)}")
    return words


def subtract_protected(silence_regions: list, protected: list) -> list:
    """無音区間から保護区間を除外"""
    print(f"\n[3] 保護区間を除外...")

    result = []
    for silence in silence_regions:
        remaining = [{'start': silence['start'], 'end': silence['end']}]

        for p in protected:
            new_remaining = []
            for r in remaining:
                if p['end'] <= r['start'] or p['start'] >= r['end']:
                    new_remaining.append(r)
                else:
                    if p['start'] > r['start']:
                        new_remaining.append({'start': r['start'], 'end': p['start']})
                    if p['end'] < r['end']:
                        new_remaining.append({'start': p['end'], 'end': r['end']})
            remaining = new_remaining

        result.extend(remaining)

    # 最小カット長未満を除外
    result = [r for r in result if r['end'] - r['start'] >= CONFIG['MIN_CUT_DURATION']]

    print(f"    カット可能: {len(result)}区間")
    return result


def trim_and_calculate_keep(cuttable: list, total_duration: float) -> list:
    """カット区間をトリムしてキープ区間を計算"""
    # トリム
    trimmed = []
    for c in cuttable:
        new_start = c['start'] + CONFIG['KEEP_GAP']
        new_end = c['end'] - CONFIG['KEEP_GAP']
        if new_end > new_start:
            trimmed.append({'start': new_start, 'end': new_end})

    if not trimmed:
        return [{'start': 0, 'end': total_duration, 'duration': total_duration}]

    # キープ区間を計算
    trimmed_sorted = sorted(trimmed, key=lambda x: x['start'])
    keep = []
    prev_end = 0

    for cut in trimmed_sorted:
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


def merge_segments(segments: list) -> list:
    """近接セグメントをマージ"""
    if not segments:
        return []

    merged = [segments[0].copy()]
    for seg in segments[1:]:
        if seg['start'] - merged[-1]['end'] <= CONFIG['MERGE_GAP']:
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
    print("無音検出 v8 - セグメント内カット対応")
    print("=" * 60)

    total_duration = get_video_duration()
    print(f"\n動画長: {total_duration:.1f}秒")

    # FFmpeg無音検出
    silence_regions = detect_silence_ffmpeg()
    if silence_regions:
        total_silence = sum(s['end'] - s['start'] for s in silence_regions)
        print(f"    合計: {total_silence:.1f}秒 ({total_silence/total_duration*100:.1f}%)")

    # Whisperワード保護区間
    protected = load_whisper_words_and_segments()
    if protected:
        total_protected = sum(p['end'] - p['start'] for p in protected)
        print(f"    保護時間: {total_protected:.1f}秒 ({total_protected/total_duration*100:.1f}%)")

    # 無音から保護を除外
    cuttable = subtract_protected(silence_regions, protected)
    if cuttable:
        total_cuttable = sum(c['end'] - c['start'] for c in cuttable)
        print(f"    カット可能: {total_cuttable:.1f}秒 ({total_cuttable/total_duration*100:.1f}%)")

    # キープ区間計算
    print(f"\n[4] キープ区間計算...")
    keep_segs = trim_and_calculate_keep(cuttable, total_duration)
    keep_segs = merge_segments(keep_segs)
    print(f"    セグメント: {len(keep_segs)}")

    # タイムライン追加
    final_segs = add_output_timeline(keep_segs)
    cut_regions = calc_cut_regions(final_segs, total_duration)

    # 統計
    kept = sum(s['duration'] for s in final_segs)
    cut = total_duration - kept
    pct = cut / total_duration * 100

    print(f"\n[統計]")
    print(f"  元: {total_duration:.1f}秒 → カット後: {kept:.1f}秒")
    print(f"  削減: {cut:.1f}秒 ({pct:.1f}%)")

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

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n[出力] {OUTPUT_PATH}")

    # 紹介します付近
    print(f"\n=== 紹介します付近 ===")
    for seg in final_segs:
        if 35 <= seg['start'] <= 55 or 35 <= seg['end'] <= 55:
            print(f"  KEEP: [{seg['start']:.2f}s - {seg['end']:.2f}s]")
    for cut in cut_regions:
        if 35 <= cut['start'] <= 55 or 35 <= cut['end'] <= 55:
            print(f"  CUT: [{cut['start']:.2f}s - {cut['end']:.2f}s] ({cut['duration']:.2f}s)")

    print("\n完了！")


if __name__ == '__main__':
    main()
