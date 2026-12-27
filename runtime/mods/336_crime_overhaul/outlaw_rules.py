# -*- coding: utf-8 -*-
"""裏稼業の冒険者の決まり。素性の表・生成のプロンプト・効果の数と、画面に出す文。ゲームには触らない。

素性・いきさつ・出身・得意な仕事・流儀・気性・人への構え・年恰好と、`outlaw_traits` の表（前の稼業・癖・売り込み方・見た目）は、
LLM に任せず `draw` が選んでプロンプトに書く（任せると、どの人物も同じ形に寄る。VERIFICATION.md §3.181）。
名前は `naming` が先に決め、プロンプトに書く。
得意な仕事は裏の仕事の種類（`underworld.KINDS`）と同じ鍵を使う。
プロンプトは日本語のまま、書かせる言語だけを替える（TECH.md §5.3）。
"""

import re

from instantale_modloader import i18n, llm, npcs

from . import naming, outlaw_traits as traits, underworld

t = i18n.translator(__file__)

#: 1つの裏の事務所に出入りする人数の上限（雇っている人も数える）。通常の一覧で「やめる」まで左の4枠に収まる数。
MEMBERS_MAX = 3
#: 表示方法（設定 `OUTLAW_VIEW`）。
VIEW_LIST, VIEW_WINDOW = "list", "window"

#: 素性の鍵。控えに入るので変えない。
RUNAWAY, SYNDICATE, EXPERT = "runaway", "syndicate", "expert"
#: 素性の表。`name` は画面と会話の文脈に出す名前、`what` と `rows`（いきさつ）は生成のプロンプトに書く。
#: いきさつの2つ目は、その年恰好に合わないもの（`YOUNG` / `GROWN`）。
YOUNG, GROWN = "young", "grown"
KINDS = (
    {"key": RUNAWAY, "name": i18n.mark("訳あり"),
     "what": "表では生きていけなくなることを、自分の欲か怒りか都合でした者。濡れ衣や身代わりではない。"
             "悪かったとは思っておらず、運が悪かったか、相手が悪かったと思っている。",
     "rows": (("金のために雇い主の一家を売り、生き残りに捜されている", None),
              ("罪人を捕まえる側に居て押収品を横流しし、口を割りそうになった同僚を始末した", YOUNG),
              ("一緒に仕事をした仲間を置き去りにして、取り分を全部持って逃げた", None),
              ("口論の末に人を殺し、見ていた者の口も塞いで逃げた", None),
              ("借りを返すために身内の家財と名前を勝手に売り、それでも足りずに逃げた", None),
              ("名家の跡継ぎになりすまして何年も暮らし、本物が帰ってきたので逃げた", None),
              ("賭けの負けを帳消しにするため、賭場ごと燃やした", None),
              ("効かないと知っている薬を売り歩き、買った町の者に追い出された", None),
              ("結婚を約束した相手が何人も居て、全員の持参金を持って消えた", None),
              ("戦の最中に持ち場を売って敵を通し、褒美だけ受け取って姿を消した", None),
              ("他人の手柄を自分のものとして語り続け、証人が現れたので黙らせた", None),
              ("預かった荷の中身を見てしまい、返さずに売り払った", None))},
    {"key": SYNDICATE, "name": i18n.mark("組織の者"),
     "what": "縄張りと上下の関係で動く、裏の組織に身を置く者。面子を潰した相手には必ず仕返しをし、"
             "取れる相手からは取れるだけ取る。義理を口にするのは、相手を縛るときだけ。"
             "組織の名前と、その中での立場を具体的に決めること。"
             "組織の名前はこの世界の呼び方に合わせ、灰・鴉・影・黒・錆を思わせる語は使わない。",
     "rows": (("取り立てで人を死なせ、ほとぼりが冷めるまで外の仕事に出されている", None),
              ("跡目争いで負けそうな側を土壇場で売ったが、勝った側にも信用されていない", None),
              ("名を上げたい若手で、目立つためなら余計な死人も出す", GROWN),
              ("古株で、若い者を使い潰しては手柄を取り、恨まれて外へ出された", YOUNG),
              ("上の者に納める金を抜いていて、露見する前に埋める金が要る", None),
              ("組織の帳面を一人で付けていて、誰がいくら誤魔化しているかを全部知っている", None),
              ("頭の身内で、何をしても叱られず、暇つぶしに仕事を受けている", None),
              ("対立する組織から寝返ってきたばかりで、忠誠を示す仕事を探している", None),
              ("宴の仕切りと贈り物選びで重宝され、荒事は人任せにしてきた", None),
              ("新入りの試験を任されていて、雇い主のことも勝手に試して点を付ける", None),
              ("仲間内の賭けに負け、罰としてよそ者の仕事を手伝わされている", None))},
    {"key": EXPERT, "name": i18n.mark("玄人"),
     "what": "犯罪を仕事として選び、腕一本で食べている者。恨みも事情も無く、報酬と段取りだけで動く。"
             "悲しい過去や、やむを得ない事情は書かない。",
     "rows": (("一度も捕まったことが無い。足が付きそうになると、組んだ相手を身代わりに差し出してきた", None),
              ("依頼人の事情を一切聞かず、聞かされそうになると席を立つ", None),
              ("表では堅気の仕事を持って近所の評判も良く、その付き合いを下見に使っている", None),
              ("下調べに仕事の何倍もの時間をかけ、巻き添えになる人数まで先に数えておく", None),
              ("同じ手口は二度使わないと決めていて、毎回違う道具を自分で作る", None),
              ("仕事のたびに現場へ小さな品を残し、噂になるのを楽しんでいる", None),
              ("弟子を何人も育てたが、腕で抜かれそうになった弟子は役人に売った", YOUNG),
              ("難しい仕事しか受けず、簡単だと分かると途中で飽きて帰る", None),
              ("商売敵と、どちらが先に大仕事を成し遂げるかを何年も競っている", None),
              ("失敗した仕事を帳面に書き溜め、暇があれば読み返して手口を直している", None),
              ("声色と化けるのがうまく、近所の者は素顔を誰も知らない", None))},
)
KIND_BY_KEY = {kind["key"]: kind for kind in KINDS}

