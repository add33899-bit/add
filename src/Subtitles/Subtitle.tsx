import React from 'react';
import { useCurrentFrame, interpolate } from 'remotion';
import { SubtitleSegment, SubtitleStyle } from './types';
import { subtitleConfig } from './subtitleConfig';

interface SubtitleProps {
  segment: SubtitleSegment;
}

// ビジネス系YouTuber風 豪華スタイル定義
interface StyleConfig {
  gradient: string;
  // 内側の縁（白）
  innerStrokeColor: string;
  innerStrokeWidth: number;
  // 外側の縁（黒）
  outerStrokeColor: string;
  outerStrokeWidth: number;
  // シャドウ
  shadowColor: string;
  shadowOffset: number;
  shadowBlur: number;
  // フォントサイズ倍率（1.0 = 通常）
  fontSizeScale: number;
}

const getStyleConfig = (style: SubtitleStyle = 'normal'): StyleConfig => {
  switch (style) {
    // ===== 強調（紫→青グラデーション + 文字サイズ大） =====
    case 'emphasis':
      return {
        gradient: 'linear-gradient(180deg, #FFAAFF 0%, #DD66FF 20%, #AA33FF 40%, #6633FF 60%, #3366FF 80%, #0066FF 100%)',
        innerStrokeColor: '#FFFFFF',
        innerStrokeWidth: 10,
        outerStrokeColor: '#000000',
        outerStrokeWidth: 24,
        shadowColor: 'rgba(100,0,200,0.6)',
        shadowOffset: 6,
        shadowBlur: 12,
        fontSizeScale: 1.15,
      };

    // ===== ゴールド豪華 =====
    case 'gold':
      return {
        gradient: 'linear-gradient(180deg, #FFFFFF 0%, #FFFEF0 15%, #FFE566 40%, #FFD700 60%, #FF9900 85%, #CC7700 100%)',
        innerStrokeColor: '#FFFFFF',
        innerStrokeWidth: 0,
        outerStrokeColor: '#000000',
        outerStrokeWidth: 22,
        shadowColor: 'rgba(0,0,0,0.95)',
        shadowOffset: 5,
        shadowBlur: 10,
        fontSizeScale: 1.1,
      };

    // ===== レッド警告 =====
    case 'red':
    case 'negative':
      return {
        gradient: 'linear-gradient(180deg, #FFCCCC 0%, #FF6666 30%, #FF3333 50%, #DD0000 75%, #AA0000 100%)',
        innerStrokeColor: '#FFFFFF',
        innerStrokeWidth: 12,
        outerStrokeColor: '#000000',
        outerStrokeWidth: 24,
        shadowColor: 'rgba(0,0,0,0.95)',
        shadowOffset: 4,
        shadowBlur: 8,
        fontSizeScale: 1.0,
      };

    // ===== ブルー説明（濃い青） =====
    case 'blue':
    case 'question':
      return {
        gradient: 'linear-gradient(180deg, #AACCFF 0%, #6699FF 25%, #3366FF 50%, #0044DD 80%, #0033AA 100%)',
        innerStrokeColor: '#FFFFFF',
        innerStrokeWidth: 10,
        outerStrokeColor: '#000000',
        outerStrokeWidth: 22,
        shadowColor: 'rgba(0,0,0,0.9)',
        shadowOffset: 5,
        shadowBlur: 10,
        fontSizeScale: 1.0,
      };

    // ===== ホワイト豪華 =====
    case 'white':
      return {
        gradient: 'linear-gradient(180deg, #FFFFFF 0%, #FFFFFF 100%)',
        innerStrokeColor: '#FFFFFF',
        innerStrokeWidth: 0,
        outerStrokeColor: '#000000',
        outerStrokeWidth: 20,
        shadowColor: 'rgba(0,0,0,0.9)',
        shadowOffset: 5,
        shadowBlur: 10,
        fontSizeScale: 1.0,
      };

    // ===== ネオン =====
    case 'neon':
      return {
        gradient: 'linear-gradient(180deg, #FFFFFF 0%, #AAFFFF 30%, #00FFFF 60%, #00CCCC 100%)',
        innerStrokeColor: '#FFFFFF',
        innerStrokeWidth: 8,
        outerStrokeColor: '#000000',
        outerStrokeWidth: 20,
        shadowColor: 'rgba(0,255,255,0.5)',
        shadowOffset: 0,
        shadowBlur: 15,
        fontSizeScale: 1.0,
      };

    // ===== 標準（白＋黒縁）=====
    case 'warning':
    case 'success':
    case 'title':
    case 'normal':
    default:
      return {
        gradient: 'linear-gradient(180deg, #FFFFFF 0%, #FFFFFF 100%)',
        innerStrokeColor: '#FFFFFF',
        innerStrokeWidth: 0,
        outerStrokeColor: '#000000',
        outerStrokeWidth: 18,
        shadowColor: 'rgba(0,0,0,0.85)',
        shadowOffset: 4,
        shadowBlur: 8,
        fontSizeScale: 1.0,
      };
  }
};

