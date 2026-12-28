# -*- coding: utf-8 -*-
"""ローダの `stall_answers`（代わりの答え）と `stall_charamake`（キャラを作る画面の戻し）をゲーム抜きで通す。

    python tools/tests/test_stall_recovery.py

確認するもの:

  代わりの答え … リクエストの失敗だけを決まった文に替え、ほかの例外は通す。ゲームの返却型で返し、型に無い項目は落とす。
                  型が無ければ同じ項目を持つ物。名前が引けない帰還は例外のまま
  会話の終わり … 同じ相手で続けて2回失敗したときだけ答える。間に答えが届いたら数え直す
  訓練の代金   … リクエストの失敗で中断したら押す前の額に戻す。ほかの例外と、減っていないときは触らない
  作成画面     … 「…」に書き換わる前の文に戻し、ランダム作成・立ち絵・「人生を始める」を押せる形にする。
                  審査の失敗では、ランダム作成と立ち絵のフラグに触らない。理由は次に何かが動き出したら消える
"""
import os
import sys
import types

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import i18n, stall_answers, stall_charamake, stalls    # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


for module in (stall_answers, stall_charamake):
    module.log = lambda *a, **k: None
stall_charamake.log_exc = lambda *a, **k: None


class Structure(object):
    """pydantic の型の代わり（`model_fields` と `model_construct` だけ）。"""

    def __init__(self, **fields):
        self.__dict__.update(fields)

    @classmethod
    def model_construct(cls, **fields):
        return cls(**fields)


def structure(*names):
    return type("Result", (Structure,), {"model_fields": dict.fromkeys(names)})


def failing(shape=None):
    def orig(*_args, **_kwargs):
        raise stalls.LLMRequestFailed("x", "BadRequestError 400", shape)
    return orig


def raised(call):
    try:
        call()
    except Exception as exc:
        return exc
    return None


def ask(name):
    return stall_answers.answering(name, stalls.is_failed_request)


