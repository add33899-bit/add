---
name: subtitle-convert-rules
description: 字幕変換のルールと基準。ワードタイムスタンプでの分割、台本照合、style自動判定、highlight抽出の知識を提供。
---

# 字幕変換ルール

Whisper出力をRemotionのsubtitleData.ts形式に変換するためのルールです。

## 重要: FPS設定

**FPSは必ず `.claude/settings.json` から取得すること。**

```json
// .claude/settings.json
{
  "project": {
    "fps": 30  // ← この値を使用
  }
}
```

ハードコードしない（30fps固定などは禁止）。

---

## 基本原則: ワードタイムスタンプベースの分割

**Whisperのセグメントをそのまま使わない。ワードタイムスタンプを使って分割する。**

### 入力ファイル

| ファイル | 用途 |
|---------|------|
| `transcripts/main-video-cut.json` | Whisper出力（ワードタイムスタンプ） |
| `public/script.txt` | 台本（誤認識修正の正） |
| `.claude/settings.json` | FPS設定 |

### 分割条件（3つのOR条件）

```python
def should_split(current_text, gap_to_next, word_text):
    # 条件1: 句読点で終わる
    if re.search(r'[。！？!?…]$', word_text):
        return True

    # 条件2: 単語間ギャップ > 0.3秒
    if gap_to_next > 0.3:
        return True

    # 条件3: 文字数 > 15文字
    if len(current_text) > 15:
        return True

    return False
```

### 分割設定

| パラメータ | 値 | 説明 |
|-----------|-----|------|
| MAX_CHARS | 15 | 最大文字数 |
| GAP_THRESHOLD | 0.3秒 | 単語間ギャップ閾値 |
| MIN_DURATION | 0.5秒 | 最小表示時間 |

---

## 台本照合（誤認識修正）

Whisperは日本語で誤認識することがある。台本（script.txt）を正として修正する。

### よくある誤認識パターン

| Whisper | 正しい表記 |
|---------|-----------|
| 解ける | 溶ける |
| 5000 | 5選 |
| ai | AI |
| チャットgpt | ChatGPT |
| クロードコード | Claude Code |
| bgm | BGM |
| sns | SNS |
| lp | LP |
| 激陳 | 撃沈 |
| 発電 | 発言 |

### 照合方法

1. 台本を行単位で読み込む
2. Whisperテキストと類似度を比較
3. 明らかな誤認識を台本の表記に置換

---

## フレーム計算

```typescript
// settings.json から fps を取得
const fps = settings.project.fps; // 例: 30

const toFrame = (seconds: number) => Math.floor(seconds * fps);

// word.start: 0.46 → Math.floor(0.46 * 30) = 13
// word.end: 2.70 → Math.floor(2.70 * 30) = 81
```

---

## style自動判定

| キーワード | style |
|-----------|-------|
| 大損、溶ける、失敗、危険、地雷、地獄、ダメ、撃沈、消え、怖い、最悪、疲労、無理、苦行 | warning |
| 簡単、放置、稼げ、すごい、需要、分かります、守る | success |
| 結論、質問、重要、ハッキリ、違います、インストール | emphasis |
| その他 | normal |

---

## highlight抽出

自動抽出するパターン:
- styleで判定したキーワード
- 「」で囲まれた部分
- 数字+単位（60万円、10倍、5分）
- 固有名詞（Claude Code、Gemini、Remotion、ChatGPT）

```typescript
// highlightは配列形式
highlight: ["地雷"]  // ハイライトあり
highlight: []        // ハイライトなし
```

**重要:** highlightに指定する文字列は、textに実際に含まれているものだけ

```typescript
// NG: textに「違います」が含まれていない
{ text: "あなたが悪いんじゃない", highlight: ["違います"] }

// OK: textに含まれている
{ text: "あなたが悪いんじゃない", highlight: [] }
```

---

## animation判定

| style | animation |
|-------|-----------|
| warning | slideIn |
| success | slideIn |
| emphasis | slideIn |
| normal | fadeOnly |

---

## 出力形式

```typescript
import type { SubtitleSegment } from './types';

// FPS: 30 (from settings.json)
// Word-timestamp based subtitles
// Total: 224 segments
export const subtitleData: SubtitleSegment[] = [
  {
    id: "1",
    startFrame: 0,
    endFrame: 81,
    text: "知らないと大損",
    style: "warning",
    highlight: ["大損"],
    animation: "slideIn"
  },
];
```

## 出力先

`src/Subtitles/subtitleData.ts`

---

## 品質基準

変換後に以下をチェック:

| 項目 | 基準 |
|------|------|
| 平均文字数 | 10-15文字 |
| 最大文字数 | 20文字以下 |
| セグメント数 | 10分動画で100セグメント以上 |
| 平均表示時間 | 1-3秒 |
| highlight | textに含まれる文字列のみ |

---

## 型定義

```typescript
interface SubtitleSegment {
  id: string;           // 文字列ID
  startFrame: number;
  endFrame: number;
  text: string;         // 1行のみ（\n禁止）、15文字以下推奨
  style?: SubtitleStyle;
  highlight?: string[]; // 配列形式、textに含まれる文字列のみ
  animation?: "fadeOnly" | "slideIn";
}
```

---

## チェックリスト

- [ ] FPSをsettings.jsonから取得したか
- [ ] ワードタイムスタンプで分割したか（セグメントそのままではない）
- [ ] 台本と照合して誤認識を修正したか
- [ ] 平均文字数が10-15文字程度か
- [ ] highlightがtextに含まれているか
- [ ] idが文字列型か
