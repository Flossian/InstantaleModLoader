# -*- coding: utf-8 -*-
"""ローダの窓口 `quest_generation`（依頼の生成に渡す引数を分け合う）をゲーム抜きで通す。

    python tools/tests/test_quest_generation.py

  順      … 生成ごとの書き換え（新しい順）→ 1回だけの rewrite（置いた順の逆）→ brief と difficulty（置いた順）→ orig → after
  1回     … 当てたら下げる。期限切れは当てずに捨てて1行残す。cancel で下げる。置き直すと差し替える
  形      … 位置で来ても名前で来ても、来た形のまま渡す。来ていない引数は足さない
  守り    … rewrite / after が投げても残りと orig は止めない。用済みの ctx の登録は当てない。int でない難易度は外す
  包み    … 1つの世代につき1枚。apply() の外の offer では包みを立てない
  待つ間  … 答えを待つ間に別のセーブが開かれたら SaveChanged で打ち切り、ゲームに依頼を書き込ませない
  掲示板  … on_board：作らせるものがあれば待機・知らせ・開き直しを1回。重なった押下は捨て、別のセーブなら抜ける
  make    … ゲームに作らせて増えた依頼の id を返す。作れない・投げた・待つ間に別のセーブが開かれたら None で、offer を残さない
"""
import os
import sys
import types

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir, os.pardir, "runtime"))
from instantale_modloader import quest_generation as qg, state, ui  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print("  {}  {}{}".format("ok  " if ok else "FAIL", name, "  " + str(detail) if not ok and detail else ""))
    if not ok:
        failures.append(name)


class Ctx(BaseCtx):
    seq = 0

    def __init__(self):
        Ctx.seq += 1
        self.generation = Ctx.seq
        self.hooks = {}
        self.dead = False

    def superseded(self):
        return self.dead


calls = []


def orig(*args, **kwargs):
    calls.append((args, kwargs))
    return {"quest_title": "題"}


POS = ("世界", "街", "街の概要", "街の構造", "周辺", 10)


def area_of(call):
    args, kwargs = call
    return kwargs["area_description"] if "area_description" in kwargs else args[4]


def difficulty_of(call):
    args, kwargs = call
    return kwargs["quest_difficulty"] if "quest_difficulty" in kwargs else args[5]


lines = []
write = lines.append

print("[包み]")
qg.reset()
ctx = Ctx()
check("apply() の中の install で包む", qg.install(ctx, write) and qg.TARGET in ctx.hooks)
check("同じ世代では2枚目を包まない", qg.install(ctx, write) is False)
hook = ctx.hooks[qg.TARGET]
other = Ctx()
qg.offer("x", other, brief="b")
check("offer では包みを立てない", qg.TARGET not in other.hooks)
qg.cancel("x")

print("[順]")
order = []
qg.on("328", ctx, lambda r: (order.append("328"), r.set("area_description", "伏せた")), write=write)
qg.on("999", ctx, lambda r: order.append("999"), write=write)
qg.offer("318", ctx, rewrite=lambda r: (order.append("318"), r.set("quest_difficulty", r.get("quest_difficulty") + 5)),
         tag="search", write=write)
qg.offer("325", ctx, brief="+道", difficulty=40, after=lambda res: order.append("after325"), write=write)
qg.offer("338", ctx, brief="+出来事", after=lambda res: order.append("after338:" + res["quest_title"]), write=write)
calls.clear()
result = hook(orig, *POS)
check("生成ごとの書き換えは新しい順、1回の rewrite はその後", order[:3] == ["999", "328", "318"], order)
check("after は orig の後に置いた順", order[3:] == ["after325", "after338:題"], order)
check("伏せた後に brief を置いた順で足す", area_of(calls[-1]) == "伏せた+道+出来事", area_of(calls[-1]))
check("明示の難易度が上乗せより勝つ", difficulty_of(calls[-1]) == 40, difficulty_of(calls[-1]))
check("orig の戻り値を返す", result == {"quest_title": "題"})
check("当てた offer は下げる", not any(qg.pending(o) for o in ("318", "325", "338")))
calls.clear()
hook(orig, *POS)
check("次の生成には当てない（生成ごとの書き換えだけ）", area_of(calls[-1]) == "伏せた" and difficulty_of(calls[-1]) == 10)
qg.off("328")
qg.off("999")