def answers_checks():
    print("代わりの答え")
    check("始まりの語りは空の文", ask("narrator_initial")(failing()) == "")
    check("移動の語りも空の文", ask("narrator")(failing()) == "")
    check("答えが届けばそのまま", ask("narrator")(lambda *_a: "text") == "text")
    check("ほかの例外は通す", isinstance(raised(lambda: ask("narrator")(lambda: {}["x"])), KeyError))

    shape = structure("battle_log_summary", "narration", "choices")
    result = ask("quest_battle_log_summarizer")(failing(shape), 1, 2, 3, "a" * 5000 + "end")
    check("戦闘の後はゲームの返却型で返す", type(result) is shape, type(result))
    check("戦闘の記録は終わりの側を残して切る",
          len(result.battle_log_summary) == stall_answers.BATTLE_LOG_LIMIT and result.battle_log_summary.endswith("end"))
    check("先へ進む選択肢がある", result.choices == ["先へ進む"], result.choices)
    result = ask("quest_battle_log_summarizer")(failing(shape), 1, 2, 3, "")
    check("戦闘の記録が空でも要約は空にしない", bool(result.battle_log_summary))
    boss = ask("quest_boss_battle_log_summarizer")(failing(structure("battle_log_summary", "narration")), combat_log="x")
    check("ボスの後は選択肢を持たない", not hasattr(boss, "choices") and boss.battle_log_summary == "x", vars(boss))
    fled = ask("quest_boss_battle_escaped_log_summarizer")(failing(shape), 1, 2, 3, "ran")
    check("ボスから逃げた後は選択肢を持つ", fled.choices == ["先へ進む"] and fled.battle_log_summary == "ran", vars(fled))

    quest = types.SimpleNamespace(quest_title="Q")
    party = {"0": types.SimpleNamespace(name="A"), "1": types.SimpleNamespace(name="B")}
    done = ask("quest_summarizer")(failing(structure("summary_for_party", "summary_for_area")), quest, [], party)
    check("帰還の要約は仲間と依頼の名前", done.summary_for_party == "A、Bは依頼「Q」を果たした。", done.summary_for_party)
    check("型に無い項目は入れない", sorted(vars(done)) == ["summary_for_area", "summary_for_party"], vars(done))
    with i18n.override("en"):
        done = ask("quest_summarizer")(failing(), {"quest_title": "Q"}, [], party)
    check("英語の画面では英語", done.summary_for_party == 'A, B completed the quest "Q".', done.summary_for_party)
    check("型が分からなければ同じ項目を持つ物", done.next_rumor == "", vars(done))
    story = ask("quest_summarizer_story")(failing(), quest, [], party, 3, 4, 5, 6, "next")
    check("ストーリークエストでは次の噂に次の依頼の概要", story.next_rumor == "next", vars(story))
    check("仲間の名前が引けなければ例外のまま",
          stalls.is_failed_request(raised(lambda: ask("quest_summarizer")(failing(), quest, [], {}))))

    print("会話の終わり")
    vars(sys).pop(stall_answers._STATE_ATTR, None)
    player, first, second = (types.SimpleNamespace(name=name) for name in ("P", "N", "M"))
    talk = ask("conversation_resolver")
    shape = structure("summary")

    def end(who):
        return talk(failing(shape), player, [], None, who)
    check("1回目は例外のまま（押し直せる）", stalls.is_failed_request(raised(lambda: end(first))))
    check("別の相手の失敗は数えない", stalls.is_failed_request(raised(lambda: end(second))))
    check("続けて2回目で終わる", end(first).summary == "Pと言葉を交わした。")
    check("終わったら数え直す", stalls.is_failed_request(raised(lambda: end(first))))
    talk(lambda *_a: "ok", player, [], None, first)
    check("間に答えが届いたら数え直す", stalls.is_failed_request(raised(lambda: end(first))))
    play, real = {"key": "W×P"}, (stall_answers.ui.find_app, stall_answers.state.playthrough_key)
    stall_answers.ui.find_app, stall_answers.state.playthrough_key = lambda: page_app, lambda _app: play["key"]
    page_app = types.SimpleNamespace()
    try:
        vars(sys).pop(stall_answers._STATE_ATTR, None)
        raised(lambda: end(first))
        play["key"] = "W×別人"
        check("別の周回の同じ名前の相手の失敗は、続けての失敗に数えない", stalls.is_failed_request(raised(lambda: end(first))))
        play["key"] = "W×P"
        check("  → 同じ周回なら数える", end(first).summary == "Pと言葉を交わした。")
    finally:
        stall_answers.ui.find_app, stall_answers.state.playthrough_key = real
    vars(sys).pop(stall_answers._STATE_ATTR, None)

    print("訓練の代金")
    execute = stall_answers.refunding(stalls.is_failed_request)

    def train(paid, exc):
        owner = types.SimpleNamespace(app=types.SimpleNamespace(player=types.SimpleNamespace(gold=5000)))

        def orig(self):
            self.app.player.gold -= paid
            if exc is not None:
                raise exc
            return "done"
        error = raised(lambda: execute(orig, owner))
        return owner.app.player.gold, error
    failed = stalls.LLMRequestFailed("x", "y")
    check("リクエストの失敗なら戻し、例外は通す", train(1000, failed) == (5000, failed))
    check("ほかの例外では戻さない", train(1000, KeyError("x"))[0] == 4000)
    check("通れば払ったまま", train(1000, None) == (4000, None))
    check("増えていたら触らない", train(-10, failed)[0] == 5010)


class Field(object):
    def __init__(self, text="", parent=None):
        self.text, self.parent, self.disabled = text, parent, False


