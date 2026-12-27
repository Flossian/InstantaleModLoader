# -*- coding: utf-8 -*-
"""132_npc_variety の「裏の顔」: 狂信・危うさ・訳ありと、嘘・立場の使い方・戦い方・強い者への態度・町の空気・因縁・話し方の癖。
それとは別に、稀に現れる極端な人物（悪役・変わり者・善人）。

ここには表の読み込みと、誰に何を付けるかの抽選、返答の後の書き足しだけを置く（LLM もローダの窓口も触らない）。
送る前後の配線は `npc_variety.py`、ワールドに合わせた句の作り直しは `worldfit.py`。

表は `twists.default.json`（英語は `twists.default.en.json`）。同じフォルダの `twists.json` / `twists.en.json` を優先する。

  zeal / danger / strong   性格に書く句
  duty                     人を支配する側と裏社会の人物の、立場の使い方（性格）
  work                     役ごとの、人と仕事への向き合い方（性格）。鍵は `WORK_ROLES`
  past / lie               `seen`（紹介文に書く、人から見える様子）と `truth`（性格に書く、隠している本当のこと）の組
  fight                    冒険者の紹介文に書く句
  air / stance             町の空気と、その人の受け止め方（性格）
  tie                      `one` と `other`（2人それぞれの性格に書く句。`{o}` は相手の名前）
  talk                     口調の後ろに足す句
  wild                     極端な人物。`side`（bad / odd / good）・`person`（性格）・`talk`（口調）・`roles`（似合う役）
  rates                    付く割合（%）。`underworld`＝裏の事務所の主、`adventurer`＝冒険者、`others`＝ほか
  not_with_twist           狂信・危うさ・訳ありの人物には引かない、`seeds` の句
  not_with_duty            `duty` の付いた人物に、`not_with_twist` に加えて引かない `seeds` の句
  not_with_wild            `wild` の人物に付けない、`seeds` の来歴の軸
  not_with_work            `work` の付いた人物に付けない、`seeds` の性格の軸
  not_with_calm            これを引いた人物は、平穏な来歴の人物（`calm`）にしない句
  to_personality           `seeds` の来歴のうち、紹介文でなく性格に書く軸（隠し事。紹介文は遊ぶ側に見える）

`truth` はプロンプトに載せず、返答の後にこちらで性格へ足す。
プロンプトに載せると、紹介文に書いてしまうモデルがある（VERIFICATION.md §3.178）。
`wild` の口調も同じ所で足す。会話のプロンプトとゲームの口調の生成は、性格を読む。
"""

import re

from instantale_modloader import read_json

FILE_NAMES = {"en": ("twists.en.json", "twists.default.en.json")}
FILE_NAME, DEFAULT_FILE_NAME = "twists.json", "twists.default.json"

ROW_SECTIONS = ("zeal", "danger", "duty", "fight", "strong", "air", "stance", "talk")
#: `work` の役。宿の主・店の主・役人・医療の仕事・ギルドの主・裏社会の人物・冒険者・そのほか。
WORK_ROLES = ("inn", "store", "office", "medical", "guild", "outlaw", "adventurer", "any")
PAIR_SECTIONS = {"past": ("seen", "truth"), "lie": ("seen", "truth"), "tie": ("one", "other")}
#: 1句の字数の上限。壊れた句（改行・制御文字・`=`）と長すぎる句は、その1件だけ捨てる。
LIMITS = {"ja": 120, "en": 260}
DEFAULT_RATES = {"underworld": {"danger": 45, "zeal": 15}, "adventurer": {"past": 35, "zeal": 10, "danger": 10},
                 "others": {"zeal": 12, "danger": 8}, "lie": 20, "strong": 25, "fight": 70, "air": 100, "air_people": 3,
                 "wild_town": 33, "wild_single": 3, "wild_sides": {"bad": 40, "odd": 35, "good": 25}}
#: `rates` の辞書の中で読む鍵。
RATE_KEYS = ("zeal", "danger", "past", "bad", "odd", "good")
#: 後から増えた節と、それに付く並び。手元の表に節そのものが無ければ、同梱の表から補う（`npc_variety.Tables`）。
ADDED_SECTIONS = {"duty": ("not_with_duty",), "wild": ("not_with_wild",), "work": ("not_with_work",),
                  "not_with_calm": ()}
