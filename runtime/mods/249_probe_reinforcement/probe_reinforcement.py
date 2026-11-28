# -*- coding: utf-8 -*-
r"""計測: 鍛冶屋の装備の強化。ゲームは変えない。

鍛冶屋を改修する MOD の下調べ。分かっていないのは次のとおり。

    1. 1段でいくつ伸びるか（攻撃力・防御力・`value`・レア度・名前）
    2. 段数の上限（文言「これ以上の強化はできない。」が出る段）
    3. 値段（`get_upgrade_equipment_price`）が何で変わるか。元の値段・段数・レア度・種別
    4. 強化できる品の種類（文言「これは強化できない。」が出る品）
    5. 仲間の装備・持ち物を強化できるか
    6. 失敗・素材・日数・セーブがあるか
    7. `calculate_modification(item_type, item_price)` の戻り値と、段ごとの倍率の定数
       （exe に `1.05 / 1.1 / 1.2 / 1.33 / 1.44` がレア度の名前と並んでいる）との関係
    8. `DisplayWeaponEnchantmentChoice` がどこから出るか

録り方は `248_probe_medical` と同じ。強化の段（マネージャの `execute` / `method_1`、
`reinforce_equipment`）を窓にして、窓の前後の品の様子と、窓の間の計算・日数送り・セーブ・文言を1行にまとめる。
品は主人公と仲間の持ち物・装備と、名前に reinforce / upgrade を含む app・HUD の属性の中から拾い、
前後で変わった品だけを差分に出す。
`333_equipment_slots` が入っていると、強化の窓を組む前に装備欄の品を持ち物の辞書から抜くので、
窓を開いた段（`EquipmentReinforcementStart.execute`）の差分には装備欄の品が removed で出る。品が消えたのではない。

    out\reinforcement.log      読む用
    out\reinforcement.jsonl    1窓＝1行。後から数える用
"""
import datetime
import sys
import threading
import time
import weakref

from instantale_modloader import frames, items, ui

LOG_BASENAME = "reinforcement.log"
RECORD_BASENAME = "reinforcement.jsonl"

#: 窓の間に写す文言の上限。超えた数も残す。
TEXT_LIMIT = 30

#: 窓を開ける段（`__init__` の並びはリコンの一覧）。
#:   EquipmentReinforcementStart(app)
#:   EquipmentReinforcementManager(app)
#:   DisplayWeaponEnchantmentChoice(app)
MANAGERS = ("EquipmentReinforcementStart", "EquipmentReinforcementManager",
            "DisplayWeaponEnchantmentChoice")

#: マネージャの中の段。`method_1` は Clock から呼ばれる（exe の `<locals>.<lambda>`）ので、これも窓にする。
MANAGER_METHODS = (("EquipmentReinforcementStart", "method_1"),
                   ("EquipmentReinforcementManager", "method_1"))

#: app の強化の入口。窓にする。
APP_WINDOWS = ("reinforce_equipment",)

#: 段の中の道。窓の中でだけ、受け取った引数と返した値を録る。
INNER = (("__main__:EquipmentReinforcementManager.calculate_modification", "calculate_modification"),
         ("scripts.functions:get_equipment_level_from_price", "get_equipment_level_from_price"),
         ("scripts.functions:get_equipment_price", "get_equipment_price"),
         ("scripts.functions:get_item_base_price", "get_item_base_price"),
         ("scripts.functions:get_randomized_item_price", "get_randomized_item_price"),
         ("scripts.functions:get_weapon_spec", "get_weapon_spec"))

#: 品から写す欄。
ITEM_BRIEF_FIELDS = ("name", "item_type", "attributes", "value", "rarity", "upgrade_level", "obtainer", "id")

#: app・HUD の属性のうち、強化の欄とみなす名前の断片。
HOLDER_HINTS = ("reinforce", "upgrade")

#: 強化の欄から品を拾うときに辿る数の上限。
VISIT_LIMIT = 200