#: 裏の仕事の種類ごとの、プロンプトに書く腕前。
SKILLS = {
    "smuggling": "見つからずに禁制品を運ぶこと",
    "grave_robbing": "封じられた場所を荒らして値打ち物を持ち出すこと",
    "sabotage": "火と爆発物を使って物を壊すこと",
    "jailbreak": "閉ざされた場所に忍び込み、人を連れ出すこと",
    "robbery": "押し入って力ずくで金品を奪うこと",
    "assassination": "標的を静かに始末すること",
}
#: 得意分野として出す短い名前（裏の仕事の種類の名前と違うものだけ）。
SHORT_JOBS = {"jailbreak": i18n.mark("脱獄", _ctx="得意分野")}

#: 流儀・気性・人への構え。情のある句ばかりでも冷たい句ばかりでも、どの人物も同じに見える（VERIFICATION.md §3.181）。
#: 人への構えは、冷たい・淡々とした・陽気や小心・親しみやすい、を混ぜる。
CREEDS = (
    "前金を受け取るまで、指一本動かさない", "顔を見られたら、相手が誰でも生かしておかない",
    "組んだ相手でも、しくじれば置いていく", "受けた仕事は、途中で誰に泣きつかれても止めない",
    "脅しは一度だけで、二度目は口をきかない", "手間の少ない、弱い者から狙う", "値切られたら、その分だけ手を抜く",
    "子どもを巻き込む仕事は受けない", "越えない一線は特に無い", "満腹で仕事に出ない", "同じ道を二度通らない",
    "日の高いうちは決して動かない", "仕事の前日は誰とも口をきかない", "盗むときは必ず一つだけ残していく",
    "獲物に礼を言ってから去る", "刃物は使わず、素手か手近な物で済ませる", "逃げ道を三つ見つけるまで始めない",
    "仕事の間は歌を口ずさむ", "動物には手を出さない", "借りた道具は必ず磨いて返す",
    "相手が眠っている間しか手を出さない", "決めた時刻を過ぎたら、途中でも引き上げる", "仕事着は毎回燃やす",
    "分け前は必ず最後に数え、仲間の前で山分けする", "扉から入って扉から出る。窓は使わない",
    "嘘は一つの仕事につき一つまで", "縁起の悪い数の日は休む", "仕事の話は食事の席でしかしない")
