#!/usr/bin/env python3
"""
長い字幕を分割するスクリプト

分割ルール:
1. MAX_CHARS(13文字)を超える字幕を分割
2. 【】内のテキストは分割しない
3. 分割優先順位: 句点 > 読点 > 助詞（て、に、が、を、は、で、と、も）
4. 列挙パターン（、が連続）は個別に分割
5. 分割後の時間は文字数比で按分
"""

import json
import re
from pathlib import Path
from typing import Optional, List

MAX_CHARS = 16  # 1行の最大文字数（16文字まで許容）
MIN_DISPLAY_FRAMES = 15  # 最小表示フレーム数 (0.5秒)

def is_inside_brackets(text: str, pos: int) -> bool:
    """指定位置が【】の内部かどうか判定"""
    open_count = text[:pos].count('【')
    close_count = text[:pos].count('】')
    return open_count > close_count

def is_inside_quotes(text: str, pos: int) -> bool:
    """指定位置が「」の内部かどうか判定"""
    open_count = text[:pos].count('「')
    close_count = text[:pos].count('」')
    return open_count > close_count

def split_enumeration(text: str) -> Optional[List[str]]:
    """列挙パターンを分割（、が2回以上連続）"""
    # 【】で囲まれている場合は分割しない
    if text.startswith('【') and text.endswith('】'):
        return None

    # 「」が複数ある場合
    bracket_pattern = re.findall(r'「[^」]+」', text)
    if len(bracket_pattern) >= 2:
        combined = ''.join(bracket_pattern)
        if len(combined) >= len(text) * 0.8:
            return bracket_pattern

    # 、が2回以上ある場合
    if text.count('、') >= 2:
        items = text.split('、')
        # 各項目が短い場合のみ分割
        if all(len(item.strip()) <= 12 for item in items if item.strip()):
            parts = []
            for i, item in enumerate(items):
                item = item.strip()
                if item:
                    if i < len(items) - 1:
                        parts.append(item + '、')
                    else:
                        parts.append(item)
            return parts

    return None

