# -*- coding: utf-8 -*-
"""301_quest_from_conversation.py をゲーム抜きで通す。

    python tools/tests/test_quest_offer.py

偽の app / PhaseSpec / DisplayQuestChoice / ConversationEndManager / HUD /
Clock を差し込み、次を確認する。

  設置   … 会話画面の「会話を終了する」の手前に「依頼を受ける」が出る。
           依頼一覧そのものには出ない（入れ子にならない）
  押下   … 印で横取りしてゲームの経路（`process_choice`）に乗せる
  会話   … 掲示板を開く前に **必ず** `ConversationEndManager` を通し、
           `end_text` を差し替えて「なぜ切り上げたか」を記録に残す
  描画   … 選択肢を差し替えたら **次のフレームで HUD を直接呼ぶ**
           （`refresh_choice_buttons` だけでは画面が塗り替わらない）
  絞り込み… 会話から開いた掲示板はその NPC 発の依頼だけにする。ゲーム本来の
           掲示板から開いたときは1件も間引かない
  共存   … `302_` と印のキーが衝突していない

ゲームが起動していなくても走るので、mod を編集したらまずこれを通すこと。
"""
import copy
import importlib.util
import io
import json
import os
import sys
import types

from modkit import BaseCtx, find_entry

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))

# mod は `instantale_modloader.ui` を使う（ゲームの中では runtime/ が
# sys.path に入っている）。
# オフラインでも同じように見えるようにする。
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml                      # noqa: E402
from instantale_modloader import quest_generation  # noqa: E402
from instantale_modloader import ui as mlui            # noqa: E402
from instantale_modloader import gates, modnpc, talks  # noqa: E402


MOD = find_entry("_quest_from_conversation")
PARTY_MOD = find_entry("_leave_party_in_conversation")

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


# ---------------------------------------------------------------- 偽ゲーム
class Character:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class Quest:
    def __init__(self, **kw):
        self.config = {"status": "incomplete"}
        self.__dict__.update(kw)


class Area:
    def __init__(self, area_id, name):
        self.id = area_id
        self.name = name
        self.nodes = {}


class World:
    def __init__(self, characters, quests, areas):
        self.characters = characters
        self.quests = quests
        self.areas = areas


class PhaseSpec:
    def __init__(self, cls_name, args):
        self.cls_name = cls_name
        self.args = list(args)

    def to_dict(self):
        return {"cls_name": self.cls_name, "args": list(self.args)}


class JustSetButtonToNormalPhase:
    """自前ボタンに持たせる無害な spec の相手。mod 無しで押されても害が無い。"""

    def __init__(self, app, *args):
        self.app = app

    def execute(self, choice_text):
        return None


class ConversationStartManager:
    """会話の開始。mod はここで「誰と話しているか」を控える。"""

    def __init__(self, app, character_id):
        self.app = app
        self.character_id = character_id

    def execute(self, choice_text):
        self.app.in_conversation = str(self.character_id)
        return None


class QuestChoiceManager:
    """受注画面。mod は**自前で組まない**（引数の語彙が実測できていない）。"""

    def __init__(self, app, quest_type, quest_id):
        self.app = app
        self.quest_type = quest_type
        self.quest_id = quest_id

    def execute(self, choice_text):
        self.app.accepted.append((self.quest_type, self.quest_id))
        return None


class ConversationEndManager:
    def __init__(self, app, in_conversation_id, finisher, end_text):
        self.app = app
        self.in_conversation_id = in_conversation_id
        self.finisher = finisher
        self.end_text = end_text

    def execute(self, choice_text):
        # 本物と同じく終了処理を通す。
        # mod はこの **前** に書き起こしを控える（後では
        # current_conversation_history が片付けられている）。
        self.finish_conversation()
        return None

    def finish_conversation(self):
        self.app.in_conversation = False
        self.app.ended.append(self.end_text)
        self.app.current_conversation_history = []
        return None


class DisplayQuestChoice:
    """ゲーム自身のクエスト掲示板。依頼ボタンを並べるところまでを真似る。"""

    def __init__(self, app):
        self.app = app

    def execute(self, choice_text):
        self.app.opened_board += 1
        self.update_button_display()
        return None

    def update_button_display(self):
        self.app.buttons = [
            {"text": "【39】水底の警備", "spec": PhaseSpec("QuestChoiceManager",
                                                          ["*unknown*", "39"])},
            {"text": "【43】霧の追跡", "spec": PhaseSpec("QuestChoiceManager",
                                                        ["*unknown*", "43"])},
            # ゲーム自身の通常ボタン。
            # 会話から開いたときは出したくない側。
            {"text": "クエストを探す", "spec": PhaseSpec("QuestSearchManager", [])},
            # 他の MOD が掲示板に足したボタン。
            # 自前ボタンは申し合わせでどれも無害な
            # spec を持つので、**spec では見分けられない**。
            # 見分けるのは「余分なキーがある」こと。
            {"text": "掲示板メモ",
             "spec": PhaseSpec("JustSetButtonToNormalPhase", []),
             "other_mod_mark": "note"},
            {"text": "戻る", "spec": PhaseSpec("JustSetButtonToNormalPhase", [])},
        ]
        self.app.refresh_choice_buttons(reset_page=True)

    def generate_random_quest(self):
        # ゲーム自身の生成経路。
        # id を採番して両方の格納先に登録する。
        new_id = str(max(int(k) for k in self.app.world.quests) + 1)
        quest = Quest(id=new_id, quest_title="こぼれ話の依頼",
                      client_name="テスト依頼人A", difficulty=41,
                      neighboring_settlement_id="7")
        self.app.world.quests[new_id] = quest
        self.app.save_data_dict["quests"][new_id] = {"id": new_id,
                                                     "quest_title": "こぼれ話の依頼",
                                                     "client_name": "テスト依頼人A"}
        return quest


class InstantaleApp:
    def __init__(self, world):
        self.world = world
        self.world_dict = {"world_data": {"world_name": "テスト世界"},
                           "quests": {}}
        self.save_data_dict = {"quests": {}}
        # 名簿。セーブでは game_variables['party'] で、必ず 'player' を含む
        # （GAME.md §2.8）。同行者を足すときはここへ id を入れる。
        self.game_variables = {"party": ["player"]}
        self.buttons = []
        self.display_button_map = None
        self.to_display_buttons = []
        self.in_conversation = False
        self.current_conversation_history = []
        self.texts = []
        self.ended = []
        self.opened_board = 0
        self.refreshes = 0
        self.loaded = []
        self.process_choice_calls = []
        self.pressed_by_game = []
        self.accepted = []
        self.hud = HUD()

    def add_text(self, context):
        self.texts.append(context)

    def process_choice(self, function, choice_text=""):
        self.process_choice_calls.append((type(function).__name__, choice_text))
        self.last_function = function
        return function.execute(choice_text)

    def refresh_choice_buttons(self, reset_page=False):
        # 本物は to_display_buttons を組み直すところまで。
        # 画面は塗らない。
        self.refreshes += 1
        self.to_display_buttons = [entry["text"] for entry in self.buttons]

    def display_button_load(self, dt):
        self.loaded.append(list(self.to_display_buttons))

    def on_button_press(self, button_index):
        """ゲーム本来の押下処理。**spec からマネージャを組んで process_choice に渡す。**

        `getattr(__main__, cls_name)(app, *args)` という形は
        206_ の計測で確定している。
        自前ボタンに無害な spec を持たせておく意味は、
        mod 無しで押されたときここが害の無いクラスを起こすからなので、
        そこも再現する。
        """
        entry = self.buttons[button_index]
        text = entry.get("text")
        self.pressed_by_game.append(text)
        data = entry["spec"].to_dict()
        cls = getattr(sys.modules["__main__"], data["cls_name"], None)
        if cls is None:
            return None
        return self.process_choice(cls(self, *data["args"]), text)


# 派生元は名前ではなくこの表から引く。
# **`sys.modules['__main__']` は直接実行時にはこのテスト自身**なので、
# `main.InstantaleApp = app_cls` がここのグローバル名を書き換えてしまう。
# 素朴に `type("InstantaleApp", (InstantaleApp,), {})` と書くと
# 2回目以降は「前回の派生クラス」から派生し、
# フックの層が積み上がって同じ処理が何度も走る。
BASES = {"app": InstantaleApp, "board": DisplayQuestChoice,
         "start": ConversationStartManager, "end": ConversationEndManager}


class FakeClock:
    def __init__(self):
        self.intervals = []
        self.onces = []

    def schedule_interval(self, callback, timeout):
        self.intervals.append(callback)

    def schedule_once(self, callback, timeout=0):
        self.onces.append(callback)

    def tick(self, times=1):
        for _ in range(times):
            self.intervals = [cb for cb in self.intervals if cb(0.3) is not False]

    def run_onces(self):
        # once が once を積むことがあるので、積まれなくなるまで回す。
        for _ in range(8):
            pending, self.onces = self.onces, []
            if not pending:
                return
            for callback in pending:
                callback(0.0)

    def settle(self, times=3):
        """見張り -> 予約 -> 見張り … の連鎖を落ち着くまで進める。"""
        for _ in range(times):
            self.run_onces()
            self.tick()
        self.run_onces()


def install_fake_hud():
    """`scripts.hud.new_hud.InstanTaleHUD` を差し込む（型で探されるので型だけ要る）。"""
    name = "scripts.hud.new_hud"
    module = types.ModuleType(name)

    class InstanTaleHUD:
        def __init__(self):
            self.painted = []

        def update_button_texts(self, instance, value):
            self.painted.append(list(value))

    module.InstanTaleHUD = InstanTaleHUD
    sys.modules[name] = module
    return InstanTaleHUD


def install_fake_kivy():
    clock = FakeClock()
    kivy = types.ModuleType("kivy")
    kivy_clock = types.ModuleType("kivy.clock")
    kivy_clock.Clock = clock
    sys.modules["kivy"] = kivy
    sys.modules["kivy.clock"] = kivy_clock
    sys.modules.pop("kivy.app", None)
    return clock


class FakeCtx(BaseCtx):
    def __init__(self, out_dir):
        self.out_dir = out_dir
        # 本番と同じく**別のフォルダ**にする（ローダの `state_dir`）。
        # 同じ場所を指すと、状態を out/ に書く mod が検証を素通りする。
        self.state_dir = os.path.join(out_dir, "state")
        self.hooks = {}
        self.errors = []
        # 読んだファイル名。
        # 会話のたびに控えを読み直していないかを数えるのに使う。
        self.reads = []
        # 本物の ctx.mod_name と同じく MOD のフォルダ名（窓口に名乗る持ち主名）
        self.mod_name = os.path.basename(os.path.dirname(MOD))

    def log(self, msg):
        pass

    def read_json(self, path, default=None):
        self.reads.append(os.path.basename(path))
        return ml.read_json(path, default, report=self.log_exc)


def load_mod(path=MOD, name="quest_offer_mod"):
    spec = importlib.util.spec_from_file_location(name, path,
                                            submodule_search_locations=[os.path.dirname(path)])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def install(hooks, targets):
    """フックを本番と同じ形（メソッドの差し替え）でクラスに載せる。

    `targets` は `(フック名, 載せる先のクラス, メソッド名)`。
    **載せる先は毎回作り直した派生クラス**にする（前のテストで差し替えたものを持ち越さない）。
    """
    for target, owner, name in targets:
        hook = hooks.get(target)
        if hook is None:
            continue
        original = getattr(owner, name)

        def make(hook=hook, original=original):
            def method(self, *args, **kwargs):
                return hook(original, self, *args, **kwargs)
            return method

        setattr(owner, name, make())


def talk_buttons(partner_id):
    """会話画面のボタン。実測では「会話を終了する」1個だけ。"""
    return [{"text": "会話を終了する",
             "spec": PhaseSpec("ConversationEndManager",
                               [partner_id, "user", "<行動: 会話を終了する>"])}]


def facility_buttons():
    return [{"text": "会話する", "spec": PhaseSpec("DisplayTalkChoice", [])},
            {"text": "出る", "spec": PhaseSpec("MovePhaseManager", ["20", "134", "7"])}]


