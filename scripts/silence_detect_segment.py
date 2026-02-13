#!/usr/bin/env python3
"""
Whisperセグメントベースの無音カット

Whisperのセグメント（文単位）を使用し、
セグメント間の長い無音のみをカット。
セグメント内は一切カットしない（自然な発話を保持）。
"""

import json
from pathlib import Path

BASE = Path('/Applications/project-C')
VIDEO_PATH = BASE / 'public' / 'main-video.mp4'
WHISPER_PATH = BASE / 'src' / 'transcripts' / 'whisper.json'
OUTPUT_PATH = BASE / 'src' / 'cuts' / 'cut_segments.json'

CONFIG = {
    'FPS': 30,
    'MIN_SILENCE_TO_CUT': 1.0,  # 1秒以上の無音のみカット
    'KEEP_SILENCE': 0.3,        # カット後に残す無音時間
    'PRE_PADDING': 0.1,         # セグメント開始前のマージン
    'POST_PADDING': 0.1,        # セグメント終了後のマージン
}


def get_video_duration() -> float:
    import subprocess
    cmd = [
        'ffprobe', '-v', 'quiet',
        '-show_entries', 'format=duration',
        '-of', 'csv=p=0',
        str(VIDEO_PATH)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return float(result.stdout.strip())


def load_whisper_segments() -> list:
    """Whisperセグメント（文単位）を読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = []
    for seg in data.get('segments', []):
        if 'start' in seg and 'end' in seg:
            segments.append({
                'start': seg['start'],
                'end': seg['end'],
                'text': seg.get('text', ''),
            })

    return sorted(segments, key=lambda x: x['start'])


def merge_close_segments(segments: list, max_gap: float) -> list:
    """近接セグメントをマージ"""
    if not segments:
        return []

    merged = [segments[0].copy()]

    for seg in segments[1:]:
        gap = seg['start'] - merged[-1]['end']
        if gap <= max_gap:
            # マージ
            merged[-1]['end'] = seg['end']
            merged[-1]['text'] += ' ' + seg['text']
        else:
            merged.append(seg.copy())

    return merged


def calculate_cuts(segments: list, total_duration: float, config: dict) -> tuple:
    """セグメント間の無音をカット"""
    keep_segments = []
    cut_regions = []

    prev_end = 0

    for seg in segments:
        seg_start = max(0, seg['start'] - config['PRE_PADDING'])
        seg_end = seg['end'] + config['POST_PADDING']

        gap = seg_start - prev_end

        if gap > config['MIN_SILENCE_TO_CUT']:
            # カットする（ただしKEEP_SILENCEだけ残す）
            cut_start = prev_end + config['KEEP_SILENCE'] / 2
            cut_end = seg_start - config['KEEP_SILENCE'] / 2

            if cut_end > cut_start:
                cut_regions.append({
                    'start': round(cut_start, 4),
                    'end': round(cut_end, 4),
                    'duration': round(cut_end - cut_start, 4),
                })
                # キープ区間を追加（前の余韻）
                if prev_end > 0:
                    keep_segments.append({
                        'start': round(prev_end, 4),
                        'end': round(cut_start, 4),
                    })
                # キープ区間を追加（セグメント）
                keep_segments.append({
                    'start': round(cut_end, 4),
                    'end': round(seg_end, 4),
                })
            else:
                # カットが短すぎる場合は全部キープ
                keep_segments.append({
                    'start': round(prev_end if prev_end > 0 else seg_start, 4),
                    'end': round(seg_end, 4),
                })
        else:
            # 無音が短いのでキープ
            if keep_segments and prev_end == keep_segments[-1]['end']:
                # 前のセグメントと連結
                keep_segments[-1]['end'] = round(seg_end, 4)
            else:
                keep_segments.append({
                    'start': round(prev_end if prev_end > 0 else seg_start, 4),
                    'end': round(seg_end, 4),
                })

        prev_end = seg_end

    # 最後のセグメント後
    if prev_end < total_duration:
        gap = total_duration - prev_end
        if gap > config['MIN_SILENCE_TO_CUT']:
            cut_regions.append({
                'start': round(prev_end + config['KEEP_SILENCE'] / 2, 4),
                'end': round(total_duration, 4),
                'duration': round(total_duration - prev_end - config['KEEP_SILENCE'] / 2, 4),
            })

    # キープセグメントをマージ
    if keep_segments:
        merged_keep = [keep_segments[0]]
        for seg in keep_segments[1:]:
            if seg['start'] <= merged_keep[-1]['end']:
                merged_keep[-1]['end'] = max(merged_keep[-1]['end'], seg['end'])
            else:
                merged_keep.append(seg)
        keep_segments = merged_keep

    # duration追加
    for seg in keep_segments:
        seg['duration'] = round(seg['end'] - seg['start'], 4)

    return keep_segments, cut_regions


def add_output_timeline(segments: list, fps: int) -> list:
    """出力タイムライン情報を追加"""
    output_time = 0
    output_frame = 0
    result = []

    for i, seg in enumerate(segments):
        duration_frames = round(seg['duration'] * fps)
        result.append({
            'index': i,
            'start': seg['start'],
            'end': seg['end'],
            'duration': seg['duration'],
            'startFrame': round(seg['start'] * fps),
            'endFrame': round(seg['end'] * fps),
            'outputStart': round(output_time, 4),
            'outputEnd': round(output_time + seg['duration'], 4),
            'outputStartFrame': output_frame,
            'outputEndFrame': output_frame + duration_frames,
        })
        output_time += seg['duration']
        output_frame += duration_frames

    return result


def main():
    print("=" * 60)
    print("Whisperセグメントベース 無音カット")
    print("=" * 60)

    total_duration = get_video_duration()
    print(f"\n動画長: {total_duration:.2f}秒 ({total_duration/60:.1f}分)")

    # Whisperセグメント読み込み
    print(f"\n[Step 1] Whisperセグメント読み込み...")
    segments = load_whisper_segments()
    print(f"  - セグメント数: {len(segments)}")

    # 近接セグメントをマージ（0.5秒以内）
    print(f"\n[Step 2] 近接セグメントをマージ...")
    merged = merge_close_segments(segments, 0.5)
    print(f"  - マージ後: {len(merged)}")

    # カット計算
    print(f"\n[Step 3] カット計算...")
    print(f"  - 最小カット無音: {CONFIG['MIN_SILENCE_TO_CUT']}秒")
    keep_segments, cut_regions = calculate_cuts(merged, total_duration, CONFIG)
    print(f"  - キープセグメント: {len(keep_segments)}")
    print(f"  - カット区間: {len(cut_regions)}")

    # 出力タイムライン追加
    final_segments = add_output_timeline(keep_segments, CONFIG['FPS'])

    # 統計
    kept_duration = sum(s['duration'] for s in final_segments)
    cut_duration = total_duration - kept_duration
    cut_percentage = (cut_duration / total_duration) * 100

    print(f"\n[統計]")
    print(f"  - 元の長さ: {total_duration:.1f}秒")
    print(f"  - カット後: {kept_duration:.1f}秒")
    print(f"  - 削減: {cut_duration:.1f}秒 ({cut_percentage:.1f}%)")
    print(f"  - 総出力フレーム: {final_segments[-1]['outputEndFrame'] if final_segments else 0}")

    # 出力
    output_data = {
        'segments': final_segments,
        'cutRegions': cut_regions,
        'stats': {
            'original_duration_sec': round(total_duration, 4),
            'kept_duration_sec': round(kept_duration, 4),
            'cut_duration_sec': round(cut_duration, 4),
            'cut_percentage': round(cut_percentage, 2),
            'segment_count': len(final_segments),
            'cut_region_count': len(cut_regions),
            'total_output_frames': final_segments[-1]['outputEndFrame'] if final_segments else 0,
        },
        'config': CONFIG,
    }

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    print(f"\n[出力] {OUTPUT_PATH}")

    print(f"\n最初の10セグメント:")
    for seg in final_segments[:10]:
        print(f"  [{seg['start']:.2f}s - {seg['end']:.2f}s] → [{seg['outputStart']:.2f}s - {seg['outputEnd']:.2f}s]")

    print("\n" + "=" * 60)
    print("完了！")
    print("=" * 60)


if __name__ == '__main__':
    main()
