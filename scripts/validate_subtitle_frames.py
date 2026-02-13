#!/usr/bin/env python3
"""
字幕フレーム検証スクリプト

synced.jsonの秒数とsubtitleData.tsのフレーム数が一致しているか検証する。
不一致の場合は自動修正オプションあり。

使い方:
    python scripts/validate_subtitle_frames.py          # 検証のみ
    python scripts/validate_subtitle_frames.py --fix    # 不一致を修正
"""

import json
import re
import argparse
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent
SYNCED_PATH = BASE_DIR / "transcripts" / "main-video-cut.synced.json"
SUBTITLE_TS_PATH = BASE_DIR / "src" / "Subtitles" / "subtitleData.ts"
SETTINGS_PATH = BASE_DIR / "settings.json"


def load_fps():
    """settings.jsonからFPSを読み込み"""
    if SETTINGS_PATH.exists():
        with open(SETTINGS_PATH, 'r', encoding='utf-8') as f:
            settings = json.load(f)
            return settings.get('fps', 60)
    print("警告: settings.json が見つかりません。デフォルト FPS=60 を使用します。")
    return 60


def load_synced_json():
    """synced.jsonを読み込み"""
    if not SYNCED_PATH.exists():
        print(f"エラー: {SYNCED_PATH} が見つかりません。")
        return None

    with open(SYNCED_PATH, 'r', encoding='utf-8') as f:
        return json.load(f)


def parse_subtitle_ts():
    """subtitleData.tsからフレーム情報を抽出"""
    if not SUBTITLE_TS_PATH.exists():
        print(f"エラー: {SUBTITLE_TS_PATH} が見つかりません。")
        return None

    with open(SUBTITLE_TS_PATH, 'r', encoding='utf-8') as f:
        content = f.read()

    # パターン: startFrame: 123, endFrame: 456
    pattern = r"id:\s*['\"]?s?(\d+)['\"]?,.*?startFrame:\s*(\d+),\s*endFrame:\s*(\d+)"
    matches = re.findall(pattern, content, re.DOTALL)

    subtitles = []
    for m in matches:
        subtitles.append({
            'id': int(m[0]),
            'startFrame': int(m[1]),
            'endFrame': int(m[2])
        })

    return subtitles


def validate(fps, synced_data, subtitle_frames, tolerance=3):
    """フレーム計算を検証

    Args:
        fps: フレームレート
        synced_data: synced.jsonのデータ
        subtitle_frames: subtitleData.tsから抽出したフレーム情報
        tolerance: 許容フレーム差（デフォルト: 3フレーム）

    Returns:
        (is_valid, errors): 検証結果と不一致リスト
    """
    errors = []
    sentences = synced_data.get('sentences', [])

    if len(sentences) != len(subtitle_frames):
        print(f"警告: 文数が一致しません (synced: {len(sentences)}, subtitle: {len(subtitle_frames)})")

    for i, sent in enumerate(sentences):
        if i >= len(subtitle_frames):
            break

        expected_start = round(sent['start'] * fps)
        expected_end = round(sent['end'] * fps)
        actual = subtitle_frames[i]

        start_diff = abs(expected_start - actual['startFrame'])
        end_diff = abs(expected_end - actual['endFrame'])

        if start_diff > tolerance or end_diff > tolerance:
            errors.append({
                'id': sent['id'],
                'text': sent['text'][:20],
                'expected_start': expected_start,
                'actual_start': actual['startFrame'],
                'expected_end': expected_end,
                'actual_end': actual['endFrame'],
                'start_diff': start_diff,
                'end_diff': end_diff
            })

    return len(errors) == 0, errors


def fix_subtitle_ts(fps, synced_data):
    """subtitleData.tsを正しいフレーム数で再生成"""
    sentences = synced_data.get('sentences', [])

    lines = ["import { SubtitleSegment } from './types';", ""]
    lines.append(f"// Generated from synced.json")
    lines.append(f"// FPS: {fps}")
    lines.append(f"// Total segments: {len(sentences)}")
    lines.append("")
    lines.append("export const subtitleData: SubtitleSegment[] = [")

    for sent in sentences:
        start_frame = round(sent['start'] * fps)
        end_frame = round(sent['end'] * fps)
        text = sent['text'].replace("'", "\\'").replace('"', '\\"')

        lines.append(
            f"  {{ id: 's{sent['id']}', text: '{text}', "
            f"startFrame: {start_frame}, endFrame: {end_frame}, "
            f"style: 'normal' }},"
        )

    lines.append("];")
    lines.append("")

    with open(SUBTITLE_TS_PATH, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    print(f"✅ {SUBTITLE_TS_PATH} を修正しました。")


def main():
    parser = argparse.ArgumentParser(description="字幕フレーム検証")
    parser.add_argument("--fix", action="store_true", help="不一致を自動修正")
    parser.add_argument("--tolerance", type=int, default=3, help="許容フレーム差")
    args = parser.parse_args()

    print("=" * 60)
    print("字幕フレーム検証")
    print("=" * 60)

    fps = load_fps()
    print(f"FPS: {fps}")

    synced_data = load_synced_json()
    if not synced_data:
        return 1

    subtitle_frames = parse_subtitle_ts()
    if not subtitle_frames:
        return 1

    print(f"synced.json: {len(synced_data.get('sentences', []))} 文")
    print(f"subtitleData.ts: {len(subtitle_frames)} 文")

    is_valid, errors = validate(fps, synced_data, subtitle_frames, args.tolerance)

    if is_valid:
        print("\n✅ 検証OK: すべてのフレーム計算が正しいです。")
        return 0
    else:
        print(f"\n❌ 検証NG: {len(errors)} 件の不一致を検出")
        print("\n不一致の例（最初の5件）:")
        for e in errors[:5]:
            print(f"  ID {e['id']}: '{e['text']}...'")
            print(f"    start: 期待={e['expected_start']}, 実際={e['actual_start']} (差: {e['start_diff']})")
            print(f"    end:   期待={e['expected_end']}, 実際={e['actual_end']} (差: {e['end_diff']})")

        if args.fix:
            print("\n修正を実行中...")
            fix_subtitle_ts(fps, synced_data)
            return 0
        else:
            print("\n--fix オプションで自動修正できます。")
            return 1


if __name__ == '__main__':
    import sys
    sys.exit(main())