#: 極端な人物の口調を性格に足す時の形。表に無い言語は英語。
TALK_FORMS = {"ja": "口調は、{}", "en": "Manner of speaking: {}"}
#: 渡した句が欄に書かれていると見る重なり。言い換えて書かれた句は .29 から、書かれていない句は .20 まで（§3.178）。
WRITTEN = 0.25
#: 別の人物に書かれたと見る重なり。似た句の偶然の重なり（.35 前後まで）より上に置く。
WRITTEN_ELSEWHERE = 0.45

# ---------------------------------------------------------------- 年齢
#: 子どもや十代に見える句。成人だけの種類の住人と、性的な題材を扱うワールドの人物には引かない。
#: 裏の顔・嘘を持つ人物にも引かない（隠した過去と年齢が食い違う）。
YOUNG = re.compile(r"子ども|子供|こども|(?<![一二三四五六七八九])十代|少年|少女|幼|童|child|teen|\bboy|\bgirl|\bkid", re.I)
#: 因縁を付けない人物の種別（ゲームの category）。
YOUNG_CATEGORY = re.compile(r"young girl|young boy|teen|child", re.I)
#: 成人だけの種類の人物が子どもや十代で書かれた時の直し `(正規表現, 直した語)`。上から順に当てる。
GROWN_UP = tuple((re.compile(pattern, re.I), word) for pattern, word in (
    (r"(teenage|teenaged|young|little|small)[ -]?girl|\bgirl\b", "young woman"),
    (r"(teenage|teenaged|young|little|small)[ -]?boy|\bboy\b", "young man"),
    (r"\bteen(age|aged|ager)?\b|\bchild(like)?\b|\bkid\b", "young adult"),
    (r"美少女|幼女|少女", "若い女性"), (r"美少年|少年", "若い男性"),
    (r"(?<![一二三四五六七八九])十代(の?(前半|半ば|後半|終わり))?", "二十代")))
#: 直す項目。`category` はゲームの種別（立ち絵にも使われる）。
GROWN_UP_FIELDS = ("category", "look_description", "description", "image_generation_prompt")
#: `description` で直さない所。`(前の文, 直す語, 後ろの文)` に当てる正規表現で、全部が当たれば昔の話か、その人物の子どもの話。
#: はっきり分かる形だけを置く。どちらとも取れる形は直す（大人の種類の人物を子どもに見せない側）。
_ANY = r""
_CHILD_EN = r"^(?:(?:young|little|small) )?(?:girl|boy|child|kid|teen|teenager)$"
_NOT_BODY = r"^(?!['\u2019-]| (?:body|face|form|frame|figure|self|appearance|voice|features|look)\b)"
NOT_NOW = tuple(tuple(re.compile(part, re.I) for part in row) for row in (
    (_ANY, _ANY, r"^(?:だった|であった|の)?(?:頃|ころ|時代|時分|時に|時から|ときに|ときから)(?!.{0,8}(?:まま|変わら))"),
    (_ANY, _ANY, r"^を(?:女手一つで|男手一つで|一人で|ひとりで)?(?:育て|産|養)"),
    (_ANY, _ANY, r"^の(?:母|父|親|母親|父親)(?:で|だ|として|。|、|$)"),
    (_ANY, _ANY, r"^の?(?:息子|娘|子ども|子供|子|孫)(?:たち)?(?:が(?:い|居|あ)|を(?:育|養|持|抱|亡|失)|と(?:暮|住|二人)|のため|の(?:母|父|親))"),
    (r"\b(?:when|since) (?:s?he|they) (?:was|were)(?: still| only| just)? an? $", _CHILD_EN, _NOT_BODY),
    (r"(?:^|[.;,] )as an? $", _CHILD_EN, r"^, "),
    (r"\b(?:orphaned|abandoned|adopted|sold|kidnapped|taken in|left behind) as an? $", _CHILD_EN, _NOT_BODY),
    (r"\b(?:raises|raising|raised|bore|gave birth to|(?:mother|father|parent) (?:of|to)) (?:an?|one|her|his|their) $",
     _CHILD_EN, _NOT_BODY),
    (r"\b(?:her|his|their) (?:own )?$", _CHILD_EN, _NOT_BODY),
    (r"\b(?:her|his|their|an?) $", r"^teenaged?$", r"^ (?:son|daughter|grandson|granddaughter|child)\b")))
#: 種類の語が文に無くても補わない、ふつうの人間の呼び名。名前の全体で見る（「機械人間」「humanoid」は人間ではない）。
PLAIN_HUMAN = re.compile(r"^\W*(?:(?:普通|ふつう|ただ|一般|生身)の)?(?:人間|人族|人類|ヒト|ヒューマン|只人|人)\W*$|"
                         r"^\W*(?:(?:ordinary|normal|plain|common|regular|pure) )?(?:humans?|human beings?|humankind|humanfolk)\W*$", re.I)
