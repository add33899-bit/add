#!/usr/bin/env python3
"""
FFmpegでジェットカット動画を生成 - 改良版
動画と音声を別々に処理してから結合
"""

import json
import subprocess
import tempfile
from pathlib import Path

BASE = Path('/Applications/project-C')
VIDEO_PATH = BASE / 'public' / 'main-video.mp4'
AUDIO_PATH = BASE / 'public' / 'audio_only.wav'
CUT_JSON = BASE / 'src' / 'cuts' / 'cut_segments.json'
OUTPUT_VIDEO = BASE / 'out' / 'full_jetcut_v2.mp4'

def main():
    with open(CUT_JSON) as f:
        data = json.load(f)

    segments = data['segments']
    stats = data['stats']

    print(f"=== FFmpeg Jet Cut v2 ===")
    print(f"セグメント数: {len(segments)}")
    print(f"元動画: {stats['original_duration_sec']/60:.1f}分")
    print(f"出力予定: {stats['kept_duration_sec']/60:.1f}分")

    # Step 1: 動画用のフィルターを構築（映像のみ）
    print("\n[1/4] フィルター構築中...")

    video_filters = []
    audio_filters = []
    video_concat_inputs = []
    audio_concat_inputs = []

    for i, seg in enumerate(segments):
        start = seg['start']
        end = seg['end']
        duration = seg['duration']

        # 映像フィルター: trim + setpts
        video_filters.append(
            f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS[v{i}]"
        )
        video_concat_inputs.append(f"[v{i}]")

        # 音声フィルター: atrim + asetpts (audio_only.wavから)
        audio_filters.append(
            f"[1:a]atrim=start={start}:end={end},asetpts=PTS-STARTPTS[a{i}]"
        )
        audio_concat_inputs.append(f"[a{i}]")

    # concat フィルター
    video_concat = f"{''.join(video_concat_inputs)}concat=n={len(segments)}:v=1:a=0[outv]"
    audio_concat = f"{''.join(audio_concat_inputs)}concat=n={len(segments)}:v=0:a=1[outa]"

    # 全フィルターを結合
    filter_complex = ";".join(video_filters + audio_filters + [video_concat, audio_concat])

    # フィルターをファイルに保存（コマンドライン長さ制限回避）
    with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
        filter_file = f.name
        f.write(filter_complex)

    print(f"   フィルターファイル: {filter_file}")
    print(f"   フィルター長: {len(filter_complex)} 文字")

    # Step 2: FFmpeg実行
    print("\n[2/4] FFmpeg実行中...")

    OUTPUT_VIDEO.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        'ffmpeg', '-y',
        '-i', str(VIDEO_PATH),      # 入力0: 動画（映像用）
        '-i', str(AUDIO_PATH),      # 入力1: 音声ファイル
        '-filter_complex_script', filter_file,
        '-map', '[outv]',
        '-map', '[outa]',
        '-c:v', 'libx264',
        '-preset', 'medium',
        '-crf', '20',
        '-c:a', 'aac',
        '-b:a', '192k',
        '-movflags', '+faststart',
        str(OUTPUT_VIDEO)
    ]

    print(f"   出力: {OUTPUT_VIDEO}")

    try:
        result = subprocess.run(cmd, capture_output=False, text=True)

        if result.returncode == 0:
            size = OUTPUT_VIDEO.stat().st_size / (1024*1024)
            print(f"\n[3/4] 成功!")
            print(f"   出力ファイル: {OUTPUT_VIDEO}")
            print(f"   サイズ: {size:.1f} MB")

            # 長さ確認
            probe_cmd = ['ffprobe', '-v', 'quiet', '-show_entries',
                        'format=duration', '-of', 'csv=p=0', str(OUTPUT_VIDEO)]
            duration = float(subprocess.run(probe_cmd, capture_output=True, text=True).stdout.strip())
            print(f"   長さ: {duration/60:.1f}分 ({duration:.1f}秒)")
        else:
            print(f"\n[エラー] FFmpegが失敗しました")
    finally:
        Path(filter_file).unlink()

    print("\n[4/4] 完了!")

if __name__ == '__main__':
    main()
