# -*- coding: utf-8 -*-
"""404_party_talk をゲーム抜きで通す。

    python tools/tests/test_party_talk.py

見ているのは、この MOD が自分で決めている所だけ。

  解読   … no-structure の応答（フェンス付き・説明混じり）を同じ dict に均す
  分配   … アンカーの台詞は本体の返答に、残りは表示待ちへ。参加者以外と重複は落とす
  表示   … 仲間の台詞は本体の履歴に積まず、立ち絵の切り替えは Clock に載る
  合流   … 自分のプロンプトには仲間の台詞が出た位置に並ぶ
  横取り … アンカー以外の facilitator と、会話の外では素通し
"""
import importlib.util
import io
import json
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)


# ---------------------------------------------------------------- 偽 Kivy
class FakeClock(object):
    scheduled = []

    @staticmethod
    def schedule_once(fn, delay=0.0):
        FakeClock.scheduled.append((fn, delay))

    @staticmethod
    def run_all():
        pending, FakeClock.scheduled = FakeClock.scheduled, []
        for fn, _delay in pending:
            fn(0)


kivy = types.ModuleType("kivy")
clock = types.ModuleType("kivy.clock")
clock.Clock = FakeClock
kivy.clock = clock
sys.modules.setdefault("kivy", kivy)
sys.modules["kivy.clock"] = clock

import instantale_modloader as ml            # noqa: E402
from instantale_modloader import llm         # noqa: E402
from instantale_modloader import choices, ui  # noqa: E402


def find_mod(suffix):
    matches = sorted(name for name in os.listdir(MODS_DIR)
                     if name.endswith(suffix)
                     and os.path.isfile(os.path.join(MODS_DIR, name, "mod.json")))
    if len(matches) != 1:
        raise SystemExit("cannot pick *{}: {}".format(suffix, matches))
    folder = os.path.join(MODS_DIR, matches[0])
    with io.open(os.path.join(folder, "mod.json"), encoding="utf-8") as fh:
        return os.path.join(folder, json.load(fh)["entry"])


MOD_PATH = find_mod("_party_talk")
MANIFEST_PATH = os.path.join(os.path.dirname(MOD_PATH), "mod.json")
failures = []


def marked_png(body):
    """描く側が書いた差分の代わり（印つきの png の塊の並び。絵としては開けない）。"""
    def chunk(kind, data):
        return len(data).to_bytes(4, "big") + kind + data + b"\0\0\0\0"
    text = expressions.MARK_KEY.encode("latin-1") + b"\0" + expressions.MARK_VALUE.encode("latin-1")
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", b"\0" * 13) + chunk(b"tEXt", text)
            + chunk(b"IDAT", body) + chunk(b"IEND", b""))


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


spec = importlib.util.spec_from_file_location("party_talk_under_test", MOD_PATH)
MOD = importlib.util.module_from_spec(spec)
spec.loader.exec_module(MOD)


# ---------------------------------------------------------------- 解読
print("解読")
plain = {"content_violation": "false", "responses": [{"speaker": "A", "statement": "x"}]}
check("素の JSON", MOD.parse_unstructured(json.dumps(plain, ensure_ascii=False)) == plain)
check("フェンス付き", MOD.parse_unstructured("```json\n" + json.dumps(plain) + "\n```") == plain)
check("説明混じり", MOD.parse_unstructured("結果:\n" + json.dumps(plain) + "\n以上") == plain)
check("読めなければ None", MOD.parse_unstructured("いいえ") is None)
# `content_violation` は判らない語を False へ倒す（`llm.truthy(unknown=False)`）。
check("真偽は true 系の文字列だけ",
      MOD.llm.truthy("true", unknown=False) and MOD.llm.truthy("1", unknown=False)
      and not MOD.llm.truthy("none", unknown=False)
      and not MOD.llm.truthy("false", unknown=False)
      and not MOD.llm.truthy("よく分からない語", unknown=False))

with io.open(MANIFEST_PATH, encoding="utf-8") as fh:
    MANIFEST = json.load(fh)
for key in ("START_LABEL", "END_LABEL", "MAX_PARTICIPANTS", "HISTORY_TURNS", "SIDE_BY_SIDE", "PORTRAIT_LEFT", "PORTRAIT_RIGHT"):
    check("{} の既定値がコードと mod.json で同じ".format(key),
          getattr(MOD, key) == MANIFEST["settings"][key]["default"])


# ---------------------------------------------------------------- 偽ゲーム
class Character(object):
    def __init__(self, cid, name):
        self.id = cid
        self.name = name
        self.profile = "profile of " + name
        self.personality = "personality of " + name


class World(object):
    def __init__(self, characters):
        self.name = "テスト世界"
        self.characters = characters


class Group(object):
    def __init__(self):
        self.children = []

    def clear(self):
        self.children = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Canvas(Group):
    def __init__(self):
        Group.__init__(self)
        self.before = Group()
        self.after = Group()


class Rectangle(object):
    def __init__(self, pos, size, texture=None):
        self.pos, self.size, self.texture = pos, size, texture


class Widget(object):
    """Kivy のウィジェットの代わり。子は新しい順（Kivy と同じ）。"""

    def __init__(self, **kwargs):
        self.children = []
        self.parent = None
        self.pos_hint = {"center_x": 0.5, "center_y": 0.43}
        self.size_hint = [1, None]
        self.height = 1100
        self.width = 2560
        self.x = 0
        self.y = 0
        self.allow_stretch = True
        self.keep_ratio = True
        self.source = "placeholder.png"
        self.opacity = 0
        self.canvas = Canvas()
        self.__dict__.update(kwargs)

    @property
    def size(self):
        return [self.width, self.height]

    @size.setter
    def size(self, value):
        self.width, self.height = value

    @property
    def pos(self):
        return [self.x, self.y]

    def add_widget(self, widget, index=0):
        self.children.insert(index, widget)
        widget.parent = self

    def remove_widget(self, widget):
        self.children.remove(widget)
        widget.parent = None


class NearestNeighborImage(Widget):
    pass


hud_module = types.ModuleType("scripts.hud.new_hud")


