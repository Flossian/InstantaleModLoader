# -*- coding: utf-8 -*-
"""134_balance_item_effects の「仲間に使う」をゲーム抜きで通す。

    python tools/tests/test_item_effects_party.py

  popup  … 「消費」の下に「仲間」が入り「捨てる」が1段下がる。仲間が居ない・134 が触らない品では何もしない
  使う   … 品は主人公から減り、HP・スタミナ・状態異常・バフは仲間だけが動く。文は仲間に使った文になる
  保存   … ゲームの保存の時点で、仲間の HP がもう戻っている
  残さない … 使われずに終わった相手は、次に自分で飲んだ品に効かない
  途中   … 使っている途中の品は、選べず、もう一度使っても効かない
  注入   … 注入し直した後に前の popup で選んでも、主人公に効かない。popup の関数が無くても品の効き目は残る

自分で使うときの効き目は `test_item_effects.py`。
"""
import importlib.util
import os
import sys
import types

from modkit import BaseCtx, find_mod

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime")))
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test", "item_effects_party"))

from instantale_modloader import gates, items, text_filters, twin_windows, ui  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail != "" and not cond else ""))
    if not cond:
        failures.append(name)


# ---------------------------------------------------------------- 偽の Kivy
class FakeWindow(object):
    width, height = 1920, 1080

    def __init__(self):
        self.children, self.handlers = [], []

    def add_widget(self, widget):
        self.children.append(widget)
        widget.parent = self

    def remove_widget(self, widget):
        self.children.remove(widget)
        widget.parent = None

    def bind(self, on_touch_down):
        self.handlers.append(on_touch_down)

    def unbind(self, on_touch_down):
        self.handlers.remove(on_touch_down)

    def tap(self, target, popup):
        """押したときの順番。後から付けたハンドラ → ゲームの `on_global_touch` → 部品。True を返した所で止まる。"""
        x, y = target if isinstance(target, tuple) else (target.x + target.width / 2.0, target.y + target.height / 2.0)
        touch = types.SimpleNamespace(pos=(x, y))
        if any(handler(self, touch) for handler in reversed(list(self.handlers))):
            return
        if popup.parent is not None and not popup.collide_point(x, y):
            popup.hide()
        shown = list(self.children) + (popup.children if popup.parent is not None else [])
        for button in shown:
            if button.collide_point(x, y):
                button.dispatch("on_touch_down", touch)
                return


class FakeClock(object):
    def __init__(self):
        self.now, self.later = [], []

    def schedule_once(self, fn, delay=0):
        (self.later if delay else self.now).append(fn)

    def schedule_interval(self, fn, _every):
        self.watch = fn

    def flush(self, late=False):
        rows, self.now = self.now, []
        if late:
            rows, self.later = rows + self.later, []
        for fn in rows:
            fn(0)


window, clock = FakeWindow(), FakeClock()
for name, content in (("kivy", {}), ("kivy.core", {}), ("kivy.core.window", {"Window": window}),
                      ("kivy.clock", {"Clock": clock})):
    sys.modules[name] = types.ModuleType(name)
    sys.modules[name].__dict__.update(content)


class Button(object):
    def __init__(self, text, pos=(0, 0), size=(75, 37)):
        self.text, self.pos, self.size, self.pos_hint = text, pos, size, {"x": 0}
        self.background_color, self.parent, self.on = (0, 0, 0, 0.7), None, {}

    x = property(lambda self: self.pos[0])
    y = property(lambda self: self.pos[1])
    width = property(lambda self: self.size[0])
    height = property(lambda self: self.size[1])
    top = property(lambda self: self.pos[1] + self.size[1])

    def bind(self, **kw):
        self.on.update(kw)

    def press(self):
        self.on["on_press"](self)

    def dispatch(self, _name, _touch):
        self.press()

    def to_window(self, x, y):
        return x, y

    to_widget = to_window

    def get_root_window(self):
        return window if self.parent is not None and self.parent.parent is not None else None

    def collide_point(self, x, y):
        return self.x <= x <= self.x + self.width and self.y <= y <= self.top


# ---------------------------------------------------------------- 偽のゲーム
class Bag(object):
    def __init__(self):
        self.inventory = {}


