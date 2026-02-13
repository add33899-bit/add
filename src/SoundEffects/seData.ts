export type SoundEffect = {
  id: number;
  startFrame: number;
  file: string;
  volume: number;
};

// FPS: 30
// 動画: 2026年に避けるべき副業と始めるべき副業
// 総フレーム数: 19569（652.3秒）
// 配置戦略: 文脈理解ファースト（金額インパクト＋問題提起＋セクション転換＋ステップ）

export const seData: SoundEffect[] = [
  // ===== 冒頭フック：問題提起 =====
  { id: 1, startFrame: 43, file: 'クイズ不正解1.mp3', volume: 0.3 }, // 「失敗する人が増えてます」問題提起
  { id: 2, startFrame: 211, file: '間抜け3.mp3', volume: 0.25 }, // 「1円も稼げない」ネガティブ
  { id: 3, startFrame: 505, file: 'ピロピローン.mp3', volume: 0.25 }, // 「月12万円稼いでた」金額インパクト

  // ===== 転換点：失敗の現実 =====
  { id: 4, startFrame: 841, file: '警告音1.mp3', volume: 0.25 }, // 「再生回数が激減」警告
  { id: 5, startFrame: 1122, file: 'クイズ不正解1.mp3', volume: 0.3 }, // 「2000円」衝撃数字
  { id: 6, startFrame: 1304, file: 'ニュッ1.mp3', volume: 0.3 }, // 「答えはシンプル」切り替え

  // ===== 核心メッセージ =====
  { id: 7, startFrame: 1397, file: '警告音1.mp3', volume: 0.25 }, // 「「勝ちパターン」が変わった」重要警告
  { id: 8, startFrame: 1584, file: '決定ボタンを押す2.mp3', volume: 0.3 }, // 「間に合う方法もあります」安心感

  // ===== 自己紹介：信頼構築 =====
  { id: 9, startFrame: 2016, file: 'ピロピローン.mp3', volume: 0.25 }, // 「月100万円稼いでます」説得力

  // ===== セクション開始：避けるべき副業3選 =====
  { id: 10, startFrame: 2431, file: '警告音1.mp3', volume: 0.25 }, // 「1年消耗する人が続出します」警告
  { id: 11, startFrame: 2743, file: 'Tips.mp3', volume: 0.25 }, // 【避けるべき副業3選】セクション開始

  // ===== 避けるべき副業①：データ入力 =====
  { id: 12, startFrame: 3125, file: 'Tips2.mp3', volume: 0.25 }, // ①データ入力
  { id: 13, startFrame: 3431, file: 'クイズ不正解1.mp3', volume: 0.3 }, // 「1件5円」ネガティブ数字
  { id: 14, startFrame: 3608, file: 'クイズ不正解1.mp3', volume: 0.3 }, // 「時給150円」失敗感
  { id: 15, startFrame: 3750, file: 'Onoma-Negative13-2(High).mp3', volume: 0.15 }, // 「時給は変わらない」

  // ===== 避けるべき副業②：アンケートモニター =====
  { id: 16, startFrame: 3809, file: 'Tips2.mp3', volume: 0.25 }, // ②アンケートモニター
  { id: 17, startFrame: 4022, file: 'クイズ不正解1.mp3', volume: 0.3 }, // 「80円〜100円」衝撃

  // ===== 避けるべき副業③：AI美女・AIショート動画 =====
  { id: 18, startFrame: 4149, file: 'Tips.mp3', volume: 0.25 }, // ③AI美女・AIショート動画
  { id: 19, startFrame: 4177, file: '警告音1.mp3', volume: 0.25 }, // 「これが一番厄介です」警告
  { id: 20, startFrame: 4382, file: '警告音1.mp3', volume: 0.25 }, // 「状況が激変しました」重要警告
  { id: 21, startFrame: 4922, file: 'ピロピローン.mp3', volume: 0.25 }, // 「月12万から月2000円」衝撃再提示

  // ===== 避けるべき副業の共通点：リスト開始 =====
  { id: 22, startFrame: 5527, file: 'ニュッ3.mp3', volume: 0.3 }, // 「共通点は3つ」リスト開始
  { id: 23, startFrame: 5571, file: 'カーソル移動8 (1).mp3', volume: 0.35 }, // ①時給が低すぎる
  { id: 24, startFrame: 5664, file: 'カーソル移動9.mp3', volume: 0.35 }, // ②スキルが積み上がらない
  { id: 25, startFrame: 5773, file: 'カーソル移動9.mp3', volume: 0.35 }, // ③自分で集客しないといけない

  // ===== 結論：最悪シナリオ =====
  { id: 26, startFrame: 5950, file: 'クイズ不正解1.mp3', volume: 0.3 }, // 「1年頑張って1万円」警告

  // ===== セクション転換：おすすめ副業紹介 =====
  { id: 27, startFrame: 6026, file: 'Tips.mp3', volume: 0.25 }, // 【今日紹介するおすすめ副業2つ】セクション開始
  { id: 28, startFrame: 6234, file: 'ピロピローン.mp3', volume: 0.25 }, // 「AIライティングとAI同人販売」ポジティブ
  { id: 29, startFrame: 6448, file: 'ポピッ.mp3', volume: 0.3 }, // ①やった分だけ確実に稼げる
  { id: 30, startFrame: 6587, file: 'ポン.mp3', volume: 0.3 }, // ②スキルが積み上がる
  { id: 31, startFrame: 6714, file: 'ニュッ1.mp3', volume: 0.3 }, // ③自分で集客する必要がない

  // ===== セクション見出し：AIライティング =====
  { id: 32, startFrame: 6905, file: 'Tips2.mp3', volume: 0.25 }, // 【おすすめ①：AIライティング】

  // ===== AIライティングの利点 =====
  { id: 33, startFrame: 7207, file: 'ピロピローン.mp3', volume: 0.25 }, // 「AIで作業時間が半分になる」インパクト
  { id: 34, startFrame: 7593, file: '決定ボタンを押す2.mp3', volume: 0.3 }, // 「時給が2倍になる」成功感
  { id: 35, startFrame: 7849, file: 'ポン.mp3', volume: 0.3 }, // 「理由②：単価が上がり続ける」ポイント

  // ===== ライティングの具体例：単価上昇 =====
  { id: 36, startFrame: 8300, file: 'ニュッ3.mp3', volume: 0.3 }, // 単価段階の説明開始

  // ===== セクション見出し：AI同人販売 =====
  { id: 37, startFrame: 9250, file: 'Tips.mp3', volume: 0.25 }, // 【おすすめ②：AI同人販売】セクション開始

  // ===== AI同人販売の収益 =====
  { id: 38, startFrame: 9600, file: 'ピロピローン.mp3', volume: 0.25 }, // 「月100万円超える」金額インパクト

  // ===== ブログ転換例：成功事例 =====
  { id: 39, startFrame: 11700, file: 'ピロピローン.mp3', volume: 0.25 }, // 「月500円から月100万円」成功インパクト
  { id: 40, startFrame: 12450, file: '決定ボタンを押す2.mp3', volume: 0.3 }, // 「効率が3倍になった」成功感

  // ===== セクション：どちらを選ぶ =====
  { id: 41, startFrame: 12750, file: 'ニュッ1.mp3', volume: 0.3 }, // 「ウマが合う方を選ぶ」転換

  // ===== 同人販売の成功例 =====
  { id: 42, startFrame: 13200, file: 'ピロピローン.mp3', volume: 0.25 }, // 「月1500円から月180万円」成功インパクト

  // ===== セクション：最強パターン =====
  { id: 43, startFrame: 13950, file: 'Tips.mp3', volume: 0.25 }, // 「両方をやるのが最強」セクション
  { id: 44, startFrame: 14400, file: '決定ボタンを押す2.mp3', volume: 0.3 }, // 「年収150万アップ」成功感

  // ===== セクション：まとめ =====
  { id: 45, startFrame: 14850, file: 'Tips2.mp3', volume: 0.25 }, // 【2026年の選択】セクション開始
  { id: 46, startFrame: 15150, file: 'ポン.mp3', volume: 0.3 }, // 避けるべき副業の再確認
  { id: 47, startFrame: 15450, file: 'ピーン.mp3', volume: 0.25 }, // 「150倍の差」強調
  { id: 48, startFrame: 15750, file: '決定ボタンを押す2.mp3', volume: 0.3 }, // 「2026年の選択」最終メッセージ

  // ===== CTA：公式LINE =====
  { id: 49, startFrame: 16050, file: 'ポピッ.mp3', volume: 0.3 }, // 「公式LINE特典」
  { id: 50, startFrame: 16650, file: 'ニュッ1.mp3', volume: 0.3 }, // 「AI副業診断ツール」
  { id: 51, startFrame: 17100, file: 'Tips.mp3', volume: 0.25 }, // 「無料で安心」安心感

  // ===== クロージング =====
  { id: 52, startFrame: 17850, file: 'ピーン.mp3', volume: 0.25 }, // 「大事なのは選択」ポジティブ締め
  { id: 53, startFrame: 18300, file: '決定ボタンを押す2.mp3', volume: 0.3 }, // 「一緒にやろう」呼びかけ

  // ===== 画像スライドイン：infographic =====
  // insertImageData.ts から取得したスライドイン SE
  { id: 54, startFrame: 0, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 000s-005s_intro_2026
  { id: 55, startFrame: 1500, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 050s-060s_revenue_drop
  { id: 56, startFrame: 5850, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0195s-0205s_ng_section
  { id: 57, startFrame: 6300, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0210s-0220s_data_entry
  { id: 58, startFrame: 7260, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0242s-0252s_hourly_wage_150
  { id: 59, startFrame: 7680, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0256s-0266s_survey_monitor
  { id: 60, startFrame: 8100, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0270s-0280s_hourly_wage_80
  { id: 61, startFrame: 8370, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 0279s-0289s_ai_beauty
  { id: 62, startFrame: 8850, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 0295s-0305s_customer_acquisition
  { id: 63, startFrame: 11040, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0368s-0378s_common_points
  { id: 64, startFrame: 12120, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0404s-0414s_recommended_section
  { id: 65, startFrame: 12360, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 0412s-0422s_ai_writing
  { id: 66, startFrame: 12720, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0424s-0434s_three_strengths
  { id: 67, startFrame: 13710, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0457s-0467s_writing_section
  { id: 68, startFrame: 14400, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 0480s-0490s_time_half
  { id: 69, startFrame: 15720, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0524s-0534s_hourly_9000
  { id: 70, startFrame: 16350, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0545s-0555s_monthly_1_10
  { id: 71, startFrame: 16710, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 0557s-0567s_case_study_10
  { id: 72, startFrame: 19560, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0652s-0662s_transformation_500_100k
  { id: 73, startFrame: 20850, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0695s-0705s_efficiency_3x
  { id: 74, startFrame: 21150, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 0705s-0715s_doujin_section
  { id: 75, startFrame: 21600, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0720s-0730s_monthly_30_60
  { id: 76, startFrame: 22050, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0735s-0745s_no_customer_acquisition
  { id: 77, startFrame: 22200, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 0740s-0750s_critical_difference
  { id: 78, startFrame: 24210, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0807s-0817s_asset_type
  { id: 79, startFrame: 24840, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 0828s-0838s_synergy_effect
  { id: 80, startFrame: 25350, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0845s-0855s_monthly_10_20
  { id: 81, startFrame: 25710, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 0857s-0867s_case_study_18
  { id: 82, startFrame: 28860, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0962s-0972s_transformation_1500_180k
  { id: 83, startFrame: 29250, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 0975s-0985s_accumulation_type
  { id: 84, startFrame: 29700, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 0990s-1000s_which_choice
  { id: 85, startFrame: 30000, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 1000s-1010s_reliable_income
  { id: 86, startFrame: 30690, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 1023s-1033s_asset_accumulation
  { id: 87, startFrame: 31350, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 1045s-1055s_horse_compatibility
  { id: 88, startFrame: 32400, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 1080s-1090s_both_strongest
  { id: 89, startFrame: 33000, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 1100s-1110s_plus_1500k
  { id: 90, startFrame: 33300, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 1110s-1120s_summary_section
  { id: 91, startFrame: 33600, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 1120s-1130s_ng_summary
  { id: 92, startFrame: 34050, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 1135s-1145s_ok_summary
  { id: 93, startFrame: 34650, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 1155s-1165s_150x_difference
  { id: 94, startFrame: 34950, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 1165s-1175s_your_choice
  { id: 95, startFrame: 35250, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 1175s-1185s_two_bonuses
  { id: 96, startFrame: 35550, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 1185s-1195s_diagnostic_tool
  { id: 97, startFrame: 35880, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 1196s-1206s_encyclopedia
  { id: 98, startFrame: 36450, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 1215s-1225s_line_registration
  { id: 99, startFrame: 36750, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 1225s-1235s_free_safe
  { id: 100, startFrame: 37200, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 1240s-1250s_choice_is_key
  { id: 101, startFrame: 37320, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 1244s-1254s_lets_work_together
  { id: 102, startFrame: 37620, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 1254s-1264s_horse_earn_well
  { id: 103, startFrame: 37920, file: 'カーソル移動1 (2).mp3', volume: 0.4 }, // 1264s-1274s_see_you_next
  { id: 104, startFrame: 38220, file: 'カーソル移動8 (1).mp3', volume: 0.4 }, // 1274s-1284s_umai_signature
];
