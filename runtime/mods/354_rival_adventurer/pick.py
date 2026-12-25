# -*- coding: utf-8 -*-
"""「ライバルを選ぶ」画面。冒険者の一覧から、ライバルを加える・外す。

`build(ctx, env)` が中身の組み立てと加える・外す処理を返し、`open_window` が描く。画面を開くのは `duel.py`。

- ライバルは `rivalry.MAX_RIVALS` 人まで。抽選で現れるのは最初の1人だけで、2人目からはここで加える
- 外した人の態度と戦績は残り、もう一度選べば続きから始まる。抽選と「おまかせ」では選ばない
- 勝負の途中の相手は外せない。罪を重ねてライバルが止めに来る間と対決の最中は、誰も外せない（`reckoning.holds`）
- 経歴（`profile`）は画面に出さない。本人が隠している事が書かれているため
"""
import types

from instantale_modloader import expressions, i18n, npcs, panels, ui

from . import contest as contests
from . import faces
from . import rivalry

t = i18n.translator(__file__)

TITLE = i18n.mark("ライバルを選ぶ")
COUNT = i18n.mark("いま {count}人　{limit}人まで選べる")
#: 並べ方。
NEAR, TOWNS, HERE = "near", "towns", "here"
MODES = ((NEAR, i18n.mark("レベルの近い順")), (TOWNS, i18n.mark("街ごと")), (HERE, i18n.mark("いま居る街だけ")))
RIVAL_TAG = i18n.mark("ライバル")
LEVEL = i18n.mark("レベル {level}")
LEVELS = i18n.mark("レベル {level}　あなたは {player_level}")
LIVES = i18n.mark("{area}のギルドに居る")
NOT_MET = i18n.mark("まだ話したことが無い")
RECORD = i18n.mark("{stance}　{win}勝{loss}敗")
BEFORE = i18n.mark("前にライバルから外した人。態度と戦績は続きから。")
NO_PORTRAIT = i18n.mark("立ち絵はまだ無い。")
PERSONALITY = i18n.mark("性格")
SPEECH = i18n.mark("話し方")
CHANCE = i18n.mark("依頼を片付ける見込み　")
PERCENT = i18n.mark("{percent}%")
KEPT = i18n.mark("後で外しても、態度と戦績は残る。")
ADD = i18n.mark("ライバルに加える")
REMOVE = i18n.mark("ライバルから外す")
AUTO = i18n.mark("おまかせで1人加える")
FULL = i18n.mark("{limit}人そろっている。加えるには、先に1人外す。")
RUNNING = i18n.mark("勝負の途中なので、終わるまで外せない。")
HELD = i18n.mark("罪を重ねたあなたを止めようとしている。片が付くまで、誰も外せない。")
NOBODY = i18n.mark("ここには、選べる冒険者が居ない。")
BACK_TEXT = i18n.mark("{name}が、またあなたと張り合う気になったようだ。")

COLUMNS = 5
#: 横幅の狭い画面（4:3 など）では1行の人数を減らす。境目は画面の横÷縦。
NARROW_COLUMNS, NARROW = 4, 1.55


# ---------------------------------------------------------------- 並べ方
def arrange(people, mode, player_level, here):
    """画面の並び `[(見出し, [人])]`。今のライバルが先頭で、その後はレベルの近い順。

    `TOWNS` は街ごとに分け、いま居る街を先に出す。`HERE` はいま居る街の人だけ。
    """
    def near(row):
        level = row["level"]
        return (row["seat"] is None, row["seat"] or 0, abs(level - (player_level or 0)) if level is not None else 10 ** 6,
                rivalry._id_key(row["id"]))
    people = sorted(people, key=near)
    if mode == HERE:
        people = [row for row in people if row["area"] == here]
    if mode != TOWNS:
        return [("", people)] if people else []
    towns = {}
    for row in people:
        towns.setdefault(row["area"], []).append(row)
    order = sorted(towns, key=lambda area: (area != here, rivalry._id_key(area)))
    return [(towns[area][0]["town"], towns[area]) for area in order]


