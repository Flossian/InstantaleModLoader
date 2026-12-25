# -*- coding: utf-8 -*-
"""共通部品（`state.WorldStore` / `jobs.Worker` / `llm` の読み取り / `ui.game_day`）。

写して回っていたものをローダへ寄せた4つ。
ここで見るのは**寄せた先が、寄せる前の9本ぶんの要求を全部満たすか**:

| 見るもの | なぜ |
|---|---|
| `WorldStore` が読めないファイルを黙って空へ倒さない | 倒すと次の書き込みが空に近い正本を無傷で作る（TECH.md §3.11.1） |
| `own=False` がフォルダを作らない | 相手を切っている人の `state/` に空のフォルダを置かない（§3.11） |
| `fresh=True` が相手の更新を拾う | `403_` / `404_` が `311_` の控えを読む経路 |
| `Worker` が溢れたら古い方から捨てる | 推論が返らない間に会話を続けても際限なく溜めない |
| `Worker` が同じ鍵を二度積まない | `317_` / `321_` の編纂の重複除け |
| `Worker` が1件の失敗で止まらない | 止まると遊んでいる側からは何も起きなくなる |
| `llm.parse_json` が囲みと前置きを越える | 5本が各自で剥がしていて、3通りに枝分かれしていた |
| `llm.truthy` が両方の倒し方を持つ | `changed` は True へ、`content_violation` は False へ |
| `ui.game_day` がロード中も読める | 受け皿を持っていたのは `312_` だけだった |
| `ui.pressed_entry` がページ送りの枠を None にする | 地図の値が `'next'` の枠を添字に落とすと、自前の一覧を出す MOD が「次」を横取りする（`325_` で実際に起きた） |
| `ctx.jsonl` が JSON にできない値でも行を落とさない | probe が拾うのはゲームの生の値で、何が来るか決まらない（8本の写しを寄せた先） |
| `ctx.logger(dedup=True)` が変わったときだけ書く | 会話の LLM は1ターンに何度も回る。6本の写しを寄せた先 |
| `dedup` が `cap` の枠を食わない | 逆だと `cap=10, dedup=True` が「1行書いて終わり」になる |
| `npcs.enroll` が心当たりを全部見て書く | セーブの形＝実行時の形ではない（GAME.md §2.7）。実行時だけに足すと次のセーブで消える |
| `frames.arg` / `replace_arg` が位置でもキーワードでも届く | 5本に写っていて、届かなかったときの振る舞いが `327_` と `910_` で違った |
| `sounds` が曲の置き場と戦闘曲を見分ける | `104_` / `106_` / `322_` / `324_` に同じ本体が写っていた |
| `ui.walk_widgets` が2通りの順を出し分ける | `330_` / `402_` は「最初の1つ」を採るので、実機で確かめた順（古い子から）を変えられない |
| 寸法・見分け・テンプレート・クエスト・世界観の小さな部品 | 2〜3本ずつ写されていた（HANDOFF の §2） |
| `state.SysWorldStore` が上書き鍵を優先する | `modnpc` / `modfacility` の建て直しの間の鍵 |
| `ui.set_gold` / `add_gold` が所持金の型を保つ | `314_` / `315_` / `332_` の写しが避けていた int への変換を、`add_gold` が行っていた |
| `ui.refresh_status` がメインスレッドで塗り、ほかのスレッドからは次のフレームへ回す | 6本が写して持ち、回すものと回さないものが混ざっていた。塗らない MOD も多く、家賃の後の所持金が古いまま出た |
| `ui.scheduler` / `window_watcher` が Clock の中の例外を握る | MOD は素の関数を渡している。漏れるとゲームごと落ちる |
| `Screen.busy_on` を重ねても戻す値と interval が増えない | 取り直すと自分の `False` を覚えて、選択肢が押せないまま残る |
| `llm.watch_aliases` が注入し直しで降りるときも1行残す | 黙って降りると、当たらなかった理由を追えない |
| `ui.paint_choices` が HUD の `button_texts` に入れて塗る | 直に塗るだけだと、所持品やクラフトの画面を閉じたときのゲームの塗り直しで前の文字に戻った（`350_` で実機） |

ゲームは要らない（偽の `ctx` を渡す）。
"""

import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import types

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir))
sys.path.insert(0, os.path.join(ROOT, "runtime"))

import instantale_modloader as ml                                   # noqa: E402
from instantale_modloader import frames, jobs, llm, npcs, sounds, ui  # noqa: E402
from instantale_modloader import state as state_mod                 # noqa: E402
from instantale_modloader.state import world_filename               # noqa: E402

FAILURES = []


def check(label, ok, detail=""):
    if ok:
        print("  ok   " + label)
    else:
        FAILURES.append(label)
        print("  FAIL " + label + ((" :: " + str(detail)) if detail else ""))


class FakeCtx(BaseCtx):
    """`ctx` のうち `WorldStore` / `Worker` が使う分だけ。"""

    def __init__(self, root):
        self.state_dir = os.path.join(root, "state")
        self.errors = []
        self.reads = []

    def read_json(self, path, default=None):
        self.reads.append(path)
        if not os.path.exists(path):
            return default
        try:
            with io.open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            # 本物と同じ振る舞い ―「在るのに読めない」は記録してから倒す。
            self.errors.append("read_json failed: " + path)
            return default

    def write_json(self, path, data, *, indent=1):
        try:
            with io.open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=indent)
            return True
        except Exception:
            return False


# ---------------------------------------------------------------- WorldStore

def test_world_store(root):
    print("state.WorldStore")
    ctx = FakeCtx(root)
    store = state_mod.WorldStore(ctx, "my_mod")

    check("初回は空", store.load("灰の街") == {})
    bucket = store.load("灰の街")
    bucket["n1"] = {"profile": "無口"}
    check("読んだ dict がそのまま控え（書き換えたら効く）",
          store.load("灰の街") is bucket)
    check("書けた", store.save("灰の街"))

    path = os.path.join(ctx.state_dir, "my_mod", world_filename("灰の街"))
    with io.open(path, encoding="utf-8") as fh:
        check("ファイルの中身", json.load(fh) == {"n1": {"profile": "無口"}})

    store.forget()
    check("読み直しても同じ", store.load("灰の街") == {"n1": {"profile": "無口"}})

    # 世界が違えばファイルも別。
    store.save("鉄の港", {"n2": {}})
    check("世界の一覧", store.worlds() == sorted(["灰の街", "鉄の港"]))

    # 壊れたファイルは「無い」と同じ扱いにしない。
    with io.open(path, "w", encoding="utf-8") as fh:
        fh.write("{壊れた")
    store.forget()
    before = len(ctx.errors)
    check("壊れていれば空に倒すが、倒したことを残す",
          store.load("灰の街") == {} and len(ctx.errors) > before)

    # 並びを固定する口。
    ordered = state_mod.WorldStore(
        ctx, "ordered_mod",
        order=lambda b: {k: b[k] for k in sorted(b)})
    ordered.save("灰の街", {"b": 2, "a": 1})
    with io.open(os.path.join(ctx.state_dir, "ordered_mod",
                              world_filename("灰の街")), encoding="utf-8") as fh:
        check("order= が書く前に並べ直す", list(json.load(fh)) == ["a", "b"])

    # 古い形の移行。
    calls = []

    def normalize(bucket):
        calls.append(dict(bucket))
        if "old" in bucket:
            return {"new": bucket["old"]}, True
        return bucket, False

    migrating = state_mod.WorldStore(ctx, "migrate_mod", normalize=normalize)
    ctx.write_json(migrating.path("灰の街"), {"old": 1})
    check("normalize= が読んだ形を直す", migrating.load("灰の街") == {"new": 1})
    migrating.forget()
    check("直した形は書き戻してある（2回目は直す必要が無い）",
          migrating.load("灰の街") == {"new": 1} and calls[-1] == {"new": 1})


def test_foreign_store(root):
    print("state.WorldStore（他の MOD の控えを読む）")
    ctx = FakeCtx(root)
    foreign = state_mod.WorldStore(ctx, "someone_else", own=False)

    dir_path = os.path.join(ctx.state_dir, "someone_else")
    check("読んでもフォルダを作らない",
          foreign.load("灰の街") == {} and not os.path.exists(dir_path))

    raised = False
    try:
        foreign.save("灰の街", {"x": 1})
    except ValueError:
        raised = True
    check("読むだけの控えには書かせない", raised)

    # 相手が書いた後は読めるようになる。
    owner = state_mod.WorldStore(ctx, "someone_else")
    owner.save("灰の街", {"n1": {"profile": "初版"}})
    check("相手が書けば読める",
          foreign.load("灰の街", fresh=True) == {"n1": {"profile": "初版"}})

    # 相手が書き換えたら読み直す。**同じ秒に書いても**気付くこと
    # （更新時刻だけでなく大きさも見ている）。
    owner.save("灰の街", {"n1": {"profile": "第二版"}, "n2": {}})
    check("相手の書き換えを拾う（fresh=True）",
          foreign.load("灰の街", fresh=True)["n1"]["profile"] == "第二版")
    check("fresh を渡さなければ読み直さない",
          foreign.load("灰の街") is foreign.load("灰の街"))


# -------------------------------------------------------------------- Worker

