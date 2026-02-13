#!/usr/bin/env python3
"""
subtitleData.tsにスタイルを適用するスクリプト（共感重視プリセット）

スタイルルール:
- red: 他ビジネスの問題点（赤字、段ボール、飽和、薄い、しんどい）
- blue: 共感・問題提起、引用符「」内（怖い、無理、嫌、引用）
- gold: この副業のメリット（自動、在庫持たない、売れ、ドル、万円）
- normal: その他
"""

import re
from pathlib import Path

# スタイルキーワード
RED_KEYWORDS = [
    '赤字', '段ボール', '飽和', '薄い', 'しんどい', '在庫',
    '初期費用', 'きつい', '大変', '失敗', '損', '難しい',
    '問題', 'デメリット', 'リスク', '危険', '注意'
]

BLUE_KEYWORDS = [
    '怖い', '無理', '嫌', '思いました', '売れないでしょ',
    '大事', '重要', 'ポイント', '条件', '前提',
    '1つ目', '2つ目', '3つ目', 'ただし', 'つまり'
]

GOLD_KEYWORDS = [
    '自動', '在庫持たない', '売れ', 'ドル', '万円', '稼げ',
    '収入', '簡単', 'メリット', '強み', '成功', '実績',
    '価値', '伸び', '増え', '高い', '早い', '最強',
    '副業', '始め', 'OK', '紹介'
]

def determine_style(text):
    """テキストから適切なスタイルを判定"""

    # 引用符「」があれば青
    if '「' in text and '」' in text:
        return 'blue'

    # 金色（メリット・成果）
    for keyword in GOLD_KEYWORDS:
        if keyword in text:
            return 'gold'

    # 赤色（問題点）
    for keyword in RED_KEYWORDS:
        if keyword in text:
            return 'red'

    # 青色（共感・重要ポイント）
    for keyword in BLUE_KEYWORDS:
        if keyword in text:
            return 'blue'

    # デフォルトはnormal
    return 'normal'

def apply_styles(input_path):
    """subtitleData.tsにスタイルを適用"""
    with open(input_path, 'r', encoding='utf-8') as f:
        content = f.read()

    lines = content.split('\n')
    new_lines = []
    style_stats = {'red': 0, 'blue': 0, 'gold': 0, 'normal': 0}

    for line in lines:
        if 'text:' in line and 'startFrame' in line:
            # テキストを抽出
            match = re.search(r"text: `([^`]*)`", line)
            if match:
                text = match.group(1)
                style = determine_style(text)
                style_stats[style] += 1

                # styleパラメータを更新
                line = re.sub(r'style: "[^"]*"', f'style: "{style}"', line)

        new_lines.append(line)

    # 書き込み
    with open(input_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(new_lines))

    return style_stats

def main():
    input_path = Path("src/Subtitles/subtitleData.ts")

    if not input_path.exists():
        print(f"Error: {input_path} not found")
        return

    print("スタイル適用中（共感重視プリセット）...")
    stats = apply_styles(input_path)

    total = sum(stats.values())
    print(f"\n✅ スタイル適用完了!")
    print(f"   総字幕数: {total}")
    print(f"   🔴 red: {stats['red']} ({stats['red']/total*100:.1f}%)")
    print(f"   🔵 blue: {stats['blue']} ({stats['blue']/total*100:.1f}%)")
    print(f"   🟡 gold: {stats['gold']} ({stats['gold']/total*100:.1f}%)")
    print(f"   ⚪ normal: {stats['normal']} ({stats['normal']/total*100:.1f}%)")

if __name__ == '__main__':
    main()