#: 人の姿でない種類の住人にも通じる、外見の軸の名前に含まれる語（年齢と服だけを渡す）。
ANY_BODY_AXES = ("年齢", "服", "age", "cloth")


# ================================================================== 表

def usable(value, limit):
    """表の1句として使える文字列か。"""
    if not isinstance(value, str):
        return False
    got = value.strip()
    return bool(got) and len(got) <= limit and not any(ord(ch) < 0x20 or ch == "=" for ch in got)


def read(path, lang=None):
    """表を読む。読めなければ None。知らない鍵は無視し、壊れた句はその1件だけ捨てる。"""
    data = read_json(path) if path else None
    if not isinstance(data, dict):
        return None
    limit = LIMITS.get(lang or "ja", LIMITS["en"])
    table = {"missing": [name for name in ADDED_SECTIONS if name not in data]}
    for name in ROW_SECTIONS:
        rows = data.get(name)
        table[name] = [r.strip() for r in rows if usable(r, limit)] if isinstance(rows, list) else []
    for name, keys in PAIR_SECTIONS.items():
        rows = data.get(name)
        table[name] = []
        for row in rows if isinstance(rows, list) else ():
            if not isinstance(row, dict) or not all(usable(row.get(k), limit) for k in keys):
                continue
            if name == "tie" and not all(placeholders_ok(row[k]) for k in keys):
                continue
            drops = row.get("drops")
            table[name].append({"pair": tuple(row[k].strip() for k in keys),
                                "drops": [str(d) for d in drops] if isinstance(drops, list) else []})
    rows = data.get("work") if isinstance(data.get("work"), dict) else {}
    table["work"] = {role: [r.strip() for r in rows.get(role) or () if usable(r, limit)]
                     if isinstance(rows.get(role), list) else [] for role in WORK_ROLES}
    rows = data.get("wild")
    table["wild"] = [
        {"name": str(row.get("name") or "wild"), "side": row.get("side"), "person": row["person"].strip(),
         "talk": row["talk"].strip(), "roles": [r for r in row.get("roles") or () if isinstance(r, str)] or ["any"]}
        for row in (rows if isinstance(rows, list) else ())
        if isinstance(row, dict) and row.get("side") in DEFAULT_RATES["wild_sides"]
        and usable(row.get("person"), limit) and usable(row.get("talk"), limit)]
    rates = data.get("rates") if isinstance(data.get("rates"), dict) else {}
    table["rates"] = {}
    for name, value in DEFAULT_RATES.items():
        got = rates.get(name)
        if isinstance(value, dict):
            got = got if isinstance(got, dict) else value
            table["rates"][name] = {k: number(v) for k, v in got.items() if k in RATE_KEYS}
        else:
            table["rates"][name] = number(got, value)
    for name in ("not_with_twist", "not_with_duty", "not_with_wild", "not_with_work", "not_with_calm", "to_personality"):
        rows = data.get(name)
        table[name] = {r for r in rows if isinstance(r, str)} if isinstance(rows, list) else set()
    return table


def number(value, default=0):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return max(0, min(100, int(value)))


def placeholders_ok(text):
    """因縁の句の埋め所が `{o}` だけか。"""
    return "{o}" in text and not re.search(r"[{}]", text.replace("{o}", ""))


# ================================================================== 抽選

class Deck(object):
    """1つの町の中では同じ句を2度引かない。尽きたら混ぜ直す。"""

    def __init__(self, table, rng):
        self.table = table
        self.rng = rng
        self.left = {}

    def draw(self, name, role=None):
        """`role` は `work` の役。"""
        rows = self.left.get((name, role))
        if not rows:
            rows = self.table.get(name) or ()
            rows = list(rows if role is None else rows.get(role) or ())
            self.rng.shuffle(rows)
            self.left[name, role] = rows
        return rows.pop() if rows else None


