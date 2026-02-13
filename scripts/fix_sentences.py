#!/usr/bin/env python3
"""
sentences.json の誤変換を修正
"""
import json
import sys

def fix_sentences(input_file):
    """
    誤変換を修正
    """
    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)

    sentences = data['sentences']
    fixed_count = 0

    # 修正リスト
    fixes = {
        2: {
            'text': '時間とお金が溶けるAI副業5選',
            'reason': '解ける→溶ける、5000→5選'
        },
        8: {
            'text': '時間もお金も溶ける',
            'reason': '解ける→溶ける'
        },
        9: {
            'text': 'マジで溶けます',
            'reason': '解けます→溶けます'
        },
        22: {
            'text': 'とりあえず再生が取れる動画を撮る',
            'reason': '撮れる→取れる'
        },
        39: {
            'text': '地雷の見分け方を',
            'reason': '時代→地雷'
        },
        44: {
            'text': '瞬間にあなたの時間とお金が消えていきます',
            'reason': '半年→時間'
        },
        64: {
            'text': '今日の内容は知らないままにするとやばいですよ',
            'reason': 'いいですよ→やばいですよ'
        }
    }

    # 修正適用
    for sentence in sentences:
        sid = sentence['id']
        if sid in fixes:
            old_text = sentence['text']
            sentence['text'] = fixes[sid]['text']
            print(f"✓ id {sid}: {old_text}")
            print(f"  → {sentence['text']}")
            print(f"  理由: {fixes[sid]['reason']}\n")
            fixed_count += 1

    # 重複削除（id 29, 31を削除）
    # id 28-29が重複、id 30-31が重複
    # 実際にはid 28-31をチェックして重複を削除

    # まず重複を確認
    duplicates = []
    for i in range(len(sentences) - 1):
        if sentences[i]['text'] == sentences[i + 1]['text']:
            duplicates.append(sentences[i + 1]['id'])
            print(f"⚠️  重複検出: id {sentences[i]['id']} と id {sentences[i + 1]['id']}")

    # 重複を削除（id指定）
    if duplicates:
        sentences[:] = [s for s in sentences if s['id'] not in duplicates]
        print(f"\n削除した重複: {duplicates}\n")
        fixed_count += len(duplicates)

    # 空の文を削除
    empty_sentences = [s for s in sentences if not s['text'].strip()]
    if empty_sentences:
        for s in empty_sentences:
            print(f"⚠️  空の文を削除: id {s['id']}")
        sentences[:] = [s for s in sentences if s['text'].strip()]
        fixed_count += len(empty_sentences)

    # IDを振り直し
    for i, sentence in enumerate(sentences, start=1):
        sentence['id'] = i

    # sentence_countを更新
    data['sentence_count'] = len(sentences)

    # 保存
    with open(input_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return fixed_count

if __name__ == "__main__":
    if len(sys.argv) < 2:
        input_file = "public/main-video.sentences.json"
    else:
        input_file = sys.argv[1]

    print("=" * 60)
    print("Sentence Editor - 誤変換修正")
    print("=" * 60 + "\n")

    fixed = fix_sentences(input_file)

    print("=" * 60)
    print(f"✅ 修正完了: {fixed} 箇所")
    print(f"   ファイル: {input_file}")
    print("=" * 60)
