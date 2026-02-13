#!/usr/bin/env python3
"""
台本テキストにWhisperのタイムスタンプを割り当てる（v6: ワードレベル順次マッチング）

アプローチ：
1. Whisperワードを順番に処理
2. 台本の各文について、対応するWhisperワード群を見つける
3. 文字の類似度でマッチング（完全一致でなくてもOK）
4. 一度マッチした位置より前には戻らない（単調性を保証）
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
SUBTITLE_TS_PATH = BASE_DIR / "src" / "Subtitles" / "subtitleData.ts"

# 設定
FPS = 30
MIN_DISPLAY_TIME = 0.4
MAX_DISPLAY_TIME = 2.5


def load_whisper_words():
    """Whisperの全ワードを時間順に取得"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for seg in data.get('segments', []):
        for w in seg.get('words', []):
            word_text = w['word'].strip()
            if word_text:
                words.append({
                    'word': word_text,
                    'start': w['start'],
                    'end': w['end']
                })

    return words, data.get('duration', 0)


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
            if "｜" in inner or "|" in inner:
                continue
            sentences.append(inner)
            continue

        sentences.append(line)

    return sentences


def normalize(text):
    """テキストを正規化"""
    text = re.sub(r'[、。！？!?「」『』（）\s・…,.]', '', text)
    text = text.translate(str.maketrans('０１２３４５６７８９', '0123456789'))
    return text.lower()


def similarity(a, b):
    """2つの文字列の類似度を計算（0.0〜1.0）"""
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, normalize(a), normalize(b)).ratio()


def find_best_match_position(sentence, whisper_words, start_idx, max_search=50):
    """
    文に最もマッチするWhisperワード群の開始位置を見つける

    start_idx から前方のみ検索（単調性を保証）
    """
    if start_idx >= len(whisper_words):
        return start_idx, 0

    sentence_norm = normalize(sentence)
    best_score = 0
    best_idx = start_idx

    # 検索範囲を制限
    end_idx = min(start_idx + max_search, len(whisper_words))

    for i in range(start_idx, end_idx):
        # i から始まるワード群で文をカバーできるか確認
        combined = ""
        for j in range(i, min(i + 20, len(whisper_words))):  # 最大20ワードを結合
            combined += whisper_words[j]['word']
            if len(combined) >= len(sentence_norm):
                break

        score = similarity(sentence, combined)
        if score > best_score:
            best_score = score
            best_idx = i

    return best_idx, best_score


def find_sentence_end_position(sentence, whisper_words, start_idx):
    """
    文の終了位置に対応するWhisperワードのインデックスを見つける
    """
    sentence_len = len(normalize(sentence))
    combined_len = 0
    end_idx = start_idx

    for i in range(start_idx, len(whisper_words)):
        combined_len += len(normalize(whisper_words[i]['word']))
        end_idx = i
        if combined_len >= sentence_len:
            break

    return end_idx


def sync_sentences_with_words(sentences, whisper_words, duration):
    """
    台本の文とWhisperワードを順次同期
    """
    synced = []
    current_word_idx = 0
    total_sentences = len(sentences)

    # 期待される進行度（線形）
    words_per_sentence = len(whisper_words) / total_sentences if total_sentences > 0 else 1

    for sent_idx, sentence in enumerate(sentences):
        # 期待されるワード位置（ガイドとして使用）
        expected_word_idx = int(sent_idx * words_per_sentence)

        # 現在位置から検索開始（ただし期待位置より大きく遅れている場合は調整）
        search_start = current_word_idx
        if expected_word_idx > current_word_idx + 30:
            # 大きく遅れている場合、少しジャンプ
            search_start = max(current_word_idx, expected_word_idx - 20)

        # 最適なマッチ位置を探す
        best_idx, score = find_best_match_position(
            sentence, whisper_words, search_start, max_search=50
        )

        # 終了位置を見つける
        end_idx = find_sentence_end_position(sentence, whisper_words, best_idx)

        # タイムスタンプを取得
        if best_idx < len(whisper_words) and end_idx < len(whisper_words):
            start_time = whisper_words[best_idx]['start']
            end_time = whisper_words[end_idx]['end']
        else:
            # 範囲外の場合は補間
            ratio = sent_idx / total_sentences
            start_time = ratio * duration
            end_time = start_time + 1.0

        # 表示時間の制限
        display_time = end_time - start_time
        if display_time < MIN_DISPLAY_TIME:
            end_time = start_time + MIN_DISPLAY_TIME
        elif display_time > MAX_DISPLAY_TIME:
            end_time = start_time + MAX_DISPLAY_TIME

        # 動画の長さを超えないように
        if end_time > duration:
            end_time = duration
        if start_time >= duration:
            start_time = max(0, duration - 1)
            end_time = duration

        # 前の字幕との連続性（重複回避・隙間埋め）
        if synced:
            prev_end = synced[-1]['end']
            if start_time < prev_end:
                start_time = prev_end
            elif start_time > prev_end + 0.02:
                # 隙間を埋める
                synced[-1]['end'] = round(min(start_time, synced[-1]['start'] + MAX_DISPLAY_TIME), 3)

            if end_time <= start_time:
                end_time = start_time + MIN_DISPLAY_TIME

        synced.append({
            'id': sent_idx + 1,
            'text': sentence,
            'start': round(start_time, 3),
            'end': round(end_time, 3),
            'match_score': round(score, 3)
        })

        # 次の検索開始位置を更新（単調増加を保証）
        current_word_idx = max(current_word_idx + 1, end_idx + 1)

        # 進捗表示
        if (sent_idx + 1) % 100 == 0:
            print(f"    {sent_idx + 1}/{total_sentences} 文処理完了...")

    return synced


