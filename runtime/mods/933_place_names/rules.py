# -*- coding: utf-8 -*-
"""世界の生成で、名前の響きと由来を決める表と、足す文。

ゲームに触らない部分だけを置く（検査と計測はこのファイルだけを読む）。
決め方は DOC.md「決め方」。
"""

#: 外国語の響き。世界に言葉の手がかりが無いときに抽選する。
SOUNDS = (
    "母音が多く柔らかい、フィンランド語に近い響き",
    "子音の固い、ドイツ語に近い響き",
    "明るく流れる、イタリア語に近い響き",
    "スラヴの言葉に近い響き",
    "アラビア語やペルシア語に近い響き",
    "ウェールズ語やアイルランド語に近い響き",
    "英語の田舎町のような響き",
    "ギリシャ語に近い響き",
    "モンゴルや中央アジアの言葉に近い響き",
    "スペイン語に近い響き",
)
#: 意味の分かる日本語の名前。
WORDS = (
    "日本の古い地名のような漢字の名",
    "漢字二字の、大陸の古い都市のような名",
    "暮らしの中の日本語をそのまま使った、意味の分かる名",
    "意味の分かる日本語の言葉に、町・村・港・坂などを付けた名",
    "ひらがなを交えた、やわらかい和語の名",
    "「〜の〜」のような、意味の分かる日本語の言い回しの名",
)
#: 童話や夢のような世界で使う名前（`WORDS` の後ろの2つ）。初めの字は読みで渡す（すみれ丘、すずの丘）。
TALE_WORDS = WORDS[4:]
#: 世界の雰囲気に合わず、抽選から外す響き。`plain` は外さない。
HARSH, GENTLE, PLAIN = "harsh", "gentle", "plain"
UNFIT = {
    HARSH: (SOUNDS[0], SOUNDS[2], WORDS[4]),      # フィンランド語・イタリア語・やわらかい和語
    GENTLE: (SOUNDS[1], SOUNDS[3], WORDS[1]),     # ドイツ語・スラヴの言葉・漢字二字の大陸の都市
}
#: 意味の分かる日本語の名前にする割合。
WORDS_RATE = 0.5

#: 土地の名が何にちなむか（由来の種類 → 材料の言葉）。1つの世界に2種類引き、その中から材料を引く。
#: 材料を渡すのは、種類だけだと世界の概要の言葉（霧・歯車など）がそのまま名前になり、どの世界でも似るため。
ORIGINS = {
    "人や家の名前": ("開いた夫婦", "最初の村長", "三人の兄弟", "粉屋の一家", "橋を架けた石工", "名の知れた薬師", "旅の楽師", "双子の姉妹",
               "腕のいい船大工", "寡黙な羊飼い", "古い領主の末娘", "帰らなかった測量師", "移り住んだ機織りの一族", "井戸を掘った老人", "働き者の未亡人", "陽気な宿の主人"),
    "暮らしの中の物や仕事": ("麦", "桶", "糸", "籠", "臼", "釘", "皿", "縄", "蜜", "藁", "革", "櫛", "鍋", "帆", "粉", "酢", "窯", "墨", "樽", "鋤", "布", "紙", "蝋", "箒"),
    "川や丘などの地形": ("瀬", "堤", "曲がり角", "浅い谷", "二股の川", "段々の斜面", "入り江", "中州", "崖", "湧き水", "平らな岩", "小さな丘", "滝", "砂地",
                 "細い尾根", "池", "洞穴", "窪地", "川の合流点", "切り通し"),
    "昔あった出来事や言い伝え": ("婚礼", "大水", "仲直り", "賭け", "迷子", "長い雨", "引っ越し", "競走", "豊作", "初雪", "約束", "忘れ物", "寝過ごした見張り", "山火事",
                   "旅人の恩返し", "消えた羊", "三日続いた祭り", "割れた鍋"),
    "そこに多い木・草・生き物": ("柳", "鷺", "樫", "狐", "蓬", "蜂", "胡桃", "鹿", "葦", "栗", "燕", "菫", "鯉", "山羊", "松", "蛙", "葡萄", "兎", "楓", "雲雀", "亀", "苔", "梨", "貂"),
    "その土地の役目": ("市", "渡し", "関所", "水汲み場", "馬の乗り継ぎ", "見張り", "荷揚げ場", "宿", "粉ひき場", "牧", "蔵", "橋の番", "裁きの場", "祭りの広場",
                "船の修理", "塩の取引", "学び舎", "境の標"),
}
#: 意味の分かる日本語の名前の材料。街ごとに、初めの字と終わりの字を1つずつ割り当てる（柳＋瀬、秋＋津）。
#: 1字だけ渡すと、その字がそのまま街の名前になる。残りを自由に考えさせると、世界の概要の言葉（鉄・錆・霧）に戻る。
#: 初めの字は種類を順に回して引くので、1つの世界の9つの名前が同じ種類に寄らない。
FIRSTS = {
    "物と仕事": "麦桶糸籠臼蜜藁櫛帆窯墨樽布紙弓笠鎌琴鈴車",
    "生き物と草木": "柳鷺樫狐蓬蜂鹿葦栗燕菫鯉松楓亀梨桐鶴椿萩鴨榎杉桑梅藤竹雁",
    "数と時": "二三五七八十百千朝夕春夏秋冬",
}
#: 初めの字の読み。やわらかい名前にするときに使う。
READINGS = dict(zip("".join(FIRSTS.values()), (
    "むぎ おけ いと かご うす みつ わら くし ほかけ かまど すみ たる ぬの かみ ゆみ かさ かま こと すず くるま "
    "やなぎ さぎ かし きつね よもぎ はち しか あし くり つばめ すみれ こい まつ かえで かめ なし きり つる つばき はぎ かも えのき すぎ くわ うめ ふじ たけ かり "
    "ふた みつば いつつ なな やつ とお もも ちよ あさ ゆう はる なつ あき ふゆ").split()))
