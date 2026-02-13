---
name: prompt-rules
description: 画像プロンプト生成のルールと基準。図解/フォトリアル判定、プロンプトテンプレートの知識を提供。
---

# 画像プロンプト生成ルール

字幕データから動画挿入用の画像プロンプトを生成するためのルールです。

## ⚠️ 重要: FPS設定

**FPSは必ず `.claude/settings.json` から取得すること。**

```json
{
  "project": {
    "fps": 25
  }
}
```

## ⚠️ ネタバレ回避ルール

動画の結論やオチを画像で先出ししない。

### 避けるべき表現
| NG例 | 理由 |
|-----|------|
| 具体的な商品名・サービス名 | 結論がバレる |
| 「○○はダメ」のような結論テキスト | オチがバレる |
| ランキングの順位や結果 | 見る価値が減る |
| 動画タイトルに含まれる固有名詞 | サムネで十分 |

### 推奨する表現
| OK例 | 効果 |
|-----|------|
| 抽象的なメタファー（溶ける時計、崩れる階段） | 感情を喚起 |
| アイコンのみで概念を表現 | 具体名を隠せる |
| 感情を表すビジュアル（疲労、希望、警告） | 共感を生む |
| シルエットや影で人物を表現 | 匿名性を保つ |

### 判断フロー
```
1. この画像で動画の結論がわかるか？
   → YES → 抽象化が必要
   → NO → OK

2. 具体的な名前が含まれているか？
   → YES → アイコンやメタファーに置換
   → NO → OK

3. 視聴者が「もう見なくていい」と思うか？
   → YES → 情報を減らす
   → NO → OK
```

---

## ⚠️ 最重要: 直接的表現ルール

**画像は字幕の「補強」であり、視聴者が解釈を必要としないものにする。**

### ❌ 避けるべき表現（比喩的・抽象的）

| ❌ NG例 | 問題点 |
|--------|--------|
| 「ブルーオーシャン」→ 海の画像 | ビジネス用語を知らない人には意味不明 |
| 「チャンス」→ 輝く星だけ | 何のチャンスか伝わらない |
| 「稼げる」→ お金が降ってくる | 抽象的すぎる |

### ✓ 目指すべき表現（直接的・具体的）

| ✓ OK例 | 効果 |
|--------|------|
| 「競争が少ない」→ 混雑 vs 空いてる図 | 見た瞬間に理解できる |
| 「チャンス」→ 「チャンス！」テキスト入り図解 | メッセージが明確 |
| 「3ステップ」→ 1→2→3のフロー図 | 字幕と完全に一致 |

### 判断フロー

```
1. この画像を見て、字幕を読まなくても内容がわかるか？
   → NO → より直接的な表現に変更

2. 視聴者が「なぜこの画像？」と思うか？
   → YES → 字幕との関連を明確にする

3. 比喩やメタファーを使っているか？
   → YES → 図解や日本語テキスト入り画像に変更を検討
```

### 原則

| 原則 | 説明 |
|------|------|
| **字幕の補強** | 画像は字幕の内容を視覚的に強化する |
| **即時理解** | 見た瞬間に意味がわかる |
| **日本語優先** | 英語の概念より日本語テキストで明確に |

---

## 画像タイプ判定

| シーン内容 | タイプ | 優先度 |
|-----------|--------|--------|
| ステップ説明、データ、比較、まとめ | 図解 (infographic) | **高（推奨）** |
| 感情表現、雰囲気演出 | フォトリアル (photo) | 中 |
| 抽象概念 | **図解に変更を検討** | - |

**注意**: 抽象概念は図解で表現した方が伝わりやすい場合が多い

## プロンプトテンプレート

### ⭐ 日本語テキスト生成ルール（重要）

**画像生成AIは日本語テキストを正確に生成できない場合がある。以下のルールで対応する。**

#### 日本語テキスト抽出方法

1. 字幕からキーフレーズを特定
2. 短く、インパクトのある形に整形（6文字以内推奨）
3. プロンプトに明示的に含める

| 字幕内容 | 抽出フレーズ | プロンプト指示 |
|---------|-------------|---------------|
| 「月10万円を目指しましょう」 | 月10万円 | `Include large Japanese text: 月10万円` |
| 「3つのステップで解説」 | 3ステップ | `Include large Japanese text: 3ステップ` |
| 「これが落とし穴です」 | 注意！ | `Include large Japanese text: 注意！` |
| 「答えは受託です」 | 答え＝受託 | `Include large Japanese text: 答え＝受託` |
| 「初心者でもできる」 | 初心者OK | `Include large Japanese text: 初心者OK` |

#### テキスト位置の指定