def generate_subtitle_ts(synced_sentences, output_path):
    """subtitleData.tsを生成"""
    lines = ['export const subtitleData = [']
    for s in synced_sentences:
        start_frame = int(s['start'] * FPS)
        end_frame = int(s['end'] * FPS)
        text = s['text'].replace('`', '\\`').replace('$', '\\$')
        lines.append(f'  {{ id: {s["id"]}, startFrame: {start_frame}, endFrame: {end_frame}, text: `{text}`, style: "normal" }},')
    lines.append('];')

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))


def main():
    print("=" * 60)
    print("台本同期 v6: ワードレベル順次マッチング")
    print("=" * 60)

    print("\nWhisperデータを読み込み中...")
    words, duration = load_whisper_words()
    print(f"  ワード数: {len(words)}")
    print(f"  動画長さ: {duration:.1f}秒")

    print("\n台本を読み込み中...")
    sentences = load_script()
    print(f"  文数: {len(sentences)}")
    print(f"  総文字数: {sum(len(s) for s in sentences)}")

    print("\n同期処理中...")
    synced = sync_sentences_with_words(sentences, words, duration)

    # マッチスコアの統計
    scores = [s['match_score'] for s in synced]
    avg_score = sum(scores) / len(scores) if scores else 0
    high_match = sum(1 for s in scores if s >= 0.5)

    print(f"\n結果:")
    print(f"  総文数: {len(synced)}")
    print(f"  平均マッチスコア: {avg_score:.2f}")
    print(f"  高マッチ（≥0.5）: {high_match}/{len(synced)} ({100*high_match/len(synced):.1f}%)")
    print(f"  カバー範囲: {synced[0]['start']:.1f}秒 〜 {synced[-1]['end']:.1f}秒")

    # 結果を保存
    result = {
        'language': 'japanese',
        'duration': duration,
        'sentence_count': len(synced),
        'avg_match_score': round(avg_score, 3),
        'sentences': synced
    }

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    # 品質チェック
    gaps = []
    long_displays = []
    for i, s in enumerate(synced):
        display_time = s['end'] - s['start']
        if display_time > MAX_DISPLAY_TIME + 0.1:
            long_displays.append((i+1, display_time))
        if i > 0:
            gap = s['start'] - synced[i-1]['end']
            if gap > 0.1:
                gaps.append((i+1, gap))

    print(f"\n品質チェック:")
    print(f"  {MAX_DISPLAY_TIME}秒以上の表示: {len(long_displays)}件")
    print(f"  0.1秒以上の隙間: {len(gaps)}箇所")

    # subtitleData.tsを生成
    print(f"\nsubtitleData.tsを生成中...")
    generate_subtitle_ts(synced, SUBTITLE_TS_PATH)
    print(f"  出力: {SUBTITLE_TS_PATH}")

    # サンプル出力
    print("\n" + "=" * 60)
    print("サンプル出力")
    print("=" * 60)

    print("\n【最初の15文】")
    for s in synced[:15]:
        dur = s['end'] - s['start']
        print(f"  [{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) score={s['match_score']:.2f} {s['text'][:25]}")

    print("\n【中間地点】")
    mid = len(synced) // 2
    for s in synced[mid-2:mid+3]:
        dur = s['end'] - s['start']
        print(f"  [{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) score={s['match_score']:.2f} {s['text'][:25]}")

    print("\n【最後の5文】")
    for s in synced[-5:]:
        dur = s['end'] - s['start']
        print(f"  [{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) score={s['match_score']:.2f} {s['text'][:25]}")


if __name__ == '__main__':
    main()
