#!/usr/bin/env python3
"""
カット後動画のタイミングにリマップするスクリプト
元動画のフレーム番号 → カット後動画のフレーム番号に変換
"""

import json
import re
import sys
from pathlib import Path

def load_cut_list(cut_list_path: str) -> list:
    """カットリストを読み込む"""
    with open(cut_list_path, 'r') as f:
        data = json.load(f)
    return data.get('silences', [])

def build_remap_function(silences: list):
    """
    元フレーム → カット後フレームへの変換関数を作成
    カットされた区間を累積的に引いていく
    """
    # カット区間をフレーム順にソート
    cuts = sorted([(s['startFrame'], s['endFrame']) for s in silences], key=lambda x: x[0])

    def remap(original_frame: int) -> int:
        cumulative_cut = 0
        for start, end in cuts:
            if original_frame < start:
                # このカット区間より前
                break
            elif original_frame >= end:
                # このカット区間を完全に過ぎた
                cumulative_cut += (end - start)
            else:
                # カット区間内 → カット開始位置にマップ
                return start - cumulative_cut
        return original_frame - cumulative_cut

    return remap

def remap_subtitle_data(file_path: str, remap_func) -> str:
    """subtitleData.tsのフレームをリマップ"""
    with open(file_path, 'r') as f:
        content = f.read()

    # startFrame と endFrame を抽出してリマップ
    def replace_frame(match):
        key = match.group(1)
        value = int(match.group(2))
        new_value = remap_func(value)
        return f'{key}: {new_value}'

    content = re.sub(r'(startFrame|endFrame):\s*(\d+)', replace_frame, content)
    return content

def remap_title_data(file_path: str, remap_func) -> str:
    """titleData.tsのフレームをリマップ"""
    return remap_subtitle_data(file_path, remap_func)  # 同じ形式

def remap_se_data(file_path: str, remap_func) -> str:
    """seData.tsのフレームをリマップ"""
    return remap_subtitle_data(file_path, remap_func)  # 同じ形式

def remap_image_data(file_path: str, remap_func) -> str:
    """insertImageData.tsのフレームをリマップ"""
    return remap_subtitle_data(file_path, remap_func)  # 同じ形式

def remap_video_data(file_path: str, remap_func) -> str:
    """insertVideoData.tsのフレームをリマップ"""
    return remap_subtitle_data(file_path, remap_func)  # 同じ形式

def main():
    base_path = Path('/Applications/seminarbefore')
    cut_list_path = base_path / 'cuts' / 'cut_list.json'

    # カットリストを読み込み
    silences = load_cut_list(cut_list_path)
    print(f"Loaded {len(silences)} cut segments")

    # リマップ関数を作成
    remap = build_remap_function(silences)

    # 各ファイルをリマップ
    files_to_remap = [
        ('src/Subtitles/subtitleData.ts', remap_subtitle_data),
        ('src/Title/titleData.ts', remap_title_data),
        ('src/SoundEffects/seData.ts', remap_se_data),
        ('src/InsertImage/insertImageData.ts', remap_image_data),
        ('src/InsertVideo/insertVideoData.ts', remap_video_data),
    ]

    for rel_path, remap_fn in files_to_remap:
        file_path = base_path / rel_path
        if file_path.exists():
            print(f"Remapping {rel_path}...")
            new_content = remap_fn(str(file_path), remap)

            # バックアップを作成
            backup_path = str(file_path) + '.before_remap'
            with open(file_path, 'r') as f:
                with open(backup_path, 'w') as bf:
                    bf.write(f.read())

            # 新しい内容を書き込み
            with open(file_path, 'w') as f:
                f.write(new_content)
            print(f"  ✓ Remapped and backed up to {backup_path}")
        else:
            print(f"  ⚠ File not found: {rel_path}")

    # 元フレームとカット後フレームの確認
    print("\nSample remap verification:")
    test_frames = [100, 500, 1000, 2000, 5000, 10000]
    for orig in test_frames:
        new = remap(orig)
        print(f"  {orig} → {new}")

if __name__ == '__main__':
    main()