TEMPERS = ("よく喋り、場を和ませるのがうまい", "口数が少なく、相手の話を最後まで聞く",
           "短気で、待たされるのを嫌う", "いつも笑っていて、本気で怒っても笑っている",
           "礼儀正しく、誰にでも丁寧に接する", "金に細かく、値切られると機嫌を損ねる",
           "見栄っ張りで、身なりと評判を気にする", "疑い深く、親切にされると裏を探る",
           "人を見下していて、それを隠さない", "気分屋で、同じことを訊いても日によって答えが違う")
STANCES = ("人の弱みを探り、見つけたら金か言うことを聞かせるために使う",
           "騙されるほうが悪いと思っている", "助けを求められると、まず値段を言う",
           "人が怯えるのを見るのが好きで、必要が無くても脅す", "恨みを忘れず、何年も後に一番嫌がる形で返す",
           "人を道具として数え、名前を覚えない",
           "用が済んだ相手とは、顔を合わせても知らないふりをする",
           "善悪にも人にも関心が無く、誰が相手でも同じように淡々と接する",
           "自分のことは話さず、相手のことも訊かない。それが礼儀だと思っている",
           "初めての相手にも陽気に話しかけ、すぐに身内のように扱う",
           "噂話が好きで、誰とでも話し込んでは余計なことまで喋る",
           "冗談で煙に巻き、本気かどうかを相手に悟らせない",
           "小心で、強く出られるとすぐ折れる。一人になってから文句を言う",
           "見栄を張って大きなことを言い、後でつじつまを合わせるのに苦労する",
           "腕の立つ相手には素直に敬意を払い、商売敵でも褒める",
           "人の頼みを断るのが下手で、割の悪い仕事まで引き受けてはぼやく",
           "組んだ相手とは食べ物を分け合い、仕事の外では気さくに付き合う",
           "駆け出しを見ると放っておけず、頼まれもしないのにこつを教える",
           "約束には律儀で、言われた時より早く来て待っている",
           "雇い主の身なりや体の具合に口うるさく、支度が悪いと直させる")