def setup(history=None, partner="62", in_conversation=True,
          party=(), own_quest=True):
    """mod を適用し、NPC 62 と会話している状態の app を返す。

    `own_quest` が真なら、NPC 62 が出した未完了の依頼（50）をこの町に置く。
    「依頼を受ける」は相手の依頼が掲示板に在るときだけ出る。
    """
    # クラスは毎回作り直す。
    # `__main__` に載せるのは mod が
    # `getattr(__main__, 名前)` で引くため（本番と同じ形）。
    app_cls = type("InstantaleApp", (BASES["app"],), {})
    board_cls = type("DisplayQuestChoice", (BASES["board"],), {})
    start_cls = type("ConversationStartManager", (BASES["start"],), {})
    end_cls = type("ConversationEndManager", (BASES["end"],), {})
    main = sys.modules["__main__"]
    main.InstantaleApp = app_cls
    main.DisplayQuestChoice = board_cls
    main.ConversationStartManager = start_cls
    main.ConversationEndManager = end_cls
    main.QuestChoiceManager = QuestChoiceManager
    main.JustSetButtonToNormalPhase = JustSetButtonToNormalPhase
    main.PhaseSpec = PhaseSpec

    choices.reset()
    # 関所（窓口の包み・modnpc の頼み文の包み）は1つの世代に1枚なので、
    # ctx を作り直すたびに忘れさせる（残すと2回目の ctx に包みが渡らない）。
    gates.reset_all()
    if hasattr(sys, modnpc.INSTALLED_ATTR):
        delattr(sys, modnpc.INSTALLED_ATTR)
    mod = load_mod()
    ctx = FakeCtx(os.path.join(HERE, os.pardir, os.pardir, "out", "test"))
    mod.apply(ctx)
    install(ctx.hooks, (
        ("__main__:InstantaleApp.refresh_choice_buttons", app_cls,
         "refresh_choice_buttons"),
        ("__main__:InstantaleApp.on_button_press", app_cls, "on_button_press"),
        ("__main__:DisplayQuestChoice.update_button_display", board_cls,
         "update_button_display"),
        ("__main__:ConversationStartManager.__init__", start_cls, "__init__"),
        ("__main__:ConversationEndManager.finish_conversation", end_cls,
         "finish_conversation"),
    ))

    quests = {"39": Quest(id="39", quest_title="水底の警備", difficulty=39,
                          client_name="名も無い誰か", neighboring_settlement_id="7"),
              "43": Quest(id="43", quest_title="霧の追跡", difficulty=43,
                          client_name="名も無い誰か", neighboring_settlement_id="7")}
    if own_quest:
        quests["50"] = Quest(id="50", quest_title="書類の配達", difficulty=50,
                             client_name="テストNPC D", neighboring_settlement_id="7")
    # `profile` を持たせる。
    # 片付いた依頼の注入は、この素のプロフィールの後ろへ足す形になる。
    characters = {"62": Character(id="62", name="テストNPC D",
                                  profile="堅実な町の事務官。"),
                  # 別の相手。片付いた依頼の持ち主を取り違えないかを見る。
                  "63": Character(id="63", name="テストNPC E",
                                  profile="無口な鍛冶屋。")}
    areas = {"7": Area("7", "テストの町A")}
    app = app_cls(World(characters, quests, areas))
    app.game_variables["party"] = ["player"] + [str(m) for m in party]
    # 現在地は **id の文字列**で持たせる（`302_` の実測。
    # エリアのオブジェクトを直接持っているとは限らない）。
    app.player = Character(id="player", name="テストプレイヤー", current_area="7")
    # 会話の書き起こし（「この話から依頼を作る」の材料）。
    app.current_conversation_history = history if history is not None else []
    if in_conversation:
        # ゲームと同じ経路で会話に入る。
        # ここで mod が相手を控える。
        app.process_choice(start_cls(app, partner), "テストNPC D")
        app.buttons = talk_buttons(partner)
    return mod, ctx, app


def index_of(app, action):
    """窓口が組んだこの MOD のボタンの位置（offer=依頼を受ける / generate=この話から依頼を作る）。"""
    label = {"offer": LABELS.OFFER_LABEL, "generate": LABELS.GENERATE_LABEL}[action]
    label = LABELS.t(label)       # 英語の画面の場面では訳の文言（日本語では原文のまま）
    for i, entry in enumerate(app.buttons):
        if choices.ours(entry) and str(entry.get("text") or "").startswith(label):
            return i
    return -1


HUD = install_fake_hud()
clock = install_fake_kivy()
from instantale_modloader import choices  # noqa: E402
LABELS = load_mod()
MARK = LABELS.MARK

# ============================================================ 設置
print("=== ボタンの設置 ===")

mod, ctx, app = setup()
app.refresh_choice_buttons()
check("会話画面に「依頼を受ける」が出る", index_of(app, "offer") >= 0,
      [b["text"] for b in app.buttons])
check("「会話を終了する」の手前に入る", index_of(app, "offer") == len(app.buttons) - 2,
      [b["text"] for b in app.buttons])
check("自前ボタンの spec は無害な既存クラス",
      app.buttons[index_of(app, "offer")]["spec"].cls_name
      == "JustSetButtonToNormalPhase")
check("文言で「話を切り上げる」と分かる",
      "切り上げ" in app.buttons[index_of(app, "offer")]["text"],
      app.buttons[index_of(app, "offer")]["text"])
before = len(app.buttons)
app.refresh_choice_buttons()
check("並べ直しても増えない", len(app.buttons) == before, len(app.buttons))

mod, ctx, app = setup(in_conversation=False)
app.buttons = facility_buttons()
app.refresh_choice_buttons()
check("施設の選択肢には出さない（既定 OFFER_SITES=conversation のみ）",
      index_of(app, "offer") < 0, [b["text"] for b in app.buttons])

mod, ctx, app = setup(in_conversation=False)
app.buttons = [{"text": "【39】水底の警備",
                "spec": PhaseSpec("QuestChoiceManager", ["*unknown*", "39"])}]
app.refresh_choice_buttons()
check("依頼一覧そのものには出ない（入れ子にならない）", index_of(app, "offer") < 0)

# ============================================================ 押下
print("=== 押下の横取り ===")

mod, ctx, app = setup()
app.refresh_choice_buttons()
result = app.on_button_press(index_of(app, "offer"))
check("ゲームの押下処理には渡さない", result is None, result)
check("process_choice に自前フェーズを渡す（ローダの Screen.run_phase が作る使い捨てのフェーズ）",
      any(name == "_RunPhase" for name, _t in app.process_choice_calls),
      app.process_choice_calls)

mod, ctx, app = setup()
app.refresh_choice_buttons()
app.on_button_press(len(app.buttons) - 1)      # 「会話を終了する」
check("印の無いボタンは素通しする", app.pressed_by_game == ["会話を終了する"],
      app.pressed_by_game)
check("素通しならゲームがマネージャを組んで実行する", app.ended, app.ended)

# ============================================================ 会話を閉じてから開く
print("=== 会話を閉じてから掲示板を開く ===")

clock = install_fake_kivy()
mod, ctx, app = setup()
app.refresh_choice_buttons()
app.on_button_press(index_of(app, "offer"))
check("押した時点ではまだ掲示板を開かない", app.opened_board == 0)
check("ConversationEndManager を通す", app.ended, app.ended)
check("end_text を別の記述に差し替える",
      app.ended and app.ended[0] != "<行動: 会話を終了する>", app.ended)
check("差し替えた end_text に理由が入る",
      app.ended and "依頼" in app.ended[0], app.ended)
check("会話状態が落ちる", not app.in_conversation)
clock.settle()
check("閉じた後で掲示板が開く", app.opened_board == 1, app.opened_board)
check("エラーを出していない", not ctx.errors, ctx.errors)

# 会話が既に終わっている経路（施設側から入った場合）。
clock = install_fake_kivy()
mod, ctx, app = setup(in_conversation=False)
app.buttons = facility_buttons()
app.refresh_choice_buttons()
# 会話画面ではないので設置もされない（既定は会話中だけ）。
check("会話していなければ ConversationEndManager は通さない", not app.ended)

# ============================================================ 描画
print("=== 描画（refresh だけでは塗り替わらない） ===")

history = [{"role": "user", "content": "この辺りで妙な噂を聞いたが"},
           {"role": "assistant", "content": "……霧の夜に人が消えるのです"}]

clock = install_fake_kivy()
mod, ctx, app = setup(history=history)
app.refresh_choice_buttons()
hud_before = len(app.hud.painted)
app.on_button_press(index_of(app, "offer"))
check("押下と同じ流れの中では塗らない（次のフレームに回す）",
      len(app.hud.painted) == hud_before, app.hud.painted)
clock.settle()
check("HUD の update_button_texts を直接呼ぶ", len(app.hud.painted) > hud_before,
      app.hud.painted)
check("display_button_load も通す", app.loaded, app.loaded)
check("塗った内容が to_display_buttons と一致する",
      app.hud.painted and app.hud.painted[-1] == app.to_display_buttons,
      (app.hud.painted[-1:], app.to_display_buttons))

# ============================================================ 掲示板の絞り込み
print("=== 掲示板の絞り込みと「この話から依頼を作る」 ===")

clock = install_fake_kivy()
mod, ctx, app = setup(history=history)
app.refresh_choice_buttons()

# 「この話から依頼を作る」が出るのは**会話画面**。
# 掲示板ではない会話画面に置けば会話を閉じずに生成でき、
# 掲示板は「既にある依頼を選ぶ場所」に徹せる。
generate = [b for b in app.buttons if choices.ours(b) and b["text"].startswith(LABELS.GENERATE_LABEL)]
check("会話メニューに「この話から依頼を作る」が出る", generate,
      [b["text"] for b in app.buttons])
check("依頼人の名前が文言に入る",
      generate and "テストNPC D" in generate[0]["text"],
      generate[0]["text"] if generate else None)

app.on_button_press(index_of(app, "offer"))
clock.settle()
quest_buttons = [b for b in app.buttons
                 if b["spec"].cls_name == "QuestChoiceManager"]
check("会話から開くと、その NPC 発でない依頼は間引かれる", not quest_buttons,
      [b["text"] for b in app.buttons])
check("掲示板には「この話から依頼を作る」を出さない",
      index_of(app, "generate") < 0,
      [b["text"] for b in app.buttons])
check("掲示板をいじった後も HUD を塗り直す", app.hud.painted, app.hud.painted)

texts = [b["text"] for b in app.buttons]
check("ゲームの「クエストを探す」は出さない", "クエストを探す" not in texts, texts)
check("他の MOD が掲示板に足したボタンも出さない", "掲示板メモ" not in texts, texts)
check("戻り道は残る",
      any(b["spec"].cls_name == "JustSetButtonToNormalPhase" for b in app.buttons),
      texts)
check("戻り道はゲーム自身のものをそのまま使う", "戻る" in texts, texts)

# **読み込み順が後ろの MOD ほど外側**なので、
# その追加はこちらの間引きより後に起きる。
# 次のフレームの掛け直しで落ちること。
app.buttons.append({"text": "後から足されたボタン",
                    "spec": PhaseSpec("JustSetButtonToNormalPhase", []),
                    "late_mod_mark": "x"})
# ボタンを出したい MOD は必ず描画経路を通る。
# そこで掛け直す。
app.refresh_choice_buttons(reset_page=True)
clock.settle()
texts = [b["text"] for b in app.buttons]
check("後から足されたボタンも次のフレームで落ちる",
      "後から足されたボタン" not in texts, texts)

check("相手の依頼だけに絞って開く掲示板には、依頼を作らせない印を付ける",
      type(app.last_function).__name__ == "DisplayQuestChoice"
      and getattr(app.last_function, quest_generation.AS_IS_ATTR, False) is True, app.last_function)

# 会話が無ければ「作る」は出さない（押した先で失敗するボタンを見せない）。
clock = install_fake_kivy()
mod, ctx, app = setup(history=[])
app.refresh_choice_buttons()
app.on_button_press(index_of(app, "offer"))
clock.settle()
check("会話が無ければ「この話から依頼を作る」は出さない",
      index_of(app, "generate") < 0,
      [b["text"] for b in app.buttons])

