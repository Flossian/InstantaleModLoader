# -*- coding: utf-8 -*-
"""裏稼業の冒険者に割り当てる、その人らしさの表（前の稼業・癖・売り込み方・見た目）。引くのは `outlaw_rules.draw`。

どれも LLM に任せると同じ形に寄るので、コードが選ぶ（VERIFICATION.md §3.181）。
舞台を決める物は書かない（SF やポストアポカリプスの世界でも使う）。
見た目の組は `(画像生成に渡す英語, プロンプトに書く日本語)`。
"""

#: 前の稼業。経歴を、その人物だけの出来事から書かせるため。
FORMERS = (
    "旅芸人の一座の役者", "墓や死者の世話", "食堂の料理番", "名家の使用人", "渡し場や荷運びの人足", "学び舎の教師",
    "医者の手伝い", "鍵や細工物の職人", "賭場の札配り", "兵士", "借金の取り立て", "楽器の弾き手", "帳簿付け",
    "宿の客引き", "道案内", "家畜の世話", "占い師", "衣装の仕立て", "書類の偽造", "見世物の力自慢", "解体の仕事",
    "子守り", "水夫や乗り物の乗員", "祈りや儀式を取り仕切る者の付き人")
#: 癖。カードの「人柄」と会話の文脈に出る。
QUIRKS = (
    "甘い物をいつも口に入れている", "古い歌の替え歌を作る", "小さな生き物を懐に入れて連れ歩く",
    "爪と手の手入れを欠かさない", "何でも賭けの種にする", "花や草の名前に詳しい", "人の似顔を描いて集めている",
    "寝る場所にうるさく、自分の枕を持ち歩く", "辛い物を人に食べさせたがる", "数を数える癖がある",
    "手紙を書くのが好きで、返事を待っている", "片方だけの手袋や靴を集めている",
    "くしゃみが大きく、隠れるのに苦労している", "身内の自慢を始めると長い", "雨の日は機嫌が良い",
    "迷信をいくつも守っている", "言葉の間違いを直さずにいられない", "眠れない夜に縫い物をする", "酒は一滴も飲めない",
    "高い所に登りたがる", "自分の武勇伝の題名を考えている", "物の値段を当てるのが得意", "人の名前をよく間違える",
    "鏡があると必ず覗く")
#: 売り込み方。決めないと、どの人物の一言も前金の話になる。
APPROACHES = (
    "昔やってのけた仕事を一つ、大げさに自慢する", "自分の腕ではなく、相手の無防備な所を言い当てる",
    "冗談で笑わせてから、ついでのように売り込む", "売り込む気が無く、ほかの者にしろと勧める",
    "相手がどんな仕事を頼みに来たのかを当ててみせる", "自分の弱点か悪い癖を先に白状する",
    "競う相手の名前を出し、そちらより上だと言い張る", "一緒に居ると退屈しないことだけを請け合う",
    "雇うかどうかを、簡単な問いか賭けで決めようと持ちかける", "もう雇われた気で、支度の指図を始める",
    "道具か手つきの良さを見せびらかす", "声を落として、自分の仕事の決まりを一つだけ教える",
    "相手の身なりを褒めるか、けなすかしてから用件を訊く", "ひどく丁寧な挨拶で、物騒なことをさらりと言う",
    "やってみたい仕事を夢のように語る", "不運続きをぼやきながら、今度こそうまくいくと言う")

#: 髪の色（若い・中年・老いた）。
HAIR_YOUNG = (
    ("black hair", "黒い髪"), ("dark brown hair", "焦げ茶の髪"), ("red hair", "赤い髪"), ("blonde hair", "金色の髪"),
    ("silver hair", "銀色の髪"), ("light brown hair", "薄茶の髪"), ("dark blue hair", "紺色の髪"),
    ("auburn hair", "赤茶の髪"))
HAIR_GROWN = (
    ("black hair", "黒い髪"), ("dark brown hair", "焦げ茶の髪"), ("red hair", "赤い髪"), ("blonde hair", "金色の髪"),
    ("auburn hair", "赤茶の髪"), ("black hair with gray streaks", "白髪の混じる黒髪"),
    ("light brown hair", "薄茶の髪"))