PROMPT = (
    "あなたはRPGの世界で、裏社会の仕事を専門に引き受ける冒険者NPCを1人考える係です。\n"
    "密輸・盗み・破壊・脅し・殺しといった犯罪を、仕事として引き受けます。犯罪を理由に仕事を断ることはありません。\n"
    "\n"
    "【この世界の概要】\n"
    "{overview}\n"
    "\n"
    "舞台となる土地: {area}\n"
    "土地の様子: {notes}\n"
    "この土地の強さの目安: 難易度{difficulty}（0〜76。大きいほど強い）\n"
    "\n"
    "【この人物について決まっていること】\n"
    "名前: {name}\n"
    "素性: {kind}。{what}\n"
    "出身: {origin}。\n"
    "前の稼業: {former}\n"
    "いきさつ: {row}。\n"
    "得意な仕事: {skill}。\n"
    "流儀: {creed}。\n"
    "年恰好: {look_ja}。\n"
    "見た目: {looks_ja}。\n"
    "気性: {temper}。\n"
    "人への構え: {stance}。\n"
    "癖: {quirk}。\n"
    "売り込み方: {approach}。\n"
    "これらを文章に溶かして書いてください。言い回しはそのまま写さず、この世界の具体的な呼び名・物・場所に直してください。\n"
    "犯罪は、自分で選んだ仕事として書いてください。後悔・罪滅ぼし・誰かを守るため、を理由にしないでください。\n"
    "人への接し方は「人への構え」のとおりに書いてください。冷たい構えなら冷たく、淡々とした構えなら淡々と、親しみやすい構えなら親しみやすく書き、"
    "書かれていない冷酷さや優しさを足さないでください。\n"
    "\n"
    "次の項目を考えてください。\n"
    "- profile: {language}。経歴。2文、合わせて{profile_size}まで。前の稼業といきさつの、この人物にしか当てはまらない出来事を書く。"
    "どちらの文も済んだ出来事として過去形で終え、今どこで何をしているかは書かない。人に知られている範囲だけを書く。{origin_rule}"
    "土地の名前から書き始めない。ギルドに登録していないことと得意な仕事は、読む側がもう知っているので書かない\n"
    "- secret: {language}。人に話していない事実。自分の得か都合のためにしたことで、知られると雇ってもらえなくなるもの。1文\n"
    "- personality: {language}。性格。2文。1文目に気性、2文目に人への構えを書き、どちらも省かない。「気性」「構え」という語は使わず、その人物のふだんの振る舞いとして書く\n"
    "- manner: {language}。初対面の相手にも分かる人柄と癖。1文、{manner_size}まで。前半に相手への接し方、後半に癖を書き、どちらも省かない\n"
    "- speech_style: {language}。一人称・相手の呼び方・語尾。1文。決まり文句は書かない\n"
    "- pitch: {language}。雇い主になるかもしれない相手への一言。1文。「売り込み方」のとおりに、speech_style の口調で話す。"
    "金や前金の話は、売り込み方に書かれているときだけ。かぎ括弧は付けない\n"
    "- creed: {language}。流儀。短い1文\n"
    "- look_description: {language}。見た目。1〜2文\n"
)
#: 出身の鍵。控えに入るので変えない。
LOCAL, TOWN, ROOTLESS = "local", "town", "rootless"
#: 1人目の出身の割合（この並びから1つ引く）。地元の人物は同じ事務所に1人まで。
ORIGIN_WEIGHTS = (TOWN, TOWN, ROOTLESS, LOCAL)
#: 決まった故郷の無い人物の出身。会話の文脈にも入る。
ROOTLESS_TEXTS = (
    i18n.mark("旅から旅への暮らしの中で生まれ、故郷と呼べる土地が無い"),
    i18n.mark("生まれた土地はもう無くなっていて、地図にも載っていない"),
    i18n.mark("この辺りの者が名前も知らない、ひどく遠い土地から来た"),
    i18n.mark("自分がどこで生まれたのかを知らず、訊かれるたびに違う土地の名前を答える"),
    i18n.mark("いくつもの土地を追い出されてきて、生まれた土地にも戻れない"))
#: プロンプトの `{origin}`。
ORIGIN_LOCAL = "この土地の生まれ"
ORIGIN_TOWN = "{name}（{notes}）。この土地の者ではなく、よそから流れてきた"
ORIGIN_ROOTLESS = "{text}。この土地の者ではない"
#: プロンプトの `{origin_rule}`。地元の人物には書かない。
ORIGIN_RULE = ("出来事が起きたのは、舞台となる土地ではなく、出身の土地か旅の途中。"
               "どこから来た人物なのかが読んで分かるように書く。")
#: 返答の項目（`llm.create_structure` に渡す名前）。
ANSWER_FIELDS = ("profile", "secret", "personality", "manner", "speech_style", "pitch", "creed",
                 "look_description")
#: プロンプトに書く、カードに出す2項目の長さの目安（書かせる言語ごと。表に無い言語は英語の値）。答えは切らない。
SIZES = {"ja": {"profile_size": "90字", "manner_size": "45字"}, "en": {"profile_size": "25語", "manner_size": "12語"}}
#: 控えの `traits` に持つ割り当て。同じ事務所の次の1人と重ねないため。
TRAIT_KEYS = ("row", "creed", "temper", "stance", "former", "quirk", "approach", "hair", "style", "face", "wear")

#: 答えの欄を切る字数（言語コード → 欄 → 字数）。`320_` と同じ考え方で、表に無い言語は英語の値。
#: 名前は立ち絵のフォルダ名になるので上限を残す。画面に出すだけの欄（売り込み・流儀・人柄）は切らない。
TEXT_LIMITS = {
    "ja": {"name": 24, "profile": 400, "personality": 400, "speech_style": 120, "look_description": 400, "secret": 200},
    "en": {"name": 40, "profile": 900, "personality": 500, "speech_style": 300, "look_description": 600, "secret": 450},
}


