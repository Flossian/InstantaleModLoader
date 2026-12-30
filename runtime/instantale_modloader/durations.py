# -*- coding: utf-8 -*-
"""ゲームの期間（暦）をローダが1箇所で持つ。

宿屋の宿泊1回の長さのように、**ゲームが決めている期間**を
変える MOD（`315_vacation_custom`）と、その期間に合わせたい MOD
（`330_real_estate` の自分の家の滞在）がある。
MOD どうしは import しない（TECH.md §3.2.3）ので、両者はここで繋がる。

    期間を変える側      durations.declare(durations.INN_STAY, fn, owner="315_…")
    期間に合わせたい側  plan = durations.inn_stay(app)     # {"months", "days", ...}

**既定はゲーム自身の式**で、変える MOD が入っていなければそれが答えになる。
変える MOD は「答えを返す関数」を置く（値ではない。年齢や設定で変わるうえ、
置き直す責任を読む側に持ち込まないため）。
読む側は置いた MOD の名前を知らない。**ここに聞くだけ**。

期間を**ゲームへ当てる側**（`elapse_days` に渡る日数の差し替え）もここが持つ。
MOD ごとに `elapse_days` を包むのをやめ、ローダが1枚だけ包んで、
望みを出した MOD の中から決める（下の「日数送りの関所」）。

    当てる側            durations.install(ctx, write)
                        durations.claim_days(owner, wish, note=fn, write=write)

日数が進んだ**前後の処理**（家賃の精算・見回り・手配の時効など）も、同じ関所の中で呼ぶ
（十数本の MOD が `elapse_days` を各自で包んでいた。TECH.md §3.3.3・§3.3.21）。

    前後の処理          durations.on_days(owner, ctx, before=fn, after=fn)
                        fn(call)   # call.granted（実際に渡した日数）/ call.moved（暦の進み）…

同じ種類を2本の MOD が置いたら、後から置いたほうが勝ち、その旨をログに残す
（§3.3.1 と同じ「後勝ち」。順序は適用順で決まるが、どちらも変えるつもりで
入れているなら、それは両方入れた結果でしかない）。

置き場は `sys` の属性（`_instantale_durations`）。注入し直しをまたいで残り、
ローダのモジュールが作り直されても消えない。名前はローダのもので、MOD は触らない。
その注入で適用されなかった MOD（切った・apply に失敗した）のぶんは、
ローダの `boot()` が最後に `forget` で外す。`unload()` は全部外す。
"""
import re
import sys

from . import _kinds, arrivals, frames, gates, i18n, log_exc, state

#: 街を移ったときにゲームが `life_log` へ書く記録（exe の定数。徒歩 3ヵ月・馬車 14日間に決め打ち）。
#: 日数の範囲（`day_start` / `day_end`）は実際の値で入るので、文だけを範囲に合わせる（VERIFICATION.md §3.126）。
#: 直近の記録は街を移るたびに見直すので、直した後の「13ヵ月」「114日間」の中に当たらないよう、数字の直後は除く。
TRAVEL_RECORD_MARK = "<旅の記録>"
TRAVEL_RECORD_DAYS = re.compile(r"(?<!\d)(3ヵ月|14日間)(の時間をかけて)")
TRAVEL_RECORD_LOOK_BACK = 4
TRAVEL_RECORD_OWNER = "(durations)"

#: 旅の記録の文のゲームの正規表現の訳の表（`pattern_dict`）の原文と、文の中の日数の言い方を訳の表で引く原文。
#: 日本語表示でない世界の記録は `i18n.game_patterns` でその言語の形を見分け、日数の言い方を
#: `i18n.game_translations` の「Nヵ月」「N日」の訳で書き替える（TECH.md §3.3.3）。
TRAVEL_RECORD_FORMS = (
    (r"<旅の記録>(.+)は徒歩で、3ヵ月の時間をかけて「(.+)」から「(.+)」へと移動した。", "3ヵ月"),
    (r"<旅の記録>(.+)は馬車を利用し、14日間の時間をかけて「(.+)」から「(.+)」へと移動した。", "14日"),
)

