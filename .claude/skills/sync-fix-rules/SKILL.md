---
name: sync-fix-rules
description: 字幕同期修正のルールと基準。Whisperワードタイムスタンプを使用した台本ベースの同期、隙間埋め、表示時間制限の知識を提供。
---

# 字幕同期修正ルール

台本テキストとWhisperワードタイムスタンプを使って字幕の同期を修正するルールです。

---

## 核心: ハイブリッド方式

**「台本のテキスト」+「Whisperのタイミング」を組み合わせる**

| 要素 | ソース | 役割 |
|------|--------|------|
| テキスト | 台本 (`public/script.txt`) | 正確な日本語 |
| タイミング | Whisper (`transcripts/main-video-cut.json`) | 正確な発話時間 |

Whisper単体だと誤認識が発生するが、タイミングは正確。台本は正確なテキストだが、タイミング情報がない。両者の長所を組み合わせる。

---

## 推奨スクリプト

```bash
python3 scripts/generate_subtitles_aligned.py
```

このスクリプトが以下を自動実行:
1. 台本を読み込み
2. Whisperワードタイムスタンプを読み込み
3. 正規化してマッチング
4. マッチしない行は前後から補間
5. 長い字幕を分割
6. `subtitleData.ts`を出力

---

## 正規化マップ（成功の鍵）

### 重要: リスト形式で順序を保持

辞書ではなく**タプルのリスト**を使用。長いパターンを先に適用することで誤置換を防止。

```python
NORMALIZE_MAP = [
    # 複数文字のパターン（先に適用）
    ('キャンバー', 'canva'),
    ('キャンバ', 'canva'),
    ('キャンヴァ', 'canva'),
    ('手風間', 'しゅふうま'),
    ('主婦馬', 'しゅふうま'),
    ('主婦ウマ', 'しゅふうま'),
    ('チャットgpt', 'chatgpt'),
    ('ココナラ', 'ここなら'),
    ('こことなら', 'ここなら'),

    # 数字パターン（完全一致優先）
    ('一つ目', '1つめ'),
    ('二つ目', '2つめ'),
    ('1つ目', '1つめ'),
    ('2つ目', '2つめ'),
    ('一つは', '1つは'),
    ('二つは', '2つは'),

    # 同音異義語
    ('速勤', 'そっきん'),  # Whisperが「即金」を誤認識
    ('即金', 'そっきん'),
    ('背景10日', '背景とうか'),
    ('背景透過', '背景とうか'),

    # 読み方の揺れ
    ('上手い', 'うまい'),
    ('ウマい', 'うまい'),
    ('馬い', 'うまい'),

    # 単一文字（最後に適用）
    ('sns', 'sns'),
    ('ai', 'ai'),
]
```

### 正規化関数

```python
def normalize(text):
    result = text.lower()
    # 記号・スペース除去
    result = re.sub(r'[「」『』【】（）()、。！？!?.,\s　]', '', result)
    # 誤認識を正規化（長いパターンから順に適用）
    for wrong, correct in NORMALIZE_MAP:
        result = result.replace(wrong.lower(), correct)
    return result
```

---

## マッチングアルゴリズム

### 処理フロー

```
台本テキスト              Whisperワード
    ↓                        ↓
 normalize()              normalize()
    ↓                        ↓
「しゅふうまがいます」  ←→  「しゅふうまがいます」
    ↓                        ↓
  マッチ成功！→ Whisperの時間を使用
```

### マッチング条件

| 設定 | 値 | 説明 |
|------|-----|------|
| 最小マッチ率 | 40-50% | 短い行（4文字以下）は40%、それ以外50% |
| 検索範囲 | 200文字 | 約6-7秒分の範囲で検索 |
| 最小表示時間 | 0.3秒 | 短すぎる字幕を防止 |

### マッチしない行の処理

1. **推定時間**: 日本語平均発話速度（約8文字/秒）で計算
2. **補間**: 前後のマッチした行から線形補間

```python
# 補間ロジック
if prev_matched and next_matched:
    # 前後両方ある場合、線形補間
    gap = next_start - prev_end
    time_per_line = gap / unmatched_count
    result['start'] = prev_end + offset * time_per_line
    result['end'] = prev_end + (offset + 1) * time_per_line
```

---

## アンカーポイント方式（マッチ率が低い場合）

テキストマッチングが困難な場合（マッチ率 < 50%）や、台本と動画の順序が異なる場合に使用。

### 概念

**アンカーポイント = 台本とWhisperの両方で確実に検出できるキーワード**

