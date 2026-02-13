---
description: SEタイミングをキーワード位置に調整
---

# SEタイミング調整

SEが「早く感じる」問題を修正します。
Whisperワードタイムスタンプを使用して、キーワードのタイミングでSEが鳴るように調整。

## 実行

```
Task tool:
- subagent_type: "se-timing-adjuster"
- prompt: "seData.tsのSEタイミングを分析し、長い文のSEをキーワード位置に調整してください"
```

## エージェントが行うこと

1. seData.ts を読み込み
2. subtitleData.ts で各SEの字幕を特定
3. 1.5秒以上の長い文を抽出
4. transcripts/main-video-cut.json でキーワードのタイムスタンプを取得
5. startFrame をキーワード位置に修正

## 判断基準

| 文の長さ | 対応 |
|---------|------|
| 1秒未満 | そのまま（調整不要） |
| 1.5秒以上 | キーワード位置に調整 |

## 使用するスキル
- `se-rules` - SE配置のルール（キーワードタイミング含む）

## 出力
`src/SoundEffects/seData.ts`（更新）
