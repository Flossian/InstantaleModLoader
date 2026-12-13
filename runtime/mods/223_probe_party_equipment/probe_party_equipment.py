# -*- coding: utf-8 -*-
"""計測: 本体の装備経路が誰の equipments を触るか。

##### 何を決めるための計測か（→ 問いは閉じた）

`402_party_inventory_transfer` は NPC の装備を、本体の
`ItemEquipManager` を呼ばずに NPC 自身の `equipments` を直接書いて変えている。
本体の経路をそのまま使えるなら直書きは要らなくなるので、その材料を録っていた。

**答えは出た。使える本体経路は無い。**
NPC の装備装着は素のゲームに存在しない（NPC は武器を参照しない、という
公式回答。319 DOC）。装備品の obtainer は素のゲームでは常にプレイヤーなので、
items.py の unequip が self.obtainer 基準で書かれていても NPC 対応の証拠にはならない。
402 の直書きが唯一の道。

残す目的は1つ: 402 v17（装備したままの受け渡しの修正）の確認セッションで、
装備欄の**値**の動きをログに写すこと。402 自身は通常動作を記録しないため。
確認が済んだらこの MOD は退役してよい。

##### どこで測るか

| 見るもの | 対象 |
|---|---|
| 右クリックで出る popup の中身と、その時点の player / NPC の `equipments` | `scripts.hud.new_hud:InventoryItem.show_popup_menu` |
| 装備の入口の前後で Manager が誰を握っているか | `__main__:ItemEquipManager.__init__` / `execute` / `equip_item` |
| 解除側も同じ | `__main__:ItemUnequipManager.__init__` / `execute` / `unequip_item` |

会話相手の id は `ConversationStartManager.__init__` で控える。
MOD どうしは import しない（TECH.md §3.2.3）ので、402 の state は見ない。

##### ゲームは変更しない

200番台の約束どおり読み取りだけ。
引数も戻り値も装備処理も触らず、記録に失敗しても本体は必ず呼ぶ。

##### 版の記録

- 版5: 402 の確認は済んでいた（402 は版21 まで進んだ）が、デバッグモードで毎回動き続け、
  ログの 8 割が `333_` の内部の装備（マネージャを組み直して `equip_item` を直に呼ぶ）
  だった。次のように直した。
  - 受け取った引数をそのまま `orig` へ渡す。`app` / `character_id` / `pos` /
    `item_instance` を名前で受けて位置で渡していたので、内側の MOD が受け取る
    呼び方が素と変わっていた（`227_` で実例。VERIFICATION.md §3.76）
  - 行数の枠（`LOG_CAP`）を使い切った後は、行を組む前・popup の予約の前に降りる
    （前は装備欄を文字にしてから、ロガーの枠で捨てていた）
  - マネージャの `__init__` はクラスごとに注入1回につき1行にした
- 版6: それでもマネージャの `__init__` の行が毎プロセス2行ずつ出て、ログの 9 割を占めていた
  （中身はいつも `keys=['app']` で装備欄は空）。次のように直した。
  - `__init__` の行は、マネージャの属性の鍵の形が前の形と違うときだけ書く。
    前の形は `sys` に控えて注入し直しをまたぐ。プロセスの最初の「前の形」は、
    版5までの行で毎回同じだった `('app',)`（`KNOWN_INIT_SHAPE`）にしてある。
    `sys` の控えだけではプロセスごとに1回は書くので、起動のたびに2行が残っていた
  - 自前の `arg_of` をやめ、ローダの `frames.arg` で引数を引く
- 版7: 所持品の画面を開閉する1回ごとの時間を `out/inventory_open_probe.log` に1行で録る
  （`watch_inventory_open`）。開閉の関数の時間、その後のフレームごとの時間、
  グリッドと品のウィジェットを作った数と時間、その間に走った GC の世代と時間。
  開閉の外でも 50 ms 以上の GC は1行書く。
  MOD の画面とゲームの確認のウィンドウ（Kivy の `ModalView`）も同じ形で録る。作りはじめ
  （`ModalView.__init__`）から開く（`open`）までを組み立ての時間とし、見出しの文と
  ウィジェットの数を添える。閉じる（`dismiss`）も1行
"""

import gc
import sys
import time

from instantale_modloader import frames, ui


LOG_BASENAME = "party_equipment_probe.log"
LOG_CAP = 500
SEEN_CAP = 300