- 見出し（【カテゴリA】など）
- 固有名詞（クラウドワークス、ハローワーク、ココナラなど）
- 特徴的なフレーズ（在宅ワーク、タイプ診断など）

### 処理フロー

```
台本                    Whisper
  ↓                        ↓
アンカーキーワード検出    アンカーキーワード検索
  ↓                        ↓
(行番号, キーワード)  ←→  (時間, キーワード)
  ↓                        ↓
アンカーポイント確定 → 区間ごとに台本行を配分
```

### アンカー定義例

```python
# (台本行番号, キーワード)
anchor_keywords = [
    (0, '在宅ワーク'),
    (62, '危ない求人'),
    (128, 'タイプ診断'),
    (165, 'カテゴリa'),
    (170, 'クラウドワークス'),
    (209, 'ランサーズ'),
    (270, 'ハローワーク'),
    (373, 'ママワークス'),
    (445, 'ココナラ'),
]
```

### Whisperからアンカー時間を検索

```python
def find_anchor_in_whisper(segments, keyword):
    """Whisperセグメントからキーワードを検索"""
    keyword_lower = keyword.lower()
    for seg in segments:
        if keyword_lower in seg['text'].lower():
            return seg['start']
    return None
```

### 時間逆転アンカーの除外（重要）

台本順序と動画順序が異なる場合、時間が逆転するアンカーを除外する：

```python
# 台本順にソート
anchors.sort(key=lambda x: x[0])  # 台本行番号順

# 時間が逆転するアンカーを除外
filtered_anchors = []
last_time = -1
for anchor in anchors:
    if anchor[1] > last_time:  # 時間が増加する場合のみ採用
        filtered_anchors.append(anchor)
        last_time = anchor[1]
    else:
        print(f"除外: 行{anchor[0]} 「{anchor[2]}」 - 時間逆転")
```

### アンカー間の台本行配分

```python
for i in range(len(anchors) - 1):
    start_line, start_time, _ = anchors[i]
    end_line, end_time, _ = anchors[i + 1]

    # この区間の台本行
    lines_in_section = script_lines[start_line:end_line]
    section_duration = end_time - start_time

    # 文字数比率で時間配分
    total_chars = sum(len(line) for line in lines_in_section) or 1
    t = start_time

    for line in lines_in_section:
        char_ratio = len(line) / total_chars
        duration = section_duration * char_ratio
        duration = max(duration, MIN_DISPLAY_TIME)
        duration = min(duration, MAX_DISPLAY_TIME)
        # ...字幕生成
```

### 使用判断基準

| 状況 | 推奨方式 |
|------|----------|
| マッチ率 95%以上 | 通常のテキストマッチング |
| マッチ率 50-95% | 正規化マップを追加 |
| マッチ率 < 50% | **アンカーポイント方式** |
| 台本と動画の順序が異なる | **アンカーポイント方式** |
| 後半でズレが累積する | **アンカーポイント方式** |

### 推奨スクリプト

```bash
python3 scripts/generate_subtitles_anchored.py
```

### 出力例

```
アンカー: 行0 「在宅ワーク」 → 2秒
アンカー: 行62 「危ない求人」 → 85秒
アンカー: 行170 「クラウドワークス」 → 230秒
除外: 行270 「ハローワーク」 (350秒) - 時間逆転
有効アンカーポイント: 15個
生成字幕数: 778
0.1秒超のギャップ: 0件
```

---

## 品質基準

| 項目 | 基準 | 理由 |
|------|------|------|
| マッチ率 | 95%以上 | 正規化マップが十分か確認 |
| カバー率 | 95%以上 | 字幕表示されない区間を最小化 |
| 字幕間ギャップ | 0.1秒（最小） | 切り替わりを認識する時間 |
| 1行あたり文字数 | 16文字以内 | 2行表示を防止 |
| 最小表示時間 | 0.3秒 | 読み取り可能な最低時間 |
| 最大表示時間 | 2.5秒 | 長すぎると読み終わる |
| 許容隙間 | 2秒以内 | 2秒超はセクション区切り |

---

## 長い字幕の分割

### ルール

- 16文字超の字幕を自動分割
- **見出し（【】で囲まれた行）も16文字以内に短縮**
- 分割後の各部分は16文字以内

### 分割ポイントの優先順位

1. **句読点**（、。！？）- 最優先
2. **助詞**（を、は、が、に、で、と、も、の、て、から、など）
3. **中央** - 上記がない場合

### 時間配分

分割後の時間は文字数比率で配分：

```python
ratio = len(part1) / len(total_text)
split_time = start + duration * ratio
```

---

## 見出し自動短縮

### ルール

