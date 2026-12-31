# -*- coding: utf-8 -*-
"""依頼の一覧を「依頼掲示板」の画面で見せる。遊ぶ側の仕様は DOC.md。

    ギルドの「クエスト」/ 裏の事務所の「裏の依頼掲示板」
        → ゲームの選択肢の上に、掲示板の画面を重ねる（左: 貼り紙 / 右: 選んだ依頼）

決まりは `rules.py`、絵は `pictures.py`、画面は `window.py`。

##### ゲームのどこに触るか

- 一覧は自分で作らない。ゲームとほかの MOD が組み終えた `app.buttons` を読んで描き、押されたら同じボタンを押す。
  隠す・並べ替える MOD の結果がそのまま画面に乗る。題は依頼の題を出し、ボタンの文言に足された文は出さない
- 見るのは `choices` の窓口の `after`（組み直しのたび。別スレッドからも来るので、描くのは次のフレーム以降）。
  一覧が掲示板でなくなれば画面を閉じる
- 「受ける」は、依頼のボタンを押し、並んだ受注の選択肢（`QuestStartManager`）の「受ける」も続けて押す。
  その間は画面を出さない。並ばなければゲームの画面に任せる
- 依頼を探すボタンは、画面を開いたまま押す。ゲームが生成している間は、押した時の一覧に「依頼を生成中…」の枠を足して見せ、
  一覧が戻ったら描き直す。その間は受ける・探すを受け付けず、行き先の絵も新しくは描き始めない
- 裏の一覧・報酬の倍率・減るスタミナ・受ける前に選べること（証拠隠滅）は、ローダの窓口 `board` から、街の出来事とほかの冒険者の狙いは `quest_claims` から読む
- 行き先の絵がまだ無ければ、選んでいる依頼から順に、入口の絵を裏で1枚ずつ描く（ローダの `imagegen.draw_background`）。
  描くのは掲示板を開いている間だけで、置き場はゲームが着いた時に描くのと同じ
- セーブには書き込まない（控えも持たない）
"""
import os
import sys
import time

from instantale_modloader import board, choices, frames, i18n, imagegen, jobs, panels, quest_claims, saves, \
    state as loader_state, text_filters, ui

from . import rules, window

t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること。`tools/check_mods.py` が AST で突き合わせる）
ENABLED = True                 # 依頼の一覧を掲示板の画面で開く。切るとゲームの選択肢のまま
DRAW_PICTURES = True           # 行き先の絵がまだ無い依頼は、掲示板を開いている間に入口の絵を描く

# ---- 文（原文に印を付け、画面に出す所で `t()` で引く。TECH.md §5.17）
TITLE = i18n.mark("依頼掲示板")
TAKE_LABEL = i18n.mark("受ける")
TAG_STORY = i18n.mark("メインストーリー")
TAG_DAYS = i18n.mark("あと{days}日")
TAG_AIMED = i18n.mark("{name}が狙っている")
HEAD_STAMINA = i18n.mark("スタミナ")
HEAD_LEVEL = "Lv"
MONEY = "{}G"

# ---- コード側の決まり
OWNER = "931_quest_board"
LOG_BASENAME = "quest_board.log"
STORE_ATTR = "_instantale_quest_board"
CHOICE_SPEC, SEARCH_SPEC, START_SPEC = "QuestChoiceManager", "QuestSearchManager", "QuestStartManager"
TOWN_QUEST = "settlement_quest"
FUNCTIONS_MODULE = "scripts.functions"
#: 手が空くのを見る間隔と、諦めるまで（秒）。依頼の生成は長いので、その間は待つ。
POLL, IDLE_WAIT = 0.1, 240
#: 「受ける」が並ぶのを待つ秒数と、断られて一覧に戻ったとみなすまでの秒数。どちらも手が空いてから数える。
TAKE_WAIT, TAKE_BACK = 20, 1.5
#: 依頼を探した後、手が空いても一覧が変わらないとき、見つからなかったとみなすまでの秒数。
SEARCH_BACK = 1.5
#: 画面の上に出す知らせの行数（一覧が出る前に本文へ出た、いちばん新しい行）。
NOTICE_LINES = 2
NOTICE_KEEP = 20


