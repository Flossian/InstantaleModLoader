# -*- coding: utf-8 -*-
"""サイドストーリーの控えと決まり。ゲームに触らない部品。遊び方は DOC.md。

控え（世界×主人公ごと）は次の形。

    {"seq": 振った番号, "stories": [物語, …], "draft": 始める前の物語 or None, "themes": [使った題材, …]}

物語の `status` は `active`（進行中）・`done`（終わった）・`quit`（やめた）。章は5つで、依頼を作ると `quest` に id が、
片付けると `done` に日付が入る。`gifts` は旅の証の3品（セーブと同じ形の辞書）、`taken` は受け取った品の番号、
`taken_id` はその品のゲームの id。章の `board` は、章の街でない街の掲示板に貼り出したときの街の id。
"""
import re

from instantale_modloader import frames

ACTIVE, DONE, QUIT = "active", "done", "quit"
SELF, WORLD = "self", "world"
CHAPTERS = 5
#: 章の難易度。主人公の Lv に足す。
STEPS = (-1, 0, 1, 2, 3)
#: 所持品の欄のマス（幅, 高さ）。
GRID = (4, 6)

# ---------------------------------------------------------------- 筋のプロンプト
SYSTEM = "あなたはRPGの長編の物語を設計する担当です。"
#: 題材: (題, 物語を貫く問い, 黒幕, 狙い, 5章の役割)。`{o}` は `ORIGINS`、`{name}` は主人公の名前。
THEMES = {
    WORLD: {
        "uprising": (
            "虐げられた人々の蜂起", "人々を苦しめる仕組みを、誰が何のために続けているのか",
            "その仕組みで得をしている権力者", "今の地位と富を手放さないこと",
            ("虐げられた人々が、最初に声を上げる", "蜂起を潰しに来た追っ手と戦う",
             "別の街の人々が加わり、権力者の側の弱みをつかむ", "権力者を守る最大の戦力を打ち破る", "権力者と決着をつける")),
        "origin": (
            "街の人々が当たり前だと思っている、{o}の本当の由来", "その{o}は、昔、誰が何のために始めたのか",
            "その秘密を代々守ってきた一族や組織の長", "秘密が知られて、自分たちの正しさが崩れるのを防ぐこと",
            ("言い伝えと食い違う証拠が見つかる", "証拠を消そうとする者が現れる", "昔の人が残した記録の在りかへたどり着く",
             "記録を守る番人を退け、答えの半分を知る", "秘密の守り手と対決し、残りの半分を知る")),
        "war": (
            "二つの街の間で起きようとしている戦", "戦の引き金になった事件は、本当は誰が起こしたのか",
            "戦で利益を得る第三者", "両方に売りつける物で儲けること、または戦の後に両方を手に入れること",
            ("引き金になった事件の現場を調べる", "片方の街の言い分を知る", "もう片方の街の言い分を知り、食い違いに気づく",
             "両方に嘘を流していた手先を捕らえる", "戦が始まる前に、仕組んだ者を討つ")),
        "hunt": (
            "昔に失われた宝をめぐる争い", "失われた宝は本当は何で、なぜ隠されたのか",
            "誰よりも先に宝を手に入れようとする競争相手", "宝の力で、昔失った物を取り戻すこと",
            ("宝の最初の手がかりが見つかる", "同じ手がかりを追う競争相手の一味とぶつかる", "宝を隠した人の足跡をたどる",
             "隠し場所を守る仕掛けや番人を越える", "宝の前で競争相手と決着をつけ、宝の使い道を決める")),
        "plot": (
            "街々の役人や商人に紛れ込んだ秘密の組織", "その組織は誰が率い、何を準備しているのか",
            "人々に信頼されている、組織の本当の頭", "正面からは手に入らない、ある街の支配を奪うこと",
            ("ただの事件に見えるものを片付け、組織の印を見つける", "組織の資金の出どころを断つ",
             "組織から逃げた者を、口封じの刺客から守る", "組織の準備していた計画を止める", "正体を現した頭を討つ")),
        "blight": (
            "街から街へ広がる災い", "災いはどこから来て、なぜ今始まったのか", "災いの元を作り、隠している人物",
            "自分の過ちを隠し通すこと、または災いの薬を独り占めして売ること",
            ("災いに遭った街で、原因の一部を取り除く", "災いが運ばれている道筋を突き止める", "災いを防いだ昔の方法を探し当てる",
             "災いの元を守る者を退ける", "災いを広めた人物を討ち、元を断つ")),
    },
    SELF: {
        "kin": (
            "{name}が昔に別れたきりの、大切な人の行方", "その人は、なぜ{name}の前から姿を消さなければならなかったのか",
            "その人を手元に留めている人物", "その人だけが持つ技や知識で、今の商売や地位を保つこと",
            ("その人が残した物が、思いがけない所で見つかる", "その人を探す者を追い払う手先と戦う",
             "その人と暮らしていた者に会い、姿を消した事情を知る", "その人へ通じる道を塞ぐ者を退ける", "その人を留めている人物と決着をつける")),
        "debt": (
            "{name}が昔世話になった人に着せられた、無実の罪", "その罪を本当に犯したのは誰で、なぜあの人が選ばれたのか",
            "罪をなすりつけ、今は立派な人物として知られる者", "昔の罪を隠し、手に入れた家業や役職を守ること",
            ("罪の証拠とされた物が、偽物だと分かる", "昔の話を蒸し返されたくない者の手下と戦う", "嘘の証言をした者を見つける",
             "本当の記録を燃やそうとする者を止める", "罪を犯した者と決着をつける")),
        "home": (
            "{name}が昔に離れた、故郷や古巣で起きた出来事", "あのとき、{name}に知らされなかったことは何だったのか",
            "その出来事で得をし、黙っている人物", "その出来事で手に入れた土地や財産を、これからも持ち続けること",
            ("昔の知り合いに関わる事件が起き、{name}の名前が出てくる", "昔のことを調べる{name}を、脅して追い払おうとする者と戦う",
             "あのとき同じ場所に居た者から、食い違う話を聞く", "隠されていた物を守る者を退ける", "黙っていた人物と決着をつける")),
        "rival": (
            "{name}と昔に肩を並べた者との、果たされていない約束", "その者は、別れてから何を見て、道を変えたのか",
            "{name}と昔に肩を並べた、かつての友", "{name}と昔に願ったことを、許されないやり方で叶えること",
            ("昔の友の手口を残した事件に出会う", "昔の友に従う者たちと戦う", "昔の友が道を変えた場所にたどり着く",
             "昔の友の右腕を倒し、本当の狙いを知る", "昔の友と決着をつける")),
        "heir": (
            "{name}がずっと持っている物、または身につけている技の、本当の由来", "それは元は誰のもので、なぜ{name}の手に渡ったのか",
            "それを自分のものだと言い、取り戻そうとする人物", "それを使って、失った家名や権利を取り戻すこと",
            ("{name}の持ち物か技を見て、顔色を変える者に出会う", "それを奪いに来た者と戦う", "前の持ち主が暮らした場所を訪ねる",
             "前の持ち主が隠した物の番人を越える", "取り戻そうとする人物と決着をつける")),
    },
}
#: 遊ぶ側が題材を書いたとき（問い・黒幕・狙い・5章の役割）。
WISHED = ("この題材で、最後まで誰も口にしない、一番大事な事実は何か", "その出来事を引き起こし、今も隠している人物",
          "隠していることで手に入れた物を、これからも持ち続けること",
          ("発端になる事件を片付け、最初の手がかりを得る", "手がかりを消そうとする者と戦う", "昔のことを知る人や場所にたどり着く",
           "黒幕を守る者を退け、答えの半分を知る", "黒幕と決着をつける"))
