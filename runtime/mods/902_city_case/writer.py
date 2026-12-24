# -*- coding: utf-8 -*-
"""事件の文を LLM に書かせる。ゲームのことも事件の論理も知らない。

ここが持つのは「どう頼んで、返ってきたものをどう検査するか」だけ。
誰が犯人か・どの供述が嘘か・どの話がどの供述を崩すかは一切知らないし、知る必要もない。

##### 何を任せて、何を任せないか

| | |
|---|---|
| コードが決める | 犯人・嘘をつく供述・施設の刻ごとの客の数・どの話がどの供述を崩すか・容疑者の特徴 |
| LLM が書く | 事件のあらまし、容疑者の人となり（名前・職・来歴・人柄・立ち絵の語）、供述と言い直しの言い回し、施設の主の話の言い回し |

論理を1つも渡していないので、LLM が何を返しても事件は壊れない。
最悪でも「文章が下手な事件」になるだけで、解けない事件や矛盾した事件にはならない。

##### リクエストは分ける

1回に書かせる項目が多いと、小さいモデルやローカルの LLM では後ろの項目ほど雑になり、
人数が欠け、別の人物の内容が混ざる。そこで次の単位に分ける。

| 回 | 書かせるもの | 関数 |
|---|---|---|
| 1 | あらましと容疑者の人となり | `build_people_prompt` / `read_people` |
| 人数ぶん | 容疑者1人の供述3本・言い直し3本・一言2つ | `build_voice_prompt` / `read_voice` |
| 1 | 施設の主と店の主の話 | `build_facts_prompt` / `read_facts` |

1人ぶんのリクエストにはその人物の指定しか載らないので、別の人物の内容が混ざらない。
指定は嘘をつく者も正直な者も同じ形にしてある（`lines.orders_for`）。

##### 届かなかったときは定型文のまま

LLM は遅いし、落ちるし、変なものを返す。
呼べなければ、返事が壊れていれば、検査に落ちれば、その1本は定型文（`patterns/talk.json` ほか）のまま残る。
"""

from instantale_modloader import llm

from . import lines

#: `send_request` に渡す名前。ゲームのマネージャ名と被らせない。
#: この名前で `output_data/<世界>/<主人公>/<名前>/` にログが残るので、何を頼んで何が返ったかは後から確認できる。
MANAGER_NAME = "mod_city_case_writer"

#: LLM が返す文字列の上限。必ず切る。
LIMITS = {"premise": 120, "name": 24, "job": 24, "profile": 120,
          "personality": 120, "look": 200, "say": 80, "back": 110, "line": 50, "fact": 80}

#: 名前に使えない文字（`110_fix_character_name_path` の対象）。
#: これが入ると立ち絵だけが無言で作られなくなるので、入口で弾く。
BAD_NAME_CHARS = set('"<>:|?*/\\')

SLOT_LABELS = {"place": "その晩どこに居たか", "tie": "被害に遭った者との関わり", "means": "手口に使われた品"}


def available():
    """この版で構造化の依頼を出せるか。出せないなら黙って使わない。

    送信モジュールを名指ししない（`llm.resolve_send`）。
    `llm_manager` の別名を先に見て、まだ生えていなければ読み込まれている送信モジュール側を走査する（GAME.md §2.12）。
    """
    send, _where = llm.resolve_send("send_request")
    return send is not None and llm.manager() is not None


# ---------------------------------------------------------------- 型
def people_structure(ctx):
    """回1の型。`Literal` は使わない（空の `Literal[]` は pydantic が拒否してゲームごと落ちる）。"""
    import typing

    person = llm.create_structure(ctx, "CityCasePerson", {
        "name": (str, ...), "job": (str, ...), "profile": (str, ...),
        "personality": (str, ...), "look": (str, ...)}, label="city case")
    if person is None:
        return None
    return llm.create_structure(ctx, "CityCasePeople", {
        "premise": (str, ...), "people": (typing.List[person], ...)}, label="city case")


def voice_structure(ctx):
    """容疑者1人ぶんの型。項目は全員同じ。"""
    fields = {}
    for slot in lines.SLOTS:
        fields[slot] = (str, ...)
        fields[slot + "_back"] = (str, ...)
    fields["miss"] = (str, ...)
    fields["confession"] = (str, ...)
    return llm.create_structure(ctx, "CityCaseVoice", fields, label="city case")


