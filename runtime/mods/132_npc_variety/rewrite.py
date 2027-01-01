# -*- coding: utf-8 -*-
"""132_npc_variety の、町の人物の紹介と性格を1人ずつ書き直す部分。

町の返答は、施設と住人の全員を1回で書かせたもの。1人に使える文が短く、渡した句がほとんどそのまま並んだ
（性格は約60字。1人ずつ生成した人物は約150字。VERIFICATION.md §3.178）。
町のプロンプトの書き方を変えても、句の内容が落ちるか弱まるだけだったので、後から1人ずつ書き直す。

  いつ     人物の詳細（口調・能力・スキル）をゲームが作る直前。詳細のプロンプトは性格を読むので、先に直す
           一括生成     `npc` のタスク（`GameGenerationBackend.generate`）。書き込む先は、ゲームが保存する世界の辞書
           遊んでいる間   初めて話す時（`InstantaleApp.generate_npc_detail`）
  何から    今の紹介と性格と、その人物に付けた「必ず書く」句。町の返答が届いた時に控えておく（`People`）
  何を     紹介（`profile`）と性格（`personality`）だけ。名前と外見は立ち絵の元なので変えない

隠している本当のこと・因縁・極端な人物の口調は、返答の後に MOD が性格の末尾へ足した文なので、
書き直しには渡さず、書き直した文の末尾へ戻す（`split_tail`）。
住人の種類（人間以外）が書き直しで文から消えた時は、紹介の末尾に足す（VERIFICATION.md §3.178 の、町の返答と同じ扱い）。
生成に失敗した時と、使えない答えだった時は、元の文のまま。

控え:
  町の返答が届いた時点では、人物の番号も、どのワールドの町かも分からない（ワールドの生成中と一括生成では、
  遊んでいるワールドと違う）。まずメモリに持ち、世界の辞書にその人物が入ったのを見て
  `state/npc_variety/<世界名>.people.json` へ移す。
  人物とは文の似かたで結び付ける。`120_` が名前を付け直すと、文の中の名前も変わるため。
  詳細が作られた人物の控えは消す。詳細の生成が失敗した時は、文と控えを元に戻す（ゲームが後でやり直すため）。
"""

import importlib
import os
import re
import threading
import time

from instantale_modloader import frames, llm, state, ui

from . import twists, worldfit

SUFFIX = ".people.json"
MANAGER = "mod_npc_variety_person"
TIMEOUT = 60                 # ログに出す待ちの目安（打ち切らない。`llm.ask`）
TOKENS = 2000
TRIES = 2                    # 使えない答えの時に、同じ人物を聞く回数
SAME = 0.7                   # 控えと人物の文が、これ以上重なれば同じ人物
LOOSE_TRIES = 30             # ワールドの決まらない控えを、何回の書き出しまで持つか
LIMIT = {"ja": 500}          # 1つの欄の字数の上限（壊れた答えを採らないため）
OTHER_LIMIT = 1400

OFF, BULK, ALWAYS = "しない", "一括生成だけ", "いつも"

RUN_TARGET = "__main__:InstantaleApp.run_world_bulk_generation"
BULK_MODULE = "scripts.world_bulk_backend"
TASK_TARGET = BULK_MODULE + ":GameGenerationBackend.generate"
DETAIL_TARGET = "__main__:InstantaleApp.generate_npc_detail"
WRITE_TARGET = "save_world_json:write_obfuscated_json_file"
ARM_WAIT = 60                # 一括生成の最初のタスクまでに、フックが当たるのを待つ秒数の上限

#: 日本語の文に混ざってはいけない、ですます調と英単語。
POLITE = re.compile(r"(?:です|ます|ました|ません|でした)。")
LATIN = re.compile(r"[A-Za-z]{2,}")
#: 文の終わり。閉じ括弧まで含める。
END = re.compile(r"[。.!?！？]+[」』”\"’)）]*")