ORIGINS = ("毎日の習わし", "どの街にもある建物", "誰もが使う道具", "立ち入りを禁じられた場所", "年に一度の祭り")
#: 黒幕の名前の頭の音。抽選しないと、どの物語でも同じ名前に寄る。
SOUNDS = {"ja": "アイウエオカガキクケコサシスセソタダテトドナニネノハバヒビフブベボマミムメモヤユヨラリルレロワ",
          "en": "ABCDEFGHIJKLMNOPRSTUVWY"}
WHO = {
    WORLD: "この題材で、この世界でしか起こらない、全5章の1本の物語を作れ。{name}は、事件に居合わせて巻き込まれ、最後に決着をつける冒険者。\n",
    SELF: "この題材で、{name}自身の、全5章の1本の物語を作れ。{name}は当事者で、経歴に書かれた出来事や願いから物語が始まり、"
          "最後に自分の手で決着をつける。規模は、{name}とその周りの人々の運命まで。\n",
}
KEYS = {
    WORLD: "この世界の街にありふれた物で、章ごとに形を変えて出てくる",
    SELF: "{name}の昔につながりのある物で、章ごとに形を変えて出てくる",
}
ENDINGS = {WORLD: "街々の暮らしと力関係がどう変わったかを、具体的に2つ", SELF: "{name}と、関わった人々がどうなったかを、具体的に2つ"}
ASK = (
    "【世界】\n{world}\n\n【主人公】\n名前: {name}\n経歴: {profile}\n{persona}\n【街】\n{towns}\n"
    "題材: {theme}\n物語を貫く問い: {question}\n\n{who}"
    "先に次の5つを決め、章はそれに沿って作る。\n"
    "- key: この物語の中心になる、手で触れられる物を1つ。{key}\n"
    "- question: 上の問いを、key と、この世界の街・産業・歴史の言葉を使った具体的な問いにしたもの\n"
    "- answer: その問いの答え。何年前に、どの街で、誰が、誰に対して、何をしたかを、1つの出来事として書く\n"
    "- villain: 黒幕の名前と立場。{villain}。名前は「{sound}」の音で始まる、この世界らしい新しい名前\n"
    "- aim: 黒幕の狙い。{aim}。金・土地・地位・家族など、その人が実際に持っている物の名前を挙げて書く\n"
    "章の決まり:\n"
    "- 各章は1件の討伐依頼。主人公が街でギルドの依頼を受け、近くの1か所へ出向き、そこに居る敵を倒せば片付く\n"
    "{chapters}"
    "- situation はその街の暮らしや産業に実際に起きている困りごと。place は出向く場所。"
    "foe は敵の名前と、誰に命じられて、または何のためにそこに居るか\n"
    "- found は、敵を倒して手に入る証拠や証言の中身。書かれている文や語られた事実を書いて answer の一部を1つだけ明かし、"
    "次の章の街の名前と、そこに誰が、または何があるから行くのかで終える。"
    "chapter5 の found は、黒幕が自分の口で語る、まだ明かされていない最後の事実\n"
    "- ending は、{ending}\n"
    "- title は key か、物語に出てくる人や場所の名前を使った、{t}字までの題\n"
    "- opening は始める前に見せる。chapter1 の街に居る{name}の目の前で起きる出来事を1つ、場所と人を挙げて具体的に書く\n"
    "- quest_title は依頼の題だけを書く\n"
    "answer と opening は{l}字、situation・found・ending は{m}字、foe は{s}字まで。\n")
