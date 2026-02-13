import fs from 'fs';

// Read the original file
const filePath = '/Applications/Youtube/31/src/Subtitles/subtitleData.ts';
const content = fs.readFileSync(filePath, 'utf-8');

// Parse all subtitle entries
const entryRegex = /\{\s*id:\s*(\d+),\s*text:\s*"([^"]*)",\s*startFrame:\s*(\d+),\s*endFrame:\s*(\d+),\s*style:\s*'[^']*'\s*as\s*const,\s*highlight:\s*\[\],\s*animation:\s*'[^']*'\s*as\s*const,?\s*\}/gs;

const entries = [];
let match;
while ((match = entryRegex.exec(content)) !== null) {
  entries.push({
    id: parseInt(match[1]),
    text: match[2],
    startFrame: parseInt(match[3]),
    endFrame: parseInt(match[4]),
  });
}

console.log(`Parsed ${entries.length} entries`);

// Build id -> text map
const textMap = {};
for (const e of entries) {
  textMap[e.id] = e.text;
}

// ============================================================
// STYLE CLASSIFICATION
// ============================================================

// Step 1: Keyword-based classification
function classifyByKeywords(text) {
  // RED keywords
  if (text.includes('赤字')) return 'red';
  if (text.includes('段ボール')) return 'red';
  if (text.includes('飽和')) return 'red';
  if (text.includes('薄い')) return 'red';
  if (text.includes('しんどい')) return 'red';
  if (text.includes('驚き屋')) return 'red';
  if (text.includes('バラバラ')) return 'red';

  // BLUE keywords
  if (text.includes('怖い')) return 'blue';
  if (text.includes('うんざり')) return 'blue';

  // GOLD keywords (with negative exclusion)
  if (text.includes('売れ')) {
    // Exclude negative forms
    if (text.includes('売れない') || text.includes('売れません') ||
        text.includes('売れにくい') || text.includes('売れなかった')) {
      return null;
    }
    return 'gold';
  }
  if (text.includes('万円')) return 'gold';
  if (text.includes('報酬')) return 'gold';
  if (text.includes('副収入') || text.includes('復収入')) return 'gold';
  if (text.includes('ドル')) return 'gold';
  if (text.includes('自動') && !text.includes('自動字幕')) return 'gold';

  return null;
}

// Step 2: Apply keyword-based styles
const styled = entries.map(entry => ({
  ...entry,
  style: classifyByKeywords(entry.text) || 'normal',
}));

// Step 3: Manual overrides for contextual accuracy
// Verified against actual id-to-text mapping
const overrides = {};

// ===== 冒頭 (ids 1-30) =====
overrides[7] = 'blue';    // 「で結局なにができるの？」
overrides[8] = 'blue';    // 「どうやってお金にするの？」
overrides[9] = 'blue';    // 「具体的に何をすればいいの？」
overrides[12] = 'red';    // 「このAIやばいです！」 (驚き屋 example)
overrides[13] = 'red';    // 「こんな画像が作れます！」
overrides[14] = 'red';    // 「革命です！」
overrides[22] = 'red';    // 驚かせて終わり
overrides[23] = 'red';    // 視聴者は「すごい」と思って
overrides[24] = 'red';    // ツールに登録して満足して終わる
overrides[25] = 'red';    // でも収益は1円も増えてない
overrides[26] = 'blue';   // これあなたが悪いんじゃないです
overrides[27] = 'blue';   // 稼げる形に落ちてないだけ

// ===== 動画構成説明 (ids ~30-55) =====
overrides[43] = 'blue';   // 「何をすればいいか」が (viewer concern)
overrides[45] = 'normal'; // 「始めやすい順」で紹介します (informational)

