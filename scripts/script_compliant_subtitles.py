#!/usr/bin/env python3
"""
台本完全準拠 字幕生成スクリプト

【処理フロー】
1. Whisperタイムスタンプを「器」として使用
2. 台本を順番にマッピング（発音類似度でアライメント）
3. 抜け漏れ区間を補完
4. subtitleData.ts を出力
"""

import json
from pathlib import Path
import sys
from difflib import SequenceMatcher
import re

FPS = 30

def load_whisper_segments(path: str) -> list:
    """Whisper出力からセグメント（タイムスタンプ）を取得"""
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data['segments']

def parse_script(path: str) -> list:
    """台本を文単位でパース"""
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()

    lines = []
    for line in content.split('\n'):
        line = line.strip()

        # 【】で囲まれた見出しの処理
        if line.startswith('【') and '】' in line:
            # 最初のタイトル行は含める（動画で読み上げられる）
            if len(lines) == 0:
                # 【】を除去してタイトルテキストだけ抽出
                title_text = line.replace('【', '').replace('】', '')
                lines.append(title_text)
            # それ以外の【】見出しは無視（セクション区切り）
            continue

        # ・で始まる箇条書きは・を除去
        if line.startswith('・'):
            line = line[1:].strip()

        if line:
            lines.append(line)

    return lines

def normalize_for_comparison(text: str) -> str:
    """発音比較用に正規化"""
    text = text.lower()
    # 句読点・記号除去
    for c in '、。！？…「」""・　 （）()【】〜～ー−':
        text = text.replace(c, '')
    return text

def calculate_similarity(text1: str, text2: str) -> float:
    """2つのテキストの類似度を計算"""
    norm1 = normalize_for_comparison(text1)
    norm2 = normalize_for_comparison(text2)
    return SequenceMatcher(None, norm1, norm2).ratio()

def sequential_mapping(whisper_segments: list, script_lines: list) -> list:
    """
    台本を順番にWhisperセグメントにマッピング

    ロジック:
    - 台本の各行を順番に処理
    - 各行に対して、最も類似度の高いWhisperセグメントを探す
    - ただし、順序を大きく逸脱しないよう制限
    """
    result = []
    script_idx = 0

    # Whisperセグメントごとに処理
    for seg_idx, seg in enumerate(whisper_segments):
        whisper_text = seg.get('text', '').strip()
        if not whisper_text:
            continue

        start_time = seg.get('start', 0)
        end_time = seg.get('end', 0)

        # 現在位置から前後10行の台本行をチェック
        best_score = 0
        best_script_idx = script_idx
        best_script_line = whisper_text  # デフォルトはWhisperテキスト

        search_start = max(0, script_idx - 3)
        search_end = min(len(script_lines), script_idx + 15)

        for i in range(search_start, search_end):
            score = calculate_similarity(whisper_text, script_lines[i])

            # 順序に近いほどボーナス
            distance = abs(i - script_idx)
            order_bonus = 0.1 * max(0, 1 - distance / 10)
            adjusted_score = score + order_bonus

            if adjusted_score > best_score:
                best_score = adjusted_score
                best_script_idx = i
                best_script_line = script_lines[i]

        # 25%以上の類似度があれば台本テキストを採用（強制マッピング）
        if best_score > 0.25:
            final_text = best_script_line
            script_idx = best_script_idx + 1  # 次の検索開始位置を更新
            matched = True
        else:
            # 類似度が低い場合は誤字修正したWhisperテキストを使用
            final_text = fix_common_errors(whisper_text)
            matched = False

        result.append({
            'start': start_time,
            'end': end_time,
            'text': final_text,
            'whisper_text': whisper_text,
            'matched': matched,
            'score': best_score
        })

    return result, script_idx

def fix_common_errors(text: str) -> str:
    """よくある誤変換を修正"""
    replacements = [
        ('服業', '副業'), ('集入', '収入'), ('集液', '収益'),
        ('襲撃', '収益'), ('持久', '時給'), ('地球', '時給'),
        ('大行', '代行'), ('大工', '代行'), ('短化', '単価'),
        ('生地', '記事'), ('財効', '在庫'), ('両産', '量産'),
        ('終極', '集客'), ('動戦', '導線'), ('協語', '競合'),
        ('ない度', '難易度'), ('高学性化', '確実に成果'),
        ('STR', 'Sティア'), ('ATR', 'Aティア'), ('BTR', 'Bティア'),
        ('CTR', 'Cティア'), ('DTR', 'Dティア'), ('ETR', 'Eティア'),
        ('30戦', '30選'), ('整通', '精通'), ('子列', '熾烈'),
        ('強素', '競争'), ('の招待', 'の正体'), ('実習', '時給'),
        ('客家', '百科'), ('総で', 'そうで'), ('講座', '口座'),
    ]
    for old, new in replacements:
        text = text.replace(old, new)
    return text