# ゲーム本来の掲示板（DisplayQuestChoice を直接押した）なら1件も間引かない。
clock = install_fake_kivy()
mod, ctx, app = setup(history=history, in_conversation=False)
app.buttons = [{"text": "クエスト掲示板", "spec": PhaseSpec("DisplayQuestChoice", [])}]
app.on_button_press(0)
clock.settle()
kept = [b for b in app.buttons if b["spec"].cls_name == "QuestChoiceManager"]
check("ゲーム本来の掲示板は全件のまま", len(kept) == 2, [b["text"] for b in app.buttons])
texts = [b["text"] for b in app.buttons]
check("ゲーム本来の掲示板では「クエストを探す」も残る",
      "クエストを探す" in texts, texts)
check("ゲーム本来の掲示板では他 MOD のボタンも残る", "掲示板メモ" in texts, texts)

# ゲームが受注を断った（疲労）。掲示板は並ばず、施設のボタンのまま並べ直される。
clock = install_fake_kivy()
mod, ctx, app = setup(history=history)
app.refresh_choice_buttons()
board_cls = sys.modules["__main__"].DisplayQuestChoice
refused = board_cls.update_button_display
board_cls.update_button_display = lambda self: (
    setattr(self.app, "buttons", facility_buttons()),
    self.app.refresh_choice_buttons(reset_page=True))
try:
    app.on_button_press(index_of(app, "offer"))
    clock.settle()
    texts = [b["text"] for b in app.buttons]
    check("掲示板でなければ施設のボタンを間引かない",
          texts == [b["text"] for b in facility_buttons()], texts)
finally:
    board_cls.update_button_display = refused
# 絞り込みが残っていると、次に開いた掲示板まで会話の相手で絞られる。
board_cls(app).update_button_display()
clock.settle()
kept = [b for b in app.buttons if b["spec"].cls_name == "QuestChoiceManager"]
check("掲示板でなければ絞り込みを解く（次の掲示板は全件）", len(kept) == 2,
      [b["text"] for b in app.buttons])

# 会話から開いた掲示板で依頼を押し、受注画面から戻ると、絞り込みは残っている（受注画面の押下では解かない）。
# その後でほかの MOD が窓口で組んだボタン（302 の「ここで別れる」など）を押した。
# この MOD のボタンと取り違えると絞り込みが解けず、次の掲示板が会話の相手で絞られる。
clock = install_fake_kivy()
mod, ctx, app = setup(history=history)
app.refresh_choice_buttons()
app.on_button_press(index_of(app, "offer"))
clock.settle()
app.buttons = [{"text": "【39】水底の警備", "spec": PhaseSpec("QuestChoiceManager", ["*unknown*", "39"])}]
app.on_button_press(0)                                   # 掲示板の依頼を押した
app.buttons = [{"text": "やめる", "spec": PhaseSpec("JustSetButtonToNormalPhase", [])}]
app.on_button_press(0)                                   # 受注画面の「やめる」
app.buttons = talk_buttons("62") + [{"text": "ここで別れる", "spec": PhaseSpec("JustSetButtonToNormalPhase", []),
                                     choices.CHOICE_KEY: {"owner": "302_party_action", "choice": None, "under": None}}]
app.on_button_press(len(app.buttons) - 1)
board_cls = sys.modules["__main__"].DisplayQuestChoice
board_cls(app).update_button_display()
clock.settle()
kept = [b for b in app.buttons if b["spec"].cls_name == "QuestChoiceManager"]
check("ほかの MOD の窓口のボタンを押しても絞り込みを解く（次の掲示板は全件）", len(kept) == 2,
      [b["text"] for b in app.buttons])

# ============================================================ 依頼 id の読み取り
print("=== spec からの読み取り（語彙を知らずに済ませる） ===")

mod, ctx, app = setup()
entry = {"text": "【39】水底の警備",
         "spec": PhaseSpec("QuestChoiceManager", ["*unknown vocabulary*", "39"])}
from instantale_modloader import ui as _ui
check("quest_type の語彙を知らなくても id は args[1] から読める",
      (_ui.spec_args(entry) or [None, None])[1] == "39", _ui.spec_args(entry))

# ================================================ セーブから戻った残骸との二重化
print("=== タイトル戻り・再注入後の残骸 ===")

# `PhaseSpec.to_dict()` がセーブに書くのは text と
# spec だけで、**印は落ちる**（実セーブ8件で確認。GAME.md §2.2）。
# タイトルへ戻る・ロード・再注入のあとは「印の無い自分のボタン」が復元されているので、
# 印だけで重複を見ていると同じボタンが2つ並ぶ。
def stale(text):
    """セーブから復元された自前ボタン（印が落ちている）。"""
    return {"text": text, "spec": PhaseSpec("JustSetButtonToNormalPhase", [])}

mod, ctx, app = setup(history=history)
app.buttons = ([stale("この話から依頼を作る（事務官エドガー）"),
                stale("依頼を受ける（話を切り上げる）")] + talk_buttons("62"))
app.refresh_choice_buttons(reset_page=True)
texts = [b["text"] for b in app.buttons]
check("残骸と合わせて二重にならない",
      texts.count("依頼を受ける（話を切り上げる）") == 1, texts)
check("生成ボタンも二重にならない",
      len([t for t in texts if t.startswith("この話から依頼を作る")]) == 1, texts)
check("残った方は窓口のボタン（押せば効く）",
      all(choices.ours(b) for b in app.buttons
          if b["text"].startswith(("依頼を受ける", "この話から依頼を作る"))), texts)
check("会話を終了するは残る", "会話を終了する" in texts, texts)

# ゲーム側の同名ボタンを巻き込まないこと。
# spec が違えば別物。
from instantale_modloader import ui as _ui
screen = _ui.Screen(ctx, lambda m: None, tag="t", mark=mod.MARK)
game = [{"text": "依頼を受ける", "spec": PhaseSpec("DisplayQuestChoice", [])}]
check("ゲーム側の同名ボタンは落とさない",
      screen.prune_stale(game, mod.OUR_LABELS) == [], game)

# 印を持たない Screen（`300_` のようにボタンを作らない MOD）では何もしない。
nomark = _ui.Screen(ctx, lambda m: None, tag="t", mark=None)
victims = [stale("依頼を受ける（話を切り上げる）")]
check("印を持たない Screen では何も落とさない",
      nomark.prune_stale(victims, mod.OUR_LABELS) == [], victims)

# **他の MOD の印が付いていたら残骸ではない。**
# セーブに焼かれるのは text と spec だけ ＝ 復元された残骸は印を1つも持たない。
# 逆に印があれば、いま誰かが挿した生きているボタンなので触ってはいけない。
# ここを見ないと、`302_` が `309_`（役場の罰金）の確認画面からキャンセルを消すことになる（同じ文言・違う印のキー。
# VERIFICATION_LOG.md §2.31）。
foreign = {"text": "依頼を受ける（話を切り上げる）", "mod_pardon_action": "cancel",
           "spec": PhaseSpec("JustSetButtonToNormalPhase", [])}
other = [dict(foreign)]
check("他の MOD の印が付いたボタンは落とさない",
      screen.prune_stale(other, mod.OUR_LABELS) == [], other)
check("marked_by_a_mod が他人の印を見つける",
      _ui.Screen.marked_by_a_mod(foreign) is True, foreign)
check("印の無い残骸は marked_by_a_mod に引っかからない",
      _ui.Screen.marked_by_a_mod(stale("依頼を受ける")) is False)

# ============================================================ 302_ との共存
print("=== 302_ との共存 ===")

party_mark = "mod_party_action"            # 版4までの 302_ の印（ほかの MOD の印の付いたボタン）

mod, ctx, app = setup()
app.buttons = talk_buttons("62") + [{"text": "ここで別れる",
                                     "spec": PhaseSpec("JustSetButtonToNormalPhase", []),
                                     party_mark: "confirm"}]
app.on_button_press(len(app.buttons) - 1)
check("302_ のボタンはこちらでは素通しになる",
      app.pressed_by_game == ["ここで別れる"], app.pressed_by_game)

# ============================================================ 311_ の人物像
# mod どうしは import せず**同じファイルを読む**ことで繋がる（TECH.md §3.2.3）。
# ここで見るのは「在れば添える」「無ければ何も足さない」の2つ。
print("=== 311_ が覚えた人物像 ===")

GEN_TARGET = "scripts.llm.llm_manager_world_generate:random_quest_generator"


def press_generate(ctx_obj, app_obj, keyword=False, shapes=None):
    """「この話から依頼を作る」を押し、生成側へ渡った `area_description` を返す。

    **本物と同じ入れ子にする。**
    `random_quest_generator` はゲーム自身の
    `generate_random_quest()` の内側で走るので、
    その外から呼んでも遅い ― 生成が終わった時点で mod は印を使い切って
    `None` に戻している。
    `keyword=True` ならゲームがキーワードで呼んだ形にし、`shapes` に `orig` が受けた形を控える。
    """
    seen = {}
    board_cls = sys.modules["__main__"].DisplayQuestChoice
    original = board_cls.generate_random_quest

    def orig(*args, **kwargs):
        if shapes is not None:
            shapes.append((len(args), sorted(kwargs)))
        seen["area"] = kwargs["area_description"] if "area_description" in kwargs else args[4]
        return {"quest_title": "こぼれ話の依頼", "client_name": "テストNPC D"}

    def generate_random_quest(self):
        if keyword:
            ctx_obj.hooks[GEN_TARGET](orig, world_overview="世界の概要", settlement_name="テストの町A",
                                      settlement_overview="町の概要",
                                      settlement_structure_description="町の構造",
                                      area_description="エリアの説明", quest_difficulty=41)
        else:
            ctx_obj.hooks[GEN_TARGET](orig, "世界の概要", "テストの町A", "町の概要",
                                      "町の構造", "エリアの説明", 41)
        return original(self)

    board_cls.generate_random_quest = generate_random_quest
    try:
        app_obj.refresh_choice_buttons()
        app_obj.on_button_press(index_of(app_obj, "generate"))
        clock.settle()
    finally:
        board_cls.generate_random_quest = original
    return seen.get("area", "")


def seed_persona(state_dir, record):
    """`311_` が書くのと同じ場所・同じ形で控えを置く（`state/npc_profiles/`）。"""
    path = os.path.join(state_dir, mod.NPC_MEMORY_DIRNAME,
                        ml.state.world_filename("テスト世界"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"62": record}, ensure_ascii=False))
    return path


mod, ctx, app = setup(history=history)
persona_path = seed_persona(ctx.state_dir, {
    "name": "テストNPC D", "profile": "石橋を叩いて渡る町の事務官。",
    "about_player": "腕は認めているが、まだ全幅の信頼は置いていない。"})
try:
    area = press_generate(ctx, app)
    check("依頼人の人物像が生成プロンプトに載る",
          "石橋を叩いて渡る町の事務官。" in area, area[-400:])
    check("その人物から見た冒険者の記録も載る",
          "まだ全幅の信頼は置いていない。" in area, area[-400:])
    check("人物像は会話の記録より後ろに置く",
          "石橋を叩いて渡る" in area
          and area.index("会話の記録") < area.index("石橋を叩いて渡る"),
          area[-400:])
    check("人物像を依頼の中身にしないよう釘を刺す",
          "依頼の中身にしてはならない" in area, area[-400:])
finally:
    os.remove(persona_path)

# `311_` を入れていない（＝ファイルが無い）ときは、何も足さずに通ること。
mod, ctx, app = setup(history=history)
area = press_generate(ctx, app)
check("311_ が無ければ会話の記録だけを添える", "会話の記録" in area, area[-300:])
check("311_ が無くても人物像の節は足さない",
      "過去の会話から分かっていること" not in area, area[-300:])