LASTS = "瀬堤淵浜洲滝泉丘峰沢浦坂岬窪岩津島沼潟堀渡関牧蔵宿橋門港辻井舟田畑垣"
#: 大陸の古い都市の名の、終わりの字。
CITY_LASTS = "陽陵州城京関門渓嶺安寧江台丘原津"
#: 概要が空のとき、世界の名前に使う言葉。
WORLD_WORDS = ("琥珀", "鏡", "冠", "環", "糸", "門", "翼", "泉", "絹", "鯨", "柱", "庭", "舟", "盃", "硝子", "帆", "鹿", "砂時計", "階段", "潮",
               "朝", "葡萄", "梯子", "絵巻", "楽譜", "樹", "碁盤", "羽根", "羅針盤", "橋")
SLOTS = ("開始地点", "序盤の2つ目", "序盤の3つ目", "中盤の1つ目", "中盤の2つ目", "中盤の3つ目", "終盤の1つ目", "終盤の2つ目", "終盤の3つ目")
#: 1つの世界に渡す材料の数（1つ目の由来から・2つ目の由来から）。土地は9つ。
MATERIALS = (6, 3)

LANGUAGE, TALE, NONE = "language", "tale", "none"

ASK_SYSTEM = "あなたはRPGの世界設定を読む担当です。"
ASK = """次の世界の設定を読み、土地の名前がどの言葉の響きになるはずかを答える。
手がかりになるのは、実在の国・地域・時代と、設定に書かれた固有の名前（世界の名前を含む）だけ。
霧・山・鉱山・蒸気・宇宙・魔物・王国のような、どの国にもありうる物や雰囲気は手がかりにしない。
設定の文や世界の名前が日本語で書かれているだけでは、日本語の手がかりにならない。日本が舞台と分かるときだけ日本語にする。

- clue: 手がかりにした語を設定から書き写す。無ければ「なし」
- kind: 言葉の手がかりがあれば language。手がかりが無く、童話や絵本や夢のような世界なら tale。どちらでもなければ none
- language: kind が language のときだけ、言葉の名前を短く書く（例: 日本語、英語、ドイツ語）。ほかは「なし」
- tone: 世界の雰囲気。荒れ果てた・過酷な・重苦しい世界なら harsh。のどかな・明るい・かわいらしい世界なら gentle。どちらとも言えなければ plain

【設定】
- 世界の名前: {name}
- 世界の概要: {overview}"""
ASK_FIELDS = ("clue", "kind", "language", "tone")

HEAD = "【名前の付け方】"
BLOCK = HEAD + """
- 世界・土地・組織の名前は、{sound}で付ける。{writing}設定に名前が書かれているものは、その名前を使う。
{material}{world}- 9つの名前は書き出しを変え、同じ名前を2度使わない。
"""
#: 外国語の響きのとき。
KANA = "カタカナで書き、英字は使わない。日本語の言葉に訳さない。"
KANA_MATERIAL = "- 9つの土地の名は、次の由来から1つずつ取る: {}。世界に合わない由来は、近い意味のものに替える。由来はその響きの言葉に直して使い、日本語の読みは使わない。由来の説明は書かない。\n"
#: 意味の分かる日本語のとき。
NATIVE = "漢字とひらがなだけで書く。"
NATIVE_MATERIAL = ("- 土地の名は、それぞれ次の言葉を土台にする: {}。\n"
                   "- 土台の意味は残し、上の付け方に合わせて形だけを整える。ひらがなの所はひらがなのまま書く。ほかの物や天気の言葉は足さない。読みや説明は添えない。\n")
#: 世界の名前。入力した名前は訳させない。
WORLD_KEEP = "- 世界の名前は「{}」のまま変えない。\n"
WORLD_LINE = "- 世界の名前には「{}」という言葉か、その意味の言葉を入れる。\n"
#: 足す先。この見出しの前に入れる（無ければ末尾）。
NOTICE_HEAD = "【注意】"

