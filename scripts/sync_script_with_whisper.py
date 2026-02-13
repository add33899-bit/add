#!/usr/bin/env python3
"""
台本テキストにWhisperのタイムスタンプを割り当てる

アプローチ：
1. Whisperのワードタイムスタンプを連結してタイミング付き文字列を作成
2. 台本の各文をWhisper文字列から検索
3. マッチした位置のタイミングを使用
"""

import json
import re
from pathlib import Path
from difflib import SequenceMatcher

# パス設定
BASE_DIR = Path(__file__).parent.parent
WHISPER_PATH = BASE_DIR / "transcripts" / "main-video-cut.json"
SCRIPT_PATH = BASE_DIR / "public" / "script.txt"
OUTPUT_PATH = BASE_DIR / "transcripts" / "main-video-cut.synced.json"

def normalize_text(text):
    """テキストを正規化（比較用）"""
    text = text.lower()
    # 全角→半角
    text = text.replace('！', '!').replace('？', '?').replace('　', ' ')
    text = text.replace('「', '').replace('」', '').replace('『', '').replace('』', '')
    text = text.replace('"', '').replace('"', '').replace('\'', '')
    text = text.replace('…', '').replace('、', '').replace('。', '')
    text = text.replace('・', '').replace('：', ':').replace('；', ';')
    # スペース除去
    text = re.sub(r'\s+', '', text)
    return text

