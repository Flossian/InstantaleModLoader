# -*- coding: utf-8 -*-
"""`instantale_modloader.durations`（ゲームの期間の窓口）。

置く側と読む側が互いの名前を知らずに繋がること、
誰も置いていなければゲームの式が答えになること、
壊れた答えはゲームの式へ落ちることを見る。
日数送りの関所（`claim_days` / `resolve_days` / `install`）は、
望みが複数あるときの決め方と、包みが1世代に1枚であることを見る。
"""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir, os.pardir, "runtime"))

from instantale_modloader import durations  # noqa: E402


def app_aged(age):
    return types.SimpleNamespace(player=types.SimpleNamespace(age=age))


def check(label, cond, detail=""):
    print("  {} {}{}".format("ok  " if cond else "FAIL", label,
                             " -- {}".format(detail) if (detail and not cond) else ""))
    return bool(cond)


def main():
    ok = True
    logged = []
    write = logged.append
    if hasattr(sys, durations._ATTR):
        delattr(sys, durations._ATTR)

    print("誰も置いていない: ゲームの式")
    for age, months in ((None, 3), (20, 3), (29, 3), (30, 4), (31, 4), (40, 5),
                        (49, 5), (50, 6), (80, 6)):
        plan = durations.inn_stay(app_aged(age))
        ok &= check("{}歳 -> {}ヵ月".format(age, months),
                    plan["months"] == months and plan["days"] is None
                    and plan["source"] == "", plan)
    ok &= check("年齢が文字列でも読む", durations.inn_stay(app_aged("45"))["months"] == 5)
    ok &= check("日数は月数×30", durations.inn_stay_days(app_aged(31)) == 120)
    ok &= check("決めている MOD は無い", durations.source_of(durations.INN_STAY) == "")

    print("置く: 変える MOD の答えが勝つ")
    before = durations.declare(
        durations.INN_STAY,
        lambda app: {"months": 1, "days": 7, "length": "1週間"},
        owner="315_vacation_custom", write=write)
    ok &= check("前の持ち主は居なかった", before is None)
    plan = durations.inn_stay(app_aged(31))
    ok &= check("月数1・日数7", plan["months"] == 1 and plan["days"] == 7, plan)
    ok &= check("出どころが分かる", plan["source"] == "315_vacation_custom", plan)
    ok &= check("日数は縮んだほう", durations.inn_stay_days(app_aged(31)) == 7)
    ok &= check("依頼の期限の余裕は、少なくとも7日", durations.quest_deadline_days(app_aged(31)) == 14)
    for days, limit in ((21, 28), (30, 40), (60, 80), (90, 120), (180, 210)):
        durations.declare(durations.INN_STAY, lambda app, days=days: {"months": 1, "days": days, "length": ""},
                          owner="315_vacation_custom")
        ok &= check("宿泊{}日なら、依頼の期限は{}日".format(days, limit),
                    durations.quest_deadline_days(app_aged(31)) == limit)

    print("置く側が None を返す: 「ゲームのまま」")
    durations.declare(durations.INN_STAY, lambda app: None, owner="315_vacation_custom")
    plan = durations.inn_stay(app_aged(31))
    ok &= check("ゲームの式へ落ちる", plan["months"] == 4 and plan["source"] == "", plan)

    print("壊れた答え: ゲームの式へ落ちて WARN")
    logged[:] = []
    durations.declare(durations.INN_STAY, lambda app: "1週間", owner="x")
    ok &= check("辞書でなければ落ちる", durations.inn_stay(app_aged(31), write=write)["months"] == 4)
    ok &= check("WARN が出る", any("not a dict" in line for line in logged), logged)
    logged[:] = []
    INN = durations.INN_STAY
    durations.declare(INN, lambda app: {"months": "many"}, owner="x")
    ok &= check("月数が読めなければ落ちる",
                durations.inn_stay(app_aged(31), write=write)["months"] == 4)
    ok &= check("WARN が出る", any("no usable months" in line for line in logged), logged)
    logged[:] = []

    def boom(app):
        raise RuntimeError("boom")

    durations.declare(INN, boom, owner="x")
    ok &= check("例外でも落ちる", durations.inn_stay(app_aged(31), write=write)["months"] == 4)
    ok &= check("例外は WARN に残る", any("raised RuntimeError" in line for line in logged),
                logged)

    print("置き換え: 後から置いたほうが勝ち、ログに残る")
    logged[:] = []
    before = durations.declare(INN, lambda app: {"months": 2}, owner="y", write=write)
    ok &= check("前の持ち主が返る", before == "x")
    ok &= check("置き換えがログに残る", any("now decided by 'y'" in line for line in logged),
                logged)
    ok &= check("月数だけでも均される",
                durations.inn_stay(app_aged(31)) == {"months": 2, "days": None,
                                                     "length": "2ヵ月", "source": "y"})

    print("外す: MOD を外したら置いたものも消える")
    gone = durations.forget("y", write=write)
    ok &= check("外した種類が返る", gone == [INN])
    ok &= check("ゲームの式に戻る", durations.inn_stay(app_aged(31))["source"] == "")
    try:
        durations.declare(INN, "no")
        ok &= check("関数でないものは置けない", False)
    except TypeError:
        ok &= check("関数でないものは置けない", True)

    print("注入し直しをまたぐ: 置き場は sys にある")
    durations.declare(INN, lambda app: {"months": 1, "days": 14}, owner="z")
    ok &= check("sys に残る", isinstance(getattr(sys, durations._ATTR, None), dict))
    durations.forget("z")

    print("街移動: 誰も置いていなければ実測の素の値")
    move = durations.area_move(app_aged(31))
    ok &= check("徒歩90・馬車14・運賃1000",
                move == {"walk_days": 90, "coach_days": 14, "coach_fare": 1000,
                         "source": ""}, move)

    print("街移動: 置いた関数に行き先が渡る")
    seen = []

    def by_distance(app, target_area_id=None):
        seen.append(target_area_id)
        far = str(target_area_id) == "9"
        return {"walk_days": 120 if far else 30, "coach_days": 21 if far else 7,
                "coach_fare": 1500 if far else 500}

    durations.declare(durations.AREA_MOVE, by_distance, owner="314_area_move_custom")
    near = durations.area_move(app_aged(31), target_area_id="2")
    far = durations.area_move(app_aged(31), target_area_id="9")
    ok &= check("行き先が関数へ届く", seen == ["2", "9"], seen)
    ok &= check("近い街の答え", (near["walk_days"], near["coach_days"], near["coach_fare"])
                == (30, 7, 500), near)
    ok &= check("遠い街の答え", (far["walk_days"], far["coach_days"], far["coach_fare"])
                == (120, 21, 1500), far)
    ok &= check("出どころが分かる", far["source"] == "314_area_move_custom")

    print("街移動: 欠けた項目は素の値で埋まる")
    durations.declare(durations.AREA_MOVE, lambda app, target_area_id=None:
                      {"walk_days": 45, "coach_days": "soon", "coach_fare": 0},
                      owner="x")
    move = durations.area_move(app_aged(31))
    ok &= check("読めない・0以下は素の値", move["coach_days"] == 14 and move["coach_fare"] == 1000
                and move["walk_days"] == 45, move)
    durations.forget("x")
    ok &= check("外せば素の値に戻る", durations.area_move(app_aged(31))["source"] == "")

    print("訓練: 誰も置いていなければ実測の素の値")
    plan = durations.training(app_aged(20))
    ok &= check("1年は365日", plan["days_per_year"] == 365, plan)
    ok &= check("開始時は3年", plan["course_years"] == 3, plan)
    ok &= check("活動の年数は 1/2/2/3",
                plan["activity_years"] == {"simple": 1, "fundamental": 2,
                                           "train_skill": 2, "learn_new_skill": 3}, plan)
    ok &= check("3年の活動は1095日（実測の elapse_days(1095)）",
                durations.training_days(app_aged(20), "learn_new_skill") == 1095)
    ok &= check("知らない種類は1年ぶん", durations.training_days(app_aged(20), "?") == 365)

    print("訓練: 置いた答えは一部でもよく、残りは素の値で埋まる")
    durations.declare(durations.TRAINING,
                      lambda app: {"days_per_year": 30, "activity_years": {"simple": 2}},
                      owner="x")
    plan = durations.training(app_aged(20))
    ok &= check("1年が30日に", plan["days_per_year"] == 30, plan)
    ok &= check("simple だけ2年、他は素の値",
                plan["activity_years"]["simple"] == 2
                and plan["activity_years"]["learn_new_skill"] == 3, plan)
    ok &= check("段の日数も追う", durations.training_days(app_aged(20), "simple") == 60)
    ok &= check("開始時の年数は置かなければ素の値", plan["course_years"] == 3, plan)
    durations.forget("x")
    ok &= check("外せば戻る", durations.training(app_aged(20))["source"] == "")

    print("日数送りの関所: 誰も望まなければ素通し")
    for attr in (durations._CLAIMS_ATTR, durations._GATE_ATTR):
        if hasattr(sys, attr):
            delattr(sys, attr)
    app = app_aged(31)
    ok &= check("望みが無ければそのまま", durations.resolve_days(app, 90) == 90)

    print("日数送りの関所: 1本だけなら、その値（増やす方向も通る）")
    logged[:] = []
    notes = []
    durations.claim_days("314_area_move_custom",
                         lambda app, days: {"days": 270, "since": 100.0},
                         note=lambda app, days, granted: notes.append(("314", days, granted)),
                         write=write)
    ok &= check("増やす方向も通る（距離補正）", durations.resolve_days(app, 90) == 270)
    ok &= check("note に実際の日数が来る", notes == [("314", 90, 270)], notes)
    ok &= check("決めた MOD がログに出る",
                any("decided 270" in line and "314_area_move_custom" in line
                    for line in logged), logged)

    print("日数送りの関所: 2本なら、先に始まった事情が決める")
    logged[:] = []
    notes[:] = []
    durations.claim_days("307_area_move_dungeon",
                         lambda app, days: {"days": 14, "since": 50.0},
                         note=lambda app, days, granted: notes.append(("307", days, granted)),
                         write=write)
    ok &= check("先に始まった 307 の 14 が通る", durations.resolve_days(app, 90) == 14)
    ok &= check("負けたほうにも実際の日数が来る",
                sorted(notes) == [("307", 90, 14), ("314", 90, 14)], notes)
    ok &= check("誰が決めて誰が望んだかログに出る",
                any("307_area_move_dungeon decided 14" in line
                    and "314_area_move_custom wanted 270" in line for line in logged),
                logged)

    print("日数送りの関所: 決める側でなくても、短くする側には回れる")
    logged[:] = []
    durations.claim_days("314_area_move_custom",
                         lambda app, days: {"days": 7, "since": 100.0}, write=write)
    ok &= check("頭打ちは通る（14 -> 7）", durations.resolve_days(app, 90) == 7)
    ok &= check("切り詰めた MOD がログに出る",
                any("capped to 7" in line for line in logged), logged)

    print("日数送りの関所: since を言わない望みは決める側にならない")
    durations.forget("307_area_move_dungeon")
    durations.forget("314_area_move_custom")
    durations.claim_days("a", lambda app, days: 5)            # since 無し
    durations.claim_days("b", lambda app, days: {"days": 40, "since": 1.0})
    ok &= check("since を言った b が決め、a が頭打ち", durations.resolve_days(app, 90) == 5)
    durations.forget("b")
    ok &= check("1本だけになれば、その値", durations.resolve_days(app, 90) == 5)
    durations.forget("a")

    print("日数送りの関所: 壊れた望みは無視して WARN")
    logged[:] = []

    def bad_wish(app, days):
        raise RuntimeError("boom")

    durations.claim_days("x", bad_wish, write=write)
    durations.claim_days("y", lambda app, days: {"days": 3, "since": 1.0}, write=write)
    ok &= check("壊れていないほうで決まる", durations.resolve_days(app, 90) == 3)
    ok &= check("例外は WARN に残る",
                any("raised RuntimeError" in line and "WARN" in line for line in logged),
                logged)
    logged[:] = []
    durations.claim_days("x", lambda app, days: {"days": "すぐ"}, write=write)
    ok &= check("数でない望みも無視", durations.resolve_days(app, 90) == 3)
    ok &= check("数でない望みは WARN",
                any("not a number" in line for line in logged), logged)
    durations.forget("x")
    durations.forget("y")

    print("日数送りの関所: 外した MOD の望みは残らない")
    durations.claim_days("z", lambda app, days: {"days": 1, "since": 1.0})
    ok &= check("外すと望みも消える", durations.forget("z") == ["days"]
                and durations.resolve_days(app, 90) == 90)

    print("日数送りの関所: 包むのは1世代に1枚")
    calls = []

    class FakeCtx(object):
        """`ctx.wrap` だけを持つ偽物。世代は本物と同じく apply() ごとに変わる。"""

        def __init__(self, generation):
            self.generation = generation
            self.wrapped = {}

        def wrap(self, target, required=False, safe=False):
            def deco(fn):
                calls.append(target)
                self.wrapped[target] = fn
                return fn
            return deco

    for attr in (durations._CLAIMS_ATTR, durations._GATE_ATTR):
        if hasattr(sys, attr):
            delattr(sys, attr)
    first = FakeCtx(1)
    targets = durations.install(first, write)
    second = FakeCtx(1)
    durations.install(second, write)
    days_calls = [target for target in calls if target == durations.DAYS_TARGET]
    ok &= check("同じ世代では2枚目を包まない", days_calls == [durations.DAYS_TARGET], calls)
    ok &= check("包んだ対象を返す", targets == [durations.DAYS_TARGET], targets)
    third = FakeCtx(2)
    durations.install(third, write)
    ok &= check("世代が変われば包み直す", calls.count(durations.DAYS_TARGET) == 2, calls)

    print("日数送りの関所: 包みは orig を必ず呼ぶ")
    passed = []

    def orig(self, days, *args, **kwargs):
        passed.append(days)
        return "done"

    gate = third.wrapped[durations.DAYS_TARGET]
    durations.claim_days("q", lambda app, days: {"days": 5, "since": 1.0})
    ok &= check("関所が日数を差し替える", gate(orig, app, 90) == "done" and passed == [5],
                passed)
    passed[:] = []
    ok &= check("0 以下は誰にも聞かない", gate(orig, app, 0) == "done" and passed == [0],
                passed)
    passed[:] = []
    ok &= check("日数でないものはそのまま通す",
                gate(orig, app, None) == "done" and passed == [None], passed)
    durations.forget("q")
    passed[:] = []
    ok &= check("望みが無ければ渡された日数のまま",
                gate(orig, app, 90) == "done" and passed == [90], passed)

    print("片付けると移動する依頼")
    ok &= check("誰も置いていなければ移動しない", durations.quest_travels(app, "1") is False)
    durations.declare_quest_travel("road_a", lambda _app, quest_id: quest_id == "1")
    durations.declare_quest_travel("road_b", lambda _app, quest_id: quest_id == "2")
    ok &= check("どれか1つが答えれば移動する",
                durations.quest_travels(app, "1") and durations.quest_travels(app, "2"))
    ok &= check("どれも答えなければ移動しない", durations.quest_travels(app, "3") is False)
    ok &= check("持ち主の一覧に載る", "road_a" in durations.owners(), durations.owners())

    def broken(_app, _quest_id):
        raise RuntimeError("x")

    travel_log = []
    durations.declare_quest_travel("road_c", broken)
    ok &= check("壊れた答えは飛ばす",
                durations.quest_travels(app, "3", write=travel_log.append) is False)
    ok &= check("壊れた答えは WARN に残す", any("WARN" in row for row in travel_log), travel_log)
    for name in ("road_a", "road_b", "road_c"):
        ok &= check("{} を外せる".format(name), "quest_travel" in durations.forget(name))
    ok &= check("外すと答えない", durations.quest_travels(app, "1") is False)

    print("旅の記録: 文の日数を記録の範囲に合わせる")

    def record(text, start, end):
        return {"day_start": start, "day_end": end, "summarized_count": 0, "content": text}

    walk = "<旅の記録>['主人公', '仲間']は徒歩で、3ヵ月の時間をかけて「甲」から「乙」へと移動した。"
    coach = "<旅の記録>主人公は馬車を利用し、14日間の時間をかけて「甲」から「乙」へと移動した。"
    hero = types.SimpleNamespace(life_log=[
        record("〈生活の記憶〉昔の旅", 0, 30),
        record(walk, 786, 800),
    ])
    friend = types.SimpleNamespace(life_log=[record(walk, 786, 846)])
    traveller = types.SimpleNamespace(player=hero, party={"player": hero, "95": friend})
    note = []
    ok &= check("直した件数を返す", durations.correct_travel_records(traveller, note.append) == 2)
    ok &= check("徒歩の 14 日は 14日間", "徒歩で、14日間の時間をかけて" in hero.life_log[-1]["content"],
                hero.life_log[-1])
    ok &= check("30 日の倍数はヵ月で書く", "徒歩で、2ヵ月の時間をかけて" in friend.life_log[-1]["content"],
                friend.life_log[-1])
    ok &= check("旅の記録でない文は触らない", hero.life_log[0]["content"] == "〈生活の記憶〉昔の旅")
    ok &= check("直したことを記録する", len(note) == 1 and "travel record" in note[0], note)
    plain = types.SimpleNamespace(life_log=[record(walk, 0, 90), record(coach, 100, 114)])
    plain_app = types.SimpleNamespace(player=plain, party={"player": plain})
    ok &= check("文と範囲が合っていれば何もしない", durations.correct_travel_records(plain_app) == 0)
    short = types.SimpleNamespace(life_log=[record(coach, 100, 107)])
    ok &= check("馬車の 7 日も直す",
                durations.correct_travel_records(types.SimpleNamespace(player=short, party={})) == 1
                and "馬車を利用し、7日間の時間をかけて" in short.life_log[0]["content"], short.life_log)
    long_walk = types.SimpleNamespace(life_log=[record(walk, 0, 390)])
    long_app = types.SimpleNamespace(player=long_walk, party={})
    for _ in range(3):
        durations.correct_travel_records(long_app)
    ok &= check("直した後の 13ヵ月を次の見直しで積み増さない",
                "徒歩で、13ヵ月の時間をかけて" in long_walk.life_log[0]["content"], long_walk.life_log)
    long_coach = types.SimpleNamespace(life_log=[record(coach, 0, 114)])
    long_coach_app = types.SimpleNamespace(player=long_coach, party={})
    for _ in range(3):
        durations.correct_travel_records(long_coach_app)
    ok &= check("直した後の 114日間を次の見直しで積み増さない",
                "馬車を利用し、114日間の時間をかけて" in long_coach.life_log[0]["content"], long_coach.life_log)
    same_day = types.SimpleNamespace(life_log=[record(walk, 5, 5)])
    ok &= check("範囲が 0 日なら書き換えない（まだ進んでいない）",
                durations.correct_travel_records(types.SimpleNamespace(player=same_day, party={})) == 0)
    ok &= check("一覧が読めなくても落ちない",
                durations.correct_travel_records(types.SimpleNamespace(player=None, party=None)) == 0)

    print("OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
