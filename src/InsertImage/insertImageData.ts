import type { ImageSegment } from './types';

// FPS: 30
// 動画: 2026年に避けるべき副業と始めるべき副業（ジェットカット後）
// 総フレーム数: 19569 (652.3秒 × 30fps)
// 字幕タイミングに合わせて配置

export const insertImageData: ImageSegment[] = [
  // イントロ - 2026年副業の話
  { id: 1, startFrame: 0, endFrame: 82, file: '挿入画像/000s-005s_intro_2026.png', type: 'infographic' },

  // id:2 削除 (0:28 revenue_drop)
  // id:3 削除 (3:03 common_points → 実際はNG section)

  // 避けるべき副業セクション - 字幕id:83 "【避けるべき副業3選】"
  { id: 3, startFrame: 2907, endFrame: 3100, file: '挿入画像/0195s-0205s_ng_section.png', type: 'infographic' },

  // ①データ入力 - 字幕id:88
  { id: 4, startFrame: 3125, endFrame: 3350, file: '挿入画像/0210s-0220s_data_entry.png', type: 'infographic' },

  // データ入力の時給150円 - 字幕id:102
  { id: 5, startFrame: 3608, endFrame: 3780, file: '挿入画像/0242s-0252s_hourly_wage_150.png', type: 'infographic' },

  // ②アンケートモニター - 字幕id:108
  { id: 6, startFrame: 3809, endFrame: 3980, file: '挿入画像/0256s-0266s_survey_monitor.png', type: 'infographic' },

  // アンケートの時給80-100円 - 字幕id:114
  { id: 7, startFrame: 4009, endFrame: 4120, file: '挿入画像/0270s-0280s_hourly_wage_80.png', type: 'infographic' },

  // ③AI美女・AIショート動画 - 字幕id:117-118
  { id: 8, startFrame: 4138, endFrame: 4380, file: '挿入画像/0279s-0289s_ai_beauty.png', type: 'infographic' },

  // AI美女の問題点 - 字幕id:124
  { id: 9, startFrame: 4404, endFrame: 4600, file: '挿入画像/0295s-0305s_customer_acquisition.png', type: 'infographic' },

  // 避けるべき副業の共通点 - 字幕id:155
  { id: 10, startFrame: 5475, endFrame: 5700, file: '挿入画像/0368s-0378s_common_points.png', type: 'infographic' },

  // おすすめ副業2つ - 字幕id:170
  { id: 11, startFrame: 6026, endFrame: 6230, file: '挿入画像/0404s-0414s_recommended_section.png', type: 'infographic' },

  // AIライティング - 字幕id:174
  { id: 12, startFrame: 6234, endFrame: 6266, file: '挿入画像/0412s-0422s_ai_writing.png', type: 'infographic' },

  // AI同人販売 - 字幕id:175
  { id: 13, startFrame: 6266, endFrame: 6299, file: '挿入画像/0412s-0422s_ai_doujin.png', type: 'infographic' },

  // おすすめ副業の共通点（3つの強み） - 字幕id:180-190
  { id: 14, startFrame: 6448, endFrame: 6871, file: '挿入画像/0424s-0434s_three_strengths.png', type: 'infographic' },

  // セクション: AIライティング - 字幕id:192
  { id: 15, startFrame: 6905, endFrame: 7180, file: '挿入画像/0457s-0467s_writing_section.png', type: 'infographic' },

  // AI活用で作業時間が半分 - 字幕id:201
  { id: 16, startFrame: 7207, endFrame: 7450, file: '挿入画像/0480s-0490s_time_half.png', type: 'infographic' },

  // 1記事9000円 - 字幕id:225
  { id: 17, startFrame: 8111, endFrame: 8270, file: '挿入画像/0524s-0534s_hourly_9000.png', type: 'infographic' },

  // ライティング収益目安 - 字幕id:230-232
  { id: 18, startFrame: 8279, endFrame: 8470, file: '挿入画像/0545s-0555s_monthly_1_10.png', type: 'infographic' },

  // 受講生実例：月10万円 - 字幕id:234
  { id: 19, startFrame: 8476, endFrame: 8700, file: '挿入画像/0557s-0567s_case_study_10.png', type: 'infographic' },

  // 500円から100万円へ - 字幕id:282-284
  { id: 20, startFrame: 10452, endFrame: 10700, file: '挿入画像/0652s-0662s_transformation_500_100k.png', type: 'infographic' },

  // 効率が3倍 - 字幕id:292
  { id: 21, startFrame: 10786, endFrame: 10870, file: '挿入画像/0695s-0705s_efficiency_3x.png', type: 'infographic' },

  // セクション: AI同人販売 - 字幕id:294
  { id: 22, startFrame: 10877, endFrame: 11150, file: '挿入画像/0705s-0715s_doujin_section.png', type: 'infographic' },

  // 月30-60万円 - 字幕id:301
  { id: 23, startFrame: 11189, endFrame: 11360, file: '挿入画像/0720s-0730s_monthly_30_60.png', type: 'infographic' },

  // プラットフォーム依存なし - 字幕id:306-307
  { id: 24, startFrame: 11364, endFrame: 11428, file: '挿入画像/0735s-0745s_no_customer_acquisition.png', type: 'infographic' },

  // AI美女との決定的な違い - 字幕id:309-310
  { id: 25, startFrame: 11428, endFrame: 11650, file: '挿入画像/0740s-0750s_critical_difference.png', type: 'infographic' },

  // 資産型の強み - 字幕id:340
  { id: 26, startFrame: 12491, endFrame: 12700, file: '挿入画像/0807s-0817s_asset_type.png', type: 'infographic' },

  // 新作で過去作も売れる - 字幕id:351
  { id: 27, startFrame: 12884, endFrame: 13080, file: '挿入画像/0828s-0838s_synergy_effect.png', type: 'infographic' },

  // AI同人販売 収益目安 - 字幕id:356-358
  { id: 28, startFrame: 13082, endFrame: 13270, file: '挿入画像/0845s-0855s_monthly_10_20.png', type: 'infographic' },

  // 受講生実例：月18万円 - 字幕id:360
  { id: 29, startFrame: 13274, endFrame: 13500, file: '挿入画像/0857s-0867s_case_study_18.png', type: 'infographic' },

  // 1500円から180万円へ - 字幕id:402-404
  { id: 30, startFrame: 14820, endFrame: 15100, file: '挿入画像/0962s-0972s_transformation_1500_180k.png', type: 'infographic' },

  // 作品が積み上がる - 字幕id:410
  { id: 31, startFrame: 15117, endFrame: 15330, file: '挿入画像/0975s-0985s_accumulation_type.png', type: 'infographic' },

  // どっちを選べばいい？ - 字幕id:417
  { id: 32, startFrame: 15335, endFrame: 15490, file: '挿入画像/0990s-1000s_which_choice.png', type: 'infographic' },

  // 確実な収入→ライティング - 字幕id:423-424
  { id: 33, startFrame: 15490, endFrame: 15700, file: '挿入画像/1000s-1010s_reliable_income.png', type: 'infographic' },

  // 資産積上げ→AI同人 - 字幕id:432-434
  { id: 34, startFrame: 15864, endFrame: 16050, file: '挿入画像/1023s-1033s_asset_accumulation.png', type: 'infographic' },

  // ウマが合う方を選ぶ - 字幕id:441-444
  { id: 35, startFrame: 16160, endFrame: 16316, file: '挿入画像/1045s-1055s_horse_compatibility.png', type: 'infographic' },

  // 両方やるのが最強 - 字幕id:459 "両方やるのが最強です"
  { id: 36, startFrame: 16717, endFrame: 16911, file: '挿入画像/1080s-1090s_both_strongest.png', type: 'infographic' },

  // 年収150万アップ - 字幕id:470 "年収150万円以上アップ"
  { id: 37, startFrame: 17122, endFrame: 17202, file: '挿入画像/1100s-1110s_plus_1500k.png', type: 'infographic' },

  // まとめセクション - 字幕id:472 "【まとめ】"
  { id: 38, startFrame: 17202, endFrame: 17255, file: '挿入画像/1110s-1120s_summary_section.png', type: 'infographic' },

  // 2026年避けるべき副業 - 字幕id:474 "2026年避けるべき副業"
  { id: 39, startFrame: 17255, endFrame: 17530, file: '挿入画像/1120s-1130s_ng_summary.png', type: 'infographic' },

  // 2026年おすすめ副業 - 字幕id:481-484
  { id: 40, startFrame: 17574, endFrame: 17826, file: '挿入画像/1135s-1145s_ok_summary.png', type: 'infographic' },

  // 150倍の差 - 字幕id:493 "150倍の差"
  { id: 41, startFrame: 18049, endFrame: 18110, file: '挿入画像/1155s-1165s_150x_difference.png', type: 'infographic' },

  // あなたはどちらを選びますか？ - 字幕id:494-496
  { id: 42, startFrame: 18076, endFrame: 18260, file: '挿入画像/1165s-1175s_your_choice.png', type: 'infographic' },

  // 公式LINE 2つのプレゼント - 字幕id:502-504
  { id: 43, startFrame: 18306, endFrame: 18390, file: '挿入画像/1175s-1185s_two_bonuses.png', type: 'infographic' },

  // AI副業診断ツール - 字幕id:505
  { id: 44, startFrame: 18390, endFrame: 18550, file: '挿入画像/1185s-1195s_diagnostic_tool.png', type: 'infographic' },

  // AI副業大百科 - 字幕id:510 "2つ目：AI副業大百科"
  { id: 45, startFrame: 18600, endFrame: 18770, file: '挿入画像/1196s-1206s_encyclopedia.png', type: 'infographic' },

  // LINE登録案内 - 字幕id:518-520 "概要欄に...登録してください"
  { id: 46, startFrame: 18903, endFrame: 19013, file: '挿入画像/1215s-1225s_line_registration.png', type: 'infographic' },

  // 無料で安心 - 字幕id:521-523 "無料だし...安心してどうぞ"
  { id: 47, startFrame: 19013, endFrame: 19111, file: '挿入画像/1225s-1235s_free_safe.png', type: 'infographic' },

  // 大事なのは何を選ぶか - 字幕id:528 "大事なのは「何を選ぶか」"
  { id: 48, startFrame: 19243, endFrame: 19296, file: '挿入画像/1240s-1250s_choice_is_key.png', type: 'infographic' },

  // 2026年一緒に - 字幕id:529-530 "2026年一緒に...頑張りましょう"
  { id: 49, startFrame: 19296, endFrame: 19366, file: '挿入画像/1244s-1254s_lets_work_together.png', type: 'infographic' },

  // ウマい副業をウマく - 字幕id:531-532 "ウマい副業を選んで...ウマく稼いでください"
  { id: 50, startFrame: 19366, endFrame: 19439, file: '挿入画像/1254s-1264s_horse_earn_well.png', type: 'infographic' },

  // それではまた - 字幕id:534-535 "それではまた...次の動画で会いましょう"
  { id: 51, startFrame: 19466, endFrame: 19528, file: '挿入画像/1264s-1274s_see_you_next.png', type: 'infographic' },

  // 以上馬井でした - 字幕id:536
  { id: 52, startFrame: 19528, endFrame: 19569, file: '挿入画像/1274s-1284s_umai_signature.png', type: 'infographic' },
];
