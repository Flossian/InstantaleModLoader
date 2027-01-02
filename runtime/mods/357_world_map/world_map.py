# -*- coding: utf-8 -*-
"""表示: 街の名前・道・現在地・道のりを重ねた世界の地図。

画面左下の MOD 一覧に「世界の地図」の行を足す。
地図の絵は、初めて開いたときに AI が世界に合う部品を選び（`choose.py`）、それを並べて描く（`draw.py`）。
「デザイン」で描き方を替えられる（`designs.py`）。AI の答えと街の位置は保存してある物を使うので、替えても AI は呼ばない。
自分で用意した絵（`state/world_map/<世界名>/map.png`）があれば、それを表示し、AI も呼ばず描画もしない。
ゲームのデータは読むだけで、セーブにも世界のデータにも書かない。

| 材料 | どこから |
|---|---|
| 街の名前・道のつながり | 実行中の `Area`（`325_road_opening` で開いた道も入る） |
| 街の大きさ・説明 | `app.save_data_dict["areas"]`（実行中の `Area` には種類が無い） |
| 適正Lv | `133_ui_area_difficulty` と同じ（ゲームの `get_quest_difficulties` の最小〜最大 + 1。依頼がまだ無い街は窓口 `quest_bands`） |
| 絵・位置・道の曲がり・手で書いた勢力の色 | `state/world_map/<世界名>/`（`atlas.py`） |
| 街の勢力・主人公への態度 | 窓口 `factions`（`339_town_factions` が答える。無ければ出さない） |

描画は1枚に数秒かかるので、AI の呼び出しと一緒に別のスレッドで行う。街のデータは始める前にメインスレッドで読み終える。
"""
import os
import sys
import threading
import time
import typing

from instantale_modloader import factions, frames, hudicons, i18n, llm, loads, panels, quest_bands, state, ui

from . import atlas, choose, window

t = i18n.translator(__file__)

LOG_BASENAME = "world_map.log"
STORE_ATTR = "_instantale_world_map"
OWNER = "world_map"
MANAGER_NAME = "mod_world_map"
ICON_KEY = "world_map"
ICON_ORDER = 5
ICON_FILES = ("icon_map.png", "icon_map_hover.png", "icon_map_click.png")
#: 敵のレベルは難易度 + 1（GAME.md §2.17）。
LEVEL_OFFSET = 1
#: AI の返事を待つ秒数の目安（過ぎても待ち、ログに出る）。
LLM_TIMEOUT = 180


def band_text(app, area, key):
    """その街の適正Lv。分からなければ空。"""
    values = []
    ask = getattr(sys.modules.get("scripts.functions"), "get_quest_difficulties", None)
    if callable(ask):
        try:
            values = [v for v in ask(area, getattr(app, "world", None)) or [] if frames.is_number(v)]
        except Exception:
            values = []
    guess = False
    if not values:
        band, _by = quest_bands.band_of(app, key)
        if band is None:
            return ""
        values, guess = band, True
    low, high = (int(round(v)) + LEVEL_OFFSET for v in (min(values), max(values)))
    text = str(low) if low == high else t("{low}〜{high}", low=low, high=high)
    return t("推定 {band}", band=text) if guess else text


def towns_of(app):
    """地図に出す街 `{id: {...}}`（依頼先の土地は除く）。"""
    saved = getattr(app, "save_data_dict", None)
    saved = saved.get("areas") if isinstance(saved, dict) else None
    saved = saved if isinstance(saved, dict) else {}
    out = {}
    for key, area in ui.world_areas(app).items():
        key = str(key)
        row = saved.get(key) if isinstance(saved.get(key), dict) else {}
        if row.get("size") not in atlas.SIZE_NAMES:
            continue
        words = row.get("descriptions")
        links = getattr(area, "connections", None)
        out[key] = {"name": str(getattr(area, "name", "") or row.get("name") or key), "size": row["size"],
                    "overview": str(words.get("overview") or "") if isinstance(words, dict) else "",
                    "links": [str(v) for v in links] if isinstance(links, (list, tuple)) else [],
                    "band": band_text(app, area, key)}
    return out


def where(app, towns):
    """`(現在地の街の id か None, 画面に出す現在地の名前)`。依頼先に居る間は、依頼を出した街を現在地にする。"""
    area = ui.current_area(app)
    key, name = ui.area_id_of(area), str(getattr(area, "name", "") or "")
    if key in towns or not key:
        return (key or None), name
    for store in ui.quest_stores(app):
        for quest in store.values():
            if str(ui.quest_value(quest, "quest_area_id", "")) == key:
                home = str(ui.quest_value(quest, "neighboring_settlement_id", ""))
                if home in towns:
                    return home, t("{place}（{town}の近く）", place=name, town=towns[home]["name"])
    return None, name