# ゲームがキーワードで呼んでも、受けた形のまま `area_description` だけを差し替える（版8）。
mod_kw, ctx_kw, app_kw = setup(history=history)
shapes = []
area_kw = press_generate(ctx_kw, app_kw, keyword=True, shapes=shapes)
check("キーワードで呼ばれても会話の記録を添える",
      area_kw.startswith("エリアの説明") and "会話の記録" in area_kw, area_kw[-300:])
check("  → 受けた形のまま渡す（位置に直さない）",
      shapes == [(0, ["area_description", "quest_difficulty", "settlement_name",
                      "settlement_overview", "settlement_structure_description",
                      "world_overview"])], shapes)
with io.open(os.path.join(ctx.state_dir, mod.CLIENTS_BASENAME), encoding="utf-8") as fh:
    made = json.load(fh).get(ml.state.playthrough_key(app)) or {}
check("作った依頼の依頼人は周回の鍵（世界×主人公）の下に控える",
      any(record.get("npc_id") == "62" for record in made.values()), made)
saved = app.save_data_dict["quests"]
newest = max(saved, key=int) if saved else None
check("依頼人の上書きはセーブ側（`save_data_dict['quests']`）にも届く",
      newest is not None and saved[newest].get("client_name") == "テストNPC D", saved)
check("雛形（`world_dict['quests']`）には書かない",
      app.world_dict["quests"] == {}, app.world_dict["quests"])

# 生成を待つ間に別のセーブが開かれた（世界の実体が替わり、増えた依頼はそちらに入る）
mod, ctx, app = setup(history=history)
clients_path = os.path.join(ctx.state_dir, mod.CLIENTS_BASENAME)
clients_before = io.open(clients_path, encoding="utf-8").read() if os.path.isfile(clients_path) else None
board_cls = sys.modules["__main__"].DisplayQuestChoice
plain_generate = board_cls.generate_random_quest


def generate_after_load(self):
    app.world = copy.copy(app.world)
    app.world.quests = dict(app.world.quests)
    app.texts = []
    return plain_generate(self)


board_cls.generate_random_quest = generate_after_load
try:
    app.refresh_choice_buttons()
    app.on_button_press(index_of(app, "generate"))
    clock.settle()
finally:
    board_cls.generate_random_quest = plain_generate
newest = app.world.quests[max(app.world.quests, key=int)]
check("別のセーブが開かれたら、増えた依頼の依頼人を書き換えず、控えにも足さない",
      newest.client_name == "テスト依頼人A"
      and (io.open(clients_path, encoding="utf-8").read() if os.path.isfile(clients_path) else None) == clients_before,
      newest.client_name)
check("  → 本文にも掲示板にも出さず、待機表示だけを解く",
      app.texts == [] and app.opened_board == 0 and app.is_button_enabled is not False and not ctx.errors,
      (app.texts, app.opened_board, ctx.errors))

# 40字を超える名前の相手。依頼人の名前を切って「…」付きでセーブに書かない。
mod_long, ctx_long, app_long = setup(history=history)
long_client = "古き森の誓いを継ぐ者にして七つの丘を渡り歩いた放浪の吟遊詩人たる長い名のテストNPC"
app_long.world.characters["62"].name = long_client
press_generate(ctx_long, app_long)
saved_long = app_long.save_data_dict["quests"]
newest_long = max(saved_long, key=int) if saved_long else None
check("40字を超える名前でも依頼人の名前を切らずに書く",
      newest_long is not None and saved_long[newest_long].get("client_name") == long_client,
      saved_long.get(newest_long))

# 生成の後の読み直しで投げた回。生成中の印と待機表示を残さない。
print("=== 生成の途中で投げても後始末は通る ===")
mod, ctx, app = setup(history=history)
board_cls = sys.modules["__main__"].DisplayQuestChoice
original_generate = board_cls.generate_random_quest
real_sort_key = _ui.id_sort_key


def generate_then_break(self):
    result = original_generate(self)

    def broken(_value):
        raise RuntimeError("quest ids unreadable")
    _ui.id_sort_key = broken          # 生成の後の並べ直しで投げる
    return result


board_cls.generate_random_quest = generate_then_break
try:
    app.refresh_choice_buttons()
    app.on_button_press(index_of(app, "generate"))
    clock.settle()
finally:
    board_cls.generate_random_quest = original_generate
    _ui.id_sort_key = real_sort_key
check("フェーズの例外は記録に残り、ゲームの側へ抜けない",
      any("phase 'generate' failed" in e for e in ctx.errors), ctx.errors)
check("待機表示が解ける", getattr(app, "is_button_enabled", None) is True,
      getattr(app, "is_button_enabled", None))
app.refresh_choice_buttons()
check("生成中の印が残らない（依頼を作るボタンがまた足される）",
      index_of(app, "generate") >= 0, [b.get("text") for b in app.buttons])

# ================================== 片付いた依頼を依頼人との会話に伝える
# 会話のプロンプトには依頼の結末が入る欄が無い（GAME.md §2.25）ので、
# `character_instance` の複製の `profile` に添える。
# ここで見るのは「載る条件」「載せない条件」「世界を書き換えないこと」の3つ。
print("=== 片付いた依頼を会話に伝える ===")

CONV_TARGETS = (
    "scripts.llm.llm_manager:conversation_facilitator",
    "scripts.llm.llm_manager:conversation_facilitator_after_retrieval",
    "scripts.llm.llm_manager:conversation_facilitator_in_quest",
    "scripts.llm.llm_manager:conversation_starter",
    "scripts.llm.llm_manager:conversation_starter_in_quest")


def install_fake_llm_manager():
    """会話5関数を持つ `scripts.llm.llm_manager` を差し込む。

    ローダの `modnpc` の関所は、いま差し込まれている素の関数の署名で引数を名前に直す。
    モジュールが無いと素通りするので、先頭4引数の並び（GAME.md §2.25）だけ揃えて置く。
    """
    name = "scripts.llm.llm_manager"
    module = sys.modules.get(name) or types.ModuleType(name)
    for target in CONV_TARGETS:
        def site(messages, character_life_log, player, character_instance,
                 *args, **kwargs):
            return "返答"
        setattr(module, target.split(":", 1)[1], site)

    # 依頼を終えたと言われたときの決まりを足す2本は、実物の引数の名前を持たせる（recon の signatures.json）。
    def facilitator(messages, character_life_log, player, character_instance, worldview=None, world_story=None,
                    area_residency=None, area_achievements=None, response_list=None, negotiate=None,
                    response_prompt_instruction=None, **kwargs):
        return "返答"

    def after_retrieval(messages, character_life_log, player, character_instance, worldview=None, world_story=None,
                        area_residency=None, area_achievements=None, response_list=None,
                        response_prompt_instruction=None, **kwargs):
        return "返答"
    module.conversation_facilitator = facilitator
    module.conversation_facilitator_after_retrieval = after_retrieval
    sys.modules[name] = module


install_fake_llm_manager()


def clients_path(ctx_obj):
    return os.path.join(ctx_obj.state_dir, mod.CLIENTS_BASENAME)


def clear_clients(ctx_obj):
    """前の回の控えを消す。残すと他の節の絞り込みが変わる。"""
    path = clients_path(ctx_obj)
    if os.path.isfile(path):
        os.remove(path)


def seed_client(ctx_obj, app_obj, quest_id, npc_id, npc_name):
    """`301_` 自身が書くのと同じ形で「この依頼はこの NPC 発」を置く。

    **`load_clients` は最初の1回で写しを持つ**ので、
    置くのは会話を1回も通す前にすること。
    """
    path = clients_path(ctx_obj)
    data = {}
    if os.path.isfile(path):
        with io.open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    data.setdefault(ml.state.playthrough_key(app_obj), {})[str(quest_id)] = {
        "npc_id": str(npc_id), "npc_name": npc_name}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, ensure_ascii=False))


def add_quest(app_obj, quest_id, title, status, client_name="名も無い誰か"):
    app_obj.world.quests[str(quest_id)] = Quest(
        id=str(quest_id), quest_title=title, difficulty=10,
        client_name=client_name, neighboring_settlement_id="7",
        config={"status": status})


def talk_once(ctx_obj, app_obj, npc, target=CONV_TARGETS[0], as_kwarg=False):
    """会話5関数の1本をローダの `modnpc` の関所越しに1回呼ぶ。

    先頭4引数の並びは5本とも同じ（GAME.md §2.25）。
    返すのは「元の関数に何が渡ったか」と「何回呼ばれたか」。
    """
    seen = {"npc": None, "calls": 0}

    def orig(messages, character_life_log, player, character_instance,
             *args, **kwargs):
        seen["calls"] += 1
        seen["npc"] = character_instance
        return "返答"

    hook = ctx_obj.hooks[target]
    if as_kwarg:
        hook(orig, [], [], app_obj.player, character_instance=npc)
    else:
        hook(orig, [], [], app_obj.player, npc)
    return seen


def profile_seen(seen):
    return getattr(seen["npc"], "profile", "") or ""


def client_part(body):
    """プロフィールのうち、依頼人として伝える節（噂の節より前）。"""
    if LABELS.COMPLETED_HEADING not in body:
        return ""
    part = body[body.index(LABELS.COMPLETED_HEADING):]
    return part.split("\n\n", 1)[0]


mod, ctx, app = setup()
check("会話5関数すべてに modnpc の関所が立つ",
      all(target in ctx.hooks for target in CONV_TARGETS),
      [t for t in CONV_TARGETS if t not in ctx.hooks])
check("会話の notes を modnpc の全員向けの層に登録する",
      any(layer.get("owner") == "301_quest_from_conversation"
          and callable(layer.get("notes"))
          for layer in modnpc.layers_for("any-id")),
      [layer.get("owner") for layer in modnpc.layers_for("any-id")])

# -- 片付いた依頼が載る。未完了と、別の相手の依頼は載らない。
mod, ctx, app = setup()
clear_clients(ctx)
add_quest(app, "50", "瘴霧の夜警", "completed")
add_quest(app, "51", "水路の見張り", "incomplete")
add_quest(app, "52", "鍛冶場の火事", "completed")
seed_client(ctx, app, "50", "62", "テストNPC D")
seed_client(ctx, app, "51", "62", "テストNPC D")
seed_client(ctx, app, "52", "63", "テストNPC E")   # 別の相手の依頼
try:
    npc = app.world.characters["62"]
    seen = talk_once(ctx, app, npc)
    body = profile_seen(seen)
    check("片付いた依頼が会話のプロフィールに載る",
          mod.COMPLETED_HEADING in body and "瘴霧の夜警" in body, body)
    check("未完了の依頼は載せない", "水路の見張り" not in body, body)
    check("別の相手が出した依頼は依頼人の節に載せない", "鍛冶場の火事" not in client_part(body), body)
    check("元のプロフィールを残す", "堅実な町の事務官。" in body, body)
    check("元の関数は1回だけ呼ぶ", seen["calls"] == 1, seen["calls"])
    check("渡すのは複製で、世界の人物そのものではない",
          seen["npc"] is not npc)
    check("世界の人物そのものは書き換えない",
          npc.profile == "堅実な町の事務官。", npc.profile)
    check("完了しているという事実として書く", "完了済み" in body, body[-200:])
    check("記憶と食い違ったらこちらを取れと言う", "食い違" in body, body[-200:])
    check("話題を切り出せとは指示しない",
          "切り出す必要は無い" in body and "切り出すこと" not in body, body[-200:])

    # 会話は1ターンに何度も回る。そのたびに控えを読み直さないこと。
    before = ctx.reads.count(mod.CLIENTS_BASENAME)
    for _ in range(4):
        talk_once(ctx, app, npc)
    check("会話のたびに控えを読み直さない",
          ctx.reads.count(mod.CLIENTS_BASENAME) == before,
          ctx.reads.count(mod.CLIENTS_BASENAME))

    # `character_instance` が kwargs で来る経路。
    seen = talk_once(ctx, app, npc, as_kwarg=True)
    check("character_instance が kwargs でも差し替える",
          mod.COMPLETED_HEADING in profile_seen(seen), profile_seen(seen))

    # 外側の mod（`311_`）が既に複製へ足している場合。
    # **受け取ったものを複製する**ので、あちらの層が残る。
    outer = copy.copy(npc)
    outer.profile = npc.profile + "\n\n【会話から形成された追加プロフィール】\n慎重。"
    body = profile_seen(talk_once(ctx, app, outer))
    check("外側の mod が足したプロフィールを消さない",
          "【会話から形成された追加プロフィール】" in body
          and mod.COMPLETED_HEADING in body
          and body.index("追加プロフィール") < body.index(mod.COMPLETED_HEADING),
          body)

    # 相手を変えると、その相手の依頼だけになる（取り違えの裏返し）。
    body = profile_seen(talk_once(ctx, app, app.world.characters["63"]))
    check("相手が変わればその相手の依頼だけが載る",
          "鍛冶場の火事" in client_part(body) and "瘴霧の夜警" not in client_part(body), body)

    # 依頼をひとつも出していない相手。
    stranger = Character(id="64", name="通りすがり", profile="旅の商人。")
    app.world.characters["64"] = stranger
    seen = talk_once(ctx, app, stranger)
    check("依頼を出していない相手には依頼人の節を足さない",
          mod.COMPLETED_HEADING not in profile_seen(seen), profile_seen(seen))
    check("エラーを出していない", not ctx.errors, ctx.errors)