#: 物語ごとに抽選する決まり。決めないと、主人公の経歴と LLM の癖に寄って、どの物語も似る。
#: 題材を書いた物語には付けない（書かれた物や相手と食い違う）。どの世界観でも通じる語だけを置く。
THINGS = ("布や衣服", "紙に書かれた物や本", "仕事に使う道具", "食べ物や飲み物、またはその器", "楽器や音の出る物",
          "石や種や骨など、自然の物", "子どもの遊び道具", "明かりや火に使う物", "看板や標識", "乗り物の部品")
EVENTS = ("借りと返済", "取り違え", "約束の破棄", "事故とその後始末", "相続や譲り渡し", "作り物や技の盗用",
          "病や飢えのときの選択", "出産や養子", "境界や水や土地の取り合い", "祭りや催しの日の失敗")
POSTS = ("店や宿の主", "職人や技師の親方", "治療や薬を扱う者", "教える立場の者", "荷や人を運ぶ者の元締め", "畑や採取場の持ち主",
         "記録や鍵を預かる者", "芸や語りで知られる者", "街の世話役", "旅の商人")
FOES = ("その土地に棲む危険な生き物の群れ", "番をする仕掛け、または番をする生き物", "黒幕とは関わりの無い賊",
        "昔のことを恨み、我を忘れた住民", "黒幕に雇われた腕の立つ者", "同じ物を欲しがる別の一味", "事故や異変で凶暴になったもの")