SYSTEM = """あなたはRPGの人物設定を書く。町の人物1人の description（紹介）と personality（性格）を書き直す。
【世界の概要】
{overview}

【決まり】
- 今の文は、決まった句を並べただけの硬い文になっている。句を写さず、つながった文章にする。personality では「必ず書く」の一つずつについて、どんな時に、誰に、何をするかまで書く。
- 「必ず書く」の内容は、強さを変えずに全部入れる。弱い言い方に替えない。優しい一面や良い理由を足して和らげない。
- 今の文にある事実（仕事・過去・ほかの人物との関係）は残す。「材料」のうち、今の文に無く、食い違わないものも使う。ほかの出来事・人名・隠し事は足さない。
- 「人物の扱い」があれば、必ず従う。扱いの言葉そのものは書かない。
- 髪・瞳・肌・体格・服・傷は、今の description に在っても書かない。外見は別の欄に在る。description には、仕事・来た道・町での暮らし方を書く。
- 人柄を褒める文や、まとめの文で終えない。最後の文も、具体の振る舞いか事実にする。
- 世界の概要にある人物の書き方の決まりを守る。
- 性的な内容に、子どもや未成年を関わらせない。
- description は2〜3文、personality は4〜5文。書く言葉は{language}。{style}
JSON だけを返す。"""
#: 文末の決まり。無い言語は足さない。
STYLE = {"ja": "文末は「〜する」「〜だ」「〜である」のような常体にし、「です」「ます」を使わない。"}
PERSON = "名前: {name}\n役目: {job}\n年齢と性別を見るための外見（書かない）: {look}\n今の description: {description}\n今の personality: {personality}\n"
MUST = "{field} に必ず書く: {phrases}\n"
HINTS = "材料: {phrases}\n"
TREAT = "人物の扱い: {how}\n"
CALM = "大きな不幸の無い人物。世界が暗くても、過去・考え方・人への接し方に、不幸・歪み・諦め・後ろ暗さを足さない。"
HARD = "身勝手さ・冷たさ・危うさの理由や言い訳を書かない。つらい過去・社会のせい・誰かのため、のような同情を誘う説明を足さない。自分をおかしいと思っている様子も書かない。"
#: 施設の種類（人物の `job`）の呼び方。無い値はそのまま渡す。
JOBS = {"inn": "宿の主", "guild": "ギルドの長", "administrative_office": "役所の長", "medical_facility": "医療施設の主",
        "general_store": "雑貨屋の主", "blacksmith": "鍛冶屋の主", "specialty_shop": "専門店の主", "underworld_office": "裏の事務所の主",
        "training_facility": "訓練場の主", "slave_market": "奴隷市場の主", "colosseum": "闘技場の主", "free": "この町だけの施設の主",
        "adventure": "冒険者"}


def same(one, other):
    """2つの文の重なり（0〜1）。長い方に対する割合。"""
    return overlap(twists._parts(one), twists._parts(other))


def overlap(a, b):
    """`same` の、文を分けた後の計算。何人も突き合わせるときは、文を1度ずつ分けてからこちらを呼ぶ。"""
    return len(a & b) / float(max(len(a), len(b))) if a and b else 0.0


def text_of(profile, personality):
    return "{}\n{}".format(profile or "", personality or "")


def split_tail(text, tail):
    """性格を `(書き直す部分, 末尾に足してあった文)` に分ける。分けられなければ None。

    足した文の中の名前は、後から `120_` に付け直されていることがある。
    控えの文と同じでなければ、文の数で末尾を切り出して、似ているかを見る。
    """
    if not tail:
        return text, ""
    if text.endswith(tail):
        return text[:-len(tail)].rstrip(), tail
    ends = [found.end() for found in END.finditer(text)]
    count = len(END.findall(tail))
    if count and len(ends) > count:
        cut = ends[-count - 1]
        if same(text[cut:], tail) >= 0.5:
            return text[:cut].rstrip(), text[cut:].strip()
    return None


