#!/usr/bin/env python3
"""
subtitleData.tsに色分けを適用するスクリプト (改訂版)
赤15-20%, 青15-20%, 金10-15%, 白50-60%
"""

import re
from pathlib import Path

# 重要キーワード(赤: 問題提起・警告・デメリット)
RED_KEYWORDS = [
    '損', '間違え', '失敗', '怖い', '厳しい', 'きつい',
    '難しい', '重い', '消耗', '削られ', '詰み', '折れ',
    '終わり', '切られ', '埋もれ', '弱み', '注意', 'デメリット',
    '遅い', '低い', '少ない', '弱い', 'リスク', '危険',
    'Dティア', 'Eティア', '修正', '工数', '時間がかかる',
    '見つからない', '勝てません', 'できない', '不要',
]

# 重要キーワード(青: 重要なポイント・解説)
BLUE_KEYWORDS = [
    'おすすめ', '大事', '正しく', '最短', 'ポイント', '勝ち筋',
    '強い理由', '最初の一歩', '条件', '前提', '評価軸',
    '1つ目', '2つ目', '3つ目', 'ということで', 'つまり',
    '選ぶ', '合った', '合う', '重要', 'ですね', 'ただし',
    'Bティア', 'Cティア', '方法', '戦略', 'やり方',
]

# 重要キーワード(金: 成果・メリット・推奨)
GOLD_KEYWORDS = [
    '収入', '稼げ', '伸び', '成功', 'メリット', '強み',
    '即金', '青天井', '再現性', '資産', '積み上が', '武器',
    'Aティア', 'Sティア', '最強', '簡単', '早い', '高い',
    '継続', '実績', '価値', '勝負', '設計', '実務',
    '収益化', '増え', '入りやすい', '取りやすい',
]

def determine_color(text):
    """テキストから適切な色を判定(優先度: 金>赤>青>白)"""

    # 金色(最重要: 成果・メリット)
    for keyword in GOLD_KEYWORDS:
        if keyword in text:
            return 'gold'

    # 赤色(警告・問題・デメリット)
    for keyword in RED_KEYWORDS:
        if keyword in text:
            return 'red'

    # 青色(重要ポイント・解説)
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
            match = re.search(r"text: '([^']*)'", line)
            if match:
                text = match.group(1)
                color = determine_color(text)
                color_stats[color] += 1

                # colorパラメータを設定
                if ', color:' in line:
                    line = re.sub(r", color: '[^']*'", f", color: '{color}'", line)
                else:
                    line = line.rstrip(' },') + f", color: '{color}' }},"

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
    print(f"   🔴 赤: {stats['red']} ({stats['red']/total*100:.1f}%)")
    print(f"   🔵 青: {stats['blue']} ({stats['blue']/total*100:.1f}%)")
    print(f"   🟡 金: {stats['gold']} ({stats['gold']/total*100:.1f}%)")
    print(f"   ⚪ 白: {stats['white']} ({stats['white']/total*100:.1f}%)")

if __name__ == '__main__':
    main()