#: 書かないと、黒幕の護衛や刺客が最後の敵になることがある。
LAST_FOE = "黒幕自身"
DRAWN = "\n今回の物語の決まり:\n- key は、{thing}を1つ\n"
#: 自分の物語だけに足す（世界の物語は、題材ごとの問いと黒幕で散る）。
DRAWN_SELF = "- answer は、{{name}}の経歴に書かれていない時期の、「{event}」にまつわる出来事にする\n- villain の今の立場は、{post}\n"
DRAWN_FOE = "- chapter{} の foe は、{}\n"
#: (題, 長い欄, 中くらいの欄, 短い欄) の字数。英語は同じ内容で2倍半ほどになる。
LENGTHS = {"ja": (12, 120, 100, 60), "en": (40, 300, 250, 150)}
#: LLM に書かせる欄の並び（章は `chapter1`〜`chapter5`）。
HEAD, CHAPTER, TAIL = ("key", "question", "answer", "villain", "aim", "title", "opening"), \
    ("town", "quest_title", "situation", "place", "foe", "found"), ("ending",)
#: 1欄の上限の、頼んだ字数に対する倍率（暴走よけ。ふつうは届かない）。
KEEP_TIMES = 4
NUMBERED = re.compile(r"^\s*(?:第?\s*[0-9０-９一二三四五]+\s*章|chapter\s*[0-9]+)\s*[:：.\-　 ]*", re.I)

# ---------------------------------------------------------------- 旅の証のプロンプト
GIFT_SYSTEM = "あなたはRPGの宝物を設計する担当です。"
GIFT_ASK = (
    "【物語】\n{tale}\n\nこの物語を終えた主人公が手にする、伝説の品の候補を3つ作れ。主人公はこの中から1つを選ぶ。\n"
    "- weapon は{weapon}、armor は{armor}、accessory は身に着ける小さな装身具\n"
    "- 3つとも、物語に出てきた別々の人物や場所に由来する。tie に、その品が誰の物で、なぜ主人公の手に渡るかを書く\n"
    "- name はその品だけの名前。description は品そのものの説明で、由来と、手にしたときの様子を書く。"
    "look は見た目だけを、英語の短い語句で書く\n"
    "- tie は{s}字、description は{m}字まで\n")
GIFTS = ("weapon", "armor", "accessory")
GIFT_FIELDS = ("tie", "name", "description", "look")
GIFT_LENGTHS = {"ja": (60, 80), "en": (150, 200)}
WEAPONS = {"small": "片手で扱う小ぶりな武器", "medium": "片手で振るう剣や斧", "large": "両手で扱う大きな武器",
           "long": "槍のような長い柄の武器", "throwable": "投げて使う武器"}
ARMORS = {"headgear": "兜や冠", "body_armor": "胴を守る鎧", "legwear": "脚を守る防具", "gauntlets": "籠手", "shield": "盾"}


def new_bucket():
    return {"seq": 0, "stories": [], "draft": None, "themes": []}


def _story(value):
    chapters = value.get("chapters") if isinstance(value, dict) else None
    return isinstance(chapters, list) and len(chapters) == CHAPTERS and all(isinstance(c, dict) for c in chapters)


def normalize(bucket):
    """読んだ控えの形を揃える。`(控え, 直したか)`。"""
    fresh = new_bucket()
    if not isinstance(bucket, dict):
        return fresh, bool(bucket)
    fresh["seq"] = bucket["seq"] if frames.is_number(bucket.get("seq")) else 0
    fresh["stories"] = [one for one in bucket.get("stories") or () if _story(one)
                        and one.get("status") in (ACTIVE, DONE, QUIT)]
    fresh["draft"] = bucket.get("draft") if _story(bucket.get("draft")) else None
    fresh["themes"] = [key for key in bucket.get("themes") or () if isinstance(key, str)]
    return fresh, fresh != bucket


