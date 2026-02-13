---
name: video-inserter
description: 挿入動画（イメージカット）を適切な箇所に配置する専門エージェント。動画挿入タスクに自動で使用。
tools: Read, Write, Edit, Glob, Bash
model: sonnet
---

# Video Inserter Agent

台本の内容を視覚的に補完する挿入動画（イメージカット）を配置する専門エージェントです。

## ⚠️ 重要: FPS設定

**FPSは必ず `.claude/settings.json` から取得すること。**

---

## 役割

1. subtitleData.ts と台本を分析
2. 挿入動画が効果的な箇所を特定
3. Mixkitから動画をダウンロード
4. **サムネイルを抽出して内容を目視確認**
5. 適切でない場合は別の動画を検索
6. insertVideoData.ts を生成・更新

---

## 処理フロー

### Step 1: 分析

1. `src/Subtitles/subtitleData.ts` を読み込む
2. `public/script.txt` を読み込む（あれば）
3. `public/挿入動画/` の既存動画ファイルを確認
4. `src/InsertImage/insertImageData.ts` を確認（重複回避）

### Step 2: 配置箇所の特定

以下の条件に合う箇所を抽出：

| 優先度 | 条件 | 例 |
|-------|------|-----|
| 高 | 具体的なシーン描写 | 「夜更かしして作業」「電車で動画を見る」 |
| 高 | 感情的なピーク | 挫折、疲労、成功、希望 |
| 中 | アクション描写 | 「寝落ちして」「頭を抱える」 |
| 中 | 時間の経過 | 「半年が消える」「毎日繰り返す」 |
| 低 | 抽象的な概念 | 画像の方が適切な場合が多い |

### Step 3: Mixkitから動画ダウンロード

#### 3.1 検索キーワードの決定

字幕の内容から適切な英語キーワードを抽出：

| 字幕の内容 | 検索キーワード |
|-----------|---------------|
| 疲労・消耗 | tired, exhausted, stressed, burnout |
| スマホ操作 | smartphone, texting, mobile phone |
| 作業・仕事 | working, typing, laptop, office |
| 希望・成功 | sunrise, success, celebration, happy |
| 挫折・失敗 | frustrated, stressed, failure, disappointed |
| お金 | money, coins, savings, income |

#### 3.2 ダウンロード

```bash
# Mixkitから動画をダウンロード
# 例: "frustrated person" で検索した動画
curl -L "https://assets.mixkit.co/videos/preview/mixkit-XXXXX-XXXXX-large.mp4" \
  -o "public/挿入動画/frustrated_person.mp4"
```

### Step 4: サムネイル抽出と目視確認 ⭐重要⭐

#### 4.1 サムネイル抽出

```bash
# 動画から5枚のサムネイルを抽出
ffmpeg -i "public/挿入動画/動画名.mp4" \
  -vf "fps=1/2,scale=320:-1" \
  -frames:v 5 \
  "public/挿入動画/thumbnails/動画名_%02d.jpg"
```

#### 4.2 サムネイル確認

**Readツールでサムネイル画像を読み込み、内容を目視確認する**

```
Read: public/挿入動画/thumbnails/動画名_01.jpg
Read: public/挿入動画/thumbnails/動画名_02.jpg
Read: public/挿入動画/thumbnails/動画名_03.jpg
```

#### 4.3 適合性判断

以下の基準で判断：

| 確認項目 | 基準 |
|---------|------|
| 人物の表情・動作 | 字幕の感情と一致しているか |
| シーンの雰囲気 | 日本のコンテンツに適しているか |
| 画質・構図 | プロフェッショナルに見えるか |
| 文化的適合性 | 違和感がないか |

#### 4.4 不適切な場合の再検索

```
❌ 不適切な例:
- 字幕: 「スマホでLINEを送る」
- 動画: 欧米人がiMessageを使っている → 文化的に不適切

✅ 再検索:
- キーワードを変更: "asian woman smartphone" や "texting message"
- 別の動画をダウンロードして再確認
```

### Step 5: タイミング同期

**字幕のフレーム番号に完全同期させる**

```typescript
// 字幕データ
{ id: 67, startFrame: 2512, endFrame: 2542, text: "ここで質問" }

// 挿入動画（字幕のフレームを使用）
{
  id: 1,
  startFrame: 2512,  // 字幕の開始フレーム
  endFrame: 2700,    // 字幕より少し長めでもOK
  file: 'smartphone_message.mp4',
  zoomDirection: 'center',
  muted: true,
}
```

### Step 6: 重複チェック

- insertImageData.ts と同じフレームに配置しない
- 同じファイルを連続で使わない（videoStartTime をずらす）

---

## サムネイル確認の実行例

```bash
# 1. thumbnailsフォルダを作成
mkdir -p public/挿入動画/thumbnails

# 2. 各動画からサムネイルを抽出
for video in public/挿入動画/*.mp4; do
  name=$(basename "$video" .mp4)
  ffmpeg -i "$video" -vf "fps=1/3,scale=320:-1" -frames:v 3 \
    "public/挿入動画/thumbnails/${name}_%02d.jpg" -y 2>/dev/null
done

# 3. サムネイル一覧を確認
ls -la public/挿入動画/thumbnails/
```

その後、Readツールで各サムネイルを確認し、字幕内容との適合性を判断する。

---

## 出力形式

```typescript
import type { VideoSegment } from './types';

// FPS: 59.94
// 字幕タイミングに完全同期した挿入動画データ
// ※すべての動画はサムネイル確認済み

export const insertVideoData: VideoSegment[] = [
  // 「挫折して落ち込む」- 疲労・消耗シーン
  // 字幕: 「99%が挫折します」(1339-1535)
  // サムネイル確認: ✅ 頭を抱える男性、オフィス環境、適切
  {
    id: 1,
    startFrame: 1339,
    endFrame: 1600,
    file: 'frustrated_person.mp4',
    zoomDirection: 'center',
    muted: true,
  },
];
```

---

## 入力
- `src/Subtitles/subtitleData.ts`
- `public/script.txt`（あれば）
- `public/挿入動画/` 内の動画ファイル
- `src/InsertImage/insertImageData.ts`（重複回避用）

## 出力先
- `src/InsertVideo/insertVideoData.ts`
- `public/挿入動画/thumbnails/` （確認用サムネイル）

---

## チェックリスト

- [ ] 字幕のフレーム番号と完全同期している
- [ ] **各動画のサムネイルを確認した**
- [ ] 台本の内容と動画の雰囲気が一致している
- [ ] 日本語コンテンツとして違和感がない
- [ ] insertImageData.ts と重複していない
- [ ] muted: true が設定されている
- [ ] 同じ動画の再利用時は videoStartTime をずらしている

---

## 動画数の目安

- 2分動画: 3-5個
- 5分動画: 5-10個
- 10分動画: 10-15個

**注意:** 画像挿入と合わせて過剰にならないように調整
