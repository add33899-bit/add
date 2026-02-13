#!/usr/bin/env python3
"""
音声振幅ベースの無音検出スクリプト

FFmpegのsilencedetectフィルターを使用して、
実際の音声波形から無音部分を検出します。

Whisperのタイムスタンプに依存しないため、
より正確なカット位置を特定できます。
"""

import subprocess
import json
import re
from pathlib import Path

# 設定
BASE = Path('/Applications/project-C')
VIDEO_PATH = BASE / 'public' / 'main-video.mp4'
OUTPUT_PATH = BASE / 'src' / 'cuts' / 'cut_segments.json'

# 無音検出パラメータ
CONFIG = {
    'FPS': 30,
    'SILENCE_THRESHOLD': -45,  # dB（緩和: -35→-45 発話を誤検出しないように）
    'SILENCE_DURATION': 0.5,   # 秒（延長: 0.3→0.5 短い息継ぎをカットしない）
    'PRE_PADDING': 0.20,       # 発話開始前のマージン（延長）
    'POST_PADDING': 0.15,      # 発話終了後のマージン（延長）
    'MIN_SPEECH_DURATION': 0.3, # 最小発話時間
    'MERGE_GAP': 0.20,         # この秒数以下の隙間は繋げる（延長）
}


def get_video_duration(video_path: Path) -> float:
    """動画の長さを取得"""
    cmd = [
        'ffprobe', '-v', 'quiet',
        '-show_entries', 'format=duration',
        '-of', 'csv=p=0',
        str(video_path)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return float(result.stdout.strip())


def detect_silence(video_path: Path, threshold_db: float, min_duration: float) -> list:
    """
    FFmpegのsilencedetectで無音区間を検出

    Returns: [{'start': float, 'end': float, 'duration': float}, ...]
    """
    print(f"\n[Step 1] 無音検出中...")
    print(f"  - 閾値: {threshold_db}dB")
    print(f"  - 最小継続時間: {min_duration}秒")

    cmd = [
        'ffmpeg', '-i', str(video_path),
        '-af', f'silencedetect=noise={threshold_db}dB:d={min_duration}',
        '-f', 'null', '-'
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    stderr = result.stderr

    # silencedetectの出力をパース
    # [silencedetect @ 0x...] silence_start: 0.000
    # [silencedetect @ 0x...] silence_end: 6.123 | silence_duration: 6.123

    silence_regions = []
    current_start = None

    for line in stderr.split('\n'):
        if 'silence_start:' in line:
            match = re.search(r'silence_start:\s*([\d.]+)', line)
            if match:
                current_start = float(match.group(1))

        elif 'silence_end:' in line:
            match = re.search(r'silence_end:\s*([\d.]+)', line)
            if match and current_start is not None:
                end = float(match.group(1))
                duration = end - current_start
                silence_regions.append({
                    'start': current_start,
                    'end': end,
                    'duration': duration
                })
                current_start = None

    # 動画終端まで無音が続く場合
    if current_start is not None:
        total_duration = get_video_duration(video_path)
        silence_regions.append({
            'start': current_start,
            'end': total_duration,
            'duration': total_duration - current_start
        })

    print(f"  - 検出された無音区間: {len(silence_regions)}")

    return silence_regions


def silence_to_speech_segments(silence_regions: list, total_duration: float) -> list:
    """
    無音区間から発話区間を計算

    無音の間を発話区間として抽出
    """
    print(f"\n[Step 2] 発話区間を計算中...")

    if not silence_regions:
        # 無音がなければ全体が発話
        return [{'start': 0, 'end': total_duration, 'duration': total_duration}]

    speech_segments = []
    prev_end = 0

    for silence in silence_regions:
        if silence['start'] > prev_end:
            # 前の無音終了から現在の無音開始まで = 発話区間
            speech_segments.append({
                'start': prev_end,
                'end': silence['start'],
                'duration': silence['start'] - prev_end
            })
        prev_end = silence['end']

    # 最後の無音後に発話があれば追加
    if prev_end < total_duration:
        speech_segments.append({
            'start': prev_end,
            'end': total_duration,
            'duration': total_duration - prev_end
        })

    print(f"  - 発話区間数: {len(speech_segments)}")

    return speech_segments


def apply_padding_and_merge(segments: list, config: dict) -> list:
    """
    パディングを適用し、近接セグメントをマージ
    """
    print(f"\n[Step 3] パディング適用とマージ...")
    print(f"  - PRE_PADDING: {config['PRE_PADDING']}秒")
    print(f"  - POST_PADDING: {config['POST_PADDING']}秒")
    print(f"  - MERGE_GAP: {config['MERGE_GAP']}秒")

    if not segments:
        return []

    # パディング適用
    padded = []
    for seg in segments:
        # 短すぎるセグメントはスキップ
        if seg['duration'] < config['MIN_SPEECH_DURATION']:
            continue

        padded.append({
            'start': max(0, seg['start'] - config['PRE_PADDING']),
            'end': seg['end'] + config['POST_PADDING'],
        })

    if not padded:
        return []

    # マージ
    merged = [padded[0].copy()]

    for seg in padded[1:]:
        gap = seg['start'] - merged[-1]['end']

        if gap <= config['MERGE_GAP']:
            # マージ
            merged[-1]['end'] = max(merged[-1]['end'], seg['end'])
        else:
            merged.append(seg.copy())

    # duration を計算
    for seg in merged:
        seg['duration'] = round(seg['end'] - seg['start'], 4)
        seg['start'] = round(seg['start'], 4)
        seg['end'] = round(seg['end'], 4)

    print(f"  - マージ後セグメント数: {len(merged)}")

    return merged


def add_output_timeline(segments: list, fps: int) -> list:
    """
    出力タイムライン情報を追加
    """
    print(f"\n[Step 4] 出力タイムライン計算...")

    output_time = 0
    output_frame = 0
    result = []

    for i, seg in enumerate(segments):
        duration_frames = round(seg['duration'] * fps)

        result.append({
            'index': i,
            # 元動画での位置
            'start': seg['start'],
            'end': seg['end'],
            'duration': seg['duration'],
            'startFrame': round(seg['start'] * fps),
            'endFrame': round(seg['end'] * fps),
            # カット後のタイムライン
            'outputStart': round(output_time, 4),
            'outputEnd': round(output_time + seg['duration'], 4),
            'outputStartFrame': output_frame,
            'outputEndFrame': output_frame + duration_frames,
        })

        output_time += seg['duration']
        output_frame += duration_frames

    return result


def calculate_cut_regions(segments: list, total_duration: float) -> list:
    """
    カット区間を計算
    """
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

    # 最後のセグメント後
    if prev_end < total_duration:
        cuts.append({
            'start': round(prev_end, 4),
            'end': round(total_duration, 4),
            'duration': round(total_duration - prev_end, 4)
        })

    return cuts


def main():
    print("=" * 60)
    print("音声振幅ベース 無音検出＆カット計算")
    print("=" * 60)

    # 動画の長さを取得
    total_duration = get_video_duration(VIDEO_PATH)
    print(f"\n入力動画: {VIDEO_PATH}")
    print(f"動画長: {total_duration:.2f}秒 ({total_duration/60:.1f}分)")

    # 無音検出
    silence_regions = detect_silence(
        VIDEO_PATH,
        CONFIG['SILENCE_THRESHOLD'],
        CONFIG['SILENCE_DURATION']
    )

    # 無音区間の統計
    if silence_regions:
        total_silence = sum(s['duration'] for s in silence_regions)
        print(f"  - 合計無音時間: {total_silence:.1f}秒 ({total_silence/total_duration*100:.1f}%)")

    # 発話区間を計算
    speech_segments = silence_to_speech_segments(silence_regions, total_duration)

    # パディングとマージ
    keep_segments = apply_padding_and_merge(speech_segments, CONFIG)

    # 出力タイムライン追加
    final_segments = add_output_timeline(keep_segments, CONFIG['FPS'])

    # カット区間計算
    cut_regions = calculate_cut_regions(final_segments, total_duration)

    # 統計
    kept_duration = sum(s['duration'] for s in final_segments)
    cut_duration = total_duration - kept_duration
    cut_percentage = (cut_duration / total_duration) * 100

    print(f"\n[統計]")
    print(f"  - 元の長さ: {total_duration:.1f}秒")
    print(f"  - カット後: {kept_duration:.1f}秒")
    print(f"  - 削減: {cut_duration:.1f}秒 ({cut_percentage:.1f}%)")
    print(f"  - セグメント数: {len(final_segments)}")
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

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    print(f"\n[出力] {OUTPUT_PATH}")

    # サンプル表示
    print(f"\n最初の10セグメント:")
    for seg in final_segments[:10]:
        print(f"  [{seg['start']:.2f}s - {seg['end']:.2f}s] "
              f"→ [{seg['outputStart']:.2f}s - {seg['outputEnd']:.2f}s]")

    print(f"\n最初の10カット区間:")
    for cut in cut_regions[:10]:
        print(f"  [{cut['start']:.2f}s - {cut['end']:.2f}s] ({cut['duration']:.2f}s削除)")

    print("\n" + "=" * 60)
    print("完了！")
    print("=" * 60)


if __name__ == '__main__':
    main()
