#!/usr/bin/env python3
"""
SRTファイルをRemotionのsubtitleData.ts形式に変換する
"""

import re
import json
from pathlib import Path


def parse_srt_time(time_str):
    """SRT形式のタイムスタンプを秒に変換
    例: "00:00:01,800" -> 1.8
    """
    hours, minutes, rest = time_str.split(':')
    seconds, milliseconds = rest.split(',')
    total_seconds = int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(milliseconds) / 1000
    return total_seconds


def parse_srt(srt_path):
    """SRTファイルをパースしてセグメントリストを返す"""
    with open(srt_path, 'r', encoding='utf-8') as f:
        content = f.read()

    segments = []
    blocks = content.strip().split('\n\n')

    for block in blocks:
        lines = block.strip().split('\n')
        if len(lines) >= 3:
            segment_id = lines[0]
            time_line = lines[1]
            text = '\n'.join(lines[2:])

            # タイムスタンプをパース
            match = re.match(r'(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})', time_line)
            if match:
                start_time = parse_srt_time(match.group(1))
                end_time = parse_srt_time(match.group(2))

                segments.append({
                    'id': segment_id,
                    'start': start_time,
                    'end': end_time,
                    'text': text
                })

    return segments


def determine_style(text):
    """テキスト内容からstyleを判定"""
    # 警告・危険キーワード
    warning_keywords = ['大損', '溶ける', '失敗', '危険', '地雷', '地獄', 'ダメ', '撃沈', '消え', '怖い', '最悪', '疲労', 'やってはいけ', '無理']
    # ポジティブキーワード
    success_keywords = ['簡単', '放置', '稼げ', 'すごい', '需要']
    # 強調キーワード
    emphasis_keywords = ['結論', '質問', '重要', '守る', 'ハッキリ', '違います', 'インストール', 'いきなり', '当てはま']

    for keyword in warning_keywords:
        if keyword in text:
            return 'warning'

    for keyword in success_keywords:
        if keyword in text:
            return 'success'

    for keyword in emphasis_keywords:
        if keyword in text:
            return 'emphasis'

    return 'normal'


def extract_highlights(text, style):
    """ハイライトするキーワードを抽出"""
    highlights = []

    # styleに応じたキーワード抽出
    if style == 'warning':
        warning_keywords = ['大損', '溶ける', '失敗', '危険', '地雷', '地獄', 'ダメ', '撃沈', '消え', '怖い', '最悪', '疲労', 'やってはいけません', '無理']
        for keyword in warning_keywords:
            if keyword in text:
                highlights.append(keyword)

    elif style == 'success':
        success_keywords = ['簡単', '放置', '稼げ', 'すごい', '需要']
        for keyword in success_keywords:
            if keyword in text:
                highlights.append(keyword)

    elif style == 'emphasis':
        emphasis_keywords = ['結論', '質問', '重要', '守る', 'ハッキリ', '違います', 'インストール', 'いきなり', '当てはまって']
        for keyword in emphasis_keywords:
            if keyword in text:
                highlights.append(keyword)

    # 数字+単位パターン
    number_patterns = re.findall(r'\d+[万円年度フレーム秒タップ選]', text)
    highlights.extend(number_patterns)

    return highlights


def determine_animation(style):
    """styleに応じたanimationを判定"""
    if style in ['warning', 'success', 'emphasis']:
        return 'slideIn'
    return 'fadeOnly'


def convert_srt_to_subtitledata(srt_path, fps=30):
    """SRTをsubtitleData形式に変換"""
    segments = parse_srt(srt_path)

    subtitle_data = []
    for seg in segments:
        start_frame = int(seg['start'] * fps)
        end_frame = int(seg['end'] * fps)
        text = seg['text']

        style = determine_style(text)
        highlights = extract_highlights(text, style)
        animation = determine_animation(style)

        subtitle_segment = {
            'id': seg['id'],
            'startFrame': start_frame,
            'endFrame': end_frame,
            'text': text,
            'style': style,
            'highlight': highlights,
            'animation': animation
        }

        subtitle_data.append(subtitle_segment)

    return subtitle_data


def generate_typescript(subtitle_data, fps):
    """TypeScriptファイルを生成"""
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        f"// FPS: {fps} (settings.json)",
        "// SRTファイルから自動生成",
        "export const subtitleData: SubtitleSegment[] = [",
    ]

    for seg in subtitle_data:
        highlight_str = json.dumps(seg['highlight'], ensure_ascii=False)
        lines.append(f"  {{")
        lines.append(f"    id: \"{seg['id']}\",")
        lines.append(f"    startFrame: {seg['startFrame']},")
        lines.append(f"    endFrame: {seg['endFrame']},")
        lines.append(f"    text: {json.dumps(seg['text'], ensure_ascii=False)},")
        lines.append(f"    style: \"{seg['style']}\",")
        lines.append(f"    highlight: {highlight_str},")
        lines.append(f"    animation: \"{seg['animation']}\"")
        lines.append(f"  }},")

    lines.append("];")

    return '\n'.join(lines)


def main():
    # 設定読み込み
    settings_path = Path('/Applications/seminarbefore/settings.json')
    with open(settings_path, 'r') as f:
        settings = json.load(f)
    fps = settings['fps']

    # SRTファイルパス
    srt_path = Path('/Applications/seminarbefore/public/main-video-cut.srt')

    # 変換
    print(f"SRTファイルを読み込んでいます: {srt_path}")
    subtitle_data = convert_srt_to_subtitledata(srt_path, fps)
    print(f"変換完了: {len(subtitle_data)} セグメント")

    # TypeScript生成
    ts_content = generate_typescript(subtitle_data, fps)

    # 出力
    output_path = Path('/Applications/seminarbefore/src/Subtitles/subtitleData.ts')
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(ts_content)

    print(f"出力完了: {output_path}")
    print(f"FPS: {fps}")
    print(f"セグメント数: {len(subtitle_data)}")


if __name__ == '__main__':
    main()
