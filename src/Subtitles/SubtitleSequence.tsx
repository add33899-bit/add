import React, { useMemo } from 'react';
import { useCurrentFrame } from 'remotion';
import { Subtitle } from './Subtitle';
import { subtitleData } from './subtitleData';
import type { SubtitleSegment } from './types';

// 現在のフレームに該当する字幕を検索
function findCurrentSubtitle(
  data: SubtitleSegment[],
  frame: number
): SubtitleSegment | null {
  // 該当する全ての字幕を探す
  let bestMatch: SubtitleSegment | null = null;

  for (const sub of data) {
    if (frame >= sub.startFrame && frame < sub.endFrame) {
      // 複数該当する場合、最も遅く開始した字幕を選択
      if (!bestMatch || sub.startFrame > bestMatch.startFrame) {
        bestMatch = sub;
      }
    }
    // 最適化: startFrameが現在フレームを超えたら終了
    if (sub.startFrame > frame) {
      break;
    }
  }

  return bestMatch;
}

export const SubtitleSequence: React.FC = () => {
  const frame = useCurrentFrame();

  // 現在の字幕を検索（重複時は最新開始を優先）
  const currentSubtitle = useMemo(
    () => findCurrentSubtitle(subtitleData, frame),
    [frame]
  );

  if (!currentSubtitle) return null;

  return <Subtitle key={currentSubtitle.id} segment={currentSubtitle} />;
};