# ---------------------------------------------------------------- 中身と、加える・外す
def build(ctx, env):
    write, worlds = env.write, env.worlds

    def one(app, bucket, npc_id, seat):
        """一覧の1人ぶん。`seat` はライバルの並び順（ライバルでなければ None）。"""
        row = rivalry.person(bucket, npc_id) or rivalry.former_of(bucket).get(npc_id)
        level, area = env.level_of(app, npc_id), env.home_area(app, npc_id)
        usual = rivalry.success_chance(level, env.player_level(app), env.setting("SUCCESS_BASE_PERCENT"),
                                       env.setting("SUCCESS_SLOPE_PERCENT")) * 100.0
        character = ui.character_of(app, npc_id)
        met = npcs.player_row(character if character is not None else npcs.save_npcs(app).get(npc_id)) or {}
        words = [env.raw_of(app, npc_id, name) for name in ("personality", "speech_style")]
        return {"id": npc_id, "name": ui.character_name(app, npc_id), "level": level, "area": area,
                "town": str(getattr((ui.world_areas(app) or {}).get(area), "name", "") or ""), "seat": seat,
                "portrait": expressions.portrait_path(character),
                "personality": words[0].strip() if isinstance(words[0], str) else "",
                "speech": words[1].strip() if isinstance(words[1], str) else "",
                "met": bool(met.get("conversation_count")),
                "percent": int(round(100 * contests.chance(usual, env.setting("CONTEST_CHANCE_MIN"),
                                                           env.setting("CONTEST_CHANCE_MAX")))),
                "running": seat is not None and contests.running(row) is not None,
                "stance": rivalry.stance_of(row) if row is not None else None,
                "record": dict(contests.order_record(row.get("record"))) if row is not None else None,
                "before": row is not None and seat is None}

    def model_of(app):
        held = env.locked(app)
        with worlds.lock:
            _key, bucket = env.ledger(app)
            rivals = rivalry.ids(bucket)
            people = [one(app, bucket, npc_id, seat) for seat, npc_id in enumerate(rivals)]
            people += [one(app, bucket, npc_id, None) for npc_id in env.choosable(app, bucket)]
            return {"people": people, "count": len(rivals), "limit": rivalry.MAX_RIVALS, "held": held,
                    "player_level": env.player_level(app), "here": str(ui.area_id_of(ui.current_area(app)) or ""),
                    "auto": len(rivals) < rivalry.MAX_RIVALS and env.nearest(app, bucket)[0] is not None}

    def add(app, npc_id):
        """指名した人をライバルに加える。初めての人なら、登場の語りと張り合う理由を背景で書かせる。"""
        name, back = ui.character_name(app, npc_id), False
        with worlds.lock:
            key, bucket = env.ledger(app)
            if npc_id in env.choosable(app, bucket):
                done, back = rivalry.add(bucket, npc_id, name, ui.game_day(app), env.topic_limit)
                if done:
                    worlds.save(key)
                    write("pick: {} ({}) joined the rivals{}; now {}".format(
                        name, npc_id, " again" if back else "", len(rivalry.ids(bucket))))
                    if not rivalry.person(bucket, npc_id)["rival"].get("intro"):
                        back = False
                        env.ask_intro(app, key, npc_id)
        if back:
            env.screen.say(app, t(BACK_TEXT, name=name))
        return model_of(app)

    def auto(app):
        """おまかせ。抽選と同じ選び方で1人加える。加えた人の id も返す。"""
        with worlds.lock:
            npc_id = env.nearest(app, env.ledger(app)[1])[0]
        return (add(app, npc_id) if npc_id is not None else model_of(app)), npc_id

    def bench(app, npc_id):
        """ライバルから外す。勝負の途中と、罪を止めに来る間は外せない。"""
        if env.locked(app):
            return model_of(app)
        with worlds.lock:
            key, bucket = env.ledger(app)
            row = rivalry.person(bucket, npc_id)
            if row is not None and contests.running(row) is None and rivalry.bench(bucket, npc_id):
                worlds.save(key)
                write("pick: {} ({}) left the rivals; now {}".format(
                    ui.character_name(app, npc_id), npc_id, len(rivalry.ids(bucket))))
        return model_of(app)

    return types.SimpleNamespace(model_of=model_of, add=add, auto=auto, bench=bench)