台本の見出しが16文字を超える場合、自動で短縮する。台本は変更せず、字幕生成時に処理。

### 短縮パターン

| 元の見出し | 短縮後 |
|-----------|--------|
| 【ステップ1：ChatGPTでデザイン案を出す】 | 【ステップ1：デザイン案】 |
| 【ステップ2：Canvaで画像を作る】 | 【ステップ2：画像作成】 |
| 【ステップ3：背景透過にして納品する】 | 【ステップ3：背景透過で納品】 |

### 短縮ルール

1. 「：」以降の動詞を削除（「〜を出す」「〜を作る」）
2. 名詞のみ残す
3. 16文字以内に収める

```python
def shorten_heading(text):
    """見出しを16文字以内に短縮"""
    if not (text.startswith('【') and text.endswith('】')):
        return text
    if len(text) <= 16:
        return text

    # 短縮マップ（プロジェクト固有）
    heading_map = {
        '【ステップ1：ChatGPTでデザイン案を出す】': '【ステップ1：デザイン案】',
        '【ステップ2：Canvaで画像を作る】': '【ステップ2：画像作成】',
        '【ステップ3：背景透過にして納品する】': '【ステップ3：背景透過で納品】',
    }
    return heading_map.get(text, text)
```

---

## スタイル自動判定（色分け）

### 判定順序（上から優先）

| スタイル | 色 | 用途 |
|----------|-----|------|
| `warning` | 赤 | ネガティブワード・注意喚起 |
| `gold` | 金 | 成果・お金・ビジネス関連 |
| `success` | 緑 | ポジティブワード・簡単さ |
| `emphasis` | 紫 | 強調・重要・説明ワード |
| `normal` | 白 | 上記以外 |

### キーワード一覧

| スタイル | キーワード |
|----------|-----------|
| `warning` | 注意、危険、失敗、地雷、ダメ、やめ、NG、大損、溶け、地獄、撃沈、消え、怖い、最悪、疲労、無理、苦行、アウト、禁止、注意点 |
| `gold` | 万円、稼げ/稼ぐ/稼い、収入、報酬、単価、売れ、受注、リピート、安定、実績、評価、納品、案件、出品、依頼、時給 |
| `success` | 簡単、放置、すごい、需要、分かり、守る、大丈夫、おすすめ、最強、成功、ウマ、チャンス、喜ば、〜だけ。、できる、終わります、OK、動ける、使える、作れる |
| `emphasis` | 結論、質問、重要、ハッキリ、違います、ポイント、まとめ、コツ、秘訣、ステップ、【】見出し、やり方、手順、理由、条件、大事 |

### 目標分布

| スタイル | 目標割合 |
|----------|----------|
| normal | 70%程度 |
| 装飾あり（合計） | **30%程度** |

```python
def determine_style(text):
    """スタイル判定（ポジティブ/ネガティブワードで色分け）"""
    # warning（赤）: ネガティブワード・注意喚起
    if re.search(r'注意|危険|失敗|地雷|ダメ|やめ|NG|大損|溶け|地獄|撃沈|消え|怖い|最悪|疲労|無理|苦行|アウト|禁止|注意点', text):
        return 'warning'
    # gold（金）: 成果・お金・ビジネス関連
    if re.search(r'万円|稼[げぐい]|収入|報酬|単価|売れ|受注|リピート|安定|実績|評価|納品|案件|出品|依頼|時給', text):
        return 'gold'
    # success（緑）: ポジティブワード・簡単さ
    if re.search(r'簡単|放置|すごい|需要|分かり|守る|大丈夫|おすすめ|最強|成功|ウマ|チャンス|喜ば|だけ[。」です]|できる|終わります|OK|動ける|使える|作れ[るます]', text):
        return 'success'
    # emphasis（紫）: 強調・重要・説明ワード
    if re.search(r'結論|質問|重要|ハッキリ|違います|ポイント|まとめ|コツ|秘訣|ステップ|【|やり方|手順|理由|条件|大事', text):
        return 'emphasis'
    return 'normal'
```

---

## ハイライト抽出

テキスト内の以下を自動抽出してハイライト表示：

| 種類 | 抽出パターン | 例 |
|------|-------------|-----|
| 固有名詞 | Canva, AI, SNS, ChatGPT, ココナラ, note, PNG, Illustrator | 「Canvaで作成」 |
| 金額 | `\d+[,，]?\d*万?円` | 「3万円」「2,000円」 |
| 数字+単位 | `\d+[分秒時間日週月年枚件個%倍]+` | 「5分」「10件」「3倍」 |
| 引用 | 「」内（10文字以下） | 「選ぶだけ」 |