// ===== 楽天ROOM (ids ~70-175) =====
// gold merits
overrides[77] = 'gold';   // 在庫もいらない発送もしない
overrides[78] = 'gold';   // あなたがやるのは「おすすめの
overrides[79] = 'gold';   // 商品を紹介する」これだけです
// viewer concern
overrides[86] = 'blue';   // 「少なくない？」
overrides[87] = 'blue';   // そう思いますよね
// informational quotes
overrides[88] = 'normal'; // でも楽天ROOMは「数」で稼ぎます
// failure patterns -> red
overrides[103] = 'red';   // 稼げない人は「雑多に貼る」んですよ
overrides[104] = 'red';   // 今日はコスメ明日
overrides[105] = 'red';   // は家電明後日は食品
overrides[107] = 'red';   // これだとフォロワーがつきません
overrides[108] = 'red';   // 「この人をフォロー
overrides[109] = 'red';   // する理由」がないからです
// positive examples -> normal
for (const id of [110, 111, 112, 113, 114, 115, 116, 117]) {
  overrides[id] = 'normal';
}
// ChatGPT prompts -> normal (ids 125: "ChatGPTに「キッチ", 126-130, 135-136, 142-143)
for (const id of [125, 126, 127, 128, 129, 130, 135, 136, 142, 143]) {
  overrides[id] = 'normal';
}
// negative 売れ
overrides[152] = 'red';   // ほとんど売れません
overrides[162] = 'red';   // も売れない人はいます
overrides[163] = 'normal'; // 大事なのは「買ってくれる
overrides[164] = 'normal'; // フォロワー」を増やすこと

// ===== AIストックフォト (ids ~176-276) =====
overrides[187] = 'blue';  // 「少ない」と思いますよね
overrides[188] = 'normal'; // でもこれも「数」で稼ぎます
overrides[191] = 'gold';  // しかも一度登録した
// id 192: "らずっと売れ続ける" -> gold (keyword)
// id 193: "寝てる間にも売れる" -> gold (keyword)
// persistence quote -> normal
overrides[208] = 'normal'; // 「最初は全然だったけど続けて
overrides[209] = 'normal'; // よかった」って言ってました
// ChatGPT prompts -> normal
for (const id of [221, 222, 223, 224, 225, 229, 230]) {
  overrides[id] = 'normal';
}
// failure advisory -> normal
overrides[241] = 'normal'; // 1つ目「綺麗な画像」を作ろうとする
overrides[243] = 'normal'; // 「使いやすいかどうか」が大事
// bad examples -> red
overrides[248] = 'red';   // 「今日は風景明日は
overrides[249] = 'red';   // 人物明後日は食べ物」
overrides[250] = 'red';   // これだと効率が悪い
// ChatGPT prompts -> normal
overrides[274] = 'normal'; // ChatGPTで「需要がある
overrides[275] = 'normal'; // テーマ」を10個出してもらう

// ===== 無在庫Tシャツ (ids ~277-383) =====
// merit
overrides[279] = 'gold';  // これは「在庫リスクゼ
overrides[280] = 'gold';  // ロ」で始められるのが
overrides[281] = 'gold';  // 最大の強みです
// id 287-288: 自動 keyword -> gold (already handled)
overrides[289] = 'gold';  // あなたは在庫を持
overrides[290] = 'gold';  // たない発送もしない
overrides[291] = 'gold';  // デザインを作って登録するだけ
// id 292: 売れたら利益が入る -> gold (keyword)
// narrative
overrides[303] = 'normal'; // この人は「猫好き向け」に特化
overrides[310] = 'normal'; // 最初の3ヶ月は月に5枚
overrides[311] = 'normal'; // くらいしか売れなかった
overrides[315] = 'normal'; // 「数を出すのが大事
overrides[316] = 'normal'; // 」って言ってました
// ChatGPT prompts -> normal
for (const id of [330, 331, 332, 333, 334, 339, 340]) {
  overrides[id] = 'normal';
}
// failure -> red
overrides[344] = 'red';   // 1つ目ターゲットを絞らない
overrides[345] = 'red';   // 「みんなに売りたい
overrides[346] = 'red';   // 」は誰にも売れません
// positive examples -> normal
for (const id of [347, 348, 349, 350]) {
  overrides[id] = 'normal';
}
overrides[352] = 'red';   // これだと売れません

// ===== AIコンテンツ販売 (ids ~384-488) =====
overrides[385] = 'normal'; // 4個目はAIコンテンツ販売です
overrides[386] = 'gold';   // これは「積み上がる」副業です (merit!)
overrides[387] = 'gold';   // 一回作ったら何回でも売れる (merit + 売れ keyword)
overrides[388] = 'gold';   // 寝てる間にも売れる (merit + 売れ keyword)
overrides[389] = 'gold';   // これが強みです

// empathy/problem
overrides[391] = 'blue';  // 「コンテンツ販売」って聞
overrides[392] = 'blue';  // くと難しそうですよね
overrides[393] = 'blue';  // 「自分に売れるものなん
overrides[394] = 'blue';  // てない」って思いますよね