#: 関所を立てた行を最後に書いた中身。同じなら繰り返さない。
#: 関所は boot ごとに立て直すので、遅れて当て直す boot のたびに同じ行が並んでいた。
#: 注入し直すとこのモジュールごと読み直されるので、新しいログの頭には必ず出る。
_gate_written = None

#: 宿屋の宿泊1回。答えは `{"months": int, "days": int|None, "length": str}`。
#: `months` はゲームの `VacationStartManager(app, months, quality)` に渡す値、
#: `days` は実際に進む日数（`None` なら `months * 30`）。
INN_STAY = "inn_stay"

#: 街から街への移動。答えは `{"walk_days": int, "coach_days": int, "coach_fare": int}`。
#: 置く関数は `fn(app, target_area_id=None)`（行き先で変わる。距離補正のため）。
#: 素の値は実測（`217_probe_area_move`。GAME.md §2.18）: 徒歩 `elapse_days(90)`、
#: 馬車 `elapse_days(14)` と運賃 1000G。
AREA_MOVE = "area_move"
GAME_WALK_DAYS = 90
GAME_COACH_DAYS = 14
GAME_COACH_FARE = 1000

#: 施設での訓練。答えは
#: `{"days_per_year": int, "course_years": int, "activity_years": {種類: 年}}`。
#: 置く関数は `fn(app)`。
#: 素の値は実測（`231_probe_training`。GAME.md §2.17）:
#: 各段の `TrainingPhaseManager.execute` で、その活動の年数 × 365 日が1回で進む
#: （3年の活動で `elapse_days(1095)`）。開始時の残り年数は 3（観測は1軒）。
#: 代金（300 で固定）は `TrainingStartManager.execute` で引かれ、期間ではないのでここには無い。
#: 活動の年数は修行内容の選択肢で決まる（1年・2年・3年）。
TRAINING = "training"
GAME_TRAINING_DAYS_PER_YEAR = 365
GAME_TRAINING_COURSE_YEARS = 3
#: 活動の種類ごとの年数（ボタンの `(N年)` と spec の args の実測。4種）。
GAME_TRAINING_ACTIVITY_YEARS = {"simple": 1, "fundamental": 2,
                                "train_skill": 2, "learn_new_skill": 3}

#: ゲームの1ヵ月（`elapse_days(months * 30)`。GAME.md §2.17 の実測）。
DAYS_PER_MONTH = 30

#: 素のゲームの宿泊期間。3ヵ月を土台に年齢で伸び、上限6ヵ月。
#: 実測は 20代=3・31歳=4 の2点（GAME.md §2.17）。境目は `315_vacation_custom` の
#: 設定の説明と同じ（30代 +1・40代 +2・50代以上 +3）で、そこも実測ではない。
INN_STAY_BASE_MONTHS = 3
INN_STAY_MAX_MONTHS = 6
INN_STAY_AGE_BONUS = ((50, 3), (40, 2), (30, 1))

_ATTR = "_instantale_durations"

#: `{種類: (持ち主, 関数)}` の登録簿（`_kinds`。`combat` / `equipment` と同じ形）。
_by_kind = _kinds.KindRegistry(_ATTR, "durations")
_registry = _by_kind.table


def declare(kind, fn, owner="", write=None):
    """その種類の期間を決める関数を置く。置き換えたら前の持ち主を返す。

    `fn(app)` は答えの辞書か、**「ゲームのままでよい」なら None** を返す
    （None のときはここの既定へ落ちる）。
    """
    return _by_kind.declare(kind, fn, owner, write)


#: `forget(owner)` のときに一緒に呼ぶ片付け。`prices` が自分のぶんを足す。
#: **登録簿を1つに寄せる代わりの口**で、片付けの入口は `forget` の1本に保つ
#: （期間と値段で `forget` を2回呼ばせない）。
_CLEANERS = []