# ---------------------------------------------------------------- 筋を作る
def route(links, start, rng):
    """今いる街から、つながった街を順にめぐる5つの街の id。`links` は `{街の id: [つながる街の id]}`。

    行き止まりでは、通った街から行ける、まだ通っていない街へ続ける。街が足りなければ同じ街へ戻る。
    """
    found = [start]
    while len(found) < CHAPTERS:
        near = [one for one in links.get(found[-1], ()) if one in links]
        new = [one for one in near if one not in found]
        if not new:
            new = next(([one] for past in reversed(found) for one in links.get(past, ())
                        if one in links and one not in found), near or [found[-1]])
        found.append(rng.choice(new))
    return found


def pick_theme(rng, kind, used):
    """使った回数のいちばん少ない題材から1つ選ぶ。"""
    keys = sorted(THEMES[kind])
    least = min(used.count(key) for key in keys)
    return rng.choice([key for key in keys if used.count(key) == least])


def draw(rng, kind):
    """筋を書かせる文の最後に足す、今回だけの決まり。最後の章の敵はいつも黒幕。"""
    foes = rng.sample(FOES, CHAPTERS - 1) + [LAST_FOE]
    text = DRAWN.format(thing=rng.choice(THINGS))
    if kind == SELF:
        text += DRAWN_SELF.format(event=rng.choice(EVENTS), post=rng.choice(POSTS))
    return text + "".join(DRAWN_FOE.format(i + 1, foe) for i, foe in enumerate(foes))


def story_prompt(rng, kind, theme, wish, lengths, lang, hero, world, towns):
    """筋を書かせる文。`hero` は `{"name", "profile", "personality"}`、`towns` は章の順の `[(街の名前, 紹介)]`。"""
    name = hero["name"]
    if wish:
        title, (question, villain, aim, roles) = wish, WISHED
    else:
        title, question, villain, aim, roles = THEMES[kind][theme]
        origin = rng.choice(ORIGINS)
        title, question = (text.replace("{o}", origin) for text in (title, question))
    known = list(dict.fromkeys(towns))
    text = ASK.format(
        world=world, name=name, profile=hero["profile"],
        persona="性格: {}\n".format(hero["personality"]) if kind == SELF and hero.get("personality") else "",
        towns="".join("- {}: {}\n".format(*town) for town in known),
        theme="{theme}", question=question, villain=villain, aim=aim, sound=rng.choice(SOUNDS.get(lang, SOUNDS["en"])),
        who=WHO[kind], key=KEYS[kind], ending=ENDINGS[kind],
        chapters="".join("- chapter{} {}: {}\n".format(i + 1, towns[i][0], roles[i]) for i in range(CHAPTERS)),
        t=lengths[0], l=lengths[1], m=lengths[2], s=lengths[3])
    if not wish:
        text += draw(rng, kind)
    # 題材の文と主人公の名前は最後に埋める（書かれた波括弧を書式として読まない）
    return text.replace("{theme}", title).replace("{name}", name)


def _clean(value, limit):
    return frames.short(value.strip(), limit * KEEP_TIMES, collapse=True) if isinstance(value, str) else ""


def read_story(answer, towns, lengths):
    """LLM の答えを物語にする。欠けた欄があれば None。`towns` は章の順の `[(街の id, 街の名前)]`。"""
    if not isinstance(answer, dict):
        return None
    limits = {"title": lengths[0], "answer": lengths[1], "opening": lengths[1], "situation": lengths[2],
              "found": lengths[2], "ending": lengths[2]}
    out = {name: _clean(answer.get(name), limits.get(name, lengths[3])) for name in HEAD + TAIL}
    chapters = []
    for index, (area, town) in enumerate(towns):
        row = answer.get("chapter{}".format(index + 1))
        if not isinstance(row, dict):
            return None
        chapter = {name: _clean(row.get(name), limits.get(name, lengths[3])) for name in CHAPTER}
        chapter["quest_title"] = NUMBERED.sub("", chapter["quest_title"])
        chapter.update(area=str(area), town=town)       # 街は経路で決める
        chapters.append(chapter)
    if not all(out.values()) or not all(all(chapter.values()) for chapter in chapters):
        return None
    out["chapters"] = chapters
    return out