overrides[395] = 'normal'; // 大丈夫です
overrides[396] = 'normal'; // 初心者が売るのは
overrides[397] = 'normal'; // 「教材」じゃないです
overrides[398] = 'gold';   // 「テンプレート」です (merit - key product)
// product examples -> normal
for (const id of [399, 400, 401, 402, 403, 404, 405, 406, 407, 408]) {
  overrides[id] = 'normal';
}
// id 409: "使えるテンプレが売れます" -> gold (keyword) - OK
overrides[411] = 'normal'; // 価格帯は980円〜2,980 (factual pricing)
// narrative quotes -> normal
overrides[418] = 'normal'; // 「Twitter投稿テ
overrides[419] = 'normal'; // ンプレ100個」みたいな商品
overrides[420] = 'normal'; // 価格は1,480円
// merit
overrides[425] = 'gold';  // 作ったのは最初の1回だけ
// id 426: "あとは売れ続けてる" -> gold (keyword)
overrides[427] = 'gold';  // 「不労所得に近い」って言ってました
// ChatGPT prompts -> normal
for (const id of [438, 439, 441, 442, 443, 446, 447]) {
  overrides[id] = 'normal';
}
overrides[449] = 'normal'; // ポイントは「AIの出力
overrides[450] = 'normal'; // をそのまま売らない」こと
// failure
overrides[457] = 'red';   // 1つ目完成しない
overrides[458] = 'red';   // 「もっと良くしてから出
overrides[459] = 'red';   // そう」「まだ足りない気がする」
overrides[460] = 'red';   // これで永遠に出せない人
overrides[461] = 'red';   // がめちゃくちゃ多いです
overrides[464] = 'normal'; // 「AI活用術」「SNSマ
overrides[465] = 'normal'; // ーケティングの基本」
overrides[466] = 'red';   // こういう抽象的なタ
overrides[467] = 'red';   // イトルは売れません
overrides[468] = 'gold';  // 「インスタ投稿テンプレ30個 (good example)
overrides[469] = 'gold';  // コピペでそのまま使える」
overrides[472] = 'red';   // 最初から9,800円
overrides[473] = 'red';   // で出すと売れません

// ===== ブログ記事作成代行 (ids ~489-568) =====
// ChatGPT prompts -> normal
for (const id of [523, 524, 527, 528]) {
  overrides[id] = 'normal';
}
// AI output problem -> red
overrides[530] = 'red';   // ただしここが重要
overrides[531] = 'red';   // AIの出力をそのま
overrides[532] = 'red';   // ま納品するのはNG
overrides[533] = 'red';   // なぜかというとAIの文章には「一
overrides[534] = 'red';   // 次情報」がないから
// merit
overrides[538] = 'gold';  // AIで80%作って残り20
overrides[539] = 'gold';  // %を自分で足す
// failure
overrides[542] = 'red';   // 1つ目AIの文章をそのまま出す
overrides[543] = 'red';   // バレます
overrides[544] = 'red';   // クライアントも読者も
overrides[545] = 'red';   // 「AIっぽいな」と気づきます
overrides[548] = 'red';   // 「何でも書けます」は単価が
overrides[549] = 'red';   // 上がりません
overrides[550] = 'normal'; // 「IT系専門」「健康系専門
overrides[551] = 'normal'; // 」みたいにジャンルを絞る

// ===== YouTube台本 (ids ~569-659) =====
// ChatGPT prompts -> normal
for (const id of [606, 607, 608, 611, 612, 617, 618]) {
  overrides[id] = 'normal';
}
// problem
overrides[620] = 'red';   // ただしAIの台本は
overrides[621] = 'red';   // 「人間味」が足りません
// merit
overrides[625] = 'gold';  // AIで70%作って残り30
overrides[626] = 'gold';  // %で「人間味」を足す
// failure
overrides[629] = 'red';   // 1つ目AIの台本をそのまま出す
overrides[630] = 'red';   // 視聴者は一発で気づきます
overrides[631] = 'red';   // 「なんか機械っぽいな」「面白くないな」
overrides[632] = 'red';   // 再生数が伸びないとク
overrides[633] = 'red';   // ライアントから切られます
overrides[635] = 'red';   // の雰囲気を無視する

