# -*- coding: utf-8 -*-
"""依頼の生成（`random_quest_generator`）に渡す引数を MOD どうしで分け合う窓口。TECH.md §3.3.30。

依頼の中身を寄せたい MOD は、生成に渡る `area_description` に指示を足し、`quest_difficulty` を差し替える
（GAME.md §2.9。出力の型にも呼び出し側にも影響しない）。
7本の MOD（301/307/318/325/328/336/338）がこの関数を自分で包み、引数の並び（`ARGS`）と
印の有効期限（300秒）をそれぞれに写していた。ゲームの更新で引数が変わると7か所を直すことになるので、
包むのはローダの1枚にし、MOD は「次の生成に足すもの」を置くだけにする。

    1回だけ（生成を呼ぶ直前に置き、呼び終えたら下げる）
        quest_generation.install(ctx, write)              # apply() の中で（包みを立てる）
        quest_generation.offer(owner, ctx, brief="…", difficulty=12, after=fn, tag="road")
        quest_generation.cancel(owner)
    ゲームに依頼を1つ作らせて、増えた依頼の id を受け取る（`offer` と `cancel` も中で済ませる）
        quest_id = quest_generation.make(app, owner, ctx, brief="…", difficulty=12, tag="road")
    毎回（その生成ごとに引数を見て決める）
        quest_generation.on(owner, ctx, rewrite)          # apply() の中で
        rewrite(request)   # request.get(name) / request.set(name, value)
    掲示板を開いたときに、先に依頼を作らせてから見せる
        quest_generation.on_board(owner, ctx, plan)       # apply() の中で
        plan(app)          # 作らせるものがあれば make を、無ければ None を返す
        make()             # 作らせる（`make(app, …)` を呼ぶ）。貼り出された知らせの1行を返す。作れなければ None
    依頼を作らせずに掲示板を開く（並ぶ依頼を絞って開くとき。作っても見えない）
        app.process_choice(quest_generation.as_is(DisplayQuestChoice(app)), text)

1回の生成で、窓口は次の順に当てる。

| 順 | 当てるもの | 例 |
|---|---|---|
| 1 | `on` の `rewrite`（登録の新しい順） | `328_` が街の3欄を伏せる |
| 2 | `offer` の `rewrite`（置いた順の逆） | `318_` が土地の難易度を上乗せする |
| 3 | `offer` の `brief` を `area_description` の後ろへ足し、`difficulty` で `quest_difficulty` を差し替える（置いた順） | `325_` の道の性質と選んだ難易度 |
| 4 | `orig` を呼ぶ | |
| 5 | `offer` の `after(result)`（置いた順） | `301_` が作られた依頼の題を記録する |

この順は、前に各 MOD が自分で包んでいたときの重なり（後から当てた MOD ほど外側で、先に引数を見る）と同じ結果になる。
伏せる・上乗せするといった、その回の引数を見て決めるものが先で、明示の指示と難易度が後から勝つ。

- `offer` は1つの持ち主に1つ。置き直すと差し替える。当てたら（期限切れでも）下げる
- 置いてから `ttl` 秒（既定 300）を過ぎた `offer` は当てずに捨て、1行残す（生成が走らずに残った印を次の別の生成へ持ち越さない）
- 引数は受け取った形（位置かキーワード）のまま渡し、来ていない引数は足さない（`frames.replace_arg`）
- 答えを待つ間に別のセーブが開かれたら（`state.other_save`）、`SaveChanged` を投げて打ち切る。
  投げないと、ゲームは作った依頼を開いた先の世界へ元の id のまま書き込む。`after` は呼ばない。
  受けるのは `make` と、「クエストを探す」（`SEARCH_TARGET`）の包み。受けないとゲームのクラッシュの記録に載る
- `rewrite` と `after` が投げた例外は握って記録し、残りの MOD と `orig` は止めない
- 登録した ctx が用済み（`ctx.superseded()`）なら当てない
- 掲示板の `execute`（`BOARD_TARGET`）は押下ごとに別スレッドで走り、ゲームは旗を下ろさず待機の点も送らない。
  依頼を作らせる間は窓口が待機表示を出し、その間に届いた押下は捨てる（VERIFICATION.md §3.97）。
  何本の MOD が作らせても待機と開き直しは1回。
  開き直した掲示板では作らせない（作れなかった MOD がすぐ作り直して、待機が続くため）。次に開いたときに試す
- ラッパーは、全 MOD の適用の後にローダが一番外側に1枚立てる（`gates.defer_outermost`・TECH.md §3.3.21）。MOD の適用の間に呼んだ `on` / `install` は包まない

置き場は `sys` の属性（`_instantale_quest_generation`）。注入し直しをまたいで残る。
"""
import sys
import threading
import time

