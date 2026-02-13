#!/usr/bin/env python3
"""
subtitles_shifted.jsonからseData.tsを生成
"""

import json
from pathlib import Path

BASE = Path('/Applications/Youtube動画編集/【知らないと大損】時間と金が溶けるAI副業5選（マジでやるな）')

def generate_se():
    # 字幕データ読み込み
    with open(BASE / 'src/Subtitles/subtitles_shifted.json', 'r') as f:
        subtitles = json.load(f)

    se_list = []
    se_id = 1

    for sub in subtitles:
        text = sub['text']
        start_frame = sub['startFrame']

        # 【】タイトルにSEを配置
        if text.startswith('【') and text.endswith('】'):
            # 警告系
            if '地雷' in text or '炎上' in text or 'やるな' in text or '絶対' in text:
                se_list.append({
                    'id': se_id,
                    'startFrame': start_frame,
                    'file': '警告音1.mp3',
                    'volume': 0.3
                })
                se_id += 1
            # ポジティブ系
            elif 'おすすめ' in text or '代わり' in text or '共通' in text:
                se_list.append({
                    'id': se_id,
                    'startFrame': start_frame,
                    'file': 'ピロピローン.mp3',
                    'volume': 0.3
                })
                se_id += 1
            # デフォルト
            else:
                se_list.append({
                    'id': se_id,
                    'startFrame': start_frame,
                    'file': 'ピーン.mp3',
                    'volume': 0.4
                })
                se_id += 1

    # TypeScript生成
    lines = [
        "// SE（効果音）データ（自動生成）",
        "// subtitleData.tsのスタイルに基づいて配置",
        "",
        "export interface SoundEffect {",
        "  id: number;",
        "  startFrame: number;",
        "  file: string;",
        "  volume: number;",
        "}",
        "",
        "export const seData: SoundEffect[] = ["
    ]

    for se in se_list:
        lines.append(f"  {{")
        lines.append(f"    id: {se['id']},")
        lines.append(f"    startFrame: {se['startFrame']},")
        lines.append(f"    file: \"{se['file']}\",")
        lines.append(f"    volume: {se['volume']}")
        lines.append(f"  }},")

    lines.append("];")

    # ファイル書き込み
    output_path = BASE / 'src/SoundEffects/seData.ts'
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    print(f"✅ seData.ts を生成しました")
    print(f"   SE数: {len(se_list)}")
    print(f"   出力: {output_path}")

if __name__ == '__main__':
    generate_se()
