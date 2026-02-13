#!/usr/bin/env python3
"""
精密ジャンプカット - 映像・音声両方を再エンコードして完璧な同期を実現
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


def get_video_duration(video_path: str) -> float:
    """動画の長さを取得"""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        video_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return float(result.stdout.strip())


def detect_silence(video_path: str, silence_db: int = -45, min_duration: float = 0.08) -> list:
    """無音区間を検出"""
    cmd = [
        "ffmpeg", "-i", video_path,
        "-af", f"silencedetect=noise={silence_db}dB:d={min_duration}",
        "-f", "null", "-"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    output = result.stderr

    silences = []
    current_start = None

    for line in output.split('\n'):
        start_match = re.search(r'silence_start: ([\d.]+)', line)
        if start_match:
            current_start = float(start_match.group(1))

        end_match = re.search(r'silence_end: ([\d.]+)', line)
        if end_match and current_start is not None:
            end_time = float(end_match.group(1))
            silences.append({
                "start": current_start,
                "end": end_time
            })
            current_start = None

    return silences


def generate_keep_segments(silences: list, video_duration: float, margin: float = 0.05) -> list:
    """保持するセグメントを生成"""
    keep_segments = []
    last_end = 0.0

    for silence in silences:
        if silence["start"] > last_end + 0.05:
            seg_start = max(0, last_end - margin)
            seg_end = min(video_duration, silence["start"] + margin)
            keep_segments.append({
                "start": seg_start,
                "end": seg_end
            })
        last_end = silence["end"]

    if last_end < video_duration:
        seg_start = max(0, last_end - margin)
        keep_segments.append({
            "start": seg_start,
            "end": video_duration
        })

    # 重複をマージ
    merged = []
    for seg in keep_segments:
        if merged and seg["start"] <= merged[-1]["end"]:
            merged[-1]["end"] = max(merged[-1]["end"], seg["end"])
        else:
            merged.append(seg.copy())

    return [s for s in merged if s["end"] - s["start"] >= 0.05]


def create_jumpcut_video(input_video: str, output_video: str, segments: list, temp_dir: str):
    """
    concat demuxer + 再エンコードで完璧な同期
    """
    # 1. 各セグメントを個別ファイルに抽出（両方再エンコード）
    segment_files = []
    print(f"  セグメント抽出中... ({len(segments)}個)")

    for i, seg in enumerate(segments):
        output_file = os.path.join(temp_dir, f"seg_{i:04d}.mp4")
        segment_files.append(output_file)

        # 映像・音声両方を再エンコード
        cmd = [
            'ffmpeg', '-y', '-loglevel', 'error',
            '-ss', str(seg['start']),
            '-i', input_video,
            '-t', str(seg['end'] - seg['start']),
            '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
            '-c:a', 'aac', '-b:a', '192k',
            '-avoid_negative_ts', 'make_zero',
            '-fflags', '+genpts',
            output_file
        ]
        subprocess.run(cmd, capture_output=True)

        if (i + 1) % 50 == 0:
            print(f"    進捗: {i + 1}/{len(segments)}")

    print(f"    進捗: {len(segments)}/{len(segments)}")

    # 2. concat demuxer用のリストファイルを作成
    list_file = os.path.join(temp_dir, "concat_list.txt")
    with open(list_file, 'w') as f:
        for seg_file in segment_files:
            f.write(f"file '{seg_file}'\n")

    # 3. concat demuxerで結合（ストリームコピー）
    print("  セグメント結合中...")
    concat_cmd = [
        'ffmpeg', '-y', '-loglevel', 'error',
        '-f', 'concat', '-safe', '0',
        '-i', list_file,
        '-c', 'copy',
        '-movflags', '+faststart',
        output_video
    ]
    subprocess.run(concat_cmd, capture_output=True)


def main():
    parser = argparse.ArgumentParser(description="精密ジャンプカット")
    parser.add_argument("input_video", help="入力動画")
    parser.add_argument("-o", "--output", help="出力動画")
    parser.add_argument("--silence-db", type=int, default=-45, help="無音判定閾値(dB)")
    parser.add_argument("--min-silence", type=float, default=0.08, help="最小無音時間(秒)")
    parser.add_argument("--margin", type=float, default=0.05, help="カット前後のマージン(秒)")

    args = parser.parse_args()

    input_path = Path(args.input_video)
    if args.output:
        output_path = Path(args.output)
    else:
        output_path = input_path.parent / f"{input_path.stem}-cut.mp4"

    print("=" * 60)
    print("精密ジャンプカット（完全再エンコード版）")
    print("=" * 60)
    print(f"入力: {input_path}")
    print(f"出力: {output_path}")
    print()

    temp_dir = tempfile.mkdtemp(prefix="precise_jumpcut_")

    try:
        # 1. 無音検出
        print("[Step 1] 無音検出")
        print("-" * 40)
        video_duration = get_video_duration(str(input_path))
        print(f"  動画長: {video_duration:.1f}秒")

        silences = detect_silence(str(input_path), args.silence_db, args.min_silence)
        total_silence = sum(s["end"] - s["start"] for s in silences)
        print(f"  無音区間: {len(silences)}個 ({total_silence:.1f}秒)")
        print()

        # 2. 保持セグメント生成
        print("[Step 2] セグメント生成")
        print("-" * 40)
        segments = generate_keep_segments(silences, video_duration, args.margin)
        print(f"  有効セグメント: {len(segments)}個")
        print()

        # 3. ジャンプカット動画作成
        print("[Step 3] ジャンプカット（再エンコード）")
        print("-" * 40)
        create_jumpcut_video(str(input_path), str(output_path), segments, temp_dir)

        # 結果
        cut_duration = get_video_duration(str(output_path))
        print()
        print("=" * 60)
        print("完了")
        print("=" * 60)
        print(f"  元動画: {video_duration:.1f}秒")
        print(f"  カット後: {cut_duration:.1f}秒")
        print(f"  削除: {video_duration - cut_duration:.1f}秒")
        print(f"  出力: {output_path}")

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
