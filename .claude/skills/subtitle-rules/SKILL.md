---
name: subtitle-rules
description: テロップ調整のルールと診断基準。字幕の品質チェック、改行ルール、タイミング調整の知識を提供。
---

# テロップ調整ルール

テロップの品質を診断・修正するためのルールと基準です。

## ⚠️ 重要: FPS設定

**FPSは必ず `.claude/settings.json` から取得すること。**

```json
{
  "project": {
    "fps": 30
  }
}
```

## 対象ファイル
`src/Subtitles/subtitleData.ts`

---

## 🎯 基本原則: 1行1字幕

**字幕は原則1行ずつ表示する。**

### Whisperセグメントベース
- Whisperが区切った1セグメント = 1字幕
- 人工的な改行（\n）は使用しない
- テンポの良い表示を優先

### なぜ1行か？
- 視聴者の可読性向上
- 音声とのタイミング同期が容易
- テンポ感のある動画になる

```typescript
// ✅ GOOD: 1行ずつ
{ text: "知らないと大損" }
{ text: "時間とお金が溶ける" }
{ text: "AI副業5選" }

// ❌ BAD: 複数行
{ text: "知らないと大損\n時間とお金が溶ける" }
```

---

## 🔍 自動診断項目

### A. フレーム矛盾検出
startFrame > endFrame のセグメントを検出。

```typescript
// NG
{ startFrame: 3987, endFrame: 3976 }

// OK
{ startFrame: 3976, endFrame: 3987 }
```

### B. 順序矛盾検出
前のセグメントより前に始まるセグメントを検出。

### C. highlight不一致検出
textに存在しない単語がhighlightに指定されていないか。

```typescript
// NG: textとhighlightが不一致
text: "クロードコードのビデオコマンド",
highlight: ["Claude Code"]

// OK: 固有名詞を正しい表記に修正し、highlightも一致させる
text: "Claude Codeのビデオコマンド",
highlight: ["Claude Code"]
```

### D. 複数行検出
\n を含む字幕を検出して1行に分割。

### E. 音声認識誤変換検出

#### 固有名詞の正しい表記（必ず修正）
```
"クロードコード" → "Claude Code"
"クロード" → "Claude"
"リモーション" → "Remotion"
"エーアイ" → "AI"
"解ける" → "溶ける"（文脈に応じて）
```

---

## スタイル一覧

| style | 用途 | 例 |
|-------|------|-----|
| normal | 通常テロップ | 説明、ナレーション |
| warning | 警告・危険 | ネガティブ、注意喚起 |
| success | 成功・ポジティブ | 達成、簡単、放置 |
| emphasis | 強調 | 重要なポイント |

---

## animation判定

| style | animation |
|-------|-----------|
| warning | slideIn |
| success | slideIn |
| emphasis | slideIn |
| normal | fadeOnly |

---

## ⚠️ 絶対に行ってはいけない修正

### タイミング（フレーム）の変更禁止

以下の操作は**絶対に行わないでください**：

- ❌ startFrame / endFrame を変更する
- ❌ タイミングを調整する

**タイミングの修正は `/sync-subtitles` コマンドで行う。**

### 修正可能な項目

- ✅ 音声認識誤変換の修正（テキスト内容の修正）
- ✅ 固有名詞の正しい表記への修正
- ✅ highlight不一致の修正
- ✅ 複数行を1行に分割

---

## 計算式

```typescript
// settings.json から fps を取得
const fps = 30;

const toSeconds = (frame: number) => frame / fps;
const toFrame = (seconds: number) => Math.floor(seconds * fps);
```