HAIR_OLD = (
    ("white hair", "白髪"), ("gray hair", "灰色の髪"), ("dyed black hair", "黒く染めた髪"),
    ("silver hair", "銀色の髪"))
#: 髪型（男・女）。
BALD = ("bald head", "禿頭")
STYLES_MAN = (
    BALD,
    ("long hair tied back", "後ろで束ねた長髪"), ("short cropped hair", "短く刈った髪"),
    ("slicked back hair", "撫でつけた髪"), ("messy hair", "乱れた髪"), ("curly hair", "巻き毛"),
    ("braided hair", "編んだ髪"), ("hair over one eye", "片目を隠す髪"))
STYLES_WOMAN = (
    ("short bob hair", "短く切り揃えた髪"), ("long straight hair", "まっすぐな長髪"), ("braided hair", "編んだ髪"),
    ("curly hair", "巻き毛"), ("ponytail", "高く結んだ髪"), ("hair bun", "結い上げた髪"), ("messy hair", "乱れた髪"),
    ("very short hair", "刈り上げた短髪"))
#: 顔の特徴。ひげは男だけ。
FACES = (
    ("scar across nose", "鼻を横切る傷"), ("eyepatch", "眼帯"), ("round glasses", "丸い眼鏡"),
    ("freckles", "そばかす"), ("face tattoo", "顔の刺青"), ("broken nose", "曲がった鼻"),
    ("gold tooth grin", "金の歯の見える笑い"), ("heavy eyelids", "眠そうなまぶた"),
    ("many ear piercings", "耳いっぱいの飾り"), ("bandaged cheek", "頬の当て布"), ("mole under eye", "目の下の黒子"),
    ("thick eyebrows", "太い眉"), ("sunken cheeks", "こけた頬"), ("round chubby face", "丸々とした顔"),
    ("sharp narrow eyes", "細く鋭い目"))
BEARDS = (
    ("full beard", "豊かなひげ"), ("thin mustache", "細い口ひげ"), ("clean-shaven face", "ひげの無い滑らかな顔"))
#: 着ている物。
WEARS = (
    ("hooded cloak", "頭巾つきの外套"), ("bright red scarf", "真っ赤な襟巻き"),
    ("fur collar coat", "毛皮の襟の上着"), ("sleeveless vest", "袖の無い上着"),
    ("stained apron", "染みだらけの前掛け"), ("ornate embroidered jacket", "刺繍だらけの派手な上着"),
    ("patched work clothes", "継ぎだらけの仕事着"), ("high collar black coat", "襟の高い黒い上着"),
    ("wide-brimmed hat", "つばの広い帽子"), ("loose white shirt", "ゆるい白い肌着"), ("purple shawl", "紫の肩掛け"),
    ("green military-style jacket", "兵隊風の緑の上着"), ("yellow raincoat", "黄色い雨具"),
    ("bandana on head", "頭に巻いた布"))

#: 画像生成にだけ渡す、下に着る物の語（男・女）。`WEARS` だけだと、上着や襟巻きのほかを着ていない絵になる。
LEGS_MAN = ("long trousers",)
LEGS_WOMAN = ("long trousers", "long skirt")


def looks_of(category, young, pick):
    """見た目の割り当て `{hair, style, face, wear, legs}`。`pick(鍵, 表)` が表から1つ選ぶ。`category` は `naming.LOOKS` の1つ目。"""
    words = category.split()
    woman = "woman" in words
    return {"hair": pick("hair", HAIR_OLD if "old" in words else HAIR_YOUNG if young else HAIR_GROWN),
            "style": pick("style", STYLES_WOMAN if woman else STYLES_MAN),
            "face": pick("face", FACES if woman else FACES + BEARDS),
            "wear": pick("wear", WEARS),
            "legs": pick("legs", LEGS_WOMAN if woman else LEGS_MAN)}


def look_words(looks, language):
    """割り当てた見た目の語（`language` は 0=英語 / 1=日本語）。禿頭なら髪の色は書かない。"""
    keys = ("style", "face", "wear") if looks["style"] == BALD else ("hair", "style", "face", "wear")
    return [looks[key][language] for key in keys]
