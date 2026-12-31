# -*- coding: utf-8 -*-
"""仲間のカードを押すと、話しかけるか様子を見るかを選ぶメニューを出す。遊び方は DOC.md、文とプロンプトは `watching.py`。

流れ:

1. 仲間のカードの押下（`process_party_member_choice`）で、いきなり会話を始めずにメニューを出す
2. 「話しかける」は、ゲームの処理をそのまま呼び直す
   「ステータスを見る」は、その画面を持つ MOD があるときだけ出し、窓口 `companions` で開く
3. 「様子を見る」は、第一声のプロンプトを様子の描写に替えて会話を始める。
   `DESCRIBE` が偽なら AI に聞かず、決まった1行を第一声の代わりに返す。
   会話が始まったら、履歴の最初の2件を「様子を見る」行動と、（）で囲んだ描写に書き換える
4. 話しかけるまでは、選択肢を「話しかける」「終了する」の2つにする。
   `SHOW_OTHER_BUTTONS` が真なら元のボタンを残し、「まだ様子を見る」も出す（続きの描写は同じ発言に書き足す）
5. 話しかけた最初の1手だけ、今初めて気づいたことをプロンプトに足す
6. 話しかけずに閉じたら、要約の代わりに決まった文を返し、増えた記録と会話の回数を元に戻す

様子を見ている最中かどうかは会話の履歴だけで決め、別の控えを持たない。
履歴は会話の途中のセーブに入るので、読み直しても、ほかの MOD が会話を閉じても食い違わない（VERIFICATION.md §3.189）。
"""
import time
import types

from instantale_modloader import (choices, companions, expressions, frames, i18n, llm, outfits, panels, prompts, state as loader_state,
                                  talks, text_filters, ui)

from . import menu, watching

t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること）------------------
SHOW_PORTRAIT = True           # メニューに立ち絵を出す
DESCRIBE = True                # 様子を文章で描く
SHOW_OTHER_BUTTONS = False     # 様子を見ている間に、ほかのボタンも出す

OWNER = "415_party_click_menu"
LOG_BASENAME = "party_click_menu.log"
STORE_ATTR = "_instantale_party_click_menu"
MANAGER_NAME = "mod_watch_companion"
CARD_TARGET = "__main__:InstantaleApp.process_party_member_choice"
RESOLVE_TARGET = "__main__:ConversationEndManager.resolve_conversation"
LLM_MANAGER = "scripts.llm.llm_manager:"
STARTERS = ("conversation_starter", "conversation_starter_in_quest")
#: 会話の間の、入力欄の送り先（街・依頼中）。
TALK_INPUTS = ("ConversationPhaseManager", "ConversationInQuestPhase")
REPLIES = ("conversation_facilitator", "conversation_facilitator_after_retrieval", "conversation_facilitator_in_quest")
#: 「様子を見る」を押してから、第一声のリクエストが始まるまでに待つ秒数。過ぎた予約は使わない。
WISH_TTL = 60.0
ASK_TIMEOUT = 90
ASK_MAX_TOKENS = 1000

# ---- 画面の文 ----------------------------------------------------------------
KEEP_LABEL = i18n.mark("まだ様子を見る")
END_LABEL = i18n.mark("終了する")
FAILED_TEXT = i18n.mark("様子を見届けられなかった。もう一度「まだ様子を見る」を選べば、やり直す。")


def _store():
    return loader_state.process_store(STORE_ATTR, {"view": None, "through": False, "wish": None, "writing": None,
                                                   "started": None, "silent": None, "speaker": None, "busy": False,
                                                   "speaking": False})