finally:
    clear_clients(ctx)

# -- `.id` が `world.characters` の鍵と食い違う世界。
# 鍵と同じ値かは先頭の1体でしか確かめられていない（GAME.md §2.7）ので、
# 素のオブジェクトが届いた回は同一性で引いた答えを採る。
mod, ctx, app = setup()
clear_clients(ctx)
add_quest(app, "55", "灯台の点検", "completed")
seed_client(ctx, app, "55", "62", "テストNPC D")
try:
    liar = app.world.characters["62"]
    liar.id = "999"          # 鍵は "62" のまま
    body = profile_seen(talk_once(ctx, app, liar))
    check("id が鍵と食い違うなら同一性で引いた方を採る", "灯台の点検" in body, body)
finally:
    app.world.characters["62"].id = "62"
    clear_clients(ctx)

# -- 依頼人の名前が一致するだけでも拾う（掲示板の絞り込みと同じ規則）。
mod, ctx, app = setup()
clear_clients(ctx)
add_quest(app, "53", "橋の修繕", "completed", client_name="テストNPC D")
try:
    body = profile_seen(talk_once(ctx, app, app.world.characters["62"]))
    check("控えが無くても依頼人名の一致で拾う", "橋の修繕" in body, body)
finally:
    clear_clients(ctx)

# -- 件数の上限。
mod, ctx, app = setup()
clear_clients(ctx)
for number in range(5):
    add_quest(app, 60 + number, "片付いた依頼{}".format(number), "completed",
              client_name="テストNPC D")
told = mod.MAX_COMPLETED_TOLD
try:
    mod.MAX_COMPLETED_TOLD = 2
    body = profile_seen(talk_once(ctx, app, app.world.characters["62"]))
    check("件数の上限を超えて並べない", body.count("・") == 2, body)
    # 残すのは id の大きい方＝後に作られた依頼。
    # 辞書順だと "10" < "9" になるので、数として並べていることも見る。
    check("残すのは新しい方", "片付いた依頼3" in body and "片付いた依頼4" in body
          and "片付いた依頼0" not in body, body)
    mod.MAX_COMPLETED_TOLD = 0
    seen = talk_once(ctx, app, app.world.characters["62"])
    check("0 件にすると何も足さない",
          mod.COMPLETED_HEADING not in profile_seen(seen), profile_seen(seen))
finally:
    mod.MAX_COMPLETED_TOLD = told
    clear_clients(ctx)

# -- 設定で切る。
mod, ctx, app = setup()
clear_clients(ctx)
add_quest(app, "54", "水門の点検", "completed", client_name="テストNPC D")
tell = mod.TELL_COMPLETED_QUESTS
try:
    mod.TELL_COMPLETED_QUESTS = False
    npc = app.world.characters["62"]
    seen = talk_once(ctx, app, npc)
    check("設定を切ると素通しする",
          seen["npc"] is npc and mod.COMPLETED_HEADING not in profile_seen(seen),
          profile_seen(seen))
    check("切っても元の関数は1回だけ呼ぶ", seen["calls"] == 1, seen["calls"])
finally:
    mod.TELL_COMPLETED_QUESTS = tell
    clear_clients(ctx)

# ================================== 依頼人の控えは周回の鍵で持つ
# 依頼の id は同じ世界で主人公を作り直すと振り直されるので、控えは世界×主人公の鍵で持つ
# （TECH.md §5.4）。世界名だけの鍵の分は遊んでいる主人公のものとして移す。
# 別の主人公の周回が在る世界では移さない。
# ほかの検査が残した控えと混ざらないよう、ここだけの世界名で見る。
print("=== 依頼人の控えは周回の鍵 ===")

MOVE_WORLD = "移行の検査世界"
MOVE_MINE = MOVE_WORLD + ml.state.PLAYTHROUGH_SEP + "テストプレイヤー"
MOVE_OTHER = MOVE_WORLD + ml.state.PLAYTHROUGH_SEP + "前の主人公"
MOVE_OLD = {"70": {"npc_id": "62", "npc_name": "テストNPC D"}}
MOVE_ELSE = {"1": {"npc_id": "9", "npc_name": "よその人"}}


def write_clients(ctx_obj, data):
    path = clients_path(ctx_obj)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, ensure_ascii=False))


def read_clients(ctx_obj):
    with io.open(clients_path(ctx_obj), encoding="utf-8") as fh:
        return json.load(fh)


def move_setup(data):
    """移行の検査用の世界で、控えを `data` にしてから mod を当てる。"""
    mod_obj, ctx_obj, app_obj = setup()
    app_obj.world_dict["world_data"]["world_name"] = MOVE_WORLD
    add_quest(app_obj, "70", "古井戸の調べ", "completed")
    write_clients(ctx_obj, data)
    return mod_obj, ctx_obj, app_obj


# -- 世界名だけの分を移し、元の鍵を消す。並びは保つ。
mod, ctx, app = move_setup({"よその世界": MOVE_ELSE, MOVE_WORLD: MOVE_OLD,
                            "後ろの世界": MOVE_ELSE})
try:
    body = profile_seen(talk_once(ctx, app, app.world.characters["62"]))
    data = read_clients(ctx)
    check("世界名だけの分を周回の鍵へ移す", data.get(MOVE_MINE) == MOVE_OLD, data)
    check("世界名だけの鍵は消す", MOVE_WORLD not in data, list(data))
    check("鍵の並びを保つ（世界名の位置に周回の鍵）",
          list(data) == ["よその世界", MOVE_MINE, "後ろの世界"], list(data))
    check("移した控えで依頼人を引ける", "古井戸の調べ" in body, body)
    check("移した後もエラーを出さない", not ctx.errors, ctx.errors)
finally:
    clear_clients(ctx)

# -- 同じ世界の別の主人公からは、移した控えが見えない。
mod, ctx, app = move_setup({MOVE_MINE: MOVE_OLD})
try:
    app.player.name = "前の主人公"
    body = profile_seen(talk_once(ctx, app, app.world.characters["62"]))
    check("別の主人公は前の主人公の依頼人の控えを引かない",
          "古井戸の調べ" not in client_part(body), body)
finally:
    clear_clients(ctx)

# -- 控えの中に同じ世界の別の主人公の周回が在れば移さない。
mod, ctx, app = move_setup({MOVE_WORLD: MOVE_OLD, MOVE_OTHER: MOVE_ELSE})
try:
    body = profile_seen(talk_once(ctx, app, app.world.characters["62"]))
    data = read_clients(ctx)
    check("控えに別の主人公の周回が在れば移さない",
          data.get(MOVE_WORLD) == MOVE_OLD and MOVE_MINE not in data, data)
    check("移さなかった世界名だけの分は引かない", "古井戸の調べ" not in client_part(body), body)
finally:
    clear_clients(ctx)

# -- state\ のどこかに同じ世界の別の主人公の周回のファイルが在れば移さない。
other_dir = os.path.join(ctx.state_dir, "quest_offer_test_other")
other_file = os.path.join(other_dir, ml.state.world_filename(MOVE_OTHER))
mod, ctx, app = move_setup({MOVE_WORLD: MOVE_OLD})
try:
    os.makedirs(other_dir, exist_ok=True)
    with io.open(other_file, "w", encoding="utf-8") as fh:
        fh.write("{}")
    mark = os.path.getsize(os.path.join(ctx.out_dir, mod.LOG_BASENAME)) \
        if os.path.isfile(os.path.join(ctx.out_dir, mod.LOG_BASENAME)) else 0
    talk_once(ctx, app, app.world.characters["62"])
    talk_once(ctx, app, app.world.characters["62"])
    data = read_clients(ctx)
    check("別の主人公の周回のファイルが在れば移さない",
          data.get(MOVE_WORLD) == MOVE_OLD and MOVE_MINE not in data, data)
    log_path = os.path.join(ctx.out_dir, mod.LOG_BASENAME)
    with io.open(log_path, encoding="utf-8", errors="replace") as fh:
        fh.seek(mark)
        written = fh.read()
    check("移さなかった理由を1回だけ残す",
          written.count("left the clients of the world-only key") == 1, written)
finally:
    if os.path.isfile(other_file):
        os.remove(other_file)
    if os.path.isdir(other_dir) and not os.listdir(other_dir):
        os.rmdir(other_dir)
    clear_clients(ctx)

# -- 主人公の名が読めなければ世界名だけの鍵のまま（前と同じ）。
mod, ctx, app = move_setup({MOVE_WORLD: MOVE_OLD})
try:
    app.player.name = ""
    body = profile_seen(talk_once(ctx, app, app.world.characters["62"]))
    data = read_clients(ctx)
    check("主人公の名が読めなければ世界名だけの鍵で引く", "古井戸の調べ" in body, body)
    check("主人公の名が読めなければ移さない", list(data) == [MOVE_WORLD], data)
finally:
    clear_clients(ctx)

# ============================== 仲間になっている NPC は依頼人にしない
# 同行している相手に依頼を出してもらうと、
# 受注した時点でその相手はもう隣に居る（依頼人が現地へ付いて来る形になる）。
# 名簿の読み方はローダ任せ（`ui.party_ids`。GAME.md §2.8）。
print("=== 仲間は依頼人にしない ===")


def log_since(ctx_obj, mark):
    """`quest_offer.log` に mark 以降で書かれた分。書かなかったことも見たい。"""
    path = os.path.join(ctx_obj.out_dir, mod.LOG_BASENAME)
    if not os.path.isfile(path):
        return ""
    with io.open(path, encoding="utf-8", errors="replace") as fh:
        fh.seek(mark)
        return fh.read()


def log_mark(ctx_obj):
    path = os.path.join(ctx_obj.out_dir, mod.LOG_BASENAME)
    return os.path.getsize(path) if os.path.isfile(path) else 0


# 同行している相手との会話。
mod, ctx, app = setup(history=history, party=["62"])
app.refresh_choice_buttons()
check("同行者には「依頼を受ける」を出さない", index_of(app, "offer") < 0,
      [b.get("text") for b in app.buttons])
check("同行者には「この話から依頼を作る」も出さない",
      index_of(app, "generate") < 0, [b.get("text") for b in app.buttons])
check("会話を終了するは残る",
      any(mlui.spec_cls_name(b) == "ConversationEndManager" for b in app.buttons),
      [b.get("text") for b in app.buttons])

# 同行していない相手なら今までどおり。
mod, ctx, app = setup(history=history, party=["63"])
app.refresh_choice_buttons()
check("同行していない相手には今までどおり出す", index_of(app, "offer") >= 0,
      [b.get("text") for b in app.buttons])

