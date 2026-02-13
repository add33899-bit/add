#!/usr/bin/env python3
"""
台本とsubtitles_shifted.jsonからtitleData.tsを生成
"""

import json
from pathlib import Path

BASE = Path('/Applications/Youtube動画編集/【知らないと大損】時間と金が溶けるAI副業5選（マジでやるな）')

def generate_titles():
    # 字幕データ読み込み
    with open(BASE / 'src/Subtitles/subtitles_shifted.json', 'r') as f:
        subtitles = json.load(f)

    # トピックタイトルを検索
    topic_titles = []

    for sub in subtitles:
        text = sub['text']

        # 【】で囲まれたセクションタイトルを抽出
        if text.startswith('【') and text.endswith('】'):
            # 最初のタイトル（オープニング）
            if '知らないと大損' in text or '炎上覚悟' in text:
                continue  # 動画タイトルなのでスキップ

            # セクションタイトルとして追加
            topic_id = len(topic_titles) + 1
            topic_text = text.replace('【', '').replace('】', '')

            # スタイルを判定
            if '地雷' in text or 'やってはいけない' in text or 'やるな' in text:
                style = 'warning'
            elif 'おすすめ' in text or 'これ' in text:
                style = 'benefit'
            elif '質問' in text or '？' in text:
                style = 'question'
            else:
                style = 'insight'

            topic_titles.append({
                'id': topic_id,
                'text': topic_text[:20],  # 最大20文字
                'startFrame': sub['startFrame'],
                'endFrame': sub['endFrame'] + 300,  # 10秒間表示
                'topic': topic_text[:30],
                'style': style
            })

    # TypeScript生成
    lines = [
        "// タイトルデータ（台本から自動生成）",
        "",
        "export interface TitleData {",
        "  startFrame: number;",
        "  endFrame: number;",
        "  line1: string;",
        "  line2: string;",
        "  line3: string;",
        "}",
        "",
        "// 動画冒頭のタイトル画面",
        "export const titleData: TitleData = {",
        "  startFrame: 0,",
        "  endFrame: 90,",
        "  line1: \"知らないと大損\",",
        "  line2: \"時間と金が溶ける\",",
        "  line3: \"AI副業5選\"",
        "};",
        "",
        "// トピック連動型タイトルシステム（左上キャッチコピー用）",
        "export interface TopicTitle {",
        "  id: number;",
        "  text: string;",
        "  startFrame: number;",
        "  endFrame: number;",
        "  topic: string;",
        "  style?: 'question' | 'benefit' | 'warning' | 'insight';",
        "}",
        "",
        "export const topicTitles: TopicTitle[] = ["
    ]

    for title in topic_titles:
        lines.append(f"  {{")
        lines.append(f"    id: {title['id']},")
        lines.append(f"    text: \"{title['text']}\",")
        lines.append(f"    startFrame: {title['startFrame']},")
        lines.append(f"    endFrame: {title['endFrame']},")
        lines.append(f"    topic: \"{title['topic']}\",")
        lines.append(f"    style: \"{title['style']}\"")
        lines.append(f"  }},")

    lines.append("];")

    # ファイル書き込み
    output_path = BASE / 'src/Title/titleData.ts'
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    print(f"✅ titleData.ts を生成しました")
    print(f"   トピック数: {len(topic_titles)}")
    print(f"   出力: {output_path}")

    if topic_titles:
        print("\n生成されたタイトル:")
        for t in topic_titles:
            print(f"  - {t['text']} ({t['startFrame']//30}s-{t['endFrame']//30}s)")

if __name__ == '__main__':
    generate_titles()
