#!/usr/bin/env python3
"""
subtitleData.tsから重要なポイントを抽出してseData.tsを生成
"""

import re
from pathlib import Path

# 色ごとのSE設定
SE_MAP = {
    'gold': {
        'file': 'ピーン.mp3',
        'volume': 0.3,
    },
    'red': {
        'file': 'Onoma-Negative13-1(Low).mp3',
        'volume': 0.25,
    },
    'blue': {
        'file': 'ピロッ.mp3',
        'volume': 0.2,
    },
}

def extract_colored_subtitles(subtitle_path):
    """subtitleData.tsから色付き字幕を抽出"""
    with open(subtitle_path, 'r', encoding='utf-8') as f:
        content = f.read()

    colored_subs = []
    for line in content.split('\n'):
        # id, startFrame, color を抽出
        id_match = re.search(r'id: (\d+)', line)
        frame_match = re.search(r'startFrame: (\d+)', line)
        color_match = re.search(r"color: '(gold|red|blue)'", line)

        if id_match and frame_match and color_match:
            colored_subs.append({
                'id': int(id_match.group(1)),
                'startFrame': int(frame_match.group(1)),
                'color': color_match.group(1)
            })

    return colored_subs

def generate_se_data(colored_subs, output_path):
    """seData.tsを生成"""
    lines = [
        "import type { SEEntry } from './types';",
        "",
        "// FPS: 30 (settings.json)",
        "// 字幕のstyleに応じてSEを配置",
        "export const seData: SEEntry[] = ["
    ]

    for i, sub in enumerate(colored_subs, 1):
        color = sub['color']
        se_config = SE_MAP.get(color)

        if se_config:
            lines.append(f"  {{")
            lines.append(f"    id: {i},")
            lines.append(f"    frame: {sub['startFrame']},")
            lines.append(f"    file: '{se_config['file']}',")
            lines.append(f"    volume: {se_config['volume']},")
            lines.append(f"  }},")

    lines.append("];")
    lines.append("")

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    return len(colored_subs)

def main():
    subtitle_path = Path("src/subtitleData.ts")
    output_path = Path("src/SE/seData.ts")

    if not subtitle_path.exists():
        print(f"Error: {subtitle_path} not found")
        return

    print("SE配置データ生成中...")
    colored_subs = extract_colored_subtitles(subtitle_path)

    # 色ごとにカウント
    color_counts = {'gold': 0, 'red': 0, 'blue': 0}
    for sub in colored_subs:
        color_counts[sub['color']] += 1

    count = generate_se_data(colored_subs, output_path)

    print(f"\n✅ SE配置完了!")
    print(f"   総SE数: {count}")
    print(f"   🟡 金(ピーン): {color_counts['gold']}")
    print(f"   🔴 赤(警告音): {color_counts['red']}")
    print(f"   🔵 青(ピロッ): {color_counts['blue']}")
    print(f"   出力: {output_path}")

if __name__ == '__main__':
    main()
