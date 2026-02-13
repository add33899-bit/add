#!/usr/bin/env python3
"""
FFmpegでジェットカット動画を生成 - v3
セグメントを個別に抽出してから結合（確実だが時間がかかる）
"""

import json
import subprocess
import tempfile
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = Path('/Applications/project-C')
VIDEO_PATH = BASE / 'public' / 'main-video.mp4'
AUDIO_PATH = BASE / 'public' / 'audio_only.wav'
CUT_JSON = BASE / 'src' / 'cuts' / 'cut_segments.json'
OUTPUT_VIDEO = BASE / 'out' / 'full_jetcut_v3.mp4'

def extract_segment(seg_data):
    """1つのセグメントを抽出"""
    i, seg, temp_dir, video_path, audio_path = seg_data
    start = seg['start']
    duration = seg['duration']

    video_out = temp_dir / f"v_{i:04d}.mp4"
    audio_out = temp_dir / f"a_{i:04d}.wav"

    # 動画セグメント抽出（映像のみ、再エンコード）
    video_cmd = [
        'ffmpeg', '-y', '-ss', str(start), '-i', str(video_path),
        '-t', str(duration), '-an',  # 音声なし
        '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '18',
        str(video_out)
    ]

    # 音声セグメント抽出
    audio_cmd = [
        'ffmpeg', '-y', '-ss', str(start), '-i', str(audio_path),
        '-t', str(duration), '-c:a', 'pcm_s16le',
        str(audio_out)
    ]

    subprocess.run(video_cmd, capture_output=True)
    subprocess.run(audio_cmd, capture_output=True)

    return i, video_out, audio_out

def main():
    with open(CUT_JSON) as f:
        data = json.load(f)

    segments = data['segments']
    stats = data['stats']

    print(f"=== FFmpeg Jet Cut v3 (セグメント個別抽出) ===")
    print(f"セグメント数: {len(segments)}")
    print(f"元動画: {stats['original_duration_sec']/60:.1f}分 → 出力: {stats['kept_duration_sec']/60:.1f}分")

    # 一時ディレクトリ作成
    temp_dir = Path(tempfile.mkdtemp(prefix='jetcut_'))
    print(f"\n一時ディレクトリ: {temp_dir}")

    try:
        # Step 1: 全セグメントを並列抽出
        print(f"\n[1/3] セグメント抽出中 (並列処理)...")

        seg_data_list = [
            (i, seg, temp_dir, VIDEO_PATH, AUDIO_PATH)
            for i, seg in enumerate(segments)
        ]

        video_files = []
        audio_files = []

        # 4並列で処理
        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = {executor.submit(extract_segment, sd): sd[0] for sd in seg_data_list}

            completed = 0
            for future in as_completed(futures):
                i, vf, af = future.result()
                video_files.append((i, vf))
                audio_files.append((i, af))
                completed += 1
                if completed % 50 == 0:
                    print(f"   {completed}/{len(segments)} 完了")

        # インデックス順にソート
        video_files.sort(key=lambda x: x[0])
        audio_files.sort(key=lambda x: x[0])

        print(f"   {len(segments)}/{len(segments)} 完了")

        # Step 2: concat リスト作成
        print(f"\n[2/3] セグメント結合中...")

        video_list = temp_dir / "video_list.txt"
        audio_list = temp_dir / "audio_list.txt"

        with open(video_list, 'w') as f:
            for _, vf in video_files:
                f.write(f"file '{vf}'\n")

        with open(audio_list, 'w') as f:
            for _, af in audio_files:
                f.write(f"file '{af}'\n")

        # 動画結合
        concat_video = temp_dir / "concat_video.mp4"
        subprocess.run([
            'ffmpeg', '-y', '-f', 'concat', '-safe', '0',
            '-i', str(video_list), '-c', 'copy', str(concat_video)
        ], capture_output=True)

        # 音声結合
        concat_audio = temp_dir / "concat_audio.wav"
        subprocess.run([
            'ffmpeg', '-y', '-f', 'concat', '-safe', '0',
            '-i', str(audio_list), '-c', 'copy', str(concat_audio)
        ], capture_output=True)

        # Step 3: 映像と音声を結合
        print(f"\n[3/3] 最終出力生成中...")

        OUTPUT_VIDEO.parent.mkdir(parents=True, exist_ok=True)

        final_cmd = [
            'ffmpeg', '-y',
            '-i', str(concat_video),
            '-i', str(concat_audio),
            '-c:v', 'libx264', '-preset', 'medium', '-crf', '20',
            '-c:a', 'aac', '-b:a', '192k',
            '-movflags', '+faststart',
            '-shortest',
            str(OUTPUT_VIDEO)
        ]

        result = subprocess.run(final_cmd, capture_output=True, text=True)

        if result.returncode == 0 and OUTPUT_VIDEO.exists():
            size = OUTPUT_VIDEO.stat().st_size / (1024*1024)
            probe_cmd = ['ffprobe', '-v', 'quiet', '-show_entries',
                        'format=duration', '-of', 'csv=p=0', str(OUTPUT_VIDEO)]
            duration = float(subprocess.run(probe_cmd, capture_output=True, text=True).stdout.strip())

            print(f"\n成功!")
            print(f"出力: {OUTPUT_VIDEO}")
            print(f"サイズ: {size:.1f} MB")
            print(f"長さ: {duration/60:.1f}分")
        else:
            print(f"\nエラー: {result.stderr[:500]}")

    finally:
        # 一時ファイル削除
        print(f"\n一時ファイル削除中...")
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)

    print("\n完了!")

if __name__ == '__main__':
    main()
