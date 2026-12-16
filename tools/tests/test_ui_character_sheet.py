# -*- coding: utf-8 -*-
"""121_ui_character_sheet をゲーム抜きで通す。

    python tools/tests/test_ui_character_sheet.py

偽の `scripts.hud.new_hud` / `InstanTaleHUD` / Kivy の Label と、
実測に合わせた偽のセーブ（エリア表・手配度・スキル・特性）を差し込んで、
次を確認する。

  寸法     … 枠が窓に対する割合（PANEL_*）どおりに置かれる
  不変     … 何度開いても同じ寸法（開くたびに当て直しても膨らまない）
  追従     … 窓の大きさが変わると枠も付いてくる（開いている間だけ）
  他欄     … 既定値が画面下の情報欄・本文に食い込まない
  不動     … 立ち絵（character_image_right）には触らない
  閉        … 閉じた（寸法 0）ときは何もしない
  一度      … 足す箱は開き直しても増えない
  重なり    … 箱同士が重ならない（レイアウト表の検算）
  枠線      … 足した箱にはゲームの add_border で線が引かれる
  書体      … 足した箱の書体・文字の大きさを隣から写している
  手配度    … ダンジョンは出さない／記録の無い土地は出さない／id 順／上限
  規模      … 生のエリア表が優先され、無ければ BGM のパスから読む
  不明      … 規模が読めない土地は伏せない（ダンジョンと確定したものだけ落とす）
  詰め      … 見出しの次の行から始まり、行頭を下げない（2件目以降が入る）
  揃え      … こちらが書く箱は左上詰め・余白は手本と同じ
  スキル    … 辞書・配列・オブジェクトのどれでも名前が出る
  特性      … ゲームが空のまま置いている箱に入る（元は中央寄せ・広い余白）
  別人      … 人物欄に出ている名前が別人なら、その相手の値を出す
  窓口      … ローダの窓口 sheet_text の項目をスキル名の後ろに並べ、説明の窓にも件を足す

ゲーム側の作り（`212_probe_character_sheet` で採寸。
窓 1920x1000）: 枠 810x497 `pos_hint {center_x:0.37, center_y:0.68}`、
`character_sheet_empty` は毎回 `text=''`、`player.skills` は `{名前: {...}}`、
`player.traits` は `[{'name':...}]`、`player.area_history` は
`{エリアid: {'lawfulness': 10, ...}}`。
"""
import importlib.util
import io
import json
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)


def find_mod(suffix):
    """mod を **番号を除いた名前** で探す（番号は振り直されることがある）。"""
    matches = sorted(name for name in os.listdir(MODS_DIR)
                     if name.endswith(suffix)
                     and os.path.isfile(os.path.join(MODS_DIR, name, "mod.json")))
    if not matches:
        raise SystemExit("cannot find *{} in {}".format(suffix, MODS_DIR))
    if len(matches) > 1:
        raise SystemExit("ambiguous: {} in {}".format(matches, MODS_DIR))
    folder = os.path.join(MODS_DIR, matches[0])
    with io.open(os.path.join(folder, "mod.json"), encoding="utf-8") as fh:
        entry = json.load(fh)["entry"]
    return os.path.join(folder, entry)


MOD = find_mod("_ui_character_sheet")

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def close(a, b, tol=0.51):
    return abs(a - b) <= tol


# ---------------------------------------------------------------- 実測値
SHEET_W, SHEET_H = 810.0, 497.0
FONT_SIZE = 23
FONT_NAME = "Assets/fonts/game.ttf"


WIN_WIDTH, WIN_HEIGHT = 1920.0, 1000.0

#: 画面下の情報欄の上端（実測。ここから下は既存の UI）。
BOTTOM_STRIP_TOP = 0.69

#: 立ち絵の見えている左端の目安（実測。ここから右は立ち絵）。
PORTRAIT_LEFT = 0.70


# ---------------------------------------------------------------- 偽 Kivy
class FakeWindow(object):
    """結んだ手を (事象名, 手) で持つ。`resize` は Kivy と同じく
    `on_resize` へ (窓, 幅, 高さ)、`size` へ (窓, (幅, 高さ)) を配る。"""
    width, height = WIN_WIDTH, WIN_HEIGHT
    bound = []

    @classmethod
    def bind(cls, **kwargs):
        cls.bound += list(kwargs.items())

    @classmethod
    def unbind(cls, **kwargs):
        for item in kwargs.items():
            if item in cls.bound:
                cls.bound.remove(item)

    @classmethod
    def resize(cls, width, height):
        cls.width, cls.height = float(width), float(height)
        for name, handler in list(cls.bound):
            if name == "on_resize":
                handler(cls, cls.width, cls.height)
            elif name == "size":
                handler(cls, (cls.width, cls.height))


class FakeLabel(object):
    """Label のうち、この mod が触るところだけ。"""

    def __init__(self, text="", halign="left", valign="top", markup=False):
        self.text = text
        self.halign, self.valign, self.markup = halign, valign, markup
        self.size_hint = (1, 1)
        self.pos_hint = {}
        self.size = (0, 0)
        self.text_size = (None, None)
        self.font_name = None
        self.font_size = 15
        self.color = None
        self.padding = [0, 0, 0, 0]
        self.line_height = 1.0
        self.max_lines = 0
        self.shorten = False
        self.parent = None
        self.bound = []
        self.bordered = False

    def bind(self, **kwargs):
        self.bound += sorted(kwargs)


class FakeLayout(FakeLabel):
    """人物欄の入れ物。開閉は size と opacity の入れ替え（実測）。"""

    def __init__(self):
        FakeLabel.__init__(self)
        self.size = (0.0, 0.0)
        self.opacity = 0
        self.children = []

    def add_widget(self, widget, index=0):
        self.children.insert(index, widget)
        widget.parent = self

    def open(self):
        """ゲーム自身が開くときにやること（毎回この寸法を入れ直す）。"""
        self.size = (SHEET_W, SHEET_H)
        self.pos_hint = {"center_x": 0.37, "center_y": 0.68}
        self.opacity = 1

    def close(self):
        self.size = (0, 0)
        self.opacity = 0


class FakeButton(object):
    """`ui.make_icon_button` が作る Button の代わり。押下は `press()` で起こす。"""

    def __init__(self, text="", size_hint=None, size=None, pos_hint=None):
        self.text = text
        self.size_hint = size_hint
        self.size = size or (0.0, 0.0)
        self.width, self.height = self.size
        self.pos = (0.0, 0.0)
        self.pos_hint = dict(pos_hint or {})
        self.parent = None
        self.opacity = 1.0
        self.disabled = False
        self.font_size = 0
        self.released = []

    def bind(self, **kwargs):
        for event, callback in kwargs.items():
            if event == "on_release":
                self.released.append(callback)

    def press(self):
        for callback in list(self.released):
            callback(self)


def install_fake_kivy():
    kivy = types.ModuleType("kivy")
    uix = types.ModuleType("kivy.uix")
    label_mod = types.ModuleType("kivy.uix.label")
    label_mod.Label = FakeLabel
    button_mod = types.ModuleType("kivy.uix.button")
    button_mod.Button = FakeButton
    sys.modules["kivy.uix.button"] = button_mod
    core = types.ModuleType("kivy.core")
    window_mod = types.ModuleType("kivy.core.window")
    window_mod.Window = FakeWindow
    sys.modules.setdefault("kivy", kivy)
    sys.modules.setdefault("kivy.uix", uix)
    sys.modules.setdefault("kivy.core", core)
    sys.modules["kivy.uix.label"] = label_mod
    sys.modules["kivy.core.window"] = window_mod


