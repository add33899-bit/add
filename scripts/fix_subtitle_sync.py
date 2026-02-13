#!/usr/bin/env python3
"""
字幕の同期ズレを修正するスクリプト（v8: 改良ワードマッチ）

アプローチ：
1. 各ワードの正規化テキスト内での位置を直接記録
2. マッチ範囲から対応するワードを正確に特定
3. マッチしない文は前後の間に補間
"""

import json
import re
from pathlib import Path

# パス設定
BASE_DIR = Path(__file__).parent.parent
WHISPER_PATH = BASE_DIR / "transcripts" / "main-video-cut.json"
SCRIPT_PATH = BASE_DIR / "public" / "script.txt"
OUTPUT_PATH = BASE_DIR / "transcripts" / "main-video-cut.synced.json"
SUBTITLE_TS_PATH = BASE_DIR / "src" / "Subtitles" / "subtitleData.ts"

def normalize(text):
    """検索用に正規化"""
    text = text.lower()
    text = text.replace('溶ける', '解ける').replace('溶け', '解け').replace('溶か', '解か')
    text = text.replace('5選', '5000').replace('５選', '5000')
    text = text.replace('ai', 'ai').replace('AI', 'ai').replace('ＡＩ', 'ai')
    # 「お金」「おかね」「金」を全て「かね」に統一
    text = text.replace('お金', 'かね').replace('おかね', 'かね').replace('金', 'かね')
    # 台本「絶対やるな」→ 音声「絶対にやってはいけない」
    text = text.replace('絶対やるな', '絶対にやってはいけない')
    text = re.sub(r'[「」『』""\'！？!?、。…・：；\s　【】（）()・\-ー→]', '', text)
    return text

def normalize_combined(words_list):
    """ワードリストを連結してから正規化（Whisper用）"""
    combined = ''.join(words_list)
    return normalize(combined)

