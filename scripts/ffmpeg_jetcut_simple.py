#!/usr/bin/env python3
"""
シンプルなジェットカット - 動画と音声を別々に処理
"""

import json
import subprocess
import tempfile
from pathlib import Path

BASE = Path('/Applications/project-C')
VIDEO_PATH = BASE / 'public' / 'main-video.mp4'
AUDIO_PATH = BASE / 'public' / 'audio_only.wav'
CUT_JSON = BASE / 'src' / 'cuts' / 'cut_segments.json'
OUTPUT_VIDEO = BASE / 'out' / 'full_jetcut_final.mp4'

def main():
    with open(CUT_JSON) as f:
        data = json.load(f)

    segments = data['segments']
    stats = data['stats']

    print(f"=== シンプル Jet Cut ===")
    print(f"セグメント数: {len(segments)}")
    print(f"出力予定: {stats['kept_duration_sec']/60:.1f}分")

    temp_dir = Path(tempfile.mkdtemp(prefix='jetcut_'))
    print(f"一時ディレクトリ: {temp_dir}")

    try:
        # Step 1: 動画をセグメントごとにカット（音声なし）
        print("\n[1/4] 動画カット中（concat demuxer）...")

        video_list = temp_dir / "video_list.txt"
        with open(video_list, 'w') as f:
            for seg in segments:
                f.write(f"file '{VIDEO_PATH}'\n")
                f.write(f"inpoint {seg['start']}\n")
                f.write(f"outpoint {seg['end']}\n")

        video_only = temp_dir / "video_only.mp4"
        cmd_video = [
            'ffmpeg', '-y',
            '-f', 'concat', '-safe', '0', '-i', str(video_list),
            '-an',  # 音声なし
            '-c:v', 'libx264', '-preset', 'fast', '-crf', '20',
            str(video_only)
        ]

        print("   映像処理中...")
        result = subprocess.run(cmd_video, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"   エラー: {result.stderr[-300:]}")
            return

        # Step 2: 音声をセグメントごとにカット
        print("\n[2/4] 音声カット中（filter_complex）...")

        # 音声用のフィルター（セグメント数が多いので分割処理）
        batch_size = 100
        audio_parts = []

        for batch_start in range(0, len(segments), batch_size):
            batch_end = min(batch_start + batch_size, len(segments))
            batch = segments[batch_start:batch_end]

            # このバッチのフィルターを作成
            filters = []
            concat_inputs = []
            for i, seg in enumerate(batch):
                filters.append(f"[0:a]atrim=start={seg['start']}:end={seg['end']},asetpts=PTS-STARTPTS[a{i}]")
                concat_inputs.append(f"[a{i}]")

            filter_str = ";".join(filters) + f";{''.join(concat_inputs)}concat=n={len(batch)}:v=0:a=1[out]"

            audio_part = temp_dir / f"audio_part_{batch_start}.wav"
            cmd_audio = [
                'ffmpeg', '-y', '-i', str(AUDIO_PATH),
                '-filter_complex', filter_str,
                '-map', '[out]',
                '-c:a', 'pcm_s16le',
                str(audio_part)
            ]

            subprocess.run(cmd_audio, capture_output=True)
            audio_parts.append(audio_part)
            print(f"   バッチ {batch_start//batch_size + 1}/{(len(segments)-1)//batch_size + 1} 完了")

        # Step 3: 音声パーツを結合
        print("\n[3/4] 音声パーツ結合中...")

        if len(audio_parts) > 1:
            audio_concat_list = temp_dir / "audio_concat.txt"
            with open(audio_concat_list, 'w') as f:
                for ap in audio_parts:
                    f.write(f"file '{ap}'\n")

            audio_final = temp_dir / "audio_final.wav"
            subprocess.run([
                'ffmpeg', '-y', '-f', 'concat', '-safe', '0',
                '-i', str(audio_concat_list), '-c', 'copy', str(audio_final)
            ], capture_output=True)
        else:
            audio_final = audio_parts[0]

        # Step 4: 動画と音声を結合
        print("\n[4/4] 最終出力生成中...")

        OUTPUT_VIDEO.parent.mkdir(parents=True, exist_ok=True)

        cmd_final = [
            'ffmpeg', '-y',
            '-i', str(video_only),
            '-i', str(audio_final),
            '-c:v', 'copy',  # 動画は再エンコードしない
            '-c:a', 'aac', '-b:a', '192k',
            '-movflags', '+faststart',
            '-shortest',
            str(OUTPUT_VIDEO)
        ]

        result = subprocess.run(cmd_final, capture_output=True, text=True)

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
