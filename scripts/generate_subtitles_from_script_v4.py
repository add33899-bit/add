#!/usr/bin/env python3
"""
台本の各行を1字幕として生成（1行ルール）
Whisperのタイムスタンプを使用してタイミングを決定
"""

import json
import re
from pathlib import Path
import sys

FPS = 30

def load_transcription(path: str) -> list:
    """Whisper出力からセグメントを取得"""
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data['segments']

def parse_script_lines(path: str) -> list:
    """
    台本を1行ずつパース（ヘッダー除外）
    """
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()

    lines = []
    for line in content.split('\n'):
        line = line.strip()

        # 【】で囲まれた見出しは無視
        if line.startswith('【') and '】' in line:
            continue

        # ・で始まる箇条書きは・を除去
        if line.startswith('・'):
            line = line[1:].strip()

        # 空行は無視
        if not line:
            continue

        lines.append(line)

    return lines

def normalize(text: str) -> str:
    """比較用に正規化"""
    return text.replace('、', '').replace('。', '').replace('！', '').replace('？', '') \
               .replace('…', '').replace('"', '').replace('"', '').replace('「', '').replace('」', '') \
               .replace(' ', '').replace('　', '').replace('\n', '').lower()

def match_lines_to_timing(script_lines: list, segments: list) -> list:
    """
    台本の各行をWhisperセグメントのタイミングとマッチング
    """
    results = []
    seg_idx = 0

    for line in script_lines:
        line_normalized = normalize(line)

        if not line_normalized:
            continue

        # マッチするセグメントを探す
        best_match = None
        best_score = 0

        for i in range(seg_idx, min(seg_idx + 10, len(segments))):  # 前方10セグメントを検索
            seg = segments[i]
            seg_text = seg['text']
            seg_normalized = normalize(seg_text)

            # 類似度計算（共通文字数）
            common = sum(1 for c in line_normalized if c in seg_normalized)
            score = common / max(len(line_normalized), 1)

            if score > best_score:
                best_score = score
                best_match = {
                    'text': line,
                    'start': seg['start'],
                    'end': seg['end'],
                    'seg_idx': i
                }

        if best_match and best_score > 0.3:  # 30%以上の一致
            results.append({
                'text': best_match['text'],
                'start': best_match['start'],
                'end': best_match['end']
            })
            seg_idx = best_match['seg_idx'] + 1
        else:
            # マッチしない場合、前の字幕の直後に配置
            if results:
                last_end = results[-1]['end']
                results.append({
                    'text': line,
                    'start': last_end,
                    'end': last_end + 2.0  # 2秒間表示
                })

    return results

def determine_style(text: str) -> tuple:
    """スタイル判定"""
    warning_words = ['大損', '溶ける', '解ける', '失敗', '危険', '地雷', 'ダメ', '怖い', '最悪']
    success_words = ['簡単', '放置', '完成', '稼げ', 'すごい', 'OK', '需要']
    emphasis_words = ['結論', '重要', '違います', 'ポイント', '注意']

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
    """subtitleData.ts生成（1行ルール）"""
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        f"// FPS: {FPS}",
        f"// 台本ベース: {len(items)}字幕（1行ルール）",
        "",
        "export const subtitleData: SubtitleSegment[] = ["
    ]

    for i, item in enumerate(items):
        text = item['text'].strip()
        start_frame = int(item['start'] * FPS)
        end_frame = int(item['end'] * FPS)
        style, animation, highlight = determine_style(text)

        # エスケープ
        escaped = text.replace('\\', '\\\\').replace('"', '\\"')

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

    print(f"✅ 生成: {len(items)}字幕 → {output_path}")

def main():
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('/Applications/project-B')

    # 台本パス
    script_path = base / 'public' / '台本' / 'script.txt'
    if not script_path.exists():
        script_path = base / 'public' / 'script.txt'

    # Whisperセグメント
    transcript_path = base / 'transcripts' / 'main-video-cut.json'

    print(f"台本: {script_path}")
    print(f"Whisper: {transcript_path}")

    # 台本を1行ずつパース
    script_lines = parse_script_lines(script_path)
    print(f"台本行数: {len(script_lines)}")

    # Whisperセグメント
    segments = load_transcription(transcript_path)
    print(f"Whisperセグメント: {len(segments)}")

    # マッチング
    matched = match_lines_to_timing(script_lines, segments)
    print(f"マッチ: {len(matched)}字幕")

    # 最初の10件を表示
    print("\n最初の10字幕:")
    for i, m in enumerate(matched[:10]):
        print(f"  {i+1}. [{m['start']:.2f}s] {m['text'][:30]}")

    # 生成
    output_path = base / 'src' / 'Subtitles' / 'subtitleData.ts'
    generate_subtitle_data(matched, output_path)

if __name__ == '__main__':
    main()