def fact_key(index):
    """主の話の `index` 件目（0 始まり）の項目名。"""
    return "fact_{}".format(index + 1)


def facts_structure(ctx, count):
    """施設の主と店の主の話の型。1件に1項目（`fact_1` から）。

    文字列の並びで受けると、件数が指定と違って返ることがあり、何件目がどの話かが分からなくなる。
    """
    return llm.create_structure(ctx, "CityCaseFacts{}".format(count),
                                {fact_key(index): (str, ...) for index in range(count)},
                                label="city case")


# ---------------------------------------------------------------- 回1: 人となり
def _place_lines(world, area, place):
    place = place or {}
    out = ["【世界】{}".format(world or "名も無き世界")]
    if place.get("world_notes"):
        out.append("　{}".format(place["world_notes"]))
    out.append("【町】{}".format(area or "名も無き町"))
    if place.get("area_notes"):
        out.append("　{}".format(place["area_notes"]))
    if place.get("facilities"):
        out.append("【この町に実在する場所】")
        for name, kind, owner in place["facilities"]:
            out.append("　・{}{}{}".format(name, "（{}）".format(kind) if kind else "",
                                           "　主: {}".format(owner) if owner else ""))
        out.append("　**話に出す場所は、この中から選ぶこと。**新しい場所を作らないでください。")
    if place.get("residents"):
        out.append("【この町に既に居る人物】{}".format("、".join(place["residents"])))
        out.append("　**この人たちと同じ名前を付けないでください。**")
    return out


def build_people_prompt(world, area, people, incident=None, place=None):
    """回1のプロンプト。見た目の指定だけを渡す。

    `people` は `[{"words": "黒髪・大柄・女", "detail": [("髪", "黒髪の"), ("体格", "大柄な")]}]`。
    誰が犯人かも、供述の中身も渡さない。
    """
    count = len(people)
    out = ["あなたはテーブルトークRPGの進行役です。",
           "ある町で起きた事件について、あらましと登場人物だけを作ってください。", ""]
    out += _place_lines(world, area, place)
    out += ["",
            "■ 事件のあらまし（premise）",
            "【何が起きているか】{}".format((incident or {}).get("brief") or "町で盗みが続いている"),
            "これを1文（{}文字以内）で書いてください。".format(LIMITS["premise"]),
            "何が狙われたかを具体的に。**犯人が誰かは書かないこと。**"]
    targets = [t for t in ((incident or {}).get("targets") or []) if t]
    if targets:
        out.append("狙われたものの例（そのまま使わなくてよい）: {}".format("、".join(targets)))
    out += ["",
            "■ 容疑者 {}人（people）".format(count),
            "この町に居そうな人物を{}人。**指定した見た目に必ず合わせること。**".format(count),
            "全員が「怪しい」わけではなく、その晩その辺りに居ただけの町の人です。",
            "**誰が犯人かは決めないでください。**特定の1人を怪しく書かないこと。",
            "**事件のあった晩にどこに居たか・何をしていたかは書かないこと**（別に決めてあります）。ふだんの暮らしぶりだけを書く。", ""]
    for index, person in enumerate(people, 1):
        detail = "／".join("{}は{}".format(label, word) for label, word in person.get("detail") or [])
        out.append("  {}人目: {}{}".format(index, person.get("words", ""),
                                           "（{}）".format(detail) if detail else ""))
    out += ["",
            "各人について次を書いてください:",
            "  name … 日本語の名前。{}文字以内。**記号を入れない**（\" < > : | ? * / \\ は使用禁止）".format(
                LIMITS["name"]),
            "  job … 生業を短く（{}文字以内）".format(LIMITS["job"]),
            "  profile … どういう人物か（{}文字以内）".format(LIMITS["profile"]),
            "  personality … 人柄と喋り方（{}文字以内）".format(LIMITS["personality"]),
            "  look … 立ち絵生成用の英語のタグ列（{}文字以内）。上で指定した見た目を必ず含めること".format(
                LIMITS["look"])]
    return "\n".join(out)


def _text(value, limit):
    if not isinstance(value, str):
        return None
    got = " ".join(value.split())
    return got[:limit] if got else None


