# -*- coding: utf-8 -*-
"""132_npc_variety の句の表を、ワールドに合わせて作り直す。

同梱の句はどのワールドでも通じる言い方で書いてあり、そのワールドの暮らしや住人の種類までは表せない。
町の人物に句を付けると、世界の概要から自然に出ていた特有の住人（人形・機械・獣人など）が
ほとんど出なくなることも測っている（VERIFICATION.md §3.178）。
そこでワールドごとに1度だけ、世界の概要を LLM に渡して2つのことを聞き、`state/npc_variety/<世界名>.json` に残す。

  住人の種類   町に普通に居る住人の種類と割合。町のプロンプトで人物ごとに割り当てる。1回の呼び出し。
               初めて町を作る時に、答えを `KINDS_WAIT` 秒まで待つ（待つのはゲームの裏のスレッドだけ）
  句           元の句を1つずつ書き直したもの。軸ごとに1回、裏で順に呼び出す。
               出来ていない軸と、書き直せなかった句は元の句のまま

`{元の句: 作り直した句}` の形で持つので、表の側（付く割合・`drops`・`not_for`）はそのまま効く。
作り直すのは同梱の表の句だけ。手元の表に書き足した句は、書いたとおりに使う。
世界の概要が変わったら作り直す。

ワールドは概要の文で見分ける。ワールドを作っている間と一括生成では、`app.world` が別のワールドを指すことがあるため。
世界名が分からない間はメモリに持ち、その概要のワールドを開いた時に書き出す。

内容の指示:
  句の内容に自主規制は入れない。どういう題材を扱うかはワールドの概要と、選んだモデルが決める。
  ただし性的な内容に未成年は関わらせない。指示の1行と、`mature`（性的な題材を扱うワールド）と
  種類ごとの `adult` で、子どもや十代に見える句を引かせない（`twists.YOUNG`）。
"""

import hashlib
import json
import re
import threading
import typing

from instantale_modloader import jobs, llm, state, ui

STATE_DIRNAME = "npc_variety"
MANAGER_KINDS = "mod_npc_variety_kinds"
MANAGER_ROWS = "mod_npc_variety_rows"
MANAGERS = (MANAGER_KINDS, MANAGER_ROWS)

KINDS_WAIT = 45              # 町を作る前に、住人の種類の答えを待つ秒数の上限
KINDS_TIMEOUT = 90           # ログに出す待ちの目安（打ち切らない。`llm.ask`）
ROWS_TIMEOUT = 180
KINDS_TOKENS = 3000
ROWS_TOKENS = 9000
MAX_KINDS = 6
ENOUGH_PEOPLE = 20           # 種類の割合を実際の人数に合わせる、ワールドの人物の数の下限
MAX_SAMPLES = 24             # 住人の種類を聞く時に見せる、いま居る人物の人数
MAX_TRIES = 2                # 1つの軸の失敗をゲームの起動ごとに何回まで許すか

#: 町のプロンプトの世界の概要。次の行の見出しまで（概要は何行にもなる）。
OVERVIEW = {"ja": re.compile(r"- 世界の概要: (.*?)\n- 世界のエリア構造:", re.S),
            "en": re.compile(r"- World overview: (.*?)\n- World area structure:", re.S)}
#: 性的な題材を扱うと概要から分かる語。LLM の答えとどちらかで当たれば `mature`。
#: 「個性的」「理性的」のように「〜性」に「的」の付いた語、しきたりの意味の「風俗」、「ピエロ」には当てない。
MATURE = re.compile(r"(?<![個理野知感男女中活異母父属特慢急陽陰悪天本根習惰品心弾毒神霊魔])性的|性産業|売春|娼|"
                    r"性風俗|風俗(?:店|嬢|街|業|営業|産業)|ポルノ|セクサ|性奴隷|淫|(?<![ァ-ヶー])エロ(?!イーズ|イカ)|"
                    r"brothel|prostitut|porn|sexaroid|sexual|\bsex\b|erotic", re.I)
