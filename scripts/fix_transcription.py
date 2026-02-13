import json
import sys

# 修正マップ
replacements = {
    "解ける": "溶ける",
    "5000": "5選",
    "AI副業5000": "AI副業5選",
    "時間とお金が解ける": "時間とお金が溶ける",
    "マジで解けます": "マジで溶けます",
}

def fix_text(text):
    """テキストを修正"""
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text

def main():
    if len(sys.argv) < 2:
        print("Usage: python fix_transcription.py <sentences.json>")
        sys.exit(1)
    
    input_file = sys.argv[1]
    
    # JSONを読み込み
    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # 各文を修正
    for sentence in data['sentences']:
        sentence['text'] = fix_text(sentence['text'])
    
    # 保存
    with open(input_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    print(f"✅ Fixed: {input_file}")

if __name__ == '__main__':
    main()
