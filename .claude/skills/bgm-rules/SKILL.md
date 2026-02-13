---
name: bgm-rules
description: BGM設定のルールと基準。音量調整、ループ設定、ファイル配置の知識を提供。
---

# BGMルール

動画のBGM（バックグラウンドミュージック）設定のルールです。

## 推奨音量設定

| 動画タイプ | 推奨音量 | 説明 |
|-----------|---------|------|
| 解説・チュートリアル | **0.05〜0.08** | 声が聞き取りやすい |
| エンタメ・Vlog | 0.10〜0.15 | やや高め |
| 環境音・ASMR | 0.02〜0.05 | 控えめ |

### 現在のプロジェクト設定

```typescript
// src/BGM.tsx
volume = 0.0675  // 解説動画向け
```

---

## ファイル配置

```
public/
└── BGM/
    └── [BGMファイル].mp3
```

## コンポーネント設定

```typescript
import { Audio, staticFile, Loop } from 'remotion';

// BGMファイルの長さをフレーム数で指定（秒数 × fps）
const BGM_DURATION_FRAMES = 秒数 * 30;

export const BGM: React.FC<BGMProps> = ({ volume = 0.0675 }) => {
  return (
    <Loop durationInFrames={BGM_DURATION_FRAMES}>
      <Audio
        src={staticFile('BGM/ファイル名.mp3')}
        volume={volume}
      />
    </Loop>
  );
};
```

---

## 音量調整の目安

| 調整 | 計算 |
|------|------|
| 1.5倍にする | 現在の値 × 1.5 |
| 半分にする | 現在の値 × 0.5 |
| 2倍にする | 現在の値 × 2.0 |

### 音量の上限

- **最大値: 0.15** - これ以上は声がかき消される
- **最小値: 0.02** - これ以下はほぼ聞こえない

---

## チェックリスト

- [ ] BGMファイルが`public/BGM/`に配置されている
- [ ] ループ設定が正しい（BGM_DURATION_FRAMESがファイル長と一致）
- [ ] 音量が0.05〜0.08の範囲内（解説動画の場合）
- [ ] 動画全体でBGMが途切れない

---

## トラブルシューティング

### BGMが途切れる

`BGM_DURATION_FRAMES`がファイルの実際の長さより長い場合に発生。
→ ファイル長を確認して正確な値を設定

```bash
ffprobe -v error -show_entries format=duration -of csv=p=0 "public/BGM/ファイル.mp3"
```

### BGMが大きすぎる/小さすぎる

1. プレビューで確認
2. `volume`値を調整
3. 再レンダリング
