---
name: image-insert-rules
description: 画像挿入のルールと基準。字幕タイミング同期、タイプ判定、連続画像の処理の知識を提供。
---

# 画像挿入ルール

生成された画像を動画に挿入するためのルールです。

## ⚠️ 重要: FPS設定

**FPSは必ず `.claude/settings.json` から取得すること。**

```json
{
  "project": {
    "fps": 30
  }
}
```

---

## ⚠️ 重要: ジェットカット動画の注意事項

ジェットカット（無音部分除去）された動画では、**画像ファイル名のタイムスタンプは無効**です。

### なぜ無効か

| タイムライン | 長さ | 説明 |
|-------------|------|------|
| 元動画 | ~2672秒 | Whisper/画像生成時のタイムスタンプ |
| ジェットカット後 | ~988秒 | **実際の出力動画** |

ファイル名 `330s-334s_success_case_2.png` の「330秒」は元動画の時間であり、ジェットカット後の動画では全く異なる位置になります。

### 正しい配置方法: 字幕コンテンツマッチング

1. **画像の内容を確認**（例: 「40代主婦」の成功事例画像）
2. **subtitleDataでキーワード検索**
   ```typescript
   // subtitleData.ts から該当する字幕を探す
   { id: "425", startFrame: 23630, text: "40代の主婦の方も" }
   ```
3. **その字幕のstartFrameを使用**
   ```typescript
   { startFrame: 23630, file: '330s-334s_success_case_2.png' }
   ```

### ファイル名タイムスタンプを使っていい場合

- ジェットカット**前**の動画に挿入する場合
- ジェットカットを使用しないプロジェクトの場合

---

## 🎯 基本原則: 字幕タイミング同期

**挿入画像は字幕のフレーム番号に完全同期させる。**

### 手順
1. `subtitleData.ts` から対応する字幕を特定
2. 字幕の `startFrame` / `endFrame` を直接使用
3. 複数字幕にまたがる場合は開始〜終了をカバー

```typescript
// 字幕データ
{ id: "11", startFrame: 387, endFrame: 429, text: "時間もお金も溶ける" }
{ id: "12", startFrame: 429, endFrame: 454, text: "マジで溶けます" }

// 挿入画像（字幕11-12をカバー）
{
  id: 1,
  startFrame: 387,  // 字幕11の開始
  endFrame: 454,    // 字幕12の終了
  file: 'warning.png',
  type: 'infographic',
}
```

---

## 画像タイプ（6種類）

| タイプ | 説明 | エフェクト | 用途 |
|--------|------|----------|------|
| photo | フォトリアル画像 | ズームイン (1.0→1.05) | 感情表現、雰囲気 |
| infographic | 図解・インフォグラフィック | 全画面表示（ズームなし） | データ、ステップ |
| overlay | 半透明背景付き | 暗いオーバーレイ + 中央配置 | 問題提起、強調 |
| thumbnail | 扇状配置サムネイル | 回転 + スライドイン | CTA、関連動画 |
| video-thumbnail | 動画サムネイル | 境界線あり + スライドイン | 動画再生 |
| video-greenscreen | グリーンバック動画 | クロマキー処理 | LINE登録等 |

---

## フレーム計算

```typescript
// settings.json から fps を取得
const fps = 30;
const toFrame = (seconds: number) => Math.floor(seconds * fps);
```

**推奨: 字幕フレームを直接使用**

```typescript
// ✅ GOOD: 字幕タイミング直接使用
startFrame: 387,  // 字幕11の開始フレーム
endFrame: 454,    // 字幕12の終了フレーム

// ❌ BAD: 秒数から計算
startFrame: toFrame(12.9),
endFrame: toFrame(15.1),
```

---

## タイプ判定

- インフォグラフィック系 → `type: 'infographic'`
- サムネイル指定 → `type: 'thumbnail'`
- 動画ファイル（.mp4, .mov） → `type: 'video-thumbnail'` or `video-greenscreen`
- その他 → `type: 'photo'`

---

## z-index管理

| レイヤー | z-index | 内容 |
|---------|---------|------|
| 0 | - | メイン動画 |
| 1 | 50-52 | 挿入画像・動画 |
| 2 | 60 | グリーンバック動画 |
| 3 | 100 | タイトル |
| 4 | 200 | 字幕（最前面） |

---

## 出力形式

```typescript
import type { ImageSegment } from './types';

// FPS: 30
// 字幕タイミングに合わせて配置

export const insertImageData: ImageSegment[] = [
  // 警告画像（時間もお金も溶ける）
  // → 字幕11-12: 387-454
  {
    id: 1,
    startFrame: 387,
    endFrame: 454,
    file: 'warning.png',
    type: 'infographic',
    zoomDirection: 'center',
  },
];
```

## 出力先
- データ: `src/InsertImage/insertImageData.ts`
- 画像: `public/挿入画像/`

---

## チェックリスト

- [ ] **字幕のフレーム番号と完全同期している**
- [ ] 画像タイプが適切に設定されている
- [ ] 挿入動画と重複していない
- [ ] コメントで対応する字幕番号を記載している
