# -*- coding: utf-8 -*-
"""地図の部品の一覧と、地面・水・紙の種類（Kivy もゲームも使わない）。

部品は `parts/<シート>.png` に12個（縦長の絵のシートは8個）ずつ入り、切り出す箱は `parts/boxes.json`（`build/cut_parts.py` が書く）。
記号は「シートの2字 + 2桁の番号」。AI には記号と名前だけを見せる。

| 種類 | 使い道 |
|---|---|
| `TOWNS` | 街の絵。1〜4 が都市、5〜8 が街、9〜12 が村。8個のシートに村は無い。違うシートは `SIZES`・`OTHER_GENRE` に書く |
| `FILLS` | 街の間を埋める絵。置き方は `(記号, 名前, 置き方, 幅の下限, 幅の上限, 同じ絵との間隔)` |

幅と間隔は、横 1536 の地図での画素。置き方は次のとおり。

| 置き方 | 決まり |
|---|---|
| `wood` | 森。重ねて密に並べる |
| `row` | 建物。重ねて密に並べる。地面が市街でなければ、街のすぐ隣にだけ置く |
| `field` | 畑・花畑。縁をぼかす |
| `soft` | 山・丘など。裾を地面になじませる |
| `item` | 岩・遺跡など。離して置く |
| `reed` | 岸辺の葦など。水に少し掛かってよい |
| `shore` | 海辺の岩場など。水ぎわにだけ置く |
| `sea` | サンゴ礁など。水の上にだけ置き、縁をぼかす |
"""

