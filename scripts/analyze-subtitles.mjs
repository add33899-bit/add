import fs from 'fs';

const FPS = 30;

// subtitleData.ts を読み込んで解析
const fileContent = fs.readFileSync('/Applications/Youtube/34/src/Subtitles/subtitleData.ts', 'utf-8');

// 正規表現でセグメントデータを抽出
const segmentPattern = /\{\s*id:\s*(\d+),\s*text:\s*["']([^"']+)["'],\s*startFrame:\s*(\d+),\s*endFrame:\s*(\d+),\s*style:\s*['"](\w+)['"][^}]*highlight:\s*\[([^\]]*)\][^}]*animation:\s*['"](\w+)['"]/g;

const segments = [];
let match;

while ((match = segmentPattern.exec(fileContent)) !== null) {
  const [, id, text, startFrame, endFrame, style, highlightStr, animation] = match;

  // highlight配列をパース
  const highlights = highlightStr
    .split(',')
    .map(h => h.trim().replace(/^["']|["']$/g, ''))
    .filter(h => h.length > 0);

  segments.push({
    id: parseInt(id),
    text: text.replace(/\\n/g, '\n'), // エスケープされた改行を復元
    startFrame: parseInt(startFrame),
    endFrame: parseInt(endFrame),
    style,
    highlight: highlights,
    animation
  });
}

console.log(`解析したセグメント数: ${segments.length}`);
console.log();

// 診断結果を格納
const results = {
  critical: [],
  warning: [],
  info: []
};

// スタイル集計
const styleCount = {};
segments.forEach(s => {
  styleCount[s.style] = (styleCount[s.style] || 0) + 1;
});

// A. フレーム矛盾検出
segments.forEach(s => {
  if (s.startFrame > s.endFrame) {
    results.critical.push({
      id: s.id,
      issue: 'フレーム矛盾',
      detail: `startFrame: ${s.startFrame}, endFrame: ${s.endFrame}`
    });
  }
});

// B. 順序矛盾検出
for (let i = 1; i < segments.length; i++) {
  const prev = segments[i - 1];
  const curr = segments[i];

  if (curr.startFrame < prev.startFrame) {
    results.critical.push({
      id: curr.id,
      issue: '順序矛盾（前のセグメントより前に開始）',
      detail: `前: ${prev.startFrame}, 現在: ${curr.startFrame}`
    });
  }
}

// C. highlight不一致検出
segments.forEach(s => {
  s.highlight.forEach(word => {
    if (!s.text.includes(word)) {
      results.warning.push({
        id: s.id,
        issue: 'highlight不一致',
        detail: `text: "${s.text}", highlight: "${word}"`
      });
    }
  });
});

// D. 複数行検出
segments.forEach(s => {
  if (s.text.includes('\n')) {
    results.warning.push({
      id: s.id,
      issue: '複数行テロップ（1行に分割推奨）',
      detail: s.text.replace(/\n/g, ' / ')
    });
  }
});

// E. 固有名詞誤変換検出
const fixPatterns = [
  { wrong: 'クロードコード', correct: 'Claude Code' },
  { wrong: 'クロード', correct: 'Claude' },
  { wrong: 'リモーション', correct: 'Remotion' },
  { wrong: 'エーアイ', correct: 'AI' },
];

segments.forEach(s => {
  fixPatterns.forEach(({ wrong, correct }) => {
    if (s.text.includes(wrong)) {
      results.warning.push({
        id: s.id,
        issue: '固有名詞誤変換',
        detail: `"${wrong}" → "${correct}"`,
        current: s.text,
        suggested: s.text.replace(new RegExp(wrong, 'g'), correct)
      });
    }
  });
});

// F. 文字数チェック（15文字以上）
segments.forEach(s => {
  if (s.text.length >= 15) {
    results.info.push({
      id: s.id,
      issue: '15文字以上の字幕',
      detail: `${s.text.length}文字: "${s.text}"`
    });
  }
});

// G. 表示時間チェック（0.5秒未満）
segments.forEach(s => {
  const durationFrames = s.endFrame - s.startFrame;
  const durationSeconds = durationFrames / FPS;

  if (durationSeconds < 0.5) {
    results.warning.push({
      id: s.id,
      issue: '表示時間が短い（0.5秒未満）',
      detail: `${durationSeconds.toFixed(2)}秒 (${durationFrames}フレーム): "${s.text}"`
    });
  }
});

// H. animation/styleの不一致検出
segments.forEach(s => {
  const expectedAnimation = ['warning', 'success', 'emphasis', 'red', 'blue', 'gold'].includes(s.style)
    ? 'slideIn'
    : 'fadeOnly';

  if (s.animation !== expectedAnimation) {
    results.info.push({
      id: s.id,
      issue: 'animation設定の確認',
      detail: `style: ${s.style}, animation: ${s.animation} (期待値: ${expectedAnimation})`
    });
  }
});

// レポート出力
console.log('='.repeat(80));
console.log('字幕診断レポート');
console.log('='.repeat(80));
console.log();

// 1. スタイル分布
console.log('📊 1. スタイル分布:');
Object.entries(styleCount)
  .sort((a, b) => b[1] - a[1])
  .forEach(([style, count]) => {
    const percentage = ((count / segments.length) * 100).toFixed(1);
    console.log(`  ${style}: ${count}個 (${percentage}%)`);
  });
console.log();

// 2. 文字数チェック
const long = results.info.filter(r => r.issue === '15文字以上の字幕');
console.log(`📏 2. 文字数チェック (15文字以上): ${long.length}件`);
if (long.length > 0) {
  long.slice(0, 5).forEach(r => {
    console.log(`  - id ${r.id}: ${r.detail}`);
  });
  if (long.length > 5) {
    console.log(`  ... 他 ${long.length - 5} 件`);
  }
}
console.log();

// 3. 表示時間チェック
const short = results.warning.filter(r => r.issue === '表示時間が短い（0.5秒未満）');
console.log(`⏱️  3. 表示時間チェック (0.5秒未満): ${short.length}件`);
if (short.length > 0) {
  short.slice(0, 5).forEach(r => {
    console.log(`  - id ${r.id}: ${r.detail}`);
  });
  if (short.length > 5) {
    console.log(`  ... 他 ${short.length - 5} 件`);
  }
}
console.log();

// 4. テキストの誤変換チェック
const typos = results.warning.filter(r => r.issue === '固有名詞誤変換');
console.log(`🔤 4. テキストの誤変換チェック: ${typos.length}件`);
if (typos.length > 0) {
  typos.forEach(r => {
    console.log(`  - id ${r.id}: ${r.detail}`);
    console.log(`    現在: "${r.current}"`);
    console.log(`    提案: "${r.suggested}"`);
  });
}
console.log();

// 5. highlight配列の確認
const highlightIssues = results.warning.filter(r => r.issue === 'highlight不一致');
console.log(`🎯 5. highlight配列の確認: ${highlightIssues.length}件`);
if (highlightIssues.length > 0) {
  highlightIssues.forEach(r => {
    console.log(`  - id ${r.id}: ${r.detail}`);
  });
}
console.log();

// 重大な問題
if (results.critical.length > 0) {
  console.log('🔴 重大な問題（要修正）:');
  results.critical.forEach(r => {
    console.log(`  - id ${r.id}: ${r.issue}`);
    console.log(`    ${r.detail}`);
  });
  console.log();
}

// その他の警告
const otherWarnings = results.warning.filter(r =>
  !['表示時間が短い（0.5秒未満）', '固有名詞誤変換', 'highlight不一致'].includes(r.issue)
);
if (otherWarnings.length > 0) {
  console.log('🟡 その他の警告:');
  otherWarnings.slice(0, 10).forEach(r => {
    console.log(`  - id ${r.id}: ${r.issue}`);
    console.log(`    ${r.detail}`);
  });
  if (otherWarnings.length > 10) {
    console.log(`  ... 他 ${otherWarnings.length - 10} 件`);
  }
  console.log();
}

console.log('='.repeat(80));
console.log(`合計 ${results.critical.length + results.warning.length + results.info.length} 件の診断結果`);
console.log('  🔴 重大: ' + results.critical.length);
console.log('  🟡 警告: ' + results.warning.length);
console.log('  🟢 情報: ' + results.info.length);
console.log('='.repeat(80));

if (results.critical.length === 0 && results.warning.length === 0) {
  console.log('✅ 重大な問題・警告はありません。');
} else {
  console.log();
  console.log('修正が必要な項目があります。修正を実行しますか？');
}
