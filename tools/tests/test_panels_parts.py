# -*- coding: utf-8 -*-
"""ローダの `panels` の小さい部品（1行の字・区切りの線・押せる箱・絵・品のマス）をゲーム抜きで通す。

    python tools/tests/test_panels_parts.py

Kivy は読まない（渡された値を覚えるだけの偽の部品を並べる。描いた絵は実機で見る）。次を確認する。

  字     … `kit.line` は markup を切って作る（品の名前の `[b]` が書式として消えない）。`fit` は幅を字に合わせ、切らない
  幅     … `kit.text_width` は字体と大きさを渡して測る。空の文は 0
  描画   … `measure` は描かずに測り、測れなければ描いて測る。`draw_now` は1回描いて予約を取り消す
  線     … `kit.rule` は横が既定で、`upright` で縦。画面を縮めても 1px より細くしない
  絵     … 見せる絵（`items.shown_image`）に直してから探す。引けなければ None で、`item_box` は地だけになる
  詳細   … 品の横に箱を1つだけ出す。運んでいる間は出さず、例外は握って知らせる。描き直しと閉じるときに消す
  説明   … マウスを乗せると文を出し、外れたら消す。文の関数が画面を指していても、閉じた画面は残らない
  マス   … 横縦の比が 1.6 未満のウィンドウだけ 48px。ゲームのマスに無い列だけ枠を暗くする
"""
import gc
import os
import re
import sys
import types
import weakref

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import items, panels, ui  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print("  {}   {}{}".format("ok" if cond else "FAIL", name, "" if cond else " -- {}".format(detail)))
    if not cond:
        failures.append(name)


#: 描く命令の記録。`("color", 色)` と `("rect", 位置, 大きさ)`。
DRAWN = []


class Canvas(object):
    def __init__(self):
        self.before = self.after = self

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


class Widget(object):
    """渡された値を属性に持つだけの部品。"""

    def __init__(self, **options):
        self.pos, self.size = (0, 0), (100, 100)
        self.children, self.bound, self.canvas = [], [], Canvas()
        self.made_with = options
        self.width = self.height = 100
        for name, value in options.items():
            setattr(self, name, value)
        if "size" in options:
            self.width, self.height = options["size"]

    def bind(self, **handlers):
        self.bound.append(handlers)

    def add_widget(self, child):
        self.children.append(child)


class Trigger(object):
    """描画の予約の代役。作った時点で予約が入っている（Kivy の Label と同じ）。"""

    def __init__(self):
        self.waiting = True

    def cancel(self):
        self.waiting = False


class LabelCore(object):
    """`Label._label` の代役。`render` は大きさを返すだけで描かない。"""

    def __init__(self, owner):
        self.owner, self.resolved = owner, False

    def resolve_font_name(self):
        self.resolved = True

    def render(self):
        if not self.resolved:
            raise ValueError("字体が決まっていない")
        return len(self.owner.text) * 10, 20


class Label(Widget):
    def __init__(self, **options):
        Widget.__init__(self, **options)
        self.draws, self._trigger_texture, self._label = 0, Trigger(), LabelCore(self)

    def texture_update(self):
        self.draws += 1
        self.texture_size = (len(self.text) * 10, 20)


class Image(Widget):
    def __init__(self, **options):
        Widget.__init__(self, **options)
        self.texture = types.SimpleNamespace(mag_filter="linear")


class CoreLabel(object):
    asked = []

    def __init__(self, **options):
        self.options = options

    def get_extents(self, text):
        CoreLabel.asked.append((text, self.options))
        return len(text) * self.options["font_size"], self.options["font_size"] * 2

    def render(self):
        return self.get_extents(self.options["text"])


class MarkupLabel(CoreLabel):
    """`[b]` などの印を幅に数えない。"""

    def get_extents(self, text):
        return CoreLabel.get_extents(self, re.sub(r"\[[^\]]*\]", "", text))


class ButtonBehavior(object):
    pass


def rectangle(pos=(0, 0), size=(0, 0)):
    DRAWN.append(("rect", pos, size))
    return types.SimpleNamespace(pos=pos, size=size)


FOUND = {"game/sword.png"}


