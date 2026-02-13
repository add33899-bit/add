/**
 * 画像プロンプトを一括生成するスクリプト
 */

import { writeFileSync, mkdirSync } from 'fs';
import { join } from 'path';

const FPS = 30;

// プロンプトデータ定義
interface PromptData {
  id: string;
  number: number;
  title: string;
  startSec: number;
  endSec: number;
  subtitleText: string;
  keyPhrase: string;
  type: 'infographic' | 'photo';
  scene: string;
  visualConcept: string;
  bgGradient: string;
  mainIcon: string;
  subText?: string;
}

// 全52枚のプロンプトデータ
const promptsData: PromptData[] = [
  // イントロ
  {
    id: '001',
    number: 1,
    title: 'イントロ - 2026年副業失敗',
    startSec: 0,
    endSec: 5,
    subtitleText: '2026年 副業で 失敗する人が増えてます',
    keyPhrase: '2026年',
    type: 'infographic',
    scene: '年号と警告',
    visualConcept: '警告・注意',
    bgGradient: 'Dark red to black gradient',
    mainIcon: 'Warning triangle icon',
    subText: '副業失敗者増加',
  },

  // AI美女失敗事例
  {
    id: '002',
    number: 2,
    title: 'AI美女で収益激減',
    startSec: 100,
    endSec: 110,
    subtitleText: '月12万円から月2000円 60分の1',
    keyPhrase: '60分の1',
    type: 'infographic',
    scene: '収益激減',
    visualConcept: '劇的な減少',
    bgGradient: 'Dark red to black gradient',
    mainIcon: 'Large downward arrow',
    subText: '12万円→2000円',
  },

  // セクション: 避けるべき副業
  {
    id: '003',
    number: 3,
    title: 'セクション: 避けるべき副業3選',
    startSec: 195,
    endSec: 205,
    subtitleText: '【避けるべき副業3選】',
    keyPhrase: 'NG副業3つ',
    type: 'infographic',
    scene: 'セクション見出し',
    visualConcept: '禁止・NG',
    bgGradient: 'Dark red to orange gradient',
    mainIcon: 'Large X mark or prohibited symbol',
    subText: '絶対避けて',
  },

  // ①データ入力
  {
    id: '004',
    number: 4,
    title: '①データ入力',
    startSec: 210,
    endSec: 220,
    subtitleText: '①データ入力',
    keyPhrase: '①データ入力',
    type: 'infographic',
    scene: 'NG副業その1',
    visualConcept: '番号バッジ+NG記号',
    bgGradient: 'Dark gray gradient',
    mainIcon: 'Number ① circle badge with X mark',
    subText: 'スキル不要',
  },

  // 時給150円
  {
    id: '005',
    number: 5,
    title: 'データ入力の時給',
    startSec: 242,
    endSec: 252,
    subtitleText: '時給150円',
    keyPhrase: '時給150円',
    type: 'infographic',
    scene: '極端に低い時給',
    visualConcept: 'ショッキングな低単価',
    bgGradient: 'Dark red gradient',
    mainIcon: 'Shocked emoji with yen symbol',
    subText: 'コンビニの1/6',
  },

  // ②アンケートモニター
  {
    id: '006',
    number: 6,
    title: '②アンケートモニター',
    startSec: 256,
    endSec: 266,
    subtitleText: '②アンケートモニター',
    keyPhrase: '②アンケート',
    type: 'infographic',
    scene: 'NG副業その2',
    visualConcept: '番号バッジ+NG記号',
    bgGradient: 'Dark gray gradient',
    mainIcon: 'Number ② circle badge with X mark',
    subText: 'スキマ時間',
  },

  // 時給80円
  {
    id: '007',
    number: 7,
    title: 'アンケートの時給',
    startSec: 270,
    endSec: 280,
    subtitleText: '時給換算すると80円〜100円',
    keyPhrase: '時給80円',
    type: 'infographic',
    scene: '信じられない低単価',
    visualConcept: 'ショッキングな低時給',
    bgGradient: 'Dark red to black gradient',
    mainIcon: 'Shocked emoji with coins',
    subText: '物理的に無理',
  },

  // ③AI美女
  {
    id: '008',
    number: 8,
    title: '③AI美女・AIショート動画',
    startSec: 279,
    endSec: 289,
    subtitleText: '③AI美女・AIショート動画',
    keyPhrase: '③AI美女',
    type: 'infographic',
    scene: 'NG副業その3',
    visualConcept: '番号バッジ+NG記号',
    bgGradient: 'Dark red gradient',
    mainIcon: 'Number ③ circle badge with X mark',
    subText: '一番厄介',
  },

  // 自分で集客
  {
    id: '009',
    number: 9,
    title: 'AI美女の問題点',
    startSec: 295,
    endSec: 305,
    subtitleText: 'そもそも 自分で集客しないといけない',
    keyPhrase: '集客必須',
    type: 'infographic',
    scene: 'ハードルの高さ',
    visualConcept: '集客の難しさ',
    bgGradient: 'Dark orange gradient',
    mainIcon: 'Megaphone icon with difficulty symbol',
    subText: 'マーケ知識必要',
  },

  // 避けるべき副業の共通点
  {
    id: '010',
    number: 10,
    title: '避けるべき副業の共通点',
    startSec: 368,
    endSec: 378,
    subtitleText: '避けるべき副業の共通点 共通点は3つ',
    keyPhrase: '共通点3つ',
    type: 'infographic',
    scene: '問題点のまとめ',
    visualConcept: '3つの共通点',
    bgGradient: 'Dark red to orange gradient',
    mainIcon: 'Three warning icons',
    subText: '全部NG理由',
  },

  // おすすめ副業セクション
  {
    id: '011',
    number: 11,
    title: 'おすすめ副業2つ',
    startSec: 404,
    endSec: 414,
    subtitleText: '【今日紹介するおすすめ副業2つ】',
    keyPhrase: 'おすすめ2つ',
    type: 'infographic',
    scene: 'セクション見出し',
    visualConcept: 'ポジティブ転換',
    bgGradient: 'Dark blue to gold gradient',
    mainIcon: 'Two stars or checkmarks',
    subText: '稼げる副業',
  },

  // AIライティング
  {
    id: '012',
    number: 12,
    title: 'AIライティング',
    startSec: 412,
    endSec: 422,
    subtitleText: 'AIライティングとAI同人販売',
    keyPhrase: 'AIライティング',
    type: 'infographic',
    scene: '推奨副業その1',
    visualConcept: 'ライティングアイコン',
    bgGradient: 'Dark blue gradient',
    mainIcon: 'Document/pen icon with AI chip',
    subText: '記事を書く',
  },

  // AI同人販売
  {
    id: '013',
    number: 13,
    title: 'AI同人販売',
    startSec: 412,
    endSec: 422,
    subtitleText: 'AIライティングとAI同人販売',
    keyPhrase: 'AI同人',
    type: 'infographic',
    scene: '推奨副業その2',
    visualConcept: '画像販売アイコン',
    bgGradient: 'Dark purple gradient',
    mainIcon: 'Image/art icon with AI chip',
    subText: '画像を売る',
  },

  // おすすめの共通点
  {
    id: '014',
    number: 14,
    title: 'おすすめの共通点',
    startSec: 424,
    endSec: 434,
    subtitleText: '共通点があります',
    keyPhrase: '3つの強み',
    type: 'infographic',
    scene: '成功要因',
    visualConcept: '3つの利点',
    bgGradient: 'Dark green to gold gradient',
    mainIcon: 'Three green checkmarks',
    subText: '確実+積上+集客不要',
  },

  // おすすめ①セクション
  {
    id: '015',
    number: 15,
    title: 'セクション: AIライティング',
    startSec: 457,
    endSec: 467,
    subtitleText: '【おすすめ①：AIライティング】',
    keyPhrase: '①ライティング',
    type: 'infographic',
    scene: 'セクション見出し',
    visualConcept: '番号バッジ',
    bgGradient: 'Dark blue gradient',
    mainIcon: 'Number ① circle badge with pen icon',
    subText: '記事作成',
  },

  // AIで時短
  {
    id: '016',
    number: 16,
    title: 'AI活用で作業時間半分',
    startSec: 480,
    endSec: 490,
    subtitleText: 'AIで作業時間が半分になる',
    keyPhrase: '時間半分',
    type: 'infographic',
    scene: '効率化',
    visualConcept: '時短効果',
    bgGradient: 'Dark cyan gradient',
    mainIcon: 'Clock with lightning bolt',
    subText: '3時間→1.5時間',
  },

  // 単価上昇
  {
    id: '017',
    number: 17,
    title: 'ライティング単価',
    startSec: 524,
    endSec: 534,
    subtitleText: '文字単価3円で3000文字なら 1記事9000円',
    keyPhrase: '時給9000円',
    type: 'infographic',
    scene: '高時給化',
    visualConcept: '単価上昇',
    bgGradient: 'Dark gold gradient',
    mainIcon: 'Yen symbol with upward arrow',
    subText: '3円×3000字',
  },

  // 収益目安
  {
    id: '018',
    number: 18,
    title: 'ライティング収益目安',
    startSec: 545,
    endSec: 555,
    subtitleText: '1ヶ月目：1万〜2万円 3ヶ月目：3万〜5万円 6ヶ月目：5万〜10万円',
    keyPhrase: '月1〜10万',
    type: 'infographic',
    scene: '収入推移',
    visualConcept: '段階的成長',
    bgGradient: 'Dark green to gold gradient',
    mainIcon: 'Upward staircase with yen symbols',
    subText: '6ヶ月で10万',
  },

  // 受講生実例
  {
    id: '019',
    number: 19,
    title: '受講生実例: ライティング',
    startSec: 557,
    endSec: 567,
    subtitleText: '受講生の実例： ライティングで月10万円',
    keyPhrase: '実例：月10万',
    type: 'infographic',
    scene: '成功事例',
    visualConcept: '実績証明',
    bgGradient: 'Dark blue to gold gradient',
    mainIcon: 'Person icon with success badge',
    subText: '32歳女性',
  },

  // ブログから転換
  {
    id: '020',
    number: 20,
    title: 'ブログ月500円→ライティング月10万',
    startSec: 652,
    endSec: 662,
    subtitleText: 'ブログで半年やって 月500円だった人が ライティングに切り替えて 1年で月10万円',
    keyPhrase: '500円→10万',
    type: 'infographic',
    scene: '劇的変化',
    visualConcept: '大逆転',
    bgGradient: 'Dark red to gold gradient',
    mainIcon: 'Upward arrow with dramatic increase',
    subText: '200倍に',
  },

  // AIで効率3倍
  {
    id: '021',
    number: 21,
    title: 'AI活用で効率3倍',
    startSec: 695,
    endSec: 705,
    subtitleText: 'AIを使うようになってから 効率が3倍になった',
    keyPhrase: '効率3倍',
    type: 'infographic',
    scene: 'AI効果',
    visualConcept: '生産性向上',
    bgGradient: 'Dark cyan to blue gradient',
    mainIcon: 'AI chip with multiplication symbol ×3',
    subText: 'ChatGPT活用',
  },

  // おすすめ②セクション
  {
    id: '022',
    number: 22,
    title: 'セクション: AI同人販売',
    startSec: 705,
    endSec: 715,
    subtitleText: '【おすすめ②：AI同人販売】',
    keyPhrase: '②AI同人',
    type: 'infographic',
    scene: 'セクション見出し',
    visualConcept: '番号バッジ',
    bgGradient: 'Dark purple gradient',
    mainIcon: 'Number ② circle badge with art icon',
    subText: '画像販売',
  },

  // 僕の主力
  {
    id: '023',
    number: 23,
    title: '僕の主力事業',
    startSec: 720,
    endSec: 730,
    subtitleText: 'これは僕の主力でもあります 今も月30〜60万円くらい 稼いでます',
    keyPhrase: '月30〜60万',
    type: 'infographic',
    scene: '高収益実績',
    visualConcept: '大きな収入',
    bgGradient: 'Dark gold to red gradient',
    mainIcon: 'Large yen symbol with crown',
    subText: '馬井の実績',
  },

  // プラットフォーム依存しない
  {
    id: '024',
    number: 24,
    title: 'プラットフォーム依存なし',
    startSec: 735,
    endSec: 745,
    subtitleText: 'プラットフォームに依存しない',
    keyPhrase: '集客不要',
    type: 'infographic',
    scene: '決定的な違い',
    visualConcept: '集客の負担ゼロ',
    bgGradient: 'Dark green gradient',
    mainIcon: 'Checkmark over marketplace icon',
    subText: 'お客様は既に',
  },

  // AI美女との違い
  {
    id: '025',
    number: 25,
    title: 'AI美女・AI ショート動画との違い',
    startSec: 740,
    endSec: 750,
    subtitleText: 'ここが 「AI美女」「AIショート動画」 との決定的な違いです',
    keyPhrase: '決定的な違い',
    type: 'infographic',
    scene: '対比',
    visualConcept: 'NG vs OK',
    bgGradient: 'Dark blue to green gradient',
    mainIcon: 'X mark vs checkmark comparison',
    subText: '集客の有無',
  },

  // 作ったものが売れ続ける
  {
    id: '026',
    number: 26,
    title: '資産型の強み',
    startSec: 807,
    endSec: 817,
    subtitleText: '作ったものが売れ続ける これが最大の強み',
    keyPhrase: '資産型',
    type: 'infographic',
    scene: '継続収入',
    visualConcept: '積み上げ効果',
    bgGradient: 'Dark purple to gold gradient',
    mainIcon: 'Stacked coins or building blocks',
    subText: 'ずっと売れる',
  },

  // 過去作も売れる
  {
    id: '027',
    number: 27,
    title: '新作で過去作も売れる',
    startSec: 828,
    endSec: 838,
    subtitleText: '新作を出すと 過去作も一緒に売れる',
    keyPhrase: '相乗効果',
    type: 'infographic',
    scene: '複利効果',
    visualConcept: '連鎖販売',
    bgGradient: 'Dark green to teal gradient',
    mainIcon: 'Connected chain of products',
    subText: '20冊が連動',
  },

  // AI同人収益目安
  {
    id: '028',
    number: 28,
    title: 'AI同人販売 収益目安',
    startSec: 845,
    endSec: 855,
    subtitleText: '2ヶ月目：1万〜3万円 3ヶ月目：5万〜10万円 6ヶ月目：10万〜20万円',
    keyPhrase: '月10〜20万',
    type: 'infographic',
    scene: '収入推移',
    visualConcept: '急成長',
    bgGradient: 'Dark purple to gold gradient',
    mainIcon: 'Exponential growth curve',
    subText: '6ヶ月で20万',
  },

  // 受講生実例: AI同人
  {
    id: '029',
    number: 29,
    title: '受講生実例: AI同人販売',
    startSec: 857,
    endSec: 867,
    subtitleText: '受講生の実例： AI同人販売で月18万円',
    keyPhrase: '実例：月18万',
    type: 'infographic',
    scene: '成功事例',
    visualConcept: '実績証明',
    bgGradient: 'Dark purple to gold gradient',
    mainIcon: 'Person icon with success badge',
    subText: '29歳男性',
  },

  // アンケートから転換
  {
    id: '030',
    number: 30,
    title: 'アンケート1500円→AI同人18万',
    startSec: 962,
    endSec: 972,
    subtitleText: 'アンケートで 月1500円だった人が AI同人販売に切り替えて 1年で月18万円',
    keyPhrase: '1500円→18万',
    type: 'infographic',
    scene: '劇的変化',
    visualConcept: '大逆転',
    bgGradient: 'Dark red to gold gradient',
    mainIcon: 'Upward arrow with dramatic increase',
    subText: '120倍に',
  },

  // 積み上がる実感
  {
    id: '031',
    number: 31,
    title: '作品が積み上がる',
    startSec: 975,
    endSec: 985,
    subtitleText: '作ったものが積み上がっていく 5冊目を出した頃から 毎月何もしなくても 10万円以上入るようになった',
    keyPhrase: '積み上げ型',
    type: 'infographic',
    scene: '資産構築',
    visualConcept: '積み重ね',
    bgGradient: 'Dark green to gold gradient',
    mainIcon: 'Building blocks stacking up',
    subText: '5冊目から加速',
  },

  // どっちを選ぶかセクション
  {
    id: '032',
    number: 32,
    title: 'どっちを選べばいい？',
    startSec: 990,
    endSec: 1000,
    subtitleText: '【どっちを選べばいい？】',
    keyPhrase: 'どっち？',
    type: 'infographic',
    scene: 'セクション見出し',
    visualConcept: '選択',
    bgGradient: 'Dark orange gradient',
    mainIcon: 'Two paths with question mark',
    subText: '選び方',
  },

  // 確実な収入ならライティング
  {
    id: '033',
    number: 33,
    title: '確実な収入→ライティング',
    startSec: 1000,
    endSec: 1010,
    subtitleText: '毎月確実に収入が欲しいなら → AIライティング',
    keyPhrase: '確実収入',
    type: 'infographic',
    scene: '選択肢A',
    visualConcept: '安定志向',
    bgGradient: 'Dark blue gradient',
    mainIcon: 'Steady flow arrow with yen',
    subText: 'ライティング',
  },

  // 資産を積むなら同人
  {
    id: '034',
    number: 34,
    title: '資産積上げ→AI同人',
    startSec: 1023,
    endSec: 1033,
    subtitleText: '長期的に 資産を積み上げたいなら → AI同人販売',
    keyPhrase: '資産積上',
    type: 'infographic',
    scene: '選択肢B',
    visualConcept: '長期志向',
    bgGradient: 'Dark purple gradient',
    mainIcon: 'Building/stacking icon',
    subText: 'AI同人',
  },

  // ウマが合う方
  {
    id: '035',
    number: 35,
    title: 'ウマが合う方を選ぶ',
    startSec: 1045,
    endSec: 1055,
    subtitleText: '正解は「ウマが合う方」',
    keyPhrase: 'ウマが合う',
    type: 'infographic',
    scene: '最適解',
    visualConcept: '相性',
    bgGradient: 'Dark brown to gold gradient',
    mainIcon: 'Cute horse icon with heart',
    subText: '馬だけに',
  },

  // 両方やるのが最強
  {
    id: '036',
    number: 36,
    title: '両方やるのが最強',
    startSec: 1080,
    endSec: 1090,
    subtitleText: '両方やるのが最強です',
    keyPhrase: '両方最強',
    type: 'infographic',
    scene: '最適戦略',
    visualConcept: 'ハイブリッド',
    bgGradient: 'Dark gold to bright yellow gradient',
    mainIcon: 'Two icons combined with crown',
    subText: '労働+資産',
  },

  // 年収150万アップ
  {
    id: '037',
    number: 37,
    title: '両方で年収150万アップ',
    startSec: 1100,
    endSec: 1110,
    subtitleText: '1年で年収150万円以上アップ してる人が多いです',
    keyPhrase: '+150万',
    type: 'infographic',
    scene: '最大成果',
    visualConcept: '大幅増収',
    bgGradient: 'Dark gold to red gradient',
    mainIcon: 'Large yen symbol with +150万',
    subText: '両方組合せ',
  },

  // まとめセクション
  {
    id: '038',
    number: 38,
    title: 'まとめセクション',
    startSec: 1110,
    endSec: 1120,
    subtitleText: '【まとめ】',
    keyPhrase: 'まとめ',
    type: 'infographic',
    scene: 'セクション見出し',
    visualConcept: '総括',
    bgGradient: 'Dark purple to blue gradient',
    mainIcon: 'Summary/checklist icon',
    subText: '今日の話',
  },

  // 避けるべき副業まとめ
  {
    id: '039',
    number: 39,
    title: '2026年避けるべき副業',
    startSec: 1120,
    endSec: 1130,
    subtitleText: '2026年避けるべき副業 データ入力アンケート AI美女・AIショート動画',
    keyPhrase: 'NG副業',
    type: 'infographic',
    scene: '避けるべきまとめ',
    visualConcept: '禁止リスト',
    bgGradient: 'Dark red gradient',
    mainIcon: 'Three X marks',
    subText: '全部時間の無駄',
  },

  // おすすめ副業まとめ
  {
    id: '040',
    number: 40,
    title: '2026年おすすめ副業',
    startSec: 1135,
    endSec: 1145,
    subtitleText: '2026年特におすすめの副業 今日紹介したのは ライティングとAI同人販売',
    keyPhrase: 'おすすめ2つ',
    type: 'infographic',
    scene: '推奨リスト',
    visualConcept: '成功リスト',
    bgGradient: 'Dark blue to gold gradient',
    mainIcon: 'Two green checkmarks',
    subText: 'ライティング+同人',
  },

  // 150倍の差
  {
    id: '041',
    number: 41,
    title: '150倍の差',
    startSec: 1155,
    endSec: 1165,
    subtitleText: '間違った副業で 1年消耗して1万円 正しい副業を選んで 1年続けて150万円 150倍の差',
    keyPhrase: '150倍の差',
    type: 'infographic',
    scene: '劇的な違い',
    visualConcept: '比較',
    bgGradient: 'Dark red to gold gradient',
    mainIcon: 'Comparison: 1万 vs 150万',
    subText: '選択が全て',
  },

  // 2026年の選択
  {
    id: '042',
    number: 42,
    title: '2026年の選択',
    startSec: 1165,
    endSec: 1175,
    subtitleText: '2026年 あなたはどちらを選びますか？',
    keyPhrase: 'あなたの選択',
    type: 'infographic',
    scene: '問いかけ',
    visualConcept: '決断の時',
    bgGradient: 'Dark blue to bright cyan gradient',
    mainIcon: 'Two paths with YOU at center',
    subText: 'さぁ、決めよう',
  },

  // 公式LINE案内
  {
    id: '043',
    number: 43,
    title: '公式LINE特典',
    startSec: 1175,
    endSec: 1185,
    subtitleText: '僕の公式LINEで 2つのプレゼントを 用意してます',
    keyPhrase: '特典2つ',
    type: 'infographic',
    scene: 'CTA',
    visualConcept: 'プレゼント',
    bgGradient: 'Dark green to gold gradient',
    mainIcon: 'Gift box icon with number 2',
    subText: '無料特典',
  },

  // AI副業診断ツール
  {
    id: '044',
    number: 44,
    title: 'AI副業診断ツール',
    startSec: 1185,
    endSec: 1195,
    subtitleText: '1つ目：AI副業診断ツール',
    keyPhrase: '診断ツール',
    type: 'infographic',
    scene: '特典1',
    visualConcept: '診断',
    bgGradient: 'Dark cyan gradient',
    mainIcon: 'Checklist/quiz icon',
    subText: '1分で診断',
  },

  // AI副業大百科
  {
    id: '045',
    number: 45,
    title: 'AI副業大百科',
    startSec: 1196,
    endSec: 1206,
    subtitleText: '2つ目：AI副業大百科',
    keyPhrase: '大百科',
    type: 'infographic',
    scene: '特典2',
    visualConcept: 'ガイドブック',
    bgGradient: 'Dark purple to blue gradient',
    mainIcon: 'Book/encyclopedia icon',
    subText: '10種類以上',
  },

  // 概要欄からLINE登録
  {
    id: '046',
    number: 46,
    title: 'LINE登録案内',
    startSec: 1215,
    endSec: 1225,
    subtitleText: '概要欄にリンク貼っておくので 欲しい人は 登録してください',
    keyPhrase: 'LINE登録',
    type: 'infographic',
    scene: 'CTA強調',
    visualConcept: '行動促進',
    bgGradient: 'Dark green gradient',
    mainIcon: 'LINE icon with arrow pointing down',
    subText: '概要欄から',
  },

  // 無料安心
  {
    id: '047',
    number: 47,
    title: '無料で安心',
    startSec: 1225,
    endSec: 1235,
    subtitleText: '無料だし 変な押し売りは一切ないんで 安心してどうぞ',
    keyPhrase: '無料・安心',
    type: 'infographic',
    scene: '安心感',
    visualConcept: '信頼',
    bgGradient: 'Dark blue gradient',
    mainIcon: 'Shield with checkmark',
    subText: '押売なし',
  },

  // 何を選ぶかが大事
  {
    id: '048',
    number: 48,
    title: '大事なのは何を選ぶか',
    startSec: 1240,
    endSec: 1250,
    subtitleText: '大事なのは「何を選ぶか」',
    keyPhrase: '選択が命',
    type: 'infographic',
    scene: '重要メッセージ',
    visualConcept: '決断',
    bgGradient: 'Dark orange to red gradient',
    mainIcon: 'Pointing finger at choice',
    subText: '選択で決まる',
  },

  // 2026年一緒に頑張ろう
  {
    id: '049',
    number: 49,
    title: '2026年一緒に',
    startSec: 1244,
    endSec: 1254,
    subtitleText: '2026年一緒に頑張りましょう',
    keyPhrase: '一緒に頑張ろう',
    type: 'infographic',
    scene: '励まし',
    visualConcept: '仲間',
    bgGradient: 'Dark blue to bright blue gradient',
    mainIcon: 'Hands joining or fist bump',
    subText: '2026年',
  },

  // ウマい副業をウマく
  {
    id: '050',
    number: 50,
    title: 'ウマい副業をウマく',
    startSec: 1254,
    endSec: 1264,
    subtitleText: 'ウマい副業を選んで ウマく稼いでください 馬だけに',
    keyPhrase: 'ウマく稼ぐ',
    type: 'infographic',
    scene: 'ダジャレ締め',
    visualConcept: '馬ダジャレ',
    bgGradient: 'Dark brown to gold gradient',
    mainIcon: 'Cute horse with money',
    subText: '馬だけに',
  },

  // エンディング1
  {
    id: '051',
    number: 51,
    title: 'それではまた',
    startSec: 1264,
    endSec: 1274,
    subtitleText: 'それではまた 次の動画で会いましょう',
    keyPhrase: 'また次回',
    type: 'infographic',
    scene: 'エンディング',
    visualConcept: 'バイバイ',
    bgGradient: 'Dark blue to purple gradient',
    mainIcon: 'Waving hand or see you icon',
    subText: '次回もお楽しみに',
  },

  // エンディング2
  {
    id: '052',
    number: 52,
    title: '以上馬井でした',
    startSec: 1274,
    endSec: 1284,
    subtitleText: '以上馬井でした',
    keyPhrase: '馬井',
    type: 'infographic',
    scene: 'サイン',
    visualConcept: 'ロゴ・名前',
    bgGradient: 'Dark brown to black gradient',
    mainIcon: 'Horse logo or name plate',
    subText: 'UMAI',
  },
];