def load_whisper_data():
    """Whisperデータを読み込み、ワードの正規化位置を計算"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # まず全ワードを収集
    raw_words = []
    for seg in data.get('segments', []):
        for w in seg.get('words', []):
            raw_words.append({
                'word': w['word'],
                'start': w['start'],
                'end': w['end']
            })

    # 連結してから正規化（「おかね」→「かね」などを正しく処理）
    full_text = ''.join(w['word'] for w in raw_words)
    norm_text = normalize(full_text)

    # 各ワードの正規化後の位置を計算
    # 元のテキスト内での各文字がどのワードに属するかを記録
    char_to_word_idx = []
    for i, w in enumerate(raw_words):
        for _ in w['word']:
            char_to_word_idx.append(i)

    # 正規化後の各位置が元のテキストのどの位置に対応するかを計算
    # これは複雑なので、ワードごとに正規化位置を近似
    words = []
    current_orig_pos = 0

    for i, w in enumerate(raw_words):
        word_len = len(w['word'])

        # このワードの開始位置までの正規化テキストの長さ
        prefix = full_text[:current_orig_pos]
        norm_start = len(normalize(prefix))

        # このワードの終了位置までの正規化テキストの長さ
        prefix_with_word = full_text[:current_orig_pos + word_len]
        norm_end = len(normalize(prefix_with_word))

        words.append({
            'word': w['word'],
            'start': w['start'],
            'end': w['end'],
            'norm_start': norm_start,
            'norm_end': norm_end
        })

        current_orig_pos += word_len

    return words, norm_text, data.get('duration', 0)

def load_script():
    """台本を読み込み"""
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    sentences = []
    for line in lines:
        line = line.strip()
        if not line:
            continue

        if line.startswith("【") and line.endswith("】"):
            inner = line[1:-1]
            if re.match(r'^[0-9０-９①-⑩]+$', inner):
                continue
            # 「｜」がある場合は後半部分を使用（実際に読まれる部分）
            if "｜" in inner:
                inner = inner.split("｜")[1]
            elif "|" in inner:
                inner = inner.split("|")[1]
            sentences.append(inner)
            continue

        sentences.append(line)

    return sentences

def find_words_in_range(words, norm_start, norm_end):
    """正規化位置範囲内のワードを見つける"""
    start_word = None
    end_word = None

    for w in words:
        # 開始ワード: 範囲開始位置を含む最初のワード
        if start_word is None and w['norm_end'] > norm_start:
            start_word = w

        # 終了ワード: 範囲終了位置を含む最後のワード
        if w['norm_start'] < norm_end:
            end_word = w

        if w['norm_start'] >= norm_end:
            break

    return start_word, end_word

def find_word_timing(sentence, words, norm_text, search_start=0, last_end_time=0, max_time_jump=30):
    """文に対応するワードタイミングを見つける

    last_end_time: 前の文の終了時刻
    max_time_jump: 許容する最大時間ジャンプ（秒）
    """
    norm_sent = normalize(sentence)
    if len(norm_sent) == 0:
        return None, search_start

    search_text = norm_text[search_start:]

    # 完全一致を試す（最初の1000文字以内で）
    idx = search_text[:1000].find(norm_sent)
    if idx != -1:
        norm_start = search_start + idx
        norm_end = norm_start + len(norm_sent)

        start_word, end_word = find_words_in_range(words, norm_start, norm_end)

        if start_word and end_word:
            # 時間ベースのジャンプ制限
            time_jump = start_word['start'] - last_end_time
            if time_jump > max_time_jump:
                # ジャンプが大きすぎる場合はスキップ
                pass
            else:
                start_time = start_word['start']
                end_time = end_word['end']
                duration = end_time - start_time

                # 表示時間が異常に長い場合のみ制限（文字数×0.2秒の2倍以上）
                expected_duration = max(0.5, len(sentence) * 0.2)
                if duration > expected_duration * 2:
                    end_time = start_time + min(expected_duration, 2.5)

                return {
                    'start': start_time,
                    'end': end_time,
                    'matched': 'full'
                }, norm_end

    # 短い文（3文字未満）は部分マッチをスキップして完全一致のみ
    if len(norm_sent) < 3:
        return None, search_start

    # 先頭部分マッチ（500文字以内、時間制限あり）
    for match_len in [8, 6, 4]:
        if len(norm_sent) < match_len:
            continue
        partial = norm_sent[:match_len]

        limited_search = search_text[:500]
        idx = limited_search.find(partial)
        if idx != -1:
            norm_start = search_start + idx

            start_word, _ = find_words_in_range(words, norm_start, norm_start + match_len)

            if start_word:
                # 時間ベースのジャンプ制限
                time_jump = start_word['start'] - last_end_time
                if time_jump > max_time_jump:
                    continue

                estimated_duration = len(sentence) * 0.08
                return {
                    'start': start_word['start'],
                    'end': start_word['start'] + max(0.5, min(2.5, estimated_duration)),
                    'matched': 'partial'
                }, norm_start + match_len

    return None, search_start

def sync_all_sentences(sentences, words, norm_text, duration):
    """全文を同期"""
    synced = []
    search_start = 0
    matched_count = 0
    partial_count = 0
    last_end_time = 0

    # Phase 1: 全文でワードマッチを試みる
    for i, sentence in enumerate(sentences):
        timing, new_search_start = find_word_timing(
            sentence, words, norm_text, search_start, last_end_time
        )

        if timing:
            synced.append({
                'id': i + 1,
                'text': sentence,
                'start': timing['start'],
                'end': timing['end'],
                'matched': timing['matched']
            })
            search_start = new_search_start
            last_end_time = timing['end']  # 時間ジャンプ制限用
            if timing['matched'] == 'full':
                matched_count += 1
            else:
                partial_count += 1
        else:
            synced.append({
                'id': i + 1,
                'text': sentence,
                'start': None,
                'end': None,
                'matched': False
            })

    print(f"   完全マッチ: {matched_count}件, 部分マッチ: {partial_count}件")

    # Phase 2: マッチしない文を補間
    for i, s in enumerate(synced):
        if s['start'] is not None:
            continue

        # 前のマッチした文を探す
        prev_end = 0
        prev_idx = -1
        for j in range(i - 1, -1, -1):
            if synced[j]['start'] is not None:
                prev_end = synced[j]['end']
                prev_idx = j
                break

        # 次のマッチした文を探す
        next_start = duration
        next_idx = len(synced)
        for j in range(i + 1, len(synced)):
            if synced[j]['start'] is not None:
                next_start = synced[j]['start']
                next_idx = j
                break

        # この区間のマッチしない文の数
        unmatched_in_range = []
        for j in range(prev_idx + 1, next_idx):
            if synced[j]['start'] is None:
                unmatched_in_range.append(j)

        if not unmatched_in_range:
            continue

        # 時間幅
        time_range = next_start - prev_end
        if time_range <= 0:
            time_range = 0.5

        # 文字数比率で分配
        total_chars = sum(len(synced[j]['text']) for j in unmatched_in_range)
        if total_chars == 0:
            total_chars = 1

        current_time = prev_end
        for j in unmatched_in_range:
            char_ratio = len(synced[j]['text']) / total_chars
            sent_duration = time_range * char_ratio
            sent_duration = max(0.3, min(2.5, sent_duration))

            synced[j]['start'] = current_time
            synced[j]['end'] = min(current_time + sent_duration, next_start)
            current_time = synced[j]['end']

    return synced

def split_long_subtitles(synced, max_chars=17):
    """長い字幕を分割して1行に収まるようにする"""
    result = []
    new_id = max(s['id'] for s in synced) + 1

    for s in synced:
        text = s['text']
        if len(text) <= max_chars:
            result.append(s)
            continue

        # 動画タイトル（冒頭の【知らないと大損】〜）は分割しない
        if s['start'] < 1.0 and text.startswith('【'):
            result.append(s)
            continue

        # 分割ポイントを探す
        # 優先順位: 句読点 > 助詞 > 中央
        split_points = []

        # 句読点での分割
        for i, c in enumerate(text):
            if c in '、。！？':
                split_points.append(('punct', i + 1))

        # 助詞・接続詞での分割
        particles = ['を', 'は', 'が', 'に', 'で', 'と', 'も', 'の', 'て', 'から', 'など']
        for p in particles:
            idx = text.find(p)
            if idx > 3 and idx < len(text) - 3:
                split_points.append(('particle', idx + len(p)))

        # 最適な分割点を選択（中央に近いもの）
        center = len(text) // 2
        best_point = None
        best_score = float('inf')

        for split_type, pos in split_points:
            # 両方が3文字以上、かつmax_chars以下になる点
            if pos >= 3 and len(text) - pos >= 3:
                if len(text[:pos]) <= max_chars and len(text[pos:]) <= max_chars:
                    score = abs(pos - center)
                    if split_type == 'punct':
                        score -= 5  # 句読点を優先
                    if score < best_score:
                        best_score = score
                        best_point = pos

        if best_point is None:
            # 分割点が見つからない場合は中央で分割
            best_point = center

        # 分割実行
        part1 = text[:best_point].strip()
        part2 = text[best_point:].strip()

        duration = s['end'] - s['start']
        ratio = len(part1) / len(text)
        split_time = s['start'] + duration * ratio

        result.append({
            'id': s['id'],
            'text': part1,
            'start': s['start'],
            'end': round(split_time, 3),
            'matched': s.get('matched')
        })
        result.append({
            'id': new_id,
            'text': part2,
            'start': round(split_time, 3),
            'end': s['end'],
            'matched': s.get('matched')
        })
        new_id += 1

    return result

def fix_timing(synced, duration):
    """タイミングを修正"""
    # 動画長を超えないように調整
    for s in synced:
        if s['start'] is None:
            s['start'] = 0
        if s['end'] is None:
            s['end'] = s['start'] + 0.5
        if s['start'] >= duration:
            s['start'] = duration - 0.5
        if s['end'] > duration:
            s['end'] = duration
        if s['start'] < 0:
            s['start'] = 0

    # 時間順にソート
    synced = sorted(synced, key=lambda x: (x['start'], x['id']))

    # 重複を解消（マッチした文を優先）
    for _ in range(3):
        for i in range(len(synced) - 1):
            if synced[i]['end'] > synced[i + 1]['start']:
                if synced[i + 1].get('matched') and not synced[i].get('matched'):
                    synced[i]['end'] = synced[i + 1]['start']
                else:
                    synced[i]['end'] = synced[i + 1]['start']

            if synced[i]['end'] - synced[i]['start'] < 0.1:
                synced[i]['end'] = min(synced[i]['start'] + 0.3, synced[i + 1]['start'] if i < len(synced) - 1 else duration)

    # 隙間を埋める（前の字幕を延長するのみ、次の字幕は動かさない）
    # 重要: 次の字幕の開始直前まで延長せず、0.1秒の余白を残す
    # これにより「次の字幕が早く表示される」感覚を防ぐ
    SUBTITLE_GAP = 0.1  # 字幕間の最小間隔
    for i in range(len(synced) - 1):
        gap = synced[i + 1]['start'] - synced[i]['end']
        if gap > SUBTITLE_GAP:
            current_duration = synced[i]['end'] - synced[i]['start']
            text_len = len(synced[i]['text'])

            # 文字数に基づいた最大表示時間（文字数×0.2秒、最大2.5秒）
            max_display = min(2.5, max(0.5, text_len * 0.2))
            max_extend = max_display - current_duration

            if max_extend > 0:
                # 次の字幕開始の0.1秒前まで延長可能
                max_end = synced[i + 1]['start'] - SUBTITLE_GAP
                extend = min(gap - SUBTITLE_GAP, max_extend)
                if extend > 0:
                    synced[i]['end'] = min(synced[i]['end'] + extend, max_end)

    # 最小表示時間の保証（0.5秒以上）- startは変更しない（Whisperタイミングを維持）
    MIN_DISPLAY = 0.5
    for i, s in enumerate(synced):
        current_duration = s['end'] - s['start']
        if current_duration < MIN_DISPLAY:
            # endのみを延長（次の字幕と重複してもOK - 表示上は新しい字幕が上書きされる）
            s['end'] = s['start'] + MIN_DISPLAY

    # 最後の字幕
    if synced and synced[-1]['end'] < duration:
        synced[-1]['end'] = min(synced[-1]['end'] + 2.5, duration)

    # round
    for s in synced:
        s['start'] = round(s['start'], 3)
        s['end'] = round(min(s['end'], duration), 3)

    return synced

def generate_subtitle_ts(synced, output_path):
    """subtitleData.tsを生成"""
    FPS = 30
    lines = ['export const subtitleData = [']
    for s in synced:
        start_frame = int(s['start'] * FPS)
        end_frame = int(s['end'] * FPS)
        text = s['text'].replace('`', '\\`').replace('$', '\\$')
        lines.append(f'  {{ id: {s["id"]}, startFrame: {start_frame}, endFrame: {end_frame}, text: `{text}`, style: "normal" }},')
    lines.append('];')
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

def main():
    print("=" * 60)
    print("字幕同期修正スクリプト v8（改良ワードマッチ）")
    print("=" * 60)

    print("\n1. データ読み込み中...")
    words, norm_text, duration = load_whisper_data()
    print(f"   Whisperワード: {len(words)}個")
    print(f"   動画長さ: {duration:.1f}秒")

    sentences = load_script()
    print(f"   台本: {len(sentences)}文")

    # デバッグ: 最初の文のマッチを確認
    first_sent = sentences[0]
    timing, _ = find_word_timing(first_sent, words, norm_text, 0)
    if timing:
        print(f"   最初の文: {timing['start']:.2f}-{timing['end']:.2f}秒")

    print("\n2. 同期処理中...")
    synced = sync_all_sentences(sentences, words, norm_text, duration)

    print("\n3. タイミング修正中...")
    synced = fix_timing(synced, duration)

    # 長い字幕を分割（2行表示を防ぐ）
    original_count = len(synced)
    synced = split_long_subtitles(synced, max_chars=17)
    if len(synced) > original_count:
        print(f"   長い字幕を分割: {len(synced) - original_count}件")

    # matched フラグを削除
    for s in synced:
        s.pop('matched', None)

    # 品質チェック
    gaps = []
    overlaps = []
    long_displays = []
    short_displays = []

    for i, s in enumerate(synced):
        display_time = s['end'] - s['start']
        if display_time > 2.5:
            long_displays.append((s['id'], display_time))
        if display_time < 0.3:
            short_displays.append((s['id'], display_time))
        if i > 0:
            gap = s['start'] - synced[i - 1]['end']
            if gap > 0.1:
                gaps.append((s['id'], gap))
            if gap < -0.01:
                overlaps.append((s['id'], gap))

    print(f"\n4. 品質チェック:")
    print(f"   カバー範囲: {synced[0]['start']:.1f}秒 〜 {synced[-1]['end']:.1f}秒")
    print(f"   2.5秒超過: {len(long_displays)}件")
    print(f"   0.3秒未満: {len(short_displays)}件")
    print(f"   0.1秒以上の隙間: {len(gaps)}箇所")
    print(f"   重複: {len(overlaps)}箇所")

    # 保存
    print("\n5. 保存中...")
    result = {
        'language': 'japanese',
        'duration': duration,
        'sentence_count': len(synced),
        'sentences': synced
    }

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"   JSON: {OUTPUT_PATH}")

    generate_subtitle_ts(synced, SUBTITLE_TS_PATH)
    print(f"   TS: {SUBTITLE_TS_PATH}")

    # サンプル出力
    print("\n" + "=" * 60)
    print("サンプル（最初の15文）:")
    print("=" * 60)
    for s in synced[:15]:
        dur = s['end'] - s['start']
        print(f"[{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:35]}")

    # Whisperとの比較
    print("\n" + "=" * 60)
    print("Whisperワードとの比較（冒頭）:")
    print("=" * 60)
    print("Whisper:")
    for w in words[:20]:
        print(f"  [{w['start']:5.2f}-{w['end']:5.2f}] {w['word']}", end='')
    print()

    # 同期精度チェック
    print("\n" + "=" * 60)
    print("同期精度チェック:")
    print("=" * 60)
    check_phrases = [
        ("炎上覚悟で言います", 4.10),
        ("AI副業、", 5.46),
        ("時間もお金も溶ける", 11.14),
        ("マジで溶けます", 12.96)
    ]
    for phrase, expected_start in check_phrases:
        for s in synced:
            if phrase in s['text']:
                diff = s['start'] - expected_start
                print(f"  「{phrase}」")
                print(f"    Whisper: {expected_start:.2f}秒, 字幕: {s['start']:.2f}秒, 差: {diff:+.2f}秒")
                break

    print("\n" + "=" * 60)
    print("完了")
    print("=" * 60)

if __name__ == '__main__':
    main()