def picked_up(worker, seconds=5.0):
    """背景のスレッドが待ち行列の仕事を取り出すまで待つ。

    スレッドは積んだときに起きるが、走り出す時刻は決まらない（CI のランナーでは遅れうる）。
    取り出す前に次を積むと、上限で捨てる1件や処理中の鍵の扱いが変わる。
    """
    deadline = time.monotonic() + seconds
    while worker.pending() and time.monotonic() < deadline:
        time.sleep(0.01)
    return worker.pending() == 0


def test_worker(root):
    print("jobs.Worker")
    ctx = FakeCtx(root)
    done = []
    gate = threading.Event()

    def run(job):
        gate.wait(5.0)
        done.append(job)

    worker = jobs.Worker(ctx, run, name="test_worker", max_pending=2, idle=1.0)
    check("積む前はスレッドが居ない", not worker.alive())

    worker.enqueue({"n": 1})     # これは走り出して gate で止まる
    check("1件目が走り出す", picked_up(worker))
    worker.enqueue({"n": 2})
    worker.enqueue({"n": 3})
    worker.enqueue({"n": 4})     # 上限2を超えたので {"n": 2} が落ちる
    check("待ち行列は上限まで", worker.pending() == 2)
    gate.set()
    check("捌け終わる", worker.drain(5.0))
    check("溢れたぶんは古い方から捨てた（残るのは 1・3・4）",
          [job["n"] for job in done] == [1, 3, 4], done)

    # 同じ鍵は二度積まない。
    seen = []
    hold = threading.Event()

    def run2(job):
        hold.wait(5.0)
        seen.append(job)

    keyed = jobs.Worker(ctx, run2, name="test_keyed", idle=1.0,
                        key=lambda job: job["area"])
    keyed.enqueue({"area": "a"})          # 走り出して hold で止まる
    check("走り出した1件は待ち行列から出ている", picked_up(keyed))
    # 処理中の鍵も積まない。積む側は `run` が書く結果を見て積むかを決めるので、
    # 受けると同じ入力で LLM を二度呼ぶ（jobs.Worker.enqueue の注記）。
    check("処理中の鍵は積まない", not keyed.enqueue({"area": "a"}))
    check("処理中の鍵も waiting が答える", keyed.waiting("a"))
    keyed.enqueue({"area": "b"})
    check("違う鍵は積む", keyed.enqueue({"area": "c"}))
    check("待っている鍵は積まない", not keyed.enqueue({"area": "b"}))
    check("待っているか答えられる", keyed.waiting("b") and not keyed.waiting("z"))
    hold.set()
    check("捌け終わる", keyed.drain(5.0))
    check("こなしたのは3件", [job["area"] for job in seen] == ["a", "b", "c"], seen)
    check("片付いた鍵はもう待っていない", not keyed.waiting("b"))

    # 1件の失敗で止まらない。
    ran = []

    def boom(job):
        ran.append(job)
        if job == "bad":
            raise RuntimeError("落ちる仕事")

    ctx.errors[:] = []
    hardy = jobs.Worker(ctx, boom, name="test_hardy", label="hardy", idle=1.0)
    hardy.enqueue("bad")
    hardy.enqueue("good")
    check("捌け終わる", hardy.drain(5.0))
    check("失敗した次の仕事もこなす", ran == ["bad", "good"], ran)
    check("失敗は記録に残る", any("hardy" in e for e in ctx.errors), ctx.errors)

    # run が仕事の中身を書き換え、鍵の関数が読めなくなっても、スレッドは死なず鍵も残らない。
    after_done = []

    def strip(job):
        job.pop("area")

    reshaped = jobs.Worker(ctx, strip, name="test_reshaped", idle=1.0,
                           key=lambda job: job["area"], on_done=after_done.append)
    reshaped.enqueue({"area": "x"})
    check("中身が変わった仕事も捌け終わる", reshaped.drain(5.0))
    check("  → on_done も呼ぶ", len(after_done) == 1, after_done)
    check("  → 同じ鍵の仕事をまた積める", reshaped.enqueue({"area": "x"}) and reshaped.drain(5.0))

    # 仕事が無ければ畳み、次の仕事で起き直す。
    quick = jobs.Worker(ctx, lambda job: None, name="test_idle", idle=0.05)
    quick.enqueue(1)
    quick.drain(5.0)
    deadline = time.monotonic() + 5.0
    while quick.alive() and time.monotonic() < deadline:
        time.sleep(0.02)
    check("仕事が無ければ自分で畳む", not quick.alive())
    quick.enqueue(2)
    check("次の仕事で起き直す", quick.alive() or quick.drain(5.0))
    quick.drain(5.0)             # 2 を前の世代で済ませてから繋ぎ替える（残ると新しい世代が 2 もこなす）

    # 世代の繋ぎ替え。
    later = []
    quick.rebind(ctx, run=lambda job: later.append(job))
    quick.enqueue(3)
    quick.drain(5.0)
    check("rebind で新しい世代の仕事に切り替わる", later == [3], later)

    # 終わった後の関数も繋ぎ替える。渡さなければ前の世代のものが残る。
    old_done, new_done = [], []
    tail = jobs.Worker(ctx, lambda job: None, name="test_done", idle=1.0,
                       on_done=old_done.append)
    tail.rebind(ctx, run=lambda job: None)
    tail.enqueue(1)
    tail.drain(5.0)
    check("on_done を渡さない rebind は前のものを残す", old_done == [1], old_done)
    tail.rebind(ctx, run=lambda job: None, on_done=new_done.append)
    tail.enqueue(2)
    tail.drain(5.0)
    check("rebind で on_done も新しい世代に切り替わる",
          new_done == [2] and old_done == [1], (old_done, new_done))

    # jobs.rebind は、前の版のローダが作った Worker（on_drop / on_done を受けない）でも付け替える。
    third = []
    same = jobs.rebind(tail, ctx, lambda job: None, None, on_done=third.append)
    tail.enqueue(3)
    tail.drain(5.0)
    check("jobs.rebind は Worker をそのまま返して付け替える",
          same is tail and third == [3], third)

    class OldWorker(object):
        def rebind(self, ctx, run=None, write=None):
            self.run, self.write = run, write
            return self

    old = OldWorker()
    dropped, done = (lambda job: None), (lambda job: None)
    got = jobs.rebind(old, ctx, "run", "write", on_drop=dropped, on_done=done)
    check("前の版の Worker でも on_drop / on_done を入れる",
          got is old and old.run == "run" and old.write == "write"
          and old.on_drop is dropped and old.on_done is done)


# ----------------------------------------------------------------------- llm

def test_llm_reading():
    print("llm.strip_fence / parse_json / truthy")
    payload = {"changed": True, "profile": "無口な傭兵"}
    body = json.dumps(payload, ensure_ascii=False)

    check("素の JSON", llm.parse_json(body) == payload)
    check("囲み付き", llm.parse_json("```json\n" + body + "\n```") == payload)
    check("札が大文字でも数字付きでも剥がす",
          llm.parse_json("```JSON5\n" + body + "\n```") == payload)
    check("札の無い囲み", llm.parse_json("```\n" + body + "\n```") == payload)
    check("前置きと後書きを越える",
          llm.parse_json("こちらです。\n" + body + "\n以上です。") == payload)
    check("辞書はそのまま", llm.parse_json(payload) == payload)
    check("読めなければ None",
          llm.parse_json("霧が晴れました。") is None
          and llm.parse_json("{壊れた json") is None
          and llm.parse_json(None) is None)
    check("配列は受けない（1つの辞書を返す約束）", llm.parse_json("[1, 2]") is None)

    check("囲みの中の素の文章は本文だけ残る",
          llm.strip_fence("```\nこんにちは\n世界\n```") == "こんにちは\n世界")
    check("囲みが無ければそのまま", llm.strip_fence("  ただの文  ") == "ただの文")
    check("文字列でなければ空", llm.strip_fence(None) == "")

    check("真偽値はそのまま", llm.truthy(True) and not llm.truthy(False))
    check("`false` と書く相手にも耐える",
          not llm.truthy("false") and not llm.truthy("なし")
          and not llm.truthy("変更なし"))
    check("`true` 系は両方の倒し方で True",
          llm.truthy("yes") and llm.truthy("yes", unknown=False))
    check("判らない語は unknown が決める",
          llm.truthy("よく分からない語")
          and not llm.truthy("よく分からない語", unknown=False))
    check("None と 0 は False", not llm.truthy(None) and not llm.truthy(0))


# ------------------------------------------------------------------ game_day

def test_game_day():
    print("ui.game_day")
    world = types.SimpleNamespace(days_elapsed=12)
    check("app から", ui.game_day(types.SimpleNamespace(world=world)) == 12)
    check("World そのものから（`World.__init__` を包む場面）",
          ui.game_day(world) == 12)
    check("float は int にする",
          ui.game_day(types.SimpleNamespace(world=types.SimpleNamespace(
              days_elapsed=7.0))) == 7)
    check("ロードの途中は world_dict から拾う",
          ui.game_day(types.SimpleNamespace(
              world=None, world_dict={"world_data": {"days_elapsed": 3}})) == 3)
    check("真偽値は日数ではない",
          ui.game_day(types.SimpleNamespace(world=types.SimpleNamespace(
              days_elapsed=True))) is None)
    check("読めなければ None", ui.game_day(object()) is None)