class Character(object):
    def __init__(self, ident, name, hp, max_hp, stamina=50, cap=50):
        self.id, self.name, self.current_hp, self.max_hp = ident, name, hp, max_hp
        self.physical_integrity, self.max_physical_integrity = stamina, cap
        self.status, self.inventory = {}, Bag()


class Item(object):
    def __init__(self, name, detail, owner, heal=100, burden=10, value=30):
        self.id, self.name, self.item_type, self.obtainer = name, name, "healing_item", owner
        self.value, self.rarity, self.description = value, "common", ""
        self.attributes = {"回復": heal, "疲労負荷": burden, "買価": 50}
        if detail:
            self.attributes = dict({"item_detail": detail}, **self.attributes)
        owner.inventory.inventory[name] = self


class App(object):
    def __init__(self):
        self.player = Character("player", "アーリ", 900, 1000)
        self.mikoto = Character("7", "ミコト", 700, 1300)
        self.sera = Character("8", "セラ", 100, 500, stamina=3)
        self.world = types.SimpleNamespace(characters={"7": self.mikoto, "8": self.sera}, days_elapsed=5)
        self.party = {"player": self.player, "7": self.mikoto, "8": self.sera}
        self.texts, self.saves = [], []

    def add_text(self, context):
        got = text_filters.filter_text(context, self)
        if got is not text_filters.DROP:
            self.texts.append(got)

    def update_ui(self, *_args):
        pass


class Ctx(BaseCtx):
    seq = 0
    old = False                    # 注入し直されて用済みになったか
    missing = ()                   # ゲームに無いことにする対象の頭

    def __init__(self, name):
        BaseCtx.__init__(self, OUT_DIR, os.path.join(OUT_DIR, "state"))
        Ctx.seq += 1
        self.mod_name, self.generation = name, Ctx.seq

    def resolve(self, target):
        raise LookupError(target)

    def superseded(self):
        return self.old

    def wrap(self, target, required=True, **kw):
        if self.missing and target.startswith(self.missing):
            if required:
                raise LookupError(target)
            return lambda func: func
        return BaseCtx.wrap(self, target, required=required, **kw)


