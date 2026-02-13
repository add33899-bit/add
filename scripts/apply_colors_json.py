#!/usr/bin/env python3
"""
subtitles_shifted.jsonに色分けを適用するスクリプト

色の基準:
- gold: 見出し【】、成果・メリット系
- red: 警告・デメリット・ネガティブ
- blue: 重要ポイント・解説
- normal: 基本テロップ
"""

import json
from pathlib import Path

# 金色キーワード（成果・メリット・ポジティブ）
GOLD_KEYWORDS = [
    '収入が増え', '稼げ', '伸び', 'メリット', '強み', '強い理由',
    '即金', '青天井', '再現性', '資産', '積み上が', '武器',
    'Aティア', 'Sティア', '最強', '簡単', '早い',
    '継続', '実績', '価値', '実務', '入りやすい', '取りやすい',
    '収益化', 'プレゼント', '登録', '受け取っ',
]

# 赤色キーワード（警告・デメリット・ネガティブ）
RED_KEYWORDS = [
    '損', '間違え', '失敗', '怖い', '厳しい', 'きつい',
    '難しい', '重い', '消耗', '削られ', '詰み', '折れ',
    '終わり', '切られ', '埋もれ', '弱み', '注意', 'デメリット',
    '遅い', '低い', '少ない', '弱い', 'リスク', '危険',
    'Dティア', 'Eティア', '修正', '工数', '時間がかかる',
    '見つからない', '勝てません', 'できない', '不要',
    'ヘトヘト', '空回り', 'やめます', '心が折れ', '稼げなく',
    '見られない', '死に', 'グレー',
]

# 青色キーワード（重要ポイント・解説）
BLUE_KEYWORDS = [
    'おすすめ', '大事', '正しく', '最短', 'ポイント', '勝ち筋',
    '最初の一歩', '条件', '前提', '評価軸',
    '1つ目', '2つ目', '3つ目', 'ということで', 'つまり',
    '選ぶ', '合った', '合う', '重要', 'ですね', 'ただし',
    'Bティア', 'Cティア', '方法', '戦略', 'やり方',
    'AI', '精通',
]


def determine_style(text):
    """テキストから適切なスタイルを判定"""
    # 見出しは常に金色
    if text.startswith('【') and text.endswith('】'):
        return 'gold'
    if text.startswith('【') or text.endswith('】'):
        return 'gold'

    # 金色（最優先）
    for kw in GOLD_KEYWORDS:
        if kw in text:
            return 'gold'

    # 赤色
    for kw in RED_KEYWORDS:
        if kw in text:
            return 'red'

    # 青色
    for kw in BLUE_KEYWORDS:
        if kw in text:
            return 'blue'

    return 'normal'


def extract_highlights(text):
    """ハイライトすべきキーワードを抽出"""
    highlights = []

    # 数字を含む重要フレーズ
    import re
    numbers = re.findall(r'\d+[個万円%秒分時日週月年]', text)
    highlights.extend(numbers)

    # ティア表記
    tiers = re.findall(r'[SABCDE]ティア', text)
    highlights.extend(tiers)

    # 重要キーワード
    important = ['最短', '最強', '簡単', '無料', 'プレゼント', 'AI']
    for kw in important:
        if kw in text and kw not in highlights:
            highlights.append(kw)

    return list(set(highlights))


def apply_colors_to_json(input_path, output_path=None):
    """JSONファイルに色を適用"""
    if output_path is None:
        output_path = input_path

    with open(input_path, 'r', encoding='utf-8') as f:
        subtitles = json.load(f)

    stats = {'gold': 0, 'red': 0, 'blue': 0, 'normal': 0}

    for sub in subtitles:
        text = sub['text']
        style = determine_style(text)
        sub['style'] = style
        sub['highlight'] = extract_highlights(text)
        stats[style] += 1

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(subtitles, f, ensure_ascii=False, indent=2)

    return stats


def main():
    base = Path('/Applications/project-C')
    input_path = base / 'src/Subtitles/subtitles_shifted.json'

    print('字幕の色を適用しています...')
    stats = apply_colors_to_json(input_path)

    total = sum(stats.values())
    print(f'\n=== 色の分布 ===')
    print(f'金 (gold):   {stats["gold"]:3d} ({stats["gold"]/total*100:.1f}%)')
    print(f'赤 (red):    {stats["red"]:3d} ({stats["red"]/total*100:.1f}%)')
    print(f'青 (blue):   {stats["blue"]:3d} ({stats["blue"]/total*100:.1f}%)')
    print(f'白 (normal): {stats["normal"]:3d} ({stats["normal"]/total*100:.1f}%)')
    print(f'合計: {total}')

    print(f'\n色適用完了: {input_path}')


if __name__ == '__main__':
    main()