def read_file(world, root, name, write=None):
    """この MOD が書いたファイルの中身。無いか、壊れていれば空（自動で作る物なので、作り直せば直る）。"""
    try:
        found = atlas.read(world, root, name)
    except (OSError, ValueError) as exc:
        if write is not None:
            write("cannot read {} of {!r}: {!r}".format(name, world, exc))
        return {}
    return found if isinstance(found, dict) else {}


def take_of(row):
    """何回目に作った地図か。"""
    return row["take"] if frames.is_number(row.get("take")) else 0


def made_maps(world, root, write=None):
    """今の地図の `{デザイン: データ}`（絵のある物だけ）。作り直す前の絵は入れない。"""
    rows = {name: read_file(world, root, atlas.made_names(name)[1], write) for name in atlas.DESIGNS if atlas.made_image(world, root, name)}
    last = max(map(take_of, rows.values()), default=0)
    return {name: row for name, row in rows.items() if take_of(row) == last}


def other_world(row, towns):
    """同じ名前で作り直した、別の世界の地図か（描いたときの街の名前が、今の街に1つも無い）。名前の控えが無ければ偽。"""
    names = row.get("names")
    return bool(towns) and isinstance(names, list) and bool(names) \
        and not {str(name) for name in names} & {town["name"] for town in towns.values()}


def design_of(world, root, write=None):
    """選んでいるデザイン。"""
    name = read_file(world, root, atlas.VIEW, write).get("design")
    return name if isinstance(name, str) and name in atlas.DESIGNS else atlas.PICTURE


def make(world, root, towns, overview, ask, write, again=False, keep=False):
    """地図を1枚作って保存する（別のスレッドで走る）。`ask(messages)` は AI の答えの辞書か None。

    `again` が真なら、今の地図の AI の答えと街の位置を使い、選んでいるデザインで描くだけにする（AI は呼ばない）。
    `keep` も真なら、街の絵と位置は残し、周りの地形・部品・道の曲がりを新しく描く。"""
    from . import draw
    maps, design, started = made_maps(world, root, write), design_of(world, root, write), time.monotonic()
    last = next(iter(maps.values()), {})
    again = again and not other_world(last, towns)
    choice, places, taken = choose.recall(last.get("choice"), overview, towns) if again else None, None, "saved"
    take = int(take_of(last))
    if choice is not None:
        places = atlas.clean(last)["towns"]
        take += keep or set(places) != set(towns)       # 街が増えると並べ直すので、前に描いたほかのデザインの絵は使わない
    else:
        take += 1
        try:
            answer = ask(choose.messages(world, overview, towns))
        except Exception as exc:
            write("the question failed: {!r}".format(exc))
            answer = None
        choice, taken = choose.settle(answer, overview, towns)
        write("pictures changed from the answer: {}".format(choose.changed(answer, choice, towns)))
    asked = time.monotonic()
    if atlas.own_image(world, root):
        write("own picture found while making {!r}; not drawn".format(world))
        return False
    image, data = draw.make(towns, choice, "{}:{}".format(world, take), design, places)
    data.update(take=take, choice=choice, names=[town["name"] for town in towns.values()])
    atlas.save_made(world, root, image, data, design)
    write("made {!r}: design={} take={} from_ai={}/{} paper={} ask={:.1f}s draw={:.1f}s".format(
        world, design, take, taken, len(towns), choice["paper"], asked - started, time.monotonic() - asked))
    return True


