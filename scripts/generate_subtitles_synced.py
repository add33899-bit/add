#!/usr/bin/env python3
"""
台本テキストとWhisperのワードタイムスタンプを組み合わせて
完璧な字幕データを生成するスクリプト

ハイブリッド方式:
- テキスト: 台本（正確な日本語）
- タイミング: Whisper（正確な発話時間）
"""

import json
import re
import sys
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional
from difflib import SequenceMatcher

# プロジェクトルート
PROJECT_ROOT = Path(__file__).parent.parent
WHISPER_FILE = PROJECT_ROOT / "transcripts" / "main-video-cut-audio.json"
SCRIPT_FILE = PROJECT_ROOT / "public" / "script.txt"
OUTPUT_FILE = PROJECT_ROOT / "transcripts" / "main-video-cut-audio.sentences.json"

# 品質基準
MIN_DISPLAY_TIME = 0.3  # 秒
MAX_DISPLAY_TIME = 2.5  # 秒
SUBTITLE_GAP = 0.1  # 字幕間の最小間隔
MAX_CHARS_PER_LINE = 16  # 1行の最大文字数

# 正規化マップ（リスト形式で順序を保証）
NORMALIZE_MAP = [
    # 複数文字のパターン（先に適用）
    ('キャンバー', 'canva'),
    ('キャンバ', 'canva'),
    ('キャンヴァ', 'canva'),
    ('チャットgpt', 'chatgpt'),
    ('ココナラ', 'ここなら'),
    ('こことなら', 'ここなら'),

    # 誤認識パターン
    ('福井龍馬', '福井亮真'),  # Whisper誤認識
    ('速勤', 'そっきん'),
    ('即金', 'そっきん'),

    # 数字パターン
    ('一つ目', '1つめ'),
    ('二つ目', '2つめ'),
    ('1つ目', '1つめ'),
    ('2つ目', '2つめ'),

    # 単一文字
    ('sns', 'sns'),
    ('ai', 'ai'),
]


def normalize(text: str) -> str:
    """テキストを正規化して比較可能にする"""
    result = text.lower()
    # 記号・スペース除去
    result = re.sub(r'[「」『』【】（）()、。！？!?.,\s　]', '', result)
    # 誤認識を正規化（長いパターンから順に適用）
    for wrong, correct in NORMALIZE_MAP:
        result = result.replace(wrong.lower(), correct)
    return result


