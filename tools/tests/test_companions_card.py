# -*- coding: utf-8 -*-
"""415_party_status_outfits の card.py（仲間のカードのメニューと「様子を見る」）をゲーム抜きで通す。

    python tools/tests/test_companions_card.py

  履歴   … 様子を見る行動の見分け（日本語・英語）／書き換え／続きの書き足し／話しかけた回数
  入口   … メニューを出す・出さない場面／開けなければ会話を始める／続けて押した2回目
  流れ   … 様子を見る → 第一声のプロンプト → 続き → 話しかける／話しかけずに閉じる／ほかの MOD が閉じる
           ／失敗／待つ間に別のセーブを開く／途中のセーブを読み直す
"""
import copy
import importlib.util
import json
import os
import sys

from modkit import BaseCtx, find_mod

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test", "companions_card"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import choices, companions, i18n, llm, talks, text_filters, ui  # noqa: E402

MOD_DIR, MOD = find_mod("_party_status_outfits")
MOD_NAME = "companions_card_mod"
LLM_MANAGER = "scripts.llm.llm_manager:"
CARD = "__main__:InstantaleApp.process_party_member_choice"
RESOLVE = "__main__:ConversationEndManager.resolve_conversation"
failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path, submodule_search_locations=[os.path.dirname(path)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


cfg = load(MOD_NAME, MOD)            # 設定を持つ入口
mod = sys.modules[MOD_NAME + ".card"]
watching, menu = sys.modules[MOD_NAME + ".watching"], sys.modules[MOD_NAME + ".menu"]
TALK, END = "<行動: 話しかける>", "<行動: 会話を終了する>"
SAW = "<行動: 声をかけず、離れた所から様子を見る>"


def user(text):
    return {"role": "user", "content": text}


def npc_says(text):
    return {"role": "assistant", "content": text}


# ゲームの訳の表の代わり（ゲームの外には無い）
i18n._game_tables = lambda: ({TALK: {"ja": TALK, "en": "<Action: Talk>"}, END: {"ja": END, "en": "<Action: End Conversation>"}}, [])

# ================================================================ 履歴
print("[履歴]")
other = [user("<状況: 店に入ってきた主人公に、あなたの方から声をかけた>"), npc_says("いらっしゃい")]
check("「話しかける」で始まっていない会話は書き換えない", not watching.rewrite_start(other, "ja") and other[1] == npc_says("いらっしゃい"))
history = [user(TALK), npc_says("（焚き火に枝をくべている。）\n")]
check("普通の会話は、様子を見た会話ではない", watching.turns_after_watching(history) is None and not watching.only_watched(history))
check("最初の2件を書き換える", watching.rewrite_start(history, "ja")
      and history == [user(SAW), npc_says("（焚き火に枝をくべている。）")], history)
check("2件そろうまでは書き換えない", not watching.rewrite_start([user(TALK)], "ja") and not watching.rewrite_start([], "ja"))
check("様子を見ただけ", watching.only_watched(history) and watching.turns_after_watching(history) == 0)
check("続きは同じ発言に書き足す", watching.add_look(history, "枝が尽きた。") and len(history) == 2
      and history[1]["content"] == "（焚き火に枝をくべている。）\n（枝が尽きた。）", history)
check("会話を終える行は、話したうちに入れない", watching.only_watched(history + [user(END)])
      and watching.turns_after_watching(history + [user(END)]) == 1)
check("ほかの MOD が閉じた会話は、話したうちに入れる", not watching.only_watched(history + [user("<行動: 頼みの話を切り上げた>")]))
check("system の後でも見分ける", watching.turns_after_watching(
    [{"role": "system", "content": "決まり"}] + history + [user("やあ")]) == 1)
check("話しかけた後は書き足さない", not watching.add_look(history + [user("やあ"), npc_says("おや")], "続き"))
english = [user("<Action: Talk>"), npc_says("She mends a glove.")]
check("英語の世界では英語の行動で書き、日本語の画面でも見分ける", watching.rewrite_start(english, "en")
      and english[0]["content"] == "<Action: Watch from a distance without speaking>" and watching.only_watched(english), english)
check("囲みの記号を外す", [watching.clean(one) for one in ("```\n枝を折る。\n```", "（枝を折る。）", "（笑う）歩く（止まる）", None)]
      == ["枝を折る。", "枝を折る。", "（笑う）歩く（止まる）", ""])
check("壊れた履歴でも投げない", watching.turns_after_watching(None) is None and watching.turns_after_watching([3, {}]) is None)


# ================================================================ 本体
class Obj:
    def __init__(self, **fields):
        self.__dict__.update(fields)


class FakeCtx(BaseCtx):
    generation = 1
    state_dir = os.path.join(OUT_DIR, "state")
    mod_name = "415_party_status_outfits"

    def superseded(self):
        return False


class App:
    """ゲームの代わり。会話の始まり・返事・終わりを、本物と同じ順でフックに通す。"""

    def __init__(self):
        self.player = Obj(id="player", name="主人公", current_log=[])
        self.npc = Obj(id="7", name="ミナ", profile="薬師の娘", personality="静か", current_hp=30, max_hp=40, experience_level=5,
                       status={"a": {"status_name": "毒"}}, current_log=["昨日の会話"], image_src=None,
                       relationship={"player": {"affinity": 42, "relationship": ["同行中"], "conversation_count": 3}})
        self.world = Obj(characters={"7": self.npc, "player": self.player}, name="霧の世界")
        self.world_dict = {"name": "霧の世界", "language": "ja"}
        self.quest_log = []
        self.start(None)
        self.is_button_enabled, self.is_adding_text, self.is_popup_window_opened = True, False, False
        self.buttons, self.said, self.sent, self.reply = [], [], [], "（薬草を刻んでいる。）"

    def start(self, npc_id):
        self.in_conversation, self.current_conversation_history = npc_id, []

    def save_game(self):
        self.saves = getattr(self, "saves", 0) + 1

    def add_text(self, text):
        self.said.append(text)

    def refresh_choice_buttons(self, **_kw):
        pass

    def process_choice(self, manager, choice_text):
        manager.execute(choice_text)

    # 仲間のカード
    def process_party_member_choice(self, character_id):
        return ctx.hooks[CARD](App.vanilla_choice, self, character_id)

    def vanilla_choice(self, character_id):
        self.start(character_id)
        text = self.call("conversation_starter", [user(TALK)], self.reply)
        self.current_conversation_history = [user(TALK), npc_says(text)]
        return "started"

    def call(self, name, talk, answer):
        """`llm_manager` の関数。送る直前の messages を `sent` に残す。"""
        def orig(player, messages, life_log, character_instance):
            sent = windows(self, name, [{"role": "system", "content": "決まり"}] + copy.deepcopy(messages))
            self.sent.append((name, sent))
            if isinstance(answer, Exception):
                raise answer
            return answer
        hook = ctx.hooks.get(LLM_MANAGER + name)
        args = (self.player, talk, "", self.npc)
        return hook(orig, *args) if hook else orig(*args)

    def speak(self, text):
        before_turn(Obj(app=self))
        self.current_conversation_history.append(user(text))
        self.call("conversation_facilitator", self.current_conversation_history, "おや")
        self.current_conversation_history.append(npc_says("おや"))
        captured["after"](Obj(app=self))

    def finish(self, end_text=END):
        """会話の終わり。要約を記録に足し、回数と関係の印を変える。"""
        self.sent = []

        def resolve(manager, character_id):
            messages = self.current_conversation_history + [user(end_text)]
            result = self.call("conversation_resolver", messages, Obj(summary="要約"))
            if self.quest_log:      # 依頼中は、人物の記録ではなく依頼の記録に足す
                self.quest_log.append(["<会話: プレイヤーとミナ>" + result.summary])
            else:
                self.npc.current_log.append("<会話>" + result.summary)
                self.player.current_log.append("<会話: プレイヤーとミナ>" + result.summary)
            row = self.npc.relationship["player"]
            row["conversation_count"] += 1
            row["relationship"].clear()
        ctx.hooks[RESOLVE](resolve, Obj(app=self), self.in_conversation)
        self.start(None)

    def offered(self):
        view = Obj(partner=self.in_conversation, end_entry=END_ENTRY)
        assert captured["claim"](self, view) is None
        return captured["offer"](self, view) or []

    def claimed(self):
        view = Obj(partner=self.in_conversation, end_entry=END_ENTRY)
        assert not captured["offer"](self, view)
        return captured["claim"](self, view)


captured, edits, opened = {}, {}, []
END_ENTRY = {"text": "会話を終了する", "spec": Obj(cls_name="ConversationEndManager", args=["7"])}


def windows(app, name, messages):
    """プロンプトの窓口（`prompts.window`）に通した後の messages。"""
    for managers, before in edits.values():
        if name in managers:
            changed = before(Obj(manager_name=name, message=messages, lang="ja", app=app))
            messages = messages if changed is None else changed
    return messages


def on_request(owner, _ctx, fn=None, *, managers=None, **_kw):
    edits[owner] = (managers, fn)


class View:
    def __init__(self, on_dismiss):
        self.on_dismiss = on_dismiss

    def dismiss(self):
        self.on_dismiss()


def on_talks(owner, ctx, kinds, before=None, after=None, always=False, write=None):
    captured.update(before=before, after=after, always=always, kinds=kinds)


def open_window(app, character, portrait, choose, on_dismiss, sheet=False, log_exc=None):
    captured["sheet"] = sheet
    if captured.get("broken"):
        raise RuntimeError("no window")
    opened.append((character, portrait, choose))
    return View(on_dismiss)


def ask(_ctx, manager, messages, **_kw):
    captured.setdefault("asked", []).append((manager, messages))
    if captured.get("during"):
        captured["during"]()
    return captured.get("answer")


llm.on_request = on_request
llm.ask = ask
llm.wrap_prompt = lambda ctx, target, **kw: ctx.wrap(target, **kw)
choices.provide = lambda ctx, screen, owner=None, offer=None, claim=None: captured.update(offer=offer, claim=claim)
choices.repaint = lambda app: captured.update(repaints=captured.get("repaints", 0) + 1)
text_filters.on = lambda owner, ctx, fn, write=None: captured.update(line=fn)
talks.on = on_talks
ui.shown_windows = lambda app: list(captured.get("windows", ()))
menu.open_menu = open_window
ctx = FakeCtx(out_dir=OUT_DIR)
mod.install(ctx, cfg, ctx.logger(cfg.LOG_BASENAME))


def before_turn(call):
    captured["before"](call)


def fresh(**changes):
    app = App()
    ui.find_app = lambda: app
    for name in ("broken", "during", "answer", "windows", "asked"):
        captured.pop(name, None)
    del opened[:]
    mod._store().update(view=None, through=False, wish=None, writing=None, started=None, silent=None, speaker=None, busy=False,
                        speaking=False)
    for name, value in changes.items():
        setattr(app, name, value)
    return app


def watch(app):
    app.process_party_member_choice("7")
    opened[-1][2](menu.WATCH)
    return app


cfg.SHOW_OTHER_BUTTONS = True      # まずは元のボタンも出す設定で通す
print("[入口]")
app = fresh()
check("メニューを出し、会話はまだ始めない", app.process_party_member_choice("7") is None and len(opened) == 1
      and app.in_conversation is None and not app.sent)
check("開いている間に押しても、2枚目は出さず会話も始めない", app.process_party_member_choice("7") is None and len(opened) == 1
      and app.in_conversation is None)
opened[0][2](menu.TALK)
check("話しかけるは、ゲームの会話をそのまま始める", app.in_conversation == "7" and app.sent[0][1][-1] == user(TALK)
      and app.sent[0][1][0]["content"] == "決まり" and app.current_conversation_history[0] == user(TALK) and not app.offered())
check("メニューは閉じている", mod._store()["view"] is None)
for name, changes in (("文字送りの間", {"is_adding_text": True}), ("返事を待つ間", {"is_button_enabled": False}),
                      ("ゲームの画面を開いている間", {"is_popup_window_opened": True}), ("会話中", {"in_conversation": "8"}),
                      ("戦闘中", {"in_battle": True, "current_enemy_dict": {"e": 1}}),
                      ("戦闘の選択肢が出ている間", {"buttons": [{"spec": {"cls_name": "BattlePhaseManager"}}]})):
    app = fresh(**changes)
    if name == "戦闘の選択肢が出ている間" and not ui.battle_on_screen(app):
        app.buttons = [{"text": "攻撃", "spec": Obj(cls_name="BattlePhaseManager", args=())}]
    check(name + "はゲームに渡す", app.process_party_member_choice("7") == "started" and not opened)
app = fresh()
captured["windows"] = ["ModalView"]
check("ほかのウィンドウがあればゲームに渡す", app.process_party_member_choice("7") == "started" and not opened)
app = fresh(in_battle=True, current_enemy_dict={})
check("敵の居ない戦闘のフラグが残っていても、メニューを出す", app.process_party_member_choice("7") is None and len(opened) == 1)
app = fresh()
check("主人公と、居ない人はゲームに渡す", app.process_party_member_choice("player") == "started"
      and fresh().process_party_member_choice("99") == "started" and not opened)
for name, changes in (("NPC の方から始まった会話", {"in_conversation": "8", "current_conversation_history": [user("声"), npc_says("やあ")]}),
                      ("戦闘", {"in_battle": True, "current_enemy_dict": {"e": 1}}), ("文字送り", {"is_adding_text": True})):
    for watch_it in (False, True):
        app = fresh()
        app.process_party_member_choice("7")
        for key, value in changes.items():
            setattr(app, key, value)
        captured["windows"] = ["ModalView"]
        opened[-1][2](menu.WATCH if watch_it else menu.TALK)
        check("メニューの間に始まった{}の上から、{}を始めない".format(name, "様子見" if watch_it else "会話"),
              not app.sent and app.in_conversation == changes.get("in_conversation") and mod._store()["wish"] is None
              and mod._store()["view"] is None)
app = fresh()
app.process_party_member_choice("7")
captured["windows"] = ["ModalView"]         # 閉じる途中の自分のメニュー
opened[-1][2](menu.TALK)
check("閉じる途中の自分のメニューは、会話を止めない", app.in_conversation == "7")
portraits, resolved = (mod.expressions.portrait_path, mod.outfits.resolve), []
mod.expressions.portrait_path = lambda character: "ふだんの服.png"
mod.outfits.resolve = lambda path, app: resolved.append(path) or "戦闘服.png"
app = fresh()
app.process_party_member_choice("7")
check("立ち絵は、今の服装の絵を出す", opened[-1][1] == "戦闘服.png" and resolved == ["ふだんの服.png"], opened)
mod.outfits.resolve = lambda path, app: None
app = fresh()
app.process_party_member_choice("7")
check("服装の分からない絵は、そのまま出す", opened[-1][1] == "ふだんの服.png")
mod.expressions.portrait_path, mod.outfits.resolve = portraits
companions.reset()
app = fresh()
app.process_party_member_choice("7")
check("ステータスの画面を開けなければ、ボタンを出さない", captured["sheet"] is False)
shown = []
companions.provide(companions.STATUS, "t", ctx, lambda app, npc_id: shown.append(npc_id) or True, lambda app, npc_id: npc_id == "7")
app = fresh()
app.process_party_member_choice("7")
opened[-1][2](menu.STATUS_SHEET)
check("ステータスを見るは、メニューを閉じて相手の画面を開き、会話は始めない", captured["sheet"] is True and shown == ["7"]
      and mod._store()["view"] is None and app.in_conversation is None and not app.sent)
companions.reset()
app = fresh()
captured["broken"] = True
check("メニューを開けなければ、会話を始める", app.process_party_member_choice("7") == "started" and app.in_conversation == "7")
ctx.errors.clear()

print("[流れ] 様子を見る")
app = watch(fresh())
sent = app.sent[0][1]
check("第一声のプロンプトに書き方と今の様子が入る", "今回の書き方" in sent[0]["content"] and "主人公はまだ声をかけておらず" in sent[0]["content"]
      and sent[-1]["content"].startswith(SAW + "\n【今の様子】") and "体力: 30/40" in sent[-1]["content"]
      and "状態: 毒" in sent[-1]["content"] and "{" not in sent[0]["content"] + sent[-1]["content"], sent)
row = app.offered()
check("「話しかける」「まだ様子を見る」が先頭に出る", [one.text for one in row] == ["話しかける", "まだ様子を見る"]
      and all(one.place == choices.FIRST for one in row))
check("履歴が書き換わる", app.current_conversation_history == [user(SAW), npc_says("（薬草を刻んでいる。）")], app.current_conversation_history)
captured["answer"] = "（手を止めて窓の外を見る。）"
row[1].on_press(app)
manager, messages = captured["asked"][-1]
check("続きを書かせ、画面と履歴に足す", manager == mod.MANAGER_NAME and app.said == ["手を止めて窓の外を見る。"]
      and app.current_conversation_history[1]["content"] == "（薬草を刻んでいる。）\n（手を止めて窓の外を見る。）")
check("続きのプロンプトに、ここまでの様子と最近の出来事が入る", "（薬草を刻んでいる。）" in messages[-1]["content"]
      and "昨日の会話" in messages[-1]["content"] and "薬師の娘" in messages[-1]["content"] and "{" not in messages[-1]["content"])
check("続きを足したら保存する", getattr(app, "saves", 0) == 1)
check("待機表示は解けている", app.is_button_enabled is True and mod._store()["busy"] is False)
captured["answer"] = None
row[1].on_press(app)
check("返事が無ければ、そのことを出して履歴は変えない", app.said[-1] == mod.FAILED_TEXT
      and app.current_conversation_history[1]["content"].count("（") == 2 and app.is_button_enabled is True and len(app.offered()) == 2)
saved = json.loads(json.dumps(app.current_conversation_history))

app.speak("やあ")
check("話しかけた最初の1手に、初めて気づいたことが入る", "今回の主人公の言葉か行動で初めて" in app.sent[-1][1][0]["content"]
      and "様子を見ていた。ミナは" in app.sent[-1][1][0]["content"], app.sent[-1])
check("話しかけたら「まだ様子を見る」は出ない", not app.offered())
app.speak("元気かい")
check("2手目には入らない", "初めて" not in app.sent[-1][1][0]["content"])
app.finish()
check("話した会話は、ゲームが要約する", [name for name, _m in app.sent] == ["conversation_resolver"]
      and app.npc.current_log == ["昨日の会話", "<会話>要約"] and app.npc.relationship["player"]["conversation_count"] == 4)

print("[流れ] 話しかけずに閉じる")
app = watch(fresh())
app.offered()
app.finish()
check("要約のリクエストを送らず、記録・回数・関係を元に戻す", app.sent == [] and app.npc.current_log == ["昨日の会話"]
      and app.player.current_log == [] and app.npc.relationship["player"] == {"affinity": 42, "relationship": ["同行中"], "conversation_count": 3},
      (app.sent, app.npc.current_log, app.npc.relationship))
app = watch(fresh())
app.finish()
check("選択肢の組み直しを通らずに閉じても同じ", app.sent == [] and app.npc.current_log == ["昨日の会話"])
app = watch(fresh(quest_log=[["路地に着いた。"], ["足跡を見つけた。"]]))
log = app.quest_log
app.finish()
check("依頼中に閉じても、依頼の記録に残らない", app.sent == [] and app.quest_log is log
      and log == [["路地に着いた。"], ["足跡を見つけた。"]] and app.npc.current_log == ["昨日の会話"], log)
app = watch(fresh(quest_log=[["路地に着いた。"]]))
app.speak("やあ")
app.finish()
check("依頼中に話した会話は、依頼の記録に残る", app.quest_log == [["路地に着いた。"], ["<会話: プレイヤーとミナ>要約"]], app.quest_log)
app = watch(fresh())
app.offered()
app.finish("<行動: ここで別れを告げた>")
check("ほかの MOD が閉じた会話は、要約も記録も残す", len(app.sent) == 1 and app.npc.current_log[-1] == "<会話>要約"
      and app.npc.relationship["player"]["conversation_count"] == 4)
app = fresh()
app.process_party_member_choice("7")
opened[-1][2](menu.TALK)
app.finish()
check("普通の会話を何も話さずに閉じたときは、ゲームのまま", len(app.sent) == 1 and app.npc.current_log[-1] == "<会話>要約")

print("[流れ] 途中のセーブ・別のセーブ・失敗")
app = fresh(in_conversation="7", current_conversation_history=saved)
check("途中のセーブを読み直しても、続きから眺められる", len(app.offered()) == 2)
app.finish()
check("読み直した後に閉じても、記録は残らない", app.sent == [] and app.npc.current_log == ["昨日の会話"])
app = watch(fresh())
row, other = app.offered(), [user(TALK), npc_says("やあ")]
captured["answer"] = "続き"


def open_other():
    app.world, app.current_conversation_history = Obj(characters={}, name="霧の世界"), other


captured["during"] = open_other
row[1].on_press(app)
check("待つ間に別のセーブを開いたら、何も書かない", app.said == [] and other[1]["content"] == "やあ" and app.is_button_enabled is True)
app, other = fresh(), [user(TALK), npc_says("やあ")]
mod._store()["wish"] = {"npc": "7", "at": mod.time.monotonic()}


def late_look(*_args):
    """第一声を待つ間に、同じ仲間との普通の会話の途中のセーブが開かれる。"""
    open_other()
    app.in_conversation = "7"
    return "薬草を刻んでいる。"


looks = [ctx.hooks[LLM_MANAGER + "conversation_starter"](late_look, app.player, [user(TALK)], "", app.npc)]
check("最初の様子を待つ間に別のセーブを開いたら、開いた先の履歴を書き換えない", looks == ["薬草を刻んでいる。"] and not app.offered()
      and app.current_conversation_history is other and other == [user(TALK), npc_says("やあ")]
      and mod._store()["speaker"] is None, (looks, other))
app = fresh()
app.reply = RuntimeError("no reply")
try:
    watch(app)
except RuntimeError:
    pass
app.start(None)
app.reply = "やあ"
mod._store()["through"] = True
app.process_party_member_choice("7")
mod._store()["through"] = False
check("第一声に失敗した予約は、次の普通の会話に残らない", "今回の書き方" not in app.sent[-1][1][0]["content"] and not app.offered()
      and app.current_conversation_history[0] == user(TALK))
app = fresh()
mod._store()["wish"] = {"npc": "8", "at": mod.time.monotonic()}
app.vanilla_choice("7")
check("相手の違う予約は使わない", "今回の書き方" not in app.sent[-1][1][0]["content"] and mod._store()["wish"] is None)
app = fresh()
mod._store()["wish"] = {"npc": "7", "at": mod.time.monotonic() - 999}
app.vanilla_choice("7")
check("古い予約は使わない", "今回の書き方" not in app.sent[-1][1][0]["content"])
check("依頼中の会話の1手も見る", set(captured["kinds"]) == {talks.TURN, talks.TURN_IN_QUEST})
with i18n.override("en"):
    app = watch(fresh())
    check("英語の表示では、ボタンも英語", [one.text for one in app.offered()] == ["Talk", "Keep watching"])
check("メニューは本文の上の真ん中に置く", menu.center_above(370, 1080, 560) == 725)
check("本文の上に収まらなければ、上端に寄せる", menu.center_above(700, 1080, 560) == 800)
frame = Obj(scroll_y=1, do_scroll_y=True, parent=None, x=0, top=350, to_window=lambda x, y: (x, y + 20))
label = Obj(parent=Obj(parent=frame))
hud, ui.find_hud = ui.find_hud, lambda _app: Obj(text_display=label)
check("本文の枠の上端を測る", menu.text_top(None) == 370)
ui.find_hud = lambda _app: None
check("本文の枠が無ければ 0", menu.text_top(None) == 0)
ui.find_hud = hud
print("[流れ] ほかのボタンを出さない（既定）")
cfg.SHOW_OTHER_BUTTONS = False
app = watch(fresh())
row = app.claimed()
check("「話しかける」「終了する」だけにする", [one.text for one in row] == ["話しかける", "終了する"]
      and row[1].base is END_ENTRY and row[1].on_press is None)
sent = []


class Phase:
    def __init__(self, _app, *args):
        self.args = args


ui.cls_of = {"ConversationInQuestPhase": Phase}.get
app.process_choice = lambda manager, text: sent.append((type(manager), manager.args, text))
app.function_correspond_to_input = Obj(cls_name="FreeInputStart", args=[])
row[0].on_press(app)
check("入力の送り先が会話でなければ、何も送らない", sent == [])
app.function_correspond_to_input = Obj(cls_name="ConversationInQuestPhase", args=["自由入力"])
row[0].on_press(app)
check("「話しかける」は、入力欄と同じ送り先に送る", sent == [(Phase, ("自由入力",), "（近づいて声をかける）")], sent)
row[0].on_press(app)
check("続けて押した2回目は送らない", len(sent) == 1, sent)
app.speak(sent[0][2])
check("1手が終われば、また送れる状態に戻る", mod._store()["speaking"] is False and captured["always"] is True)
check("押した後は、初めて気づいたことが入り、普通の選択肢に戻る", "初めて" in app.sent[-1][1][0]["content"] and app.claimed() is None)
app.finish()
check("押した後に閉じた会話は、ゲームが要約する", app.npc.current_log[-1] == "<会話>要約")
app = watch(fresh())
app.function_correspond_to_input = Obj(cls_name="ConversationInQuestPhase", args=["自由入力"])
app.process_choice, tries = None, []        # 送れない
row = app.claimed()
row[0].on_press(app)
app.process_choice = lambda manager, text: tries.append(text)
app.is_button_enabled = False
row[0].on_press(app)
check("返事を待つ間は送らない", tries == [])
app.is_button_enabled = True
row[0].on_press(app)
check("送れなかった後は、もう一度押せる", len(tries) == 1, tries)
app = watch(fresh())
check("前の会話で送ったままでも、次の会話では押せる", mod._store()["speaking"] is False)
print("[流れ] 相手がまだ気づいていないことの申告")
app = watch(fresh())
check("様子を見ている間は、気づかれていない", talks.unnoticed(app) is True)
app.speak("やあ")
check("話しかけた後は、気づかれている", talks.unnoticed(app) is False)
app = fresh()
check("会話していなければ、偽", talks.unnoticed(app) is False)
app.process_party_member_choice("7")
opened[-1][2](menu.TALK)
check("普通の会話でも偽", talks.unnoticed(app) is False)
app = watch(fresh())
app.finish()
check("「終了する」だけなら、記録は残らない", app.sent == [] and app.npc.current_log == ["昨日の会話"])
print("[流れ] 様子の頭の名前")
app = watch(fresh())
check("ほかの行はそのまま", captured["line"]("クエストを受注した。", app) is None and captured["line"]("ミナミ: やあ", app) is None)
check("様子の頭の「名前: 」を外す", captured["line"]("ミナ: ミナは薬草を刻んでいる。", app) == "ミナは薬草を刻んでいる。")
check("外すのは様子の1行だけ", captured["line"]("ミナ: やあ", app) is None)
app = watch(fresh())
app.speak("やあ")
check("名前の付かない様子（依頼中）の後の、相手の返事には触らない", captured["line"]("ミナ: おや", app) is None)
app = fresh()
app.process_party_member_choice("7")
opened[-1][2](menu.TALK)
check("普通の会話の第一声には触らない", captured["line"]("ミナ: やあ", app) is None)
print("[流れ] 様子を文章で描かない")
cfg.DESCRIBE = False
app = watch(fresh())
check("AI に聞かない", app.sent == [])
check("選択肢は同じ2つで、履歴には決まった1行だけが残る", [one.text for one in app.claimed()] == ["話しかける", "終了する"]
      and app.current_conversation_history == [user(SAW), npc_says("（まだこちらに気づいていない。）")],
      app.current_conversation_history)
cfg.SHOW_OTHER_BUTTONS = True
check("ほかのボタンも出す設定でも、「まだ様子を見る」は出ない", [one.text for one in app.offered()] == ["話しかける"])
app.speak("やあ")
check("話しかければ、初めて気づいたことが入る", "初めて" in app.sent[-1][1][0]["content"])
app = watch(fresh())
app.finish()
check("描かなくても、話しかけずに閉じれば記録は残らない", app.sent == [] and app.npc.current_log == ["昨日の会話"])
app = fresh()
app.process_party_member_choice("7")
opened[-1][2](menu.TALK)
check("「話しかける」で始めた会話の第一声は、AI が書く", app.sent[0][0] == "conversation_starter")
cfg.DESCRIBE, cfg.SHOW_OTHER_BUTTONS = True, False
# ゲームの外には Kivy が無い。`process_choice` の失敗は、送れないときの検査でわざと起こしたもの
errors = [text for text in ctx.errors if "kivy Clock unavailable" not in text and "process_choice failed" not in text]
check("記録に残った例外が無い", not errors, errors)

print()
if failures:
    print("{} 件の失敗: {}".format(len(failures), ", ".join(failures)))
    sys.exit(1)
print("すべて通った")