def find_split_point(text: str, max_chars: int) -> Optional[int]:
    """最適な分割位置を見つける"""
    if len(text) <= max_chars:
        return None

    # 「」の後で分割（引用の後）- テキスト全体が「」でない場合のみ
    if '」' in text and not text.endswith('」'):
        pos = text.rfind('」') + 1
        if pos < len(text) and pos >= 3:
            return pos

    # 】の後にスペースがある場合
    if '】 ' in text:
        pos = text.find('】 ') + 2
        return pos

    # 】の後に文字が続く場合
    if '】' in text and not text.endswith('】'):
        pos = text.find('】') + 1
        if pos < len(text) and pos >= 3:
            return pos

    # 中央付近で最適な分割位置を探す
    mid = len(text) // 2
    best_pos = None
    best_score = 999  # 中央からの距離（小さいほど良い）

    # 優先度1: 句読点
    for pattern, offset in [('。', 1), ('、', 1)]:
        pos = text.find(pattern)
        while pos != -1:
            split_pos = pos + offset
            if not is_inside_brackets(text, split_pos) and not is_inside_quotes(text, split_pos):
                if split_pos >= 4 and len(text) - split_pos >= 3:
                    score = abs(split_pos - mid)
                    if score < best_score:
                        best_score = score
                        best_pos = split_pos
            pos = text.find(pattern, pos + 1)

    if best_pos is not None:
        return best_pos

    # 優先度2: 助詞・接続の後（は、が、を、に、で、と、も、の）
    particles = ['ので', 'から', 'けど', 'して', 'する', 'した', 'できる', 'ない',
                 'ことで', 'ものの', 'ため']
    for particle in particles:
        pos = text.find(particle)
        while pos != -1:
            split_pos = pos + len(particle)
            if not is_inside_brackets(text, split_pos) and not is_inside_quotes(text, split_pos):
                if split_pos >= 5 and len(text) - split_pos >= 4:
                    score = abs(split_pos - mid)
                    if score < best_score:
                        best_score = score
                        best_pos = split_pos
            pos = text.find(particle, pos + 1)

    if best_pos is not None:
        return best_pos

    # 優先度3: 単独助詞の後（は、が、を、に、で、と、も）
    single_particles = 'はがをにでとも'
    for i in range(4, len(text) - 3):
        if text[i] in single_particles and not is_inside_quotes(text, i + 1):
            score = abs((i + 1) - mid)
            if score < best_score:
                best_score = score
                best_pos = i + 1

    if best_pos is not None:
        return best_pos

    # 優先度4: 動詞活用の前で分割（「〜げる」「〜べる」「〜せる」など）
    verb_patterns = ['げる', 'べる', 'せる', 'ける', 'れる', 'める', 'ねる', 'てる', 'でる', 'ある', 'いる', 'える']
    for pattern in verb_patterns:
        pos = text.find(pattern)
        while pos != -1:
            split_pos = pos
            if not is_inside_brackets(text, split_pos) and not is_inside_quotes(text, split_pos):
                if split_pos >= 4 and len(text) - split_pos >= 4:
                    score = abs(split_pos - mid)
                    if score < best_score:
                        best_score = score
                        best_pos = split_pos
            pos = text.find(pattern, pos + 1)

    if best_pos is not None:
        return best_pos

    # 優先度5: 文字種境界で分割（中央付近優先）
    # 漢字→カタカナ、ASCII→日本語 など文字種が変わる位置で分割
    def char_type(ch):
        cp = ord(ch)
        if (0x30A0 <= cp <= 0x30FF):  # カタカナ
            return 'k'
        if (0x3040 <= cp <= 0x309F):  # ひらがな
            return 'h'
        if (0x4E00 <= cp <= 0x9FFF) or (0x3400 <= cp <= 0x4DBF):  # 漢字
            return 'j'
        if (0x41 <= cp <= 0x5A) or (0x61 <= cp <= 0x7A) or (0x30 <= cp <= 0x39):  # ASCII英数
            return 'a'
        return 'o'

    boundaries = []
    for i in range(3, len(text) - 2):
        if char_type(text[i]) != char_type(text[i - 1]):
            boundaries.append(i)

    if boundaries:
        # 中央に最も近い境界を選択
        best_boundary = min(boundaries, key=lambda b: abs(b - mid))
        return best_boundary

    # 優先度6: 完全強制分割（中央）- ただし動詞の途中は避ける
    # 中央±2文字の範囲で、動詞パターンの直前を探す
    search_range = range(max(4, mid - 3), min(len(text) - 3, mid + 3))
    for i in search_range:
        # 次の2-3文字が動詞活用パターンかチェック
        remaining = text[i:]
        if len(remaining) >= 3:
            if any(remaining.startswith(p) for p in ['げる', 'べる', 'せる', 'ける', 'れる', 'める', 'ねる', 'てる', 'でる']):
                return i
        if len(remaining) >= 2:
            if any(remaining.startswith(p) for p in ['る', 'す', 'く', 'つ', 'ぬ', 'ふ', 'む', 'ゆ', 'う']):
                return i

    # どうしても見つからない場合のみ中央で分割
    return mid