TOWNS = {
    "medieval": ("ME", "中世", ("城壁に囲まれた大都市と城", "大聖堂がそびえる城壁の都市", "鍛冶と工房の煙突が並ぶ都市", "塔の崩れた廃墟の都市",
                              "石造りの家が集まる町", "桟橋と船のある港町", "坑道とやぐらのある鉱山の町", "市場の天幕が並ぶ町",
                              "茅葺きの農村", "水車小屋のある村", "丸太の柵で囲まれた砦の村", "傾いた家ばかりのさびれた村")),
    "magic": ("MA", "魔法", ("宙に浮く島の上の都市", "巨大な水晶の塔を囲む魔法都市", "白銀と金の王城の都市", "大樹に家が並ぶエルフの都",
                           "尖塔の並ぶ魔法学院の町", "岩壁に彫られたドワーフの町", "空飛ぶ帆船の港町", "滝と運河の水の町",
                           "大きな茸の家の村", "丸い扉のある丘の家の村", "環状の巨石を囲む聖地の村", "風車と光る花畑の村")),
    "dark": ("DA", "暗黒", ("黒い尖塔の城がそびえる都市", "高い壁に囲まれたゴシックの大都市", "大聖堂と墓地の都市", "火山のふもとの黒鉄の要塞都市",
                          "古い洋館を囲む町", "黒い運河と倉庫の港町", "監獄の塔がある町", "地下墓所の入口を囲む町",
                          "沼の上の高床の村", "かがり火と木の杭の柵の村", "朽ちた風車のある貧しい村", "黒い石碑を囲む村")),
    "wa": ("WA", "和風", ("天守のある城下町", "五重塔のある碁盤の目の都", "大きな神社の門前の都市", "堀と蔵の並ぶ商人の都市",
                        "湯けむりの上る温泉町", "帆掛け船の港町", "赤い提灯の並ぶ歓楽街", "街道沿いの宿場町",
                        "合掌造りの村", "棚田に囲まれた農村", "網を干した漁村", "竹林に隠れた里")),
    "steam": ("ST", "近世", ("歯車と煙突の蒸気機関の大都市", "時計塔とレンガの都市", "飛行船の発着場のある都市", "議事堂と石畳の都市",
                           "木造の店が並ぶ西部の開拓町", "鉄道駅と蒸気機関車の町", "金鉱の町", "帆船の港と砲台の町",
                           "牧場と風車の村", "丸太の壁の騎兵隊の砦", "川沿いの紡績工場の村", "天幕の並ぶ採掘者の野営地")),
    "modern": ("MO", "現代", ("高層ビルの大都市", "大きな橋と湾岸の高層マンションの都市", "空港のある都市", "寺や古い家並みと近代ビルが混ざる都市",
                            "駅と商業ビルの町", "学校を中心にした町", "工場と貨物港の町", "大きな病院と大学の町",
                            "郊外の戸建て住宅地", "山あいの温泉旅館の集落", "田んぼに囲まれた農村", "灯台のある漁村")),
    "future": ("FU", "近未来", ("高架に囲まれたビル街の都市", "企業の本社ビルのある都市", "煙突と配管だらけの工業都市", "ビルが崩れた廃墟の都市",
                             "中層ビルと高架のある町", "クレーンとコンテナの港町", "研究所とアンテナのある町", "透明なドームに覆われた町",
                             "廃材とトタンの小屋の集落", "太陽光パネルと風車のある村", "コンテナを積み重ねた集落", "半分壊れて人の気配が無い村")),
    "future2": ("FV", "近未来", ("光る看板が密集する歓楽街", "上層の高級街と下層の貧民街が重なった都市", "空に浮かぶ円盤型の都市", "観覧車とドームのある娯楽都市",
                              "砂浜とホテルの並ぶ海辺の街", "巨大な集合住宅が並ぶ労働者の街", "冷却塔とアンテナのあるデータセンター", "壁と監視塔に囲まれた軍事基地",
                              "庭のある静かな療養施設", "地下への大きな入口がある居住区", "屋台と天幕が密集する闇市", "鉄板の壁で囲まれた生存者の集落")),
    "skyline": ("SK", "近未来", ("ネオンに輝く超高層ビルが林立する大都市", "壁一面が光る巨大企業の塔と摩天楼の都市", "光る空中道路と空飛ぶ車の都市", "光る大橋と湾岸の摩天楼の都市",
                              "立体映像の広告が浮かぶ歓楽街", "白く輝く上層と雑多な下層が積み重なった街", "光るガラスのピラミッドの街", "カジノと劇場と大観覧車の娯楽街")),
    "spacecity": ("SC", "宇宙", ("光る軌道エレベーターを囲む大都市", "光る輪が重なる宇宙ステーションの都市", "巨大な宇宙船が並ぶ宇宙港の都市", "白銀の尖塔が林立する帝国の首都",
                              "ドームの中に高層都市がある居住地", "紫と水色の結晶の異星の街", "円盤が光の柱でつながった空中の街", "星の光を集める光炉の街")),
    "space": ("SP", "宇宙", ("ロケットの発射台がある宇宙港の都市", "輪の形の宇宙ステーション", "天へ伸びる軌道エレベーターの都市", "巨大な宇宙船を改造した都市",
                           "通路でつながったドームの居住地", "月面の採掘基地", "海に浮かぶ六角形の海上都市", "異星人の丸みのある有機的な街",
                           "着陸船を囲む入植地", "温室の並ぶ農業拠点", "氷原の調査基地", "墜落した宇宙船を使った村")),
    "postapoc": ("PO", "文明崩壊後", ("廃ビルを橋と壁でつないだ都市", "壊れた競技場の中の街", "座礁した大型船の上の街", "ダムの上の要塞都市",
                                "地下鉄の入口を囲む町", "高速道路の上に築かれた町", "精油所を使った町", "廃遊園地の町",
                                "廃バスと車を円く並べた村", "給水塔を囲む村", "地下シェルターの入口の集落", "学校の跡を使った村")),
    "fairy": ("FA", "童話", ("お菓子でできた城の都市", "おもちゃの積み木の都市", "緑の宝石の宮殿の都", "雲の上の城",
                           "ティーポットとカップの家の町", "氷の城と雪の町", "貝殻の家の海辺の町", "巨大な本を積み上げた町",
                           "靴の形の家の村", "かぼちゃの家の村", "丸い家と羊の村", "地面に絵の具が混ざり合う村")),
    "medieval2": ("MD", "中世", ("折れた巨大な塔と大神殿の都市", "古代帝国の遺跡の上の都市", "廃神殿と傾いた塔の間に市が立つ都市", "トランプの札の城の都市",
                               "白壁の街", "荷馬車の集まる街道の宿場町", "大きな天秤のある市場町", "写字院と書庫の町",
                               "鐘楼と麦畑の村", "炭焼き窯の村", "遺跡を掘る拾い屋の村", "巡礼者の宿と祠の村")),
    "bleak": ("BL", "中世", ("谷間の鍛冶の町", "道化師の大天幕の町", "桟橋の並ぶ湖畔の漁師町", "沼のほとりの祠の町",
                           "森の奥の薬草の村", "霧に包まれた漁村", "飢饉で荒れた農地の町", "測量やぐらのある前進拠点",
                           "ガラスと鏡の町", "錆びた廃工場の村", "生贄の祭壇を囲む村", "霧に閉ざされた山の寒村")),
    "desert": ("DE", "砂漠", ("土の高い塔の家が密集する城壁都市", "青いタイルの丸屋根の隊商都市", "岩壁に神殿を彫った谷の都", "ピラミッドと巨像の川辺の都",
                            "白い家と青い丸屋根の崖の町", "青く塗られた山腹の町", "きのこ形の岩をくり抜いた町", "巨大な岩棚の下の町",
                            "泥の塔の礼拝所を囲む村", "赤土の壁と隅の塔の集落", "大きな竪穴の中の地下の村", "オアシスと黒い天幕の遊牧民の村")),
    "asia": ("AS", "アジアと古代", ("朱塗りの宮殿と碁盤の目の大都", "大きな木の橋がかかる運河の都", "密林の石の寺院都市", "湖に浮かぶ階段神殿の都",
                               "川に張り出す木の家の町", "赤い提灯の石段の山の町", "山上の白い宮殿の高原の町", "大理石の神殿と円形劇場の町",
                               "円い土壁の集合住宅の村", "尾根の石積みと段々畑の村", "草原の白い天幕の村", "仏塔の並ぶ平原の村")),
    "north": ("NO", "中世", ("宮殿と運河の水の都", "干潟の島に修道院が積み上がる都市", "星形の堀の要塞都市", "円い城壁に赤い屋根が詰まる都市",
                           "色とりどりの木の倉庫の港町", "峡谷をまたぐ石橋の町", "巨大な石の水道橋の町", "雪に埋もれた丸太の町",
                           "湖上の高床の村", "岩柱の上の修道院の村", "とんがり石屋根の白い家の村", "氷の家と犬ぞりの村")),
    "legend": ("LE", "魔法", ("建てかけの天を突く巨塔の都市", "底の見えない大穴の縁の都市", "泡に包まれた海底の都市", "巨大な亀の背の都市",
                            "機械の脚で歩く城の町", "鍾乳洞の大空洞の地下の町", "竜の骨の中の町", "石の巨人に家が建つ町",
                            "糸杉と墓室の静かな島の村", "巨大な切り株の村", "逆さの帆船を屋根にした村", "吊り橋に籠の家が下がる村")),
    "wreck": ("WR", "文明崩壊後", ("増築を重ねた高層の巨大な貧民街", "キャタピラで走る移動都市", "水没した摩天楼の上の都市", "階段状の巨大な1つの建物の都市",
                               "海上の油田と桟橋の町", "集合住宅で埋まった炭鉱の島", "砂に埋もれた摩天楼の町", "装甲列車の町",
                               "移動住宅を積み上げた村", "倒れた巨大機械の残骸の村", "氷に閉ざされた砕氷船の村", "植物に呑まれた駅の村")),
    "heroic": ("HE", "中世", ("白い巨塔から大通りが延びる迷宮の都市", "岩山を七段の白い城壁が巻く城塞都市", "三重の高い円い城壁の都市", "巨大な円形闘技場の都市",
                            "冒険者ギルドの館と酒場の町", "湖を渡る長い石橋の上の町", "金の丸屋根の賭博場と回転木馬の娯楽の町", "難破船の酒場と大砲の海賊の町",
                            "滝の谷の優美なエルフの里", "牙の門と毛皮の天幕の獣人の集落", "ぶどう畑と酒蔵の村", "断崖の竜使いの里")),
    "grim": ("GR", "暗黒", ("巨大な頭骨が城門の魔族の都", "尖塔と石橋と階段が積み重なる都市", "黄金の大樹がそびえる王都", "巨大な女神像と大階段の聖都",
                          "吸血鬼の城がそびえる崖の下の町", "大釜と煙の錬金術の工房の町", "地下迷宮の入口を囲む露店と宿の町", "大きな鉄の門で谷をふさぐ関所の町",
                          "ねじれた木の間の魔女の集落", "朽ちた巨大な剣が刺さる古戦場の村", "崖の洞穴の小鬼の集落", "石の風車が並ぶ谷の村")),
    "modern2": ("MN", "現代", ("大型画面のビルが囲む大きな交差点の都市", "風力発電の風車と校舎の並ぶ人工島の学園都市", "石像と尖塔の黒い摩天楼の都市", "大聖堂の丸屋根と石橋のヨーロッパの首都",
                             "飲み屋の看板が並ぶ夜の歓楽街", "海沿いの坂と線路と踏切の町", "電波塔の見える昔の商店街", "同じ形の棟が並ぶ団地",
                             "給水塔と給油所のある一本道の田舎町", "古い神社とダムのある山奥の村", "赤瓦と石垣の南の島の村", "弾痕だらけの家が並ぶ紛争地の集落")),
    "steam2": ("SB", "近世", ("赤煉瓦の駅と路面電車の帝都", "鉄の塔とガラスの展示館の博覧会の都", "幾何学庭園の大宮殿の王都", "気球とプロペラで浮く白い空中都市",
                            "崖の上の白い街と下の工房街の二層の街", "時計塔と赤屋根の坂の港町", "外輪船の着く川の港町", "煉瓦のビルと高架鉄道の町",
                            "雪山のふもとの牧草地の山小屋の村", "鯨と煉瓦の工場の捕鯨の村", "白い土壁の教会と鐘の荒野の村", "塹壕と鉄条網の前線の村")),
    "school": ("SA", "現代", ("時計塔と中庭のある大きな学園", "昇降口のある高校の校舎", "屋台の並ぶ文化祭の学校", "礼拝堂と薔薇の庭の女子学院",
                            "体育館と陸上トラック", "部活の部室棟", "蔦のからむ木造の旧校舎", "ベランダの並ぶ学生寮",
                            "煉瓦の図書館", "武道場と弓道場", "学校のプール", "赤い屋根の田舎の分校")),
    "academy": ("AC", "魔法", ("岩山の城の魔法学園", "4色の塔が囲む魔法学園", "空に浮かぶ島の魔法学園", "騎士と士官の学校",
                             "赤い屋根の塔の学生寮", "青い屋根と望遠鏡の学生寮", "箒で飛ぶ競技場", "丸屋根の大図書館",
                             "ガラスの温室と薬草園", "決闘と魔法の訓練場", "魔の森の入口の番小屋", "菓子屋と杖屋の並ぶ学園の門前町")),
}
#: 段と規模が揃っていないシートの、部品ごとの規模。
SIZES = {"bleak": "town town town town village village town town town village village village",
         "academy": "city city city city town town town town village village village town"}
#: シートと違う時代の絵 `記号: 時代`。
OTHER_GENRE = {"MD04": "童話", "BL09": "近未来", "BL10": "近未来", "BL11": "近未来", "BL12": "近未来",
               "WR01": "近未来", "WR04": "近未来", "WR05": "近未来", "WR06": "現代", "WR09": "近未来",
               "HE09": "魔法", "HE10": "魔法", "HE12": "魔法", "GR03": "魔法", "GR04": "中世", "GR06": "魔法", "GR07": "中世", "GR08": "中世", "GR12": "中世"}