def on_forget(fn):
    """`forget(owner)` で一緒に呼ぶ片付けを足す。`fn(owner, write=None)` は名前の一覧を返す。"""
    if callable(fn) and fn not in _CLEANERS:
        _CLEANERS.append(fn)


def forget(owner, write=None):
    """その持ち主が置いたものを全部外す（MOD を外したとき）。外した種類を返す。

    日数送りの望み（`claim_days`）も、`on_forget` で足された片付けも一緒に外す。
    """
    gone = _by_kind.drop(owner)
    if _claims().pop(str(owner), None) is not None:
        gone.append("days")
    if _quest_travels().pop(str(owner), None) is not None:
        gone.append("quest_travel")
    for cleaner in list(_CLEANERS):
        try:
            gone.extend(cleaner(str(owner)) or [])
        except Exception:
            log_exc("durations: a forget cleaner failed")
    if write and gone:
        write("durations: {!r} no longer decides {}".format(owner, gone))
    return gone


def owners():
    """期間か日数の望みを置いている持ち主の名前。

    ローダの `boot()` が、今回適用されなかった MOD のぶんを `forget` するのに使う
    （登録簿は注入をまたいで残るので、切った MOD の旧い関数に聞き続けないように）。
    """
    names = _by_kind.owners()
    names.update(_claims())
    names.update(_quest_travels())
    return sorted(names)


#: その種類を決めている MOD の名前。誰も置いていなければ `""`（ゲームの式）。
source_of = _by_kind.source_of


def ask(kind, app, write=None, **context):
    """置かれた関数に聞く。無い・None・壊れているときは None（呼ぶ側が既定へ落とす）。

    `context` はそのまま関数へ渡す（街移動の行き先など。種類ごとに決まっている）。
    """
    entry = _registry().get(str(kind))
    if not entry:
        return None
    owner, fn = entry
    try:
        answer = fn(app, **context)
    except Exception as exc:
        if write:
            write("WARN durations: {!r} from {!r} raised {}: {}; using the game's "
                  "own rule".format(kind, owner, type(exc).__name__, exc))
        return None
    if answer is None:
        return None
    if not isinstance(answer, dict):
        if write:
            write("WARN durations: {!r} from {!r} returned {!r}, not a dict; using "
                  "the game's own rule".format(kind, owner, type(answer).__name__))
        return None
    return answer


# --------------------------------------------------------------------------
# 宿屋の宿泊1回
# --------------------------------------------------------------------------
def age_of(app):
    """プレイヤーの年齢。読めなければ None。"""
    value = getattr(getattr(app, "player", None), "age", None)
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def game_inn_stay(app):
    """素のゲームの宿泊期間。変える MOD が無いときの答え。"""
    months = INN_STAY_BASE_MONTHS
    age = age_of(app)
    if age is not None:
        for floor, bonus in INN_STAY_AGE_BONUS:
            if age >= floor:
                months += bonus
                break
    months = max(1, min(months, INN_STAY_MAX_MONTHS))
    return {"months": months, "days": None, "length": "{}ヵ月".format(months),
            "source": ""}


def inn_stay(app, write=None):
    """宿屋の宿泊1回の長さ。**必ず辞書を返す**。

    変える MOD が置いていればその答え（`source` にその名前）、
    無ければゲームの式（`source` は `""`）。
    `months` は 1 以上の int に、`days` は 1 以上の int か None に均す。
    """
    answer = ask(INN_STAY, app, write=write)
    if answer is None:
        return game_inn_stay(app)
    try:
        months = max(1, int(answer.get("months")))
    except (TypeError, ValueError):
        if write:
            write("WARN durations: inn_stay from {!r} has no usable months ({!r}); "
                  "using the game's own rule".format(source_of(INN_STAY), answer))
        return game_inn_stay(app)
    days = answer.get("days")
    try:
        days = max(1, int(days)) if days is not None else None
    except (TypeError, ValueError):
        days = None
    return {"months": months, "days": days,
            "length": str(answer.get("length") or "{}ヵ月".format(months)),
            "source": source_of(INN_STAY)}


