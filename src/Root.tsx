import React from 'react';
import { Composition } from 'remotion';
import { MainVideo, SubtitleOnlyPreview } from './Composition';

const FPS = 30;
const VIDEO_WIDTH = 1920;
const VIDEO_HEIGHT = 1080;

// 動画の総フレーム数（652.3秒 × 30fps = 19569フレーム）
const TOTAL_FRAMES = 19569;

export const RemotionRoot: React.FC = () => {
  return (
    <>
      {/* メインコンポジション（プレビュー＆最終出力用） */}
      <Composition
        id="MainVideo"
        component={MainVideo}
        durationInFrames={TOTAL_FRAMES}
        fps={FPS}
        width={VIDEO_WIDTH}
        height={VIDEO_HEIGHT}
      />

      {/* 字幕のみプレビュー（高速） */}
      <Composition
        id="SubtitleOnly"
        component={SubtitleOnlyPreview}
        durationInFrames={TOTAL_FRAMES}
        fps={FPS}
        width={VIDEO_WIDTH}
        height={VIDEO_HEIGHT}
      />
    </>
  );
};
