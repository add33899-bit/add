#!/usr/bin/env python3
"""
台本の空行区切りに厳密に従って字幕を生成
空行で区切られたグループ = 1つの字幕
"""

import json
import re
from pathlib import Path

FPS = 30

def load_transcription(path: str) -> list:
    """Whisper出力からセグメントを取得"""
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data['segments']

def parse_script_groups(path: str) -> list:
    """
    台本を空行区切りでグループ化
    各グループは1つの字幕になる
    """
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()

    groups = []
    current_lines = []

    for line in content.split('\n'):
        # 【】で囲まれた見出しは無視
        if line.startswith('【') and '】' in line:
            continue

        line = line.strip()

        # ・で始まる箇条書きは・を除去
        if line.startswith('・'):
            line = line[1:].strip()
        # 全角スペースで始まる行も処理
        if line.startswith('　'):
            line = line.strip()

        if not line:
            # 空行 = グループの区切り
            if current_lines:
                groups.append(current_lines)
                current_lines = []
        else:
            current_lines.append(line)

    if current_lines:
        groups.append(current_lines)

    return groups

def normalize(text: str) -> str:
    """比較用に正規化"""
    return text.replace('、', '').replace('。', '').replace('！', '').replace('？', '') \
               .replace('…', '').replace('"', '').replace('"', '').replace('「', '').replace('」', '') \
               .replace(' ', '').replace('　', '').replace('\n', '') \
               .replace('溶ける', '解ける').replace('ミスってる', 'ミスっている') \
               .replace('話す', '')  # Whisperが「話す」を省略することがある

def match_groups_to_timing(groups: list, segments: list) -> list:
    """
    台本グループをWhisperセグメントのタイミングとマッチング
    """
    results = []
    seg_idx = 0

    for group in groups:
        # グループのテキスト（改行で結合）
        group_text = '\n'.join(group)
        group_normalized = normalize(group_text)

        if not group_normalized:
            continue

        # マッチするセグメントを探す
        accumulated = ""
        start_time = None
        end_time = None

        for i in range(seg_idx, len(segments)):
            seg = segments[i]
            seg_text = seg['text']

            if start_time is None:
                start_time = seg['start']

            accumulated += seg_text
            end_time = seg['end']
            accumulated_normalized = normalize(accumulated)

            # 完全一致または十分な一致
            if accumulated_normalized == group_normalized:
                results.append({
                    'text': group_text,
                    'start': start_time,
                    'end': end_time
                })
                seg_idx = i + 1
                break

            # グループが含まれている
            if group_normalized in accumulated_normalized:
                results.append({
                    'text': group_text,
                    'start': start_time,
                    'end': end_time
                })
                seg_idx = i + 1
                break

            # 累積がグループより長くなったら、部分マッチで採用
            if len(accumulated_normalized) > len(group_normalized) * 1.5:
                # 部分マッチとして採用
                results.append({
                    'text': group_text,
                    'start': start_time,
                    'end': end_time
                })
                seg_idx = i + 1
                break

    return results

def determine_style(text: str) -> tuple:
    """スタイル判定"""
    warning_words = ['大損', '溶ける', '解ける', '失敗', '危険', '危ない', '地雷', '地獄',
                     'ダメ', 'やってはいけない', '撃沈', '消え', '吸い続け', '繰り返す',
                     '惑わされ', '怖い', '最悪', '疲労']
    success_words = ['簡単', '放置', '完成', '稼げ', 'すごい', '需要', 'OK', '分かります']
    emphasis_words = ['結論', '質問', '重要', '守る', 'ハッキリ', '違います', 'インストール']

    for w in warning_words:
        if w in text:
            return "warning", "slideIn", w
    for w in success_words:
        if w in text:
            return "success", "slideIn", w
    for w in emphasis_words:
        if w in text:
            return "emphasis", "slideIn", w

    return "normal", "fadeOnly", ""

def generate_subtitle_data(items: list, output_path: str):
    """subtitleData.ts生成"""
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// FPS: 30 (カット後動画用 main-video-cut.mp4: 4458フレーム)",
        "// 台本（script.txt）の空行区切りに従って生成",
        "export const subtitleData: SubtitleSegment[] = ["
    ]

    for i, item in enumerate(items):
        text = item['text']
        start_frame = int(item['start'] * FPS)
        end_frame = int(item['end'] * FPS)
        style, animation, highlight = determine_style(text)

        # エスケープ
        escaped = text.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')

        lines.append(f'  {{')
        lines.append(f'    id: {i + 1},')
        lines.append(f'    startFrame: {start_frame},')
        lines.append(f'    endFrame: {end_frame},')
        lines.append(f'    text: "{escaped}",')
        lines.append(f'    style: "{style}",')
        lines.append(f'    highlight: "{highlight}",')
        lines.append(f'    animation: "{animation}"')
        lines.append(f'  }},')

    lines.append("];")
    lines.append("")

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    print(f"✅ Generated {len(items)} subtitles")

def main():
    import sys
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('/Applications/project-B')

    # 台本をグループ化
    script_path = base / 'public' / '台本' / 'script.txt'
    if not script_path.exists():
        script_path = base / 'public' / 'script.txt'

    groups = parse_script_groups(script_path)
    print(f"Script groups: {len(groups)}")

    # 最初の10グループを表示
    print("\nFirst 10 groups from script:")
    for i, g in enumerate(groups[:10]):
        preview = ' / '.join(g)[:50]
        print(f"  {i+1}. {preview}")

    # Whisperセグメント
    segments = load_transcription(base / 'transcripts' / 'main-video-cut.json')
    print(f"\nWhisper segments: {len(segments)}")

    # マッチング
    matched = match_groups_to_timing(groups, segments)
    print(f"Matched: {len(matched)}")

    # 最初の15件を表示
    print("\nFirst 15 matched subtitles:")
    for i, m in enumerate(matched[:15]):
        text_preview = m['text'].replace('\n', ' / ')[:40]
        print(f"  {i+1}. [{m['start']:.2f}-{m['end']:.2f}] {text_preview}")

    # 生成
    generate_subtitle_data(matched, base / 'src' / 'Subtitles' / 'subtitleData.ts')

if __name__ == '__main__':
    main()
