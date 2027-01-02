# -*- coding: utf-8 -*-
"""所持品・装備欄・仲間との受け渡しを1枚の画面にまとめる。遊ぶ側の仕様は DOC.md。

計算は `rules.py`、画面は `window.py`。

##### ゲームのどこに触るか

- 所持品のアイコン（`toggle_center_inventory_window`）と、仲間との受け渡し
  （`toggle_twin_inventory_window` の場面 `party_transfer`。`402_` が開く）を横取りし、ゲームの画面は開かない
- 所持品のアイコンからは主人公だけの画面、受け渡しからは主人公とその仲間の画面を開く（`view["pair"]`）
- 装備欄を持つ MOD（`333_`）が居ないときは、窓口が本体の2枠（武器・防具）で答える。仲間には装備欄が無く、渡すことだけができる
- 装備欄を組めないとき（ロードの途中など）は横取りせず、ゲームの画面のままにする
- 装備の出し入れは窓口 `equipment`（`slots` / `preview` / `place` / `remove`）に頼む。`equipments` は書かない
- 使う・捨てるは窓口 `item_use`。仲間に使うのと使った後の見込みは、答える MOD（`134_`）が居るときだけ出る
- 受け渡しは `items.hand_over`。装備が人をまたいで動いたら、ゲームの保存を1回呼ぶ
  （装備欄の控えと持ち物のセーブがずれたまま終わらないように）
- 戦闘中と AI の応答を待っている間は、仲間の持ち物と装備を動かせない（`402_` と同じ）。主人公の分はゲームと同じく動かせる
- 整頓とマスの移動は `Item.grid_pos` を書くだけ
"""
from instantale_modloader import equipment, expressions, frames, i18n, item_use, items, loads, npcs, outfits, panels, \
    state as loader_state, ui

from . import rules, window

t = i18n.translator(__file__)

# ---- 文（ゲーム画面の文は常体。原文に印を付け、画面に出す所で `t()` で引く。TECH.md §5.17）
TITLE = i18n.mark("装備と所持品")
GOLD_TEXT = i18n.mark("所持金 {gold}")
STATUS_TEXT = i18n.mark("Lv {level}   HP {now}/{full}")
KIND_PRICE = i18n.mark("{kind}   {price} {amount}")
GIVE = i18n.mark("{name}に渡す")
GIVE_ANY = i18n.mark("仲間に渡す")
DISCARD = i18n.mark("捨てる")
DISCARD_ASK = i18n.mark("捨てる？")
KEEP = i18n.mark("やめる")
EQUIP = i18n.mark("装備する")
UNEQUIP = i18n.mark("外す")
USE = i18n.mark("使う")
STAMINA = i18n.mark("スタミナ")
NO_ROOM = i18n.mark("{name}の所持品に空きがない")
LOCKED = i18n.mark("今は仲間の持ち物を動かせない")
ON_LOAN = i18n.mark("今は装備を替えられない")
FAILED = i18n.mark("できなかった")