#: 所持品の開閉の時間の記録（版7）。
OPEN_LOG_BASENAME = "inventory_open_probe.log"
OPEN_LOG_CAP = 2000
#: 開閉の後に時間を録るフレームの数。
OPEN_FRAMES = 30
#: `ModalView` を開いた後・閉じた後に時間を録るフレームの数。
MODAL_FRAMES = 12
#: 見出しとして写す文の長さ。
MODAL_TITLE_CHARS = 24
#: 開閉の外でも1行書く GC の長さ（ミリ秒）。
SLOW_GC_MS = 50.0
#: GC の見張り（`gc.callbacks` に入れた関数）。`sys` に置いて、注入し直しで前の世代の分を外す。
GC_ATTR = "_instantale_probe_inventory_open_gc"

# 1プロセスで持ち越す控え（版6）。`init_shapes` はクラスごとの、前に見た鍵の形。
STORE_ATTR = "_instantale_probe_party_equipment"

# マネージャの `__init__` の後の鍵の形として、版5までの行で毎回写っていたもの（版6）。
# プロセスの最初はこれを「前の形」にする。違う形が来たら1行書く。
KNOWN_INIT_SHAPE = ("app",)


def process_store():
    """1プロセスで持ち越す控え。`sys` に置いて注入し直しをまたぐ（版6）。"""
    found = getattr(sys, STORE_ATTR, None)
    if not isinstance(found, dict):
        found = {}
        setattr(sys, STORE_ATTR, found)
    found.setdefault("init_shapes", {})
    return found


def shape_of(manager):
    """マネージャの属性の鍵の形。読めなければ型名だけ。"""
    try:
        return tuple(sorted(str(key) for key in vars(manager)))
    except Exception:
        return ("<{}>".format(type(manager).__name__),)


