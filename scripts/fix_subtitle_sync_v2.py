#!/usr/bin/env python3
"""
字幕の同期ズレを修正するスクリプト（v2: 均等分配）

アプローチ：
1. 動画の長さを基準に、台本の総文字数で均等に時間を分配
2. Whisperタイムラインの不均等な分布に依存しない
3. 隙間なく動画全体をカバー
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

def load_duration():
    """動画の長さを取得"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get('duration', 0)

def load_script():
    """台本を読み込み"""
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
            if re.match(r'^[0-9０-９①-⑩]+$', inner):
                continue
            if "｜" in inner or "|" in inner:
                continue
            sentences.append(inner)
            continue

        sentences.append(line)

    return sentences

def distribute_evenly(sentences, duration):
    """
    動画の長さを基準に均等分配

    各文の表示時間 = 文字数 / 総文字数 × 動画の長さ
    制限を適用後、総時間を動画長さに合わせて再調整
    """
    total_chars = sum(len(s) for s in sentences)
    time_per_char = duration / total_chars if total_chars > 0 else 0

    # まず各文の理想的な表示時間を計算
    raw_durations = []
    for sentence in sentences:
        char_count = len(sentence)
        raw_duration = char_count * time_per_char
        raw_durations.append(raw_duration)

    # 制限を適用（0.5〜2.5秒）
    limited_durations = [max(0.5, min(2.5, d)) for d in raw_durations]

    # 制限後の総時間
    limited_total = sum(limited_durations)

    # 動画長さとの差分
    diff = duration - limited_total

    # 差分を制限内で調整可能な文に分配
    if abs(diff) > 0.1:
        # 調整可能な余地がある文を特定
        adjustable = []
        for i, (raw, limited) in enumerate(zip(raw_durations, limited_durations)):
            if diff > 0:
                # 時間を追加する必要がある → 2.5秒未満の文
                if limited < 2.5:
                    room = 2.5 - limited
                    adjustable.append((i, room))
            else:
                # 時間を削減する必要がある → 0.5秒超の文
                if limited > 0.5:
                    room = limited - 0.5
                    adjustable.append((i, room))

        # 余地に比例して分配
        total_room = sum(r for _, r in adjustable)
        if total_room > 0:
            for i, room in adjustable:
                adjustment = (room / total_room) * diff
                limited_durations[i] += adjustment
                # 再度制限を確認
                limited_durations[i] = max(0.5, min(2.5, limited_durations[i]))

    # 字幕データを生成
    synced = []
    current_time = 0

    for i, sentence in enumerate(sentences):
        sent_duration = limited_durations[i]

        synced.append({
            'id': i + 1,
            'text': sentence,
            'start': round(current_time, 3),
            'end': round(current_time + sent_duration, 3),
            'raw_duration': round(raw_durations[i], 3)
        })

        current_time += sent_duration

    return synced

def adjust_to_duration(synced, duration):
    """
    総時間を動画の長さに合わせて調整

    制限によって総時間が変わった場合、比例調整する
    """
    if not synced:
        return synced

    current_total = synced[-1]['end']

    if abs(current_total - duration) < 1:
        # 1秒以内の差なら調整不要
        return synced

    # スケーリング係数
    scale = duration / current_total if current_total > 0 else 1

    adjusted = []
    for s in synced:
        new_start = s['start'] * scale
        new_end = s['end'] * scale

        # 表示時間の制限を維持
        new_duration = new_end - new_start
        if new_duration > 2.5:
            new_end = new_start + 2.5
        if new_duration < 0.3:
            new_end = new_start + 0.5

        adjusted.append({
            'id': s['id'],
            'text': s['text'],
            'start': round(new_start, 3),
            'end': round(new_end, 3)
        })

    return adjusted

def fill_gaps(synced, duration):
    """隙間を埋める"""
    for i in range(len(synced) - 1):
        gap = synced[i + 1]['start'] - synced[i]['end']

        if gap > 0.01:  # 10ms以上の隙間
            # 現在の字幕を延長（2.5秒まで）
            current_duration = synced[i]['end'] - synced[i]['start']
            max_extend = 2.5 - current_duration
            extend = min(gap, max_extend)

            if extend > 0:
                synced[i]['end'] = round(synced[i]['end'] + extend, 3)

            # 残りは次の字幕を早める
            remaining = synced[i + 1]['start'] - synced[i]['end']
            if remaining > 0:
                next_duration = synced[i + 1]['end'] - synced[i + 1]['start']
                synced[i + 1]['start'] = synced[i]['end']
                synced[i + 1]['end'] = round(synced[i + 1]['start'] + next_duration, 3)

    # 最後の字幕を動画終了まで延長（2.5秒まで）
    if synced:
        last = synced[-1]
        current_duration = last['end'] - last['start']
        max_extend = 2.5 - current_duration
        if max_extend > 0 and last['end'] < duration:
            last['end'] = round(min(last['end'] + max_extend, duration), 3)

    return synced

def enforce_limits(synced):
    """表示時間の制限を強制"""
    for s in synced:
        d = s['end'] - s['start']
        if d > 2.5:
            s['end'] = round(s['start'] + 2.5, 3)
        if d < 0.3:
            s['end'] = round(s['start'] + 0.5, 3)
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
    print("字幕同期修正スクリプト v2（均等分配）")
    print("=" * 60)

    print("\n1. データ読み込み中...")
    duration = load_duration()
    print(f"   動画長さ: {duration:.1f}秒")

    sentences = load_script()
    total_chars = sum(len(s) for s in sentences)
    print(f"   台本: {len(sentences)}文, {total_chars}文字")
    print(f"   1文字あたり: {duration / total_chars:.4f}秒")

    print("\n2. 均等分配中...")
    synced = distribute_evenly(sentences, duration)

    print("\n3. 動画長さに調整中...")
    synced = adjust_to_duration(synced, duration)

    print("\n4. 隙間埋め処理中...")
    synced = fill_gaps(synced, duration)

    print("\n5. 制限適用中...")
    synced = enforce_limits(synced)

    # 品質チェック
    gaps = []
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

    print(f"\n6. 品質チェック:")
    print(f"   カバー範囲: {synced[0]['start']:.1f}秒 〜 {synced[-1]['end']:.1f}秒")
    print(f"   2.5秒超過: {len(long_displays)}件")
    print(f"   0.3秒未満: {len(short_displays)}件")
    print(f"   0.1秒以上の隙間: {len(gaps)}箇所")

    # 累積ズレチェック
    print(f"\n7. 累積ズレチェック:")
    for pct in [10, 20, 30, 40, 50, 60, 70, 80, 90]:
        idx = int(len(synced) * pct / 100)
        expected = duration * pct / 100
        actual = synced[idx]['start']
        diff = actual - expected
        print(f"   {pct}%: 期待{expected:.1f}秒, 実際{actual:.1f}秒, ズレ{diff:+.1f}秒")

    # 保存
    print("\n8. 保存中...")
    # raw_durationを削除
    for s in synced:
        s.pop('raw_duration', None)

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
    print("サンプル（最初の10文）:")
    print("=" * 60)
    for s in synced[:10]:
        dur = s['end'] - s['start']
        print(f"[{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:35]}")

    print("\n最後の5文:")
    for s in synced[-5:]:
        dur = s['end'] - s['start']
        print(f"[{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:35]}")

    print("\n" + "=" * 60)
    print("完了")
    print("=" * 60)

if __name__ == '__main__':
    main()