#: もう1つの時代の世界でも使える絵 `記号: 時代`（AI に見せる一覧の両方に載せる）。
ALSO_GENRE = {"MD04": "中世", "BL07": "暗黒", "BL09": "童話", "BL11": "暗黒", "BL12": "中世",
              "DE05": "中世", "DE06": "中世", "DE07": "中世", "DE08": "中世", "DE11": "中世", "AS05": "和風", "AS06": "和風", "AS08": "中世", "AS10": "中世",
              "NO03": "近世", "NO05": "近世", "LE01": "中世", "LE02": "中世", "LE03": "童話", "LE04": "童話", "LE05": "近世", "LE06": "中世", "LE07": "暗黒",
              "LE09": "暗黒", "LE10": "童話", "LE11": "中世", "LE12": "中世", "WR01": "文明崩壊後", "WR02": "近世", "WR03": "近未来", "WR05": "現代",
              "WR06": "近未来", "WR08": "近世", "WR09": "文明崩壊後", "WR11": "近未来",
              "HE01": "魔法", "HE07": "童話", "HE08": "近世", "HE09": "中世", "HE10": "中世", "HE12": "中世", "GR03": "中世", "GR04": "魔法", "GR06": "中世", "GR07": "魔法",
              "GR08": "暗黒", "GR09": "童話", "GR11": "魔法", "GR12": "文明崩壊後", "MN03": "近未来", "SB08": "現代", "SB12": "現代",
              "SA01": "近未来", "SA04": "近世", "SA07": "近世", "SA09": "近世", "AC01": "中世", "AC02": "中世", "AC04": "中世", "AC05": "中世", "AC06": "中世", "AC08": "近世", "AC09": "現代", "AC11": "童話", "AC12": "童話"}

