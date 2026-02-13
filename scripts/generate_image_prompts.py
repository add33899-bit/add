"""
台本から画像プロンプトを生成
"""

# 台本の主要セクションに対応する画像プロンプト
prompts = [
    {
        'id': 1,
        'section': '地雷副業5選（タイトル）',
        'description': '5つの爆弾アイコンに疑問符、インフォグラフィックスタイル',
        'prompt_ja': '5つの爆弾アイコンと疑問符が描かれたインフォグラフィック',
        'prompt_en': 'Five bomb icons with question marks, infographic style, clean minimal design',
        'filename': 'five_landmines.png'
    },
    {
        'id': 2,
        'section': '疲労感・挫折',
        'description': 'デスクで疲れている様子',
        'prompt_ja': 'デスクで疲れている人',
        'prompt_en': 'Person tired at desk, exhausted working late, dark moody lighting',
        'filename': 'tired_desk.png'
    },
    {
        'id': 3,
        'section': '情報過多',
        'description': '混乱するスマホ画面',
        'prompt_ja': 'スマホ画面に溢れる情報',
        'prompt_en': 'Smartphone screen overflowing with information, chaotic social media feeds',
        'filename': 'information_overload.png'
    },
    {
        'id': 4,
        'section': '地雷①：AIブログ運営',
        'description': 'ブログ記事とSEO',
        'prompt_ja': 'ブログとSEOのイメージ',
        'prompt_en': 'Blog article with SEO icons, search engine graphics, computer screen',
        'filename': 'blog_seo.png'
    },
    {
        'id': 5,
        'section': '地雷②：LINEスタンプ副業',
        'description': 'LINEスタンプのイメージ',
        'prompt_ja': 'LINEスタンプ風のキャラクターアイコン',
        'prompt_en': 'LINE sticker style character icons, cute emoji illustrations',
        'filename': 'line_stamps.png'
    },
    {
        'id': 6,
        'section': '地雷③：有料note量産',
        'description': 'noteの記事イメージ',
        'prompt_ja': 'note記事のイメージ',
        'prompt_en': 'Digital article platform, blog post interface, premium content symbol',
        'filename': 'note_article.png'
    },
    {
        'id': 7,
        'section': '地雷④：作業用BGM量産',
        'description': 'YouTube音楽チャンネル',
        'prompt_ja': 'YouTube音楽チャンネルのイメージ',
        'prompt_en': 'YouTube music channel, lofi beats, study music thumbnail style',
        'filename': 'youtube_bgm.png'
    },
    {
        'id': 8,
        'section': '地雷⑤：AI動画編集',
        'description': '動画編集ソフトの画面',
        'prompt_ja': '動画編集ソフトのタイムライン',
        'prompt_en': 'Video editing software timeline, premiere pro style interface',
        'filename': 'video_editing.png'
    },
    {
        'id': 9,
        'section': '推奨副業：AI同人販売',
        'description': 'デジタルアート販売',
        'prompt_ja': 'AIアート作品のギャラリー',
        'prompt_en': 'AI generated art gallery, digital artwork marketplace, creative illustrations',
        'filename': 'ai_art_gallery.png'
    },
    {
        'id': 10,
        'section': '推奨副業：AIライティング',
        'description': 'AIライティングのイメージ',
        'prompt_ja': 'AIがライティングを支援するイメージ',
        'prompt_en': 'AI writing assistant, laptop with glowing text, creative writing concept',
        'filename': 'ai_writing.png'
    },
]

# プロンプトをMarkdownファイルに出力
for p in prompts:
    filename = f"prompts/prompt_{p['id']:02d}_{p['filename'].replace('.png', '')}.md"
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(f"# {p['section']}\n\n")
        f.write(f"## Description\n{p['description']}\n\n")
        f.write(f"## Prompt (Japanese)\n{p['prompt_ja']}\n\n")
        f.write(f"## Prompt (English)\n{p['prompt_en']}\n\n")
        f.write(f"## Output Filename\n{p['filename']}\n")

print(f"✅ Image prompts created!")
print(f"   Prompts: {len(prompts)}")
print(f"   Output: prompts/")
