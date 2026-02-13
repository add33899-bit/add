#!/usr/bin/env python3
"""
Human-Like Jet Cut データ生成

Whisperのワードタイムスタンプを使用して、
発話区間のみを抽出し、無音部分をカットするためのデータを生成。

設定値:
- Pre-padding: 0.1秒（発話開始前の余白）
- Post-padding: 0.4秒（語尾保護 - 「〜です」「〜さ」が切れない）
- Merge threshold: 0.3秒（自然なリズム維持）

期待される結果:
- カット率: 1〜5%（自然な間を残す）
- 語尾が切れない
- 会話のリズムを維持
"""

import json
from pathlib import Path

# 設定
WHISPER_JSON = Path("temp_whisper/audio_only.json")
OUTPUT_JSON = Path("src/cuts/cut_segments.json")

# パディング設定（秒）- Human-Like Jet Cut
PRE_PADDING = 0.1     # 発話開始前の余白
POST_PADDING = 0.4    # 発話終了後の余白（語尾保護）

# マージ閾値（秒）
MERGE_THRESHOLD = 0.3  # これ未満の無音は結合（自然なリズム維持）


def load_whisper_words():
    """Whisperのワードタイムスタンプを読み込み"""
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
                        'end': w.get('end', 0)
                    })

    return words


def generate_cut_segments(words):
    """
    ジェットカット用のセグメントを生成

    ルール:
    1. 各単語の前後にパディングを追加
    2. 0.15秒以上の無音区間をカット
    3. 隣接する発話を結合
    """

    if not words:
        return []

    print(f"=== ジェットカット生成 ===")
    print(f"  入力ワード数: {len(words)}")
    print(f"  Pre-padding: {PRE_PADDING}秒")
    print(f"  Post-padding: {POST_PADDING}秒")
    print(f"  マージ閾値: {MERGE_THRESHOLD}秒")

    # Step 1: 各単語にパディングを適用
    padded_segments = []
    for w in words:
        start = max(0, w['start'] - PRE_PADDING)
        end = w['end'] + POST_PADDING
        padded_segments.append({
            'start': start,
            'end': end,
            'word': w['word']
        })

    # Step 2: 重複・隣接するセグメントを結合
    merged = []
    current = padded_segments[0].copy()

    for seg in padded_segments[1:]:
        gap = seg['start'] - current['end']

        if gap < MERGE_THRESHOLD:
            # 無音が短い → 結合
            current['end'] = seg['end']
        else:
            # 無音が長い → 新しいセグメント開始
            merged.append({
                'start': round(current['start'], 3),
                'end': round(current['end'], 3)
            })
            current = seg.copy()

    # 最後のセグメントを追加
    merged.append({
        'start': round(current['start'], 3),
        'end': round(current['end'], 3)
    })

    return merged


def calculate_stats(segments, original_duration):
    """統計情報を計算"""
    total_kept = sum(seg['end'] - seg['start'] for seg in segments)
    total_cut = original_duration - total_kept

    return {
        'original_duration': original_duration,
        'kept_duration': total_kept,
        'cut_duration': total_cut,
        'cut_percentage': (total_cut / original_duration) * 100 if original_duration > 0 else 0,
        'segment_count': len(segments)
    }


def main():
    print("=" * 60)
    print("ジェットカット（Aggressive Jump Cut）データ生成")
    print("=" * 60)

    # Whisperデータ読み込み
    print("\n[1] Whisperデータ読み込み中...")
    words = load_whisper_words()

    if not words:
        print("  エラー: ワードが見つかりません")
        return

    original_duration = words[-1]['end']
    print(f"  ワード数: {len(words)}")
    print(f"  元の長さ: {original_duration:.2f}秒 ({original_duration/60:.1f}分)")

    # カットセグメント生成
    print("\n[2] カットセグメント生成中...")
    segments = generate_cut_segments(words)

    # 統計
    stats = calculate_stats(segments, original_duration)

    print(f"\n=== 結果 ===")
    print(f"  セグメント数: {stats['segment_count']}")
    print(f"  元の長さ: {stats['original_duration']:.2f}秒")
    print(f"  カット後: {stats['kept_duration']:.2f}秒")
    print(f"  削除時間: {stats['cut_duration']:.2f}秒 ({stats['cut_percentage']:.1f}%)")

    # 最初の10セグメントを表示
    print(f"\n最初の10セグメント:")
    for i, seg in enumerate(segments[:10]):
        duration = seg['end'] - seg['start']
        print(f"  [{i+1:3d}] {seg['start']:6.2f}s - {seg['end']:6.2f}s ({duration:.2f}s)")

    # 無音区間（カットされる部分）を表示
    print(f"\n最初の10カット（無音区間）:")
    for i in range(min(10, len(segments) - 1)):
        gap_start = segments[i]['end']
        gap_end = segments[i + 1]['start']
        gap_duration = gap_end - gap_start
        print(f"  [{i+1:3d}] {gap_start:6.2f}s - {gap_end:6.2f}s ({gap_duration:.2f}s カット)")

    # 出力
    print(f"\n[3] 保存中: {OUTPUT_JSON}")
    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)

    output_data = {
        'segments': segments,
        'stats': {
            'original_duration_sec': round(stats['original_duration'], 2),
            'kept_duration_sec': round(stats['kept_duration'], 2),
            'cut_duration_sec': round(stats['cut_duration'], 2),
            'cut_percentage': round(stats['cut_percentage'], 1),
            'segment_count': stats['segment_count']
        },
        'settings': {
            'pre_padding': PRE_PADDING,
            'post_padding': POST_PADDING,
            'merge_threshold': MERGE_THRESHOLD,
            'mode': 'human-like'
        }
    }

    with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    print(f"\n完了！")
    print(f"  出力: {OUTPUT_JSON}")
    print(f"  削減率: {stats['cut_percentage']:.1f}%")


if __name__ == "__main__":
    main()
