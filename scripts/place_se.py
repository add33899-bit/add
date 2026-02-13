#!/usr/bin/env python3
"""
subtitleData.ts とinsertImageData.ts を分析してSEを配置
"""
import json
import os
import re
import random

def list_se_files(se_dir):
    """
    SE ディレクトリからファイル一覧を取得
    """
    files = []
    for f in os.listdir(se_dir):
        if f.endswith('.mp3'):
            files.append(f)
    return files

def parse_subtitle_data(subtitle_file):
    """
    subtitleData.ts からセグメントを抽出
    """
    with open(subtitle_file, 'r', encoding='utf-8') as f:
        content = f.read()

    segments = []
    segment_pattern = r'\{\s*id:\s*(\d+),\s*startFrame:\s*(\d+),\s*endFrame:\s*(\d+),\s*text:\s*"([^"]*)",\s*style:\s*"([^"]*)"'

    matches = re.finditer(segment_pattern, content, re.DOTALL)
    for match in matches:
        sid = int(match.group(1))
        start_frame = int(match.group(2))
        end_frame = int(match.group(3))
        text = match.group(4)
        style = match.group(5)

        segments.append({
            'id': sid,
            'startFrame': start_frame,
            'endFrame': end_frame,
            'text': text,
            'style': style
        })

    return segments

def parse_insert_image_data(image_file):
    """
    insertImageData.ts から画像データを抽出（スライドインSE用）
    """
    if not os.path.exists(image_file):
        return []

    with open(image_file, 'r', encoding='utf-8') as f:
        content = f.read()

    images = []
    # 簡易パターン: { id: X, startFrame: Y, ..., type: 'Z' }
    image_pattern = r'\{\s*id:\s*(\d+),\s*startFrame:\s*(\d+),.*?type:\s*["\']([^"\']+)["\']'

    matches = re.finditer(image_pattern, content, re.DOTALL)
    for match in matches:
        iid = int(match.group(1))
        start_frame = int(match.group(2))
        img_type = match.group(3)

        images.append({
            'id': iid,
            'startFrame': start_frame,
            'type': img_type
        })

    return images

def select_se_for_style(style, se_files):
    """
    字幕スタイルに応じてSEを選択
    """
    se_map = {
        'warning': ['間抜け3.mp3', '涙.mp3', 'Onoma-Negative13-1(Low).mp3', 'Onoma-Negative13-2(High).mp3'],
        'success': ['決定ボタンを押すカチッ（クリック音）.mp3', '決定ボタンを押すチッ（クリック音）.mp3', '決定ボタンを押すピリッ.mp3'],
        'emphasis': ['ピーン.mp3', 'ピロッ.mp3', '決定ボタンを押すカチッ（クリック音）.mp3'],
    }

    # スタイルに応じたSEのリスト
    candidate_files = se_map.get(style, [])

    # 存在するファイルのみフィルタ
    available = [f for f in candidate_files if f in se_files]

    if available:
        return random.choice(available), 0.3
    return None, None

def generate_se_data(segments, images, se_files):
    """
    SEデータを生成
    """
    se_data = []
    se_id = 1

    # A. 字幕SE（20-30%に配置）
    # warning, success, emphasis のみ配置
    for seg in segments:
        if seg['style'] in ['warning', 'success', 'emphasis']:
            se_file, volume = select_se_for_style(seg['style'], se_files)
            if se_file:
                se_data.append({
                    'id': se_id,
                    'startFrame': seg['startFrame'],
                    'file': se_file,
                    'volume': volume
                })
                se_id += 1

    # B. スライドインSE（thumbnail, video-thumbnail, video-greenscreen）
    slide_se_map = {
        'thumbnail': 'カーソル移動8 (1).mp3',
        'video-thumbnail': 'カーソル移動1 (2).mp3',
        'video-greenscreen': 'カーソル移動1 (2).mp3'
    }

    for img in images:
        if img['type'] in slide_se_map:
            se_file = slide_se_map[img['type']]
            if se_file in se_files:
                se_data.append({
                    'id': se_id,
                    'startFrame': img['startFrame'],
                    'file': se_file,
                    'volume': 0.4
                })
                se_id += 1

    return se_data

def generate_typescript(se_data):
    """
    TypeScriptファイルを生成
    """
    lines = []
    lines.append("import type { SEEntry } from './types';")
    lines.append("")
    lines.append("export const seData: SEEntry[] = [")

    for se in se_data:
        lines.append(f"  {{ id: {se['id']}, startFrame: {se['startFrame']}, file: '{se['file']}', volume: {se['volume']} }},")

    lines.append("];")

    return '\n'.join(lines)

if __name__ == "__main__":
    # settings.json からFPSを取得
    with open('settings.json', 'r') as f:
        settings = json.load(f)
        fps = settings['fps']

    print(f"FPS: {fps} (from settings.json)")

    # SEファイル一覧
    se_dir = "public/se"
    se_files = list_se_files(se_dir)
    print(f"\n📂 SE files found: {len(se_files)}")

    # subtitleData.ts を解析
    subtitle_file = "src/Subtitles/subtitleData.ts"
    segments = parse_subtitle_data(subtitle_file)
    print(f"📝 Subtitles analyzed: {len(segments)}")

    # insertImageData.ts を解析
    image_file = "src/InsertImage/insertImageData.ts"
    images = parse_insert_image_data(image_file)
    print(f"🖼️  Images analyzed: {len(images)}")

    # SEデータ生成
    se_data = generate_se_data(segments, images, se_files)

    # TypeScript生成
    ts_content = generate_typescript(se_data)

    # 出力
    output_file = "src/SE/seData.ts"
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(ts_content)

    print(f"\n✅ SE data created!")
    print(f"   Total SE placements: {len(se_data)}")
    print(f"   Output: {output_file}")
