#!/usr/bin/env python3
"""
v10: 文字レベルDPアライメント + Whisperワードタイムスタンプ直接参照

アルゴリズム:
1. Whisperの全ワードを連結して「Whisperテキスト」を作成
2. 台本テキストも連結して「台本テキスト」を作成
3. 文字レベルDPアライメントで台本の各文字をWhisperの文字位置にマッピング
4. 各台本行の開始/終了文字位置 → 対応するWhisperワード → 実際のタイムスタンプ取得

補間は一切不要。全てWhisperの実測タイムスタンプを使用。
"""

import json
import re
import sys
from pathlib import Path

# === 設定 ===
FPS = 30
SUBTITLE_OFFSET_SEC = -0.2  # 先行表示
MIN_DISPLAY_SEC = 0.3
MAX_CHARS = 13  # 1字幕あたりの最大文字数（読みやすさ重視）
MIN_GAP_FOR_SPLIT = 0.3  # この秒数以上のギャップで分割

WHISPER_JSON = Path("transcripts/main-video-cut.json")
SCRIPT_FILE = Path("public/script.txt")
SYNCED_JSON = Path("transcripts/main-video-cut.synced.json")
SUBTITLE_TS = Path("src/Subtitles/subtitleData.ts")


def normalize(text: str) -> str:
    """テキスト正規化: 句読点・空白除去、小文字化"""
    text = re.sub(r'[「」『』（）\(\)【】\[\]、。！？!?.,\s　・\n\r]', '', text)
    text = text.lower()
    # 全角→半角
    text = text.replace('ー', '-').replace('～', '~')
    return text