def test_current_facility():
    print("ui.current_facility")
    shop = types.SimpleNamespace(id="12")
    node = types.SimpleNamespace(facilities={"12": shop})
    area = types.SimpleNamespace(nodes={"0": node})
    real_current_area = ui.current_area
    ui.current_area = lambda app: area
    try:
        def app_at(where):
            return types.SimpleNamespace(player=types.SimpleNamespace(location=where))
        check("施設そのものならそのまま", ui.current_facility(app_at(shop)) is shop)
        check("id の文字列なら引き当てる", ui.current_facility(app_at("12")) is shop)
        check("真偽値は施設ではない", ui.current_facility(app_at(True)) is None)
        check("無ければ None", ui.current_facility(app_at(None)) is None)

        class Broken(object):
            @property
            def id(self):
                raise RuntimeError("broken id")

        area.nodes = {"0": types.SimpleNamespace(facilities={"x": Broken()})}
        check("引き当ての途中の例外は握って None", ui.current_facility(app_at("12")) is None)
    finally:
        ui.current_area = real_current_area


def test_pressed_entry():
    print("ui.pressed_entry")
    buttons = [{"text": "a"}, {"text": "b"}, {"text": "c"}]
    plain = types.SimpleNamespace(buttons=buttons)
    check("地図が無ければ添字そのまま", ui.pressed_entry(plain, 1) is buttons[1])
    mapped = types.SimpleNamespace(buttons=buttons, display_button_map=[2, 0])
    check("地図があれば地図で引き直す", ui.pressed_entry(mapped, 0) is buttons[2])
    # 1ページに収まらないとき、最後の枠は `次` で地図の値は 'next'（`206_` の記録。GAME.md §2.2）。
    paged = types.SimpleNamespace(buttons=buttons, display_button_map=[0, "next"])
    check("ページ送りの枠（整数でない）は None ＝ ボタンではない",
          ui.pressed_entry(paged, 1) is None)
    check("地図が bool でも None", ui.pressed_entry(
        types.SimpleNamespace(buttons=buttons, display_button_map=[True]), 0) is None)
    check("地図より外の添字は添字そのまま", ui.pressed_entry(mapped, 2) is buttons[2])
    check("範囲外は None", ui.pressed_entry(plain, 9) is None)


def test_records(root):
    """`ctx.jsonl` と `ctx.logger(dedup=True)`。8本と6本の写しを寄せた先。"""
    print("[記録]")
    out = os.path.join(root, "out")
    ctx = ml.ModContext(out, os.path.join(ROOT, "runtime"))

    record = ctx.jsonl("probe.jsonl")
    record({"n": 1})
    record({"obj": object(), "when": "x"})          # JSON にできない値を混ぜる
    rows = [json.loads(l) for l in io.open(os.path.join(out, "probe.jsonl"), encoding="utf-8")]
    check("jsonl: 1行1件で書ける", len(rows) == 2, rows)
    check("jsonl: JSON にできない値でも行を落とさない",
          isinstance(rows[1]["obj"], str) and rows[1]["when"] == "x", rows[1])

    note = ctx.logger("note.log", dedup=True, stamp=False)
    for message in ("A", "A", "A", "B", "B", "A"):
        note(message)
    lines = io.open(os.path.join(out, "note.log"), encoding="utf-8").read().split()
    check("dedup: 変わったときだけ書く", lines == ["A", "B", "A"], lines)

    both = ctx.logger("both.log", dedup=True, cap=2, stamp=False)
    for message in ["X"] * 5 + ["Y", "Z"]:
        both(message)
    lines = io.open(os.path.join(out, "both.log"), encoding="utf-8").read().split()
    # 書かなかった行が枠を食うと ["X"] だけになる。
    check("dedup は cap の枠を食わない", lines == ["X", "Y"], lines)

    plain = ctx.logger("plain.log", stamp=False)
    for message in ("A", "A"):
        plain(message)
    lines = io.open(os.path.join(out, "plain.log"), encoding="utf-8").read().split()
    check("dedup 無しは今までどおり全部書く", lines == ["A", "A"], lines)


def test_enroll():
    """`npcs.enroll`。実行時の Area とセーブ側の両方に載せる（2本の写しを寄せた先）。"""
    print("[冒険者名簿]")
    area = types.SimpleNamespace(adventurer_npcs=[])
    app = types.SimpleNamespace(
        world_dict={"areas": {"0": {"adventurer_npcs": []}}},
        save_data_dict={"world_data": {"areas": {"0": {"adventurer_npcs": []}}}})

    wrote = npcs.enroll(app, area, "0", 64)
    check("実行時とセーブの両方に書く",
          wrote == ["area", "world_dict", "save_data_dict"], wrote)
    check("Area に載った", area.adventurer_npcs == [64])
    check("world_dict に載った", app.world_dict["areas"]["0"]["adventurer_npcs"] == [64])
    check("save_data_dict の world_data の下にも載った",
          app.save_data_dict["world_data"]["areas"]["0"]["adventurer_npcs"] == [64])

    check("二度目は何もしない（重複しない）", npcs.enroll(app, area, "0", 64) == [])
    check("重複していない", area.adventurer_npcs == [64])

    wrote = npcs.enroll(app, area, "0", 65, skeleton=False)
    check("skeleton=False なら骨格（world_dict）には書かない",
          wrote == ["area", "save_data_dict"] and app.world_dict["areas"]["0"]["adventurer_npcs"] == [64], wrote)

    row = {"name": "甲", "ability_scores": {}, "current_area": "0", "current_location": "1"}
    plain = types.SimpleNamespace(world=types.SimpleNamespace(characters={"64": object()}),
                                  world_dict={"npcs": {"64": dict(row)}}, save_data_dict={"npcs": {"64": dict(row)}})
    check("save_stores はセーブの側だけを返す",
          [store for _where, store in npcs.save_stores(plain)] == [plain.save_data_dict["npcs"]])
    check("set_location はセーブの側だけを書く",
          npcs.set_location(plain, 64, 2, 9) == 1
          and plain.save_data_dict["npcs"]["64"]["current_area"] == "2"
          and plain.save_data_dict["npcs"]["64"]["current_location"] == "9"
          and plain.world_dict["npcs"]["64"] == row, plain)

    # 同じ実体を2箇所から指しているとき、二重に足さない。
    shared = []
    area2 = types.SimpleNamespace(adventurer_npcs=shared)
    app2 = types.SimpleNamespace(world_dict={"areas": {"0": {"adventurer_npcs": shared}}},
                                 save_data_dict=None)
    npcs.enroll(app2, area2, "0", 7)
    check("同じ実体への二重書きを避ける", shared == [7], shared)

    bare = types.SimpleNamespace(adventurer_npcs=None)
    empty = types.SimpleNamespace(world_dict=None, save_data_dict=None)
    check("名簿が1つも無ければ空を返す（例外にしない）",
          npcs.enroll(empty, bare, "0", 1) == [])


def test_args():
    print("frames.arg / replace_arg")
    names = ("quest_data", "player", "log")
    check("キーワードを先に見る", frames.arg(("a", "b"), {"player": "k"}, "player", 1) == "k")
    check("位置で読む（添字）", frames.arg(("a", "b"), {}, "player", 1) == "b")
    check("位置で読む（引数名の並び）", frames.arg(("a", "b"), {}, "player", names) == "b")
    check("届いていなければ default",
          frames.arg(("a",), {}, "player", 1, default="d") == "d")
    check("並びに無い名前はキーワードだけを見る",
          frames.arg(("a", "b", "c"), {}, "choice_text", names) is None
          and frames.arg((), {"choice_text": "x"}, "choice_text", names) == "x")

    args, kwargs = ["a", "b"], {"x": 1}
    new_args, new_kwargs, done = frames.replace_arg(args, kwargs, "player", names, "P")
    check("位置の差し替え", done and new_args == ("a", "P") and new_kwargs == {"x": 1})
    check("渡した入れ物は書き換えない", args == ["a", "b"] and kwargs == {"x": 1})
    new_args, new_kwargs, done = frames.replace_arg(("a",), {"player": 1}, "player", 1, "P")
    check("キーワードの差し替え", done and new_kwargs == {"player": "P"} and new_args == ("a",))
    new_args, new_kwargs, done = frames.replace_arg(("a",), {}, "player", 1, "P")
    check("届いていなければ触らない（既定）", not done and new_kwargs == {} and new_args == ("a",))
    new_args, new_kwargs, done = frames.replace_arg(("a",), {}, "log", names, "L", insert=True)
    check("insert=True ならキーワードとして足す", done and new_kwargs == {"log": "L"})


def test_sounds(root):
    print("sounds")
    check("戦闘曲（区切り・大文字を問わない）",
          sounds.is_battle_track(r"Assets\Sounds\Musics\Battle\a.mp3")
          and sounds.is_battle_track("musics/battle/a.ogg"))
    check("戦闘曲でないもの",
          not sounds.is_battle_track("Assets/sounds/musics/town/a.mp3")
          and not sounds.is_battle_track(None) and not sounds.is_battle_track(""))
    check("重み", sounds.coerce_weight("40") == 40.0 and sounds.coerce_weight(-1) == 0.0
          and sounds.coerce_weight(float("nan")) == 0.0 and sounds.coerce_weight(True) == 100.0)

    class Playing(object):
        def get_num_channels(self):
            return 1

    class Broken(object):
        def get_num_channels(self):
            raise RuntimeError("gone")
    check("鳴っているか", sounds.audible(Playing()) and not sounds.audible(Broken())
          and not sounds.audible(None))

    game = os.path.join(root, "game")
    os.makedirs(os.path.join(game, *sounds.MUSIC_SUBDIR))
    here = os.getcwd()
    try:
        os.chdir(game)
        found = sounds.game_root()
        check("カレントから曲の置き場を探す",
              found is not None and os.path.samefile(found, game), found)
        check("無いサブフォルダなら None",
              sounds.game_root(("no", "such", "dir")) is None)
    finally:
        os.chdir(here)