class Plan(object):
    """人物1人に付けるもの。`personality` / `description` は必ず書かせる句、`truth` は返答の後に性格へ足す文。"""

    def __init__(self, label=""):
        self.label = label
        self.kinds = []            # 記録用の名前（zeal / danger / duty / work / past / lie / fight / strong / air）
        self.personality = []
        self.description = []
        self.truth = ""
        self.species = None        # 住人の種類（`worldfit` の1件）。割り当てなければ None
        self.drops = set()         # 引かない `seeds` の軸
        self.twisted = False       # 狂信・危うさ・訳あり
        self.duty = False          # 立場の句
        self.work = ""             # 向き合い方の句を引いた役（`WORK_ROLES`）
        self.wild = False          # 極端な人物
        self.villain = False       # 極端な人物のうち悪役
        self.calm = False          # 平穏な来歴の人物。`seeds` の暗い句を引かず、平穏な句も引く
        self.talk = ""             # 極端な人物の口調。返答の後に性格へ足す
        self.no_young = False      # 子どもや十代に見える句を引かない
        self.hints = []            # 必ず書かせない、来歴と性格の句（1人ずつの書き直しの材料。`rewrite.py`）

    @property
    def odd(self):
        """人から見ておかしな振る舞いを性格に書かせるか（狂信・危うさ・立場の句・極端な人物）。訳ありは本人が隠しているので含めない。"""
        return self.duty or self.wild or "zeal" in self.kinds or "danger" in self.kinds


def pick_twist(rates, rng, scale, allowed):
    """割合の表から1つ引く。外れたら None。`scale` は多さの設定（100 で表の割合どおり）。"""
    rows = [(name, rates[name] * scale / 100.0) for name in sorted(rates) if name in allowed]
    # 合計が 100 を超える設定では、超えた分を互いの割合どおりに縮める（後ろの種類が出なくならないように）
    spot = rng.random() * max(100.0, sum(share for _name, share in rows))
    for name, share in rows:
        spot -= share
        if spot < 0:
            return name
    return None


def draw_wild(table, rng, role):
    """極端な人物を1つ引く。無ければ None。`role` は `adventurer` / `trade` / `office` / `medical` / `guild` / `any`。

    先に側（悪役・変わり者・善人）を比で決め、その中で、役に合うものと誰にでも合うものを半々に引く。
    """
    rows = table.get("wild") or []
    sides = {side: share for side, share in table["rates"]["wild_sides"].items() if share > 0 and any(
        r["side"] == side and (role in r["roles"] or "any" in r["roles"]) for r in rows)}
    if not sides:
        return None
    names = sorted(sides)
    side = rng.choices(names, weights=[sides[name] for name in names])[0]
    rows = [r for r in rows if r["side"] == side]
    own = [r for r in rows if role in r["roles"]]
    free = [r for r in rows if "any" in r["roles"]]
    return rng.choice(own if own and (not free or rng.random() < 0.5) else free)


def plan_person(table, deck, rng, *, role, calm=0, **kw):
    """1人ぶんの抽選。`calm` は平穏な来歴の人物にする割合（%）。ほかの引数は `draw_plan`。

    暗い過去と一緒にならないように、裏の顔・嘘・立場の句・悪役の付いた人物と、裏の事務所の主は除く。
    """
    plan = draw_plan(table, deck, rng, role=role, **kw)
    if calm > 0 and role != "underworld" and not (plan.twisted or plan.truth or plan.duty or plan.villain) \
            and not any(row in phrase for phrase in plan.personality for row in table["not_with_calm"]) \
            and rng.random() * 100 < calm:
        plan.calm = True
        plan.kinds.append("calm")
    return plan


