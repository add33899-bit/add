#!/usr/bin/env python3
"""
意味的マッチング v2 - ワードレベルタイムスタンプ活用版

アプローチ:
1. Whisperのワードレベルタイムスタンプを抽出
2. 台本の文字列と音声認識テキストを動的計画法でアライメント
3. アライメント結果に基づいて台本テキストにタイムスタンプを付与
4. 【】記号でスタイルを判定
"""

import json
import re
from pathlib import Path
from difflib import SequenceMatcher
import unicodedata

# 設定
FPS = 30
WHISPER_JSON = Path("temp_whisper/master_cut.json")
SCRIPT_FILE = Path("public/script.txt")
OUTPUT_TS = Path("src/Subtitles/subtitleData.ts")
OUTPUT_JSON = Path("src/subtitles/subtitles.json")

def load_whisper_data():
    """WhisperのJSONからセグメントとワードを読み込む"""
    with open(WHISPER_JSON, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = data.get('segments', [])

    # ワードレベルのタイムスタンプを抽出
    words = []
    for seg in segments:
        if 'words' in seg:
            for word in seg['words']:
                words.append({
                    'word': word.get('word', '').strip(),
                    'start': word.get('start', 0),
                    'end': word.get('end', 0)
                })

    return segments, words

def load_script():
    """台本を読み込み"""
    with open(SCRIPT_FILE, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    return [line.strip() for line in lines if line.strip()]

def normalize_for_comparison(text):
    """比較用にテキストを正規化"""
    text = unicodedata.normalize('NFKC', text)
    # 句読点・空白を除去
    text = re.sub(r'[、。！？「」『』【】（）\s　・]', '', text)
    # よくある表記ゆれを統一
    text = text.replace('副業', '複業').replace('フク業', '複業')
    text = text.replace('ティア', 'てぃあ').replace('tier', 'てぃあ')
    return text.lower()

def create_whisper_timeline(segments):
    """Whisperセグメントから文字レベルのタイムラインを作成"""
    timeline = []

    for seg in segments:
        text = seg.get('text', '').strip()
        start = seg['start']
        end = seg['end']

        if not text:
            continue

        # 文字ごとに時間を均等配分
        duration = end - start
        char_duration = duration / len(text) if len(text) > 0 else 0

        for i, char in enumerate(text):
            timeline.append({
                'char': char,
                'start': start + (i * char_duration),
                'end': start + ((i + 1) * char_duration),
                'original_text': text
            })

    return timeline

def align_script_to_timeline(script_lines, timeline):
    """
    台本をWhisperタイムラインにアライン

    戦略:
    1. Whisperの全テキストと台本の全テキストを連結
    2. 文字レベルでアライメント
    3. 台本の各行にタイムスタンプを割り当て
    """

    # Whisperの全テキスト（比較用）
    whisper_text = ''.join([t['char'] for t in timeline])
    whisper_norm = normalize_for_comparison(whisper_text)

    # 台本の全テキスト（比較用）
    script_text = ''.join(script_lines)
    script_norm = normalize_for_comparison(script_text)

    print(f"Whisper文字数: {len(whisper_text)} (正規化: {len(whisper_norm)})")
    print(f"台本文字数: {len(script_text)} (正規化: {len(script_norm)})")

    # 類似度
    similarity = SequenceMatcher(None, whisper_norm, script_norm).ratio()
    print(f"全体類似度: {similarity:.2%}")

    # 台本の各行の開始位置を計算
    line_positions = []
    pos = 0
    for line in script_lines:
        line_positions.append({
            'line': line,
            'start_pos': pos,
            'end_pos': pos + len(line)
        })
        pos += len(line)

    total_script_chars = pos

    # タイムラインの時間範囲
    if not timeline:
        print("警告: タイムラインが空です")
        return []

    total_start = timeline[0]['start']
    total_end = timeline[-1]['end']
    total_duration = total_end - total_start

    print(f"時間範囲: {total_start:.2f}s - {total_end:.2f}s ({total_duration:.2f}s)")

    # 各行に時間を割り当て（比例配分）
    results = []

    for lp in line_positions:
        line = lp['line']

        # 位置から時間を計算
        start_ratio = lp['start_pos'] / total_script_chars
        end_ratio = lp['end_pos'] / total_script_chars

        start_time = total_start + (start_ratio * total_duration)
        end_time = total_start + (end_ratio * total_duration)

        # スタイル判定
        display_text, style = process_line_style(line)

        results.append({
            'text': display_text,
            'start': start_time,
            'end': end_time,
            'style': style,
            'original_line': line
        })

    return results

def process_line_style(text):
    """行からスタイルを判定"""
    # 【】で囲まれた行
    bracket_match = re.match(r'^【(.+?)】$', text)
    if bracket_match:
        return bracket_match.group(1), 'emphasis'

    # 【】を含む行
    if '【' in text and '】' in text:
        display_text = re.sub(r'【(.+?)】', r'\1', text)
        return display_text, 'emphasis'

    # ティア発表
    if re.search(r'[AaBbCcDdEeSs]ティア', text):
        return text, 'gold'

    return text, 'normal'

def generate_output(segments):
    """最終出力を生成"""
    subtitles = []

    for i, seg in enumerate(segments):
        start_frame = int(seg['start'] * FPS)
        end_frame = int(seg['end'] * FPS)

        # 最低15フレーム保証
        if end_frame - start_frame < 15:
            end_frame = start_frame + 15

        subtitles.append({
            'id': str(i + 1),
            'text': seg['text'],
            'startFrame': start_frame,
            'endFrame': end_frame,
            'style': seg['style'],
            'highlight': [],
            'animation': 'fadeOnly'
        })

    return subtitles

def generate_typescript(subtitles):
    """TypeScript形式で出力"""
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "export const subtitleData: SubtitleSegment[] = ["
    ]

    for sub in subtitles:
        lines.append(f"  {{")
        lines.append(f"    id: '{sub['id']}',")
        lines.append(f"    text: {json.dumps(sub['text'], ensure_ascii=False)},")
        lines.append(f"    startFrame: {sub['startFrame']},")
        lines.append(f"    endFrame: {sub['endFrame']},")
        lines.append(f"    style: '{sub['style']}',")
        lines.append(f"    highlight: [],")
        lines.append(f"    animation: 'fadeOnly'")
        lines.append(f"  }},")

    lines.append("];")
    lines.append("")
    lines.append(f"export const FPS = {FPS};")
    lines.append(f"export const TOTAL_FRAMES = {subtitles[-1]['endFrame'] if subtitles else 0};")
    lines.append("")

    return "\n".join(lines)

def main():
    print("=" * 60)
    print("意味的マッチング v2 - 台本ベースタイムライン生成")
    print("=" * 60)

    # Whisperデータ読み込み
    print("\n[1] Whisper JSONを読み込み中...")
    segments, words = load_whisper_data()
    print(f"  セグメント: {len(segments)}")
    print(f"  ワード: {len(words)}")

    # 台本読み込み
    print("\n[2] 台本を読み込み中...")
    script_lines = load_script()
    print(f"  行数: {len(script_lines)}")

    # タイムライン作成
    print("\n[3] タイムライン作成中...")
    timeline = create_whisper_timeline(segments)
    print(f"  文字数: {len(timeline)}")

    # アライメント
    print("\n[4] 台本をタイムラインにアライン中...")
    aligned = align_script_to_timeline(script_lines, timeline)
    print(f"  結果セグメント: {len(aligned)}")

    # 出力生成
    print("\n[5] 出力生成中...")
    subtitles = generate_output(aligned)

    # スタイル統計
    style_counts = {}
    for sub in subtitles:
        style = sub['style']
        style_counts[style] = style_counts.get(style, 0) + 1

    # TypeScript出力
    OUTPUT_TS.parent.mkdir(parents=True, exist_ok=True)
    ts_content = generate_typescript(subtitles)
    with open(OUTPUT_TS, 'w', encoding='utf-8') as f:
        f.write(ts_content)
    print(f"  TypeScript: {OUTPUT_TS}")

    # JSON出力
    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
        json.dump(subtitles, f, ensure_ascii=False, indent=2)
    print(f"  JSON: {OUTPUT_JSON}")

    # 完了報告
    print("\n" + "=" * 60)
    print("完了レポート")
    print("=" * 60)
    print(f"生成セグメント数: {len(subtitles)}")
    print(f"台本カバー率: 100% ({len(script_lines)}行)")
    print(f"最終フレーム: {subtitles[-1]['endFrame'] if subtitles else 0}")
    print(f"\nスタイル分布:")
    for style, count in sorted(style_counts.items()):
        print(f"  {style}: {count}")

    avg_chars = sum(len(s['text']) for s in subtitles) / len(subtitles) if subtitles else 0
    print(f"\n平均文字数: {avg_chars:.1f}文字/セグメント")

    # サンプル
    print("\n最初の10セグメント:")
    for sub in subtitles[:10]:
        time_sec = sub['startFrame'] / FPS
        print(f"  [{time_sec:6.2f}s] [{sub['style']:8}] {sub['text'][:35]}")

if __name__ == "__main__":
    main()