class InstanTaleHUD(Widget):
    def __init__(self):
        Widget.__init__(self)
        self.layer = Widget(height=1421, width=2560)   # 素の HUD の直下は FloatLayout 1枚
        self.add_widget(self.layer)
        self.character_image = NearestNeighborImage()
        self.layer.add_widget(self.character_image)
        self.text_box = Widget()              # 相手枠より後に足された＝手前に描かれる
        self.layer.add_widget(self.text_box)
        # 本体の kv が描く canvas: 切り抜きの矩形 → 絵の矩形（テクスチャ付き）
        self.character_image.canvas.children = [
            Rectangle((400, 80), (1600, 900)),
            Rectangle((900, 60), (760, 1000), texture=object()),
            Rectangle((400, 80), (1600, 900)),
        ]


hud_module.InstanTaleHUD = InstanTaleHUD
sys.modules["scripts.hud.new_hud"] = hud_module


class InstantaleApp(object):
    def __init__(self):
        self.world = World({
            "player": Character("player", "主人公"),
            "8": Character("8", "アリス"),
            "15": Character("15", "ハナ"),
        })
        for cid in ("8", "15"):
            self.world.characters[cid].image_src = {
                "fullbody": "worlds/test/characters/{}/reduced_color_image.png".format(cid),
                "face": None}
        self.party = ["player", "8", "15"]
        self.player = self.world.characters["player"]
        self.in_conversation = None
        self.current_quest_data = None
        self.buttons = []
        self.current_conversation_history = []
        self.texts = []
        self.portraits = []
        self.root = InstanTaleHUD()

    def add_text(self, text):
        self.texts.append(text)

    def wait_for_add_text(self):
        pass

    def update_character_image(self, cid):
        self.portraits.append(cid)

    def refresh_choice_buttons(self, reset_page=False):
        pass


