---
name: jet-cut-rules
description: ジェットカットのルールと基準。無音検出設定、マージン、音ズレ防止の知識を提供。
---

# ジェットカットルール

ffmpegを使用して動画の無音部分を自動カットするためのルールです。

---

## デフォルト設定

| パラメータ | 値 | 説明 |
|-----------|-----|------|
| 無音しきい値 | -35dB | これ以下の音量を無音と判定（キツめ） |
| 最小無音時間 | 0.3秒 | これ以上続く無音をカット対象 |
| マージン | 0.05秒 | 冒頭・語尾を保護する余白 |
| バッチサイズ | 30 | 一度に処理するセグメント数 |

---

## マージンの役割

```
音声波形:  ~~~話している~~~  [  無音区間  ]  ~~~話している~~~
                          ↑            ↑
                        start         end

カット範囲: ~~~話している~~~|+0.05秒
次の開始:                      -0.05秒|~~~話している~~~
```

| マージン | 効果 |
|---------|------|
| +0.05秒（語尾） | 「〜です」「〜ます」が途切れない |
| -0.05秒（冒頭） | 子音（k, t, s など）が切れない |

**0.05秒 = 50ミリ秒** は人間が違和感を感じない長さ。

---

## 音ズレ防止の仕組み

### ❌ 失敗パターン1: `-c copy`（ストリームコピー）

```bash
ffmpeg -ss 開始 -to 終了 -c copy segment.ts
```

**問題**: キーフレーム以外の位置でカットできない
- 映像: 最寄りのキーフレームからコピー
- 音声: 指定位置から正確にコピー
- → セグメントごとにズレが発生

---

### ❌ 失敗パターン2: 個別再エンコード + concat demuxer

```bash
# 各セグメントを再エンコード
ffmpeg -ss 開始 -t 長さ -c:v libx264 segment.mp4

# concat demuxerで結合
ffmpeg -f concat -i list.txt -c copy output.mp4
```

**問題**: 各セグメントのフレーム境界に微小な誤差が蓄積
- 最初は合っているが、後半になるほどズレが大きくなる

---

### ✅ 成功パターン: trim/atrim + concat filter

```bash
ffmpeg -i input.mp4 -filter_complex "
  [0:v]trim=start=A:end=B,setpts=PTS-STARTPTS[v0];
  [0:a]atrim=start=A:end=B,asetpts=PTS-STARTPTS[a0];
  [0:v]trim=start=C:end=D,setpts=PTS-STARTPTS[v1];
  [0:a]atrim=start=C:end=D,asetpts=PTS-STARTPTS[a1];
  ...
  [v0][a0][v1][a1]...concat=n=N:v=1:a=1[outv][outa]
" -map [outv] -map [outa] output.mp4
```

**成功の理由**:
1. **同一ソースから同時処理**: 映像(trim)と音声(atrim)が同じタイミングで切り出し
2. **フィルターチェーン内で結合**: ファイルに書き出さずメモリ上で直接連結
3. **タイムスタンプの一貫性**: `setpts=PTS-STARTPTS`で各セグメントのPTSを0からリセット
4. **1回の再エンコード**: 中間ファイルを経由しないので誤差が蓄積しない

---

## バッチ処理

セグメント数が多い場合（100個以上）、filter_complexが長すぎてエラーになる。

**解決策**: 30セグメントずつバッチ処理

```
セグメント 1-30   → batch_0000.mp4
セグメント 31-60  → batch_0001.mp4
セグメント 61-90  → batch_0002.mp4
...
最終結合: batch_*.mp4 → output.mp4
```

バッチ結合も concat filter を使用（demuxer ではない）。

---

## 処理フロー

```
1. ffmpeg silencedetect で無音区間を検出
   ↓
2. 有音区間を計算（マージン付き）
   ↓
3. バッチに分割（30セグメントずつ）
   ↓
4. 各バッチを trim/atrim + concat filter で処理
   ↓
5. バッチを concat filter で最終結合
   ↓
6. 結果を出力（削減率など）
```

---

## エンコード設定

```bash
-c:v libx264 -preset fast -crf 18  # 高画質
-c:a aac -b:a 192k                 # 高音質
-vsync cfr -r 30                   # 固定フレームレート
```

---

## 入出力ファイル

| 項目 | デフォルト |
|------|-----------|
| 入力 | `public/main-video.mp4` |
| 出力 | `public/main-video-cut.mp4` |

---

## 期待される結果

- 無音部分が完全にカット
- 冒頭・語尾が切れない
- 音ズレなし（最初から最後まで同期）
- 高画質・高音質を維持