def draw_plan(table, deck, rng, *, role, label="", scale=100, species=None, mature=False, air=None, fit=None,
              duty=0, wild=None, job=None, work=0):
    """`plan_person` の、裏の顔と向き合い方の抽選。`role` は `underworld` / `adventurer` / `owner` / `resident` / `single`。

    `fit(句)` は、ワールドに合わせて作り直した句を返す関数（無ければ元の句）。
    `duty` は立場の句を付ける割合（%）。人を支配する側と裏社会の人物にだけ渡す。
    付いた人物には狂信・危うさ・訳ありと、強い者への態度を重ねない。外れた人物はほかと同じ抽選になる
    （情のある句も引けるので、根が善人の役人も出る）。
    `job` は `WORK_ROLES` の役、`work` は人と仕事への向き合い方を付ける割合（%）。狂信・危うさ・訳あり・立場の句の無い人物に付ける。
    強い者への態度とはどちらか1つ（ギルドの主は必ず向き合い方）。どのワールドでも通じる句なので作り直さない。
    `wild` は極端な人物の1件（`draw_wild`）。ほかの句は重ねない。どのワールドでも通じる句なので作り直さない。
    """
    fit = fit or (lambda value: value)
    plan = Plan(label)
    plan.species = species
    plan.no_young = bool(mature or (species and species.get("adult")))
    gentle = bool(species and species.get("gentle"))       # 概要が穏やかだと決めている種類
    if wild and (not gentle or wild["side"] == "good"):
        plan.personality.append(wild["person"])
        plan.talk = wild["talk"]
        plan.kinds.append("wild:" + wild["name"])
        plan.wild = plan.no_young = True
        plan.villain = wild["side"] == "bad"
        return plan
    if duty > 0 and not gentle and rng.random() * 100 < duty:
        row = deck.draw("duty")
        if row:
            plan.personality.append(fit(row))
            plan.kinds.append("duty")
            plan.duty = True
    if scale <= 0:
        return add_work(plan, deck, rng, job, 0 if gentle else work)       # 裏の顔は付けない
    rates = table["rates"]
    allowed = {"zeal", "danger", "past"}
    if gentle:
        allowed -= {"zeal", "danger"}
    group = role if role in ("underworld", "adventurer") else "others"
    kind = None if plan.duty else pick_twist(rates[group], rng, scale, allowed)
    pair = None
    if kind in ("zeal", "danger"):
        row = deck.draw(kind)
        if row:
            plan.personality.append(fit(row))
            plan.twisted = True
    elif kind == "past":
        pair = deck.draw("past")
        plan.twisted = pair is not None
    if not plan.twisted:
        kind = None
        if rng.random() * 100 < rates["lie"] * min(scale, 100) / 100.0:
            pair = deck.draw("lie")
            kind = "lie" if pair else None
    if pair:
        seen, plan.truth = fit(pair["pair"])
        plan.description.append(seen)
        plan.drops.update(pair["drops"])
    if kind:
        plan.kinds.append(kind)
    if role == "adventurer" and rng.random() * 100 < rates["fight"]:
        row = deck.draw("fight")
        if row:
            plan.description.append(fit(row))
            plan.kinds.append("fight")
    if air:
        plan.personality.append(air)
        plan.kinds.append("air")
    elif not plan.twisted and not plan.duty and not (job == "guild" and work > 0) and rng.random() * 100 < rates["strong"]:
        row = deck.draw("strong")
        if row:
            plan.personality.append(fit(row))
            plan.kinds.append("strong")
    plan.no_young = bool(plan.no_young or plan.twisted or pair)
    return add_work(plan, deck, rng, job, 0 if gentle else work)


def add_work(plan, deck, rng, job, work):
    """役ごとの向き合い方を付ける。ほかの向き合い方（狂信・危うさ・訳あり・立場の句・強い者への態度）がある人物には付けない。"""
    if not job or plan.twisted or plan.duty or "strong" in plan.kinds or work <= 0 or rng.random() * 100 >= work:
        return plan
    row = deck.draw("work", job)
    if row:
        plan.personality.insert(0, row)
        plan.kinds.append("work")
        plan.work = job
        plan.no_young = plan.no_young or job == "guild"      # 昔の冒険や引退した者の世話の句と、年齢が食い違う
    return plan


def pick_species(kinds, rng, role):
    """住人の種類を割合で1つ引く。種類が1つ以下なら None。"""
    if not kinds or len(kinds) < 2:
        return None
    rows = [k for k in kinds if role != "adventurer" or k.get("adventurer")] or kinds
    total = sum(k["share"] for k in rows)
    if total <= 0:
        return rng.choice(rows)
    spot = rng.random() * total
    for row in rows:
        spot -= row["share"]
        if spot < 0:
            return row
    return rows[-1]