def load(suffix, name):
    folder, entry = find_mod(suffix)
    for key in [key for key in sys.modules if key == name or key.startswith(name + ".")]:
        del sys.modules[key]
    spec = importlib.util.spec_from_file_location(name, entry, submodule_search_locations=[folder])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class Game(object):
    """1つの周回。`on_consume_item` と `consume_item` はゲームの順に動く。"""

    def __init__(self):
        sys.modules["scripts.languages"] = types.SimpleNamespace(language="ja", tr=lambda text: text)
        gates.reset_all()
        items.reset()
        twin_windows.reset()
        text_filters.reset()
        window.children, window.handlers, clock.now, clock.later = [], [], [], []
        self.app = App()
        ui.find_app = lambda: self.app
        self.mod, self.ctx = load("_balance_item_effects", "effects_mod"), Ctx("134_balance_item_effects")
        self.mod.apply(self.ctx)
        self.mod.party.menu.ui.popup_button = lambda text, template=None: Button(text, size=template.size)
        self.mod.party.menu.panels.measure = lambda button: (20.0 * len(button.text), 20.0)
        self.usable, self.worker = [], True
        self.during = None          # 文が出てから品が消えるまでの間（実機で1秒ほど）にすること
        self.seen, self.discarded = [], []

    def save(self):
        hook = self.ctx.hooks["__main__:InstantaleApp.save_game"]
        hook(lambda app: self.saves_now(), self.app)

    def saves_now(self):
        self.app.saves.append({"mikoto": self.app.mikoto.current_hp,
                               "items": {key: dict(one.attributes)
                                         for key, one in self.app.player.inventory.inventory.items()}})

    def consume_worker(self, manager, item, usable):
        attrs = item.attributes
        self.seen.append((usable, attrs.get("回復"), attrs.get("疲労負荷")))
        player = self.app.player
        player.current_hp = min(player.max_hp, player.current_hp + attrs.get("回復", 0))
        player.physical_integrity -= attrs.get("疲労負荷", 0)
        # 文を出す → 品が消える → 保存、の順（GAME.md §2.13.2「使用したときの処理」）
        self.app.add_text("{}を消費した。HPを{}だけ回復した。".format(item.name, attrs.get("回復", 0)))
        if self.during is not None:
            during, self.during = self.during, None
            during()
        player.inventory.inventory.pop(item.name)
        self.save()

    def popup(self, item, buttons=True):
        game = self

        class Popup(object):
            def __init__(self):
                self.parent, self.item, self.children, self.on = window, None, [], {}
                self.use_button, self.discard_button = Button("消費", (1000, 800)), Button("捨てる", (1000, 763))
                self.discard_button.bind(on_press=lambda _button: game.discarded.append(item.name))
                self.pos, self.size = (1000, 763), (75, 74)
                for button in (self.use_button, self.discard_button):
                    self.add_widget(button)

            x = property(lambda self: self.pos[0])
            y = property(lambda self: self.pos[1])
            width = property(lambda self: self.size[0])

            def collide_point(self, x, y):
                return self.x <= x <= self.x + self.width and self.y <= y <= self.y + self.size[1]

            def hide(self):
                self.parent = None
                self.on.get("parent", lambda *_a: None)(self, None)

            def add_widget(self, widget):
                self.children.append(widget)
                widget.parent = self

            def bind(self, **kw):
                self.on.update(kw)

            def on_consume_item(self, instance):
                game.ctx.hooks["scripts.hud.new_hud:ItemPopupMenu.on_consume_item"](native, self, instance)

        def native(popup, _instance):
            one = popup.item.item_instance
            usable = game.app.player.physical_integrity >= one.attributes.get("疲労負荷", 0)
            game.usable.append(usable)
            popup.parent = None
            popup.on.get("parent", lambda *_a: None)(popup, None)
            if game.worker:
                game.run_worker(one, usable)

        shown = Popup()
        if not buttons:
            del shown.use_button
        widget = types.SimpleNamespace(item_instance=item, popup_menu=shown, hide_popup_menu=lambda: None)
        shown.item = widget
        self.ctx.hooks["scripts.hud.new_hud:InventoryItem.show_popup_menu"](lambda *_a: None, widget, (0, 0))
        clock.flush()
        return shown

    def run_worker(self, item, usable):
        target = "__main__:ItemConsumeManager.consume_item"
        manager = types.SimpleNamespace(app=self.app)
        self.ctx.hooks[target](self.consume_worker, manager, item, usable)

    def ally(self, popup):
        return next((one for one in popup.children if one.text == "仲間"), None)

    def use_on(self, item, name):
        popup = self.popup(item)
        window.tap(self.ally(popup), popup)
        window.tap(next(one for one in window.children if one.text == name + "に使う"), popup)


# ---------------------------------------------------------------- popup
print("[popup]")
g = Game()
bread = Item("パン", "food", g.app.player)
p = g.popup(bread)
ally = g.ally(p)
check("消費・仲間・捨てるの順に縦に並ぶ",
      [b.pos for b in (p.use_button, ally, p.discard_button)] == [(1000, 800), (1000, 763), (1000, 726)],
      [b.pos for b in (p.use_button, ally, p.discard_button)])
g.ctx.hooks["scripts.hud.new_hud:InventoryItem.show_popup_menu"](lambda *_a: None, p.item, (0, 0))
clock.flush()
check("同じ popup に2度足さない", [b.text for b in p.children].count("仲間") == 1)
ally.press()
check("仲間の人数分が右に並ぶ",
      [(b.text, b.pos) for b in window.children] == [("ミコトに使う", (1075, 763)), ("セラに使う", (1075, 726))],
      [(b.text, b.pos) for b in window.children])
