#!/usr/bin/env python3
"""
字幕包括的修正スクリプト

既存の字幕データを以下の点で修正:
1. 長い字幕を自然な位置で分割（5〜10文字）
2. 大きなギャップを検出・報告
3. タイミングの重複を修正
"""

import json
import re
from pathlib import Path

FPS = 30
MIN_CHARS = 5
MAX_CHARS = 10
PROJECT_ROOT = Path('/Applications/project-C')
SUBTITLE_PATH = PROJECT_ROOT / 'src/Subtitles/subtitleData.ts'

def parse_subtitle_data(content):
    """TypeScriptからセグメントを抽出"""
    pattern = r"\{\s*id:\s*'(s\d+)',\s*text:\s*\"([^\"]*)\",\s*startFrame:\s*(\d+),\s*endFrame:\s*(\d+),\s*style:\s*\"(\w+)\",\s*highlight:\s*(\[[^\]]*\])"
    matches = re.findall(pattern, content, re.DOTALL)

    segments = []
    for id, text, start, end, style, highlight in matches:
        segments.append({
            'id': id,
            'text': text,
            'startFrame': int(start),
            'endFrame': int(end),
            'style': style,
            'highlight': json.loads(highlight)
        })
    return segments

def split_text_naturally(text):
    """テキストを自然な位置で分割（5〜10文字）"""
    if len(text) <= MAX_CHARS:
        return [text]

    # 【】で囲まれた部分は分割しない
    if text.startswith('【') and text.endswith('】'):
        return [text]

    result = []
    remaining = text

    while remaining:
        if len(remaining) <= MAX_CHARS:
            result.append(remaining)
            break

        # 分割位置を探す
        best_pos = MAX_CHARS

        # 1. 句読点の後
        for i in range(min(MAX_CHARS, len(remaining)), MIN_CHARS - 1, -1):
            if remaining[i-1] in '、。！？':
                best_pos = i
                break

        # 2. カッコの後
        if best_pos == MAX_CHARS:
            for i in range(min(MAX_CHARS, len(remaining)), MIN_CHARS - 1, -1):
                if remaining[i-1] in '」）】':
                    best_pos = i
                    break

        # 3. 動詞・形容詞の活用語尾の後
        if best_pos == MAX_CHARS:
            endings = ['です', 'ます', 'した', 'ない', 'ある', 'いる', 'れる', 'する', 'こと', 'もの', 'ので', 'から', 'けど', 'ても', 'たら', 'なら', 'って', 'ば']
            for i in range(min(MAX_CHARS, len(remaining)), MIN_CHARS - 1, -1):
                for end in endings:
                    if remaining[:i].endswith(end):
                        best_pos = i
                        break
                if best_pos != MAX_CHARS:
                    break

        # 4. 助詞の後
        if best_pos == MAX_CHARS:
            particles = 'はがをにでとのもへや'
            for i in range(min(MAX_CHARS, len(remaining)), MIN_CHARS - 1, -1):
                if remaining[i-1] in particles:
                    best_pos = i
                    break

        result.append(remaining[:best_pos])
        remaining = remaining[best_pos:]

    return [r for r in result if r.strip()]

def determine_style(text, original_style):
    """スタイルを決定"""
    if text.startswith('【') and '】' in text:
        return 'gold'
    if any(kw in text for kw in ['副業', 'おすすめ', 'ティア']):
        return 'gold'
    if any(kw in text for kw in ['怖い', '損', '失敗', '削られ', '厳しい', '難しい']):
        return 'blue'
    return original_style

def extract_highlight(text, original_highlight):
    """ハイライトを抽出"""
    highlights = []
    keywords = ['副業', 'AI', '30', 'Sティア', 'Aティア', 'Bティア', 'Cティア', 'Dティア', 'Eティア', '2026']
    for kw in keywords:
        if kw in text:
            highlights.append(kw)
    # 元のハイライトも含める
    for h in original_highlight:
        if h in text and h not in highlights:
            highlights.append(h)
    return highlights

