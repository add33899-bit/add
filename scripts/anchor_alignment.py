#!/usr/bin/env python3
"""
アンカー方式（Anchor-based Alignment）による字幕生成

Phase 1: ワードタイムスタンプ取得
Phase 2: アンカー（固定点）特定
Phase 3: 時間の補間（Interpolation）
Phase 4: JSON出力
"""

import json
import re
from pathlib import Path
from difflib import SequenceMatcher
import unicodedata

# 設定
FPS = 30
WHISPER_JSON = Path("temp_whisper/audio_only.json")
SCRIPT_FILE = Path("public/script_cleaned.txt")
OUTPUT_TS = Path("src/Subtitles/subtitleData.ts")
OUTPUT_JSON = Path("src/subtitles/subtitles.json")

# 読み仮名マッピング（表記ゆれ対応）
READING_MAP = {
    '複業': 'ふくぎょう', '副業': 'ふくぎょう',
    'ティア': 'てぃあ', 'tier': 'てぃあ',
    'エーティア': 'えーてぃあ', 'Aティア': 'えーてぃあ',
    'ビーティア': 'びーてぃあ', 'Bティア': 'びーてぃあ',
    'シーティア': 'しーてぃあ', 'Cティア': 'しーてぃあ',
    'ディーティア': 'でぃーてぃあ', 'Dティア': 'でぃーてぃあ',
    'イーティア': 'いーてぃあ', 'Eティア': 'いーてぃあ',
    'エスティア': 'えすてぃあ', 'Sティア': 'えすてぃあ',
    'YouTube': 'ゆーちゅーぶ', 'youtube': 'ゆーちゅーぶ',
    'AI': 'えーあい', 'ai': 'えーあい',
    'SNS': 'えすえぬえす', 'LP': 'えるぴー',
    'Uber': 'うーばー', 'iPhone': 'あいふぉん',
    'UTAGE': 'うたげ', 'Lステップ': 'えるすてっぷ',
}

