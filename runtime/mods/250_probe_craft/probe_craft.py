# -*- coding: utf-8 -*-
r"""計測: クラフト。ゲームは変えない。

クラフトの画面を改修する MOD の下調べ。分かっていないのは次のとおり。

    1. 成果物の値段の倍率（`calculate_modification(item_type, item_price)`）が何で決まるか。
       同じ `item_price` でも戻り値が散る。出来（`performance`: weak / normal / strong）・種別・
       素材の数・能力値のどれが効くか
    2. `item_price` が素材の何の合計か（`value`・買価・`get_item_base_price` のどれとも合っていない）
    3. LLM の返したレア度と、できた品のレア度が食い違う回がある。どこで書き換わるか
    4. 成果物の `value` の上限と、作った品を素材にもう一度作ったときの伸び
    5. 副産物の値段の決まり方（成果物の 1/5 と見ている）
    6. 素材の数の上限、装備中の品・仲間の品を素材にできるか
    7. 日数・所持金・セーブが動くか
    8. 入力文（`on_text_input_craft`）がいつ渡るか

録り方は `249_probe_reinforcement` と同じ。クラフトの段（`craft_generate_item` / `start_item_craft` /
マネージャの `execute` / `method_1`）を区間にして、区間の前後の品の様子と、区間の間の計算・LLM の返事・
日数送り・セーブ・文言を1行にまとめる。
品は主人公と仲間の持ち物・装備と、名前に craft を含む app・HUD の属性の中から拾い、
前後で変わった品だけを差分に出す。

    out\craft.log      読む用
    out\craft.jsonl    1区間＝1行。後から数える用
"""
import datetime
import sys
import threading
import time

from instantale_modloader import frames, items, ui

LOG_BASENAME = "craft.log"
RECORD_BASENAME = "craft.jsonl"

#: 区間の間に写す文言の上限。超えた数も残す。
TEXT_LIMIT = 30

#: app のクラフトの入口。区間にする。
APP_WINDOWS = ("craft_generate_item", "start_item_craft")

#: マネージャの段。`method_1` は別スレッドで走る見込みなので、これも区間にする。
MANAGER_WINDOWS = ("execute", "method_1")

#: 段の中の道。区間の中でだけ、受け取った引数と返した値を録る。
INNER = (("__main__:ItemCraftManager.calculate_modification", "calculate_modification"),
         ("__main__:InstantaleApp.generate_item_from_item_data", "generate_item_from_item_data"),
         ("scripts.functions:get_equipment_level_from_price", "get_equipment_level_from_price"),
         ("scripts.functions:get_heal_item_level_from_price", "get_heal_item_level_from_price"),
         ("scripts.functions:get_other_item_level_from_price", "get_other_item_level_from_price"),
         ("scripts.functions:get_item_base_price", "get_item_base_price"),
         ("scripts.functions:get_randomized_item_price", "get_randomized_item_price"),
         ("scripts.functions:get_weapon_spec", "get_weapon_spec"),
         ("scripts.functions:get_heal_spec", "get_heal_spec"))

#: 区間の外でも1行で残す呼び出し（画面の開閉・入力文・後始末）。
NOTES = (("__main__:InstantaleApp.toggle_craft_inventory_window", "toggle_craft_inventory_window"),
         ("__main__:InstantaleApp.on_text_input_craft", "on_text_input_craft"),
         ("scripts.hud.new_hud:InstanTaleHUD.toggle_craft_inventory_visibility",
          "toggle_craft_inventory_visibility"),
         ("scripts.hud.new_hud:InstanTaleHUD.place_crafted_item", "place_crafted_item"),
         ("scripts.hud.new_hud:InstanTaleHUD.remove_craft_materials", "remove_craft_materials"))

#: 品から写す欄。
ITEM_BRIEF_FIELDS = ("name", "item_type", "attributes", "value", "rarity", "upgrade_level", "obtainer", "id")

#: app・HUD の属性のうち、クラフトの欄とみなす名前の断片。
HOLDER_HINTS = ("craft",)

#: クラフトの欄から品を拾うときに辿る数の上限。
VISIT_LIMIT = 200

#: LLM の返事を写すときの深さと、並びの長さの上限。
PLAIN_DEPTH = 6
PLAIN_ITEMS = 12

