# -*- coding: utf-8 -*-
"""336_crime_overhaul の裁判への介入の決まり（trial.py）をゲーム抜きで通す。

    python tools/tests/test_crime_trial.py

  判決   … 判決の画面のボタンから死刑か懲役の年数を読む
  求刑   … 検察の求刑の年数を読む。死刑の求刑は None
  改め方 … 弁護人・司法取引・買収の成功で死刑を外し、求刑に掛けた年数を上限にする。
             判事がそれより軽ければ判事のまま。露見は年数を足す。何も無ければ変えない
  頼み   … 判事への一文、情状の段、壊れた人生の記録の置き換え
  捕まる前後 … 衛兵の買収の確率と、突き返された後の画面（encounter.py。窓口 `choices` の宣言型の口）、
               処刑場からの脱出の難易度と手引きする人（rescue.py）
  盗品   … よその店・盗品買取商での買い取り額（rules.stolen_sell_price）、盗品買取商の台詞の割合（fence.rate_label）
"""
import importlib
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)


def load_parts():
    matches = sorted(name for name in os.listdir(MODS_DIR) if name.endswith("_crime_overhaul"))
    if len(matches) != 1:
        raise SystemExit("cannot find exactly one *_crime_overhaul: {}".format(matches))
    package = types.ModuleType("crime_overhaul_trial_parts")
    package.__path__ = [os.path.join(MODS_DIR, matches[0])]
    sys.modules[package.__name__] = package
    return importlib.import_module(package.__name__ + ".trial")


trial = load_parts()
encounter = importlib.import_module("crime_overhaul_trial_parts.encounter")
rescue = importlib.import_module("crime_overhaul_trial_parts.rescue")
rules = importlib.import_module("crime_overhaul_trial_parts.rules")
fence = importlib.import_module("crime_overhaul_trial_parts.fence")
cellmate = importlib.import_module("crime_overhaul_trial_parts.cellmate")
failures = []
CUTS = {"lawyer": 30, "plea": 50, "bribe": 70}


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name,
                              " ({})".format(detail) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def effects(lawyer=False, plea=False, bribe=None):
    return {"lawyer": lawyer, "plea": plea, "bribe": bribe}


def button(cls_name, args):
    return {"spec": {"cls_name": cls_name, "args": args}}


def spec_name(entry):
    return entry["spec"]["cls_name"]


def spec_args(entry):
    return entry["spec"]["args"]


def scene_verdict():
    print("判決")
    check("死刑", trial.verdict_of([button("ExecutionPhaseManager", [])], spec_name, spec_args)
          == ("death", None))
    check("懲役の年数", trial.verdict_of([button("ImprisonmentStartManager", [15, "罪", "事"])],
                                     spec_name, spec_args) == ("imprisonment", 15))
    check("判決でない画面は None", trial.verdict_of([button("TrialPhaseManager", [])],
                                              spec_name, spec_args) is None)
    check("求刑の年数", trial.requested_years(
        {"sentencing_request": {"type": "imprisonment", "years": 25}}) == 25)
    check("死刑の求刑は None", trial.requested_years(
        {"sentencing_request": {"type": "death_penalty"}}) is None)
    check("読めない求刑は None", trial.requested_years(None) is None)
    check("死刑の求刑を見分ける", trial.demanded_death(
        {"sentencing_request": {"type": "death_penalty"}}))
    check("懲役の求刑は死刑ではない", not trial.demanded_death(
        {"sentencing_request": {"type": "imprisonment", "years": 25}}))
    check("読めない求刑は死刑ではない", not trial.demanded_death(None))


def scene_adjust():
    print("改め方")
    adjust = trial.adjust
    check("介入が無ければ変えない", adjust("death", None, 15, effects(), CUTS, 20, 5)
          == ("death", None, []))
    kind, years, reasons = adjust("death", None, 15, effects(lawyer=True), CUTS, 20, 5)
    check("弁護人で死刑は懲役（求刑15の7割＝11年）", (kind, years) == ("imprisonment", 11)
          and reasons == [trial.REASON_LAWYER], (kind, years, reasons))
    kind, years, _ = adjust("death", None, None, effects(lawyer=True), CUTS, 20, 5)
    check("死刑の求刑なら基の年数から（20の7割＝14年）", (kind, years) == ("imprisonment", 14))
    # 死刑の求刑で判事が懲役30年: court が基の年数（20）を求刑として渡す
    kind, years, _ = adjust("imprisonment", 30, 20, effects(lawyer=True), CUTS, 20, 5)
    check("死刑の求刑で判事が懲役30年でも基の年数から（14年）", (kind, years) == ("imprisonment", 14), years)
    kind, years, _ = adjust("imprisonment", 25, 25, effects(plea=True), CUTS, 20, 5)
    check("司法取引で懲役25年は半分（13年）", (kind, years) == ("imprisonment", 13), years)
    check("判事が既に軽ければ判事のまま", adjust("imprisonment", 5, 25, effects(lawyer=True),
                                       CUTS, 20, 5)[:2] == ("imprisonment", 5))
    kind, years, _ = adjust("imprisonment", 25, 25, effects(lawyer=True, plea=True), CUTS, 20, 5)
    check("重ねると掛け合わせる（25×0.7×0.5＝9年）", years == 9, years)
    kind, years, reasons = adjust("imprisonment", 15, 15, effects(bribe="ok"), CUTS, 20, 5)
    check("買収の成功（15の3割＝5年）", years == 5 and reasons == [trial.REASON_BRIBE], years)
    kind, years, reasons = adjust("imprisonment", 15, 15, effects(bribe="caught"), CUTS, 20, 5)
    check("露見は年数を足す（20年）", years == 20 and reasons == [trial.REASON_CAUGHT], years)
    kind, years, reasons = adjust("death", None, 15, effects(bribe="caught"), CUTS, 20, 5)
    check("露見だけなら死刑は死刑のまま", (kind, years, reasons) == ("death", None, []))
    kind, years, _ = adjust("death", None, 15, effects(lawyer=True, bribe="caught"), CUTS, 20, 5)
    check("弁護人と露見なら、改めた懲役に足す（11＋5＝16年）", (kind, years) == ("imprisonment", 16))
    kind, years, reasons = adjust("imprisonment", 5, 15, effects(lawyer=True, bribe="caught"), CUTS, 20, 5)
    check("判事が既に軽ければ、効いていない弁護人を理由に挙げない（5＋5＝10年）",
          (kind, years) == ("imprisonment", 10) and reasons == [trial.REASON_CAUGHT], (years, reasons))
    check("  → 知らせる文は延びた分だけ",
          trial.verdict_line("imprisonment", 5, kind, years, reasons, 5)
          == "（贈賄の罪が加わり、刑は懲役5年から懲役10年に延びた）",
          trial.verdict_line("imprisonment", 5, kind, years, reasons, 5))
    line = trial.verdict_line("imprisonment", 12, "imprisonment", 14,
                              [trial.REASON_LAWYER, trial.REASON_PLEA, trial.REASON_CAUGHT], 5)
    check("減らした分と贈賄の分を分けて知らせる",
          "懲役12年から懲役9年に改められた" in line and "刑は懲役14年に延びた" in line, line)
    check("減らしただけなら1文", trial.verdict_line("death", None, "imprisonment", 11,
                                               [trial.REASON_LAWYER], 5)
          == "（弁護人の異議が通り、判決は死刑から懲役11年に改められた）")
    check("贈賄だけなら延びた分", trial.verdict_line("imprisonment", 15, "imprisonment", 20,
                                                [trial.REASON_CAUGHT], 5)
          == "（贈賄の罪が加わり、刑は懲役15年から懲役20年に延びた）")
    check("1年より短くしない", adjust("imprisonment", 1, 1, effects(bribe="ok"),
                                  {"bribe": 100}, 20, 5)[1] == 1)