def load_whisper_words():
    """Phase 1: ワードタイムスタンプを取得"""
    with open(WHISPER_JSON, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for seg in data.get('segments', []):
        if 'words' in seg and seg['words']:
            for w in seg['words']:
                word_text = w.get('word', '').strip()
                if word_text:
                    words.append({
                        'word': word_text,
                        'start': w.get('start', 0),
                        'end': w.get('end', 0),
                        'reading': get_reading(word_text)
                    })

    return words

def load_script():
    """台本を読み込み"""
    with open(SCRIPT_FILE, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    return [line.rstrip('\n') for line in lines]

def normalize_text(text):
    """正規化"""
    text = unicodedata.normalize('NFKC', text)
    text = re.sub(r'[、。！？「」『』【】（）\s　・,.\-→"\'"]', '', text)
    return text.lower()

def get_reading(text):
    """読み仮名を取得"""
    normalized = normalize_text(text)
    for key, reading in READING_MAP.items():
        key_norm = normalize_text(key)
        if key_norm and key_norm in normalized:
            normalized = normalized.replace(key_norm, reading)
    return normalized

def find_anchors(whisper_words, script_lines):
    """
    Phase 2: アンカー（固定点）を特定

    アンカー条件:
    - 発音が完全一致する単語
    - 文頭・文末を優先
    - 固有名詞を優先
    """

    print("\n=== Phase 2: アンカー特定 ===")

    # 台本をフラット化（文字単位）
    script_chars = []
    char_to_line = []  # 各文字がどの行に属するか

    for line_idx, line in enumerate(script_lines):
        clean_line = line.strip()
        if not clean_line:
            continue

        # 【】を除去した表示テキスト
        display_text = re.sub(r'【(.+?)】', r'\1', clean_line)
        display_text = normalize_text(display_text)

        for char in display_text:
            script_chars.append(char)
            char_to_line.append(line_idx)

    # Whisperワードをフラット化（文字単位、タイムスタンプ付き）
    whisper_chars = []
    for w in whisper_words:
        reading = w['reading']
        if not reading:
            continue

        char_duration = (w['end'] - w['start']) / len(reading) if len(reading) > 0 else 0

        for i, char in enumerate(reading):
            whisper_chars.append({
                'char': char,
                'start': w['start'] + (i * char_duration),
                'end': w['start'] + ((i + 1) * char_duration),
                'word': w['word']
            })

    print(f"  台本文字数: {len(script_chars)}")
    print(f"  Whisper文字数: {len(whisper_chars)}")

    # Dynamic Programming で最適アライメントを求める
    # 簡略化: 文字位置の比率でマッピング
    anchors = []

    # 重要ポイント（アンカー候補）を特定
    # 1. 各行の先頭と末尾
    # 2. 数字を含む箇所
    # 3. 固有名詞

    line_start_positions = []
    pos = 0
    for line_idx, line in enumerate(script_lines):
        clean_line = line.strip()
        if not clean_line:
            continue

        display_text = re.sub(r'【(.+?)】', r'\1', clean_line)
        display_norm = normalize_text(display_text)

        line_start_positions.append({
            'line_idx': line_idx,
            'char_start': pos,
            'char_end': pos + len(display_norm),
            'text': display_text,
            'normalized': display_norm
        })
        pos += len(display_norm)

    # 文字位置をWhisperタイムスタンプにマッピング
    total_script_chars = len(script_chars)
    total_whisper_chars = len(whisper_chars)

    if total_whisper_chars == 0:
        print("  警告: Whisper文字が0です")
        return [], line_start_positions

    # 各行の開始・終了位置に対応するWhisper時間を特定
    for lsp in line_start_positions:
        # 比率でWhisper位置を推定
        start_ratio = lsp['char_start'] / total_script_chars
        end_ratio = lsp['char_end'] / total_script_chars

        whisper_start_idx = int(start_ratio * total_whisper_chars)
        whisper_end_idx = min(int(end_ratio * total_whisper_chars), total_whisper_chars - 1)

        # 実際のマッチングで調整
        # 行の先頭文字列（最初の3-5文字）を探す
        search_text = lsp['normalized'][:5] if len(lsp['normalized']) >= 5 else lsp['normalized']

        best_match_idx = -1
        best_match_score = 0

        # 推定位置の前後20%の範囲で検索
        search_range = max(50, int(total_whisper_chars * 0.1))
        search_start = max(0, whisper_start_idx - search_range)
        search_end = min(total_whisper_chars, whisper_start_idx + search_range)

        for i in range(search_start, search_end):
            # この位置から始まる文字列との類似度
            whisper_substring = ''.join([wc['char'] for wc in whisper_chars[i:i+len(search_text)]])
            similarity = SequenceMatcher(None, search_text, whisper_substring).ratio()

            if similarity > best_match_score:
                best_match_score = similarity
                best_match_idx = i

        if best_match_idx >= 0 and best_match_score >= 0.5:
            # アンカーとして確定
            anchor_time = whisper_chars[best_match_idx]['start']
            anchors.append({
                'line_idx': lsp['line_idx'],
                'type': 'line_start',
                'time': anchor_time,
                'confidence': best_match_score,
                'text': lsp['text'][:20]
            })
            lsp['anchor_start_time'] = anchor_time
        else:
            # マッチなし - 比率から推定
            if whisper_start_idx < len(whisper_chars):
                lsp['anchor_start_time'] = whisper_chars[whisper_start_idx]['start']
            else:
                lsp['anchor_start_time'] = whisper_chars[-1]['end']

        # 行の終了時間も同様に
        if whisper_end_idx < len(whisper_chars):
            lsp['anchor_end_time'] = whisper_chars[whisper_end_idx]['end']
        else:
            lsp['anchor_end_time'] = whisper_chars[-1]['end']

    print(f"  アンカー数: {len(anchors)}")

    return anchors, line_start_positions

def interpolate_timing(line_positions, total_start, total_end):
    """
    Phase 3: 時間の補間

    アンカー間の時間を均等配分
    ただしアンカーの時間は絶対にずらさない
    + 単調増加を保証
    """

    print("\n=== Phase 3: 時間補間 ===")

    results = []
    last_end_time = total_start

    for i, lsp in enumerate(line_positions):
        start_time = lsp.get('anchor_start_time', total_start)
        end_time = lsp.get('anchor_end_time', total_end)

        # 単調増加を保証: 前のセグメントより後に開始
        if start_time < last_end_time:
            start_time = last_end_time

        # 次の行のアンカー開始時間を超えないように調整
        if i + 1 < len(line_positions):
            next_start = line_positions[i + 1].get('anchor_start_time', total_end)
            # 次の開始が現在より前の場合は無視（後で修正される）
            if next_start > start_time and end_time > next_start:
                end_time = next_start

        # 最低継続時間を保証（0.5秒）
        if end_time - start_time < 0.5:
            end_time = start_time + 0.5

        results.append({
            'start': start_time,
            'end': end_time,
            'text': lsp['text'],
            'line_idx': lsp['line_idx']
        })

        last_end_time = end_time

    # 重複・ギャップの最終調整
    for i in range(1, len(results)):
        # 重複解消: 前のセグメントの終了を次の開始に合わせる
        if results[i-1]['end'] > results[i]['start']:
            results[i-1]['end'] = results[i]['start']

        # ギャップがある場合は前のセグメントを延長
        gap = results[i]['start'] - results[i-1]['end']
        if 0 < gap < 0.3:
            results[i-1]['end'] = results[i]['start']

    return results

def process_style(text):
    """スタイル判定"""
    # 【】で囲まれた行 → emphasis
    bracket_match = re.match(r'^【(.+?)】$', text.strip())
    if bracket_match:
        return bracket_match.group(1), 'emphasis'

    if '【' in text and '】' in text:
        display_text = re.sub(r'【(.+?)】', r'\1', text)
        return display_text, 'emphasis'

    # ティア発表 → gold
    if re.search(r'[AaBbCcDdEeSs]ティア', text):
        return text, 'gold'

    return text, 'normal'


# ============================================================
# Phase 3.5: インテリジェント・グルーピング（読みやすさ優先）
# ============================================================
# 優先順位: 15文字制限 > 1.5秒確保
MIN_DURATION_SEC = 1.5   # 最低表示時間（ゆったり読める）
TARGET_CHARS_MIN = 8     # 理想文字数（下限）
TARGET_CHARS_MAX = 13    # 理想文字数（上限）
MAX_CHARS = 15           # 絶対上限（スマホ可読性）
LINGER_SEC = 0.2         # 余韻（endに追加）
GAP_BEFORE_NEXT = 0.05   # 次の字幕との最小間隔

def split_long_text(text, max_chars, start_time, end_time):
    """
    長いテキストをmax_chars以内に分割

    分割優先順位:
    1. 読点（、）で分割
    2. 句点（。）で分割
    3. 強制的にmax_chars位置で分割
    """
    if len(text) <= max_chars:
        return [{'text': text, 'start': start_time, 'end': end_time}]

    results = []
    remaining = text
    current_start = start_time
    total_duration = end_time - start_time
    total_chars = len(text)

    while len(remaining) > max_chars:
        # 分割位置を探す（max_chars以内で最後の読点または句点）
        split_pos = -1

        # 読点で分割を試みる
        for i in range(min(max_chars, len(remaining)) - 1, 0, -1):
            if remaining[i] == '、':
                split_pos = i + 1  # 読点を含めて分割
                break

        # 読点がなければ他の区切りを探す
        if split_pos == -1:
            for i in range(min(max_chars, len(remaining)) - 1, 0, -1):
                if remaining[i] in ('。', '！', '？', '」', '』'):
                    split_pos = i + 1
                    break

        # 区切りがなければ強制分割
        if split_pos == -1:
            split_pos = max_chars

        # 分割実行
        chunk = remaining[:split_pos]
        remaining = remaining[split_pos:]

        # 時間を按分
        chunk_ratio = len(chunk) / total_chars
        chunk_duration = total_duration * chunk_ratio
        chunk_end = current_start + chunk_duration

        results.append({
            'text': chunk,
            'start': current_start,
            'end': chunk_end
        })

        current_start = chunk_end

    # 残りを追加
    if remaining:
        results.append({
            'text': remaining,
            'start': current_start,
            'end': end_time
        })

    return results


def merge_short_segments(timed_segments, script_lines):
    """
    Phase 3.5: 上限付きグルーピング（1行収め優先）

    絶対ルール: 15文字以内で画面端改行を防止
    推奨ルール: 可能な限り1.0秒以上の表示時間を確保

    優先順位:
    1. 15文字制限（絶対）- これを超えたら必ず分割
    2. 1.0秒以上（推奨）- 文字数制限の範囲内で結合
    3. 句点（。！？）で分割、読点（、）は結合可能
    """

    print("\n=== Phase 3.5: 上限付きグルーピング ===")
    print(f"  絶対上限: {MAX_CHARS}文字, 推奨: {MIN_DURATION_SEC}秒以上")

    if not timed_segments:
        return []

    # Step 1: 長いセグメントを先に分割
    split_segments = []
    for seg in timed_segments:
        line = script_lines[seg['line_idx']]
        display_text, style = process_style(line)

        if len(display_text) > MAX_CHARS:
            # 長いテキストを分割
            chunks = split_long_text(display_text, MAX_CHARS, seg['start'], seg['end'])
            for chunk in chunks:
                split_segments.append({
                    'start': chunk['start'],
                    'end': chunk['end'],
                    'text': seg.get('text', line),
                    'line_idx': seg['line_idx'],
                    'display_text': chunk['text'],
                    'style': style,
                    'ends_with_punctuation': chunk['text'].rstrip().endswith(('。', '！', '？'))
                })
        else:
            seg['display_text'] = display_text
            seg['style'] = style
            seg['ends_with_punctuation'] = display_text.rstrip().endswith(('。', '！', '？'))
            split_segments.append(seg)

    print(f"  長文分割後: {len(split_segments)}セグメント")

    # Step 2: まずスタイル情報を確認（既に付与済み）
    timed_segments = split_segments

    merged = []
    i = 0

    while i < len(timed_segments):
        current = timed_segments[i]
        duration = current['end'] - current['start']

        # 特殊スタイル（emphasis, gold）は結合しない
        if current['style'] in ('emphasis', 'gold'):
            merged.append({
                'start': current['start'],
                'end': current['end'],
                'text': current['display_text'],
                'style': current['style'],
                'line_idx': current['line_idx']
            })
            i += 1
            continue

        # 結合候補を探す
        combined_text = current['display_text']
        combined_start = current['start']
        combined_end = current['end']
        combined_duration = duration
        j = i + 1

        # 結合条件（読みやすさ優先）:
        # - 1.5秒に達するまで積極的に結合
        # - ただし15文字を超えない
        # - 句点（。！？）は1.0秒以上あれば尊重、未満なら結合継続
        while j < len(timed_segments):
            # 文字数上限に達したら終了
            if len(combined_text) >= MAX_CHARS:
                break

            # 1.5秒かつ8文字以上で目標達成
            if (combined_duration >= MIN_DURATION_SEC and
                len(combined_text) >= TARGET_CHARS_MIN):
                break

            # 句点で終わり、かつ1.0秒以上あれば区切りを尊重
            if (current['ends_with_punctuation'] and
                combined_duration >= 1.0):
                break

            next_seg = timed_segments[j]
            next_text, next_style = process_style(script_lines[next_seg['line_idx']])

            # スタイルが異なる場合は結合しない
            if next_style != 'normal':
                break

            # 結合後の文字数チェック
            potential_text = combined_text + next_text
            if len(potential_text) > MAX_CHARS:
                break

            # 結合実行
            combined_text = potential_text
            combined_end = next_seg['end']
            combined_duration = combined_end - combined_start

            # 次のセグメント情報を現在に引き継ぐ（句読点チェック用）
            current = next_seg
            j += 1

        # 余韻を追加（0.2秒）
        combined_end_with_linger = combined_end + LINGER_SEC

        merged.append({
            'start': combined_start,
            'end': combined_end_with_linger,
            'text': combined_text,
            'style': timed_segments[i]['style'],
            'line_idx': timed_segments[i]['line_idx']
        })

        i = j if j > i + 1 else i + 1

    # 重複解消（次の字幕の0.05秒前までに終了）
    for i in range(len(merged) - 1):
        max_end = merged[i + 1]['start'] - GAP_BEFORE_NEXT
        if merged[i]['end'] > max_end:
            merged[i]['end'] = max_end

    # 最低表示時間を保証（1.5秒）
    for seg in merged:
        if seg['end'] - seg['start'] < MIN_DURATION_SEC:
            seg['end'] = seg['start'] + MIN_DURATION_SEC

    # 再度重複解消（次の字幕の0.05秒前まで）
    for i in range(len(merged) - 1):
        max_end = merged[i + 1]['start'] - GAP_BEFORE_NEXT
        if merged[i]['end'] > max_end:
            merged[i]['end'] = max_end
        # 負の表示時間を防ぐ（最低0.5秒を保証）
        if merged[i]['end'] - merged[i]['start'] < 0.5:
            merged[i]['end'] = merged[i]['start'] + 0.5

    # ============================================================
    # 句読点吸着（Punctuation Glue）処理
    # ============================================================
    # 行頭禁則: 句読点が行頭に来ないよう、前の行に移動
    LEADING_PUNCTUATION = ('。', '、', '！', '？', '」', '』', '）', '】', '…', '・')

    punctuation_fixes = 0
    for i in range(1, len(merged)):
        text = merged[i]['text']
        # 先頭の句読点を抽出
        leading_punct = ''
        while text and text[0] in LEADING_PUNCTUATION:
            leading_punct += text[0]
            text = text[1:]

        if leading_punct:
            # 前のセグメントに句読点を移動
            merged[i - 1]['text'] += leading_punct
            merged[i]['text'] = text
            punctuation_fixes += 1

    # 空になったセグメントを除去
    merged = [seg for seg in merged if seg['text'].strip()]

    if punctuation_fixes > 0:
        print(f"  句読点吸着: {punctuation_fixes}箇所修正")

    print(f"  結合前: {len(timed_segments)}セグメント")
    print(f"  結合後: {len(merged)}セグメント")
    print(f"  削減率: {(1 - len(merged)/len(timed_segments))*100:.1f}%")

    # 統計
    durations = [seg['end'] - seg['start'] for seg in merged]
    char_counts = [len(seg['text']) for seg in merged]
    print(f"  表示時間: 最短{min(durations):.2f}秒, 最長{max(durations):.2f}秒, 平均{sum(durations)/len(durations):.2f}秒")
    print(f"  文字数: 最短{min(char_counts)}字, 最長{max(char_counts)}字, 平均{sum(char_counts)/len(char_counts):.1f}字")

    # 目標達成率
    good_duration = sum(1 for d in durations if d >= MIN_DURATION_SEC)
    good_chars = sum(1 for c in char_counts if TARGET_CHARS_MIN <= c <= TARGET_CHARS_MAX)
    print(f"  目標達成率: 時間{good_duration}/{len(merged)} ({good_duration/len(merged)*100:.0f}%), 文字数{good_chars}/{len(merged)} ({good_chars/len(merged)*100:.0f}%)")

    return merged

def generate_json(merged_segments):
    """Phase 4: JSON出力（グルーピング済みデータから生成）"""

    print("\n=== Phase 4: JSON出力 ===")

    subtitles = []
    seg_id = 1
    last_end_frame = -1

    for seg in merged_segments:
        if not seg['text'].strip():
            continue

        # Math.floor相当: 切り捨てでフレーム計算
        start_frame = int(seg['start'] * FPS)  # floor
        end_frame = int(seg['end'] * FPS)      # floor

        # 負のフレームを防ぐ
        start_frame = max(0, start_frame)

        # 前のセグメントとの重複を防ぐ
        if start_frame <= last_end_frame:
            start_frame = last_end_frame + 1

        # 最低30フレーム（1.0秒）を保証
        if end_frame - start_frame < 30:
            end_frame = start_frame + 30

        subtitles.append({
            'id': str(seg_id),
            'text': seg['text'],
            'startFrame': start_frame,
            'endFrame': end_frame,
            'style': seg['style'],
            'highlight': [],
            'animation': 'fadeOnly'
        })

        last_end_frame = end_frame
        seg_id += 1

    # 最終チェック: 重複フレームがないか確認
    overlap_count = 0
    for i in range(1, len(subtitles)):
        if subtitles[i]['startFrame'] < subtitles[i-1]['endFrame']:
            subtitles[i-1]['endFrame'] = subtitles[i]['startFrame']
            overlap_count += 1

    if overlap_count > 0:
        print(f"  重複解消: {overlap_count}箇所")

    return subtitles

def generate_typescript(subtitles):
    """TypeScript出力"""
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
    print("アンカー方式（Anchor-based Alignment）")
    print("=" * 60)

    # Phase 1: ワードタイムスタンプ取得
    print("\n=== Phase 1: ワードタイムスタンプ取得 ===")
    whisper_words = load_whisper_words()
    print(f"  ワード数: {len(whisper_words)}")

    if whisper_words:
        print(f"  時間範囲: {whisper_words[0]['start']:.2f}s - {whisper_words[-1]['end']:.2f}s")
        total_start = whisper_words[0]['start']
        total_end = whisper_words[-1]['end']
    else:
        print("  エラー: ワードが取得できませんでした")
        return

    # 台本読み込み
    script_lines = load_script()
    non_empty = [l for l in script_lines if l.strip()]
    print(f"  台本行数: {len(non_empty)}")

    # Phase 2: アンカー特定
    anchors, line_positions = find_anchors(whisper_words, script_lines)

    # Phase 3: 時間補間
    timed_segments = interpolate_timing(line_positions, total_start, total_end)

    # Phase 3.5: グルーピング（リーダビリティ確保）
    merged_segments = merge_short_segments(timed_segments, script_lines)

    # Phase 4: JSON出力
    subtitles = generate_json(merged_segments)

    # スタイル統計
    style_counts = {}
    for sub in subtitles:
        style = sub['style']
        style_counts[style] = style_counts.get(style, 0) + 1

    # 保存
    OUTPUT_TS.parent.mkdir(parents=True, exist_ok=True)
    ts_content = generate_typescript(subtitles)
    with open(OUTPUT_TS, 'w', encoding='utf-8') as f:
        f.write(ts_content)
    print(f"  TypeScript: {OUTPUT_TS}")

    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
        json.dump(subtitles, f, ensure_ascii=False, indent=2)
    print(f"  JSON: {OUTPUT_JSON}")

    # レポート
    print("\n" + "=" * 60)
    print("完了レポート")
    print("=" * 60)
    print(f"生成セグメント数: {len(subtitles)}")
    print(f"最終フレーム: {subtitles[-1]['endFrame'] if subtitles else 0}")
    print(f"\nスタイル分布:")
    for style, count in sorted(style_counts.items()):
        print(f"  {style}: {count}")

    # サンプル
    print("\n最初の15セグメント:")
    for sub in subtitles[:15]:
        time_sec = sub['startFrame'] / FPS
        print(f"  [{time_sec:6.2f}s] [{sub['style']:8}] {sub['text'][:35]}")

    # アンカー情報
    print(f"\n確定アンカー数: {len(anchors)}")
    if anchors[:5]:
        print("最初の5アンカー:")
        for a in anchors[:5]:
            print(f"  [{a['time']:.2f}s] (信頼度{a['confidence']:.0%}) {a['text']}")

if __name__ == "__main__":
    main()