#: 「ここから下は遊ぶ側に明かさない」と区切っている行。句を作り直す時は、この行から下を渡さない。
#: 「秘密」「伏せられた」のような、内容を述べる語は同じ文の中で近くにある時だけ（離れて出てくるだけの概要を切らない）。
#: 「明かさないこと」のような指示の形は、次の文に在っても区切りとみなす。
_BELOW = r"^.*(以下|下記|これより下|ここから|以降|below|following)"
SECRET_BELOW = re.compile(_BELOW + r"[^。.!?！？\n]{0,60}"
                          r"(核心|開示し|明かさ|明かす|ネタバレ|秘匿|伏せ|spoiler|reveal|secret).*$|" +
                          _BELOW + r"[^\n]{0,60}"
                          r"(明かさない|明かさず|開示しない|開示せず|秘匿せよ|秘匿する|伏せて|伏せること|ネタバレ|"
                          r"(?:not|n['\u2019]t|never) (?:be )?(?:reveal|disclose|tell)|spoiler).*$", re.I | re.M)
YES = re.compile(r"^\s*(yes|true|はい|1)", re.I)
#: `only`（この句が当てはまる種類）の、「誰にでも当てはまる」という答え。
ANYONE = re.compile(r"^\W*(なし|無し|無|空|誰でも|誰にでも|全員|none|anyone|all|no|n/?a)?\W*$", re.I)

KINDS_SYSTEM = """次の世界の町に、どんな種類の住人が暮らしているかを表にする。
【世界の概要】
{overview}
{samples}
【決まり】
- kinds には、町の住人として普通に居る種類を、多い順に6つまで書く。敵や怪物は書かない。概要に普通の人間しか出てこない世界なら、人間の1つだけにする。
- name は種類の呼び名。人間も1つの種類として書く。書く言葉は{language}。
- share は町の住人に占める割合（%）。合計を100にする。いま居る人物の見本があるなら、その割合に合わせる。
- 生まれつきの種族や体の作りの違いだけを種類とする。職業・所属・身分・思想の違いは種類にしない。力や契約を後から得た人間、敵として現れる者、怪物になりかけた者も種類にせず、人間に含める。
- human_look は、髪・肌・体つきを人間と同じ言葉で書けるなら true。獣・玩具・菓子など人間の姿でないなら false。
- adventurer は、その種類が冒険者（この世界でそれに当たる仕事）にもなるなら true、ならないなら false。
- gentle は、概要がその種類の人々を、誰にでも親切・穏やかだと決めているなら true、決めていないなら false。
- adult は、概要がその種類を成人だけだと決めているか、性的な役目を持つ種類なら true、どちらでもないなら false。
- mature は、性産業・売春・性行為・性的な役目を持つ住人のどれかを概要が題材にしているなら true、していないなら false。
JSON だけを返す。"""
KINDS_USER = "この世界の住人の種類を表にしてください。"
SAMPLES_HEAD = "\n【いま居る人物の見本】\n"

ROWS_SYSTEM = """あなたは、ゲームの人物の設定に使う短い句の表を、ある世界に合わせて作り直す。
【世界の概要】
{overview}

【作り直し方】
- 元の句の一つずつを、この世界でなら自然に起きることに書き直す。no は元の句の番号をそのまま書く。
- 元の句の芯（何に取り憑かれているか、何を隠しているか、どう振る舞うか）は残し、仕事・物・場所・組織・脅威をこの世界の物に替える。そのままで合う句は変えない。
- この世界に合わない句は、同じくらい強い別の句に入れ替える。
- 概要にある人物の書き方の決まりを、元の句より優先する。
- どの句も、この世界のどんな立場・種類の人に付いても通じるように書く。特定の種族・種類・性別の者にしか当てはまらない生い立ちや体の作りを前提にしない。
- 概要が「明かすな」「核心」「秘密」としていることは、ほのめかしも含めて書かない。それを指す言葉も使わない。
- 概要に名前のある人物を、句の中の本人や相手にしない。
- 固有の名前は、半分以上の句では使わない。同じ組織や出来事を何度も使わない。
- 性的な内容に、子どもや未成年を関わらせない。
- 1つの句は元と同じくらいの長さにする。書く言葉は{language}。
- only には、その句が特定の種族・種類・性別の者にしか当てはまらない時にその種類を書く。誰にでも当てはまるなら空にする。
- 台詞や決まり文句を「」で書かない。「=」と改行は使わない。
JSON だけを返す。"""
ROWS_USER = "【軸】{what}\n【元の句 {count}件】\n{rows}"

