#!/usr/bin/env python3
"""
subtitleData.tsにhighlightとanimationフィールドを追加

追加ルール:
- highlight: [] (空配列)
- animation: gold/blueは'slideIn'、それ以外は'fadeOnly'
"""

import re
from pathlib import Path

def add_fields(input_path):
    """subtitleData.tsにフィールドを追加"""
    with open(input_path, 'r', encoding='utf-8') as f:
        content = f.read()

    lines = content.split('\n')
    new_lines = []

    for line in lines:
        if 'text:' in line and 'startFrame' in line:
            # styleを抽出
            style_match = re.search(r'style: "([^"]*)"', line)
            if style_match:
                style = style_match.group(1)

                # animationを決定
                if style in ['gold', 'blue']:
                    animation = 'slideIn'
                else:
                    animation = 'fadeOnly'

                # highlight と animation を追加
                if 'highlight:' not in line and 'animation:' not in line:
                    line = line.rstrip(' },')
                    line += f', highlight: [], animation: "{animation}" }},'

        new_lines.append(line)

    # 書き込み
    with open(input_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(new_lines))

    print("✅ highlightとanimationフィールドを追加しました")

def main():
    input_path = Path("src/Subtitles/subtitleData.ts")

    if not input_path.exists():
        print(f"Error: {input_path} not found")
        return

    add_fields(input_path)

if __name__ == '__main__':
    main()