def as_dict(raw, write=None):
    got = llm.as_dict(raw)
    if got is None and write:
        write("    writer: cannot read a {}".format(type(raw).__name__))
    return got


def read_people(payload, count, write=None):
    """人物の並びを取り出して検査する。1人でも欠けたら全部捨てる。

    人数が足りない事件は組めないし、一部だけ下地で埋めると「この人だけ文体が違う」という綻びになる。
    """
    if not isinstance(payload, dict):
        return None
    rows = payload.get("people")
    if not isinstance(rows, list) or len(rows) < count:
        if write:
            write("    writer: wanted {} people, got {}".format(
                count, len(rows) if isinstance(rows, list) else "none"))
        return None
    out, seen = [], set()
    for row in rows[:count]:
        row = as_dict(row) or {}
        person = {}
        for key in ("name", "job", "profile", "personality", "look"):
            got = _text(row.get(key), LIMITS[key])
            if got is None:
                if write:
                    write("    writer: a person is missing {!r}".format(key))
                return None
            person[key] = got
        if set(person["name"]) & BAD_NAME_CHARS:
            if write:
                write("    writer: name {!r} has characters that break the portrait path".format(
                    person["name"]))
            return None
        if person["name"] in seen:
            if write:
                write("    writer: duplicate name {!r}".format(person["name"]))
            return None
        seen.add(person["name"])
        out.append(person)
    return out


def read_premise(payload):
    if not isinstance(payload, dict):
        return None
    return _text(payload.get("premise"), LIMITS["premise"])


# ---------------------------------------------------------------- 人数ぶん: 供述と言い直し
def _rule_lines(order, indent="      "):
    out = []
    if order.get("must"):
        out.append("{}次の語を必ずそのまま入れること: {}".format(indent, "／".join(order["must"])))
    if order.get("any"):
        out.append("{}次のどれかの語を必ず入れること: {}".format(indent, "／".join(order["any"])))
    if order.get("also"):
        out.append("{}次のどれかの語も必ず入れること: {}".format(indent, "／".join(order["also"])))
    if order.get("counts"):
        # 刻ごとの人数は、検査（`lines.counts_wrong`）が刻の語の順と、その間の人数の語を見る
        out.append("{}次の語をこの順に必ず入れ、それぞれの人数を変えないこと: {}".format(
            indent, "／".join(order["counts"]["bands"])))
    if order.get("avoid"):
        out.append("{}**次の語には触れないこと: {}**".format(indent, "／".join(order["avoid"])))
    return out


def build_voice_prompt(person, orders, crime="", victim="", item=""):
    """容疑者1人ぶんのプロンプト。その人物の指定だけを載せる。

    `person` は `{"name", "job", "profile", "personality"}`、`orders` は `lines.orders_for` の戻り値。
    """
    out = ["あなたはテーブルトークRPGの進行役です。",
           "町で起きた{}について、ある人物が問われて答える台詞を書いてください。".format(crime or "事件"),
           "",
           "【人物】{}（{}）".format(person.get("name", ""), person.get("job", "")),
           "　{}".format(person.get("profile", "")),
           "　人柄と喋り方: {}".format(person.get("personality", "")),
           "【被害に遭った者】{}".format(victim),
           "【手口に使われた品】{}".format(item),
           "",
           "この人物の口調で、次の8つを1つずつ書いてください。",
           "**中身は指定のとおりにし、事実を足したり変えたりしないこと。**言い回しだけをこの人物らしくする。",
           "8つとも同じ人物が喋る。言い直しと一言も、答える台詞と同じ一人称・同じ語尾にそろえる（中身の文の語尾をそのまま写さない）。",
           "口癖や決まった言い出しは、8つのうち1つにだけ使う。人柄の説明に在る語を、台詞ごとに繰り返さない。",
           "台詞だけを書き、かぎ括弧や名前は付けない。", ""]
    for slot in lines.SLOTS:
        order = orders[slot]
        out.append("■ {} … 「{}」について答える台詞（{}文字以内）".format(
            slot, SLOT_LABELS[slot], LIMITS["say"]))
        out.append("      中身: {}".format(order["say"]["mean"]))
        out += _rule_lines(order["say"])
        out.append("■ {}_back … 上の答えが食い違っていると突きつけられたときの言い直し（{}文字以内）".format(
            slot, LIMITS["back"]))
        out.append("      中身: {}".format(order["back"]["mean"]))
        out += _rule_lines(order["back"])
    out += ["■ miss … 的外れなことを突きつけられたときの一言（{}文字以内）".format(LIMITS["line"]),
            "■ confession … もし{}が自分の仕業だと認めるとしたら言う一言。ほかの罪のことは言わない（{}文字以内）".format(
                crime or "この事件", LIMITS["line"]),
            "", "ここに無い人物の名前は出さないでください。"]
    return "\n".join(out)


