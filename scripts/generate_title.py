#!/usr/bin/env python3
"""
subtitleDataを分析してタイトルを生成する
"""

import re
from pathlib import Path


def extract_catchphrase_from_subtitles():
    """字幕データから最初の3セグメントを抽出してキャッチコピーを作成"""
    # subtitleData.tsを読み込む
    ts_path = Path('/Applications/seminarbefore/src/Subtitles/subtitleData.ts')
    with open(ts_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # 最初の3セグメントのテキストを抽出
    texts = re.findall(r'text: "(.+?)"', content)[:3]

    if len(texts) >= 3:
        # 「知らないと大損」「時間とお金が溶ける」「AI副業5選」
        return {
            'line1': texts[0],  # 知らないと大損
            'line2': texts[1],  # 時間とお金が溶ける
            'line3': texts[2],  # AI副業5選
        }

    return None


def generate_titledata():
    """titleData.ts を生成"""
    catchphrase = extract_catchphrase_from_subtitles()

    if not catchphrase:
        print("Error: 字幕データからキャッチコピーを抽出できませんでした")
        return

    # titleData.ts の内容を生成
    content = f'''export interface TitleData {{
  startFrame: number;
  endFrame: number;
  line1: string;
  line2: string;
  line3: string;
}}

// 動画冒頭のタイトル画面（0-90フレーム = 0-3秒）
export const titleData: TitleData = {{
  startFrame: 0,
  endFrame: 90,  // 3秒間表示
  line1: "{catchphrase['line1']}",
  line2: "{catchphrase['line2']}",
  line3: "{catchphrase['line3']}"
}};
'''

    # 出力
    output_path = Path('/Applications/seminarbefore/src/Title/titleData.ts')
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(content)

    print(f"タイトルデータ生成完了: {output_path}")
    print(f"  Line 1: {catchphrase['line1']}")
    print(f"  Line 2: {catchphrase['line2']}")
    print(f"  Line 3: {catchphrase['line3']}")


def main():
    generate_titledata()


if __name__ == '__main__':
    main()