# ---------------------------------------------------------------- 画面
def open_window(app, model, *, on_add, on_auto, on_remove, stances, on_dismiss=None, write=None):
    """画面を開いて返す。`on_add(id)`・`on_remove(id)` は新しい中身を、`on_auto()` は `(中身, 加えた人の id)` を返す。

    `stances` は態度の段の名前（訳した後）。
    """
    from . import window as parts
    box = {"model": model, "mode": NEAR, "who": None, "rings": {}, "kit": None, "left": None, "right": None,
           "tabs": None, "count": None}
    fresh = next((row for _head, rows in arrange(model["people"], NEAR, model["player_level"], model["here"])
                  for row in rows if row["seat"] is None), None)
    box["who"] = fresh["id"] if fresh is not None else (model["people"][0]["id"] if model["people"] else None)

    def shown():
        return next((row for row in box["model"]["people"] if row["id"] == box["who"]), None)

    def choose(npc_id):
        box["who"] = npc_id
        for key, ring in box["rings"].items():
            ring.a = 1 if key == npc_id else 0
        detail()

    def turn(mode):
        """並べ方を替える。見ている人が並びに居なければ、先頭の人に移る。"""
        box["mode"] = mode
        model = box["model"]
        rows = [row["id"] for _head, group in arrange(model["people"], mode, model["player_level"], model["here"])
                for row in group]
        if rows and box["who"] not in rows:
            box["who"] = rows[0]
        render()

    def act(fn):
        def press():
            box["model"] = fn(box["who"])
            render(keep=True)
        return press

    def leave_it():
        box["model"], npc_id = on_auto()
        box["who"] = npc_id or box["who"]
        render(keep=True)

    def tile(kit, row, width):
        from kivy.graphics import Color
        cell = panels.press_box(orientation="vertical", size_hint_y=None, padding=kit.px(2), spacing=kit.px(1))
        cell.bind(on_release=lambda *_args: choose(row["id"]))
        picture = faces.face(row["portrait"])
        box["faces"].append(picture)
        if picture is None:
            picture = kit.line(t(NO_PORTRAIT), panels.TICK, panels.FAINT, halign="center")
            picture.size_hint_y = 1
        cell.add_widget(picture)
        words = kit.stack(spacing=0, padding=6)
        words.add_widget(parts.shrunk(kit, row["name"], panels.META))
        words.add_widget(kit.line(t(LEVEL, level=row["level"] if row["level"] is not None else "?"), panels.TICK, panels.DIM))
        words.add_widget(place_line(kit, row))
        cell.add_widget(words)

        def fit(*_args):
            cell.height = width() * faces.SIZE[1] / faces.SIZE[0] + words.height
        words.bind(height=fit)
        cell.bind(width=fit)
        kit.framed(cell, color=panels.FAINT)
        count = len(cell.canvas.after.children)
        panels.border(cell, panels.GOLD, 3)
        ring = next(item for item in cell.canvas.after.children[count:] if isinstance(item, Color))
        ring.a = 1 if row["id"] == box["who"] else 0
        box["rings"][row["id"]] = ring
        return cell

    def place_line(kit, row):
        """一覧の3行目。ライバルなら街の名前の前に印を付ける。"""
        from kivy.uix.boxlayout import BoxLayout
        town = parts.shrunk(kit, row["town"], panels.TICK, panels.DIM)
        if row["seat"] is None:
            return town
        line = BoxLayout(orientation="horizontal", size_hint_y=None, height=town.height, spacing=kit.px(8))
        line.add_widget(kit.line(t(RIVAL_TAG), panels.TICK, panels.GOLD, fit=True))
        line.add_widget(town)
        return line

    def across():
        """1行に並べる人数。"""
        from kivy.core.window import Window
        return NARROW_COLUMNS if Window.width < Window.height * NARROW else COLUMNS

    def people(kit):
        """冒険者の一覧。"""
        from kivy.uix.gridlayout import GridLayout
        box["rings"], box["faces"] = {}, []
        column = kit.column(spacing=10)
        model, gap, columns = box["model"], kit.px(10), across()
        groups = arrange(model["people"], box["mode"], model["player_level"], model["here"])
        for head, rows in groups:
            if head:
                column.add_widget(kit.line(head, panels.BODY, panels.DIM))
            grid = GridLayout(cols=columns, size_hint_y=None, spacing=gap, padding=(0, 0, kit.px(12), 0))
            grid.bind(minimum_height=grid.setter("height"))

            def width(grid=grid):
                return max(1, (grid.width - kit.px(12) - gap * (columns - 1)) / columns)
            for row in rows:
                grid.add_widget(tile(kit, row, width))
            for _index in range(columns - len(rows)):       # 1段に満たない街でも、枠の幅をほかの街と揃える
                from kivy.uix.widget import Widget
                grid.add_widget(Widget(size_hint_y=None, height=1))
            column.add_widget(grid)
        if not groups:
            column.add_widget(kit.label(t(NOBODY), panels.BODY, panels.DIM))
        faces.fill_in(box["faces"])
        return kit.scroller(column)

    def facts(kit, row):
        """右の欄の、立ち絵の横に置く行。"""
        found = [kit.label(row["name"], panels.NAME),
                 kit.label(t(LEVELS, level=row["level"] if row["level"] is not None else "?", player_level=box["model"]["player_level"]),
                           panels.META, panels.DIM)]
        if row["town"]:
            found.append(kit.label(t(LIVES, area=row["town"]), panels.META, panels.DIM))
        if row["stance"] is not None:
            found.append(kit.label(t(RECORD, stance=stances[min(row["stance"], len(stances) - 1)],
                                     win=row["record"]["win"], loss=row["record"]["loss"]), panels.META, panels.GOLD))
        elif not row["met"]:
            found.append(kit.label(t(NOT_MET), panels.META, panels.DIM))
        return found

    def detail():
        """右の欄。選んでいる人の様子と、加える・外すボタン。"""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit, frame, row, model = box["kit"], box["right"], shown(), box["model"]
        frame.clear_widgets()
        if row is None:
            frame.add_widget(Widget())
        else:
            top = BoxLayout(orientation="horizontal", size_hint_y=0.42, spacing=kit.px(14))
            picture = parts.portrait(row["portrait"])
            if picture is None:
                picture = parts.prose(kit, t(NO_PORTRAIT), panels.META, panels.FAINT)
                picture.pos_hint = {"center_y": 0.5}
            picture.size_hint_x = 0.42
            top.add_widget(picture)
            side = kit.column(spacing=8)
            for words in facts(kit, row):
                side.add_widget(words)
            holder = kit.scroller(side)
            holder.size_hint_x = 0.58
            top.add_widget(holder)
            frame.add_widget(top)
            body = kit.column(spacing=4)
            for head, text in ((PERSONALITY, row["personality"]), (SPEECH, row["speech"])):
                if text:
                    body.add_widget(kit.label(t(head), panels.META, panels.DIM))
                    body.add_widget(parts.prose(kit, text, panels.META))
            body.add_widget(kit.rule())
            body.add_widget(kit.label(panels.markup([(t(CHANCE), panels.DIM),
                                                     (t(PERCENT, percent=row["percent"]), panels.GOLD)]),
                                      panels.META, use_markup=True))
            body.add_widget(parts.prose(kit, t(BEFORE if row["before"] else KEPT), panels.META, panels.DIM))
            scroll = kit.scroller(body)
            scroll.size_hint_y = 0.58
            frame.add_widget(scroll)
            note = None
            if row["seat"] is not None:
                note = RUNNING if row["running"] else HELD if model["held"] else None
                if note is None:
                    frame.add_widget(parts.button(kit, t(REMOVE), act(on_remove)))
            elif model["count"] < model["limit"]:
                frame.add_widget(parts.button(kit, t(ADD), act(on_add), panels.GOLD))
            else:
                note = FULL
            if note is not None:
                frame.add_widget(parts.prose(kit, t(note, limit=model["limit"]), panels.META, panels.GOLD))
        if model["auto"]:
            frame.add_widget(parts.button(kit, t(AUTO), leave_it, panels.DIM))

    def tabs(kit):
        row = box["tabs"]
        row.clear_widgets()
        from kivy.uix.widget import Widget
        for mode, label in MODES:
            on = mode == box["mode"]
            words = kit.line(t(label), panels.META, panels.GOLD if on else panels.DIM, halign="center", fit=True)
            words.size_hint_y = 1
            tab = panels.press_box(size_hint_x=None, padding=(kit.px(14), 0))
            tab.width = words.width + kit.px(28)
            tab.add_widget(words)
            tab.bind(on_release=lambda *_args, mode=mode: turn(mode))
            row.add_widget(kit.framed(tab, color=panels.GOLD if on else panels.FAINT))
        row.add_widget(Widget())
        model = box["model"]
        row.add_widget(kit.line(t(COUNT, count=model["count"], limit=model["limit"]), panels.META, panels.DIM, fit=True))

    def render(keep=False):
        """描き直す。`keep` なら一覧の送り位置を保つ。"""
        kit, left = box["kit"], box["left"]
        at = box["list"].scroll_y if keep and box.get("list") is not None else 1
        tabs(kit)
        left.clear_widgets()
        box["list"] = people(kit)
        box["list"].scroll_y = at
        left.add_widget(box["list"])
        detail()

    def body(kit):
        from kivy.uix.boxlayout import BoxLayout
        box["kit"] = kit
        host = BoxLayout(orientation="horizontal", spacing=kit.px(16))
        side = BoxLayout(orientation="vertical", size_hint_x=0.67, spacing=kit.px(12))
        box["tabs"] = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * 1.9, spacing=kit.px(8))
        box["left"] = BoxLayout()
        side.add_widget(box["tabs"])
        side.add_widget(box["left"])
        host.add_widget(side)
        box["right"] = kit.framed(BoxLayout(orientation="vertical", size_hint_x=0.33, padding=kit.px(14),
                                            spacing=kit.px(10)))
        host.add_widget(box["right"])
        render()
        return host

    return panels.open_window(app, t(TITLE), body, on_dismiss=on_dismiss,
                              log_exc=(lambda msg: write("WARN " + msg)) if write is not None else None)
