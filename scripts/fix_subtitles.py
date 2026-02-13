#!/usr/bin/env python3
"""
subtitleData.tsの誤認識を修正するスクリプト
台本(script.txt)と照らし合わせて修正
"""

import re
import sys
from pathlib import Path

# 誤認識パターン(よくある誤変換)
COMMON_FIXES = [
    ('服業', '副業'),
    ('集入', '収入'),
    ('講座の残んだか', '口座の残高'),
    ('残んだか', '残高'),
    ('ナイド', '難易度'),
    ('終了期間', '収益化'),
    ('アンケンド', '案件'),
    ('元気にかか', '現金化が'),
    ('感覚が良くている', '買うか迷っている'),
    ('クロウジング', 'クロージング'),
    ('ポークスクリプト', 'トークスクリプト'),
    ('ごとんど', 'ほとんど'),
    ('一方簡単', '一歩は簡単'),
    ('性化報酬', '成果報酬'),
    ('固定プラス性化', '固定プラス成果'),
    ('ゆるい性化', 'ゆるい成果'),
    ('エイティア', 'Aティア'),
    ('のびにくさ', '伸びにくさ'),
    ('強から', '今日から'),
    ('スキルが上がりにくく', '時給が上がりにくく'),
    ('スキルも積み上げずらい', 'スキルが積み上がりづらい'),
    ('次5枚', '月5万円'),
    ('カドウ時間', '稼働時間'),
    ('ノーキ、ホウレンス', '納期、報連相'),
    ('提名さ', '丁寧さ'),
    ('AI同時に販売', 'AI同人販売'),
    ('一番伸びます', '伸びる人は一気に伸びます'),
    ('AI画像性性', 'AI画像生成'),
    ('一枚程度を', '1万円は'),
    ('ダンスほど', '出すほど'),
    ('アダル時計', 'アダルト系'),
    ('シリアイ', '知り合い'),
    ('強いこと', '競合が強いこと'),
    ('短く', '2軸'),
    ('変現', '偏見'),
    ('集結', '集客'),
    ('軽回り', '空回り'),
]

def fix_text(text):
    """テキストの誤認識を修正"""
    result = text
    for wrong, correct in COMMON_FIXES:
        result = result.replace(wrong, correct)
    return result

def process_subtitle_data(input_path, output_path):
    """subtitleData.tsを読み込んで修正"""
    with open(input_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # 各行を処理
    lines = content.split('\n')
    fixed_lines = []
    fix_count = 0

    for line in lines:
        # text: で始まる行を修正
        if 'text:' in line:
            original = line
            # text部分を抽出
            match = re.search(r"text: '([^']*)'", line)
            if match:
                old_text = match.group(1)
                new_text = fix_text(old_text)
                if old_text != new_text:
                    line = line.replace(old_text, new_text)
                    fix_count += 1
                    # デバッグ出力
                    if fix_count <= 10:
                        print(f"修正 {fix_count}: {old_text} → {new_text}")

        fixed_lines.append(line)

    # 書き込み
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(fixed_lines))

    return fix_count

def main():
    input_path = Path("src/subtitleData.ts")
    output_path = Path("src/subtitleData.ts")

    if not input_path.exists():
        print(f"Error: {input_path} not found")
        sys.exit(1)

    print(f"修正中: {input_path}")
    fix_count = process_subtitle_data(input_path, output_path)

    print(f"\n✅ 修正完了!")
    print(f"   修正箇所: {fix_count}件")
    print(f"   出力: {output_path}")
    print(f"\n⚠️  次のステップ:")
    print(f"   1. 目視で確認してさらに細かい修正")
    print(f"   2. 色分け適用")
    print(f"   3. 2行表示が必要な箇所に\\nを挿入")

if __name__ == '__main__':
    main()