def start(bucket, day):
    """用意した物語を始める。始めた物語。用意が無いか、進行中の物語があれば None。"""
    story = bucket["draft"]
    if story is None or active(bucket) is not None:
        return None
    bucket["seq"] += 1
    story.update(id=str(bucket["seq"]), status=ACTIVE, day=day)
    bucket["stories"].append(story)
    bucket["draft"] = None
    if story.get("theme"):
        bucket["themes"] = (bucket["themes"] + [story["theme"]])[-20:]
    return story


# ---------------------------------------------------------------- 進み具合
def active(bucket):
    return next((one for one in bucket["stories"] if one["status"] == ACTIVE), None)


def find(bucket, story_id):
    return next((one for one in bucket["stories"] if one["id"] == str(story_id)), None)


def chapter_of(bucket, quest_id, title):
    """その依頼の章 `(物語, 番号)`。無ければ `(None, None)`。"""
    for story in reversed(bucket["stories"]):
        for index, one in enumerate(story["chapters"]):
            if story["status"] != QUIT and one.get("quest") == str(quest_id) and one["quest_title"] == title:
                return story, index
    return None, None


def current(story):
    """いまの章の番号（0〜4）。全部終わっていれば None。"""
    return next((index for index, one in enumerate(story["chapters"]) if one.get("done") is None), None)


def difficulty(level, index, highest):
    return max(1, min(int(highest), int(level) + STEPS[index]))


def finish(story, index, day, result=None, boss=None, place=None):
    """章を終えた。最後の章なら物語も終わる。"""
    chapter = story["chapters"][index]
    chapter["done"] = day
    for name, value in (("result", result), ("boss", boss), ("dungeon", place)):
        if value:
            chapter[name] = value
    if current(story) is None:
        story["status"], story["ended"] = DONE, day


def reopen(story, index):
    """`index` 番目の章から後を、終えていないところへ戻す。"""
    for chapter in story["chapters"][index:]:
        for name in ("done", "result", "boss", "dungeon"):
            chapter.pop(name, None)
    for chapter in story["chapters"][index + 1:]:
        forget_quest(chapter)
    if story["status"] == DONE:
        story["status"] = ACTIVE
    for name in ("ended", "gifts"):
        story.pop(name, None)
    give_back(story)


def give_back(story):
    """旅の証を受け取っていないことにする。"""
    for name in ("taken", "taken_day", "taken_id"):
        story.pop(name, None)


def untake(bucket, next_item):
    """開いたセーブにまだ無い旅の証を、また選べるようにする。変えたら True。

    `next_item` は、そのセーブで次に作る品の番号。同じ日の、受け取る前のセーブは日付で見分けられない。
    """
    changed = False
    for story in bucket["stories"]:
        number = str(story.get("taken_id") or "").rpartition("_")[2]
        if frames.is_number(next_item) and number.isdigit() and int(number) >= next_item:
            give_back(story)
            changed = True
    return changed


def forget_quest(chapter):
    for name in ("quest", "made", "request", "board"):
        chapter.pop(name, None)


