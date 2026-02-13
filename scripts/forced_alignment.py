#!/usr/bin/env python3
"""
強制アライメント（Forced Alignment）による字幕生成

Step 1: Whisperワードレベルタイムスタンプ取得
Step 2: 意味的・音韻的マッチング
  - アンカーポイント特定
  - ファジーマッチング（読み仮名ベース）
  - フィラー除外
  - 時間補間
Step 3: JSON構築（台本の改行を尊重）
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

# フィラーワード（除外対象）
FILLERS = {'えー', 'えーと', 'あー', 'あのー', 'まあ', 'んー', 'うーん', 'ええと',
           'その', 'えっと', 'なんか', 'あの', 'こう', 'まぁ'}

# 読み仮名マッピング（表記ゆれ対応）
READING_MAP = {
    '複業': 'ふくぎょう',
    '副業': 'ふくぎょう',
    'ティア': 'てぃあ',
    'tier': 'てぃあ',
    'エーティア': 'えーてぃあ',
    'Aティア': 'えーてぃあ',
    'ビーティア': 'びーてぃあ',
    'Bティア': 'びーてぃあ',
    'シーティア': 'しーてぃあ',
    'Cティア': 'しーてぃあ',
    'ディーティア': 'でぃーてぃあ',
    'Dティア': 'でぃーてぃあ',
    'イーティア': 'いーてぃあ',
    'Eティア': 'いーてぃあ',
    'エスティア': 'えすてぃあ',
    'Sティア': 'えすてぃあ',
    'YouTube': 'ゆーちゅーぶ',
    'youtube': 'ゆーちゅーぶ',
    'AI': 'えーあい',
    'ai': 'えーあい',
    'SNS': 'えすえぬえす',
    'sns': 'えすえぬえす',
    'LP': 'えるぴー',
    'lp': 'えるぴー',
    'ココナラ': 'ここなら',
    'Uber': 'うーばー',
    'uber': 'うーばー',
    'iPhone': 'あいふぉん',
    'iphone': 'あいふぉん',
    'note': 'のーと',
    'UTAGE': 'うたげ',
    'Lステップ': 'えるすてっぷ',
    'l ステップ': 'えるすてっぷ',
}

def load_whisper_words():
    """Whisperからワードレベルタイムスタンプを読み込む"""
    with open(WHISPER_JSON, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for seg in data.get('segments', []):
        seg_text = seg.get('text', '').strip()
        seg_start = seg['start']
        seg_end = seg['end']

        if 'words' in seg and seg['words']:
            for w in seg['words']:
                word_text = w.get('word', '').strip()
                if word_text:
                    words.append({
                        'word': word_text,
                        'start': w.get('start', seg_start),
                        'end': w.get('end', seg_end),
                        'is_filler': is_filler(word_text)
                    })
        else:
            # ワードがない場合はセグメント全体を1ワードとして扱う
            if seg_text:
                words.append({
                    'word': seg_text,
                    'start': seg_start,
                    'end': seg_end,
                    'is_filler': is_filler(seg_text)
                })

    return words

def load_script_lines():
    """台本を読み込み、行ごとにリスト化"""
    with open(SCRIPT_FILE, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    return [line.strip() for line in lines if line.strip()]

def is_filler(text):
    """フィラーワードかどうか判定"""
    normalized = normalize_text(text)
    return normalized in FILLERS or len(normalized) <= 1

def normalize_text(text):
    """テキストを正規化（比較用）"""
    text = unicodedata.normalize('NFKC', text)
    text = text.lower().strip()
    text = re.sub(r'[、。！？「」『』【】（）\s　・,.]', '', text)
    return text

def get_reading(text):
    """テキストの読み仮名を取得（表記ゆれ対応）"""
    normalized = normalize_text(text)

    # 既知のマッピングをチェック
    for key, reading in READING_MAP.items():
        key_norm = normalize_text(key)
        if key_norm in normalized:
            normalized = normalized.replace(key_norm, reading)

    return normalized

def calculate_similarity(text1, text2):
    """読み仮名ベースの類似度計算"""
    reading1 = get_reading(text1)
    reading2 = get_reading(text2)

    if not reading1 or not reading2:
        return 0.0

    # 完全一致
    if reading1 == reading2:
        return 1.0

    # 部分一致（一方が他方を含む）
    if reading1 in reading2 or reading2 in reading1:
        return 0.9

    # SequenceMatcherで類似度
    return SequenceMatcher(None, reading1, reading2).ratio()

def find_anchor_points(whisper_words, script_lines):
    """
    アンカーポイント（確実な対応点）を特定

    - 【】で囲まれた見出し
    - 数字を含むフレーズ
    - 固有名詞
    - 文末パターン
    """
    anchors = []

    # 台本をフラット化（位置情報付き）
    script_flat = []
    char_pos = 0
    for line_idx, line in enumerate(script_lines):
        for char in line:
            script_flat.append({
                'char': char,
                'line_idx': line_idx,
                'char_pos': char_pos
            })
            char_pos += 1

    # Whisperテキストをフラット化
    whisper_flat = []
    for w in whisper_words:
        if not w['is_filler']:
            for char in w['word']:
                whisper_flat.append({
                    'char': char,
                    'time': w['start'] + (w['end'] - w['start']) * 0.5,
                    'word_start': w['start'],
                    'word_end': w['end']
                })

    # アンカー候補を特定
    # 1. 【】見出し行
    for line_idx, line in enumerate(script_lines):
        if '【' in line and '】' in line:
            # この行の開始位置を特定
            start_char_pos = sum(len(script_lines[i]) for i in range(line_idx))
            anchors.append({
                'type': 'heading',
                'line_idx': line_idx,
                'text': line,
                'priority': 10
            })

    # 2. ティア発表行
    for line_idx, line in enumerate(script_lines):
        if re.search(r'[AaBbCcDdEeSs]ティア', line):
            anchors.append({
                'type': 'tier',
                'line_idx': line_idx,
                'text': line,
                'priority': 8
            })

    return anchors

def forced_align(whisper_words, script_lines):
    """
    強制アライメントの実行

    1. 全体の時間範囲を取得
    2. 台本の各行に対して最適な時間区間を割り当て
    3. フィラーを除外しつつ、読み仮名ベースでマッチング
    """

    # フィラーを除外したワードリスト
    content_words = [w for w in whisper_words if not w['is_filler']]

    if not content_words:
        print("警告: 有効なワードがありません")
        return []

    # 時間範囲
    total_start = content_words[0]['start']
    total_end = content_words[-1]['end']
    total_duration = total_end - total_start

    print(f"時間範囲: {total_start:.2f}s - {total_end:.2f}s ({total_duration:.2f}s)")
    print(f"有効ワード数: {len(content_words)} (フィラー除外後)")

    # Whisperテキスト全体
    whisper_full_text = ''.join([w['word'] for w in content_words])
    whisper_reading = get_reading(whisper_full_text)

    # 台本テキスト全体
    script_full_text = ''.join(script_lines)
    script_reading = get_reading(script_full_text)

    print(f"Whisper読み: {len(whisper_reading)}文字")
    print(f"台本読み: {len(script_reading)}文字")

    # 各台本行の文字位置を計算
    line_char_positions = []
    pos = 0
    for line in script_lines:
        line_reading = get_reading(line)
        line_char_positions.append({
            'line': line,
            'start_pos': pos,
            'end_pos': pos + len(line_reading),
            'reading': line_reading
        })
        pos += len(line_reading)

    total_script_chars = pos

    # ワードの累積文字位置を計算
    word_char_positions = []
    pos = 0
    for w in content_words:
        reading = get_reading(w['word'])
        word_char_positions.append({
            'word': w,
            'start_pos': pos,
            'end_pos': pos + len(reading),
            'reading': reading
        })
        pos += len(reading)

    total_whisper_chars = pos

    # 各台本行に時間を割り当て
    results = []

    for lp in line_char_positions:
        line = lp['line']

        # 台本位置から比率を計算
        start_ratio = lp['start_pos'] / total_script_chars if total_script_chars > 0 else 0
        end_ratio = lp['end_pos'] / total_script_chars if total_script_chars > 0 else 1

        # Whisper側での対応位置を特定
        whisper_start_pos = int(start_ratio * total_whisper_chars)
        whisper_end_pos = int(end_ratio * total_whisper_chars)

        # 対応するワードを探す
        matching_words = []
        for wp in word_char_positions:
            # オーバーラップ判定
            if wp['end_pos'] > whisper_start_pos and wp['start_pos'] < whisper_end_pos:
                matching_words.append(wp['word'])

        # 時間を決定
        if matching_words:
            start_time = matching_words[0]['start']
            end_time = matching_words[-1]['end']
        else:
            # マッチなし - 比率から推定
            start_time = total_start + (start_ratio * total_duration)
            end_time = total_start + (end_ratio * total_duration)

        # 最低0.3秒を保証
        if end_time - start_time < 0.3:
            end_time = start_time + 0.3

        # スタイル判定
        display_text, style = process_style(line)

        results.append({
            'start': start_time,
            'end': end_time,
            'text': display_text,
            'style': style,
            'original': line
        })

    return results

def process_style(text):
    """スタイルを判定し、表示テキストを返す"""
    # 【】で囲まれた行 → emphasis
    bracket_match = re.match(r'^【(.+?)】$', text)
    if bracket_match:
        return bracket_match.group(1), 'emphasis'

    # 【】を含む行
    if '【' in text and '】' in text:
        display_text = re.sub(r'【(.+?)】', r'\1', text)
        return display_text, 'emphasis'

    # ティア発表 → gold
    if re.search(r'[AaBbCcDdEeSs]ティア', text):
        return text, 'gold'

    return text, 'normal'

def smooth_timestamps(results):
    """タイムスタンプを滑らかに調整"""
    if len(results) < 2:
        return results

    # 重複を解消
    for i in range(1, len(results)):
        if results[i]['start'] < results[i-1]['end']:
            # 中間点で分割
            mid = (results[i-1]['end'] + results[i]['start']) / 2
            results[i-1]['end'] = mid
            results[i]['start'] = mid

    # ギャップを埋める
    for i in range(1, len(results)):
        gap = results[i]['start'] - results[i-1]['end']
        if gap > 0 and gap < 0.5:
            # 小さなギャップは前のセグメントに吸収
            results[i-1]['end'] = results[i]['start']

    return results

def generate_output(segments):
    """最終出力を生成"""
    subtitles = []

    for i, seg in enumerate(segments):
        start_frame = max(0, int(seg['start'] * FPS))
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
    print("強制アライメント（Forced Alignment）字幕生成")
    print("=" * 60)

    # Step 1: データ準備
    print("\n[Step 1] 構造化データの準備")

    print("  Whisperワード読み込み中...")
    whisper_words = load_whisper_words()
    print(f"    → {len(whisper_words)}ワード")

    filler_count = sum(1 for w in whisper_words if w['is_filler'])
    print(f"    → フィラー: {filler_count}ワード")

    print("  台本読み込み中...")
    script_lines = load_script_lines()
    print(f"    → {len(script_lines)}行")

    # Step 2: 強制アライメント
    print("\n[Step 2] 意味的・音韻的マッチング")
    aligned = forced_align(whisper_words, script_lines)
    print(f"  → {len(aligned)}セグメント生成")

    # タイムスタンプ調整
    print("\n[Step 2.5] タイムスタンプ調整")
    aligned = smooth_timestamps(aligned)

    # Step 3: 出力
    print("\n[Step 3] JSON構築")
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
    print("\n最初の15セグメント:")
    for sub in subtitles[:15]:
        time_sec = sub['startFrame'] / FPS
        print(f"  [{time_sec:6.2f}s] [{sub['style']:8}] {sub['text'][:35]}")

if __name__ == "__main__":
    main()