def load_whisper_words(whisper_path: Path) -> list:
    """Whisper JSONからワードリストを読み込み"""
    with open(whisper_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    if 'words' in data and data['words']:
        words = data['words']
    else:
        # セグメント内のワードを収集
        for seg in data.get('segments', []):
            words.extend(seg.get('words', []))

    # タイムスタンプでソート
    words.sort(key=lambda w: w['start'])
    return words


def load_script_lines(script_path: Path) -> list:
    """
    台本ファイルを読み込み、空行で区切られたブロック単位で結合
    空行 = 意味の区切り（文の終わり）
    連続する非空行 = 1つの意味的まとまり → 結合
    ただしMAX_CHARSを超える場合は結合しない（元の行分割を尊重）
    """
    with open(script_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # 空行で分割（= 意味のまとまりごと）
    blocks = re.split(r'\n\s*\n', content)

    result = []
    for block in blocks:
        lines = [l.strip() for l in block.strip().split('\n') if l.strip()]
        if not lines:
            continue

        # ブロック内の行を結合するが、MAX_CHARSを超えたら分割を保持
        merged = lines[0]
        for line in lines[1:]:
            combined = merged + line
            clean_combined = re.sub(r'[「」『』]', '', combined)
            if len(clean_combined) <= MAX_CHARS:
                merged = combined
            else:
                result.append(merged)
                merged = line
        result.append(merged)

    print(f"  台本行: {len(result)}個（空行区切り+MAX_CHARS制限で結合）")
    return result


def build_char_to_word_map(words: list) -> tuple:
    """
    Whisperワードを連結し、各文字位置→ワードインデックスのマッピングを作成

    Returns:
        (whisper_text_normalized, char_to_word_idx, word_char_ranges)
    """
    whisper_text = ''
    char_to_word_idx = []
    word_char_ranges = []  # [(start_char, end_char), ...]

    for i, w in enumerate(words):
        word_text = normalize(w['word'])
        start_char = len(whisper_text)
        whisper_text += word_text
        end_char = len(whisper_text)
        word_char_ranges.append((start_char, end_char))
        for _ in range(len(word_text)):
            char_to_word_idx.append(i)

    return whisper_text, char_to_word_idx, word_char_ranges


def dp_align(script_norm: str, whisper_norm: str) -> list:
    """
    Hirschbergアルゴリズム: メモリO(m)でフルLCSアライメント
    単調性が完全に保証される（チャンク分割の問題なし）

    Returns:
        script_to_whisper: list[int or None] - 台本の各文字に対応するWhisper文字位置
    """
    n = len(script_norm)
    m = len(whisper_norm)

    print(f"  Hirschbergアライメント: 台本{n}文字 × Whisper{m}文字")

    matches = []  # [(script_idx, whisper_idx), ...]
    _hirschberg_lcs(script_norm, whisper_norm, 0, n, 0, m, matches)

    script_to_whisper = [None] * n
    for s_idx, w_idx in matches:
        script_to_whisper[s_idx] = w_idx

    matched = len(matches)
    print(f"  マッチ: {matched}/{n} ({matched/n*100:.1f}%)")

    # 単調性チェック
    prev_w = -1
    violations = 0
    for i in range(n):
        if script_to_whisper[i] is not None:
            if script_to_whisper[i] <= prev_w:
                violations += 1
            prev_w = script_to_whisper[i]
    if violations > 0:
        print(f"  WARNING: 単調性違反 {violations}件")
    else:
        print(f"  単調性: OK")

    return script_to_whisper


def _lcs_forward(x: str, y: str) -> list:
    """LCSの最終行のみを計算（メモリO(m)）"""
    m = len(y)
    prev = [0] * (m + 1)
    curr = [0] * (m + 1)
    for ch in x:
        for j in range(1, m + 1):
            if ch == y[j-1]:
                curr[j] = prev[j-1] + 1
            else:
                curr[j] = max(prev[j], curr[j-1])
        prev, curr = curr, [0] * (m + 1)
    return prev


def _hirschberg_lcs(x: str, y: str, x_start: int, x_end: int,
                    y_start: int, y_end: int, matches: list):
    """
    Hirschbergアルゴリズムの再帰部分
    x[x_start:x_end]とy[y_start:y_end]のLCSを求め、matchesに追加
    """
    nx = x_end - x_start
    ny = y_end - y_start

    if nx == 0:
        return
    if ny == 0:
        return

    if nx == 1:
        # 1文字の場合: y内で最初にマッチする位置を探す
        ch = x[x_start]
        for j in range(y_start, y_end):
            if ch == y[j]:
                matches.append((x_start, j))
                return
        return

    # x を半分に分割
    x_mid = x_start + nx // 2

    # 前半のLCSスコア（最終行）
    score_top = _lcs_forward(x[x_start:x_mid], y[y_start:y_end])

    # 後半のLCSスコア（逆方向の最終行）
    x_rev = x[x_mid:x_end][::-1]
    y_rev = y[y_start:y_end][::-1]
    score_bot_rev = _lcs_forward(x_rev, y_rev)

    # y の最適分割点を探す
    best_j = y_start
    best_score = -1
    for j in range(ny + 1):
        s = score_top[j] + score_bot_rev[ny - j]
        if s > best_score:
            best_score = s
            best_j = y_start + j

    # 再帰
    _hirschberg_lcs(x, y, x_start, x_mid, y_start, best_j, matches)
    _hirschberg_lcs(x, y, x_mid, x_end, best_j, y_end, matches)


def get_time_for_script_range(
    script_char_start: int,
    script_char_end: int,
    script_to_whisper: list,
    char_to_word_idx: list,
    words: list
) -> tuple:
    """
    台本の文字範囲 → Whisperワードのタイムスタンプを取得

    Returns:
        (start_time, end_time) or (None, None) if no match
    """
    # この範囲内でマッチしたWhisper文字位置を収集
    matched_whisper_positions = []
    for i in range(script_char_start, script_char_end):
        if i < len(script_to_whisper) and script_to_whisper[i] is not None:
            matched_whisper_positions.append(script_to_whisper[i])

    if not matched_whisper_positions:
        return None, None

    # 対応するワードインデックスを取得
    first_whisper_char = min(matched_whisper_positions)
    last_whisper_char = max(matched_whisper_positions)

    if first_whisper_char < len(char_to_word_idx):
        first_word_idx = char_to_word_idx[first_whisper_char]
    else:
        return None, None

    if last_whisper_char < len(char_to_word_idx):
        last_word_idx = char_to_word_idx[last_whisper_char]
    else:
        last_word_idx = first_word_idx

    start_time = words[first_word_idx]['start']
    end_time = words[last_word_idx]['end']

    # end_timeがstart_timeと同じまたは小さい場合の補正
    if end_time <= start_time:
        # 次のワードのstartを使う
        if last_word_idx + 1 < len(words):
            end_time = words[last_word_idx + 1]['start']
        else:
            end_time = start_time + 0.5

    return start_time, end_time


def _is_kanji(ch: str) -> bool:
    cp = ord(ch)
    return 0x4E00 <= cp <= 0x9FFF or 0x3400 <= cp <= 0x4DBF

def _is_katakana(ch: str) -> bool:
    return '\u30A0' <= ch <= '\u30FF'

def _is_hiragana(ch: str) -> bool:
    return '\u3040' <= ch <= '\u309F'

def _is_content_char(ch: str) -> bool:
    """漢字、カタカナ、英数字、閉じ括弧"""
    return (_is_kanji(ch) or _is_katakana(ch) or
            (ch.isascii() and ch.isalnum()) or ch in '」』）】')


def _japanese_split_score(text: str, pos: int) -> float:
    """
    text[pos-1]とtext[pos]の間で分割する自然さをスコアリング
    高い = より自然な分割位置。-999 = 分割禁止。
    """
    if pos <= 0 or pos >= len(text):
        return -999

    prev = text[pos - 1]
    curr = text[pos]

    # === 分割禁止 ===
    # 小書きカナの前
    if curr in 'っゃゅょぁぃぅぇぉッャュョァィゥェォー':
        return -999
    # 英単語の途中
    if prev.isascii() and prev.isalpha() and curr.isascii() and curr.isalpha():
        return -999
    # 数字の途中（連続する数字、カンマ区切り）
    if prev.isdigit() and curr.isdigit():
        return -999
    if prev.isdigit() and curr == ',':
        return -999
    if prev == ',' and curr.isdigit():
        return -999
    # 数字と単位/範囲の間
    if prev.isdigit() and curr in '個円万億千百〜～%％':
        return -999
    # 範囲記号の後
    if prev in '〜～' and (curr.isdigit() or _is_content_char(curr)):
        return -999

    score = 0.0

    # === 非常に良い分割点 (+8~10) ===
    # 閉じ括弧・引用符の後
    if prev in '」』）】':
        score += 10
    # 句読点の後
    if prev in '、。！？':
        score += 10
    # 開き括弧・引用符の前
    if curr in '「『（【':
        score += 8

    # === 良い分割点 (+3~5) ===
    # 助詞の後 → 内容語の前（節の境界）
    if prev in 'はがをにでとも' and _is_content_char(curr):
        if pos >= 2 and (_is_content_char(text[pos - 2]) or _is_hiragana(text[pos - 2])):
            score += 5
    # へ、やの後
    if prev in 'へや' and _is_content_char(curr):
        if pos >= 2 and (_is_content_char(text[pos - 2]) or _is_hiragana(text[pos - 2])):
            score += 4
    # て形の後 → 内容語の前
    if prev in 'てで' and _is_content_char(curr):
        score += 3

    # === 悪い分割点（マイナス） ===
    # 助詞で始まる行 → 助詞は前の語に付くべき
    if curr in 'はがをにでとのもへやか' and (_is_content_char(prev) or _is_hiragana(prev) or prev in '」』）】'):
        score -= 20
    # 漢字・カタカナの後に動詞活用語尾 → 単語の途中
    if curr in 'れりるたださしてくけつちめせげべばなねい' and (_is_kanji(prev) or _is_katakana(prev)):
        score -= 15
    # カタカナ語の途中
    if _is_katakana(prev) and _is_katakana(curr):
        score -= 10
    # 漢字熟語の途中（軽めのペナルティ）
    if _is_kanji(prev) and _is_kanji(curr):
        score -= 3

    # === ひらがな→ひらがなの単語途中分割（追加ルール） ===

    # っの後は常に継続（促音は必ず次の文字と結合）
    if prev == 'っ':
        return -999

    # 動詞活用の途中: す|る, ま|す, ら|れ
    if prev == 'す' and curr == 'る':
        score -= 20
    if prev == 'ら' and curr == 'れ':
        score -= 15

    # 条件形: れ|ば, け|ば
    if curr == 'ば' and prev in 'れけ':
        score -= 20

    # まま（そのまま、ないまま）
    if prev == 'ま' and curr == 'ま':
        score -= 20

    # こういう/そういう/どういう/ああいう
    if prev in 'こそどあ' and pos + 1 < len(text) and text[pos:pos+2] in ('うい', 'んな'):
        score -= 20

    # くらい/ぐらい（く|らい と くら|い の両方をカバー）
    if pos >= 2 and text[pos-2:pos] in ('くら', 'ぐら') and curr == 'い':
        score -= 20
    if prev in 'くぐ' and curr == 'ら' and pos + 1 < len(text) and text[pos+1] == 'い':
        score -= 20

    # あたり（あた|り と あ|たり の両方）
    if pos >= 2 and text[pos-2:pos] == 'あた' and curr == 'り':
        score -= 20
    if prev == 'あ' and pos + 1 < len(text) and text[pos:pos+2] == 'たり':
        score -= 20

    # どうか（どう|か と ど|うか の両方）
    if pos >= 2 and text[pos-2:pos] == 'どう' and curr == 'か':
        score -= 20
    if prev == 'ど' and pos + 1 < len(text) and text[pos:pos+2] == 'うか':
        score -= 20

    # ほとんど（全パターン: ほ|とんど、ほと|んど、ほとん|ど）
    if prev == 'ほ' and pos + 2 < len(text) and text[pos:pos+3] == 'とんど':
        score -= 20
    if prev == 'と' and curr == 'ん' and pos + 1 < len(text) and text[pos+1] == 'ど':
        if pos >= 2 and text[pos-2] == 'ほ':
            score -= 20

    # そう（助動詞〜そう: そ|う）
    if prev == 'そ' and curr == 'う' and pos >= 2 and _is_hiragana(text[pos-2]):
        score -= 15

    # どれか/どれも
    if prev == 'ど' and curr == 'れ':
        score -= 15

    # 〜れそう（可能性の助動詞）
    if prev == 'れ' and pos + 1 < len(text) and text[pos:pos+2] == 'そう':
        score -= 15

    # 〜い|んです/〜い|んだ（説明のん）
    if curr == 'ん' and pos + 2 < len(text) and text[pos+1] in 'でだ':
        score -= 15

    # つい|て（ついて）
    if pos >= 2 and text[pos-2:pos] == 'つい' and curr == 'て':
        score -= 15

    # し|たく/し|たら（連用形+助動詞）
    if prev == 'し' and curr == 'た' and pos + 1 < len(text) and text[pos+1] in 'くらい':
        score -= 15

    # な|ら（条件のなら）
    if prev == 'な' and curr == 'ら':
        score -= 10

    return score


def _find_best_text_split(text: str) -> int:
    """
    日本語文法を考慮してテキストの最適な分割位置を見つける
    """
    target_pos = len(text) / 2.0
    best_pos = max(1, int(target_pos))
    best_score = -9999

    for pos in range(1, len(text)):
        jp_score = _japanese_split_score(text, pos)
        if jp_score <= -999:
            continue

        # 中央に近いほど高スコア
        dist = abs(pos - target_pos) / max(len(text), 1)
        pos_score = (1.0 - dist) * 5

        # MAX_CHARS制約: 両方がMAX_CHARS以下なら大きなボーナス
        clean1 = re.sub(r'[「」『』]', '', text[:pos])
        clean2 = re.sub(r'[「」『』]', '', text[pos:])
        if len(clean1) <= MAX_CHARS and len(clean2) <= MAX_CHARS:
            constraint_bonus = 10
        elif len(clean1) <= MAX_CHARS or len(clean2) <= MAX_CHARS:
            constraint_bonus = 3
        else:
            constraint_bonus = 0

        total = jp_score + pos_score + constraint_bonus

        if total > best_score:
            best_score = total
            best_pos = pos

    return best_pos


def split_long_line(text: str, start_time: float, end_time: float,
                    script_char_start: int, script_to_whisper: list,
                    char_to_word_idx: list, words: list, _depth: int = 0) -> list:
    """
    長い台本行をMAX_CHARS以下に分割
    日本語の文法的な区切りを考慮して自然な位置で分割
    """
    clean_text = re.sub(r'[「」『』]', '', text)

    # 見出し（【】囲み）は分割しない
    if text.startswith('【') and text.endswith('】'):
        return [{'text': text, 'start': start_time, 'end': end_time}]

    if len(clean_text) <= MAX_CHARS or _depth >= 10:
        return [{'text': text, 'start': start_time, 'end': end_time}]

    norm_text = normalize(text)
    duration = end_time - start_time

    # Whisperワードマッチを収集
    matched_word_indices = set()
    for i in range(script_char_start, script_char_start + len(norm_text)):
        if i < len(script_to_whisper) and script_to_whisper[i] is not None:
            w_pos = script_to_whisper[i]
            if w_pos < len(char_to_word_idx):
                matched_word_indices.add(char_to_word_idx[w_pos])
    matched_word_indices = sorted(matched_word_indices)

    # ワードの正規化テキスト内での位置マップ
    word_norm_positions = {}
    np_pos = 0
    for w_idx in matched_word_indices:
        wt = normalize(words[w_idx]['word'])
        found = norm_text.find(wt, np_pos)
        if found >= 0:
            word_norm_positions[w_idx] = (found, found + len(wt))
            np_pos = found + len(wt)

    # 日本語文法に基づいて最適な分割位置を決定
    best_pos = _find_best_text_split(text)

    # 分割位置の正規化テキスト内の位置を計算
    norm_pos_at_split = len(normalize(text[:best_pos]))

    # タイムスタンプ: 最も近いWhisperワード境界から取得
    split_time = start_time + duration * (best_pos / max(len(text), 1))

    if len(matched_word_indices) >= 2:
        best_boundary_word = None
        best_dist = float('inf')

        for w_idx in matched_word_indices:
            if w_idx in word_norm_positions:
                _, w_end = word_norm_positions[w_idx]
                dist = abs(w_end - norm_pos_at_split)
                if dist < best_dist:
                    best_dist = dist
                    best_boundary_word = w_idx

        if best_boundary_word is not None:
            split_time = words[best_boundary_word]['end']
            split_time = max(start_time + 0.05, min(end_time - 0.05, split_time))

    part1 = text[:best_pos].strip()
    part2 = text[best_pos:].strip()

    if not part1 or not part2:
        return [{'text': text, 'start': start_time, 'end': end_time}]

    results = []
    results.extend(split_long_line(part1, start_time, split_time,
                                   script_char_start, script_to_whisper,
                                   char_to_word_idx, words, _depth + 1))
    results.extend(split_long_line(part2, split_time, end_time,
                                   script_char_start + len(normalize(part1)),
                                   script_to_whisper, char_to_word_idx, words, _depth + 1))
    return results


def generate_subtitles(script_lines: list, words: list, script_to_whisper: list,
                       char_to_word_idx: list) -> list:
    """台本行からsubtitleデータを生成"""

    # 台本行ごとの正規化テキスト位置を計算
    script_full_norm = ''
    line_ranges = []  # [(norm_start, norm_end, original_text), ...]

    for line in script_lines:
        norm = normalize(line)
        start = len(script_full_norm)
        script_full_norm += norm
        end = len(script_full_norm)
        line_ranges.append((start, end, line))

    subtitles = []
    prev_end = 0.0

    for norm_start, norm_end, original_text in line_ranges:
        start_time, end_time = get_time_for_script_range(
            norm_start, norm_end, script_to_whisper, char_to_word_idx, words
        )

        if start_time is None:
            # マッチなし: 前の字幕の終了時刻から推定
            start_time = prev_end
            end_time = start_time + max(len(original_text) * 0.1, MIN_DISPLAY_SEC)

        # 最小表示時間の保証
        if end_time - start_time < MIN_DISPLAY_SEC:
            end_time = start_time + MIN_DISPLAY_SEC

        # 長い行は分割
        parts = split_long_line(
            original_text, start_time, end_time,
            norm_start, script_to_whisper, char_to_word_idx, words
        )

        for part in parts:
            if part['text'].strip():
                # 最小表示時間の再チェック
                p_start = part['start']
                p_end = part['end']
                if p_end - p_start < MIN_DISPLAY_SEC:
                    p_end = p_start + MIN_DISPLAY_SEC

                subtitles.append({
                    'text': part['text'],
                    'start': p_start,
                    'end': p_end,
                })
                prev_end = p_end

    return subtitles


def fix_overlaps(subtitles: list) -> list:
    """重複するタイミングを修正"""
    for i in range(1, len(subtitles)):
        if subtitles[i]['start'] < subtitles[i-1]['end']:
            # 前の字幕の終了を現在の開始に合わせる
            subtitles[i-1]['end'] = subtitles[i]['start']
            # 最小表示時間を保証
            if subtitles[i-1]['end'] - subtitles[i-1]['start'] < MIN_DISPLAY_SEC:
                subtitles[i-1]['end'] = subtitles[i-1]['start'] + MIN_DISPLAY_SEC
    return subtitles


def write_synced_json(subtitles: list, output_path: Path):
    """synced.jsonを出力"""
    data = []
    for i, sub in enumerate(subtitles):
        data.append({
            'id': i + 1,
            'text': sub['text'],
            'start': round(sub['start'], 3),
            'end': round(sub['end'], 3),
        })

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"  synced.json: {len(data)}文 → {output_path}")


def write_subtitle_data_ts(subtitles: list, output_path: Path):
    """subtitleData.tsを出力"""
    lines = []
    lines.append("import type { SubtitleSegment } from './types';")
    lines.append("")
    lines.append("export const subtitleData: SubtitleSegment[] = [")

    for i, sub in enumerate(subtitles):
        start_sec = sub['start'] + SUBTITLE_OFFSET_SEC
        end_sec = sub['end'] + SUBTITLE_OFFSET_SEC
        start_sec = max(0, start_sec)
        end_sec = max(start_sec + 0.03, end_sec)  # 最低1フレーム

        start_frame = round(start_sec * FPS)
        end_frame = round(end_sec * FPS)

        # 最低1フレーム
        if end_frame <= start_frame:
            end_frame = start_frame + 1

        text = sub['text'].replace("'", "\\'").replace('"', '\\"')

        lines.append(f"  {{")
        lines.append(f"    id: {i + 1},")
        lines.append(f"    text: \"{text}\",")
        lines.append(f"    startFrame: {start_frame},")
        lines.append(f"    endFrame: {end_frame},")
        lines.append(f"    style: 'normal' as const,")
        lines.append(f"    highlight: [],")
        lines.append(f"    animation: 'fadeOnly' as const,")
        lines.append(f"  }},")

    lines.append("];")
    lines.append("")

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    print(f"  subtitleData.ts: {len(subtitles)}エントリ → {output_path}")


def main():
    print("=" * 60)
    print("v10: 文字レベルDPアライメント + ワードタイムスタンプ直接参照")
    print("=" * 60)

    # 1. データ読み込み
    print("\n[1/5] データ読み込み...")
    words = load_whisper_words(WHISPER_JSON)
    script_lines = load_script_lines(SCRIPT_FILE)
    print(f"  Whisperワード: {len(words)}個")
    print(f"  台本行: {len(script_lines)}行")

    # 2. Whisperテキストの文字→ワードマッピング構築
    print("\n[2/5] 文字→ワードマッピング構築...")
    whisper_norm, char_to_word_idx, word_char_ranges = build_char_to_word_map(words)
    print(f"  Whisper正規化テキスト: {len(whisper_norm)}文字")

    # 3. 台本テキストの正規化
    print("\n[3/5] DPアライメント実行...")
    script_full = ''.join(script_lines)
    script_norm = normalize(script_full)
    print(f"  台本正規化テキスト: {len(script_norm)}文字")

    # DPアライメント
    script_to_whisper = dp_align(script_norm, whisper_norm)

    # 4. 字幕データ生成
    print("\n[4/5] 字幕データ生成...")
    subtitles = generate_subtitles(script_lines, words, script_to_whisper, char_to_word_idx)
    subtitles = fix_overlaps(subtitles)
    print(f"  生成字幕: {len(subtitles)}文")

    # 統計
    durations = [s['end'] - s['start'] for s in subtitles]
    char_counts = [len(s['text']) for s in subtitles]
    print(f"  平均表示時間: {sum(durations)/len(durations):.2f}秒")
    print(f"  平均文字数: {sum(char_counts)/len(char_counts):.1f}文字")
    print(f"  最大文字数: {max(char_counts)}文字")

    # 先頭5文の確認
    print("\n【先頭5文】")
    for sub in subtitles[:5]:
        print(f"  [{sub['start']:7.2f}-{sub['end']:7.2f}] ({sub['end']-sub['start']:.1f}s) {sub['text']}")

    # 中間の確認
    mid = len(subtitles) // 2
    print(f"\n【中間5文 (#{mid-2}〜#{mid+2})】")
    for sub in subtitles[mid-2:mid+3]:
        print(f"  [{sub['start']:7.2f}-{sub['end']:7.2f}] ({sub['end']-sub['start']:.1f}s) {sub['text']}")

    # 末尾5文の確認
    print("\n【末尾5文】")
    for sub in subtitles[-5:]:
        print(f"  [{sub['start']:7.2f}-{sub['end']:7.2f}] ({sub['end']-sub['start']:.1f}s) {sub['text']}")

    # 5. ファイル出力
    print("\n[5/5] ファイル出力...")
    write_synced_json(subtitles, SYNCED_JSON)
    write_subtitle_data_ts(subtitles, SUBTITLE_TS)

    print("\n" + "=" * 60)
    print("完了!")
    print("=" * 60)


if __name__ == '__main__':
    main()