class W(object):
    """ウィジェットの代わり。`children` は Kivy と同じく新しい順。"""

    def __init__(self, name, *children, **attrs):
        self.name = name
        self.children = list(children)
        self.__dict__.update(attrs)


def test_widgets():
    print("ui.walk_widgets ほか")
    #      root
    #     /        #    b      a      （children は新しい順: b が新しい）
    #    |      |
    #    b1     a1
    a1, b1 = W("a1"), W("b1")
    root = W("root", W("b", b1), W("a", a1))
    names = lambda seq: [w.name for w in seq]
    check("前順（children の並び）",
          names(ui.walk_widgets(root)) == ["root", "b", "b1", "a", "a1"],
          names(ui.walk_widgets(root)))
    check("古い子から（330_ / 402_ の順）",
          names(ui.walk_widgets(root, oldest_first=True)) == ["root", "a", "a1", "b", "b1"],
          names(ui.walk_widgets(root, oldest_first=True)))
    check("深さの上限（その深さまで出す）",
          names(ui.walk_widgets(root, max_depth=1)) == ["root", "b", "a"])
    seen = set()
    first = names(ui.walk_widgets(root.children[0], seen=seen))
    check("seen を共有すれば重なりを二度出さない",
          first == ["b", "b1"] and names(ui.walk_widgets(root, seen=seen)) == ["root", "a", "a1"])
    check("None は何も出さない", list(ui.walk_widgets(None)) == [])
    check("children_of は写しを返す", ui.children_of(root) is not root.children
          and ui.children_of(root) == root.children and ui.children_of(object()) == [])

    label = W("l", text="本文", texture_update=None, text_size=(0, 0))
    check("is_label", ui.is_label(label) and not ui.is_label(W("x", text="t")))
    check("is_label の needs", ui.is_label(W("x", text="t", line_height=1, texture_update=None),
                                           needs=("text", "line_height", "texture_update")))
    check("is_scroller", ui.is_scroller(W("s", scroll_y=1, do_scroll_y=True))
          and not ui.is_scroller(W("s", scroll_y=1)))

    box = W("box", pos=(10, 20), size=(100, 50))
    check("rect_of", ui.rect_of(box) == (10.0, 20.0, 100.0, 50.0) and ui.rect_of(W("n")) is None)
    check("same_rect（許容の内と外）",
          ui.same_rect((15, 25, 110, 55), (10, 20, 100, 50), 12.0, 0.03)
          and not ui.same_rect((40, 20, 100, 50), (10, 20, 100, 50), 12.0, 0.03))
    check("close_enough", ui.close_enough(10.4, 10) and not ui.close_enough(10.6, 10)
          and not ui.close_enough("x", 10))

    safe = {"text": "やめる", "spec": types.SimpleNamespace(cls_name=ui.SAFE_CLS, args=[])}
    marked = dict(safe, **{ui.MARK_PREFIX + "x": True})
    other = {"text": "話す", "spec": types.SimpleNamespace(cls_name="Other", args=[])}
    check("back_button_index は印の無い無害 spec",
          ui.Screen.back_button_index([other, marked, safe]) == 2
          and ui.Screen.back_button_index([other, marked]) is None)

    check("fill_template は知らない名前を残す",
          ui.fill_template("{a}と{typo}", a="砦") == "砦と{typo}"
          and ui.fill_template("{", a=1) == "{")

    check("current_quest_id（インスタンスでも dict でも）",
          ui.current_quest_id(types.SimpleNamespace(current_quest_data={"id": 7})) == "7"
          and ui.current_quest_id(types.SimpleNamespace(
              current_quest_data=types.SimpleNamespace(id="q"))) == "q"
          and ui.current_quest_id(types.SimpleNamespace(current_quest_data=None)) is None
          and ui.current_quest_id(None) is None)
    app = types.SimpleNamespace(save_data_dict={"world_data": {"overview": "  "}},
                                world_dict={"world_data": {"overview": " 世界 " + "あ" * 700}})
    text = ui.world_overview(app)
    check("world_overview は空を飛ばして次を読み、既定では切らない",
          text == "世界 " + "あ" * 700, len(text))
    text = ui.world_overview(app, limit=600)
    check("world_overview は limit を渡せば切り詰める",
          text.startswith("世界") and len(text) <= 601, len(text))
    check("world_overview が無ければ空", ui.world_overview(types.SimpleNamespace()) == "")


def test_sys_world_store(root):
    print("state.jsonable / SysWorldStore")
    check("jsonable", state_mod.jsonable({"a": [1, 2.0, None, "x", True]})
          and not state_mod.jsonable({"a": object()}) and not state_mod.jsonable({1: 2}))
    shared = state_mod.SysWorldStore("_instantale_test_sys_store", "sys_store",
                                     "_instantale_test_sys_store_key")
    try:
        check("bind 前は store が None で bucket は空", shared.store() is None
              and shared.bucket(types.SimpleNamespace()) == (None, None))
        first = shared.bind(FakeCtx(root))
        again = shared.bind(FakeCtx(root))
        check("bind し直しても同じ控え（世代をまたぐ）", first is again and shared.store() is first)
        setattr(sys, "_instantale_test_sys_store_key", "上書きの鍵")
        key, bucket = shared.bucket(types.SimpleNamespace())
        check("上書き鍵を優先する", key == "上書きの鍵" and isinstance(bucket, dict), key)
    finally:
        for name in ("_instantale_test_sys_store", "_instantale_test_sys_store_key"):
            if hasattr(sys, name):
                delattr(sys, name)


def test_gold():
    print("ui.set_gold / add_gold")
    def app_with(gold):
        return types.SimpleNamespace(player=types.SimpleNamespace(gold=gold))
    errors = []

    app = app_with(100)
    check("int の所持金へは丸めた int を書く",
          ui.set_gold(app, 49.6) == 50 and type(app.player.gold) is int, app.player.gold)
    app = app_with(100.5)
    check("float の所持金へは float を書く",
          ui.set_gold(app, 49) == 49.0 and type(app.player.gold) is float, app.player.gold)

    app = app_with(100.5)
    check("add_gold は float を保つ（素の値に足す）",
          ui.add_gold(app, -10) == 90.5 and type(app.player.gold) is float, app.player.gold)
    app = app_with(100)
    check("add_gold は int を保つ",
          ui.add_gold(app, 25) == 125 and type(app.player.gold) is int, app.player.gold)

    for bad in (None, True, "100"):
        app = app_with(bad)
        check("読めない所持金（{!r}）には書かない".format(bad),
              ui.set_gold(app, 5) is None and ui.add_gold(app, 5) is None
              and app.player.gold is bad, app.player.gold)
    check("player が無ければ None", ui.set_gold(types.SimpleNamespace(), 5) is None)

    class Locked(object):
        gold = 10

        def __setattr__(self, name, value):
            raise AttributeError(name)
    app = types.SimpleNamespace(player=Locked())
    check("書けなければ None で on_error に渡す",
          ui.set_gold(app, 5, on_error=errors.append) is None and len(errors) == 1, errors)
    check("足せない額は書かずに on_error",
          ui.add_gold(app_with(10), "x", on_error=errors.append) is None
          and len(errors) == 2, errors)


class FakeClock(object):
    """`kivy.clock.Clock` の代わり。載せた関数を溜めるだけで、呼ぶのは検査の側。"""

    def __init__(self):
        self.once = []
        self.intervals = []

    def schedule_once(self, callback, delay=0):
        self.once.append(callback)

    def schedule_interval(self, callback, poll):
        self.intervals.append(callback)

    def get_events(self):
        """予約されている関数（`ui.button_load_pending` が読む）。"""
        return [types.SimpleNamespace(get_callback=lambda cb=cb: cb)
                for cb in self.once + self.intervals]

    def unschedule(self, callback):
        self.once = [cb for cb in self.once if cb != callback]

    def step(self):
        """次のフレーム。いま載っている `schedule_once` を1回ずつ呼ぶ。"""
        pending, self.once = self.once, []
        for callback in pending:
            callback(0)


class FakeHUD(object):
    """`scripts.hud.new_hud.InstanTaleHUD` の代わり。左の枠が2つ。"""

    def __init__(self):
        self.buttons = [types.SimpleNamespace(text="") for _ in range(2)]

    def update_button_texts(self, instance, value):
        for widget, text in zip(self.buttons, list(value)):
            widget.text = text