def blocked(app, npc_id, windows=True):
    """この相手との会話を今は始められない理由。始められれば None。`windows` が偽なら、開いているウィンドウは見ない。"""
    if not npc_id or npc_id == ui.PLAYER_ID or ui.character_of(app, npc_id) is None:
        return "not a companion"
    if ui.in_battle(app):
        return "in battle"
    if getattr(app, "in_conversation", None):
        return "in conversation"
    busy = ui.busy_signals(app) + (ui.shown_windows(app) if windows else [])
    return ", ".join(busy) or None


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    screen = ui.Screen(ctx, write, tag="party click menu")
    save_soon = ui.saver(ctx, write, tag="party click menu")
    memory = _store()
    window = panels.Toggle(memory, log_exc=lambda text: ctx.log_exc("party click menu: " + text))

    # ------------------------------------------------------------ 会話の履歴
    def history_of(app):
        history = getattr(app, "current_conversation_history", None)
        return history if isinstance(history, list) else []

    def settle(app, npc_id=None):
        """様子を見て始めた会話の履歴を書き換える。最初の2件がまだ無ければ、次に呼ばれたときに書き換える。"""
        history = history_of(app)
        if memory["started"] is None or (npc_id or talks.partner_of(app)) != memory["started"]:
            return
        if watching.rewrite_start(history, i18n.context().world) or len(history) >= 2:
            memory["started"] = None

    def is_watching(app, npc_id):
        settle(app)
        return talks.partner_of(app) == npc_id and (
            memory["started"] == npc_id or watching.only_watched(history_of(app)))

    # ------------------------------------------------------------ メニュー
    def talk(app, npc_id, watch):
        """ゲームの処理を呼び直して会話を始める。`through` の間は、下の包みがメニューを出さない。"""
        memory["wish"] = {"npc": npc_id, "at": time.monotonic()} if watch else None
        memory["through"] = True
        try:
            app.process_party_member_choice(npc_id)
        finally:
            memory["through"] = False

    def open_menu(app, npc_id):
        """メニューを出す。出せなければ偽。"""
        character = ui.character_of(app, npc_id)
        portrait = expressions.portrait_path(character) if SHOW_PORTRAIT else None
        portrait = outfits.resolve(portrait, app) or portrait
        opened = []

        def choose(what):
            watch = what == menu.WATCH
            write("{}: {} {!r}".format("sheet" if what == menu.STATUS_SHEET else "watch" if watch else "talk",
                                       npc_id, getattr(character, "name", None)))
            window.close()
            if what == menu.STATUS_SHEET:
                companions.show(companions.STATUS, app, npc_id)
                return
            # メニューを開いている間に、相手の方から声をかけてくる会話などが始まっていることがある。
            # 閉じたばかりのメニューが画面に残っているので、ウィンドウは見ない。
            why = blocked(app, npc_id, windows=False)
            if why is not None:
                write("not started: {}".format(why))
                return
            talk(app, npc_id, watch)

        def opener(app, on_dismiss):
            view = menu.open_menu(app, character, portrait, choose, on_dismiss,
                                  sheet=companions.available(companions.STATUS, app, npc_id),
                                  log_exc=lambda text: ctx.log_exc("party click menu: " + text))
            opened.append(view)
            return view

        window.open(app, opener)
        return bool(opened)

    @ctx.wrap(CARD_TARGET, required=False)
    def process_party_member_choice(orig, self, *args, **kwargs):
        if memory["through"]:
            return orig(self, *args, **kwargs)
        shown = False
        try:
            if window.current() is not None:
                return None                     # 続けて押した2回目
            npc_id = str(frames.arg(args, kwargs, "character_id", 0) or "")
            why = blocked(self, npc_id)
            if why is not None:
                write("no menu for {!r}: {}".format(npc_id, why))
            else:
                shown = open_menu(self, npc_id)
        except Exception:
            ctx.log_exc("party click menu: cannot show the menu")
        return None if shown else orig(self, *args, **kwargs)

    # ------------------------------------------------------------ 最初の様子
    def begin(orig, *args, **kwargs):
        """第一声の関数。予約した相手との会話なら、呼ぶ間だけ `writing` を立てる（下の `first_look` が見る）。"""
        wish, memory["wish"], memory["started"], memory["speaker"] = memory["wish"], None, None, None
        memory["speaking"] = False
        npc_id = wish["npc"] if wish and time.monotonic() - wish["at"] <= WISH_TTL else None
        if npc_id is None or not any(str(getattr(value, "id", "")) == npc_id
                                     for value in list(args) + list(kwargs.values())):
            return orig(*args, **kwargs)
        app = ui.find_app()
        name, changed = ui.character_name(app, npc_id, limit=None), loader_state.other_save(app)
        if DESCRIBE:
            memory["writing"] = npc_id
            try:
                result = orig(*args, **kwargs)
            finally:
                memory["writing"] = None
        else:
            result = watching.plain_look()
        why = changed()
        if why:
            write("the first look came too late: {}".format(why))
        else:
            memory["started"], memory["speaker"] = npc_id, name
        return result

    for name in STARTERS:
        llm.wrap_prompt(ctx, LLM_MANAGER + name, required=False)(begin)

    @prompts.window(OWNER + ":start", ctx, STARTERS, write=write).edit
    def first_look(p):
        app, npc_id = p.req.app, memory["writing"]
        if npc_id is None or app is None or not p.messages or p.messages[-1].get("role") != "user":
            return
        p.rule(watching.start_rule(app, npc_id, p.lang))
        p.set(-1, watching.start_line(app, npc_id, p.lang))

    def unnamed(text, _app):
        """街ではゲームが第一声の頭に「名前: 」を付ける。様子は相手の発言ではないので外す。"""
        name = memory["speaker"]
        if not name or not isinstance(text, str) or not text.startswith(name + ":"):
            return None
        memory["speaker"] = None
        return text[len(name) + 1:].lstrip()

    text_filters.on(OWNER, ctx, unnamed, write=write)

    # ------------------------------------------------------------ 様子を見ている間の選択肢
    def speak(app):
        """様子を見ている相手に話しかける。入力欄から送るのと同じ経路で、会話の1手にする。

        ボタンは1手の処理が始まった後もしばらく押せるので、続けて押した2回目はここで捨てる。
        """
        if memory["speaking"] or getattr(app, "is_button_enabled", True) is False:
            return
        spec = getattr(app, "function_correspond_to_input", None)
        name = ui.spec_cls_name({"spec": spec})
        manager = screen.instantiate_spec(app, spec) if name in TALK_INPUTS else None
        if manager is None:
            write("cannot speak: the input goes to {!r}".format(name))
            return
        write("speak: {}".format(talks.partner_of(app)))
        memory["speaking"] = True           # 下ろすのは、1手の終わり（`after_turn`）と次の会話の始まり
        if not screen.start_phase(app, manager, t(watching.CALL_OUT, _lang=i18n.context().world)):
            memory["speaking"] = False

    def claim(app, view):
        """話しかけるまでは、選択肢を2つだけにする。"""
        if SHOW_OTHER_BUTTONS or view.partner is None or view.end_entry is None or not is_watching(app, view.partner):
            return None
        return [choices.Choice(t(menu.TALK), speak), choices.Choice(t(END_LABEL), base=view.end_entry)]

    def offer(app, view):
        npc_id = view.partner
        if not SHOW_OTHER_BUTTONS or npc_id is None or not is_watching(app, npc_id):
            return None
        label = t(KEEP_LABEL)

        def press(app):
            if not memory["busy"]:
                screen.run_phase(app, label, keep_watching, npc_id, acting=(memory, "busy"), busy_off_on_error=True,
                                 on_error=choices.repaint)
        row = [choices.Choice(t(menu.TALK), speak, place=choices.FIRST)]
        return row + ([choices.Choice(label, press, place=choices.FIRST)] if DESCRIBE else [])

    def keep_watching(app, npc_id):
        if not is_watching(app, npc_id):
            choices.repaint(app)
            return
        changed = loader_state.other_save(app)
        screen.busy_on(app)
        answer = llm.ask(ctx, MANAGER_NAME, watching.keep_messages(app, npc_id, history_of(app)), timeout=ASK_TIMEOUT,
                         max_tokens=ASK_MAX_TOKENS, label="party click menu", write=write)
        if changed():
            screen.busy_leave(app)
            return
        text = watching.clean(answer)
        if text and watching.add_look(history_of(app), text):
            screen.say(app, text)
            save_soon(app, "a longer look")
        else:
            screen.say(app, t(FAILED_TEXT))
        screen.busy_off(app)
        choices.repaint(app)

    choices.provide(ctx, screen, owner=OWNER, offer=offer, claim=claim)

    # ------------------------------------------------------------ 話しかけた最初の1手
    def before_turn(call):
        memory["speaker"] = None
        settle(call.app)

    def after_turn(_call):
        memory["speaking"] = False

    talks.on(OWNER, ctx, (talks.TURN, talks.TURN_IN_QUEST), before=before_turn, after=after_turn, always=True, write=write)

    def unnoticed(app):
        npc_id = talks.partner_of(app)
        return npc_id is not None and is_watching(app, npc_id)

    talks.declare_unnoticed(OWNER, ctx, unnoticed)

    @prompts.window(OWNER + ":reply", ctx, REPLIES, write=write).edit
    def first_reply(p):
        app = p.req.app
        if app is not None and watching.turns_after_watching(p.messages) == 1:
            p.rule(watching.notice_rule(app, talks.partner_of(app), p.lang))

    # ------------------------------------------------------------ 話しかけずに閉じた
    @ctx.wrap(RESOLVE_TARGET, required=False)
    def resolve_conversation(orig, self, *args, **kwargs):
        app = character = kept = None
        try:
            app = getattr(self, "app", None) or ui.find_app()
            npc_id = str(frames.arg(args, kwargs, "character_id", 0) or "")
            settle(app, npc_id)
            character = ui.character_of(app, npc_id)
            kept = watching.keep_counts(character)
        except Exception:
            ctx.log_exc("party click menu: cannot read the talk")
        memory["silent"] = memory["speaker"] = None
        result = orig(self, *args, **kwargs)
        if kept is not None and memory["silent"]:
            try:
                dropped = watching.restore_counts(app, character, kept, memory["silent"])
                write("left without a word: {!r} ({} record(s) dropped)".format(getattr(character, "name", None), dropped))
            except Exception:
                ctx.log_exc("party click menu: cannot restore the records")
        return result

    @llm.wrap_prompt(ctx, LLM_MANAGER + "conversation_resolver", required=False)
    def conversation_resolver(orig, *args, **kwargs):
        """様子を見ただけの会話は要約させない。答えの形は `stall_answers` の決まった要約と同じ。"""
        if not watching.only_watched(frames.arg(args, kwargs, "messages", 1)):
            return orig(*args, **kwargs)
        memory["silent"] = watching.silent_summary(frames.arg(args, kwargs, "player", 0),
                                                   frames.arg(args, kwargs, "character_instance", 3))
        return types.SimpleNamespace(summary=memory["silent"])

    ctx.log("party click menu: installed (portrait {})".format("on" if SHOW_PORTRAIT else "off"))