# 主人公が閉じ込められている間（牢の中の会話。ローダの窓口 `confinement`）は出さない。
# 依頼を受ければ牢から出られてしまう（336 の同房の囚人との会話で起きた）。
from instantale_modloader import confinement as _confinement   # noqa: E402
_confinement.reset()
_confinement.declare("336_test", None, lambda app: "牢の中")
try:
    mod, ctx, app = setup(history=history, party=["63"])
    app.refresh_choice_buttons()
    check("閉じ込められている間は「依頼を受ける」を出さない", index_of(app, "offer") < 0,
          [b.get("text") for b in app.buttons])
    check("閉じ込められている間は「この話から依頼を作る」も出さない",
          index_of(app, "generate") < 0, [b.get("text") for b in app.buttons])
    check("閉じ込められていても会話を終了するは残る",
          any(mlui.spec_cls_name(b) == "ConversationEndManager" for b in app.buttons),
          [b.get("text") for b in app.buttons])
finally:
    _confinement.reset()
mod, ctx, app = setup(history=history, party=["63"])
app.refresh_choice_buttons()
check("閉じ込めが解ければ今までどおり出す", index_of(app, "offer") >= 0,
      [b.get("text") for b in app.buttons])

# 別の用件を頼んでいる相手（338 の街の人の頼み。ローダの窓口 `quest_clients.hold`）とは、同じ話の依頼を2つ作らせない。
from instantale_modloader import quest_clients as _quest_clients   # noqa: E402
_quest_clients.hold("338_test", ctx, lambda app, npc_id: "a plea" if npc_id == "62" else None)
try:
    app.refresh_choice_buttons()
    check("頼みごとの相手には「この話から依頼を作る」を出さない", index_of(app, "generate") < 0,
          [b.get("text") for b in app.buttons])
    check("頼みごとの相手でも「依頼を受ける」は出す", index_of(app, "offer") >= 0,
          [b.get("text") for b in app.buttons])
finally:
    _quest_clients.withdraw_hold("338_test")
app.refresh_choice_buttons()
check("頼みごとが済めば「この話から依頼を作る」を出す", index_of(app, "generate") >= 0,
      [b.get("text") for b in app.buttons])

# 依頼人にならない相手（事件のあいだだけ居る人物など。ローダの窓口 `quest_clients` の `decline`）には出さない。
# 依頼を作っても、相手が居なくなれば依頼人の居ない依頼が残る。
from instantale_modloader import quest_clients as _quest_clients   # noqa: E402
_asked = []
_quest_clients.decline("9xx_test", None, lambda app, npc_id: _asked.append(npc_id) or "事件の人物")
try:
    mod, ctx, app = setup(history=history, party=["63"])
    app.refresh_choice_buttons()
    check("依頼人にならない相手には「この話から依頼を作る」を出さない",
          index_of(app, "generate") < 0, [b.get("text") for b in app.buttons])
    check("依頼人にならない相手には「依頼を受ける」も出さない", index_of(app, "offer") < 0,
          [b.get("text") for b in app.buttons])
    check("聞くのは会話の相手の id（文字列）", bool(_asked) and set(_asked) == {"62"}, _asked)
    check("会話を終了するは残る",
          any(mlui.spec_cls_name(b) == "ConversationEndManager" for b in app.buttons),
          [b.get("text") for b in app.buttons])
finally:
    _quest_clients.withdraw_decline("9xx_test")
mod, ctx, app = setup(history=history, party=["63"])
app.refresh_choice_buttons()
check("断る登録が下がれば今までどおり出す", index_of(app, "generate") >= 0 and index_of(app, "offer") >= 0,
      [b.get("text") for b in app.buttons])

# 会話を閉じても書き起こしを控えない（施設側から拾えないようにする）。
mod, ctx, app = setup(history=history, party=["62"])
app.refresh_choice_buttons()
mark = log_mark(ctx)
end = mlui.find_spec_button(app.buttons, "ConversationEndManager")
app.on_button_press(app.buttons.index(end))
clock.settle()
written = log_since(ctx, mark)
check("同行者の会話は控えない", "remembered talk" not in written, written[-200:])
check("控えなかった理由が残る", "party member" in written, written[-200:])

# 設定を切れば仲間からも受けられる。
mod, ctx, app = setup(history=history, party=["62"])
excluded = mod.EXCLUDE_PARTY_MEMBERS
try:
    mod.EXCLUDE_PARTY_MEMBERS = False
    app.refresh_choice_buttons()
    check("設定を切ると仲間にも出す", index_of(app, "offer") >= 0,
          [b.get("text") for b in app.buttons])
finally:
    mod.EXCLUDE_PARTY_MEMBERS = excluded

# 仲間との会話中のセーブを読んだ途中。人物はほぼ空（相手が居ない）で、名簿もまだ空。
# 仲間かどうかを見分けられないので出さない。セーブから戻った依頼の選択肢も落とす（VERIFICATION.md §3.102）。
mod, ctx, app = setup(history=history, party=["62"])
app.refresh_choice_buttons()
loading = app.world.characters
app.world.characters = {"63": loading["63"]}
app.game_variables["party"] = []
app.buttons = talk_buttons("62")
app.buttons[0:0] = [{"text": "依頼を受ける（話を切り上げる）", "spec": PhaseSpec("JustSetButtonToNormalPhase", []),
                     MARK: "offer"},
                    {"text": "この話から依頼を作る", "spec": PhaseSpec("JustSetButtonToNormalPhase", []),
                     MARK: "generate"}]
mark = log_mark(ctx)
app.refresh_choice_buttons()
check("人物が揃う前は「依頼を受ける」を出さない", index_of(app, "offer") < 0,
      [b.get("text") for b in app.buttons])
check("人物が揃う前は「この話から依頼を作る」も出さない", index_of(app, "generate") < 0,
      [b.get("text") for b in app.buttons])
check("前の版の印の付いた依頼のボタンは落とした記録が残る", "with the older mark" in log_since(ctx, mark),
      log_since(ctx, mark)[-200:])
app.world.characters = loading
app.game_variables["party"] = ["player", "62"]
app.refresh_choice_buttons()
check("揃った後も仲間には出さない", index_of(app, "offer") < 0 and index_of(app, "generate") < 0,
      [b.get("text") for b in app.buttons])
app.game_variables["party"] = ["player"]
app.refresh_choice_buttons()
check("揃った後、仲間でなければ出す", index_of(app, "offer") >= 0,
      [b.get("text") for b in app.buttons])
# 設定を切っていても、揃うまでは待つ（揃う前に足すと「この話から依頼を作る」に相手の名前が付かない）。
mod, ctx, app = setup(history=history, party=["62"])
loading = app.world.characters
app.world.characters = {"63": loading["63"]}
excluded = mod.EXCLUDE_PARTY_MEMBERS
try:
    mod.EXCLUDE_PARTY_MEMBERS = False
    app.refresh_choice_buttons()
    check("設定を切っても人物が揃う前は出さない", index_of(app, "offer") < 0,
          [b.get("text") for b in app.buttons])
    app.world.characters = loading
    app.refresh_choice_buttons()
    check("設定を切ると揃った後は仲間にも名前付きで出す",
          index_of(app, "offer") >= 0 and index_of(app, "generate") >= 0
          and "テストNPC D" in app.buttons[index_of(app, "generate")]["text"],
          [b.get("text") for b in app.buttons])
finally:
    mod.EXCLUDE_PARTY_MEMBERS = excluded

# 名簿がどこにも無い世界。**消す側に倒さない**。
mod, ctx, app = setup(history=history)
del app.game_variables
app.refresh_choice_buttons()
check("名簿が読めなくてもボタンは消さない", index_of(app, "offer") >= 0,
      [b.get("text") for b in app.buttons])
check("名簿が読めなくてもエラーにしない", not ctx.errors, ctx.errors)

# ================================================ ロードで再開した会話の相手
# ロードで会話の途中から再開すると `ConversationStartManager.__init__` は通らない。
# 相手は開始の控えではなく、ゲームが持っている `in_conversation` から引く。
print("=== ロードで再開した会話の相手 ===")


def generate_label(app_obj):
    entry = [b for b in app_obj.buttons if choices.ours(b) and b["text"].startswith(LABELS.GENERATE_LABEL)]
    return entry[0]["text"] if entry else None


def resume_conversation(app_obj, partner, talk):
    """会話中に保存したセーブを開いた状態にする（開始の処理は通らない）。"""
    app_obj.in_conversation = partner
    app_obj.buttons = talk_buttons(partner)
    app_obj.current_conversation_history = talk


def end_talk(app_obj):
    end = mlui.find_spec_button(app_obj.buttons, "ConversationEndManager")
    app_obj.on_button_press(app_obj.buttons.index(end))
    clock.settle()


# 62 と話し終えて控えが残った後、63 との会話中のセーブを開く。
clock = install_fake_kivy()
mod, ctx, app = setup(history=history)
app.refresh_choice_buttons()
end_talk(app)
resume_conversation(app, "63", history)
app.refresh_choice_buttons()
label = generate_label(app)
check("再開した会話では画面の相手の名前が出る",
      label is not None and "テストNPC E" in label, label)
check("前に話した相手の名前は出ない",
      label is None or "テストNPC D" not in label, label)

# 再開した会話に履歴が無ければ、前の相手との話に落とさない。
clock = install_fake_kivy()
mod, ctx, app = setup(history=history)
app.refresh_choice_buttons()
end_talk(app)
resume_conversation(app, "63", [])
app.refresh_choice_buttons()
check("会話中は前の相手との控えに落とさない", generate_label(app) is None,
      [b.get("text") for b in app.buttons])

# 62 と会話中のままタイトルへ戻り（終了処理は通らない）、63 との会話中のセーブを開く。
clock = install_fake_kivy()
mod, ctx, app = setup(history=history)
resume_conversation(app, "63", history)
app.refresh_choice_buttons()
label = generate_label(app)
check("開始の控えが古くても画面の相手を取る",
      label is not None and "テストNPC E" in label, label)

# 控えた話は別の世界では使わない（id は世界ごとに振られる）。
for world_name, expect in (("テスト世界", True), ("別のテスト世界", False)):
    clock = install_fake_kivy()
    mod, ctx, app = setup(history=history)
    sites = mod.OFFER_SITES
    try:
        mod.OFFER_SITES = ("facility",)
        app.refresh_choice_buttons()
        end_talk(app)
        app.world_dict["world_data"]["world_name"] = world_name
        app.buttons = facility_buttons()
        app.refresh_choice_buttons()
        mark = log_mark(ctx)
        app.on_button_press(index_of(app, "offer"))
        clock.settle()
    finally:
        mod.OFFER_SITES = sites
    written = log_since(ctx, mark)
    check("控えた話で絞るのは同じ世界だけ（{}）".format(world_name),
          ("filtering for" in written) == expect, written[-200:])

print("=== 「依頼を受ける」は相手の依頼が掲示板に在るときだけ ===")
from instantale_modloader import board as loader_board  # noqa: E402
from instantale_modloader import quest_claims as loader_claims  # noqa: E402
from instantale_modloader import quest_clients as loader_clients  # noqa: E402


class LiveCtx:
    def superseded(self):
        return False


def reset_windows():
    loader_board.reset()
    loader_claims.reset()
    loader_clients.reset()


def offer_shown(app_obj):
    app_obj.refresh_choice_buttons()
    return index_of(app_obj, "offer") >= 0


reset_windows()
clock = install_fake_kivy()
mod, ctx, app = setup(history=history, own_quest=False)
clear_clients(ctx)
check("相手の依頼が無ければ「依頼を受ける」を出さない", not offer_shown(app), [b["text"] for b in app.buttons])
check("相手の依頼が無くても「この話から依頼を作る」は出す", index_of(app, "generate") >= 0,
      [b["text"] for b in app.buttons])

mod, ctx, app = setup(history=history)
check("相手の依頼がこの町の掲示板に在れば出す", offer_shown(app), [b["text"] for b in app.buttons])
app.world.quests["50"].config = {"status": "completed"}
check("相手の依頼が片付いていれば出さない", not offer_shown(app), [b["text"] for b in app.buttons])
mod, ctx, app = setup(history=history)
app.world.quests["50"].neighboring_settlement_id = "8"
check("相手の依頼がほかの町の掲示板なら出さない", not offer_shown(app), [b["text"] for b in app.buttons])
mod, ctx, app = setup(history=history)
loader_board.declare_kept_off("336_test", LiveCtx(), lambda a: ["50"])
check("掲示板に出さない依頼（窓口 board）しか無ければ出さない", not offer_shown(app),
      [b["text"] for b in app.buttons])