def plan_town(table, roles, rng, *, scale=100, kinds=None, mature=False, fit=None, join="。", duty=None,
              wild=0, places=None, jobs=None, work=0, calm=0):
    """町の人物の抽選。`roles` は `[(鍵, 呼び方, 役), ...]`。`{鍵: Plan}` を返す。

    町の空気は1つの町に1種だけ、`air_people` 人に、受け止め方を変えて付ける。
    `duty` は立場の句を付ける人物の `{鍵: 割合（%）}`。
    `wild` は極端な人物が1人現れる割合（%）、`places` は施設の主の役（`{鍵: trade など}`。無い鍵は any）。
    裏の事務所の主は、極端な人物には選ばない。
    `jobs` は向き合い方の句を引く役の `{鍵: WORK_ROLES の1つ}`、`work` はその割合（%）。`calm` は `plan_person`。
    """
    fit = fit or (lambda value: value)
    deck = Deck(table, rng)
    airs = {}
    chosen, extreme = None, None
    if wild > 0 and rng.random() * 100 < wild:
        chosen, role = rng.choice([(key, role) for key, _label, role in roles if role != "underworld"] or [(None, None)])
        extreme = draw_wild(table, rng, role if role == "adventurer" else (places or {}).get(chosen, "any"))
    people = [key for key, _label, role in roles if role in ("owner", "resident") and not (extreme and key == chosen)]
    row = deck.draw("air") if scale > 0 and rng.random() * 100 < table["rates"]["air"] else None
    if row and table["stance"]:
        for key in rng.sample(people, min(len(people), table["rates"]["air_people"], len(table["stance"]))):
            airs[key] = fit(row) + join + deck.draw("stance")
    return {key: plan_person(table, deck, rng, role=role, label=label, scale=scale, mature=mature, fit=fit,
                             species=pick_species(kinds, rng, role), air=airs.get(key), duty=(duty or {}).get(key, 0),
                             wild=extreme if key == chosen else None, job=(jobs or {}).get(key), work=work, calm=calm)
            for key, label, role in roles}


def trim(tables, table, plan, used=()):
    """`seeds` の表から、この人物に引かない句と軸を除いた写し。元の表は変えない。

    `used` は同じ町のほかの人物がもう持っている、性格に書かせる句（隠し事が町の中で重ならないように）。
    """
    got = dict(tables)
    body = plan.species is not None and not plan.species.get("human_look")
    look = []
    for axis, rows, chance in tables.get("look") or []:
        if body and not any(word in axis.lower() for word in ANY_BODY_AXES):
            continue
        if plan.no_young:
            rows = [r for r in rows if not YOUNG.search(r)]
        if rows:
            look.append((axis, rows, chance))
    got["look"] = look
    drops = set(plan.drops)
    unfit = set()                               # この人物に引かない句
    if plan.wild:
        # ほかの性格や悩みが混ざると、極端さが薄まる
        drops |= table["not_with_wild"] | table["to_personality"] | {a for a, _r, _c in tables.get("personality") or []}
    if plan.work:
        drops |= table["not_with_work"]         # 相手への接し方と食い違う
    if plan.twisted or plan.truth or plan.duty or plan.wild:
        unfit |= table["not_with_twist"]
    if plan.duty:
        unfit |= table["not_with_duty"]
    if plan.twisted or plan.truth or (plan.species and plan.species.get("gentle")):
        drops |= table["to_personality"]        # 隠し事はもう持っている。穏やかだと決まっている種類にも付けない
    for section in ("personality", "description"):
        kept = []
        for axis, rows, chance in tables.get(section) or []:
            if axis in drops:
                continue
            rows = [r for r in rows if r not in unfit]
            if axis in table["to_personality"]:
                rows = [r for r in rows if r not in used]
            if rows:
                kept.append((axis, rows, chance))
        got[section] = kept
    return got


# ================================================================== 返答の後

def field(node, name, default=None):
    """返答（pydantic の実体か辞書）の項目。"""
    if isinstance(node, dict):
        return node.get(name, default)
    return getattr(node, name, default)


def put(node, name, value):
    if isinstance(node, dict):
        node[name] = value
    else:
        setattr(node, name, value)


def facilities(node, depth=0):
    """`settlement_structure` から施設（`type` と `owner` を持つ節）を出てくる順に拾う。"""
    if depth > 8 or node is None or isinstance(node, (str, int, float, bool)):
        return
    if isinstance(node, (list, tuple)):
        for item in node:
            yield from facilities(item, depth + 1)
        return
    if isinstance(field(node, "type"), str) and field(node, "owner") is not None:
        yield field(node, "type"), field(node, "owner")
        return
    names = node if isinstance(node, dict) else (getattr(type(node), "model_fields", None) or getattr(node, "__dict__", {}))
    for name in list(names):
        yield from facilities(field(node, name), depth + 1)


def is_person(node):
    return isinstance(field(node, "personality"), str) and isinstance(field(node, "description"), str)