def _store():
    """世代をまたぐ入れ物。プロセスに1つ。

    `window` は開いている画面、`quiet` は自分で閉じている間（「やめる」を押さない）、`painter` は絵を描くワーカー、
    `drawing` はいま描いている絵の鍵。
    注入し直しで前の世代の画面を閉じるときも、前の世代の関数が `quiet` を見る。描きかけの絵も世代をまたぐ。
    """
    return loader_state.process_store(STORE_ATTR, {"window": None, "quiet": False, "painter": None, "drawing": None})


def _number(value):
    return value if frames.is_number(value) else None


def read_board(app):
    """いまの選択肢が依頼の一覧なら、その中身。違えば None。

    `quests` は `(ボタンの番号, 依頼の種類, 依頼の id, 文言)`、`others` は `(番号, 文言, 依頼を探すボタンか)`、
    `close` は「やめる」の番号（無ければ None）、`listing` は MOD の一覧なら窓口 `board` の辞書。
    """
    buttons = getattr(app, "buttons", None)
    if not isinstance(buttons, list):
        return None
    listing = board.listing(app)
    quests, others, backs, search = [], [], [], False
    for index, entry in enumerate(list(buttons)):
        if not isinstance(entry, dict):
            continue
        text = entry.get("text") if isinstance(entry.get("text"), str) else ""
        name, args = ui.spec_cls_name(entry), ui.spec_args(entry) or []
        if name == CHOICE_SPEC and len(args) >= 2:
            quests.append((index, str(args[0]), str(args[1]), text))
        elif name == SEARCH_SPEC:
            search = True
            others.append((index, text, True))
        elif name == ui.SAFE_CLS:
            backs.append((index, text, choices.ours(entry) or ui.Screen.marked_by_a_mod(entry)))
        else:
            others.append((index, text, False))
    if not quests and not search and listing is None:
        return None
    # 「やめる」はゲームのボタン。MOD だけの一覧では全部が MOD のボタンなので、最後のもの
    own = [row for row in backs if not row[2]] or backs
    close = own[-1][0] if own else None
    wanted = (listing or {}).get("search")
    others += [(index, text, bool(wanted) and text == wanted) for index, text, _mod in backs if index != close]
    return {"quests": quests, "others": sorted(others), "close": close, "listing": listing}


def quest_of(app, quest_type, quest_id):
    """一覧のボタンが指す依頼。ストーリークエストは別の表にあり、id が街の依頼と重なる（GAME.md §2.9）。"""
    return (ui.quest_of if quest_type == TOWN_QUEST else ui.story_quest_of)(app, quest_id)


def reward_of(difficulty, mult):
    """報酬の額。ゲームの表が引けなければ None。"""
    reward = getattr(sys.modules.get(FUNCTIONS_MODULE), "get_quest_reward", None)
    if not callable(reward) or difficulty is None:
        return None
    value = _number(reward(difficulty))
    return int(round(int(value) * mult)) if value is not None else None


def picture_in(app, kind, names, filename):
    """世界の絵のうち、`names` の順で最初に見つかったもの。"""
    base = os.path.join(saves.worlds_dir(), loader_state.world_key(app), kind)
    for name in names:
        path = rules.inside(base, name, filename)
        if path is not None and os.path.isfile(path):
            return path
    return None


def urgent_of(row):
    """急ぎの行（窓口 `quest_claims`）を、札と添え文にする。何の急ぎかの無い行は札を出さない。"""
    kind, why = row.get("kind"), row.get("why")
    if not kind:
        return None
    return {"tag": "{}: {}".format(kind, why) if why else kind, "note": row.get("note") or ""}