reset_windows()

# ほかの MOD が依頼人を置いた依頼（窓口 quest_clients）。押した先の絞り込みも同じ依頼を残す。
clock = install_fake_kivy()
mod, ctx, app = setup(history=history, own_quest=False)
loader_clients.declare("336_test", LiveCtx(), lambda a: [{"quest": 39, "npc_id": 62}])
check("ほかの MOD が依頼人を置いた依頼でも出す", offer_shown(app), [b["text"] for b in app.buttons])
app.on_button_press(index_of(app, "offer"))
clock.settle()
kept = [ui_spec_args[1] for ui_spec_args in
        (b["spec"].args for b in app.buttons if b["spec"].cls_name == "QuestChoiceManager")]
check("絞り込んだ掲示板にもその依頼が残る", kept == ["39"], [b["text"] for b in app.buttons])
reset_windows()

print("=== 街で片付けた依頼を噂として伝える ===")
mod, ctx, app = setup(own_quest=False)
clear_clients(ctx)
add_quest(app, 70, "灯台の修理", "completed")
app.world.quests["70"].request_summary = "港の灯台が嵐で壊れた。直してほしい。\n詳しくは灯台守に。"
add_quest(app, 71, "黒羽屋の金庫", "completed")
app.world.quests["71"].request_summary = "商家の金庫から帳簿を持ち出してほしい。\n\n【裏の仕事：強盗】報酬は表の相場の8倍。"
add_quest(app, 72, "隣町の護衛", "completed")
app.world.quests["72"].neighboring_settlement_id = "8"
add_quest(app, 73, "ライバルの獲物", "completed")
add_quest(app, 74, "まだの依頼", "incomplete")
loader_board.declare_kept_off("336_test", LiveCtx(), lambda a: ["71"])
loader_claims.declare("354_test", LiveCtx(), lambda a: [
    {"quest": "73", "area": "7", "title": "ライバルの獲物", "by": "ガラン", "state": loader_claims.DONE, "day": 1}])
town_heading = mod.TOWN_HEADING.format(player="テストプレイヤー")


def section(body, heading):
    if heading not in body:
        return ""
    return body[body.index(heading):].split("\n\n", 1)[0]


body = profile_seen(talk_once(ctx, app, app.world.characters["63"]))
town, secret = section(body, town_heading), section(body, mod.SECRET_HEADING)
check("街で片付いた依頼を噂の節に載せる", "灯台の修理" in town, body)
check("要約の頭の1行を添える", "港の灯台が嵐で壊れた。直してほしい。" in town and "灯台守" not in town, town)
check("掲示板に出さない依頼は誰の仕業かを伏せた節に載せる", "黒羽屋の金庫" in secret and "黒羽屋" not in town, body)
check("伏せる節の頭には主人公の名前を出さない", "テストプレイヤー" not in mod.SECRET_HEADING, mod.SECRET_HEADING)
check("MOD が足した【…】の注記は載せない", "裏の仕事" not in body and "8倍" not in body, body)
check("ほかの町の依頼は載せない", "隣町の護衛" not in body, body)
check("主人公以外が片付けた依頼（窓口 quest_claims）は載せない", "ライバルの獲物" not in body, body)
check("未完了の依頼は載せない", "まだの依頼" not in body, body)
check("依頼人の節は足さない（この相手の依頼は無い）", mod.COMPLETED_HEADING not in body, body)

# 裏の仕事の依頼人（窓口 quest_clients）は、依頼人として知っている。噂の側には回さない。
loader_clients.declare("336_test", LiveCtx(), lambda a: [{"quest": "71", "npc_id": "63"}])
body = profile_seen(talk_once(ctx, app, app.world.characters["63"]))
check("裏の仕事の依頼人には依頼人の節で伝える",
      "黒羽屋の金庫" in client_part(body) and mod.SECRET_HEADING not in body, body)
loader_clients.reset()

app.game_variables["party"] = ["player", "63"]
body = profile_seen(talk_once(ctx, app, app.world.characters["63"]))
check("同行している相手には噂を足さない", town_heading not in body and mod.SECRET_HEADING not in body, body)
app.game_variables["party"] = ["player"]

add_quest(app, 75, "橋の補修", "completed")
mod.MAX_TOWN_TOLD = 1
try:
    body = profile_seen(talk_once(ctx, app, app.world.characters["63"]))
    town = section(body, town_heading)
    check("件数の上限まで、新しいものから載せる", "橋の補修" in town and "灯台の修理" not in town, town)
    # 依頼名はプロンプトの材料なので切らない（英語の長い名前が 60 字で欠けていた）。
    long_title = "Escort the salt caravan through the flooded marsh road before the toll bridge closes at dusk"
    add_quest(app, 76, long_title, "completed")
    body = profile_seen(talk_once(ctx, app, app.world.characters["63"]))
    town = section(body, town_heading)
    check("60 字を超える依頼名も噂の節に全文で載せる",
          len(long_title) > 60 and long_title in town and "…" not in town, town)
finally:
    mod.MAX_TOWN_TOLD = 3
mod.TELL_TOWN_QUESTS = False
try:
    body = profile_seen(talk_once(ctx, app, app.world.characters["63"]))
    check("設定を切ると噂を足さない", town_heading not in body and mod.SECRET_HEADING not in body, body)
finally:
    mod.TELL_TOWN_QUESTS = True
reset_windows()

print("=== 依頼から戻った後の会話 ===")

END_TARGET = "__main__:QuestEndManager.execute"
FINISH_TARGET = "__main__:ConversationEndManager.finish_conversation"
QUIET = "切り出す必要は無い"


def returning(party=()):
    """62 と話した後で依頼に出る前の状態を作る。控えは空から始める。"""
    mod_obj, ctx_obj, app_obj = setup(own_quest=False, in_conversation=False, party=party)
    clear_clients(ctx_obj)
    store = getattr(sys, mod_obj.RETURNS_STORE_ATTR)
    key = store.playthrough(app_obj)
    path = store.path(key)
    if os.path.isfile(path):
        os.remove(path)
    store._buckets.clear()
    app_obj.world.days_elapsed = 100
    app_obj.world.characters["62"].current_log = ["<会話>依頼の前に話した。"]
    app_obj.world.characters["63"].current_log = []
    return mod_obj, ctx_obj, app_obj


def end_quest(ctx_obj, app_obj, quest_id=None):
    """依頼を終える。受けた形のまま元の処理へ渡るかも見る。"""
    app_obj.current_quest_data = app_obj.world.quests.get(str(quest_id)) if quest_id is not None else None
    seen = []
    holder = type("Manager", (), {})()
    holder.app = app_obj
    ctx_obj.hooks[END_TARGET](lambda self, *a, **k: seen.append((self, a, k)), holder, "帰還する")
    check("元の処理へ1回渡る", seen == [(holder, ("帰還する",), {})], seen)
    app_obj.current_quest_data = None


def finish_talk(ctx_obj, app_obj, npc_id):
    holder = type("Manager", (), {})()
    holder.app = app_obj
    app_obj.in_conversation = str(npc_id)
    ctx_obj.hooks[FINISH_TARGET](lambda self, *a, **k: None, holder)
    app_obj.in_conversation = False


def body_of(ctx_obj, app_obj, npc_id, target=CONV_TARGETS[0]):
    return profile_seen(talk_once(ctx_obj, app_obj, app_obj.world.characters[str(npc_id)], target=target))


def opening_of(ctx_obj, app_obj, npc_id, target=CONV_TARGETS[3]):
    """第一声のリクエストの `messages` の最後の文。"""
    seen = []
    given = [{"role": "user", "content": "<行動: 話しかける>"}]

    def orig(messages, *args, **kwargs):
        seen.append(messages)
        return "返答"
    ctx_obj.hooks[target](orig, given, [], app_obj.player, app_obj.world.characters[str(npc_id)])
    check("渡された messages そのものは書き換えない", given[0]["content"] == "<行動: 話しかける>", given)
    return seen[0][-1]["content"]


def rule_of(ctx_obj, app_obj, npc_id, target=CONV_TARGETS[0]):
    """返事のリクエストの `response_prompt_instruction`。"""
    seen = []
    at = 10 if target.endswith(":conversation_facilitator") else 9

    def orig(*args, **kwargs):
        seen.append(kwargs["response_prompt_instruction"] if "response_prompt_instruction" in kwargs else args[at])
        return "返答"
    args = [[], [], app_obj.player, app_obj.world.characters[str(npc_id)]] + [None] * (at - 4) + ["元の決まり"]
    ctx_obj.hooks[target](orig, *args)
    return seen[0]