from . import alive, frames, gates, graced_last, log, log_exc, state, ui, window_put

TARGET = "scripts.llm.llm_manager_world_generate:random_quest_generator"
#: 掲示板の「クエストを探す」。生成を直に呼ぶゲーム側の入り口。
SEARCH_TARGET = "__main__:QuestSearchManager.execute"
#: 掲示板を開くボタン。
BOARD_TARGET = "__main__:DisplayQuestChoice.execute"
#: `random_quest_generator` の引数の並び（recon の signatures.json）。
ARGS = ("world_overview", "settlement_name", "settlement_overview",
        "settlement_structure_description", "area_description", "quest_difficulty")
#: `offer` の有効期限（秒）の既定。生成は `generate_random_quest` の中で呼ばれ、ふつうは数十秒で済む。
TTL = 300.0

STORE_ATTR = "_instantale_quest_generation"
#: 依頼を作らせずに開く掲示板（`DisplayQuestChoice` の実体）に付ける印。
AS_IS_ATTR = "_instantale_board_as_is"
_LOCK = threading.Lock()
# 検査の `gates.reset_all()` で登録と包みの印を一緒に忘れる（偽の ctx を作り直す検査）。
gates.track_install_attr(STORE_ATTR)


class SaveChanged(RuntimeError):
    """依頼の生成を待つ間に、別のセーブが開かれた。ゲームが依頼を書き込む前に打ち切る。"""


def _empty():
    # making: 掲示板で依頼を作らせている間の錠（注入し直しをまたいで1つ）
    return {"rewriters": {}, "offers": {}, "boards": {}, "seq": 0, "installed": None, "making": threading.Lock()}


def _store():
    return state.process_store(STORE_ATTR, _empty())


class Request(object):
    """1回の生成の引数。`get` / `set` で名前を指して読み書きする（受け取った形のまま渡る）。"""

    def __init__(self, args, kwargs):
        self.args = tuple(args)
        self.kwargs = dict(kwargs)

    def get(self, name, default=None):
        return frames.arg(self.args, self.kwargs, name, ARGS, default)

    def set(self, name, value):
        """差し替えたら True。その引数が来ていなければ何もせず False。"""
        self.args, self.kwargs, placed = frames.replace_arg(self.args, self.kwargs, name, ARGS, value)
        return placed


def _say(entry, text):
    write = entry.get("write")
    if callable(write):
        try:
            write(text)
            return
        except Exception:
            pass
    log("quest_generation: " + text)


def _run(owner, entry, label, fn, *args):
    try:
        fn(*args)
        return True
    except Exception as exc:
        log_exc("quest_generation: the {} of {} failed".format(label, owner))
        _say(entry, "WARN quest_generation: the {} raised {}: {}".format(label, type(exc).__name__, exc))
        return False


def _is_difficulty(value):
    """難易度として渡せる値か。整数だけ（`frames.is_number` は float も通すので寄せない）。"""
    return isinstance(value, int) and not isinstance(value, bool)


# -- 登録 ---------------------------------------------------------------------
def on(owner, ctx, rewrite, write=None):
    """その生成ごとに引数を書き換える関数を登録し、包みを立てる。`apply()` の中で呼ぶ。同じ持ち主は差し替える。"""
    if not callable(rewrite):
        raise TypeError("quest_generation.on needs a callable, got {!r}".format(type(rewrite)))
    with _LOCK:
        store = _store()
        store["seq"] += 1
        window_put(store["rewriters"], owner, {"ctx": ctx, "rewrite": rewrite, "write": write,
                                               "seq": store["seq"]})
    install(ctx, write)


