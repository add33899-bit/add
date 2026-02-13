import React, { useMemo } from 'react';
import {
  AbsoluteFill,
  OffthreadVideo,
  staticFile,
  useCurrentFrame,
} from 'remotion';

// 字幕コンポーネント
import { SubtitleSequence } from './Subtitles/SubtitleSequence';
// タイトルコンポーネント
import { Titles } from './Title/Titles';
// BGMコンポーネント
import { BGM } from './BGM';
// 画像挿入コンポーネント
import { InsertImage, insertImageData } from './InsertImage';
// 動画挿入コンポーネント
import { InsertVideo, insertVideoData } from './InsertVideo';
// SE（効果音）コンポーネント
import { SEPlayer } from './SoundEffects';

const FPS = 30;

/**
 * メインコンポジション（プレビュー＆最終出力用）
 * 元動画（59.94fps） + 字幕 + タイトル + BGM + 画像 + 動画 + SE
 * 注: ジェットカット完了後、main-video-cut.mp4に切り替える
 */
export const MainVideo: React.FC = () => {
  return (
    <AbsoluteFill style={{ backgroundColor: '#000' }}>
      {/* 元動画（59.94fps、Remotionが30fpsにリサンプリング） */}
      <OffthreadVideo
        src={staticFile('main-video-cut.mp4')}
        style={{ width: '100%', height: '100%', objectFit: 'contain' }}
      />

      {/* 挿入動画（z-index: 10） */}
      {insertVideoData.map((seg) => (
        <InsertVideo key={seg.id} segment={seg} />
      ))}

      {/* 挿入画像（z-index: 20） */}
      {insertImageData.map((seg) => (
        <InsertImage key={seg.id} segment={seg} />
      ))}

      {/* タイトル（z-index: 100） */}
      <Titles />

      {/* 字幕（z-index: 200） */}
      <SubtitleSequence />

      {/* BGM */}
      <BGM volume={0.075} />

      {/* SE（効果音） */}
      <SEPlayer />
    </AbsoluteFill>
  );
};

/**
 * 字幕のみプレビュー（軽量・高速）
 */
export const SubtitleOnlyPreview: React.FC = () => {
  const frame = useCurrentFrame();

  return (
    <AbsoluteFill style={{ backgroundColor: '#1a1a2e' }}>
      {/* 字幕 */}
      <SubtitleSequence />

      {/* 中央に現在時間を大きく表示 */}
      <div style={{
        position: 'absolute',
        top: '40%',
        left: '50%',
        transform: 'translate(-50%, -50%)',
        color: 'rgba(255,255,255,0.3)',
        fontSize: 120,
        fontFamily: 'monospace',
      }}>
        {(frame / FPS).toFixed(1)}s
      </div>
    </AbsoluteFill>
  );
};

export default MainVideo;
