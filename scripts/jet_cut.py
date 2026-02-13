#!/usr/bin/env python3
"""
ジェットカット（無音カット）スクリプト

ffmpegを使用して動画の無音部分を自動カットします。
trim/atrim + concat filter を使用して音ズレを防止。

使用例:
    python scripts/jet_cut.py public/main-video.mp4
    python scripts/jet_cut.py public/main-video.mp4 -o public/edited.mp4
    python scripts/jet_cut.py public/main-video.mp4 -t -30dB -d 0.5 -m 0.1
"""

import subprocess
import re
import os
import sys
import argparse
import tempfile
import shutil


def parse_args():
    """引数をパース"""
    parser = argparse.ArgumentParser(
        description='動画の無音部分を自動カット（ジェットカット）'
    )
    parser.add_argument(
        'input',
        nargs='?',
        default='public/main-video.mp4',
        help='入力動画ファイル（デフォルト: public/main-video.mp4）'
    )
    parser.add_argument(
        '-o', '--output',
        default='public/main-video-cut.mp4',
        help='出力動画ファイル（デフォルト: public/main-video-cut.mp4）'
    )
    parser.add_argument(
        '-t', '--threshold',
        default='-25dB',
        help='無音しきい値（デフォルト: -25dB）'
    )
    parser.add_argument(
        '-d', '--min-silence',
        type=float,
        default=0.08,
        help='最小無音時間（秒）（デフォルト: 0.08）'
    )
    parser.add_argument(
        '-m', '--margin',
        type=float,
        default=0.02,
        help='冒頭・語尾マージン（秒）（デフォルト: 0.02）'
    )
    return parser.parse_args()