# ---------------------------------------------------------------- 誰を作るか
def fewest(rng, choices, used):
    """`choices` のうち `used` に出てくる回数が一番少ないものから1つ引く（同じ事務所で重ならないように）。"""
    counts = [sum(1 for value in used if value == choice) for choice in choices]
    least = min(counts)
    return rng.choice([choice for choice, count in zip(choices, counts) if count == least])


def draw_origin(rng, members, here, towns):
    """出身 `{key, area, name, notes}` か `{key, text}`。地元の人物は1人まで。同じ土地の出身も、なるべく重ねない。

    `here`（今いる土地）と `towns`（ほかの町や村）の項目は `{area: 土地の id, name: 名前, notes: 説明}`。
    """
    used = [m.get("origin") or {} for m in members]
    keys = [key for key in ORIGIN_WEIGHTS
            if (key != TOWN or towns) and (key != LOCAL or not any(row.get("key") == LOCAL for row in used))]
    key = rng.choice(keys)
    if key == ROOTLESS:
        return {"key": key, "text": fewest(rng, ROOTLESS_TEXTS, [row.get("text") for row in used])}
    if key == LOCAL:
        return dict(here, key=key)
    area = fewest(rng, [row["area"] for row in towns], [row.get("area") for row in used])
    return dict(next(row for row in towns if row["area"] == area), key=key)


def origin_text(origin):
    """プロンプトに書く出身。"""
    if origin["key"] == LOCAL:
        return ORIGIN_LOCAL
    return ORIGIN_ROOTLESS.format(text=origin["text"]) if origin["key"] == ROOTLESS else \
        ORIGIN_TOWN.format(name=origin["name"], notes=str(origin["notes"]).rstrip("。"))


def draw(rng, members=(), here=None, towns=()):
    """新しい1人の割り当て。`members` は同じ事務所に居る人の控え（どの項目も、なるべく重ねない）。

    `here` と `towns` は `draw_origin` に渡す土地。
    """
    def pick(key, choices):
        used = [(m.get("traits") or {}).get(key) for m in members]
        # 控えは JSON を通るので、見た目の組はリストで戻る
        return fewest(rng, choices, [tuple(value) if isinstance(value, list) else value for value in used])

    kind = KIND_BY_KEY[fewest(rng, [row["key"] for row in KINDS], [m.get("kind") for m in members])]
    job = fewest(rng, [row["key"] for row in underworld.KINDS], [m.get("job") for m in members])
    # 先の2人以上が全員同じ性別なら、次は別の性別にする（年恰好だけだと、3人とも同じ性別が1割出る）
    women = ["woman" in str(m.get("look")) for m in members]
    looks = [row for row in naming.LOOKS if len(women) < 2 or len(set(women)) > 1 or ("woman" in row[0]) != women[0]]
    look, look_ja, young = fewest(rng, looks, [row for m in members for row in naming.LOOKS if row[0] == m.get("look")])
    unfit = YOUNG if young else GROWN
    return dict(traits.looks_of(look, young, pick), kind=kind["key"], job=job, look=look, look_ja=look_ja,
                origin=draw_origin(rng, members, here or {}, towns),
                row=pick("row", [text for text, bad in kind["rows"] if bad != unfit]),
                creed=pick("creed", CREEDS), temper=pick("temper", TEMPERS), stance=pick("stance", STANCES),
                former=pick("former", traits.FORMERS), quirk=pick("quirk", traits.QUIRKS),
                approach=pick("approach", traits.APPROACHES))


def look_tokens(plan):
    """画像生成に渡す見た目の語。先頭は年恰好。"""
    return [plan["look"]] + traits.look_words(plan, 0) + [plan["legs"]]


