#!/usr/bin/env python3
"""
台本クリーニング v2 - より精密な検出

改善点:
- 特殊文字（「」、→等）を含む行の処理を改善
- 読み仮名ベースのマッチングを追加
- 誤検出を減らす
"""

import json
import re
from pathlib import Path
from difflib import SequenceMatcher
import unicodedata

# 設定
WHISPER_JSON = Path("temp_whisper/master_cut.json")
SCRIPT_FILE = Path("public/script.txt")
OUTPUT_FILE = Path("public/script_cleaned.txt")

# 読み仮名の表記ゆれマッピング
READING_VARIATIONS = {
    '仕入れ': ['シール', 'しいれ', '仕入'],
    '出品': ['出品', 'しゅっぴん'],
    '発送': ['発想', 'はっそう'],
    '副業': ['複業', 'ふくぎょう'],
    'ティア': ['てぃあ', 'tier'],
}

def load_whisper_text():
    """Whisperの文字起こしテキストを読み込む"""
    with open(WHISPER_JSON, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = data.get('segments', [])
    full_text = ''.join([seg.get('text', '').strip() for seg in segments])
    return full_text

def load_script():
    """台本を読み込む"""
    with open(SCRIPT_FILE, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    return [line.rstrip('\n') for line in lines]

def normalize_text(text):
    """比較用にテキストを正規化"""
    text = unicodedata.normalize('NFKC', text)
    text = text.lower()
    # 句読点・空白・特殊記号を除去
    text = re.sub(r'[、。！？「」『』【】（）\s　・,.\-\→"\'\"→]', '', text)
    return text

def expand_with_variations(text):
    """表記ゆれを展開したバリエーションを生成"""
    variations = [text]

    for original, alternatives in READING_VARIATIONS.items():
        new_variations = []
        for var in variations:
            if original in var:
                for alt in alternatives:
                    new_variations.append(var.replace(original, alt))
        variations.extend(new_variations)

    return list(set(variations))

def is_line_in_audio(script_line, whisper_text, whisper_normalized):
    """台本の行が音声に含まれているか判定（改善版）"""

    if not script_line.strip():
        return True, 1.0, "空行"

    # 正規化
    line_norm = normalize_text(script_line)

    if not line_norm or len(line_norm) <= 1:
        return True, 1.0, "記号のみ"

    # 表記ゆれを展開
    variations = expand_with_variations(line_norm)

    # いずれかのバリエーションが含まれているか
    for var in variations:
        if var in whisper_normalized:
            return True, 1.0, "完全一致（バリエーション含む）"

    # キーワード抽出（漢字・カタカナ3文字以上）
    keywords = re.findall(r'[一-龯ァ-ヴー]{2,}', line_norm)

    if keywords:
        matched_keywords = 0
        for kw in keywords:
            # キーワードの表記ゆれも考慮
            kw_variations = expand_with_variations(kw)
            for kw_var in kw_variations:
                if kw_var in whisper_normalized:
                    matched_keywords += 1
                    break

        keyword_ratio = matched_keywords / len(keywords) if keywords else 0
        if keyword_ratio >= 0.5:
            return True, keyword_ratio, f"キーワード一致 {matched_keywords}/{len(keywords)}"

    # 部分文字列マッチング（5文字以上の連続一致）
    for i in range(len(line_norm) - 4):
        substring = line_norm[i:i+5]
        if substring in whisper_normalized:
            return True, 0.7, f"部分文字列一致: {substring}"

    # 類似度チェック
    best_similarity = 0
    window_size = len(line_norm) * 2

    for i in range(0, max(1, len(whisper_normalized) - window_size + 1), 10):
        window = whisper_normalized[i:i + window_size]
        similarity = SequenceMatcher(None, line_norm, window).ratio()
        if similarity > best_similarity:
            best_similarity = similarity

    if best_similarity >= 0.4:
        return True, best_similarity, f"類似度 {best_similarity:.0%}"

    return False, best_similarity, f"不一致 (最高類似度 {best_similarity:.0%})"

def analyze_script(script_lines, whisper_text):
    """台本を分析してカットされた行を特定"""

    whisper_normalized = normalize_text(whisper_text)

    results = []
    cut_lines = []

    print(f"\n=== 台本分析 ===")
    print(f"Whisper文字数（正規化後）: {len(whisper_normalized)}")

    for i, line in enumerate(script_lines):
        is_present, confidence, reason = is_line_in_audio(line, whisper_text, whisper_normalized)

        results.append({
            'line_num': i + 1,
            'text': line,
            'is_present': is_present,
            'confidence': confidence,
            'reason': reason
        })

        if not is_present and line.strip():
            cut_lines.append({
                'line_num': i + 1,
                'text': line,
                'reason': reason
            })

    return results, cut_lines

def main():
    print("=" * 60)
    print("台本クリーニング v2")
    print("=" * 60)

    # データ読み込み
    print("\n[1] データ読み込み中...")
    whisper_text = load_whisper_text()
    script_lines = load_script()

    print(f"    Whisper: {len(whisper_text)}文字")
    print(f"    台本: {len(script_lines)}行 (非空行: {len([l for l in script_lines if l.strip()])})")

    # 分析
    print("\n[2] 台本分析中...")
    results, cut_lines = analyze_script(script_lines, whisper_text)

    # 結果表示
    print(f"\n=== 分析結果 ===")
    print(f"カットされた可能性のある行: {len(cut_lines)}行")

    if cut_lines:
        print("\n--- カット候補 ---")
        for item in cut_lines:
            display = item['text'][:60] + '...' if len(item['text']) > 60 else item['text']
            print(f"  [{item['line_num']:3d}] {display}")
            print(f"         理由: {item['reason']}")

    # クリーニング実行
    print("\n[3] クリーニング実行中...")
    cleaned_lines = []
    for i, line in enumerate(script_lines):
        if results[i]['is_present']:
            cleaned_lines.append(line)
        elif not line.strip():
            # 空行は維持
            cleaned_lines.append(line)
        else:
            # カットされた行は除外
            print(f"    削除: [{i+1}] {line[:50]}")

    # 保存
    print(f"\n[4] 保存中: {OUTPUT_FILE}")
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        f.write('\n'.join(cleaned_lines))

    # レポート
    original_non_empty = len([l for l in script_lines if l.strip()])
    cleaned_non_empty = len([l for l in cleaned_lines if l.strip()])

    print("\n" + "=" * 60)
    print("完了レポート")
    print("=" * 60)
    print(f"元の台本: {original_non_empty}行")
    print(f"クリーニング後: {cleaned_non_empty}行")
    print(f"削除された行: {original_non_empty - cleaned_non_empty}行")
    print(f"\n出力: {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