#: 開いている区間の並び。注入し直しで消えないよう `sys` に置く。
STORE_ATTR = "_instantale_probe_craft_store"


def process_store():
    """`{"windows": [...]}`。プロセスに1つ。"""
    store = getattr(sys, STORE_ATTR, None)
    if not (isinstance(store, dict) and isinstance(store.get("windows"), list)):
        store = {"windows": []}
        setattr(sys, STORE_ATTR, store)
    return store


def close_window(windows, window):
    """`window` そのもの（`is`）を並びから外す。中身の等しい別の区間は外さない。"""
    for index in range(len(windows) - 1, -1, -1):
        if windows[index] is window:
            del windows[index]
            return True
    return False


def is_item(value):
    return not isinstance(value, dict) and isinstance(getattr(value, "attributes", None), dict)


def item_brief(item):
    """品の欄の写し。属性の辞書は浅く写す。"""
    brief = {}
    for name in ITEM_BRIEF_FIELDS:
        value = getattr(item, name, None)
        if isinstance(value, dict):
            value = {str(k): (v if isinstance(v, (int, float, str, bool)) or v is None else frames.repr_value(v))
                     for k, v in value.items()}
        elif not (isinstance(value, (int, float, str, bool)) or value is None):
            value = frames.short(frames.describe_instance(value), 80)
        brief[name] = value
    return brief


def plain(value, depth=0):
    """LLM の返事（pydantic のモデル・辞書・並び）を JSON に書ける形へ写す。"""
    if isinstance(value, (int, float, str, bool)) or value is None:
        return value
    if is_item(value):
        return item_brief(value)
    if depth >= PLAIN_DEPTH:
        return frames.repr_value(value)
    if isinstance(value, dict):
        return {str(key): plain(value[key], depth + 1) for key in list(value)[:PLAIN_ITEMS * 2]}
    if isinstance(value, (list, tuple, set)):
        return [plain(entry, depth + 1) for entry in list(value)[:PLAIN_ITEMS]]
    for dump in ("model_dump", "dict"):
        method = getattr(value, dump, None)
        if callable(method):
            try:
                return plain(method(), depth + 1)
            except Exception:
                pass
    inner = getattr(value, "value", None)       # Enum
    if isinstance(inner, (int, float, str, bool)):
        return inner
    held = frames.attr(value, "item_instance", None)        # 所持品の画面の部品
    if is_item(held):
        return {"widget": type(value).__name__, "item": item_brief(held)}
    # 人物・画面の部品などは中身を写さない（1行が数千字になる）。
    return frames.short(frames.describe_instance(value), 80)


def find_items(value, found, seen, depth=0):
    """`value` の中の品を `found`（`{id(品): 品}`）へ集める。辿る数と深さに上限を置く。"""
    if value is None or depth > 4 or len(seen) >= VISIT_LIMIT or id(value) in seen:
        return
    seen.add(id(value))
    if is_item(value):
        found[id(value)] = value
        return
    if isinstance(value, (str, bytes, int, float, bool)):
        return
    inner = frames.attr(value, "item_instance", None)
    if is_item(inner):
        found[id(inner)] = inner
        return
    if isinstance(value, dict):
        for entry in list(value.values()):
            find_items(entry, found, seen, depth + 1)
        return
    if isinstance(value, (list, tuple, set)):
        for entry in list(value):
            find_items(entry, found, seen, depth + 1)
        return
    for name in ("item_dict", "items", "inventory", "children"):
        child = frames.attr(value, name, None)
        if child is not None and not isinstance(child, str):
            find_items(child, found, seen, depth + 1)


def holder_attrs(holder):
    """`holder` の属性のうち、名前に `HOLDER_HINTS` を含むもの `{名前: 値}`。呼び出せるものは除く。"""
    found = {}
    if holder is None:
        return found
    try:
        names = list(vars(holder).keys())
    except TypeError:
        names = []
    for name in names:
        lowered = name.lower()
        if not any(hint in lowered for hint in HOLDER_HINTS):
            continue
        value = frames.attr(holder, name, None)
        if callable(value) and not isinstance(value, (dict, list)):
            continue
        found[name] = value
    return found