def inn_stay_days(app, write=None):
    """宿屋の宿泊1回で進む日数（`days` が無ければ `months * 30`）。"""
    plan = inn_stay(app, write=write)
    return plan["days"] if plan["days"] else plan["months"] * DAYS_PER_MONTH


def quest_deadline_days(app, write=None):
    """MOD が出す依頼を取り下げるまでの日数。宿泊1回に、その3分の1（7〜30日）の余裕を足した日数。

    日数を決め打ちにすると、宿泊の期間によっては1回泊まるだけで依頼が消える。
    期間は年齢や設定で変わるので、依頼を作ったときの値を控えておく。
    """
    stay = inn_stay_days(app, write=write)
    return stay + min(30, max(7, stay // 3))


# --------------------------------------------------------------------------
# 街から街への移動
# --------------------------------------------------------------------------
def game_area_move():
    """素のゲームの街移動。変える MOD が無いときの答え。"""
    return {"walk_days": GAME_WALK_DAYS, "coach_days": GAME_COACH_DAYS,
            "coach_fare": GAME_COACH_FARE, "source": ""}


def _positive(value, fallback):
    try:
        value = int(value)
    except (TypeError, ValueError):
        return fallback
    return value if value >= 1 else fallback


def area_move(app, target_area_id=None, write=None):
    """街移動の日数と運賃。**必ず辞書を返す**。

    変える MOD が置いていればその答え（`source` にその名前）、無ければ素の値。
    行き先（`target_area_id`）は置いた関数へ渡る（距離補正で変わるため）。
    項目が欠けている・読めないものは素の値で埋める。
    """
    answer = ask(AREA_MOVE, app, write=write, target_area_id=target_area_id)
    base = game_area_move()
    if answer is None:
        return base
    return {"walk_days": _positive(answer.get("walk_days"), base["walk_days"]),
            "coach_days": _positive(answer.get("coach_days"), base["coach_days"]),
            "coach_fare": _positive(answer.get("coach_fare"), base["coach_fare"]),
            "source": source_of(AREA_MOVE)}


# --------------------------------------------------------------------------
# 施設での訓練
# --------------------------------------------------------------------------
def game_training():
    """素のゲームの訓練。変える MOD が無いときの答え。"""
    return {"days_per_year": GAME_TRAINING_DAYS_PER_YEAR,
            "course_years": GAME_TRAINING_COURSE_YEARS,
            "activity_years": dict(GAME_TRAINING_ACTIVITY_YEARS), "source": ""}


def training(app, write=None):
    """訓練の暦。**必ず辞書を返す**。

    `days_per_year` は1年で進む日数、`course_years` は開始時の残り年数、
    `activity_years` は活動の種類ごとの年数（置く側が一部だけ返せば、残りは素の値で埋める）。
    """
    answer = ask(TRAINING, app, write=write)
    base = game_training()
    if answer is None:
        return base
    years = dict(base["activity_years"])
    given = answer.get("activity_years")
    if isinstance(given, dict):
        for key, value in given.items():
            years[str(key)] = _positive(value, years.get(str(key), 1))
    return {"days_per_year": _positive(answer.get("days_per_year"),
                                       base["days_per_year"]),
            "course_years": _positive(answer.get("course_years"), base["course_years"]),
            "activity_years": years, "source": source_of(TRAINING)}


def training_days(app, activity, write=None):
    """その活動1段で進む日数（年数 × 1年の日数）。知らない種類は 1年ぶん。"""
    plan = training(app, write=write)
    years = plan["activity_years"].get(str(activity), 1)
    return years * plan["days_per_year"]


# --------------------------------------------------------------------------
# 片付けるとそのまま移動する依頼
# --------------------------------------------------------------------------
# 道中の依頼（`307_` / `325_`）は、片付けた後で別の土地へ移動し、そこで日数が進む。
# 依頼の後に日数を進める MOD は、そういう依頼に日数を重ねないよう、ここに聞く。
_QUEST_TRAVEL_ATTR = "_instantale_durations_quest_travels"


def _quest_travels():
    """`{持ち主: fn}`。`sys` に置いて注入し直しをまたぐ。

    `_kinds.OwnerRegistry` にしないのは、鍵が `str(owner)` で None の持ち主が `"None"` になるため
    （あちらは `str(owner or "")`）。
    """
    return state.process_store(_QUEST_TRAVEL_ATTR, {})


def declare_quest_travel(owner, fn):
    """片付けると移動する依頼かを答える関数を置く。同じ持ち主の登録は差し替える。

    `fn(app, quest_id)` は真偽を返す。依頼が片付く前（`QuestEndManager.execute` の前）に呼ばれる。
    `quest_id` は読めなければ None。
    """
    if not callable(fn):
        raise TypeError("declare_quest_travel() needs a callable, got {!r}".format(type(fn)))
    _quest_travels()[str(owner)] = fn


def quest_travels(app, quest_id, write=None):
    """この依頼を片付けると移動するか。誰も置いていなければ False。例外は握って WARN を残す。"""
    for owner, fn in list(_quest_travels().items()):
        try:
            if fn(app, quest_id):
                return True
        except Exception as exc:
            if write:
                write("WARN durations: the quest travel check of {!r} raised {}: {}".format(
                    owner, type(exc).__name__, exc))
    return False


# --------------------------------------------------------------------------
# 日数送り（`elapse_days`）の関所
# --------------------------------------------------------------------------
# 期間の**値**は上の窓口で決まるが、それをゲームへ当てる（`elapse_days` に渡る
# 日数を差し替える）のもローダの仕事にする。
#
#     当てる側   durations.install(ctx, write)          関所を立てる（何本が呼んでも1つ）
#                durations.claim_days(owner, wish, note=…, write=…)
#
# 以前は当てる側も MOD ごとに `elapse_days` を包んでいた（307 / 314 / 315 / 325）。
# 層が重なると、内側の MOD には**外側が既に差し替えた後の数**が来る。
# 見分ける手段が「素の値（90 / 14）と同じかどうか」しか無いので、
# `314_` は相手（`307_`）の名前と挙動を知っている必要があった。
# 包みを1枚にすると、誰が何を望んだかを1か所が全部知っているので推測が要らない。
#
# 決め方（`resolve_days`）:
#
# | 望んだ MOD | 通る値 |
# |---|---|
# | 1本 | その値（増やす方向も通る。距離補正で 90 → 270） |
# | 複数 | **いちばん早く始まった事情**が決め、残りは**頭打ちだけ**掛ける |
#
# 「早く始まったほうが決める」のは、**その日数送りを起こしたのがそちら**だから。
# `307_` の道の到着は `307_` が起こした移動で、そこに後から重なる `314_`
# （街移動一般の設定）は「それ以上には延ばさない」だけを言う立場にある。
# 各 MOD は自分の事情が始まった時刻を `since`（`time.time()`）で返す。
#: ゲームの暦を進める唯一の口（GAME.md §2.16）。ここを包むのはローダだけ。
DAYS_TARGET = "__main__:InstantaleApp.elapse_days"

_CLAIMS_ATTR = "_instantale_durations_claims"
_GATE_ATTR = "_instantale_durations_gate"

#: 日数が進んだ前後の処理（`on_days`）。包みは日数の関所と同じ1枚で、登録簿だけ別に持つ。
DAYS = "days"
DAYS_HOOKS = gates.Gate("durations.days", DAYS_TARGET, "_instantale_durations_days_hooks")
gates.track_install_attr(_GATE_ATTR)


def on_days(owner, ctx, before=None, after=None, always=False, write=None):
    """日数が進む前後の処理を登録し、関所を立てる。`apply()` の中で呼ぶ。同じ持ち主の登録は差し替える。

    `fn(call)` に渡る `call`（`gates.Call`）の属性:

    | 属性 | |
    |---|---|
    | `call.app` / `call.obj` | app |
    | `call.days` | ゲームが渡した日数（素の値。徒歩 90 など） |
    | `call.granted` | 関所が決めて `orig` へ渡した日数（`claim_days` の望みが無ければ `days` のまま） |
    | `call.day_before` / `call.day_after` | 前後の暦（`ui.game_day`）。読めなければ None |
    | `call.moved` | 暦が実際に進んだ日数（前後の差。暦が読めなければ `granted`。0 以上） |

    `before` は日数を決める前（`claim_days` の望みより先）に、`after` は `orig` が返った後に来る。
    前後の処理は日数を変えない（変えるなら `claim_days`）。
    """
    DAYS_HOOKS.on(owner, ctx, before=before, after=after, always=always, write=write)
    return install(ctx, write)


def off_days(owner):
    """日数の前後の処理の登録を下げる。"""
    return DAYS_HOOKS.withdraw(owner)


def _game_day(app):
    try:
        from . import ui
        return ui.game_day(app)
    except Exception:
        return None


def _measure(call):
    """`orig` の後の暦と、進んだ日数を `call` に書く。"""
    call.day_after = _game_day(call.app)
    before, after = call.day_before, call.day_after
    if before is not None and after is not None:
        try:
            call.moved = max(0, int(after) - int(before))
            return
        except (TypeError, ValueError):
            pass
    granted = call.granted
    call.moved = max(0, int(granted)) if frames.is_number(granted) else 0


def _claims():
    """`{持ち主: {"wish", "note", "write", "seq"}}`。`sys` に置いて注入し直しをまたぐ。"""
    return state.process_store(_CLAIMS_ATTR, {})


def claim_days(owner, wish, note=None, write=None):
    """日数送りに手を入れる MOD を登録する。同じ持ち主の登録は差し替わる。

    `wish(app, days)` はその1回に望む日数。**関心が無ければ None**
    （窓の外・設定が素のまま）。自分の事情がいつ始まったかを言うなら
    `{"days": int, "since": time.time() の値}` を返す。
    `since` を言わない望みは最後尾に回る（＝決める側にならない）。

    `note(app, days, granted)` は決まった後に必ず呼ばれる。
    **自分が決めた回も、他所が決めた回も来る**ので、
    予算の積み上げ（`spent`）はここで行う。`orig` の前に呼ばれる。

    `write` はその MOD のログ。決まった1行はここへ出る。
    """
    if not callable(wish):
        raise TypeError("claim_days() needs a callable, got {!r}".format(type(wish)))
    claims = _claims()
    previous = claims.get(str(owner))
    claims[str(owner)] = {
        "wish": wish, "note": note, "write": write,
        # 登録順。`since` を言わない望みどうしの順序をこれで決める。
        "seq": previous["seq"] if previous else len(claims),
    }
    return previous is not None


def _warn(entry, write, message):
    """その MOD のログへ。無ければ関所のログへ。どちらも無ければ黙る。"""
    for target in (entry.get("write") if isinstance(entry, dict) else None, write):
        if callable(target):
            target("WARN " + message)
            return


def _since_of(value):
    """`since` を float に。読めなければ None（＝最後尾）。"""
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _wishes_for(app, days, write):
    """その1回に望みを出した MOD を、**早く始まった順**に並べて返す。"""
    found = []
    claims = _claims()
    for owner in sorted(claims, key=lambda name: claims[name].get("seq", 0)):
        entry = claims.get(owner)
        if entry is None:
            continue
        try:
            answer = entry["wish"](app, days)
        except Exception as exc:
            _warn(entry, write, "durations: the day wish from {!r} raised {}: {}; "
                               "ignored for this call".format(
                                   owner, type(exc).__name__, exc))
            continue
        if answer is None:
            continue
        if isinstance(answer, dict):
            value, since = answer.get("days"), _since_of(answer.get("since"))
        else:
            value, since = answer, None
        if isinstance(value, bool):
            value = None
        try:
            value = max(0, int(value))
        except (TypeError, ValueError):
            _warn(entry, write, "durations: the day wish from {!r} is {!r}, not a "
                               "number; ignored for this call".format(owner, value))
            continue
        found.append({"owner": owner, "days": value, "since": since, "entry": entry})
    # `since` を言わない望みは最後尾。言ったものどうしは早い順。
    # 同時刻なら登録順（`sorted` は安定なので、上の並びがそのまま残る）。
    found.sort(key=lambda w: (w["since"] is None, w["since"] or 0.0))
    return found


def resolve_days(app, days, write=None):
    """その1回に渡す日数を決めて返す。望みが無ければ `days` のまま。

    決めた後、望みを出した全員の `note` を呼ぶ（`orig` はこの後で呼ばれる）。
    """
    wishes = _wishes_for(app, days, write)
    if not wishes:
        return days
    decider = wishes[0]
    granted = decider["days"]
    parts = ["{} decided {}".format(decider["owner"], decider["days"])]
    for other in wishes[1:]:
        if other["days"] < granted:
            granted = other["days"]
            parts.append("{} capped to {}".format(other["owner"], other["days"]))
        else:
            parts.append("{} wanted {}".format(other["owner"], other["days"]))
    granted = max(0, int(granted))
    if granted != days or len(wishes) > 1:
        line = "days: {} -> {} ({})".format(days, granted, "; ".join(parts))
        told = []
        for wish in wishes:
            target = wish["entry"].get("write")
            if callable(target) and not any(target is seen for seen in told):
                told.append(target)
                target(line)
        if not told and callable(write):
            write(line)
    for wish in wishes:
        fn = wish["entry"].get("note")
        if not callable(fn):
            continue
        try:
            fn(app, days, granted)
        except Exception as exc:
            _warn(wish["entry"], write,
                  "durations: the day note of {!r} raised {}: {}".format(
                      wish["owner"], type(exc).__name__, exc))
    return granted


def gate():
    """関所の状態。`{"generation", "targets"}` か、立っていなければ None。"""
    done = getattr(sys, _GATE_ATTR, None)
    return done if isinstance(done, dict) else None


def days_wording(days):
    """ゲームの文の書き方に合わせた日数。30日の倍数は「Nヵ月」、ほかは「N日間」。"""
    return "{}ヵ月".format(days // 30) if days % 30 == 0 else "{}日間".format(days)


def _wording_key(days):
    """日数の言い方を訳の表で引く原文（30日の倍数は「Nヵ月」、ほかは「N日」）。"""
    return "{}ヵ月".format(days // 30) if days % 30 == 0 else "{}日".format(days)


def _translated_record(content, days, lang):
    """言語 `lang` の旅の記録の文を、日数 `days` の言い方に書き替えた文。旅の記録でない・書き替えられないなら None。

    `content` が日本語の原文の形なら、先にゲームの訳の表でその言語の文にしてから書き替える
    （日数を書き替えた日本語の文はゲームの訳の表に当たらず、日本語のまま画面に出るため）。
    ゲームは記録の末尾に改行を付けて書くので、改行を除いた本文で見分け、直した文に付け戻す
    （前の版は改行ごと `fullmatch` に掛けて外れ、英語の世界の記録を1件も直していなかった。VERIFICATION.md §3.152）。
    """
    body = content.rstrip("\r\n")
    tail = content[len(body):]
    for pattern, phrase in TRAVEL_RECORD_FORMS:
        regexes = i18n.game_patterns(pattern)
        if regexes[0].fullmatch(body):
            text = i18n.game_translations(body).get(lang)
        elif any(regex.fullmatch(body) for regex in regexes[1:]):
            text = body
        else:
            continue
        old = i18n.game_translations(phrase).get(lang)
        new = i18n.game_translations(_wording_key(days)).get(lang)
        if not text or not old or not new:
            return None
        place = re.compile(r"(?<!\d)" + re.escape(old) + r"(?!\d)")
        changed, count = place.subn(lambda _m: new, text, count=1)
        return changed + tail if count else None
    return None


def correct_travel_records(app, write=None):
    """主人公と仲間の新しい旅の記録の文を、記録の日数の範囲に合わせる。直した件数を返す。

    日本語表示でない世界では、その言語の記録の文（`TRAVEL_RECORD_FORMS` のゲームの訳）も直す。
    """
    party = getattr(app, "party", None)
    members = list(party.values()) if isinstance(party, dict) else []
    player = getattr(app, "player", None)
    if player is not None and not any(member is player for member in members):
        members.append(player)
    lang = i18n.locale()
    fixed = 0
    for member in members:
        logs = getattr(member, "life_log", None)
        if not isinstance(logs, list):
            continue
        for entry in logs[-TRAVEL_RECORD_LOOK_BACK:]:
            content = entry.get("content") if isinstance(entry, dict) else None
            if not isinstance(content, str):
                continue
            japanese = TRAVEL_RECORD_MARK in content
            if not japanese and lang == i18n.SOURCE_LANG:
                continue
            start, end = entry.get("day_start"), entry.get("day_end")
            if not isinstance(start, int) or not isinstance(end, int) or end <= start:
                continue
            wording = days_wording(end - start)
            changed = content
            if japanese:
                changed = TRAVEL_RECORD_DAYS.sub(lambda m: wording + m.group(2), content)
            if lang != i18n.SOURCE_LANG and (changed != content or not japanese):
                translated = _translated_record(content, end - start, lang)
                if translated is not None:
                    changed = translated
                    wording = i18n.game_translations(_wording_key(end - start)).get(lang) or wording
            if changed != content:
                entry["content"] = changed
                fixed += 1
    if fixed and write:
        write("durations: {} travel record(s) now say {}".format(fixed, wording))
    return fixed


def install(ctx, write=None):
    """日数送りの関所を立てる。包んだ対象の名前を返す。

    日数に手を入れる MOD が `apply()` の中で呼ぶ。
    何本の MOD が呼んでも、1つの世代につき関所は1つ
    （`modfacility.install` と同じ形。TECH.md §5.8）。

    > 立てるのは「最初に呼んだ MOD の適用の時点」なので、
    > 計測（200番台）はこれより後＝外側に来る。
    > 生の日数が録れる性質は変わらない（`217_` / `218_` / `231_`）。
    """
    generation = getattr(ctx, "generation", None)
    done = gate()
    if done is not None and done.get("generation") == generation:
        return list(done.get("targets") or [])

    def elapse_days(orig, self, days, *args, **kwargs):
        """望みが出ていればその日数で、無ければ渡された日数のまま `orig` を呼ぶ。

        渡す数を差し替えるだけで、暦の進め方も日次処理もゲームのまま
        （`orig` は必ず呼ぶ。呼ばずに戻ると日数以外の後始末まで落とす）。
        0 以下の回は誰にも聞かない（ゲームが 0 を渡した回に日数を作らない）。
        前後の処理（`on_days`）は、日数を決める前と `orig` の後に呼ぶ。
        """
        hooked = bool(DAYS_HOOKS.entries())
        call = gates.Call(DAYS, self, (days,) + args, kwargs, app=self, days=days,
                          granted=days, day_before=_game_day(self) if hooked else None,
                          day_after=None, moved=0)

        def invoke():
            granted = days
            try:
                if _claims() and frames.is_number(days) and int(days) > 0:
                    granted = resolve_days(self, int(days), write=write)
            except Exception:
                log_exc("durations: cannot decide the days")
                granted = days
            call.granted = granted
            result = orig(self, granted, *args, **kwargs)
            if hooked:
                _measure(call)
            return result

        return DAYS_HOOKS.run(call, invoke)

    ctx.wrap(DAYS_TARGET, required=False)(elapse_days)
    setattr(sys, _GATE_ATTR, {"generation": generation, "targets": [DAYS_TARGET]})

    def travel_records(call):
        correct_travel_records(call.app, write)

    arrivals.on(TRAVEL_RECORD_OWNER, ctx, (arrivals.AREA,), after=travel_records, write=write)
    global _gate_written
    if write and _gate_written != DAYS_TARGET:
        _gate_written = DAYS_TARGET
        write("durations: the day gate was declared on {}".format(DAYS_TARGET))
    return [DAYS_TARGET]