# -- 出発前に話していた相手だけに伝わる。依頼の題は書かない。
mod, ctx, app = returning()
add_quest(app, "70", "別の街の用事", "completed")
app.world.quests["70"].neighboring_settlement_id = "8"
try:
    check("依頼の前は何も足さない", mod.ABSENCE_HEADING not in body_of(ctx, app, "62"))
    end_quest(ctx, app, "70")
    body = body_of(ctx, app, "62")
    check("出発前に話していた相手に離れていたことを伝える", mod.ABSENCE_HEADING in body, body)
    check("さっきの続きにしないと言う", "たった今の続きとして扱わない" in body, body)
    check("主人公の名前が入る", "テストプレイヤーは" in body, body)
    check("無関係な依頼の題は渡らない", "別の街の用事" not in body, body)
    check("話していない相手には足さない", mod.ABSENCE_HEADING not in body_of(ctx, app, "63"))
    opening = opening_of(ctx, app, "62")
    check("第一声に戻ってきた状況を足す", opening.startswith("<行動: 話しかける>") and "今戻ってきた" in opening, opening)
    check("第一声にも依頼の題は渡らない", "別の街の用事" not in opening, opening)
    check("話していない相手の第一声はそのまま", opening_of(ctx, app, "63") == "<行動: 話しかける>")
    app.world.characters["64"] = Character(id="64", name="初対面の人", profile="旅人。")
    check("初対面の相手には足さない", mod.ABSENCE_HEADING not in body_of(ctx, app, "64"))

    # -- 会話の間は何度回っても伝わり、話し終えたら消える。別の相手の分は残る。
    app.world.characters["65"] = Character(id="65", name="もう一人", profile="町人。", current_log=["話した。"])
    end_quest(ctx, app, "70")
    check("会話の2回目のリクエストにも伝わる", mod.ABSENCE_HEADING in body_of(ctx, app, "62"))
    finish_talk(ctx, app, "62")
    check("話し終えたら消える", mod.ABSENCE_HEADING not in body_of(ctx, app, "62"))
    check("別の相手の分は残る", mod.ABSENCE_HEADING in body_of(ctx, app, "65"))

    # -- 日付が変われば前の会話は人生ログへ移るので、足さない。
    app.world.days_elapsed = 101
    check("日付が変われば足さない", mod.ABSENCE_HEADING not in body_of(ctx, app, "65"))
    app.world.days_elapsed = 100

    # -- 起動し直しても残る。
    store = getattr(sys, mod.RETURNS_STORE_ATTR)
    store._buckets.clear()
    check("控えはファイルから読み直せる", mod.ABSENCE_HEADING in body_of(ctx, app, "65"))
    check("エラーなし", not ctx.errors, ctx.errors)

    # -- 同行している仲間には足さない。
    mod, ctx, app = returning(party=("62",))
    end_quest(ctx, app)
    check("同行した仲間には足さない", mod.ABSENCE_HEADING not in body_of(ctx, app, "62"))

    # -- 切れば足さない。
    mod, ctx, app = returning()
    mod.TELL_QUEST_ABSENCE = False
    end_quest(ctx, app)
    check("設定を切れば足さない", mod.ABSENCE_HEADING not in body_of(ctx, app, "62"))

    # -- 依頼人: 戻って最初の会話だけ「自分から切り出す必要は無い」を外す。
    mod, ctx, app = returning()
    add_quest(app, "71", "水門の点検", "completed")
    add_quest(app, "72", "昔の用事", "completed")
    add_quest(app, "73", "人の依頼", "completed")
    seed_client(ctx, app, "71", "62", "テストNPC D")
    seed_client(ctx, app, "72", "62", "テストNPC D")
    seed_client(ctx, app, "73", "63", "テストNPC E")
    part = client_part(body_of(ctx, app, "62"))
    check("依頼の前は切り出さなくてよいまま", QUIET in part, part)
    check("報酬と手続きのことを伝える", "報酬の受け取りまで済んで" in part and "手続きは要らない" in part, part)
    check("終えたと言われたら受ける", "テストプレイヤーが終えたと言えば" in part, part)
    end_quest(ctx, app, "71")
    part = client_part(body_of(ctx, app, "62"))
    check("戻って最初の会話では外す", "水門の点検" in part and QUIET not in part, part)
    opening = opening_of(ctx, app, "62")
    check("依頼人の第一声には依頼の題と結末を足す", "依頼「水門の点検」を片付け" in opening and "今戻ってきた" not in opening, opening)
    rule = rule_of(ctx, app, "62")
    check("返事の決まりを足す", rule.startswith("元の決まり") and "手続きを求めず" in rule, rule)
    rule = rule_of(ctx, app, "62", target=CONV_TARGETS[1])
    check("_after_retrieval にも足す", "早かったとは言わない" in rule, rule)
    other = client_part(body_of(ctx, app, "63"))
    check("別の依頼人はそのまま", "人の依頼" in other and QUIET in other, other)
    talks.declare_unnoticed("様子見の MOD", ctx, lambda app: True)
    finish_talk(ctx, app, "62")
    talks.declare_unnoticed("様子見の MOD", ctx, lambda app: False)
    part = client_part(body_of(ctx, app, "62"))
    check("様子を見ただけで閉じても、戻って最初の会話のまま", QUIET not in part
          and "依頼「水門の点検」を片付け" in opening_of(ctx, app, "62"), part)
    finish_talk(ctx, app, "62")
    part = client_part(body_of(ctx, app, "62"))
    check("話し終えたら元に戻る", "水門の点検" in part and QUIET in part, part)
    check("話し終えたら第一声もそのまま", opening_of(ctx, app, "62") == "<行動: 話しかける>")
    check("返事の決まりは残す（片付いた依頼を知らせている間）", "手続きを求めず" in rule_of(ctx, app, "62"))
    check("依頼人の控えは残る", "水門の点検" in part)

    # -- 放棄など、片付いていない依頼では外さない。
    mod, ctx, app = returning()
    add_quest(app, "74", "昔の用事", "completed")
    add_quest(app, "75", "諦めた用事", "incomplete")
    seed_client(ctx, app, "74", "62", "テストNPC D")
    seed_client(ctx, app, "75", "62", "テストNPC D")
    end_quest(ctx, app, "75")
    part = client_part(body_of(ctx, app, "62"))
    check("片付いていない依頼では外さない", QUIET in part, part)

    # -- 噂: 相手は増やさず、手続きが要らないことを足す。切り出さなくてよいは残す。
    mod, ctx, app = returning()
    add_quest(app, "76", "街の用事", "completed")
    end_quest(ctx, app, "76")
    body = body_of(ctx, app, "63")
    check("噂に手続きのことが入る", "街の用事" in body and "手続きは要らない" in body, body)
    check("噂では切り出さなくてよいのまま", QUIET in body, body)
    check("噂の相手に離れていたとは言わない", mod.ABSENCE_HEADING not in body, body)
    check("噂の相手にも返事の決まりを足す", "手続きを求めず" in rule_of(ctx, app, "63"))
    check("噂の相手の第一声はそのまま", opening_of(ctx, app, "63") == "<行動: 話しかける>")
    app.world.quests["76"].neighboring_settlement_id = "8"
    check("知らせていない相手には決まりを足さない", rule_of(ctx, app, "63") == "元の決まり", rule_of(ctx, app, "63"))
finally:
    clear_clients(ctx)

# ============================================================ 英語の画面
print("=== 英語の画面（ボタンの文言は lang/en.json で引く） ===")
from instantale_modloader import i18n    # noqa: E402

talk = [{"role": "user", "content": "この辺りで妙な噂を聞いたが"},
        {"role": "assistant", "content": "……霧の夜に人が消えるのです"}]
clock = install_fake_kivy()
mod, ctx, app = setup(history=talk)
with i18n.override("en"):
    app.refresh_choice_buttons()
    texts = [b["text"] for b in app.buttons if choices.ours(b)]
check("英語では受注のボタンが訳になる", "Take a quest (ends the talk)" in texts, texts)
check("英語では生成のボタンに名前を埋めた訳が出る",
      "Make a quest from this talk (テストNPC D)" in texts, texts)
app.refresh_choice_buttons()
texts = [b["text"] for b in app.buttons if choices.ours(b)]
check("日本語では原文のまま", "依頼を受ける（話を切り上げる）" in texts
      and "この話から依頼を作る（テストNPC D）" in texts, texts)
with i18n.override("en"):
    check("題の引けない依頼の呼び名も引ける", mod.t(mod.UNTITLED_QUEST) == "Untitled quest")

# ============================================================ 英語のプロンプト
print("=== 英語のプロンプト（ゲームの英語のプロンプトに入る文は英語。TECH.md §5.3） ===")
JA_FRAGMENTS = ("【この人物", "【この街で", "【これまでの会話", "<状況:", "casual_responseとして", "【この依頼の発端")
# 英語の文は MOD の lang/en.json（原文がキー。TECH.md §5.17）。
with io.open(os.path.join(os.path.dirname(MOD), "lang", "en.json"), encoding="utf-8") as _fh:
    EN = json.load(_fh)

# -- 日本語表示の文は前と同じ（定数の値を写して比べる）。
check("日本語の end_text は原文のまま",
      mod.end_text("ja") == mod.END_TEXT == "<行動: 依頼の話を切り出すため、会話を切り上げた>")
check("日本語の見出しは原文のまま",
      mod.prompt_text(mod.COMPLETED_HEADING)
      == "【この人物が出した依頼のうち、既に片付いているもの】")

# 足す文の言語はリクエストの言語（ローダの `modnpc` が渡す `info["lang"]`。包んだ会話の関数のモジュールの言語）で決まる。
# 英語の世界のゲームは英語のモジュールの会話関数を呼ぶので、英語のモジュールを置いてそちらの包みを呼ぶ。
EN_MANAGER = "scripts.llm.english.llm_manager"
EN_CONV_TARGETS = tuple(target.replace("scripts.llm.llm_manager:", EN_MANAGER + ":") for target in CONV_TARGETS)


def install_fake_english_llm_manager():
    """日本語用と同じ署名の会話5関数を、別の関数として英語のモジュールに置く（ローダが英語の対象にも包みを立てる）。"""
    japanese = sys.modules["scripts.llm.llm_manager"]
    english = types.ModuleType(EN_MANAGER)
    for target in CONV_TARGETS:
        attr = target.split(":", 1)[1]
        source = getattr(japanese, attr)
        setattr(english, attr, types.FunctionType(source.__code__, source.__globals__, attr,
                                                  source.__defaults__, source.__closure__))
    sys.modules[EN_MANAGER] = english


install_fake_english_llm_manager()
mod, ctx, app = returning()
add_quest(app, "71", "水門の点検", "completed")
add_quest(app, "76", "街の用事", "completed")
app.world.quests["76"].request_summary = ""
seed_client(ctx, app, "71", "62", "テストNPC D")
try:
    check("英語のモジュールの会話関数にも包みが立つ", all(target in ctx.hooks for target in EN_CONV_TARGETS),
          [target for target in EN_CONV_TARGETS if target not in ctx.hooks])
    with i18n.override("en"):
        check("英語の end_text", mod.end_text()
              == "<Action: Cut the conversation short to bring up a quest>", mod.end_text())
        end_quest(ctx, app, "71")
        body = body_of(ctx, app, "62", EN_CONV_TARGETS[0])
        check("英語の離れていた節", EN[mod.ABSENCE_HEADING] in body
              and "テストプレイヤー left this place for a while" in body, body)
        client_en = body[body.index(EN[mod.COMPLETED_HEADING]):].split("\n\n")[0] \
            if EN[mod.COMPLETED_HEADING] in body else ""
        check("英語の依頼人の節（戻って最初は切り出さなくてよいを外す）",
              client_en.startswith(EN[mod.COMPLETED_HEADING] + "\n- 水門の点検\n")
              and client_en.endswith("as the correct one."), body)
        check("日本語の文は入らない", not any(word in body for word in JA_FRAGMENTS), body)
        opening = opening_of(ctx, app, "62", EN_CONV_TARGETS[3])
        check("英語の第一声の状況", opening.endswith(
            "\n<Situation: テストプレイヤー has settled your quest \"水門の点検\", received the reward, and come back. "
            "As the client, say a first line that reflects that it has been settled. Do not say it was quick>"), opening)
        rule = rule_of(ctx, app, "62", EN_CONV_TARGETS[0])
        check("英語の返事の決まり", rule == "元の決まり\n" + EN[mod.REPORT_RULE].format(player="テストプレイヤー"), rule)
        town = body_of(ctx, app, "63", EN_CONV_TARGETS[0])
        check("英語の噂の節（要約が空なら区切りを落とす）",
              "【Quests テストプレイヤー is rumored to have settled in this town】\n" in town
              and "\n- 街の用事\n" in town, town)
        check("噂の節の日本語は入らない", not any(word in town for word in JA_FRAGMENTS), town)
        # 画面の言語が英語でも、日本語用のモジュールの会話（日本語のプロンプト）には日本語の文を足す
        ja_town = body_of(ctx, app, "63")
        check("画面が英語でも日本語のプロンプトには日本語の噂の節",
              mod.TOWN_HEADING.format(player="テストプレイヤー") in ja_town
              and "【Quests" not in ja_town, ja_town)
        finish_talk(ctx, app, "62")
        part = body_of(ctx, app, "62", EN_CONV_TARGETS[0])
        check("話し終えたら英語の切り出さなくてよいが付く",
              "as the correct one." + EN[mod.COMPLETED_QUIET] + "\n\n" in part, part)
    # 画面の言語が日本語でも、英語のモジュールの会話（英語のプロンプト）には英語の文を足す
    en_town = body_of(ctx, app, "63", EN_CONV_TARGETS[0])
    check("画面が日本語でも英語のプロンプトには英語の噂の節",
          "【Quests テストプレイヤー is rumored to have settled in this town】\n" in en_town
          and not any(word in en_town for word in JA_FRAGMENTS), en_town)
    end_quest(ctx, app, "71")
    body = body_of(ctx, app, "62")
    check("日本語表示に戻すと日本語の節", mod.ABSENCE_HEADING in body and EN[mod.ABSENCE_HEADING] not in body, body)
finally:
    clear_clients(ctx)
    sys.modules.pop(EN_MANAGER, None)

# -- 依頼の生成の自由記述欄。
clock = install_fake_kivy()
mod, ctx, app = setup(history=history)
persona_path = seed_persona(ctx.state_dir, {
    "name": "テストNPC D", "profile": "Careful clerk.", "about_player": "Respects their skill."})
try:
    with i18n.override("en"):
        area = press_generate(ctx, app)
    check("英語の生成の欄に英語の節", "【Origin of this quest (reflect this with top priority)】" in area
          and "- client_name must be \"テストNPC D\"." in area, area[-600:])
    check("英語の人物像の見出し", "Profile: Careful clerk.\nAttitude toward the adventurer: Respects their skill." in area,
          area[-400:])
    check("生成の欄に日本語の節は入らない", "会話の記録" not in area and "人物像:" not in area, area[-600:])
finally:
    os.remove(persona_path)
clock = install_fake_kivy()
mod, ctx, app = setup(history=history)
area = press_generate(ctx, app)
check("日本語表示の生成の欄は前と同じ見出し", "\n\n【この依頼の発端 ― 最優先で反映すること】\n" in area, area[-300:])

print()
if failures:
    print("{} 件失敗: {}".format(len(failures), failures))
    raise SystemExit(1)
print("すべて通った")