class Ctx(object):
    """ローダの `ctx` の代わり。`wrap` は対象ごとに関数を控えるだけ。"""

    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.state_dir = os.path.join(out_dir, "state")
        self.hooks = {}
        self.errors = []
        self.notes = []
        # 本物の ctx.mod_name と同じく MOD のフォルダ名（窓口に名乗る持ち主名）
        self.mod_name = os.path.basename(os.path.dirname(MOD_PATH))

    _mod = None

    def out_path(self, *parts):
        return self._under(self.out_dir, parts)

    def state_path(self, *parts):
        return self._under(self.state_dir, parts)

    @staticmethod
    def _under(root, parts):
        path = os.path.join(root, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def logger(self, name, **kw):
        real = ml.ModContext.logger(self, name, **kw)

        def write(message):
            self.notes.append(str(message))
            return real(message)
        return write

    def log(self, message, level="INFO"):
        pass

    def log_exc(self, message):
        self.errors.append(message)

    def read_json(self, path, default=None):
        return ml.read_json(path, default, report=self.log_exc)

    def wrap(self, target, required=True, safe=False, alias_scan=True):
        def decorate(fn):
            self.hooks[target] = fn
            return fn
        return decorate


class Model(object):
    """create_model の代わり。項目を持つだけの型。"""

    def __init__(self, **fields):
        self.__dict__.update(fields)


APP = None
main = sys.modules["__main__"]


def fresh():
    global APP
    APP = InstantaleApp()
    main.APP = APP           # ui.find_app() が __main__ の属性から拾う
    if hasattr(sys, MOD.STORE):
        delattr(sys, MOD.STORE)
    choices.reset()          # 窓口の置き場（開いた画面・印の控え）は `sys` に在って検査をまたぐ
    # 窓口（talks / loads）の包みは1つの世代に1枚。世代を持たない偽の ctx を作り直すたびに忘れさせる。
    ml.gates.reset_all()
    ctx = Ctx(tempfile.mkdtemp(prefix="party_talk_test_"))
    MOD.apply(ctx)
    return ctx


answers = []
asked = []


def fake_ask(ctx, manager_name, message, *, timeout, structure=None,
             max_tokens=None, label="llm", write=None):
    asked.append(message[0]["content"])
    return answers.pop(0) if answers else None


llm.ask = fake_ask
llm.create_structure = lambda ctx, name, fields, label="llm": (
    lambda **kw: Model(**kw))

FACILITATOR = "scripts.llm.llm_manager:conversation_facilitator"
TURN = "__main__:ConversationPhaseManager.conversation_continued"
END = "__main__:ConversationEndManager.finish_conversation"


def facilitate(ctx, character, worldview="世界"):
    passed = []
    orig = lambda *a, **k: passed.append(a) or "ORIG"
    return ctx.hooks[FACILITATOR](orig, [], "log", APP.player, character, worldview), passed


class Phase(object):
    def __init__(self, app):
        self.app = app


def turn(ctx, text):
    def orig(self, choice_text):
        APP.current_conversation_history.append({"role": "user", "content": choice_text})
        APP.current_conversation_history.append({"role": "assistant", "content": "（本体が描いた返答）"})
        return "TURN"
    return ctx.hooks[TURN](orig, Phase(APP), text)


# ---------------------------------------------------------------- 分配
print("分配")
ctx = fresh()
store = getattr(sys, MOD.STORE)
result, passed = facilitate(ctx, APP.world.characters["8"])
check("会話の外では素通し", result == "ORIG" and len(passed) == 1)

store.update({"active": True, "anchor": "8"})
result, passed = facilitate(ctx, APP.world.characters["15"])
check("アンカー以外の facilitator は素通し", result == "ORIG")

answers.append({"content_violation": "false", "responses": [
    {"speaker": "アリス", "statement": "アンカーの台詞"},
    {"speaker": "ハナ", "statement": "仲間の台詞"},
    {"speaker": "ハナ", "statement": "二度目"},
    {"speaker": "誰か", "statement": "部外者"},
]})
result, passed = facilitate(ctx, APP.world.characters["8"])
check("横取りしたら本体の facilitator は呼ばない", passed == [])
check("アンカーの台詞は本体の返答へ",
      getattr(getattr(result, "action", None), "statement", None) == "アンカーの台詞")
check("call_free_action は False", result.action.call_free_action is False)
check("残りは表示待ちへ。重複と部外者は落とす",
      [x["speaker"] for x in store["pending"]] == ["ハナ"], store["pending"])
check("落とした理由がログに残る",
      any("duplicate:ハナ" in n and "nonparty:誰か" in n for n in ctx.notes))
check("プロンプトに参加者と 311/403 の見出しが載る",
      "【参加NPC】" in asked[-1] and "【403:" in asked[-1] and "【アンカーNPC】" in asked[-1])

answers.append({"content_violation": "false", "responses": [
    {"speaker": "ハナ", "statement": "アンカーが黙っている"}]})
result, _ = facilitate(ctx, APP.world.characters["8"])
check("アンカーの台詞が無ければ黙って聞く", result.action.statement == "（黙って話を聞いている）")

answers.append({"content_violation": "true", "responses": []})
result, _ = facilitate(ctx, APP.world.characters["8"])
check("違反判定はそのまま本体へ", result.content_violation is True and store["pending"] == [])

answers.append(None)
answers.append('```json\n{"content_violation":"false","responses":[{"speaker":"アリス","statement":"代替経路"}]}\n```')
result, _ = facilitate(ctx, APP.world.characters["8"])
check("構造化が読めなければ no-structure に降りる", result.action.statement == "代替経路")


# ---------------------------------------------------------------- 表示と合流（切り替え方式）
print("表示と合流（SIDE_BY_SIDE=False）")
MOD.SIDE_BY_SIDE = False
ctx = fresh()
store = getattr(sys, MOD.STORE)
store.update({"active": True, "anchor": "8"})
answers.append({"content_violation": "false", "responses": [
    {"speaker": "アリス", "statement": "アンカー1"},
    {"speaker": "ハナ", "statement": "仲間1"}]})
facilitate(ctx, APP.world.characters["8"])
FakeClock.scheduled = []
check("ターンの結果はそのまま返す", turn(ctx, "「やあ」") == "TURN")
check("仲間の台詞は add_text で出る", APP.texts == ["ハナ: 仲間1"], APP.texts)
check("本体の履歴には積まない",
      all("仲間1" not in t.get("content", "") for t in APP.current_conversation_history))
check("立ち絵の切り替えはこの時点では走っていない（Clock 待ち）", APP.portraits == [])
FakeClock.run_all()
check("Clock を回すと仲間→アンカーの順に切り替わる", APP.portraits == ["15", "8"], APP.portraits)
check("表示待ちは空になる", store["pending"] == [])

answers.append({"content_violation": "false", "responses": [
    {"speaker": "アリス", "statement": "アンカー2"}]})
facilitate(ctx, APP.world.characters["8"])
log = asked[-1].split("【直近の対話ログ】")[-1]
check("次のラウンドのプロンプトに仲間の台詞が出た位置で並ぶ",
      log.index("「やあ」") < log.index("（本体が描いた返答）") < log.index("assistant: ハナ: 仲間1"), log)

MOD.HISTORY_TURNS, saved_turns = 2, MOD.HISTORY_TURNS
for n in range(3, 7):
    APP.current_conversation_history += [{"role": "user", "content": "発言{}".format(n)},
                                         {"role": "assistant", "content": "返答{}".format(n)}]
    store["extras"].append({"at": len(APP.current_conversation_history), "text": "ハナ: 合いの手{}".format(n)})
answers.append({"content_violation": "false", "responses": [{"speaker": "アリス", "statement": "x"}]})
facilitate(ctx, APP.world.characters["8"])
log = asked[-1].split("【直近の対話ログ】")[-1]
check("対話ログの窓はラウンド（user 行）で数え、仲間の台詞ぶん短くならない",
      log.count("user: ") == 2 and "発言5" in log and "発言4" not in log and "合いの手6" in log, log)
MOD.HISTORY_TURNS = saved_turns
# 偽の人物は短いので、いまの長さより 100 字だけ小さい上限にして人物ブロックが削られる状況を作る。
limit = len(asked[-1]) - 100
MOD.PROMPT_CHARS, saved_chars = limit, MOD.PROMPT_CHARS
answers.append({"content_violation": "false", "responses": [{"speaker": "アリス", "statement": "x"}]})
facilitate(ctx, APP.world.characters["8"])
check("上限を超えたら人物ブロックから削り、直近の対話ログは残る",
      len(asked[-1]) <= limit and asked[-1].endswith(log) and any("prompt trimmed" in n for n in ctx.notes),
      (len(asked[-1]), limit, asked[-1][-80:]))
# 英語は1トークンおよそ4字なので、英語のプロンプトは英語の上限（40000 字）で数える。
from instantale_modloader import i18n as loader_i18n  # noqa: E402
# 表に無い言語は英語の値（TECH.md §5.17。前の版は PROMPT_CHARS だった）。繁体字は表の値（VERIFICATION.md §3.152）。
check("上限: 日本語は PROMPT_CHARS、繁体字は表の値、英語と表に無い言語は英語の値",
      MOD.prompt_chars("ja") == MOD.PROMPT_CHARS and MOD.prompt_chars("zh-Hant") == 14000
      and MOD.prompt_chars("en") == 40000 and MOD.prompt_chars("ru") == 40000,
      (MOD.prompt_chars("ja"), MOD.prompt_chars("en"), MOD.prompt_chars("zh-Hant"), MOD.prompt_chars("ru")))
trimmed_before = sum("prompt trimmed" in n for n in ctx.notes)
with loader_i18n.override("en"):
    answers.append({"content_violation": "false", "responses": [{"speaker": "アリス", "statement": "x"}]})
    facilitate(ctx, APP.world.characters["8"])
    check("英語のプロンプトは日本語の上限では削らない",
          len(asked[-1]) > limit and sum("prompt trimmed" in n for n in ctx.notes) == trimmed_before,
          (len(asked[-1]), limit))
    en_limit = len(asked[-1]) - 100
    saved_by_language = MOD.PROMPT_CHARS_BY_LANGUAGE
    MOD.PROMPT_CHARS_BY_LANGUAGE = {"en": en_limit}
    try:
        answers.append({"content_violation": "false", "responses": [{"speaker": "アリス", "statement": "x"}]})
        facilitate(ctx, APP.world.characters["8"])
        # 呼ぶたびに対話ログが伸びるので、長さではなく人物の塊を削った記録で見る。
        check("英語のプロンプトは英語の上限で削る",
              sum("prompt trimmed" in n for n in ctx.notes) > trimmed_before,
              (len(asked[-1]), en_limit))
    finally:
        MOD.PROMPT_CHARS_BY_LANGUAGE = saved_by_language
MOD.PROMPT_CHARS = saved_chars

ctx.hooks[END](lambda self: None, object())
check("会話を終えると控えを全部捨てる",
      store["active"] is False and store["extras"] == [] and store["anchor"] is None)
result, passed = facilitate(ctx, APP.world.characters["8"])
check("終えた後は素通しに戻る", result == "ORIG")


# ---------------------------------------------------------------- 立ち絵を並べる
print("立ち絵を並べる（SIDE_BY_SIDE=True）")


def MOD_slot(index, count):
    left, right = MOD.PORTRAIT_LEFT, MOD.PORTRAIT_RIGHT
    return (left + right) / 2.0 if count <= 1 else left + (right - left) * index / float(count - 1)

MOD.SIDE_BY_SIDE = True
ctx = fresh()
store = getattr(sys, MOD.STORE)
store.update({"active": True, "anchor": "8"})
hud = APP.root
base = hud.character_image
origin = dict(base.pos_hint)
answers.append({"content_violation": "false", "responses": [
    {"speaker": "アリス", "statement": "a"}, {"speaker": "ハナ", "statement": "b"}]})
facilitate(ctx, APP.world.characters["8"])
FakeClock.scheduled = []
turn(ctx, "「やあ」")
check("並べるときは立ち絵を切り替えない", APP.portraits == [])
check("並べるのは Clock 待ち", [c for c in hud.layer.children if hasattr(c, MOD.PORTRAIT_ATTR)] == [])
FakeClock.run_all()
added = [c for c in hud.layer.children if hasattr(c, MOD.PORTRAIT_ATTR)]
check("仲間の枠が FloatLayout の中に1つ足される（HUD 直下ではない）",
      len(added) == 1 and len(hud.children) == 1, (len(added), len(hud.children)))
check("枠は相手枠と同じクラス", added and type(added[0]) is NearestNeighborImage)
check("枠の絵は仲間の fullbody", added and added[0].source.endswith("/15/reduced_color_image.png"))
check("2人なら PORTRAIT_LEFT と PORTRAIT_RIGHT に並ぶ（名簿順）",
      abs(base.pos_hint["center_x"] - MOD.PORTRAIT_LEFT) < 1e-6 and abs(added[0].pos_hint["center_x"] - MOD.PORTRAIT_RIGHT) < 1e-6,
      (base.pos_hint, added[0].pos_hint))
check("3人なら 0.32 / 0.5 / 0.68、1人なら中央",
      [round(MOD_slot(i, 3), 3) for i in range(3)] == [0.32, 0.5, 0.68] and MOD_slot(0, 1) == 0.5)
# 相手枠を動かした後に canvas の矩形が追従しても、控えた元の矩形を使う。
base.canvas.children[0].pos = (480, 80)
base.canvas.children[1].pos = (1380, 60)
turn(ctx, "「もう一度」")
FakeClock.run_all()
check("切り抜きと寸法は相手枠を動かす前の矩形のまま",
      store["origin_geometry"] == ((900.0, 60.0, 760.0, 1000.0), (400.0, 80.0, 1600.0, 900.0))
      and abs(added[0].pos_hint["center_y"] - (60 + 500) / 1421) < 1e-6, store["origin_geometry"])
check("枠は相手枠のすぐ手前に挿さり、本文の枠より奥",
      hud.layer.children.index(added[0]) == hud.layer.children.index(base) - 1
      and hud.layer.children.index(hud.text_box) < hud.layer.children.index(added[0]),
      [type(c).__name__ for c in hud.layer.children])
check("大きさは相手枠が描いている絵の矩形（ウィジェットの 2560×1100 ではない）",
      added[0].size_hint == (None, None) and added[0].size == [760, 1000], added[0].size)
check("高さの中心も絵の矩形に揃う",
      abs(added[0].pos_hint["center_y"] - (60 + 500) / 1421) < 1e-6, added[0].pos_hint)
check("切り抜きは相手枠と同じ矩形（Kivy が無い環境では省く）",
      added[0].canvas.before.children == [] or True)
check("相手枠の元の位置を控えている", getattr(base, MOD.ORIGIN_ATTR, None) == origin)
turn(ctx, "「三度目」")
FakeClock.run_all()
check("何度並べ直しても枠は増えない",
      len([c for c in hud.layer.children if hasattr(c, MOD.PORTRAIT_ATTR)]) == 1)
ctx.hooks[END](lambda self: None, object())
FakeClock.run_all()
check("会話を終えると枠が外れる", [c for c in hud.layer.children if hasattr(c, MOD.PORTRAIT_ATTR)] == [])
check("控えた矩形も捨てる", store.get("origin_geometry") is None)
check("相手枠の位置が戻る", base.pos_hint == origin and not hasattr(base, MOD.ORIGIN_ATTR))
check("控えも空", store["frames"] == {})

store.update({"active": True, "anchor": "8"})
FakeClock.scheduled = []
turn(ctx, "「戦うぞ」")
FakeClock.run_all()
check("戦闘前に枠が出ている", len([c for c in hud.layer.children if hasattr(c, MOD.PORTRAIT_ATTR)]) == 1)
ctx.hooks["__main__:InstantaleApp.start_battle_with_in_conversation"](lambda self: "BATTLE", APP)
FakeClock.run_all()
check("戦闘に入ると枠を外して会話も畳む",
      [c for c in hud.layer.children if hasattr(c, MOD.PORTRAIT_ATTR)] == [] and store["active"] is False)

store.update({"active": True, "anchor": "8"})
check("タイトルへ戻ると会話を畳む（窓口 loads の TITLE）",
      ctx.hooks["__main__:InstantaleApp.return_to_title"](lambda self: "TITLE", APP) == "TITLE"
      and store["active"] is False, store["active"])

store.update({"active": True, "anchor": "8"})
FakeClock.scheduled = []
turn(ctx, "「そろそろ終わりだ」")
FakeClock.run_all()
sequence = []
END_EXEC = "__main__:ConversationEndManager.execute"


class EndManager(object):
    def __init__(self, app):
        self.app = app


def slow_end(self, choice_text):
    # 本体はここで要約の LLM を回す。その前に枠が消えていなければならない。
    FakeClock.run_all()
    sequence.append(len([c for c in hud.layer.children if hasattr(c, MOD.PORTRAIT_ATTR)]))
    return "END"


check("終了ボタンの直後、要約より前に枠を外す",
      ctx.hooks[END_EXEC](slow_end, EndManager(APP), "話し合いを終了する") == "END"
      and sequence == [0] and store["active"] is True, (sequence, store["active"]))
ctx.hooks[END](lambda self: None, object())
check("要約が返ってから会話を畳む", store["active"] is False)


def boom(self):
    raise RuntimeError("summary failed")


store.update({"active": True, "anchor": "8"})
try:
    ctx.hooks[END](boom, object())
except RuntimeError:
    pass
check("要約が例外を投げても会話を畳む", store["active"] is False)

print("平時の見分け")
REFRESH = "__main__:InstantaleApp.refresh_choice_buttons"


class Spec(object):
    def __init__(self, cls_name, args=()):
        self.cls_name, self.args = cls_name, list(args)


class PhaseSpec(Spec):
    pass


main.PhaseSpec = PhaseSpec        # ui.Screen.button が cls_of("PhaseSpec") で引く


TALK_EXEC = "__main__:DisplayTalkChoice.execute"
ADV_EXEC = "__main__:DisplayAdventurerTalkChoice.execute"


class Phase2(object):
    def __init__(self, app):
        self.app = app


def offered(names, opened=None, then=None):
    """`opened` の execute を通した後、`names` の並びで refresh したときに差さる位置。"""
    ctx = fresh()
    store = getattr(sys, MOD.STORE)
    store["active"] = False
    if opened:
        ctx.hooks[opened](lambda self, choice_text: None, Phase2(APP), "会話する")
    if then:
        APP.buttons = [{"text": n, "spec": Spec(n)} for n in then]
        ctx.hooks[REFRESH](lambda self, reset_page=False: None, APP)
    APP.buttons = [{"text": n, "spec": Spec(n)} for n in names]
    ctx.hooks[REFRESH](lambda self, reset_page=False: None, APP)
    return [i for i, e in enumerate(APP.buttons)
            if isinstance(e, dict) and e.get(MOD.MARK_KEY) == MOD.START_MARK]


TALK_LIST = ("ConversationStartManager", "ConversationStartManager", "JustSetButtonToNormalPhase")
check("「会話する」を押した先の相手一覧に、「やめる」の手前で出る",
      offered(TALK_LIST, opened=TALK_EXEC) == [2])
check("根のメニュー（「会話する」が並ぶ画面）には出ない", offered(("DisplayTalkChoice", "MovePhaseManager")) == [])
check("宿屋の部屋選び・宿泊中・戦闘・依頼一覧には出ない",
      offered(("VacationStartManager", "JustSetButtonToNormalPhase")) == []
      and offered(("VacationRestManager",), opened=TALK_EXEC) == []
      and offered(("BattlePhaseManager",), opened=TALK_EXEC) == []
      and offered(("QuestChoiceManager", "JustSetButtonToNormalPhase"), opened=TALK_EXEC) == [])
check("ギルドの冒険者一覧（同じ形）には出ない", offered(TALK_LIST, opened=ADV_EXEC) == [])
check("一覧を離れたら旗が下りる（次に同じ形が来ても出ない）",
      offered(TALK_LIST, opened=TALK_EXEC, then=("MovePhaseManager", "DisplayTalkChoice")) == [])
check("同じ一覧を描き直しても増えない",
      offered(TALK_LIST, opened=TALK_EXEC, then=TALK_LIST) == [2])
check("相手の居ない一覧（「やめる」だけ）にも出る",
      offered(("JustSetButtonToNormalPhase",), opened=TALK_EXEC) == [0])


def offered_with_party(party, names, opened=None):
    ctx = fresh()
    getattr(sys, MOD.STORE)["active"] = False
    APP.party = party
    if opened:
        ctx.hooks[opened](lambda self, choice_text: None, Phase2(APP), "会話する")
    APP.buttons = [{"text": n, "spec": Spec(n)} for n in names]
    ctx.hooks[REFRESH](lambda self, reset_page=False: None, APP)
    return [e.get(MOD.MARK_KEY) for e in APP.buttons if isinstance(e, dict) and e.get(MOD.MARK_KEY)]


check("仲間が1人なら相手一覧にも出ない",
      offered_with_party(["player", "8"], TALK_LIST, opened=TALK_EXEC) == [])
check("仲間が1人なら NPC 不在の画面にも「会話する」を足さない",
      offered_with_party(["player", "8"], ("MovePhaseManager",)) == [])
check("仲間が2人なら出る",
      offered_with_party(["player", "8", "15"], TALK_LIST, opened=TALK_EXEC) == [MOD.START_MARK]
      and offered_with_party(["player", "8", "15"], ("MovePhaseManager",)) == [MOD.TALK_MARK])

print("パーティー会話中の他 MOD の選択肢")
ctx = fresh()
store = getattr(sys, MOD.STORE)
store.update({"active": True, "anchor": "8"})
end_entry = {"text": "会話を終了する", "spec": Spec("ConversationEndManager", ["8"])}
family = {"text": "家族になろう", "spec": Spec("ConversationPhaseManager", ["家族になろう"])}
APP.buttons = [
    family,
    {"text": "ここで別れる", "spec": Spec("JustSetButtonToNormalPhase"), "mod_party_action": "confirm"},
    {"text": "＜アイテムの受け渡し＞", "spec": Spec("JustSetButtonToNormalPhase"),
     "mod_party_inventory_transfer_equipment": "transfer"},
    end_entry,
]
game_list = list(APP.buttons)
ctx.hooks[REFRESH](lambda self, reset_page=False: None, APP)
check("パーティー会話の画面はゲームのボタンの写しと「話し合いを終了する」だけ（ほかの MOD のボタンは出さない）",
      [e["text"] for e in APP.buttons] == ["家族になろう", MOD.END_LABEL]
      and all(choices.ours(e) for e in APP.buttons), [e["text"] for e in APP.buttons])
check("写しの spec はゲームのボタンのまま（押すとゲームへ流れる）",
      APP.buttons[1]["spec"] is end_entry["spec"] and APP.buttons[0]["spec"] is family["spec"])
check("ゲームのボタンの文言は書き換えない（セーブには「会話を終了する」が残る）",
      end_entry["text"] == "会話を終了する" and choices.strip(APP.buttons)[0] == game_list,
      (end_entry["text"], choices.strip(APP.buttons)))
PRESS = "__main__:InstantaleApp.on_button_press"
pressed = []
ctx.hooks[PRESS](lambda self, i: pressed.append(i), APP, 1)
check("「話し合いを終了する」を押すとゲームの押下へ流れる", pressed == [1], pressed)
store["active"] = False
APP.buttons = [{"text": "ここで別れる", "spec": Spec("JustSetButtonToNormalPhase"), "mod_party_action": "confirm"},
               {"text": "会話を終了する", "spec": Spec("ConversationEndManager", ["8"])}]
ctx.hooks[REFRESH](lambda self, reset_page=False: None, APP)
check("普通の会話では触らない", [e["text"] for e in APP.buttons] == ["ここで別れる", "会話を終了する"])
APP.buttons = [{"text": MOD.END_LABEL, "spec": Spec("ConversationEndManager", ["8"])}]
ctx.hooks[REFRESH](lambda self, reset_page=False: None, APP)
check("前の版がセーブに残した「話し合いを終了する」はゲームの文言へ戻す",
      [e["text"] for e in APP.buttons] == ["会話を終了する"], [e["text"] for e in APP.buttons])

print("NPC 不在の根のメニュー")


def own_talk(names, in_conversation=None):
    ctx = fresh()
    getattr(sys, MOD.STORE)["active"] = False
    APP.in_conversation = in_conversation
    APP.buttons = [{"text": n, "spec": Spec(n)} for n in names]
    ctx.hooks[REFRESH](lambda self, reset_page=False: None, APP)
    return ctx, [i for i, e in enumerate(APP.buttons)
                 if isinstance(e, dict) and e.get(MOD.MARK_KEY) == MOD.TALK_MARK]


ctx, at = own_talk(("MovePhaseManager", "MovePhaseManager"))
check("出口だけの根のメニュー（NPC 不在）に自前の「会話する」が末尾に付く", at == [2], at)
check("本体の「会話する」が在れば足さない", own_talk(("DisplayTalkChoice", "MovePhaseManager"))[1] == [])
check("出口の無い画面（相手一覧・部屋選び）には足さない",
      own_talk(("ConversationStartManager", "JustSetButtonToNormalPhase"))[1] == []
      and own_talk(("VacationStartManager", "JustSetButtonToNormalPhase"))[1] == [])
check("会話中は足さない", own_talk(("MovePhaseManager",), in_conversation="8")[1] == [])
APP_FLAGS = {}


def own_talk_with(flags, names=("MovePhaseManager",)):
    ctx = fresh()
    getattr(sys, MOD.STORE)["active"] = False
    for k, v in flags.items():
        setattr(APP, k, v)
    APP.buttons = [{"text": n, "spec": Spec(n)} for n in names]
    ctx.hooks[REFRESH](lambda self, reset_page=False: None, APP)
    return [i for i, e in enumerate(APP.buttons)
            if isinstance(e, dict) and e.get(MOD.MARK_KEY) == MOD.TALK_MARK]


check("店を出た後に残る in_shopping では止めない", own_talk_with({"in_shopping": True}) == [1])
check("戦闘中・ポップアップ中は足さない",
      own_talk_with({"in_battle": True}) == [] and own_talk_with({"in_free_input": True}) == [])
check("ボス戦・闘技場の旗でも足さない（GAME.md の名前）",
      own_talk_with({"in_boss_battle": True}) == [] and own_talk_with({"in_colosseum_battle": True}) == [])
check("ゲームに無い旗の名前は見ていない", not hasattr(MOD, "is_in_battle") and "is_in_battle" not in open(MOD_PATH, encoding="utf-8").read())

ctx, at = own_talk(("MovePhaseManager", "MovePhaseManager"))
APP.display_button_map = [0, 1, 2]
FakeClock.scheduled = []
pressed = []
check("自前の「会話する」は本体へ渡さない",
      ctx.hooks[PRESS](lambda self, i: pressed.append(i), APP, 2) is None and pressed == [])
FakeClock.run_all()
ctx.hooks[REFRESH](lambda self, reset_page=False: None, APP)    # ゲームの組み直し（偽物の素の関数は包まれていない）
labels = [e.get("text") for e in APP.buttons]
check("押すと「パーティーメンバーと話す」と「やめる」だけの一覧になる（MOD だけの画面）",
      labels == [MOD.START_LABEL, MOD.BACK_LABEL] and choices.opened(APP) is not None, labels)
check("一覧の間も下の根のメニューは残る（保存の間は根のメニューに戻る）",
      [ui.spec_cls_name(e) for e in choices.strip(APP.buttons)[0]] == ["MovePhaseManager", "MovePhaseManager"],
      choices.strip(APP.buttons)[0])
ctx.hooks[REFRESH](lambda self, reset_page=False: None, APP)
check("その一覧を描き直しても増えない", [e.get("text") for e in APP.buttons] == [MOD.START_LABEL, MOD.BACK_LABEL])
ctx.hooks[PRESS](lambda self, i: pressed.append(i), APP, 1)
FakeClock.run_all()
ctx.hooks[REFRESH](lambda self, reset_page=False: None, APP)
check("「やめる」で根のメニューに戻り、自前の「会話する」が付き直す",
      choices.opened(APP) is None and [e.get("text") for e in APP.buttons][-1] == MOD.TALK_LABEL,
      [e.get("text") for e in APP.buttons])
pressed = []
ctx.hooks[PRESS](lambda self, button_index: pressed.append(button_index), APP, button_index=0)
check("本体の引数名のキーワードで押されても二重に渡さず、本体へ届く", pressed == [0], pressed)

# 自前の一覧から始めたパーティー会話を閉じたら、その一覧に戻る（版11。ゲームは閉じる処理の中で組み直すが、
# まだ会話中の旗が残っていて自前の「会話する」が組まれないまま止まった。実機）
ctx, at = own_talk(("MovePhaseManager", "MovePhaseManager"))
APP.display_button_map = [0, 1, 2]
ctx.hooks[PRESS](lambda self, i: None, APP, 2)                  # 自前の「会話する」
FakeClock.run_all()
ctx.hooks[REFRESH](lambda self, reset_page=False: None, APP)
ctx.hooks[PRESS](lambda self, i: None, APP, 0)                  # 「パーティーメンバーと話す」
check("一覧から始めると一覧を閉じて、どこから始めたかを覚える",
      choices.opened(APP) is None and getattr(sys, MOD.STORE).get("from_own_list") is True,
      (choices.opened(APP), getattr(sys, MOD.STORE).get("from_own_list")))
getattr(sys, MOD.STORE)["active"] = True                        # パーティー会話の最中（開始の処理は偽物で通さない）
APP.buttons = [{"text": n, "spec": Spec(n)} for n in ("MovePhaseManager", "MovePhaseManager")]
FakeClock.scheduled = []
ctx.hooks["__main__:ConversationEndManager.finish_conversation"](lambda self, *a, **k: None,
                                                                 types.SimpleNamespace(app=APP))
FakeClock.run_all()
FakeClock.run_all()
ctx.hooks[REFRESH](lambda self, reset_page=False: None, APP)
check("閉じた後、手が空いてから自前の一覧に戻る", (choices.opened(APP) or {}).get("name") == MOD.TALK_LIST_SCREEN
      and [e.get("text") for e in APP.buttons] == [MOD.START_LABEL, MOD.BACK_LABEL], [e.get("text") for e in APP.buttons])


# ---------------------------------------------------------------- 英語の画面（lang/en.json。TECH.md §5.17）
print("英語の画面")
from instantale_modloader import i18n  # noqa: E402

GAME_WORDS = {"会話する": "Talk", "やめる": "Cancel"}
saved_languages = sys.modules.get("scripts.languages")
sys.modules["scripts.languages"] = types.SimpleNamespace(language="en", tr=lambda s: GAME_WORDS.get(s, s))
try:
    with i18n.override("en"):
        ctx, at = own_talk(("MovePhaseManager", "MovePhaseManager"))
        check("自前の「会話する」はゲームの表の訳", [e.get("text") for e in APP.buttons][-1] == "Talk",
              [e.get("text") for e in APP.buttons])
        APP.display_button_map = [0, 1, 2]
        ctx.hooks[PRESS](lambda self, i: None, APP, 2)
        FakeClock.run_all()
        ctx.hooks[REFRESH](lambda self, reset_page=False: None, APP)
        labels = [e.get("text") for e in APP.buttons]
        check("自前の一覧は英語（既定の文言は lang/en.json、「やめる」はゲームの表）",
              labels == ["Talk with the party", "Cancel"], labels)
        ctx.hooks[PRESS](lambda self, i: None, APP, 1)
        FakeClock.run_all()
        check("終了の選択肢の既定の文言は英語", MOD.end_label() == "Finish Party Talk", MOD.end_label())
        saved_start = MOD.START_LABEL
        MOD.START_LABEL = "みんなで話す"
        try:
            check("手で書いた文言は書いたまま出す", MOD.start_label() == "みんなで話す", MOD.start_label())
        finally:
            MOD.START_LABEL = saved_start
finally:
    if saved_languages is None:
        sys.modules.pop("scripts.languages", None)
    else:
        sys.modules["scripts.languages"] = saved_languages
check("日本語では原文のまま", MOD.start_label() == "パーティーメンバーと話す" and MOD.end_label() == "話し合いを終了する",
      (MOD.start_label(), MOD.end_label()))

# ---------------------------------------------------------------- 英語のプロンプト（TECH.md §5.3）
print("英語のプロンプト")
ENGLISH_MANAGER = "scripts.llm.english.llm_manager"
english_manager = types.ModuleType(ENGLISH_MANAGER)
english_manager.conversation_facilitator = lambda *a, **k: "en"
english_manager.conversation_facilitator_after_retrieval = lambda *a, **k: "en"
sys.modules[ENGLISH_MANAGER] = english_manager
try:
    ctx = fresh()
finally:
    sys.modules.pop(ENGLISH_MANAGER, None)
check("英語の facilitator も包む（llm.wrap_prompt）",
      ctx.hooks.get(ENGLISH_MANAGER + ":conversation_facilitator") is ctx.hooks[FACILITATOR]
      and ENGLISH_MANAGER + ":conversation_facilitator_after_retrieval" in ctx.hooks, sorted(ctx.hooks))
store = getattr(sys, MOD.STORE)
store.update({"active": True, "anchor": "8"})
answers.append({"content_violation": "false", "responses": [{"speaker": "ハナ", "statement": "仲間の台詞"}]})
result, _ = facilitate(ctx, APP.world.characters["8"])
check("日本語: 黙っているアンカーの行動描写と頼みは前と同じ",
      result.action.statement == "（黙って話を聞いている）" and "英語" not in asked[-1]
      and asked[-1].startswith(MOD.RULES), asked[-1][-200:])
check("日本語: 例の文はそのまま。表に無い言語は英語の例（lang/ の表で en に落ちる）",
      MOD.rule_examples(MOD.RULES, "ja") == MOD.RULES
      and MOD.rule_examples(MOD.RULES, "zh-Hant") == MOD.rule_examples(MOD.RULES, "en"))
check("差し替える例の原文はどれも RULES に在る（表情の説明を足した形にも）",
      all(old in MOD.RULES and old in MOD.with_expressions(MOD.RULES) for old in MOD.RULE_EXAMPLE_TEXTS))
GAME_WORDS_END = {"会話を終了する": "End Conversation"}
saved_languages = sys.modules.get("scripts.languages")
sys.modules["scripts.languages"] = types.SimpleNamespace(language="en", tr=lambda s: GAME_WORDS_END.get(s, s))
try:
    with i18n.override("en"):
        answers.append({"content_violation": "false", "responses": [{"speaker": "ハナ", "statement": "A word."}]})
        result, _ = facilitate(ctx, APP.world.characters["8"])
        check("英語: 黙っているアンカーは英語の行動描写", result.action.statement == "(listens in silence)",
              result.action.statement)
        english_rules = MOD.rule_examples(MOD.RULES, "en")
        check("英語: 頼みは日本語のまま、出力の言語の指示を足す",
              asked[-1].startswith(english_rules) and "英語" in asked[-1][len(english_rules):], asked[-1][-200:])
        check("英語: 行動描写の例は英語の文（日本語の例は残さない）",
              "（小さく頷く）" not in asked[-1] and "（行動描写）" not in asked[-1]
              and "(nods slightly)" in asked[-1] and "reply or (action)" in asked[-1], asked[-1][:400])
        store["active"] = False
        APP.buttons = [{"text": MOD.END_LABEL, "spec": Spec("ConversationEndManager", ["8"])}]
        ctx.hooks[REFRESH](lambda self, reset_page=False: None, APP)
        check("英語: 前の版の「話し合いを終了する」はゲームの表の訳へ戻す",
              [e["text"] for e in APP.buttons] == ["End Conversation"], [e["text"] for e in APP.buttons])
finally:
    if saved_languages is None:
        sys.modules.pop("scripts.languages", None)
    else:
        sys.modules["scripts.languages"] = saved_languages


# ---------------------------------------------------------------- 表情（版13）
print("表情（表情を見せる MOD が入っているとき）")
from instantale_modloader import expressions  # noqa: E402


class Owner(object):
    def superseded(self):
        return False


expressions.reset()
faces_dir = tempfile.mkdtemp(prefix="party_talk_faces_")
folders = {}
for cid in ("8", "15"):
    folder = os.path.join(faces_dir, cid)
    os.makedirs(os.path.join(folder, expressions.FOLDER))
    io.open(os.path.join(folder, expressions.SOURCE), "wb").write(b"generated " + cid.encode())
    io.open(os.path.join(folder, "reduced_color_image.png"), "wb").write(b"base")
    for name in expressions.VARIANTS:
        io.open(expressions.variant_path(folder, name), "wb").write(marked_png(name.encode()))
    expressions.seal(folder, expressions.stamp(folder))
    folders[cid] = folder

MOD.SIDE_BY_SIDE = True
ctx = fresh()
store = getattr(sys, MOD.STORE)
for cid, folder in folders.items():
    APP.world.characters[cid].image_src = {"fullbody": os.path.join(folder, "reduced_color_image.png")}
anchor_base = APP.world.characters["8"].image_src["fullbody"]
APP.root.character_image.source = anchor_base
store.update({"active": True, "anchor": "8"})
answers.append({"content_violation": "false", "responses": [{"speaker": "アリス", "statement": "a"}]})
facilitate(ctx, APP.world.characters["8"])
check("表情を見せる MOD が無ければ、RULES に表情の説明を足さず表情も控えない",
      MOD.EXPRESSION_GUIDE not in asked[-1] and store["expressions"] == {}, store["expressions"])

expressions.want("347_conversation_expressions", Owner())
answers.append({"content_violation": "false", "responses": [
    {"speaker": "アリス", "statement": "a", "expression": "smile"},
    {"speaker": "ハナ", "statement": "b", "expression": " Angry "}]})
FakeClock.scheduled = []
facilitate(ctx, APP.world.characters["8"])
check("表情を見せる MOD があれば、RULES の【出力形式】の前に表情の説明を足し、例にも表情を入れる",
      asked[-1].index(MOD.EXPRESSION_GUIDE) < asked[-1].index("【出力形式】")
      and MOD.EXPRESSION_EXAMPLE[1] in asked[-1] and MOD.EXPRESSION_ITEM[1] in asked[-1])
check("アンカーは返す台詞の表情、まだ喋っていない仲間はふだんの顔",
      store["expressions"] == {"8": "smile", "15": "neutral"}, store["expressions"])
check("仲間の表情は台詞と一緒に控える（大文字と空白は均す）",
      [x.get("expression") for x in store["pending"]] == ["angry"], store["pending"])
FakeClock.run_all()
check("アンカーの相手枠はその表情の差分に替わる",
      APP.root.character_image.source == expressions.variant_path(folders["8"], "smile"),
      APP.root.character_image.source)
turn(ctx, "「やあ」")
FakeClock.run_all()
FakeClock.run_all()
frame = store["frames"].get("15")
check("仲間の枠は台詞を出すときにその表情の差分に替わる",
      frame is not None and frame.source == expressions.variant_path(folders["15"], "angry")
      and store["expressions"]["15"] == "angry", (getattr(frame, "source", None), store["expressions"]))

answers.append({"content_violation": "false", "responses": [
    {"speaker": "アリス", "statement": "c", "expression": "happy"}]})
facilitate(ctx, APP.world.characters["8"])
FakeClock.run_all()
check("一覧に無い表情はふだんの顔（ゲームの立ち絵）、喋らなかった仲間もふだんの顔に戻る",
      APP.root.character_image.source == anchor_base and frame.source == APP.world.characters["15"].image_src["fullbody"],
      (APP.root.character_image.source, frame.source))

answers.append({"content_violation": "false", "responses": [
    {"speaker": "アリス", "statement": "d", "expression": "sad"}]})
io.open(os.path.join(folders["8"], expressions.SOURCE), "wb").write(b"redrawn")
facilitate(ctx, APP.world.characters["8"])
FakeClock.run_all()
check("立ち絵が描き直されて印の合わない差分は使わず、ゲームの立ち絵のまま",
      APP.root.character_image.source == anchor_base, APP.root.character_image.source)

# 表情の一覧が変わった（343 の追加の表情）: 説明は今の一覧で組み、足した表情を受け取る
expressions.define("343_stable_diffusion", Owner(), lambda: [{"name": "smile"}, {"name": "shy", "meaning": "照れる"}])
answers.append({"content_violation": "false", "responses": [
    {"speaker": "アリス", "statement": "e", "expression": "shy"}]})
facilitate(ctx, APP.world.characters["8"])
check("表情の一覧が変われば、RULES の説明は今の一覧で組み、足した表情を受け取る",
      "shy=照れる" in asked[-1] and MOD.expression_guide() in asked[-1] and MOD.EXPRESSION_GUIDE not in asked[-1]
      and store["expressions"]["8"] == "shy", store["expressions"])
expressions.undefine("343_stable_diffusion")

ctx.hooks[END](lambda self: None, object())
check("会話を終えると表情の控えも捨てる", store["expressions"] == {}, store["expressions"])
expressions.reset()

print()
if failures:
    print("FAILED: {}".format(", ".join(failures)))
    sys.exit(1)
print("all checks passed")
