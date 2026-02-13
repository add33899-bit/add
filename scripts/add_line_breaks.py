import re

# 改行ルール: 15文字以上の字幕を2行に分割
def add_line_breaks(text):
    """長い字幕に改行を追加"""
    # 既に改行がある場合はそのまま
    if '\n' in text:
        return text
    
    # 15文字以下ならそのまま
    if len(text) <= 15:
        return text
    
    # 句読点や助詞で区切れる位置を探す
    break_points = ['、', '。', 'が', 'を', 'に', 'で', 'と', 'は', 'も', 'から', 'まで']
    
    # 中間あたりで区切る
    mid = len(text) // 2
    best_pos = mid
    min_diff = len(text)
    
    for i, char in enumerate(text):
        if char in break_points or (i > 0 and text[i-1] in break_points):
            diff = abs(i - mid)
            if diff < min_diff and 5 < i < len(text) - 5:
                min_diff = diff
                best_pos = i
    
    # 区切り文字の直後で改行
    if text[best_pos] in break_points:
        best_pos += 1
    
    return text[:best_pos] + '\n' + text[best_pos:]

# subtitleData.tsを読み込み
with open('src/Subtitles/subtitleData.ts', 'r', encoding='utf-8') as f:
    content = f.read()

# 各textを処理
def replace_text(match):
    text = match.group(1)
    # エスケープを解除
    text_unescaped = text.replace('\\n', '\n').replace('\\"', '"').replace('\\\\', '\\')
    # 改行を追加
    text_new = add_line_breaks(text_unescaped)
    # エスケープを戻す
    text_escaped = text_new.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')
    return f'text: "{text_escaped}"'

content_new = re.sub(r'text: "([^"]*)"', replace_text, content)

# 保存
with open('src/Subtitles/subtitleData.ts', 'w', encoding='utf-8') as f:
    f.write(content_new)

print("✅ Line breaks added to long subtitles")