print("[形]")
qg.offer("325", ctx, brief="+道", difficulty=30)
calls.clear()
hook(orig, world_overview="世界", settlement_name="街", settlement_overview="概要",
     settlement_structure_description="構造", area_description="周辺", quest_difficulty=5)
args, kwargs = calls[-1]
check("名前で来たら名前のまま渡す", args == () and kwargs["area_description"] == "周辺+道" and kwargs["quest_difficulty"] == 30)
lines.clear()
qg.offer("325", ctx, brief="+道", write=write)
calls.clear()
hook(orig, "世界", "街")
check("来ていない引数は足さない", calls[-1] == (("世界", "街"), {}), calls[-1])
check("→ 足せなかったことを1行残す", any("was not passed" in line for line in lines), lines)

print("[1回]")
qg.offer("325", ctx, brief="+古い")
qg.offer("325", ctx, brief="+新しい")
calls.clear()
hook(orig, *POS)
check("置き直すと差し替える", area_of(calls[-1]) == "周辺+新しい", area_of(calls[-1]))
qg.offer("325", ctx, brief="+道")
check("cancel で下げる", qg.cancel("325") and not qg.pending("325"))
calls.clear()
hook(orig, *POS)
check("→ 下げたものは当てない", area_of(calls[-1]) == "周辺")
lines.clear()
qg.offer("325", ctx, brief="+道", ttl=-1, write=write)
calls.clear()
hook(orig, *POS)
check("期限切れは当てない", area_of(calls[-1]) == "周辺")
check("→ 1行残す", any("stale request" in line for line in lines), lines)
check("→ 捨てる", not qg.pending("325"))

print("[守り]")
lines.clear()
qg.on("bad", ctx, lambda r: 1 / 0, write=write)
qg.offer("325", ctx, brief="+道", after=lambda res: 1 / 0, write=write)
calls.clear()
result = hook(orig, *POS)
check("rewrite と after が投げても orig は呼ぶ", area_of(calls[-1]) == "周辺+道" and result == {"quest_title": "題"})
check("→ 投げたことを残す", sum("WARN quest_generation" in line for line in lines) == 2, lines)
qg.off("bad")
dead = Ctx()
qg.on("dead", dead, lambda r: r.set("area_description", "死んだ"))
qg.offer("dead2", dead, brief="+死んだ")
dead.dead = True
calls.clear()
hook(orig, *POS)
check("用済みの ctx の登録は当てない", area_of(calls[-1]) == "周辺", area_of(calls[-1]))
check("→ owners にも出さない", "dead" not in qg.owners())
lines.clear()
qg.offer("325", ctx, brief="+道", difficulty="12", write=write)
calls.clear()
hook(orig, *POS)
check("int でない難易度は外し、brief は当てる", difficulty_of(calls[-1]) == 10 and area_of(calls[-1]) == "周辺+道")
check("→ 外したことを残す", any("is not an int" in line for line in lines), lines)
qg.offer("325", ctx, difficulty=True)
calls.clear()
hook(orig, *POS)
check("真偽値は難易度にしない", difficulty_of(calls[-1]) == 10)
qg.reset()

print("[make]")
app = types.SimpleNamespace(world=types.SimpleNamespace(quests={"9": "前からの依頼"}), key="世界×主人公")
state.playthrough_key = lambda a: a.key
ui.quest_ids = lambda a: list(a.world.quests)
ui.find_app = lambda: app
ctx = Ctx()
ctx.log_exc = lambda what: lines.append("exc " + what)
qg.install(ctx, write)
hook = ctx.hooks[qg.TARGET]


def board(during=None, add=("10",), waiting=None):
    """ゲームの掲示板。生成のプロンプトを通してから依頼を足す。"""
    class DisplayQuestChoice:
        def __init__(self, a):
            self.app = a

        def generate_random_quest(self):
            def answer(*args, **kwargs):
                if waiting is not None:
                    waiting()                   # 生成の答えを待つ間に起きること
                return orig(*args, **kwargs)
            hook(answer, *POS)
            if during is not None:
                during()
            self.app.world.quests.update(dict.fromkeys(add, "新しい依頼"))
    ui.cls_of = lambda name: DisplayQuestChoice if name == "DisplayQuestChoice" else None