class WaitingApp(object):
    """ゲームの点送り（`234_probe_busy_display` の実測。GAME.md §2.4）。

    `is_button_enabled` が False のあいだに `display_button_load` が呼ばれると、
    **いまの一覧の文字から**次のコマを決めて（`.`→`..`→`...`→`.`、点でなければ `.`）
    `to_display_buttons` に書いて塗り、0.3秒後の自分を予約し直す。
    True に戻っていれば、今の一覧を塗って止まる（予約し直さない）。
    `process_choice` は旗を下ろして、自分で点送りを1本始める。
    """

    NEXT = {".": "..", "..": "...", "...": "."}

    def __init__(self, clock):
        self.clock = clock
        self.is_button_enabled = True
        self.to_display_buttons = ["a", "b"]
        self.buttons = []
        self.painted = []
        self.hud = FakeHUD()
        self.hud.update_button_texts(self, self.to_display_buttons)

    def display_button_load(self, dt):
        if self.is_button_enabled is False:
            now = (self.to_display_buttons or [""])[0]
            self.to_display_buttons = [self.NEXT.get(now, ".")] * 2
            self.clock.schedule_once(self.display_button_load, 0.3)
        self.hud.update_button_texts(self, self.to_display_buttons)
        self.painted.append(list(self.to_display_buttons))

    def process_choice(self, function, choice_text=""):
        self.is_button_enabled = False
        self.clock.schedule_once(self.display_button_load, 0)

    def chains(self):
        """回っている点送りの本数（予約されている `display_button_load` の数）。"""
        return sum(1 for cb in self.clock.once
                   if getattr(cb, "__name__", "") == "display_button_load")


class FakeWindow(object):
    """`kivy.core.window.Window` の代わり。結んだ手を1本ずつ持つ。"""

    def __init__(self):
        self.handlers = []

    def bind(self, on_resize=None):
        self.handlers.append(on_resize)

    def unbind(self, on_resize=None):
        self.handlers.remove(on_resize)


def with_fake_kivy(body):
    """Kivy が在るゲームの中と同じ経路を通すため、偽の `kivy.clock` / `kivy.core.window` を差す。"""
    names = ("kivy", "kivy.clock", "kivy.core", "kivy.core.window")
    saved = {name: sys.modules.get(name) for name in names}
    clock, window = FakeClock(), FakeWindow()
    for name in names:
        sys.modules[name] = types.ModuleType(name)
    sys.modules["kivy.clock"].Clock = clock
    sys.modules["kivy.core.window"].Window = window
    try:
        body(clock, window)
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


def test_refresh_status():
    print("ui.refresh_status / set_gold(refresh=True)")
    import threading

    class App(object):
        def __init__(self, gold=100):
            self.player = types.SimpleNamespace(gold=gold)
            self.painted = []

        def update_ui(self, *args):
            self.painted.append(threading.current_thread() is threading.main_thread())

    app = App()
    check("update_ui の無い相手は何もしない", ui.refresh_status(types.SimpleNamespace()) is False)
    check("Kivy の無いところではその場で塗る", ui.refresh_status(app) is True and app.painted == [True], app.painted)
    app = App()
    check("既定では塗らない（v1.22.0 までと同じ）", ui.add_gold(app, 5) == 105 and app.painted == [], app.painted)
    check("refresh=True なら書いた後に塗る", ui.add_gold(app, 5, refresh=True) == 110 and app.painted == [True]
          and ui.set_gold(app, 1, refresh=True) == 1 and len(app.painted) == 2, app.painted)
    check("書けなければ塗らない", ui.set_gold(App(None), 5, refresh=True) is None)

    def body(clock, _window):
        app = App()
        ui.refresh_status(app)
        check("メインスレッドからはその場で塗る", app.painted == [True] and not clock.once, app.painted)
        ui.refresh_status(app, later=True)
        check("later なら次のフレームへ回す", len(clock.once) == 1 and app.painted == [True])
        clock.once.pop()(0)
        check("回した分はメインスレッドで塗る", app.painted == [True, True], app.painted)
        worker = threading.Thread(target=lambda: ui.add_gold(app, 1, refresh=True))
        worker.start()
        worker.join()
        check("ほかのスレッドからは塗らずに次のフレームへ回す", len(clock.once) == 1 and len(app.painted) == 2,
              (clock.once, app.painted))
        clock.once.pop()(0)
        check("回した分を塗る", app.painted == [True, True, True], app.painted)

        class Broken(App):
            def update_ui(self, *args):
                raise RuntimeError("ゲームの塗りの失敗")
        raised = None
        try:
            ui.refresh_status(Broken())
        except Exception as exc:
            raised = exc
        check("update_ui の失敗は呼ぶ側へ投げない", raised is None, raised)

        import instantale_modloader as loader
        logged, saved = [], loader.log_exc
        loader.log_exc = logged.append

        class Loading(App):
            def update_ui(self, *args):
                return self.to_display_buttons
        try:
            ui.refresh_status(Loading())
            check("読み込みの途中（to_display_buttons がまだ無い）の失敗は記録しない", logged == [], logged)
            ui.refresh_status(Broken())
            check("ほかの失敗は記録する", len(logged) == 1, logged)
            loading = Loading()
            loading.to_display_buttons = []
            loading.update_ui = lambda *a: [].to_display_buttons
            ui.refresh_status(loading)
            check("読み終えた後の AttributeError は記録する", len(logged) == 2, logged)
        finally:
            loader.log_exc = saved

    with_fake_kivy(body)


def test_clock_guard(root):
    print("ui.scheduler / window_watcher / Screen.busy_on（Clock の中の例外と重なり）")
    ctx = FakeCtx(root)

    def body(clock, window):
        def boom():
            raise RuntimeError("MOD の不具合")

        schedule = ui.scheduler(ctx, "guard test")
        ran = []
        schedule(boom)
        schedule(lambda: ran.append(1), delay=0.5)
        raised = None
        try:
            for callback in clock.once:
                callback(0)
        except Exception as exc:
            raised = exc
        check("scheduler: Clock のコールバックから例外が漏れない", raised is None, raised)
        check("scheduler: 投げたことはローダのログに残る",
              any("guard test" in e for e in ctx.errors), ctx.errors)
        check("scheduler: ほかの予約はそのまま走る", ran == [1], ran)

        def on_resize(_window, width, height):
            raise RuntimeError("窓の手の不具合")

        attr = ui.MOD_WIDGET_PREFIX + "guard_test_resize"
        watch = ui.window_watcher(ctx, on_resize, attr, "guard test")
        check("window_watcher: 結べた", watch() and len(window.handlers) == 1,
              window.handlers)
        del ctx.errors[:]
        raised = None
        try:
            window.handlers[0](window, 800, 600)
        except Exception as exc:
            raised = exc
        check("window_watcher: リサイズの手から例外が漏れない", raised is None, raised)
        check("window_watcher: 投げたことはログに残る",
              any("guard test" in e for e in ctx.errors), ctx.errors)
        # 注入し直した世代は、前の世代が残した包みを外してから結ぶ。
        again = ui.window_watcher(ctx, on_resize, attr, "guard test")
        check("window_watcher: 結び直しても手は1本",
              again() and len(window.handlers) == 1, window.handlers)

        # 待機表示。点を送るのはゲーム自身で、こちらは旗を下ろして1回だけ回し始める。
        # 以前は自前でもコマを送り、塗るたびに `display_button_load` を呼んで
        # ゲームの点送りを1本ずつ増やしていた（点が飛んだ。実機 2026-09-25）。
        del clock.once[:]
        del clock.intervals[:]
        hud_module = types.ModuleType(ui.HUD_MODULE)
        setattr(hud_module, ui.HUD_CLASS, FakeHUD)
        saved_hud = sys.modules.get(ui.HUD_MODULE)
        sys.modules[ui.HUD_MODULE] = hud_module
        screen = ui.Screen(ctx, lambda line: None, tag="guard test")
        app = WaitingApp(clock)
        screen.busy_on(app)
        check("busy_on: その場で押せなくなる", app.is_button_enabled is False,
              app.is_button_enabled)
        clock.step()
        check("busy_on: 点送りを1本だけ回し始める", app.chains() == 1, app.chains())
        check("busy_on: 1コマ目は「.」", app.to_display_buttons == [".", "."],
              app.to_display_buttons)
        check("busy_on: 自前の interval は立てない", not clock.intervals,
              len(clock.intervals))
        screen.busy_on(app)          # 待機表示を出したまま、もう一度
        clock.step()
        check("busy_on: 重ねても点送りは1本", app.chains() == 1, app.chains())
        frames = []
        for _ in range(4):
            clock.step()
            frames.append(app.to_display_buttons[0])
        check("busy_on: 1フレームに1コマずつ、飛ばずに進む",
              frames == ["...", ".", "..", "..."], frames)
        screen.paint(app, ["x", "y"])
        clock.step()
        check("busy_on: 待機中に塗っても点送りは増えない", app.chains() == 1,
              app.chains())
        screen.busy_off(app, restore=False)
        check("busy_on: 重ねた後の busy_off で押せる状態へ戻る",
              app.is_button_enabled is True, app.is_button_enabled)
        clock.step()
        clock.step()
        check("busy_off: 点送りは止まる", app.chains() == 0, app.chains())

        # ゲーム自身の待機がまだ回っているところで出す（活動の直後など）。
        app = WaitingApp(clock)
        app.is_button_enabled = False
        app.display_button_load(0)           # ゲームが回し始めた
        screen.busy_on(app)
        clock.step()
        check("busy_on: ゲームの点送りが回っていれば足さない", app.chains() == 1,
              app.chains())
        screen.busy_off(app, restore=False)

        # ゲームが自分の待機を終えたその場で覆う（活動の後の選択肢）。
        # 待機を終えるとゲームは旗を戻して選択肢を組み、次のフレームで今の一覧を塗る。
        # 覆いがその塗りに間に合わないと1フレームだけ選択肢が見えた（実機 2026-09-25）。
        del clock.once[:]
        app = WaitingApp(clock)
        app.is_button_enabled = False
        app.display_button_load(0)           # ゲームの待機（「.」）
        clock.step()                         # 「..」
        app.is_button_enabled = True         # ゲームが待機を終え、選択肢を組んだ
        app.to_display_buttons = ["休養をとる", "宿泊を終える"]
        screen.busy_on(app)                  # 組んだその場（ワーカー）で覆う
        check("busy_on: 枠の点をそのまま一覧に書く（次の塗りも点になる）",
              app.to_display_buttons == ["..", ".."], app.to_display_buttons)
        check("busy_on: その場で押せなくなる（組んだ直後）", app.is_button_enabled is False,
              app.is_button_enabled)
        clock.step()
        check("busy_on: 点送りは続きから進む（「..」の次は「...」）",
              app.hud.buttons[0].text == "...", app.hud.buttons[0].text)
        check("busy_on: 引き継いだ点送りは1本のまま", app.chains() == 1, app.chains())

        # 覆ったまま次の場面を起こす（滞在を締める）。
        # 次の場面の `process_choice` も点送りを始めるので、前のを外さないと2本になる。
        screen.start_phase(app, types.SimpleNamespace(), "宿泊を終える")
        clock.step()
        check("start_phase: 回っている点送りを外してから起こす（1本のまま）",
              app.chains() == 1, app.chains())
        frames = []
        for _ in range(3):
            clock.step()
            frames.append(app.hud.buttons[0].text)
        check("start_phase: 点は1フレームに1コマ", frames == ["..", "...", "."], frames)
        screen.busy_off(app, restore=False)

        shown, sent = [], []
        screen.apply_buttons = lambda app_, entries, tag: shown.append(entries)
        screen.set_send_button = lambda app_, on: sent.append(on)
        screen.busy_leave(app)
        check("busy_leave: いまの選択肢を塗り直し、押せる状態へ戻す",
              shown == [None] and app.is_button_enabled is True and sent == [True], (shown, sent))
        app.text_input_disabled = True
        del sent[:]
        screen.busy_leave(app)
        check("busy_leave: 自由入力が塞がれていれば送信ボタンは開けない", sent[-1] is False, sent)
        if saved_hud is None:
            sys.modules.pop(ui.HUD_MODULE, None)
        else:
            sys.modules[ui.HUD_MODULE] = saved_hud

    with_fake_kivy(body)