def install_fake_kivy():
    parts = {"kivy": {}, "kivy.core": {}, "kivy.uix": {},
             "kivy.core.text": {"Label": CoreLabel}, "kivy.core.text.markup": {"MarkupLabel": MarkupLabel},
             "kivy.graphics": {"Color": lambda *c: DRAWN.append(("color", c)), "Rectangle": rectangle},
             "kivy.resources": {"resource_find": lambda path: path if path in FOUND else None},
             "kivy.uix.behaviors": {"ButtonBehavior": ButtonBehavior},
             "kivy.uix.boxlayout": {"BoxLayout": type("BoxLayout", (Widget,), {})},
             "kivy.uix.floatlayout": {"FloatLayout": type("FloatLayout", (Widget,), {})},
             "kivy.uix.image": {"Image": Image},
             "kivy.uix.label": {"Label": Label},
             "kivy.uix.relativelayout": {"RelativeLayout": type("RelativeLayout", (Widget,), {})},
             "kivy.uix.widget": {"Widget": Widget}}
    for name, members in parts.items():
        module = types.ModuleType(name)
        module.__dict__.update(members)
        sys.modules[name] = module


def run():
    install_fake_kivy()
    panels.settle_soon = lambda widget=None: widget
    ui.paint_rarity = lambda widget, rarity, mark=None: setattr(widget, "painted", (rarity, mark)) or widget
    kit = panels.Kit(None)
    kit.font_name, kit.base, kit.px = "font.ttf", 20.0, lambda value: value * 0.5

    print("[1行の字]")
    line = kit.line("鋼の[b]剣[/b]")
    check("既定では markup を切る", line.markup is False and line.text == "鋼の[b]剣[/b]", line.made_with)
    check("はみ出す分は末尾を切り、高さは字の 1.5 倍", line.shorten is True and line.height == 30.0, line.made_with)
    check("色分けする行は markup を指定できる", kit.line("x", use_markup=True).markup is True)
    check("高さと揃えを指定できる", (lambda w: (w.height, w.halign))(kit.line("x", height=44, halign="right")) == (44, "right"))
    check("None は空の文にする", kit.line(None).text == "")
    fitted = kit.line("四文字だ", fit=True)
    check("fit は切らず、幅を字に合わせる",
          fitted.shorten is False and fitted.size_hint_x is None and fitted.width == 41.0, vars(fitted))

    print("[幅と高さ]")
    check("字の大きさを掛けて測る", kit.text_width("四文字だ", 0.5) == 40.0, CoreLabel.asked)
    check("字体を渡す", CoreLabel.asked[-1][1].get("font_name") == "font.ttf", CoreLabel.asked[-1])
    check("空の文と None は 0", kit.text_width("") == 0 and kit.text_width(None) == 0)
    check("markup の印は幅に数えない", kit.text_width("[b]x[/b]", use_markup=True) == 20.0)
    check("markup でも字体を渡す", CoreLabel.asked[-1][1].get("font_name") == "font.ttf", CoreLabel.asked[-1])
    check("1行の高さ", kit.line_height(0.5) == 20.0)

    print("[描画の回数]")
    check("fit は描かずに幅を決め、予約は残す", fitted.draws == 0 and fitted._trigger_texture.waiting, vars(fitted))
    mark = kit.label("「", wrap=False)
    check("折り返さない字は、描く前に大きさが決まる",
          mark.draws == 0 and mark.size == (10.0, 20.0) and mark._trigger_texture.waiting, vars(mark))
    check("折り返さない空の字は測らない", kit.label("", wrap=False).size == (100, 100))
    word = Label(text="三文字")
    check("measure は描かない", panels.measure(word) == (30.0, 20.0) and word.draws == 0 and word._trigger_texture.waiting)
    check("measure は空の文を 0 にする", panels.measure(Label(text="")) == (0.0, 0.0))
    word._label = None
    check("測れない部品は描いて測る", panels.measure(word) == (30, 20) and word.draws == 1)
    word = Label(text="三文字")
    check("draw_now は1回描いて予約を取り消す",
          panels.draw_now(word) == (30, 20) and word.draws == 1 and not word._trigger_texture.waiting)
    del word._trigger_texture
    check("予約を取り消せなくても大きさを返す", panels.draw_now(word) == (30, 20))
    check("measure_text は設定をそのまま渡す",
          panels.measure_text("三文字", font_size=8, padding=[1, 2, 3, 4]) == (24.0, 16.0)
          and CoreLabel.asked[-1][1].get("padding") == [1, 2, 3, 4], CoreLabel.asked[-1])
    check("measure_text も空の文は 0", panels.measure_text("") == (0.0, 0.0) and panels.measure_text(None) == (0.0, 0.0))

    print("[区切りの線と枠]")
    flat, tall = kit.rule(), kit.rule(upright=True)
    check("既定は横", flat.size_hint_y is None and flat.made_with["height"] == 1, flat.made_with)
    check("upright は縦", tall.size_hint_x is None and tall.made_with["width"] == 1, tall.made_with)
    del DRAWN[:]
    chip = kit.chip("攻撃力", 90, 24)
    check("項目名の枠は地を敷いて字を真ん中に置く",
          ("color", panels.CHIP_FILL) in DRAWN and chip.halign == "center" and chip.size == (90, 24), DRAWN)

    print("[押せる箱]")
    box = panels.press_box(orientation="vertical")
    check("ButtonBehavior の入った BoxLayout",
          isinstance(box, ButtonBehavior) and type(box).__mro__[2].__name__ == "BoxLayout" and box.orientation == "vertical",
          type(box).__mro__)
    check("型は使い回す", type(panels.press_box()) is type(box))

    print("[絵]")
    real = items.shown_image
    items.shown_image = lambda path, write=None: {"old_key": "game/sword.png", "gone": None}.get(path, path)
    try:
        check("Kivy の探し先にある絵", panels.has_image("game/sword.png"))
        check("ファイルとして在る絵", panels.has_image(os.path.abspath(__file__)))
        check("見せる絵に直してから探す", panels.has_image("old_key"))
        check("無い絵・空・文字列でない値", not any(panels.has_image(path) for path in ("none.png", "", None, 3, "gone")))
        picture = panels.image("old_key", (64, 128))
        check("直した先の絵を、渡した大きさで置く",
              picture.source == "game/sword.png" and picture.size == (64, 128) and picture.size_hint == (None, None),
              picture.made_with)
        check("拡大は最近傍", picture.texture.mag_filter == "nearest")
        smooth = panels.image("old_key", nearest=False, tint=(1, 0, 0, 1))
        check("補間のままにもでき、色を掛けられる",
              smooth.texture.mag_filter == "linear" and smooth.color == (1, 0, 0, 1) and "size" not in smooth.made_with)
        check("引けない絵は None", panels.image("none.png") is None)
        full, bare = panels.item_box("old_key", "epic", (64, 64), "gold"), panels.item_box("none.png", None, (64, 64))
        check("レア度の地に絵を置く", full.painted == ("epic", "gold") and len(full.children) == 1, full.children)
        check("絵が引けなければ地だけ", bare.painted == (None, None) and not bare.children)
    finally:
        items.shown_image = real

    print("[品のマス]")
    size = ui.window_size
    try:
        for window, cell in (((1920.0, 1080.0), 64), ((1600.0, 1000.0), 64), ((1440.0, 1080.0), 48), ((0.0, 0.0), 64)):
            ui.window_size = lambda window=window: window
            check("{:.0f}×{:.0f} は {}px".format(window[0], window[1], cell), panels.cell_px() == cell, panels.cell_px())
    finally:
        ui.window_size = size
    del DRAWN[:]
    grid = panels.cell_grid(3, 2, 64, spill_from=2)
    lines = [row[1] for row in DRAWN if row[0] == "color" and row[1] != panels.CELL_FILL]
    check("列×段のマスを敷く", grid.size == (192, 128) and len(lines) == 6, (grid.size, len(lines)))
    check("ゲームのマスに無い列だけ枠が暗い", lines == [panels.CELL_LINE] * 4 + [panels.CELL_SPILL] * 2, lines)
    del DRAWN[:]
    panels.cell_grid(2, 1, 48)
    check("渡さなければ全部同じ枠", [row[1] for row in DRAWN if row[0] == "color"].count(panels.CELL_LINE) == 2, DRAWN)


