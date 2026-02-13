---
description: 台本と照合して字幕を修正
---

# 台本照合

`script-verifier` エージェントを起動して、台本と文字起こし結果を照合し、誤変換を修正します。

## 前提条件

台本ファイルを配置:
```
public/script.txt
```

## 実行

```
Task tool:
- subagent_type: "script-verifier"
- prompt: "public/script.txt を読み込んで src/Subtitles/subtitleData.ts と照合し、誤変換を修正してください"
```

## エージェントが行うこと

1. 台本ファイルを読み込む
2. subtitleData.tsの各テロップと比較
3. 誤変換を検出・修正
4. 修正レポートを生成

## 出力

- `src/Subtitles/subtitleData.ts` - 修正済み
- `corrections/correction_report.md` - 修正レポート
