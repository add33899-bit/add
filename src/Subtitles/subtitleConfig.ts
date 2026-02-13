export const subtitleConfig = {
  fontSize: 96,
  fontFamily: 'Noto Sans JP, sans-serif',
  fontWeight: 700,
  color: '#FFFFFF',
  strokeColor: '#000000',
  strokeWidth: 4,
  bottom: 80,
  textAlign: 'center' as const,
  maxWidth: '90%',
  lineHeight: 1.4,
  // 行数制限設定
  maxCharsPerLine: 17,  // 1行あたりの最大文字数（1728px ÷ 96px ≈ 18、余裕を持って17文字）
  maxLines: 2,          // 最大行数（基本1行、長い場合は2行まで）
};