check("幅は長い名前に揃う", {b.width for b in window.children} == {148.0}, [b.width for b in window.children])
ally.press()
check("もう一度押すと閉じる", window.children == [] and window.handlers == [])
ally.press()
window.tap((10, 10), p)
clock.flush()
check("外を押すと閉じる", window.children == [] and ally.background_color == (0, 0, 0, 0.7))
p = g.popup(bread)
window.tap(p.discard_button, p)
check("下げた「捨てる」も popup の中に在り、押すと効く", g.discarded == ["パン"], g.discarded)
p = g.popup(bread)
ally = g.ally(p)
window.tap(ally, p)
window.tap(window.children[0], p)
check("横の並びを押すと、popup が先に消えずに使われる", g.seen != [] and g.discarded == ["パン"], g.seen)
g = Game()
bread = Item("パン", "food", g.app.player)
p = g.popup(bread)
ally = g.ally(p)
ally.press()
p.on["parent"](p, None)
check("popup が消えたら閉じる", window.children == [])
ally.press()
p.parent = None
check("所持品の画面ごと消えても閉じる", clock.watch(0) is False and window.children == [])
g.app.party = {"player": g.app.player}
check("仲間が居なければ足さない", g.ally(g.popup(bread)) is None)
g.app.party = {"player": g.app.player, "7": g.app.mikoto}
check("「消費」の無い品には足さない", g.ally(g.popup(bread, buttons=False)) is None)
check("134 が触らない品には足さない",
      [g.ally(g.popup(Item(name, detail, g.app.player))) for name, detail in (("巻物", "scroll"), ("薬草", None))]
      == [None, None])
other = Item("店のパン", "food", g.app.sera)
check("主人公の品でなければ足さない", g.ally(g.popup(other)) is None)
m = g.mod.party.menu
check("画面の下に出る分は上げる", m.rows_below(60, 37, 3) == [74, 37, 0], m.rows_below(60, 37, 3))
check("右に入らなければ左へ", (m.side_x(1700, 1775, 150, 1920), m.side_x(100, 175, 150, 1920)) == (1550, 175))

# ---------------------------------------------------------------- 使う
print("[仲間に使う]")
g = Game()
a = g.app
drug = Item("傷薬", "medicine", a.player, heal=100, burden=10, value=0)
a.player.physical_integrity = 0                           # 作り直す前の品でも、主人公のスタミナで断られない
g.use_on(drug, "ミコト")
pct = float(drug.attributes["回復"][:-1])
check("品は主人公から減る", "傷薬" not in a.player.inventory.inventory and g.usable == [True], g.usable)
check("仲間の最大 HP の割合で戻る", a.mikoto.current_hp == 700 + int(round(1300 * pct / 100.0))
      and a.player.current_hp == 900, (pct, a.mikoto.current_hp, a.player.current_hp))
check("文は仲間に使った文", a.texts == ["ミコトに傷薬を使った。HPが{}回復した。".format(a.mikoto.current_hp - 700)], a.texts)
check("ゲームの保存に仲間の回復が入っている", a.saves[-1]["mikoto"] == a.mikoto.current_hp, a.saves[-1])
food = Item("干し肉", "food", a.player)
g.use_on(food, "セラ")
check("食料は仲間のスタミナ", a.sera.physical_integrity == 3 + food.attributes["スタミナ回復"]
      and a.player.physical_integrity == 0, a.sera.physical_integrity)
a.mikoto.status = {"猛毒": {}}
a.player.status = {"凍傷": {}}
real_day = ui.game_day
ui.game_day = lambda app: 5
buffed = []
g.mod.put_buff = lambda app, holder, buff, name: buffed.append((holder.name, buff[0])) or True
g.mod.ACTIVE.bucket = lambda app: ("k", {})
potion = Item("剛力の薬", "potion", a.player)
potion.description = "力がみなぎる"
g.use_on(potion, "ミコト")
check("状態異常の解除も仲間", a.mikoto.status == {} and a.player.status == {"凍傷": {}}, (a.mikoto.status, a.player.status))
check("バフも仲間", buffed == [("ミコト", "might")], buffed)
own = Item("水薬", "medicine", a.player, value=0)
a.player.current_hp, hp = 100, a.mikoto.current_hp
g.popup(own).on_consume_item(None)
check("自分で消費した品は自分に効く", a.player.current_hp > 100 and a.mikoto.current_hp == hp
      and a.texts[-1].startswith("水薬を消費した。"), a.texts[-1])
check("例外は出ていない", not g.ctx.errors, g.ctx.errors)
ui.game_day = real_day

# ---------------------------------------------------------------- 残さない
print("[選んだ相手を残さない]")


def unused(name="傷薬"):
    """仲間を選んだが、ゲームが使わなかったところ。"""
    game = Game()
    item = Item(name, "medicine", game.app.player, value=0)
    game.worker = False
    game.use_on(item, "ミコト")
    game.worker = True
    return game, item