FILLS = {
    "nature": ("NA", "自然", (
        ("岩山", "soft", 150, 215, 0), ("雪山", "soft", 150, 215, 120), ("草の丘", "soft", 120, 165, 0), ("火山", "soft", 190, 220, 9999),
        ("針葉樹の森", "wood", 105, 150, 0), ("広葉樹の森", "wood", 100, 140, 0), ("枯れ木の林", "soft", 95, 130, 0), ("茂み", "soft", 65, 99, 0),
        ("大きな岩", "item", 50, 85, 0), ("切り立った崖", "soft", 110, 140, 330), ("葦の湿地", "reed", 85, 120, 0), ("砂丘", "soft", 120, 170, 0))),
    "nature2": ("NB", "農地と気候", (
        ("麦畑", "field", 110, 140, 150), ("果樹園と野菜畑", "field", 105, 130, 260), ("牧草地", "field", 105, 135, 220), ("砂浜とヤシの木", "shore", 115, 135, 300),
        ("滝のある崖", "item", 105, 125, 380), ("小さな湖", "field", 105, 130, 300), ("浅瀬の小島", "shore", 105, 125, 380), ("海辺の岩場", "shore", 115, 135, 300),
        ("熱帯のジャングル", "wood", 110, 140, 0), ("砂漠のオアシス", "field", 110, 130, 400), ("氷河", "field", 115, 145, 240), ("花畑", "field", 110, 140, 140))),
    "magicland": ("MB", "魔法の土地", (
        ("水晶の群れ", "item", 90, 120, 170), ("巨大な茸の森", "wood", 105, 140, 0), ("光る葉の大木", "wood", 115, 150, 210), ("宙に浮く岩と小島", "item", 115, 140, 330),
        ("環状の巨石", "item", 105, 125, 450), ("古代の神殿跡", "item", 105, 125, 400), ("溶岩の大地", "soft", 120, 150, 0), ("青緑の温泉", "item", 110, 135, 380),
        ("光る花の草原", "field", 100, 130, 0), ("巨大な根の森", "wood", 110, 145, 0), ("氷の柱と霜の大地", "soft", 110, 140, 0), ("竜の巣のある岩山", "item", 120, 140, 9999))),
    "darkland": ("DB", "呪われた土地", (
        ("墓地", "item", 100, 125, 220), ("黒い茨", "item", 75, 99, 0), ("黒い木の森", "wood", 110, 145, 0), ("巨大な獣の骨", "item", 105, 125, 600),
        ("黒く尖った岩山", "soft", 110, 150, 0), ("地面の裂け目", "item", 115, 140, 380), ("濁った沼", "field", 100, 130, 0), ("灰の丘", "soft", 115, 145, 0),
        ("古い戦場", "item", 85, 99, 380), ("崩れた礼拝堂", "item", 85, 99, 450), ("石像の並ぶ荒れ地", "item", 85, 99, 450), ("枯れた麦畑とかかし", "item", 85, 99, 330))),
    "waland": ("WB", "和風の土地", (
        ("竹林", "wood", 105, 135, 0), ("桜の林", "wood", 105, 140, 0), ("紅葉の林", "wood", 105, 140, 0), ("松の生えた岩山", "item", 105, 135, 150),
        ("棚田", "field", 110, 135, 150), ("茶畑の丘", "field", 110, 135, 200), ("雪をかぶった独立峰", "soft", 190, 220, 9999), ("杉の森", "wood", 105, 140, 0),
        ("鳥居の並ぶ参道", "item", 100, 120, 450), ("石灯籠と祠", "item", 90, 110, 380), ("小川と太鼓橋", "item", 105, 125, 450), ("波の打ち寄せる岩場", "shore", 105, 130, 300))),
    "frontier": ("FR", "開拓地と工場地帯", (
        ("赤い岩の台地", "soft", 125, 170, 120), ("サボテンの荒野", "soft", 105, 135, 0), ("乾いた峡谷", "field", 120, 150, 260), ("枯れ草の平原", "field", 110, 140, 0),
        ("線路と木の鉄橋", "field", 120, 140, 330), ("油井", "item", 105, 125, 300), ("柵で囲まれた牧草地", "field", 105, 135, 200), ("麦畑と納屋", "field", 115, 135, 260),
        ("廃坑の入口", "item", 100, 120, 400), ("レンガの工場", "row", 115, 140, 180), ("レンガの家並み", "row", 110, 135, 0), ("木造の家並み", "row", 110, 135, 0))),
    "alienland": ("AB", "異星の土地", (
        ("クレーターのある月面", "soft", 115, 150, 0), ("赤い砂と岩の平原", "soft", 115, 150, 0), ("大きな葉の異星の森", "wood", 110, 140, 0), ("光る触手の植物", "item", 100, 125, 140),
        ("六角柱の岩", "item", 100, 130, 140), ("割れた氷の平原", "field", 115, 145, 0), ("緑に光る液体の湖", "field", 110, 135, 300), ("巨大な球の菌類", "item", 100, 125, 150),
        ("太陽光パネル", "field", 110, 130, 220), ("通信アンテナ", "item", 100, 120, 330), ("着陸場とコンテナ", "item", 110, 130, 330), ("宇宙船の残骸", "item", 110, 130, 600))),
    "ruin": ("RU", "荒廃した土地", (
        ("コンクリートの瓦礫", "item", 100, 135, 0), ("崩れた建物の跡", "item", 110, 145, 0), ("錆びた廃車", "item", 80, 99, 190), ("倒れた鉄塔", "item", 110, 130, 300),
        ("ひび割れた大地", "soft", 100, 140, 0), ("砂に埋もれた建物", "item", 125, 155, 210), ("汚染された水たまり", "soft", 100, 130, 260), ("爆発のくぼ地", "soft", 120, 150, 330),
        ("枯れ木と瓦礫", "soft", 105, 140, 0), ("捨てられた機械と配管", "item", 100, 125, 170), ("ドラム缶と廃棄物", "item", 85, 99, 150), ("崩れた高架道路", "item", 130, 150, 300))),
    "urban": ("UR", "古びた市街", (
        ("古い住宅", "row", 105, 140, 0), ("中層ビル", "row", 110, 145, 0), ("暗い高層ビル", "row", 120, 155, 0), ("倉庫と小さな工場", "row", 115, 150, 0),
        ("トタンの小屋", "row", 100, 130, 0), ("廃ビル", "row", 110, 140, 0), ("団地", "row", 115, 145, 0), ("古い商店", "row", 115, 145, 0),
        ("高架道路と建物", "row", 140, 160, 300), ("コンクリートの運河", "row", 140, 160, 300), ("貯水タンクと配管", "row", 115, 140, 200), ("建物に囲まれた公園", "row", 125, 145, 280))),
    "downtown": ("DT", "にぎわう市街", (
        ("ネオンの繁華街", "row", 120, 150, 125), ("ガラス張りのオフィス街", "row", 120, 150, 125), ("ホテルと劇場", "row", 125, 145, 260), ("大型画面のある駅前広場", "row", 130, 150, 380),
        ("明かりのついたマンション", "row", 115, 145, 0), ("店が並ぶ大通り", "row", 120, 145, 0), ("屋根つきの商店街", "row", 120, 140, 260), ("屋上庭園のある白いビル", "row", 120, 140, 230),
        ("手入れされた住宅地", "row", 115, 140, 0), ("車の流れる高架道路", "row", 140, 160, 330), ("川沿いの遊歩道", "row", 140, 160, 380), ("噴水のある広場", "row", 130, 150, 380))),
    "neon": ("NE", "ネオンの市街", (
        ("窓の光る高層ビル群", "row", 125, 150, 0), ("桃色と水色のネオンの繁華街", "row", 125, 150, 0), ("ガラスのタワー群", "row", 125, 150, 130), ("光る画面に囲まれた交差点", "row", 125, 150, 260),
        ("提灯と屋台の路地", "row", 125, 145, 200), ("光る高架線路とビル", "row", 130, 150, 240), ("空中通路でつながったビル", "row", 125, 150, 150), ("屋上庭園の高級マンション", "row", 125, 150, 200),
        ("光る看板の商業ビル", "row", 125, 150, 0), ("光の線が入った倉庫", "row", 125, 150, 200), ("ネオンの映る運河", "row", 130, 150, 300), ("立体映像の円形広場", "row", 125, 145, 420))),
    "medievalrow": ("MR", "中世の家並み", (
        ("赤い屋根の家並み", "row", 110, 135, 100), ("石造りの家並み", "row", 110, 135, 100), ("木組みの家並み", "row", 110, 135, 100), ("貧しい小屋の家並み", "row", 100, 125, 0),
        ("貴族の邸宅", "row", 115, 135, 340), ("職人の工房", "row", 110, 130, 240), ("市場の広場", "row", 115, 130, 380), ("城壁と門", "row", 105, 120, 380),
        ("教会を囲む家並み", "row", 110, 130, 320), ("川と石橋と家並み", "row", 115, 135, 350), ("兵舎と訓練場", "row", 115, 130, 380), ("川港の倉庫", "row", 115, 130, 350))),
    "homes": ("HO", "砂漠・アジア・和風の家並み", (
        ("砂漠の土の家並み", "row", 110, 135, 100), ("砂漠の丸屋根の家並み", "row", 110, 135, 100), ("砂漠の天幕の市場", "row", 115, 130, 300), ("砂漠の中庭の屋敷", "row", 115, 135, 300),
        ("中華風の瓦屋根の家並み", "row", 110, 135, 0), ("中華風の中庭の屋敷", "row", 115, 135, 240), ("提灯の市場通り", "row", 115, 135, 260), ("水路沿いの白壁の家並み", "row", 115, 135, 260),
        ("和風の町家", "row", 110, 135, 0), ("武家屋敷", "row", 115, 135, 240), ("白壁の蔵", "row", 110, 130, 180), ("和風の長屋", "row", 105, 130, 150))),
    "lands": ("LA", "雪国・砂漠・水辺の土地", (
        ("雪の針葉樹の森", "wood", 105, 145, 0), ("雪の丘", "field", 115, 150, 0), ("雪の積もった家並み", "row", 110, 135, 100), ("ゴシックの暗い家並み", "row", 110, 135, 0),
        ("ナツメヤシの林", "wood", 105, 130, 150), ("砂に埋もれた石柱と石像", "item", 110, 130, 500), ("緑の生えた奇岩の峰", "item", 110, 140, 130), ("水田", "field", 110, 140, 140),
        ("蓮の池", "field", 105, 130, 300), ("サンゴ礁", "sea", 105, 130, 190), ("水没した古い家並み", "sea", 115, 140, 300), ("座礁した古い帆船", "shore", 105, 120, 700))),
    "campus": ("CA", "学園の敷地と通学路", (
        ("校舎の棟", "row", 120, 140, 170), ("運動場", "field", 120, 145, 260), ("テニスコート", "field", 115, 135, 330), ("花壇と噴水の中庭", "row", 115, 130, 260),
        ("桜並木", "row", 115, 135, 150), ("銀杏並木", "row", 115, 135, 240), ("坂の住宅街の通学路", "row", 115, 135, 200), ("川の土手", "field", 120, 140, 330),
        ("石の回廊の中庭", "row", 115, 135, 260), ("石造りの校舎", "row", 120, 140, 170), ("小さな温室と薬草の畑", "row", 110, 130, 260), ("生垣の迷路の庭園", "row", 115, 130, 300))),
}
#: 似合う土地の決まっている部品 `(記号, 時代)`。街の絵がこの時代の物でなければ、周りに置かない。
HOMES = (
    ("MR01 MR02 MR03 MR04 MR05 MR06 MR07 MR08 MR09 MR10 MR11 MR12 FR10 FR11 FR12 LA03 LA04", ("中世", "魔法", "暗黒", "近世", "現代", "近未来", "宇宙", "文明崩壊後", "童話")),
    ("HO01 HO02 HO03 HO04", ("砂漠", "中世", "魔法", "暗黒", "文明崩壊後")), ("HO05 HO06 HO07 HO08", ("アジアと古代", "魔法", "現代")),
    ("HO09 HO10 HO11 HO12", ("和風", "現代")), ("CA01 CA02 CA03 CA07", ("現代", "近未来")), ("CA05", ("現代", "近未来", "和風")), ("CA04 CA06 CA08", ("現代", "近未来", "近世")),
    ("CA09 CA10 CA11 CA12", ("中世", "魔法", "近世", "童話", "現代")), ("LA10", ("砂漠", "中世", "魔法", "童話", "和風", "アジアと古代", "近世", "現代", "宇宙")),
)
HOMES = {code: genres for codes, genres in HOMES for code in codes.split()}
#: 同じ部品の絵違い。
ALTERNATES = {"downtown": "downtown_alt", "frontier": "frontier_alt"}