#: 開いている窓の並びと `__init__` の引数の控え。注入し直しで消えないよう `sys` に置く。
STORE_ATTR = "_instantale_probe_reinforcement_store"


def process_store():
    """`{"windows": [...], "inits": WeakKeyDictionary, "inits_by_id": {...}}`。プロセスに1つ。"""
    store = getattr(sys, STORE_ATTR, None)
    if not (isinstance(store, dict) and isinstance(store.get("windows"), list)
            and isinstance(store.get("inits"), weakref.WeakKeyDictionary)
            and isinstance(store.get("inits_by_id"), dict)):
        store = {"windows": [], "inits": weakref.WeakKeyDictionary(), "inits_by_id": {}}
        setattr(sys, STORE_ATTR, store)
    return store


def close_window(windows, window):
    """`window` そのもの（`is`）を並びから外す。中身の等しい別の窓は外さない。"""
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
            value = frames.repr_value(value)
        brief[name] = value
    return brief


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


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    record = ctx.jsonl(RECORD_BASENAME)
    state = process_store()
    inits = state["inits"]
    inits_by_id = state["inits_by_id"]

    def remember_init(manager, init_args):
        try:
            inits[manager] = init_args
        except TypeError:
            inits_by_id[id(manager)] = init_args
            while len(inits_by_id) > 8:
                inits_by_id.pop(next(iter(inits_by_id)))

    def init_args_of(manager):
        try:
            found = inits.get(manager)
        except TypeError:
            found = None
        return found if found is not None else inits_by_id.get(id(manager))

    def now():
        return datetime.datetime.now().isoformat(timespec="seconds")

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
        """`({id(品): (どこ, 品)}, 強化の欄の写し)`。"""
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

    def snapshot(app):
        """暦・所持金・施設・品の写し。読めないものは None。"""
        where, holders = collect_items(app)
        facility = ui.current_facility(app) if app is not None else None
        return {
            "day": ui.game_day(app),
            "gold": ui.gold_of(app),
            "facility": frames.repr_value(getattr(facility, "name", None)),
            "facility_type": frames.repr_value(getattr(facility, "facility_type", None)
                                               or getattr(facility, "type", None)),
            "holders": holders,
            "items": {str(item_id): {"where": place, "item": item_brief(item)}
                      for item_id, (place, item) in where.items()},
        }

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
            if old["item"] != entry["item"]:
                fields = {name: [old["item"].get(name), entry["item"].get(name)]
                          for name in ITEM_BRIEF_FIELDS if old["item"].get(name) != entry["item"].get(name)}
                changed.append({"where": entry["where"], "name": entry["item"].get("name"), "fields": fields})
        for key, entry in b_items.items():
            if key not in a_items:
                removed.append(entry)
        return {"changed": changed, "added": added, "removed": removed}

    def buttons_brief(app, limit=16):
        entries = []
        buttons = getattr(app, "buttons", None) if app is not None else None
        if isinstance(buttons, (list, tuple)):
            for entry in buttons[:limit]:
                entries.append({"text": (entry or {}).get("text")
                                if isinstance(entry, dict) else repr(entry),
                                "cls": ui.spec_cls_name(entry),
                                "args": ui.spec_args(entry)})
        return entries

    def run_window(label, app, args, kwargs, call, init_args=None):
        """`call()` を窓で包み、前後の写しと窓の間の出来事を1行にする。"""
        window = {"cls": label, "texts": [], "days": [], "saves": 0, "dots": 0, "overflow": 0,
                  "inner": [], "thread": threading.current_thread().name,
                  "day_threads": [], "save_threads": []}
        before = None
        started = time.monotonic()
        state["windows"].append(window)
        try:
            try:
                before = snapshot(app)
                write("{}: args={} kwargs={} init_args={} from {}".format(
                    label, frames.repr_value(args), frames.repr_value(kwargs), init_args, frames.caller()))
                write("    before gold={} day={} facility={} holders={}".format(
                    before["gold"], before["day"], before["facility"], before["holders"]))
            except Exception:
                ctx.log_exc("reinforcement probe: cannot record before the window")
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
                    "init_args": init_args,
                    "gold_before": (before or {}).get("gold"), "gold_after": after.get("gold"),
                    "day_before": (before or {}).get("day"), "day_after": after.get("day"),
                    "facility": after.get("facility"), "facility_type": after.get("facility_type"),
                    "holders_before": (before or {}).get("holders"), "holders_after": after.get("holders"),
                    "diff": diff,
                    "elapse_days_calls": window["days"], "save_game_calls": window["saves"],
                    "window_thread": window["thread"],
                    "elapse_days_threads": window["day_threads"],
                    "save_game_threads": window["save_threads"],
                    "texts": window["texts"], "texts_dropped": window["overflow"],
                    "loading_dots": window["dots"], "inner": window["inner"],
                    "buttons_after": buttons_brief(app),
                    "seconds": round(time.monotonic() - started, 1),
                }
                write("{} done in {}s: gold {} -> {} elapse_days={} save_game={} texts={}".format(
                    label, row["seconds"], row["gold_before"], row["gold_after"],
                    window["days"], window["saves"], len(window["texts"])))
                write("    holders after {}".format(after.get("holders")))
                for entry in diff.get("changed", []):
                    write("    changed {} {!r}: {}".format(entry["where"], entry["name"], entry["fields"]))
                for entry in diff.get("added", []):
                    write("    added {} {}".format(entry["where"], entry["item"]))
                for entry in diff.get("removed", []):
                    write("    removed {} {}".format(entry["where"], entry["item"]))
                for text in window["texts"]:
                    write("    text: {!r}".format(text))
                for entry in row["buttons_after"]:
                    write("    next button: {!r} cls={} args={}".format(
                        entry["text"], entry["cls"], entry["args"]))
                record(row)
            except Exception:
                ctx.log_exc("reinforcement probe: cannot record the window")

    # ------------------------------------------------------------ マネージャの窓
    def install_manager(cls_name):
        @ctx.wrap("__main__:{}.__init__".format(cls_name), required=False, safe=True)
        def manager_init(orig, self, *args, **kwargs):
            result = orig(self, *args, **kwargs)
            try:
                init_args = [frames.repr_value(a) for a in args[1:]]
                remember_init(self, init_args)
                write("-" * 72)
                write("{}.__init__(args={} kwargs={}) from {}".format(
                    cls_name, init_args, frames.repr_value(kwargs), frames.caller()))
            except Exception:
                pass
            return result

        @ctx.wrap("__main__:{}.execute".format(cls_name), required=False, safe=True)
        def manager_execute(orig, self, *args, **kwargs):
            app = getattr(self, "app", None) or ui.find_app()
            return run_window("{}.execute".format(cls_name), app, args, kwargs,
                              lambda: orig(self, *args, **kwargs), init_args_of(self))

    for name in MANAGERS:
        install_manager(name)

    def install_manager_method(cls_name, method):
        @ctx.wrap("__main__:{}.{}".format(cls_name, method), required=False, safe=True)
        def manager_method(orig, self, *args, **kwargs):
            app = getattr(self, "app", None) or ui.find_app()
            return run_window("{}.{}".format(cls_name, method), app, args, kwargs,
                              lambda: orig(self, *args, **kwargs), init_args_of(self))

    for cls_name, method in MANAGER_METHODS:
        install_manager_method(cls_name, method)

    def install_app_window(method):
        @ctx.wrap("__main__:InstantaleApp.{}".format(method), required=False, safe=True)
        def app_window(orig, self, *args, **kwargs):
            return run_window("InstantaleApp.{}".format(method), self, args, kwargs,
                              lambda: orig(self, *args, **kwargs))

    for method in APP_WINDOWS:
        install_app_window(method)

    # ------------------------------------------------------------ 値段の問い合わせ
    # 品を強化の欄に置く・外すたび（`try_place_item`）と、強化の後に呼ばれる。戻り値は None で、
    # 値段は `app.equipment_upgrade_price` に書かれる。置いたときは窓の外なので、ここで小さな窓を開けて
    # 中の計算（`get_equipment_price` など）も録る。窓の外でも録る（遊ぶ側の操作でしか呼ばれない）。
    @ctx.wrap("__main__:InstantaleApp.get_upgrade_equipment_price", required=False, safe=True)
    def get_upgrade_equipment_price(orig, self, *args, **kwargs):
        mini = {"cls": "get_upgrade_equipment_price", "texts": [], "days": [], "saves": 0, "dots": 0,
                "overflow": 0, "inner": [], "thread": threading.current_thread().name,
                "day_threads": [], "save_threads": []}
        state["windows"].append(mini)
        try:
            result = orig(self, *args, **kwargs)
        finally:
            close_window(state["windows"], mini)
        try:
            price = getattr(self, "equipment_upgrade_price", None)
            write("get_upgrade_equipment_price -> {} equipment_upgrade_price={} gold={} inner={} from {}".format(
                frames.repr_value(result), frames.repr_value(price), ui.gold_of(self), mini["inner"],
                frames.caller()))
            record({"at": now(), "phase": "get_upgrade_equipment_price",
                    "result": result if isinstance(result, (int, float)) else frames.repr_value(result),
                    "equipment_upgrade_price": price if isinstance(price, (int, float)) else frames.repr_value(price),
                    "gold": ui.gold_of(self), "inner": mini["inner"]})
            if state["windows"]:
                state["windows"][-1]["inner"].append(
                    "get_upgrade_equipment_price -> {} ({})".format(frames.repr_value(price), mini["inner"]))
        except Exception:
            ctx.log_exc("reinforcement probe: cannot record the price")
        return result

    # ------------------------------------------------------------ 欄の開閉と紐付け
    def install_note(target, head):
        @ctx.wrap(target, required=False, safe=True)
        def note(orig, *args, **kwargs):
            result = orig(*args, **kwargs)
            try:
                write("{}(args={} kwargs={}) from {}".format(
                    head, frames.repr_value(args[1:]), frames.repr_value(kwargs), frames.caller()))
            except Exception:
                pass
            return result

    for target, head in (
            ("__main__:InstantaleApp.toggle_reinforcement_inventory_window", "toggle_reinforcement_inventory_window"),
            ("scripts.hud.new_hud:InstanTaleHUD.toggle_reinforcement_inventory_visibility",
             "toggle_reinforcement_inventory_visibility"),
            ("scripts.hud.new_hud:InstanTaleHUD.set_reinforce_equipment_button_callback",
             "set_reinforce_equipment_button_callback")):
        install_note(target, head)

    # ------------------------------------------------------------ 段の中の道
    def install_inner(target, head):
        @ctx.wrap(target, required=False, safe=True)
        def inner(orig, *args, **kwargs):
            watching = bool(state["windows"])
            if watching:
                try:
                    shown = args if target.startswith("scripts.functions:") else args[1:]
                    write("    -> {}(args={} kwargs={}) from {}".format(
                        head, frames.repr_value(shown), frames.repr_value(kwargs), frames.caller()))
                except Exception:
                    pass
            result = orig(*args, **kwargs)
            if watching:
                try:
                    write("    <- {} returned {}".format(head, frames.repr_value(result)))
                    if state["windows"]:
                        state["windows"][-1]["inner"].append("{}{} -> {}".format(
                            head, frames.repr_value(args if target.startswith("scripts.functions:")
                                                    else args[1:]), frames.repr_value(result)))
                except Exception:
                    pass
            return result

    for target, head in INNER:
        install_inner(target, head)

    # ------------------------------------------- 日数送り・セーブ・文言（窓の中だけ）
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

    ctx.log("reinforcement probe: ready ({}, {})".format(LOG_BASENAME, RECORD_BASENAME))