def town_people(result, required, underworld=True):
    """町の返答の人物を、プロンプトで名指しした鍵に対応付ける。`[(鍵, 人物), ...]`。

    `required` は必須施設の種別。それ以外の施設は出てくる順に `other1`・`other2`…。
    `underworld` なら裏の事務所の最初の主は `underworld`。同じ種別の2つ目と、名指ししていない人物の鍵は None。
    `residents` は入れない。ゲームがワールドに入れないので、句や因縁を付けても町に現れない（GAME.md §2.9）。
    """
    rows, seen, others = [], set(), 0
    for kind, owner in facilities(field(result, "settlement_structure")):
        if not is_person(owner):
            continue
        if kind in required:
            key = kind if kind not in seen else None
        elif underworld and kind == "underworld_office":
            key = "underworld" if kind not in seen else None
        else:
            others += 1
            key = "other{}".format(others)
        seen.add(kind)
        rows.append((key, owner))
    people = field(result, "adventurers")
    for index, person in enumerate(people if isinstance(people, (list, tuple)) else (), start=1):
        if is_person(person):
            rows.append(("adventurer{}".format(index), person))
    return rows


def _parts(text):
    """重なりを数える単位。日本語や中国語は2文字ずつ、字を空ける言語は4字以上の語の頭5字。"""
    text = text or ""
    if re.search(r"[\u3040-\u30ff\u3400-\u9fff]", text):
        body = re.sub(r"[\s。、「」『』（）()・,.:;!?！？…]", "", text)
        return {body[i:i + 2] for i in range(len(body) - 1)}
    return {word[:5] for word in re.findall(r"\w{4,}", text.lower())}


def cover(phrase, text):
    """`phrase` のうち `text` に出てくる割合（0〜1）。"""
    want = _parts(phrase)
    return len(want & _parts(text)) / float(len(want)) if want else 1.0


def close(text, lang):
    """文を句点で閉じる。"""
    text = (text or "").rstrip()
    if not text or text[-1] in "。.!?！？」』":
        return text
    return text + ("." if lang not in ("ja", "zh-Hant", "zh") else "。")


def add(person, name, phrase, lang):
    body = close(field(person, name), lang)
    gap = "" if lang in ("ja", "zh-Hant", "zh") or not body else " "
    put(person, name, body + gap + close(phrase, lang))


def not_now(before, word, after):
    """紹介文の若い人を指す語が、いまのその人物のことではない（昔の話か、その人物の子どもの話）と分かるか。"""
    return any(a.search(before) and b.search(word) and c.search(after) for a, b, c in NOT_NOW)


def grow_up(person):
    """成人だけの種類の人物を、大人の種別と言い方に直す。直したか。

    プロンプトで成人と伝えても、十代の人物として書くモデルがある（VERIFICATION.md §3.178）。
    紹介文（`description`）の「少女の頃に」のような昔の話と、その人物の子どものことは直さない（`NOT_NOW`）。
    種別と外見はいまの姿の欄なので、全部直す。
    """
    changed = False
    for name in GROWN_UP_FIELDS:
        text = fixed = field(person, name)
        if not isinstance(text, str):
            continue
        for pattern, word in GROWN_UP:
            def swap(found, word=word):
                whole = found.string
                kept = name == "description" and not_now(whole[:found.start()], found.group(0), whole[found.end():])
                return found.group(0) if kept else word
            fixed = pattern.sub(swap, fixed)
        if fixed != text:
            put(person, name, fixed)
            changed = True
    return changed


def written_kind(person, kinds):
    """人物の文に、`kinds` のどれかの種類として書かれているか。

    人間は「人間嫌い」のように種類でない所にも出てくるので、「人間の女性」の形だけを見る。
    """
    texts = [str(field(person, part) or "") for part in ("name", "description", "personality", "look_description")]
    for kind in kinds:
        if PLAIN_HUMAN.search(kind):
            shape = re.compile(re.escape(kind) + r"(?:の(?:中年の|若い|老いた)?(?:男|女|老|少|若|青)| (?:man|woman|boy|girl)\b)", re.I)
            if any(shape.search(text) for text in texts):
                return True
        elif any(kind.lower() in text.lower() for text in texts):
            return True
    return False


