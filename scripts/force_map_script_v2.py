#!/usr/bin/env python3
"""
台本マッピングスクリプト v2
- Whisperのタイムスタンプを保持（絶対に変更しない）
- 台本テキストで可能な限り置換
- 誤字修正を強化
"""

import json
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
        if line.startswith('【') and '】' in line:
            continue
        if line.startswith('・'):
            line = line[1:].strip()
        if line:
            lines.append(line)
    return lines

def normalize(text: str) -> str:
    """比較用に正規化"""
    text = text.lower()
    for c in '、。！？…「」""・　 （）()【】〜～ー−':
        text = text.replace(c, '')
    return text

def fix_common_errors(text: str) -> str:
    """よくある誤変換を修正"""
    replacements = [
        ('服業', '副業'),
        ('集入', '収入'),
        ('集液', '収益'),
        ('襲撃', '収益'),
        ('持久', '時給'),
        ('地球', '時給'),
        ('大行', '代行'),
        ('大工', '代行'),
        ('短化', '単価'),
        ('生地', '記事'),
        ('財効', '在庫'),
        ('両産', '量産'),
        ('終極', '集客'),
        ('動戦', '導線'),
        ('協語', '競合'),
        ('ない度', '難易度'),
        ('高学性化', '確実に成果'),
        ('STR', 'Sティア'),
        ('ATR', 'Aティア'),
        ('BTR', 'Bティア'),
        ('CTR', 'Cティア'),
        ('DTR', 'Dティア'),
        ('ETR', 'Eティア'),
        ('ティア表', 'ティアリスト'),
        ('30戦', '30選'),
        ('おすすめ', 'オススメ'),
        ('ゼロから', '0から'),
        ('整通', '精通'),
        ('子列', '熾烈'),
        ('強素', '競争'),
        ('の招待', 'の正体'),
        ('実習', '時給'),
        ('客家', '百科'),
        ('服業診断', '副業診断'),
    ]
    for old, new in replacements:
        text = text.replace(old, new)
    return text

def find_best_match(whisper_text: str, script_lines: list, used_indices: set) -> tuple:
    """Whisperテキストに最も近い台本行を見つける"""
    whisper_norm = normalize(whisper_text)

    best_score = 0
    best_line = whisper_text
    best_idx = -1

    for i, script_line in enumerate(script_lines):
        if i in used_indices:
            continue

        script_norm = normalize(script_line)
        score = SequenceMatcher(None, whisper_norm, script_norm).ratio()

        if score > best_score:
            best_score = score
            best_line = script_line
            best_idx = i

    return best_line, best_idx, best_score

def determine_style(text: str) -> tuple:
    """スタイル判定"""
    warning_words = ['大損', '溶ける', '失敗', '危険', '地雷', 'ダメ', '怖い', '最悪', '損', '削られ', '厳し', '重い', '難し', '詰み', '折れ', '負け', '弱', 'きつい']
    success_words = ['簡単', '放置', '完成', '稼げ', 'すごい', 'OK', '需要', '伸び', '強い', '最強', '早い', '高い', 'おすすめ', 'オススメ']
    emphasis_words = ['結論', '重要', '違います', 'ポイント', '注意', '大事', 'ティア', '条件', 'だから']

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

    script_path = base / 'public' / '台本' / 'script.txt'
    if not script_path.exists():
        script_path = base / 'public' / 'script.txt'

    transcript_path = base / 'transcripts' / 'master_cut.json'
    output_path = base / 'src' / 'Subtitles' / 'subtitleData.ts'

    print(f"台本: {script_path}")
    print(f"Whisper: {transcript_path}")

    script_lines = parse_script_lines(script_path)
    whisper_segments = load_transcription(transcript_path)

    print(f"台本行数: {len(script_lines)}")
    print(f"Whisperセグメント: {len(whisper_segments)}")

    # マッチング
    used_indices = set()
    matched_subtitles = []
    match_count = 0

    for seg in whisper_segments:
        whisper_text = seg.get('text', '').strip()
        if not whisper_text:
            continue

        # 台本から最も近いテキストを探す
        best_line, best_idx, score = find_best_match(whisper_text, script_lines, used_indices)

        # 45%以上の一致なら台本テキストを使用
        if score > 0.45 and best_idx >= 0:
            final_text = best_line
            used_indices.add(best_idx)
            match_count += 1
            matched = True
        else:
            # 一致しない場合はWhisperテキストを使用（誤字修正）
            final_text = fix_common_errors(whisper_text)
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

    # TypeScript生成
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        f"// FPS: {FPS}",
        f"// 台本マッチ: {match_count}/{len(matched_subtitles)}",
        f"// 生成: force_map_script_v2.py",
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

    # 最初の20件を表示
    print("\n=== 最初の20字幕 ===")
    for i, sub in enumerate(matched_subtitles[:20]):
        marker = "✓" if sub['matched'] else "✗"
        score_str = f"{sub['score']:.0%}"
        print(f"  {marker} [{sub['start']:.1f}s] ({score_str}) {sub['text'][:45]}...")

if __name__ == '__main__':
    main()
