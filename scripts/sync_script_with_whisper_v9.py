#!/usr/bin/env python3
"""
台本テキストにWhisperのタイムスタンプを割り当てる（v9: 改善版統合アプローチ）

v8からの改善:
1. Whisperセグメント閾値を下げる（0.6→0.3）
2. セグメント間隔を短くする（30秒→15秒）
3. 文字数ベース補間に変更（文数→文字数）
"""

import json
import re
from pathlib import Path
from difflib import SequenceMatcher

# パス設定
BASE_DIR = Path(__file__).parent.parent
WHISPER_PATH = BASE_DIR / "transcripts" / "main-video-cut.json"
SCRIPT_PATH = BASE_DIR / "public" / "script.txt"
ANCHOR_PATH = BASE_DIR / "public" / "anchor_points.json"
OUTPUT_PATH = BASE_DIR / "transcripts" / "main-video-cut.synced.json"
SUBTITLE_TS_PATH = BASE_DIR / "src" / "Subtitles" / "subtitleData.ts"
SETTINGS_PATH = BASE_DIR / "settings.json"


def load_fps():
    """settings.jsonからFPSを読み込み（デフォルト: 60）"""
    if SETTINGS_PATH.exists():
        with open(SETTINGS_PATH, 'r', encoding='utf-8') as f:
            settings = json.load(f)
            return settings.get('fps', 60)
    return 60


# 設定（settings.jsonから自動読み込み）
FPS = load_fps()
MIN_DISPLAY_TIME = 0.4
MAX_DISPLAY_TIME = 2.5
SEGMENT_DURATION = 10.0  # v9: 15→10秒に短縮（より細かいアンカー）
WHISPER_MATCH_THRESHOLD = 0.3  # v9: 0.6→0.3に緩和
SUBTITLE_OFFSET_SEC = -0.1  # 先行表示オフセット（音声より0.1秒早く表示）


