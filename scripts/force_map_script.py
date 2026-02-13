#!/usr/bin/env python3
"""
台本強制マッピングスクリプト
- Whisperのタイムスタンプを保持
- 台本テキストで順番に上書き
- 読み（発音）の類似度でマッチング
"""

import json
import re
from pathlib import Path
import sys
from difflib import SequenceMatcher

FPS = 30

def load_transcription(path: str) -> list:
    """Whisper出力からセグメントを取得"""
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data['segments']

def parse_script_lines(path: str) -> list:
    """台本を1行ずつパース（見出しを除外）"""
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

        if line:
            lines.append(line)

    return lines

def normalize_for_reading(text: str) -> str:
    """読み比較用に正規化（ひらがな化は難しいので記号除去で代用）"""
    text = text.lower()
    # 句読点・記号除去
    for c in '、。！？…「」""・　 （）()【】〜～ー−':
        text = text.replace(c, '')
    return text

def find_best_script_match(whisper_text: str, script_lines: list, start_idx: int, window: int = 20) -> tuple:
    """
    Whisperテキストに最も近い台本行を探す（順序を考慮、部分一致も考慮）

    Args:
        whisper_text: Whisperの認識テキスト
        script_lines: 台本の行リスト
        start_idx: 検索開始インデックス
        window: 検索範囲（前後何行まで探すか）

    Returns:
        (best_line, best_idx, score)
    """
    whisper_norm = normalize_for_reading(whisper_text)

    best_score = 0
    best_line = whisper_text
    best_idx = start_idx

    # 検索範囲を制限（順序を保つため前方優先）
    search_start = max(0, start_idx - 5)  # 少し後戻り可能
    search_end = min(len(script_lines), start_idx + window)

    for i in range(search_start, search_end):
        script_norm = normalize_for_reading(script_lines[i])

        # 類似度計算（複数の方法）
        # 1. 全体の類似度
        full_score = SequenceMatcher(None, whisper_norm, script_norm).ratio()

        # 2. Whisperテキストが台本の一部を含んでいるか
        # 3. 台本テキストがWhisperの一部を含んでいるか
        partial_score = 0
        if len(script_norm) > 3 and len(whisper_norm) > 3:
            # 短い方が長い方に含まれているかチェック
            if script_norm in whisper_norm or whisper_norm in script_norm:
                partial_score = 0.8
            else:
                # 部分一致（先頭5文字、末尾5文字）
                if len(script_norm) >= 5 and len(whisper_norm) >= 5:
                    if script_norm[:5] in whisper_norm or whisper_norm[:5] in script_norm:
                        partial_score = max(partial_score, 0.5)
                    if script_norm[-5:] in whisper_norm or whisper_norm[-5:] in script_norm:
                        partial_score = max(partial_score, 0.5)

        # 最も高いスコアを採用
        score = max(full_score, partial_score)

        # 順序ボーナス（現在位置に近いほど加点、前方を優先）
        distance = i - start_idx
        if distance >= 0:  # 前方
            order_bonus = 0.15 * (1 - distance / window)
        else:  # 後方（ペナルティ小）
            order_bonus = 0.05 * (1 + distance / 5)

        adjusted_score = score + order_bonus

        if adjusted_score > best_score:
            best_score = adjusted_score
            best_line = script_lines[i]
            best_idx = i

    # ボーナス分を除いたスコアを返す
    return best_line, best_idx, max(0, best_score - 0.15)

def determine_style(text: str) -> tuple:
    """スタイル判定"""
    warning_words = ['大損', '溶ける', '解ける', '失敗', '危険', '地雷', 'ダメ', '怖い', '最悪', '損', '削られ', '厳し', '重い', '難し', '詰み', '折れ', '負け']
    success_words = ['簡単', '放置', '完成', '稼げ', 'すごい', 'OK', '需要', '伸び', '強い', '最強', '早い', '高い']
    emphasis_words = ['結論', '重要', '違います', 'ポイント', '注意', '大事', 'ティア', '条件']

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