def charamake_checks():
    print("キャラを作る画面")
    said = []
    stall_charamake.say = lambda _page, reason: said.append(reason)
    page = types.SimpleNamespace(name_input=Field("typed"), profile_button=Field("old profile"), image_load_text=Field(""),
                                 start_button=Field("start"), is_image_generating=False)
    root = types.SimpleNamespace(current=stall_charamake.ui.CHARACTER_CREATE_SCREEN, get_screen=lambda _name: page)
    app = types.SimpleNamespace(root=root)
    names = ("name_input", "profile_button", "image_load_text", "start_button")

    def begin(*loading, dice=False, image=False):
        vars(sys).pop(stall_charamake._STATE_ATTR, None)
        story = types.SimpleNamespace(loading_fields={name: name in loading for name in names}, dice_disabled=dice)
        page.is_image_generating = image
        stall_charamake.remember(story, page)
        for name in loading:
            getattr(page, name).text = ".."
        stall_charamake.remember(story, page)       # 動きの2回目。「…」を元の文として覚えない
        return story

    check("点だけの文が「…」", stall_charamake.is_dots("..") and not stall_charamake.is_dots("")
          and not stall_charamake.is_dots("a.") and not stall_charamake.is_dots(None))

    story = begin("name_input", "profile_button", "image_load_text", dice=True, image=True)
    check("ランダム作成の失敗を戻す", stall_charamake.recover(app, "generate_random_character", "why"))
    check("欄は押す前の文", (page.name_input.text, page.profile_button.text, page.image_load_text.text)
          == ("typed", "old profile", ""), vars(page))
    check("ランダム作成と立ち絵が押せる", story.dice_disabled is False and page.is_image_generating is False)
    check("生成中の欄が残らない", not any(story.loading_fields.values()), story.loading_fields)
    check("理由を出す", said == ["why"], said)

    story = begin("image_load_text", dice=True, image=True)
    stall_charamake.recover(app, "generate_look_thread", "why")
    check("立ち絵の失敗でも両方が押せる", story.dice_disabled is False and page.is_image_generating is False)

    story = begin("start_button", dice=True, image=True)
    page.start_button.disabled = True
    stall_charamake.recover(app, "check_content_violation_async", "why")
    check("審査の失敗で「人生を始める」が押せる", page.start_button.text == "start" and not page.start_button.disabled
          and not story.loading_fields["start_button"])
    check("  → ランダム作成と立ち絵には触らない", story.dice_disabled is True and page.is_image_generating is True)

    class StoryApp(object):
        def generate_random_character(self):
            raise KeyError("1")
    before = raised(StoryApp().generate_random_character)
    story = begin("name_input", "image_load_text", dice=True, image=True)
    failed = stall_charamake.story_of(before.__traceback__)
    check("死んだスレッドの作成画面を引く", type(failed) is StoryApp and stall_charamake.story_of(raised(lambda: {}["x"]).__traceback__) is None)
    del said[:]
    check("前に開いた作成画面の失敗では、いまの画面に触らない",
          not stall_charamake.recover(app, "generate_random_character", "why", failed) and not said
          and story.loading_fields["name_input"] and story.dice_disabled and page.is_image_generating, story.loading_fields)
    check("いまの作成画面の失敗なら戻す", stall_charamake.recover(app, "generate_random_character", "why", story)
          and not any(story.loading_fields.values()))

    root.current = "hud"
    check("別の画面なら何もしない", not stall_charamake.recover(app, "generate_look_thread", "why"))
    root.current = stall_charamake.ui.CHARACTER_CREATE_SCREEN

    removed = []
    note = types.SimpleNamespace(parent=types.SimpleNamespace(remove_widget=removed.append))
    begin()
    stall_charamake._state()["note"] = note
    begin_story = types.SimpleNamespace(loading_fields={"image_load_text": False})
    stall_charamake.remember(begin_story, page)
    check("何も動いていなければ理由を残す", not removed)
    begin_story.loading_fields["image_load_text"] = True
    stall_charamake.remember(begin_story, page)
    check("次に動き出したら理由を外す", removed == [note], removed)

    page.skill_text = Field("skill")
    del removed[:]
    vars(sys).pop(stall_charamake._STATE_ATTR, None)
    story = types.SimpleNamespace(loading_fields={"image_load_text": True, "skill_text": True}, dice_disabled=True)
    page.is_image_generating = True
    stall_charamake.remember(story, page)
    stall_charamake.recover(app, "generate_look_thread", "why")
    stall_charamake._state()["note"] = note
    check("立ち絵の失敗では、同時に動いている別の欄の生成を止めない", story.loading_fields == {"image_load_text": False, "skill_text": True},
          story.loading_fields)
    stall_charamake.remember(story, page)
    check("前から続いている生成の動きでは理由を外さない", not removed)
    story.loading_fields["skill_text"] = False
    stall_charamake.remember(story, page)
    check("それが終わっても理由を残す", not removed)
    story.loading_fields["skill_text"] = True
    stall_charamake.remember(story, page)
    check("同じ欄でも、新しく始まった生成なら外す", removed == [note], removed)
    vars(sys).pop(stall_charamake._STATE_ATTR, None)


def install_checks():
    print("取り付け")
    wrapped, prompts = {}, []

    class Ctx(BaseCtx):
        def wrap(self, target, **options):
            def decorator(func):
                wrapped[target] = options
                return func
            return decorator
    original = stall_answers.llm.wrap_prompt
    stall_answers.llm.wrap_prompt = lambda _ctx, target, **options: prompts.append((target, options)) or (lambda f: f)
    try:
        stall_answers.install(Ctx(), stalls.is_failed_request)
        stall_charamake.install(Ctx())
    finally:
        stall_answers.llm.wrap_prompt = original
    check("代わりの答えは英語用のモジュールにも当たる窓口で包む", len(prompts) == len(stall_answers.ANSWERS), prompts)
    check("訓練と作成画面の動きを包む",
          set(wrapped) == {stall_answers.TRAINING_TARGET, stall_charamake.ANIMATION_TARGET}, wrapped)
    check("対象が無くても起動を止めない",
          all(options.get("required") is False for options in list(wrapped.values()) + [o for _t, o in prompts]))


answers_checks()
charamake_checks()
install_checks()
print()
if failures:
    print("{} failure(s)".format(len(failures)))
    sys.exit(1)
print("all passed")