def watch_inventory_open(ctx):
    """所持品の画面の開閉1回ごとの時間を録る（版7）。読むだけで、何も変えない。

    1行の形:
        toggle 12.3 ms; frames 16 17 45 ...; InventoryGrid t 1x 8.2 f0 1x 9.0; InventoryItem t 10x 30.1 f8 8x 25.0; gc gen0 t 80x 0.4 gen2 f0 1x 300.2
    `frames` は開閉の関数を呼び始めてからの、フレームごとの時間（ミリ秒）。
    `t` は開閉の関数の中、`f<数>` は関数を出た後の何番目のフレームの間に起きたか
    （0 は開閉の関数と同じフレームと、次のフレームの頭）。
    GC は世代と時期ごとに、回数と合計の時間。第0世代の回数に第0世代の閾値を掛けると、
    その間に増えた GC の対象のおおよその数になる。
    """
    write = ctx.logger(OPEN_LOG_BASENAME, tag="inventory open probe:", cap=OPEN_LOG_CAP)
    now = time.perf_counter
    current = {"run": None}

    def finish(run):
        if current["run"] is run:
            current["run"] = None
        event = run.get("event")
        if event is not None:
            try:
                event.cancel()
            except Exception:
                pass
        if run.get("unopened"):
            return                    # 作っただけで開かなかった `ModalView`
        parts = ["{} {:.1f} ms".format(run.get("head", "toggle"), run["toggle"]),
                 "frames " + " ".join("{:.0f}".format(ms) for ms in run["frames"])]
        for label in ("InventoryGrid", "InventoryItem"):
            made = ["{} {}x {:.1f}".format(when_text(when), count, ms)
                    for (name, when), (count, ms) in sorted(run["made"].items()) if name == label]
            if made:
                parts.append("{} {}".format(label, " ".join(made)))
        if run["gc"]:
            parts.append("gc " + " ".join(
                "gen{} {} {}x {:.1f}".format(generation, when_text(when), count, ms)
                for (generation, when), (count, ms) in sorted(run["gc"].items())))
        write("; ".join(parts))

    def begin():
        """前の回を締めて、新しい回を始める。"""
        previous = current["run"]
        if previous is not None:
            finish(previous)
        run = current["run"] = {"frames": [], "made": {}, "gc": {}, "toggle": 0.0, "event": None,
                                "inside": True}
        return run

    def follow(run, started, frames, ended=None):
        """開閉の関数を出た所。かかった時間を書き、この後のフレームの時間を録る。

        `ended` は開閉の関数を出た時刻。出た後にこの probe が時間を使ったとき（ウィジェットの数え上げ）に渡す。
        """
        run["inside"] = False
        if ended is None:
            ended = now()
        run["toggle"] = (ended - started) * 1000.0
        last = [ended]
        first = [run["toggle"]]

        def tick(_dt):
            try:
                at = now()
                # 最初の1つは、開閉の関数を呼び始めてからの時間
                run["frames"].append((at - last[0]) * 1000.0 + first[0])
                first[0] = 0.0
                last[0] = at
                if len(run["frames"]) >= frames:
                    run["event"] = None
                    finish(run)
                    return False
            except Exception:
                ctx.log_exc("inventory open probe: tick failed")
                return False
            return True

        try:
            from kivy.clock import Clock
            run["event"] = Clock.schedule_interval(tick, 0)
        except Exception:
            if current["run"] is run:
                current["run"] = None

    def when_of(run):
        """今がこの回のどこか。-1 は開閉の関数の中、0 以上は出た後のフレームの番号。"""
        return -1 if run["inside"] else len(run["frames"])

    def when_text(when):
        return "t" if when < 0 else "f{}".format(when)

    def add(table, key, ms):
        count, total = table.get(key, (0, 0.0))
        table[key] = (count + 1, total + ms)

    def watch_init(name):
        @ctx.wrap("scripts.hud.new_hud:{}.__init__".format(name), required=False, safe=True)
        def init(orig, self, *args, **kwargs):
            run = current["run"]
            if run is None:
                return orig(self, *args, **kwargs)
            started = now()
            try:
                return orig(self, *args, **kwargs)
            finally:
                add(run["made"], (name, when_of(run)), (now() - started) * 1000.0)
        return init

    for name in ("InventoryGrid", "InventoryItem"):
        watch_init(name)

    gc_started = [None]

    def on_gc(phase, info):
        try:
            if phase == "start":
                gc_started[0] = now()
                return
            if gc_started[0] is None:
                return
            ms = (now() - gc_started[0]) * 1000.0
            gc_started[0] = None
            run = current["run"]
            if run is not None:
                add(run["gc"], (info.get("generation"), when_of(run)), ms)
            elif ms >= SLOW_GC_MS:
                write("gc gen{} {:.1f} ms outside the window (collected {})".format(
                    info.get("generation"), ms, info.get("collected")))
        except Exception:
            pass

    old = getattr(sys, GC_ATTR, None)
    if old in gc.callbacks:
        gc.callbacks.remove(old)
    gc.callbacks.append(on_gc)
    setattr(sys, GC_ATTR, on_gc)

    @ctx.wrap("scripts.hud.new_hud:InstanTaleHUD.toggle_center_inventory_visibility",
              required=False, safe=True)
    def toggle(orig, self, *args, **kwargs):
        run = begin()
        started = now()
        try:
            return orig(self, *args, **kwargs)
        finally:
            follow(run, started, OPEN_FRAMES)

    # MOD の画面とゲームの確認のウィンドウ。作りはじめから開くまでが組み立て
    def title_of(view):
        """画面の最初の文（見出し）。無ければクラス名。"""
        try:
            for widget in ui.walk_widgets(view, max_depth=6):
                text = getattr(widget, "text", None)
                if isinstance(text, str) and text.strip() and text.strip() != "×":
                    return text.strip().replace("\n", " ")[:MODAL_TITLE_CHARS]
        except Exception:
            pass
        return type(view).__name__

    @ctx.wrap("kivy.uix.modalview:ModalView.__init__", required=False, safe=True)
    def modal_init(orig, self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        try:
            run = begin()
            run["unopened"] = True
            run["view"] = id(self)
            run["started"] = now()
        except Exception:
            pass
        return result

    @ctx.wrap("kivy.uix.modalview:ModalView.open", required=False, safe=True)
    def modal_open(orig, self, *args, **kwargs):
        run = current["run"]
        if run is None or run.get("view") != id(self) or not run.get("unopened"):
            run = begin()             # 作ってから別の開閉をはさんだ画面。開く所から録る
            run["started"] = now()
        try:
            return orig(self, *args, **kwargs)
        finally:
            ended = now()             # この後の数え上げは組み立ての時間に入れない
            try:
                run["unopened"] = False
                count = sum(1 for _ in ui.walk_widgets(self))
                run["head"] = "modal {!r} widgets {} build".format(title_of(self), count)
            except Exception:
                run["head"] = "modal build"
            follow(run, run["started"], MODAL_FRAMES, ended)

    @ctx.wrap("kivy.uix.modalview:ModalView.dismiss", required=False, safe=True)
    def modal_dismiss(orig, self, *args, **kwargs):
        if getattr(self, "parent", None) is None and not getattr(self, "_is_open", False):
            return orig(self, *args, **kwargs)        # 開いていない画面の dismiss
        run = begin()
        try:
            run["head"] = "modal {!r} close".format(title_of(self))
        except Exception:
            run["head"] = "modal close"
        started = now()
        try:
            return orig(self, *args, **kwargs)
        finally:
            follow(run, started, MODAL_FRAMES)


def apply(ctx):
    watch_inventory_open(ctx)
    _probe = ctx.logger(LOG_BASENAME, tag="party equipment probe:", cap=LOG_CAP)
    schedule = ui.scheduler(ctx, "party equipment probe")
    state = {"npc_id": None}
    seen = set()
    store = process_store()
    written = [0]

    def probe(text):
        written[0] += 1
        _probe(text)

    def has_room():
        """この注入で書ける行が残っているか。行を組む前に見る（版5）。"""
        return written[0] < LOG_CAP

    def character_name(character, fallback=""):
        name = getattr(character, "name", None)
        if isinstance(name, str) and name.strip():
            return name.strip()
        return fallback

    def conversation_npc(app):
        npc_id = state.get("npc_id")
        if npc_id is None or app is None:
            return None
        return ui.character_of(app, npc_id)

    def owner_text(owner):
        if owner is None:
            return "None"
        return "{}:{!r}".format(owner.__class__.__name__, character_name(owner, ""))

    def ref_text(ref):
        """装備参照1つの中身。id 文字列か Item オブジェクトかを見分けたい。"""
        if ref is None:
            return "None"
        if isinstance(ref, (str, int, float, bool)):
            return repr(ref)
        name = getattr(ref, "name", None)
        return "{}:{!r}".format(ref.__class__.__name__,
                                frames.short(name, 60) if isinstance(name, str) else "?")

    def equipments_text(character):
        if character is None:
            return "<none>"
        equipments = getattr(character, "equipments", None)
        if not isinstance(equipments, dict):
            return frames.repr_value(equipments)
        return "{" + ", ".join(
            "{!r}: {}".format(slot, ref_text(ref))
            for slot, ref in equipments.items()) + "}"

    # ------------------------------------------------------------ 会話相手
    # 版5: どの包みも受け取った引数をそのまま `orig` へ渡す。
    # 記録に要る値は `frames.arg` で引く（版6。版5は自前の `arg_of`）。

    @ctx.wrap("__main__:ConversationStartManager.__init__", required=False, safe=True)
    def conversation_start(orig, self, *args, **kwargs):
        try:
            character_id = frames.arg(args, kwargs, "character_id", 1)
            state["npc_id"] = str(character_id) if character_id is not None else None
        except Exception:
            ctx.log_exc("party equipment probe: cannot read the conversation partner")
        return orig(self, *args, **kwargs)

    @ctx.wrap("__main__:ConversationEndManager.finish_conversation",
              required=False, safe=True)
    def finish_conversation(orig, self, *args, **kwargs):
        state["npc_id"] = None
        return orig(self, *args, **kwargs)

    # ------------------------------------------------------------ popup

    def probe_popup(widget):
        try:
            if not has_room():
                return
            item = getattr(widget, "item_instance", None)
            owner = getattr(item, "obtainer", None) if item is not None else None
            popup = getattr(widget, "active_popup", None)
            app = ui.find_app()
            player = getattr(app, "player", None) if app is not None else None
            npc = conversation_npc(app)

            item_id = getattr(widget, "item_id", None)
            item_type = getattr(item, "item_type", None) if item is not None else None
            key = (
                id(widget),
                str(item_id),
                id(owner) if owner is not None else None,
                id(popup) if popup is not None else None,
            )
            if key in seen:
                return
            seen.add(key)
            if len(seen) > SEEN_CAP:
                seen.clear()

            # popup 直下は FloatLayout 等の入れ子で、ボタンはその中に居る
            # （クラッシュ記録の locals より）。孫まで辿る。
            buttons = []
            stack = list(getattr(popup, "children", []) or [])
            visited = set()
            while stack and len(buttons) < 20:
                child = stack.pop()
                if id(child) in visited:
                    continue
                visited.add(id(child))
                text = getattr(child, "text", None)
                if isinstance(text, str):
                    buttons.append({
                        "class": child.__class__.__name__,
                        "text": frames.short(text, 120),
                    })
                grand = getattr(child, "children", None)
                if isinstance(grand, (list, tuple)):
                    stack.extend(grand)

            probe(
                "popup widget={} item_id={} item_type={} item={!r} is_equipped={} "
                "owner={} owner_is_player={} owner_is_npc={} "
                "player_eq={} npc_eq={} owner_eq={} popup={} buttons={}".format(
                    widget.__class__.__name__,
                    frames.short(item_id, 120),
                    frames.short(item_type, 80),
                    frames.short(getattr(item, "name", None), 120),
                    getattr(widget, "is_equipped", None),
                    owner_text(owner),
                    owner is not None and owner is player,
                    owner is not None and owner is npc,
                    equipments_text(player),
                    equipments_text(npc),
                    equipments_text(owner),
                    popup.__class__.__name__ if popup is not None else "None",
                    frames.short(buttons, 1000),
                )
            )
        except Exception:
            ctx.log_exc("party equipment probe: popup observation failed")

    @ctx.wrap("scripts.hud.new_hud:InventoryItem.show_popup_menu",
              required=False, safe=True)
    def show_popup_menu(orig, self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        # active_popup はこの戻りの時点では未設定だった（同期読みは popup=None を写す）。
        # 402 のボタン追加と同じく、次フレームで読む。版5: 枠を使い切った後は予約もしない。
        if has_room():
            schedule(lambda: probe_popup(self))
        return result

    # ------------------------------------------------------------ 装備Manager

    def probe_manager(stage, manager, item=None):
        try:
            # 版5: 枠を使い切った後は、行を組む前に降りる（前は組んでから捨てていた）。
            if not has_room():
                return
            app = getattr(manager, "app", None)
            if app is None:
                app = ui.find_app()
            player = getattr(app, "player", None) if app is not None else None
            npc = conversation_npc(app)
            owner = getattr(item, "obtainer", None) if item is not None else None
            probe(
                "{} manager={} app={} item_id={} item_type={} item={!r} "
                "owner={} owner_is_player={} owner_is_npc={} "
                "manager_dict={} player_eq={} npc_eq={} owner_eq={}".format(
                    stage,
                    manager.__class__.__name__ if manager is not None else "None",
                    manager is not None and getattr(manager, "app", None) is not None,
                    frames.short(getattr(item, "id", None), 120),
                    frames.short(getattr(item, "item_type", None), 80),
                    frames.short(getattr(item, "name", None), 120),
                    owner_text(owner),
                    owner is not None and owner is player,
                    owner is not None and owner is npc,
                    frames.repr_value(getattr(manager, "__dict__", None))
                    if manager is not None else "<none>",
                    equipments_text(player),
                    equipments_text(npc),
                    equipments_text(owner),
                )
            )
        except Exception:
            ctx.log_exc("party equipment probe: manager observation failed")

    def probe_init(stage, manager):
        """`__init__` は、クラスごとの鍵の形が前に書いた形と違うときだけ1行書く。

        版5: `333_` が装備のたびにマネージャを組み直すので、`__init__` の行が
        ログの 3 割近くを占めていた。ロード時に作られることは確かめ済み（GAME.md §2.13.3）。
        版6: 注入1回につき1行でも、毎プロセス同じ形の行がログの 9 割になっていたので、
        前の形を `sys` に控えて比べる。最初の前の形は `KNOWN_INIT_SHAPE`。
        """
        if not has_room():
            return
        shape = shape_of(manager)
        shapes = store["init_shapes"]
        if shapes.get(stage, KNOWN_INIT_SHAPE) == shape:
            return
        shapes[stage] = shape
        probe_manager(stage, manager, None)

    def watch_manager(cls_name, method):
        @ctx.wrap("__main__:{}.{}".format(cls_name, method), required=False, safe=True)
        def around(orig, self, *args, **kwargs):
            item = frames.arg(args, kwargs, "item_instance", 0)
            label = "{}.{}".format(cls_name, method)
            probe_manager(label + ":before", self, item)
            result = orig(self, *args, **kwargs)
            probe_manager(label + ":after", self, item)
            return result
        return around

    def watch_init(cls_name):
        @ctx.wrap("__main__:{}.__init__".format(cls_name), required=False, safe=True)
        def init(orig, self, *args, **kwargs):
            result = orig(self, *args, **kwargs)
            probe_init("{}.__init__:after".format(cls_name), self)
            return result
        return init

    for cls_name, methods in (("ItemEquipManager", ("execute", "equip_item")),
                              ("ItemUnequipManager", ("execute", "unequip_item"))):
        watch_init(cls_name)
        for method in methods:
            watch_manager(cls_name, method)

    ctx.log("party equipment probe: popup + ItemEquipManager/ItemUnequipManager "
            "observation goes to out/{}".format(LOG_BASENAME))