def build_prompt(plan, name, overview, area, notes, difficulty, language, lang="ja"):
    """`draw` の割り当てと、決まった名前を書き込んだプロンプト。`lang` は書かせる言語のコード（長さの目安を選ぶ）。"""
    kind = KIND_BY_KEY[plan["kind"]]
    return PROMPT.format(name=name, overview=overview, area=area, notes=notes, difficulty=difficulty, language=language,
                         kind=kind["name"], what=kind["what"], row=plan["row"], skill=SKILLS[plan["job"]],
                         creed=plan["creed"], look_ja=plan["look_ja"], temper=plan["temper"], stance=plan["stance"],
                         looks_ja="、".join(traits.look_words(plan, 1)), former=plan["former"], quirk=plan["quirk"],
                         approach=plan["approach"], origin=origin_text(plan["origin"]),
                         origin_rule="" if plan["origin"]["key"] == LOCAL else ORIGIN_RULE, **t.pick(SIZES, _lang=lang))


def tidy_line(value):
    """画面に出す文（売り込み・流儀・人柄）。全体を囲むかぎ括弧と、終わりの「。」を落とす。

    「旦那」と呼び、口癖は「毎度」、のように両端が別々の括弧なら残す。

    本文は「。」の後で改行されるので、残すと「」」だけが次の行に落ちる（実機）。
    """
    text = npcs.clean_text(value, None)
    if len(text) > 1 and text[0] in "「『\"" and text[-1] in "」』\"" and not re.search(r"[」』\"].*[「『\"]", text[1:-1]):
        text = text[1:-1].strip()
    return text.rstrip("。")


# ---------------------------------------------------------------- 効果の数
def along(env, app):
    """いま連れている裏稼業の冒険者の控え。機能を入れていない・切っているなら空。"""
    found = getattr(env, "outlaws_along", None)
    return found(app) if callable(found) else []


def _any(members, kind):
    return any(member.get("kind") == kind for member in members)


def hire_pct(kind, cfg):
    """雇い賃の、相場に対する割合（%）。"""
    return {RUNAWAY: cfg.OUTLAW_RUNAWAY_HIRE_PCT, EXPERT: cfg.OUTLAW_EXPERT_HIRE_PCT}.get(kind, 100)


def hire_price(price, kind, cfg):
    """相場 `price` の人物を、その素性で雇うときの額。1 未満にしない（0 だと交渉の値として通らない）。"""
    return max(1, int(round(price * max(0, hire_pct(kind, cfg)) / 100.0)))


def hunter_chance(pct, members, cfg):
    """追手の発生率（%）。訳ありを連れていれば上がる（何人居ても1回だけ）。"""
    return min(100.0, pct * max(0, cfg.OUTLAW_HUNTER_PCT) / 100.0) if _any(members, RUNAWAY) else pct


def fence_pct(pct, members, cfg):
    """盗品買取商の買い取り額（%）。組織の者を連れていれば上がる（下がることは無い）。"""
    return max(pct, cfg.OUTLAW_FENCE_PCT) if _any(members, SYNDICATE) else pct


def tithe_of(members, cfg):
    """裏の仕事の報酬から組織に納める割合（%）と、納める相手。組織の者が居なければ `(0, None)`。"""
    member = next((m for m in members if m.get("kind") == SYNDICATE), None)
    pct = min(100, max(0, cfg.OUTLAW_TITHE_PCT)) if member is not None else 0
    return (pct, member) if pct else (0, None)


def job_loss(loss, job, members, cfg):
    """得意な仲間が居るときに下がる手配度と、その仲間。居なければ `(loss, None)`。

    玄人なら 0、ほかの素性なら `OUTLAW_SPECIALTY_PCT` % に減る。両方居れば玄人が勝つ。
    """
    skilled = [m for m in members if m.get("job") == job]
    if not skilled or loss <= 0:
        return loss, None
    member = next((m for m in skilled if m.get("kind") == EXPERT), skilled[0])
    return specialty_loss(loss, member.get("kind"), cfg), member