// テキストを行数制限付きでフォーマット
const formatSubtitleText = (text: string): string => {
  const { maxCharsPerLine, maxLines } = subtitleConfig;

  // 既に改行が含まれている場合はそのまま使用（ただし行数制限）
  if (text.includes('\n')) {
    const lines = text.split('\n').slice(0, maxLines);
    return lines.join('\n');
  }

  // テキストが1行に収まる場合
  if (text.length <= maxCharsPerLine) {
    return text;
  }

  // 2行に分割が必要な場合
  const lines: string[] = [];
  let remaining = text;

  for (let i = 0; i < maxLines && remaining.length > 0; i++) {
    if (remaining.length <= maxCharsPerLine) {
      lines.push(remaining);
      break;
    }

    // 分割位置を探す（句読点優先）
    let splitIndex = maxCharsPerLine;

    // 句読点での分割を試みる
    for (let j = maxCharsPerLine; j >= maxCharsPerLine - 8 && j > 0; j--) {
      if ('、。！？）」』】'.includes(remaining[j])) {
        splitIndex = j + 1;
        break;
      }
    }

    lines.push(remaining.slice(0, splitIndex));
    remaining = remaining.slice(splitIndex);
  }

  return lines.join('\n');
};

export const Subtitle: React.FC<SubtitleProps> = ({ segment }) => {
  const frame = useCurrentFrame();
  const localFrame = frame - segment.startFrame;
  const duration = segment.endFrame - segment.startFrame;

  // テキストをフォーマット（行数制限適用）
  const displayText = formatSubtitleText(segment.text);

  // フェード処理
  const fadeFrames = Math.min(3, Math.floor(duration / 2) - 1);
  const safeInputRange = fadeFrames > 0
    ? [0, fadeFrames, duration - fadeFrames, duration]
    : [0, duration];
  const safeOutputRange = fadeFrames > 0
    ? [0, 1, 1, 0]
    : [0, 1];

  const opacity = interpolate(
    localFrame,
    safeInputRange,
    safeOutputRange,
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  const styleConfig = getStyleConfig(segment.style);

  // ポップアップアニメーション（重要な部分のみ：gold, red スタイル）
  const usePopup = segment.style === 'gold' || segment.style === 'red' ||
                   segment.style === 'emphasis' || segment.style === 'negative';

  // ポップアップはフェード完了後に開始（ずれ防止）
  const popupDelay = fadeFrames; // フェードイン完了を待つ
  const popupDuration = 6; // フレーム数
  const popupFrame = Math.max(0, localFrame - popupDelay);

  // スケールアニメーション（終了状態は必ず1）
  const scale = usePopup
    ? interpolate(
        popupFrame,
        [0, 2, 4, popupDuration],
        [0.7, 1.12, 0.98, 1],
        { extrapolateRight: 'clamp', extrapolateLeft: 'clamp' }
      )
    : 1;

  // 下からスライドイン（終了状態は必ず0）
  const translateY = usePopup
    ? interpolate(
        popupFrame,
        [0, 3, popupDuration],
        [25, -2, 0],
        { extrapolateRight: 'clamp', extrapolateLeft: 'clamp' }
      )
    : 0;

  const baseStyle: React.CSSProperties = {
    fontSize: subtitleConfig.fontSize * styleConfig.fontSizeScale,
    fontFamily: subtitleConfig.fontFamily,
    fontWeight: 900,
    textAlign: subtitleConfig.textAlign,
    maxWidth: subtitleConfig.maxWidth,
    lineHeight: 1.3,
    whiteSpace: 'pre-line',
    letterSpacing: '0.02em',
  };

  return (
    <div
      style={{
        position: 'absolute',
        bottom: subtitleConfig.bottom,
        left: 0,
        right: 0,
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        opacity,
        ...(usePopup && { transform: `scale(${scale}) translateY(${translateY}px)` }),
        zIndex: 200,
      }}
    >
      {/* レイヤー1: 外側の黒縁（ソリッド・最背面 + シャドウ） */}
      <div
        style={{
          ...baseStyle,
          position: 'absolute',
          color: styleConfig.outerStrokeColor,
          WebkitTextStroke: `${styleConfig.outerStrokeWidth}px ${styleConfig.outerStrokeColor}`,
          WebkitTextFillColor: styleConfig.outerStrokeColor,
          paintOrder: 'stroke fill',
          filter: `drop-shadow(${styleConfig.shadowOffset}px ${styleConfig.shadowOffset}px ${styleConfig.shadowBlur}px ${styleConfig.shadowColor})`,
        }}
      >
        {displayText}
      </div>

      {/* レイヤー2: 内側の白縁（ソリッド・色付き字幕用） */}
      {styleConfig.innerStrokeWidth > 0 && (
        <div
          style={{
            ...baseStyle,
            position: 'absolute',
            color: styleConfig.innerStrokeColor,
            WebkitTextStroke: `${styleConfig.innerStrokeWidth}px ${styleConfig.innerStrokeColor}`,
            WebkitTextFillColor: styleConfig.innerStrokeColor,
            paintOrder: 'stroke fill',
          }}
        >
          {displayText}
        </div>
      )}

      {/* レイヤー3: メインテキスト（グラデーションのみ） */}
      <div
        style={{
          ...baseStyle,
          position: 'relative',
          background: styleConfig.gradient,
          WebkitBackgroundClip: 'text',
          backgroundClip: 'text',
          WebkitTextFillColor: 'transparent',
        }}
      >
        {displayText}
      </div>
    </div>
  );
};