def test_shown_windows():
    print("ui.shown_windows（見えているウィンドウ）")

    class ModalView(object):
        pass

    class Popup(ModalView):
        pass

    hud = types.SimpleNamespace(visible_twin_inventory_data={"TorF": False}, visible_setting_window_data=None)
    app = types.SimpleNamespace(is_popup_window_opened=True)
    real, ui.find_hud = ui.find_hud, lambda _app: hud
    try:
        check("フラグだけが残っていても、見えていなければ空", ui.shown_windows(app) == [], ui.shown_windows(app))
        for name in ui.WINDOW_DATA:
            setattr(hud, name, {"TorF": True})
            check("{} が見えている".format(name), ui.shown_windows(app) == [name], ui.shown_windows(app))
            setattr(hud, name, {"TorF": False})

        def body(_clock, window):
            sys.modules["kivy.uix"] = types.ModuleType("kivy.uix")
            sys.modules["kivy.uix.modalview"] = types.ModuleType("kivy.uix.modalview")
            sys.modules["kivy.uix.modalview"].ModalView = ModalView
            app.is_popup_window_opened = False
            window.children = [object()]
            check("遊ぶ画面やツールチップは数えない", ui.shown_windows(app) == [], ui.shown_windows(app))
            window.children = [Popup(), ModalView(), object()]
            check("MOD の画面は、フラグが立たなくても数える",
                  ui.shown_windows(app) == ["Popup", "ModalView"], ui.shown_windows(app))
            ui.find_hud = lambda _app: None
            check("HUD が無くても、MOD の画面は数える",
                  ui.shown_windows(app) == ["Popup", "ModalView"], ui.shown_windows(app))

        kept = {name: sys.modules.get(name) for name in ("kivy.uix", "kivy.uix.modalview")}
        try:
            with_fake_kivy(body)
        finally:
            for name, module in kept.items():
                if module is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = module
    finally:
        ui.find_hud = real


def test_when_idle_rechecks(root):
    print("Screen.when_idle（settle の後、走らせる直前にもう一度見る）")
    ctx = FakeCtx(root)

    def body(clock, window):
        screen = ui.Screen(ctx, lambda line: None, tag="idle test")
        app = types.SimpleNamespace(is_adding_text=False, is_button_enabled=True,
                                    is_popup_window_opened=False)
        ran = []
        screen.when_idle(app, lambda: ran.append(1), timeout=30)
        check("手が空いていれば settle の後に予約する", len(clock.once) == 1 and not clock.intervals,
              (clock.once, clock.intervals))
        # settle の間に「売買する」が押され、売買の窓が開いた（`300_` の実機）。
        app.is_popup_window_opened = True
        clock.step()
        check("塞がっていれば走らせない", not ran, ran)
        check("見張りに戻る", len(clock.intervals) == 1, clock.intervals)
        app.is_popup_window_opened = False
        clock.intervals = [cb for cb in clock.intervals if cb(0.3) is not False]
        clock.step()
        check("空いたら走らせる", ran == [1], ran)

        del clock.once[:]
        del clock.intervals[:]
        ran = []
        reasons = []
        screen.when_idle(app, lambda: ran.append(1),
                         cancel_if=lambda: reasons[0] if reasons else None)
        reasons.append("left")
        clock.step()
        check("settle の間に前提が崩れたら取り消す", not ran and not clock.intervals and not clock.once,
              (ran, clock.intervals, clock.once))

    with_fake_kivy(body)


def test_watch_aliases_superseded():
    print("llm.watch_aliases（注入し直されて降りるときも1行残す）")
    lines = []
    state = {"superseded": False}
    ctx = types.SimpleNamespace(
        resolve=lambda target: (None, None, None),     # 別名はまだ生えない
        superseded=lambda: state["superseded"],
        log=lambda msg, level="INFO": lines.append(msg),
        log_exc=lambda msg: lines.append("EXC " + msg))
    old_poll = llm.ALIAS_POLL_SECONDS
    llm.ALIAS_POLL_SECONDS = 0.02
    try:
        watched = llm.watch_aliases(ctx, ["llm_manager:send_request"],
                                    lambda target: None, label="alias test")
        check("生えていない対象は見張りに回る", watched == ["llm_manager:send_request"],
              watched)
        state["superseded"] = True
        deadline = time.monotonic() + 5.0
        while not lines and time.monotonic() < deadline:
            time.sleep(0.01)
        check("降りたことと対象が記録に残る",
              any("alias test" in line and "send_request" in line
                  and "superseded" in line for line in lines), lines)
    finally:
        llm.ALIAS_POLL_SECONDS = old_poll


def test_rarity_colors():
    print("ui.rarity_fill / rarity_text_color")
    check("ゲーム抜きでは実機で読んだ値", ui.rarity_fill("epic") == (0.2, 0.08, 0.28, 1)
          and ui.rarity_text_color("mythic") == (0.6, 0.1, 0.1, 1))
    check("知らないレア度は common の色", ui.rarity_fill("unknown") == (0.25, 0.25, 0.25, 1)
          and ui.rarity_text_color(None) == (1, 1, 1, 1))
    hud = types.ModuleType("scripts.hud.new_hud")

    class InventoryItem(object):
        def define_image_color(self, rarity):
            return (0.5, 0.5, 0.5)

    hud.InventoryItem = InventoryItem
    sys.modules["scripts.hud.new_hud"] = hud
    try:
        check("ゲームの関数があればそれを呼ぶ", ui.rarity_fill("rare") == (0.5, 0.5, 0.5, 1))
    finally:
        del sys.modules["scripts.hud.new_hud"]


def test_tip_pos():
    print("panels.tip_pos")
    from instantale_modloader import panels
    check("マウスの右下に出す", panels.tip_pos((100, 500), (200, 100), (1920, 1080), 16) == (116, 384))
    check("右にはみ出すなら左へ回す", panels.tip_pos((1800, 500), (200, 100), (1920, 1080), 16) == (1584, 384))
    check("下にはみ出すなら上へ回す", panels.tip_pos((100, 50), (200, 100), (1920, 1080), 16) == (116, 66))
    check("画面より大きくても画面の中に置く", panels.tip_pos((10, 10), (2000, 1200), (1920, 1080), 16) == (0.0, 0.0))


