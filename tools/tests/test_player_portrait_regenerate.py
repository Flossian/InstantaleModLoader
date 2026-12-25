# -*- coding: utf-8 -*-
"""335_player_portrait_regenerate をゲーム抜きで通す。

    python tools/tests/test_player_portrait_regenerate.py

偽の app・HUD・create_look・画像生成関数を差し込み、次を確認する。

  英語の外見 … create_look の英語だけを使い、外見文が同じ間は呼び直さない。
               辞書・モデル・並びのどの戻りも読む。英語が取れなければ描かない
  付け替え   … 前の版のローダが作った Worker でも on_done を差し替える
  待ち合わせ … 他の立ち絵の生成中は待ち、待ちきれなければ取りやめる
  描き直し   … 選ばれている方式の関数へ、英語の要素を配列で渡す。装備が無くても描く
  ボタン     … 立ち絵の描かれている矩形の左上に置き、立ち絵に付いていく。
               主人公の立ち絵が出ているときだけ見せる。描いている間は隠す
"""
import importlib.util
import os
import sys
import threading
import types

from modkit import BaseCtx, find_entry

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)


MOD_PATH = find_entry("_player_portrait_regenerate")


def load_module(name):
    spec = importlib.util.spec_from_file_location(name, MOD_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


failures = []


def check(label, ok, detail=""):
    if ok:
        print("  ok    {}".format(label))
    else:
        print("  FAIL  {}  {!r}".format(label, detail))
        failures.append(label)


class FakeStore(object):
    def __init__(self):
        self.buckets = {}

    def playthrough(self, app=None):
        return "w|p"

    def load(self, key):
        return self.buckets.setdefault(key, {})

    def save(self, key):
        return True


logs = []
write = logs.append
mod = load_module("player_portrait_under_test")

# ---------------------------------------------------------------- 英語の外見
print("=== 英語の外見 ===")
check("日本語は落ちる", mod._sd_item("黒髪") == "")
check("括弧は落ちる", mod._sd_item("(red eyes:1.2)") == "")
check("大文字は小文字に", mod._sd_items(["Pale Skin, Short Bob"]) == ["pale skin", "short bob"])
calls = []
fake = types.ModuleType(mod.CREATE_LOOK_MODULE)


def create_look(name, gender, profile, look):
    calls.append((name, gender, profile, look))
    return {"category": "young woman",
            "image_generation_prompt": ["Pale skin", "黒髪", "short bob cut"]}


fake.create_look = create_look
sys.modules[mod.CREATE_LOOK_MODULE] = fake
player = {"name": "主", "category": "young woman", "profile": "出自",
          "look_description": "【外見】黒髪"}
store = FakeStore()
w1 = mod._player_look(store, write, None, player)
w2 = mod._player_look(store, write, None, player)
check("create_look の英語だけ使う", w1 == ["pale skin", "short bob cut"], w1)
check("外見文が同じ間は呼び直さない", len(calls) == 1 and w2 == w1)
check("控えは look に置く", store.buckets["w|p"]["look"]["prompts"] == w1, store.buckets)
check("性別は category から", calls[0][1] == "♀", calls)
check("gender があればそれを使う", mod._gender_of({"gender": "male", "category": "young woman"}) == "male")
player["look_description"] = "【外見】変わった"
mod._player_look(store, write, None, player)
check("外見文が変わると呼び直す", len(calls) == 2)
fake.create_look = lambda *a: ["young man", "scar"]
check("配列の戻りも読む",
      mod._player_look(FakeStore(), write, None, dict(player, look_description="x"))
      == ["young man", "scar"])


class Model(object):
    def model_dump(self):
        return {"image_generation_prompt": ["iron mask"]}


fake.create_look = lambda *a: Model()
check("モデルの戻りも読む",
      mod._player_look(FakeStore(), write, None, dict(player, look_description="y"))
      == ["iron mask"])
fake.create_look = lambda *a: {"image_generation_prompt": ["全部日本語"]}
check("英語が取れなければ None",
      mod._player_look(FakeStore(), write, None, dict(player, look_description="z")) is None)
check("外見文が無ければ None",
      mod._player_look(FakeStore(), write, None, dict(player, look_description="")) is None)

# 版4: 独自の頼み（短いタグ）を先に使い、外見文ごとに控える
look_calls = []
fake.create_look = lambda *a: look_calls.append(a) or {"image_generation_prompt": ["from create look"]}
asked = []


def ask_tags(desc):
    asked.append(desc)
    return ["black hair", "blue inner hair", desc_tag[desc]]


desc_tag = {"説明A": "black pants", "説明B": "red cape"}
store4 = FakeStore()
pa = dict(player, look_description="説明A")
got_a = mod._player_look(store4, write, None, pa, ask=ask_tags)
check("独自の頼みのタグを使い、create_look は呼ばない",
      got_a == ["black hair", "blue inner hair", "black pants"] and not look_calls, (got_a, look_calls))
got_b = mod._player_look(store4, write, None, dict(player, look_description="説明B"), ask=ask_tags)
got_a2 = mod._player_look(store4, write, None, pa, ask=ask_tags)
check("説明を変えて戻すと、前の要素が戻り、頼み直さない",
      got_a2 == got_a and asked == ["説明A", "説明B"], (got_a2, asked))
check("控えは外見文ごと（looks）と最後の1件（look）",
      len(store4.buckets["w|p"]["looks"]) == 2 and store4.buckets["w|p"]["look"]["prompts"] == got_b,
      store4.buckets)
got_fb = mod._player_look(FakeStore(), write, None, dict(player, look_description="説明C"),
                          ask=lambda desc: [])
check("独自の頼みで取れなければ create_look に戻す", got_fb == ["from create look"], got_fb)
legacy = FakeStore()
legacy.buckets["w|p"] = {"look": {"source": __import__("hashlib").sha256("説明D".encode("utf-8")).hexdigest(),
                                   "prompts": ["old tag"]}}
check("版3 の控え（look）も読む",
      mod._player_look(legacy, write, None, dict(player, look_description="説明D"),
                       ask=lambda desc: ["new tag"]) == ["old tag"])
fresh_store = FakeStore()
pf = dict(player, look_description="説明F")
mod._player_look(fresh_store, write, None, pf, ask=lambda desc: ["old tag"])
got_f = mod._player_look(fresh_store, write, None, pf, ask=lambda desc: ["new tag"], fresh=True)
check("fresh なら記録があっても頼み直し、記録を置き換える",
      got_f == ["new tag"] and mod._player_look(fresh_store, write, None, pf, ask=None) == ["new tag"],
      (got_f, fresh_store.buckets))
fake.create_look = lambda *a: {"image_generation_prompt": ["全部日本語"]}
got_keep = mod._player_look(fresh_store, write, None, pf, ask=lambda desc: [], fresh=True)
check("作り直せなければ記録で描く", got_keep == ["new tag"]
      and any("using the kept look" in str(line) for line in logs), got_keep)
check("記録が無く作れなければ None",
      mod._player_look(FakeStore(), write, None, pf, ask=lambda desc: [], fresh=True) is None)
fake.create_look = lambda *a: look_calls.append(a) or {"image_generation_prompt": ["from create look"]}
check("ゲームの外では Shift は押されていない扱い", mod._shift_held() is False)
many = FakeStore()
for i in range(mod.MAX_LOOKS + 3):
    mod._player_look(many, write, None, dict(player, look_description="多{}".format(i)),
                     ask=lambda desc: ["tag {}".format(len(desc))])
check("外見文ごとの控えは上限まで", len(many.buckets["w|p"]["looks"]) == mod.MAX_LOOKS,
      len(many.buckets["w|p"]["looks"]))

_real_create, _real_ask = mod.llm.create_structure, mod.llm.ask
try:
    sent = {}
    mod.llm.create_structure = lambda ctx, name, fields, label="llm": ("structure", name, list(fields))

    def _fake_ask(ctx, manager, message, timeout, structure=None, label="llm", write=None, **kw):
        sent.update(manager=manager, message=message, structure=structure)
        return {"tags": ["Black Hair", "黒髪", "blue eyes"] + ["tag {}".format(i) for i in range(20)]}
    mod.llm.ask = _fake_ask
    tags = mod._ask_tags(None, write, "【外見】黒髪")
    check("タグは英語だけ・{}個まで".format(mod.MAX_TAGS),
          tags[:2] == ["black hair", "blue eyes"] and len(tags) == mod.MAX_TAGS, tags)
    check("頼みは MOD 専用の名前と構造で送る",
          sent["manager"] == mod.LOOK_MANAGER and sent["structure"][1] == mod.LOOK_STRUCTURE
          and sent["message"][0]["role"] == "system" and "【外見】黒髪" in sent["message"][1]["content"], sent)
    check("日本語の世界の system は前の版と同じ字（外見の説明（日本語））",
          sent["message"][0]["content"] == mod.LOOK_SYSTEM and "人物の外見の説明（日本語）" in mod.LOOK_SYSTEM,
          sent["message"][0]["content"][:80])
    from instantale_modloader import i18n as _i18n
    with _i18n.override("en"):
        mod._ask_tags(None, write, "Short black hair.")
    check("英語表示では外見文を英語の説明として渡す",
          "人物の外見の説明（英語）" in sent["message"][0]["content"] and "（日本語）" not in sent["message"][0]["content"],
          sent["message"][0]["content"][:80])
    mod.llm.ask = lambda *a, **k: None
    check("返事が無ければ空", mod._ask_tags(None, write, "x") == [])
    mod.llm.create_structure = lambda *a, **k: None
    check("構造が作れなければ空", mod._ask_tags(None, write, "x") == [])
finally:
    mod.llm.create_structure, mod.llm.ask = _real_create, _real_ask

# ゲームの送り口は timeout で待ちを打ち切らない（main_026 の実測）。335 も打ち切らず、LOOK_TIMEOUT 秒を過ぎたらログに出す
import time as _time
_flags = []


def _slow_look(*a):
    _flags.append(True)
    _time.sleep(0.6)
    return ["late"]


fake.create_look = _slow_look
_saved_timeout, mod.LOOK_TIMEOUT = mod.LOOK_TIMEOUT, 0.2
del logs[:]
try:
    _got = mod._player_look(FakeStore(), write, None, dict(player, look_description="slow"))
finally:
    mod.LOOK_TIMEOUT = _saved_timeout
check("外見の頼みが LOOK_TIMEOUT 秒を過ぎても打ち切らず、返った外見を使う", _got == ["late"], _got)
check("  過ぎたときと返ったときにログに出す",
      any(line.startswith("slow:") for line in logs) and any("returned after" in line for line in logs), logs)
check("外見の頼みは1回だけ呼ぶ", _flags == [True], _flags)

# 英語表示では英語のモジュールの create_look を呼ぶ（日本語用の送り口は英語表示で None）
EN_LOOK_MODULE = "scripts.llm.english.llm_manager_character_create"
en_fake = types.ModuleType(EN_LOOK_MODULE)
en_fake.create_look = lambda *a: {"image_generation_prompt": ["from english module"]}
fake.create_look = lambda *a: {"image_generation_prompt": ["from japanese module"]}
sys.modules[EN_LOOK_MODULE] = en_fake
try:
    from instantale_modloader import i18n as _i18n
    with _i18n.override("en"):
        got_en = mod._player_look(FakeStore(), write, None, dict(player, look_description="en"))
    got_ja = mod._player_look(FakeStore(), write, None, dict(player, look_description="ja"))
finally:
    sys.modules.pop(EN_LOOK_MODULE, None)
check("英語表示は英語のモジュールの create_look", got_en == ["from english module"], got_en)
check("日本語表示は日本語用のモジュールの create_look", got_ja == ["from japanese module"], got_ja)

del sys.modules[mod.CREATE_LOOK_MODULE]
check("create_look が無ければ None",
      mod._player_look(FakeStore(), write, None, dict(player, look_description="w")) is None)

# ---------------------------------------------------------------- 付け替え
print("=== 付け替え ===")


class OldWorker(object):
    """前の版のローダの Worker。rebind が on_done を受けない。"""

    def __init__(self):
        self.on_done = "old"

    def rebind(self, ctx, run=None, write=None):
        self.run = run
        return self


old_worker = OldWorker()
setattr(sys, mod.WORKER_ATTR, old_worker)
new_done = lambda job: None
got = mod._worker(None, "run", None, new_done)
check("前の版の Worker でも on_done を差し替える",
      got is old_worker and old_worker.on_done is new_done and old_worker.run == "run")
setattr(sys, mod.WORKER_ATTR, None)

# ---------------------------------------------------------------- 待ち合わせ
print("=== 待ち合わせ ===")
rt = {"lock": threading.Lock(), "inflight": 1, "busy": False}
check("生成中なら待ちきれずに False", mod._wait_idle(rt, timeout=0.2, poll=0.05) is False)
with mod._InFlight(rt):
    pass
check("数え戻す", rt["inflight"] == 1)
rt["inflight"] = 0
check("空いていれば True", mod._wait_idle(rt, timeout=0.2, poll=0.05) is True)

# ---------------------------------------------------------------- 描き直し
print("=== 描き直し ===")
mod = load_module("player_portrait_under_test_hooks")
setattr(sys, mod.RUNTIME_ATTR, None)        # 前の読み込みの数えを持ち越さない
del logs[:]


class Ctx(BaseCtx):
    def __init__(self):
        self.wraps = {}
        # 窓口の持ち主名は本物の ctx と同じくフォルダ名（mod_dir の basename）。
        self.mod_dir = os.path.dirname(MOD_PATH)
        self.mod_name = os.path.basename(self.mod_dir)

    def logger(self, *args, **kwargs):
        return logs.append

    def log(self, message):
        logs.append(message)

    def log_exc(self, message):
        logs.append("EXC " + message)

    def wrap(self, target, **kwargs):
        def decorator(fn):
            self.wraps[target] = fn
            return fn
        return decorator

    def resolve(self, target):
        # 送り口は最初から在る形（`watch_aliases` がその場で包む）。
        return None, None, (lambda *a, **k: None)


hook_store = FakeStore()
mod._store = lambda ctx, write: hook_store
captured = {}


def fake_worker(ctx, run, write, done):
    captured.update(run=run, done=done)
    return types.SimpleNamespace(enqueue=lambda job: captured.setdefault("jobs", []).append(job) or True)


mod._worker = fake_worker
mod.config_backend = lambda path=None: "sdcpp_cuda"
hero = types.SimpleNamespace(name="主", category="young woman", profile="出自",
                             look_description="【外見】黒髪", equipments={})
app = types.SimpleNamespace(player=hero, world=types.SimpleNamespace(name="W"), world_dict=None)
mod.ui.find_app = lambda: app

ctx = Ctx()
mod.apply(ctx)

# ゲームの送り口には時間切れを渡さない（打ち切らない方針。VERIFICATION.md §3.101）ので、送り口は包まない。
check("ゲームの送り口を包まない", not [t for t in ctx.wraps if t.endswith(":send_request")], sorted(ctx.wraps))
target = "image_generation.sdcppcuda.image_generation_creature:generate_character_image"
check("選ばれた方式の関数を包む（生成中の数え）",
      target in ctx.wraps and len([t for t in ctx.wraps if "image_generation" in t]) == 1,
      sorted(ctx.wraps))
count_hook = ctx.wraps[target]
seen = []


def orig(*args, **kwargs):
    seen.append((args, kwargs, mod._runtime()["inflight"]))
    return ("big", "small")


look_module = types.ModuleType(mod.CREATE_LOOK_MODULE)
look_module.create_look = lambda *a: {"image_generation_prompt": ["pale skin", "short bob cut"]}
sys.modules[mod.CREATE_LOOK_MODULE] = look_module
image_module = types.ModuleType("image_generation.sdcppcuda.image_generation_creature")
image_module.generate_character_image = lambda *a, **k: count_hook(orig, *a, **k)
sys.modules[image_module.__name__] = image_module

captured["run"]({"app": app, "key": "k"})
check("英語の要素を配列で渡す（装備が無くても描く）",
      seen and seen[-1][0] == ("W", "主", "young woman", ["pale skin", "short bob cut"]), seen)
check("描いている間は生成中に数える", seen and seen[-1][2] == 1, seen)
check("描き終えたら数え戻す", mod._runtime()["inflight"] == 0)
count = len(seen)
look_module.create_look = lambda *a: {"image_generation_prompt": ["日本語"]}
hook_store.buckets.clear()
captured["run"]({"app": app, "key": "k"})
check("英語が取れなければ描かない", len(seen) == count)
del sys.modules[image_module.__name__]
look_module.create_look = lambda *a: {"image_generation_prompt": ["pale skin"]}
captured["run"]({"app": app, "key": "k"})
check("描く関数が無ければ描かない", len(seen) == count
      and any("image module unavailable" in str(line) for line in logs))
# 描けなかった訳を画面に1行出す
told = []
kept_say, kept_scheduler = mod.ui.Screen.say, None
mod.ui.Screen.say = lambda self, _app, text: told.append(text)


def failed(**fields):
    job = dict({"app": app, "key": "k"}, **fields)
    try:
        captured["run"](job)
    except Exception:
        pass
    return job.get("why")


check("訳: 画像生成が使えない", failed() == mod.WHY_NO_BACKEND)
sys.modules[image_module.__name__] = image_module
hero.look_description, kept_look = "", hero.look_description
check("訳: 外見の説明が無い", failed() == mod.WHY_NO_LOOK)
hero.look_description = kept_look
hook_store.buckets.clear()
look_module.create_look = lambda *a: {"image_generation_prompt": ["日本語"]}
check("訳: 外見の答えが無い", failed() == mod.WHY_NO_ANSWER)
look_module.create_look = lambda *a: {"image_generation_prompt": ["pale skin"]}
kept_draw = image_module.generate_character_image


def broken_draw(*_a, **_k):
    raise RuntimeError("draw failed")


image_module.generate_character_image = broken_draw
check("訳: 描いている途中の失敗（例外はワーカーに渡す）", failed() == mod.WHY_ERROR)
image_module.generate_character_image = kept_draw
check("描けた回は訳が無い", failed() is None)
del sys.modules[image_module.__name__]
captured["done"]({"app": app, "key": "k", "why": mod.WHY_BUSY})
captured["done"]({"app": app, "key": "k"})
check("訳のある回だけ1行出す", told == ["（立ち絵を描き直せなかった。ほかの絵を描いている途中）"], told)
mod.ui.Screen.say = kept_say

# ---------------------------------------------------------------- ボタン
print("=== ボタン ===")
mine = "C:\\worlds\\W\\characters\\主\\reduced_color_image.png"
other = "C:\\worlds\\W\\characters\\甲\\reduced_color_image.png"
# 実測（212 の dump）: 窓 1920x1027 で widget 1920x825 が pos (595.2, 255.05)。
# 絵は 640x1216 なので、高さ 825 に合わせて幅 434 で中央に描かれる。
Image = types.SimpleNamespace
wide = Image(x=595.2, y=255.05, width=1920.0, height=825.0,
             norm_image_size=(434.2, 825.0), opacity=1, source=mine)
rect = mod._portrait_rect(wide)
check("描かれている矩形は widget の中央",
      rect is not None and abs(rect[0] - (595.2 + (1920 - 434.2) / 2)) < 0.01
      and abs(rect[2] - 434.2) < 0.01, rect)
by_texture = Image(x=0.0, y=0.0, width=1000.0, height=500.0, texture_size=(640, 1216))
rect = mod._portrait_rect(by_texture)
check("norm_image_size が無ければ texture から出す",
      rect is not None and abs(rect[3] - 500.0) < 0.01
      and abs(rect[2] - 500.0 * 640 / 1216) < 0.01, rect)
check("寸法が無ければ None", mod._portrait_rect(Image(x=0, y=0, width=0, height=0)) is None)
check("主人公の立ち絵なら出す", mod._portrait_shows_player(app, wide))
check("隠れていれば出さない", not mod._portrait_shows_player(app, Image(opacity=0, source=mine)))
check("他人の立ち絵なら出さない", not mod._portrait_shows_player(app, Image(opacity=1, source=other)))
check("フォルダ名の一致で見る",
      mod._shows_character("C:/x/characters/主/face_image.png", "主")
      and not mod._shows_character("C:/x/characters/主人/face_image.png", "主")
      and not mod._shows_character(None, "主"))


class FakeButton(object):
    def __init__(self, **kwargs):
        self.pos_hint = dict(kwargs.get("pos_hint") or {})
        self.height = self.width = 30.0
        self.x = self.y = 0.0
        self.opacity, self.disabled = 1.0, False
        self.parent = None
        self.bound = {}

    @property
    def pos(self):
        return (self.x, self.y)

    @pos.setter
    def pos(self, value):
        self.x, self.y = value

    def bind(self, **events):
        for name, fn in events.items():
            self.bound.setdefault(name, []).append(fn)

    def unbind(self, **events):
        for name, fn in events.items():
            if fn in self.bound.get(name, []):
                self.bound[name].remove(fn)

    def fire(self, name):
        for fn in list(self.bound.get(name, [])):
            fn()


class FakeHost(object):
    def __init__(self):
        self.children = []

    def add_widget(self, widget):
        widget.parent = self
        self.children.insert(0, widget)

    def remove_widget(self, widget):
        self.children.remove(widget)
        widget.parent = None


portrait = FakeButton()
portrait.x, portrait.y, portrait.width, portrait.height = 595.2, 255.05, 1920.0, 825.0
portrait.norm_image_size, portrait.opacity, portrait.source = (434.2, 825.0), 1, mine
host = FakeHost()
sheet_hud = types.SimpleNamespace(character_image_right=portrait)
mod.ui.make_icon_button = lambda **kwargs: FakeButton(**kwargs)
mod.ui.overlay_host = lambda hud: host
mod.ui.find_hud = lambda app: sheet_hud
mod.ui.paint_icon = lambda *a, **k: None
mod.ui.upx = lambda value: float(value)
mod.ui.window_size = lambda: (1920.0, 1027.0)
mod.ui.show_widget = lambda widget, visible: setattr(widget, "opacity", 1.0 if visible else 0.0)
mod._runtime()["busy"] = False
toggle = ctx.wraps["scripts.hud.new_hud:InstanTaleHUD.toggle_character_sheet_visibility"]
toggle(lambda self: None, sheet_hud)
button = getattr(sheet_hud, mod.BUTTON_ATTR, None)
left = 595.2 + (1920 - 434.2) / 2
check("ボタンは overlay_host に1枚", button is not None and host.children == [button])
check("立ち絵の左上に置く（上端は窓で切る）",
      button is not None and abs(button.x - (left + 6)) < 0.01
      and abs(button.y - (1027 - 30 - 6)) < 0.01, button and button.pos)
check("主人公の立ち絵なら見せる", button is not None and button.opacity == 1.0)
toggle(lambda self: None, sheet_hud)
check("開閉を繰り返しても1枚", host.children == [button])
check("追従の結びは1本", len(portrait.bound.get("pos", [])) == 1, portrait.bound.get("pos"))
portrait.opacity = 0
portrait.fire("opacity")
check("立ち絵が隠れたら隠す", button.opacity == 0.0)
portrait.opacity = 1
portrait.x = 0.0
portrait.fire("pos")
check("立ち絵が動けば付いていく", abs(button.x - ((1920 - 434.2) / 2 + 6)) < 0.01, button.pos)
check("見えている", button.opacity == 1.0)

button.fire("on_release")
check("押すと仕事を積み、描いている間は隠す",
      captured.get("jobs") and mod._runtime()["busy"] and button.opacity == 0.0,
      (captured.get("jobs"), mod._runtime()["busy"], button.opacity))
portrait.fire("pos")
check("描いている間は置き直しても隠れたまま", button.opacity == 0.0)
check("Shift 無しは作り直さない", captured["jobs"][-1].get("fresh") is False, captured["jobs"][-1])
captured["done"]({"app": app})
check("描き終えたら戻す", not mod._runtime()["busy"] and button.opacity == 1.0)
mod._shift_held = lambda: True
button.fire("on_release")
check("Shift を押しながらなら作り直しを積む", captured["jobs"][-1].get("fresh") is True, captured["jobs"][-1])
captured["done"]({"app": app})
hook_store.buckets.clear()
sys.modules[image_module.__name__] = image_module
captured["run"]({"app": app, "key": "k"})
kept_words = list(seen[-1][0][3]) if seen else None
look_module.create_look = lambda *a: {"image_generation_prompt": ["silver hair"]}
captured["run"]({"app": app, "key": "k", "fresh": True})
check("作り直しの仕事は記録を使わない", seen and seen[-1][0][3] == ["silver hair"] and kept_words != ["silver hair"],
      (kept_words, seen[-1] if seen else None))
print("=== 描き方の一覧 ===")
imagegen = mod.imagegen
check("描き方を出す MOD が居なければ一覧を出さない（すぐ描く）",
      captured["jobs"][0].get("method") == "txt2img" and not getattr(sheet_hud, mod.MENU_ATTR, None),
      captured["jobs"][0])


class MenuCtx(object):
    def superseded(self):
        return False


menu_items = []


def fake_popup(text):
    item = FakeButton()
    item.text, item.height, item.width = text, 37.0, 75.0
    menu_items.append(item)
    return item


mod.ui.popup_button = fake_popup
mod.ui.clamp_into_window = lambda widget: None
mod._shift_held = lambda: False
imagegen.declare_methods("test_343", MenuCtx(), lambda kind: ["chain", "img2img"] if kind == "portrait" else [])
before = len(captured["jobs"])
button.fire("on_release")
menu = getattr(sheet_hud, mod.MENU_ATTR, None) or []
check("押すと描き方の一覧を出す（txt2img・img2img・txt2img→img2img の順）",
      [item.text for item in menu] == ["txt2img", "img2img", "txt2img→img2img"]
      and all(item in host.children for item in menu) and len(captured["jobs"]) == before,
      [item.text for item in menu])
check("一覧はボタンの右に、上端を揃えて並べる",
      menu and abs(menu[0].x - (button.x + button.width + 4)) < 0.01
      and abs(menu[0].y + menu[0].height - (button.y + button.height)) < 0.01
      and menu[1].y < menu[0].y, [m.pos for m in menu])
button.fire("on_release")
check("もう一度押すと一覧を閉じる", not getattr(sheet_hud, mod.MENU_ATTR, None)
      and not any(item in host.children for item in menu))
button.fire("on_release")
menu = getattr(sheet_hud, mod.MENU_ATTR, None) or []
menu[1].fire("on_release")
check("一覧で選ぶと閉じて、その描き方の仕事を積む",
      captured["jobs"][-1].get("method") == "img2img" and not getattr(sheet_hud, mod.MENU_ATTR, None)
      and mod._runtime()["busy"], captured["jobs"][-1])
captured["done"]({"app": app})
button.fire("on_release")
toggle(lambda self: None, sheet_hud)
check("人物欄を開け閉めしたら一覧を閉じる", not getattr(sheet_hud, mod.MENU_ATTR, None))
drawn = []
image_module.generate_character_image = lambda *a, **k: drawn.append(imagegen.method_now())
captured["run"]({"app": app, "key": "k", "method": "chain"})
check("描くあいだ、選んだ描き方を窓口に立てる（描くのは 343）",
      drawn == ["chain"] and imagegen.method_now() is None, drawn)
imagegen.withdraw_methods("test_343")
check("例外なし", not any(str(line).startswith("EXC") for line in logs),
      [line for line in logs if str(line).startswith("EXC")])

sys.modules.pop(mod.CREATE_LOOK_MODULE, None)
print("\n{} failure(s)".format(len(failures)))
sys.exit(1 if failures else 0)