#: 作り直す軸の説明。話し方の癖（talk）と受け止め方（stance）は、作り直すと台詞が混ざるか意味が無いので入れない。
TWIST_AXES = (
    ("zeal", "性格。疑わずに信じていることと、そのせいで人にすること"),
    ("danger", "性格。一緒に居ると危ないと感じさせる振る舞い"),
    ("duty", "人を支配する側の役人や、裏社会の者の性格。自分の立場と力を、弱い者にどう使うか"),
    ("past", "冒険者。a は人から見える様子、b は隠している本当のことと、つい出る振る舞い"),
    ("lie", "a は人に話している嘘の経歴（話している、という形で終える）、b は本当のことと、つい出る振る舞い"),
    ("fight", "冒険者の戦い方の癖"),
    ("strong", "性格。強い者や名の売れた者を前にした時の態度"),
    ("air", "町の皆が知っている暮らしの空気。元の句と同じ書き出しにする"),
    ("tie", "同じ町の2人の関係。a は片方、b はもう片方の性格に書く。{o} は相手の名前が入る所なので、a と b の両方に残す"),
)
SEED_AXIS = "人物の来歴の一部（{}）。元の句と同じ短さの句のまま、何についての句かも変えない"
#: 平穏な句のある軸に足す。暗い句と一緒に渡すので、平穏な句まで暗く書き直されないように伝える。
SEED_AXIS_CALM = "。穏やかな句とのんきな句は、この世界でも穏やかでのんきなままに書き直し、不幸・争い・後ろめたさを足さない"


def digest(text):
    return hashlib.sha1((text or "").strip().encode("utf-8")).hexdigest()[:16]


def overview_of(text, lang):
    """町のプロンプトの世界の概要。読めなければ ""。"""
    pattern = OVERVIEW.get(lang)
    found = pattern.search(text or "") if pattern else None
    return found.group(1).strip() if found else ""


def open_part(overview):
    """世界の概要のうち、遊ぶ側に明かしてよい部分。

    「書かない」と指示しても、核心の語を使った句が混ざる（VERIFICATION.md §3.178）。
    区切りの行が概要の頭のほうに在って、残りが少なすぎる時は全体を返す。
    """
    found = SECRET_BELOW.search(overview or "")
    if not found or found.start() < 200:
        return overview
    return overview[:found.start()].rstrip()


def axes_of(table, seeds):
    """作り直す軸 `[(軸の id, 説明, [句か (a, b)], ...), ...]`。`table` と `seeds` は同梱の表。"""
    rows = []
    for name, what in TWIST_AXES:
        got = [r["pair"] if isinstance(r, dict) else r for r in (table or {}).get(name) or ()]
        if got:
            rows.append((name, what, got))
    for axis, phrases, _chance in (seeds or {}).get("description") or ():
        calm = (((seeds.get("_calm") or {}).get("description") or {}).get(axis)) or []
        rows.append(("seed:" + axis, SEED_AXIS.format(axis) + (SEED_AXIS_CALM if calm else ""), list(phrases) + list(calm)))
    return rows


def signature(rows):
    return digest(json.dumps(rows, ensure_ascii=False))


# ================================================================== 答えを読む

def yes(value):
    return value is True or bool(YES.match(str(value or "")))


def read_kinds(data):
    """住人の種類の答え → `{"kinds": [...], "mature": bool}`。読めなければ None。"""
    rows = data.get("kinds") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return None
    kinds, seen = [], set()
    for row in rows[:MAX_KINDS]:
        row = row if isinstance(row, dict) else llm.as_dict(row)
        name = str((row or {}).get("name") or "").strip()
        try:
            share = int(float(str((row or {}).get("share")).strip().rstrip("%％")))
        except (TypeError, ValueError):
            share = 0
        if not name or len(name) > 40 or name in seen or share <= 0 or re.search(r"[\n=]", name):
            continue
        seen.add(name)
        kinds.append({"name": name, "share": min(100, share), "human_look": yes(row.get("human_look")),
                      "adventurer": yes(row.get("adventurer")), "gentle": yes(row.get("gentle")),
                      "adult": yes(row.get("adult"))})
    if not kinds:
        return None
    return {"kinds": kinds, "mature": yes(data.get("mature"))}