def test_drag_drop():
    print("panels.drag_started / drop_choice（品を運んで置く）")
    from instantale_modloader import panels
    check("縦横の動きの和が閾値に届かなければ押しただけ", not panels.drag_started((100, 100), (103, 102), 6))
    check("閾値に届けば運びはじめ", panels.drag_started((100, 100), (103, 103), 6))
    check("置ける置き場の上なら置く", panels.drop_choice(["stage"], ["stage"], "grid", ("grid",)) == "stage")
    check("重なった置き場は置けるほうに置く",
          panels.drop_choice(["stage", "furnace"], ["furnace"], "grid", ("grid",)) == "furnace")
    check("置けない置き場の上では何もしない", panels.drop_choice(["stage"], ["furnace"], "grid", ("grid",)) is False)
    check("元の場所から運んで外で離したら何もしない", panels.drop_choice([], ["stage"], "grid", ("grid",)) is False)
    check("置き場から運んで外で離したら外す", panels.drop_choice([], ["stage"], "stage", ("grid",)) is None)
    check("置き場から別の置けない置き場へは何もしない",
          panels.drop_choice(["furnace"], ["stage"], "stage", ("grid",)) is False)
    check("元の場所を渡さなければ、外で離すといつも外す", panels.drop_choice([], ["stage"], "grid") is None)
    # 置き場の左上 (100, 500)、4×4 マス、1マス 50px。品の真ん中が離した位置に来る置き方でいちばん近いマス
    check("1マスの品は、離した位置のマス", panels.drop_cell((100, 500), (4, 4), 50, (175, 425), (1, 1)) == (1, 1))
    check("マスの境目の近くは近いほうへ", panels.drop_cell((100, 500), (4, 4), 50, (149, 451), (1, 1)) == (0, 0))
    check("2×2 の品は真ん中から左上のマスを出す",
          panels.drop_cell((100, 500), (4, 4), 50, (200, 400), (2, 2)) == (1, 1))
    check("右下へはみ出す分は寄せる", panels.drop_cell((100, 500), (4, 4), 50, (299, 301), (2, 2)) == (2, 2))
    check("左上へはみ出す分も寄せる", panels.drop_cell((100, 500), (4, 4), 50, (90, 510), (1, 1)) == (0, 0))
    check("置き場より大きい品は左上", panels.drop_cell((100, 500), (1, 2), 50, (125, 450), (2, 4)) == (0, 0))
    check("列の境目ちょうどは、どの列でも右のマスへ（0列と1列の境目）",
          panels.drop_cell((100, 500), (4, 4), 50, (150, 425), (1, 1)) == (1, 1))
    check("列の境目ちょうどは、どの列でも右のマスへ（1列と2列の境目）",
          panels.drop_cell((100, 500), (4, 4), 50, (200, 425), (1, 1)) == (2, 1))
    check("段の境目ちょうどは、どの段でも下のマスへ",
          panels.drop_cell((100, 500), (4, 4), 50, (125, 450), (1, 1)) == (0, 1)
          and panels.drop_cell((100, 500), (4, 4), 50, (125, 400), (1, 1)) == (0, 2))


def test_window_parts():
    print("窓口の共通の手（window_put / window_entries / window_call）と llm の生死の判定")
    live = types.SimpleNamespace(superseded=lambda: False)
    dead = types.SimpleNamespace(superseded=lambda: True)

    def broken():
        raise RuntimeError("boom")
    flaky = types.SimpleNamespace(superseded=broken)
    table = {}
    ml.window_put(table, "a", (live, 1))
    ml.window_put(table, "b", (dead, 2))
    ml.window_put(table, "c", (flaky, 3))
    ml.window_put(table, "a", (live, 4))
    check("差し替えた登録は後ろへ回る", list(table) == ["b", "c", "a"] and table["a"][1] == 4, list(table))
    check("用済みの ctx は除き、superseded が投げた ctx は生きているとみなす",
          [owner for owner, _entry in ml.window_entries(table)] == ["c", "a"],
          ml.window_entries(table))
    check("新しい順にも回せる",
          [owner for owner, _entry in ml.window_entries(table, newest_first=True)] == ["a", "c"])
    store = {"errors": []}
    check("呼べたら (True, 戻り値)", ml.window_call(store, "x", lambda v: v * 2, 21) == (True, 42))
    for index in range(25):
        got = ml.window_call(store, "x{}".format(index), broken)
    check("投げたら (False, None)", got == (False, None), got)
    check("errors は末尾 20 件", len(store["errors"]) == ml.WINDOW_ERRORS_KEEP
          and store["errors"][-1] == "x24: RuntimeError: boom" and store["errors"][0].startswith("x5:"),
          store["errors"][:2])
    check("llm の見張りも alive と同じ判定（superseded が投げたら生きている）",
          llm._superseded(flaky) is False and llm._superseded(dead) is True
          and llm._superseded(live) is False)


def test_npc_fields():
    print("npcs の項目を均す部品・ui.guild_of・ui.language（320_ / 336_ / 339_ と 5本の写しを寄せた先）")
    check("clean_text は空白を畳んで切る", npcs.clean_text("  a  b\n c ", 4) == "a b ")
    check("clean_text は文字列でなければ空", npcs.clean_text(None) == "")
    check("clean_name はファイル名に使えない字を落とす", npcs.clean_name('鉄/拳:の"グ*ラ?ン<>|\\') == "鉄拳のグラン")
    check("clean_name は上限で切る", npcs.clean_name("あ" * 40) == "あ" * npcs.NAME_MAX)
    check("clean_name は上限を受ける", npcs.clean_name("abcdef", 3) == "abc")
    check("clean_category は語彙に均す", npcs.clean_category("A Young Woman") == "young woman")
    check("clean_category は当たらなければ先頭", npcs.clean_category("robot") == npcs.LOOK_CATEGORIES[0])
    check("clean_category は候補を受ける", npcs.clean_category("x old y", ("new", "old")) == "old")
    check("clean_look は種類を先頭に置き、同じ語を重ねない",
          npcs.clean_look("young woman, red hair, , scar", "young woman") == ["young woman", "red hair", "scar"])
    check("clean_look は語の数を切る", len(npcs.clean_look(",".join("t%d" % i for i in range(20)), "old man")) == 1 + npcs.LOOK_TOKENS_MAX)
    area = types.SimpleNamespace(descriptions={"overview": " ", "area_description": "森の外れ"})
    check("area_notes は空の overview を飛ばす", npcs.area_notes(area) == "森の外れ")
    check("area_notes は文字列の説明をそのまま返す", npcs.area_notes(types.SimpleNamespace(descriptions="港町")) == "港町")
    check("area_notes は無ければ空", npcs.area_notes(types.SimpleNamespace()) == "")
    saved = sys.modules.get("scripts.functions")
    try:
        sys.modules["scripts.functions"] = types.SimpleNamespace(get_npc_exp_level=lambda d: d * 2)
        check("exp_level はゲームの表で引いて 1〜100 に収める", npcs.exp_level(30) == 60 and npcs.exp_level(80) == 100)
        sys.modules["scripts.functions"] = types.SimpleNamespace(get_npc_exp_level=lambda d: 1 / 0)
        check("exp_level は表が投げたら近似", npcs.exp_level(48) == 53)
        sys.modules.pop("scripts.functions")
        check("exp_level は表が無ければ近似", npcs.exp_level(0) == 5 and npcs.exp_level(200) == 100)
    finally:
        if saved is not None:
            sys.modules["scripts.functions"] = saved
    guild = types.SimpleNamespace(facility_type="guild")
    node = types.SimpleNamespace(facilities={"f1": types.SimpleNamespace(facility_type="inn"), "f2": guild})
    check("guild_of はギルドの (id, 施設)", ui.guild_of(types.SimpleNamespace(nodes={"n": node})) == ("f2", guild))
    check("guild_of は無ければ (None, None)", ui.guild_of(types.SimpleNamespace(nodes=[])) == (None, None))
    saved = sys.modules.get("scripts.languages")
    try:
        sys.modules["scripts.languages"] = types.SimpleNamespace(language="en")
        check("language は en", ui.language() == "en")
        sys.modules["scripts.languages"] = types.SimpleNamespace(language="fr")
        check("language は en 以外を ja", ui.language() == "ja")
        sys.modules.pop("scripts.languages")
        check("language は読めなければ ja", ui.language() == "ja")
    finally:
        if saved is not None:
            sys.modules["scripts.languages"] = saved