def rumor_chance(members, cfg):
    """証拠隠滅を頼んで片付けた仕事が噂になる確率（%）。裏稼業の冒険者を1人でも連れていれば `OUTLAW_RUMOR_PCT` % に減る。"""
    pct = min(100, max(0, cfg.UNDERWORLD_RUMOR_PCT))
    return int(round(pct * min(100, max(0, cfg.OUTLAW_RUMOR_PCT)) / 100.0)) if members else pct


def specialty_loss(loss, kind, cfg):
    if kind == EXPERT:
        return 0
    return int(round(loss * min(100, max(0, cfg.OUTLAW_SPECIALTY_PCT)) / 100.0))


# ---------------------------------------------------------------- 画面の文
LIST_LABEL = i18n.mark("{name} Lv{level}\n得意分野:{job}")
HIRE_SAME = i18n.mark("雇い賃は相場どおり")
HIRE_HALF = i18n.mark("雇い賃が相場の半額")
HIRE_TIMES = i18n.mark("雇い賃が相場の{times}倍")
HIRE_PCT = i18n.mark("雇い賃が相場の{pct}%")
HUNTER_LINE = i18n.mark("連れている間、追手が来やすい（{times}倍）")
FENCE_LINE = i18n.mark("連れている間、盗品が高く売れる（{before}% → {after}%）")
TITHE_LINE = i18n.mark("裏の仕事の報酬の{pct}%を組織に納める")
CLEAN_LINE = i18n.mark("得意な仕事では手配されない")
SKILL_CLEAN = i18n.mark("手配されない")
SKILL_HALF = i18n.mark("下がる手配度が半分")
SKILL_PCT = i18n.mark("下がる手配度が{pct}%")
#: 会話を始めたときに本文へ出す1行と、文のつなぎ（「。」でつなぐと、本文ではそこで改行される）。
INTRO_TEXT = i18n.mark("{kind}（得意な仕事は{job}）：{lines}")
INTRO_JOINT = i18n.mark("／", _ctx="裏稼業の冒険者の1行")
INTRO_SKILL = i18n.mark("得意な仕事で{note}")


def kind_name(kind):
    row = KIND_BY_KEY.get(kind)
    return t(row["name"]) if row else ""


def job_name(job):
    """得意な仕事の短い名前。"""
    if job in SHORT_JOBS:
        return t(SHORT_JOBS[job], _ctx="得意分野")
    row = underworld.KIND_BY_KEY.get(job)
    return t(row["name"]) if row else ""


def times_text(pct):
    """割合（%）を倍の数で（150 → 1.5、200 → 2）。"""
    return "{:g}".format(round(pct / 100.0, 2))


def hire_line(kind, cfg):
    pct = hire_pct(kind, cfg)
    if pct == 100:
        return t(HIRE_SAME)
    if pct == 50:
        return t(HIRE_HALF)
    return t(HIRE_TIMES, times=times_text(pct)) if pct > 100 else t(HIRE_PCT, pct=pct)


def skill_note(kind, cfg):
    """得意な仕事の横に添える効き目。裏の仕事を切っている・効かない設定なら空。"""
    if not cfg.UNDERWORLD_ENABLED:
        return ""
    if kind == EXPERT:
        return t(SKILL_CLEAN)
    pct = min(100, max(0, cfg.OUTLAW_SPECIALTY_PCT))
    if pct == 100:
        return ""
    return t(SKILL_HALF) if pct == 50 else t(SKILL_PCT, pct=pct)


def effect_lines(kind, cfg):
    """素性ごとの利点と代償 `[(文, "gain" / "loss"), ...]`。設定で切れている・効かないものは出さない。"""
    out = []
    pct = hire_pct(kind, cfg)
    hire = (hire_line(kind, cfg), "gain" if pct < 100 else "loss") if pct != 100 else None
    if kind == RUNAWAY:
        out.append(hire)
        if cfg.HUNTER_ENABLED and cfg.OUTLAW_HUNTER_PCT > 100:
            out.append((t(HUNTER_LINE, times=times_text(cfg.OUTLAW_HUNTER_PCT)), "loss"))
    elif kind == SYNDICATE:
        if cfg.FENCE_ENABLED and cfg.OUTLAW_FENCE_PCT > cfg.FENCE_PCT:
            out.append((t(FENCE_LINE, before=cfg.FENCE_PCT, after=cfg.OUTLAW_FENCE_PCT), "gain"))
        if cfg.UNDERWORLD_ENABLED and cfg.OUTLAW_TITHE_PCT > 0:
            out.append((t(TITHE_LINE, pct=min(100, cfg.OUTLAW_TITHE_PCT)), "loss"))
    elif kind == EXPERT:
        if cfg.UNDERWORLD_ENABLED:
            out.append((t(CLEAN_LINE), "gain"))
        out.append(hire)
    return [row for row in out if row is not None]


