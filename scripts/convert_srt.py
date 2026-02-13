#!/usr/bin/env python3
"""
SRTファイルをRemotionのsubtitleData.ts形式に変換
"""
import json
import re
import sys

def parse_srt_timestamp(timestamp):
    """
    SRTタイムスタンプ（HH:MM:SS,mmm）を秒に変換
    """
    time, ms = timestamp.split(',')
    h, m, s = map(int, time.split(':'))
    seconds = h * 3600 + m * 60 + s + int(ms) / 1000
    return seconds

def to_frame(seconds, fps):
    """
    秒をフレーム数に変換
    """
    return int(seconds * fps)

def determine_style(text):
    """
    テキスト内容からstyleを判定
    """
    warning_keywords = ['買うな', 'NG', 'ダメ', '地獄', '注意', '失敗', 'もったいない', 'やめ', '危険', '地雷', 'やばい', '絶対', '大損']
    success_keywords = ['達成', '成功', '倍', '自動', '完成', '無料', '簡単', 'おすすめ', 'できる']
    emphasis_keywords = ['重要', 'ポイント', '衝撃', '必見', '秘密', '結論', '覚悟']

    for keyword in warning_keywords:
        if keyword in text:
            return 'warning'

    for keyword in emphasis_keywords:
        if keyword in text:
            return 'emphasis'

    for keyword in success_keywords:
        if keyword in text:
            return 'success'

    return 'normal'

def extract_highlight(text):
    """
    ハイライトすべき単語を抽出
    """
    # 「」で囲まれた部分
    quoted = re.findall(r'「([^」]+)」', text)
    if quoted:
        return quoted[0]

    # 数字+単位
    number_unit = re.search(r'(\d+(?:,\d+)*(?:万|円|倍|選|個|時間|分|秒|%|年|ヶ月|日))', text)
    if number_unit:
        return number_unit.group(1)

    # 固有名詞
    proper_nouns = ['Claude Code', 'Claude', 'Gemini', 'NanoBanana', 'Remotion', 'ChatGPT', 'AI']
    for noun in proper_nouns:
        if noun in text:
            return noun

    return None

def determine_animation(style):
    """
    styleからanimationを判定
    """
    if style in ['emphasis', 'warning', 'success']:
        return 'slideIn'
    return 'fadeOnly'

def parse_srt(srt_file, fps):
    """
    SRTファイルをパースしてsubtitleData形式に変換
    """
    with open(srt_file, 'r', encoding='utf-8') as f:
        content = f.read()

    # SRTブロックに分割
    blocks = re.split(r'\n\n+', content.strip())

    subtitles = []
    for block in blocks:
        lines = block.strip().split('\n')
        if len(lines) < 3:
            continue

        # ID
        subtitle_id = int(lines[0])

        # タイムスタンプ
        timestamps = lines[1].split(' --> ')
        start_seconds = parse_srt_timestamp(timestamps[0].strip())
        end_seconds = parse_srt_timestamp(timestamps[1].strip())

        # テキスト
        text = '\n'.join(lines[2:])

        # style, highlight, animation判定
        style = determine_style(text)
        highlight = extract_highlight(text)
        animation = determine_animation(style)

        subtitles.append({
            'id': subtitle_id,
            'startFrame': to_frame(start_seconds, fps),
            'endFrame': to_frame(end_seconds, fps),
            'text': text,
            'style': style,
            'highlight': highlight,
            'animation': animation
        })

    return subtitles

def generate_typescript(subtitles, fps):
    """
    TypeScriptファイルを生成
    """
    lines = []
    lines.append("import type { SubtitleSegment } from './types';")
    lines.append("")
    lines.append(f"// FPS: {fps} (from settings.json)")
    lines.append("export const subtitleData: SubtitleSegment[] = [")

    for sub in subtitles:
        lines.append("  {")
        lines.append(f"    id: {sub['id']},")
        lines.append(f"    startFrame: {sub['startFrame']},")
        lines.append(f"    endFrame: {sub['endFrame']},")
        # テキストの改行を処理
        text_escaped = sub['text'].replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')
        lines.append(f"    text: \"{text_escaped}\",")
        lines.append(f"    style: \"{sub['style']}\",")
        if sub['highlight']:
            highlight_escaped = sub['highlight'].replace('\\', '\\\\').replace('"', '\\"')
            lines.append(f"    highlight: \"{highlight_escaped}\",")
        else:
            lines.append(f"    highlight: undefined,")
        lines.append(f"    animation: \"{sub['animation']}\"")
        lines.append("  },")

    lines.append("];")

    return '\n'.join(lines)

if __name__ == "__main__":
    # settings.json からFPSを取得
    with open('settings.json', 'r') as f:
        settings = json.load(f)
        fps = settings['fps']

    print(f"FPS: {fps} (from settings.json)")

    # SRTファイル
    srt_file = "public/main-video.srt"

    # パース
    subtitles = parse_srt(srt_file, fps)

    # TypeScript生成
    ts_content = generate_typescript(subtitles, fps)

    # 出力
    output_file = "src/Subtitles/subtitleData.ts"
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(ts_content)

    print(f"\n✅ Subtitle data created!")
    print(f"   Subtitles: {len(subtitles)}")
    print(f"   Output: {output_file}")

    # スタイル統計
    style_counts = {}
    for sub in subtitles:
        style = sub['style']
        style_counts[style] = style_counts.get(style, 0) + 1

    print(f"\n📊 Style distribution:")
    for style, count in sorted(style_counts.items()):
        print(f"   {style}: {count}")