def settle_shares(kinds, texts):
    """種類の割合を、いま居る人物の実際の数に合わせる。`texts` は人物1人ずつの文。

    LLM は見本を見ても少なめに答える（人物の8割がその種類のワールドで3割。VERIFICATION.md §3.178）。
    種類の名前が文に出てくる人の割合が答えより多い種類は、その割合に上げ、残りをほかの種類で分ける。
    人物が `ENOUGH_PEOPLE` 人に満たないワールドでは答えのまま。
    """
    if len(kinds) < 2 or len(texts) < ENOUGH_PEOPLE:
        return kinds
    seen = [100.0 * sum(kind["name"] in text for text in texts) / len(texts) for kind in kinds]
    # 「人間」はほかの種類の人物の文にも出てくるので、いちばん多いと答えた種類は数えない
    first = max(range(len(kinds)), key=lambda index: kinds[index]["share"])
    raised = [index for index, kind in enumerate(kinds) if index != first and seen[index] > kind["share"]]
    held = sum(seen[index] for index in raised)
    rest = sum(kind["share"] for index, kind in enumerate(kinds) if index not in raised)
    left = max(5.0, 100.0 - held)
    return [dict(kind, share=max(1, int(round(seen[index] if index in raised else kind["share"] * left / rest))))
            for index, kind in enumerate(kinds)]


def read_rows(data, rows, limit):
    """句の答え → `{元の句: 作り直した句}`。組の句は1つ目を鍵に `[a, b]`。読めなければ空。

    番号で元の句に対応付けるので、件数が合わなくても使える。
    当てはまる種類が限られる句・長すぎる句・台詞の入った句・ほかと同じになった句は採らない（元の句のまま）。
    """
    got, used = {}, set()
    for item in (data.get("rows") if isinstance(data, dict) else None) or ():
        item = item if isinstance(item, dict) else llm.as_dict(item) or {}
        try:
            source = rows[int(str(item.get("no")).strip()) - 1] if int(str(item.get("no")).strip()) > 0 else None
        except (TypeError, ValueError, IndexError):
            continue
        if source is None or not ANYONE.match(str(item.get("only") or "")):
            continue
        pair = not isinstance(source, str)
        before = list(source) if pair else [source]
        after = [str(item.get(k) or "").strip().rstrip("。.") for k in ("a", "b")[:len(before)]]
        if any(not a or len(a) > limit or re.search(r"[\n\r=]", a) or ("「" in a and "「" not in b)
               for a, b in zip(after, before)):
            continue
        if any(("{o}" in b) != ("{o}" in a) or re.search(r"[{}]", a.replace("{o}", "")) for a, b in zip(after, before)):
            continue
        if after[0] in used or before[0] in got:
            continue
        used.add(after[0])
        got[before[0]] = after if pair else after[0]
    return got


# ================================================================== 本体

class Fit(object):
    """1つのワールド・1つの言語の、作り直した表を引く口。無ければ元の句を返す。"""

    def __init__(self, record=None, overview=""):
        record = record or {}
        self.rows = record.get("rows") or {}
        known = record.get("kinds") or []
        #: 2種類以上ある時だけ、人物に割り当てる。
        self.kinds = known if len(known) > 1 else []
        self.mature = bool(record.get("mature") or MATURE.search(overview or "")
                           or (len(known) == 1 and known[0].get("adult")))

    def __call__(self, value):
        if isinstance(value, str):
            got = self.rows.get(value)
            return got if isinstance(got, str) else value
        got = self.rows.get(value[0])
        return tuple(got) if isinstance(got, list) and len(got) == len(value) else value