#: 地面 `名前: (明るい紙での色, 塗り方)`。塗り方は soft / dry（ひび割れ）/ slab（石畳）/ concrete / city（道路と区画）。
GROUNDS = {
    "草地": ((164, 180, 118), "soft"), "森の緑": ((124, 152, 98), "soft"), "枯れ草": ((190, 174, 120), "soft"),
    "荒れ地": ((158, 130, 100), "dry"), "灰の土地": ((140, 132, 126), "dry"), "砂地": ((204, 176, 126), "dry"),
    "雪原": ((214, 222, 230), "soft"), "氷原": ((192, 214, 230), "soft"), "岩場": ((150, 142, 134), "dry"),
    "黒い岩地": ((94, 86, 86), "dry"), "赤い土": ((182, 116, 88), "dry"), "月面": ((152, 150, 150), "soft"),
    "湿地": ((126, 134, 106), "soft"), "石畳": ((160, 152, 140), "slab"), "コンクリート": ((160, 154, 144), "concrete"),
    "市街": ((138, 134, 128), "city"), "桃色の大地": ((222, 158, 172), "soft"), "黄色の大地": ((232, 200, 122), "soft"),
    "空色の大地": ((160, 194, 222), "soft"), "紫の大地": ((160, 140, 188), "soft"),
}
#: 地面ごとの、空いた所を埋める部品（街に選ばれた部品のうち、置ける物が無いとき）。
MASS = {
    "草地": "NA06", "森の緑": "NA05", "枯れ草": "NA03", "荒れ地": "NA08", "灰の土地": "DB08", "砂地": "NA12", "雪原": "LA01", "氷原": "MB11", "岩場": "NA01",
    "黒い岩地": "DB05", "赤い土": "NA01", "月面": "AB01", "湿地": "NA08", "石畳": "NA03", "コンクリート": "UR02", "市街": "UR02",
    "桃色の大地": "NA06", "黄色の大地": "NA03", "空色の大地": "NA06", "紫の大地": "NA06",
}
#: 夜景として描く時代（暗い紙のとき）。
NIGHT = ("近未来", "宇宙")
#: 初めから夜の色で描いてあるシート（暗くし直さない）。
DRAWN_DARK = ("skyline", "spacecity", "neon")
#: 夜景で明かりを光らせる、周りの部品のシートと記号（丘や岩は、明るい色でも光らせない）。
LIT = ("neon", "downtown", "urban", "FR10", "AB04", "AB07", "AB10", "AB11", "MB09")
#: 道路や舗装を使わない時代。
UNPAVED = ("中世", "魔法", "暗黒", "和風", "童話", "砂漠", "アジアと古代")
#: 車や電気のある時代。街の名前から絵を選ぶとき、この時代の世界とほかの世界の絵を混ぜない。
RECENT = ("現代", "近未来", "宇宙", "文明崩壊後")
#: 道路や舗装を使わない時代の街の周りに置かない、周りの部品のシート。
RECENT_FILLS = ("urban", "downtown", "neon")
#: 建物の部品を街から離して置いてよい地面。
BUILT = ("city", "concrete")
WATERS = ("なし", "沼", "湖", "海")
#: 紙 `名前: {...}`。soil: 陸の基調、base: 陸の外、stain: 外のむらと陸の周りの影、ripple: 陸の縁に沿う線、ink: 縁の線、water、
#: land: 土地の色に掛ける割合、art: 部品の明るさ、tint: 部品を土地の色へ寄せる割合、dark: 暗い紙。
#: 夜の街だけが持つ色。street: 舗装に掛ける色、cars: 道路の光の2色、wall: 昼の色で描いた建物の壁に掛ける色。
PAPERS = {
    "明るい羊皮紙": {"soil": (226, 211, 168), "base": (236, 224, 194), "stain": (214, 196, 156), "ripple": (92, 70, 48), "ink": (92, 70, 48),
               "water": (112, 164, 178), "land": 1.0, "art": 1.0, "tint": .12},
    "古びた羊皮紙": {"soil": (210, 194, 150), "base": (222, 208, 172), "stain": (196, 178, 138), "ripple": (76, 58, 42), "ink": (76, 58, 42),
               "water": (82, 106, 112), "land": .92, "art": .97, "tint": .22},
    "くすんだ羊皮紙": {"soil": (176, 164, 134), "base": (150, 138, 114), "stain": (122, 111, 92), "ripple": (46, 38, 32), "ink": (46, 38, 32),
                "water": (62, 74, 72), "land": .76, "art": .96, "tint": .40},
    "白い紙": {"soil": (244, 232, 212), "base": (252, 246, 238), "stain": (232, 216, 214), "ripple": (128, 92, 104), "ink": (128, 92, 104),
            "water": (150, 206, 228), "land": 1.05, "art": 1.02, "tint": .06},
    "暗い土": {"soil": (112, 105, 99), "base": (78, 73, 71), "stain": (60, 56, 55), "ripple": (150, 140, 126), "ink": (24, 21, 20),
            "water": (50, 82, 94), "land": .80, "art": 1.0, "tint": .12, "dark": True},
    "夜の街": {"soil": (66, 70, 96), "base": (20, 22, 36), "stain": (12, 13, 24), "ripple": (70, 200, 230), "ink": (8, 9, 18),
            "water": (16, 58, 98), "land": .62, "art": 1.0, "tint": .16, "dark": True,
            "street": (.59, .656, .95), "cars": ((60, 225, 255), (255, 70, 190)), "wall": (.90, 1.05, 1.37)},
}
#: 近未来の街が過半の世界で使う紙。世界の時代で決まるので、AI に見せる一覧には載せない。
CITY_NIGHT = "夜の街"
#: 紙に `wall` があるとき、壁をその色へ寄せるシート（昼の灰色や茶色で描いてある、近い時代の建物）。
DAYLIT = ("downtown", "modern", "modern2", "school", "campus", "future", "future2", "urban")
#: 世界の時代ごとの、AI が使えないときの紙と、周りに置く部品と、地面。
GENRES = {
    "medieval": ("古びた羊皮紙", ("NA06", "NA03", "NB01", "NA05"), "草地"), "magic": ("明るい羊皮紙", ("NA06", "MB09", "NA03", "MB03"), "草地"),
    "dark": ("くすんだ羊皮紙", ("DB03", "NA07", "DB05", "DB01"), "灰の土地"), "wa": ("明るい羊皮紙", ("WB08", "WB05", "WB03", "WB01"), "草地"),
    "steam": ("古びた羊皮紙", ("FR04", "FR02", "FR08", "NA03"), "枯れ草"), "modern": ("明るい羊皮紙", ("DT09", "DT05", "DT06", "NA06"), "市街"),
    "future": ("夜の街", ("NE01", "DT05", "NE02", "DT02", "UR02"), "市街"), "space": ("暗い土", ("AB01", "AB05", "AB02", "AB10"), "月面"),
    "postapoc": ("暗い土", ("RU09", "RU01", "RU02", "RU05"), "荒れ地"), "fairy": ("白い紙", ("NB12", "NA06", "MB02", "NB03"), "黄色の大地"),
    "desert": ("明るい羊皮紙", ("NA12", "FR01", "LA05", "NB10"), "砂地"), "asia": ("明るい羊皮紙", ("WB01", "LA08", "LA07", "NA06"), "草地"),
}
#: 世界の時代を言葉で見分けるための語（AI が使えないとき）。
GENRE_WORDS = {
    "medieval": "騎士 王国 城壁 ギルド 冒険者 領主 教会", "magic": "魔法 魔術 魔力 精霊 エルフ ドワーフ 竜 ドラゴン 学院 魔導", "dark": "呪い 瘴気 亡霊 墓 疫病 吸血鬼 闇 死霊",
    "wa": "侍 忍 妖怪 神社 将軍 藩 城下 鬼 陰陽", "steam": "蒸気 鉄道 保安官 開拓 西部 銃士 飛行船 牧場", "modern": "高校 学園 部活 文化祭 放課後 会社 警察 商店街 駅前 スマホ 現代 マンション",
    "future": "サイバー 企業 アンドロイド ネオン ドローン ハッカー メガシティ 財閥 高層ビル", "space": "宇宙 惑星 銀河 星系 宇宙船 ステーション 異星 コロニー",
    "postapoc": "核 文明崩壊 生存者 シェルター 汚染 放射能 荒廃 終末", "fairy": "お菓子 おもちゃ 童話 絵本 夢の きのこ トランプ ぬいぐるみ",
    "desert": "砂漠 オアシス 隊商 ピラミッド スルタン 砂丘", "asia": "仙人 道士 武侠 武林 仏塔 遊牧 宗門 皇宮",
}
#: 街の名前にある語（正規表現）と、それに合う街の絵。AI がこの中から選んでいなければ、ここから選び直す。
#: 港や砦のように、街の様子がそれだけでは決まらない語は入れない（説明を読んだ AI の答えのほうが合う）。
NAME_WORDS = (
    ("エメラルド|翡翠", "FA03"), ("きのこ|キノコ|茸", "MA09"), ("菓子|キャンディ|チョコレート|ケーキ|クッキー", "FA01"), ("おもちゃ|オモチャ|玩具|積み木", "FA02"),
    ("茶会|(?<!シ)ティー(?=・|タウン|タイム|パーティ|ポット)", "FA05"), ("氷|雪", "FA06 NO08 NO12 SP11 WR11"), ("貝殻", "FA07"), ("かぼちゃ|カボチャ|パンプキン", "FA10"), ("羊(?!皮)", "FA11"),
    ("水晶|クリスタル|結晶", "MA02 SC06"), ("エルフ", "MA04 HE09"), ("大樹|世界樹", "MA04 GR03"), ("ドワーフ", "MA06"), ("魔法学|学院", "MA05 AC01 AC02 AC03 AC04 SA04 SA01"),
    ("浮遊|天空|空中都市|浮島", "MA01 FA04 FV03 SK03 SC07 SB04"), ("大聖堂", "ME02 DA03"), ("鉱山|坑道|炭鉱|(?<!ロ)マイン(?=・|の|タウン|ズ|$)", "ME07 ST07 MA06 SP06"),
    ("温泉", "WA05 MO10"), ("篝火|かがり火", "DA10"), ("水車", "ME10"), ("風車", "MA12 ST09 DA11 GR12"), ("巨石", "MA11"),
    ("トランプ", "MD04"), ("白壁|白い壁", "MD05"), ("宿場|轍", "MD06 WA08"), ("秤", "MD07"), ("写字|書庫", "MD08 AC08 SA09"), ("図書館", "AC08 SA09 MD08"), ("鐘守|鐘楼", "MD09"), ("炭焼", "MD10"),
    ("拾い屋", "MD11"), ("巡礼", "MD12"), ("道化|サーカス", "BL02"), ("温室", "AC09 SP10"), ("薬草", "BL05"), ("測量", "BL08"), ("硝子|(?<!リ)(?<!ソ)(?<!ト)ガラス|鏡", "BL09"), ("錆", "BL10"), ("生贄", "BL11"),
    ("ピラミッド", "DE04 SK07"), ("オアシス", "DE12"), ("遊牧", "AS11 DE12"), ("仏塔", "AS12"), ("提灯", "AS06 WA07"), ("迷宮|ダンジョン", "HE01 GR07"), ("闘技|コロシアム", "HE04"), ("冒険者", "HE05"), ("海賊", "HE08"), ("獣人", "HE10"), ("葡萄|ぶどう|ブドウ|ワイン", "HE11"), ("竜騎|竜使い", "HE12"),
    ("魔王|魔族|魔都", "GR01"), ("女神", "GR04"), ("吸血鬼|ヴァンパイア", "GR05"), ("錬金", "GR06"), ("関所", "GR08"), ("魔女", "GR09"), ("ゴブリン|小鬼", "GR11"),
    ("学園都市|人工島", "MN02 SP07"), ("歓楽街", "MN05 WA07 SK05 FV01"), ("学園|学校|高校|(?<!日)本校|キャンパス", "SA01 SA02 AC02 AC01 AC03 AC04 SA03 SA04 SA12 MN02 MO06 MA05 SP07"), ("講堂", "AC01 AC02 SA01"), ("校舎", "SA02 SA01 AC02 AC01 SA07 SA12 MO06"), ("旧校舎", "SA07"), ("分校", "SA12"), ("文化祭|学園祭", "SA03"),
    ("女学院|女子学院|女学園|女学校", "SA04"), ("体育館|グラウンド|運動場", "SA05"), ("部室|部活", "SA06"), ("(?<!茶)寮", "SA08 AC05 AC06"), ("[紅赤朱火獅][^のと]{0,3}寮", "AC05 SA08"), ("[蒼青水星鷲鷺][^のと]{0,3}寮", "AC06 SA08"),
    ("武道場|弓道", "SA10"), ("(?<![ァ-ヶー])プール", "SA11"), ("競技場", "AC07 SA05"), ("決闘場|演習場", "AC10"), ("士官学校|騎士学校|兵学校|士官学園", "AC04"), ("番小屋", "AC11"), ("団地", "MN08 FV06"), ("博覧会|万博", "SB02"), ("捕鯨", "SB10"), ("塹壕", "SB12"),
    ("カジノ|賭博", "HE07 SK08"), ("運河", "NO01 AS02 MA08"), ("修道院", "NO02 NO10"),
    ("水道橋", "NO07"), ("海底|竜宮", "LE03"), ("亀(?!裂)", "LE04"), ("切り株|切株", "LE10"), ("竜骨|竜の骨", "LE07"), ("水没", "WR03"), ("移動都市|歩く", "WR02 LE05"), ("油田", "WR05"),
    ("列車", "WR08 ST06"),
)
#: 日本語の字が無い文（英語の世界）の語を、上の表と絵の名前で使っている日本語の語へ引き直す表 `(正規表現, 日本語の語)`。
#: 語の頭から、大文字と小文字を分けずに照合する。`NAME_WORDS` に入れない語（港など）は、説明に近い絵を選ぶときにだけ効く。
#: `NAME_WORDS` に当たる語は AI の選んだ絵を上書きするので、広い語（sky・cloud だけなど）は入れない。
ENGLISH_WORDS = (
    # 街の名前にある物
    (r"emeralds?|jade", "エメラルド"), (r"mushrooms?|toadstools?|fung(?:us|i)", "きのこ 茸"), (r"cand(?:y|ies)|chocolates?|cakes?|cookies?|sugar|sweets", "お菓子"), (r"toys?|building blocks", "おもちゃ"),
    (r"tea|teapots?|teacups?", "茶会"), (r"ice|icy|frost\w*|snow\w*|frozen|glaci\w+", "氷 雪"), (r"seashells?|conch", "貝殻"), (r"pumpkins?", "かぼちゃ"), (r"sheep|lambs?|shepherds?", "羊"),
    (r"crystals?|crystalline", "水晶 結晶"), (r"el(?:f|ves|ven)|world tree|great tree", "エルフ 大樹"), (r"dwar(?:f|ves|ven|fs)", "ドワーフ"), (r"academ(?:y|ies)|college of magic|school of magic", "学院"),
    (r"floating|skyhold|(?:sky|cloud) ?(?:city|cities|towns?|castles?|islands?|isles?)|(?:city|town|castle|island)s? (?:in|above) the (?:sky|clouds)", "天空"), (r"cathedrals?", "大聖堂"), (r"mines?|mining|miners?|colliery|pit ?head", "鉱山 坑道"), (r"hot springs?|onsen|bath ?house", "温泉"),
    (r"bonfires?|campfires?", "かがり火"), (r"water ?mills?|mill ?wheels?", "水車小屋"), (r"wind ?mills?", "風車"), (r"standing stones?|megaliths?|stone circles?|monoliths?", "巨石"),
    (r"playing cards?|house of cards", "トランプ"), (r"white ?walls?|whitewashed", "白壁"), (r"post towns?|way ?stations?|coaching inns?", "宿場"), (r"scales of|weigh ?house", "秤"), (r"librar(?:y|ies)", "図書館"), (r"scriptori(?:um|a)|archives?", "書庫"),
    (r"bell ?towers?|belfry|campanile", "鐘楼"), (r"charcoal", "炭焼き"), (r"scavengers?", "拾い屋"), (r"pilgrims?|pilgrimage", "巡礼"), (r"circus|jesters?|clowns?|harlequins?", "道化"), (r"herbs?|herbalists?", "薬草"),
    (r"surveyors?", "測量"), (r"glass|mirrors?", "硝子"), (r"rust(?!ic|l)\w*", "錆"), (r"sacrific\w+", "生贄"), (r"pyramids?", "ピラミッド"), (r"oas[ie]s", "オアシス"), (r"nomads?|nomadic", "遊牧"), (r"stupas?|pagodas?", "仏塔"),
    (r"lanterns?", "提灯"), (r"canals?", "運河"), (r"monaster(?:y|ies)|abbeys?|priory", "修道院"), (r"aqueducts?", "水道橋"), (r"undersea|underwater|sunken", "海底"), (r"turtles?|tortoises?", "亀"), (r"stumps?", "切り株"),
    (r"dragon ?bones?|wyrm ?bones?", "竜の骨"), (r"labyrinths?|dungeons?|mazes?", "迷宮"), (r"colosseums?|coliseums?|arenas?|gladiators?", "闘技場"), (r"adventurers?'? guild", "冒険者ギルド"),
    (r"pirates?|buccaneers?|corsairs?", "海賊"), (r"beast ?(?:folk|men|kin)|beastmen", "獣人"), (r"vineyards?|winer(?:y|ies)|wine", "ぶどう"), (r"dragon ?riders?|wyvern ?riders?", "竜使い"),
    (r"demon ?(?:king|lord|realm|capital)s?|demonkin", "魔族"), (r"goddess(?:es)?", "女神"), (r"alchem\w+", "錬金術"), (r"border ?gates?|gatehouses?", "関所"), (r"witch(?:es)?", "魔女"), (r"goblins?", "小鬼"),
    (r"schools?(?! of)|campus(?:es)?", "学園"), (r"old school ?(?:house|building)?", "旧校舎"), (r"school ?(?:houses?|buildings?)", "校舎"), (r"school festivals?", "文化祭"), (r"girls'? (?:school|academy)", "女子学院"),
    (r"gym(?:nasiums?)?|athletic fields?|sports grounds?", "体育館 運動場"), (r"club ?(?:rooms?|houses?)", "部室"), (r"dorm(?:s|itor(?:y|ies))?", "学生寮"), (r"swimming pools?", "プール"), (r"stadiums?", "競技場"), (r"green ?houses?|conservator(?:y|ies)", "温室"),
    (r"duell?ing (?:grounds?|arenas?|halls?)", "決闘場"), (r"(?:military|officers?'?|knights?'?) (?:academy|school)", "士官学校"), (r"academy city|artificial islands?", "学園都市"), (r"housing (?:blocks?|projects?|estates?)|apartment blocks?", "団地"), (r"world.?s fair|exposition|expo", "博覧会"), (r"whal(?:e|es|ers?|ing)", "捕鯨"), (r"trench(?:es)?", "塹壕"), (r"flooded|drowned", "水没"), (r"walking (?:city|town|castle)", "歩く"), (r"oil ?rigs?|oil ?fields?", "油田"), (r"train stations?|armou?red trains?|railways?|railroads?|railyard", "列車 鉄道"),
    # 街の様子
    (r"harbou?rs?|ports?|docks?|quays?|wharf|wharves|piers?", "港町 桟橋"), (r"sea|seas|ocean|coast\w*|seashores?|bay", "海"), (r"fish(?:ing|ermen|erfolk|ers)?", "漁村"), (r"lakes?|lakeside", "湖"), (r"swamps?|marsh\w*|bogs?|fens?|mire", "沼"),
    (r"ruin(?:s|ed)?|collapsed|abandoned|derelict", "廃墟 廃"), (r"castles?|citadel|palaces?", "王城 城"), (r"city walls?|walled|ramparts?", "城壁"), (r"fort(?:s|ress|resses)?|stronghold|bastion|garrison", "要塞 砦"),
    (r"forges?|smith(?:s|y|ies)?|foundr(?:y|ies)|ironworks", "鍛冶 煙突"), (r"markets?|bazaars?", "市場"), (r"farms?|farming|farmland|wheat|fields", "農村 麦畑"), (r"forests?|woods|woodland", "森"), (r"mountains?|peaks?|cliffs?", "山 崖"),
    (r"graves?|graveyards?|cemeter(?:y|ies)|tombs?|crypts?|catacombs?", "墓地 墓"), (r"prisons?|gaol|jail", "監獄"), (r"volcan\w+|lava", "火山"), (r"brothels?|pleasure district|red.light", "歓楽街"), (r"casinos?|gambling", "カジノ 賭博場"), (r"theat(?:er|re)s?", "劇場"),
    (r"factor(?:y|ies)|industrial|refiner(?:y|ies)", "工場 工業"), (r"slums?|shant(?:y|ies)|shacks?", "貧民街 小屋"), (r"laborator(?:y|ies)|research", "研究所"), (r"spaceports?|launch ?pads?", "宇宙港"), (r"warehouses?", "倉庫"), (r"ranch(?:es)?", "牧場"),
    (r"towers?|spires?", "塔"), (r"skyscrapers?|high.rises?", "高層ビル"), (r"bridges?", "橋"), (r"temples?|shrines?", "神殿 祠"), (r"deserts?|dunes?", "砂漠"), (r"poor|impoverished|starving|famine", "貧しい"), (r"fog\w*|mist\w*", "霧"),
    # 世界の時代
    (r"knights?|kingdoms?|guilds?|adventurers?|lords?|church", "騎士"), (r"magic\w*|mages?|wizards?|sorcer\w+|arcane|spirits?|mana|dragons?", "魔法"), (r"curse[ds]?|undead|ghosts?|plagues?|necromanc\w+|miasma|blight\w*", "呪い"),
    (r"vampires?|vampiric", "吸血鬼 呪い"), (r"samurai|ninjas?|shoguns?|yokai|shinto", "侍"), (r"steam\w*|sheriffs?|gunslingers?|airships?|zeppelins?", "蒸気"), (r"high ?school|police|smartphones?|apartments?|office workers?", "現代"),
    (r"cyber\w*|megacorp\w*|corporations?|androids?|neon|drones?|hackers?|megacit(?:y|ies)|holograms?", "サイバー ネオン"), (r"spaceships?|spacecraft|outer space|planets?|galax(?:y|ies)|galactic|starships?|orbital|aliens?|moon ?base", "宇宙"),
    (r"nuclear|post.?apocalyp\w+|survivors?|bunkers?|radiation|radioactive|wastelands?|fallout", "生存者 荒廃"), (r"fairy ?tales?|storybooks?|dream ?lands?", "童話"), (r"caravans?|sultans?", "隊商"), (r"taoists?|wuxia", "仙人"),
)
#: 街の傾向ごとの、周りに多く置く部品（多く置きたい順）。
THEMES = {
    "neon": "NE02 NE01 DT05 DT02 DT06 NE09 NE07 DT08 DT10", "megacity": "DT02 DT05 UR03 NE01 DT10 DT06", "block": "UR07 UR02 UR01 UR08", "city": "DT02 DT05 DT06 DT08",
    "suburb": "DT09 NA06 UR01 UR12", "garden": "NA06 DT09 NB03 NA08", "resort": "NB04 NE08 DT11 NB08 NA06", "industry": "UR04 DT05 NE10 UR11 DT06", "lab": "DT08 NE10 UR04 UR11",
    "slum": "UR05 RU10 UR01 RU11", "scrap": "RU10 RU03 RU01 RU11 RU09", "ruin": "RU02 RU01 UR06 RU12 RU09", "waste": "RU05 RU09 NA07 RU03",
    "oldruin": "RU02 MB06 NA07 NA09 DB10", "poor": "NA07 MR04 DB12 NA08",
    "mountain": "NA01 NA10 NA05 NA09", "wild": "FR04 NA03 NA09 NA08", "desert": "NA12 FR01 LA05 NB10 FR03 LA06", "sandtown": "HO01 HO02 NA12 HO03 HO04 LA05", "steppe": "FR04 NA03 NB03 FR07",
    "asia": "WB01 LA07 LA08 NA06 WB06 LA09", "asiatown": "HO05 HO06 HO07 WB01 HO08 LA07", "canal": "HO08 HO05 HO07 LA09 WB01 LA08", "jungle": "NB09 NB05 NA11 MB06", "sea": "LA10 NB07 NB08 LA12 NA11", "sandruin": "NA12 RU06 RU05 RU02",
    "town": "MR01 MR02 MR03 MR07 NA03", "craft": "MR06 MR03 MR02 NA03", "noble": "MR05 MR01 NA06 MB09", "port": "NB08 NB07 NA06 NA03 LA12", "mine": "NA01 FR09 NA10 NA09",
    "farm": "NB01 NB02 NB03 NA03", "forest": "NA06 NA05 NA08", "hill": "NA03 NB03 NB12", "water": "NB05 NB06 NA06 NA11", "snow": "LA01 LA03 LA02 NA02 MB11",
    "float": "MB04 MB09 MB01 NA06", "crystal": "MB01 AB04 MB09 AB05", "elf": "MB03 NA06 MB10 MB09", "mushroom": "MB02 MB09 NA06", "sacred": "MB05 MB06 MB09 NA03", "flower": "NB12 MB09 NA06",
    "fairytown": "MR01 MR03 NB12 NA06", "dark": "DB03 DB02 DB05 NA07", "darktown": "LA04 DB03 DB02 DB05 NA07", "grave": "DB01 DB11 DB03 DB10", "lava": "MB07 DB05 DB08 NA04", "swamp": "DB07 NA11 NA07 DB02",
    "wa": "HO09 HO11 WB02 HO10 WB08 HO12 WB03", "shrine": "WB09 WB10 WB08 WB03", "watown": "WB03 HO09 WB08 WB04", "waport": "WB12 WB04 HO12 WB08", "wafarm": "WB05 LA08 WB06 WB08", "bamboo": "WB01 WB08 WB10",
    "school": "CA01 CA05 CA04 CA02 CA07 CA06 DT09 CA03 CA08", "academy": "CA10 CA09 NA06 CA12 CA11 NA03",
    "brick": "FR11 FR10 FR05 NA03", "west": "FR12 FR02 FR04 FR01", "goldmine": "FR09 FR01 FR02 NA01", "ranch": "FR07 FR08 FR04 NA03",
    "spacecity": "NE03 AB11 AB09 AB10 AB05", "base": "AB11 AB10 AB01 AB05", "moon": "AB01 AB05 AB10", "wreck": "AB12 AB11 AB01 AB02", "alien": "AB03 AB04 AB08 AB07", "greenhouse": "AB09 AB02 AB11", "ice": "AB06 MB11 LA02 NA02",
}
THEMES = {name: tuple(codes.split()) for name, codes in THEMES.items()}
#: 街の絵の傾向（`TOWNS` と同じ並び）。
TOWN_THEMES = {
    "medieval": "town town craft oldruin town port mine town farm farm forest poor", "magic": "float crystal noble elf academy mine float water mushroom hill sacred flower",
    "dark": "darktown darktown grave lava darktown darktown darktown grave swamp dark poor grave", "wa": "wa wa shrine wa watown waport wa wa wafarm wafarm waport bamboo",
    "steam": "brick brick brick brick west west goldmine port ranch west brick goldmine", "modern": "city city city suburb city school industry suburb suburb watown wafarm port",
    "future": "megacity megacity industry ruin megacity industry lab lab slum greenhouse slum ruin", "future2": "neon megacity neon neon resort block industry industry garden block slum scrap",
    "skyline": "neon neon neon neon neon neon neon neon", "spacecity": "spacecity spacecity spacecity spacecity spacecity crystal spacecity spacecity",
    "space": "base base spacecity wreck base moon base alien base greenhouse ice wreck", "postapoc": "ruin ruin scrap ruin ruin ruin scrap ruin scrap waste waste ruin",
    "fairy": "flower fairytown crystal float fairytown snow port fairytown flower farm hill flower",
    "medieval2": "oldruin oldruin oldruin fairytown town town town noble farm forest oldruin hill",
    "desert": "sandtown sandtown desert sandtown port mountain desert desert desert desert desert desert",
    "asia": "asiatown canal jungle water canal asiatown mountain hill asia mountain steppe hill",
    "north": "water port town town port mountain town snow water mountain farm ice",
    "legend": "port mountain sea forest wild mountain wild forest port elf port mountain",
    "wreck": "slum waste ruin block industry industry sandruin waste scrap ruin ice ruin",
    "heroic": "town town town town town water noble port elf wild farm mountain", "grim": "darktown darktown noble noble darktown craft town mountain dark oldruin wild hill",
    "modern2": "city school block city city port suburb suburb suburb hill sea waste", "steam2": "brick brick noble float industry port port brick mountain port west waste",
    "school": "school school school academy school school school school school school school farm", "academy": "academy academy float academy academy academy academy academy academy academy forest town",
    "bleak": "mountain town water swamp forest port poor wild crystal scrap dark mountain",
}
#: 傾向が正反対で、周りに置かない部品のシートか記号。
CLASHES = {
    "neon": ("ruin", "urban"), "school": ("ruin", "urban"), "academy": ("ruin", "urban"), "megacity": ("ruin", "UR05", "UR06"), "city": ("ruin", "UR05", "UR06"), "spacecity": ("ruin", "UR05", "UR06"),
    "ruin": ("neon", "downtown"), "scrap": ("neon", "downtown"), "waste": ("neon", "downtown"), "sandruin": ("neon", "downtown"), "slum": ("neon", "downtown"), "oldruin": ("neon", "downtown"),
}
#: 華やかな街の傾向。隣の廃墟に周りを取られないように、部品を置く持ち場を広く取る。
LIVELY = ("neon", "megacity", "city", "spacecity")
#: 周りの部品のうち、傾向に合う物が占める割合。残りは、選ばれたほかの部品。
THEME_SHARE = .75
#: ホログラムの地図で、街の絵の名前から塊の並べ方を決める語（上から順に見る）。
PLANS = (
    ("ruin", "廃 崩 壊 朽 傾い 墜落 さびれ"), ("pyramid", "ピラミッド"), ("ring", "円盤 輪 環状 ドーム 円く 観覧車"),
    ("wall", "城 要塞 軍事基地 砦 監獄 壁に囲 壁で囲 柵"), ("port", "港町 貨物港 帆船の港 湾岸 海辺 漁村 漁船 桟橋"), ("tower", "高層 摩天楼 塔 本社 エレベーター 議事堂"),
    ("plant", "工業 工場 煙突 コンテナ 鉱 データセンター 精油 倉庫 研究所 空港 宇宙港 基地"),
)


def _town_table():
    table = {}
    for sheet, (code, genre, names) in TOWNS.items():
        sizes = SIZES[sheet].split() if sheet in SIZES else [size for size in ("city", "town", "village") for _ in range(4)]
        for i, name in enumerate(names):
            key = "{}{:02d}".format(code, i + 1)
            table[key] = {"sheet": sheet, "index": i, "name": name, "genre": OTHER_GENRE.get(key, genre), "also": ALSO_GENRE.get(key),
                          "size": sizes[i], "theme": TOWN_THEMES[sheet].split()[i]}
    return table


def _fill_table():
    return {"{}{:02d}".format(code, i + 1): {"sheet": sheet, "index": i, "name": row[0], "genre": genre, "how": row[1], "low": row[2], "high": row[3], "same": row[4]}
            for sheet, (code, genre, rows) in FILLS.items() for i, row in enumerate(rows)}


TOWN_PARTS = _town_table()
FILL_PARTS = _fill_table()