def off(owner):
    """`on` の登録を下げる。下げたら True。"""
    with _LOCK:
        return _store()["rewriters"].pop(str(owner), None) is not None


def on_board(owner, ctx, plan, write=None):
    """掲示板を開いたときに作らせる依頼を登録し、包みを立てる。`apply()` の中で呼ぶ。同じ持ち主は差し替える。

    `plan(app)` は掲示板が開くたびに呼ばれ、作らせるものがあれば引数の無い関数を、無ければ None を返す（速く返す）。
    返した関数は待機表示の下で呼ばれる。依頼を作れたら物語欄に出す知らせの1行（空でもよい）を、作れなければ None を返す。
    """
    if not callable(plan):
        raise TypeError("quest_generation.on_board needs a callable, got {!r}".format(type(plan)))
    with _LOCK:
        store = _store()
        store["seq"] += 1
        window_put(store["boards"], owner, {"ctx": ctx, "plan": plan, "write": write, "seq": store["seq"]})
    install(ctx, write)


def offer(owner, ctx, brief=None, difficulty=None, rewrite=None, after=None, ttl=TTL, tag=None, write=None):
    """次の1回の生成に足すものを置く。同じ持ち主が置き直すと差し替える。

    包みは立てない（`offer` は生成の直前、`apply()` の外で呼ばれる。ctx の値は `apply()` の間だけ）。
    `offer` を使う MOD は `apply()` の中で `install(ctx)` を呼んでおく。

    `brief` … `area_description` の後ろに足す文。`difficulty` … `quest_difficulty` に渡す値（int）。
    `rewrite(request)` … その回の引数を見て書き換える（上乗せなど）。`after(result)` … `orig` の戻り値を受け取る。
    `tag` はログの頭（既定は持ち主）。
    """
    if difficulty is not None and not _is_difficulty(difficulty):
        # 生成を呼ぶ直前に置くので、投げると呼んだ MOD の操作ごと止まる。難易度だけ外して残りは当てる。
        _say({"write": write}, "WARN {}: difficulty {!r} is not an int; not passed".format(tag or owner, difficulty))
        difficulty = None
    for fn in (rewrite, after):
        if fn is not None and not callable(fn):
            raise TypeError("quest_generation.offer needs callables, got {!r}".format(type(fn)))
    with _LOCK:
        store = _store()
        store["seq"] += 1
        window_put(store["offers"], owner, {
            "ctx": ctx, "brief": brief or None, "difficulty": difficulty, "rewrite": rewrite,
            "after": after, "ttl": float(ttl), "at": time.monotonic(), "tag": tag or str(owner),
            "write": write, "seq": store["seq"],
        })
    return True


def cancel(owner):
    """置いた `offer` を下げる（生成が終わった・失敗した）。下げたら True。"""
    with _LOCK:
        return _store()["offers"].pop(str(owner), None) is not None


def make(app, owner, ctx, brief=None, difficulty=None, after=None, tag=None, write=None):
    """ゲームに依頼を1つ作らせ、増えた依頼の id（文字列）を返す。作れなければ None。

    LLM の返答を待つので、行動の `execute` のスレッドから呼ぶ。
    待つ間に別のセーブが開かれたら（`state.other_save`）None を返す。依頼は書き込まれない（`generate`）。
    呼ぶ側も待つ前に `state.other_save(app)` を作り、理由が返ったら記録も表示もせずに `Screen.busy_leave` で抜ける。
    """
    say = {"write": write}
    tag = tag or str(owner)
    display_cls = ui.cls_of("DisplayQuestChoice")
    if display_cls is None:
        _say(say, "WARN {}: DisplayQuestChoice is not available".format(tag))
        return None
    changed = state.other_save(app)
    offer(owner, ctx, brief=brief, difficulty=difficulty, after=after, tag=tag, write=write)
    before, started = set(ui.quest_ids(app)), time.monotonic()
    try:
        display_cls(app).generate_random_quest()
    except SaveChanged:
        pass                    # 下で理由を記録して抜ける
    except Exception:
        ctx.log_exc("{}: generate_random_quest failed".format(tag))
        return None
    finally:
        cancel(owner)
    reason = changed()
    if reason:
        _say(say, "{}: {} while the quest was being made; nothing is recorded".format(tag, reason))
        return None
    added = sorted(set(ui.quest_ids(app)) - before, key=ui.id_sort_key)
    _say(say, "{}: took {:.1f}s; new quest ids={}".format(tag, time.monotonic() - started, added))
    return added[-1] if added else None


