#!/usr/bin/env python3
"""
正確なジェットカット - 映像も音声もフレーム単位で正確にカット
"""

import json
import subprocess
import tempfile
from pathlib import Path

BASE = Path('/Applications/project-C')
VIDEO_PATH = BASE / 'public' / 'main-video.mp4'
AUDIO_PATH = BASE / 'public' / 'audio_only.wav'
CUT_JSON = BASE / 'src' / 'cuts' / 'cut_segments.json'
OUTPUT_VIDEO = BASE / 'out' / 'full_jetcut_accurate.mp4'

def process_batch(segments_batch, batch_idx, temp_dir, is_video=True):
    """バッチをfilter_complexで処理"""
    filters = []
    concat_inputs = []

    input_file = VIDEO_PATH if is_video else AUDIO_PATH
    stream = '0:v' if is_video else '0:a'
    trim_cmd = 'trim' if is_video else 'atrim'
    setpts_cmd = 'setpts=PTS-STARTPTS' if is_video else 'asetpts=PTS-STARTPTS'
    prefix = 'v' if is_video else 'a'

    for i, seg in enumerate(segments_batch):
        filters.append(f"[{stream}]{trim_cmd}=start={seg['start']}:end={seg['end']},{setpts_cmd}[{prefix}{i}]")
        concat_inputs.append(f"[{prefix}{i}]")

    n = len(segments_batch)
    if is_video:
        filter_str = ";".join(filters) + f";{''.join(concat_inputs)}concat=n={n}:v=1:a=0[out]"
        output_file = temp_dir / f"video_batch_{batch_idx:03d}.mp4"
        cmd = [
            'ffmpeg', '-y', '-i', str(input_file),
            '-filter_complex', filter_str,
            '-map', '[out]',
            '-c:v', 'libx264', '-preset', 'fast', '-crf', '20',
            str(output_file)
        ]
    else:
        filter_str = ";".join(filters) + f";{''.join(concat_inputs)}concat=n={n}:v=0:a=1[out]"
        output_file = temp_dir / f"audio_batch_{batch_idx:03d}.wav"
        cmd = [
            'ffmpeg', '-y', '-i', str(input_file),
            '-filter_complex', filter_str,
            '-map', '[out]',
            '-c:a', 'pcm_s16le',
            str(output_file)
        ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    return output_file, result.returncode == 0

def main():
    with open(CUT_JSON) as f:
        data = json.load(f)

    segments = data['segments']
    stats = data['stats']

    print(f"=== 正確なジェットカット ===")
    print(f"セグメント数: {len(segments)}")
    print(f"出力予定: {stats['kept_duration_sec']/60:.1f}分")

    temp_dir = Path(tempfile.mkdtemp(prefix='jetcut_accurate_'))
    print(f"一時ディレクトリ: {temp_dir}")

    batch_size = 80  # 80セグメントずつ処理
    num_batches = (len(segments) + batch_size - 1) // batch_size

    try:
        # Step 1: 映像をバッチ処理
        print(f"\n[1/4] 映像処理中 ({num_batches}バッチ)...")
        video_parts = []
        for i in range(num_batches):
            start = i * batch_size
            end = min(start + batch_size, len(segments))
            batch = segments[start:end]

            output_file, success = process_batch(batch, i, temp_dir, is_video=True)
            if success:
                video_parts.append(output_file)
                print(f"   映像バッチ {i+1}/{num_batches} 完了")
            else:
                print(f"   映像バッチ {i+1} 失敗")
                return

        # Step 2: 音声をバッチ処理
        print(f"\n[2/4] 音声処理中 ({num_batches}バッチ)...")
        audio_parts = []
        for i in range(num_batches):
            start = i * batch_size
            end = min(start + batch_size, len(segments))
            batch = segments[start:end]

            output_file, success = process_batch(batch, i, temp_dir, is_video=False)
            if success:
                audio_parts.append(output_file)
                print(f"   音声バッチ {i+1}/{num_batches} 完了")
            else:
                print(f"   音声バッチ {i+1} 失敗")
                return

        # Step 3: バッチを結合
        print(f"\n[3/4] バッチ結合中...")

        # 映像結合
        video_list = temp_dir / "video_list.txt"
        with open(video_list, 'w') as f:
            for vp in video_parts:
                f.write(f"file '{vp}'\n")

        video_concat = temp_dir / "video_concat.mp4"
        subprocess.run([
            'ffmpeg', '-y', '-f', 'concat', '-safe', '0',
            '-i', str(video_list), '-c', 'copy', str(video_concat)
        ], capture_output=True)

        # 音声結合
        audio_list = temp_dir / "audio_list.txt"
        with open(audio_list, 'w') as f:
            for ap in audio_parts:
                f.write(f"file '{ap}'\n")

        audio_concat = temp_dir / "audio_concat.wav"
        subprocess.run([
            'ffmpeg', '-y', '-f', 'concat', '-safe', '0',
            '-i', str(audio_list), '-c', 'copy', str(audio_concat)
        ], capture_output=True)

        # Step 4: 最終出力
        print(f"\n[4/4] 最終出力生成中...")

        OUTPUT_VIDEO.parent.mkdir(parents=True, exist_ok=True)

        result = subprocess.run([
            'ffmpeg', '-y',
            '-i', str(video_concat),
            '-i', str(audio_concat),
            '-c:v', 'copy',
            '-c:a', 'aac', '-b:a', '192k',
            '-movflags', '+faststart',
            '-shortest',
            str(OUTPUT_VIDEO)
        ], capture_output=True, text=True)

        if result.returncode == 0 and OUTPUT_VIDEO.exists():
            size = OUTPUT_VIDEO.stat().st_size / (1024*1024)
            probe = subprocess.run([
                'ffprobe', '-v', 'quiet', '-show_entries', 'format=duration',
                '-of', 'csv=p=0', str(OUTPUT_VIDEO)
            ], capture_output=True, text=True)
            duration = float(probe.stdout.strip())

            print(f"\n成功!")
            print(f"出力: {OUTPUT_VIDEO}")
            print(f"サイズ: {size:.1f} MB")
            print(f"長さ: {duration/60:.1f}分 ({duration:.1f}秒)")
        else:
            print(f"\nエラー: {result.stderr}")

    finally:
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)
        print("\n一時ファイル削除完了")

if __name__ == '__main__':
    main()