def load_whisper(file_path: Path) -> Dict[str, Any]:
    """Whisperデータを読み込む"""
    with open(file_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_script(file_path: Path) -> List[str]:
    """台本を読み込む（空行は保持）"""
    with open(file_path, 'r', encoding='utf-8') as f:
        lines = f.read().split('\n')
    # 最後の空行を削除
    while lines and lines[-1] == '':
        lines.pop()
    return lines


def get_all_words(segments: List[Dict]) -> List[Dict[str, Any]]:
    """すべてのセグメントからワード情報を抽出"""
    words = []
    for segment in segments:
        if 'words' in segment:
            words.extend(segment['words'])
    return words


def match_line_to_words(line_text: str, words: List[Dict], search_start: int = 0) -> Tuple[Optional[int], Optional[int]]:
    """
    台本行をWhisperワードにマッチさせ、開始・終了ワード位置を返す

    Returns:
        (開始ワード位置, 終了ワード位置) またはマッチ失敗時は (None, None)
    """
    if not line_text.strip():
        return None, None

    norm_line = normalize(line_text)
    if not norm_line:
        return None, None

    # 検索範囲（200文字 = 約6-7秒分）
    search_range = 200
    search_end = min(search_start + search_range, len(words))

    best_match_idx = None
    best_match_ratio = 0
    best_end_idx = None

    # 複数のワード組み合わせでマッチを試みる
    for i in range(search_start, search_end):
        for j in range(i + 1, min(i + 30, search_end + 1)):  # 最大30ワード
            combined = ''.join(w.get('word', '') for w in words[i:j])
            norm_combined = normalize(combined)

            # テキストマッチの比率を計算
            ratio = SequenceMatcher(None, norm_line, norm_combined).ratio()

            # 最小マッチ率（短い行は40%、それ以外は50%）
            min_ratio = 0.4 if len(norm_line) <= 4 else 0.5

            if ratio > best_match_ratio and ratio >= min_ratio:
                best_match_ratio = ratio
                best_match_idx = i
                best_end_idx = j - 1

    if best_match_idx is not None:
        return best_match_idx, best_end_idx
    return None, None


def generate_sentences(script_lines: List[str], whisper_data: Dict) -> List[Dict[str, Any]]:
    """台本行ごとに字幕を生成"""
    words = get_all_words(whisper_data['segments'])
    sentences = []
    sentence_id = 1

    # マッチング統計
    matched_count = 0
    unmatched_lines = []

    word_idx = 0

    for line_num, line_text in enumerate(script_lines):
        # 空行はスキップ
        if not line_text.strip():
            continue

        # マッチを試みる
        start_word_idx, end_word_idx = match_line_to_words(line_text, words, word_idx)

        if start_word_idx is not None and end_word_idx is not None:
            # マッチ成功
            matched_count += 1
            start_time = words[start_word_idx]['start']
            end_time = words[end_word_idx]['end']

            # 最小・最大表示時間を適用
            duration = end_time - start_time
            if duration < MIN_DISPLAY_TIME:
                end_time = start_time + MIN_DISPLAY_TIME
            elif duration > MAX_DISPLAY_TIME:
                end_time = start_time + MAX_DISPLAY_TIME

            word_idx = end_word_idx + 1
        else:
            # マッチ失敗：推定時間を使用
            unmatched_lines.append((line_num, line_text))

            # 日本語平均発話速度: 約8文字/秒
            duration = len(line_text) / 8
            duration = max(MIN_DISPLAY_TIME, min(duration, MAX_DISPLAY_TIME))

            # 前の字幕の終了時間から推定
            if sentences:
                start_time = sentences[-1]['end'] + SUBTITLE_GAP
            else:
                start_time = 0
            end_time = start_time + duration

        # 長い字幕を分割
        text_parts = split_long_subtitle(line_text)

        if len(text_parts) == 1:
            # 分割不要
            sentences.append({
                'id': sentence_id,
                'text': line_text,
                'start': start_time,
                'end': end_time,
                'words': list(range(start_word_idx if start_word_idx is not None else 0,
                                   end_word_idx + 1 if end_word_idx is not None else 1))
            })
            sentence_id += 1
        else:
            # 分割した各部分に時間を配分
            total_chars = len(line_text)
            t = start_time
            for part in text_parts:
                char_ratio = len(part) / total_chars
                part_duration = (end_time - start_time) * char_ratio
                part_end = t + part_duration

                sentences.append({
                    'id': sentence_id,
                    'text': part,
                    'start': t,
                    'end': part_end,
                    'words': []
                })
                sentence_id += 1
                t = part_end + SUBTITLE_GAP

    # 統計を出力
    total_lines = sum(1 for line in script_lines if line.strip())
    print(f"\n字幕生成完了:")
    print(f"  マッチした行: {matched_count}/{total_lines} ({100*matched_count/total_lines:.1f}%)")
    print(f"  マッチしなかった行: {len(unmatched_lines)}")
    if unmatched_lines:
        print(f"  (例: {unmatched_lines[0][1][:30]}...)")
    print(f"  生成字幕数: {sentence_id - 1}")

    # ギャップを確認
    gap_count = 0
    for i in range(len(sentences) - 1):
        gap = sentences[i + 1]['start'] - sentences[i]['end']
        if gap >= 0.1:
            gap_count += 1
    print(f"  0.1秒以上のギャップ: {gap_count}個")

    return sentences


def split_long_subtitle(text: str) -> List[str]:
    """長い字幕を分割（16文字以内に）"""
    if len(text) <= MAX_CHARS_PER_LINE:
        return [text]

    # 見出しの短縮
    if text.startswith('【') and text.endswith('】'):
        # 見出しは特別な処理は不要（通常の分割を適用）
        pass

    # 分割ポイント（優先順位順）
    # 1. 句読点
    # 2. 助詞
    # 3. 中央

    # 句読点で分割を試みる
    for punct in ['。', '、', '！', '？']:
        if punct in text:
            parts = text.split(punct)
            # 句読点を最後に再付加
            result = []
            for i, part in enumerate(parts[:-1]):
                result.append(part + punct)
            result.append(parts[-1])

            # 各部分が16文字以内か確認
            valid = True
            for part in result:
                if part and len(part) > MAX_CHARS_PER_LINE:
                    valid = False
                    break
            if valid and len(result) > 1:
                return [p for p in result if p]

    # 助詞で分割を試みる
    particles = ['を', 'は', 'が', 'に', 'で', 'と', 'も', 'の', 'て', 'から']
    for particle in particles:
        if particle in text:
            parts = text.split(particle)
            result = [parts[0] + particle] + parts[1:]

            valid = True
            for part in result:
                if part and len(part) > MAX_CHARS_PER_LINE:
                    valid = False
                    break
            if valid and len(result) > 1:
                return [p for p in result if p]

    # 中央で分割（最後の手段）
    mid = len(text) // 2
    # 空白やスペースの直後で分割を探す
    for i in range(max(0, mid - 5), min(len(text), mid + 5)):
        if i < len(text) - 1:
            return [text[:i], text[i:]]

    # 分割不可能な場合はそのまま
    return [text]


def fill_gaps(sentences: List[Dict]) -> List[Dict]:
    """字幕間のギャップを埋める（隙間が大きい場合）"""
    for i in range(len(sentences) - 1):
        gap = sentences[i + 1]['start'] - sentences[i]['end']

        # ギャップが0.1秒未満の場合、わずかに短縮して空間を確保
        if 0 < gap < SUBTITLE_GAP:
            # 次の字幕の開始を遅延させる
            shortfall = SUBTITLE_GAP - gap
            sentences[i + 1]['start'] += shortfall
            sentences[i + 1]['end'] += shortfall

    return sentences


def main():
    """メイン処理"""
    print("字幕同期修正を開始します...")
    print(f"Whisperファイル: {WHISPER_FILE}")
    print(f"台本ファイル: {SCRIPT_FILE}")

    # ファイルの存在確認
    if not WHISPER_FILE.exists():
        print(f"エラー: {WHISPER_FILE} が見つかりません")
        sys.exit(1)
    if not SCRIPT_FILE.exists():
        print(f"エラー: {SCRIPT_FILE} が見つかりません")
        sys.exit(1)

    # データを読み込む
    print("\nデータを読み込み中...")
    whisper_data = load_whisper(WHISPER_FILE)
    script_lines = load_script(SCRIPT_FILE)

    print(f"台本行数: {len(script_lines)} (空行含む)")
    print(f"実行テキスト行数: {sum(1 for line in script_lines if line.strip())}")
    print(f"Whisperセグメント数: {len(whisper_data['segments'])}")
    words = get_all_words(whisper_data['segments'])
    print(f"Whisperワード数: {len(words)}")
    print(f"動画時間: {whisper_data['duration']:.1f}秒")

    # 字幕を生成
    print("\n字幕を生成中...")
    sentences = generate_sentences(script_lines, whisper_data)

    # ギャップを埋める
    print("\nギャップを整備中...")
    sentences = fill_gaps(sentences)

    # 出力データを作成
    output_data = {
        'language': 'japanese',
        'duration': whisper_data['duration'],
        'sentence_count': len(sentences),
        'sentences': sentences
    }

    # 保存
    print(f"\n結果を保存中: {OUTPUT_FILE}")
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    print(f"✓ 完了: {len(sentences)}個の字幕を生成しました")

    # カバー率を計算
    if sentences:
        start_time = sentences[0]['start']
        end_time = sentences[-1]['end']
        coverage = (end_time - start_time) / whisper_data['duration'] * 100
        print(f"\nカバー率: {coverage:.1f}% ({start_time:.1f}秒 - {end_time:.1f}秒)")

    # 長すぎる字幕を確認
    long_subtitles = [s for s in sentences if len(s['text']) > MAX_CHARS_PER_LINE]
    if long_subtitles:
        print(f"\n⚠ 警告: 16文字超の字幕が{len(long_subtitles)}個あります")
        for s in long_subtitles[:3]:
            print(f"  ID {s['id']}: {s['text']}")
    else:
        print(f"\n✓ すべての字幕が16文字以内です")

    return OUTPUT_FILE


if __name__ == '__main__':
    output_file = main()