def draft(person, plan, part, lang, species_line=None):
    """町の返答の人物1人の控え。`part` は `twists.finish` が残した、末尾へ文を足す前の様子。

    `species_line(名前)` は、住人の種類が文から消えた時に紹介へ足す文を返す関数。
    ほかの人物の句が入った人物は、自分の抽選が平穏でも平穏としては扱わない。
    """
    full = twists.field(person, "personality") or ""
    head = twists.close(part["head"], lang)
    tail = full[len(head):].strip() if full.startswith(head) else ""
    profile = twists.field(person, "description") or ""
    name = plan.species["name"] if plan and plan.species else ""
    named = name and species_line and not twists.PLAIN_HUMAN.search(name) and name.lower() in text_of(profile, full).lower()
    return {"lang": lang, "profile": profile, "personality": full, "tail": tail,
            "species": [name, species_line(name)] if named else [],
            "description_must": list(part["description"]), "personality_must": list(part["personality"]),
            "hints": list(plan.hints) if plan else [], "calm": bool(plan and plan.calm and not part["guest"]),
            "hard": bool((plan and plan.odd) or part["hard"]),
            "adult": bool(plan and plan.species and plan.species.get("adult"))}


def messages(record, person, head, overview):
    """書き直しの頼み。`person` は `name`・`job`・`look`・`profile` を持つ辞書。"""
    lang = record["lang"]
    join = lambda rows: "。".join(row.rstrip("。.") for row in rows) + "。"       # noqa: E731
    user = PERSON.format(name=person["name"], job=JOBS.get(person["job"], person["job"]), look=person["look"],
                         description=person["profile"], personality=head)
    for field in ("description", "personality"):
        if record[field + "_must"]:
            user += MUST.format(field=field, phrases=join(record[field + "_must"]))
    if record.get("hints"):
        user += HINTS.format(phrases=join(record["hints"]))
    how = (CALM if record["calm"] else "") + (HARD if record["hard"] else "")
    if how:
        user += TREAT.format(how=how)
    system = SYSTEM.replace("{language}", llm.language_name(lang)).replace("{style}", STYLE.get(lang, "")).replace(
        "{overview}", worldfit.open_part(overview))
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _texts(value):
    """控えに入っている文と句を1つに繋ぐ。辞書の鍵（`description_must` など）は入れない。"""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        value = list(value.values())
    return " ".join(map(_texts, value)) if isinstance(value, (list, tuple)) else ""


def read_answer(data, record, head, known=""):
    """答え → `(紹介, 性格)`。使えなければ None。短くなりすぎ・長すぎ・指示の語の写りは採らない。

    `known` は、頼みに載せた文（世界の概要・名前・外見）。そこに在る英単語は、日本語の答えに在ってもよい。
    """
    if not isinstance(data, dict):
        return None
    lang, got = record["lang"], []
    gap = "" if lang in ("ja", "zh-Hant", "zh") else " "
    for name, before in (("description", record["profile"]), ("personality", head)):
        text = data.get(name)
        if not isinstance(text, str):
            return None
        text = twists.close(gap.join(row.strip() for row in text.splitlines() if row.strip()), lang)
        # 紹介は外見を外すので短くなってよい
        if len(text) < max(15, 0.6 * len(before) if name == "personality" else 0) or len(text) > LIMIT.get(lang, OTHER_LIMIT):
            return None
        # 日本語の文では欄の名前が在るだけで写り（仮名や漢字に接していても）。英語では普通の語なので、見出しの形だけを見る
        field_name = r"description|personality" if lang == "ja" else r"\b(?:description|personality)\b\s*[:：]"
        if re.search(r"必ず書く|人物の扱い|[{}=]|" + field_name, text):
            return None
        if lang == "ja" and (POLITE.search(text)
                             or set(LATIN.findall(text)) - set(LATIN.findall(" ".join((before, _texts(record), known))))):
            return None                         # 文末の混ざった文と、英単語の混ざった文（ローカルのモデルが稀に書く）
        got.append(text)
    if record["adult"]:
        person = {"description": got[0], "personality": got[1]}
        twists.grow_up(person)
        got = [person["description"], person["personality"]]
    species = record.get("species")
    if species and species[0].lower() not in text_of(*got).lower():
        person = {"description": got[0]}
        twists.add(person, "description", species[1], lang)
        got[0] = person["description"]
    return tuple(got)