def finish(people, plans, lang="ja", species_line=None, kinds=(), parts=None):
    """返答の人物に、欄に書かれていない句と、隠している本当のことを足す。`[(鍵, した事), ...]`（記録用）。

    別の人物に書かれていた句は書き足さない（同じ設定の人物が2人になる）。
    「人から見える様子」が別の人物に書かれていたら、本当のこともその人物に付ける。
    `species_line(名前)` は、割り当てた種類がどこにも書かれていない時に紹介文へ足す文を返す関数
    （種類を書き落とすモデルがある）。ふつうの人間には足さない。`kinds`（このワールドの種類の名前）のうち
    別の種類の人物として書かれている時も足さない（猫の獣人が「機械人形の一人」になる）。
    `parts` に辞書を渡すと、`{人物の順: {"head": 本当のことと口調を足す前の性格, "description": [句], "personality": [句]}}` を残す
    （1人ずつの書き直しに使う。`rewrite.py`）。句は、書かれていた人物の側に入る。
    ほかの人物の句が入った人物には `guest`、それが癖の強い人物（`Plan.odd`）の性格の句なら `hard` も真にする。
    """
    notes, late = [], []
    held = {id(person): {"description": [], "personality": [], "guest": False, "hard": False} for _key, person in people}
    for key, person in people:
        plan = plans.get(key)
        if plan is None:
            continue
        if plan.species and plan.species.get("adult") and grow_up(person):
            notes.append((key, "grown"))
        name = plan.species["name"] if plan.species else ""
        if name and species_line and not PLAIN_HUMAN.search(name) and not written_kind(person, [name] + list(kinds)):
            add(person, "description", species_line(name), lang)
            notes.append((key, "species"))
        owner_of_truth = owner_of_talk = person
        for name, phrases in (("description", plan.description), ("personality", plan.personality)):
            for index, phrase in enumerate(phrases):
                holder = person
                if cover(phrase, field(person, name)) < WRITTEN:
                    # 町の空気は何人もが持つ句なので、ほかの人物に在っても書き足す
                    elsewhere = [] if "air" in plan.kinds and name == "personality" else [
                        (cover(phrase, field(other, name)), n) for n, (_key, other) in enumerate(people)
                        if other is not person]
                    best = max(elsewhere, default=(0, 0))
                    if best[0] >= WRITTEN_ELSEWHERE:
                        holder = people[best[1]][1]
                        held[id(holder)]["guest"] = True
                        if name == "personality" and plan.odd:
                            held[id(holder)]["hard"] = True
                        notes.append((key, "moved"))
                    else:
                        add(person, name, phrase, lang)
                        notes.append((key, "added"))
                held[id(holder)][name].append(phrase)
                if name == "description" and index == 0:
                    owner_of_truth = holder         # 先頭は、本当のことと組になる「人から見える様子」
                if name == "personality" and index == 0:
                    owner_of_talk = holder
        if plan.talk:
            late.append((owner_of_talk, (TALK_FORMS.get(lang) or TALK_FORMS["en"]).format(plan.talk)))
            notes.append((key, "talk"))
        if plan.truth:
            late.append((owner_of_truth, plan.truth))
            notes.append((key, "truth"))
    if parts is not None:
        parts.update((index, dict(held[id(person)], head=field(person, "personality")))
                     for index, (_key, person) in enumerate(people))
    # 全員の句を書き終えてから足す。先に足すと、ほかの人物の句がその後ろに続くことがある
    for owner, text in late:
        add(owner, "personality", text, lang)
    return notes


# ================================================================== 因縁

def tie_people(npcs, ids, table, rng, count, *, fit=None, lang="ja", skip=()):
    """新しく書かれた住人 `ids` から2人ずつ選び、双方の性格に因縁を足す。`[(id, id, 句), ...]`。

    `npcs` は `{id: 人物}`（人物は返答の実体か辞書。`name`・`category`・`personality` を持つ）。4人に1組まで。
    `skip` の人物（平穏な来歴の人物）は選ばないが、組数を決める人数には数える。
    """
    fit = fit or (lambda value: value)
    ready = [cid for cid in ids if is_person(npcs.get(cid)) and isinstance(field(npcs[cid], "personality"), str)
             and isinstance(field(npcs[cid], "name"), str) and field(npcs[cid], "name")
             and not YOUNG_CATEGORY.search(str(field(npcs[cid], "category") or ""))]
    names = [field(npcs[cid], "name") for cid in ready]
    ready = [cid for cid in ready if names.count(field(npcs[cid], "name")) == 1]
    count = min(count, len(ready) // 4)
    ready = [cid for cid in ready if cid not in skip]
    rng.shuffle(ready)
    made = []
    deck = Deck(table, rng)
    for _ in range(min(count, len(ready) // 2)):
        row = deck.draw("tie")
        if not row:
            break
        one, other = ready.pop(), ready.pop()
        for me, you, phrase in zip((one, other), (other, one), fit(row["pair"])):
            add(npcs[me], "personality", phrase.replace("{o}", field(npcs[you], "name")), lang)
        made.append((one, other, row["pair"][0]))
    return made
