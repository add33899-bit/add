#!/usr/bin/env python3
"""
subtitleData.tsに色分けを適用するスクリプト
赤15-20%, 青15-20%, 金10-15%, 白50-60%
"""

import re
from pathlib import Path

# 重要キーワード(赤: 問題提起・警告)
RED_KEYWORDS = [
    '損します', '間違えると', '失敗', '怖い', '厳しい', 'きつい',
    '難しい', '重い', '消耗', '削られ', '詰み', '折れます',
    '終わります', '切られ', '埋もれ', '弱み', '注意', 'デメリット',
]

# 重要キーワード(青: 重要なポイント)
BLUE_KEYWORDS = [
    'おすすめ', '大事', '正しく', '最短', 'ポイント', '勝ち筋',
    '強い理由', '最初の一歩', '条件', '前提', '評価軸',
]

# 重要キーワード(金: 成果・メリット)
GOLD_KEYWORDS = [
    '収入が増え', '稼げ', '伸び', '成功', 'メリット', '強み',
    '即金', '青天井', '再現性', '資産', '積み上が', '武器',
    'Aティア', 'Sティア', '最強',
]

def determine_color(text):
    """テキストから適切な色を判定"""
    text_lower = text.lower()

    # 金色(最も重要な成果)
    for keyword in GOLD_KEYWORDS:
        if keyword in text:
            return 'gold'

    # 赤色(警告・問題)
    for keyword in RED_KEYWORDS:
        if keyword in text:
            return 'red'

    # 青色(重要ポイント)
    for keyword in BLUE_KEYWORDS:
        if keyword in text:
            return 'blue'

    # デフォルトは白
    return 'white'

def apply_colors(input_path):
    """subtitleData.tsに色を適用"""
    with open(input_path, 'r', encoding='utf-8') as f:
        content = f.read()

    lines = content.split('\n')
    new_lines = []
    color_stats = {'red': 0, 'blue': 0, 'gold': 0, 'white': 0}

    for line in lines:
        if 'text:' in line and 'startFrame' in line:
            # id, text, startFrame, endFrameを抽出
            match = re.search(r"text: '([^']*)'", line)
            if match:
                text = match.group(1)
                color = determine_color(text)
                color_stats[color] += 1

                # 既存のcolorパラメータを置換または追加
                if 'color:' not in line:
                    # colorパラメータがない場合は追加
                    line = line.rstrip(' },') + f", color: '{color}' }},"
                else:
                    # 既存のcolorを置換
                    line = re.sub(r"color: '[^']*'", f"color: '{color}'", line)

        new_lines.append(line)

    # 書き込み
    with open(input_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(new_lines))

    return color_stats

def main():
    input_path = Path("src/subtitleData.ts")

    if not input_path.exists():
        print(f"Error: {input_path} not found")
        return

    print("色分け適用中...")
    stats = apply_colors(input_path)

    total = sum(stats.values())
    print(f"\n✅ 色分け完了!")
    print(f"   総字幕数: {total}")
    print(f"   赤: {stats['red']} ({stats['red']/total*100:.1f}%)")
    print(f"   青: {stats['blue']} ({stats['blue']/total*100:.1f}%)")
    print(f"   金: {stats['gold']} ({stats['gold']/total*100:.1f}%)")
    print(f"   白: {stats['white']} ({stats['white']/total*100:.1f}%)")

if __name__ == '__main__':
    main()