def make(**kwargs):
    app.world, app.key = types.SimpleNamespace(quests={"9": "前からの依頼"}), "世界×主人公"
    calls.clear()
    lines.clear()
    return qg.make(app, "325", ctx, brief="+道", difficulty=40, tag="road", write=write, **kwargs)


board()
after = []
check("増えた依頼の id を返す", make(after=after.append) == "10")
check("→ brief・難易度・after が当たり、offer は残らない", (area_of(calls[-1]), difficulty_of(calls[-1])) == ("周辺+道", 40)
      and after == [{"quest_title": "題"}] and not qg.pending("325"), (calls, after))
board(add=("10", "100", "11"))
check("いくつか増えたら、番号の一番大きいもの（文字の順ではない）", make() == "100")
board(add=())
check("増えなければ None", make() is None)
board(during=lambda: 1 / 0)
check("ゲームの生成が投げても None で、記録に残す", make() is None and any("generate_random_quest failed" in line for line in lines), lines)
check("→ 投げた後に offer を残さない", not qg.pending("325"))


def another_save():
    app.world, app.key = types.SimpleNamespace(quests={"3": "開いた先の依頼"}), "別の世界×別の主人公"


def same_save_again():
    app.world = types.SimpleNamespace(quests={"9": "前からの依頼"})


for label, during in (("別のセーブ", another_save), ("同じセーブの読み直し", same_save_again)):
    board(during=during)
    check("待つ間に{}があれば、増えていても None".format(label), make() is None and "10" in app.world.quests)
    check("→ 理由を残す", any("nothing is recorded" in line for line in lines), lines)
for label, waiting in (("別のセーブ", another_save), ("同じセーブの読み直し", same_save_again)):
    board(waiting=waiting)
    got = make(after=after.append)
    check("**生成の答えを待つ間に{}があれば、依頼は書き込まれない**".format(label), got is None and "10" not in app.world.quests,
          app.world.quests)
    check("→ 理由を残し、例外としては記録しない", any("nothing is recorded" in line for line in lines)
          and not any(line.startswith("exc ") for line in lines), lines)
    check("→ after は呼ばず、offer も残さない", len(after) == 1 and not qg.pending("325"), after)
    app.world = types.SimpleNamespace(quests={})
    try:
        hook(lambda *a, **k: waiting() or {}, *POS)
    except qg.SaveChanged:
        check("ゲーム自身の「クエストを探す」でも打ち切る（{}）".format(label), True)
    else:
        check("ゲーム自身の「クエストを探す」でも打ち切る（{}）".format(label), False)
    app.key = "世界×主人公"
    app.world = types.SimpleNamespace(quests={})
    got = ctx.hooks[qg.SEARCH_TARGET](lambda self: hook(lambda *a, **k: waiting() or {}, *POS), object())
    check("→ 「クエストを探す」の外へは投げない", got is None)
    app.key = "世界×主人公"
try:
    ctx.hooks[qg.SEARCH_TARGET](lambda self: 1 / 0, object())
except ZeroDivisionError:
    check("「クエストを探す」のほかの例外はそのまま流す", True)
else:
    check("「クエストを探す」のほかの例外はそのまま流す", False)
ui.cls_of = lambda name: None
check("掲示板のクラスが無ければ None で、offer も置かない", make() is None and not qg.pending("325")
      and any("not available" in line for line in lines), lines)
print("[掲示板]")
qg.reset()
ctx = Ctx()
ctx.log_exc = lambda what: lines.append("exc " + what)
seen, app.key, app.is_button_enabled = [], "世界×主人公", True
app.world = types.SimpleNamespace(quests={})
app.process_choice = lambda function, text: seen.append(("開き直し", type(function).__name__, text))
ui.Screen.busy_on = lambda self, a: seen.append("待機")
ui.Screen.busy_off = lambda self, a, restore=True: seen.append(("解く", restore))
ui.Screen.busy_leave = lambda self, a: seen.append("抜ける")
ui.Screen.say = lambda self, a, text: seen.append(text)
ui.Screen.when_idle = lambda self, a, then, **kw: then()