def rewind(bucket, day):
    """古いセーブを開いたとき、その日より後の出来事を無かったことにする。変えたら True。"""
    if not frames.is_number(day):
        return False

    def later(row, name):
        return frames.is_number(row.get(name)) and row[name] > day

    changed = False
    for story in list(bucket["stories"]):
        if later(story, "day"):
            bucket["stories"].remove(story)
            changed = True
            continue
        if story["status"] == QUIT and later(story, "ended"):
            story["status"] = ACTIVE
            story.pop("ended")
            changed = True
        index = next((i for i, one in enumerate(story["chapters"]) if later(one, "done")), None)
        if index is not None:
            reopen(story, index)
            changed = True
        for chapter in story["chapters"]:
            if later(chapter, "made"):
                forget_quest(chapter)
                changed = True
        if later(story, "taken_day"):
            give_back(story)
            changed = True
    # やめる前のセーブを開いても、進行中の物語は1本だけにする
    for story in [one for one in bucket["stories"] if one["status"] == ACTIVE][:-1]:
        story["status"], story["ended"] = QUIT, story["day"]
        changed = True
    return changed


def settle(bucket, day, status_of):
    """依頼の行方を控えに写す。変えたら True。`status_of(章)` は依頼の状態（"completed" など）、依頼が無ければ None。

    同じ日の、章を片付ける前のセーブは日付で見分けられないので、依頼の状態で見分ける。
    """
    changed = False
    for place, story in enumerate(bucket["stories"]):
        if story["status"] == QUIT:
            continue
        for index, chapter in enumerate(story["chapters"]):
            if chapter.get("quest") is None:
                break
            status = status_of(chapter)
            if chapter.get("done") is not None:
                if status not in (None, "completed"):
                    if story["status"] == DONE:     # 終える前のセーブなら、後から始めた物語はまだ無い
                        del bucket["stories"][place + 1:]
                    reopen(story, index)
                    changed = True
                    break
            elif status == "completed":
                finish(story, index, day)
                changed = True
            elif status is None:
                forget_quest(chapter)
                changed = True
                break
    return changed


# ---------------------------------------------------------------- 旅の証
def tale_of(story):
    """旅の証を考えさせる、物語のあらすじ（プロンプトに入る）。"""
    rows = ["{}章 {}（{}）: 敵は{} 分かったこと: {}".format(
        index + 1, one["quest_title"], one["town"], one.get("boss") or one["foe"], one["found"])
        for index, one in enumerate(story["chapters"])]
    return "題: {}\n裏の真相: {}\n黒幕: {}\n始まり: {}\n{}\n結末: {}".format(
        story["title"], story["answer"], story["villain"], story["opening"], "\n".join(rows), story["ending"])


def read_gifts(answer, lengths):
    """LLM の答えから `{"weapon": {"name", "description", "look"}, …}`。1品でも欠けていれば None。"""
    out = {}
    for kind in GIFTS:
        row = answer.get(kind) if isinstance(answer, dict) else None
        if not isinstance(row, dict):
            return None
        out[kind] = {name: _clean(row.get(name), lengths[1]) for name in ("name", "description", "look")}
        if not all(out[kind].values()):
            return None
    return out


def weapon_sub(detail):
    """品の `item_detail`（`small_weapon`）から、品を作るときの細分（`small`）。武器でなければ None。"""
    sub = detail[:-len("_weapon")] if isinstance(detail, str) and detail.endswith("_weapon") else detail
    return sub if sub in WEAPONS else None


def free_spot(placed, size):
    """所持品の欄で品が入る左下のマス `(x, 下から y)`。入らなければ None。

    `placed` は欄に居る品の `[(位置 or None, (幅, 高さ))]`。位置の無い品はゲームが空きへ置き直すので、先に詰める。
    """
    cols, rows = GRID
    taken = set()

    def cells(x, y, w, h):
        return {(i, j) for i in range(x, x + w) for j in range(y, y + h)}

    def first(w, h):
        return next(((x, y) for y in range(rows - h, -1, -1) for x in range(cols - w + 1)
                     if not taken & cells(x, y, w, h)), None)

    loose = []
    for pos, (w, h) in placed:
        spot = tuple(pos) if isinstance(pos, (list, tuple)) and len(pos) == 2 and all(map(frames.is_number, pos)) else None
        if spot is None or taken & cells(*spot, w, h):
            loose.append((w, h))
        else:
            taken |= cells(*spot, w, h)
    for w, h in loose:
        spot = first(w, h)
        if spot is None:
            return None
        taken |= cells(*spot, w, h)
    return first(*size)