// ===== サムネ作成 (ids ~660-755) =====
overrides[688] = 'normal'; // だから「3パターン作ります」という
overrides[689] = 'normal'; // サービスが刺さる
// ChatGPT prompts -> normal
for (const id of [711, 712, 714, 715]) {
  overrides[id] = 'normal';
}
// failure
overrides[725] = 'red';   // 1つ目自分の好みで作る
overrides[726] = 'red';   // 「かっこいい」と思うサムネとク
overrides[727] = 'red';   // リックされるサムネは違います
overrides[728] = 'normal'; // 大事なのは「クリック
overrides[729] = 'normal'; // したくなるかどうか」
overrides[730] = 'red';   // 2つ目修正対応で疲弊する
overrides[731] = 'red';   // 「ここ直して」「やっぱりこっちで」
overrides[732] = 'red';   // これが無限に続く
overrides[733] = 'red';   // と時給が崩壊します
overrides[736] = 'red';   // 3つ目安売りし続ける

// ===== AI動画編集 (ids ~756-824) =====
overrides[768] = 'red';   // 「編集だけ」だと単価が上がりにくい
// merit
overrides[780] = 'gold';  // AIを使うよう
overrides[781] = 'gold';  // になってから1本あた
overrides[782] = 'gold';  // りの作業時間が半
overrides[783] = 'gold';  // 分になったそうです
overrides[792] = 'gold';  // 特に自動字幕は革命的です
overrides[795] = 'gold';  // 今はAIで数秒です
// failure
overrides[800] = 'red';   // 1つ目AIに任せすぎる
overrides[806] = 'red';   // 「なんか違う」と言わ
overrides[807] = 'red';   // れて何度もやり直し

// ===== AIコンサル (ids ~825-905) =====
overrides[832] = 'normal'; // 「AIコンサル」と聞くと
overrides[833] = 'normal'; // 「AIを教える」と思いがちです
overrides[838] = 'gold';  // じゃなくて「時短」と「売上」です
overrides[844] = 'blue';  // 「高い」と思いますよね
overrides[845] = 'normal'; // でも「成果」に対して払うのでク
overrides[846] = 'normal'; // ライアントからしたら安いんです
overrides[847] = 'normal'; // たとえば「毎日1時間かかって
overrides[848] = 'normal'; // た作業が10分になりました」
// ChatGPT prompts -> normal
for (const id of [858, 860, 871, 872, 874, 875, 877, 878]) {
  overrides[id] = 'normal';
}
overrides[865] = 'normal'; // 「最初は無料でやって実績
overrides[866] = 'normal'; // を作った」って言ってました
// failure
overrides[880] = 'red';   // 1つ目「何でもできます」と言う
overrides[881] = 'red';   // これ一番売れません
overrides[882] = 'normal'; // 「飲食店専門」「美容室専門」「インスタ
overrides[883] = 'normal'; // 専門」
overrides[885] = 'red';   // 2つ目成果物がない
overrides[886] = 'red';   // 「アドバイスしました」だけ
overrides[887] = 'red';   // だと価値が伝わりにくい
// good example -> gold
overrides[888] = 'gold';  // 「このGPTsを使えば
overrides[889] = 'gold';  // 投稿文が自動で出ます」

// ===== AI同人販売 (ids ~906-993) =====
overrides[915] = 'normal'; // 「それは無理」という人は (informational)
overrides[922] = 'normal'; // 売れない作品：0〜数百円 (factual)
overrides[937] = 'normal'; // 「最初の10作品はほと
overrides[938] = 'normal'; // んど売れなかったでも
overrides[939] = 'normal'; // 続けてたらファンがつ
overrides[940] = 'normal'; // いた」って言ってました
overrides[945] = 'normal'; // 重要なのは「自分の絵柄」を作ること
overrides[948] = 'normal'; // でもLoRAなどで自分だけの
// ChatGPT prompts -> normal
for (const id of [952, 953, 954, 955]) {
  overrides[id] = 'normal';
}
overrides[956] = 'normal'; // などと言った形です
// failure
overrides[958] = 'red';   // 1つ目いきなりオリキャラで売る
overrides[959] = 'red';   // オリジナルは売れにくいです
for (const id of [960, 961, 962, 963, 964, 965, 966, 967, 968]) {
  overrides[id] = 'normal';
}
overrides[969] = 'red';   // 2つ目1作品に時間をかけすぎる
overrides[970] = 'red';   // 完璧を目指して1作品に1ヶ月か
overrides[971] = 'red';   // けても売れなかったら意味がない
overrides[974] = 'red';   // 3つ目リサーチしない
overrides[975] = 'red';   // 売れてる作品を分析し
overrides[976] = 'red';   // ないで作っても売れません
// リサーチ instructions -> normal (not merit)
overrides[978] = 'normal'; // で売れ筋をリサーチする
overrides[988] = 'normal'; // 売れ筋作品を10個見る
overrides[989] = 'normal'; // 「なぜ売れてるのか」を分析する