def pending(owner):
    """その持ち主の `offer` がまだ当てられずに残っていれば True。"""
    with _LOCK:
        return str(owner) in _store()["offers"]


def owners():
    """`on` で登録している生きた持ち主（登録の古い順）。ログと検査用。"""
    with _LOCK:
        rows = sorted(_store()["rewriters"].items(), key=lambda row: row[1]["seq"])
    return [owner for owner, _entry in graced_last([row for row in rows if alive(row[1]["ctx"])])]


def reset():
    """全部忘れる（検査用）。"""
    setattr(sys, STORE_ATTR, _empty())


# -- 包み ---------------------------------------------------------------------
def install(ctx, write=None):
    """`random_quest_generator` を1枚だけ包む。1つの世代につき1回。包んだら True。"""
    generation = getattr(ctx, "generation", None)
    # MOD を適用している間は包まない。`boot()` が全 MOD の後にローダの ctx で外側へ立てる（`gates.defer_outermost`）。
    if gates.deferring():
        return False
    with _LOCK:
        store = _store()
        done = store.get("installed")
        if isinstance(done, dict) and done.get("generation") == generation:
            return False
        store["installed"] = {"generation": generation}

    def random_quest_generator(orig, *args, **kwargs):
        return generate(orig, args, kwargs)

    # 言語別のモジュールの同じ関数にも立てる（引数の並びは同じ。GAME.md §2.12.3）。
    # 窓口は引数を名前で読み書きするだけで、文の中身には頼らない（`brief` の文は MOD が用意する）
    from . import llm
    targets = [TARGET] + list(llm.language_targets(TARGET))
    for target in targets:
        ctx.wrap(target, required=False)(random_quest_generator)

    def search(orig, self, *args, **kwargs):
        try:
            return orig(self, *args, **kwargs)
        except SaveChanged as exc:
            log("quest_generation: {}; the quest is dropped".format(exc))
            return None

    ctx.wrap(SEARCH_TARGET, required=False)(search)

    screen = ui.Screen(ctx, log, tag="quest board")

    def board(orig, self, *args, **kwargs):
        return open_board(screen, orig, self, args, kwargs)

    ctx.wrap(BOARD_TARGET, required=False, safe=True)(board)
    if write:
        write("quest_generation: the window was declared on {}".format(", ".join(targets)))
    return True


def generate(orig, args, kwargs):
    """1回の生成。モジュールの先頭の表の順に当てて `orig` を呼ぶ。"""
    with _LOCK:
        store = _store()
        rewriters = sorted(store["rewriters"].items(), key=lambda row: row[1]["seq"])
        taken = sorted(store["offers"].items(), key=lambda row: row[1]["seq"])
        store["offers"] = {}
    rewriters = graced_last([(owner, entry) for owner, entry in rewriters if alive(entry["ctx"])])
    now = time.monotonic()
    offers = []
    for owner, entry in taken:
        if not alive(entry["ctx"]):
            continue
        if now - entry["at"] > entry["ttl"]:
            _say(entry, "{}: stale request ({:.0f}s old), left untouched".format(entry["tag"], now - entry["at"]))
            continue
        offers.append((owner, entry))

    request = Request(args, kwargs)
    for owner, entry in reversed(rewriters):
        _run(owner, entry, "rewrite", entry["rewrite"], request)
    for owner, entry in reversed(offers):
        if entry["rewrite"] is not None:
            _run(owner, entry, "rewrite", entry["rewrite"], request)
    for owner, entry in offers:
        brief = entry["brief"]
        if brief:
            before = request.get("area_description") or ""
            if request.set("area_description", before + brief):
                _say(entry, "{}: area_description {} -> {} chars".format(
                    entry["tag"], len(before), len(before) + len(brief)))
            else:
                _say(entry, "WARN {}: area_description was not passed; left untouched".format(entry["tag"]))
        difficulty = entry["difficulty"]
        if difficulty is not None:
            old = request.get("quest_difficulty")
            if request.set("quest_difficulty", difficulty):
                _say(entry, "{}: quest_difficulty {!r} -> {}".format(entry["tag"], old, difficulty))
            else:
                _say(entry, "WARN {}: quest_difficulty was not passed; left untouched".format(entry["tag"]))

    changed = state.other_save(ui.find_app())
    result = orig(*request.args, **request.kwargs)
    reason = changed()
    if reason:
        raise SaveChanged("{} while the quest was being generated".format(reason))
    for owner, entry in offers:
        if entry["after"] is not None:
            _run(owner, entry, "after", entry["after"], result)
    return result