def own_data(world, root, towns):
    """自分で用意した絵の上の位置。まだ決めていなければ、自動で作った地図の位置か、計算で並べた位置から始める。"""
    if atlas.read(world, root, atlas.OWN) is not None:
        return atlas.load(world, root, atlas.OWN)
    # 絵地図の位置を先に見る（`made.png` を下絵にして描いた絵に合う）
    for row in [read_file(world, root, atlas.MADE)] + list(made_maps(world, root).values()):
        if other_world(row, towns):
            continue
        made = atlas.clean(row)
        if made["towns"]:
            made.pop("line", None)
            return dict(made, dark=False)
    from . import layout
    return atlas.clean(layout.positions(towns, world))


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    store = state.process_store(STORE_ATTR, {"view": None})
    busy, failed, seen = (store.setdefault(name, {}) for name in ("busy", "failed", "seen"))
    icon_dir = getattr(ctx, "mod_dir", None) or os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(ctx.state_path("world_map", "-"))
    schedule = ui.scheduler(ctx, "world map")

    def log_exc(text):
        ctx.log_exc("world map: " + text)

    view = panels.Toggle(store, "view", log_exc=log_exc)

    def ask(messages):
        shape = choose.structure(lambda name, fields: llm.create_structure(ctx, name, fields, label="world map"), typing.List)
        return None if shape is None else llm.ask(ctx, MANAGER_NAME, messages, timeout=LLM_TIMEOUT, structure=shape,
                                                  label="world map", write=write)

    def start(app, world, towns, again=False, keep=False):
        """裏で地図を作り始める。同じ世界を作っている間は何もしない。`again` と `keep` は `make` と同じ。"""
        if busy.get(world):
            return
        busy[world] = True
        failed.pop(world, None)
        overview = ui.world_overview(app)
        rows = {k: {n: t[n] for n in ("name", "size", "overview", "links")} for k, t in towns.items()}

        def finished():
            busy.pop(world, None)
            # ほかの世界に移っていれば、開き直さない（絵は保存してある）。自分の絵を出していれば、位置直しを途切れさせない
            if view.current() is not None and state.world_key(app) == world and not store.get("own"):
                view.open(app, open_view)

        def work():
            try:
                make(world, root, rows, overview, ask, write, again, keep)
            except Exception:
                failed[world] = True
                log_exc("could not make the map of {!r}".format(world))
            finally:
                schedule(finished)

        threading.Thread(target=work, name="world_map", daemon=True).start()

    def open_view(app, on_dismiss):
        world = state.world_key(app)
        towns = towns_of(app)
        here, place = where(app, towns)
        own = atlas.own_image(world, root)
        maps, design = {} if own else made_maps(world, root, write), design_of(world, root, write)
        if any(other_world(row, towns) for row in maps.values()):
            write("the map of {!r} is of another world with the same name; making a new one".format(world))
            maps = {}
        # 描き終わるまでは、直前まで出していたデザインを出しておく
        shown = next((name for name in (design, seen.get(world), *maps) if name in maps), None)
        if shown:
            seen[world] = shown
        image = own or (atlas.made_image(world, root, shown) if shown else None)
        if not own and shown != design and towns and not failed.get(world):
            start(app, world, towns, again=bool(maps))
        broken = False
        try:
            data = own_data(world, root, towns) if own else atlas.clean(maps.get(shown))
        except (OSError, ValueError):
            # 手で書き換えた map.json の書き間違い。画面でそう伝え、上書きもさせない
            log_exc("cannot read {} of {!r}".format(atlas.OWN, world))
            data, broken = atlas.clean(None), True
        model = atlas.build(world, image, data, towns, here, place, own=bool(own), factions=factions.current(app))
        store["own"] = model["own"]             # 今の画面に出しているのが、自分で用意した絵か
        model.update(busy=bool(busy.get(world)) and not own, failed=bool(failed.get(world)) and not own, broken=broken,
                     design=design, shown=shown, seed="{}:{}".format(world, take_of(maps.get(shown, {}))))
        write("open: {!r} picture={} here={} towns={} roads={} unplaced={} factions={}".format(
            world, os.path.basename(image) if image else "busy" if model["busy"] else None, here, len(towns),
            len(atlas.edges(towns)), model["unplaced"], len(model["groups"])))

        def on_save(changed):
            atlas.save(world, root, atlas.OWN, atlas.merged(atlas.read(world, root, atlas.OWN), changed))
            write("saved the positions of {!r}".format(world))

        def on_remake(keep):
            if atlas.own_image(world, root) is None:        # 開いている間に自分の絵が置かれたら、AI を呼ばずにそれを出す
                start(app, world, towns, again=keep, keep=keep)
            view.open(app, open_view)

        def on_design(name):
            atlas.save(world, root, atlas.VIEW, {"design": name})
            failed.pop(world, None)
            view.open(app, open_view)

        def on_folder():
            base = atlas.folder(world, root)
            try:
                os.makedirs(base, exist_ok=True)
                os.startfile(base)
            except Exception:
                log_exc("cannot open the folder")

        return window.open_window(app, model, on_save=on_save, on_remake=on_remake, on_design=on_design, on_folder=on_folder,
                                  on_dismiss=on_dismiss, log_exc=log_exc)

    def listed(app):
        return app is not None and atlas.folder(state.world_key(app), root) is not None

    hudicons.add(ctx, ICON_KEY, view.on_press(open_view), order=ICON_ORDER, label=lambda: t("世界の地図"), visible=listed, write=write,
                 images=tuple(os.path.join(icon_dir, name) for name in ICON_FILES))
    # 別の世界を読み込んだときに、前の世界の地図を残さない
    loads.on(OWNER, ctx, (loads.LOAD, loads.TITLE), after=lambda _call: view.close(), write=write)