// ===== まとめ (ids ~994-1050) =====
// All informational -> keep as-is from keyword (万円 entries stay gold)

// ===== 最後のメッセージ (ids ~1051-1136) =====
overrides[1051] = 'normal'; // 【最後に：驚き屋にならないために】 (section header)
overrides[1057] = 'red';  // でもこの動画を見て「へ
overrides[1058] = 'red';  // ーそうなんだ」で終わったら
overrides[1059] = 'red';  // あなたも「驚いて終
overrides[1060] = 'red';  // わる人」と同じです
overrides[1061] = 'red';  // 冒頭で話した「驚き屋」の動画を
overrides[1062] = 'red';  // 見てツール登録して満足する人と
overrides[1063] = 'red';  // 本質的には変わりません
overrides[1064] = 'gold'; // 大事なのは「行動」です
// instructions -> normal
overrides[1091] = 'normal'; // 売れ筋作品を10個分析する

// ===== Fix 万円 in summary/ranking section =====
// These are ranking descriptions, keep gold for earnings context
// but some are just labels
overrides[1009] = 'normal'; // （単価が高い）
overrides[1017] = 'normal'; // （当たればデカい）
overrides[1019] = 'normal'; // 販売（積み上がる）
overrides[1021] = 'normal'; // ャツ（数で稼ぐ）
overrides[1023] = 'normal'; // ォト（時間がかかる）
overrides[1025] = 'normal'; // ROOM（単価が低い）

// Apply overrides
for (const entry of styled) {
  if (overrides[entry.id] !== undefined) {
    entry.style = overrides[entry.id];
  }
}

// Set animation based on final style
for (const entry of styled) {
  entry.animation = (entry.style === 'gold' || entry.style === 'blue') ? 'slideIn' : 'fadeOnly';
}

// Generate output
let output = `import type { SubtitleSegment } from './types';\n\nexport const subtitleData: SubtitleSegment[] = [\n`;

for (const e of styled) {
  output += `  {\n    id: ${e.id},\n    text: "${e.text}",\n    startFrame: ${e.startFrame},\n    endFrame: ${e.endFrame},\n    style: '${e.style}' as const,\n    highlight: [],\n    animation: '${e.animation}' as const,\n  },\n`;
}

output += `];\n`;

fs.writeFileSync(filePath, output, 'utf-8');

// Print summary
const styleCounts = { normal: 0, red: 0, blue: 0, gold: 0 };
for (const e of styled) {
  styleCounts[e.style] = (styleCounts[e.style] || 0) + 1;
}
console.log('Style distribution:', styleCounts);
console.log(`Total entries: ${styled.length}`);

// Verify: check for issues
console.log('\n=== VERIFICATION ===');
// Check no gold with negative 売れ
const badGold = styled.filter(e => e.style === 'gold' && (e.text.includes('売れない') || e.text.includes('売れません') || e.text.includes('売れにくい') || e.text.includes('売れなかった')));
if (badGold.length > 0) {
  console.log('WARNING: Gold entries with negative 売れ:');
  badGold.forEach(e => console.log(`  id ${e.id}: "${e.text}"`));
} else {
  console.log('OK: No gold entries with negative 売れ');
}

// Check no blue ChatGPT prompts
const badBlue = styled.filter(e => e.style === 'blue' && (e.text.includes('ChatGPT') || e.text.includes('パターン作って') || e.text.includes('教えて」')));
if (badBlue.length > 0) {
  console.log('WARNING: Blue entries that look like ChatGPT prompts:');
  badBlue.forEach(e => console.log(`  id ${e.id}: "${e.text}"`));
} else {
  console.log('OK: No blue ChatGPT prompts');
}

console.log('\nFile written successfully!');

// Print all styled entries
console.log('\n=== ALL RED ===');
styled.filter(e => e.style === 'red').forEach(e => console.log(`  id ${e.id}: "${e.text}"`));
console.log('\n=== ALL BLUE ===');
styled.filter(e => e.style === 'blue').forEach(e => console.log(`  id ${e.id}: "${e.text}"`));
console.log('\n=== ALL GOLD ===');
styled.filter(e => e.style === 'gold').forEach(e => console.log(`  id ${e.id}: "${e.text}"`));