# -- 掲示板 -------------------------------------------------------------------
def _call(owner, entry, label, fn, *args):
    """`fn` の戻り値。投げたら記録して None。"""
    got = []
    _run(owner, entry, label, lambda: got.append(fn(*args)))
    return got[0] if got else None


def as_is(board):
    """`on_board` の依頼を作らせずに開く印を、掲示板（`DisplayQuestChoice` の実体）に付けて返す。"""
    setattr(board, AS_IS_ATTR, True)
    return board


def open_board(screen, orig, self, args, kwargs):
    """掲示板を開いた。`on_board` の MOD に依頼を作らせてから、ゲームの掲示板を出す。

    作らせた回は、この掲示板の続き（`orig`）を呼ばず、手が空いてから同じボタンで開き直す
    （`orig` が読む依頼の一覧に、作った依頼が並ぶ）。
    選択肢は塗らずに待機を解く（開き直した掲示板が塗る。塗ると一瞬だけ前の画面が見える）。
    """
    app = getattr(self, "app", None) or ui.find_app()
    with _LOCK:
        rows = sorted(_store()["boards"].items(), key=lambda row: row[1]["seq"])
        making = _store()["making"]
    rows = [(owner, entry) for owner, entry in rows if alive(entry["ctx"])]
    if app is None or not rows:
        return orig(self, *args, **kwargs)
    if not making.acquire(False):
        log("quest_generation: a quest is being made; ignored another press of the board")
        return None
    if getattr(self, AS_IS_ATTR, False):
        rows = []
    busy = False
    try:
        changed, said, made = state.other_save(app), [], 0
        for owner, entry in rows:
            make_one = _call(owner, entry, "plan", entry["plan"], app)
            if not callable(make_one):
                continue
            # 旗がもう下りていれば（ゲームが待機を出している）重ねない。重ねると `busy_off` が下りた旗を書き戻す
            if not busy and getattr(app, "is_button_enabled", True) is not False:
                screen.busy_on(app)
                busy = True
            text = _call(owner, entry, "make", make_one)
            if changed():
                # 作らせる間に別のセーブが開かれた。開いた先に掲示板を出さない
                if busy:
                    busy = False
                    screen.busy_leave(app)
                return None
            if text is not None:
                made += 1
                said += [text] if text else []
        if made:
            if busy:
                busy = False
                screen.busy_off(app, restore=False)
            for text in said:
                screen.say(app, text)
            reopen, choice = self.__class__, frames.arg(args, kwargs, "choice_text", 0, "")
            screen.when_idle(app, lambda: app.process_choice(as_is(reopen(app)), choice), cancel_if=changed,
                             proceed_on_timeout=True, tag="quest board")
            return None
    except Exception:
        log_exc("quest_generation: cannot prepare the quests on the board")
    finally:
        if busy:
            screen.busy_off(app, restore=False)     # 作れなかった。この後の `orig` が掲示板を塗る
        making.release()
    return orig(self, *args, **kwargs)
