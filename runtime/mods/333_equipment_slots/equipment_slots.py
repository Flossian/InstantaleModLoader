# -*- coding: utf-8 -*-
"""所持品の窓の左に装備欄を足す。装備はドラッグか右クリックの「装備」で移す。

装備欄は本体の `InventoryGrid`（6列×10行）をもう1枚作ったもの。
本体の `InventoryItem.get_all_inventories()` は HUD の `FloatLayout` の中からグリッドを探す
（GAME.md §2.13.3）ので、同じ場所に置けばドラッグの受け渡しは本体の処理がそのまま効く。
部位はそのグリッドの上の矩形（`slots.REGIONS`）で、
ドロップは「その部位に収まる・種類が合う・空いている」ときだけ受ける（`is_valid_placement` の包み）。

- 装備中の品は持ち物の辞書から抜き、装備欄の辞書（`sys` に置く）だけに持つ。本体は窓を開くたびに
  持ち物の辞書から品を並べ直すので、抜いておけば所持品にも売買・クラフト・強化の窓にも出ない。
  セーブのときだけ、書き出す直前の JSON へ合流させる
- 装備欄の辞書は装備欄のグリッドの持ち物の辞書でもある（本体はドラッグで品を出すときそこから抜く）
- どの品がどの部位に居るかは MOD の控え（世界×主人公ごと。`{持ち主の鍵: {品の鍵: [x, y]}}`、y は上から）
- 持ち主ごとに scope（辞書・控えの鍵・窓の場面）を持つ。主人公は所持品の窓、仲間は
  `402_party_inventory_transfer` の受け渡しの窓
- 本体が読む装備は `equipments` の `weapon` / `wearable` の2つだけなので、手の武器で攻撃力が最高の1つと
  全部位の防具で防御力が最高の1つを渡す。合算（設定）は戦闘の数と画面上部の表示のときにだけ作る
- 戦闘の数（`319_`）と審判への文（`401_`）へは、ローダの窓口 `combat` を通して答える（TECH.md §3.3.5）

遊び方は DOC.md、検証の記録と決めた仕様は VERIFICATION.md §3.70、ゲーム側の事実は GAME.md §2.13.3。

フック（火力・防御・格子の判定と配置・セーブの書き出し・タッチ）は、
引数を受け取った形のまま元の関数へ渡す（名前付きで受けて位置引数に直さない。TECH.md の規則の表）。
差し替える値（武器攻撃力・防御）は来た側に合わせて書く。
ステータス欄の文・戦闘の1手・持ち物の移動・二つ並びの窓・タイトルへ戻るは、ローダの窓口
（`status_text` / `battles` / `twin_windows` / `loads`。TECH.md §3.3.21）に前後の処理だけを預ける。
"""
import re
import sys

from instantale_modloader import (battles, choices, combat, equipment, frames, gctuning, i18n, loads, state,
                                  status_text, twin_windows, ui)
# 関数の中で品の辞書を `items` と呼んでいるので、ローダの部品は別名で読む。
from instantale_modloader import items as item_api

from . import slots as rules

#: 画面に出す文の訳（`lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)

LOG_BASENAME = "equipment_slots.log"
STORE_ATTR = "_instantale_equipment_slots_store"
CONTAINER_ATTR = "_instantale_equipment_slots_container"
#: 仲間の装備欄の辞書 {"npc:<id>": {鍵: Item}}。主人公の辞書と同じく sys に置く。
CONTAINERS_ATTR = "_instantale_equipment_slots_npc_containers"
#: 402_ の受け渡しの窓の場面名（`toggle_twin_inventory_window(..., situation)`）。仲間の装備欄はこの窓にだけ出す。
SITUATION_TWIN = "party_transfer"
PANEL_ATTR = "_instantale_equipment_slots_panel"
GRID_ATTR = "_instantale_equipment_slots_grid"
GRID_MODULE, GRID_CLASS = "scripts.hud.new_hud", "InventoryGrid"

#: 装備欄を出してから、装備中の品を並べるまでの待ち（秒）。0 は次のフレーム。
#: 同じフレームでは置かない（組んだばかりのグリッドはマスの位置がまだ無い。GAME.md §2.13.3）。
SETTLE_DELAY = 0.0

# GUI から変えられる値（mod.json の "settings" と同じ名前・既定値。TECH.md §3.8）。
#: 小さい品を部位いっぱいに広げて描く（1×1 を 2×2 の部位なら 2 倍）。
SCALE_TO_FIT = True
#: 装備欄の品を合算して戦闘と画面上部の Atk/Def に効かせる。切ると最高値の1品だけ（本体どおり）。
COMBINE_SLOTS = False
#: 合算の圧縮率（%）。最高値の品はそのまま、残りの品にこの率を掛けて足す。
COMBINE_ATTACK_PERCENT = 50
COMBINE_DEFENSE_PERCENT = 10

#: 画面上部の能力欄の行（`Atk:432(+500)`）。括弧の中が装備の値。
STATUS_LINE = re.compile(r"^(Atk|Def):([0-9.]+)\(\+([0-9.]+)\)", re.M)

#: 窓口 `status_text` で書き換える順（小さいほど先）。自分で包んでいたときは 345（日付の行）→ 333 → 130（通貨）の
#: 順に書き換えていたので、345 の 10 と 130 の 30 の間に置く。
STATUS_ORDER = 20

#: 持ち主 → scope（ゲーム抜きの試験から引くため）。`apply()` が差す。
SCOPE_FOR = None
#: しまう装備欄を空に戻す関数（ゲーム抜きの試験から呼ぶため）。`apply()` が差す。
RELEASE_GRID = None
#: 装備欄の品 {持ち物の鍵: Item}。`apply()` が差す（ゲーム抜きの試験から中身を見るため）。
#: 実体は `sys` に置く（装備中の品は持ち物の辞書に居ないので、注入し直しで MOD の
#: モジュールが読み直されても消えないようにする。TECH.md §5.5 と同じ理由）。
CONTAINER = None


def _store(ctx, write):
    """周回（世界×主人公）ごとの控え。`apply()` の外（プロセス側）に1つ（TECH.md §5.5）。"""
    store = getattr(sys, STORE_ATTR, None)
    if store is None:
        store = state.WorldStore(ctx, "equipment_slots", write=write)
        setattr(sys, STORE_ATTR, store)
    # 繋ぎ替えは錠の中で（1回の読み書きが旧世代と新世代の ctx に跨がらないように。`WorldStore.rebind`）
    return store.rebind(ctx, write)