class People(object):
    """町の返答で生まれた人物の控え。`store` はプロセスに1つの入れ物（注入し直しをまたぐ）。"""

    def __init__(self, ctx, store, write):
        self.ctx, self.store, self.write = ctx, store, write
        self.lock = store["lock"]
        store.setdefault("loose", [])
        store["people"] = (store.get("people") or state.WorldStore(
            ctx, worldfit.STATE_DIRNAME, suffix=SUFFIX, write=write)).rebind(ctx, write)

    def remember(self, records):
        """1つの町の返答の控え。ワールドが決まるまでメモリに持つ。"""
        if records:
            with self.lock:
                self.store["loose"].append({"left": LOOSE_TRIES, "records": records})

    def adopt(self, world):
        """ワールドの決まらない控えのうち、`world`（世界かセーブの辞書）に入った人物の分をファイルへ移す。

        同じ町の誰かが見つかれば、見つからない人物の控えは捨てる（ゲームがワールドに入れなかった人物）。
        """
        if not self.store["loose"] or not isinstance(world, dict):
            return
        npcs, key = world.get("npcs"), state.world_key_of_dict(world)
        if not isinstance(npcs, dict) or not key:
            return
        with self.lock:
            people = [twists._parts(text_of(npc.get("profile"), npc.get("personality")))
                      for npc in list(npcs.values()) if isinstance(npc, dict)]
            for batch in list(self.store["loose"]):
                drafts = [(record, twists._parts(text_of(record["profile"], record["personality"]))) for record in batch["records"]]
                found = [record for record, parts in drafts if any(overlap(parts, person) >= SAME for person in people)]
                batch["left"] -= 1
                if found or batch["left"] <= 0:
                    self.store["loose"].remove(batch)
                if found:
                    bucket = self.store["people"].load(key)
                    bucket["people"] = (bucket.get("people") or []) + found
                    self.store["people"].save(key)

    def take(self, key, profile, personality):
        """この文の人物の控えを取り出して消す。無ければ None。"""
        text = text_of(profile, personality)
        with self.lock:
            rows = self.store["people"].load(key).get("people") or []
            best = max(((same(text_of(row["profile"], row["personality"]), text), index) for index, row in enumerate(rows)),
                       default=(0, 0))
            if best[0] < SAME:
                return None
            record = rows.pop(best[1])
            if rows:
                self.store["people"].save(key)
            else:
                self._drop(key)
            return record

    def put_back(self, key, record):
        """取り出した控えを戻す。"""
        with self.lock:
            bucket = self.store["people"].load(key)
            bucket["people"] = (bucket.get("people") or []) + [record]
            self.store["people"].save(key)

    def _drop(self, key):
        """空になった控えはファイルごと消す。"""
        try:
            os.remove(self.store["people"].path(key))
        except FileNotFoundError:
            pass
        except OSError:
            self.store["people"].save(key)