```python
def extract_highlights(text):
    """ハイライト抽出"""
    highlights = []
    # 固有名詞
    for kw in ['Canva', 'AI', 'SNS', 'ChatGPT', 'ココナラ', 'note', 'PNG', 'Illustrator']:
        if kw in text:
            highlights.append(kw)
    # 金額
    for m in re.finditer(r'\d+[,，]?\d*万?円', text):
        if m.group() not in highlights:
            highlights.append(m.group())
    # 数字+単位
    for m in re.finditer(r'\d+[分秒時間日週月年枚件個%倍]+', text):
        if m.group() not in highlights:
            highlights.append(m.group())
    # 「」で囲まれた部分
    for m in re.finditer(r'「([^」]+)」', text):
        if m.group(1) not in highlights and len(m.group(1)) <= 10:
            highlights.append(m.group(1))
    return highlights
```

---

## 実行手順

### 1. スクリプト実行

```bash
cd "/Applications/Youtube動画編集/【プロジェクト名】"
python3 scripts/generate_subtitles_aligned.py
```

### 2. 出力確認

```
マッチ: 448/448 (100.0%)  ← 目標: 95%以上
カバー率: 99.0%           ← 目標: 95%以上
16文字超: 3個（見出しのみ）← OK
```

### 3. プレビュー確認

```bash
npx remotion studio
```

---

## トラブルシューティング

### マッチ率が低い（< 95%）

**原因**: 正規化マップに登録されていない誤認識パターン

**診断**:
```bash
# マッチしなかった行を確認
grep "matched.*False" で検索
```

**対処**: `NORMALIZE_MAP`に新しいパターンを追加

### カバー率が低い（< 95%）

**原因**: 大きなギャップがある

**診断**:
```python
# 1秒以上のギャップを検出
for i in range(len(segments)-1):
    gap = segments[i+1]['startFrame'] - segments[i]['endFrame']
    if gap > 30:  # 1秒 = 30フレーム
        print(f"Gap at {segments[i]['endFrame']/30:.1f}s: {gap/30:.1f}s")
```

**対処**: 該当箇所の台本行とWhisperテキストを比較し、正規化パターンを追加

### 字幕が2行になる

**原因**: 16文字を超える字幕がある

**対処**: `split_long_subtitles()`が呼ばれているか確認

### 「字幕が早く表示される」と感じる

**原因**: 字幕間のギャップが0秒になっている

**対処**: 0.1秒の余白を確保

```python
SUBTITLE_GAP = 0.1  # 字幕間の最小間隔
if gap > SUBTITLE_GAP:
    max_end = next_start - SUBTITLE_GAP
    segment['end'] = min(segment['end'], max_end)
```

### 後半になるほどズレが大きくなる

**原因**: 台本と動画の発話順序が異なる、または累積ドリフト

**診断**:
```bash
# 動画の各セクションでWhisperテキストと台本を比較
# 順序が異なる箇所を特定
```

**対処**: **アンカーポイント方式を使用**

```bash
python3 scripts/generate_subtitles_anchored.py
```

アンカーポイントで定期的に同期をリセットするため、ズレの累積を防止できる。

### マッチ率が極端に低い（< 50%）

**原因**:
- 話者が台本通りに話していない
- Whisperの誤認識が多い
- 正規化マップが不十分

**対処**:
1. まず正規化マップを追加して改善を試みる
2. 改善しない場合は**アンカーポイント方式に切り替え**
3. 見出しや固有名詞をアンカーとして定義

---

## 禁止事項

- ❌ 辞書（dict）で正規化マップを定義（順序が保証されない）
- ❌ 字幕間のギャップを0秒にする（早く感じる）
- ❌ 16文字を超える字幕を放置（2行になる）
- ❌ Whisperテキストをそのまま使用（誤認識が残る）
- ❌ 台本テキストのみで時間を推定（ずれる）

---

## 成功パターンまとめ

1. **ハイブリッド方式**: 台本テキスト + Whisperタイミング
2. **正規化マップ**: リスト形式で長いパターンを先に適用
3. **柔軟なマッチング**: SequenceMatcherで40-50%以上でOK
4. **補間処理**: マッチしない行も前後から時間を補間
5. **台本テキストを維持**: 出力は台本のテキストをそのまま使用
6. **アンカーポイント方式**: マッチ率が低い場合や順序ズレがある場合に使用
   - 見出し・固有名詞をアンカーとして検出
   - 時間逆転するアンカーを除外
   - アンカー間で台本行を文字数比率で配分
   - ズレの累積を防止