def intro_line(member, cfg):
    """会話を始めたときに本文へ出す1行（通常の一覧では、素性と効果が雇う前に見えないため）。"""
    kind = member.get("kind")
    lines = [text for text, _tone in effect_lines(kind, cfg)]
    if kind != EXPERT and skill_note(kind, cfg):
        lines.insert(0, t(INTRO_SKILL, note=skill_note(kind, cfg)))
    if not lines:
        return ""
    joint = t(INTRO_JOINT, _ctx="裏稼業の冒険者の1行")
    return t(INTRO_TEXT, kind=kind_name(kind), job=job_name(member.get("job")),
             lines=joint.join(lines))


# ---------------------------------------------------------------- 会話の文脈
#: ゲームのプロンプトに入る文（プロンプトの言語で lang/ の表から引く。TECH.md §5.17）。
NOTE_TEXT = i18n.mark("【裏稼業】あなたは裏社会の仕事を専門に引き受ける冒険者で、素性は「{kind}」。表のギルドには登録していない。"
                      "得意な仕事は{job}。犯罪を理由に仕事を断ることはない。")
NOTE_SELFISH = i18n.mark("犯罪を仕事にしていることは悔いていない。相手への接し方は、性格に書かれたとおりにする。")
NOTE_CREED = i18n.mark("流儀：{creed}")
NOTE_MANNER = i18n.mark("人柄と癖：{manner}")
NOTE_ORIGIN = i18n.mark("出身：{origin}")
NOTE_WAITING = i18n.mark("今は裏の事務所で雇い主を待っていて、報酬が折り合えば雇われるつもりでいる。")
NOTE_HIRED = i18n.mark("今は{player}に雇われて同行している。")
NOTE_SECRET = i18n.mark("人に話していないこと：{secret}（自分からは明かさない）")
NOTE_PLAYER_FALLBACK = i18n.mark("主人公")


def note(member, hired, player, lang=None):
    """その人物との会話のプロンプトに足す文。`lang` はプロンプトの言語（省けば今の言語）。"""
    lang = lang or llm.prompt_language()
    kind = KIND_BY_KEY.get(member.get("kind"))
    job = underworld.KIND_BY_KEY.get(member.get("job"))
    if kind is None or job is None:
        return None
    parts = [t(NOTE_TEXT, _lang=lang).format(kind=t(kind["name"], _lang=lang), job=underworld.prompt_name(job, lang))]
    if member.get("selfish"):         # 情のある性格で作られていた頃の人物には無い
        parts.append(t(NOTE_SELFISH, _lang=lang))
    origin = member.get("origin") or {}        # 出身を決めていなかった頃の人物には無い
    if origin.get("name") or origin.get("text"):
        parts.append(t(NOTE_ORIGIN, _lang=lang).format(origin=origin.get("name") or t(origin["text"], _lang=lang)))
    if member.get("creed"):
        parts.append(t(NOTE_CREED, _lang=lang).format(creed=member["creed"]))
    if member.get("manner"):
        parts.append(t(NOTE_MANNER, _lang=lang).format(manner=member["manner"]))
    parts.append(t(NOTE_HIRED, _lang=lang).format(player=player or t(NOTE_PLAYER_FALLBACK, _lang=lang)) if hired
                 else t(NOTE_WAITING, _lang=lang))
    if member.get("secret"):
        parts.append(t(NOTE_SECRET, _lang=lang).format(secret=member["secret"]))
    return "\n".join(parts)
