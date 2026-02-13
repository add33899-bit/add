#!/usr/bin/env python3
"""
字幕カバレッジ検証・修復スクリプト

【問題】
Whisperが音声を検出できなかった区間がジェットカットで無音として削除され、
台本の内容が字幕に反映されないケースがある。

【このスクリプトの役割】
1. 台本(script.txt)と生成字幕(subtitles_shifted.json)を比較
2. 台本にあるが字幕にない「欠落セクション」を検出
3. 欠落がcut_segments.jsonのギャップ（カット区間）に起因するか確認
4. 該当区間をcut_segments.jsonに復元し、字幕を再生成

使い方:
    python scripts/verify_subtitle_coverage.py          # 検証のみ
    python scripts/verify_subtitle_coverage.py --fix    # 検証＋自動修復
"""

import json
import re
import sys
from pathlib import Path
from difflib import SequenceMatcher

BASE = Path('/Applications/project-C')
FPS = 30

# 設定
MIN_MISSING_LINES = 3      # 連続欠落がこの行数以上で修復対象
MIN_GAP_SECONDS = 5.0      # cut_segmentsのギャップがこの秒数以上で対象


def load_script():
    """台本を読み込み（空行・コメント除去）"""
    with open(BASE / 'public/script.txt', 'r') as f:
        lines = []
        for line in f:
            text = line.strip()
            if text and not text.startswith('#'):
                lines.append(text)
    return lines


def load_subtitles():
    """生成済み字幕を読み込み"""
    path = BASE / 'src/Subtitles/subtitles_shifted.json'
    with open(path, 'r') as f:
        return json.load(f)


def load_cut_segments():
    """cut_segments.jsonを読み込み"""
    with open(BASE / 'src/cuts/cut_segments.json', 'r') as f:
        return json.load(f)


def find_missing_sections(script_lines, subtitles):
    """台本にあるが字幕にない連続セクションを検出"""
    subtitle_text = ''.join(s['text'].replace(' ', '').replace('　', '') for s in subtitles)

    missing_sections = []
    current_missing = []

    for i, line in enumerate(script_lines):
        # 【】を除去して検索用テキストを作成
        clean_line = re.sub(r'[【】\s　]', '', line)
        if len(clean_line) < 3:
            continue

        # 台本行が字幕に含まれているか（部分一致、6文字以上で判定）
        search_text = clean_line[:min(len(clean_line), 10)]
        found = search_text in subtitle_text

        if not found:
            current_missing.append({'line_idx': i, 'text': line})
        else:
            if len(current_missing) >= MIN_MISSING_LINES:
                missing_sections.append(current_missing)
            current_missing = []

    if len(current_missing) >= MIN_MISSING_LINES:
        missing_sections.append(current_missing)

    return missing_sections


def find_subtitle_context(subtitles, script_lines, missing_section):
    """欠落セクションの前後の字幕を特定し、タイムスタンプを推定"""
    # 欠落の直前の台本行を字幕から探す
    before_idx = missing_section[0]['line_idx'] - 1
    after_idx = missing_section[-1]['line_idx'] + 1

    before_subtitle = None
    after_subtitle = None

    # 直前の行を字幕から検索
    while before_idx >= 0:
        search = re.sub(r'[【】\s　]', '', script_lines[before_idx])[:10]
        if len(search) >= 3:
            for s in subtitles:
                if search in s['text'].replace(' ', ''):
                    before_subtitle = s
                    break
        if before_subtitle:
            break
        before_idx -= 1

    # 直後の行を字幕から検索
    while after_idx < len(script_lines):
        search = re.sub(r'[【】\s　]', '', script_lines[after_idx])[:10]
        if len(search) >= 3:
            for s in subtitles:
                if search in s['text'].replace(' ', ''):
                    after_subtitle = s
                    break
        if after_subtitle:
            break
        after_idx += 1

    return before_subtitle, after_subtitle


def find_cut_gap(cut_data, before_subtitle, after_subtitle):
    """字幕のギャップに対応するcut_segmentsのギャップを特定"""
    segments = cut_data['segments']

    if not before_subtitle or not after_subtitle:
        return None

    before_time = before_subtitle['endFrame'] / FPS
    after_time = after_subtitle['startFrame'] / FPS

    # output timelineでのギャップ
    output_gap = after_time - before_time

    # 対応するsource timeを探す
    before_source_end = None
    after_source_start = None

    for seg in segments:
        out_start = seg['outputStartFrame'] / FPS
        out_end = seg['outputEndFrame'] / FPS

        if out_start <= before_time <= out_end:
            offset = before_time - out_start
            before_source_end = seg['start'] + offset

        if out_start <= after_time <= out_end:
            offset = after_time - out_start
            after_source_start = seg['start'] + offset

    if before_source_end is None or after_source_start is None:
        return None

    # source timelineでのギャップ
    source_gap = after_source_start - before_source_end

    if source_gap < MIN_GAP_SECONDS:
        return None

    # cut_segmentsのギャップを特定
    for i in range(len(segments) - 1):
        gap_start = segments[i]['end']
        gap_end = segments[i + 1]['start']
        gap_duration = gap_end - gap_start

        # このギャップが欠落区間に対応するか
        if (gap_start >= before_source_end - 2 and
            gap_end <= after_source_start + 2 and
            gap_duration >= MIN_GAP_SECONDS):
            return {
                'gap_start': gap_start,
                'gap_end': gap_end,
                'gap_duration': gap_duration,
                'insert_after_idx': i,
                'source_gap': source_gap,
            }

    return None


