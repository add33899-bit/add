#!/usr/bin/env python3
"""
subtitles_shifted.json を subtitleData.ts に変換
"""

import json
from pathlib import Path

BASE = Path('/Applications/Youtube動画編集/【知らないと大損】時間と金が溶けるAI副業5選（マジでやるな）')

def convert_to_ts():
    # JSON読み込み
    with open(BASE / 'src/Subtitles/subtitles_shifted.json', 'r', encoding='utf-8') as f:
        subtitles = json.load(f)

    # TypeScriptファイル生成
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// FPS: 30 (from settings.json)",
        "export const subtitleData: SubtitleSegment[] = ["
    ]

    for sub in subtitles:
        # highlightの処理
        highlight = sub.get('highlight', [])
        if highlight and len(highlight) > 0:
            highlight_str = ', '.join(f'"{h}"' for h in highlight)
            highlight_value = f"[{highlight_str}]"
        else:
            highlight_value = "undefined"

        # styleの処理（【】で囲まれている場合はgold）
        style = sub.get('style', 'normal')
        if style == 'gold' or (sub['text'].startswith('【') and sub['text'].endswith('】')):
            style = 'gold'

        # animation
        animation = sub.get('animation', 'fadeOnly')

        # textのエスケープ
        text = sub['text'].replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')

        lines.append(f"  {{")
        lines.append(f"    id: \"{sub['id']}\",")
        lines.append(f"    startFrame: {sub['startFrame']},")
        lines.append(f"    endFrame: {sub['endFrame']},")
        lines.append(f"    text: \"{text}\",")
        lines.append(f"    style: \"{style}\",")
        lines.append(f"    highlight: {highlight_value},")
        lines.append(f"    animation: \"{animation}\"")
        lines.append(f"  }},")

    lines.append("];")

    # ファイル書き込み
    output_path = BASE / 'src/Subtitles/subtitleData.ts'
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    print(f"✅ subtitleData.ts を生成しました")
    print(f"   字幕数: {len(subtitles)}")
    print(f"   出力: {output_path}")

if __name__ == '__main__':
    convert_to_ts()