def fill_gaps(subtitles: list, script_lines: list, used_script_idx: int) -> list:
    """
    抜け漏れ区間を補完
    - 前後の字幕間に大きなギャップがある場合
    - まだ使われていない台本行がある場合
    """
    if not subtitles:
        return subtitles

    filled = []
    remaining_scripts = script_lines[used_script_idx:]
    remaining_idx = 0

    for i, sub in enumerate(subtitles):
        # 前の字幕との間にギャップがあるかチェック
        if i > 0:
            prev_end = subtitles[i-1]['end']
            curr_start = sub['start']
            gap = curr_start - prev_end

            # 0.5秒以上のギャップがあり、未使用の台本行がある場合
            if gap > 0.5 and remaining_idx < len(remaining_scripts):
                # ギャップに台本行を挿入
                gap_text = remaining_scripts[remaining_idx]
                filled.append({
                    'start': prev_end + 0.1,
                    'end': curr_start - 0.1,
                    'text': gap_text,
                    'whisper_text': '[補完]',
                    'matched': True,
                    'score': 0,
                    'filled': True
                })
                remaining_idx += 1

        filled.append(sub)

    return filled

def determine_style(text: str) -> tuple:
    """スタイル判定"""
    warning_words = ['大損', '失敗', '危険', '怖い', '損', '削られ', '厳し', '重い', '難し', '詰み', '折れ', '負け', '弱', 'きつい', '切られ']
    success_words = ['簡単', '稼げ', '需要', '伸び', '強い', '最強', '早い', '高い', 'おすすめ', 'オススメ', '即金', '安定']
    emphasis_words = ['結論', '重要', 'ポイント', '注意', '大事', 'ティア', '条件', 'だから', 'ということで']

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

def generate_typescript(subtitles: list, output_path: str, match_count: int, total: int):
    """subtitleData.ts を生成"""
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        f"// FPS: {FPS}",
        f"// 台本マッチ: {match_count}/{total}",
        f"// 生成: script_compliant_subtitles.py（台本完全準拠版）",
        "",
        "export const subtitleData: SubtitleSegment[] = ["
    ]

    for i, sub in enumerate(subtitles):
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

def main():
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('/Applications/project-B')

    # パス設定
    script_path = base / 'public' / '台本' / 'script.txt'
    if not script_path.exists():
        script_path = base / 'public' / 'script.txt'

    whisper_path = base / 'transcripts' / 'master_cut.json'
    output_path = base / 'src' / 'Subtitles' / 'subtitleData.ts'

    print("=" * 60)
    print("台本完全準拠 字幕生成")
    print("=" * 60)
    print(f"台本: {script_path}")
    print(f"Whisper: {whisper_path}")
    print()

    # データ読み込み
    script_lines = parse_script(script_path)
    whisper_segments = load_whisper_segments(whisper_path)

    print(f"台本行数: {len(script_lines)}")
    print(f"Whisperセグメント: {len(whisper_segments)}")
    print()

    # Step 1: 順次マッピング
    print("[Step 1] 台本を順番にマッピング中...")
    subtitles, used_script_idx = sequential_mapping(whisper_segments, script_lines)

    match_count = sum(1 for s in subtitles if s['matched'])
    print(f"  マッチ: {match_count}/{len(subtitles)} ({100*match_count/len(subtitles):.1f}%)")
    print(f"  使用済み台本行: {used_script_idx}/{len(script_lines)}")
    print()

    # Step 2: ギャップ補完（オプション）
    # print("[Step 2] 抜け漏れ補完中...")
    # subtitles = fill_gaps(subtitles, script_lines, used_script_idx)
    # print(f"  補完後: {len(subtitles)}字幕")
    # print()

    # Step 3: TypeScript出力
    print("[Step 2] TypeScript生成中...")
    generate_typescript(subtitles, str(output_path), match_count, len(subtitles))
    print(f"  出力: {output_path}")
    print()

    print("=" * 60)
    print("完了")
    print("=" * 60)
    print(f"  総字幕数: {len(subtitles)}")
    print(f"  台本マッチ: {match_count} ({100*match_count/len(subtitles):.1f}%)")
    print()

    # サンプル出力
    print("=== 最初の15字幕 ===")
    for i, sub in enumerate(subtitles[:15]):
        marker = "✓" if sub['matched'] else "✗"
        filled = "[補完]" if sub.get('filled') else ""
        print(f"  {marker} [{sub['start']:.1f}s] {sub['text'][:45]}... {filled}")

if __name__ == '__main__':
    main()
