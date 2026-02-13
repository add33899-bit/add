import { subtitleData } from '../src/Subtitles/subtitleData';

const FPS = 30;

interface DiagnosticResult {
  category: 'critical' | 'warning' | 'info';
  id: number;
  issue: string;
  current?: string;
  suggested?: string;
}

const results: DiagnosticResult[] = [];

// A. フレーム矛盾検出
subtitleData.forEach((segment) => {
  if (segment.startFrame > segment.endFrame) {
    results.push({
      category: 'critical',
      id: segment.id,
      issue: 'フレーム矛盾',
      current: `startFrame: ${segment.startFrame}, endFrame: ${segment.endFrame}`,
    });
  }
});

// B. 順序矛盾検出
for (let i = 1; i < subtitleData.length; i++) {
  const prev = subtitleData[i - 1];
  const curr = subtitleData[i];

  if (curr.startFrame < prev.startFrame) {
    results.push({
      category: 'critical',
      id: curr.id,
      issue: '順序矛盾（前のセグメントより前に開始）',
      current: `前: ${prev.startFrame}, 現在: ${curr.startFrame}`,
    });
  }
}

// C. highlight不一致検出
subtitleData.forEach((segment) => {
  segment.highlight?.forEach((word) => {
    if (!segment.text.includes(word)) {
      results.push({
        category: 'warning',
        id: segment.id,
        issue: 'highlight不一致',
        current: `text: "${segment.text}", highlight: "${word}"`,
      });
    }
  });
});

// D. 複数行検出
subtitleData.forEach((segment) => {
  if (segment.text.includes('\n')) {
    results.push({
      category: 'warning',
      id: segment.id,
      issue: '複数行テロップ（1行に分割推奨）',
      current: segment.text.replace(/\n/g, ' / '),
    });
  }
});

// E. 音声認識誤変換検出
const fixPatterns = [
  { wrong: 'クロードコード', correct: 'Claude Code' },
  { wrong: 'クロード', correct: 'Claude' },
  { wrong: 'リモーション', correct: 'Remotion' },
  { wrong: 'エーアイ', correct: 'AI' },
];

subtitleData.forEach((segment) => {
  fixPatterns.forEach(({ wrong, correct }) => {
    if (segment.text.includes(wrong)) {
      results.push({
        category: 'warning',
        id: segment.id,
        issue: '固有名詞誤変換',
        current: segment.text,
        suggested: segment.text.replace(new RegExp(wrong, 'g'), correct),
      });
    }
  });
});

// 追加診断: 文字数チェック（15文字以上）
subtitleData.forEach((segment) => {
  if (segment.text.length >= 15) {
    results.push({
      category: 'info',
      id: segment.id,
      issue: '15文字以上の字幕',
      current: `${segment.text.length}文字: "${segment.text}"`,
    });
  }
});

// 追加診断: 表示時間チェック（0.5秒未満）
subtitleData.forEach((segment) => {
  const durationFrames = segment.endFrame - segment.startFrame;
  const durationSeconds = durationFrames / FPS;

  if (durationSeconds < 0.5) {
    results.push({
      category: 'warning',
      id: segment.id,
      issue: '表示時間が短い（0.5秒未満）',
      current: `${durationSeconds.toFixed(2)}秒 (${durationFrames}フレーム): "${segment.text}"`,
    });
  }
});

// スタイル分布集計
const styleDistribution = subtitleData.reduce((acc, segment) => {
  const style = segment.style;
  acc[style] = (acc[style] || 0) + 1;
  return acc;
}, {} as Record<string, number>);

// 結果出力
console.log('='.repeat(80));
console.log('字幕診断レポート');
console.log('='.repeat(80));
console.log();

// スタイル分布
console.log('📊 スタイル分布:');
Object.entries(styleDistribution).forEach(([style, count]) => {
  const percentage = ((count / subtitleData.length) * 100).toFixed(1);
  console.log(`  ${style}: ${count}個 (${percentage}%)`);
});
console.log();

// 問題分類
const critical = results.filter(r => r.category === 'critical');
const warnings = results.filter(r => r.category === 'warning');
const infos = results.filter(r => r.category === 'info');

if (critical.length > 0) {
  console.log('🔴 重大な問題（要修正）:');
  critical.forEach(r => {
    console.log(`  - id ${r.id}: ${r.issue}`);
    console.log(`    ${r.current}`);
    if (r.suggested) console.log(`    → ${r.suggested}`);
  });
  console.log();
}

if (warnings.length > 0) {
  console.log('🟡 改善推奨:');
  warnings.forEach(r => {
    console.log(`  - id ${r.id}: ${r.issue}`);
    console.log(`    ${r.current}`);
    if (r.suggested) console.log(`    → ${r.suggested}`);
  });
  console.log();
}

if (infos.length > 0) {
  console.log('🟢 情報（確認推奨）:');
  infos.slice(0, 10).forEach(r => {
    console.log(`  - id ${r.id}: ${r.issue}`);
    console.log(`    ${r.current}`);
  });
  if (infos.length > 10) {
    console.log(`  ... 他 ${infos.length - 10} 件`);
  }
  console.log();
}

if (results.length === 0) {
  console.log('✅ 問題は検出されませんでした。');
} else {
  console.log('='.repeat(80));
  console.log(`合計 ${results.length} 件の診断結果`);
  console.log('='.repeat(80));
}