# ---------------------------------------------------------------- 偽ゲーム
class FakeArea(object):
    def __init__(self, area_id, name, bgm=""):
        self.id = area_id
        self.name = name
        self.bgm = bgm
        self.nodes = {}


class FakeCharacter(object):
    def __init__(self, name, skills=None, traits=None, history=None):
        self.name = name
        self.skills = skills if skills is not None else {}
        self.traits = traits if traits is not None else []
        self.area_history = history if history is not None else {}


class FakeWorld(object):
    def __init__(self, areas, characters):
        self.areas = areas
        self.characters = characters


class FakeHUD(object):
    """人物欄を持つ HUD。名前は実測で確定したもの。"""

    def __init__(self):
        self.character_sheet_layout = FakeLayout()
        self.character_sheet_name = FakeLabel("エリス")
        self.character_sheet_basic_info = FakeLabel("31歳, 女, 60レベル")
        self.character_sheet_background = FakeLabel("出自:\n...")
        self.character_sheet_health_condition = FakeLabel("健康状態:\n特に問題はない。")
        self.character_sheet_attributes = FakeLabel("筋力: 30\n")
        self.character_sheet_empty = FakeLabel("")
        self.character_sheet_empty.halign = "left"
        self.character_sheet_empty.valign = "middle"      # 実測（中央寄せ）
        self.character_sheet_empty.padding = [46, 11, 46, 11]   # 実測（広い余白）
        self.character_image_right = FakeLabel("")
        self.character_image_right.pos_hint = {"center_x": 0.81, "center_y": 0.65}
        self.character_image_right.size = (1920.0, 763.0)
        self.visible_character_sheet_data = {"name": "エリス"}
        # 手本の見た目（足した箱が写す相手）
        self.character_sheet_health_condition.font_name = FONT_NAME
        self.character_sheet_health_condition.font_size = FONT_SIZE
        self.character_sheet_health_condition.color = [1, 1, 1, 1]
        self.character_sheet_health_condition.padding = [11, 11, 11, 11]

    def toggle_character_sheet_visibility(self, *args):
        layout = self.character_sheet_layout
        if layout.opacity:
            layout.close()
        else:
            layout.open()


class FakeApp(object):
    def __init__(self, world, player, world_dict=None):
        self.world = world
        self.player = player
        if world_dict is not None:
            self.world_dict = world_dict


class FakeCtx(object):
    #: 控えの置き場（本番は配布フォルダ直下の `state/`）。
    STATE_DIR = os.path.normpath(
        os.path.join(HERE, os.pardir, os.pardir, "out", "test", "state"))

    #: 本物の ctx.mod_name と同じく MOD のフォルダ名（窓口 `hud` に名乗る持ち主名）。
    mod_name = os.path.basename(os.path.dirname(MOD))

    def __init__(self):
        self.hooks = {}
        self.messages = []
        self.errors = []
        self.state_dir = self.STATE_DIR

    # 読み書きは本物を借りる（評判 MOD の控えを実ファイルで扱う経路の検査のため）。
    def read_json(self, path, default=None):
        import instantale_modloader as ml
        return ml.read_json(path, default, report=self.log_exc)

    def write_json(self, path, data):
        import instantale_modloader as ml
        return ml.write_json(path, data, report=self.log_exc)

    def wrap(self, target, **kwargs):
        def decorate(fn):
            self.hooks[target] = fn
            return fn
        return decorate

    def log(self, message, level="INFO"):
        self.messages.append(message)

    def log_exc(self, message):
        self.errors.append(message)


