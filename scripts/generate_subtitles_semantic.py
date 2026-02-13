#!/usr/bin/env python3
"""
意味的マッチング（Semantic Mapping）による字幕生成

処理ロジック:
1. Whisperで音声認識 → タイムスタンプ付きテキスト取得
2. script.txtの各行とWhisperテキストを意味的に照合
3. マッチした箇所のみテキストを台本で置換
4. アドリブ（えー、あー等）は除外または認識結果のまま
5. 台本の改行位置でセグメント分割
"""

import json
import re
from pathlib import Path
from difflib import SequenceMatcher
import unicodedata

# 設定
FPS = 30
WHISPER_JSON = Path("temp_whisper/master_cut.json")
SCRIPT_FILE = Path("public/script.txt")
OUTPUT_TS = Path("src/Subtitles/subtitleData.ts")
OUTPUT_JSON = Path("src/subtitles/subtitles.json")

# 類似度閾値
SIMILARITY_THRESHOLD = 0.4

def load_whisper_segments():
    """WhisperのJSONからセグメントを読み込む"""
    with open(WHISPER_JSON, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get('segments', [])

def load_script():
    """台本を読み込み、空行を除いて各行を保持"""
    with open(SCRIPT_FILE, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    return [line.strip() for line in lines if line.strip()]

def normalize_text(text):
    """テキストを正規化（比較用）"""
    # 全角→半角、ひらがな→カタカナなどの正規化
    text = unicodedata.normalize('NFKC', text)
    # 句読点・記号を除去
    text = re.sub(r'[、。！？「」『』【】（）\s　]', '', text)
    # 小文字化
    text = text.lower()
    return text

def calculate_similarity(text1, text2):
    """2つのテキストの類似度を計算"""
    norm1 = normalize_text(text1)
    norm2 = normalize_text(text2)

    if not norm1 or not norm2:
        return 0.0

    # SequenceMatcherで類似度計算
    return SequenceMatcher(None, norm1, norm2).ratio()

def is_filler(text):
    """フィラー（アドリブ）かどうか判定"""
    fillers = ['えー', 'えーと', 'あー', 'あのー', 'まあ', 'んー', 'うーん', 'ええと']
    norm = normalize_text(text)

    # 短すぎるテキスト
    if len(norm) <= 2:
        return True

    # フィラーパターン
    for filler in fillers:
        if normalize_text(filler) == norm:
            return True

    return False

def find_best_match(whisper_text, script_lines, used_indices, window_size=10):
    """
    Whisperテキストに最もマッチする台本行を探す
    window_size: 検索範囲（前後の行数）
    """
    best_idx = -1
    best_score = 0
    best_combined = []

    # 未使用の行の中から最小インデックスを基準に探索
    min_unused = min([i for i in range(len(script_lines)) if i not in used_indices], default=0)

    # 検索範囲を設定
    search_start = max(0, min_unused - 2)
    search_end = min(len(script_lines), min_unused + window_size)

    for i in range(search_start, search_end):
        if i in used_indices:
            continue

        line = script_lines[i]
        score = calculate_similarity(whisper_text, line)

        if score > best_score:
            best_score = score
            best_idx = i
            best_combined = [i]

        # 連続する2-3行を結合してマッチを試みる
        for j in range(i + 1, min(i + 4, search_end)):
            if j in used_indices:
                break
            combined_text = ''.join(script_lines[i:j+1])
            combined_score = calculate_similarity(whisper_text, combined_text)

            if combined_score > best_score:
                best_score = combined_score
                best_idx = i
                best_combined = list(range(i, j + 1))

    return best_idx, best_score, best_combined

def process_line_style(text):
    """行からスタイルを判定し、表示テキストを返す"""
    # 【】で囲まれた行 → emphasis、記号削除
    bracket_match = re.match(r'^【(.+?)】$', text)
    if bracket_match:
        return bracket_match.group(1), 'emphasis'

    # 【】を含む行
    if '【' in text and '】' in text:
        display_text = re.sub(r'【(.+?)】', r'\1', text)
        return display_text, 'emphasis'

    # ティア発表
    if re.search(r'[AaBbCcDdEeSs]ティア', text) or \
       re.search(r'(エー|ビー|シー|ディー|イー|エス)ティア', text):
        return text, 'gold'

    return text, 'normal'

def split_segment_by_lines(whisper_seg, script_lines):
    """
    Whisperセグメントを台本の行数に応じて時間分割
    """
    if len(script_lines) == 1:
        text, style = process_line_style(script_lines[0])
        return [{
            'text': text,
            'start': whisper_seg['start'],
            'end': whisper_seg['end'],
            'style': style
        }]

    # 複数行の場合、時間を均等分割
    total_duration = whisper_seg['end'] - whisper_seg['start']
    duration_per_line = total_duration / len(script_lines)

    result = []
    for i, line in enumerate(script_lines):
        text, style = process_line_style(line)
        start = whisper_seg['start'] + (i * duration_per_line)
        end = whisper_seg['start'] + ((i + 1) * duration_per_line)

        result.append({
            'text': text,
            'start': start,
            'end': end,
            'style': style
        })

    return result

def semantic_mapping(whisper_segments, script_lines):
    """意味的マッチングを実行"""

    result = []
    used_script_indices = set()

    print(f"\n--- 意味的マッチング開始 ---")
    print(f"Whisperセグメント: {len(whisper_segments)}")
    print(f"台本行数: {len(script_lines)}")

    matched_count = 0
    filler_count = 0
    unmatched_count = 0

    for w_idx, w_seg in enumerate(whisper_segments):
        whisper_text = w_seg.get('text', '').strip()

        # フィラー判定
        if is_filler(whisper_text):
            filler_count += 1
            continue

        # 最適な台本行を探す
        best_idx, best_score, combined_indices = find_best_match(
            whisper_text, script_lines, used_script_indices
        )

        if best_score >= SIMILARITY_THRESHOLD and best_idx >= 0:
            # マッチ成功
            matched_lines = [script_lines[i] for i in combined_indices]

            # セグメントを分割
            split_segs = split_segment_by_lines(w_seg, matched_lines)
            result.extend(split_segs)

            # 使用済みとしてマーク
            used_script_indices.update(combined_indices)
            matched_count += 1

            if w_idx < 10 or w_idx % 20 == 0:
                print(f"  [{w_idx:3d}] Match({best_score:.2f}): '{whisper_text[:30]}' → '{matched_lines[0][:30]}'")
        else:
            # マッチ失敗 - Whisperテキストをそのまま使用するか、スキップ
            unmatched_count += 1
            if len(whisper_text) > 3:  # 短すぎるものはスキップ
                result.append({
                    'text': whisper_text,
                    'start': w_seg['start'],
                    'end': w_seg['end'],
                    'style': 'normal'
                })
                if w_idx < 10 or w_idx % 20 == 0:
                    print(f"  [{w_idx:3d}] NoMatch({best_score:.2f}): '{whisper_text[:40]}'")

    print(f"\n--- マッチング結果 ---")
    print(f"マッチ成功: {matched_count}")
    print(f"フィラー除外: {filler_count}")
    print(f"マッチ失敗: {unmatched_count}")
    print(f"台本カバー率: {len(used_script_indices)}/{len(script_lines)} ({100*len(used_script_indices)/len(script_lines):.1f}%)")

    # 未使用の台本行を報告
    unused = [i for i in range(len(script_lines)) if i not in used_script_indices]
    if unused:
        print(f"\n未マッチの台本行 (最初の10件):")
        for i in unused[:10]:
            print(f"  [{i+1}] {script_lines[i][:40]}")

    return result, used_script_indices

def fill_gaps(result, script_lines, used_indices):
    """
    未使用の台本行を適切な位置に挿入
    """
    unused = sorted([i for i in range(len(script_lines)) if i not in used_indices])

    if not unused:
        return result

    print(f"\n--- 未使用行の補完 ({len(unused)}行) ---")

    # 結果をタイムスタンプでソート
    result = sorted(result, key=lambda x: x['start'])

    # 未使用行を挿入
    for idx in unused:
        line = script_lines[idx]
        text, style = process_line_style(line)

        # 前後の台本行から時間を推定
        prev_time = 0
        next_time = result[-1]['end'] if result else 1000

        # 前の使用済み行を探す
        for i in range(idx - 1, -1, -1):
            if i in used_indices:
                # その行に対応するセグメントを探す
                for seg in result:
                    if seg['text'] == process_line_style(script_lines[i])[0]:
                        prev_time = seg['end']
                        break
                break

        # 後の使用済み行を探す
        for i in range(idx + 1, len(script_lines)):
            if i in used_indices:
                for seg in result:
                    if seg['text'] == process_line_style(script_lines[i])[0]:
                        next_time = seg['start']
                        break
                break

        # 時間を挿入
        gap = next_time - prev_time
        if gap > 0.5:  # 0.5秒以上のギャップがある場合
            mid_time = prev_time + (gap / 2)
            duration = min(gap / 2, 2.0)  # 最大2秒

            result.append({
                'text': text,
                'start': mid_time - duration / 2,
                'end': mid_time + duration / 2,
                'style': style
            })
            print(f"  補完: [{idx+1}] {text[:30]}... @ {mid_time:.2f}s")

    return sorted(result, key=lambda x: x['start'])

def generate_output(segments):
    """最終出力を生成"""

    # タイムスタンプでソート
    segments = sorted(segments, key=lambda x: x['start'])

    # フレーム変換とID付与
    subtitles = []
    for i, seg in enumerate(segments):
        start_frame = int(seg['start'] * FPS)
        end_frame = int(seg['end'] * FPS)

        # 最低15フレーム保証
        if end_frame - start_frame < 15:
            end_frame = start_frame + 15

        subtitles.append({
            'id': str(i + 1),
            'text': seg['text'],
            'startFrame': start_frame,
            'endFrame': end_frame,
            'style': seg['style'],
            'highlight': [],
            'animation': 'fadeOnly'
        })

    return subtitles

def generate_typescript(subtitles):
    """TypeScript形式で出力"""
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
    print("意味的マッチング（Semantic Mapping）字幕生成")
    print("=" * 60)

    # Whisperセグメント読み込み
    print("\n[1] Whisper JSONを読み込み中...")
    whisper_segments = load_whisper_segments()
    print(f"  → {len(whisper_segments)}セグメント")

    # 台本読み込み
    print("\n[2] 台本を読み込み中...")
    script_lines = load_script()
    print(f"  → {len(script_lines)}行")

    # 意味的マッチング
    print("\n[3] 意味的マッチング実行中...")
    matched_segments, used_indices = semantic_mapping(whisper_segments, script_lines)

    # 未使用行の補完
    print("\n[4] 未使用行の補完中...")
    final_segments = fill_gaps(matched_segments, script_lines, used_indices)

    # 出力生成
    print("\n[5] 出力生成中...")
    subtitles = generate_output(final_segments)

    # スタイル統計
    style_counts = {}
    for sub in subtitles:
        style = sub['style']
        style_counts[style] = style_counts.get(style, 0) + 1

    # TypeScript出力
    OUTPUT_TS.parent.mkdir(parents=True, exist_ok=True)
    ts_content = generate_typescript(subtitles)
    with open(OUTPUT_TS, 'w', encoding='utf-8') as f:
        f.write(ts_content)
    print(f"  TypeScript: {OUTPUT_TS}")

    # JSON出力
    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
        json.dump(subtitles, f, ensure_ascii=False, indent=2)
    print(f"  JSON: {OUTPUT_JSON}")

    # 完了報告
    print("\n" + "=" * 60)
    print("完了レポート")
    print("=" * 60)
    print(f"生成セグメント数: {len(subtitles)}")
    print(f"最終フレーム: {subtitles[-1]['endFrame'] if subtitles else 0}")
    print(f"\nスタイル分布:")
    for style, count in sorted(style_counts.items()):
        print(f"  {style}: {count}")

    # サンプル出力
    print("\n最初の10セグメント:")
    for sub in subtitles[:10]:
        print(f"  [{sub['id']:>3}] {sub['startFrame']:>5}-{sub['endFrame']:>5} [{sub['style']:8}] {sub['text'][:35]}")

if __name__ == "__main__":
    main()