def scene_prompt():
    print("頼み")
    check("介入が無ければ一文は空", trial.judge_notes(effects()) == "")
    notes = trial.judge_notes(effects(lawyer=True, bribe="caught"))
    check("弁護人と露見の一文", trial.NOTE_LAWYER in notes and trial.NOTE_CAUGHT in notes)
    text = trial.circumstances(20, 35, ["霧を晴らした", "", "盗賊を退けた"])
    check("情状の段に重さと活躍", "この土地 20" in text and "合計 35" in text
          and "霧を晴らした / 盗賊を退けた" in text, text)
    broken = "- 人生ログの全体象: <scripts.characters.Character object at 0x000001F18487D9F0>\n"
    fixed, did = trial.fix_life_log(broken, "{'day': '旅の記録'}")
    check("壊れた人生の記録を置き換える", did and "旅の記録" in fixed and "object at" not in fixed,
          fixed)
    check("置き換える文が無ければ触らない", trial.fix_life_log(broken, "") == (broken, False))
    check("壊れていなければ触らない", trial.fix_life_log("- 人生ログの全体象: 旅\n", "x")[1] is False)
    check("袖の下の額", trial.fee(24216, 200) == 48432)
    check("魅力15で基準の確率", trial.bribe_chance(15, 40, 3) == 40)


class Store(object):
    """世界×主人公の控え（`state.WorldStore` の偽物。中身はメモリだけ）。"""

    def __init__(self):
        import threading
        self.lock = threading.RLock()
        self.data = {}

    def playthrough(self, app):
        return "検査の世界×主人公"

    def load(self, key):
        return self.data.setdefault(key, {})

    def save(self, key):
        pass


def install_encounter(store, roll):
    """`encounter.install` を偽の env に載せる。`(offer, env)` を返す。"""
    from instantale_modloader import ui
    offers, said, carried, started = [], [], [], []
    ctx = types.SimpleNamespace(log_exc=lambda message: said.append(("ERROR", message)))
    env = types.SimpleNamespace(
        ctx=ctx, write=lambda line: None, worlds=store,
        screen=types.SimpleNamespace(
            say=lambda app, text: said.append(text),
            instantiate_spec=lambda app, entry: ("phase", entry),
            start_phase=lambda app, phase, text: started.append((phase, text)) or True),
        cfg=types.SimpleNamespace(GUARD_BRIBE_ENABLED=True, GUARD_BRIBE_PCT=100, GUARD_BRIBE_BASE_PCT=50,
                                  GUARD_BRIBE_PER_POINT=3, GUARD_BRIBE_WANTED_PCT=0.5,
                                  _RNG=types.SimpleNamespace(random=lambda: roll)),
        quest_reward=lambda difficulty: 100, area_difficulty=lambda app: 10, here_lawfulness=lambda app: None,
        refresh_gold=lambda app: None, carry=lambda app, key, value: carried.append((key, value)),
        on_offer=offers.append, on_labels=lambda fn: None)
    env.said, env.carried, env.started = said, carried, started
    saver = ui.saver
    ui.saver = lambda *a, **k: (lambda app, why=None: None)
    try:
        encounter.install(env)
    finally:
        ui.saver = saver
    return offers[0], env


def scene_encounter(surrender, resist):
    """衛兵の買収: 金を握らせる → 突き返された後は「大人しく捕まる」を差し替える（ロードの後も控えから）。"""
    from instantale_modloader import choices
    repaints = []
    real_repaint = choices.repaint
    choices.repaint = lambda app: repaints.append(app)
    try:
        store = Store()
        offer, env = install_encounter(store, roll=0.99)          # 99 ≥ 率 → 突き返される
        app = types.SimpleNamespace(gold=1000, player=types.SimpleNamespace(), buttons=[surrender, resist])
        from instantale_modloader import ui
        gold_of, add_gold = ui.gold_of, ui.add_gold
        ui.gold_of = lambda a: a.gold
        ui.add_gold = lambda a, delta: setattr(a, "gold", a.gold + delta) or a.gold
        try:
            picked = offer(app, choices.View(app, app.buttons))
            check("衛兵の画面に金を握らせるを足す（ゲームの一覧には足さない）",
                  [c.text for c in picked or []] == ["金を握らせる（100G・成功率 50%）"]
                  and app.buttons == [surrender, resist], [c.text for c in picked or []])
            picked[0].on_press(app)
            check("突き返されたら額を払い、組み直す", app.gold == 900 and repaints, (app.gold, repaints))
            picked = offer(app, choices.View(app, app.buttons))
            check("突き返された後: 金を握らせるを出さず、大人しく捕まるを差し替える",
                  [c.text for c in picked or []] == ["大人しく捕まる"] and picked[0].replace
                  and picked[0].base is surrender, picked)
            offer2, env2 = install_encounter(store, roll=0.99)     # 注入し直し・ロード（メモリの旗は無い）
            picked = offer2(app, choices.View(app, app.buttons))
            check("ロードの後も控えから同じ形（差し替えた大人しく捕まるだけ）",
                  [c.text for c in picked or []] == ["大人しく捕まる"] and picked[0].replace, picked)
            picked[0].on_press(app)
            check("差し替えた大人しく捕まるで、贈賄を裁判へ持ち越してゲームの連行を起こす",
                  env2.carried == [("bribe", "caught")] and env2.started
                  and env2.started[0][0] == ("phase", surrender), (env2.carried, env2.started))
            check("連行した後は控えを消す", "encounter" not in store.load(store.playthrough(app)),
                  store.load(store.playthrough(app)))
            picked = offer2(app, choices.View(app, [resist]))
            check("連行して控えを消した後は、次の衛兵の画面でまた金を握らせるを出す",
                  [c.text for c in picked or []] == ["金を握らせる（100G・成功率 50%）"], picked)
            picked = offer2(app, choices.View(app, [{"text": "出る", "spec": surrender["spec"].__class__(
                "MovePhaseManager")}]))
            check("衛兵の画面でなければ何も出さない", picked is None, picked)
        finally:
            ui.gold_of, ui.add_gold = gold_of, add_gold
    finally:
        choices.repaint = real_repaint


class Person(object):
    def __init__(self, name, affinity=None, dead=False):
        self.name = name
        self.is_dead = dead
        self.relationship = {} if affinity is None else {"player": {"affinity": affinity}}