def split_subtitle_text(text: str) -> List[str]:
    """テキストを適切な長さに分割"""
    # MAX_CHARS以下はそのまま
    if len(text) <= MAX_CHARS:
        return [text]

    # 列挙パターンのチェック（「」複数ペアなど）- 括弧処理より先に実行
    enum_parts = split_enumeration(text)
    if enum_parts:
        result = []
        for part in enum_parts:
            if len(part) > MAX_CHARS:
                result.extend(split_subtitle_text(part))
            else:
                result.append(part)
        return result

    # 【】で囲まれた見出し - 括弧込みで長い場合は内部を分割
    if text.startswith('【') and text.endswith('】'):
        inner = text[1:-1]  # 【】を除去
        # 括弧1文字分を考慮して、内部テキストの分割を強制
        split_pos = find_split_point(inner, len(inner) - 1)
        if split_pos:
            first = '【' + inner[:split_pos].strip()
            second = inner[split_pos:].strip() + '】'
            result = []
            result.extend(split_subtitle_text(first) if len(first) > MAX_CHARS else [first])
            result.extend(split_subtitle_text(second) if len(second) > MAX_CHARS else [second])
            return result
        # 分割点なし: 中央で強制分割
        mid = len(inner) // 2
        return ['【' + inner[:mid].strip(), inner[mid:].strip() + '】']

    # 「」で囲まれた引用 - 括弧込みで長い場合は内部を分割
    if text.startswith('「') and text.endswith('」'):
        inner = text[1:-1]  # 「」を除去
        # 括弧1文字分を考慮して、内部テキストの分割を強制
        split_pos = find_split_point(inner, len(inner) - 1)
        if split_pos:
            first = '「' + inner[:split_pos].strip()
            second = inner[split_pos:].strip() + '」'
            result = []
            result.extend(split_subtitle_text(first) if len(first) > MAX_CHARS else [first])
            result.extend(split_subtitle_text(second) if len(second) > MAX_CHARS else [second])
            return result
        # 分割点なし: 中央で強制分割
        mid = len(inner) // 2
        return ['「' + inner[:mid].strip(), inner[mid:].strip() + '」']

    # 通常の分割
    split_pos = find_split_point(text, MAX_CHARS)
    if split_pos:
        first_part = text[:split_pos].strip()
        second_part = text[split_pos:].strip()

        # 再帰的に分割
        result = []
        if first_part:
            result.extend(split_subtitle_text(first_part))
        if second_part:
            result.extend(split_subtitle_text(second_part))
        return result

    # 分割できない場合はそのまま返す
    return [text]

def distribute_time(original_sub: dict, parts: List[str]) -> List[dict]:
    """分割したパーツに時間を按分"""
    if len(parts) == 1:
        return [original_sub]

    total_chars = sum(len(p) for p in parts)
    total_frames = original_sub['endFrame'] - original_sub['startFrame']

    result = []
    current_frame = original_sub['startFrame']

    for i, part_text in enumerate(parts):
        # 文字数比で時間を按分
        char_ratio = len(part_text) / total_chars if total_chars > 0 else 1 / len(parts)
        part_frames = max(MIN_DISPLAY_FRAMES, int(total_frames * char_ratio))

        # 最後のパーツは残り全部
        if i == len(parts) - 1:
            end_frame = original_sub['endFrame']
        else:
            end_frame = current_frame + part_frames

        new_sub = original_sub.copy()
        new_sub['text'] = part_text
        new_sub['startFrame'] = current_frame
        new_sub['endFrame'] = end_frame

        result.append(new_sub)
        current_frame = end_frame

    return result

def process_subtitles(input_path: Path, output_path: Path) -> dict:
    """字幕ファイルを処理"""
    with open(input_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    stats = {
        'original_count': len(data),
        'split_count': 0,
        'long_remaining': 0,
    }

    result = []

    for sub in data:
        text = sub['text']
        parts = split_subtitle_text(text)

        if len(parts) > 1:
            stats['split_count'] += 1
            new_subs = distribute_time(sub, parts)
            result.extend(new_subs)
        else:
            result.append(sub)

    # IDを振り直す
    for i, sub in enumerate(result):
        sub['id'] = f's{i + 1}'

    # 統計更新
    stats['final_count'] = len(result)
    stats['long_remaining'] = sum(1 for s in result if len(s['text']) > MAX_CHARS)

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    return stats

def main():
    import sys

    base = Path('/Applications/project-C')
    input_path = base / 'src/Subtitles/subtitles_shifted.json'
    output_path = base / 'src/Subtitles/subtitles_shifted.json'

    print('字幕分割処理を開始...')
    stats = process_subtitles(input_path, output_path)

    print(f'\n=== 処理結果 ===')
    print(f'元の字幕数: {stats["original_count"]}')
    print(f'分割された字幕: {stats["split_count"]}')
    print(f'最終字幕数: {stats["final_count"]}')
    print(f'{MAX_CHARS}文字超の残り: {stats["long_remaining"]}')

    if stats['long_remaining'] > 0:
        # 残件の詳細を表示
        with open(output_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        print(f'\n❌ エラー: {MAX_CHARS}文字超の字幕が残っています:')
        for s in data:
            if len(s['text']) > MAX_CHARS:
                print(f'  {s["id"]}: [{len(s["text"])}文字] {s["text"]}')
        sys.exit(1)

    print(f'\n✅ 全字幕が{MAX_CHARS}文字以下です')

if __name__ == '__main__':
    main()
