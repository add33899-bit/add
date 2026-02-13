#!/usr/bin/env python3
"""
カット済み動画を生成（FFmpeg concat demuxer使用）
"""

import json
import subprocess
import tempfile
from pathlib import Path

BASE = Path('/Applications/project-C')
VIDEO_PATH = BASE / 'public' / 'main-video.mp4'
AUDIO_PATH = BASE / 'public' / 'audio_only.wav'
CUT_JSON = BASE / 'src' / 'cuts' / 'cut_segments.json'
OUTPUT_VIDEO = BASE / 'public' / 'main-video-cut.mp4'

def main():
    with open(CUT_JSON) as f:
        data = json.load(f)
    
    segments = data['segments']
    print(f"セグメント数: {len(segments)}")
    print(f"出力時間: {data['stats']['kept_duration_sec']/60:.1f}分")
    
    # 一時ファイルリストを作成
    with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
        list_file = f.name
        for i, seg in enumerate(segments):
            # 各セグメントを抽出する行を書く
            f.write(f"file '{VIDEO_PATH}'\n")
            f.write(f"inpoint {seg['start']}\n")
            f.write(f"outpoint {seg['end']}\n")
    
    print(f"\n一時ファイル: {list_file}")
    print("FFmpeg実行中...")
    
    # FFmpeg concat demuxerで結合
    cmd = [
        'ffmpeg', '-y',
        '-f', 'concat',
        '-safe', '0',
        '-i', list_file,
        '-c:v', 'libx264',
        '-preset', 'fast',
        '-crf', '23',
        '-c:a', 'aac',
        '-b:a', '192k',
        str(OUTPUT_VIDEO)
    ]
    
    print(f"コマンド: {' '.join(cmd[:10])}...")
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode == 0:
        print(f"\n成功！出力: {OUTPUT_VIDEO}")
        # ファイルサイズ確認
        size = OUTPUT_VIDEO.stat().st_size / (1024*1024)
        print(f"サイズ: {size:.1f} MB")
    else:
        print(f"エラー: {result.stderr[-500:]}")
    
    # 一時ファイル削除
    Path(list_file).unlink()

if __name__ == '__main__':
    main()