def diff_items(before, after):
    """前後で変わった品・増えた品・消えた品。"""
    if not before or not after:
        return {}
    b_items, a_items = before.get("items") or {}, after.get("items") or {}
    changed, added, removed = [], [], []
    for key, entry in a_items.items():
        old = b_items.get(key)
        if old is None:
            added.append(entry)
            continue
        if old["item"] != entry["item"] or old["where"] != entry["where"]:
            fields = {name: [old["item"].get(name), entry["item"].get(name)]
                      for name in ITEM_BRIEF_FIELDS if old["item"].get(name) != entry["item"].get(name)}
            if old["where"] != entry["where"]:
                fields["where"] = [old["where"], entry["where"]]
            changed.append({"where": entry["where"], "name": entry["item"].get("name"), "fields": fields})
    for key, entry in b_items.items():
        if key not in a_items:
            removed.append(entry)
    return {"changed": changed, "added": added, "removed": removed}


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    record = ctx.jsonl(RECORD_BASENAME)
    state = process_store()

    def now():
        return datetime.datetime.now().isoformat(timespec="seconds")

    def new_window(label):
        return {"cls": label, "texts": [], "days": [], "saves": 0, "dots": 0, "overflow": 0,
                "inner": [], "llm": [], "thread": threading.current_thread().name,
                "day_threads": [], "save_threads": []}

    def owners(app):
        """`[(呼び名, Character)]`。主人公と仲間。"""
        found = []
        player = getattr(app, "player", None) if app is not None else None
        if player is not None:
            found.append(("player", player))
        for member_id in ui.party_member_ids(app):
            member = ui.character_of(app, member_id)
            if member is not None:
                found.append(("npc:{}".format(member_id), member))
        return found

    def collect_items(app):
        """`({id(品): (どこ, 品)}, クラフトの欄の写し)`。"""
        where = {}
        for label, owner in owners(app):
            inventory = items.inventory_of(owner) or {}
            for key, item in list(inventory.items()):
                if is_item(item):
                    where.setdefault(id(item), ("{}/inventory/{}".format(label, key), item))
            equipments = getattr(owner, "equipments", None)
            if isinstance(equipments, dict):
                for slot, item in list(equipments.items()):
                    if is_item(item):
                        where.setdefault(id(item), ("{}/equipments/{}".format(label, slot), item))
        holders = {}
        hud = ui.find_hud(app) if app is not None else None
        for holder_name, holder in (("app", app), ("hud", hud)):
            for name, value in holder_attrs(holder).items():
                found = {}
                find_items(value, found, set())
                key = "{}.{}".format(holder_name, name)
                if isinstance(value, (int, float, str, bool)) or value is None:
                    holders[key] = value
                else:
                    holders[key] = {"type": type(value).__name__, "items": len(found)}
                for item_id, item in found.items():
                    where.setdefault(item_id, (key, item))
        return where, holders

    def abilities(app):
        """主人公の能力値の写し。倍率に効くかを後から見比べるため。"""
        player = getattr(app, "player", None) if app is not None else None
        found = {}
        for name in ("ability_scores", "original_ability_scores"):
            value = getattr(player, name, None)
            if isinstance(value, dict):
                found[name] = {str(k): v for k, v in value.items() if isinstance(v, (int, float))}
        level = getattr(player, "level", None)
        if isinstance(level, (int, float)):
            found["level"] = level
        return found

    def snapshot(app):
        """暦・所持金・施設・品の写し。読めないものは None。"""
        where, holders = collect_items(app)
        facility = ui.current_facility(app) if app is not None else None
        return {
            # 鍵は id(品)。前後の写しを比べ終わるまで品を生かしておかないと、消えた品の id が新しい品に振られて
            # removed と added が changed の1件に見える。書き出しはしない
            "refs": [item for _place, item in where.values()],
            "day": ui.game_day(app),
            "gold": ui.gold_of(app),
            "facility": frames.repr_value(getattr(facility, "name", None)),
            "holders": holders,
            "abilities": abilities(app),
            "items": {str(item_id): {"where": place, "item": item_brief(item)}
                      for item_id, (place, item) in where.items()},
        }

    def run_window(label, app, args, kwargs, call):
        """`call()` を区間で包み、前後の写しと区間の間の出来事を1行にする。"""
        window = new_window(label)
        before = None
        started = time.monotonic()
        state["windows"].append(window)
        try:
            try:
                before = snapshot(app)
                write("-" * 72)
                write("{}: args={} kwargs={} from {}".format(
                    label, frames.repr_value(args), frames.repr_value(kwargs), frames.caller()))
                write("    before gold={} day={} facility={} holders={}".format(
                    before["gold"], before["day"], before["facility"], before["holders"]))
            except Exception:
                ctx.log_exc("craft probe: cannot record before the window")
            return call()
        finally:
            try:
                close_window(state["windows"], window)
            except Exception:
                pass
            try:
                after = snapshot(app)
                diff = diff_items(before, after)
                row = {
                    "at": now(), "phase": label, "args": frames.repr_value(args),
                    "gold_before": (before or {}).get("gold"), "gold_after": after.get("gold"),
                    "day_before": (before or {}).get("day"), "day_after": after.get("day"),
                    "facility": after.get("facility"),
                    "abilities": after.get("abilities"),
                    "holders_before": (before or {}).get("holders"), "holders_after": after.get("holders"),
                    "diff": diff, "llm": window["llm"],
                    "elapse_days_calls": window["days"], "save_game_calls": window["saves"],
                    "window_thread": window["thread"],
                    "elapse_days_threads": window["day_threads"],
                    "save_game_threads": window["save_threads"],
                    "texts": window["texts"], "texts_dropped": window["overflow"],
                    "loading_dots": window["dots"], "inner": window["inner"],
                    "seconds": round(time.monotonic() - started, 1),
                }
                write("{} done in {}s: gold {} -> {} day {} -> {} elapse_days={} save_game={} texts={}".format(
                    label, row["seconds"], row["gold_before"], row["gold_after"],
                    row["day_before"], row["day_after"], window["days"], window["saves"], len(window["texts"])))
                write("    holders after {}".format(after.get("holders")))
                for entry in diff.get("changed", []):
                    write("    changed {} {!r}: {}".format(entry["where"], entry["name"], entry["fields"]))
                for entry in diff.get("added", []):
                    write("    added {} {}".format(entry["where"], entry["item"]))
                for entry in diff.get("removed", []):
                    write("    removed {} {}".format(entry["where"], entry["item"]))
                for text in window["texts"]:
                    write("    text: {!r}".format(text))
                record(row)
            except Exception:
                ctx.log_exc("craft probe: cannot record the window")

    # ------------------------------------------------------------ 区間
    def install_app_window(method):
        @ctx.wrap("__main__:InstantaleApp.{}".format(method), required=False, safe=True)
        def app_window(orig, self, *args, **kwargs):
            return run_window("InstantaleApp.{}".format(method), self, args, kwargs,
                              lambda: orig(self, *args, **kwargs))

    for method in APP_WINDOWS:
        install_app_window(method)

    def manager_fields(manager):
        """マネージャの属性の写し（app は除く）。出来や合計を属性に持っていないかを見る。"""
        try:
            fields = vars(manager)
        except TypeError:
            return {}
        return {str(key): plain(value) for key, value in list(fields.items())[:PLAIN_ITEMS * 2]
                if key != "app"}

    def install_manager_window(method):
        @ctx.wrap("__main__:ItemCraftManager.{}".format(method), required=False, safe=True)
        def manager_window(orig, self, *args, **kwargs):
            app = getattr(self, "app", None) or ui.find_app()
            try:
                return run_window("ItemCraftManager.{}".format(method), app, args, kwargs,
                                  lambda: orig(self, *args, **kwargs))
            finally:
                try:
                    write("    manager fields after {}: {}".format(method, manager_fields(self)))
                except Exception:
                    pass

    for method in MANAGER_WINDOWS:
        install_manager_window(method)

    # ------------------------------------------------------------ LLM の返事
    # 素材として渡った品と入力文、返事の全体（レア度・出来・種別・副産物）を写す。
    # 区間の外で呼ばれた回（ほかの MOD から）も1行で残す。
    @ctx.wrap("scripts.llm.llm_manager:item_craft_generator", required=False, safe=True)
    def item_craft_generator(orig, *args, **kwargs):
        started = time.monotonic()
        result = orig(*args, **kwargs)
        try:
            material_list = frames.arg(args, kwargs, "material_list", 0)
            prompt = frames.arg(args, kwargs, "prompt", 1)
            entry = {"at": now(),
                     "materials": plain(list(material_list)[:PLAIN_ITEMS])
                     if isinstance(material_list, (list, tuple)) else frames.repr_value(material_list),
                     "prompt": prompt if isinstance(prompt, str) or prompt is None else frames.repr_value(prompt),
                     "result_type": type(result).__name__,
                     "result": plain(result),
                     "seconds": round(time.monotonic() - started, 1)}
            write("    item_craft_generator prompt={!r} materials={}".format(entry["prompt"], entry["materials"]))
            write("    item_craft_generator -> [{}] {}".format(entry["result_type"], entry["result"]))
            if state["windows"]:
                state["windows"][-1]["llm"].append(entry)
            else:
                record(dict(entry, phase="item_craft_generator (outside a window)"))
        except Exception:
            ctx.log_exc("craft probe: cannot record the craft request")
        return result

    # ------------------------------------------------------------ 画面の開閉・入力文・後始末
    def install_note(target, head):
        @ctx.wrap(target, required=False, safe=True)
        def note(orig, *args, **kwargs):
            try:
                shown = plain(list(args[1:]))
                text = frames.text_of(args[1]) if len(args) > 1 else None
                line = "{}(args={} kwargs={}{}) from {}".format(
                    head, shown, frames.repr_value(kwargs),
                    " text={!r}".format(text) if isinstance(text, str) else "", frames.caller())
                write(line)
                if state["windows"]:
                    state["windows"][-1]["inner"].append("{}{}".format(head, shown))
            except Exception:
                pass
            return orig(*args, **kwargs)

    for target, head in NOTES:
        install_note(target, head)

    # ------------------------------------------------------------ 段の中の道
    def install_inner(target, head):
        plain_function = target.startswith("scripts.functions:")

        @ctx.wrap(target, required=False, safe=True)
        def inner(orig, *args, **kwargs):
            watching = bool(state["windows"])
            result = orig(*args, **kwargs)
            if watching:
                try:
                    shown = plain(list(args if plain_function else args[1:]))
                    line = "{}(args={} kwargs={}) -> {}".format(
                        head, shown, plain(kwargs), plain(result))
                    write("    {} [{}]".format(line, threading.current_thread().name))
                    if state["windows"]:
                        state["windows"][-1]["inner"].append(line)
                except Exception:
                    pass
            return result

    for target, head in INNER:
        install_inner(target, head)

    # ------------------------------------------- 日数送り・セーブ・文言（区間の中だけ）
    @ctx.wrap("__main__:InstantaleApp.elapse_days", required=False, safe=True)
    def elapse_days(orig, self, *args, **kwargs):
        try:
            if state["windows"]:
                days = args[0] if args else kwargs.get("days")
                state["windows"][-1]["days"].append(frames.repr_value(days))
                state["windows"][-1]["day_threads"].append(threading.current_thread().name)
        except Exception:
            pass
        return orig(self, *args, **kwargs)

    @ctx.wrap("__main__:InstantaleApp.save_game", required=False, safe=True)
    def save_game(orig, self, *args, **kwargs):
        # 別スレッドから呼ばれることがある。数えるだけで何も読まない。
        try:
            if state["windows"]:
                state["windows"][-1]["saves"] += 1
                state["windows"][-1]["save_threads"].append(threading.current_thread().name)
        except Exception:
            pass
        return orig(self, *args, **kwargs)

    @ctx.wrap("__main__:InstantaleApp.add_text", required=False, safe=True)
    def add_text(orig, self, *args, **kwargs):
        context = (args[0] if args else kwargs.get("context")) if state["windows"] else None
        if isinstance(context, str):
            try:
                window = state["windows"][-1]
                if context.strip() and not context.strip(".。 　"):
                    window["dots"] += 1
                elif len(window["texts"]) < TEXT_LIMIT:
                    window["texts"].append(context)
                else:
                    window["overflow"] += 1
            except Exception:
                pass
        return orig(self, *args, **kwargs)

    ctx.log("craft probe: ready ({}, {})".format(LOG_BASENAME, RECORD_BASENAME))