MAX_LANGUAGE = 20

#: 「日本語」という答えを採るのに、設定に要る語（どれか1つ）。
#: 世界の名前が日本語で書かれているだけで「日本語」と答えるモデルがある（DOC.md「決め方」）。
JAPAN_SIGNS = ("日本", "和風", "江戸", "明治", "大正", "昭和", "平成", "令和", "平安", "鎌倉", "室町", "戦国", "幕府", "幕末",
               "侍", "武士", "忍者", "忍び", "陰陽師", "大名", "東京", "京都", "大阪", "大和")
JAPANESE = ("日本", "和語", "和風", "大和", "やまと")
#: 言葉の名前の代わりに書かれる、手がかりの無い答え（頭の一致で見る。「なし。」「不明」）。
NO_LANGUAGE = ("なし", "無し", "無い", "ない", "不明", "特に", "該当", "none", "unknown", "n/a")


def ask_messages(name, overview):
    return [{"role": "system", "content": ASK_SYSTEM},
            {"role": "user", "content": ASK.format(name=str(name or "").strip() or "なし",
                                                   overview=str(overview or "").strip())}]


def read_tone(answer):
    """問い合わせの答えの雰囲気。読めなければ `PLAIN`（何も外さない）。"""
    tone = str(answer.get("tone") or "").strip().lower() if isinstance(answer, dict) else ""
    return tone if tone in UNFIT else PLAIN


def fitting(table, tone):
    """響きの表から、雰囲気に合わないものを外した並び。"""
    return [sound for sound in table if sound not in UNFIT.get(tone, ())]


def read_answer(answer, setting=""):
    """問い合わせの答えを `(種類, 言葉)` にする。読めない答えと、設定（名前と概要）に日本を示す語の無い「日本語」は `(NONE, "")`。"""
    if not isinstance(answer, dict):
        return NONE, ""
    kind = str(answer.get("kind") or "").strip().lower()
    if kind == TALE:
        return TALE, ""
    language = str(answer.get("language") or "").strip()
    if kind == LANGUAGE and language and not language.lower().startswith(NO_LANGUAGE) and len(language) <= MAX_LANGUAGE \
            and "\n" not in language:
        if any(word in language for word in JAPANESE) and not any(sign in setting for sign in JAPAN_SIGNS):
            return NONE, ""
        return LANGUAGE, language
    return NONE, ""


def pairs(rng, lasts=LASTS):
    """街9つの、初めの字と終わりの字。初めの字は種類を順に回して引く。どちらの字も2度引かない。"""
    kinds = rng.sample(sorted(FIRSTS), len(FIRSTS))
    firsts = [rng.sample(FIRSTS[kind], len(SLOTS)) for kind in kinds]
    return [firsts[index % len(kinds)][index] + last for index, last in enumerate(rng.sample(lasts, len(SLOTS)))]


def grounds(rng, sound, soft=False):
    """街9つの土台の言葉。響きの型に合わせる（大陸の都市は終わりの字を替え、「〜の〜」は「の」を挟む）。

    `soft` なら初めの字を読みにする（すみれ丘）。
    """
    drawn = pairs(rng, CITY_LASTS if sound == WORDS[1] else LASTS)
    return [(READINGS[first] if soft else first) + ("の" if sound == WORDS[5] else "") + last for first, last in drawn]


def choose(rng, kind=NONE, language="", name="", tone=PLAIN):
    """1つの世界の `{sound, writing, material, world}`。`name` は入力した世界の名前（無ければ空）。

    `tone` は、響きを抽選するときだけ使う。
    """
    if kind == LANGUAGE:
        sound = "{}の地名のような響き".format(language)
        native = any(word in language for word in JAPANESE)
    else:
        native = kind == TALE or rng.random() < WORDS_RATE
        table = TALE_WORDS if kind == TALE else fitting(WORDS if native else SOUNDS, tone)
        sound = rng.choice(table)
    if native:
        material = NATIVE_MATERIAL.format("、".join("{}「{}」".format(*pair) for pair in zip(SLOTS, grounds(rng, sound, kind == TALE or sound == WORDS[4]))))
    else:
        picked = []
        for origin, count in zip(rng.sample(sorted(ORIGINS), len(MATERIALS)), MATERIALS):
            picked.extend(rng.sample(ORIGINS[origin], count))
        material = KANA_MATERIAL.format("、".join(picked))
    return {"sound": sound, "writing": NATIVE if native else KANA, "material": material,
            "world": WORLD_KEEP.format(name) if name else WORLD_LINE.format(rng.choice(WORLD_WORDS))}


def with_block(text, plan):
    """プロンプト `text` に名前の付け方の段を足した文。足し済みなら None。"""
    if not isinstance(text, str) or HEAD in text:
        return None
    block = BLOCK.format(**plan)
    at = text.rfind(NOTICE_HEAD)
    if at < 0:
        return text.rstrip() + "\n\n" + block
    return text[:at] + block + "\n" + text[at:]