def scene_capture():
    print("== 捕まる前後（衛兵の買収・処刑場からの脱出）")
    check("買収: 魅力15・手配なしで基準の確率", encounter.chance(15, 50, 3, 0, 0.5) == 50)
    check("買収: 手配の重さで下がる", encounter.chance(15, 50, 3, 20, 0.5) == 40)
    check("買収: 上限 95%", encounter.chance(30, 50, 3, 0, 0.5) == 95)
    check("買収: 下限 5%", encounter.chance(5, 50, 3, 200, 0.5) == 5)
    check("買収: 重さが負でも率を上げない", encounter.chance(15, 50, 3, -10, 0.5) == 50)

    class Spec(object):
        def __init__(self, cls_name, args=()):
            self.cls_name, self.args = cls_name, list(args)

    surrender = {"text": "大人しく捕まる", "spec": Spec("TrialStartManager", ["罪状", "出来事"])}
    resist = {"text": "抵抗する！", "spec": Spec("BattleStartManager", ["guard", None])}
    scene_encounter(surrender, resist)
    check("脱出: 土地とレベルの高いほう ＋ 上乗せ", rescue.rescue_difficulty(30, 50, 10) == 60)
    check("脱出: 土地の難易度が高ければそちら", rescue.rescue_difficulty(56, 40, 10) == 66)
    check("脱出: ゲームの上限で止める（既定 76）", rescue.rescue_difficulty(4, 72, 10) == 76
          and rescue.rescue_difficulty(76, 40, 10, 80) == 80)
    check("脱出: 片方だけ読めればそれを使う", rescue.rescue_difficulty(None, 30, 10) == 40)
    check("脱出: どちらも読めなければ None", rescue.rescue_difficulty(None, None, 10) is None)
    check("好感度を読む", rescue.affinity_of(Person("a", 80)) == 80)
    check("真偽値は好感度に数えない", rescue.affinity_of(Person("a", True)) is None)
    check("関係が無ければ None", rescue.affinity_of(Person("a")) is None)
    world = types.SimpleNamespace(characters={
        "player": Person("主人公", 100),
        "1": Person("低い", 40),
        "2": Person("高い", 75),
        "3": Person("もっと高いが死んだ", 99, dead=True),
        "4": Person("届く", 60),
        "mod:5": Person("MOD の人物", 90),
    })
    app = types.SimpleNamespace(world=world)
    check("手引きはいちばん好感度の高い生きた人（MOD の人物は選ばない）", rescue.rescuer_of(app, 60) == ("2", "高い", 75),
          rescue.rescuer_of(app, 60))
    check("線に届く人がいなければ None", rescue.rescuer_of(app, 80) is None)


def scene_stolen():
    print("== 盗品の値段（theft / fence）")
    check("よその店は半分", rules.stolen_sell_price(rules.SELL, 2553.3, 50) == 1276.65)
    check("盗品買取商は7割", abs(rules.stolen_sell_price(rules.SELL, 2553.3, 70) - 1787.31) < 0.001)
    check("買価には掛けない", rules.stolen_sell_price(rules.BUY, 2553.3, 50) is None)
    check("100% なら触らない", rules.stolen_sell_price(rules.SELL, 2553.3, 100) is None)
    check("額が無ければ触らない", rules.stolen_sell_price(rules.SELL, None, 50) is None)
    check("台詞の割合: 7割", fence.rate_label(70) == "7割")
    check("台詞の割合: 半端は %", fence.rate_label(65) == "65%")


def scene_cellmate():
    print("== 同房の囚人（cellmate）")
    check("1年で好感度が上がる", cellmate.raised_affinity(35, 10) == 45)
    check("読めない好感度は 0 から", cellmate.raised_affinity(None, 10) == 10)
    check("真偽値は好感度に数えない", cellmate.raised_affinity(True, 10) == 10)
    check("上がり幅が負でも下げない", cellmate.raised_affinity(35, -5) == 35)
    check("名前からファイルに使えない字を落とす", cellmate.npcs.clean_name("鉄/拳:のグレン") == "鉄拳のグレン")
    check("見た目の種類を語彙に均す", cellmate.npcs.clean_category("A Young Woman") == "young woman")
    check("見た目の句の先頭は種類", cellmate.clean_look("young woman, red hair, scar", "young woman")
          == ["young woman", "red hair", "scar"])


def scene_cellmate_abort():
    print("== 決行が始まらなかったとき、加勢に入った囚人を牢へ戻す（cellmate）")
    import threading
    handlers = {}
    bucket = {"cellmates": {"77": {"name": "鉄拳のグレン", "area": "3", "guild": "g3",
                                    "status": "breaking", "years": 2}}}
    roster = ["5", "77"]
    raw = ["77"]
    party = {"player": object(), "77": object()}
    moved = []

    class Area:
        adventurer_npcs = roster

    class Guild:
        pass

    class App:
        world_dict = {"areas": {"3": {"adventurer_npcs": raw}}}
        save_data_dict = {}

        def remove_party_member(self, npc_id):
            party.pop(npc_id, None)

        def move_npc_to_facility(self, npc_id, character, facility, node):
            moved.append((npc_id, facility))

    app = App()
    character = types.SimpleNamespace(name="鉄拳のグレン")
    guild = Guild()
    saved = []
    painted = []
    env = types.SimpleNamespace(
        ctx=types.SimpleNamespace(wrap=lambda *a, **k: (lambda fn: fn), log_exc=lambda *a: None),
        write=lambda line: None,
        screen=types.SimpleNamespace(paint_party=lambda a: painted.append(a), say=lambda *a: None,
                                     when_idle=lambda *a, **k: None),
        worlds=types.SimpleNamespace(playthrough=lambda a: "w", load=lambda key: bucket,
                                     save=lambda key: saved.append(key), lock=threading.RLock()),
        cfg=types.SimpleNamespace(CELLMATE_ENABLED=True), owner="336",
        on_refresh=lambda h: None, on_offer=lambda h: None, on_labels=lambda h: None,
        on_prison=lambda kind, h: handlers.setdefault(kind, h))
    real = (cellmate.ui.character_of, cellmate.ui.party_member_ids, cellmate.ui.world_areas,
            cellmate.ui.find_facility)
    cellmate.ui.character_of = lambda a, npc_id: character if str(npc_id) == "77" else None
    cellmate.ui.party_member_ids = lambda a: [k for k in party if k != "player"]
    cellmate.ui.world_areas = lambda a: {"3": Area()}
    cellmate.ui.find_facility = lambda area, fid: (guild, None)
    try:
        cellmate.install(env)
        check("abort の受け口がある", "abort" in handlers)
        handlers["abort"](app)
    finally:
        (cellmate.ui.character_of, cellmate.ui.party_member_ids, cellmate.ui.world_areas,
         cellmate.ui.find_facility) = real
    mate = bucket["cellmates"]["77"]
    check("牢の中に戻る", mate.get("status") == "jailed", mate)
    check("仲間から外れる", "77" not in party and painted, party)
    check("冒険者の一覧から外れる（実行時と素データ）", "77" not in roster and "77" not in raw,
          (roster, raw))
    check("ギルドに置く", moved and moved[0][0] == "77" and moved[0][1] is guild, moved)