def load_whisper_words():
    """Whisperのワードタイムスタンプを読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for segment in data.get('segments', []):
        for word_data in segment.get('words', []):
            words.append({
                'word': word_data['word'],
                'start': word_data['start'],
                'end': word_data['end']
            })

    return words, data.get('duration', 0)

def load_script():
    """台本を読み込み、文のリストを返す"""
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    sentences = []
    for line in lines:
        line = line.strip()
        if not line:
            continue

        # 見出し行のスキップ判定
        if line.startswith("【") and line.endswith("】"):
            inner = line[1:-1]
            # 番号のみの見出しはスキップ
            if re.match(r'^[0-9０-９①-⑩]+$', inner):
                continue
            # セクション見出し（｜を含む）はスキップ
            if "｜" in inner or "|" in inner:
                continue
            # それ以外の【】行は使用
            sentences.append(inner)
            continue

        # 通常の行
        sentences.append(line)

    return sentences

def build_whisper_timeline(words):
    """Whisperワードからタイムライン文字列を構築"""
    # 各文字の位置→タイムスタンプのマッピング
    char_times = []

    for word_data in words:
        word = word_data['word']
        start = word_data['start']
        end = word_data['end']

        # 各文字に時間を割り当て
        if len(word) > 0:
            time_per_char = (end - start) / len(word) if len(word) > 0 else 0
            for i, char in enumerate(word):
                char_time = start + time_per_char * i
                char_times.append({
                    'char': char,
                    'time': char_time,
                    'end_time': start + time_per_char * (i + 1)
                })

    # 正規化した文字列も作成
    full_text = ''.join([c['char'] for c in char_times])
    normalized_text = normalize_text(full_text)

    return char_times, full_text, normalized_text

def find_best_match(script_sentence, normalized_whisper, char_times, search_start=0):
    """台本の文をWhisper文字列から検索"""
    normalized_script = normalize_text(script_sentence)

    if not normalized_script:
        return None

    # 正規化されたWhisper文字列から検索
    # 検索開始位置から順に探す
    search_text = normalized_whisper[search_start:]

    # 完全一致を試す
    idx = search_text.find(normalized_script)
    if idx != -1:
        actual_idx = search_start + idx
        return actual_idx, actual_idx + len(normalized_script)

    # 部分一致（最初の数文字）
    min_match_len = min(5, len(normalized_script))
    for match_len in range(len(normalized_script), min_match_len - 1, -1):
        partial = normalized_script[:match_len]
        idx = search_text.find(partial)
        if idx != -1:
            actual_idx = search_start + idx
            return actual_idx, actual_idx + len(normalized_script)

    return None

def map_normalized_to_original(normalized_idx, char_times, full_text):
    """正規化インデックスを元のchar_timesインデックスに変換"""
    normalized_text = normalize_text(full_text)

    # 元のテキストの各位置で、正規化後のインデックスを計算
    norm_pos = 0
    for orig_idx, ct in enumerate(char_times):
        char = ct['char']
        norm_char = normalize_text(char)

        if norm_pos == normalized_idx:
            return orig_idx

        if norm_char:
            norm_pos += len(norm_char)

    return len(char_times) - 1

def sync_script_with_whisper():
    """メイン処理"""
    print("Whisperデータを読み込み中...")
    words, duration = load_whisper_words()
    print(f"  ワード数: {len(words)}")

    print("台本を読み込み中...")
    script_sentences = load_script()
    print(f"  文数: {len(script_sentences)}")

    print("タイムラインを構築中...")
    char_times, full_text, normalized_whisper = build_whisper_timeline(words)
    print(f"  文字数: {len(char_times)}")

    print("同期処理中...")

    synced_sentences = []
    search_start = 0
    last_end_time = 0
    unmatched_count = 0

    for i, sentence in enumerate(script_sentences):
        match = find_best_match(sentence, normalized_whisper, char_times, search_start)

        if match:
            norm_start, norm_end = match

            # 正規化インデックスを元のインデックスに変換
            orig_start = map_normalized_to_original(norm_start, char_times, full_text)
            orig_end = map_normalized_to_original(min(norm_end, len(normalized_whisper)-1), char_times, full_text)

            start_time = char_times[orig_start]['time']
            end_time = char_times[min(orig_end, len(char_times)-1)]['end_time']

            # 時間の妥当性チェック
            if start_time < last_end_time:
                start_time = last_end_time
            if end_time <= start_time:
                end_time = start_time + 0.5

            synced_sentences.append({
                'id': len(synced_sentences) + 1,
                'text': sentence,
                'start': round(start_time, 3),
                'end': round(end_time, 3),
                'matched': True
            })

            last_end_time = end_time
            search_start = norm_end
        else:
            # マッチしない場合、前の文の終了時刻から推定
            unmatched_count += 1
            estimated_duration = len(sentence) * 0.1  # 1文字0.1秒で推定
            start_time = last_end_time
            end_time = start_time + max(0.5, min(2.5, estimated_duration))

            synced_sentences.append({
                'id': len(synced_sentences) + 1,
                'text': sentence,
                'start': round(start_time, 3),
                'end': round(end_time, 3),
                'matched': False
            })

            last_end_time = end_time

    # 最後の字幕が動画の長さを超えないように調整
    if synced_sentences and synced_sentences[-1]['end'] > duration:
        synced_sentences[-1]['end'] = round(duration, 3)

    # 結果を保存
    result = {
        'language': 'japanese',
        'duration': duration,
        'sentence_count': len(synced_sentences),
        'matched_count': len(synced_sentences) - unmatched_count,
        'match_rate': round((len(synced_sentences) - unmatched_count) / len(synced_sentences) * 100, 1),
        'sentences': synced_sentences
    }

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n結果:")
    print(f"  総文数: {len(synced_sentences)}")
    print(f"  マッチ: {len(synced_sentences) - unmatched_count}")
    print(f"  未マッチ: {unmatched_count}")
    print(f"  マッチ率: {result['match_rate']}%")
    print(f"  出力: {OUTPUT_PATH}")

    # サンプル出力
    print("\n最初の10文:")
    for s in synced_sentences[:10]:
        status = "✓" if s.get('matched') else "✗"
        print(f"  {status} [{s['start']:.2f}-{s['end']:.2f}] {s['text'][:30]}...")

    return result

if __name__ == '__main__':
    sync_script_with_whisper()