def press(app, index):
    """`app.buttons` の `index` 番目を押す。

    ゲームは押された枠の番号を `display_button_map` で引き直す（GAME.md §2.2）。
    いまのページに出ていないボタンは、押す間だけ地図の1枠目をそのボタンに向ける。
    """
    shown = getattr(app, "display_button_map", None)
    if not isinstance(shown, (list, tuple)):
        app.on_button_press(index)
        return
    for slot, mapped in enumerate(shown):
        if not isinstance(mapped, bool) and mapped == index:
            app.on_button_press(slot)
            return
    pointed = [index]
    app.display_button_map = pointed
    try:
        app.on_button_press(0)
    finally:
        if app.display_button_map is pointed:
            app.display_button_map = shown


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    store = _store()
    screen = ui.Screen(ctx, write, tag="quest board")
    shown = panels.Toggle(store, key="window", log_exc=lambda text: ctx.log_exc("quest board: " + text))
    #: `taking` は受けている最中の依頼、`known` は開いている掲示板の依頼の鍵（増えた依頼を選ぶため。離れたら忘れる）、
    #: `waiting` は手が空くのを待つ期限、`wanted` は開いている掲示板で絵の無い行き先（鍵 → 仕事。描く順に並ぶ）、
    #: `stuck` は絵を描けなかった（掲示板から離れるまで次を描かない）、`painted` は描いた絵の場所（鍵 → パス）、
    #: `leaving` は閉じた後に「やめる」を押すのを待つ期限、
    #: `searching` は依頼を探している最中（`found` は押した時の一覧、`index` は押したボタン、`back` は諦める時刻）。
    view = {"taking": None, "selected": None, "known": None, "waiting": None, "wanted": {}, "stuck": False,
            "painted": {}, "leaving": None, "searching": None}
    heard = []                      # 前の押下より後に本文へ出た行

    def forget():
        """掲示板から離れた。次に開いたときは、最初の依頼を選び、描けなかった絵ももう一度試す。"""
        painted = {key: path for key, path in dict(view["painted"]).items() if os.path.isfile(path)}
        view.update(wanted={}, stuck=False, known=None, selected=None, painted=painted)

    def hide():
        """画面だけを閉じる。"""
        view["wanted"] = {}
        store["quiet"] = True
        try:
            shown.close()
        finally:
            store["quiet"] = False

    # ------------------------------------------------------------ 行き先の絵
    def draw_all(_job):
        """絵の無い行き先を1枚ずつ描く（裏のスレッド）。次に描く物は1枚ごとに選び直す（選ばれた依頼を先に）。

        掲示板が閉じれば `wanted` が空になり、そこで止まる。
        """
        while not view["stuck"] and not ctx.superseded():
            job = next((job for key, job in view["wanted"].items() if key not in view["painted"]), None)
            if job is None:
                return
            draw(job)
            drawn()

    def draw(job):
        started, path = time.monotonic(), None
        store["drawing"] = job["key"]
        try:
            path = imagegen.draw_background(job["world"], job["area"], job["place"])
            if path is not None:
                view["painted"][job["key"]] = path
        finally:
            if path is None and job["key"] in view["wanted"]:
                view["stuck"] = True        # 離れた後に失敗した分は、開き直した掲示板に持ち込まない
            store["drawing"] = None
            write("picture of {!r}: {} ({:.1f}s)".format(
                job["place"], "drawn" if path else "WARN could not draw", time.monotonic() - started))

    def drawn(_job=None):
        screen.schedule(redraw)

    def redraw():
        app = ui.find_app()
        if shown.current() is None or view["taking"] is not None:
            return
        if view["searching"] is not None:
            sync(app)                       # 一覧が戻るのを待たずに、描けた絵を出す
        else:
            watch(app)

    painter = store["painter"] = jobs.rebind(
        store["painter"] or jobs.Worker(ctx, draw_all, name="quest_board_pictures", label="quest board picture",
                                        write=write, key=lambda _job: "pictures", on_done=drawn),
        ctx, draw_all, write, on_done=drawn)

    def picture_job(app, area):
        """行き先の入口の絵を描く仕事。場所の名前が無ければ None。"""
        world = frames.attr(getattr(app, "world", None), "name", None)
        name = area.get("name") if isinstance(area, dict) else None
        if not world or not name:
            return None
        place = rules.ENTRANCE.format(name, i18n.game(rules.ENTRANCES[0]))
        return {"key": (world, place), "world": world, "area": name, "place": place}

    def want_pictures(app, quests):
        """絵の無い依頼の行き先を、選んでいる依頼から順に描かせる。

        描いている途中の絵は、ファイルがあってもまだ使わない。
        一度描いた絵は、名前から場所を引けなくても（区切りの入った名前など）描いた場所のものを使い、描き直さない。
        """
        wanted = {}
        can_draw = DRAW_PICTURES and not view["stuck"] and imagegen.background_module() is not None
        for quest in sorted(quests, key=lambda row: not row["selected"]):
            job = picture_job(app, quest.pop("area"))
            if job is None:
                continue
            if not quest["picture"] and job["key"] in view["painted"]:
                path = view["painted"][job["key"]]
                quest["picture"] = path if os.path.isfile(path) else None
                continue
            if not can_draw or (quest["picture"] and store["drawing"] != job["key"]):
                continue
            quest.update(picture=None, drawing=True)
            wanted.setdefault(job["key"], job)
        if view["searching"] is not None:
            wanted = {}                         # 依頼の生成と取り合わない。描きかけの1枚で止め、一覧が戻ったら続ける
        view["wanted"] = wanted                 # 裏のスレッドが読むので、組み終えてから差し替える
        if wanted:
            painter.enqueue({})

    # ------------------------------------------------------------ 中身を組む
    def quest_row(app, quest_type, quest_id, text, player, urgent, aimed):
        quest = quest_of(app, quest_type, quest_id)
        town = quest_type == TOWN_QUEST
        notes = board.notes(app, quest_id, story=not town)
        title = ui.quest_value(quest, "quest_title") or text
        area = ui.quest_value(quest, "area") or {}
        difficulty = _number(ui.quest_value(quest, "difficulty"))
        tags = []
        if not town:
            tags.append((t(TAG_STORY), "gold"))
        if notes["kind"]:
            tags.append((notes["kind"], None))
        hurry = urgent.get(quest_id) if town else None
        if hurry:
            tags.append((hurry["tag"], "loss"))
        if town and aimed.get(quest_id):
            tags.append((t(TAG_AIMED, name=aimed[quest_id]), "loss"))
        if notes["days"] is not None:
            tags.append((t(TAG_DAYS, days=int(notes["days"])), None))
        reward = reward_of(difficulty, notes["mult"])
        options, paid = [], 0
        for row in notes["options"]:
            fee = board.fee(reward, row["pct"])
            paid += fee if row["on"] else 0
            options.append({"text": row["text"], "note": row["note"], "on": row["on"], "press": row["press"],
                            "fee": "-" + ui.rewrite_coins(MONEY.format(ui.money(fee))) if fee else ""})
        if reward is not None:
            reward = max(0, reward - paid)
        cost = notes["stamina"]
        if cost is None and player["now"] is not None and player["most"]:
            cost = rules.game_cost(player["now"], player["most"])
        return {"key": (quest_type, quest_id), "title": title, "tags": tags, "urgent": hurry, "area": area,
                "place": area.get("name") if isinstance(area, dict) else "",
                "client": ui.quest_value(quest, "client_name"),
                "summary": notes["summary"] if notes["summary"] is not None
                else ui.quest_value(quest, "request_summary") or "",
                "statements": rules.statements(ui.quest_value(quest, "client_statement")),
                "difficulty": int(difficulty) if difficulty is not None else None,
                "level": int(player["level"]) if player["level"] is not None else None,
                "reward": ui.rewrite_coins(MONEY.format(ui.money(reward))) if reward is not None else "",
                "cost": int(cost) if cost else None, "rows": notes["rows"], "options": options,
                "danger": rules.danger(difficulty, player["level"]), "drawing": False,
                "picture": picture_in(app, "backgrounds", rules.entrances(area), "image.png")}

    def model_of(app, found):
        hero = getattr(app, "player", None)
        player = {"level": _number(frames.attr(hero, "experience_level", None)),
                  "now": _number(frames.attr(hero, "physical_integrity", None)),
                  "most": _number(frames.attr(hero, "max_physical_integrity", None))}
        urgent = {row["quest"]: urgent_of(row) for row in quest_claims.urgent(app)}
        # 主人公のほかに狙っている冒険者の名前
        aimed = {row["quest"]: row.get("by") for row in quest_claims.claims(app, quest_claims.AIMING)}
        quests = [quest_row(app, quest_type, quest_id, text, player, urgent, aimed)
                  for _index, quest_type, quest_id, text in found["quests"]]
        keys = [quest["key"] for quest in quests]
        fresh = [key for key in keys if key not in view["known"]] if view["known"] is not None else []
        if fresh:
            view["selected"] = fresh[-1]            # 探して増えた依頼
        elif view["selected"] not in keys:
            view["selected"] = keys[0] if keys else None
        view["known"] = keys
        for quest in quests:
            quest["selected"] = quest["key"] == view["selected"]
        want_pictures(app, quests)
        state = []
        if player["level"] is not None:
            state.append((HEAD_LEVEL, "{}".format(int(player["level"])), None))
        if player["now"] is not None and player["most"]:
            state.append((t(HEAD_STAMINA), "{}/{}".format(int(player["now"]), int(player["most"])), None))
        searching = view["searching"]
        making = searching["index"] if searching is not None else None
        return {"quests": quests, "state": state, "busy": searching is not None, "notices": heard[-NOTICE_LINES:],
                "subtitle": ui.facility_name(app, ui.current_facility(app), limit=None),
                "others": [{"index": index, "text": text, "plus": plus, "making": index == making}
                           for index, text, plus in found["others"]],
                "accept": t(TAKE_LABEL)}

    # ------------------------------------------------------------ 開く・描き直す・閉じる
    def sync(app):
        """いまの選択肢に画面を合わせる。掲示板でなければ閉じる。"""
        if view["taking"] is not None or view["leaving"] is not None:
            return
        if view["searching"] is not None:
            win = shown.current()
            if win is not None:
                win.render(model_of(app, view["searching"]["found"]))
            return
        found = read_board(app) if ENABLED and choices.ready(app) and ui.find_hud(app) is not None else None
        if found is None:
            hide()
            forget()
            return
        win = shown.current()
        if win is not None:
            win.render(model_of(app, found))
            return

        def opener(_app, on_dismiss):
            def closed():
                on_dismiss()
                # 探している間に閉じたときは「やめる」を押さない。見つかった依頼は、開き直した画面で見せる
                if not store["quiet"] and view["searching"] is None:
                    screen.guarded(lambda: leave(app))
            title = (found["listing"] or {}).get("title") or t(TITLE)
            return window.BoardWindow(app, model_of(app, found), handlers, title=title, on_dismiss=closed)
        if shown.open(app, opener) is not None:
            write("opened with {} quest(s){}".format(
                len(found["quests"]), " for " + found["listing"]["owner"] if found["listing"] else ""))

    def watch(app):
        """手が空くのを待ってから `sync`。待っている間に頼まれた分は、最後の1回にまとめる。"""
        fresh = view["waiting"] is None
        view["waiting"] = time.monotonic() + IDLE_WAIT
        if fresh:
            screen.schedule(lambda: tick(app))

    def searched(app):
        """探し終えて一覧が戻ったか。探していなければ真。

        生成が終わってから一覧が並ぶまでに、手が空いて見える間がある。
        一覧が増えるのを待ち、増えないまま `SEARCH_BACK` 秒たてば、見つからなかったとみなす。
        """
        searching = view["searching"]
        if searching is None:
            return True
        now = time.monotonic()
        if searching["busy"]:
            searching.update(busy=False, back=now + SEARCH_BACK)
        found = read_board(app) if choices.ready(app) else None
        return now > searching["back"] or (
            found is not None and [row[1:3] for row in found["quests"]]
            != [row[1:3] for row in searching["found"]["quests"]])

    def tick(app):
        if ctx.superseded():
            view["waiting"] = None
            return
        busy = ui.busy_signals(app)
        if busy and view["searching"] is not None:
            view["searching"]["busy"] = True
        if (busy or not searched(app)) and time.monotonic() < view["waiting"]:
            screen.schedule(lambda: tick(app), POLL)
            return
        view["waiting"] = view["searching"] = None
        sync(app)

    def after(app):
        """選択肢の組み直しの後。掲示板と関わりの無い組み直しでは何もしない。"""
        if view["taking"] is None and view["leaving"] is None \
                and (shown.current() is not None or (ENABLED and read_board(app) is not None)):
            watch(app)

    # ------------------------------------------------------------ 押す
    def index_of(app, key):
        found = read_board(app)
        return next((row[0] for row in (found or {}).get("quests", ()) if (row[1], row[2]) == key), None)

    def leave(app):
        """×・枠の外で閉じた。一覧の「やめる」を押してゲームの選択肢も戻す。"""
        forget()
        view["leaving"] = time.monotonic() + IDLE_WAIT
        step_out(app)

    def step_out(app):
        """手が空くのを待って「やめる」を押す。待っている間は掲示板を開き直さない。"""
        if view["leaving"] is None or ctx.superseded():
            return
        busy = ui.busy_signals(app)
        if busy and time.monotonic() < view["leaving"]:
            screen.schedule(lambda: step_out(app), POLL)
            return
        view["leaving"] = None
        found = read_board(app)
        if found is not None and found["close"] is not None and not busy:
            press(app, found["close"])

    def select(key):
        view["selected"] = key
        sync(ui.find_app())

    def turn(option):
        """受ける前に選べること（窓口 `board` の `options`）を入れ切りする。中身は置いた MOD が持つ。"""
        app = ui.find_app()
        if ui.busy_signals(app) or view["searching"] is not None:
            return
        option(app)
        sync(app)

    def press_other(index):
        app = ui.find_app()
        found = read_board(app)
        row = next((row for row in (found or {}).get("others", ()) if row[0] == index), None)
        if row is None or ui.busy_signals(app) or view["searching"] is not None:
            return
        if row[2]:
            search(app, found, index)
            return
        hide()
        forget()                            # 探すほかは、掲示板から離れるかもしれない
        press(app, index)

    def search(app, found, index):
        """依頼を探すボタンを押す。画面は開いたまま、一覧が戻るまで「依頼を生成中…」を出す。"""
        view["searching"] = {"found": found, "index": index, "busy": False, "back": time.monotonic() + SEARCH_BACK}
        try:
            press(app, index)
        except Exception:
            view["searching"] = None
            raise
        sync(app)
        watch(app)

    def accept(key):
        app = ui.find_app()
        index = index_of(app, key)
        if index is None or ui.busy_signals(app) or view["searching"] is not None:
            return
        hide()
        now = time.monotonic()
        view["taking"] = {"key": key, "until": now + TAKE_WAIT, "back": now + TAKE_BACK, "busy": now + IDLE_WAIT}
        write("taking {} {}".format(*key))
        screen.schedule(lambda: take(app), POLL)
        press(app, index)

    def take(app):
        """受注の選択肢が並んだら「受ける」を押す。並ばなければ、ゲームの画面か掲示板に戻す。

        受注の前に長い本文や生成が挟まっても諦めないよう、手が空いていない間は期限を延ばす（`busy` まで）。
        """
        taking = view["taking"]
        if taking is None or ctx.superseded():
            return
        now = time.monotonic()
        if ui.busy_signals(app):
            if now < taking["busy"]:
                taking.update(until=now + TAKE_WAIT, back=now + TAKE_BACK)
        else:
            for index, entry in enumerate(list(getattr(app, "buttons", None) or [])):
                if ui.spec_cls_name(entry) == START_SPEC \
                        and tuple(str(arg) for arg in (ui.spec_args(entry) or [])[:2]) == taking["key"]:
                    view["taking"] = None
                    forget()
                    press(app, index)
                    return
            if now > taking["back"] and read_board(app) is not None:
                write("the game did not offer {} {}; back to the board".format(*taking["key"]))
                view["taking"] = None
                sync(app)
                return
        if now > taking["until"]:
            write("WARN gave up waiting for the acceptance of {} {}".format(*taking["key"]))
            view["taking"] = None
            watch(app)
            return
        screen.schedule(lambda: take(app), POLL)

    # Kivy の押下から呼ばれる。ここで投げるとゲームごと落ちる
    handlers = {name: (lambda arg, _fn=fn: screen.guarded(lambda: _fn(arg)))
                for name, fn in (("select", select), ("accept", accept), ("press", press_other),
                                 ("option", turn))}

    # ------------------------------------------------------------ 本文の知らせ
    def listen(text, _app):
        """本文に出た行を控える（掲示板の下に隠れるため）。ほかの MOD が直した後の文が来る。"""
        if isinstance(text, str):
            heard.extend(line for line in (line.strip() for line in text.splitlines())
                         if line and not line.endswith(("…", "...")))        # 「探している……」は済んだ知らせ
            del heard[:-NOTICE_KEEP]

    def pressed(_app, _entry, _button_index):
        del heard[:]

    imagegen.take_turns(ctx)
    choices.provide(ctx, screen, after=after, intercept=pressed, owner=OWNER)
    text_filters.on_shown(OWNER, ctx, listen, write=write)
    if store["window"] is not None:
        screen.schedule(hide)           # 注入し直しの前の画面は、前の世代の関数を呼ぶ
    write("ready (enabled={})".format(ENABLED))