def main():
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('/Applications/project-B')

    # パス
    script_path = base / 'public' / '台本' / 'script.txt'
    if not script_path.exists():
        script_path = base / 'public' / 'script.txt'

    transcript_path = base / 'transcripts' / 'master_cut.json'
    output_path = base / 'src' / 'Subtitles' / 'subtitleData.ts'

    print(f"台本: {script_path}")
    print(f"Whisper: {transcript_path}")

    # 読み込み
    script_lines = parse_script_lines(script_path)
    whisper_segments = load_transcription(transcript_path)

    print(f"台本行数: {len(script_lines)}")
    print(f"Whisperセグメント: {len(whisper_segments)}")

    # 強制マッピング
    current_script_idx = 0
    matched_subtitles = []
    match_count = 0
    low_match_count = 0

    for seg in whisper_segments:
        whisper_text = seg.get('text', '').strip()
        if not whisper_text:
            continue

        # 台本から最も近いテキストを探す
        best_line, best_idx, score = find_best_script_match(
            whisper_text, script_lines, current_script_idx
        )

        # 30%以上の一致なら台本テキストを使用（強制マッピング）
        if score > 0.30 and best_idx >= 0:
            final_text = best_line
            current_script_idx = best_idx + 1  # 次の検索開始位置を更新
            match_count += 1
            matched = True
        else:
            # アドリブまたは一致しない場合はWhisperテキストを使用
            final_text = whisper_text
            # よくある誤変換を修正
            final_text = final_text.replace('服業', '副業')
            final_text = final_text.replace('集入', '収入')
            final_text = final_text.replace('集液', '収益')
            final_text = final_text.replace('持久', '時給')
            final_text = final_text.replace('地球', '時給')
            final_text = final_text.replace('大行', '代行')
            final_text = final_text.replace('大工', '代行')
            final_text = final_text.replace('短化', '単価')
            final_text = final_text.replace('生地', '記事')
            final_text = final_text.replace('財効', '在庫')
            final_text = final_text.replace('両産', '量産')
            final_text = final_text.replace('終極', '集客')
            final_text = final_text.replace('襲撃', '収益')
            final_text = final_text.replace('動戦', '導線')
            final_text = final_text.replace('協語', '競合')
            final_text = final_text.replace('ない度', '難易度')
            final_text = final_text.replace('高学性化', '確実に成果')
            final_text = final_text.replace('STR', 'Sティア')
            final_text = final_text.replace('ATR', 'Aティア')
            low_match_count += 1
            matched = False

        matched_subtitles.append({
            'text': final_text,
            'start': seg.get('start', 0),
            'end': seg.get('end', 0),
            'original': whisper_text,
            'matched': matched,
            'score': score
        })

    print(f"\n台本マッチ: {match_count}/{len(matched_subtitles)} ({100*match_count/len(matched_subtitles):.1f}%)")
    print(f"低マッチ（アドリブ/誤認識）: {low_match_count}")

    # 整合性チェック: 連続する低スコアを検出
    print("\n=== 整合性チェック ===")
    consecutive_low = 0
    problem_areas = []
    for i, sub in enumerate(matched_subtitles):
        if not sub['matched']:
            consecutive_low += 1
        else:
            if consecutive_low >= 3:
                problem_areas.append((i - consecutive_low, i - 1, consecutive_low))
            consecutive_low = 0

    if problem_areas:
        print(f"警告: {len(problem_areas)}箇所で連続低マッチを検出")
        for start, end, count in problem_areas[:5]:
            print(f"  セグメント {start}-{end} ({count}連続)")
    else:
        print("問題なし: 大きなマッピングズレは検出されませんでした")

    # TypeScript生成
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        f"// FPS: {FPS}",
        f"// 台本マッチ: {match_count}/{len(matched_subtitles)}",
        f"// 生成: force_map_script.py",
        "",
        "export const subtitleData: SubtitleSegment[] = ["
    ]

    for i, sub in enumerate(matched_subtitles):
        text = sub['text'].strip()
        start_frame = int(sub['start'] * FPS)
        end_frame = int(sub['end'] * FPS)
        style, animation, highlight = determine_style(text)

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

    print(f"\n✅ 生成: {len(matched_subtitles)}字幕 → {output_path}")

    # 最初の15件を表示
    print("\n=== 最初の15字幕 ===")
    for i, sub in enumerate(matched_subtitles[:15]):
        marker = "✓" if sub['matched'] else "✗"
        score_str = f"{sub['score']:.0%}" if sub['score'] else "N/A"
        print(f"  {marker} [{sub['start']:.1f}s] ({score_str}) {sub['text'][:40]}...")

if __name__ == '__main__':
    main()