class Board:
    def __init__(self, a):
        self.app = a


def press():
    del seen[:]
    return ctx.hooks[qg.BOARD_TARGET](lambda self, text="": "ゲームの掲示板", Board(app), "掲示板")


qg.on_board("a", ctx, lambda a: None, write=write)
check("作らせるものが無ければ、待機も出さずゲームの掲示板", press() == "ゲームの掲示板" and seen == [])
qg.on_board("a", ctx, lambda a: lambda: "一の知らせ", write=write)
qg.on_board("b", ctx, lambda a: lambda: "二の知らせ", write=write)
qg.on_board("c", ctx, lambda a: lambda: "", write=write)
check("何本の MOD が作らせても、待機と開き直しは1回（登録の古い順）", press() is None
      and seen == ["待機", ("解く", False), "一の知らせ", "二の知らせ", ("開き直し", "Board", "掲示板")], seen)
process, asked = app.process_choice, []
app.process_choice = lambda function, text: seen.append(ctx.hooks[qg.BOARD_TARGET](lambda self, text="": "ゲームの掲示板", function, text))
qg.on_board("b", ctx, lambda a: lambda: asked.append(1), write=write)
idle, later = ui.Screen.when_idle, []
ui.Screen.when_idle = lambda self, a, then, **kw: later.append(then)     # 開き直すのは、押下の処理が終わった後
pressed_result = press()
later.pop()()
check("開き直した掲示板では、作れなかった MOD にも作らせない", pressed_result is None and asked == [1]
      and seen == ["待機", ("解く", False), "一の知らせ", "ゲームの掲示板"], (seen, asked))
press()
check("次に開いたときは、また作らせる", asked == [1, 1], asked)
app.process_choice, ui.Screen.when_idle = process, idle
del seen[:]
check("印を付けて開いた掲示板では作らせない", ctx.hooks[qg.BOARD_TARGET](lambda self, text="": "ゲームの掲示板", qg.as_is(Board(app)), "掲示板")
      == "ゲームの掲示板" and seen == [] and asked == [1, 1], seen)
qg.on_board("a", ctx, lambda a: lambda: None, write=write)
qg.on_board("b", ctx, lambda a: 1 / 0, write=write)
qg.on_board("c", ctx, lambda a: lambda: 1 / 0, write=write)
check("作れない・投げた MOD ばかりなら、待機を解いてゲームの掲示板", press() == "ゲームの掲示板" and seen == ["待機", ("解く", False)], seen)
qg.on_board("b", ctx, lambda a: lambda: "二の知らせ", write=write)
check("投げた MOD があっても、ほかの MOD の依頼は出す", press() is None and "二の知らせ" in seen, seen)
app.is_button_enabled = False
check("ゲームが待機を出していれば重ねない", press() is None and "待機" not in seen and ("解く", False) not in seen, seen)
app.is_button_enabled = True
pressed = []


def press_again():
    pressed.append(ctx.hooks[qg.BOARD_TARGET](lambda self, text="": "ゲームの掲示板", Board(app), "掲示板"))
    return "知らせ"


qg.reset()
ctx = Ctx()
qg.on_board("a", ctx, lambda a: press_again, write=write)
check("作らせている間に届いた押下は捨てる", press() is None and pressed == [None], (pressed, seen))


def opened_another():
    app.key = "別の世界×主人公"
    return "知らせ"


qg.on_board("a", ctx, lambda a: opened_another, write=write)
later = []
qg.on_board("b", ctx, lambda a: later.append, write=write)
check("作らせる間に別のセーブが開かれたら、残りも作らせず何も出さずに抜ける", press() is None and seen == ["待機", "抜ける"] and not later, seen)
app.key = "世界×主人公"
check("抜けた後も、次の押下は受ける", press() is None and seen[0] == "待機", seen)
app.key = "世界×主人公"
ctx.dead = True
check("用済みの ctx の登録は呼ばない", press() == "ゲームの掲示板" and seen == [], seen)

qg.reset()

print("\n失敗 {} 件".format(len(failures)))
if failures:
    for name in failures:
        print("  - " + name)
    raise SystemExit(1)
print("すべて通った")
