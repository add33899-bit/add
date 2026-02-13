#!/usr/bin/env python3
"""
字幕データに基づいて挿入動画データを生成する
日常系動画で統一（通勤電車、自宅作業、夜遅くまで作業、寝落ちなど）
"""

from pathlib import Path


def generate_insertvideo_data():
    """insertVideoData.ts を生成"""

    # シーンと動画のマッピング
    video_placements = [
        {
            'id': 1,
            'startFrame': 619,  # 疲労感だけが残ります
            'endFrame': 800,
            'file': 'tired_desk.mp4',
            'zoomDirection': 'center',
            'muted': True,
            'comment': '疲労感だけが残ります'
        },
        {
            'id': 2,
            'startFrame': 839,  # さらに怖いのがここからです
            'endFrame': 970,
            'file': 'hourglass.mp4',
            'zoomDirection': 'in',
            'muted': True,
            'comment': 'さらに怖いのが（時間の流れ）'
        },
        {
            'id': 3,
            'startFrame': 1216,  # 誰でも月100万円
            'endFrame': 1380,
            'file': 'phone_scrolling.mp4',
            'zoomDirection': 'center',
            'muted': True,
            'comment': '誰でも月100万円（SNSスクロール）'
        },
        {
            'id': 4,
            'startFrame': 1640,  # あなたの半年とお金が消えていきます
            'endFrame': 1780,
            'file': 'laptop_couch.mp4',
            'zoomDirection': 'in',
            'muted': True,
            'comment': '自宅作業（ソファ）'
        },
        {
            'id': 5,
            'startFrame': 2754,  # でも何をすればいいのか不明
            'endFrame': 2900,
            'file': 'frustrated_at_computer.mp4',
            'zoomDirection': 'center',
            'muted': True,
            'comment': '何をすればいいのか（困惑）'
        },
        {
            'id': 6,
            'startFrame': 3276,  # 忙しい人ほど危ないです
            'endFrame': 3450,
            'file': 'subway_inside.mp4',
            'zoomDirection': 'in',
            'muted': True,
            'comment': '忙しい人（通勤電車）'
        },
        {
            'id': 7,
            'startFrame': 3700,  # この見た目で興味を持たせて
            'endFrame': 3900,
            'file': 'sitting_scrolling.mp4',
            'zoomDirection': 'center',
            'muted': True,
            'comment': '興味を持たせて（スマホ）'
        },
        {
            'id': 8,
            'startFrame': 4050,  # 寝落ちして翌日もまた同じこと
            'endFrame': 4200,
            'file': 'feeling_hopeless.mp4',
            'zoomDirection': 'in',
            'muted': True,
            'comment': '寝落ちして（疲労）'
        },
    ]

    # TypeScriptコード生成
    lines = [
        "export interface InsertVideoData {",
        "  id: number;",
        "  startFrame: number;",
        "  endFrame: number;",
        "  file: string;",
        "  zoomDirection?: 'in' | 'out' | 'center';",
        "  muted?: boolean;",
        "}",
        "",
        "// 日常系動画で統一（通勤電車、自宅作業、夜遅くまで作業、寝落ちなど）",
        "export const insertVideoData: InsertVideoData[] = [",
    ]

    for video in video_placements:
        lines.append(f"  {{")
        lines.append(f"    id: {video['id']},")
        lines.append(f"    startFrame: {video['startFrame']},")
        lines.append(f"    endFrame: {video['endFrame']},")
        lines.append(f"    file: '{video['file']}',")
        lines.append(f"    zoomDirection: '{video['zoomDirection']}',")
        lines.append(f"    muted: {str(video['muted']).lower()}")
        lines.append(f"  }}, // {video['comment']}")

    lines.append("];")

    return '\n'.join(lines)


def main():
    print("挿入動画データを生成中...")

    content = generate_insertvideo_data()

    output_path = Path('/Applications/seminarbefore/src/InsertVideo/insertVideoData.ts')
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(content)

    print(f"挿入動画データ生成完了: {output_path}")
    print("配置動画数: 8件")


if __name__ == '__main__':
    main()