def install(ctx, store, mode, write, ages=None):
    """フックを当てる。`mode()` は設定の今の値。戻り値は `People`。

    `ages`（`ages.Ages`）の `after_detail` は人物の詳細が作られた直後、`settle` は世界の辞書を保存する直前に呼ぶ。
    """
    people = People(ctx, store, write)
    owner = getattr(ctx, "mod_name", None) or "132_npc_variety"

    def rewrite(record, person, overview):
        """`(紹介, 性格)`。書き直せなければ None。"""
        parts = split_tail(person["personality"], record["tail"])
        if parts is None or not parts[0]:
            write("[PERSON] {} | 足した文を見分けられないので、元の文のまま".format(person["name"]))
            return None
        head, tail = parts
        shape = llm.create_structure(ctx, "NpcVarietyPerson", {"description": (str, ...), "personality": (str, ...)},
                                     label="npc variety")
        if not shape:
            return None
        known = " ".join((worldfit.open_part(overview), person["name"], person["look"]))
        started = time.monotonic()
        for _ in range(TRIES):
            got = read_answer(llm.ask(ctx, MANAGER, messages(record, person, head, overview), timeout=TIMEOUT,
                                      structure=shape, max_tokens=TOKENS, label="npc variety"), record, head, known)
            if got is not None:
                break
        else:
            write("[PERSON] {} | 使える答えが無いので、元の文のまま".format(person["name"]))
            return None
        made = {"personality": got[1]}
        if tail:
            twists.add(made, "personality", tail, record["lang"])
        write("[PERSON] {} | 性格 {} → {} 字 ({:.1f}s)".format(
            person["name"], len(person["personality"]), len(made["personality"]), time.monotonic() - started))
        return got[0], made["personality"]

    def person_of(npc):
        """世界かセーブの辞書の人物1人 → 書き直しに渡す辞書。文が無ければ None。"""
        if not isinstance(npc, dict) or not all(isinstance(npc.get(k), str) and npc[k] for k in ("profile", "personality")):
            return None
        return {"name": str(npc.get("name") or ""), "job": str(npc.get("job") or npc.get("category") or ""),
                "look": str(npc.get("look_description") or ""), "profile": npc["profile"], "personality": npc["personality"]}

    def undo_for(key, record, holders):
        """詳細の生成が失敗した時に、`holders`（人物の辞書か実体）の文と控えを元に戻す関数。"""
        texts = [(holder, frames.field(holder, "profile"), frames.field(holder, "personality")) for holder in holders]

        def undo():
            try:
                for holder, profile, personality in texts:
                    frames.set_field(holder, "profile", profile)
                    frames.set_field(holder, "personality", personality)
                people.put_back(key, record)
            except Exception:
                ctx.log_exc("npc variety: could not put back the draft of a resident")
        return undo

    def settle_ages(world):
        if ages is None:
            return
        try:
            ages.settle(world)
        except Exception:
            ctx.log_exc("npc variety: could not set the ages of the new residents")

    # ------------------------------------------------------------ 一括生成
    def armed():
        return owner in ((ctx.patches() or {}).get(TASK_TARGET) or [])

    @ctx.wrap(RUN_TARGET, required=False, safe=True)
    def run_world_bulk_generation(orig, self, *args, **kwargs):
        """最初のタスクの前に、タスクのフックが当たるのを待つ。

        一括生成のモジュールは開始の後に読み込まれ、ローダの当て直しより先に人物のタスクが走り出す。
        先に読み込ませて、当たってから本体へ渡す。
        """
        try:
            stop = frames.arg(args, kwargs, "stop_event", 1)
            if mode() != OFF and not armed() and threading.current_thread() is not threading.main_thread():
                importlib.import_module(BULK_MODULE)
                started = time.monotonic()
                while not armed() and time.monotonic() - started < ARM_WAIT and not (stop is not None and stop.is_set()):
                    time.sleep(0.1)
                write("[PERSON] 一括生成: フックが当たるまで {:.1f} 秒{}".format(
                    time.monotonic() - started, "" if armed() else "（当たらなかった。このまま始める）"))
        except Exception:
            ctx.log_exc("npc variety: could not prepare the bulk generation")
        return orig(self, *args, **kwargs)

    @ctx.wrap(TASK_TARGET, required=False, safe=True)
    def generate(orig, self, *args, **kwargs):
        world, undo = frames.arg(args, kwargs, "world", 1), []
        try:
            task = frames.arg(args, kwargs, "task", 0)
            if frames.attr(task, "kind", None) == "npc":
                before_bulk(world, str(frames.attr(task, "ids", ())[0]), undo)
        except Exception:
            ctx.log_exc("npc variety: could not rewrite a resident in the bulk generation; leaving the text as it is")
        try:
            made = orig(self, *args, **kwargs)
        except BaseException:
            for step in undo:
                step()
            raise
        # 失敗したタスクの町はワールドに残らない。例外のときは移さず、控えはメモリの中で回数切れになる
        try:
            settle_ages(world)
            people.adopt(world)
        except Exception:
            ctx.log_exc("npc variety: could not keep the drafts of a town")
        return made

    def before_bulk(world, npc_id, undo):
        npc = world["npcs"].get(npc_id)
        person, key = person_of(npc), state.world_key_of_dict(world)
        if person is None or not key:
            return
        record = people.take(key, person["profile"], person["personality"])
        if record is None:
            return
        undo.append(undo_for(key, record, [npc]))
        if mode() == OFF:
            return
        got = rewrite(record, person, str((world.get("world_data") or {}).get("overview") or ""))
        if got:
            npc["profile"], npc["personality"] = got

    # ------------------------------------------------------------ 遊んでいる間
    @ctx.wrap(WRITE_TARGET, required=False, safe=True)
    def write_obfuscated_json_file(orig, *args, **kwargs):
        settle_ages(frames.arg(args, kwargs, "data", 1))
        if store["loose"]:
            try:
                people.adopt(frames.arg(args, kwargs, "data", 1))
            except Exception:
                ctx.log_exc("npc variety: could not keep the drafts of a town")
        return orig(*args, **kwargs)

    @ctx.wrap(DETAIL_TARGET, required=False, safe=True)
    def generate_npc_detail(orig, self, *args, **kwargs):
        undo = []
        try:
            before_talk(self, frames.arg(args, kwargs, "character_instance", 0), undo)
        except Exception:
            ctx.log_exc("npc variety: could not rewrite a resident before the first conversation; leaving the text as it is")
        try:
            made = orig(self, *args, **kwargs)
        except BaseException:
            for step in undo:
                step()
            raise
        if ages is not None:
            try:
                ages.after_detail(self, frames.arg(args, kwargs, "character_instance", 0))
            except Exception:
                ctx.log_exc("npc variety: could not set the age of a resident")
        return made

    def before_talk(app, character, undo):
        npc_id = str(frames.field(character, "id") or frames.field(character, "character_id") or "")
        sides = [side["npcs"].get(npc_id) for side in (getattr(app, "save_data_dict", None), getattr(app, "world_dict", None))
                 if isinstance(side, dict) and isinstance(side.get("npcs"), dict)]
        sides = [npc for npc in sides if person_of(npc) is not None]
        if not sides:
            return
        people.adopt(app.save_data_dict)
        person = person_of(sides[0])
        key = state.world_key(app)
        record = people.take(key, person["profile"], person["personality"])
        if record is None:
            return
        undo.append(undo_for(key, record, sides + [character]))
        # 控えは設定によらず取り出して消す。詳細が作られた人物は、もう書き直す機会が無い
        if mode() != ALWAYS or threading.current_thread() is threading.main_thread():
            return
        got = rewrite(record, person, ui.world_overview(app))
        if not got:
            return
        # ゲームはこの直後に、人物の詳細を世界とセーブの両方へ書く。紹介と性格も揃える
        before = text_of(person["profile"], person["personality"])
        for npc in sides:
            if same(text_of(npc["profile"], npc["personality"]), before) >= SAME:
                npc["profile"], npc["personality"] = got
        character.profile, character.personality = got

    return people