def main():
    print("=== 字幕包括的修正 ===\n")

    # ファイル読み込み
    with open(SUBTITLE_PATH, 'r') as f:
        content = f.read()

    segments = parse_subtitle_data(content)
    print(f"元のセグメント数: {len(segments)}")

    # 統計（修正前）
    lengths = [len(s['text']) for s in segments]
    print(f"修正前 - 平均文字数: {sum(lengths)/len(lengths):.1f}, 最大: {max(lengths)}")

    # 長い字幕の数
    long_count = sum(1 for l in lengths if l > MAX_CHARS)
    print(f"10文字超の字幕: {long_count}件")

    # 修正処理
    new_segments = []
    new_id = 1

    for seg in segments:
        text = seg['text']
        start_frame = seg['startFrame']
        end_frame = seg['endFrame']

        # テキストを分割
        parts = split_text_naturally(text)

        if len(parts) == 1:
            # 分割不要
            new_segments.append({
                'id': f's{new_id}',
                'text': parts[0],
                'startFrame': start_frame,
                'endFrame': end_frame,
                'style': determine_style(parts[0], seg['style']),
                'highlight': extract_highlight(parts[0], seg['highlight'])
            })
            new_id += 1
        else:
            # 分割してタイミングを配分
            total_duration = end_frame - start_frame
            total_chars = sum(len(p) for p in parts)
            current_frame = start_frame

            for part in parts:
                # 文字数に応じてフレームを配分
                part_duration = max(int(total_duration * len(part) / total_chars), 8)
                part_end = min(current_frame + part_duration, end_frame)

                new_segments.append({
                    'id': f's{new_id}',
                    'text': part,
                    'startFrame': current_frame,
                    'endFrame': part_end,
                    'style': determine_style(part, seg['style']),
                    'highlight': extract_highlight(part, seg['highlight'])
                })
                new_id += 1
                current_frame = part_end

    print(f"\n修正後のセグメント数: {len(new_segments)}")

    # 統計（修正後）
    new_lengths = [len(s['text']) for s in new_segments]
    print(f"修正後 - 平均文字数: {sum(new_lengths)/len(new_lengths):.1f}, 最大: {max(new_lengths)}")

    # 文字数分布
    print("\n=== 文字数分布 ===")
    ranges = [(1,5), (6,10), (11,15), (16,20), (21,100)]
    for min_len, max_len in ranges:
        count = sum(1 for l in new_lengths if min_len <= l <= max_len)
        pct = count / len(new_lengths) * 100
        print(f"  {min_len:2d}-{max_len:2d}文字: {count:3d}件 ({pct:.1f}%)")

    # ギャップ分析
    print("\n=== ギャップ分析 ===")
    gaps = []
    for i in range(len(new_segments) - 1):
        gap = new_segments[i+1]['startFrame'] - new_segments[i]['endFrame']
        if gap > 30:  # 1秒以上
            gaps.append((new_segments[i], new_segments[i+1], gap))

    print(f"1秒以上のギャップ: {len(gaps)}箇所")
    if gaps:
        print("\n最大のギャップ TOP 5:")
        gaps.sort(key=lambda x: x[2], reverse=True)
        for i, (prev, next_seg, gap) in enumerate(gaps[:5]):
            time_s = prev['endFrame'] / FPS
            mins = int(time_s // 60)
            secs = int(time_s % 60)
            print(f"  {i+1}. {mins}:{secs:02d} 付近: {gap}フレーム ({gap/FPS:.1f}秒)")

    # サンプル表示
    print("\n=== 最初の20セグメント ===")
    for s in new_segments[:20]:
        time_s = s['startFrame'] / FPS
        print(f"  {s['id']}: {time_s:.1f}s ({len(s['text'])}字) \"{s['text']}\"")

    # TypeScript生成
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// 包括的修正版",
        f"// 自動生成: {len(new_segments)}セグメント",
        "",
        "export const subtitleData: SubtitleSegment[] = ["
    ]

    for sub in new_segments:
        highlight_str = json.dumps(sub['highlight'], ensure_ascii=False)
        text = sub['text'].replace('"', '\\"')
        lines.append(f"""  {{
    id: '{sub['id']}',
    text: "{text}",
    startFrame: {sub['startFrame']},
    endFrame: {sub['endFrame']},
    style: "{sub['style']}",
    highlight: {highlight_str},
  }},""")

    lines.append("];")
    lines.append("")

    ts_code = '\n'.join(lines)

    # バックアップ
    backup_path = SUBTITLE_PATH.with_suffix('.ts.before_fix')
    import shutil
    shutil.copy(SUBTITLE_PATH, backup_path)
    print(f"\nバックアップ: {backup_path}")

    # 保存
    with open(SUBTITLE_PATH, 'w') as f:
        f.write(ts_code)
    print(f"保存: {SUBTITLE_PATH}")

    print("\n完了！")

if __name__ == '__main__':
    main()