def load_mod(name="character_sheet_mod"):
    """本番と同じ形（**パッケージとして**）読み込む（`from . import sheet`）。"""
    spec = importlib.util.spec_from_file_location(
        name, MOD, submodule_search_locations=[os.path.dirname(MOD)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


def install(mod, ctx, hud, app):
    """`apply()` を呼び、ゲームの `toggle` を包んだものを返す。"""
    borders = []
    new_hud = types.ModuleType("scripts.hud.new_hud")
    new_hud.add_border = lambda widget: (borders.append(widget),
                                         setattr(widget, "bordered", True))
    sys.modules["scripts.hud.new_hud"] = new_hud

    import instantale_modloader.ui as ui_mod
    ui_mod.find_app = lambda: app

    # 人物欄の開け閉めはローダの窓口 `hud` の SHEET が包む。偽の ctx は世代を持たないので、
    # 前の install の包みを済んだものと見て立て直さないよう、窓口の控えを空にしてから当てる。
    from instantale_modloader import hud as hud_window
    hud_window.reset()
    mod.apply(ctx)
    check("窓口 hud の SHEET に登録する",
          FakeCtx.mod_name in hud_window.owners(hud_window.SHEET),
          hud_window.owners(hud_window.SHEET))
    hook = ctx.hooks[
        "scripts.hud.new_hud:InstanTaleHUD.toggle_character_sheet_visibility"]

    def toggle():
        hook(FakeHUD.toggle_character_sheet_visibility, hud)

    return toggle, borders


# ---------------------------------------------------------------- 題材
def sample_world():
    """実測の形に合わせたエリア表。roads / dungeons を混ぜてある。"""
    areas = {
        "0": FakeArea("0", "始まりの泥濘",
                      "Assets/sounds/musics/village/desolate/a.mp3"),
        "1": FakeArea("1", "鉄錆の砦",
                      "Assets/sounds/musics/village/eerie/b.mp3"),
        "2": FakeArea("2", "灰の交易都市", ""),          # bgm が空（実測）
        "9": FakeArea("9", "霧の湿地帯",
                      "Assets/sounds/musics/dungeons/eerie/c.mp3"),
        "12": FakeArea("12", "泥濘の通り", ""),           # 生の表でのみ dungeon
        "30": FakeArea("30", "訪れていない土地", ""),      # 記録が無い
    }
    history = {
        "0": {"residency": {}, "achievements": [], "lawfulness": 10},
        "1": {"residency": {}, "achievements": [], "lawfulness": 10},
        "2": {"residency": {}, "achievements": [], "lawfulness": -10},
        "9": {"lawfulness": 3},
        "12": {"lawfulness": 7},
    }
    raw = {"areas": {"0": {"size": "village", "name": "始まりの泥濘"},
                     "1": {"size": "village", "name": "鉄錆の砦"},
                     "2": {"size": "city", "name": "灰の交易都市"},
                     "9": {"size": "dungeon", "name": "霧の湿地帯"},
                     "12": {"size": "dungeon", "name": "泥濘の通り"},
                     "30": {"size": "town", "name": "訪れていない土地"}},
           "index": 3}
    player = FakeCharacter(
        "エリス",
        skills={"地響きの断罪": {"name": "地響きの断罪", "max_uses": 3}},
        traits=[{"name": "不屈の闘志", "severity": 5}],
        history=history)
    world = FakeWorld(areas, {"player": player})
    return FakeApp(world, player, raw), player


def run():
    install_fake_kivy()
    mod = load_mod()
    sheet = sys.modules["character_sheet_mod.sheet"] \
        if "character_sheet_mod.sheet" in sys.modules else None
    if sheet is None:
        from importlib import import_module
        sheet = import_module("character_sheet_mod.sheet")

    print("[枠] 広げても立ち絵は動かない")
    ctx, hud = FakeCtx(), FakeHUD()
    app, player = sample_world()
    toggle, borders = install(mod, ctx, hud, app)
    check("apply() の中では窓に結ばない（boot のスレッドの上）", FakeWindow.bound == [],
          FakeWindow.bound)
    portrait = (tuple(hud.character_image_right.pos_hint.items()),
                hud.character_image_right.size)
    toggle()                                   # 開く
    layout = hud.character_sheet_layout
    def expected(window_width, window_height):
        return ((mod.PANEL_RIGHT - mod.PANEL_LEFT) * window_width,
                (mod.PANEL_BOTTOM - mod.PANEL_TOP) * window_height)

    want = expected(WIN_WIDTH, WIN_HEIGHT)
    check("幅が窓の割合どおり", close(layout.size[0], want[0]), (layout.size, want))
    check("高さが窓の割合どおり", close(layout.size[1], want[1]), (layout.size, want))
    check("中心を置き直している",
          close(layout.pos_hint["center_x"], (mod.PANEL_LEFT + mod.PANEL_RIGHT) / 2)
          and close(layout.pos_hint["center_y"],
                    1 - (mod.PANEL_TOP + mod.PANEL_BOTTOM) / 2, 0.001),
          layout.pos_hint)
    check("立ち絵に触っていない",
          (tuple(hud.character_image_right.pos_hint.items()),
           hud.character_image_right.size) == portrait)

    print("\n[他欄] 既定値が既存の UI に食い込まない")
    check("画面下の情報欄に被らない", mod.PANEL_BOTTOM <= BOTTOM_STRIP_TOP,
          mod.PANEL_BOTTOM)
    check("立ち絵に被らない", mod.PANEL_RIGHT <= PORTRAIT_LEFT, mod.PANEL_RIGHT)
    check("画面の中に収まる",
          0 <= mod.PANEL_LEFT < mod.PANEL_RIGHT <= 1
          and 0 <= mod.PANEL_TOP < mod.PANEL_BOTTOM <= 1)

    print("\n[追従] 窓の大きさが変わったら付いてくる")
    FakeWindow.resize(1280, 720)
    want = expected(1280, 720)
    check("リサイズで枠も変わる",
          close(layout.size[0], want[0]) and close(layout.size[1], want[1]),
          (layout.size, want))
    check("見張りは種類ごとに1つだけ（大きさ・マウス）",
          sorted(name for name, _fn in FakeWindow.bound) == ["mouse_pos", "on_resize"], FakeWindow.bound)
    toggle()                                   # 閉じる
    FakeWindow.resize(1600, 900)
    check("閉じている間は触らない", layout.size == (0, 0), layout.size)
    toggle()                                   # 開き直す
    want = expected(1600, 900)
    check("開き直すと今の窓に合う",
          close(layout.size[0], want[0]) and close(layout.size[1], want[1]),
          (layout.size, want))
    FakeWindow.resize(WIN_WIDTH, WIN_HEIGHT)

    print("\n[繰り返し] 開き直しても膨らまない")
    for _round in range(5):
        toggle()                               # 閉じる
        toggle()                               # 開く
    want = expected(WIN_WIDTH, WIN_HEIGHT)
    check("寸法が変わらない",
          close(layout.size[0], want[0]) and close(layout.size[1], want[1]),
          layout.size)
    check("足した箱は増えない（ボタン込み）",
          len(layout.children) == len(sheet.ADDED) + 1,
          len(layout.children))
    check("枠線は一度だけ引く", len(borders) == len(sheet.ADDED), len(borders))

    print("\n[閉] 閉じたときは何もしない")
    toggle()                                   # 閉じる
    check("寸法は 0 のまま", layout.size == (0, 0), layout.size)
    check("握り潰した例外が無い", not ctx.errors, "\n".join(ctx.errors[:2]))
    toggle()                                   # 開き直す

    print("\n[中身] 手配度・スキル・特性")
    wanted = [box for box in layout.children if "手配度" in box.text]
    skills = [box for box in layout.children if box.text.startswith("スキル")]
    check("手配度の箱が在る", len(wanted) == 1, [b.text for b in layout.children])
    check("スキルの箱が在る", len(skills) == 1, [b.text for b in layout.children])
    text = wanted[0].text if wanted else ""
    check("ダンジョンを出さない", "霧の湿地帯" not in text and "泥濘の通り" not in text, text)
    check("非ダンジョンを出す",
          "始まりの泥濘：10" in text and "灰の交易都市：-10" in text, text)
    check("記録の無い土地を出さない", "訪れていない土地" not in text, text)
    check("id 順に並ぶ", text.index("始まりの泥濘") < text.index("鉄錆の砦")
          < text.index("灰の交易都市"), text)
    check("スキル名が出る", "地響きの断罪" in (skills[0].text if skills else ""),
          skills[0].text if skills else "")
    check("特性はゲームの空き箱に入る",
          "特性" in hud.character_sheet_empty.text
          and "不屈の闘志" in hud.character_sheet_empty.text,
          hud.character_sheet_empty.text)

    print("\n[詰め] 見出しの次の行から始まり、行頭を下げない")
    for box, label in ((wanted[0], "手配度"), (skills[0], "スキル"),
                       (hud.character_sheet_empty, "特性")):
        lines = box.text.splitlines()
        check("{}: 見出しの直後から始まる".format(label),
              len(lines) > 1 and lines[1].strip() != "", lines)
        check("{}: 行頭を下げない".format(label),
              all(line == line.lstrip() for line in lines), lines)
    check("スキルが2件でも入る",
          sheet.list_text(sheet.SKILLS_HEADING, ["A", "B"]).count("\n") == 2)

    print("\n[揃え] こちらが書く箱は左上詰め")
    for box, label in ((wanted[0], "手配度"), (skills[0], "スキル"),
                       (hud.character_sheet_empty, "特性")):
        check("{}: 左上詰め".format(label),
              box.halign == "left" and box.valign == "top",
              (box.halign, box.valign))
        check("{}: 余白は手本と同じ".format(label),
              box.padding == hud.character_sheet_health_condition.padding,
              box.padding)

    print("\n[書体] 足した箱は隣から写す")
    for box in layout.children:
        if isinstance(box, FakeButton):
            continue      # 引き直しボタンは絵柄だけ（文字が無いので書体も写さない）
        check("書体を写している ({})".format(box.text.splitlines()[0] if box.text else "?"),
              box.font_name == FONT_NAME and box.font_size == FONT_SIZE,
              (box.font_name, box.font_size))
        check("折り返しを寸法に束ねている", "size" in box.bound, box.bound)

    print("\n[規模] 生の表が無ければ BGM から読む")
    app2 = FakeApp(app.world, player)          # world_dict を持たないビルド
    ctx2, hud2 = FakeCtx(), FakeHUD()
    toggle2, _borders = install(mod, ctx2, hud2, app2)
    toggle2()
    check("注入し直しても見張りは種類ごとに1つだけ",
          sorted(name for name, _fn in FakeWindow.bound) == ["mouse_pos", "on_resize"], FakeWindow.bound)
    text2 = "".join(box.text for box in hud2.character_sheet_layout.children
                    if "手配度" in box.text)
    check("BGM が dungeons の土地を落とす", "霧の湿地帯" not in text2, text2)
    check("BGM が village の土地を出す", "始まりの泥濘" in text2, text2)
    check("規模の読めない土地は伏せない", "灰の交易都市" in text2, text2)

    print("\n[別人] 人物欄に別の相手が出ているとき")
    other = FakeCharacter("カイル", skills={"影抜き": {"name": "影抜き"}},
                          traits=[{"name": "臆病"}],
                          history={"0": {"lawfulness": -3}})
    app.world.characters["71"] = other
    hud.visible_character_sheet_data = {"name": "カイル"}
    toggle()                                   # 閉じる
    toggle()                                   # 開き直す
    text3 = "".join(box.text for box in layout.children if "手配度" in box.text)
    skills3 = "".join(box.text for box in layout.children
                      if box.text.startswith("スキル"))
    check("その相手の手配度を出す", "始まりの泥濘：-3" in text3, text3)
    check("その相手のスキルを出す", "影抜き" in skills3, skills3)
    hud.visible_character_sheet_data = {"name": "名簿に居ない人"}   # ロード直後は名簿がほぼ空
    toggle()
    toggle()
    skills4 = "".join(box.text for box in layout.children if box.text.startswith("スキル"))
    check("名前が引けない相手の欄にプレイヤーのスキルを描かない（地響きの断罪はプレイヤーのもの）",
          "地響きの断罪" not in skills4, skills4)
    hud.visible_character_sheet_data = {"name": "カイル"}

    print("\n[窓口] ほかの MOD がスキルの箱に足す項目（sheet_text）")
    from instantale_modloader import sheet_text

    class WindowCtx(object):
        def superseded(self):
            return False

    sheet_text.reset()
    asked = []

    def fist_entry(a, character):
        asked.append(character)
        if character is not player:
            return None
        return {"line": "格闘 ★1(21/60)",
                "detail": {"name": "格闘の熟練 ★1", "effects": ["素手の攻撃 +33"], "text": "説明"}}

    sheet_text.on("353_unarmed_combat", WindowCtx(), fist_entry)
    hud.visible_character_sheet_data = {"name": "エリス"}
    toggle()
    toggle()
    skills5 = "".join(box.text for box in layout.children if box.text.startswith("スキル"))
    check("項目の行はスキル名の後ろに並ぶ",
          skills5.splitlines() == ["スキル:", "地響きの断罪", "格闘 ★1(21/60)"], skills5)
    check("窓口には人物欄に出ている人物を渡す", asked and asked[-1] is player, asked)
    hud.visible_character_sheet_data = {"name": "カイル"}
    toggle()
    toggle()
    skills6 = "".join(box.text for box in layout.children if box.text.startswith("スキル"))
    check("項目を返さない相手の箱は元のまま", skills6 == "スキル:\n影抜き", skills6)
    nobody = FakeCharacter("ノーラ")
    app.world.characters["72"] = nobody
    sheet_text.on("353_unarmed_combat", WindowCtx(), lambda a, c: {"line": "格闘 ★0(0/20)"})
    hud.visible_character_sheet_data = {"name": "ノーラ"}
    toggle()
    toggle()
    skills7 = "".join(box.text for box in layout.children if box.text.startswith("スキル"))
    check("スキルが無くても項目があれば見出しと行を出す", skills7 == "スキル:\n格闘 ★0(0/20)", skills7)

    def broken(a, c):
        raise RuntimeError("壊れた")

    sheet_text.on("353_unarmed_combat", WindowCtx(), broken)
    toggle()
    toggle()
    skills8 = "".join(box.text for box in layout.children if box.text.startswith("スキル"))
    check("項目の関数が投げてもスキルの箱は塗る（空のまま）", skills8 == "" and not ctx.errors,
          (skills8, ctx.errors[:2]))
    rows = [{"owner": "a", "line": "格闘 ★1(21/60)",
             "detail": {"name": "格闘の熟練 ★1", "effects": [{"text": "素手の攻撃 +33"}], "text": "説明"}},
            {"owner": "b", "line": "剣 ★2", "detail": None}, {"owner": "c", "line": ""}]
    check("window_lines は行のある項目の行", sheet.window_lines(rows) == ["格闘 ★1(21/60)", "剣 ★2"])
    check("window_details は説明のある項目だけを skill_details と同じ形で",
          sheet.window_details(rows) == [{"name": "格闘の熟練 ★1", "effects": [{"text": "素手の攻撃 +33"}],
                                          "text": "説明"}])
    check("説明の窓の文は名前・効果（点つき）・文の順",
          sheet.detail_pieces(sheet.window_details(rows), {"always"})
          == [("格闘の熟練 ★1", "name"), ("\n・素手の攻撃 +33", "effect"), ("\n説明", "text")],
          sheet.detail_pieces(sheet.window_details(rows), {"always"}))
    sheet_text.reset()
    hud.visible_character_sheet_data = {"name": "カイル"}

    print("\n[二つ名] 評判 MOD の控えがあればレベル行に続けて出す")
    from instantale_modloader.state import playthrough_key, world_filename, world_key
    info = hud.character_sheet_basic_info
    plain = info.text
    # 評判 MOD の控えは周回（世界×主人公）ごと。世界名を読める形にして、
    # 世界名だけの鍵と周回の鍵が別のファイルになるようにする。
    # MOD が見ている app は `[規模]` の節で入れ替わっている（`ui.find_app`）ので、そちらへ足す。
    import instantale_modloader.ui as ui_mod
    app = ui_mod.find_app()
    app.world_dict = dict(getattr(app, "world_dict", None) or {},
                          world_data={"world_name": "人物欄の検査世界"})
    epi_path = os.path.join(FakeCtx.STATE_DIR, sheet.REPUTATION_DIRNAME,
                            world_filename(playthrough_key(app)))
    world_only_path = os.path.join(FakeCtx.STATE_DIR, sheet.REPUTATION_DIRNAME,
                                   world_filename(world_key(app)))
    check("控えの鍵は世界名×主人公の名",
          playthrough_key(app) != world_key(app) and "エリス" in playthrough_key(app),
          playthrough_key(app))
    os.makedirs(os.path.dirname(epi_path), exist_ok=True)
    with io.open(world_only_path, "w", encoding="utf-8") as fh:
        json.dump({"areas": {}, "epithet": {"epithet": "前の主人公の名"}}, fh,
                  ensure_ascii=False)
    toggle()                                   # 閉じる
    toggle()                                   # 開き直す
    check("世界名だけの控えは読まない（移すのは評判 MOD）", info.text == plain, info.text)
    os.remove(world_only_path)
    with io.open(epi_path, "w", encoding="utf-8") as fh:
        json.dump({"areas": {}, "epithet": {"epithet": "灰の街の盾"}}, fh,
                  ensure_ascii=False)
    hud.visible_character_sheet_data = {"name": "エリス"}   # プレイヤーに戻す
    toggle()                                   # 閉じる
    toggle()                                   # 開き直す
    check("控えがあればレベル行の続きに出る",
          info.text == plain + "　「灰の街の盾」", info.text)
    check("レベル行は寸法に束ねてある（中央寄りにならない土台）",
          "size" in info.bound, info.bound)
    toggle()
    toggle()
    check("開き直しても二重にならない",
          info.text == plain + "　「灰の街の盾」", info.text)
    hud.visible_character_sheet_data = {"name": "カイル"}   # 別人の欄
    toggle()
    toggle()
    check("別人の人物欄には出さない（素の行に戻る）", info.text == plain,
          info.text)
    hud.visible_character_sheet_data = {"name": "エリス"}
    toggle()
    toggle()
    os.remove(epi_path)
    toggle()
    toggle()
    check("控えが消えれば素の行に戻る", info.text == plain, info.text)
    check("控えを読む経路で例外を出していない", not ctx.errors, ctx.errors[:2])
    check("形を決めつけずに読む",
          sheet.reputation_epithet({"epithet": {"epithet": " 影 "}}) == "影"
          and sheet.reputation_epithet({"epithet": "文字列"}) == ""
          and sheet.reputation_epithet(None) == ""
          and sheet.reputation_epithet({}) == "")
    check("名声が線に届いていなければ控えに名があっても出さない",
          sheet.reputation_epithet({"epithet": {"epithet": "鼠捕り"},
                                    "fame": {"eligible": False}}) == ""
          and sheet.reputation_epithet({"epithet": {"epithet": "竜追い"},
                                        "fame": {"eligible": True}}) == "竜追い")
    check("名声の控えが無い（評判 MOD の版5まで）なら名をそのまま出す",
          sheet.reputation_epithet({"epithet": {"epithet": "竜追い"}}) == "竜追い")
    check("二つ名が空なら文も空",
          sheet.epithet_text("") == "" and sheet.epithet_text(None) == ""
          and sheet.epithet_text("竜追い") == "「竜追い」")

    print("\n[マウスオーバーの説明] 特性とスキルの名前・効果・説明")
    traits_box = hud.character_sheet_empty
    effects_path = os.path.join(FakeCtx.STATE_DIR, sheet.TRAIT_EFFECTS_DIRNAME,
                                world_filename(playthrough_key(app)))
    os.makedirs(os.path.dirname(effects_path), exist_ok=True)
    ctx.write_json(effects_path, {"display": [{"name": "不屈の闘志", "text": "体力半分以下で耐久+2"}]})
    toggle()
    toggle()
    check("特質の効果の控えがあっても箱は名前だけ",
          "不屈の闘志" in traits_box.text and "耐久+2" not in traits_box.text, traits_box.text)
    os.remove(effects_path)
    always = {"text": "判断+2", "condition": "always"}
    check("効果の控えを形を決めつけずに読む（文字列だけ・つないだ1文は条件なし）",
          sheet.trait_effect_texts({"display": [{"name": " 勘 ", "text": "判断+2"},
                                                {"name": "癖", "text": ""}, "壊れ"]}) == {"勘": [always]}
          and sheet.trait_effect_texts({"display": [{"name": "勘", "effects": ["判断+2"]}]}) == {"勘": [always]}
          and sheet.trait_effect_texts(None) == {} and sheet.trait_effect_texts({"display": "x"}) == {})
    battle = {"text": "戦闘中器用+1", "condition": "battle"}
    check("効果ごとの並びを条件ごと読む",
          sheet.trait_effect_texts({"display": [{"name": "勘", "text": "判断+2・戦闘中器用+1",
                                                 "effects": [always, battle]}]}) == {"勘": [always, battle]})
    traits = [{"name": "勘", "description": "罠に気づく。"}, {"name": "癖", "description": ""}, {"x": 1}]
    check("特性の説明: 効果は控えのあるものだけ",
          sheet.trait_details(traits, {"勘": [always, battle]}) == [
              {"name": "勘", "effects": [always, battle], "text": "罠に気づく。"},
              {"name": "癖", "effects": [], "text": ""}])
    skills = {"斬撃": {"name": "斬撃", "description": "斬る。", "max_uses": 4, "current_uses": 2,
                       "element": "物理"}}
    skill_rows = sheet.skill_details(skills)
    check("スキルの説明: 残りの使用回数と属性",
          skill_rows[0]["effects"][0]["text"] == "使用回数 2/4・属性 物理" and skill_rows[0]["text"] == "斬る。",
          skill_rows)
    check("スキルの説明: 英語の属性は日本語にする",
          sheet.skill_details({"x": {"name": "x", "element": "physical"}})[0]["effects"][0]["text"] == "属性 物理")
    pieces = sheet.detail_pieces(sheet.trait_details(traits, {"勘": [always, battle]}), {"always"})
    check("説明の文: 1件ごとに空行で区切り、いまの場面に無い効果は灰色",
          pieces == [("勘", "name"), ("\n・判断+2", "effect"), ("\n・戦闘中器用+1", "inactive"),
                     ("\n罠に気づく。", "text"), ("\n\n", None), ("癖", "name")], pieces)
    check("説明の文: 場面に当てはまれば色を付ける",
          ("\n・戦闘中器用+1", "effect") in sheet.detail_pieces(
              sheet.trait_details(traits, {"勘": [battle]}), {"always", "battle"}))
    check("説明の文: スキルの欄は行頭の印を付けない",
          sheet.detail_pieces(skill_rows, {"always"})[1] == ("\n使用回数 2/4・属性 物理", "effect"))
    check("説明の窓: マウスの右下、はみ出せば左・上へ",
          sheet.detail_pos((100, 500), (300, 200), (1920, 1000), 16) == (116, 284)
          and sheet.detail_pos((1800, 100), (300, 200), (1920, 1000), 16) == (1484, 116))
    check("特性の効果の経路で例外を出していない", not ctx.errors, ctx.errors[:2])

    print("\n[健康状態] 部位と段階を日本語で並べ、下がった能力値は説明の窓に出す")
    health = hud.character_sheet_health_condition
    fine = "健康状態:\n特に問題はない。"
    check("怪我が無ければゲームの文のまま", health.text == fine, health.text)
    intact = {"injury": 0, "stage": "intact", "state": "", "description": ""}
    player.body_parts = {part: dict(intact) for part in ("head", "body", "arms", "legs", "organs", "sanity")}
    player.body_parts["body"].update({"injury": 12, "stage": "hurt"})
    player.body_parts["arms"].update({"injury": 35, "stage": "damaged"})
    player.original_ability_scores = {"strength": 30, "dexterity": 30, "constitution": 30,
                                      "intelligence": 16, "wisdom": 22, "charisma": 30}
    player.ability_scores = dict(player.original_ability_scores, strength=28, dexterity=26, constitution=28)
    health.text = "健康状態:\nbody: hurt, arms: damaged, "       # ゲームが開くたびに書く文
    toggle()
    toggle()
    check("部位ごとに1行、日本語で書く", health.text == "健康状態:\n胴体: 軽傷\n腕: 重傷", health.text)
    toggle()
    toggle()
    check("開き直しても同じ", health.text == "健康状態:\n胴体: 軽傷\n腕: 重傷", health.text)
    player.body_parts["body"].update({"injury": 0, "stage": "intact"})
    player.body_parts["arms"].update({"injury": 0, "stage": "intact"})
    toggle()
    toggle()
    check("治った後にこちらの行が残っていたらゲームの文へ戻す", health.text == fine, health.text)
    health.text = "Health:\nNo problem."
    toggle()
    toggle()
    check("怪我が無く、ゲームが書いた文ならそのまま", health.text == "Health:\nNo problem.", health.text)
    health.text = fine
    print("\n[バフと状態異常] 健康状態の箱の2行目に名前で並べる")
    from instantale_modloader import abilities, battle_effects, sheet_text
    utils = types.ModuleType("kivy.utils")
    utils.escape_markup = lambda text: text.replace("&", "&amp;").replace("[", "&bl;").replace("]", "&br;")
    sys.modules["kivy.utils"] = utils
    sys.modules.pop("instantale_modloader.panels", None)
    text_mod = types.ModuleType("kivy.core.text")

    class CoreLabel(object):
        """1字を 10px と数える。"""
        def __init__(self, **kwargs):
            pass

        def get_extents(self, text):
            return len(text) * 10, 20
    text_mod.Label = CoreLabel
    sys.modules["kivy.core.text"] = text_mod

    def plain(text):
        import re
        return re.sub(r"\[[^\]]*\]", "", text)

    sheet_text.on("134_test", ctx, lambda app, character: {
        "line": "怪力", "detail": {"name": "怪力", "effects": ["筋力 +3"], "text": "霊薬。"}}
        if character is player else None, section=sheet_text.STATUS)
    abilities.declare("134_test", lambda app, holder: {"strength": 4} if holder is player else None, label="怪力")
    abilities.declare("346_test", lambda app, holder: {"strength": -1, "wisdom": 2}, label="特性")
    player.status = {"敏捷低下": {"status_name": "敏捷低下", "description": "与えるダメージが減少", "duration": 2},
                     "防御の構え": {"status_name": "防御の構え", "description": "受けるダメージが減少", "duration": 1}}
    battle_effects.mark_boon(app, player, "防御の構え")
    toggle()
    toggle()
    check("怪我が無ければ1行目はゲームの文、2行目はバフ・良い状態異常・悪い状態異常の順",
          plain(health.text) == "健康状態:\n特に問題はない。\n怪力　防御の構え　敏捷低下", plain(health.text))
    check("悪いものだけ赤、色つきの文だけ markup にする",
          health.markup is True and health.text.count("[color=") == 3
          and health.text.index("敏捷低下") > health.text.rindex("[color=")
          and health.text.split("[color=")[1][:7] != health.text.split("[color=")[3][:7], health.text)
    player.body_parts["body"].update({"injury": 12, "stage": "hurt"})
    player.body_parts["arms"].update({"injury": 35, "stage": "damaged"})
    toggle()
    toggle()
    check("怪我は1行目にまとめる",
          plain(health.text) == "健康状態:\n胴体: 軽傷　腕: 重傷\n怪力　防御の構え　敏捷低下", plain(health.text))
    player.body_parts["body"].update({"injury": 0, "stage": "intact"})
    player.body_parts["arms"].update({"injury": 0, "stage": "intact"})
    player.status = {}
    sheet_text.off("134_test", sheet_text.STATUS)
    toggle()
    toggle()
    check("どちらも無くなればゲームの文と素の描き方へ戻す",
          health.text == fine and health.markup is False, (health.text, health.markup))
    shares = abilities.breakdown(app, player)
    found = sheet.ability_details(shares)
    check("能力値の内訳: 合計を名前に、出どころごとに1行、下がる分は赤",
          [(row["name"], [(e["text"], e["tone"]) for e in row["effects"]]) for row in found]
          == [("筋力 +3", [("怪力 +4", "effect"), ("特性 -1", "alert")]),
              ("判断 +2", [("特性 +2", "effect")])], found)
    for owner in ("134_test", "346_test"):
        abilities.forget(owner)
    check("補正が無ければ内訳は空", sheet.ability_details(abilities.breakdown(app, player)) == [])

    rows = sheet.status_rows([], {"毒": {"description": "毎ターンダメージ", "duration": 3}, "x": None,
                                  "強化": {"status_name": "筋力強化", "duration": 0}}, {"強化"})
    check("説明は文とあと何ターン。読めない項目は省く",
          [(row["name"], row["tone"], row["detail"]["text"]) for row in rows]
          == [("筋力強化", "boon", ""), ("毒", "alert", "毎ターンダメージ\nあと3ターン"), ("x", "alert", "")], rows)
    check("良いものは緑、悪いものは赤の名前にする",
          sheet.detail_pieces([row["detail"] for row in rows])[0] == ("筋力強化", "boon")
          and sheet.detail_pieces([rows[1]["detail"]])[0] == ("毒", "alert"))

    def fits(limit):
        return lambda text: len(text) <= limit
    many = [{"name": name, "tone": "alert", "detail": {}} for name in ("あああ", "いいい", "ううう", "えええ")]
    text = "".join(piece for piece, _key in sheet.health_pieces({}, many, fits(12)))
    check("入らない分は数で書き、その文も1行に入れる", text.split("\n")[2] == "あああ　いいい　ほか2つ", text)
    text = "".join(piece for piece, _key in sheet.health_pieces({}, many, fits(7)))
    check("1つも入らない幅では、1つ目を切って数と並べる", text.split("\n")[2] == "あ…　ほか3つ", text)
    text = "".join(piece for piece, _key in sheet.health_pieces({}, many[:1], fits(2)))
    check("1つだけで幅を超える名前も切る", text.split("\n")[2] == "あ…", text)
    check("切っても入らない幅なら1字は残す", sheet.fit_cells(["あああ", "い"], str, "　", fits(1)) == (["あ…"], 1))
    parts = {part: {"injury": 12, "stage": "hurt"} for part in ("head", "body", "arms", "legs")}
    text = "".join(piece for piece, _key in sheet.health_pieces(parts, many[:1], fits(18)))
    check("怪我も入らない分は数で書く", text.split("\n")[1:] == ["頭: 軽傷　胴体: 軽傷　ほか2か所", "あああ"], text)
    check("状態の表示の経路で例外を出していない", not ctx.errors, ctx.errors[:2])

    check("段階の言葉は部位の組で変える",
          [sheet.stage_name(part, "disabled") for part in ("arms", "legs", "head", "body", "organs", "sanity")]
          == ["麻痺", "麻痺", "重体", "重体", "重体", "衰弱"]
          and [sheet.stage_name(part, "lost") for part in ("arms", "head", "sanity")] == ["使用不能", "危篤", "錯乱"]
          and sheet.stage_name("sanity", "hurt") == "軽い不調" and sheet.stage_name("legs", "hurt") == "軽傷")
    hurt = {"injury": 12, "stage": "hurt"}
    names = ("head", "body", "arms", "legs", "organs", "sanity")
    check("3部位からは1行に複数並べて、見出しの下の2行に収める",
          sheet.health_text({part: dict(hurt) for part in names[:3]})
          == "健康状態:\n頭: 軽傷　胴体: 軽傷\n腕: 軽傷"
          and sheet.health_text({part: dict(hurt) for part in names[:4]})
          == "健康状態:\n頭: 軽傷　胴体: 軽傷\n腕: 軽傷　脚: 軽傷"
          and sheet.health_text({part: dict(hurt) for part in names})
          == "健康状態:\n頭: 軽傷　胴体: 軽傷　腕: 軽傷\n脚: 軽傷　内臓: 軽傷　精神: 軽い不調",
          sheet.health_text({part: dict(hurt) for part in names}))
    check("表に無い部位・段階はゲームの値のまま",
          sheet.health_text({"tail": {"injury": 5, "stage": "broken"}}) == "健康状態:\ntail: broken"
          and sheet.health_text({"arms": {"stage": "intact"}}) is None and sheet.health_text(None) is None
          and sheet.health_text({"arms": "壊れ"}) is None)
    base = {"strength": 30, "dexterity": 30, "constitution": 30, "intelligence": 16, "wisdom": 22, "charisma": 30}

    def body_of(**stages):
        parts = {part: dict(intact) for part in ("head", "body", "arms", "legs", "organs", "sanity")}
        for part, (injury, stage) in stages.items():
            parts[part].update({"injury": injury, "stage": stage})
        return parts

    def lines_of(rows):
        return [(row["name"], [(e["text"], e["condition"]) for e in row["effects"]], row["text"]) for row in rows]

    one = sheet.health_details(body_of(body=(12, "hurt")), base, dict(base, constitution=28))
    check("説明: 下がった能力値を元の値・今の値・倍率で書く",
          lines_of(one) == [("胴体　軽傷", [("耐久 30 → 28（×0.95）", "always"), ("体力の上限 ×0.97", "always")],
                             "怪我の重さ 12（30 で重傷）")], lines_of(one))
    # 実測（GAME.md §2.19.1）: 腕が重傷・脚が軽傷で器用 30 → 26 → 25、筋力 28。
    two = sheet.health_details(body_of(arms=(35, "damaged"), legs=(12, "hurt")), base,
                               dict(base, strength=28, dexterity=25))
    check("説明: 同じ能力値は部位の並びの順に掛け、1つごとに丸める",
          lines_of(two) == [
              ("腕　重傷", [("筋力 30 → 28（×0.95）", "always"), ("器用 30 → 26（×0.85）", "always"),
                            ("体力の上限 ×0.95", "always")], "怪我の重さ 35（60 で麻痺）"),
              ("脚　軽傷", [("器用 26 → 25（×0.95）", "always"), ("体力の上限 ×0.97", "always")],
               "怪我の重さ 12（30 で重傷）")], lines_of(two))
    # 実測: 胴体が重体・腕が重傷で筋力 30 → 26 → 25（胴体が先）。
    three = sheet.health_details(body_of(body=(70, "disabled"), arms=(35, "damaged")), base,
                                 dict(base, strength=25, dexterity=26, constitution=22))
    check("説明: 胴体は腕より先",
          lines_of(three)[0][1][0] == ("筋力 30 → 26（×0.85）", "always")
          and lines_of(three)[1][1][0] == ("筋力 26 → 25（×0.95）", "always"), lines_of(three))
    idle = sheet.health_details(body_of(body=(12, "hurt")), base, dict(base))
    check("説明: 能力値が元の値のままなら倍率だけを書き、効いていない色にする",
          lines_of(idle)[0][1] == [("耐久 ×0.95", sheet.HEALTH_IDLE), ("体力の上限 ×0.97", "always")],
          lines_of(idle))
    check("説明: 効いていない倍率は灰色",
          ("\n・耐久 ×0.95", "inactive") in sheet.detail_pieces(idle, {"always"})
          and ("\n・耐久 30 → 28（×0.95）", "effect") in sheet.detail_pieces(one, {"always"})
          and sheet.detail_pieces(one, {"always"})[-1] == ("\n怪我の重さ 12（30 で重傷）", "text"))
    odd = sheet.health_details(body_of(body=(12, "hurt")), base, dict(base, constitution=20))
    check("説明: 計算と合わないときは倍率だけを書く", lines_of(odd)[0][1][0] == ("耐久 ×0.95", "always"),
          lines_of(odd))
    last = sheet.health_details(body_of(sanity=(120, "lost"), organs=(9, "hurt")), base,
                                dict(base, intelligence=12, wisdom=16, constitution=28))
    check("説明: いちばん重い段階は次の段階を書かない。段階と重さが食い違っても段階で書く",
          lines_of(last) == [
              ("内臓　軽傷", [("耐久 30 → 28（×0.95）", "always"), ("体力の上限 ×0.97", "always")],
               "怪我の重さ 9（30 で重傷）"),
              ("精神　錯乱", [("知力 16 → 12（×0.75）", "always"), ("判断 22 → 16（×0.75）", "always"),
                              ("体力の上限 ×0.85", "always")], "怪我の重さ 120")], lines_of(last))
    check("説明: 能力値が読めなくても倍率は出す。怪我が無ければ空",
          lines_of(sheet.health_details(body_of(head=(40, "damaged")), None, None))
          == [("頭　重傷", [("知力 ×0.95", "always"), ("魅力 ×0.85", "always"), ("体力の上限 ×0.95", "always")],
               "怪我の重さ 40（60 で重体）")]
          and sheet.health_details(body_of(), base, base) == [] and sheet.health_details(None, base, base) == []
          and lines_of(sheet.health_details({"tail": {"injury": "x", "stage": "broken"}}, base, base))
          == [("tail　broken", [], "")])
    check("段階の境目は軽い順に並ぶ",
          [sheet.STAGE_AT[stage] for stage in sheet.STAGES] == [10, 30, 60, 100])
    check("健康状態の経路で例外を出していない", not ctx.errors, ctx.errors[:2])

    buttons = [child for child in layout.children
               if isinstance(child, FakeButton)]
    check("引き直しボタンが1つ在る", len(buttons) == 1,
          [type(child).__name__ for child in layout.children])
    if buttons:
        check("ボタンは固定の正方形（割合で潰さない）",
              buttons[0].size_hint == (None, None)
              and buttons[0].width == buttons[0].height > 0,
              (buttons[0].size_hint, buttons[0].size))
    button = buttons[0] if buttons else FakeButton()
    check("二つ名が無い間は隠れて押せない",
          button.opacity == 0.0 and button.disabled, vars(button))
    with io.open(epi_path, "w", encoding="utf-8") as fh:
        json.dump({"areas": {}, "epithet": {"epithet": "灰の街の盾"}}, fh,
                  ensure_ascii=False)
    toggle()
    toggle()
    check("二つ名が出ている間は押せる",
          button.opacity == 1.0 and not button.disabled, vars(button))
    reroll_path = os.path.join(FakeCtx.STATE_DIR, sheet.REPUTATION_DIRNAME,
                               world_filename(playthrough_key(app),
                                              sheet.REROLL_SUFFIX))
    if os.path.exists(reroll_path):
        os.remove(reroll_path)
    button.press()
    check("押すと頼みのファイルが書かれる", os.path.exists(reroll_path),
          reroll_path)
    check("押した後はボタンが隠れる（合図）",
          button.opacity == 0.0 and button.disabled, vars(button))
    os.remove(reroll_path)
    os.remove(epi_path)

    print("\n[引き直しの位置] 二つ名の直後、箱の右端より右へは出さない")
    # 実測の枠（幅 1200）で、文字 300px・余白 11・間 8 なら x = 0.03 + 319/1200。
    pos = sheet.reroll_pos(300, 11, 1200, 8)
    check("文字の直後に置く",
          abs(pos["x"] - (0.03 + 319 / 1200.0)) < 1e-9
          and pos["center_y"] == sheet.REROLL_POS["center_y"], pos)
    check("箱の右端より右へは出さない",
          sheet.reroll_pos(5000, 11, 1200, 8) == sheet.REROLL_POS)
    check("測れなければ元の位置",
          sheet.reroll_pos(None, 11, 1200, 8) == sheet.REROLL_POS
          and sheet.reroll_pos(300, 11, 0, 8) == sheet.REROLL_POS)

    print("\n[表] 箱同士が重ならない")
    boxes = []
    for name, (size_hint, pos_hint) in sheet.BOXES.items():
        left = pos_hint.get("x", 0.0)
        if "y" in pos_hint:
            bottom = pos_hint["y"]
        else:
            bottom = pos_hint["center_y"] - size_hint[1] / 2.0
        boxes.append((name, left, bottom, left + size_hint[0], bottom + size_hint[1]))
    for i, one in enumerate(boxes):
        for other_box in boxes[i + 1:]:
            overlap = (one[1] < other_box[3] and other_box[1] < one[3]
                       and one[2] < other_box[4] and other_box[2] < one[4])
            check("{} と {} が重ならない".format(one[0], other_box[0]), not overlap,
                  (one, other_box))
    check("枠からはみ出さない",
          all(0 <= box[1] and box[3] <= 1.0 and 0 <= box[2] and box[4] <= 1.0
              for box in boxes), boxes)

    print("\n[上限] 行数の上限を超えない")
    many = {str(i): FakeArea(str(i), "土地{}".format(i), "") for i in range(60)}
    # 手配度は入口が `ui.lawfulness_by_area` で引いた `{エリアid(str): 手配度}` で渡る。
    lawfulness = {str(i): 10 for i in range(60)}
    entries = sheet.wanted_entries(many, {}, lawfulness, max_lines=mod.MAX_WANTED_LINES)
    check("上限まで", len(entries) == mod.MAX_WANTED_LINES, len(entries))

    print("\n[出自と手配度の説明] 箱に収まらないときの全文")
    check("出自: 見出しと本文を分け、本文は全文",
          sheet.background_details("出自:\n一行目。\n二行目。")
          == [{"name": "出自", "effects": [], "text": "一行目。\n二行目。"}])
    check("出自: 見出しが無ければ全文を本文に、空なら出さない",
          sheet.background_details("ただの文")[0]["text"] == "ただの文"
          and sheet.background_details("ただの文")[0]["name"] == ""
          and sheet.background_details("") == [] and sheet.background_details(None) == []
          and sheet.background_details("出自:") == [{"name": "", "effects": [], "text": "出自:"}])
    check("出自: 名前の無い件は本文から書き始める",
          sheet.detail_pieces(sheet.background_details("本文だけ")) == [("本文だけ", "text")])
    every = sheet.wanted_entries(many, {}, lawfulness, max_lines=None)
    check("手配度: 上限なしで全件", len(every) == 60, len(every))
    rows = sheet.wanted_details([("灰の街", 10), ("砦", -3)])
    pieces = sheet.detail_pieces(rows, {"always"})
    check("手配度: 土地ごとに1行、0 未満は赤の鍵",
          pieces == [(sheet.WANTED_HEADING, "name"), ("\n灰の街：10", "plain"), ("\n砦：-3", "alert")],
          pieces)
    check("手配度: 土地が無ければ出さない", sheet.wanted_details([]) == [])
    check("収まらないときだけ出す欄", set(sheet.DETAIL_WHEN_CLIPPED) == {"background", "wanted"})

    print("\n[入れ物] スキル・特性の形を決めつけない")
    check("辞書", sheet.names_of({"A": {"name": "A"}, "B": {}}) == ["A", "B"])
    check("配列（辞書の要素）",
          sheet.names_of([{"name": "不屈の闘志"}]) == ["不屈の闘志"])
    check("配列（文字列）", sheet.names_of(["素早さ"]) == ["素早さ"])

    class Named(object):
        name = "オブジェクト"

    check("オブジェクト", sheet.names_of([Named()]) == ["オブジェクト"])
    check("空", sheet.names_of(None) == [] and sheet.names_of({}) == [])

    print("\n[英語] 画面の文は英語の表で引き、ゲームの語はゲームの訳の表で引く")
    from instantale_modloader import i18n
    # `i18n.game()` は `override()` を見ずにゲームの `scripts.languages.tr` を引くので、偽の表を置いて必ず戻す。
    game_en = {"健康状態:": "Health:", "特に問題はない。": "No particular problem.", "筋力": "Str",
               "器用": "Dex", "耐久": "Con", "スキル:": "Skill:", "使用回数": "Number of uses",
               "属性": "Element", "物理": "Physical"}
    saved_languages = sys.modules.get("scripts.languages")
    fake_languages = types.ModuleType("scripts.languages")
    fake_languages.language = "en"
    fake_languages.tr = lambda text: game_en.get(text, text)
    sys.modules["scripts.languages"] = fake_languages
    try:
        with i18n.override("en"):
            check("英語: 健康状態の欄", sheet.health_text(body_of(body=(12, "hurt"), arms=(35, "damaged")))
                  == "Health:\nBody: Minor wound\nArms: Severe wound",
                  sheet.health_text(body_of(body=(12, "hurt"), arms=(35, "damaged"))))
            check("英語: 治った後の文はゲームの訳", sheet.health_fine_text() == "Health:\nNo particular problem.",
                  sheet.health_fine_text())
            en_one = sheet.health_details(body_of(body=(12, "hurt")), base, dict(base, constitution=28))
            check("英語: 健康状態の説明（能力値はゲームの訳）",
                  lines_of(en_one) == [("Body: Minor wound", [("Con 30 → 28 (×0.95)", "always"),
                                                              ("Max stamina ×0.97", "always")],
                                        "Injury 12 (Severe wound at 30)")], lines_of(en_one))
            en_skill = sheet.skill_details({"x": {"name": "x", "max_uses": 4, "current_uses": 2,
                                                  "element": "physical"},
                                            "y": {"name": "y", "element": "fire"}})
            check("英語: スキルの説明（ゲームの語とこちらの語）",
                  en_skill[0]["effects"][0]["text"] == "Number of uses 2/4, Element Physical"
                  and en_skill[1]["effects"][0]["text"] == "Element Fire",
                  [row["effects"] for row in en_skill])
            check("英語: 手配度の箱の文",
                  sheet.wanted_text([("Ash", 10), ("Fort", -3)])
                  == "Lawfulness: (criminal below 0)\nAsh: 10\nFort: -3",
                  sheet.wanted_text([("Ash", 10), ("Fort", -3)]))
            check("英語: 説明の窓の行頭の印と二つ名の囲み",
                  sheet.detail_pieces([{"name": "n", "effects": [{"text": "素手の攻撃 +33"}], "text": ""}],
                                      {"always"})[1] == ("\n- 素手の攻撃 +33", "effect")
                  and sheet.epithet_text("竜追い") == "\"竜追い\"")
            toggle()
            toggle()
            en_texts = [box.text for box in layout.children if not isinstance(box, FakeButton)]
            check("英語: 人物欄の見出し（スキルはゲームの訳、特性と手配度はこちらの表）",
                  any(text.startswith("Skill:\n") for text in en_texts)
                  and any(text.startswith("Lawfulness: (criminal below 0)\n") for text in en_texts)
                  and hud.character_sheet_empty.text.startswith("Traits:\n"),
                  (en_texts, hud.character_sheet_empty.text))
    finally:
        if saved_languages is None:
            sys.modules.pop("scripts.languages", None)
        else:
            sys.modules["scripts.languages"] = saved_languages
    toggle()
    toggle()
    check("日本語に戻すと原文のまま",
          hud.character_sheet_empty.text.startswith("特性:\n")
          and sheet.health_fine_text() == "健康状態:\n特に問題はない。"
          and sheet.wanted_text([("灰の街", 10)]) == "手配度: (0未満で犯罪者)\n灰の街：10",
          hud.character_sheet_empty.text)

    check("握り潰した例外が無い（通し）", not ctx.errors and not ctx2.errors,
          "\n".join((ctx.errors + ctx2.errors)[:2]))

    print()
    if failures:
        print("FAILED: " + ", ".join(failures))
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(run())
