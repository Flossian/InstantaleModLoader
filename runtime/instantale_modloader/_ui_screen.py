# -*- coding: utf-8 -*-
"""1つの MOD から見た「選択肢と画面」（`Screen`）。

`ui.py` の一部で、MOD は `ui.Screen` で引く（このモジュールを直に読まない）。
分かっている事実・触ってはいけないこと・どのスレッドから呼ぶかは `ui.py` の冒頭に在る。
`ui` の名前は、差し替えた値が効くように `ui.<名前>` で引く。
"""
from __future__ import annotations

import time

from . import i18n, ui


class _RunPhase(object):
    """`Screen.run_phase` が作る使い捨てのフェーズ。**`PhaseSpec` には決して載せない。**

    `process_choice` はインスタンスを受け取るので、`__main__` に名前が無くてよい。
    """

    def __init__(self, run):
        self._run = run

    def execute(self, choice_text):
        return self._run()


class Screen(object):
    """1つの mod から見た「選択肢と画面」。

        screen = ui.Screen(ctx, write, tag="quest offer", mark=MARK)

    `write` は mod 自身のログ関数。
    何が起きたかは mod のログに残したいので、
    ローダのログ（`ctx.log`）とは分けてある。
    `mark` はボタン辞書に付ける印のキーで、**mod ごとに別の文字列**にすること。
    """

    def __init__(self, ctx, write, tag="mod", mark=None, safe_cls=ui.SAFE_CLS):
        self.ctx = ctx
        self.write = write
        self.tag = tag
        self.mark = mark
        self.safe_cls = safe_cls
        self._busy = {"on": False, "enabled": None}

    # -- 例外を外へ出さないための土台 ---------------------------------------
    def _oops(self, what):
        self.ctx.log_exc("{}: {}".format(self.tag, what))

    def guarded(self, fn):
        """Clock から呼ばれる処理を包む。ここで投げるとゲームを巻き込む。"""
        try:
            return fn()
        except Exception:
            self._oops("scheduled call failed")
            return None

    def schedule(self, fn, delay=0.0):
        """メインスレッドの次のフレーム（以降）で走らせる。

        `Clock.schedule_once(..., 0)` は「次のフレーム」かつ「メインスレッド」。
        順序とスレッドの両方が同時に片付くので、UI を触る処理は必ずここを通す。
        """
        try:
            from kivy.clock import Clock
        except Exception:
            self._oops("kivy Clock unavailable")
            return False
        Clock.schedule_once(lambda _dt: self.guarded(fn), delay)
        return True

    def _interval(self, fn, poll):
        try:
            from kivy.clock import Clock
        except Exception:
            self._oops("kivy Clock unavailable")
            return False
        Clock.schedule_interval(fn, poll)
        return True

    # -- ボタンを作る -------------------------------------------------------
    def make_spec(self, cls_name, args=()):
        spec_cls = ui.cls_of("PhaseSpec")
        if spec_cls is None:
            return None
        try:
            return spec_cls(cls_name, list(args))
        except Exception:
            self._oops("PhaseSpec({!r}) failed".format(cls_name))
            return None

    def button(self, text, mark=None, cls_name=None, args=(), extra=None):
        """自前のボタンを1つ作る。作れなければ None（呼び出し側が諦める）。

        `cls_name` を省略すると無害な `JustSetButtonToNormalPhase` になる（自前クラス名を spec に書かない、
        の実装）。
        `mark` は `on_button_press` での横取りに使う印。
        """
        spec = self.make_spec(cls_name or self.safe_cls, args)
        if spec is None:
            return None
        entry = {"text": text, "spec": spec}
        if mark is not None and self.mark:
            entry[self.mark] = mark
        if isinstance(extra, dict):
            entry.update(extra)
        return entry

    def mark_of(self, entry):
        """このボタンが自分のものならその action、違えば None。

        判定は文字列ではなく印。
        同じ文字列のゲーム側ボタンを巻き込まないため。
        """
        if not self.mark or not isinstance(entry, dict):
            return None
        return entry.get(self.mark)

    def prune_stale(self, buttons, labels):
        """**印を失った自前ボタンの残骸**を取り除く。差し込む前に必ず通すこと。

        `PhaseSpec.to_dict()` がボタンをセーブに焼くとき、**書かれるのは `text` と
        `spec` だけで、こちらが足した印（`mod_action` 等）は落ちる**（実セーブで確認。GAME.md §2.16 ―
        `'依頼を受ける'` は入っているのに `'mod_action'` は無い）。

        するとタイトルへ戻る・ロード・再注入のあと、**印の無い自分のボタンが復元されている**。
        `mark_of()` はそれを自分のものと見なせないので重複判定をすり抜け、
        同じボタンが2つ並ぶ。
        しかも復元された方は spec が `JustSetButtonToNormalPhase` なので押しても無反応 ― 見た目は同じなのに片方だけ効かない、
        という最も分かりにくい壊れ方になる。

        取り除く条件は **「自分のラベル」かつ「印がどれも無い」かつ「無害
        spec」** の3つ揃ったときだけ。
        ゲーム側・他 MOD の同名ボタンを巻き込まないための保険で、
        `labels` は完全一致か前後の括弧付き（`'この話から依頼を作る（誰か）'`）を見るため**前方一致**で照合する。

        「印がどれも無い」の判定に**自分の印だけを見てはいけない**。
        `302_` の `やめておく` と `309_` の `やめておく` のように、
        別々の MOD が同じ文言のボタンを出すことがある ―
        `mark_of()` は自分の印しか見ないので、
        他 MOD の生きているボタンが「印が無い」に見えて消える（VERIFICATION_LOG.md
        §2.31。`309_` の確認画面からキャンセルが最初から消える壊れ方をする）。
        セーブから復元された残骸は印を1つも持たないので、
        `MARK_PREFIX` で始まるキーが1つでもあれば残骸ではないと分かる。

        取り除いた分は呼び出し側が新しい印つきで差し直すので、
        残骸は「消える」のではなく「生き返る」。
        """
        if not isinstance(buttons, list) or not labels:
            return []
        if not self.mark:
            # 印を持たない Screen（`300_` のようにボタンを作らない
            # MOD）では「自分のもの」を見分けられない。
            # ラベルだけで消すとゲーム側の同名ボタンまで巻き込むので、**何もしない**のが正しい。
            self.write("{}: prune_stale skipped (this Screen has no mark)"
                       .format(self.tag))
            return []
        removed, kept = [], []
        for entry in buttons:
            if self._is_stale(entry, labels):
                removed.append(entry.get("text"))
                continue
            kept.append(entry)
        if removed:
            buttons[:] = kept
            self.write("{}: dropped {} stale button(s) without our mark: {}".format(
                self.tag, len(removed), removed))
        return removed

    def _is_stale(self, entry, labels):
        if not isinstance(entry, dict) or self.mark_of(entry) is not None:
            return False
        if self.marked_by_a_mod(entry):
            return False        # 他の MOD が今この場で挿したもの。残骸ではない
        if ui.spec_cls_name(entry) != self.safe_cls:
            return False
        text = entry.get("text")
        if not isinstance(text, str):
            return False
        return any(text == label or text.startswith(label) for label in labels)

    @staticmethod
    def marked_by_a_mod(entry):
        """どれかの MOD の印が付いているか（自分のものとは限らない）。

        セーブに焼かれるのは text と spec だけ ＝ **復元された残骸に印は
        1つも残らない**。
        逆に印があれば、いまこの場で誰かが挿したものなので触ってはいけない。
        `MARK_PREFIX` の約束が効くのはここ。
        """
        if not isinstance(entry, dict):
            return False
        return any(isinstance(key, str) and key.startswith(ui.MARK_PREFIX)
                   for key in entry)

    @staticmethod
    def back_button_index(buttons):
        """ゲーム側の「やめる」の位置。無ければ None（＝一覧ではない／まだ組み上がっていない）。

        無害 spec（`SAFE_CLS`）で、どの MOD の印も付いていないもの。
        自前のボタンも同じ spec を使うので、印で除く。
        `320_` / `326_` / `404_` に同じ本体が写されていた。
        """
        for index, entry in enumerate(buttons):
            if ui.spec_cls_name(entry) == ui.SAFE_CLS and not ui.Screen.marked_by_a_mod(entry):
                return index
        return None

    def instantiate_spec(self, app, entry_or_spec):
        """ボタンの `PhaseSpec` から、それが呼ぶはずのマネージャを組み立てる。

        **引数を自分で考えない**のが要点。
        `QuestChoiceManager` の `quest_type` は推測して組み立てるとゲームが落ちる（GAME.md
        §2.2）。
        ゲームが既にボタンへ載せている `cls_name` と `args` をそのまま使えば、
        値の意味を知らなくても正しく起こせる。
        """
        spec = entry_or_spec
        if isinstance(entry_or_spec, dict):
            spec = ui.spec_of(entry_or_spec)
        data = ui.spec_data(spec)
        if not isinstance(data, dict):
            return None
        cls = ui.cls_of(data.get("cls_name"))
        if cls is None:
            return None
        try:
            return cls(app, *list(data.get("args") or []))
        except Exception:
            self._oops("cannot instantiate {!r}".format(data.get("cls_name")))
            return None

    # -- 画面に反映させる ---------------------------------------------------
    def say(self, app, text):
        try:
            app.add_text(text)
        except Exception:
            self._oops("add_text failed")

    def refresh(self, app):
        try:
            app.refresh_choice_buttons(reset_page=True)
            return True
        except Exception:
            self._oops("refresh_choice_buttons failed")
            return False

    def paint(self, app, texts):
        """選択肢の文字列を実際に画面へ塗る。効いた手段の一覧を返す。

        `refresh_choice_buttons` は `to_display_buttons` と
        `display_button_map` を組み直すところまでで、**そこまで正しくても画面は塗り替わらない**。

        塗っているのは HUD 側の
        `InstanTaleHUD.update_button_texts(self, instance, value)`。
        **監視されているプロパティは HUD 側にあり、
        `app.to_display_buttons` は監視対象ではない**ので、
        そこをどう触っても画面は変わらない。
        塗るときは HUD の `button_texts` に入れて、見張りの `update_button_texts` に塗らせる
        （`paint_choices`。直に呼ぶのは、値が今と同じとき・見張りを確かめられないときだけ。
        直に呼ぶだけだと `button_texts` が古いまま残る。GAME.md §2.3、VERIFICATION.md §3.134）。

        ついでに `display_button_load(self, dt)`（ゲーム自身のボタン読み込み。
        Clock コールバックの形なので `dt` を渡せば直接呼べる）も通す。
        描画のためにゲームを落とさないよう、例外はどれも外へ出さない。
        """
        return ui.paint_choices(app, texts, self._oops)

    def paint_party(self, app):
        """HUD の仲間欄を塗り直す。効いた手段の一覧を返す。

        パーティの増減は `app.party` を書き換えるだけでは画面に出ない
        ― 選択肢ボタンと同じ構図で、塗るのは別の関数。
        ゲーム自身が持っている
        2つをそのまま通す（引数を作らずに済む形になっている）:

            InstantaleApp.update_party_member(self, dt)   Clock コールバックの形
            InstanTaleHUD.update_party_display(self, *args)

        `dt` は Clock が渡す経過秒なので `0` でよい。
        HUD は属性名ではなく **型**で探す。
        例外はどれも外へ出さない。
        """
        done = []

        updater = getattr(app, "update_party_member", None)
        if callable(updater):
            try:
                updater(0)
                done.append("update_party_member")
            except Exception:
                self._oops("update_party_member failed")

        hud = ui.find_hud(app)
        display = getattr(hud, "update_party_display", None) if hud is not None else None
        if callable(display):
            try:
                display()
                done.append("hud.update_party_display")
            except Exception:
                self._oops("hud.update_party_display failed")
        elif hud is None:
            done.append("hud not found")

        return done

    # -- 待機表示（「.」→「..」→「...」）-----------------------------------
    #
    # **点を送っているのはゲーム自身**（GAME.md §2.4。`234_probe_busy_display` の実測）:
    #
    #   * `is_button_enabled` が False のあいだ、Clock に載った
    #     `InstantaleApp.display_button_load` が約0.3秒ごとに `.` → `..` → `...` を
    #     `to_display_buttons` に書いて塗り、次のコマを自分で予約し直す
    #   * 待機中に `display_button_load` を呼ぶと、その呼び出しからも予約が始まる
    #     （**回し手が1本増える**）。True に戻ると、どの回し手も今の一覧を塗って止まる
    #   * `text_send_button.disabled = True`（自由入力を塞ぐ）
    #   * `app.text_input_disabled` は False のまま ＝ **これは機構ではない**
    #
    # だからこちらは旗を下ろすだけにし、回っていなければ1回だけ回し始める。
    # 以前は自前でコマを送っていて、ゲームの回し手と二重に回ったうえ、
    # 塗るたびに `display_button_load` を呼んで回し手を増やしていた（点が飛び、
    # 解いた後にも点が一瞬戻った。実機 2026-09-25）。
    #
    # **`app.buttons`（spec の一覧）には触らない。** ゲームも表示だけ差し替えて
    # いるので、こちらも表示だけにすれば後始末が要らない。

    def busy_slots(self, app):
        """待機表示を出す枠の数。実物のボタンウィジェット数に合わせる。"""
        hud = ui.find_hud(app)
        widgets = getattr(hud, "buttons", None) if hud is not None else None
        if isinstance(widgets, (list, tuple)) and widgets:
            return len(widgets)
        return max(1, len(list(getattr(app, "to_display_buttons", []) or [])))

    def set_send_button(self, app, enabled):
        """自由入力の送信ボタンを塞ぐ／戻す。効かなくても処理は続ける。"""
        hud = ui.find_hud(app)
        name = "enable_text_send_button" if enabled else "disable_text_send_button"
        toggle = getattr(hud, name, None) if hud is not None else None
        if callable(toggle):
            # HUD のウィジェットを触るのでメインスレッドへ回す。
            self.schedule(toggle, 0)

    def busy_state(self, app):
        """待機表示になっているかを見るための一行。前後で記録する用。"""
        return "is_button_enabled={!r} text_input_disabled={!r} buttons={!r}".format(
            getattr(app, "is_button_enabled", "<missing>"),
            getattr(app, "text_input_disabled", "<missing>"),
            list(getattr(app, "to_display_buttons", []) or [])[:6])

    def is_busy(self):
        """いま待機表示を出しているか。"""
        return bool(self._busy["on"])

    def busy_on(self, app):
        """待機表示を出す。ゲーム自身と同じ出し方（上の説明。GAME.md §2.4）。

        LLM を待つ間これを出さないと、**画面が固まったように見える**（GAME.md
        §2.4）。

        ワーカースレッドからも呼べる。ここで直に触るのは旗と一覧（`to_display_buttons`）
        だけで、画面に触る手（送信ボタン・点送りの始動）は Clock へ回す。
        ゲームが選択肢を組んだその場で覆いたいとき（組んだ次のフレームでゲームが塗る）に使う。

        枠に点が出ていれば（ゲームの待機の直後）、その点を一覧に書いておく。
        ゲームは待機を終えた次のフレームで今の一覧を塗るので、書いておかないと
        そのフレームだけ選択肢が見える。点送りは一覧の文字から次のコマを決めるので、
        続きから進む（実機 2026-09-25）。

        出している間にもう一度呼ばれても、戻す値（`is_button_enabled`）は
        取り直さない。取り直すと自分が立てた `False` を覚えてしまい、
        `busy_off` の後も選択肢が押せないまま残る。
        入れ子は数えない（先に来た `busy_off` で解く）。`busy_on` と対でなく
        `busy_off` だけを呼ぶ経路があるので、数えると解けなくなる側に倒れる。
        """
        busy = self._busy
        again = bool(busy["on"])
        if not again:
            busy["enabled"] = getattr(app, "is_button_enabled", None)
        busy["on"] = True
        slots = self.busy_slots(app)

        try:
            app.is_button_enabled = False
        except Exception:
            self._oops("cannot clear is_button_enabled")
        frame = ui.shown_dots(app)
        if frame is not None:
            try:
                app.to_display_buttons = [frame] * slots
            except Exception:
                self._oops("cannot hold the dots")
        self.set_send_button(app, False)

        if again:
            self.write("{}: busy on again ({} slots)".format(self.tag, slots))
            return slots

        def start():
            # 待っている間に解かれていたら何もしない。
            if not busy["on"]:
                return
            pending = ui.button_load_pending(app)
            if pending:
                # ゲームの点送りが回っている（ゲーム自身の待機の直後など）。増やさない。
                self.write("{}: the game is already turning the dots".format(self.tag))
                return
            loader = getattr(app, "display_button_load", None)
            if callable(loader):
                loader(0)       # 1コマ目を塗り、以後はゲームが自分で予約し直す

        self.schedule(start, 0)
        self.write("{}: busy on ({} slots) -> {}".format(
            self.tag, slots, self.busy_state(app)))
        return slots

    def busy_off(self, app, restore=True):
        """待機表示を解く。

        `restore=False` は「この後すぐ別の画面を出すので、
        選択肢は塗らない」（掲示板を開き直す経路。
        ここで元に戻すと一瞬だけ古い画面が見える）。
        """
        busy = self._busy
        busy["on"] = False
        try:
            app.is_button_enabled = (True if busy["enabled"] is None
                                     else busy["enabled"])
        except Exception:
            self._oops("cannot restore is_button_enabled")
        self.set_send_button(app, True)
        if restore:
            # `app.buttons` は触っていないので、いまの中身を塗り直すだけでよい。
            self.apply_buttons(app, None, "busy off")
        self.write("{}: busy off (restore={})".format(self.tag, restore))

    def busy_leave(self, app):
        """待つ間に別のセーブが開かれたとき（`state.other_save`）の、待機表示の解き方。

        続きの画面を出さないので、開いた先の選択肢を塗り直す（塗らないと点が残る）。
        開いた先のゲームが自由入力を塞いでいれば、送信ボタンは開けない。
        """
        self.busy_off(app, restore=True)
        if getattr(app, "text_input_disabled", None) is True:
            self.set_send_button(app, False)

    def apply_buttons(self, app, entries, tag):
        """選択肢を差し替えて画面に反映する。**必ず次のフレーム**で行う。

        押下と同じ流れの中で差し替えると
        `app.buttons` は変わるのに**画面は古いまま**になる。
        見えているものと押されるものが食い違うので、
        確認画面が出ていないように見えて裏では新しい選択肢が押せてしまう。

        ゲーム自身は押下の処理の中で描画しているので、
        こちらの差し替えはその **後**に置く必要がある。
        `Clock.schedule_once(..., 0)` なら次のフレーム、
        かつメインスレッドなので順序とスレッドが同時に片付く（選択肢を組むゲーム側の
        `execute` は別スレッドで走ることがある）。

        `entries` に None を渡すと差し替えはせず、
        いま
        `app.buttons` に入っているものを塗り直すだけ（ゲームが組んだ一覧に手を入れた場合用）。
        """
        def commit():
            before = list(getattr(app, "to_display_buttons", []) or [])
            if entries is not None:
                app.buttons = entries
            self.refresh(app)
            after = list(getattr(app, "to_display_buttons", []) or [])
            done = self.paint(app, after)
            self.write("{}: to_display_buttons {} -> {} via {}".format(
                tag, before, after, "+".join(done) if done else "(nothing)"))

        return self.schedule(commit, 0)

    # -- ゲームと同じ経路で自前のフェーズを起こす ---------------------------
    def start_phase(self, app, phase, choice_text, fallback=None):
        """`app.process_choice` に自前のフェーズを渡す。

        ゲーム自身は選択肢を変えるとき必ず
        `process_choice(マネージャ, 文字列)` を通し、
        その中で `execute` が別スレッドへ渡される。
        描画の面倒はその経路が見ているので、同じ経路に乗せる。
        フェーズは `execute(choice_text)` だけを持つ自前クラスでよい。
        **`PhaseSpec` には決して載せない。**

        待機中（点送りが回っている）なら外してから起こす。
        `process_choice` は自分で点送りを始めるので、残すと2本になって点が速くなる
        （実機 2026-09-25。締めの場面の間だけ 0.1 秒刻みになった。GAME.md §2.4）。
        """
        if getattr(app, "is_button_enabled", None) is False and ui.stop_button_load(app):
            self.write("{}: stopped the running dots before {}".format(
                self.tag, type(phase).__name__))
        try:
            app.process_choice(phase, choice_text)
            return True
        except Exception:
            self._oops("process_choice failed; falling back")
        if fallback is not None:
            try:
                fallback()
            except Exception:
                self._oops("direct dispatch failed")
        return False

    def run_phase(self, app, choice_text, fn, *args, label=None, acting=None,
                  busy_off_on_error=False, on_error=None):
        """押されたボタンの処理 `fn(app, *args)` を、ゲームと同じ経路（`start_phase`）で走らせる。

        MOD が各自で書いていた「`execute(choice_text)` だけを持つ自前のフェーズ」
        （`301_` / `307_` / `320_` / `325_` / `330_` / `331_` / `336_` / `348_` / `349_` / `350_`）の代わり。
        フェーズはこちらで作るので、`PhaseSpec` に載せない注意もここだけで済む。

          * `fn` はゲームの別スレッド（`execute` の中）で呼ばれる。例外はゲームへ抜けさせず、
            `ctx.log_exc("<tag>: phase <label> failed")` に残す（`label` を省くと `fn` の名前）
          * `acting=(dict, 鍵)` を渡すと、`fn` の間だけ `dict[鍵] = True` にし、終わったら（投げても）
            False に戻す（`325_` / `330_` / `331_` の連打よけ。2発目を捨てる判断は押下の側に残る）
          * `busy_off_on_error=True` なら、投げたときに待機表示（`busy_on`）が出ていれば解く（`336_`）
          * `on_error(app)` は投げたときに呼ぶ（その中の例外も残して握る）
          * `process_choice` が使えなければ `fn(app, *args)` を直に呼ぶ（写しの `fallback` と同じく、
            直に呼ぶ道では `acting` と失敗の手当てを通さない）

        `choice_text` を `fn` に渡したい側は `args` に入れる
        （`execute` が受ける文字列は `process_choice` に渡した `choice_text` そのもの）。
        `fn` の戻り値は `execute` の戻り値になる（投げたときは None）。
        処理が偽を返したときの手当て（`350_` の塗り直し）は `fn` の中に書く。
        戻り値は `start_phase` と同じ（`process_choice` に渡せたら True）。
        """
        name = label if label is not None else getattr(fn, "__name__", "phase")

        def run():
            if acting is not None:
                acting[0][acting[1]] = True
            try:
                return fn(app, *args)
            except Exception:
                self.ctx.log_exc("{}: phase {!r} failed".format(self.tag, name))
                try:
                    if busy_off_on_error and self.is_busy():
                        self.busy_off(app)
                    if on_error is not None:
                        on_error(app)
                except Exception:
                    self._oops("cleanup after phase {!r} failed".format(name))
                return None
            finally:
                if acting is not None:
                    acting[0][acting[1]] = False

        return self.start_phase(app, _RunPhase(run), choice_text,
                                fallback=lambda: fn(app, *args))

    # -- 手が空くのを待つ ---------------------------------------------------
    def _others_busy(self, app):
        """手が空いていない理由。ただし**自分が出している待機表示は数えない。**

        `busy_on` は `is_button_enabled=False` にする。
        これは「ゲームが忙しい」印ではなく「こちらが待たせている」印なので、
        そのまま
        `busy_signals` に通すと**自分の出した印が消えるのを自分で待つ**ことになる。
        誰も消さないので必ずタイムアウトまで進まない。

        実際に踏んだ: `301_` の「会話を閉じてから掲示板を開く」経路は、
        NPC 一覧が一瞬見えるのを隠すため `busy_on` してから
        `end_conversation` を呼ぶ。
        その中の `when_idle` がこの印を見て待ち続け、
        掲示板が開くのが
        `proceed_on_timeout` の分だけ遅れていた（`tools/tests/test_quest_offer.py` が捕まえていた失敗）。

        他の2つ（`is_adding_text` / `is_popup_window_opened`）はゲーム側が立てるものなので、
        そのまま数える。
        """
        reasons = ui.busy_signals(app)
        if self.is_busy():
            reasons = [r for r in reasons if r != "is_button_enabled=False"]
        return reasons

    def when_idle(self, app, then, timeout=ui.IDLE_TIMEOUT, settle=ui.IDLE_SETTLE,
                  poll=ui.IDLE_POLL, cancel_if=None, proceed_on_timeout=False,
                  tag="idle"):
        """手が空いてから `then` を走らせる。

        移動の後始末（テキストの流し込み・ボタンの張り替え）の最中に割り込むと噛み合わない（`300_` の実測）。
        **会話の終了処理も同じ**で、要約の流し込みが続いている間に掲示板を開いたり `add_text` したりすると、
        こちらの出力が押し流される。

        `cancel_if` は理由の文字列（または None）を返す関数。
        前提が崩れたら取り消す（待っている間に施設を出た、戦闘に入った等）。
        `proceed_on_timeout` は「待ちきれなくても実行する」。
        既に確定した行動の後始末では、遅れても実行する方が正しい。

        既に手が空いているなら見張りは立てず、
        その場で予約する（無駄に 1ポーリング分待たないため）。

        `settle` の間もプレイヤーは押せるので、`then` の直前にもう一度見る。
        塞がっていれば見張りに戻り、`cancel_if` が理由を返せば取り消す。
        見ずに走らせていた頃、`300_` が「売買する」で開いた売買の窓の上から会話を始め、
        窓を閉じると窓を開く前の選択肢が戻って、会話が閉じられないまま立ち絵が付いてきた（実機）。
        """
        deadline = time.monotonic() + timeout

        def settled():
            if not self._others_busy(app) and not (cancel_if is not None and cancel_if()):
                then()
                return
            if tick(0.0) is not False:
                self._interval(tick, poll)

        def tick(_dt):
            try:
                if cancel_if is not None:
                    reason = cancel_if()
                    if reason:
                        self.write("{}: cancelled ({})".format(tag, reason))
                        return False
                busy = self._others_busy(app)
                if not busy:
                    self.schedule(settled, settle)
                    return False
                if time.monotonic() > deadline:
                    if proceed_on_timeout:
                        self.write("{}: still busy {} after {:.0f}s; going ahead"
                                   .format(tag, busy, timeout))
                        self.schedule(then, 0)
                    else:
                        self.write("{}: gave up waiting for idle ({:.0f}s) {}"
                                   .format(tag, timeout, busy))
                    return False
                return True
            except Exception:
                self._oops("{}: idle watch failed".format(tag))
                return False

        # 1回目はその場で見る。
        # False が返ったなら片が付いている（実行を予約した、
        # または取り消した）ので見張りは要らない。
        if tick(0.0) is False:
            return True
        return self._interval(tick, poll)

    # -- 会話を閉じる -------------------------------------------------------
    def end_conversation(self, app, end_entry, follow_up, end_text=None,
                         on_abort=None, poll=ui.END_POLL, timeout=ui.END_TIMEOUT,
                         tag="end conversation"):
        """会話をゲーム自身の経路で閉じてから `follow_up(app)` を走らせる。

        閉じずに画面を変えると **NPC の立ち絵が消えずに移動しても付いてくる**（`301_` で実際に起きた）。
        会話は「状態」であって画面ではない。
        立ち絵の片付けも関係値の更新も会話の要約も終了処理の中にある。

        起こし方は「画面にある『会話を終了する』ボタンの
        spec をそのまま使い、**`end_text` だけ差し替える**」。
        `end_text` は `'<行動: 会話を終了する>'` という自由記述なので、
        そこに事情を書いておけば会話の要約とライフログにその通り残る。
        引数の意味を推測せずに済むうえ、記録も正しくなる（`302_` で確立）。

        終了処理は要約で LLM を回すことがあるので、
        `in_conversation` が落ちるのを見張り、
        落ちてから**手が空くのを待って** `follow_up` を呼ぶ。

        `on_abort(理由)` は閉じられなかったときに呼ばれる。
        **待ちが打ち切られる経路が必ずあるので、
        呼び出し側は「実行中」の印をここで戻すこと**（でないと以後ずっとボタンが効かなくなる）。
        戻り値は同期的に失敗しなかったか。
        """
        def abort(reason):
            self.write("{}: aborted ({})".format(tag, reason))
            if on_abort is not None:
                try:
                    on_abort(reason)
                except Exception:
                    self._oops("{}: on_abort failed".format(tag))

        if not getattr(app, "in_conversation", False):
            # もう会話が終わっている（施設側から入った等）。
            # そのまま進む。
            self.write("{}: not in a conversation; continuing".format(tag))
            return self.when_idle(app, lambda: follow_up(app),
                                  proceed_on_timeout=True, tag=tag)

        manager = self._end_manager(app, end_entry, end_text)
        if manager is None:
            abort("could not build ConversationEndManager")
            return False

        text = (end_entry or {}).get("text") or i18n.game("会話を終了する")
        self.write("{}: process_choice(ConversationEndManager, {!r})".format(tag, text))
        try:
            app.process_choice(manager, text)
        except Exception:
            self._oops("ending the conversation failed")
            abort("process_choice raised")
            return False

        deadline = time.monotonic() + timeout

        def wait_for_end(_dt):
            try:
                if getattr(app, "in_conversation", False):
                    if time.monotonic() > deadline:
                        abort("timed out after {:.0f}s".format(timeout))
                        return False
                    return True
                self.write("{}: closed; continuing".format(tag))
                # 要約の流し込みが続いていることがあるので、手が空くまで待つ。
                # 行動は既に確定しているので、待ちきれなくても実行する。
                self.when_idle(app, lambda: follow_up(app),
                               proceed_on_timeout=True, tag=tag)
                return False
            except Exception:
                self._oops("{}: watch failed".format(tag))
                abort("watch failed")
                return False

        if not self._interval(wait_for_end, poll):
            # 見張りを立てられなかった（Clock が無い）。
            # 閉じる指示は既に出しているので、呼び出し側の「実行中」の印は必ず戻す。
            abort("cannot watch for the conversation to close")
            return False
        return True

    def _end_manager(self, app, end_entry, end_text):
        """画面のボタンの args を写し、`end_text` だけ差し替えて組み立てる。"""
        end_cls = ui.cls_of("ConversationEndManager")
        if end_cls is None:
            return None
        args = ui.spec_args(end_entry) or []
        if end_text is not None and len(args) >= 3:
            new_args = list(args)
            new_args[2] = end_text
            try:
                return end_cls(app, *new_args)
            except Exception:
                self._oops("ConversationEndManager({!r}) failed".format(new_args))
        # 差し替えに失敗したら、ボタンの spec をそのまま起こす。
        # 記録は普通の会話終了と同じになるが、閉じられることの方が大事。
        if args:
            try:
                return end_cls(app, *args)
            except Exception:
                self._oops("ConversationEndManager({!r}) failed".format(args))
        return None