def scene_cellmate_mod_npc():
    print("== ModNPC の同房の囚人は、ローダの modnpc で置き直して一覧に載せる（cellmate）")
    import threading
    mod_id = "mod:{}:abc".format(cellmate.OWNER)
    bucket, handlers, calls, wrapped = {}, {}, [], {}
    order = []
    people = {mod_id: types.SimpleNamespace(name="鉄拳のグレン")}

    class App:
        world_dict = {}
        save_data_dict = {}

        def remove_party_member(self, npc_id):
            calls.append(("leave", npc_id))

    app = App()
    env = types.SimpleNamespace(
        ctx=types.SimpleNamespace(wrap=lambda target, **k: (lambda fn: wrapped.setdefault(target, fn)),
                                  log_exc=lambda *a: None),
        write=lambda line: None,
        screen=types.SimpleNamespace(paint_party=lambda a: None, say=lambda *a: order.append("say"),
                                     when_idle=lambda *a, **k: None),
        worlds=types.SimpleNamespace(playthrough=lambda a: "w", load=lambda key: bucket,
                                     save=lambda key: None, lock=threading.RLock()),
        cfg=types.SimpleNamespace(CELLMATE_ENABLED=True, CELLMATE_AFFINITY_PER_YEAR=10), owner="336",
        on_refresh=lambda h: None, on_offer=lambda h: None, on_labels=lambda h: None,
        on_prison=lambda kind, h: handlers.setdefault(kind, h))
    ui, npcs, modnpc = cellmate.ui, cellmate.npcs, cellmate.modnpc
    patches = [
        (ui, "character_of", lambda a, npc_id: people.get(str(npc_id))),
        (ui, "party_member_ids", lambda a: [mod_id]), (ui, "world_areas", lambda a: {"3": object()}),
        (ui, "area_name", lambda a, x, fallback=None, limit=None: "石の町"),
        (npcs, "enroll", lambda *a, **k: calls.append(("npcs.enroll",))),
        (npcs, "affinity_of", lambda a, npc_id: 20),
        (npcs, "set_affinity", lambda a, npc_id, value: order.append(("affinity", value))),
        (modnpc, "install", lambda *a, **k: None), (modnpc, "adopt", lambda *a, **k: None),
        (modnpc, "register", lambda *a, **k: None),
        (modnpc, "enroll", lambda a, npc_id, area_id: calls.append(("enroll", npc_id, area_id)) or 1),
        (modnpc, "settle", lambda a, npc_id, area_id, fid, write=None: calls.append(("settle", npc_id, area_id, fid))),
        (cellmate.confinement, "declare", lambda *a, **k: None),
    ]
    real = [(holder, name, getattr(holder, name)) for holder, name, _fn in patches]
    for holder, name, fn in patches:
        setattr(holder, name, fn)

    def mate(status):
        bucket["cellmates"] = {mod_id: {"name": "鉄拳のグレン", "area": "3", "guild": "g3", "status": status,
                                        "years": 2}}
        del calls[:], order[:]
        return bucket["cellmates"][mod_id]

    try:
        cellmate.install(env)
        row = mate("breaking")
        handlers["abort"](app)
        check("決行が始まらなければ、仲間から外してギルドに置き、牢の中に戻す",
              calls == [("leave", mod_id), ("settle", mod_id, "3", "g3")] and row["status"] == "jailed", calls)
        row = mate("jailed")
        handlers["exit"](app, "release")
        check("出所したら modnpc の名簿に載せる（骨格に書く npcs.enroll は通らない）",
              calls == [("enroll", mod_id, "3")] and row["status"] == "free", calls)
        row = mate("jailed")
        wrapped["__main__:ImprisonmentPhaseManager.execute"](
            lambda self: order.append("game"), types.SimpleNamespace(app=app))
        check("1年ぶんの好感度は、ゲームが年を進めて保存する前に上げ、文は後に出す",
              order == [("affinity", 30), "game", "say"] and row["years"] == 3, order)
    finally:
        for holder, name, fn in real:
            setattr(holder, name, fn)


def scene_cellmate_input():
    print("== 囚人との会話の間だけ自由入力を開ける（cellmate）")
    import threading
    bucket = {"cellmates": {"88": {"name": "グレン", "area": "3", "guild": "g3", "status": "jailed", "years": 0}}}
    offers, hooks, calls = [], {}, []
    app = types.SimpleNamespace(text_input_disabled=True, world_dict={}, save_data_dict={}, in_conversation=False)
    button = types.SimpleNamespace(disabled=True)

    def set_send_button(a, enabled):
        button.disabled = not enabled

    env = types.SimpleNamespace(
        ctx=types.SimpleNamespace(wrap=lambda target, **k: (lambda fn: fn), log_exc=lambda *a: None),
        write=lambda line: None,
        screen=types.SimpleNamespace(set_send_button=set_send_button, start_phase=lambda a, phase, text: calls.append(
            (text, a.text_input_disabled, button.disabled))),
        worlds=types.SimpleNamespace(playthrough=lambda a: "w", load=lambda key: bucket, save=lambda key: None,
                                     lock=threading.RLock()),
        cfg=types.SimpleNamespace(CELLMATE_ENABLED=True), owner="336",
        on_refresh=lambda h: None, on_offer=offers.append, on_labels=lambda h: None, on_prison=lambda kind, h: None)
    ui, modnpc = cellmate.ui, cellmate.modnpc
    patches = [
        (ui, "character_of", lambda a, npc_id: types.SimpleNamespace(name="グレン") if str(npc_id) == "88" else None),
        (ui, "cls_of", lambda name: lambda a, npc_id: object()),
        (ui, "spec_cls_name", lambda entry: entry),
        (ui, "find_hud", lambda a: types.SimpleNamespace(text_send_button=button)),
        (modnpc, "install", lambda *a, **k: None), (modnpc, "adopt", lambda *a, **k: None),
        (modnpc, "register", lambda *a, **k: hooks.update(k.get("on") or {})),
        (cellmate.confinement, "declare", lambda *a, **k: None),
    ]
    real = [(holder, name, getattr(holder, name)) for holder, name, _fn in patches]
    for holder, name, fn in patches:
        setattr(holder, name, fn)
    try:
        cellmate.install(env)
        press = offers[0](app, types.SimpleNamespace(buttons=[cellmate.jailbreak.SERVE_SPEC]))[0].on_press
        press(app)
        check("会話を始める前に、入力の塞がりと送信ボタンを開ける", calls == [("グレン", False, False)], calls)
        hooks["conversation_end"]({"app": app, "npc_id": "5"})
        check("ほかの人物の会話の終わりでは戻さない", app.text_input_disabled is False and button.disabled is False)
        hooks["conversation_end"]({"app": app, "npc_id": "88"})
        check("囚人との会話が終われば元の塞がり方に戻す", app.text_input_disabled is True and button.disabled is True)
        app.text_input_disabled, button.disabled = False, False
        press(app)
        hooks["conversation_end"]({"app": app, "npc_id": "88"})
        check("もともと開いていれば、終わっても塞がない", app.text_input_disabled is False and button.disabled is False)
    finally:
        for holder, name, fn in real:
            setattr(holder, name, fn)