| 位置 | プロンプト指示 | 用途 |
|-----|---------------|------|
| 中央 | `centered` | メインメッセージ |
| 上部 | `at the top` | タイトル |
| 下部 | `at the bottom` | 補足説明 |

### 図解 (infographic) - 日本語テキスト入り
```
Japanese YouTube tutorial infographic slide.

STYLE:
- Background: Dark blue to purple gradient
- Text color: White with gold accents
- Design: Clean infographic with icons
- Aspect ratio: 16:9 landscape

CONTENT:
- Main Japanese text (VERY LARGE, centered, bold): "[日本語キーフレーズ]"
- Supporting icons or simple graphics around the text
- No English text

CRITICAL: The Japanese characters "[日本語キーフレーズ]" must be clearly visible, large, and readable. This is the most important element.
```

### フォトリアル (photo) - 日本語テキストオーバーレイ
```
Professional photograph showing [被写体の説明].
[照明: soft lighting / dramatic lighting / natural light]
[雰囲気: modern, clean, professional]

TEXT OVERLAY (REQUIRED):
- Large bold Japanese text: "[日本語キーフレーズ]"
- Position: [center / top / bottom]
- Style: White text with black outline or shadow for readability

The Japanese text is the focal point. Make it prominent and readable.
```

### テキストなし - 風景・抽象のみ
```
[被写体の詳細な説明].
[照明と雰囲気].
Photorealistic style. No text overlay.
```

### ⚠️ 日本語テキスト生成の注意点

1. **短いテキストを使う**: 6文字以内が理想（「月10万」「3ステップ」「注意！」）
2. **繰り返し指示する**: プロンプト内で2-3回日本語テキストを言及
3. **CRITICALを使う**: 重要な指示には「CRITICAL:」を付ける
4. **確認する**: 生成後、テキストが正しく表示されているか確認

## タイミング計算

```typescript
// settings.json から fps を取得
const fps = 25;

// フレーム→秒
const toSeconds = (frame: number) => frame / fps;

// 開始秒 = Math.floor(startFrame / fps)
// 終了秒 = Math.floor(endFrame / fps)
```

## ファイル名規則

### プロンプトファイル
- `[番号]_infographic_[名前].md` - 図解
- `[番号]_image_[名前].md` - フォトリアル

### 生成画像ファイル
- `[開始秒]s-[終了秒]s_[名前].png`
- 例: `000s-007s_intro_hook.png`

## 出力先
`prompts/` フォルダ

## 画像枚数の自動計算

### Step 1: 動画尺を取得
```typescript
// subtitleData.ts の最後のセグメントから計算
const lastSegment = subtitleData[subtitleData.length - 1];
const totalFrames = lastSegment.endFrame;
const totalSeconds = totalFrames / fps;
```

### Step 2: 推奨枚数を計算

| 動画尺 | 推奨間隔 | 計算式 |
|-------|---------|-------|
| 〜3分 (180秒) | 20-30秒/枚 | 尺 ÷ 25 |
| 3-10分 (180-600秒) | 15-25秒/枚 | 尺 ÷ 20 |
| 10分〜 (600秒以上) | 20-30秒/枚 | 尺 ÷ 25 |

```typescript
function calculateImageCount(totalSeconds: number): number {
  if (totalSeconds <= 180) {
    return Math.ceil(totalSeconds / 25);
  } else if (totalSeconds <= 600) {
    return Math.ceil(totalSeconds / 20);
  } else {
    return Math.ceil(totalSeconds / 25);
  }
}
```

### Step 3: シーン選定の優先順位

**高優先度（必ず含める）:**
1. セクション切り替え点（コメント `// =====` の直後）
2. style: `red` / `gold` のセグメント
3. 感情の転換点（ネガティブ→ポジティブ）

**中優先度:**
4. style: `blue` のセグメント
5. リスト・箇条書き（「①」「・」で始まる連続）
6. 数値を含むセグメント

**低優先度（枚数不足時に追加）:**
7. 長いセグメント（3秒以上）
8. 均等配分で空白区間を埋める

### Step 4: 均等配分チェック

選定後、画像間の間隔をチェック：
- **最大間隔: 45秒** - これを超える区間があれば追加
- **最小間隔: 10秒** - これより短い場合は統合を検討

```
例: 560秒の動画 → 28枚推奨
    平均間隔 = 560 / 28 = 20秒
```

## 画像が必要なシーンの判定基準

1. **強調シーン** - style: emphasis / warning / success
2. **説明シーン** - ステップ説明、リスト、比較
3. **数値シーン** - 統計、金額、時間
4. **概念シーン** - 抽象的な概念の可視化
