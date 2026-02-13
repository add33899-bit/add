#!/usr/bin/env python3
"""
高速ジャンプカットスクリプト

filter_complexを使って1パスで処理する
- trim/atrimで各セグメントをカット
- concat で結合
- setptsで正確なタイミング調整
"""

import json
import subprocess
import sys

def main():
    input_video = "/Applications/seminarbefore/public/main-video.MOV"
    output_video = "/Applications/seminarbefore/public/main-video-cut.mp4"
    cut_list_path = "/Applications/seminarbefore/cuts/cut_list.json"

    # カットリスト読み込み
    with open(cut_list_path, 'r') as f:
        cut_data = json.load(f)

    keep_segments = cut_data['keep_segments']

    # 元動画の長さを取得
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

    # 短すぎるセグメントを除外（0.05秒未満）
    valid_segments = [
        seg for seg in keep_segments
        if seg['end'] - seg['start'] >= 0.05
    ]

    print(f"有効なセグメント数: {len(valid_segments)}")

    # filter_complex を構築
    video_filters = []
    audio_filters = []
    concat_inputs = []

    for i, seg in enumerate(valid_segments):
        start = seg['start']
        end = seg['end']

        # ビデオトリム
        video_filters.append(
            f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS[v{i}]"
        )

        # オーディオトリム
        audio_filters.append(
            f"[0:a]atrim=start={start}:end={end},asetpts=PTS-STARTPTS[a{i}]"
        )

        concat_inputs.append(f"[v{i}][a{i}]")

    # concat フィルター
    concat_filter = "".join(concat_inputs) + f"concat=n={len(valid_segments)}:v=1:a=1[outv][outa]"

    # 全フィルターを結合
    all_filters = ";".join(video_filters + audio_filters + [concat_filter])

    # 合計時間を計算
    total_duration = sum(seg['end'] - seg['start'] for seg in valid_segments)
    print(f"予想される出力時間: {total_duration:.2f}秒")

    # ffmpegコマンド実行
    print("\nジャンプカット実行中...")
    cmd = [
        'ffmpeg', '-y',
        '-i', input_video,
        '-filter_complex', all_filters,
        '-map', '[outv]',
        '-map', '[outa]',
        '-c:v', 'libx264',
        '-preset', 'fast',
        '-crf', '18',
        '-c:a', 'aac',
        '-b:a', '192k',
        output_video
    ]

    # 進捗表示のため、stderrをリアルタイム出力
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True
    )

    # 出力をキャプチャ
    stdout, stderr = process.communicate()

    if process.returncode != 0:
        print(f"エラー発生:")
        print(stderr[-2000:] if len(stderr) > 2000 else stderr)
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

    return 0

if __name__ == "__main__":
    sys.exit(main())