def scene_cellmate_limits():
    """作るときの欄の字数（言語ごとの表）と、罪状は控えに全文・会話の文脈でだけ切ること。"""
    print("== 同房の囚人の欄の字数と罪状（cellmate）")
    import threading
    from instantale_modloader import i18n
    bucket = {"cellmates": {}}
    people = {}
    made, said, asked, registered = [], [], [], {}
    created, adopted, busy = [], [], []
    wrapped = {}

    class App:
        pass

    app = App()
    area = types.SimpleNamespace(name="石の町")
    long_notes = "霧の深い港町。" * 100       # 700 字（前の版は 600 字で切っていた）
    answer = {}

    def create(a, owner, fields, area_id, guild_id, config=None, enrolled=True, write=None):
        made.append(fields)
        created.append((owner, enrolled))
        people["88"] = types.SimpleNamespace(name=fields["name"])
        return "88"

    def ask(ctx, manager, messages, **kwargs):
        asked.append(messages)
        return {"names": answer["name"]} if kwargs.get("structure") == "ModPersonNames" else dict(answer)

    env = types.SimpleNamespace(
        ctx=types.SimpleNamespace(wrap=lambda target, **k: (lambda fn: wrapped.setdefault(target, fn)),
                                  log_exc=lambda *a: None),
        write=lambda line: None,
        screen=types.SimpleNamespace(paint_party=lambda a: None, say=lambda a, text: said.append(text),
                                     busy_on=lambda a: busy.append("on"),
                                     busy_off=lambda a, restore=True: busy.append("off"),
                                     busy_leave=lambda a: busy.append("off"),
                                     when_idle=lambda *a, **k: None),
        worlds=types.SimpleNamespace(playthrough=lambda a: "w", load=lambda key: bucket,
                                     save=lambda key: None, lock=threading.RLock()),
        cfg=types.SimpleNamespace(CELLMATE_ENABLED=True, CELLMATE_PCT=100,
                                  _RNG=types.SimpleNamespace(random=lambda: 0.0, sample=lambda found, n: found[:n],
                                                            choice=lambda found: found[0])),
        owner="336", area_difficulty=lambda a: 20,
        on_refresh=lambda h: None, on_offer=lambda h: None, on_labels=lambda h: None,
        on_prison=lambda kind, h: None)
    ui, npcs, modnpc, llm = cellmate.ui, cellmate.npcs, cellmate.modnpc, cellmate.llm
    patches = [
        (ui, "character_of", lambda a, npc_id: people.get(str(npc_id))),
        (ui, "current_area", lambda a: area), (ui, "area_id_of", lambda x: "3"),
        (ui, "guild_of", lambda x: ("g3", object())),
        (ui, "area_name", lambda a, x, fallback=None, limit=None: "石の町"),
        (ui, "character_name", lambda a, npc_id, fallback=None: fallback),
        (ui, "player_name", lambda a, fallback=None: "主人公"),
        (npcs, "area_notes", lambda x: long_notes), (modnpc, "create", create),
        (modnpc, "adopt", lambda owner, ctx, hireable=True, write=None: adopted.append((owner, hireable))),
        (modnpc, "names_in_use", lambda a: []), (modnpc, "install", lambda *a, **k: None),
        (modnpc, "register", lambda owner, kind, notes=None, on=None, write=None: registered.setdefault("notes", notes)),
        (npcs, "save_npcs", lambda a: {"1": {"name": "マルテ", "current_area": "3"}}),
        (ui, "world_overview", lambda a: "霧の世界"),
        (llm, "create_structure", lambda ctx, name, *a, **k: name), (llm, "ask", ask),
        (cellmate.confinement, "declare", lambda *a, **k: None),
    ]
    real = [(holder, name, getattr(holder, name)) for holder, name, _fn in patches]
    for holder, name, fn in patches:
        setattr(holder, name, fn)

    def imprison():
        bucket["cellmates"].clear()
        del made[:], said[:], asked[:]
        manager = types.SimpleNamespace(app=app)
        wrapped["__main__:ImprisonmentStartManager.execute"](lambda self: None, manager)
        return bucket["cellmates"].get("88") or {}

    try:
        cellmate.install(env)
        notes = registered.get("notes")
        check("会話の文脈の口がある", callable(notes))
        check("雇える ModNPC の持ち主として名乗る", adopted == [(cellmate.OWNER, True)], adopted)
        # -- 日本語の世界: 欄の字数は前の版の値のまま
        ja_crime = "関所破り" + "と密輸" * 30                           # 94 字（上限 60 を超える）
        answer.update(name="鉄拳のグレン" + "ン" * 30, crime=ja_crime, profile="あ" * 450,
                      personality="い" * 450, speech_style="う" * 200, look_description="え" * 450,
                      category="middle-aged man", look="middle-aged man, scar")
        mate = imprison()
        fields = made[0] if made else {}
        check("日本語: 名前は 24 字・欄は 400 字・口調は 120 字（前の版のまま）",
              len(fields.get("name", "")) == 24 and len(fields.get("profile", "")) == 400
              and len(fields.get("personality", "")) == 400 and len(fields.get("look_description", "")) == 400
              and len(fields.get("speech_style", "")) == 120, {k: len(str(v)) for k, v in fields.items()})
        texts = [messages[0]["content"] for messages in asked]
        check("土地の様子は切らず、世界の概要と一緒にプロンプトへ入れる",
              len(texts) == 2 and all(long_notes in text and "霧の世界" in text for text in texts), len(texts))
        check("名前は土地の人名を見本に先に決め、人物を書くプロンプトに渡す", "この土地に居る人物の名前: マルテ" in texts[0]
              and "この人物の名前: " + fields.get("name", "?") in texts[1] and "{" not in texts[1], texts)
        check("年恰好はコードが決める", fields.get("category") == "young man" and "若い男" in texts[1], fields.get("category"))
        check("日本語: 関係の印は原文（前の版のまま）",
              fields.get("relationship", {}).get("player", {}).get("relationship") == [cellmate.RELATION_TAG],
              fields.get("relationship"))
        check("雇える ModNPC で作り、冒険者の一覧にはまだ載せない", created[:1] == [(cellmate.OWNER, False)], created)
        check("日本語: 罪状は控えに全文", mate.get("crime") == ja_crime, mate)
        check("日本語: 物語欄の文に罪状の全文", said and ja_crime in said[0], said)
        note = notes({"app": app, "npc_id": "88", "lang": "ja"}) or ""
        check("日本語: 会話の文脈の罪状は 60 字で切る", "罪状は{}。".format(ja_crime[:60]) in note
              and ja_crime[:61] not in note, note)
        # -- 作っている間にもう一度「はい」を押す
        started = []
        start = wrapped["__main__:ImprisonmentStartManager.execute"]

        def pressed_again(*a, **k):
            if not started:
                started.append("again")
                start(lambda self: started.append("second game"), types.SimpleNamespace(app=app))
            return ask(*a, **k)

        llm.ask = pressed_again
        bucket["cellmates"].clear()
        del made[:], busy[:]
        start(lambda self: started.append("game"), types.SimpleNamespace(app=app))
        llm.ask = ask
        check("囚人を作っている間の2回目の「はい」では、囚人も刑期も始めない",
              started == ["again", "game"] and len(made) == 1, (started, len(made)))
        check("作る間は待機表示を出し、終われば解く", busy == ["on", "off"], busy)
        # -- 作っている間に別のセーブが開かれる
        def switched(during):
            """開いた先で刑が始まったか・作った人数・出た文・待機表示・前のセーブの控え。"""
            app.save_data_dict = {"player_data": {"name": "主人公"}}
            app.world = types.SimpleNamespace(name="前の世界")
            bucket["cellmates"].clear()
            del made[:], busy[:], said[:], started[:]

            def leave(*a, **k):
                app.save_data_dict = {"player_data": {"name": "別の主人公"}}

            def asking(*a, **k):
                if during == "ask" and k.get("structure") != "ModPersonNames":
                    leave()
                return ask(*a, **k)
            llm.ask = asking
            app.generate_npc_detail = leave if during == "detail" else (lambda character: None)
            try:
                start(lambda self: started.append("game"), types.SimpleNamespace(app=app))
            finally:
                llm.ask = ask
                del app.generate_npc_detail, app.save_data_dict, app.world
            return list(started), len(made), list(said), list(busy), dict(bucket["cellmates"])

        check("（前提）変わらなければ刑が始まり、囚人が居る", (lambda r: r[0] == ["game"] and r[1] == 1 and len(r[2]) == 1)(
            switched(None)))
        result = switched("ask")
        check("書かせる間に別のセーブが開かれたら、囚人を作らず、開いた先で刑を始めない",
              result == ([], 0, [], ["on", "off"], {}), result)
        result = switched("detail")
        check("詳細生成の間なら、刑も文も出さず、作った人は前のセーブの控えに残す",
              result[:4] == ([], 1, [], ["on", "off"]) and result[4].get("88", {}).get("status") == "jailed", result)
        bucket["cellmates"].clear()
        check("終われば次の刑期は始まる", bool(imprison()) and len(made) == 1)
        answer["crime"] = ""
        check("罪状が空なら囚人を作らない", imprison() == {} and not made)
        # -- 英語の世界: 英語の値で切る
        en_name = "Glen the Iron Fist of Northmarch"                    # 32 字（日本語の上限 24 を超える）
        en_crime = "Breaking through the border checkpoint and smuggling relics " * 4   # 240 字
        answer.update(name=en_name, crime=en_crime, profile="p" * 1000, personality="q" * 600,
                      look_description="r" * 700, speech_style="s" * 400)
        with i18n.override("en"):
            mate = imprison()
            fields = made[0] if made else {}
            check("英語: 名前は 40 字まで残す（立ち絵のフォルダ名なので上限はある）",
                  fields.get("name") == en_name and cellmate.text_limit("name") == 40, fields.get("name"))
            check("英語: profile 900・personality 500・look_description 600・口調 300",
                  len(fields.get("profile", "")) == 900 and len(fields.get("personality", "")) == 500
                  and len(fields.get("look_description", "")) == 600 and len(fields.get("speech_style", "")) == 300,
                  {k: len(str(v)) for k, v in fields.items()})
            check("英語: 罪状は控えに全文", mate.get("crime") == en_crime.strip(), mate.get("crime"))
            check("英語: 関係の印は英語の語",
                  fields.get("relationship", {}).get("player", {}).get("relationship") == ["Cellmate"],
                  fields.get("relationship"))
            note = notes({"app": app, "npc_id": "88", "lang": "en"}) or ""
            check("英語: 会話の文脈の罪状は 150 字で切る", "convicted of {}.".format(en_crime[:150]) in note
                  and en_crime[:151] not in note, note)
        # 前の版は表に無い言語の関係の印を原文（日本語）にしていた。今は英語の語（TECH.md §5.17 の落とし先）
        with i18n.override("zh-Hant"):
            imprison()
            fields = made[0] if made else {}
        check("表に無い言語の関係の印は英語の語",
              fields.get("relationship", {}).get("player", {}).get("relationship") == ["Cellmate"],
              fields.get("relationship"))
        check("表に無い言語の欄は英語の値", cellmate.text_limit("name", "ru") == 40
              and cellmate.text_limit("profile", "ja") == 400)
        check("表に無い言語の罪状は英語の値で切る", cellmate.crime_for_note("x" * 200, "ru") == "x" * 150)
        check("日本語の罪状は 60 字で切る", cellmate.crime_for_note("x" * 100, "ja") == "x" * 60)
    finally:
        for holder, name, fn in real:
            setattr(holder, name, fn)