class WorldFit(object):
    """ワールドごとの表の出し入れと、作り直しの呼び出し。`store` はプロセスに1つの入れ物（注入し直しをまたぐ）。"""

    def __init__(self, ctx, store, axes, limit, write):
        self.ctx = ctx
        self.store = store
        self.axes = axes            # `axes(lang)` → `axes_of` の並び
        self.limit = limit          # `limit(lang)` → 1句の字数の上限
        self.write = write
        self.lock = store["lock"]
        store["worlds"] = (store.get("worlds") or state.WorldStore(ctx, STATE_DIRNAME, write=write)).rebind(ctx, write)
        for name, run in (("kinds_worker", self._kinds_job), ("rows_worker", self._rows_job)):
            store[name] = jobs.rebind(
                store.get(name) or jobs.Worker(ctx, run, name="npc_variety_" + name.split("_")[0], write=write,
                                               key=lambda job: job[:2]),
                ctx, run, write)

    # -- 控え -----------------------------------------------------------

    def bucket(self, overview, app):
        """この概要のワールドの控え。遊んでいるワールドなら世界名のファイル、違えばメモリの上だけ。"""
        mark = digest(overview)
        memory = self.store["memory"]
        with self.lock:
            key = None
            if app is not None and ui.world_overview(app) == overview.strip():
                key = state.world_key(app)
                if key == state.UNKNOWN_WORLD:
                    key = None
            found = memory.get(mark)
            if key is not None:
                self.store["keys"][mark] = key
                saved = self.store["worlds"].load(key)
                if saved.get("overview") == mark:
                    found = memory[mark] = saved
                elif found is not None and found.get("lang"):
                    self.store["worlds"].save(key, found)      # 名前の分からない間に作った分
            if found is None:
                found = memory[mark] = {"overview": mark, "lang": {}}
            return found

    def record(self, overview, lang, app):
        bucket = self.bucket(overview, app)
        with self.lock:
            return bucket["lang"].setdefault(lang, {"kinds": [], "mature": False, "rows": {}, "done": {}})

    def _save(self, overview, lang, change):
        """控えを `change(record)` で書き換えて残す。引く側が回している辞書は書き換えず、写しと差し替える。"""
        mark = digest(overview)
        with self.lock:
            bucket = self.store["memory"].setdefault(mark, {"overview": mark, "lang": {}})
            record = dict(bucket["lang"].get(lang) or {"kinds": [], "mature": False, "rows": {}, "done": {}})
            change(record)
            bucket["lang"][lang] = record
            key = self.store["keys"].get(mark)
            if key:
                self.store["worlds"].save(key, bucket)

    # -- 引く -----------------------------------------------------------

    def fit(self, overview, lang, app, enabled=True, wait=False):
        """このワールドの `Fit`。足りない分の作り直しを裏で始める。

        `wait` なら住人の種類の答えを `KINDS_WAIT` 秒まで待つ。画面を描くスレッドでは待たない。
        """
        overview = (overview or "").strip()
        if not overview or not enabled:
            return Fit(None, overview)
        record = self.record(overview, lang, app)
        if not record.get("kinds"):
            done = self._ask_kinds(overview, lang, app)
            if done is not None and wait and threading.current_thread() is not threading.main_thread():
                if not done.wait(KINDS_WAIT):
                    self.write("[WORLD] 住人の種類の答えが {} 秒で来ない。この町は割り当てずに作る".format(KINDS_WAIT))
                record = self.record(overview, lang, app)
        if any(record["done"].get(name) != signature(rows) for name, _what, rows in self.axes(lang)):
            self.store["rows_worker"].enqueue((digest(overview), lang, overview))
        return Fit(record, overview)

    def _ask_kinds(self, overview, lang, app):
        """住人の種類を聞き始める。答えの出たことを知らせる Event。失敗が続いていれば None。"""
        mark = (digest(overview), lang)
        with self.lock:
            if self.store["fails"].get(mark, 0) >= MAX_TRIES:
                return None
            done = self.store["waits"].get(mark)
            if done is not None and not done.is_set():
                return done
            done = self.store["waits"][mark] = threading.Event()
            samples = self._samples(overview, app)
        if not self.store["kinds_worker"].enqueue(mark + (overview, samples, done)):
            done.set()
        return done

    def _samples(self, overview, app):
        """このワールドにいま居る人物の `(見本の文, 1人ずつの文の並び)`。別のワールドの人物は見せない。"""
        if app is None or ui.world_overview(app) != overview.strip():
            return "", []
        for name in ("save_data_dict", "world_dict"):
            npcs = (getattr(app, name, None) or {}).get("npcs") if isinstance(getattr(app, name, None), dict) else None
            people = [n for n in list(npcs.values()) if isinstance(n, dict) and n.get("profile")] \
                if isinstance(npcs, dict) else []
            if people:
                step = max(1, len(people) // MAX_SAMPLES)
                return SAMPLES_HEAD + "\n".join("- {}: {}".format(n.get("name"), str(n["profile"])[:90])
                                                for n in people[::step][:MAX_SAMPLES]) + "\n", [
                    " ".join(str(n.get(k) or "") for k in ("profile", "personality", "look_description")) for n in people]
        return "", []

    # -- 呼び出し（裏のスレッド） ---------------------------------------------

    def _kinds_job(self, job):
        mark, lang, overview, samples, done = job
        try:
            # はい・いいえを文字列で受けると、ローカルのモデルが文を書き続けて上限で切れる（VERIFICATION.md §3.178）
            item = llm.create_structure(self.ctx, "NpcVarietyKind", {
                "name": (str, ...), "share": (int, ...), "human_look": (bool, ...), "adventurer": (bool, ...),
                "gentle": (bool, ...), "adult": (bool, ...)}, label="npc variety")
            shape = item and llm.create_structure(self.ctx, "NpcVarietyKinds", {
                "kinds": (typing.List[item], ...), "mature": (bool, ...)}, label="npc variety")
            if not shape:
                return
            system = KINDS_SYSTEM.replace("{language}", llm.language_name(lang)).replace(
                "{samples}", samples[0]).replace("{overview}", overview)
            got = read_kinds(llm.ask(self.ctx, MANAGER_KINDS, [{"role": "system", "content": system},
                                                               {"role": "user", "content": KINDS_USER}],
                                     timeout=KINDS_TIMEOUT, structure=shape, max_tokens=KINDS_TOKENS,
                                     label="npc variety", write=self.write))
            if got is None:
                with self.lock:
                    self.store["fails"][(mark, lang)] = self.store["fails"].get((mark, lang), 0) + 1
                self.write("[WORLD] 住人の種類を読めなかった。割り当てずに作る")
                return
            got["kinds"] = settle_shares(got["kinds"], samples[1])
            self._save(overview, lang, lambda record: record.update(got))
            self.write("[WORLD] 住人の種類: {}{}".format(
                " / ".join("{} {}%".format(k["name"], k["share"]) for k in got["kinds"]),
                "（性的な題材を扱うワールド）" if got["mature"] else ""))
        finally:
            done.set()

    def _rows_job(self, job):
        mark, lang, overview = job
        limit = self.limit(lang)
        for name, what, rows in self.axes(lang):
            sign = signature(rows)
            with self.lock:
                record = (self.store["memory"].get(mark) or {}).get("lang", {}).get(lang) or {}
                tries = self.store["fails"].get((mark, lang, name), 0)
            if (record.get("done") or {}).get(name) == sign or tries >= MAX_TRIES:
                continue
            pair = not isinstance(rows[0], str)
            fields = {"no": (int, ...), "a": (str, ...)}
            if pair:
                fields["b"] = (str, ...)
            fields["only"] = (str, ...)
            item = llm.create_structure(self.ctx, "NpcVarietyPair" if pair else "NpcVarietyRow", fields, label="npc variety")
            shape = item and llm.create_structure(self.ctx, "NpcVarietyPairs" if pair else "NpcVarietyRows",
                                                  {"rows": (typing.List[item], ...)}, label="npc variety")
            if not shape:
                return
            listed = "\n".join(json.dumps({"no": n, "a": r[0], "b": r[1]} if pair else {"no": n, "a": r}, ensure_ascii=False)
                               for n, r in enumerate(rows, start=1))
            system = ROWS_SYSTEM.replace("{language}", llm.language_name(lang)).replace("{overview}", open_part(overview))
            user = ROWS_USER.replace("{what}", what).replace("{count}", str(len(rows))).replace("{rows}", listed)
            got = read_rows(llm.ask(self.ctx, MANAGER_ROWS, [{"role": "system", "content": system},
                                                             {"role": "user", "content": user}],
                                    timeout=ROWS_TIMEOUT, structure=shape, max_tokens=ROWS_TOKENS,
                                    label="npc variety"), rows, limit)
            if len(got) * 2 < len(rows):
                with self.lock:
                    self.store["fails"][(mark, lang, name)] = tries + 1
                self.write("[WORLD] {} の句を作り直せなかった（使えたのは {}/{}）。元の句を使う".format(name, len(got), len(rows)))
                continue

            def change(record, got=got, name=name, sign=sign):
                record["rows"] = dict(record["rows"], **got)
                record["done"] = dict(record["done"], **{name: sign})

            self._save(overview, lang, change)
            self.write("[WORLD] {} の句を作り直した（{}/{}）".format(name, len(got), len(rows)))


def new_store():
    """プロセスに1つの入れ物の初期値（`state.process_store`）。"""
    return {"lock": threading.RLock(), "worlds": None, "kinds_worker": None, "rows_worker": None,
            "memory": {}, "keys": {}, "fails": {}, "waits": {}}