def detect_silence(input_file, threshold, min_silence):
    """ffmpegで無音区間を検出"""
    print(f"無音区間を検出中... (しきい値: {threshold}, 最小無音時間: {min_silence}秒)")

    cmd = [
        "ffmpeg", "-i", input_file,
        "-af", f"silencedetect=noise={threshold}:d={min_silence}",
        "-f", "null", "-"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    output = result.stderr

    # 動画の長さを取得
    duration_match = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", output)
    if not duration_match:
        print("エラー: 動画の長さを取得できませんでした")
        sys.exit(1)

    h, m, s = duration_match.groups()
    total_duration = int(h) * 3600 + int(m) * 60 + float(s)

    # 無音区間を抽出
    silence_starts = [float(s) for s in re.findall(r"silence_start: ([\d.]+)", output)]
    silence_ends = [float(e) for e in re.findall(r"silence_end: ([\d.]+)", output)]

    print(f"動画の長さ: {total_duration:.1f}秒 ({total_duration/60:.1f}分)")
    print(f"検出された無音区間: {len(silence_starts)}個")

    return total_duration, silence_starts, silence_ends


def calculate_speech_segments(total_duration, silence_starts, silence_ends, margin):
    """有音区間を計算"""
    speech_segments = []
    current_pos = 0

    # margin を前後で分ける（前=margin, 後=margin*0.7）
    margin_before = margin
    margin_after = max(margin * 0.7, 0.02)

    for start, end in zip(silence_starts, silence_ends):
        if current_pos < start:
            segment_start = current_pos
            segment_end = start + margin_after  # 語尾マージン
            if segment_end - segment_start > 0.1:  # 0.1秒以上のセグメントのみ
                speech_segments.append((segment_start, segment_end))
        current_pos = end - margin_before  # 冒頭マージン

    # 最後のセグメント
    if current_pos < total_duration:
        speech_segments.append((current_pos, total_duration))

    # 予想時間を計算
    total_speech = sum(end - start for start, end in speech_segments)
    print(f"有音セグメント: {len(speech_segments)}個")
    print(f"カット後の予想時間: {total_speech:.1f}秒 ({total_speech/60:.1f}分)")

    return speech_segments


def process_batch(input_file, segments, output_file):
    """バッチをtrim/atrim + concat filterで処理"""
    filter_parts = []
    concat_inputs = []

    for i, (start, end) in enumerate(segments):
        filter_parts.append(f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS[v{i}];")
        filter_parts.append(f"[0:a]atrim=start={start}:end={end},asetpts=PTS-STARTPTS[a{i}];")
        concat_inputs.append(f"[v{i}][a{i}]")

    filter_complex = "".join(filter_parts)
    filter_complex += f"{''.join(concat_inputs)}concat=n={len(segments)}:v=1:a=1[outv][outa]"

    cmd = [
        "ffmpeg", "-y", "-i", input_file,
        "-filter_complex", filter_complex,
        "-map", "[outv]", "-map", "[outa]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k",
        "-vsync", "cfr", "-r", "30",
        output_file
    ]
    subprocess.run(cmd, capture_output=True, check=True)


def merge_batches(batch_files, output_file):
    """複数バッチをconcat filterで結合"""
    if len(batch_files) == 1:
        shutil.copy(batch_files[0], output_file)
        return

    inputs = []
    concat_inputs = []

    for i, bf in enumerate(batch_files):
        inputs.extend(["-i", bf])
        concat_inputs.append(f"[{i}:v][{i}:a]")

    filter_complex = f"{''.join(concat_inputs)}concat=n={len(batch_files)}:v=1:a=1[outv][outa]"

    cmd = ["ffmpeg", "-y"] + inputs + [
        "-filter_complex", filter_complex,
        "-map", "[outv]", "-map", "[outa]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k",
        "-vsync", "cfr", "-r", "30",
        output_file
    ]
    subprocess.run(cmd, capture_output=True, check=True)


def jet_cut(input_file, output_file, threshold, min_silence, margin):
    """ジェットカットのメイン処理"""
    # 入力ファイルの確認
    if not os.path.exists(input_file):
        print(f"エラー: 入力ファイルが見つかりません: {input_file}")
        sys.exit(1)

    # 無音検出
    total_duration, silence_starts, silence_ends = detect_silence(
        input_file, threshold, min_silence
    )

    if not silence_starts:
        print("無音区間が見つかりませんでした。処理をスキップします。")
        shutil.copy(input_file, output_file)
        return

    # 有音区間を計算
    speech_segments = calculate_speech_segments(
        total_duration, silence_starts, silence_ends, margin
    )

    # バッチ処理
    batch_size = 30
    temp_dir = tempfile.mkdtemp()
    batch_files = []

    print("\nジェットカット処理中...")

    try:
        for batch_idx in range(0, len(speech_segments), batch_size):
            batch_segments = speech_segments[batch_idx:batch_idx + batch_size]
            batch_file = os.path.join(temp_dir, f"batch_{batch_idx:04d}.mp4")
            batch_files.append(batch_file)

            process_batch(input_file, batch_segments, batch_file)

            batch_num = batch_idx // batch_size + 1
            total_batches = (len(speech_segments) + batch_size - 1) // batch_size
            print(f"  バッチ {batch_num}/{total_batches} 完了")

        # バッチを結合
        print("\nバッチを結合中...")
        merge_batches(batch_files, output_file)

    finally:
        # 一時ファイルを削除
        shutil.rmtree(temp_dir)

    # 結果を表示
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", output_file],
        capture_output=True, text=True
    )
    final_duration = float(result.stdout.strip())

    print(f"\n完了!")
    print(f"元の動画: {total_duration:.1f}秒 ({total_duration/60:.1f}分)")
    print(f"カット後: {final_duration:.1f}秒 ({final_duration/60:.1f}分)")
    print(f"削減率: {(1 - final_duration/total_duration) * 100:.1f}%")
    print(f"出力ファイル: {output_file}")


def main():
    args = parse_args()

    print("=" * 50)
    print("ジェットカット（無音カット）")
    print("=" * 50)
    print(f"入力: {args.input}")
    print(f"出力: {args.output}")
    print(f"しきい値: {args.threshold}")
    print(f"最小無音時間: {args.min_silence}秒")
    print(f"マージン: {args.margin}秒")
    print("=" * 50)
    print()

    jet_cut(
        args.input,
        args.output,
        args.threshold,
        args.min_silence,
        args.margin
    )


if __name__ == "__main__":
    main()