def scene_acquittal():
    print("無罪")
    judge = "【裁判】\n'主人公'の釈明は'あの夜は宿に居た。宿の主人が証人だ'です。\n判決を下してください。"
    check("判事の頼みから釈明を取り出す", trial.plea_of(judge) == "あの夜は宿に居た。宿の主人が証人だ",
          trial.plea_of(judge))
    check("釈明が無ければ None", trial.plea_of("判決を下してください") is None and trial.plea_of(None) is None)
    prison = {"sentencing_request": {"type": "imprisonment", "years": 15}}
    death = {"sentencing_request": {"type": trial.DEATH_PENALTY_TYPE}}
    plea = "あの夜は宿に居た。宿の主人が証人だ"
    check("書いた釈明があり懲役の求刑なら開く", trial.acquittal_open(plea, prison, effects(), 10)[0])
    check("素のボタンの文言だけでは開かない",
          not trial.acquittal_open("濡れ衣だ", prison, effects(), 0)[0]
          and not trial.acquittal_open("わかりました", prison, effects(), 0)[0])
    check("字数が足りなければ開かない", not trial.acquittal_open("無実だ", prison, effects(), 10)[0])
    check("死刑の求刑では開かない", not trial.acquittal_open(plea, death, effects(), 10)[0])
    check("贈賄が露見した回は開かない", not trial.acquittal_open(plea, prison, effects(bribe="caught"), 10)[0])
    check("弁護人・司法取引・受け取られた袖の下は無罪の道に関わらない",
          trial.acquittal_open(plea, prison, effects(lawyer=True, plea=True, bribe="ok"), 10)[0])
    check("懲役0年が無罪", trial.acquitted("imprisonment", 0)
          and not trial.acquitted("imprisonment", 1) and not trial.acquitted("death", None))
    check("懲役0年の判決の画面を読める", trial.verdict_of(
        [button(trial.PRISON_SPEC, [0, "罪", "出来事"])], spec_name, spec_args) == ("imprisonment", 0))
    check("判事への一文は弁護人を無罪の根拠にしない", "弁護人" in trial.NOTE_ACQUIT and "根拠にならない" in trial.NOTE_ACQUIT)


def scene_english():
    print("== 英語の表示（lang/en.json）。ログは原文、プロンプトに足す文はプロンプトの言語の文")
    from instantale_modloader import i18n
    underworld = importlib.import_module("crime_overhaul_trial_parts.underworld")
    smuggling = underworld.KIND_BY_KEY["smuggling"]
    with i18n.override("en"):
        check("改めた判決の1文",
              trial.verdict_line("death", None, "imprisonment", 11, [trial.REASON_LAWYER], 5)
              == "(Because the lawyer's objection was upheld, the verdict was changed from "
                 "the death penalty to 11 years in prison)",
              trial.verdict_line("death", None, "imprisonment", 11, [trial.REASON_LAWYER], 5))
        line = trial.verdict_line("imprisonment", 12, "imprisonment", 14,
                                  [trial.REASON_LAWYER, trial.REASON_PLEA, trial.REASON_CAUGHT], 5)
        check("理由を並べ、贈賄の分を分けて知らせる",
              "upheld, the plea deal was taken into account, the verdict" in line
              and "to 9 years in prison." in line and "grew to 14 years in prison)" in line, line)
        check("台詞の割合: 7割は 70%", fence.rate_label(70) == "70%", fence.rate_label(70))
        check("台詞の割合: 半端は % のまま", fence.rate_label(65) == "65%")
        check("ボタン（埋め込みつき）", encounter.t(encounter.LABEL, cost="1,000", chance=40)
              == "Bribe (1,000G, 40% chance)")
        check("裏の仕事の種類の呼び名（同じ MOD の表）", trial.t(smuggling["name"]) == "smuggling")
        check("ログの刑の言い方は原文", trial.sentence_text("imprisonment", 3) == "懲役3年")
        check("判事への一文はプロンプトの言語（英語）の文",
              trial.judge_notes({"lawyer": True}) == (
                  "【Defense counsel】The defendant has a lawyer who is pleading for leniency. "
                  "Do not choose the death penalty; sentence the defendant to prison. "
                  "Make the sentence lighter than the prosecutor's request."))
        check("言語を渡せばその言語の文（日本語は原文）", trial.judge_notes({"lawyer": True}, "ja") == trial.NOTE_LAWYER)
    check("日本語の表示では判事への一文は原文", trial.judge_notes({"lawyer": True}) == trial.NOTE_LAWYER)
    check("日本語では原文のまま", fence.rate_label(70) == "7割"
          and trial.verdict_line("death", None, "imprisonment", 11, [trial.REASON_LAWYER], 5)
          == "（弁護人の異議が通り、判決は死刑から懲役11年に改められた）")
    check("日本語: 生成のプロンプトに入る種類の名前は原文", "「密輸」" in underworld.brief(smuggling, "町", "主"))