class Mouse(object):
    """`kivy.core.window.Window` の代わり。載せた部品と見張りを覚える。"""
    width, height = 1000, 600

    def __init__(self):
        self.children, self.watchers = [], []

    def bind(self, mouse_pos):
        self.watchers.append(mouse_pos)

    def unbind(self, mouse_pos):
        self.watchers = [fn for fn in self.watchers if fn != mouse_pos]

    def add_widget(self, widget):
        widget.parent = self
        self.children.append(widget)

    def remove_widget(self, widget):
        widget.parent = None
        self.children.remove(widget)


class Spot(object):
    """画面の `(左, 下, 右, 上)` に在る品。"""
    parent = None

    def __init__(self, x, y, right, top):
        self.x, self.y, self.right, self.top = x, y, right, top

    def get_root_window(self):
        return self

    def collide_point(self, x, y):
        return self.x <= x <= self.right and self.y <= y <= self.top

    def to_window(self, x, y):
        return x, y


def run_hover():
    print("[品の横の詳細の箱]")
    check("右に、上端をそろえて置く", panels.beside((100, 200, 164, 400), (300, 150), (1000, 600)) == (164, 250))
    check("右にはみ出すなら左", panels.beside((800, 200, 864, 400), (300, 150), (1000, 600)) == (500, 250))
    check("下にはみ出すなら上へ、画面より大きければ左下", panels.beside((100, 0, 164, 64), (300, 150), (1000, 600)) == (164, 0)
          and panels.beside((10, 0, 20, 64), (2000, 900), (1000, 600)) == (0, 0))

    window = Mouse()
    sys.modules["kivy.core.window"] = types.ModuleType("kivy.core.window")
    sys.modules["kivy.core.window"].Window = window
    asked, errors, mover = [], [], types.SimpleNamespace(moving=False)

    def make(key, side=None):
        asked.append((key, side))
        if key == "broken":
            raise RuntimeError("boom")
        return None if key == "none" else Widget(size=(300, 150))
    hover = panels.HoverBox(make, mover=mover, on_error=errors.append)
    hover.watch()
    a, b = Spot(100, 200, 164, 400), Spot(200, 200, 264, 400)
    hover.add(a, "a", "shop")
    hover.add(b, "b")
    hover.add(Spot(300, 200, 364, 400), "none")
    hover.add(Spot(400, 200, 464, 400), "broken")
    move = window.watchers[0]
    move(window, (110, 210))
    move(window, (120, 220))
    check("乗っている間は1回だけ作り、登録した値を渡す", asked == [("a", "shop")] and len(window.children) == 1, asked)
    check("品の右に出す", window.children[0].pos == (164, 250), window.children[0].pos)
    first = window.children[0]
    first.height = 100
    first.bound[0]["size"]()
    check("大きさが決まったら置き直す", first.pos == (164, 300), first.pos)
    move(window, (210, 210))
    check("別の品へ移ったら入れ替える", len(window.children) == 1 and window.children[0] is not first)
    move(window, (310, 210))
    check("箱が無い品では出さない", window.children == [])
    move(window, (410, 210))
    check("例外は握って知らせる", window.children == [] and len(errors) == 1, errors)
    move(window, (110, 210))
    mover.moving = True
    move(window, (111, 210))
    check("運んでいる間は消す", window.children == [])
    mover.moving = False
    move(window, (110, 210))
    move(window, (5, 5))
    check("品の外へ出たら消す", window.children == [])
    move(window, (110, 210))
    hover.clear()
    move(window, (110, 210))
    check("描き直す前に箱と登録を消す", window.children == [] and hover.targets == [])
    hover.add(a, "a")
    move(window, (110, 210))
    hover.close()
    check("閉じたら見張りを外し、箱と登録を消す", window.watchers == [] and window.children == [] and hover.targets == [])

    class Detail(Widget):
        def update_content(self, widget):
            self.shown = (widget.item_instance, widget.name)
    check("ゲームにクラスが無ければ None", panels.item_detail(object()) is None)
    sys.modules[panels.ITEM_DETAIL[0]] = types.SimpleNamespace(**{panels.ITEM_DETAIL[1]: Detail})
    try:
        sword = types.SimpleNamespace(name="剣")
        check("箱には品の属性も読める代わりの部品を渡す", panels.item_detail(sword).shown == (sword, "剣"))
    finally:
        del sys.modules[panels.ITEM_DETAIL[0]]


