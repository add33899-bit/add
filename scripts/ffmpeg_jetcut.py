#!/usr/bin/env python3
"""
FFmpegでジェットカット動画を直接生成
Remotionより効率的で、ディスク使用量が少ない
"""

import json
import subprocess
import tempfile
from pathlib import Path

BASE = Path('/Applications/project-C')
VIDEO_PATH = BASE / 'public' / 'main-video.mp4'
AUDIO_PATH = BASE / 'public' / 'audio_only.wav'
CUT_JSON = BASE / 'src' / 'cuts' / 'cut_segments.json'
OUTPUT_VIDEO = BASE / 'out' / 'full_jetcut.mp4'

def main():
    # カットセグメントを読み込み
    with open(CUT_JSON) as f:
        data = json.load(f)

    segments = data['segments']
    stats = data['stats']

    print(f"=== FFmpeg Jet Cut ===")
    print(f"セグメント数: {len(segments)}")
    print(f"元動画: {stats['original_duration_sec']/60:.1f}分")
    print(f"出力予定: {stats['kept_duration_sec']/60:.1f}分")
    print(f"削減率: {stats['cut_percentage']:.1f}%")

    # 一時ファイルリストを作成（FFmpeg concat demuxer用）
    with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
        list_file = f.name
        for seg in segments:
            # concat demuxerフォーマット
            f.write(f"file '{VIDEO_PATH}'\n")
            f.write(f"inpoint {seg['start']}\n")
            f.write(f"outpoint {seg['end']}\n")

    print(f"\n一時ファイル: {list_file}")

    # 出力ディレクトリ確認
    OUTPUT_VIDEO.parent.mkdir(parents=True, exist_ok=True)

    # FFmpegコマンド
    cmd = [
        'ffmpeg', '-y',
        '-f', 'concat',
        '-safe', '0',
        '-i', list_file,
        '-c:v', 'libx264',
        '-preset', 'medium',
        '-crf', '20',
        '-c:a', 'aac',
        '-b:a', '192k',
        '-movflags', '+faststart',
        str(OUTPUT_VIDEO)
    ]

    print(f"\nFFmpeg実行中...")
    print(f"出力: {OUTPUT_VIDEO}")

    # 実行
    try:
        result = subprocess.run(
            cmd,
            capture_output=False,  # 進捗をリアルタイム表示
            text=True
        )

        if result.returncode == 0:
            size = OUTPUT_VIDEO.stat().st_size / (1024*1024)
            print(f"\n成功!")
            print(f"出力ファイル: {OUTPUT_VIDEO}")
            print(f"サイズ: {size:.1f} MB")
        else:
            print(f"\nエラーが発生しました")
    finally:
        # 一時ファイル削除
        Path(list_file).unlink()

if __name__ == '__main__':
    main()