def apply(ctx):
    write = ctx.logger(LOG_BASENAME, tag="equipment slots:")
    schedule = ui.scheduler(ctx, "equipment slots")
    owner = ctx.mod_name or "333_equipment_slots"
    store = _store(ctx, write)
    #: 装備欄の品 {持ち物の鍵: Item}。装備欄のグリッドの item_dict そのもので、
    #: ここに居る間はプレイヤーの持ち物の辞書には居ない（合流するのはセーブの間だけ）。
    global CONTAINER
    container = state.process_store(CONTAINER_ATTR, {})
    CONTAINER = container
    npc_containers = state.process_store(CONTAINERS_ATTR, {})
    #: scope の控え {鍵: scope}。同じ持ち主には同じ辞書を返す（グリッドに付けて見分けるため）。
    scopes = {}
    #: 画面から外してしまってある装備欄 {持ち主の鍵: 装備欄}。次に開くときに使い回す（`drop_panel` / `build_panel`）。
    spare = {}
    #: 周回の鍵 -> その世界の別の主人公の周回（`bucket_of` が世界名だけのファイルを見るたびにディスクを叩かない）。
    checked_others = {}
    #: 仲間の分を移さなかったことを、周回の鍵ごとに1回だけ書く。
    note_once = ctx.once(write)
    #: ドロップ中の品（`try_place_item` → `is_valid_placement` の間だけ）と、MOD 自身が移している最中の旗。
    placing = {"item": None, "moving": False, "native": False, "cell": None}

    def native_manager(app, name, item):
        """本体の ItemEquipManager / ItemUnequipManager を素通しで走らせる（HUD の更新と文言のため）。

        `equipments` はこの MOD が書く（本体も popup 側で書いてから Manager を呼ぶ。223_ の記録）。
        本体は装備のたびに効果音を鳴らすので、装備が変わらないときは呼ばない（`sync_game`）。
        """
        cls = getattr(sys.modules.get("__main__"), name, None)
        if not isinstance(cls, type):
            write("WARN {} not found".format(name))
            return
        placing["native"] = True
        try:
            # execute は窓を閉じるので、中身の equip_item / unequip_item を直接呼ぶ
            method = "equip_item" if name == "ItemEquipManager" else "unequip_item"
            getattr(cls(app), method)(item)
        except Exception:
            ctx.log_exc("equipment slots: {} failed".format(name))
        finally:
            placing["native"] = False

    # ------------------------------------------------------------ 読み取り
    def player_of(app):
        return getattr(app, "player", None) if app is not None else None

    # 持ち物の辞書（入れ物の `.inventory` まで降りる）と、画面の部品の中の品はローダの語彙。
    inventory_of = item_api.inventory_of
    instance_of = item_api.unwrap

    def scope_for(app, owner, create=True):
        """持ち主（Character）の scope。主人公は名前が鍵、仲間は "npc:<id>"。

        `create=False` なら、装備欄をまだ持たない仲間（店の主など）には None。
        """
        if app is None or owner is None:
            return None
        if owner is player_of(app):
            key = str(getattr(owner, "name", None) or "_")
            sc = scopes.get(key)
            if sc is None or sc["owner"] is not owner:
                sc = scopes[key] = {"owner": owner, "key": key, "container": container,
                                    "situation": None, "player": True}
            return sc
        cid = getattr(owner, "id", None)
        if cid is None:
            return None
        key = "npc:" + str(cid)
        sc = scopes.get(key)
        if sc is not None and sc["owner"] is owner:
            return sc
        if not create and key not in npc_containers:
            return None
        sc = scopes[key] = {"owner": owner, "key": key, "container": npc_containers.setdefault(key, {}),
                            "situation": SITUATION_TWIN, "player": False}
        return sc

    def player_scope(app):
        return scope_for(app, player_of(app))

    def scope_of_grid(grid):
        """装備欄のグリッドに付けた scope。装備欄でなければ None。"""
        found = getattr(grid, GRID_ATTR, None)
        return found if isinstance(found, dict) else None

    def bucket_of(app):
        """(周回の鍵, 控え)。控えはセーブと同じ寿命なので世界×主人公で持つ（TECH.md §5.4）。

        世界名だけの鍵だと、同じ世界で作り直した主人公に前の主人公の位置が乗る。
        世界名だけのファイル（版17まで）に残っている分は、初めて引いたときにこの主人公の名の分と
        仲間の分を移し、元のファイルからは消す（次に作り直した主人公へ二度渡さない）。
        仲間の分は持ち主の主人公が分からないので、ファイルに別の主人公の名の分があるときと、
        その世界に別の主人公の周回の控えがあるとき（`state.other_playthroughs`）は移さない
        （実機。死んだ主人公の仲間の位置が、同じ世界で作り直した主人公へ移った）。
        """
        key = state.playthrough_key(app)
        bucket = store.load(key)
        world = state.world_key(app)
        if bucket or world == key or world == state.UNKNOWN_WORLD:
            return key, bucket
        old = store.load(world)
        if not old:
            return key, bucket
        name = str(getattr(player_of(app), "name", None) or "_")
        players = [k for k in old if not str(k).startswith("npc:")]
        if key not in checked_others:
            checked_others[key] = state.other_playthroughs(getattr(store.ctx, "state_dir", None), key)
        mine_only = any(k != name for k in players) or checked_others[key]
        moved = [k for k in list(old)
                 if k == name or (not mine_only and str(k).startswith("npc:"))]
        if mine_only and any(str(k).startswith("npc:") for k in old):
            note_once(key, "left the companions in the world file {!r}: another protagonist played this world ({})"
                      .format(world, ", ".join([k for k in players if k != name] + checked_others[key])))
        if moved:
            for k in moved:
                bucket[k] = old.pop(k)
            store.save(key)
            store.save(world)
            write("moved {} owner(s) from the world file {!r} to {!r}".format(len(moved), world, key))
        return key, bucket

    def positions_of(app, sc):
        """(周回の鍵, この持ち主の控え {品の鍵: [x, y]})。y は上から。"""
        key, bucket = bucket_of(app)
        return key, bucket.setdefault(sc["key"], {})

    def key_of(widget):
        value = frames.attr(widget, "item_id", None)
        return str(value) if value is not None else None

    def equipments_of(player):
        eq = getattr(player, "equipments", None)
        if not isinstance(eq, dict):
            eq = {}
            try:
                player.equipments = eq
            except Exception:
                return None
        return eq

    def is_mine(grid):
        return scope_of_grid(grid) is not None

    def game_class(name):
        module = sys.modules.get(GRID_MODULE)
        cls = getattr(module, name, None) if module is not None else None
        return cls if isinstance(cls, type) else None

    # ------------------------------------------------------------ 座標
    # 控えと rules は「y は上から」。本体の grid_pos / is_valid_placement は「y は下から」。
    def to_game_y(y_top, h):
        return rules.ROWS - y_top - h

    def to_top_y(game_y, h):
        return rules.ROWS - game_y - h

    def cell_of(widget):
        """装備欄に居るウィジェットの左上のマス (x, y_top)。占有していなければ None。"""
        current = frames.attr(widget, "current_slots", None)
        try:
            indices = [int(i) for i in current]
        except (TypeError, ValueError):
            return None
        if not indices:
            return None
        low = min(indices)
        _w, h = rules.size_of(instance_of(widget))
        return (low % rules.COLS, to_top_y(low // rules.COLS, h))

    # ------------------------------------------------------------ 本体との同期
    def current_slots(app, sc):
        _key, positions = positions_of(app, sc)
        return rules.slots_from_positions(positions, sc["container"])

    def sync_npc(app, sc):
        """仲間の `equipments` を装備欄から決め直す。id の文字列で書く（402_ と同じ形。本体の Manager は主人公固定）。"""
        eq = equipments_of(sc["owner"])
        if eq is None:
            return
        slots = current_slots(app, sc)
        container = sc["container"]
        for game_key, _stat in rules.GAME_KEYS:
            want = rules.best(slots, container, game_key)
            want_key = next((k for k, v in container.items() if v is want), None) if want is not None else None
            current = eq.get(game_key)
            current_key = None
            if current is not None:
                current_key = next((k for k, v in container.items() if v is current), None) or str(current)
            if current_key == want_key:
                continue
            if want_key is None:
                eq.pop(game_key, None)
            else:
                eq[game_key] = want_key
            write("{}: {} -> {!r} (was {!r})".format(
                sc["key"], game_key, frames.short(getattr(want, "name", None), 60) if want else None, current_key))

    def container_ready(app, sc):
        """主人公の装備欄の辞書が今の周回で組まれているか。まだなら組む（窓を開くときと同じ `refresh_container`）。

        ロードは辞書を空にし（`world_loaded`）、組み直すのは窓を開くときだった。窓を開かずに戦闘へ入ると、
        1手ごとの `sync_game` が空の辞書を「何も装備していない」と読み、本体の武器と防具を外す
        （VERIFICATION.md §3.77）。
        組めなかったとき（持ち物が読めない）は偽を返し、呼び手は本体の装備に触らない。
        """
        if getattr(sys, CONTAINER_ATTR + "_playthrough", None) is None:
            refresh_container(app, sc)
        return getattr(sys, CONTAINER_ATTR + "_playthrough", None) is not None

    def sync_game(app, sc, force=False):
        """控えから本体の `weapon` / `wearable` を決め直す。

        装備が変わっていなければ本体の `equip_item` は通さない。本体は装備のたびに効果音を鳴らすので、
        毎回通すと、所持品の窓を開くたびに、合算を入れていると戦闘の1手ごとにも装備の音が鳴り、攻撃の効果音が聞こえなくなる
        （VERIFICATION.md §3.75・GAME.md §2.11）。合算の表示は最後の `repaint_status` で描き直す。

        `force`（窓を開いたとき・本体の Manager の後の組み直し）は、画面上部の括弧の中
        （本体が持っている装備の値）が装備欄の最高値と食い違っているときだけ通す。HUD の Atk/Def は
        本体が装備を変えたときにしか塗り直さないため。食い違いはログに残す（どの場面で起きるかは未測定）。
        仲間は `sync_npc`（辞書を書くだけ）。
        """
        if not sc["player"]:
            sync_npc(app, sc)
            return
        if equipment.loan(app, sc["owner"]) is not None:
            # 貸しの間（`336_` の脱獄の決行）は貸した品で戦う。組み直すのは貸しが終わった後
            # （窓口が呼ぶ本体の Manager の後の `resync_after_native`）
            return
        if not container_ready(app, sc):
            return
        player = sc["owner"]
        container = sc["container"]
        eq = equipments_of(player)
        if eq is None:
            return
        slots = current_slots(app, sc)
        items = dict(inventory_of(player) or {})
        items.update(container)
        # 本体のドロップ処理は種類を問わず `equipments[item_type]` を書く（断ったドロップでも）。
        # 本体が読む鍵は weapon / wearable だけなので、それ以外は落とす（装備印の残りもこれで消える）
        for stray in [k for k in eq if k not in dict(rules.GAME_KEYS)]:
            write("dropped stray equipments key {!r}".format(stray))
            eq.pop(stray, None)
        for game_key, _stat in rules.GAME_KEYS:
            want = rules.best(slots, container, game_key)
            current = eq.get(game_key)
            if isinstance(current, str):
                current = items.get(current)
            if current is want:
                if force and want is not None:
                    shown = hud_bonus(app, game_key)
                    value = rules.stat_of(want, _stat)
                    if shown is None or not matches(shown, value):
                        write("refresh {}: the status shows (+{}) but {!r} gives {}".format(
                            game_key, shown, frames.short(getattr(want, "name", None), 60), value))
                        native_manager(app, "ItemEquipManager", want)
                continue
            if current is not None and eq.get(game_key) is not None:
                eq.pop(game_key, None)
                native_manager(app, "ItemUnequipManager", current)
            if want is not None:
                eq[game_key] = want
                native_manager(app, "ItemEquipManager", want)
            write("{} -> {!r} (was {!r})".format(
                game_key, frames.short(getattr(want, "name", None), 60) if want else None,
                frames.short(getattr(current, "name", None), 60) if current else None))
        if COMBINE_SLOTS:
            repaint_status(app)

    def hud_bonus(app, game_key):
        """画面上部の `Atk:432(+580)` の括弧の中（本体が今持っている装備の値）。読めなければ None。

        `status_texts` は本体が書いた素の文字列（合算の置き換えは塗るときの値にだけ入る）。
        """
        text = frames.attr(ui.find_hud(app), "status_texts", None)
        if not isinstance(text, str):
            return None
        label = "Atk" if game_key == "weapon" else "Def"
        for m in STATUS_LINE.finditer(text):
            if m.group(1) == label:
                return m.group(3)
        return None

    def repaint_status(app):
        """画面上部の能力欄を今の文字列で描き直す。

        本体は `status_texts`（Kivy の StringProperty）が変わったときだけ見張りを呼ぶ。最高値の品が
        変わらないドラッグでは文字列が同じなので、合算の値は HP や所持金が動くまで描き変わらなかった
        （VERIFICATION.md §3.70）。見張りを直に呼べば窓口 `status_text` の書き換え（合算の描き変え）を通る。
        """
        status_text.repaint(app)

    def after_change(app, sc):
        key, _positions = positions_of(app, sc)
        sync_game(app, sc)
        store.save(key)
        refresh_marks(app, sc)
        paint_labels(app, sc)

    # ------------------------------------------------------------ 画面の走査
    def item_widgets(app, owner):
        """画面に居る、この持ち主の品のウィジェット。"""
        hud = ui.find_hud(app)
        if hud is None:
            return []
        return [w for w in ui.walk_widgets(hud, max_depth=14)
                if frames.attr(w, "item_instance") not in (frames.MISSING, None)
                and getattr(instance_of(w), "obtainer", None) is owner]

    def refresh_marks(app, sc):
        """装備欄の品に装備印。所持品側は本体の印（2鍵の品）を外す。"""
        for widget in item_widgets(app, sc["owner"]):
            try:
                widget.is_equipped = is_mine(frames.attr(widget, "inventory", None))
                redraw = getattr(widget, "_update_equipped_border", None)
                if callable(redraw):
                    redraw()
            except Exception:
                pass

    def find_grid(app, sc):
        """この持ち主の見えている持ち物のグリッド（装備欄ではない方）。無ければ None。

        主人公は所持品の窓（場面なし）、仲間は 402_ の受け渡しの窓（場面 `party_transfer`）。
        """
        hud = ui.find_hud(app)
        if hud is None or sc is None:
            return None
        found = list(ui.walk_widgets(hud, max_depth=14))
        for widget in found:
            if frames.attr(widget, "place_new_item") is frames.MISSING or is_mine(widget):
                continue
            if frames.attr(widget, "obtainer") is not sc["owner"]:
                continue
            situation = frames.attr(widget, "situation", None)
            if sc["situation"] is None:
                if situation not in (None, ""):
                    continue
            elif situation != sc["situation"]:
                continue
            node, visible = widget, True
            for _ in range(14):
                if node is None:
                    break
                try:
                    hidden = float(frames.attr(node, "opacity", 1.0)) <= 0.0
                except (TypeError, ValueError):
                    hidden = False
                if hidden:
                    visible = False
                    break
                node = frames.attr(node, "parent", None)
            if visible and float(widget.width) > 0:
                return widget
        return None

    def window_of(grid, host):
        """グリッドを包む窓（host の直下の子）。見つからなければグリッド自身。"""
        node = grid
        for _ in range(14):
            parent = frames.attr(node, "parent", None)
            if parent is None or parent is host:
                return node
            node = parent
        return grid

    def panels_of(hud):
        host = ui.overlay_host(hud)
        return [child for child in list(frames.attr(host, "children", ()) or ())
                if getattr(child, PANEL_ATTR, None) is not None]

    def panel_of(hud, sc):
        for child in panels_of(hud):
            if getattr(child, PANEL_ATTR).get("owner_key") == sc["key"]:
                return child
        return None

    def my_grid(app, sc):
        hud = ui.find_hud(app)
        panel = panel_of(hud, sc) if hud is not None else None
        return getattr(panel, PANEL_ATTR)["grid"] if panel is not None else None

    # ------------------------------------------------------------ 品を移す
    def reparent(widget, parent):
        old = frames.attr(widget, "parent", None)
        if old is parent or parent is None:
            return
        try:
            if old is not None:
                old.remove_widget(widget)
            parent.add_widget(widget)
        except Exception:
            ctx.log_exc("equipment slots: reparent failed")

    def move_widget(app, widget, mine, x, y_top):
        """所持品の品を装備欄の (x, y_top) へ。本体のドロップと同じ手順を踏む。

        1. 元のグリッドの占有を外す（`clear_current_slots` は `widget.inventory` を見る）
        2. `item.grid_pos` を本体の座標（y は下から）で書き、`place_existing_item` で置く
        3. `change_inventory(mine)`（包みが控えと持ち物の辞書を直す）
        4. 描画の親を装備欄の枠へ
        """
        item = instance_of(widget)
        _w, h = rules.size_of(item)
        placing["moving"] = True
        placing["cell"] = (int(x), int(y_top))
        try:
            try:
                widget.clear_current_slots()
            except Exception:
                ctx.log_exc("equipment slots: clear_current_slots before move failed")
            item.grid_pos = [int(x), int(to_game_y(int(y_top), h))]
            mine.place_existing_item(widget)
            widget.change_inventory(mine)
        finally:
            placing["moving"] = False
            placing["cell"] = None

    def move_back(app, widget, main):
        """装備欄の品を所持品へ。空きは本体の `place_new_item` に探させる。

        本体の `change_inventory` は移動元の `item_dict` から鍵を消す（無ければ KeyError）。
        断ったドロップの戻しでは装備欄の辞書に入っていないことがあるので、先に入れておく。
        """
        placing["moving"] = True
        sc = scope_of_grid(frames.attr(widget, "inventory", None))
        if sc is not None:
            sc["container"].setdefault(key_of(widget), instance_of(widget))
        try:
            try:
                widget.clear_current_slots()
            except Exception:
                ctx.log_exc("equipment slots: clear_current_slots before move back failed")
            main.place_new_item(widget)
            widget.change_inventory(main)
        finally:
            placing["moving"] = False

    def build_items(app, sc):
        """装備欄の品のウィジェットを作って並べる（持ち物の辞書に無いので本体は作らない）。

        `InventoryGrid` はマスだけを子に持つので、品は所持品の品と同じ親（窓の `FloatLayout`）へ。
        マスの位置が決まる次のフレーム以降に呼ぶこと（同じフレームだと占有マスがずれる）。
        """
        metrics = panel_metrics(app, sc)
        main = find_grid(app, sc)
        cls = game_class("InventoryItem")
        if metrics is None or main is None or cls is None:
            return
        mine = metrics["grid"]
        container = sc["container"]
        host = frames.attr(main, "parent", None)
        _key, positions = positions_of(app, sc)
        # しまってあったウィジェット（`release_grid` が残した分）は、同じ品ならそのまま置き直す
        spare_widgets = {key_of(w): w for w in metrics.get("widgets", [])
                         if frames.attr(w, "parent", None) is None}
        signatures = metrics.setdefault("signatures", {})
        made = metrics["widgets"] = [w for w in metrics.get("widgets", [])
                                     if frames.attr(w, "parent", None) is not None]
        reused = 0
        cell, gap = metrics.get("main_cell", metrics["cell"]), metrics["gap"]
        for item_key, item in list(container.items()):
            pos = positions.get(item_key)
            if not isinstance(pos, (list, tuple)) or len(pos) < 2:
                continue
            if any(key_of(w) == item_key for w in made):
                continue                      # もう並んでいる（同じ窓で二度呼ばれた）
            w, h = rules.size_of(item)
            placing["moving"] = True
            placing["cell"] = (int(pos[0]), int(pos[1]))
            try:
                widget = spare_widgets.pop(item_key, None)
                if widget is not None and signatures.get(item_key) != signature_of(item):
                    widget = None
                if widget is None:
                    widget = cls(w, h, getattr(item, "image_src", ""), getattr(item, "rarity", "common"),
                                 "", item_key, item, mine)
                else:
                    widget.size = (w * cell - gap, h * cell - gap)     # 部位いっぱいに広げる前の大きさ
                    reused += 1
                signatures[item_key] = signature_of(item)
                item.grid_pos = [int(pos[0]), int(to_game_y(int(pos[1]), h))]
                mine.place_existing_item(widget)
                if host is not None and frames.attr(widget, "parent", None) is None:
                    host.add_widget(widget)
                widget.is_equipped = True
                made.append(widget)
                fit_widget(app, widget)
            except Exception:
                ctx.log_exc("equipment slots: building {!r} failed".format(item_key))
            finally:
                placing["moving"] = False
                placing["cell"] = None
        write("{}: built {} of {} items ({} kept from the last time)".format(
            sc["key"], len(made), len(container), reused))
        sync_game(app, sc, force=True)
        after_change(app, sc)

    # ------------------------------------------------------------ 装備欄の窓
    def drop_detail_boxes(hud):
        """取り残された品の説明窓（`ItemDetailBox`）を消す。

        説明窓はカーソルが品を離れたときに本体が消すが、品を装備欄へ移した瞬間や
        窓を閉じたときにカーソルの下に品が無くなると「離れた」が来ず、窓だけ残る。
        """
        host = ui.overlay_host(hud)
        found = list(ui.walk_widgets(host, max_depth=14))
        removed = 0
        for widget in found:
            if type(widget).__name__ != "ItemDetailBox":
                continue
            parent = frames.attr(widget, "parent", None)
            if parent is None:
                continue
            try:
                parent.remove_widget(widget)
                removed += 1
            except Exception:
                pass
        if removed:
            write("removed {} stale detail box(es)".format(removed))

    def hide_buttons(hud, hidden):
        """所持品の窓を開いている間、右側の選択肢（`hud.right_buttons`。左の `buttons` は本体が隠す）を隠す。

        `disabled` はボタンだけを子に持つ親（`right_button_layout`）に付ける。各ボタンの
        `disabled` は本体が応答待ちで切り替えるので触らない（116_ と同じ理由。Kivy は親の
        `disabled` を子へ継承するので、子の値を変えずに押せなくできる）。
        `opacity` はボタンごとに付ける。親の `opacity` は本体も 0 にしているが描画には効かない（VERIFICATION.md §3.70）。
        """
        buttons = [b for b in (frames.attr(hud, "right_buttons", None) or ()) if b is not None]
        targets = []
        for button in buttons:
            parent = frames.attr(button, "parent", None)
            if parent is not None and parent not in targets and all(
                    child in buttons for child in frames.attr(parent, "children", ())):
                targets.append(parent)
        # ponytail: 親が他の物も抱えていたらボタン単位（disabled は本体と取り合いになる）
        for target in targets or buttons:
            try:
                target.disabled = bool(hidden)
            except Exception:
                ctx.log_exc("equipment slots: hiding the choice buttons failed")
        changed = False
        for button in buttons:
            try:
                want = 0.0 if hidden else 1.0
                if float(button.opacity) != want:
                    changed = True
                button.opacity = want
            except Exception:
                ctx.log_exc("equipment slots: hiding the choice buttons failed")
        if changed:
            write("choice buttons {}".format("hidden" if hidden else "restored"))

    def ensure_buttons(app):
        """所持品の窓が開いていなければ右側の選択肢を戻す。

        窓は本体の別の経路（会話に入る・ロード・タイトルへ戻る）でも閉じられ、そのときは
        `toggle_center_inventory_visibility` を通らないので、隠したままになった
        （ロード後に会話の選択肢が出なかった。VERIFICATION.md §3.70）。選択肢が組み直されるたびに確かめる。
        """
        hud = ui.find_hud(app)
        if hud is None:
            return
        hide_buttons(hud, find_grid(app, player_scope(app)) is not None)

    def signature_of(item):
        """品のウィジェットを作り直すかを決める値。同じなら前に作ったウィジェットを使い回す。"""
        w, h = rules.size_of(item)
        return (id(item), getattr(item, "image_src", ""), getattr(item, "rarity", "common"), w, h)

    def release_grid(metrics):
        """しまう装備欄のグリッドを空に戻し、次も使える品のウィジェットだけを残す。

        残すのは、まだこの装備欄に居て、装備欄の辞書の品と同じ品を指すウィジェット。
        マスの占有は品の側から外し（本体の `clear_current_slots`）、外し残りはマスの側で戻す
        （本体はマスに `occupied` と `item` を持たせる。GAME.md §2.13）。
        """
        mine = metrics.get("grid")
        container = metrics.get("container")
        kept, signatures = [], {}
        for widget in metrics.get("widgets", []):
            if frames.attr(widget, "inventory", None) is not mine:
                continue                      # 所持品へ移った品。持ち主は所持品のグリッド
            parent = frames.attr(widget, "parent", None)
            try:
                hide_popup(widget)
                widget.clear_current_slots()
                if parent is not None:
                    parent.remove_widget(widget)
            except Exception:
                ctx.log_exc("equipment slots: putting a widget away failed")
                continue
            item_key = key_of(widget)
            item = instance_of(widget)
            if (isinstance(container, dict) and container.get(item_key) is item
                    and metrics.get("signatures", {}).get(item_key) == signature_of(item)):
                kept.append(widget)
                signatures[item_key] = signature_of(item)
        metrics["widgets"] = kept
        metrics["signatures"] = signatures
        for slot in list(frames.attr(mine, "slots", None) or ()):
            try:
                if getattr(slot, "occupied", False):
                    slot.occupied = False
                    slot.item = None
            except Exception:
                pass

    def drop_panel(hud, sc=None):
        """装備欄を画面から外してしまっておく（次に開くときに使い回す）。`sc` を省けば全部。

        開くたびに作り直すと、60 マスのグリッドと品のウィジェットが GC の対象として溜まり、
        開く途中の GC の停止が増える（VERIFICATION.md §3.70）。
        """
        for panel in panels_of(hud):
            metrics = getattr(panel, PANEL_ATTR)
            if sc is not None and metrics.get("owner_key") != sc["key"]:
                continue
            try:
                release_grid(metrics)
            except Exception:
                ctx.log_exc("equipment slots: putting the panel away failed")
                metrics["reusable"] = False
            try:
                panel.parent.remove_widget(panel)
            except Exception:
                pass
            if metrics.get("reusable") and metrics.get("owner_key") is not None:
                spare[metrics["owner_key"]] = panel
        drop_detail_boxes(hud)

    def drop_stale_panels(app):
        """持ち物のグリッドが見えなくなった装備欄を片付ける（受け渡しの窓を閉じたときなど）。"""
        hud = ui.find_hud(app)
        if hud is None:
            return
        for panel in panels_of(hud):
            sc = scope_of_grid(getattr(panel, PANEL_ATTR).get("grid"))
            if sc is None or find_grid(app, sc) is None:
                drop_panel(hud, sc)

    def build_panel(app, sc):
        """装備欄を出す。主人公は所持品の窓の左、仲間は受け渡しの窓の右。

        前に組んだ装備欄が同じ持ち主・同じ辞書・同じ寸法なら使い回し、違えば作り直す。
        """
        hud = ui.find_hud(app)
        grid = find_grid(app, sc)
        if hud is None:
            return
        drop_panel(hud, sc)
        if grid is None:
            return
        container = sc["container"]
        kept = spare.pop(sc["key"], None)
        cls = game_class(GRID_CLASS)
        if cls is None:
            write("WARN InventoryGrid class not found")
            return
        try:
            from kivy.uix.floatlayout import FloatLayout
            from kivy.uix.label import Label
            from kivy.graphics import Color, Line
        except Exception:
            ctx.log_exc("equipment slots: kivy unavailable")
            return

        cols = float(frames.attr(grid, "cols", 4) or 4)
        spacing = frames.attr(grid, "spacing", (1, 1))
        try:
            gap = float(spacing[0])
        except (TypeError, ValueError, IndexError):
            gap = 1.0
        # マスは持ち物と同じ大きさ。本体は品を固定の単位（65px）で置き、ドロップの座標も同じ単位で割るので、
        # マスを縮めると絵と枠がずれる（VERIFICATION.md §3.70）。画面に収まらないぶんは余白を詰めて上下に寄せる
        main_cell = cell = (float(grid.width) + gap) / cols
        host = ui.overlay_host(hud)
        window = window_of(grid, host)
        width = rules.COLS * cell - gap
        height = rules.ROWS * cell - gap
        pad = cell * 0.5
        _screen_w, screen_h = ui.window_size()
        tight = bool(screen_h) and height + 2 * pad > screen_h * 0.64   # 1080p: 窓より高い
        if tight:
            pad = 0.0                                          # 余白なし（窓の下の印に掛けない）
        label = frames.attr(hud, "status_label")
        font_name = frames.text_of(label, "font_name") if label is not frames.MISSING else None
        shape = (cell, gap, pad, width, height, font_name,
                 tuple(t(rules.LABELS[name]) for name in rules.REGIONS))

        def place(panel):
            """装備欄を窓の横へ置く（新しく組んだときも、使い回すときも）。"""
            wx, wy = window.to_window(window.x, window.y)
            screen_w, screen_h = ui.window_size()
            if sc["player"]:
                px = wx - cell * 0.5 - panel.width
            else:
                px = wx + float(window.width) + cell * 0.5          # 仲間は窓の右
                if screen_w and (tight or px + panel.width > screen_w):
                    px = screen_w - panel.width                    # 窓より高いときは右上に寄せる（窓の下の印に掛けない）
            py = wy + (float(window.height) - panel.height) / 2.0
            if screen_h:
                py = min(py, screen_h - panel.height)              # 画面の上端を割らない（窓より高いとき）
            to_widget = getattr(host, "to_widget", None)
            if callable(to_widget):
                px, py = to_widget(px, py)
            panel.pos = (max(0.0, px), max(0.0, py))
            # 窓（品の親）より先に描く＝children の末尾へ。品の親は窓のままにするので、
            # ドラッグ中も装備中も品は装備欄の上に描かれる
            children = list(frames.attr(host, "children", ()) or ())
            at = children.index(window) + 1 if window in children else len(children)
            host.add_widget(panel, index=at)
            getattr(panel, PANEL_ATTR)["layout"]()

        if kept is not None:
            metrics = getattr(kept, PANEL_ATTR)
            if (metrics.get("shape") == shape and metrics.get("container") is container
                    and metrics.get("owner") is sc["owner"]
                    and scope_of_grid(metrics.get("grid")) is sc
                    and frames.attr(kept, "parent", None) is None):
                try:
                    place(kept)
                except Exception:
                    ctx.log_exc("equipment slots: showing the kept panel failed")
                    # 途中まで付いた装備欄を外してから作り直す（残すと2枚になる）
                    try:
                        parent = frames.attr(kept, "parent", None)
                        if parent is not None:
                            parent.remove_widget(kept)
                    except Exception:
                        pass
                else:
                    write("{}: panel shown again: cell={:.1f} pad={:.1f} items={} pos=({:.0f},{:.0f})".format(
                        sc["key"], cell, pad, len(container), kept.x, kept.y))
                    paint_labels(app, sc)
                    return

        try:
            mine = cls(rules.COLS, rules.ROWS, container, sc["owner"],
                       size_hint=(None, None), size=(width, height))
        except Exception:
            ctx.log_exc("equipment slots: building the equipment grid failed")
            return
        setattr(mine, GRID_ATTR, sc)
        try:
            mine.size_hint = (None, None)
            mine.size = (width, height)
        except Exception:
            pass

        # 部位の外のマス（上の両隅）は見せない（slots の添字は上の行から）。
        # 縮めた装備欄ではマスの大きさも縮める（本体のマスは固定の大きさで、グリッドの size だけでは縮まない）
        slots = frames.attr(mine, "slots", None)
        if isinstance(slots, (list, tuple)):
            for x, y in rules.UNUSED_CELLS:
                index = y * rules.COLS + x
                if index < len(slots):
                    # 下に在るのは装備欄そのものなので、隠したマスで触りを止めたままにする
                    # （実機で成立している挙動を変えない）。
                    ui.show_widget(slots[index], False, block_touch=True)

        panel = FloatLayout(size_hint=(None, None), size=(width + 2 * pad, height + 2 * pad))
        panel.add_widget(mine)
        labels = {}
        for name, (rx, ry, rw, rh) in rules.REGIONS.items():
            text = Label(text=t(rules.LABELS[name]), size_hint=(None, None),
                         size=(rw * cell - gap, rh * cell - gap), font_size=cell * 0.4,
                         color=(1, 1, 1, 0.8))
            if font_name:
                text.font_name = font_name
            panel.add_widget(text)
            labels[name] = (text, rx, ry, rw, rh)
        # 枠は部位ごとに描き、外枠の矩形（所持品の窓と同じ）で全体を囲む
        with panel.canvas.after:
            Color(1, 1, 1, 0.9)
            lines = [Line(rectangle=(0, 0, 0, 0), width=1.2) for _ in rules.REGIONS]
            frame = Line(rectangle=(0, 0, 0, 0), width=1.2)

        def layout(*_args):
            px, py = panel.x, panel.y
            mine.pos = (px + pad, py + pad)
            frame.rectangle = (px, py, panel.width, panel.height)
            for i, (name, (rx, ry, rw, rh)) in enumerate(rules.REGIONS.items()):
                x = px + pad + rx * cell
                y = py + pad + height - (ry + rh) * cell + gap
                lines[i].rectangle = (x, y, rw * cell - gap, rh * cell - gap)
                labels[name][0].pos = (x, y)

        panel.bind(pos=layout)
        setattr(panel, PANEL_ATTR, {"grid": mine, "labels": labels, "cell": cell, "gap": gap,
                                    "main_cell": main_cell, "owner_key": sc["key"],
                                    # 使い回せるかを決める値（`build_panel` の頭で比べる）
                                    "reusable": True, "shape": shape, "container": container,
                                    "owner": sc["owner"], "layout": layout})
        place(panel)
        write("{}: panel built: cell={:.1f} pad={:.1f} items={} pos=({:.0f},{:.0f})".format(
            sc["key"], cell, pad, len(container), panel.x, panel.y))
        paint_labels(app, sc)

    def paint_labels(app, sc):
        """空いている部位だけ名前を見せる。"""
        hud = ui.find_hud(app)
        panel = panel_of(hud, sc) if hud is not None else None
        if panel is None:
            return
        slots = current_slots(app, sc)
        for name, (text, _rx, _ry, _rw, _rh) in getattr(panel, PANEL_ATTR)["labels"].items():
            text.opacity = 0.0 if slots.get(name) else 1.0

    # ------------------------------------------------------------ 見た目の大きさ
    def panel_metrics(app, sc):
        hud = ui.find_hud(app)
        panel = panel_of(hud, sc) if (hud is not None and sc is not None) else None
        return getattr(panel, PANEL_ATTR) if panel is not None else None

    def fit_widget(app, widget):
        """装備欄の品を部位いっぱいに広げる（1×1 を 2×2 の部位なら 2 倍）。部位の左上に寄せる。"""
        sc = scope_of_grid(frames.attr(widget, "inventory", None))
        metrics = panel_metrics(app, sc)
        cell_pos = cell_of(widget)
        if metrics is None or cell_pos is None:
            return
        item = instance_of(widget)
        name = rules.fits(item, cell_pos[0], cell_pos[1])
        if name is None:
            return
        factor = rules.fit_scale(item, name) if SCALE_TO_FIT else 1
        cell, gap, mine = metrics["cell"], metrics["gap"], metrics["grid"]
        rx, ry, _rw, _rh = rules.REGIONS[name]
        w, h = rules.size_of(item)
        if factor <= 1:
            return
        if tuple(cell_pos) != (rx, ry):
            # 占有マスを部位の左上へ寄せる（本体の装備印はマス単位に描かれるので、絵と揃える）
            key, positions = positions_of(app, sc)
            try:
                widget.clear_current_slots()
                item.grid_pos = [rx, to_game_y(ry, h)]
                mine.place_existing_item(widget)
                positions[key_of(widget)] = [rx, ry]
                store.save(key)
            except Exception:
                ctx.log_exc("equipment slots: snapping {!r} to the region failed".format(key_of(widget)))
        try:
            widget.size = (w * factor * cell - gap, h * factor * cell - gap)
            widget.pos = (float(mine.x) + rx * cell,
                          float(mine.y) + (rules.ROWS - ry - h * factor) * cell)
        except Exception:
            ctx.log_exc("equipment slots: fitting {!r} failed".format(key_of(widget)))

    def unfit_widget(app, widget, sc):
        """所持品へ戻す品を持ち物のマスの大きさに。"""
        metrics = panel_metrics(app, sc)
        if metrics is None:
            return
        cell, gap = metrics.get("main_cell", metrics["cell"]), metrics["gap"]
        w, h = rules.size_of(instance_of(widget))
        try:
            widget.size = (w * cell - gap, h * cell - gap)
        except Exception:
            pass

    # ------------------------------------------------------------ 控えとの突き合わせ
    def occupied_except(app, sc, item_key):
        # 装備欄の辞書だけでなく持ち物の辞書の品も引く。ロード直後は装備欄の辞書が空で
        # （world_loaded が空にする）、控えに位置のある品は持ち物の辞書に居るので、
        # 装備欄の辞書だけで見ると埋まった部位を空きと読む。窓の間は控えと装備欄の辞書が揃っている。
        _key, positions = positions_of(app, sc)
        items = dict(inventory_of(sc["owner"]) or {})
        items.update(sc["container"])
        slots = rules.slots_from_positions(positions, items)
        return {name: held for name, held in slots.items() if held != item_key}

    def free_region(app, sc, item, item_key):
        """この品が入る空いている部位 (名前, x, y_top)。無ければ None。"""
        kind = rules.kind_of(item)
        if kind is None:
            return None
        taken = occupied_except(app, sc, item_key)
        for name, (rx, ry, _rw, _rh) in rules.REGIONS.items():
            if rules.takes(name, kind) and not taken.get(name):
                return name, rx, ry
        return None

    def forget_containers():
        """装備欄の辞書（主人公・仲間）と scope を空にする。持っていた品の数を返す。"""
        count = len(CONTAINER) + sum(len(c) for c in npc_containers.values())
        spare.clear()                         # しまってある装備欄は前の周回の品を指している
        CONTAINER.clear()
        npc_containers.clear()
        scopes.clear()
        return count

    def refresh_container(app, sc):
        """控えを持ち物と突き合わせ、装備欄の辞書を組み直し、装備欄の品を持ち物の辞書から抜く。

        品は持ち物の辞書（ロード直後・セーブ直後）か装備欄の辞書のどちらかに居る。
        どちらにも無い品（売った・渡した・捨てた）は落とす。
        本体が装備しているのに控えに無い品（MOD を入れる前のセーブ、402_ の直書き）は空いている部位
        （手は右手が先）へ拾う。窓を組む前に呼ぶこと（本体が辞書から品を並べる前に抜く）。
        """
        player = sc["owner"]
        container = sc["container"]
        inv = inventory_of(player)
        if inv is None:
            return
        key, positions = positions_of(app, sc)
        eq = equipments_of(player) or {}
        # 辞書はプロセスに1つ。別の周回に移ったら前の周回の品は持たない
        # （前の周回の品はセーブに合流済み。持ったままだと「戻し先の無い品」として新しい所持品へ返る）。
        # ロードでは `world_loaded` が先に空にしている。ここはロードを包めなかったときの受け皿
        held = getattr(sys, CONTAINER_ATTR + "_playthrough", None)
        if held is not None and held != key:
            count = forget_containers()
            if count:
                write("world changed ({!r} -> {!r}): dropping {} item(s) of the old world".format(held, key, count))
            container = sc["container"] = CONTAINER if sc["player"] else npc_containers.setdefault(sc["key"], {})
            scopes[sc["key"]] = sc
        setattr(sys, CONTAINER_ATTR + "_playthrough", key)
        setattr(sys, CONTAINER_ATTR + "_world", state.world_key(app))

        def item_of(item_key):
            item = inv.get(item_key)
            return item if item is not None else container.get(item_key)

        # 持ち物にも装備欄にも無い品は、プロセスに残っていれば持ち物へ返す
        # （MOD の作り直しや落ちたときの保険。持ち主がプレイヤーで、どの辞書にも居ない Item）
        if sc["player"] and not getattr(sys, CONTAINER_ATTR + "_swept", False):
            setattr(sys, CONTAINER_ATTR + "_swept", True)
            try:
                known = set(map(id, inv.values())) | set(map(id, container.values()))
                for obj in gctuning.objects(lambda obj: type(obj).__name__ == "Item"):
                    if (getattr(obj, "obtainer", None) is player
                            and id(obj) not in known and getattr(obj, "id", None) is not None
                            and str(obj.id) not in inv):
                        inv[str(obj.id)] = obj
                        write("recovered {!r} ({!r}) from the process".format(
                            str(obj.id), frames.short(getattr(obj, "name", None), 40)))
            except Exception:
                ctx.log_exc("equipment slots: recovering lost items failed")

        for item_key in list(positions):
            pos = positions[item_key]
            item = item_of(item_key)
            if item is None or not isinstance(pos, (list, tuple)) or len(pos) < 2:
                positions.pop(item_key)
                write("dropped {!r}: not in inventory".format(item_key))
            elif rules.fits(item, int(pos[0]), int(pos[1])) is None:
                positions.pop(item_key)
                write("dropped {!r}: {} is outside the regions".format(item_key, pos))
        # 部位と種類が合わない品、同じ部位に2つ目の品（部位の並びを変えた後の古い控え）も落とす
        seen = {}
        for item_key in list(positions):
            item = item_of(item_key)
            name = rules.fits(item, int(positions[item_key][0]), int(positions[item_key][1]))
            if not rules.takes(name, rules.kind_of(item)) or name in seen:
                positions.pop(item_key)
                write("dropped {!r}: {} does not take it (or already holds {!r})".format(
                    item_key, name, seen.get(name)))
                continue
            seen[name] = item_key
        # 本体が装備しているのに控えに無い品を拾う
        for game_key, _stat in rules.GAME_KEYS:
            current = eq.get(game_key)
            item_key = None
            for k, v in list(inv.items()) + list(container.items()):
                if v is current or (isinstance(current, str) and str(k) == current):
                    item_key = str(k)
                    break
            if item_key is None or item_key in positions:
                continue
            found = free_region(app, sc, item_of(item_key), item_key)
            if found is not None:
                name, rx, ry = found
                positions[item_key] = [rx, ry]
                write("{}: adopted {!r} into {}".format(sc["key"], item_key, name))
        tidy_inventory_positions(inv)
        fresh = {item_key: item_of(item_key) for item_key in positions}
        # 控えに無いのに装備欄の辞書に残っている品（戻し先が無かった品）は持ち物へ返す
        for item_key, item in list(container.items()):
            if item_key not in fresh and item_key not in inv:
                inv[item_key] = item
                write("returned {!r} to the inventory".format(item_key))
        container.clear()
        container.update(fresh)
        for item_key in container:
            inv.pop(item_key, None)
        store.save(key)

    def tidy_inventory_positions(inv, cols=4, rows=6):
        """持ち物の品の `grid_pos` が重なる・はみ出すなら空きへ直す。

        装備欄から戻った品は装備欄の座標（6×10）を持ったままのことがあり、本体の
        `place_existing_item` は確かめずに置くので、他の品の下に隠れる（108_ と同じ現象）。
        窓を組む前に、所持品のグリッドの範囲で先着順に空きを割り当て直す。
        """
        taken = set()
        for item_key, item in inv.items():
            w, h = rules.size_of(item)
            pos = getattr(item, "grid_pos", None)
            cells = None
            if isinstance(pos, (list, tuple)) and len(pos) >= 2:
                try:
                    x, y = int(pos[0]), int(pos[1])
                    cells = {(x + dx, y + dy) for dx in range(w) for dy in range(h)}
                    if x < 0 or y < 0 or x + w > cols or y + h > rows or cells & taken:
                        cells = None
                except (TypeError, ValueError):
                    cells = None
            if cells is None:
                for y in range(rows):
                    for x in range(cols):
                        candidate = {(x + dx, y + dy) for dx in range(w) for dy in range(h)}
                        if x + w <= cols and y + h <= rows and not candidate & taken:
                            cells = candidate
                            try:
                                item.grid_pos = [x, y]
                            except Exception:
                                pass
                            write("moved {!r} to a free cell ({}, {})".format(item_key, x, y))
                            break
                    if cells is not None:
                        break
            if cells is not None:
                taken |= cells

    # ------------------------------------------------------------ 合算
    #: 戦闘の1手の間だけ立つ旗と、直前に聞かれた敵の防御（味方被弾と見分けるため。GAME.md §2.13.3）。
    battle = {"active": False, "npc_defense": None, "shown": {}}

    def matches(a, b):
        try:
            return abs(float(a) - float(b)) < 0.5
        except (TypeError, ValueError):
            return False

    def combined_of(app, sc, game_key):
        """(最高の品の値, 合算した値)。合算が切ってあるか候補が無ければ None。

        窓を開いていなくても引けるよう、控えの位置と持ち物＋装備欄の辞書から組む
        （ロード直後は装備欄の品も持ち物の辞書に居る）。
        """
        if not COMBINE_SLOTS or sc is None or equipment.loan(app, sc["owner"]) is not None:
            return None                                   # 貸しの間は合算しない（貸した品の値だけ）
        items = dict(inventory_of(sc["owner"]) or {})
        items.update(sc["container"])
        _key, positions = positions_of(app, sc)
        slots = rules.slots_from_positions(positions, items)
        percent = COMBINE_ATTACK_PERCENT if game_key == "weapon" else COMBINE_DEFENSE_PERCENT
        chosen, value = rules.combined(slots, items, game_key, percent)
        if chosen is None:
            return None
        return rules.stat_of(chosen, dict(rules.GAME_KEYS)[game_key]), value

    def note_combined(kind, before, after):
        if battle["shown"].get(kind) != (before, after):
            battle["shown"][kind] = (before, after)
            write("combine {}: {:g} -> {:g}".format(kind, before, after))

    @ctx.wrap("scripts.functions:get_base_damage_value", required=False, safe=True)
    def get_base_damage_value(orig, *args, **kwargs):
        """プレイヤーの手の火力。武器攻撃力を両手の合算に差し替える（通るのはプレイヤーの手だけ）。

        引数は (character_attack, weapon_attack)。受け取った形のまま渡し、`weapon_attack` だけを来た側に合わせて差し替える。
        """
        app = ui.find_app()
        found = combined_of(app, player_scope(app), "weapon") if app is not None else None
        weapon_attack = frames.arg(args, kwargs, "weapon_attack", 1)
        if found is not None and matches(weapon_attack, found[0]):
            note_combined("weapon", found[0], found[1])
            args, kwargs, _ = frames.replace_arg(args, kwargs, "weapon_attack", 1, found[1])
        return orig(*args, **kwargs)

    @ctx.wrap("scripts.characters:Character.get_npc_defense", required=False, safe=True)
    def get_npc_defense(orig, self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        battle["npc_defense"] = result
        return result

    def turn_before(call):
        """戦闘の1手の前（ローダの窓口 `battles.EFFECT`）。手の間だけ旗を立て、装備欄の品で本体の枠を組み直す。"""
        battle["active"], battle["npc_defense"] = True, None
        app = call.app
        if app is not None:
            try:
                sync_game(app, player_scope(app))   # 本体の popup で枠を落とされていても、装備欄の品で戦う
            except Exception:
                ctx.log_exc("equipment slots: sync before a battle turn failed")

    def turn_after(call):
        """戦闘の1手の後。`orig` が投げても旗を下ろす（`always=True`）。"""
        battle["active"] = False

    # 1手の前後はローダの窓口が1枚だけ包む（`get_instant_damage` は手の中でだけ合算する）。
    battles.on(owner, ctx, (battles.EFFECT,), before=turn_before, after=turn_after, always=True, write=write)

    @ctx.wrap("scripts.functions:get_instant_damage", required=False, safe=True)
    def get_instant_damage(orig, *args, **kwargs):
        """味方被弾の防御（防具の防御力がそのまま来る）を全部位の合算に差し替える。

        敵被弾は直前の `get_npc_defense` の値で来るので、それと同じ値なら触らない。
        319_ より外側で包む（`after`）。319_ は渡された防御で軽減を組む。
        引数は (attack, defense)。受け取った形のまま渡し、`defense` だけを来た側に合わせて差し替える。
        """
        defense = frames.arg(args, kwargs, "defense", 1)
        if battle["active"] and not matches(defense, battle["npc_defense"]):
            app = ui.find_app()
            found = combined_of(app, player_scope(app), "wearable") if app is not None else None
            if found is not None and matches(defense, found[0]):
                note_combined("wearable", found[0], found[1])
                args, kwargs, _ = frames.replace_arg(args, kwargs, "defense", 1, found[1])
        return orig(*args, **kwargs)

    def stored_scope(app, holder):
        """ロードの後で窓をまだ開いていない仲間の、読むだけの scope。控えに位置が無ければ None。

        ロードは仲間の scope を捨て、組み直すのは窓を開くときだけなので、それまで `gear_value` は
        本体の `equipments`（本体が仲間の分を保存しないので空）を読み、装備が無いと答えてしまう
        （VERIFICATION.md §3.77）。
        組まずに読むだけにするのは、戦闘の計算の中から呼ばれ、持ち物の辞書を書き換えたくないため
        （`worn_of` と同じ読み方）。`scopes` には載せない。
        """
        if app is None or holder is None or holder is player_of(app):
            return None
        cid = getattr(holder, "id", None)
        if cid is None:
            return None
        key = "npc:" + str(cid)
        _key, bucket = bucket_of(app)
        if not isinstance(bucket, dict) or not bucket.get(key):
            return None
        return {"owner": holder, "key": key, "container": npc_containers.get(key) or {},
                "situation": SITUATION_TWIN, "player": False}

    def gear_value(app, holder, game_key):
        """この人物の装備の値（窓口 `combat` への答え）。装備が無ければ None。

        装備欄を使っている持ち主は装備欄から（合算が入っていれば合算、切っていれば最高値）。
        使っていない仲間は本体の `equipments[weapon|wearable]`（402_ が書く id か実体）を持ち物から引いた 1 品。
        """
        stat = dict(rules.GAME_KEYS)[game_key]
        sc = scope_for(app, holder, create=False) or stored_scope(app, holder)
        if sc is not None and (sc["player"] or positions_of(app, sc)[1]):
            found = combined_of(app, sc, game_key)
            if found is not None:
                return found[1]
            # 品は持ち物の辞書を含めて引く（窓をまだ開いていない仲間の品は持ち物の辞書に居る）
            items = dict(inventory_of(sc["owner"]) or {})
            items.update(sc["container"])
            chosen = rules.best(rules.slots_from_positions(positions_of(app, sc)[1], items),
                                items, game_key)
            return rules.stat_of(chosen, stat) if chosen is not None else None
        eq = getattr(holder, "equipments", None)
        ref = eq.get(game_key) if isinstance(eq, dict) else None
        if ref is None:
            return None
        item = ref
        if isinstance(ref, (str, int)):
            item = (inventory_of(holder) or {}).get(str(ref))
        if item is None or getattr(item, "item_type", None) != game_key:
            return None
        value = rules.stat_of(item, stat)
        return value if value > 0 else None

    global SCOPE_FOR, RELEASE_GRID
    SCOPE_FOR = scope_for
    RELEASE_GRID = release_grid
    combat.declare(combat.ATTACK, lambda app, holder: gear_value(app, holder, "weapon"),
                   owner=owner, write=write)
    combat.declare(combat.DEFENSE, lambda app, holder: gear_value(app, holder, "wearable"),
                   owner=owner, write=write)

    def restate_status(app, text):
        """画面上部の `Atk:432(+500)` の括弧の中を合算の値にする。"""
        if not COMBINE_SLOTS or not isinstance(text, str):
            return text

        def sub(m):
            found = combined_of(app, player_scope(app), "weapon" if m.group(1) == "Atk" else "wearable")
            if found is None or not matches(m.group(3), found[0]):
                return m.group(0)
            return "{}:{}(+{})".format(m.group(1), m.group(2), int(round(found[1])))
        return STATUS_LINE.sub(sub, text)

    def status_line(text, app):
        """能力欄の文字列の書き換え（ローダの窓口 `status_text`。`value` の差し替えは窓口が1回だけ行う）。"""
        if app is None:
            return None
        restated = restate_status(app, text)
        return None if restated is text else restated

    status_text.on(owner, ctx, status_line, order=STATUS_ORDER, write=write)

    def merge_into_save(data):
        """書き出す直前のセーブ辞書へ、装備欄の品を `to_dict()` で足す。足した数を返す。

        生きている持ち物の辞書には触らない。本体は戦利品の窓などを組みながら（辞書を回している
        最中に）セーブを呼ぶことがあり、そこで辞書へ足すと
        `dictionary changed size during iteration` で落ちた（VERIFICATION.md §3.70）。
        """
        if not isinstance(data, dict):
            return 0
        if not isinstance(data.get("player_data"), dict):
            # セーブ以外の書き出し（世界の骨格 world_data.json。`player_data` を持たない。GAME.md）には足さない。
            # 足すと仲間の装備欄の品が骨格に焼かれ、同じ世界で作り直した周回の NPC に出た
            return 0
        held = getattr(sys, CONTAINER_ATTR + "_world", None)
        if held is not None and state.world_key_of_dict(data, held) != held:
            return 0                              # 別の世界のセーブ。辞書の品はこの世界の物ではない
        targets = []
        player_data = data.get("player_data")
        inv = player_data.get("inventory") if isinstance(player_data, dict) else None
        if isinstance(inv, dict):
            targets.append((inv, container))
        npcs = data.get("npcs")
        if isinstance(npcs, dict):
            for key, held in npc_containers.items():
                entry = npcs.get(key[4:])
                inv = entry.get("inventory") if isinstance(entry, dict) else None
                if isinstance(inv, dict) and held:
                    targets.append((inv, held))
        added = 0
        for inv, held in targets:
            for item_key, item in list(held.items()):
                if item_key in inv:
                    continue
                to_dict = getattr(item, "to_dict", None)
                if not callable(to_dict):
                    continue
                try:
                    inv[item_key] = to_dict()
                    added += 1
                except Exception:
                    ctx.log_exc("equipment slots: to_dict of {!r} failed".format(item_key))
        return added

    # ------------------------------------------------------------ フック
    def main_has_room(main, item):
        """所持品のグリッドに、この品が入る空きがあるか。"""
        w, h = rules.size_of(item)
        try:
            cols, rows = int(main.cols), int(main.rows)
            for gy in range(rows):
                for x in range(cols):
                    if main.is_valid_placement(x, gy, w, h):
                        return True
        except Exception:
            ctx.log_exc("equipment slots: scanning the inventory for room failed")
        return False

    def evict_for(app, sc, widget, gx, y_top):
        """落とす先の部位に同じ種類の別の品が居れば、所持品の空きへ出す（置換）。

        空きが無ければ何もしない。出せたら True。
        """
        main = find_grid(app, sc)
        if main is None:
            return False
        item = instance_of(widget)
        if getattr(item, "obtainer", None) is not sc["owner"]:
            return False
        name = rules.fits(item, gx, y_top)
        if name is None or not rules.takes(name, rules.kind_of(item)):
            return False
        held = current_slots(app, sc).get(name)
        item_key = key_of(widget)
        if not held or held == item_key:
            return False
        old = next((w for w in item_widgets(app, sc["owner"]) if key_of(w) == held), None)
        if old is None:
            return False
        if not main_has_room(main, instance_of(old)):
            write("replace {!r} in {} refused: no room in the inventory for {!r}".format(
                item_key, name, held))
            return False
        try:
            move_back(app, old, main)
            write("replace: {!r} leaves {} for {!r}".format(held, name, item_key))
            return True
        except Exception:
            ctx.log_exc("equipment slots: evicting {!r} for replacement failed".format(held))
            return False

    @ctx.wrap("scripts.hud.new_hud:InventoryGrid.try_place_item", safe=True)
    def try_place_item(orig, self, *args, **kwargs):
        """装備欄へのドロップ。可否は `is_valid_placement` の包みが決める。ここでは置換の先出しと品の控えだけ。"""
        sc = scope_of_grid(self)
        item = frames.arg(args, kwargs, "item", 0)      # (item, pos)
        placing["item"] = item if sc is not None else None
        try:
            result = orig(self, *args, **kwargs)
        finally:
            placing["item"] = None
        if sc is not None:
            # 本体はドロップの途中で Manager を通す（断ったドロップでも）ので、装備印や
            # `equipments` に余計なものが残る。次のフレームで整える
            write("try_place_item {!r} -> {!r}".format(key_of(item), result))
            app = ui.find_app()

            def settle_drop():
                # 所持品から来た品を断ったとき、本体は change_inventory を呼ばず、
                # 品を落とした座標に置いたまま（窓の外なので見えない）にする。所持品の空きへ戻す
                main = find_grid(app, sc)
                if (not result and main is not None
                        and not is_mine(frames.attr(item, "inventory", None))
                        and main_has_room(main, instance_of(item))):
                    try:
                        move_back(app, item, main)
                        write("drop of {!r} rejected: back to inventory".format(key_of(item)))
                    except Exception:
                        ctx.log_exc("equipment slots: returning {!r} failed".format(key_of(item)))
                after_change(app, sc)
            if app is not None:
                schedule(settle_drop)
        return result

    @ctx.wrap("scripts.hud.new_hud:InventoryGrid.is_valid_placement", safe=True)
    def is_valid_placement(orig, self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        sc = scope_of_grid(self)
        if sc is None:
            return result
        # (grid_x, grid_y, width, height)。受け取った形のまま渡し、ここでは読むだけ。
        grid_x = frames.arg(args, kwargs, "grid_x", 0)
        grid_y = frames.arg(args, kwargs, "grid_y", 1)
        width = frames.arg(args, kwargs, "width", 2)
        height = frames.arg(args, kwargs, "height", 3)
        item = placing["item"]
        if item is None:
            # 本体の下見（ドロップの前）。落とす先の部位に同じ種類の品が居れば置換の先出しをして下見をやり直す
            dragging = placing.get("dragging")
            if not result and dragging is not None and "on_touch_up" in frames.caller(4):
                app = ui.find_app()
                try:
                    if app is not None and evict_for(app, sc, dragging, int(grid_x), to_top_y(int(grid_y), int(height))):
                        result = orig(self, *args, **kwargs)
                except (TypeError, ValueError):
                    pass
            return result
        if not result:
            return result
        app = ui.find_app()
        item_key = key_of(item)
        try:
            reason = rules.accepts(instance_of(item), int(grid_x), to_top_y(int(grid_y), int(height)),
                                   occupied_except(app, sc, item_key))
        except (TypeError, ValueError):
            reason = "bad cell"
        if reason is None and getattr(instance_of(item), "obtainer", None) is not sc["owner"]:
            reason = "not this owner's item"           # 受け渡しの窓で、渡す前の品を仲間の装備欄へは置けない
        write("drop {!r} at ({}, {}) {}x{} -> {}".format(
            item_key, grid_x, grid_y, width, height, reason or "ok"))
        placing["cell"] = (int(grid_x), to_top_y(int(grid_y), int(height))) if reason is None else None
        return reason is None

    def change_inventory(call):
        """品が持ち物のグリッドの間を動いた後（ローダの窓口 `twin_windows.MOVE`）。

        動かす前の持ち物（`call.old_inventory`）は `orig` が書き換えるので、窓口が `orig` の前に読んである。
        """
        self, old, new_inventory = call.obj, call.old_inventory, call.new_inventory
        app = ui.find_app()
        sc = scope_of_grid(new_inventory) or scope_of_grid(old)
        if app is None or sc is None:
            return
        container = sc["container"]
        item_key = key_of(self)
        item = instance_of(self)
        _key, positions = positions_of(app, sc)
        inv = inventory_of(sc["owner"])
        if is_mine(new_inventory):
            cell = placing["cell"]
            if not placing["moving"]:
                placing["cell"] = None
            if cell is None:
                # 断ったドロップ（占有していない）。本体は構わず移してくるので、
                # 本体のドロップ処理が終わった次のフレームで元へ置き直す
                # （装備欄から来た品は元の部位へ、所持品から来た品は所持品の空きへ）。
                came_from_mine = is_mine(old)
                previous = positions.get(item_key)
                if inv is not None:
                    inv[item_key] = item

                def put_back():
                    mine = my_grid(app, sc)
                    main = find_grid(app, sc)
                    try:
                        if came_from_mine and mine is not None and previous is not None:
                            move_widget(app, self, mine, previous[0], previous[1])
                            write("drop of {!r} rejected: back to {}".format(item_key, previous))
                        elif main is not None and main_has_room(main, item):
                            move_back(app, self, main)
                            container.pop(item_key, None)
                            positions.pop(item_key, None)
                            write("drop of {!r} rejected: back to inventory".format(item_key))
                        else:
                            # 所持品に空きが無い。次に窓を開いたとき、控えに無い品として所持品へ戻す
                            write("drop of {!r} rejected: no room to return it now".format(item_key))
                    except Exception:
                        ctx.log_exc("equipment slots: putting {!r} back failed".format(item_key))
                    after_change(app, sc)

                schedule(put_back)
                return
            container[item_key] = item
            positions[item_key] = [cell[0], cell[1]]
            if inv is not None:
                inv.pop(item_key, None)       # 装備欄に居る間は持ち物の辞書に居ない
            # 装備欄へ入った品のウィジェットを控える（しまうときにマスの占有を外し、次に開くとき使い回す）
            metrics = panel_metrics(app, sc)
            if metrics is not None and metrics.get("grid") is new_inventory:
                if all(w is not self for w in metrics.setdefault("widgets", [])):
                    metrics["widgets"].append(self)
                metrics.setdefault("signatures", {})[item_key] = signature_of(item)
            schedule(lambda: fit_widget(app, self))   # 本体がドロップの座標を置き終えた後で
            write("{}: equipped {!r} at {}".format(sc["key"], item_key, cell))
        else:
            # 鍵は控えに入れたときのもの（402_ が渡した先で鍵を振り直すことがある）
            held_key = next((k for k, v in container.items() if v is item), item_key)
            container.pop(held_key, None)
            positions.pop(held_key, None)
            new_owner = frames.attr(new_inventory, "obtainer", None)
            if new_owner is not None and new_owner is not sc["owner"]:
                # 受け渡しの窓で別の持ち主へ渡った。持ち物の辞書は 402_ が移したので、元の持ち主へは戻さない。
                # `equipments` はここ（after_change）だけが書く（402_ は窓口の答えを見て手を引く）
                write("{}: {!r} handed to {!r}".format(
                    sc["key"], held_key, frames.short(getattr(new_owner, "name", None), 40)))
            elif inv is not None:
                inv[item_key] = item
            unfit_widget(app, self, sc)
            write("{}: unequipped {!r}".format(sc["key"], held_key))
        after_change(app, sc)

    # 品の移動の前後はローダの窓口が1枚だけ包む（330_ / 402_ と同じ対象）。
    twin_windows.on(owner, ctx, (twin_windows.MOVE,), after=change_inventory, write=write)

    # 右クリックの popup（`ItemPopupMenu`）は右クリックのたびに作られ、ボタンはそのときの
    # `on_equip_item` / `on_unequip_item` に束縛される。ここなら包みが効く（メインスレッド）。
    # 本体の Manager はロード時に1度だけ作られ、ロード時に束縛した参照で呼ばれるので、
    # `ItemEquipManager.execute` 等をクラス属性で包んでも届かない（GAME.md §2.13.3）。
    # プレイヤーの品は本体の経路（equipments の直書き → Manager）を通さず、ここで移すだけにする。
    def popup_widget(self, app):
        """popup が指す InventoryItem。プレイヤーの品で、所持品の窓が開いていなければ None。"""
        widget = getattr(self, "item", None)
        item = getattr(widget, "item_instance", None) if widget is not None else None
        if item is None or getattr(item, "obtainer", None) is not player_of(app):
            return None
        if find_grid(app, player_scope(app)) is None:
            return None
        return widget

    def hide_popup(widget):
        hide = getattr(widget, "hide_popup_menu", None)
        if callable(hide):
            try:
                hide()
            except Exception:
                pass

    def do_equip(app, sc, widget):
        """品を空いている部位へ移す（手は右手が先）。埋まっていれば右手の品と入れ替える。"""
        mine = my_grid(app, sc)
        main = find_grid(app, sc)
        item_instance = instance_of(widget)
        if mine is None or main is None:
            return
        if is_mine(frames.attr(widget, "inventory", None)):
            return                                                       # もう装備欄に居る
        item_key = key_of(widget)
        found = free_region(app, sc, item_instance, item_key)
        if found is None:
            kind = rules.kind_of(item_instance)
            for name, (rx, ry, _rw, _rh) in rules.REGIONS.items():
                if rules.takes(name, kind):
                    held = current_slots(app, sc).get(name)
                    old = next((w for w in item_widgets(app, sc["owner"]) if key_of(w) == held), None)
                    if old is not None:
                        if not main_has_room(main, instance_of(old)):
                            # 外した品の置き場が所持品に無い（置換・外す・捨てると同じく、空きが無ければ何もしない）。
                            # 見ずに戻すと範囲の外の座標のまま所持品に入り、開き直すと置けずに落ちうる
                            write("popup equip {!r} ignored: no room in the inventory for {!r}".format(
                                item_key, held))
                            return "no room"
                        try:
                            move_back(app, old, main)
                            write("popup equip: {!r} leaves {} for {!r}".format(held, name, item_key))
                        except Exception:
                            ctx.log_exc("equipment slots: evicting {!r} failed".format(held))
                    found = (name, rx, ry)
                    break
        if found is None:
            write("popup equip ignored: {!r} is not equipment".format(item_key))
            return
        name, rx, ry = found
        try:
            move_widget(app, widget, mine, rx, ry)
            write("popup equip {!r} -> {}".format(item_key, name))
        except Exception:
            ctx.log_exc("equipment slots: popup equip failed")

    @ctx.wrap("scripts.hud.new_hud:ItemPopupMenu.on_equip_item", safe=True)
    def on_equip_item(orig, self, *args, **kwargs):
        """右クリックの「装備」。"""
        app = ui.find_app()
        widget = popup_widget(self, app)
        if widget is None:
            return orig(self, *args, **kwargs)
        hide_popup(widget)
        do_equip(app, player_scope(app), widget)
        return None

    @ctx.wrap("scripts.hud.new_hud:ItemPopupMenu.on_unequip_item", safe=True)
    def on_unequip_item(orig, self, *args, **kwargs):
        """右クリックの「外す」。所持品の空きへ戻す。"""
        app = ui.find_app()
        widget = popup_widget(self, app)
        if widget is None:
            return orig(self, *args, **kwargs)
        hide_popup(widget)
        main = find_grid(app, player_scope(app))
        if not is_mine(frames.attr(widget, "inventory", None)):
            refresh_marks(app, player_scope(app))                         # 装備印だけ残っていた
            return None
        if main is None or not main_has_room(main, instance_of(widget)):
            write("popup unequip {!r} ignored: no room in the inventory".format(key_of(widget)))
            return None
        try:
            move_back(app, widget, main)
            write("popup unequip {!r}".format(key_of(widget)))
        except Exception:
            ctx.log_exc("equipment slots: popup unequip failed")
        return None

    def resync_after_native(orig, self, *args, **kwargs):
        """本体の ItemEquipManager / ItemUnequipManager が MOD 以外の経路で走ったあと、装備欄から組み直す。

        本体の unequip は渡された品の種類の枠（`equipments[item_type]`）を無条件に落とし、HUD を (+0) にする。
        装備欄に居る品と別の品を本体の popup で外すと、装備欄の品の枠まで消えた（
        VERIFICATION.md §3.70）。MOD 自身が呼んだとき（`placing["native"]`）は組み直さない。
        """
        result = orig(self, *args, **kwargs)
        if not placing["native"]:
            app = ui.find_app()
            if app is not None:
                def resync():
                    try:
                        sync_game(app, player_scope(app), force=True)
                        refresh_marks(app, player_scope(app))
                    except Exception:
                        ctx.log_exc("equipment slots: resync after a native manager failed")
                schedule(resync)
        return result

    for _target in ("ItemEquipManager.equip_item", "ItemUnequipManager.unequip_item"):
        ctx.wrap("__main__:" + _target, required=False, safe=True)(resync_after_native)

    def world_loaded(call):
        """ロード・新規開始。前の周回の装備欄の品を必ず捨てる（世界を組み立てた後。ローダの窓口 `loads`）。

        装備中の品は装備欄の辞書にしか居ないが、セーブには書き出しの時点で合流済み。
        同じ世界・同じ主人公のロードでも捨てる。残すと、セーブの後で手に入れて装備した品を
        `refresh_container` が控えの位置から拾い直し、次のセーブで品が増える。
        同じ世界の別の主人公では、前の主人公の品が「戻し先の無い品」として持ち物へ返る。
        ここでは `app` から周回の鍵を引かない（`app` の辞書と `player` はまだ前の周回を指していることがある）。
        鍵は次に窓を組むときに `refresh_container` が引く。
        """
        save_data_dict = call.save_data
        count = forget_containers()
        # 印は次に窓を組むときに今の周回で立て直す（空の辞書を合流させても何も足さない）
        setattr(sys, CONTAINER_ATTR + "_playthrough", None)
        setattr(sys, CONTAINER_ATTR + "_world", None)
        if count:
            write("load ({!r}): dropped {} item(s) of the previous play".format(
                state.playthrough_key_of_dict(save_data_dict, None), count))

    loads.on(owner, ctx, (loads.WORLD,), after=world_loaded, write=write)

    @ctx.wrap("scripts.save_codec:write_obfuscated_json_file", safe=True)
    def write_save(orig, *args, **kwargs):
        """セーブの書き出し。装備欄の品を JSON 側へ足す（`equipments` の id は本体が書いている）。

        引数は (file_path, data)。`data` は書き出す直前の辞書で、足すのはその辞書の中。受け取った形のまま渡す。
        """
        added = merge_into_save(frames.arg(args, kwargs, "data", 1))
        if added:
            write("save: added {} equipped item(s) to the save data".format(added))
        return orig(*args, **kwargs)

    @ctx.wrap("scripts.hud.new_hud:ItemPopupMenu.on_discard_item", safe=True)
    def on_discard_item(orig, self, *args, **kwargs):
        """装備欄の品を捨てるときは、先に所持品へ戻す（本体は持ち物の辞書から消すので、無いと落ちる）。"""
        app = ui.find_app()
        widget = popup_widget(self, app)
        if widget is None or not is_mine(frames.attr(widget, "inventory", None)):
            return orig(self, *args, **kwargs)
        main = find_grid(app, player_scope(app))
        if main is None or not main_has_room(main, instance_of(widget)):
            hide_popup(widget)
            write("discard of {!r} ignored: no room to unequip first".format(key_of(widget)))
            return None
        try:
            move_back(app, widget, main)
        except Exception:
            ctx.log_exc("equipment slots: unequipping before discard failed")
            return None
        return orig(self, *args, **kwargs)

    # ドラッグ中の品を控える。本体はドロップの前に `is_valid_placement` で下見をし、
    # 通らなければ `try_place_item` を呼ばずに品を元へ戻す。置換の先出しはその下見で行う。
    @ctx.wrap("scripts.hud.new_hud:InventoryItem.on_touch_down", safe=True)
    def on_touch_down(orig, self, *args, **kwargs):
        try:
            touch = frames.arg(args, kwargs, "touch", 0)
            if self.collide_point(*touch.pos) and scope_for(ui.find_app(), getattr(instance_of(self), "obtainer", None), create=False) is not None:
                placing["dragging"] = self
        except Exception:
            pass
        return orig(self, *args, **kwargs)

    @ctx.wrap("scripts.hud.new_hud:InventoryItem.on_touch_up", safe=True)
    def on_touch_up(orig, self, *args, **kwargs):
        try:
            return orig(self, *args, **kwargs)
        finally:
            if placing.get("dragging") is self:
                schedule(lambda: placing.__setitem__("dragging", None))

    @ctx.wrap("scripts.hud.new_hud:InventoryItem.__init__", safe=True)
    def inventory_item_init(orig, self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        try:
            item = getattr(self, "item_instance", None)
            sc = scope_for(ui.find_app(), getattr(item, "obtainer", None), create=False) if item is not None else None
            if sc is not None:
                self.is_equipped = key_of(self) in sc["container"]
        except Exception:
            ctx.log_exc("equipment slots: marking failed")
        return result

    def pull_before_window(orig, self, *args, **kwargs):
        """所持品以外の窓（売買・クラフト・強化）。組む前に装備欄の品を辞書から抜く。

        ロード直後は装備欄の品も持ち物の辞書に居る。先にこれらの窓を開くと、本体が 24 マスへ
        全部並べようとして、装備欄の座標の `grid_pos` を持つ品が範囲外に置かれる（108_ と同じ）。
        """
        app = ui.find_app()
        if app is not None:
            try:
                refresh_container(app, player_scope(app))
            except Exception:
                ctx.log_exc("equipment slots: refreshing the container before a window failed")
        result = orig(self, *args, **kwargs)
        if app is not None:
            schedule(lambda: drop_stale_panels(app))   # 窓を閉じたら仲間の装備欄も片付ける
        return result

    for _target in ("toggle_twin_inventory_visibility", "toggle_craft_inventory_visibility",
                    "toggle_reinforcement_inventory_visibility"):
        ctx.wrap("scripts.hud.new_hud:InstanTaleHUD." + _target, required=False, safe=True)(pull_before_window)

    def twin_window_before(call):
        """402_ の受け渡しの窓を組む前（ローダの窓口 `twin_windows.OPEN`）。右側が同行の仲間なら、
        その仲間の装備欄の品を辞書から抜き、scope を後の処理へ渡す。店（場面が違う）には出さない。

        引数は窓口が名前でも位置でも読み、受け取った形のまま本体へ渡す
        （店を開く本体の lambda はキーワードで渡してくる。VERIFICATION.md §3.76）。"""
        right, situation = call.right, call.situation
        app = ui.find_app()
        sc = None
        if (app is not None and situation == SITUATION_TWIN and right is not None
                and right is not player_of(app)):
            sc = scope_for(app, right, create=True)
            if sc is not None:
                try:
                    refresh_container(app, sc)
                except Exception:
                    ctx.log_exc("equipment slots: refreshing the npc container failed")
        return (app, sc) if sc is not None else None

    def twin_window_after(call):
        """組んだ後に、仲間の装備欄を窓の右に出す（前の処理が scope を渡した回だけ）。"""
        if call.memo is None:
            return
        app, sc = call.memo

        def settle():
            try:
                build_panel(app, sc)
                if find_grid(app, sc) is not None:
                    schedule(lambda: build_items(app, sc), delay=SETTLE_DELAY)
            except Exception:
                ctx.log_exc("equipment slots: npc panel failed")
        schedule(settle)

    # 2列の画面を開く前後はローダの窓口が1枚だけ包む（312_ / 134_ / 409_ と同じ対象）。
    twin_windows.on(owner, ctx, (twin_windows.OPEN,), before=twin_window_before, after=twin_window_after,
                    write=write)

    # 402_ の「装備／外す」はローダの窓口を通してここへ来る（書く役を 1 本にする。TECH.md §3.3.5）。
    def npc_toggle(app, holder, item):
        """仲間の品を装備欄へ入れる／戻す。窓口 `equipment.toggle` の答え。装備欄が無ければ None（402_ は何も書かない）。"""
        sc = scope_for(app, holder, create=False)
        if sc is None or sc["player"]:
            return None
        mine, main = my_grid(app, sc), find_grid(app, sc)
        if mine is None or main is None:
            return None
        key = str(getattr(item, "id", ""))
        widget = next((w for w in item_widgets(app, holder) if key_of(w) == key), None)
        if widget is None:
            return None
        if is_mine(frames.attr(widget, "inventory", None)):
            if not main_has_room(main, instance_of(widget)):
                write("{}: unequip {!r} ignored: no room in the inventory".format(sc["key"], key))
                return "no room"
            move_back(app, widget, main)
            write("{}: unequipped {!r} via the window".format(sc["key"], key))
            return "unequipped"
        if do_equip(app, sc, widget) == "no room":
            return "no room"
        return "equipped" if is_mine(frames.attr(widget, "inventory", None)) else "not equipment"

    def npc_equip(app, holder, item):
        """仲間の品を、窓を開かずに装備欄へ入れる。窓口 `equipment.equip` の答え（`407_` の初期装備が呼ぶ）。

        窓を開くときと同じ道を通す: 控えに空いている部位の位置を書き、`refresh_container` で
        装備欄の辞書を組み直し（控えもそこで保存する）、`sync_npc` で `equipments` を合わせる。
        先に主人公の装備欄を組むのは、仲間の分だけ組むと「今の周回で組んだ」印が立ち、
        主人公の空の辞書を装備なしと読んで本体の武器と防具を外すため（`container_ready` の版22）。
        """
        if app is None or holder is None or item is None or holder is player_of(app):
            return None
        inv = inventory_of(holder)
        if not isinstance(inv, dict):
            return "no inventory"
        sc = scope_for(app, holder)
        if sc is None:
            return None
        item_key = next((str(k) for k, v in inv.items() if v is item), None)
        if item_key is None:
            return "equipped" if item in sc["container"].values() else "not in the inventory"
        if not container_ready(app, player_scope(app)):
            return "not ready"
        _key, positions = positions_of(app, sc)
        if item_key not in positions:
            found = free_region(app, sc, item, item_key)
            if found is None:
                return "not equipment" if rules.kind_of(item) is None else "no free slot"
            name, rx, ry = found
            positions[item_key] = [rx, ry]
            write("{}: equipped {!r} into {} without the window".format(sc["key"], item_key, name))
        refresh_container(app, sc)
        sync_npc(app, sc)
        return "equipped" if item_key in sc["container"] else "not placed"

    def npc_equipped(app, holder, item):
        sc = scope_for(app, holder, create=False)
        if sc is None or sc["player"]:
            return None
        # 装備欄から引いている最中は False になる。装備欄の辞書はグリッドの持ち物の辞書でもあり、
        # 本体がドラッグで品を抜くため（VERIFICATION.md §3.70）。受け渡しで聞く 402_ は None かどうかしか見ない
        return str(getattr(item, "id", "")) in sc["container"]

    def worn_of(app, holder):
        """身に着けている品 `[(部位, 品), ...]`（部位の並び順）。窓口 `equipment.gear` の答え。

        控え（周回ごとの位置の控え。DOC.md「仲間の装備欄」）から組む。品は持ち物の辞書を先に、
        無ければ装備欄の辞書から引く（ロード直後で窓をまだ開いていないとき、品は持ち物の辞書に居る。
        装備欄の辞書にはロード前の品が残っていることがある）。scope は作らない
        （作ると戦闘の数が空の辞書を引く）。控えが無ければ None。
        """
        if app is None or holder is None:
            return None
        if holder is player_of(app):
            key, container = str(getattr(holder, "name", None) or "_"), CONTAINER
        else:
            cid = getattr(holder, "id", None)
            if cid is None:
                return None
            key = "npc:" + str(cid)
            container = npc_containers.get(key) or {}
        _key, bucket = bucket_of(app)
        positions = bucket.get(key) if isinstance(bucket, dict) else None
        if not positions:
            return None
        inv = inventory_of(holder) or {}
        items = {}
        for item_key in positions:
            item = inv.get(item_key)
            if item is None:
                item = container.get(item_key)
            if item is not None:
                items[item_key] = item
        slots = rules.slots_from_positions(positions, items)
        return [(name, items[slots[name]]) for name in rules.REGIONS if name in slots]

    equipment.declare(equipment.TOGGLE, npc_toggle, owner=owner, write=write)
    equipment.declare(equipment.EQUIP, npc_equip, owner=owner, write=write)
    equipment.declare(equipment.EQUIPPED, npc_equipped, owner=owner, write=write)
    equipment.declare(equipment.GEAR, worn_of, owner=owner, write=write)

    # 部位を指定した操作（画面を持つ MOD が使う。TECH.md §3.3.6）。主人公と仲間のどちらにも答える。
    def open_scope(app, holder):
        """装備欄の辞書を組んだ scope。組めなければ None。主人公の分を先に組む理由は `npc_equip` と同じ。"""
        if app is None or holder is None or not container_ready(app, player_scope(app)):
            return None
        sc = scope_for(app, holder)
        if sc is not None and not in_step(app, sc):
            refresh_container(app, sc)
        return sc

    def in_step(app, sc):
        """控えと装備欄の辞書が揃っているか。揃っていれば組み直さない（組み直すたびに控えをファイルへ書く）。"""
        container, inv = sc["container"], inventory_of(sc["owner"]) or {}
        if set(positions_of(app, sc)[1]) != set(container) or any(key in inv for key in container):
            return False
        worn = equipments_of(sc["owner"]) or {}
        refs = [worn.get(game_key) for game_key, _stat in rules.GAME_KEYS]
        return all(ref is None or ref in container or any(held is ref for held in container.values())
                   for ref in (str(one) if isinstance(one, int) else one for one in refs))

    def slots_of(app, holder):
        sc = open_scope(app, holder)
        if sc is None:
            return None
        held = current_slots(app, sc)
        return [(name, t(rules.LABELS[name]), sc["container"].get(held.get(name))) for name in rules.REGIONS]

    def power_of(slots, items):
        """装備の攻撃力と防御力。合算の設定に従う（`gear_value` と同じ計算）。"""
        out = {}
        for name, game_key, percent in (("attack", "weapon", COMBINE_ATTACK_PERCENT),
                                        ("defense", "wearable", COMBINE_DEFENSE_PERCENT)):
            out[name] = rules.combined(slots, items, game_key, percent if COMBINE_SLOTS else 0)[1]
        return out

    def preview_of(app, holder, item, region):
        sc = scope_for(app, holder, create=False) or stored_scope(app, holder)
        items = dict(inventory_of(holder) or {})
        slots = {}
        if sc is not None:
            items.update(sc["container"])
            slots = rules.slots_from_positions(positions_of(app, sc)[1], items)
        before = power_of(slots, items)
        after = slots
        if item is not None:
            if not rules.goes_into(item, region):
                return None
            key = next((k for k, v in items.items() if v is item), None)
            if key is None:
                key = object()                       # ほかの人物の品。鍵が重なっても混ざらないようにする
                items[key] = item
            after, _out = rules.rearranged(slots, items, key, region)
        elif region is not None:
            after = {name: key for name, key in slots.items() if name != region}
        after = power_of(after, items)
        return {name: (before[name], after[name]) for name in before}

    def settle_scope(app, sc):
        """控えと辞書を書き換えた後。本体の装備と画面上部の数字を合わせ、控えを保存する。

        `refresh_container` は通さない。本体がまだ指している外した品を、装備中の品として拾い直すため。
        """
        sync_game(app, sc)
        store.save(positions_of(app, sc)[0])

    def place_in(app, holder, item, region):
        if equipment.loan(app, holder) is not None:
            return equipment.ON_LOAN
        if not rules.goes_into(item, region):
            return equipment.WRONG_REGION
        sc = open_scope(app, holder)
        inv = inventory_of(holder)
        if sc is None or inv is None:
            return equipment.NOT_READY
        container = sc["container"]
        items = dict(inv)
        items.update(container)
        key = next((k for k, v in items.items() if v is item), None)
        if key is None:
            return equipment.NOT_HELD
        before = current_slots(app, sc)
        after, out = rules.rearranged(before, items, key, region)
        if out is not None:
            spot = rules.free_cell([v for v in inv.values() if v is not item], items[out])
            if spot is None:
                return equipment.NO_ROOM
            items[out].grid_pos = list(spot)
        _key, positions = positions_of(app, sc)
        for name, held in after.items():
            if before.get(name) != held:
                positions[held] = list(rules.corner(name))
        container[key] = item
        inv.pop(key, None)
        if out is not None:
            positions.pop(out, None)
            inv[out] = container.pop(out)
        settle_scope(app, sc)
        write("{}: placed {!r} into {}{}".format(sc["key"], key, region, " for {!r}".format(out) if out else ""))
        return "equipped"

    def remove_from(app, holder, item, room=True):
        if equipment.loan(app, holder) is not None:
            return equipment.ON_LOAN
        sc = open_scope(app, holder)
        inv = inventory_of(holder)
        if sc is None or inv is None:
            return equipment.NOT_READY
        key = next((k for k, v in sc["container"].items() if v is item), None)
        if key is None:
            return equipment.NOT_HELD
        spot = rules.free_cell(inv.values(), item)
        if spot is None and room:
            return equipment.NO_ROOM
        item.grid_pos = list(spot or (0, 0))
        positions_of(app, sc)[1].pop(key, None)
        inv[key] = sc["container"].pop(key)
        settle_scope(app, sc)
        write("{}: removed {!r}".format(sc["key"], key))
        return "unequipped"

    equipment.declare(equipment.SLOTS, slots_of, owner=owner, write=write)
    equipment.declare(equipment.PREVIEW, preview_of, owner=owner, write=write)
    equipment.declare(equipment.PLACE, place_in, owner=owner, write=write)
    equipment.declare(equipment.REMOVE, remove_from, owner=owner, write=write)

    def buttons_back(_call=None):
        app = ui.find_app()
        if app is not None:
            schedule(lambda: ensure_buttons(app))

    # ロードの後とタイトルへ戻った後に、隠したアイコンのボタンを戻す（ローダの窓口 `loads`。TECH.md §3.3.21）
    loads.on(owner + ":buttons", ctx, (loads.LOAD, loads.TITLE), after=buttons_back, write=write)

    def after_refresh(app):
        """選択肢の組み直しの後（ローダの窓口 `choices` の `after`。組み直しは自分で包まない。TECH.md §3.3.14）。"""
        schedule(lambda: ensure_buttons(app))

    choices.provide(ctx, None, after=after_refresh)

    @ctx.wrap("scripts.hud.new_hud:InstanTaleHUD.toggle_center_inventory_visibility", safe=True)
    def toggle_inventory(orig, self, *args, **kwargs):
        app = ui.find_app()
        if app is not None:
            try:
                refresh_container(app, player_scope(app))   # 本体が辞書から品を並べる前に、装備欄の品を抜く
            except Exception:
                ctx.log_exc("equipment slots: refreshing the container failed")
        result = orig(self, *args, **kwargs)

        def settle():
            if app is None:
                return
            try:
                sc = player_scope(app)
                build_panel(app, sc)          # 閉じたときは片付けるだけ
                opened = find_grid(app, sc) is not None
                hide_buttons(ui.find_hud(app), opened)
                if opened:
                    schedule(lambda: build_items(app, sc), delay=SETTLE_DELAY)
            except Exception:
                ctx.log_exc("equipment slots: panel failed")

        schedule(settle)
        return result