def load_whisper_data():
    """Whisperの全データを読み込み（セグメント + ワード）"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = []
    for seg in data.get('segments', []):
        segments.append({
            'text': seg.get('text', '').strip(),
            'start': seg['start'],
            'end': seg['end']
        })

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

    duration = data.get('duration', 0)
    return segments, words, duration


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


def load_manual_anchors():
    """手動アンカーポイントを読み込み"""
    if not ANCHOR_PATH.exists():
        return []

    with open(ANCHOR_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    return data.get('anchors', [])


def normalize(text):
    """テキストを正規化"""
    text = re.sub(r'[、。！？!?「」『』（）\s・…,.]', '', text)
    text = text.translate(str.maketrans('０１２３４５６７８９', '0123456789'))
    return text.lower()


def similarity(a, b):
    """類似度を計算"""
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, normalize(a), normalize(b)).ratio()


def match_sentence_to_whisper_segment(sentence, whisper_segments, start_idx, search_range=10):
    """台本の文をWhisperセグメントにマッチング"""
    best_match = None
    best_score = 0
    best_idx = start_idx

    end_idx = min(start_idx + search_range, len(whisper_segments))

    for i in range(start_idx, end_idx):
        seg = whisper_segments[i]
        score = similarity(sentence, seg['text'])

        if score > best_score:
            best_score = score
            best_match = seg
            best_idx = i

    return best_match, best_score, best_idx


def match_sentence_to_words(sentence, words, start_word_idx, search_range=80):
    """
    台本の文をWhisperワードシーケンスにマッチング（改善版）
    - 2文字からマッチング開始（より緩和）
    - 部分一致も許容
    - 検索範囲を拡大
    """
    sent_norm = normalize(sentence)
    if len(sent_norm) < 2:
        return None, 0, start_word_idx

    # 文の冒頭部分（2-10文字）
    sent_prefix = sent_norm[:min(10, len(sent_norm))]

    end_idx = min(start_word_idx + search_range, len(words))

    for i in range(start_word_idx, end_idx):
        # この位置から始まるワード列を連結
        word_concat = ""
        for j in range(i, min(i + 8, len(words))):
            word_concat += normalize(words[j]['word'])

            # マッチング条件（緩和版）
            if len(word_concat) >= 2:
                # 完全前方一致（2文字以上）
                if word_concat.startswith(sent_prefix[:2]) or sent_prefix.startswith(word_concat[:2]):
                    # さらに3文字以上一致ならスコア高
                    if len(word_concat) >= 3 and (word_concat.startswith(sent_prefix[:3]) or sent_prefix.startswith(word_concat[:3])):
                        return words[i], 0.95, i
                    return words[i], 0.85, i

    return None, 0, start_word_idx


def build_anchor_map(sentences, manual_anchors, whisper_segments, duration, words=None):
    """アンカーポイントのマップを構築（ワードレベルマッチング強化）"""
    anchors = []

    # 文字位置を事前計算
    char_positions = []
    total_chars = 0
    for s in sentences:
        char_positions.append(total_chars)
        total_chars += len(s)

    # 1. 手動アンカーを追加
    for anchor in manual_anchors:
        sent_idx = anchor.get('sentence_id', 0) - 1
        timestamp = anchor.get('timestamp', 0)
        if 0 <= sent_idx < len(sentences):
            anchors.append({
                'sentence_idx': sent_idx,
                'char_pos': char_positions[sent_idx],
                'timestamp': timestamp,
                'source': 'manual',
                'score': 1.0
            })
            print(f"    手動アンカー: 文{sent_idx+1} → {timestamp:.1f}秒")

    # 2. ワードレベルマッチング（新規追加）
    word_anchors = []
    if words:
        word_idx = 0
        for sent_idx, sentence in enumerate(sentences):
            if word_idx >= len(words):
                break

            match, score, new_idx = match_sentence_to_words(
                sentence, words, word_idx, search_range=30
            )

            if match and score > 0.5:
                word_anchors.append({
                    'sentence_idx': sent_idx,
                    'char_pos': char_positions[sent_idx],
                    'timestamp': match['start'],
                    'source': 'word_match',
                    'score': score
                })
                word_idx = new_idx + 1
            else:
                # マッチしなくても少しずつ進める
                word_idx = min(word_idx + 1, len(words) - 1)

    # ワードアンカーを追加（重複チェック）
    for wa in word_anchors:
        is_duplicate = any(
            abs(a['sentence_idx'] - wa['sentence_idx']) <= 1
            for a in anchors
        )
        if not is_duplicate:
            anchors.append(wa)

    # 3. Whisperセグメントから高スコアマッチを追加
    whisper_idx = 0
    for sent_idx, sentence in enumerate(sentences):
        if whisper_idx >= len(whisper_segments):
            break

        match, score, new_idx = match_sentence_to_whisper_segment(
            sentence, whisper_segments, whisper_idx, search_range=5
        )

        if match and score >= WHISPER_MATCH_THRESHOLD:
            is_duplicate = any(
                abs(a['sentence_idx'] - sent_idx) <= 2
                for a in anchors
            )
            if not is_duplicate:
                anchors.append({
                    'sentence_idx': sent_idx,
                    'char_pos': char_positions[sent_idx],
                    'timestamp': match['start'],
                    'source': 'whisper_segment',
                    'score': score
                })

            whisper_idx = new_idx + 1
        else:
            whisper_idx += 1

    # 4. セグメント境界アンカーを追加（10秒ごと）
    for seg_time in range(0, int(duration), int(SEGMENT_DURATION)):
        target_ratio = seg_time / duration if duration > 0 else 0
        target_char_pos = int(target_ratio * total_chars)

        # 最も近い文を探す
        best_sent_idx = 0
        best_diff = float('inf')
        for i, cp in enumerate(char_positions):
            diff = abs(cp - target_char_pos)
            if diff < best_diff:
                best_diff = diff
                best_sent_idx = i

        is_duplicate = any(
            abs(a['sentence_idx'] - best_sent_idx) <= 3
            for a in anchors
        )
        if not is_duplicate and seg_time > 0:
            anchors.append({
                'sentence_idx': best_sent_idx,
                'char_pos': char_positions[best_sent_idx],
                'timestamp': float(seg_time),
                'source': 'segment_boundary',
                'score': 0.5
            })

    # sentence_idxでソート
    anchors = sorted(anchors, key=lambda x: x['sentence_idx'])

    # 単調増加を保証
    monotonic_anchors = []
    last_timestamp = 0
    for a in anchors:
        if a['timestamp'] > last_timestamp:
            monotonic_anchors.append(a)
            last_timestamp = a['timestamp']

    # 開始と終了を追加
    if not monotonic_anchors or monotonic_anchors[0]['sentence_idx'] > 0:
        monotonic_anchors.insert(0, {
            'sentence_idx': 0,
            'char_pos': 0,
            'timestamp': whisper_segments[0]['start'] if whisper_segments else 0,
            'source': 'start',
            'score': 1.0
        })

    if not monotonic_anchors or monotonic_anchors[-1]['sentence_idx'] < len(sentences) - 1:
        monotonic_anchors.append({
            'sentence_idx': len(sentences) - 1,
            'char_pos': total_chars,
            'timestamp': duration - 0.5,
            'source': 'end',
            'score': 1.0
        })

    return monotonic_anchors, char_positions, total_chars


def interpolate_with_anchors_char_based(sentences, anchors, char_positions, total_chars, duration):
    """
    v9: 文字数ベースでアンカーポイント間を補間

    文数ではなく文字数で比例配分することで、
    長い文は長く、短い文は短く表示される
    """
    synced = []

    for sent_idx, sentence in enumerate(sentences):
        sent_char_start = char_positions[sent_idx]
        sent_char_end = sent_char_start + len(sentence)

        # この文を囲むアンカーを見つける
        prev_anchor = anchors[0]
        next_anchor = anchors[-1]

        for a in anchors:
            if a['sentence_idx'] <= sent_idx:
                prev_anchor = a
            if a['sentence_idx'] >= sent_idx:
                next_anchor = a
                break

        # v9: 文字数ベースで補間
        anchor_char_span = next_anchor['char_pos'] - prev_anchor['char_pos']
        anchor_time_span = next_anchor['timestamp'] - prev_anchor['timestamp']

        if anchor_char_span > 0 and anchor_time_span > 0:
            # 文字位置ベースで補間
            char_offset_start = sent_char_start - prev_anchor['char_pos']
            char_offset_end = sent_char_end - prev_anchor['char_pos']

            start_time = prev_anchor['timestamp'] + (char_offset_start / anchor_char_span) * anchor_time_span
            end_time = prev_anchor['timestamp'] + (char_offset_end / anchor_char_span) * anchor_time_span
        else:
            start_time = prev_anchor['timestamp']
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

        # 前の字幕との連続性
        if synced:
            prev_end = synced[-1]['end']
            if start_time < prev_end:
                start_time = prev_end
            elif start_time > prev_end + 0.02:
                synced[-1]['end'] = round(min(start_time, synced[-1]['start'] + MAX_DISPLAY_TIME), 3)

            if end_time <= start_time:
                end_time = start_time + MIN_DISPLAY_TIME

        synced.append({
            'id': sent_idx + 1,
            'text': sentence,
            'start': round(start_time, 3),
            'end': round(end_time, 3)
        })

    return synced


def generate_subtitle_ts(synced_sentences, output_path):
    """subtitleData.tsを生成（先行表示オフセット適用）"""
    lines = ['export const subtitleData = [']
    for s in synced_sentences:
        # 先行表示オフセットを適用（0秒未満にならないように）
        offset_start = max(0, s['start'] + SUBTITLE_OFFSET_SEC)
        offset_end = max(offset_start + 0.1, s['end'] + SUBTITLE_OFFSET_SEC)

        start_frame = int(offset_start * FPS)
        end_frame = int(offset_end * FPS)
        text = s['text'].replace('`', '\\`').replace('$', '\\$')
        lines.append(f'  {{ id: {s["id"]}, startFrame: {start_frame}, endFrame: {end_frame}, text: `{text}`, style: "normal" }},')
    lines.append('];')

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))


def create_sample_anchor_file():
    """サンプルのアンカーポイントファイルを作成"""
    if ANCHOR_PATH.exists():
        return

    sample = {
        "description": "手動アンカーポイント設定",
        "usage": "sentence_idは1から始まる文番号、timestampは秒",
        "anchors": []
    }

    with open(ANCHOR_PATH, 'w', encoding='utf-8') as f:
        json.dump(sample, f, ensure_ascii=False, indent=2)

    print(f"  サンプルアンカーファイルを作成: {ANCHOR_PATH}")


def main():
    print("=" * 60)
    print("台本同期 v9: 改善版統合アプローチ")
    print("  - Whisper閾値: 0.3 (v8: 0.6)")
    print("  - セグメント間隔: 10秒 (更に細かく)")
    print("  - 補間方式: 文字数ベース (v8: 文数ベース)")
    print("  - ワードマッチング: 強化版（2文字から、検索範囲拡大）")
    print(f"  - 先行表示オフセット: {SUBTITLE_OFFSET_SEC}秒")
    print("=" * 60)

    print("\nWhisperデータを読み込み中...")
    whisper_segments, words, duration = load_whisper_data()
    print(f"  セグメント数: {len(whisper_segments)}")
    print(f"  ワード数: {len(words)}")
    print(f"  動画長さ: {duration:.1f}秒")

    print("\n台本を読み込み中...")
    sentences = load_script()
    print(f"  文数: {len(sentences)}")
    print(f"  総文字数: {sum(len(s) for s in sentences)}")

    print("\n手動アンカーを読み込み中...")
    create_sample_anchor_file()
    manual_anchors = load_manual_anchors()
    print(f"  手動アンカー数: {len(manual_anchors)}")

    print("\nアンカーマップを構築中（ワードレベルマッチング強化）...")
    anchors, char_positions, total_chars = build_anchor_map(
        sentences, manual_anchors, whisper_segments, duration, words
    )

    # アンカー統計
    manual_count = sum(1 for a in anchors if a['source'] == 'manual')
    word_count = sum(1 for a in anchors if a['source'] == 'word_match')
    whisper_count = sum(1 for a in anchors if a['source'] == 'whisper_segment')
    boundary_count = sum(1 for a in anchors if a['source'] == 'segment_boundary')

    print(f"  総アンカー数: {len(anchors)}")
    print(f"    - 手動: {manual_count}")
    print(f"    - ワードマッチ: {word_count}")
    print(f"    - Whisperセグメント: {whisper_count}")
    print(f"    - セグメント境界: {boundary_count}")

    print("\n文字数ベース補間処理中...")
    synced = interpolate_with_anchors_char_based(
        sentences, anchors, char_positions, total_chars, duration
    )

    print(f"\n結果:")
    print(f"  総文数: {len(synced)}")
    print(f"  カバー範囲: {synced[0]['start']:.1f}秒 〜 {synced[-1]['end']:.1f}秒")

    # 結果を保存
    result = {
        'language': 'japanese',
        'duration': duration,
        'sentence_count': len(synced),
        'anchor_count': len(anchors),
        'sentences': synced
    }

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    # 品質チェック
    gaps = []
    long_displays = []
    short_displays = []
    for i, s in enumerate(synced):
        display_time = s['end'] - s['start']
        if display_time > MAX_DISPLAY_TIME + 0.1:
            long_displays.append((i+1, display_time))
        if display_time < MIN_DISPLAY_TIME:
            short_displays.append((i+1, display_time))
        if i > 0:
            gap = s['start'] - synced[i-1]['end']
            if gap > 0.1:
                gaps.append((i+1, gap))

    print(f"\n品質チェック:")
    print(f"  {MAX_DISPLAY_TIME}秒以上の表示: {len(long_displays)}件")
    print(f"  {MIN_DISPLAY_TIME}秒未満の表示: {len(short_displays)}件")
    print(f"  0.1秒以上の隙間: {len(gaps)}箇所")

    # subtitleData.tsを生成
    print(f"\nsubtitleData.tsを生成中...")
    generate_subtitle_ts(synced, SUBTITLE_TS_PATH)
    print(f"  出力: {SUBTITLE_TS_PATH}")

    # アンカー詳細を表示
    print("\n" + "=" * 60)
    print("アンカーポイント一覧")
    print("=" * 60)
    for a in anchors[:25]:
        sent_text = sentences[a['sentence_idx']][:18] if a['sentence_idx'] < len(sentences) else '?'
        source_short = a['source'][:8]
        print(f"  文{a['sentence_idx']+1:3d} [{a['timestamp']:6.1f}s] {source_short:8s} score={a.get('score', 0):.2f} {sent_text}...")

    if len(anchors) > 25:
        print(f"  ... 他 {len(anchors) - 25} 件")

    # サンプル出力
    print("\n" + "=" * 60)
    print("サンプル出力")
    print("=" * 60)

    print("\n【最初の15文】")
    for s in synced[:15]:
        dur = s['end'] - s['start']
        print(f"  [{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:25]}")

    print("\n【中間地点】")
    mid = len(synced) // 2
    for s in synced[mid-2:mid+3]:
        dur = s['end'] - s['start']
        print(f"  [{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:25]}")

    print("\n【最後の5文】")
    for s in synced[-5:]:
        dur = s['end'] - s['start']
        print(f"  [{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:25]}")


if __name__ == '__main__':
    main()
