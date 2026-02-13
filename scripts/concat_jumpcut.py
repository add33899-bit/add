#!/usr/bin/env python3
"""
Concat方式でジャンプカットを実行するスクリプト
正確なフレーム境界でカットするために再エンコードを使用
"""
import json
import subprocess
import os
from pathlib import Path

# 設定
INPUT_VIDEO = "public/main-video.MOV"
OUTPUT_VIDEO = "public/main-video-cut.mp4"
SEGMENTS_DIR = "cuts/segments"
CONCAT_LIST = "cuts/concat_list.txt"

# セグメントディレクトリを作成
os.makedirs(SEGMENTS_DIR, exist_ok=True)

# カットリストを読み込み
with open('cuts/cut_list.json', 'r') as f:
    cut_data = json.load(f)

keep_segments = cut_data['keep_segments']

# 動画の長さを取得
result = subprocess.run([
    'ffprobe', '-v', 'error', '-show_entries', 'format=duration',
    '-of', 'default=noprint_wrappers=1:nokey=1', INPUT_VIDEO
], capture_output=True, text=True)
video_duration = float(result.stdout.strip())
print(f"動画の長さ: {video_duration:.2f}秒")

# 有効なセグメントをフィルタリング
valid_segments = []
for i, seg in enumerate(keep_segments):
    start = seg['start']
    end = seg['end']
    if end >= 999999:
        end = video_duration
    duration = end - start
    if duration >= 0.05:  # 0.05秒以上のセグメントのみ
        valid_segments.append({'start': start, 'end': end, 'duration': duration})

print(f"有効なセグメント数: {len(valid_segments)}")

# 各セグメントを切り出し（再エンコードで正確にカット）
print(f"\nセグメントを切り出し中...")
segment_files = []

for i, seg in enumerate(valid_segments):
    segment_file = f"{SEGMENTS_DIR}/seg_{i:04d}.mp4"
    segment_files.append(segment_file)

    cmd = [
        'ffmpeg', '-y',
        '-ss', str(seg['start']),
        '-t', str(seg['duration']),
        '-i', INPUT_VIDEO,
        '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
        '-c:a', 'aac', '-b:a', '192k',
        '-avoid_negative_ts', 'make_zero',
        '-fflags', '+genpts',
        segment_file
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  [{i+1}/{len(valid_segments)}] エラー: {seg['start']:.2f}s - {seg['end']:.2f}s")
        # 詳細エラーは表示しない
    else:
        print(f"  [{i+1}/{len(valid_segments)}] {seg['start']:.2f}s - {seg['end']:.2f}s ({seg['duration']:.2f}s)")

print(f"\n{len(segment_files)}個のセグメントを作成しました")

# concat リストを作成（mp4形式）
print("\nconcat リストを作成中...")
with open(CONCAT_LIST, 'w') as f:
    for seg_file in segment_files:
        # 相対パスを調整
        rel_path = os.path.relpath(seg_file, os.path.dirname(CONCAT_LIST))
        f.write(f"file '{rel_path}'\n")

# セグメントを結合（concat demuxer使用）
print("\nセグメントを結合中...")
cmd = [
    'ffmpeg', '-y', '-f', 'concat', '-safe', '0',
    '-i', CONCAT_LIST,
    '-c', 'copy',  # すでにエンコード済みなのでコピーでOK
    OUTPUT_VIDEO
]

result = subprocess.run(cmd, capture_output=True, text=True)
if result.returncode != 0:
    print("結合エラー:")
    print(result.stderr[:500])  # エラーの最初の部分だけ表示
else:
    output_size = os.path.getsize(OUTPUT_VIDEO) / (1024 * 1024)
    print(f"  出力: {OUTPUT_VIDEO} ({output_size:.1f} MB)")

# 結果を確認
result = subprocess.run([
    'ffprobe', '-v', 'error', '-show_entries', 'format=duration',
    '-of', 'default=noprint_wrappers=1:nokey=1', OUTPUT_VIDEO
], capture_output=True, text=True)

if result.returncode == 0:
    output_duration = float(result.stdout.strip())
    cut_amount = video_duration - output_duration
    print(f"\n完了!")
    print(f"  元の長さ: {video_duration:.2f}秒")
    print(f"  カット後: {output_duration:.2f}秒")
    print(f"  カット量: {cut_amount:.2f}秒")

    # 累積時間マッピングを保存（タイミング再計算用）
    print("\n累積時間マッピングを保存中...")
    mapping = []
    current_cut_time = 0
    for seg in valid_segments:
        mapping.append({
            'original_start': seg['start'],
            'original_end': seg['end'],
            'cut_start': current_cut_time,
            'cut_end': current_cut_time + seg['duration']
        })
        current_cut_time += seg['duration']

    with open('cuts/time_mapping.json', 'w') as f:
        json.dump({
            'mapping': mapping,
            'original_duration': video_duration,
            'cut_duration': output_duration
        }, f, indent=2)
    print("  cuts/time_mapping.json を保存しました")