def run_tip():
    print("[マウスを乗せたときの説明]")

    class Tip(Widget):
        parent, x, y = None, 0, 0
    sys.modules["kivy.uix.floatlayout"].FloatLayout = Tip
    window = Mouse()
    window.width, window.height = 1000, 600
    sys.modules["kivy.core.window"] = types.ModuleType("kivy.core.window")
    sys.modules["kivy.core.window"].Window = window
    modals = sys.modules["kivy.uix.modalview"] = types.ModuleType("kivy.uix.modalview")
    modals.ModalView = type("ModalView", (object,), {"parent": None})
    kit = panels.Kit(None)
    kit.font_name, kit.base = "font.ttf", 20.0

    class Cell(Spot):
        def to_widget(self, x, y):
            return x, y

    class View(object):
        """札を持ち、説明の文を自分の値から作る画面。"""

        def __init__(self, left, text):
            self.text, self.asked = text, 0
            self.cell = Cell(left, 0, left + 50, 50)
            panels.hover_tip(kit, self.cell, lambda: self.tell())

        def tell(self):
            self.asked += 1
            return self.text

    def shown():
        return [child.label.text for child in window.children]

    def state():
        return getattr(window, panels.TIP_ATTR)
    # 前の世代のローダが残した登録（部品への弱い参照と、画面を指す関数の組）
    old = View.__new__(View)
    old.cell = Cell(500, 0, 550, 50)
    gone = weakref.ref(old)
    setattr(window, panels.TIP_ATTR, {"targets": [(weakref.ref(old.cell), lambda view=old: view, "", 20.0)],
                                      "tip": None, "watch": lambda *_a: None, "current": None})
    del old
    one, two = View(100, "一つめ"), View(200, "二つめ")
    gc.collect()
    check("前の世代の登録は引き継がず、閉じた画面を手放す", gone() is None and len(state()["targets"]) == 2, state())
    move = window.watchers[-1]
    move(window, (110, 10))
    move(window, (111, 10))
    tip = window.children[0] if window.children else None
    check("乗っている間は出し、文は1回だけ作る", shown() == ["一つめ"] and one.asked == 1, (shown(), one.asked))
    check("渡した字体と大きさで書く", tip is not None and tip.label.font_name == "font.ttf"
          and tip.label.font_size == 20.0 * panels.META)
    move(window, (210, 10))
    check("別の部品へ移ったら文を替える", shown() == ["二つめ"], shown())
    panels.hover_tip(kit, two.cell, lambda: "差し替え")
    move(window, (211, 10))
    check("登録し直したら文を差し替え、登録は増えない", shown() == ["差し替え"] and len(state()["targets"]) == 2, shown())
    move(window, (5, 5))
    check("外れたら消す", window.children == [])
    frame = Cell(0, 0, 205, 50)             # スクロールの枠。札の左端だけが見えている
    frame.scroll_y = 1
    frame.parent, two.cell.parent = None, frame
    move(window, (210, 10))
    check("スクロールの枠の外に隠れた部分では出さない", window.children == [], shown())
    move(window, (203, 10))
    check("枠の中に見えている部分では出す", shown() == ["差し替え"], shown())
    two.cell.parent = None
    above = modals.ModalView()
    window.children = [above]
    move(window, (5, 5))
    move(window, (203, 10))
    check("上に別の画面が開いている部品では出さない", window.children == [above], window.children)
    two.cell.parent = above
    move(window, (203, 10))
    check("一番上の画面の中の部品では出す", len(window.children) == 2, window.children)
    move(window, (5, 5))
    window.children, two.cell.parent = [], None
    panels.hover_tip(kit, two.cell, lambda: "")
    move(window, (210, 10))
    check("文が空なら出さない", window.children == [])
    move(window, (110, 10))
    panels.hide_tip()
    refs = [weakref.ref(one), weakref.ref(one.cell)]
    del one
    gc.collect()
    check("文の関数が画面を指していても、閉じた画面は残らない", [ref() for ref in refs] == [None, None], refs)
    move(window, (110, 10))
    check("無くなった部品の登録は消える", window.children == [] and len(state()["targets"]) == 1, state())


run()
run_hover()
run_tip()
print("\n失敗 {} 件".format(len(failures)))
if failures:
    for name in failures:
        print("  - " + name)
    raise SystemExit(1)
print("すべて通った")
