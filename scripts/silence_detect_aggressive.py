#!/usr/bin/env python3
"""
ジェットカット - 積極的カット（ワードレベル保護）

FFmpeg無音検出 + Whisperワード保護
セグメント単位ではなくワード単位で保護するため、より積極的にカット可能
"""

import subprocess
import json
import re
from pathlib import Path

BASE = Path('/Applications/project-C')
AUDIO_PATH = BASE / 'public' / 'audio_denoised.wav'
WHISPER_PATH = BASE / 'src' / 'transcripts' / 'whisper.json'
OUTPUT_PATH = BASE / 'src' / 'cuts' / 'cut_segments.json'

CONFIG = {
    'FPS': 30,
    # 無音検出（積極的）
    'SILENCE_THRESHOLD': -35,
    'SILENCE_DURATION': 0.15,
    # ワード保護（最小限）
    'WORD_PRE_PADDING': 0.03,
    'WORD_POST_PADDING': 0.03,
    'MIN_WORD_DURATION': 0.08,
    # カット設定
    'MIN_CUT_DURATION': 0.1,
    'KEEP_BEFORE': 0.02,
    'KEEP_AFTER': 0.02,
    # マージ
    'MERGE_GAP': 0.02,
}


def get_audio_duration() -> float:
    cmd = ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(AUDIO_PATH)]
    return float(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())


def detect_silence() -> list:
    """FFmpegで無音検出"""
    print(f"\n[1] FFmpeg無音検出...")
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
                silence_regions.append({
                    'start': current_start,
                    'end': float(match.group(1))
                })
                current_start = None

    if current_start is not None:
        silence_regions.append({'start': current_start, 'end': get_audio_duration()})

    print(f"    検出: {len(silence_regions)}区間")
    return silence_regions


def load_whisper_words() -> list:
    """Whisperワードを保護区間として読み込み（最小限の保護）"""
    print(f"\n[2] Whisperワード保護区間...")

    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    protected = []
    for seg in data.get('segments', []):
        for w in seg.get('words', []):
            if 'start' in w and 'end' in w:
                start = w['start']
                end = w['end']

                # 0秒ワードは最小長を確保
                if end - start < CONFIG['MIN_WORD_DURATION']:
                    end = start + CONFIG['MIN_WORD_DURATION']

                protected.append({
                    'start': max(0, start - CONFIG['WORD_PRE_PADDING']),
                    'end': end + CONFIG['WORD_POST_PADDING'],
                })

    # 重なりをマージ
    if protected:
        protected.sort(key=lambda x: x['start'])
        merged = [protected[0].copy()]
        for p in protected[1:]:
            if p['start'] <= merged[-1]['end']:
                merged[-1]['end'] = max(merged[-1]['end'], p['end'])
            else:
                merged.append(p.copy())
        protected = merged

    print(f"    保護区間: {len(protected)}")
    return protected


def subtract_protected(silence: list, protected: list) -> list:
    """無音から保護区間を除外"""
    print(f"\n[3] 保護区間を除外...")

    result = []
    for s in silence:
        remaining = [{'start': s['start'], 'end': s['end']}]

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


def trim_and_keep(cuttable: list, total: float) -> list:
    """トリムしてキープ区間を計算"""
    trimmed = []
    for c in cuttable:
        new_start = c['start'] + CONFIG['KEEP_BEFORE']
        new_end = c['end'] - CONFIG['KEEP_AFTER']
        if new_end > new_start:
            trimmed.append({'start': new_start, 'end': new_end})

    if not trimmed:
        return [{'start': 0, 'end': total, 'duration': total}]

    trimmed.sort(key=lambda x: x['start'])
    keep = []
    prev_end = 0

    for cut in trimmed:
        if cut['start'] > prev_end:
            keep.append({
                'start': prev_end,
                'end': cut['start'],
                'duration': cut['start'] - prev_end
            })
        prev_end = max(prev_end, cut['end'])

    if prev_end < total:
        keep.append({
            'start': prev_end,
            'end': total,
            'duration': total - prev_end
        })

    return keep


def merge_segments(segments: list) -> list:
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


def calc_cuts(segments: list, total: float) -> list:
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
    if prev_end < total - 0.01:
        cuts.append({
            'start': round(prev_end, 4),
            'end': round(total, 4),
            'duration': round(total - prev_end, 4)
        })
    return cuts


def main():
    print("=" * 60)
    print("ジェットカット - 積極的（ワード保護）")
    print("=" * 60)

    total = get_audio_duration()
    print(f"\n音声長: {total:.1f}秒")

    silence = detect_silence()
    if silence:
        silence_total = sum(s['end'] - s['start'] for s in silence)
        print(f"    合計: {silence_total:.1f}秒 ({silence_total/total*100:.1f}%)")

    protected = load_whisper_words()
    if protected:
        protected_total = sum(p['end'] - p['start'] for p in protected)
        print(f"    保護時間: {protected_total:.1f}秒 ({protected_total/total*100:.1f}%)")

    cuttable = subtract_protected(silence, protected)
    if cuttable:
        cuttable_total = sum(c['end'] - c['start'] for c in cuttable)
        print(f"    カット可能: {cuttable_total:.1f}秒 ({cuttable_total/total*100:.1f}%)")

    print(f"\n[4] キープ区間計算...")
    keep = trim_and_keep(cuttable, total)
    keep = merge_segments(keep)
    print(f"    セグメント: {len(keep)}")

    final = add_output_timeline(keep)
    cuts = calc_cuts(final, total)

    kept = sum(s['duration'] for s in final)
    cut = total - kept
    pct = cut / total * 100

    print(f"\n[統計]")
    print(f"  元: {total:.1f}秒 → カット後: {kept:.1f}秒")
    print(f"  削減: {cut:.1f}秒 ({pct:.1f}%)")

    output = {
        'segments': final,
        'cutRegions': cuts,
        'stats': {
            'original_duration_sec': round(total, 4),
            'kept_duration_sec': round(kept, 4),
            'cut_duration_sec': round(cut, 4),
            'cut_percentage': round(pct, 2),
            'segment_count': len(final),
            'cut_region_count': len(cuts),
            'total_output_frames': final[-1]['outputEndFrame'] if final else 0,
        },
        'config': CONFIG,
    }

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n[出力] {OUTPUT_PATH}")

    # 紹介します付近を確認
    print(f"\n=== 紹介します付近（38-50秒）===")
    print("保護区間:")
    for p in protected:
        if 38 <= p['start'] <= 50 or 38 <= p['end'] <= 50:
            print(f"  [{p['start']:.2f}s - {p['end']:.2f}s]")

    print("\nKEEP:")
    for seg in final:
        if 35 <= seg['start'] <= 55 or 35 <= seg['end'] <= 55:
            print(f"  [{seg['start']:.2f}s - {seg['end']:.2f}s]")

    print("\nCUT:")
    for c in cuts:
        if 35 <= c['start'] <= 55 or 35 <= c['end'] <= 55:
            print(f"  [{c['start']:.2f}s - {c['end']:.2f}s] ({c['duration']:.2f}s)")

    print("\n完了！")


if __name__ == '__main__':
    main()