def read_voice(payload, orders, write=None, who=""):
    """容疑者1人ぶんの返事を検査する。戻り値は `{項目: 文}` で、落ちた項目は入らない。"""
    if not isinstance(payload, dict):
        return {}
    out = {}
    for slot in lines.SLOTS:
        for key, part, limit in ((slot, "say", LIMITS["say"]), (slot + "_back", "back", LIMITS["back"])):
            got = _text(payload.get(key), limit)
            why = lines.accept(got, orders[slot][part])
            if why is None:
                out[key] = got
            elif write:
                write("    writer: {} {} dropped ({}): {!r}".format(who, key, why, got))
    for key in ("miss", "confession"):
        got = _text(payload.get(key), LIMITS["line"])
        why = lines.accept(got, {"avoid": orders[lines.SLOTS[0]]["say"].get("avoid")})
        if why is None:
            out[key] = got
        elif write:
            write("    writer: {} {} dropped ({}): {!r}".format(who, key, why, got))
    return out


# ---------------------------------------------------------------- 施設の主と店の主の話
def build_facts_prompt(orders, crime=""):
    """施設の主と店の主の話のプロンプト。`orders` は `lines.fact_orders` の戻り値。"""
    out = ["あなたはテーブルトークRPGの進行役です。",
           "町で起きた{}のあった頃について、町の人が問われて答える台詞を書いてください。".format(crime or "事件"),
           "",
           "次の{}件を、1つずつ（各{}文字以内）書いてください。".format(
               len(orders), LIMITS["fact"]),
           "**中身は指定のとおりにし、事実を足したり変えたりしないこと。**",
           "誰が怪しいかは言わせない。人の名前は出さない。台詞だけを書き、かぎ括弧は付けない。", ""]
    for index, order in enumerate(orders, 1):
        out.append("■ {} … {}が語る。中身: {}".format(fact_key(index - 1), order.get("speaker") or "町の人",
                                                  order["mean"]))
        out += _rule_lines(order, indent="        ")
    return "\n".join(out)


def read_facts(payload, orders, write=None):
    """話の言い回しを取り出す。戻り値は `{話の id: 文}` で、落ちたものは入らない。"""
    if not isinstance(payload, dict):
        return {}
    out = {}
    for index, order in enumerate(orders):
        got = _text(payload.get(fact_key(index)), LIMITS["fact"])
        why = lines.accept(got, order)
        if why is None:
            out[order["id"]] = got
        elif write:
            write("    writer: fact {} dropped ({}): {!r}".format(order["id"], why, got))
    return out


# ---------------------------------------------------------------- 送る
def as_messages(message):
    """プロンプトを `send_request` が受け取れる形にする。リストで渡す。

    ゲーム側は `自前のリスト + messages` をしているので、文字列を渡すとゲームが内部で立てた別スレッドで
    `TypeError` になり、呼んだ側には戻らない（`send_request` が永久に返らない形で現れる）。
    """
    if isinstance(message, (list, tuple)):
        return list(message)
    return [{"role": "user", "content": message}]


def ask(ctx, message, structure, timeout=None, write=None):
    """LLM を呼ぶ。落ちても呼び出し側には None しか返さない。

    呼び方（プロバイダを名指ししない・`timeout` を必ず渡す・返却を辞書に均す）はローダ（`llm.ask`）。
    `timeout` を渡しても返ってこない場合は面倒を見ない。呼び出し側がその備えを別に持つこと。
    """
    payload = llm.ask(ctx, MANAGER_NAME, as_messages(message), timeout=timeout,
                      structure=structure, label="city case", write=write)
    if payload is None and write:
        write("    writer: no readable payload came back")
    return payload
