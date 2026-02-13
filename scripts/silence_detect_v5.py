#!/usr/bin/env python3
"""
無音検出 v5 - セグメント境界ベース（より積極的）

戦略:
1. Whisperセグメント間のギャップをカット
2. セグメント境界を確実に保護
3. 短いギャップ（0.3秒以上）もカット対象
4. パディングを最小化（0.1秒）
"""

import json
from pathlib import Path

BASE = Path('/Applications/project-C')
WHISPER_PATH = BASE / 'src' / 'transcripts' / 'whisper.json'
OUTPUT_PATH = BASE / 'src' / 'cuts' / 'cut_segments.json'

CONFIG = {
    'FPS': 30,
    # ギャップカット設定
    'MIN_GAP_TO_CUT': 0.3,     # 0.3秒以上のギャップをカット
    'SEGMENT_PADDING': 0.1,    # セグメント前後の保護（最小）
    'KEEP_GAP': 0.1,           # カット後に残すギャップ
}


def get_video_duration() -> float:
    import subprocess
    cmd = ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0',
           str(BASE / 'public' / 'main-video.mp4')]
    return float(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())


def load_whisper_segments() -> list:
    """Whisperセグメントを読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = []
    for seg in data.get('segments', []):
        if 'start' in seg and 'end' in seg:
            segments.append({
                'start': seg['start'],
                'end': seg['end'],
                'text': seg.get('text', '')[:40]
            })

    return sorted(segments, key=lambda x: x['start'])


def find_segment_gaps(segments: list, total_duration: float) -> list:
    """セグメント間のギャップを見つける"""
    gaps = []

    # 最初のセグメント前
    if segments and segments[0]['start'] > CONFIG['MIN_GAP_TO_CUT']:
        gaps.append({
            'start': 0,
            'end': segments[0]['start'],
            'duration': segments[0]['start']
        })

    # セグメント間
    for i in range(len(segments) - 1):
        gap_start = segments[i]['end']
        gap_end = segments[i + 1]['start']
        gap_duration = gap_end - gap_start

        if gap_duration >= CONFIG['MIN_GAP_TO_CUT']:
            gaps.append({
                'start': gap_start,
                'end': gap_end,
                'duration': gap_duration
            })

    # 最後のセグメント後
    if segments and total_duration - segments[-1]['end'] > CONFIG['MIN_GAP_TO_CUT']:
        gaps.append({
            'start': segments[-1]['end'],
            'end': total_duration,
            'duration': total_duration - segments[-1]['end']
        })

    return gaps


def calculate_cuts(gaps: list) -> list:
    """ギャップからカット区間を計算"""
    cuts = []
    for gap in gaps:
        # パディングを考慮してカット区間を決定
        cut_start = gap['start'] + CONFIG['KEEP_GAP'] / 2
        cut_end = gap['end'] - CONFIG['KEEP_GAP'] / 2

        if cut_end > cut_start + 0.05:  # 最小0.05秒のカット
            cuts.append({
                'start': cut_start,
                'end': cut_end,
                'duration': cut_end - cut_start
            })

    return cuts


def cuts_to_keep_segments(cuts: list, total_duration: float) -> list:
    """カット区間からキープ区間を計算"""
    if not cuts:
        return [{'start': 0, 'end': total_duration, 'duration': total_duration}]

    cuts_sorted = sorted(cuts, key=lambda x: x['start'])
    keep = []
    prev_end = 0

    for cut in cuts_sorted:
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


def merge_close_segments(segments: list, merge_gap: float = 0.03) -> list:
    """近接セグメントをマージ"""
    if not segments:
        return []

    merged = [segments[0].copy()]
    for seg in segments[1:]:
        if seg['start'] - merged[-1]['end'] <= merge_gap:
            merged[-1]['end'] = seg['end']
            merged[-1]['duration'] = merged[-1]['end'] - merged[-1]['start']
        else:
            merged.append(seg.copy())

    return merged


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


def recalc_cut_regions(segments: list, total_dur: float) -> list:
    """キープセグメントからカット区間を再計算"""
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
    print("無音検出 v5 - セグメント境界ベース（積極的カット）")
    print("=" * 60)

    total_duration = get_video_duration()
    print(f"\n動画長: {total_duration:.1f}秒 ({total_duration/60:.1f}分)")

    # Whisperセグメント読み込み
    print(f"\n[1] Whisperセグメント読み込み...")
    segments = load_whisper_segments()
    print(f"    セグメント: {len(segments)}")

    # セグメント間ギャップを見つける
    print(f"\n[2] セグメント間ギャップ分析...")
    gaps = find_segment_gaps(segments, total_duration)
    print(f"    ギャップ（>{CONFIG['MIN_GAP_TO_CUT']}秒）: {len(gaps)}個")
    if gaps:
        total_gap = sum(g['duration'] for g in gaps)
        print(f"    合計ギャップ: {total_gap:.1f}秒 ({total_gap/total_duration*100:.1f}%)")

    # カット区間を計算
    print(f"\n[3] カット区間計算...")
    cuts = calculate_cuts(gaps)
    print(f"    カット区間: {len(cuts)}個")
    if cuts:
        total_cut = sum(c['duration'] for c in cuts)
        print(f"    カット時間: {total_cut:.1f}秒 ({total_cut/total_duration*100:.1f}%)")

    # キープ区間を計算
    print(f"\n[4] キープ区間計算...")
    keep_segments = cuts_to_keep_segments(cuts, total_duration)
    keep_segments = merge_close_segments(keep_segments)
    print(f"    セグメント: {len(keep_segments)}")

    # タイムライン追加
    final_segments = add_output_timeline(keep_segments)
    cut_regions = recalc_cut_regions(final_segments, total_duration)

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
        'cutRegions': cut_regions,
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
    print(f"\n=== 紹介します付近 ===")
    print("Whisperセグメント:")
    for seg in segments:
        if 25 <= seg['start'] <= 55 or 25 <= seg['end'] <= 55:
            print(f"  [{seg['start']:.2f}s - {seg['end']:.2f}s] {seg['text']}")

    print("\nギャップ:")
    for g in gaps:
        if 25 <= g['start'] <= 55 or 25 <= g['end'] <= 55:
            print(f"  [{g['start']:.2f}s - {g['end']:.2f}s] ({g['duration']:.2f}s)")

    print("\nKEEP:")
    for seg in final_segments:
        if 20 <= seg['outputStart'] <= 40 or 5 <= seg['outputEnd'] <= 25:
            print(f"  出力[{seg['outputStart']:.2f}s - {seg['outputEnd']:.2f}s] ← 元[{seg['start']:.2f}s - {seg['end']:.2f}s]")

    print("\n完了！")


if __name__ == '__main__':
    main()
