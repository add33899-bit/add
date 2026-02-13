export type SubtitleStyle =
  | "normal"      // 標準（白+黒縁）
  | "gold"        // ゴールド豪華（金グラデーション+黒縁+光沢）
  | "blue"        // ブルークール（青グラデーション+白縁）
  | "red"         // レッド警告（赤+二重縁取り）
  | "white"       // ホワイト豪華（白+金縁+強シャドウ）
  | "neon"        // ネオン発光（発光+グロー効果）
  // レガシースタイル（後方互換性）
  | "warning" | "success" | "emphasis" | "negative" | "title" | "question";

export interface SubtitleSegment {
  id: string;
  text: string;
  startFrame: number;
  endFrame: number;
  style?: SubtitleStyle;
  highlight?: string[];
  animation?: "fadeOnly" | "slideIn";
}
