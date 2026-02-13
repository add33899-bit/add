#!/usr/bin/env python3
"""
正確なジャンプカットスクリプト

keep_segmentsを使って動画を正確にカットする
- 各セグメントをtrimで抽出
- concatで結合
- 音声と映像の同期を保つ
"""

import json
import subprocess
import os
import sys

def main():
    input_video = "/Applications/seminarbefore/public/main-video.MOV"
    output_video = "/Applications/seminarbefore/public/main-video-cut.mp4"
    cut_list_path = "/Applications/seminarbefore/cuts/cut_list.json"
    temp_dir = "/Applications/seminarbefore/cuts/temp_segments"

    # 一時ディレクトリ作成
    os.makedirs(temp_dir, exist_ok=True)

    # カットリスト読み込み
    with open(cut_list_path, 'r') as f:
        cut_data = json.load(f)

    keep_segments = cut_data['keep_segments']

    # 最後のセグメント（999999終端）を元動画の長さに修正
    result = subprocess.run([
        'ffprobe', '-v', 'error', '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1', input_video
    ], capture_output=True, text=True)
    video_duration = float(result.stdout.strip())
    print(f"元動画の長さ: {video_duration:.2f}秒")

    # 最後のセグメントの終端を修正
    for seg in keep_segments:
        if seg['end'] > video_duration:
            seg['end'] = video_duration

    # 短すぎるセグメントを除外（0.1秒未満）
    valid_segments = [
        seg for seg in keep_segments
        if seg['end'] - seg['start'] >= 0.1
    ]

    print(f"有効なセグメント数: {len(valid_segments)}")

    # 各セグメントを抽出
    segment_files = []
    total_duration = 0

    for i, seg in enumerate(valid_segments):
        start = seg['start']
        duration = seg['end'] - seg['start']
        total_duration += duration

        output_file = os.path.join(temp_dir, f"seg_{i:04d}.mp4")
        segment_files.append(output_file)

        print(f"セグメント {i+1}/{len(valid_segments)}: {start:.3f}s - {seg['end']:.3f}s ({duration:.3f}s)")

        # ffmpegでセグメント抽出（再エンコード）
        cmd = [
            'ffmpeg', '-y',
            '-ss', str(start),
            '-i', input_video,
            '-t', str(duration),
            '-c:v', 'libx264',
            '-preset', 'fast',
            '-crf', '18',
            '-c:a', 'aac',
            '-b:a', '192k',
            '-avoid_negative_ts', 'make_zero',
            output_file
        ]

        subprocess.run(cmd, capture_output=True)

    print(f"\n予想される出力時間: {total_duration:.2f}秒")

    # concat用ファイルリスト作成
    concat_list_path = os.path.join(temp_dir, "concat_list.txt")
    with open(concat_list_path, 'w') as f:
        for seg_file in segment_files:
            f.write(f"file '{seg_file}'\n")

    # セグメントを結合
    print("\nセグメントを結合中...")
    concat_cmd = [
        'ffmpeg', '-y',
        '-f', 'concat',
        '-safe', '0',
        '-i', concat_list_path,
        '-c:v', 'libx264',
        '-preset', 'fast',
        '-crf', '18',
        '-c:a', 'aac',
        '-b:a', '192k',
        output_video
    ]

    result = subprocess.run(concat_cmd, capture_output=True, text=True)

    if result.returncode != 0:
        print(f"エラー: {result.stderr}")
        return 1

    # 出力動画の長さを確認
    result = subprocess.run([
        'ffprobe', '-v', 'error', '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1', output_video
    ], capture_output=True, text=True)
    actual_duration = float(result.stdout.strip())

    print(f"\n完了!")
    print(f"元動画: {video_duration:.2f}秒")
    print(f"カット後: {actual_duration:.2f}秒")
    print(f"カットされた時間: {video_duration - actual_duration:.2f}秒")
    print(f"出力ファイル: {output_video}")

    # 一時ファイル削除（オプション）
    cleanup = input("\n一時ファイルを削除しますか？ (y/n): ")
    if cleanup.lower() == 'y':
        import shutil
        shutil.rmtree(temp_dir)
        print("一時ファイルを削除しました")

    return 0

if __name__ == "__main__":
    sys.exit(main())