def scene_english_world():
    """英語の世界（ゲームの訳の表を偽のモジュールで置く）。プロンプトとゲームのデータに入る文は英語にする。"""
    print("== 英語の世界（偽のゲームの訳の表）。プロンプト・品・関係の語・照合")
    import re
    from instantale_modloader import i18n, items, llm
    underworld = importlib.import_module("crime_overhaul_trial_parts.underworld")
    jailbreak = importlib.import_module("crime_overhaul_trial_parts.jailbreak")
    smuggling = underworld.KIND_BY_KEY["smuggling"]
    bs = chr(92)
    texts = {"わかりました": {"ja": "わかりました", "en": "Understood"},
             "濡れ衣だ": {"ja": "濡れ衣だ", "en": "I've been framed"},
             "警戒心がある": {"ja": "警戒心がある", "en": "Wary"},
             "攻撃力": {"ja": "攻撃力", "en": "Attack"},
             "買価": {"ja": "買価", "en": "Buy Price"},
             "防御力": {"ja": "防御力", "en": "Defense"}}
    patterns = [(re.compile(underworld.REWARD_PATTERN),
                 {"ja": bs + "1ゴールドの報酬を受け取った。", "en": "You received a reward of " + bs + "1 gold."})]

    def tr(text):
        row = texts.get(text)
        return (row.get("en") or text) if row else text

    ja_brief = underworld.brief(smuggling, "この街", None)
    ja_note = underworld.note(smuggling, "町", 5, 10, 30)
    ja_circumstances = trial.circumstances(20, 35, ["霧を晴らした", "", "盗賊を退けた"])
    check("日本語: 情状の段は今までの文", ja_circumstances == (
        "【情状】\n- 手配の重さ: この土地 20・全ての土地の合計 35（重いほど罪が重い）\n"
        "- この土地での活躍: 霧を晴らした / 盗賊を退けた"), ja_circumstances)
    check("日本語: 目印は原文", trial.judge_mark() == trial.JUDGE_MARK
          and trial.prosecutor_mark() == trial.PROSECUTOR_MARK)
    check("日本語: 判事・無罪の一文は原文", trial.acquit_note() == trial.NOTE_ACQUIT
          and trial.judge_notes({"plea": True, "bribe": "caught"}) == trial.NOTE_PLEA + "\n" + trial.NOTE_CAUGHT)
    check("日本語: 釈明の字数は設定の値のまま", trial.plea_min_chars(10) == 10
          and trial.acquittal_open("無実だ", 5, effects(), 10) == (False, "plea shorter than 10"))
    ja_broken = "- 人生ログの全体象: <scripts.characters.Character object at 0x00ABCDEF>\n"
    check("日本語: 人生の記録の直し", trial.fix_life_log(ja_broken, "記録") == ("- 人生ログの全体象: 記録\n", True))
    ja_data = jailbreak.improvised_data(jailbreak.IMPROVISED[0], 7)
    check("日本語: 品の鍵と名前は原文", ja_data["attributes"] == {"item_detail": "small_weapon", "攻撃力": 7}
          and ja_data["name"] == "研いだ鉄片", ja_data)
    check("日本語: 報酬の文の額", underworld.reward_amount("1,200ゴールドの報酬を受け取った。") == 1200)
    saved = sys.modules.get("scripts.languages")
    sys.modules["scripts.languages"] = types.SimpleNamespace(language="en", tr=tr, translate_dict=texts,
                                                             pattern_dict=patterns)
    i18n.reset()
    try:
        with i18n.override("en"):
            brief = underworld.brief(smuggling, "この街", None)
            check("英語: 裏の仕事の頼みは英語（既定の呼び名も英語）",
                  brief.startswith("\n\n[Underworld Job]") and "\"Smuggling\"" in brief
                  and "this town" in brief and "a figure who will not reveal" in brief
                  and "「" not in brief, brief)
            note = underworld.note(smuggling, "Rivertown", 5, 10, 30)
            check("英語: 依頼の概要の1行は英語", note == (
                "\n\n[Underworld job: Smuggling] The reward is 5x the going rate. If evidence is left behind, "
                "your lawfulness in Rivertown drops by 10. It will be withdrawn 30 days after it was brought in."), note)
            check("どの言語の1行も二重に足さない", underworld.has_note("..." + note)
                  and underworld.has_note("..." + ja_note) and not underworld.has_note("..."))
            check("掲示板に渡す概要は、足した1行と写った見出しを除く", [underworld.without_note(text) for text in (
                "荷を運ぶ。" + ja_note, "Carry it." + note, "【裏の仕事】荷を運ぶ。" + ja_note,
                "【裏の仕事・非公開】荷を運ぶ。", "[Underworld Job] Carry it." + note)]
                  == ["荷を運ぶ。", "Carry it.", "荷を運ぶ。", "荷を運ぶ。", "Carry it."])
            check("前の版の1行も除く", underworld.without_note(
                "荷を運ぶ。\n\n【裏の仕事：密輸】報酬は表の相場の5倍。片付ければ町で手配される（手配度 -10）。"
                "持ち込まれてから30日で取り下げられる。") == "荷を運ぶ。")
            check("足した1行だけの概要は空になる", [underworld.without_note(text) for text in (
                ja_note, note, "【裏の仕事】" + ja_note)] == ["", "", ""], underworld.without_note(ja_note))
            check("足した1行と同じ形の見出しが写っていても、本文は残す", [underworld.without_note(text) for text in (
                "【裏の仕事：密輸】荷を運ぶ。", "【裏の仕事：密輸】荷を運ぶ。" + ja_note)] == ["荷を運ぶ。", "荷を運ぶ。"])
            check("関わりの無い見出しと、文の途中の見出しは残す", [underworld.without_note(text) for text in (
                "【討伐依頼】狼を狩る。", "荷を運ぶ。【裏の仕事】", None)]
                  == ["【討伐依頼】狼を狩る。", "荷を運ぶ。【裏の仕事】", ""])
            check("英語: 報酬の文の額（ゲームの訳の形）",
                  underworld.reward_amount("You received a reward of 450 gold.") == 450
                  and underworld.reward_amount("You received 450 gold.") is None)
            check("英語でも日本語の報酬の文は読む", underworld.reward_amount("1,200ゴールドの報酬を受け取った。") == 1200)
            rescue_brief = rescue.brief_text("Mira", rescue.TOWN_FALLBACK)
            check("英語: 処刑場からの脱出の頼みは英語", rescue_brief.startswith(
                "\n\n[Escape from the Execution Ground]") and "this town" in rescue_brief
                and "Mira" in rescue_brief, rescue_brief)
            check("英語: 素のボタンの訳の文言だけでは無罪の道を開かない",
                  trial.acquittal_open("I've been framed", 5, effects(), 1) == (False, "no written plea")
                  and trial.is_button_plea("Understood") and not trial.is_button_plea("I was home all night"))
            # 目印と形はゲームの英語の求刑（get_sentence_sought）・判決（sentence_generator）のプロンプトの実物
            en_judge = ("The prosecutor's sentencing request is '{'prosecutor_statement': \"A thief's end.\", "
                        "'sentencing_request': {'type': 'imprisonment', 'years': 20}}'.\n"
                        "'Test Hero's explanation is 'I only arrived this week. I harmed no one.'.\n"
                        "【Criminal act】\n- Name: Theft\n"
                        "- Overview of life log: <scripts.characters.Character object at 0x000002B29C7920E0>\n")
            check("英語: 判事の頼みの目印", trial.judge_mark() in en_judge and trial.judge_mark() != trial.JUDGE_MARK)
            en_prosecutor = (
                "Using the information below, judge the crime harshly and decide the content of the prosecutor's "
                "sentencing request. The line of dialogue must be in a frank, straightforward tone, no more than "
                "about 12 words, and must include a specific sentencing request (e.g., 'Given the extreme "
                "viciousness of this crime, I seek 20 years in prison!').")
            check("英語: 検察の頼みの目印", trial.prosecutor_mark() in en_prosecutor
                  and trial.prosecutor_mark() not in en_judge
                  and trial.is_prosecutor_request(en_prosecutor) and not trial.is_prosecutor_request(en_judge)
                  and trial.is_judge_request(en_judge) and not trial.is_judge_request(en_prosecutor),
                  trial.prosecutor_marks())
            check("英語: 日本語の目印では英語の頼みと見なさない",
                  not trial.is_judge_request("被告'A'の釈明は'無実だ'です")
                  and not trial.is_prosecutor_request(trial.PROSECUTOR_MARK))
            check("英語: 判事の頼みから釈明を取り出す（行末の '. まで）",
                  trial.plea_of(en_judge) == "I only arrived this week. I harmed no one.", trial.plea_of(en_judge))
            check("英語: 釈明の中の '. では切らない", trial.plea_of(
                "'A's explanation is 'They said 'no'. I left.'.\n【Criminal act】") == "They said 'no'. I left.")
            check("英語: 空の釈明は空", trial.plea_of("'A's explanation is ''.\n") == "")
            check("英語: 素のボタンの訳の文言の釈明は開かない",
                  trial.acquittal_open(trial.plea_of("'A's explanation is 'Understood'.\n"), 5, effects(), 1)
                  == (False, "no written plea"))
            fixed, did = trial.fix_life_log(en_judge, "Arrived by carriage.")
            check("英語: 人生の記録の直し", did and "- Overview of life log: Arrived by carriage.\n" in fixed, fixed)
            check("英語: 日本語の人生の記録の形は英語の頼みでは直さない", trial.fix_life_log(ja_broken, "x")[1] is False)
            en_circumstances = trial.circumstances(20, 35, ["Cleared the fog", "", "Drove off bandits"])
            check("英語: 情状の段は英語の見出しの形", en_circumstances == (
                "【Circumstances】\n- Wanted severity: 20 in this area, 35 across all areas combined "
                "(the higher it is, the graver the crime)\n"
                "- Accomplishments in this area: Cleared the fog / Drove off bandits"), en_circumstances)
            notes = trial.judge_notes({"lawyer": True, "plea": True, "bribe": "ok"}) + "\n" + trial.acquit_note()
            check("英語: 判事への一文は英語（日本語の字が無い）",
                  notes.count("【") == 4 and not re.search("[぀-ヿ一-鿿]", notes.replace("【", "")
                                                           .replace("】", "")), notes)
            check("英語: 釈明の字数は設定の3倍の字", trial.plea_min_chars(10) == 30
                  and trial.acquittal_open("I am innocent.", 5, effects(), 10) == (False, "plea shorter than 30")
                  and trial.acquittal_open("I was at the inn all night; ask the innkeeper.", 5, effects(), 10)[0])
            check("英語: 設定 0 は英語でも 0", trial.plea_min_chars(0) == 0)
            data = jailbreak.improvised_data(jailbreak.IMPROVISED[0], 7)
            check("英語: 即席の品の鍵はゲームの訳、名前と説明は英語",
                  data["attributes"] == {"item_detail": "small_weapon", "Attack": 7}
                  and data["name"] == "Sharpened iron shard" and "cell wall" in data["description"], data)
            check("英語: 品の鍵はゲームの訳でも能力値を読める", items.attr_get(data["attributes"], "攻撃力") == 7)
            check("英語: 買値はゲームの訳の鍵でも読む", rules.buy_price({"attributes": {"Buy Price": 30}}) == 30,
                  rules.buy_price({"attributes": {"Buy Price": 30}}))
            check("英語: 同房の囚人の関係の語", llm.for_language(cellmate.RELATION_TAGS) == "Cellmate"
                  and i18n.game("警戒心がある") == "Wary")
            words = {"jailed": cellmate.t(cellmate.NOTE_JAILED), "free": cellmate.t(cellmate.NOTE_FREE)}
            check("英語: 同房の囚人の会話の文脈は英語", words["jailed"].startswith("[Cellmate] ")
                  and "{town}" in words["jailed"] and "{player}" in words["free"], words)
    finally:
        if saved is None:
            sys.modules.pop("scripts.languages", None)
        else:
            sys.modules["scripts.languages"] = saved
        i18n.reset()
    check("日本語: 頼みは英語の後も同じ", underworld.brief(smuggling, "この街", None) == ja_brief)
    check("日本語: 情状の段は英語の後も同じ",
          trial.circumstances(20, 35, ["霧を晴らした", "", "盗賊を退けた"]) == ja_circumstances)
    check("日本語: 素のボタンの文言だけでは無罪の道を開かない",
          trial.acquittal_open("濡れ衣だ", 5, effects(), 1) == (False, "no written plea"))
    check("日本語: 同房の囚人の会話の文脈は原文", cellmate.t(cellmate.NOTE_JAILED, _lang="ja") == cellmate.NOTE_JAILED)


def main():
    scene_verdict()
    scene_adjust()
    scene_acquittal()
    scene_prompt()
    scene_capture()
    scene_stolen()
    scene_cellmate()
    scene_cellmate_abort()
    scene_cellmate_mod_npc()
    scene_cellmate_input()
    scene_cellmate_limits()
    scene_english()
    scene_english_world()
    print()
    if failures:
        print("FAILED: {}".format(failures))
        return 1
    print("all ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
