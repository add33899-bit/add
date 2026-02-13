---
description: 挿入動画（イメージカット）を追加
---

# 挿入動画追加

`video-inserter` エージェントを起動して、挿入動画（イメージカット）を配置します。

## 実行

```
Task tool:
- subagent_type: "video-inserter"
- prompt: "subtitleData.ts と public/挿入動画/ を分析して、insertVideoData.ts を生成してください。画像挿入と重複しないように配置してください。"
```

## エージェントが行うこと

1. subtitleData.ts と台本を分析
2. 挿入動画が効果的な箇所を特定
3. public/挿入動画/ の既存動画を確認
4. 画像挿入との重複を回避
5. insertVideoData.ts を生成

---

## 動画ファイルがない場合

### Mixkitから動画をダウンロード

```bash
# 検索: https://mixkit.co/free-stock-video/{キーワード}/
# 例: frustrated, tired, money, working, phone

# ダウンロード
curl -L -o "public/挿入動画/output.mp4" "https://assets.mixkit.co/videos/{ID}/{ID}-720.mp4"

# H.264に変換（Remotion互換）
ffmpeg -y -i output.mp4 -c:v libx264 -preset fast -crf 23 -c:a aac -movflags +faststart converted.mp4
```

---

## 動画選定のポイント

| 台本の内容 | 選ぶべき動画 |
|-----------|-------------|
| 疲労・消耗 | tired, exhausted, despair |
| スマホ操作 | smartphone, scrolling, phone |
| 作業・仕事 | working, typing, laptop |
| 希望・成功 | sunrise, success, bright |
| 挫折・失敗 | frustrated, stressed, failure |

## 使用するスキル
- `insert-video-rules` - 挿入動画のルールと基準

## 出力
- データ: `src/InsertVideo/insertVideoData.ts`
- 動画ファイル: `public/挿入動画/`

## 動画数の目安
- 2分動画: 3-5個
- 5分動画: 5-10個
- 10分動画: 10-15個