def test_rebuild_hook():
    print("llm.install_rebuild_hook（ゲームが送り口を作り直したら包み直す。作り直しの途中は当てさせない）")
    import instantale_modloader as ml
    from instantale_modloader import patch as P
    lines = []
    game = {"send": lambda m: ("raw", m)}
    hooks = {}

    def resolve(target):
        name = target.partition(":")[2]
        return game, name, game.get(name)

    def wrap(target, required=True):
        def decorate(fn):
            if target == llm.REBUILD_TARGET:
                hooks["set_ai_models"] = fn
                return fn
            name = target.partition(":")[2]
            old = game[name]

            def wrapper(*args, **kwargs):
                return fn(old, *args, **kwargs)
            wrapper.__original__ = old
            setattr(wrapper, P.PATCH_MARK, target)
            setattr(wrapper, P.SELF_MARK, wrapper)
            game[name] = wrapper
            return fn
        return decorate

    ctx = types.SimpleNamespace(
        resolve=resolve, wrap=wrap, superseded=lambda: False,
        log=lambda msg, level="INFO": lines.append(msg),
        log_exc=lambda msg: lines.append("EXC " + msg))
    llm._WATCHES[:] = []
    try:
        def install(target):
            @ctx.wrap(target, required=False)
            def send(orig, m):
                return ("hooked",) + orig(m)

        llm.watch_aliases(ctx, ["m:send"], install, label="rebuild test")
        llm.install_rebuild_hook(ctx)
        check("最初は当たっている", game["send"]("x") == ("hooked", "raw", "x"), game["send"]("x"))
        seen = {}

        def rebuild():
            game["send"] = lambda m: ("fresh", m)       # ゲームが新しい関数で置き直す
            box = []
            probe = threading.Thread(target=lambda: box.append(ml._boot_lock().acquire(blocking=False)))
            probe.start()
            probe.join()
            seen["other_thread_got_lock"] = box[0]
            if box[0]:
                ml._boot_lock().release()

        hooks["set_ai_models"](rebuild)
        check("作り直しの間は別のスレッドが錠を取れない（見張りが途中を掴まない）",
              seen.get("other_thread_got_lock") is False, seen)
        check("作り直しの直後に包み直す", game["send"]("x") == ("hooked", "fresh", "x"),
              game["send"]("x"))

        # 遅れて当て直す boot が錠を持っている間に作り直しが重なった（2026-10-15 の実機）
        provider = types.ModuleType(llm.REQUEST_MODULE_PREFIX + "fake")
        raw_provider = provider.send_request = lambda m: ("provider", m)

        def direct(m):                                  # プロバイダの関数を直に包んだ層（計測の 205_ の形）
            return ("probe",) + raw_provider(m)
        direct.__original__ = raw_provider
        setattr(direct, P.PATCH_MARK, provider.__name__ + ":send_request")
        setattr(direct, P.SELF_MARK, direct)

        def polluted(m):                                # 送り口を包んだ層が張り替えで載った形
            return ("hooked",) + direct(m)
        polluted.__original__ = direct
        setattr(polluted, P.PATCH_MARK, "scripts.llm.llm_manager:send_request")
        setattr(polluted, P.SELF_MARK, polluted)
        game["send"] = raw_provider
        install("m:send")                               # 途中の素の関数を包んでしまった形
        provider.send_request = polluted
        sys.modules[provider.__name__] = provider
        late = {}

        def rebuild_during_boot():
            late["rebuilding"] = llm.rebuilding()
            # boot #2 の MOD の適用が作り直しの最中に走った
            late["unarmed"] = llm.watch_aliases(ctx, ["m:send"], install, label="boot2 test")
            game["send"] = lambda m: ("fresh2", m)

        lock = ml._boot_lock()
        lock.acquire()                                  # 別の boot が錠を持っている
        holder = threading.Thread(target=lambda: hooks["set_ai_models"](rebuild_during_boot))
        holder.start()
        holder.join(5)
        lock.release()
        deadline = time.monotonic() + 5.0
        while game["send"]("x")[:2] != ("hooked", "hooked") and time.monotonic() < deadline:
            time.sleep(0.01)
        check("作り直しの最中と分かる", late.get("rebuilding") is True, late)
        check("最中に適用した MOD は包まずに後へ回す", late.get("unarmed") == ["m:send"], late)
        check("錠が空いたら両方の登録を包み直す",
              game["send"]("x") == ("hooked", "hooked", "fresh2", "x"), game["send"]("x"))
        check("プロバイダの属性から、送り口の層だけを剥がす（直に包んだ層は残す）",
              provider.send_request is direct, provider.send_request)
        check("作り直しが終われば旗を下ろす", llm.rebuilding() is False)

        # 部品の送り口と同じ関数（別名の張り替えでそうなった正規の形）なら触らない
        part = types.ModuleType("scripts.llm.llm_manager")
        saved_part = sys.modules.get(part.__name__)
        sys.modules[part.__name__] = part
        part.send_request = provider.send_request = game["send"]
        hooks["set_ai_models"](lambda: None)
        check("部品と同じ関数なら、プロバイダの属性はそのまま", provider.send_request is part.send_request)
        if saved_part is None:
            sys.modules.pop(part.__name__, None)
        else:
            sys.modules[part.__name__] = saved_part
        sys.modules.pop(provider.__name__, None)
        check("包み直したことが記録に残る",
              any("rebuilt the senders" in line and "rebuild test" in line for line in lines), lines)
        hooks["set_ai_models"](lambda: None)            # 作り直さない呼び出し
        check("置き直されていなければ二重に包まない", game["send"]("x") == ("hooked", "hooked", "fresh2", "x"),
              game["send"]("x"))
        check("例外を出していない", not any(line.startswith("EXC") for line in lines), lines)
    finally:
        llm._WATCHES[:] = []


class WatchedHUD(object):
    """Kivy の ListProperty `button_texts` を見張る HUD の代わり（同じ値を入れても見張りは呼ばれない）。"""

    def __init__(self, observed=True):
        self.calls = []
        self.observed = observed
        self.__dict__["_texts"] = []

    # `property` メソッドより前に置く（後ろだと組み込みの property が隠れる）。
    @property
    def button_texts(self):
        return self.__dict__["_texts"]

    @button_texts.setter
    def button_texts(self, value):
        old, self.__dict__["_texts"] = self.__dict__["_texts"], list(value)
        if self.observed and self.observed != "foreign" and old != list(value):
            self.update_button_texts(self, list(value))

    def property(self, name, quiet=False):
        return object() if name == "button_texts" else None

    def get_property_observers(self, name):
        if not self.observed or name != "button_texts":
            return []
        return [self.foreign_watch] if self.observed == "foreign" else [self.update_button_texts]

    def foreign_watch(self, instance, value):
        """ゲームの塗る関数ではない見張り（ほかの MOD や kv の bind）。"""

    def update_button_texts(self, instance, value):
        self.calls.append(("hud" if instance is self else "other", list(value)))


def test_paint_choices():
    print("ui.paint_choices")
    real_find_hud = ui.find_hud
    hud = WatchedHUD()
    app = types.SimpleNamespace(is_button_enabled=True, to_display_buttons=["新", "出る"])
    ui.find_hud = lambda app: hud
    try:
        done = ui.paint_choices(app, ["新", "出る"])
        check("button_texts に入れ、見張りが HUD から塗る",
              hud.button_texts == ["新", "出る"] and hud.calls == [("hud", ["新", "出る"])], hud.calls)
        check("効いた手段の名前は変えない", done == ["hud.update_button_texts"], done)
        check("塗った後は choices_painted が揃う", ui.choices_painted(app))
        ui.paint_choices(app, ["新", "出る"])
        check("同じ値なら直に呼ぶ（見張りは呼ばれないため）",
              hud.calls[-1] == ("other", ["新", "出る"]) and len(hud.calls) == 2, hud.calls)
        hud = WatchedHUD(observed=False)
        ui.paint_choices(app, ["a"])
        check("見張りが無ければ直に呼ぶ", hud.calls == [("other", ["a"])], hud.calls)
        hud = WatchedHUD(observed="foreign")
        done = ui.paint_choices(app, ["b"])
        check("別の見張りしか無ければ、入れた上で直にも呼ぶ",
              hud.button_texts == ["b"] and hud.calls == [("other", ["b"])] and done == ["hud.update_button_texts"],
              (hud.button_texts, hud.calls, done))
        hud = FakeHUD()
        ui.paint_choices(app, ["x", "y"])
        check("プロパティの無い HUD は直に呼ぶ",
              [w.text for w in hud.buttons] == ["x", "y"] and not hasattr(hud, "button_texts"))

        # 英語表示のゲーム: ゲームは to_display_buttons の字を訳の表に通して塗る（ページ送りの枠は 次 / 戻る のまま入る）
        languages = types.ModuleType("scripts.languages")
        languages.language = "en"
        words = {"次": "Next", "戻る": "Back", "申し込む": "Sign Up"}
        languages.tr = lambda text: words.get(text, text)
        saved = sys.modules.get("scripts.languages")
        sys.modules["scripts.languages"] = languages
        try:
            hud = WatchedHUD()
            app = types.SimpleNamespace(is_button_enabled=True, to_display_buttons=["Leave", "申し込む", "次"])
            ui.paint_choices(app, list(app.to_display_buttons))
            check("英語表示ではゲームと同じく訳した字を塗る",
                  hud.button_texts == ["Leave", "Sign Up", "Next"] and hud.calls[-1] == ("hud", ["Leave", "Sign Up", "Next"]),
                  (hud.button_texts, hud.calls))
            check("訳した字で塗った後も choices_painted が揃う", ui.choices_painted(app))
            hud.button_texts = ["Leave", "申し込む", "次"]
            check("生の字のままでも揃ったと見る", ui.choices_painted(app))
            hud.button_texts = ["Leave", "Sign Up"]
            check("違う並びは揃わない", not ui.choices_painted(app))
            check("painted_texts は文字列でない値をそのまま返す", ui.painted_texts(["次", None]) == ["Next", None])
        finally:
            if saved is None:
                sys.modules.pop("scripts.languages", None)
            else:
                sys.modules["scripts.languages"] = saved
    finally:
        ui.find_hud = real_find_hud


def main():
    root = tempfile.mkdtemp(prefix="instantale_common_")
    try:
        test_world_store(root)
        test_foreign_store(os.path.join(root, "foreign"))
        test_worker(root)
        test_llm_reading()
        test_game_day()
        test_current_facility()
        test_pressed_entry()
        test_records(root)
        test_enroll()
        test_args()
        test_sounds(root)
        test_widgets()
        test_sys_world_store(root)
        test_gold()
        test_clock_guard(root)
        test_refresh_status()
        test_shown_windows()
        test_when_idle_rechecks(root)
        test_watch_aliases_superseded()
        test_rarity_colors()
        test_tip_pos()
        test_drag_drop()
        test_window_parts()
        test_rebuild_hook()
        test_npc_fields()
        test_paint_choices()
    finally:
        shutil.rmtree(root, ignore_errors=True)
    if FAILURES:
        print("\n失敗: " + ", ".join(FAILURES))
        return 1
    print("\nall good")
    return 0


if __name__ == "__main__":
    sys.exit(main())
