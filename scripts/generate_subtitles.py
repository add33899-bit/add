#!/usr/bin/env python3
"""
台本テキストをWhisperタイムスタンプにマッピングして字幕データを生成
"""
import json
import re
from pathlib import Path

# 設定
FPS = 30
MAX_CHARS_PER_SEGMENT = 20  # 1セグメントあたりの目安文字数
WHISPER_JSON = Path("temp_whisper/master_cut.json")
SCRIPT_FILE = Path("public/script.txt")
OUTPUT_TS = Path("src/Subtitles/subtitleData.ts")
OUTPUT_JSON = Path("src/subtitles/subtitles.json")

def load_whisper_segments():
    """WhisperのJSONからセグメントを読み込む"""
    with open(WHISPER_JSON, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get('segments', [])

def load_script():
    """台本を読み込み、空行を除いて結合"""
    with open(SCRIPT_FILE, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    # 空行を除いて各行を保持
    non_empty_lines = [line.strip() for line in lines if line.strip()]
    return non_empty_lines

def detect_style(text):
    """テキストからスタイルを自動判定"""
    # セクション見出し（【】を含む）
    if '【' in text and '】' in text:
        return 'gold'

    # ティア発表
    tier_patterns = [
        r'[AaBbCcDdEeSs]ティア',
        r'Aティア', r'Bティア', r'Cティア', r'Dティア', r'Eティア', r'Sティア',
        r'エーティア', r'ビーティア', r'シーティア', r'ディーティア', r'イーティア', r'エスティア'
    ]
    for pattern in tier_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return 'emphasis'

    # 注意喚起
    warning_words = ['損', '怖い', '難しい', '厳しい', '危険', '注意', '弱い', '折れ', '詰み', '死に', '消耗', '地獄', 'きつい']
    for word in warning_words:
        if word in text:
            return 'warning'

    # ポジティブ
    success_words = ['強い', '稼げ', 'おすすめ', '最高', '簡単', '早い', '伸び', '資産', '再現性', '青天井']
    for word in success_words:
        if word in text:
            return 'success'

    return 'normal'

def split_long_text(text, max_chars=MAX_CHARS_PER_SEGMENT):
    """長いテキストを分割"""
    if len(text) <= max_chars:
        return [text]

    segments = []
    remaining = text

    while remaining:
        if len(remaining) <= max_chars:
            segments.append(remaining)
            break

        # 分割位置を探す（句読点優先）
        split_pos = max_chars
        for i in range(max_chars, max(0, max_chars - 10), -1):
            if i < len(remaining) and remaining[i] in '、。！？）」』】':
                split_pos = i + 1
                break

        segments.append(remaining[:split_pos])
        remaining = remaining[split_pos:]

    return segments

def map_script_to_whisper(script_lines, whisper_segments):
    """台本をWhisperのタイムスタンプにマッピング"""

    # Whisperセグメントから時間情報を抽出
    time_slots = []
    for seg in whisper_segments:
        time_slots.append({
            'start': seg['start'],
            'end': seg['end'],
            'text': seg.get('text', '')
        })

    # 台本の各行を処理
    all_segments = []
    for line in script_lines:
        # 長い行は分割
        parts = split_long_text(line)
        for part in parts:
            all_segments.append(part)

    # 総字幕数とWhisperスロット数
    total_subtitles = len(all_segments)
    total_slots = len(time_slots)

    print(f"台本セグメント数: {total_subtitles}")
    print(f"Whisperスロット数: {total_slots}")

    # マッピング結果
    result = []

    if total_slots == 0:
        print("警告: Whisperセグメントが0件です")
        return result

    # 各台本セグメントに時間を割り当て
    for i, text in enumerate(all_segments):
        # 比例配分でWhisperスロットを決定
        slot_idx = min(int(i * total_slots / total_subtitles), total_slots - 1)
        slot = time_slots[slot_idx]

        # 同じスロットに複数のセグメントが入る場合、時間を細分化
        segments_in_slot = sum(1 for j in range(total_subtitles)
                              if min(int(j * total_slots / total_subtitles), total_slots - 1) == slot_idx)

        if segments_in_slot > 1:
            # このスロット内での相対位置
            local_idx = sum(1 for j in range(i)
                          if min(int(j * total_slots / total_subtitles), total_slots - 1) == slot_idx)
            slot_duration = slot['end'] - slot['start']
            sub_duration = slot_duration / segments_in_slot
            start_time = slot['start'] + local_idx * sub_duration
            end_time = start_time + sub_duration
        else:
            start_time = slot['start']
            end_time = slot['end']

        # フレーム変換
        start_frame = int(start_time * FPS)
        end_frame = int(end_time * FPS)

        # 最低継続フレーム数を保証（0.5秒 = 15フレーム）
        if end_frame - start_frame < 15:
            end_frame = start_frame + 15

        result.append({
            'id': str(i + 1),
            'text': text,
            'startFrame': start_frame,
            'endFrame': end_frame,
            'style': detect_style(text),
            'highlight': [],
            'animation': 'fadeOnly'
        })

    return result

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
    print("=== 字幕データ生成開始 ===")

    # Whisperセグメント読み込み
    print("Whisper JSONを読み込み中...")
    whisper_segments = load_whisper_segments()
    print(f"  → {len(whisper_segments)}セグメント")

    # 台本読み込み
    print("台本を読み込み中...")
    script_lines = load_script()
    print(f"  → {len(script_lines)}行")

    # マッピング実行
    print("マッピング実行中...")
    subtitles = map_script_to_whisper(script_lines, whisper_segments)
    print(f"  → {len(subtitles)}セグメント生成")

    # スタイル統計
    style_counts = {}
    for sub in subtitles:
        style = sub['style']
        style_counts[style] = style_counts.get(style, 0) + 1
    print(f"スタイル分布: {style_counts}")

    # TypeScript出力
    print(f"TypeScript出力: {OUTPUT_TS}")
    OUTPUT_TS.parent.mkdir(parents=True, exist_ok=True)
    ts_content = generate_typescript(subtitles)
    with open(OUTPUT_TS, 'w', encoding='utf-8') as f:
        f.write(ts_content)

    # JSON出力
    print(f"JSON出力: {OUTPUT_JSON}")
    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
        json.dump(subtitles, f, ensure_ascii=False, indent=2)

    # 完了報告
    print("\n=== 完了 ===")
    print(f"生成セグメント数: {len(subtitles)}")
    print(f"台本カバー率: 100%")
    print(f"最終フレーム: {subtitles[-1]['endFrame'] if subtitles else 0}")

    # 平均文字数
    avg_chars = sum(len(s['text']) for s in subtitles) / len(subtitles) if subtitles else 0
    print(f"平均文字数: {avg_chars:.1f}文字/セグメント")

if __name__ == "__main__":
    main()
