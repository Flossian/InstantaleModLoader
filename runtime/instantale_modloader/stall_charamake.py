# -*- coding: utf-8 -*-
"""キャラを作る画面のスレッドが死んだとき、画面を押せる形に戻す（`stalls` の一部）。

作成画面は、LLM に頼んでいる欄を `StoryApp.loading_fields` に入れ、欄の文を「…」で動かす。
スキルと特質の生成はゲームが後始末をする（`run_with_loading_cleanup`）が、次の3つはスレッドが死ぬと戻らない
（VERIFICATION.md §3.92）。

  * ランダム作成（`generate_random_character`） … 全部の欄が「…」のまま、ランダム作成も効かない
  * 立ち絵（`generate_look_thread`） … 絵の欄が「…」のままで、押しても作り直せない。
    ランダム作成から続けて作っていたときは、ランダム作成も効かない
  * 「人生を始める」の審査（`check_content_violation_async`） … ボタンが「…」のまま押せない

欄の文は、動きが書き換える前の物を記録しておき、死んだら戻す。理由は絵の欄の中央に出す。
審査が失敗しても、通ったことにはしない。押し直せる形に戻すだけ。
"""
from __future__ import annotations

import sys

from . import frames, log, log_exc, ui

STORY_APP = "scripts.create_world:StoryApp"
STORY_APP_CLS = STORY_APP.split(":")[1]
#: 欄の文を「…」に書き換える動き（一定の間隔で呼ばれる）。
ANIMATION_TARGET = STORY_APP + "._update_loading_animation"

START_FIELD = "start_button"
LOOK_FIELD = "image_load_text"
#: 立ち絵を作っている間だけ真になる画面の属性。真の間、絵の欄の押下は捨てられる。
GENERATING_FLAG = "is_image_generating"
#: スレッドの target: 戻す欄。None は「人生を始める」以外の全部。
THREADS = {
    "generate_random_character": None,
    "generate_look_thread": (LOOK_FIELD,),
    "check_content_violation_async": (START_FIELD,),
}

#: 理由の文の字の大きさ（ゲームの本文と同じ）と、絵の欄の幅に対する折り返しの幅。
REASON_FONT_SIZE = 20
REASON_WIDTH = 0.9
#: 立ち絵の上でも読めるようにする縁取りの太さ。
REASON_OUTLINE = 2

_STATE_ATTR = "_instantale_stall_charamake"


def _state():
    """作成画面の記録。`story` は最後に動いた `StoryApp`、`texts` は欄の書き換えられる前の文。"""
    state = vars(sys).setdefault(_STATE_ATTR, {})
    state.setdefault("story", None)
    state.setdefault("texts", {})
    state.setdefault("note", None)      # 出している理由のラベル
    state.setdefault("going", ())       # 理由を出した時に生成中だった欄
    return state


def is_dots(text) -> bool:
    """動きが書いた「…」か（点だけの文。空の文は違う）。"""
    return isinstance(text, str) and bool(text.strip()) and not text.strip().strip(".…")


def screen(app):
    """作成画面。出ていなければ None。"""
    if not ui.on_character_create(app):
        return None
    try:
        return app.root.get_screen(ui.CHARACTER_CREATE_SCREEN)
    except Exception:
        log_exc("stall guard: cannot find the character creation screen")
        return None


def _loading(story):
    fields = frames.attr(story, "loading_fields", None)
    try:
        return [name for name, on in dict(fields).items() if on]
    except Exception:
        return []


def remember(story, page):
    """これから「…」に書き換えられる欄の、今の文を記録する。"""
    state = _state()
    if state["story"] is not story:
        state["story"], state["texts"] = story, {}
    loading = _loading(story)
    state["going"] = [name for name in state["going"] if name in loading]
    if set(loading) - set(state["going"]):
        hush()                          # 理由を出した後に始まった生成が在る
    for name in loading:
        text = frames.attr(frames.attr(page, name, None), "text", None)
        if isinstance(text, str) and not is_dots(text):
            state["texts"][name] = text


def say(page, reason):
    """理由を絵の欄の中央に出す。次に何かの生成が始まったら `hush` が外す（前から続いている生成では外さない）。

    ゲームの欄（`image_load_text`）には書かない。文が入っている間は生成中とみなされ、「人生を始める」が押せない。
    """
    from kivy.uix.label import Label
    hush()
    label = frames.attr(page, LOOK_FIELD, None)
    if label is None or label.parent is None:
        return
    note = Label(text=reason, font_name=label.font_name, font_size=ui.upx(REASON_FONT_SIZE), color=label.color,
                 text_size=(label.width * REASON_WIDTH, None), halign="center",
                 outline_width=REASON_OUTLINE, outline_color=(0, 0, 0, 1),
                 size_hint=label.size_hint, pos_hint=dict(label.pos_hint))
    label.parent.add_widget(note)
    _state()["note"] = note


def hush():
    """出している理由を外す。"""
    state = _state()
    note, state["note"] = state["note"], None
    if note is not None and note.parent is not None:
        note.parent.remove_widget(note)


def story_of(tb):
    """死んだスレッドを走らせていた作成画面（`StoryApp`）。トレースバックに居なければ None。"""
    while tb is not None:
        found = tb.tb_frame.f_locals.get("self")
        if type(found).__name__ == STORY_APP_CLS:
            return found
        tb = tb.tb_next
    return None


def recover(app, target, reason, failed=None):
    """死んだスレッドの欄を戻し、理由を絵の欄に出す。戻せたら真。メインスレッドで呼ぶ。

    `failed` は死んだスレッドの作成画面（`story_of`）。作成画面を開き直した後に前の画面のスレッドが死んだのなら、
    いまの画面は動いているので触らない。
    """
    page, state = screen(app), _state()
    story = state["story"]
    if page is None or story is None:
        log("stall guard: no character creation screen to recover ({})".format(target), level="WARN")
        return False
    if failed is not None and failed is not story:
        log("stall guard: {} died on a character creation screen that is already closed".format(target))
        return False
    names = THREADS[target]
    if names is None:
        names = [name for name in _loading(story) if name != START_FIELD]
    if target != "check_content_violation_async":
        # ランダム作成は、続けて作る立ち絵ができるまで効かない。立ち絵で死んだときも解く
        story.dice_disabled = False
        setattr(page, GENERATING_FLAG, False)
    for name in names:
        story.loading_fields[name] = False
        field = frames.attr(page, name, None)
        if field is None:
            continue
        # 記録が無いのは、動きが1回も走らないうちに死んだとき。文はまだ書き換えられていない
        if is_dots(frames.attr(field, "text", None)):
            field.text = state["texts"].get(name, "")
        if name == START_FIELD:
            field.disabled = False
    say(page, reason)
    state["going"] = _loading(story)
    log("stall guard: recovered the character creation screen ({}: {})".format(target, ", ".join(names)))
    return True


def install(ctx):
    @ctx.wrap(ANIMATION_TARGET, required=False, safe=True)
    def update_loading_animation(orig, self, *args, **kwargs):
        try:
            page = screen(ui.find_app())
            if page is not None:
                remember(self, page)
        except Exception:
            log_exc("stall guard: cannot remember the fields of the character creation screen")
        return orig(self, *args, **kwargs)