// Markdownファイル生成
const generatePromptFiles = () => {
  const promptsDir = join(process.cwd(), 'src', 'InsertImage', 'prompts');

  // ディレクトリ作成
  try {
    mkdirSync(promptsDir, { recursive: true });
  } catch (e) {
    // Already exists
  }

  promptsData.forEach((data) => {
    const filename = `${data.id}_${data.type}_${data.title.replace(/[^a-zA-Z0-9]/g, '_')}.md`;
    const filepath = join(promptsDir, filename);

    const startFrame = data.startSec * FPS;
    const endFrame = data.endSec * FPS;
    const imageName = `${String(data.startSec).padStart(4, '0')}s-${String(data.endSec).padStart(4, '0')}s_${data.title.replace(/[^a-zA-Z0-9]/g, '_')}.png`;

    const content = `# ${data.id}: ${data.title}

**タイミング**: ${data.startSec}s-${data.endSec}s (フレーム ${startFrame}-${endFrame})
**字幕テキスト**: ${data.subtitleText}
**日本語キーフレーズ**: ${data.keyPhrase}
**タイプ**: ${data.type}
**生成画像名**: \`${imageName}\`

## プロンプト

\`\`\`
Japanese YouTube tutorial ${data.type} slide${data.type === 'photo' ? '' : ' with ' + data.scene + ' theme'}.

STYLE:
- Background: ${data.bgGradient}
- Text color: White${data.type === 'infographic' ? ' with bold emphasis' : ''}
- Design: ${data.visualConcept}
- Aspect ratio: 16:9 landscape

CONTENT:
- ${data.mainIcon}
- Main Japanese text (VERY LARGE, centered, bold): "${data.keyPhrase}"
${data.subText ? `- Sub text: "${data.subText}"\n` : ''}- No English text

CRITICAL: The Japanese characters "${data.keyPhrase}" must be clearly visible, large, and readable. This is the most important element.
\`\`\`
`;

    writeFileSync(filepath, content);
    console.log(`✓ ${filename}`);
  });

  console.log(`\n全${promptsData.length}件のプロンプトを生成しました。`);
};

// 実行
generatePromptFiles();
