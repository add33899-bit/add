#!/usr/bin/env python3
"""
台本クリーニング - 動画に合わせて台本を整理

1. Whisperの文字起こし結果を読み込み
2. script.txtと比較
3. 動画内で喋っていない行を削除
4. script_cleaned.txtとして保存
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

# フィラー（除外対象）
FILLERS = {'えー', 'えーと', 'あー', 'あのー', 'まあ', 'んー', 'うーん',
           'ええと', 'その', 'えっと', 'なんか', 'あの', 'こう', 'まぁ'}

def load_whisper_text():
    """Whisperの文字起こしテキストを読み込む"""
    with open(WHISPER_JSON, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = data.get('segments', [])
    full_text = ' '.join([seg.get('text', '').strip() for seg in segments])

    # セグメントごとのテキストも保持
    segment_texts = [seg.get('text', '').strip() for seg in segments]

    return full_text, segment_texts

def load_script():
    """台本を読み込む"""
    with open(SCRIPT_FILE, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    return [line.rstrip('\n') for line in lines]

def normalize_text(text):
    """比較用にテキストを正規化"""
    text = unicodedata.normalize('NFKC', text)
    text = text.lower()
    # 句読点・空白を除去
    text = re.sub(r'[、。！？「」『』【】（）\s　・,.!?]', '', text)
    # 表記ゆれを統一
    text = text.replace('副業', '複業')
    text = text.replace('ティア', 'てぃあ')
    return text

def remove_fillers(text):
    """フィラーを除去"""
    for filler in FILLERS:
        text = text.replace(filler, '')
    return text

def is_line_in_audio(script_line, whisper_text, whisper_normalized):
    """台本の行が音声に含まれているか判定"""

    if not script_line.strip():
        return True, 1.0, "空行"

    # 正規化
    line_norm = normalize_text(script_line)

    if not line_norm:
        return True, 1.0, "記号のみ"

    # 完全一致
    if line_norm in whisper_normalized:
        return True, 1.0, "完全一致"

    # 部分一致（80%以上の文字が含まれている）
    matched_chars = 0
    for char in line_norm:
        if char in whisper_normalized:
            matched_chars += 1

    match_ratio = matched_chars / len(line_norm) if line_norm else 0

    if match_ratio >= 0.7:
        return True, match_ratio, f"部分一致 {match_ratio:.0%}"

    # 連続部分文字列マッチング
    # 台本行の最初の5文字と最後の5文字がWhisperテキストに含まれているか
    if len(line_norm) >= 5:
        first_part = line_norm[:5]
        last_part = line_norm[-5:]

        if first_part in whisper_normalized or last_part in whisper_normalized:
            return True, 0.6, "部分文字列一致"

    # SequenceMatcherで類似度チェック
    # Whisperテキストの各部分と比較
    best_similarity = 0
    window_size = len(line_norm) + 10

    for i in range(0, len(whisper_normalized) - len(line_norm) + 1, 5):
        window = whisper_normalized[i:i + window_size]
        similarity = SequenceMatcher(None, line_norm, window).ratio()
        if similarity > best_similarity:
            best_similarity = similarity

    if best_similarity >= 0.5:
        return True, best_similarity, f"類似度 {best_similarity:.0%}"

    return False, best_similarity, f"不一致 (最高類似度 {best_similarity:.0%})"

def find_cut_sections(script_lines, whisper_text):
    """カットされたセクションを特定"""

    whisper_normalized = normalize_text(remove_fillers(whisper_text))

    results = []

    print(f"\n=== 台本行の検証 ({len(script_lines)}行) ===\n")

    kept_count = 0
    removed_count = 0

    for i, line in enumerate(script_lines):
        is_present, confidence, reason = is_line_in_audio(line, whisper_text, whisper_normalized)

        results.append({
            'line_num': i + 1,
            'text': line,
            'is_present': is_present,
            'confidence': confidence,
            'reason': reason
        })

        if is_present:
            kept_count += 1
        else:
            removed_count += 1
            # 削除される行を表示
            display_text = line[:50] + '...' if len(line) > 50 else line
            print(f"  削除候補 [{i+1:3d}]: {display_text}")
            print(f"            理由: {reason}")

    print(f"\n--- 検証結果 ---")
    print(f"維持: {kept_count}行")
    print(f"削除候補: {removed_count}行")

    return results

def create_cleaned_script(script_lines, results):
    """クリーニングされた台本を生成"""

    cleaned_lines = []

    for i, line in enumerate(script_lines):
        result = results[i]

        if result['is_present']:
            cleaned_lines.append(line)
        else:
            # 空行は維持（段落構造を保持）
            if not line.strip():
                cleaned_lines.append(line)

    return cleaned_lines

def main():
    print("=" * 60)
    print("台本クリーニング")
    print("=" * 60)

    # Whisperテキスト読み込み
    print("\n[1] Whisper文字起こし読み込み中...")
    whisper_text, whisper_segments = load_whisper_text()
    print(f"    文字数: {len(whisper_text)}")
    print(f"    セグメント数: {len(whisper_segments)}")

    # 台本読み込み
    print("\n[2] 台本読み込み中...")
    script_lines = load_script()
    non_empty_lines = [l for l in script_lines if l.strip()]
    print(f"    総行数: {len(script_lines)}")
    print(f"    非空行: {len(non_empty_lines)}")

    # Whisperテキストの先頭と末尾を表示
    print("\n[3] Whisper文字起こし内容（抜粋）:")
    print(f"    先頭: {whisper_text[:100]}...")
    print(f"    末尾: ...{whisper_text[-100:]}")

    # カットセクション特定
    print("\n[4] カットされた部分を特定中...")
    results = find_cut_sections(script_lines, whisper_text)

    # クリーニング実行
    print("\n[5] クリーニング実行中...")
    cleaned_lines = create_cleaned_script(script_lines, results)

    # 保存
    print(f"\n[6] 保存中: {OUTPUT_FILE}")
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        f.write('\n'.join(cleaned_lines))

    # レポート
    original_non_empty = len([l for l in script_lines if l.strip()])
    cleaned_non_empty = len([l for l in cleaned_lines if l.strip()])
    removed = original_non_empty - cleaned_non_empty

    print("\n" + "=" * 60)
    print("完了レポート")
    print("=" * 60)
    print(f"元の台本: {original_non_empty}行（非空行）")
    print(f"クリーニング後: {cleaned_non_empty}行")
    print(f"削除された行: {removed}行")
    print(f"\n出力ファイル: {OUTPUT_FILE}")

    # 削除された行の詳細
    if removed > 0:
        print(f"\n--- 削除された行の詳細 ---")
        for r in results:
            if not r['is_present'] and r['text'].strip():
                print(f"  [{r['line_num']:3d}] {r['text'][:60]}")

if __name__ == "__main__":
    main()