def healed(game):
    return game.app.player.current_hp > 900, game.app.mikoto.current_hp > 700


g, lost = unused()
g.popup(lost).on_consume_item(None)
check("次に自分で消費した品は自分に効く", healed(g) == (True, False), healed(g))
g, lost = unused()
real_time, g.mod.party.time = g.mod.party.time, types.SimpleNamespace(time=lambda: real_time.time() + 11)
g.run_worker(lost, True)
check("時間を過ぎた相手には使わない", healed(g) == (True, False), healed(g))
g, lost = unused()
g.ctx.hooks["__main__:InstantaleApp.return_to_title"](lambda app: None, g.app)
g.run_worker(lost, True)
check("タイトルへ戻ったら相手を消す", healed(g) == (True, False), healed(g))
g, lost = unused()
g.use_on(lost, "セラ")
check("選び直したら後の相手だけ", healed(g) == (False, False) and g.app.sera.current_hp > 100, g.app.sera.current_hp)
g, lost = unused()
lost.obtainer.inventory.inventory.pop("傷薬")
g.save()
check("使われずに捨てた品は効かない", healed(g) == (False, False), healed(g))
g = Game()
g.app.party = {"player": g.app.player, "7": g.app.mikoto}
gone = Item("傷薬", "medicine", g.app.player)
p = g.popup(gone)
g.ally(p).press()
button = window.children[0]
g.app.party = {"player": g.app.player}
button.press()
check("開いている間に別れた仲間には使わない", "傷薬" in g.app.player.inventory.inventory and g.seen == [])

# ---------------------------------------------------------------- 使っている途中
print("[使っている途中]")
g = Game()
a = g.app
busy = Item("傷薬", "medicine", a.player, value=0)
open_popup = g.popup(busy)
g.ally(open_popup).press()
late = window.children[1]
shown = []
g.during = lambda: (shown.append(g.ally(g.popup(busy))), late.press(), g.popup(busy).on_consume_item(None))
window.tap(window.children[0], open_popup)
check("消えるまでの間は「仲間」を出さず、選んでも自分で消費しても効かない",
      shown == [None] and healed(g) == (False, True) and a.sera.current_hp == 100 and len(g.seen) == 1,
      (shown, healed(g), a.sera.current_hp, g.seen))
g = Game()
a = g.app
leaving = Item("傷薬", "medicine", a.player, value=0)
g.during = lambda: g.ctx.hooks["__main__:InstantaleApp.return_to_title"](lambda app: None, a)
g.use_on(leaving, "ミコト")
check("使っている間にタイトルへ戻っても、保存に仲間の回復が入る", a.saves[-1]["mikoto"] > 700, a.saves[-1])
check("例外は出ていない", not g.ctx.errors, g.ctx.errors)

# ---------------------------------------------------------------- 注入
print("[注入し直し・ゲームの更新]")
g = Game()
kept = Item("傷薬", "medicine", g.app.player, value=0)
p = g.popup(kept)
ally = g.ally(p)
ally.press()
old_ctx, button = g.ctx, window.children[0]
g.ctx = Ctx("134_balance_item_effects")
g.mod.apply(g.ctx)
old_ctx.old = True
button.press()
check("前の popup で選んでも使わない", "傷薬" in g.app.player.inventory.inventory and g.seen == []
      and healed(g) == (False, False), (g.seen, healed(g)))
old_ctx.old = False
ally.press()
old_ctx.old = True
check("開いていた横の並びは閉じる", clock.watch(0) is False and window.children == [])
g.use_on(kept, "ミコト")
check("開き直せば仲間に使える", healed(g) == (False, True), healed(g))
Ctx.missing = ("scripts.hud.new_hud:ItemPopupMenu.", "scripts.hud.new_hud:InventoryItem.show_popup_menu")
g = Game()
g.run_worker(Item("傷薬", "medicine", g.app.player, value=0), True)
check("popup の関数が無くなっても、自分で使う効き目は残る", healed(g) == (True, False), healed(g))
Ctx.missing = ()

print()
print("FAILED: {}".format(failures) if failures else "all passed")
sys.exit(1 if failures else 0)