def fix_cut_segments(cut_data, gap_info):
    """cut_segments.jsonにギャップ区間を復元"""
    segments = cut_data['segments']

    new_segment = {
        "index": -1,
        "start": gap_info['gap_start'],
        "end": gap_info['gap_end'],
        "duration": gap_info['gap_duration'],
        "startFrame": int(gap_info['gap_start'] * FPS),
        "endFrame": int(gap_info['gap_end'] * FPS),
        "outputStart": 0,
        "outputEnd": 0,
        "outputStartFrame": 0,
        "outputEndFrame": 0,
    }

    insert_idx = gap_info['insert_after_idx'] + 1
    segments.insert(insert_idx, new_segment)

    # 全セグメントのoutput timeを再計算
    cumulative = 0
    for i, seg in enumerate(segments):
        seg['index'] = i
        seg['duration'] = seg['end'] - seg['start']
        seg['outputStart'] = cumulative
        seg['outputEnd'] = cumulative + seg['duration']
        seg['outputStartFrame'] = round(cumulative * FPS)
        seg['outputEndFrame'] = round((cumulative + seg['duration']) * FPS)
        cumulative += seg['duration']

    cut_data['segments'] = segments
    cut_data['totalOutputDuration'] = cumulative
    cut_data['totalOutputFrames'] = round(cumulative * FPS)

    return cut_data


def main():
    fix_mode = '--fix' in sys.argv

    print("=" * 60)
    print("字幕カバレッジ検証")
    print("=" * 60)

    # データ読み込み
    script_lines = load_script()
    subtitles = load_subtitles()
    cut_data = load_cut_segments()

    print(f"台本行数: {len(script_lines)}")
    print(f"字幕数: {len(subtitles)}")
    print(f"カットセグメント数: {len(cut_data['segments'])}")

    # 欠落セクション検出
    print(f"\n--- 欠落セクション検出 ---")
    missing_sections = find_missing_sections(script_lines, subtitles)

    if not missing_sections:
        print("OK: 欠落なし")
        return

    print(f"欠落セクション: {len(missing_sections)}件")

    fixes_needed = []

    for idx, section in enumerate(missing_sections):
        print(f"\n  [{idx+1}] {len(section)}行欠落:")
        for item in section[:5]:
            print(f"      L{item['line_idx']+1}: \"{item['text']}\"")
        if len(section) > 5:
            print(f"      ... (他{len(section)-5}行)")

        # 前後の字幕コンテキストを取得
        before_sub, after_sub = find_subtitle_context(
            subtitles, script_lines, section
        )

        if before_sub:
            print(f"    前: \"{before_sub['text']}\" (frame {before_sub['endFrame']})")
        if after_sub:
            print(f"    後: \"{after_sub['text']}\" (frame {after_sub['startFrame']})")

        # cut_segmentsのギャップを特定
        gap_info = find_cut_gap(cut_data, before_sub, after_sub)

        if gap_info:
            print(f"    原因: ジェットカットでsource {gap_info['gap_start']:.1f}s-{gap_info['gap_end']:.1f}s ({gap_info['gap_duration']:.1f}s) が削除")
            fixes_needed.append(gap_info)
        else:
            print(f"    原因: cut_segmentsのギャップに該当なし（別の原因の可能性）")

    if not fixes_needed:
        print("\n自動修復可能なギャップなし。手動確認が必要です。")
        return

    print(f"\n--- 修復対象: {len(fixes_needed)}件 ---")

    if not fix_mode:
        print("\n修復するには --fix オプションを付けて再実行してください:")
        print(f"  python scripts/verify_subtitle_coverage.py --fix")
        return

    # 修復実行
    print("\n--- 修復実行 ---")

    # ギャップを逆順で追加（インデックスがずれないように）
    fixes_needed.sort(key=lambda x: x['insert_after_idx'], reverse=True)

    for gap_info in fixes_needed:
        cut_data = fix_cut_segments(cut_data, gap_info)
        print(f"  復元: source {gap_info['gap_start']:.1f}s-{gap_info['gap_end']:.1f}s ({gap_info['gap_duration']:.1f}s)")

    # cut_segments.json を保存
    with open(BASE / 'src/cuts/cut_segments.json', 'w') as f:
        json.dump(cut_data, f, indent=2)

    print(f"\n  cut_segments.json 更新完了")
    print(f"  新しい総フレーム数: {cut_data['totalOutputFrames']}")

    # 字幕再生成
    print("\n--- 字幕再生成 ---")
    import subprocess
    result = subprocess.run(
        ['python3', str(BASE / 'scripts/generate_subtitles_output_aligned.py')],
        capture_output=True, text=True
    )
    if result.returncode == 0:
        print("  字幕再生成完了")
    else:
        print(f"  エラー: {result.stderr[:200]}")
        return

    # 再検証
    print("\n--- 再検証 ---")
    subtitles = load_subtitles()
    missing_after = find_missing_sections(script_lines, subtitles)
    if not missing_after:
        print("OK: 全セクション復元完了")
    else:
        print(f"まだ{len(missing_after)}件の欠落あり（手動確認が必要）")

    print("\n完了！")


if __name__ == '__main__':
    main()