# ---- コード側の決まり
LOG_BASENAME = "inventory_overhaul.log"
STORE_ATTR = "_instantale_inventory_overhaul"
#: `402_` の受け渡しの場面の名前。
SITUATION = "party_transfer"
PLAYER = ui.PLAYER_ID
#: 画面を開いている間に、ゲームの側の変化（HP・手待ち・戦闘）を見る間隔（秒）。
WATCH_EVERY = 0.3


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    owner = ctx.mod_name or "938_inventory_overhaul"
    store = loader_state.process_store(STORE_ATTR, {"window": None})
    screen = ui.Screen(ctx, write, tag="inventory", mark="mod_inventory_overhaul")
    save_soon = ui.saver(ctx, write, "inventory")
    shown = panels.Toggle(store, key="window", log_exc=lambda text: ctx.log_exc("inventory: " + text))
    #: 画面を開いている間の状態。`pair` は仲間の枠も出す画面か（偽なら主人公だけ）。`refs` は画面に出した品 {番号: (人物の id, 品)}、`seen` は最後に描いた時のゲームの側の値。
    view = {"win": None, "partner": None, "picked": None, "note": "", "asking": False, "refs": {}, "seen": None,
            "serial": 0, "pair": False}

    # ------------------------------------------------------------ ゲームを読む
    def people(app):
        """主人公と同行中の仲間 `{id: 人物}`（一覧の順）。"""
        found = {PLAYER: getattr(app, "player", None)}
        for member_id in ui.party_member_ids(app):
            member = ui.character_of(app, member_id)
            if member is not None:
                found[str(member_id)] = member
        return found

    def name_of(app, pid):
        return ui.player_name(app) if pid == PLAYER else ui.character_name(app, pid, limit=None)

    def bag_of(character):
        """所持品のマスにある品の並び（`equipment.slots` を聞いた後に読む）。

        `333_` が居れば装備中の品は入らない。居なければ、ゲームと同じく装備中の品もマスを占める。
        """
        return list((items.inventory_of(character) or {}).values())

    def save_gear(app, pid):
        """装備を変えた後の保存。`333_` は主人公の装備の控えを自分で書くので、仲間の分だけ。"""
        if pid != PLAYER or not equipment.source_of(equipment.SLOTS) and not locked(app):
            save_soon(app, "equip")

    def locked(app):
        """仲間の持ち物と装備を動かせない間か。"""
        return ui.in_battle(app) or waiting(app)

    def waiting(app):
        """AI の応答などを待っている間か。

        ゲームのウィンドウのフラグは、後処理を通らずに消えると立ったまま残る（GAME.md §2.13.1）。
        そのまま信じると品を使えないままになるので、実際に見えているときだけ数える。
        """
        busy = [one for one in ui.busy_signals(app) if one != "is_popup_window_opened"]
        return bool(busy) or any(name in ui.WINDOW_DATA for name in ui.shown_windows(app))

    def worn_by(app, item, team=None):
        """その品を着けている人 `(人物の id, 部位)`。誰も着けていなければ None。"""
        for pid, character in (team or people(app)).items():
            for region, _label, held in equipment.slots(app, character) or ():
                if held is item:
                    return pid, region
        return None

    def holder_of(app, item, team=None):
        """品の持ち主の id。着けている品も数える。誰も持っていなければ None。"""
        team = team or people(app)
        for pid, character in team.items():
            if items.key_in(character, item) is not None:
                return pid
        found = worn_by(app, item, team)
        return found[0] if found else None

    def pulse(app):
        """描き直しが要るかを見る値。"""
        return (locked(app), [(pid, npcs.hit_points(one), getattr(one, "physical_integrity", None),
                               len(items.inventory_of(one) or {})) for pid, one in people(app).items()])

    # ------------------------------------------------------------ 画面の中身
    def face_of(app, character):
        path = frames.field(getattr(character, "image_src", None), "face", None)
        path = path if isinstance(path, str) and path else expressions.portrait_path(character)
        return (outfits.resolve(path, app) or path) if path else None

    def portrait_of(app, character):
        path = expressions.portrait_path(character)
        return (outfits.resolve(path, app) or path) if path else None

    def info_of(pid, item, accepts):
        ref = len(view["refs"])
        view["refs"][ref] = (pid, item)
        w, h = rules.size_of(item)
        return {"ref": ref, "name": getattr(item, "name", "") or "", "image": getattr(item, "image_src", None), "rarity": getattr(item, "rarity", None),
                "w": w, "h": h, "selected": item is view["picked"], "accepts": accepts}

    def regions_for(app, pid, item, scene):
        """その人の装備欄で、品が入る部位。種類と大きさだけで決まるので、同じ形の品は1度だけ聞く。"""
        shape = (pid, item.item_type, (item.attributes or {}).get("item_detail"), rules.size_of(item))
        if shape not in scene["fits"]:
            scene["fits"][shape] = [region for region, _label, _held in scene["slots"][pid] if region in rules.DOLL
                                    and equipment.preview(app, scene["team"][pid], item, region) is not None]
        return scene["fits"][shape]

    def person_model(app, pid, character, scene):
        slots = [row for row in scene["slots"][pid] if row[0] in rules.DOLL]
        bag = bag_of(character)
        spots, cols = rules.layout(bag)
        now = equipment.preview(app, character) or {}
        power = {}
        best = scene["best"].get(pid)
        for name in ("attack", "defense"):
            before = int(round(now.get(name, (0, 0))[0]))
            power[name] = (before, int(round(best[1][name][1])) if best else None)
        hp = npcs.hit_points(character) or (0, 0)

        def info(item):
            return info_of(pid, item, accepts(item))

        def accepts(item):
            """この品を落とせる所。"""
            out = []
            for other in scene["panels"]:
                free = other == PLAYER and pid == PLAYER or not scene["locked"]
                if not free:
                    continue
                out.append((other, None))
                if rules.stat_name(item) is not None:
                    out.extend((other, region) for region in regions_for(app, other, item, scene))
            return tuple(out)
        rows, held_now = [], [held for _region, _label, held in slots if held is not None]
        for item in bag:
            one = info(item)
            one["worn"] = any(item is held for held in held_now)
            one["x"], one["y"] = spots[id(item)]
            rows.append(one)
        return {"id": pid, "name": name_of(app, pid), "portrait": portrait_of(app, character),
                "power": power if slots else None,
                "status": t(STATUS_TEXT, level=getattr(character, "experience_level", None) or 1, now=hp[0], full=hp[1]),
                "open": pid == PLAYER or not scene["locked"],
                "slots": [{"name": region, "label": label, "item": info(held) if held is not None else None}
                          for region, label, held in slots],
                "bag": {"cols": cols, "free": rules.free_count(bag), "items": rows}}

    def detail_model(app, scene):
        item, holder = view["picked"], scene["holder"]
        if item is None:
            return None
        attributes = getattr(item, "attributes", None) or {}
        kind = rules.KIND_NAMES.get(attributes.get("item_detail"))
        price = rules.price_of(attributes)
        kind = t(kind) if kind else ""
        out = {"name": getattr(item, "name", "") or "", "image": getattr(item, "image_src", None),
               "rarity": getattr(item, "rarity", None), "w": rules.size_of(item)[0], "h": rules.size_of(item)[1],
               "kind": t(KIND_PRICE, kind=kind, price=i18n.game(price[0]), amount="{:,}".format(price[1]))
               if price else kind,
               "stats": [(i18n.game(name), value) for name, value in rules.stat_rows(attributes)],
               "description": getattr(item, "description", "") or "", "note": view["note"], "actions": []}
        if view["asking"]:
            out["ask"] = t(DISCARD_ASK)
            out["actions"] = [{"name": "discard", "text": t(DISCARD), "enabled": True, "danger": True},
                              {"name": "keep", "text": t(KEEP), "enabled": True}]
            return out
        other = scene["partner"] if holder == PLAYER else PLAYER
        if other is not None:
            give = {"name": "give", "text": t(GIVE, name=name_of(app, other)), "enabled": not scene["locked"]}
            if not view["pair"] and len(scene["team"]) > 2:
                # 主人公だけの画面では渡す相手が決まっていないので、ボタンから一覧を開いて選ぶ
                give.update({"text": t(GIVE_ANY), "mates": [
                    {"id": pid, "name": name_of(app, pid), "on": False, "face": face_of(app, one),
                     "free": rules.free_count(bag_of(one))} for pid, one in scene["team"].items() if pid != PLAYER]})
            out["actions"].append(give)
        if holder == PLAYER and scene["worn"] is None:
            out["actions"].append({"name": "ask", "text": t(DISCARD), "enabled": True})
        return out

    def row_model(app, pid, character, scene):
        item = view["picked"]
        row = {"id": pid, "name": name_of(app, pid), "face": face_of(app, character)}
        mine = pid == PLAYER and scene["holder"] == PLAYER
        if item is not None and rules.stat_name(item) is not None:
            stat = rules.stat_name(item)
            labels = {region: (label, held) for region, label, held in scene["slots"][pid]}
            if scene["worn"] is not None and scene["worn"][0] == pid:
                region = scene["worn"][1]
                seen, text, held = equipment.preview(app, character, None, region), t(UNEQUIP), item
            else:
                best = scene["best"].get(pid)
                if best is None:
                    return row
                region, seen = best
                text, held = t(EQUIP), labels[region][1]
            if seen is None:
                return row
            row.update({"part": labels[region][0],
                        "held": {"name": getattr(held, "name", "") or "", "rarity": getattr(held, "rarity", None)}
                        if held is not None else None,
                        "power": (stat, int(round(seen[stat][0])), int(round(seen[stat][1]))),
                        "button": {"text": text, "enabled": mine or not scene["locked"]}})
            return row
        usable = item is not None and item_use.can_use(item) and (pid == PLAYER or item_use.source_of(item_use.GIVE))
        found = item_use.effect(app, item, character) if usable else None
        seen = found or {}
        key = "stamina" if "stamina" in seen and "hp" not in seen else "hp"
        if key == "stamina":
            now, after, top = seen[key]
        else:
            now, top = npcs.hit_points(character) or (0, 1)
            now, after, top = seen.get("hp") or (now, now, top)
        row["vital"] = {"label": t(STAMINA) if key == "stamina" else "HP", "now": now, "after": after, "top": top,
                        "known": found is not None}
        if usable:
            row["button"] = {"text": t(USE), "enabled": not waiting(app)
                             and (scene["holder"] == PLAYER or not scene["locked"])}
        return row

    def build_model(app):
        team = people(app)
        members = [pid for pid in team if pid != PLAYER]
        if view["partner"] not in members:
            view["partner"] = members[0] if members else None
        view["refs"] = {}
        scene = {"team": team, "fits": {}, "partner": view["partner"], "locked": locked(app),
                 "slots": {pid: equipment.slots(app, one) or [] for pid, one in team.items()}}
        pair = view["pair"] and bool(members)
        scene["panels"] = [PLAYER] + ([view["partner"]] if pair else [])
        #: 下の行に出る人。主人公だけの画面では、選べる品も主人公の物だけになる
        rowed = team if pair else {PLAYER: team[PLAYER]}
        item = view["picked"]
        scene["holder"] = holder_of(app, item, rowed) if item is not None else None
        if scene["holder"] is None:
            view.update({"picked": None, "asking": False, "note": ""})
            item = None
        scene["worn"] = worn_by(app, item, team) if item is not None else None
        scene["best"] = {}
        if item is not None and rules.stat_name(item) is not None:
            for pid, one in rowed.items():
                if scene["worn"] is None or scene["worn"][0] != pid:
                    found = rules.best_region([row for row in scene["slots"][pid] if row[0] in rules.DOLL], item,
                                              lambda region, one=one: equipment.preview(app, one, item, region))
                    if found is not None:
                        scene["best"][pid] = found
        model = {"gold": t(GOLD_TEXT, gold="{:,}".format(int(ui.gold_of(app) or 0))),
                 "panels": [person_model(app, pid, team[pid], scene) for pid in scene["panels"]],
                 "detail": detail_model(app, scene),
                 "rows": [row_model(app, pid, one, scene) for pid, one in rowed.items()
                          if scene["slots"][pid] or item is None or rules.stat_name(item) is None]}
        if pair and len(members) > 1:
            model["panels"][1]["mates"] = [{"id": pid, "name": name_of(app, pid), "on": pid == view["partner"],
                                           "face": face_of(app, team[pid]), "hp": npcs.hit_points(team[pid])}
                                          for pid in members]
            for row in model["rows"]:
                if row["id"] != PLAYER:
                    row["shown"] = row["id"] == view["partner"]
        view["seen"] = pulse(app)
        return model

    def refresh():
        app = ui.find_app()
        if view["win"] is not None and app is not None and shown.current() is not None:
            view["win"].render(build_model(app))

    # ------------------------------------------------------------ 品を動かす
    def refuse(app, pid, answer):
        """断られた理由を、詳細の欄に出す文にする。"""
        write("refused: {} ({})".format(answer, pid))
        if answer == equipment.NO_ROOM:
            view["note"] = t(NO_ROOM, name=name_of(app, pid))
        else:
            view["note"] = t(ON_LOAN) if answer == equipment.ON_LOAN else t(FAILED)
        return False

    def arrange(bag, item):
        """マスは足りるが `item` の形の隙間が無いとき、所持品を並べ直して空ける。空けた位置を返す。入らなければ None。"""
        spots = rules.tidy(bag + [item])
        for one in bag if spots else ():
            one.grid_pos = list(spots[id(one)])
        return spots[id(item)] if spots else None

    def put_on(app, pid, item, region):
        """`equipment.place` を呼ぶ。居た品が所持品の隙間に戻れなければ、並べ直してもう一度呼ぶ。"""
        character = people(app)[pid]
        answer = equipment.place(app, character, item, region)
        if answer == equipment.NO_ROOM:
            held = next((one for name, _label, one in equipment.slots(app, character) or () if name == region), None)
            if held is not None and arrange([one for one in bag_of(character) if one is not item], held):
                answer = equipment.place(app, character, item, region)
        return answer

    def take_off(app, pid, item, passing=False):
        """着けている品を外す。着けていなければ何もしない。断られたら偽。`passing` はすぐほかの人へ渡す品（空きが要らない）。"""
        found = worn_by(app, item)
        if found is None:
            return True
        character = people(app)[pid]
        answer = equipment.remove(app, character, item, room=not passing)
        if answer == equipment.NO_ROOM and arrange(bag_of(character), item):
            answer = equipment.remove(app, character, item)
        return answer == "unequipped" or refuse(app, pid, answer)

    def transfer(app, item, giver, taker, wish=None):
        """品を人から人へ。着けている品は外してから渡す。渡せたら真。"""
        team = people(app)
        if locked(app):
            view["note"] = t(LOCKED)
            return False
        equipment.slots(app, team[taker])               # 着けている品を持ち物の辞書から抜いてから、空きを見る
        bag = bag_of(team[taker])
        spot = rules.room_for(bag, item, wish) or arrange(bag, item)
        if spot is None:
            return refuse(app, taker, equipment.NO_ROOM)
        if not take_off(app, giver, item, passing=True):
            return False
        if items.hand_over(app, item, team[giver], team[taker], write) is None:
            return refuse(app, giver, "not handed over")
        item.grid_pos = list(spot)
        write("gave {!r}: {} -> {}".format(frames.short(getattr(item, "name", ""), 60), giver, taker))
        save_soon(app, "transfer")
        return True

    def wear(app, item, giver, taker, region):
        """品を `taker` の部位へ入れる。ほかの人の品は渡してから入れ、入らなければ元へ戻す。"""
        team = people(app)
        if giver == taker:
            if taker != PLAYER and locked(app):
                view["note"] = t(LOCKED)
                return False
            answer = put_on(app, taker, item, region)
            if answer != "equipped":
                return refuse(app, taker, answer)
            save_gear(app, taker)
            return True
        if locked(app):
            view["note"] = t(LOCKED)
            return False
        if not equipment.source_of(equipment.SLOTS):
            # ゲームの2枠では、装備中の品も所持品のマスを占める。先に空きへ渡す
            return transfer(app, item, giver, taker) and wear(app, item, taker, taker, region)
        before = worn_by(app, item, team)
        if not take_off(app, giver, item, passing=True):
            return False
        spot = item.grid_pos
        if items.hand_over(app, item, team[giver], team[taker], write) is None:
            return refuse(app, giver, "not handed over")
        answer = put_on(app, taker, item, region)
        if answer != "equipped":
            items.hand_over(app, item, team[taker], team[giver], write)
            item.grid_pos = spot
            if before is not None:
                put_on(app, giver, item, before[1])
            return refuse(app, taker, answer)
        write("gave {!r} to wear: {} -> {} {}".format(
            frames.short(getattr(item, "name", ""), 60), giver, taker, region))
        save_soon(app, "transfer")
        return True

    def use(app, item, holder, pid):
        """品を使う。使えるのは主人公の持ち物の品だけなので、仲間の品は渡してから使う。"""
        team = people(app)
        if waiting(app) or holder != PLAYER and locked(app):
            view["note"] = t(LOCKED)
            return
        spot = item.grid_pos
        if holder != PLAYER and items.hand_over(app, item, team[holder], team[PLAYER], write) is None:
            refuse(app, holder, "not handed over")
            return
        started = item_use.use(app, item, None if pid == PLAYER else pid)
        write("use {!r} on {}: {}".format(frames.short(getattr(item, "name", ""), 60), pid, started))
        refused = not started or items.key_in(team[PLAYER], item) is not None     # ゲームが断った品は持ち物に残る
        if refused and holder != PLAYER:
            items.hand_over(app, item, team[PLAYER], team[holder], write)
            item.grid_pos = spot
        if refused:
            view["note"] = t(FAILED)
        elif ui.in_battle(app):
            shown.close()                               # 使うと手番が進む

    # ------------------------------------------------------------ 押したとき
    def picked_by(ref):
        return view["refs"].get(ref) or (None, None)

    def on_select(ref):
        _pid, item = picked_by(ref)
        if item is not None:
            view.update({"picked": item, "note": "", "asking": False})

    def on_drop(_ref, zone, cell):
        app = ui.find_app()
        # 押した時に選んで描き直しているので、番号は前の画面のもの。運んでいるのは選んだ品
        item = view["picked"]
        pid = holder_of(app, item) if item is not None else None
        if pid is None:
            return
        view.update({"note": "", "asking": False})
        if zone is None:
            if pid != PLAYER and locked(app):
                view["note"] = t(LOCKED)
            elif take_off(app, pid, item):
                save_gear(app, pid)
            return
        target, region = zone
        if region is not None:
            wear(app, item, pid, target, region)
            return
        wish = (cell[0], rules.ROWS - cell[1] - rules.size_of(item)[1]) if cell is not None else None
        if target != pid:
            transfer(app, item, pid, target, wish)
            return
        if target != PLAYER and locked(app):
            view["note"] = t(LOCKED)
            return
        bag = bag_of(people(app)[pid])
        was_worn = not any(one is item for one in bag)
        taken_off = worn_by(app, item) is not None
        if not take_off(app, pid, item):
            return
        spot = rules.room_for(bag, item, wish)
        # 所持品の中で動かすときは、埋まっているマスへは動かさない
        if spot is not None and (was_worn or spot == wish):
            item.grid_pos = list(spot)
        if taken_off:
            save_gear(app, pid)

    def on_mate(pid):
        view.update({"partner": pid, "note": "", "asking": False})

    def on_give(pid):
        """主人公だけの画面で、一覧から渡す相手を選んだ。渡した品は、描き直すときに選んだ状態から外れる。"""
        app, item = ui.find_app(), view["picked"]
        if item is not None and pid in people(app) and holder_of(app, item) == PLAYER:
            view.update({"note": "", "asking": False})
            transfer(app, item, PLAYER, pid)

    def on_tidy(pid):
        bag = bag_of(people(ui.find_app())[pid])
        spots = rules.tidy(bag)
        for item in bag if spots else ():
            item.grid_pos = list(spots[id(item)])

    def on_row(pid):
        app, item = ui.find_app(), view["picked"]
        holder = holder_of(app, item) if item is not None else None
        if holder is None:
            return
        view.update({"note": "", "asking": False})
        if rules.stat_name(item) is None:
            use(app, item, holder, pid)
            return
        found = worn_by(app, item)
        if found is not None and found[0] == pid:
            if pid != PLAYER and locked(app):
                view["note"] = t(LOCKED)
            elif take_off(app, pid, item):
                save_gear(app, pid)
            return
        character = people(app)[pid]
        best = rules.best_region([row for row in equipment.slots(app, character) or () if row[0] in rules.DOLL], item,
                                 lambda region: equipment.preview(app, character, item, region))
        if best is not None:
            wear(app, item, holder, pid, best[0])

    def on_action(name):
        app, item = ui.find_app(), view["picked"]
        holder = holder_of(app, item) if item is not None else None
        if holder is None:
            return
        view["note"] = ""
        view["asking"] = name == "ask"
        if name == "give":
            transfer(app, item, holder, view["partner"] if holder == PLAYER else PLAYER)
        elif name == "discard" and holder == PLAYER:
            gone = item_use.discard(app, item)
            write("discard {!r}: {}".format(frames.short(getattr(item, "name", ""), 60), gone))
            if not gone:
                view["note"] = t(FAILED)

    def on_hover(ref):
        item = picked_by(ref)[1]
        return panels.item_detail(item) if item is not None else None

    def then_refresh(fn):
        def press(*args):
            def run():
                try:
                    fn(*args)
                finally:
                    refresh()
            screen.guarded(run)
        return press

    handlers = {"select": then_refresh(on_select), "drop": then_refresh(on_drop), "mate": then_refresh(on_mate),
                "give": then_refresh(on_give),
                "tidy": then_refresh(on_tidy), "row": then_refresh(on_row), "action": then_refresh(on_action),
                "hover": on_hover}

    # ------------------------------------------------------------ 開く・閉じる
    def watch(serial):
        """品を使った後の HP や手待ちの変化を、画面に映す。画面を閉じたら止まる。"""
        app = ui.find_app()
        if serial != view["serial"] or view["win"] is None or app is None or ctx.superseded():
            return
        if not view["win"].held and pulse(app) != view["seen"]:
            refresh()
        screen.schedule(lambda: watch(serial), WATCH_EVERY)

    def opener(app, on_dismiss):
        def closed():
            on_dismiss()
            view.update({"win": None, "refs": {}, "picked": None, "serial": view["serial"] + 1})
            write("closed")
        win = window.PackWindow(app, build_model(app), handlers, title=t(TITLE), on_dismiss=closed, write=write)
        view["win"] = win
        return win.view

    def open_pack(app, partner=None):
        """画面を開く。`partner`（仲間の id）を渡すと、その仲間と並べる。装備欄を組めなければ開かずに偽。"""
        if app is None or getattr(app, "player", None) is None or equipment.slots(app, app.player) is None:
            return False
        view.update({"win": None, "pair": partner is not None, "partner": partner or view["partner"], "picked": None, "note": "", "asking": False,
                     "serial": view["serial"] + 1})
        if shown.open(app, opener) is None:
            return False
        write("opened: partner={}".format(partner))
        watch(view["serial"])
        return True

    @ctx.wrap("__main__:InstantaleApp.toggle_center_inventory_window", safe=True)
    def toggle_center(orig, self, *args, **kwargs):
        """所持品のアイコン。主人公だけの画面を開く。開いていれば閉じる。"""
        if shown.close() or open_pack(self):
            return None
        return orig(self, *args, **kwargs)

    @ctx.wrap("__main__:InstantaleApp.toggle_twin_inventory_window", required=False, safe=True)
    def toggle_twin(orig, self, *args, **kwargs):
        """仲間との受け渡し。主人公とその仲間の画面を開く。"""
        names = ("left_inventory_obtainer", "right_inventory_obtainer", "left_label_text", "situation")
        right, situation = (frames.arg(args, kwargs, name, names) for name in (names[1], names[3]))
        if situation == SITUATION:
            pid = next((one for one, who in people(self).items() if who is right and one != PLAYER), None)
            if pid is not None and open_pack(self, pid):
                return None
        return orig(self, *args, **kwargs)

    def leave(_call=None):
        shown.close()
        view["partner"] = None

    loads.on(owner, ctx, (loads.WORLD, loads.TITLE), before=leave, write=write)
    shown.close()                                       # 前の世代の画面は、押しても前の処理へ届く
