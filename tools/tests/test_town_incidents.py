# -*- coding: utf-8 -*-
"""338_town_incidents をゲーム抜きで通す。

    python tools/tests/test_town_incidents.py

確認するもの:

  規則     … 抽選は間隔ごとに1回・確率・同時の上限・街の休み・候補はギルドのある街だけ
             ／規模で起こりやすさが変わる／段は間隔ごとに1段、1回の日数送りで1段まで、深刻から日数で収まる
             ／値段の率（品の種類・向き・段・強さ）と宿代の率／表の文と LLM の文／窓の行／巻き戻し／控えの並び
  流れ     … 日数送りで起き、文を書かせて始まる／合わないと言われたら引き直す／掲示板を開くと依頼を作らせる
             ／その依頼を片付けると終わる／自然に収まったら依頼を世界から片付ける／ライバルが片付けたら終わる
             ／値段と宿代の段がいまいる街の出来事で効く／会話と情景の文
  ローダ   … ui.remove_quest が5か所から消す／hudicons の並べ方／宿代の関所（315 なし）の答え
"""
import copy
import importlib.util
import io
import json
import os
import random
import shutil
import sys
import threading
import time

from modkit import BaseCtx, find_mod

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test"))
STATE_DIR = os.path.join(OUT_DIR, "state_town_incidents")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import hudicons, llm, modnpc, prices, town_events, ui  # noqa: E402


MOD_DIR, MOD = find_mod("_town_incidents")
MOD_NAME = "town_incidents_mod"
failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def load(name, path):
    spec = importlib.util.spec_from_file_location(
        name, path, submodule_search_locations=[os.path.dirname(path)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


rules = load(MOD_NAME + "_rules", os.path.join(MOD_DIR, "incidents.py"))


class FixedRng:
    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value


TOWNS = [("0", "始まりの町", "town"), ("1", "灰の都", "city")]

# ================================================================ 規則
print("[規則] 抽選の間隔・確率・上限・休み")
bucket = rules.new_bucket()
kinds = list(rules.KINDS)
args = dict(chance_percent=100, interval_days=30, max_active=2, by_size=True)
check("初回は数え始めるだけ", rules.roll(bucket, 10, TOWNS, FixedRng(0.0), kinds, **args) is None
      and bucket["next_roll_day"] == 40, bucket)
check("間隔に届かなければ引かない", rules.roll(bucket, 39, TOWNS, FixedRng(0.0), kinds, **args) is None)
first = rules.roll(bucket, 40, TOWNS, FixedRng(0.0), kinds, **args)
check("届いたら起きる（答え待ち・1段）", first is not None and first["status"] == rules.PENDING
      and first["stage"] == 1 and first["area"] == "0" and first["started"] == 40, first)
check("次の抽選は届いた日から間隔ぶん先", bucket["next_roll_day"] == 70, bucket["next_roll_day"])
second = rules.roll(bucket, 200, TOWNS, FixedRng(0.0), kinds, **args)
check("何日経っても1回の呼び出しで起きるのは1つ", second is not None and second["area"] == "1"
      and len(rules.events_of(bucket)) == 2, rules.events_of(bucket))
check("同時の上限に届けば起きない",
      rules.roll(bucket, 400, TOWNS, FixedRng(0.0), kinds, **args) is None)
first["status"] = rules.ACTIVE
rules.end(bucket, first, 400, rules.END_PLAYER, 180)
check("終わった街は休みが付く", bucket["cooldown"]["0"] == 580, bucket["cooldown"])
check("休みの街には起きない（空いている街が無い）",
      rules.roll(bucket, 430, TOWNS, FixedRng(0.0), kinds, **args) is None)
check("休みが明ければ起きる", rules.roll(bucket, 600, TOWNS, FixedRng(0.0), kinds, **args) is not None)
class CountingRng(FixedRng):
    def __init__(self, value):
        FixedRng.__init__(self, value)
        self.calls = 0

    def random(self):
        self.calls += 1
        return self.value


check("抽選の間隔は基準から前後にずらす", rules.next_roll_in(30, 15, FixedRng(0.0)) == 15
      and rules.next_roll_in(30, 15, FixedRng(0.999)) == 45 and rules.next_roll_in(30, 15, FixedRng(0.5)) == 30)
check("間隔は1日より短くしない", rules.next_roll_in(5, 15, FixedRng(0.0)) == 1)
check("幅が 0 なら乱数を引かない", (lambda rng: rules.next_roll_in(30, 0, rng) == 30 and rng.calls == 0)(CountingRng(0.0)))
spread_bucket = rules.new_bucket()
rules.roll(spread_bucket, 10, TOWNS, FixedRng(0.999), kinds, spread_days=15, **args)
check("次の抽選の日もずらす", spread_bucket["next_roll_day"] == 10 + 45, spread_bucket)
check("外れの乱数なら起きない", rules.roll(rules.new_bucket() | {"next_roll_day": 0}, 30, TOWNS,
                                FixedRng(0.99), kinds, **dict(args, chance_percent=25)) is None)
check("候補の街が無ければ起きない", rules.roll(rules.new_bucket() | {"next_roll_day": 0}, 30, [],
                                   FixedRng(0.0), kinds, **args) is None)

print("[規則] 規模で起こりやすさが変わる")
weights = dict((kind["key"], weight) for kind, weight in rules.weights(kinds, "village"))
check("村: 外敵・物資の途絶・失踪が 3", weights["invaders"] == 3 and weights["shortage"] == 3
      and weights["abductions"] == 3, weights)
check("どの規模でも 2（災害の後・不可解な怪事）", weights["aftermath"] == 2 and weights["anomaly"] == 2)
check("ほかは 1（良い出来事は表の倍率 0.5 を掛ける）", weights["epidemic"] == 1 and weights["boom"] == 0.5, weights)
flat = [(kind["key"], weight) for kind, weight in rules.weights(kinds, "city", by_size=False)]
check("規模で変えないなら表の倍率だけ", all(weight == rules.KIND_BY_KEY[key]["weight"] for key, weight in flat), flat)
check("表は18種（困り事14・良い出来事3とにわか景気）", len(kinds) == 18 and len(rules.KIND_BY_KEY) == 18
      and sorted(k["key"] for k in kinds if rules.is_good(k)) == ["boom", "festival", "harvest", "trade"],
      [k["key"] for k in kinds])

print("[規則] 出来事の表（ファイル）")
check("同梱の表は読めない出来事が無い", rules.PROBLEMS == [], rules.PROBLEMS)
boom = rules.KIND_BY_KEY["boom"]
check("にわか景気は4段（予兆・過熱・崩壊・収束）で依頼なし", boom["stages"] == ("予兆", "過熱", "崩壊", "収束")
      and rules.is_good(boom) and rules.stage_tones(boom) == ("good1", "good2", "bad3", "calm"), boom["stages"])
check("困り事の色の調子は黄・橙・赤の順", rules.stage_tones(rules.KIND_BY_KEY["epidemic"]) == ("bad1", "bad2", "bad3"))
check("良い出来事は兆し・盛況・収束", rules.KIND_BY_KEY["harvest"]["stages"] == ("兆し", "盛況", "収束")
      and rules.stage_tones(rules.KIND_BY_KEY["harvest"]) == ("good1", "good2", "calm"))
check("同じ品の買値と売値は別の効き目", ((rules.ALL, "buy", (5, 15, -10, -5)) in boom["effects"]
                                     and (rules.ALL, "sell", (10, 30, -25, -10)) in boom["effects"]), boom["effects"])
long_bad = {"stages": ("一", "二", "三", "四"), "tones": ("bad",) * 4}
check("bad が4段以上でも窓の色の表にある調子だけを返す",
      rules.stage_tones(long_bad) == ("bad1", "bad1", "bad2", "bad3"), rules.stage_tones(long_bad))
bad, why = rules.parse_kind({"key": "x y", "name": "a"})
check("key が英数字でなければ読まない", bad is None and "key" in why[0], why)
bad, why = rules.parse_kind({"key": "oops", "name": "a", "what": "b",
                             "stages": [{"name": "一", "tone": "wow", "arrive": "a"},
                                        {"name": "二", "tone": "bad", "arrive": "b"}]})
check("tone と into の書き間違いを理由に挙げる", bad is None and any("tone" in w for w in why)
      and any("into" in w for w in why), why)
bad, why = rules.parse_kind({"key": "oops", "name": "a", "what": "b",
                             "stages": [{"name": "一", "tone": "bad", "arrive": "a",
                                         "prices": [{"goods": ["gold"], "buy": 5}]}]})
check("品の種類の書き間違い", bad is None and any("goods" in w for w in why), why)
extra = os.path.join(OUT_DIR, "kinds_extra")
os.makedirs(extra, exist_ok=True)
for name, data in (("plague.json", {"key": "epidemic", "name": "大疫", "what": "病が広がる", "quest": "病を断つ依頼",
                                    "stages": [{"name": "流行", "tone": "bad", "arrive": "咳が聞こえる。"}]}),
                   ("stop.json", {"key": "outlaws", "enabled": False}),
                   ("new.json", {"key": "meteor", "name": "星降り", "what": "空から光が降る", "size": ["town"],
                                 "stages": [{"name": "兆し", "tone": "good", "arrive": "空が明るい。"},
                                            {"name": "見頃", "tone": "good", "into": "見頃を迎える",
                                             "prices": [{"goods": "random", "sell": 10}], "arrive": "星が降る。"}]}),
                   ("broken.json", None)):
    with io.open(os.path.join(extra, name), "w", encoding="utf-8") as fh:
        fh.write("{ not json" if data is None else json.dumps(data, ensure_ascii=False))
loaded, why = rules.load_kinds(os.path.join(rules.__file__.rsplit(os.sep, 1)[0], rules.DEFAULT_FILE), extra)
by_key = {kind["key"]: kind for kind in loaded}
check("同じ key は差し替える", by_key["epidemic"]["stages"] == ("流行",) and by_key["epidemic"]["name"] == "大疫")
check("enabled: false だけのファイルで止める（中身は残す）", by_key["outlaws"]["enabled"] is False
      and by_key["outlaws"]["stages"] == rules.KIND_BY_KEY["outlaws"]["stages"], by_key.get("outlaws"))
check("新しい出来事を足す（random の品・依頼なし）", "meteor" in by_key and rules.is_good(by_key["meteor"])
      and by_key["meteor"]["effects"] == [(rules.GOODS, "sell", (0, 10))], by_key.get("meteor"))
check("読めないファイルは飛ばして理由を残す", len(loaded) == 19 and any("broken.json" in w for w in why), why)
mine = os.path.join(OUT_DIR, "kinds_mine")
os.makedirs(mine, exist_ok=True)
with io.open(os.path.join(mine, rules.USER_FILE), "w", encoding="utf-8") as fh:
    fh.write(json.dumps([{"key": "only", "name": "一つ", "what": "x", "quest": "q",
                          "stages": [{"name": "一", "tone": "bad", "arrive": "a"}]}], ensure_ascii=False))
saved = list(rules.KINDS)
rules.reload_kinds(mine)
check("手元の incidents.json があれば同梱の既定より先に読む", [k["key"] for k in rules.KINDS] == ["only"],
      [k["key"] for k in rules.KINDS])
with io.open(os.path.join(mine, rules.USER_FILE), "w", encoding="utf-8-sig") as fh:   # 手で直して BOM が付いた形
    fh.write(json.dumps([{"key": "only", "name": "一つ", "what": "x", "quest": "q",
                          "stages": [{"name": "一", "tone": "bad", "arrive": "a"}]}], ensure_ascii=False))
rules.reload_kinds(mine)
check("BOM の付いた手元の表も読む", [k["key"] for k in rules.KINDS] == ["only"] and not rules.UNREADABLE,
      ([k["key"] for k in rules.KINDS], rules.UNREADABLE))
with io.open(os.path.join(mine, rules.USER_FILE), "w", encoding="utf-8") as fh:
    fh.write("[ broken")
default_dir = rules.__file__.rsplit(os.sep, 1)[0]
import shutil as _shutil
_shutil.copy(os.path.join(default_dir, rules.DEFAULT_FILE), os.path.join(mine, rules.DEFAULT_FILE))
rules.reload_kinds(mine)
check("手元の表が読めなければ同梱の表で動かし、読めないファイルを控える",
      len(rules.KINDS) > 1 and rules.UNREADABLE == [os.path.join(mine, rules.USER_FILE)],
      (len(rules.KINDS), rules.UNREADABLE))
# JSON としては読めるが中身が不正な表も、片付けを止める（進行中の出来事と依頼を表に無い種類として終わらせない）
with io.open(os.path.join(mine, rules.USER_FILE), "w", encoding="utf-8") as fh:
    fh.write(json.dumps({"kinds": []}))
why = rules.reload_kinds(mine)
check("手元の表が [ … ] でなければ同梱の表で動かし、読めないファイルとして控える",
      len(rules.KINDS) > 1 and rules.UNREADABLE == [os.path.join(mine, rules.USER_FILE)]
      and any("[ … ]" in w for w in why), (len(rules.KINDS), rules.UNREADABLE, why))
os.remove(os.path.join(mine, rules.USER_FILE))
os.makedirs(os.path.join(mine, rules.EXTRA_DIRNAME), exist_ok=True)
slip = os.path.join(mine, rules.EXTRA_DIRNAME, "slip.json")
with io.open(slip, "w", encoding="utf-8") as fh:
    fh.write(json.dumps({"key": "outlaws", "name": "無法者", "what": "x",
                         "stages": [{"name": "一", "tone": "bad"}]}, ensure_ascii=False))   # arrive が無い
rules.reload_kinds(mine)
check("書き損じで飛ばした出来事のあるファイルも控え、ほかの出来事はそのまま使う",
      rules.UNREADABLE == [slip] and rules.known({"kind": "outlaws"}) and len(rules.KINDS) > 1,
      (rules.UNREADABLE, len(rules.KINDS)))
os.remove(slip)
rules.reload_kinds(mine)
check("直せば控えは消える", rules.UNREADABLE == [], rules.UNREADABLE)
rules.use_kinds(saved)
rules.UNREADABLE[:] = []
saved = list(rules.KINDS)
rules.use_kinds(loaded)
check("止めた出来事は起こす候補から外す", "outlaws" not in [k["key"] for k in rules.KINDS])
stopped = {"id": 5, "area": "0", "kind": "outlaws", "stage": 2, "status": rules.ACTIVE, "text": {}}
check("止めた出来事も進行中の分は段・値段・文が引ける（設定画面で切ったときと同じ）",
      rules.known(stopped) and rules.price_rate(stopped, "weapon", rules.BUY) != 0
      and rules.stage_name(stopped) == rules.KIND_BY_KEY["outlaws"]["stages"][1]
      and rules.arrive_text(stopped), stopped)
check("表から消した出来事は known が偽", not rules.known({"kind": "no_such_kind"}))
event = rules.start(rules.new_bucket(), 10, "0", "町", by_key["meteor"], FixedRng(0.0))
check("起きたときに良い出来事かと段の名前を控えに書く", event["good"] is True and event["stage_name"] == "兆し"
      and event["goods"] in rules.CATEGORIES, event)
event["status"] = rules.ACTIVE
rules.advance({"events": [event]}, 70, stage_days=60, settle_days=90, steps_per_elapse=1)
check("段が進めば段の名前も書き直す", event["stage"] == 2 and event["stage_name"] == "見頃", event)
check("最後の段の次は収まる", rules.next_verb(event) == "収まる" and rules.days_to_next(event, 70, 60, 90) == 90)
rules.use_kinds(saved)
bubble = {"id": 9, "area": "3", "area_name": "鉱山町", "kind": "boom", "stage": 2, "status": rules.ACTIVE,
          "started": 100, "stage_day": 160, "quest": None, "text": {}}
lines = "\n".join(rules.view_lines([bubble], 175, {}, stage_days=60, settle_days=90, ended_days=360))
check("良い出来事の窓の行（段の名前・次の言い方・依頼の行なし）", "鉱山町　にわか景気（過熱）" in lines
      and "弾けるまで約45日" in lines and "依頼" not in lines, lines)
model = rules.view_model([bubble, dict(bubble, id=10, status=rules.ENDED, ended=170, end_by=rules.END_NATURAL)],
                         175, {}, stage_days=60, settle_days=90, ended_days=360)
card = model["cards"][0]
check("窓の札: 段の並び・調子・依頼なし", card["stages"] == ["予兆", "過熱", "崩壊", "収束"] and card["quest"] is None
      and card["tones"] == ["good1", "good2", "bad3", "calm"] and card["stage_name"] == "過熱", card)
check("終わった欄は出来事の言い方", model["ended"][0]["how"] == "収束した", model["ended"])

print("[規則] 段の進み方")
bucket = rules.new_bucket()
event = rules.start(bucket, 100, "0", "始まりの町", rules.KIND_BY_KEY["outlaws"], FixedRng(0.0))
event["status"] = rules.ACTIVE
opts = dict(stage_days=60, settle_days=90, steps_per_elapse=1, rest_days=180)
check("間隔の前は上がらない", rules.advance(bucket, 159, **opts) == [] and event["stage"] == 1)
changes = rules.advance(bucket, 400, **opts)
check("徒歩の移動のように長く進んでも1段まで", event["stage"] == 2 and event["stage_day"] == 400
      and [what for _e, what, _s in changes] == ["stage"], (event, changes))
rules.advance(bucket, 460, **opts)
check("次の間隔で深刻", event["stage"] == 3, event["stage"])
check("深刻のまま日数が足りなければ続く", rules.advance(bucket, 549, **opts) == [])
changes = rules.advance(bucket, 550, **opts)
check("深刻から日数が経つと自然に収まる", event["status"] == rules.ENDED
      and event["end_by"] == rules.END_NATURAL and event["ended"] == 550
      and [what for _e, what, _s in changes] == ["settled"], event)
check("自然に収まっても休みが付く", bucket["cooldown"]["0"] == 730, bucket["cooldown"])
bucket = rules.new_bucket()
event = rules.start(bucket, 0, "0", "町", rules.KIND_BY_KEY["outlaws"], FixedRng(0.0))
event["status"] = rules.ACTIVE
rules.advance(bucket, 999, stage_days=60, settle_days=90, steps_per_elapse=3, rest_days=0)
check("上限を3にすれば1回で収まるまで進む", event["status"] == rules.ENDED, event)

print("[規則] 街での行動で段を動かす")
bucket = rules.new_bucket()
event = rules.start(bucket, 100, "0", "始まりの町", rules.KIND_BY_KEY["outlaws"], FixedRng(0.0))
check("答え待ちの出来事は動かさない", rules.nudge(bucket, event, 110, -1) == "held" and event["stage"] == 1)
event["status"] = rules.ACTIVE
event["stage"] = 2
check("収まる側へ1段", rules.nudge(bucket, event, 120, -1, 180) == "stage" and event["stage"] == 1
      and event["stage_day"] == 120 and event["stage_name"] == "兆し", event)
check("1段目からさらに戻すと、主人公が収めたものとして終わる", rules.nudge(bucket, event, 130, -1, 180) == "ended"
      and event["status"] == rules.ENDED and event["end_by"] == rules.END_PLAYER
      and bucket["cooldown"]["0"] == 310, (event, bucket["cooldown"]))
check("終わった出来事は動かさない", rules.nudge(bucket, event, 140, 1) == "held")
event = rules.start(bucket, 200, "1", "灰の都", rules.KIND_BY_KEY["outlaws"], FixedRng(0.0))
event["status"] = rules.ACTIVE
check("悪くなる側へ1段", rules.nudge(bucket, event, 210, 1) == "stage" and event["stage"] == 2)
check("最後の段より先へは進めない", rules.nudge(bucket, event, 220, 5) == "stage" and event["stage"] == 3)
check("最後の段では起点だけ今日に置き直す", rules.nudge(bucket, event, 300, 1) == "held"
      and event["stage"] == 3 and event["stage_day"] == 300, event)
check("0 段は何もしない", rules.nudge(bucket, event, 400, 0) == "held" and event["stage_day"] == 300)
check("段の調子（困り事は bad）", rules.stage_tone(event) == "bad")
boom_event = {"kind": "boom", "stage": 3}
check("段の調子（にわか景気の崩壊は bad、収束は calm）", rules.stage_tone(boom_event) == "bad"
      and rules.stage_tone({"kind": "boom", "stage": 4}) == "calm"
      and rules.stage_tone({"kind": "boom", "stage": 1}) == "good")
check("表に無い出来事の調子は良し悪しから", rules.stage_tone({"kind": "?", "good": True}) == "good"
      and rules.stage_tone({"kind": "?"}) == "bad")

print("[規則] 値段と宿代の率")
active = {"kind": "epidemic", "stage": 2, "status": rules.ACTIVE}
check("疫病の2段: 回復の品の買値 +50%",
      rules.price_rate(active, "medicine", rules.BUY) == 50)
check("疫病の2段: 食べ物の類 +20%", rules.price_rate(active, "food", rules.BUY) == 20)
check("疫病は売値に触らない", rules.price_rate(active, "medicine", rules.SELL) == 0)
check("疫病は武器に触らない", rules.price_rate(active, "weapon", rules.BUY) == 0)
check("強さ 50% で半分", rules.price_rate(active, "medicine", rules.BUY, 50) == 25)
invaders = {"kind": "invaders", "stage": 3, "status": rules.ACTIVE}
check("外敵の3段: 武器は買値も売値も +50%", rules.price_rate(invaders, "weapon", rules.BUY) == 50
      and rules.price_rate(invaders, "weapon", rules.SELL) == 50)
unrest = {"kind": "unrest", "stage": 1, "status": rules.ACTIVE}
check("騒乱の1段: 売値 -10%・買値 +5%（全品）", rules.price_rate(unrest, "material", rules.SELL) == -10
      and rules.price_rate(unrest, "material", rules.BUY) == 5)
hoard = {"kind": "hoarding", "stage": 1, "status": rules.ACTIVE, "goods": "utility"}
check("買い占めは選んだ1種だけ", rules.price_rate(hoard, "utility", rules.BUY) == 30
      and rules.price_rate(hoard, "weapon", rules.BUY) == 0)
check("答え待ちの出来事は効かない",
      rules.price_rate(dict(active, status=rules.PENDING), "medicine", rules.BUY) == 0)
check("額: 100 に +50% で 150、率 0 は触らない", rules.scaled(100, 50) == 150 and rules.scaled(100, 0) is None)
check("額は 0 を下回らない", rules.scaled(10, -150) == 0)
check("宿代: 人の流入の3段 +100%",
      rules.inn_rate({"kind": "influx", "stage": 3, "status": rules.ACTIVE}) == 100)
check("宿代の無い出来事は 0", rules.inn_rate(active) == 0)
event = rules.start(rules.new_bucket(), 0, "0", "町", rules.KIND_BY_KEY["hoarding"], FixedRng(0.5))
check("買い占めは発生のときに品を1つ選ぶ", event["goods"] in rules.CATEGORIES, event["goods"])
check("区分: 食べ物は healing_item の food・drink も", rules.category_of("healing_item", "food") == "food"
      and rules.category_of("healing_item", "potion") == "medicine"
      and rules.category_of("consumable", "drink") == "food" and rules.category_of("weapon") == "weapon")

print("[規則] 文")
event = {"kind": "outlaws", "stage": 2, "status": rules.ACTIVE, "area_name": "灰の都", "text": {}}
check("呼び名は表の名前", rules.text_of(event, "name") == "無法者の横行")
check("着いたときの文は段で変わる", rules.arrive_text(event) == rules.KIND_BY_KEY["outlaws"]["arrive"][1])
check("噂に街の名前が入る", "灰の都" in rules.text_of(event, "rumor"), rules.text_of(event, "rumor"))
event["text"] = {"name": "黒狼団の横行", "arrive_2": "黒狼団の旗が街道に翻っている。"}
check("LLM の文を先に使う", rules.text_of(event, "name") == "黒狼団の横行"
      and rules.arrive_text(event) == "黒狼団の旗が街道に翻っている。")
hoard = {"kind": "hoarding", "goods": "weapon", "area_name": "町", "text": {}}
check("買い占めの店の文に品の名前", "武器" in rules.text_of(hoard, "shop"), rules.text_of(hoard, "shop"))
long_kind = dict(rules.KIND_BY_KEY["outlaws"], key="long_one",
                 arrive=tuple("段{}".format(i) for i in range(1, 13)),
                 stages=tuple("名{}".format(i) for i in range(1, 13)))
rules.KIND_BY_KEY["long_one"] = long_kind
try:
    check("段が10以上でも着いたときの文の段を取り違えない",
          [rules.arrive_text({"kind": "long_one", "stage": s, "text": {}}) for s in (10, 12)] == ["段10", "段12"])
finally:
    rules.KIND_BY_KEY.pop("long_one", None)

print("[規則] 店の1行は段の値段の向きで選ぶ")
boom = rules.KIND_BY_KEY["boom"]
check("向きが途中で変わる出来事は2組", rules.shop_patterns(boom) == [(1, 1, 0), (-1, -1, 0)],
      rules.shop_patterns(boom))
booming = {"kind": "boom", "stage": 2, "status": rules.ACTIVE, "area_name": "町",
           "text": {"shop": "値が上がっている。", "shop_turn": "値が崩れている。"}}
check("値上がりの段は shop", rules.shop_text(booming) == "値が上がっている。")
booming["stage"] = 3
check("崩れた段は shop_turn", rules.shop_text(booming) == "値が崩れている。")
booming["text"] = {"shop": "値が上がっている。"}
check("shop_turn が無い古い出来事は表の文（向きを言わない）", rules.shop_text(booming)
      == boom["shop"], rules.shop_text(booming))
check("強さ 0% なら出さない", rules.shop_text(dict(booming, stage=2), 0) == "")
feud = {"key": "feud", "stages": ("一", "二"), "effects": [(("food",), "buy", (0, 20))], "inn": None,
        "shop": "", "text": {}}
check("1段目が 0 の出来事は2段目の向きで読む", rules.shop_patterns(feud) == [(1, 0)], rules.shop_patterns(feud))
rules.KIND_BY_KEY["feud"] = feud
try:
    check("値段の動かない段では出さない",
          rules.shop_field({"kind": "feud", "stage": 1, "status": rules.ACTIVE}) is None
          and rules.shop_field({"kind": "feud", "stage": 2, "status": rules.ACTIVE}) == "shop")
finally:
    rules.KIND_BY_KEY.pop("feud", None)
check("真偽はローダの語で読む（いいえ は偽）", llm.truthy("はい") is True and llm.truthy("いいえ") is False)

print("[規則] 窓の行")
events = [{"id": 1, "area": "0", "area_name": "始まりの町", "kind": "epidemic", "stage": 2,
           "status": rules.ACTIVE, "started": 100, "stage_day": 160, "quest": "57", "text": {}},
          {"id": 2, "area": "1", "area_name": "灰の都", "kind": "influx", "stage": 1,
           "status": rules.ACTIVE, "started": 170, "stage_day": 170, "quest": None, "text": {}},
          {"id": 3, "area": "2", "area_name": "北の村", "kind": "unrest", "stage": 3,
           "status": rules.ENDED, "started": 10, "stage_day": 50, "ended": 150,
           "end_by": rules.END_NATURAL, "text": {}}]
rival = {"57": {"state": "aiming", "by": "ガラン"}}     # 窓口 quest_claims から組む形
lines = rules.view_lines(events, 175, rival, stage_days=60, settle_days=90, ended_days=360)
text = "\n".join(lines)
check("進行中の見出しと段", "進行中" in text and "始まりの町　感染症の流行（悪化）" in text, text)
check("悪化までの日数", "発生から75日。悪化するまで約45日。" in text, text)
check("ライバルが動き始めた依頼", "冒険者のガランが解決に向けて動き始めた" in text, text)
check("依頼がまだの出来事", "まだ出ていない（その街のギルドで掲示板を開くと出る）" in text, text)
check("概要は表の説明（LLM の文が無いとき）",
      "概要: " + rules.KIND_BY_KEY["epidemic"]["what"] + "。" in text, text)
check("終わったものに概要は出さない", text.count("概要: ") == 2, text)
named = "\n".join(rules.view_lines(
    [dict(events[1], text={"summary": "にわかの鉱脈景気で、街に人と金が流れ込んでいる"})], 175, {},
    stage_days=60, settle_days=90, ended_days=360, guild_names={"1": "傭兵仲介所『鉄の手』"}))
check("概要は LLM の文を先に使い、句点を足す", "概要: にわかの鉱脈景気で、街に人と金が流れ込んでいる。" in named, named)
check("依頼の行にその街のギルドの名前", "傭兵仲介所『鉄の手』で掲示板を開くと出る" in named, named)
staged = {"summary_1": "鉱脈の噂が広まり始めた", "summary_2": "人が押し寄せ値が跳ね上がっている",
          "summary_3": "鉱脈が尽きて人が去り、値が崩れている"}
check("概要は今の段の文", rules.text_of({"kind": "boom", "stage": 3, "text": staged}, "summary")
      == staged["summary_3"])
check("段の文が無ければ最初の段の文", rules.text_of({"kind": "boom", "stage": 4, "text": staged}, "summary")
      == staged["summary_1"])
check("版1 の1文（summary）は段に依らず使う",
      rules.text_of({"kind": "boom", "stage": 2, "text": {"summary": "旧"}}, "summary") == "旧")
check("終わったもの", "北の村　騒乱　自然に収まった（150日目）" in text, text)
check("段の重いものが先", lines[1].startswith("始まりの町"), lines)
check("影響（数字）: 疫病の2段", "影響: 薬の類の買値 +50%、食べ物の類の買値 +20%。" in text, text)
model = rules.view_model(events, 175, rival, stage_days=60, settle_days=90, ended_days=360, here="0",
                         guild_names={"1": "傭兵仲介所『鉄の手』"})
cards = model["cards"]
check("窓の札: 段の重いものが先・街・名前・段", [(c["town"], c["stage"]) for c in cards]
      == [("始まりの町", 2), ("灰の都", 1)] and cards[0]["name"] == "感染症の流行", cards)
check("窓の札: 日数・概要（句点つき）・影響", cards[0]["days"] == "発生から75日。悪化するまで約45日。"
      and cards[0]["summary"].endswith("。")
      and "".join(t for t, _ in cards[0]["effects"]) == "薬の類の買値 +50%、食べ物の類の買値 +20%", cards[0])
check("窓の影響: 数字だけに得か損か（買値が上がるのは損）",
      [(t, tone) for t, tone in cards[0]["effects"] if tone] == [("+50%", rules.BAD), ("+20%", rules.BAD)],
      cards[0]["effects"])
tone_kind, _ = rules.parse_kind({"key": "_tone_test", "name": "x", "what": "x", "stages": [
    {"name": "一", "tone": "bad", "arrive": "a", "inn": 20,
     "prices": [{"goods": ["medicine"], "buy": -10}, {"goods": ["food"], "sell": 20},
                {"goods": ["weapon"], "sell": -5}, {"goods": ["material"], "buy": 10, "sell": 10}]}]})
rules.KIND_BY_KEY["_tone_test"] = tone_kind
tones = [tone for _t, _n, tone in rules.effect_items({"kind": "_tone_test", "stage": 1})]
words = rules.effect_items({"kind": "_tone_test", "stage": 1}, mode=rules.EFFECTS_WORDS)
del rules.KIND_BY_KEY["_tone_test"]
check("影響の得か損か（買値が下がる・売値が上がる＝得、売値が下がる・買値が上がる・宿代が上がる＝損）",
      tones == [rules.GOOD, rules.GOOD, rules.BAD, rules.BAD, rules.GOOD, rules.BAD], tones)
check("言葉の出し方では数字を付けない", all(number == "" for _t, number, _tone in words), words)
check("窓の札: 依頼の行の調子", cards[0]["quest"] == ("冒険者のガランが解決に向けて動き始めた。", rules.QUEST_RIVAL)
      and cards[1]["quest"] == ("まだ出ていない（傭兵仲介所『鉄の手』で掲示板を開くと出る）。", rules.QUEST_PENDING),
      [c["quest"] for c in cards])
check("窓の終わったもの: 何日前と終わり方", model["ended"] == [
    {"when": "25日前", "town": "北の村", "name": "騒乱", "how": "自然に収まった", "by": rules.END_NATURAL}],
      model["ended"])
check("窓の現在地: その街の出来事", model["here"] == "（この街で感染症の流行が進行中）", model["here"])
calm = rules.view_model(events, 175, {}, stage_days=60, settle_days=90, ended_days=360, here="9",
                        in_words=True, effects=rules.EFFECTS_HIDDEN)
check("窓: 何も起きていない街・あいまいな日付・影響を出さない", calm["here"] == "（この街で進行中の出来事はない）"
      and calm["cards"][0]["days"].startswith("長く続いている。") and calm["cards"][0]["effects"] == []
      and calm["ended"][0]["when"] == "最近", calm)
words = "\n".join(rules.view_lines(events, 175, {}, stage_days=60, settle_days=90,
                                   ended_days=360, in_words=True, effects=rules.EFFECTS_WORDS))
check("日付はあいまい: 残り", "しばらく先に悪化するかもしれない" in words, words)
check("日付はあいまい: 発生から", "長く続いている。" in words and "発生から" not in words, words)
check("日付はあいまい: 終わった日", "自然に収まった（最近）" in words and "日目" not in words, words)
check("影響（言葉）", "影響: 薬の類が値上がり、食べ物の類が値上がり。" in words
      and "影響: 食べ物の類が値上がり、宿代が値上がり。" in words, words)
hidden = "\n".join(rules.view_lines(events, 175, {}, stage_days=60, settle_days=90,
                                    ended_days=360, effects=rules.EFFECTS_HIDDEN))
check("影響を出さない", "影響" not in hidden, hidden)
half = "\n".join(rules.view_lines(events, 175, {}, stage_days=60, settle_days=90,
                                  ended_days=360, strength_percent=50))
check("影響は強さの設定を掛けた値", "薬の類の買値 +25%" in half, half)
inn = rules.effect_parts({"kind": "influx", "stage": 3}, 100)
unrest = rules.effect_parts({"kind": "unrest", "stage": 1}, 100)
check("宿代と下がる向き", inn == ["食べ物の類の買値 +50%", "宿代 +100%"]
      and unrest == ["全品の売値 -10%", "全品の買値 +5%"], (inn, unrest))

print("[規則] 巻き戻しと控えの並び")
bucket = rules.new_bucket()
old = rules.start(bucket, 100, "0", "町", rules.KIND_BY_KEY["outlaws"], FixedRng(0.0))
new = rules.start(bucket, 300, "1", "都", rules.KIND_BY_KEY["influx"], FixedRng(0.0))
old["status"] = rules.ACTIVE
rules.end(bucket, old, 280, rules.END_RIVAL, by_name="ガラン")
old["told"] = {"settled": True}
check("古いセーブなら後で起きたことを外す", rules.rewind(bucket, 250)
      and new not in rules.events_of(bucket) and old["status"] == rules.ACTIVE
      and old["end_by"] is None, rules.events_of(bucket))
check("進行中へ戻した出来事は、終わったときの名前と知らせの印も外す",
      "end_by_name" not in old and not old["told"].get("settled"), old)
# 後の日の休みと抽選の日を外す。街 2 は 100 日に終わった分の休み（100+180）へ組み直す。
bucket = rules.new_bucket()
early = rules.start(bucket, 50, "2", "村", rules.KIND_BY_KEY["outlaws"], FixedRng(0.0))
rules.end(bucket, early, 100, rules.END_NATURAL, 180)
later = rules.start(bucket, 300, "2", "村", rules.KIND_BY_KEY["influx"], FixedRng(0.0))
rules.end(bucket, later, 320, rules.END_NATURAL, 180)
back = rules.start(bucket, 200, "3", "港", rules.KIND_BY_KEY["outlaws"], FixedRng(0.0))
rules.end(bucket, back, 330, rules.END_NATURAL, 180)
bucket["next_roll_day"] = 350
rules.rewind(bucket, 250, rest_days=180, roll_gap=45)
check("巻き戻しで後の日の休みを組み直し、進行中へ戻した街の休みは外す",
      bucket["cooldown"] == {"2": 280}, bucket["cooldown"])
check("巻き戻しで後の日に引いた抽選の日を外す", bucket["next_roll_day"] is None, bucket["next_roll_day"])
bucket["next_roll_day"] = 290
rules.rewind(bucket, 250, rest_days=180, roll_gap=45)
check("ふつうの先の抽選の日は残す", bucket["next_roll_day"] == 290, bucket["next_roll_day"])
ordered = rules.order_bucket(bucket)
check("控えの鍵の並び", list(ordered) == list(rules.BUCKET_KEYS), list(ordered))
check("出来事の鍵の並び", list(ordered["events"][0]) == list(rules.EVENT_KEYS),
      list(ordered["events"][0]))
bucket = rules.new_bucket()
for index in range(25):
    item = rules.start(bucket, index, str(index), "", rules.KIND_BY_KEY["outlaws"], FixedRng(0.0))
    rules.end(bucket, item, index, rules.END_NATURAL)
check("終わった出来事は直近20件", len(rules.events_of(bucket)) == 20
      and min(e["ended"] for e in rules.events_of(bucket)) == 5)


# ================================================================ 流れ（本体）
class Facility:
    def __init__(self, facility_type):
        self.facility_type = facility_type


class Node:
    def __init__(self, *types):
        self.facilities = {str(index): Facility(kind) for index, kind in enumerate(types)}


class Area:
    def __init__(self, area_id, name, *types):
        self.id = area_id
        self.name = name
        self.nodes = {"0": Node(*types)} if types else {}
        self.descriptions = {"overview": "{}の案内文".format(name)}
        self.quests = []


class Quest:
    def __init__(self, data):
        self.__dict__.update(data)


class World:
    def __init__(self, areas, days):
        self.areas = areas
        self.quests = {}
        self.characters = {"1": object(), "2": object()}
        self.days_elapsed = days


class Player:
    def __init__(self, area):
        self.current_area = area
        self.name = "検査の主人公"
        self.gold = 1000


class InstantaleApp:
    def __init__(self):
        areas = {"0": Area("0", "始まりの町", "guild", "inn"), "1": Area("1", "灰の都", "guild"),
                 "2": Area("2", "北の村", "inn"), "3": Area("3", "地下墓地")}
        self.world = World(areas, 100)
        self.player = Player("0")
        self.save_data_dict = {
            "world_data": {"world_name": "出来事の検査世界", "days_elapsed": 100,
                           "overview": "西部劇の荒野"},
            "player_data": {"name": "検査の主人公"},
            "areas": {"0": {"size": "town", "quests": []}, "1": {"size": "city", "quests": []},
                      "2": {"size": "village", "quests": []}, "3": {"size": "dungeon"}},
            "quests": {}}
        self.world_dict = {"quests": {}}
        self.current_quest_data = None
        self.texts = []
        self.next_quest = 50

    def elapse_days(self, days):
        self.world.days_elapsed += days
        self.save_data_dict["world_data"]["days_elapsed"] = self.world.days_elapsed

    def process_choice(self, function, choice_text=""):
        self.chosen = getattr(self, "chosen", [])
        self.chosen.append((type(function).__name__, choice_text))


APP = None


class DisplayQuestChoice:
    """掲示板。`generate_random_quest` は頼み文を通してから、いまいる街の依頼とダンジョンを作る（GAME.md §2.9）。"""
    prompts = []

    def __init__(self, app):
        self.app = app

    def generate_random_quest(self):
        app = self.app
        brief = HOOK_GENERATOR(lambda *a, **k: a[4], "世界", "町", "概要", "構造", "周辺の描写", 10)
        DisplayQuestChoice.prompts.append(brief)
        qid, aid = str(app.next_quest), str(app.next_quest + 100)
        app.next_quest += 1
        data = {"quest_title": "依頼{}".format(qid), "id": qid, "quest_type": "normal_quest",
                "neighboring_settlement_id": ui.area_id_of(ui.current_area(app)),
                "quest_area_id": aid, "config": {"status": "incomplete"}}
        app.world.quests[qid] = Quest(data)
        app.save_data_dict["quests"][qid] = dict(data)
        app.world.areas[aid] = Area(aid, "ダンジョン" + aid)
        app.save_data_dict["areas"][aid] = {"size": "dungeon"}
        ui.current_area(app).quests.append(qid)

    def execute(self, choice_text=""):
        return "board"


class FakeCtx(BaseCtx):
    def __init__(self):
        self.out_dir = OUT_DIR
        self.state_dir = STATE_DIR
        self.hooks = {}
        self.errors = []
        self.logs = []
        self.generation = random.random()

    def state_path(self, *parts):
        path = os.path.join(self.state_dir, *parts)
        os.makedirs(os.path.dirname(path) if os.path.splitext(path)[1] else path, exist_ok=True)
        return path

    def log_exc(self, msg):
        import traceback
        self.errors.append(msg + "\n" + traceback.format_exc())

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks.setdefault(target, []).append(func)
            return func
        return decorator

    def hook(self, target):
        return self.hooks[target][-1]


ui.Screen.when_idle = lambda self, app, then, **kw: then()
ui.Screen.say = lambda self, app, text: app.texts.append(text)
ui.Screen.schedule = lambda self, fn, delay=0.0: fn()
BUSY = []
ui.Screen.busy_on = lambda self, app: BUSY.append("on")
ui.Screen.busy_off = lambda self, app, restore=True: BUSY.append(("off", restore))
ui.find_app = lambda: APP
ui.cls_of = lambda name: DisplayQuestChoice if name == "DisplayQuestChoice" else None


def fresh(**settings):
    global APP, HOOK_GENERATOR
    for name in list(sys.modules):
        if name.startswith(MOD_NAME + ".") or name == MOD_NAME:
            sys.modules.pop(name, None)
    module = load(MOD_NAME, MOD)
    if hasattr(sys, module.STORE_ATTR):
        delattr(sys, module.STORE_ATTR)
    if os.path.isdir(STATE_DIR):
        shutil.rmtree(STATE_DIR)
    modnpc.registry().clear()
    settings.setdefault("USE_LLM", False)
    settings.setdefault("ROLL_PERCENT", 100)
    for name, value in settings.items():
        setattr(module, name, value)
    module._store()["rng"] = FixedRng(0.0)
    ctx = FakeCtx()
    module.apply(ctx)
    module._LEGACY_DISABLED.clear()             # 手元の設定の控えに左右されないように
    worker = module._store()["worker"]
    worker.enqueue = lambda job: worker.run(job)
    APP = InstantaleApp()
    HOOK_GENERATOR = ctx.hook("scripts.llm.llm_manager_world_generate:random_quest_generator")
    return module, ctx, APP


def elapse(ctx, app, days):
    ctx.hook("__main__:InstantaleApp.elapse_days")(lambda self, d: self.elapse_days(d), app, days)


def bucket_of(module, app):
    store = module._store()["worlds"]
    return store.load(store.playthrough(app), fresh=True)


print("[流れ] 日数送りで起き、表の文で始まる（LLM 切）")
module, ctx, app = fresh()
elapse(ctx, app, 0)
check("初回は数え始めるだけ", not rules.events_of(bucket_of(module, app)))
elapse(ctx, app, 30)
events = rules.events_of(bucket_of(module, app))
check("ギルドのある街に起き、すぐ始まる", len(events) == 1 and events[0]["status"] == rules.ACTIVE
      and events[0]["area"] in ("0", "1"), events)
check("ギルドの無い村・ダンジョンには起きない", all(e["area"] not in ("2", "3") for e in events))
event = events[0]
check("いまいる街なら着いた文を出す", (event["area"] != "0") or any(
    rules.KIND_BY_KEY[event["kind"]]["arrive"][0] in t for t in app.texts), app.texts)
check("いまいる街ならギルドへの案内も添える（名前が無ければ「ギルド」）", (event["area"] != "0") or any(
    t == "ギルドに行けば、この件で人手を求める依頼が出ているかもしれない。" for t in app.texts), app.texts)
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] 一度も訪れていない街には起きない")


def stay(total, last):
    return {"residency": {"total_days": total, "last_stay_end": last}, "achievements": [], "lawfulness": 10}


def struck(history, here="0", seeds=(0.0, 0.3, 0.6, 0.9)):
    """滞在の記録がこの形のとき、出来事が起きた街の id の集合と、最後の回の (ctx, app)。"""
    seen = set()
    for value in seeds:
        module, ctx, app = fresh()
        app.player.current_area = here
        if history is not None:
            app.player.area_history = history
        module._store()["rng"].value = value        # 本体は apply() のときの乱数を持ち続ける
        elapse(ctx, app, 0)
        elapse(ctx, app, 45)
        seen |= {e["area"] for e in rules.events_of(bucket_of(module, app))}
        check("エラーなし（乱数 {}）".format(value), not ctx.errors, ctx.errors)
    return seen, ctx, app


#: 訪れていない街の last_stay_end は世界の経過日数と同じ（GAME.md §2.20）
seen, ctx, app = struck({"0": stay(30, 0), "1": stay(0, 100), "2": stay(0, 100), "3": stay(0, 100)})
check("訪れていない街（ギルドはある）には起きず、訪れた街だけに起きる", seen == {"0"}, seen)
check("訪れたエリアは、いま居る街だけ", ui.visited_area_ids(app) == {"0"}, ui.visited_area_ids(app))
seen, ctx, app = struck({"0": stay(30, 0), "1": stay(14, 60), "2": stay(0, 100), "3": stay(0, 100)})
check("訪れたことのある、よその街には起きる", seen == {"0", "1"}, seen)
seen, ctx, app = struck({"0": stay(30, 0), "1": stay(0, 60), "2": stay(0, 100), "3": stay(0, 100)})
check("移動の日数が 0 で滞在日数の付かなかった街も、訪れた街に数える", seen == {"0", "1"}, seen)
seen, ctx, app = struck({"0": stay(0, 0), "1": stay(0, 0)}, here="1")
check("始めた日（どの記録も 0）は、いま居る街だけ", seen == {"1"}, seen)
seen, ctx, app = struck({"0": {"lawfulness": 10}, "1": {"lawfulness": 10}})
check("滞在の記録が読めなければ絞らない", seen == {"0", "1"} and ui.visited_area_ids(app) is None, seen)
with open(os.path.join(OUT_DIR, "town_incidents.log"), encoding="utf-8") as fh:
    check("読めなかったことをログに残す", "WARN towns: the stay records could not be read" in fh.read())

print("[流れ] 着いた日に始まった出来事は、着いたときに繰り返さない")
# 移動で日を送った先で始まると、始まった知らせの後に着いたときの知らせが同じ1行を出していた（3.151.md）
module, ctx, app = fresh()
elapse(ctx, app, 0)
elapse(ctx, app, 30)
event = rules.events_of(bucket_of(module, app))[0]
arrive = rules.KIND_BY_KEY[event["kind"]]["arrive"][0]
check("（前提）いまいる街で始まり、始まった知らせを出した",
      event["area"] == ui.area_id_of(ui.current_area(app)) and sum(arrive in t for t in app.texts) == 1, app.texts)
area_hook = ctx.hook("__main__:AreaMoveManager.execute")
area_hook(lambda self, *a: None, type("AM", (), {"app": app})())
check("同じ日に着いたときは様子の1行を繰り返さない", sum(arrive in t for t in app.texts) == 1, app.texts)
app.texts = []
area_hook(lambda self, *a: None, type("AM", (), {"app": app})())
check("次に着いたときは出す（控えは1回で消える）", any(arrive in t for t in app.texts), app.texts)
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] 値段と宿代の段は、いまいる街の出来事で効く")
module, ctx, app = fresh()
bucket_store = module._store()["worlds"]
key = bucket_store.playthrough(app)
bucket = bucket_store.load(key)
ev = rules.start(bucket, 100, "0", "始まりの町", rules.KIND_BY_KEY["epidemic"], FixedRng(0.0))
ev["status"] = rules.ACTIVE
ev["stage"] = 3
bucket_store.save(key)
layer = [fn for owner, fn, _temp, _w in prices._item_registry()["adjust"] if owner == module.OWNER][0]
potion = {"name": "薬", "item_type": "healing_item", "attributes": {"買価": 100, "item_detail": "potion"}}
check("いまいる街の疫病3段で回復の品の買値 x2", layer(potion, prices.BUY, 100) == 200,
      layer(potion, prices.BUY, 100))
check("武器には触らない", layer({"item_type": "weapon", "attributes": {}}, prices.BUY, 100) is None)
app.player.current_area = "1"
check("よその街に居れば触らない", layer(potion, prices.BUY, 100) is None)
app.player.current_area = "0"
ev["kind"] = "influx"
bucket_store.save(key)
inn = [fn for owner, fn in prices._inn_store()["adjust"] if owner == module.OWNER][0]
check("人の流入の3段で宿代 x2", inn(app, "private_room", 100) == 200, inn(app, "private_room", 100))
check("窓口の答えも段を通す（315 なし・素の 100）", prices.inn_room(app, "private_room") == 200,
      prices.inn_room(app, "private_room"))

print("[流れ] 会話と情景")
note_fn = None
for entry in modnpc.registry().values():
    for layer in entry.get("layers") or []:
        if layer.get("owner") == module.OWNER and callable(layer.get("notes")):
            note_fn = layer["notes"]
check("会話の窓口に登録した", note_fn is not None, modnpc.registry())
if note_fn is not None:
    text = note_fn({"app": app, "npc_id": "1"}) or ""
    check("その土地の住人には出来事", "人の流入" in text and "深刻" in text, text)
    app.player.current_area = "1"
    text = note_fn({"app": app, "npc_id": "1"}) or ""
    check("よその街の住人には噂（2段以上）", "噂" in text and "始まりの町" in text, text)
    app.player.current_area = "0"
seen = {}
ctx.hook("scripts.llm.llm_manager:narrator")(lambda *a, **k: seen.update(args=a), "w", "s", "主人公")
check("情景描写の素材に情勢を足す", "【この土地の情勢】" in seen["args"][2], seen)
narrated = []


def narrator_fails(*a, **k):
    narrated.append(a)
    raise TimeoutError("llm timed out")


try:
    ctx.hook("scripts.llm.llm_manager:narrator")(narrator_fails, "w", "s", "主人公")
    narrator_raised = False
except TimeoutError:
    narrator_raised = True
check("情景描写そのものが失敗したら、呼び直さずに例外を返す", narrator_raised and len(narrated) == 1, narrated)

print("[流れ] 掲示板を開くと依頼を作らせ、片付けると終わる")
board = ctx.hook("__main__:DisplayQuestChoice.execute")
DisplayQuestChoice.prompts = []
# 作らせている最中に、もう一度掲示板が押された（押下ごとに別スレッドで `execute` が走る。待機表示を出す前の一瞬）
pressed_again = []
plain_generate = DisplayQuestChoice.generate_random_quest


def generate_with_another_press(self):
    if not pressed_again:
        pressed_again.append(board(lambda s, *a: s.execute(*a), DisplayQuestChoice(self.app), "クエスト掲示板"))
    plain_generate(self)


DisplayQuestChoice.generate_random_quest = generate_with_another_press
del BUSY[:]
app.is_button_enabled = True
try:
    result = board(lambda self, *a: self.execute(*a), DisplayQuestChoice(app), "クエスト掲示板")
finally:
    DisplayQuestChoice.generate_random_quest = plain_generate
bucket = bucket_of(module, app)
ev = rules.live_in(bucket, "0")
check("依頼を作らせた", ev["quest"] == "50" and "50" in app.world.quests, ev)
check("作らせている間に届いた押下は作らせずに捨てる（依頼は1つ）",
      pressed_again == [None] and app.next_quest == 51, (pressed_again, app.next_quest))
check("作らせる間は待機表示を出し、選択肢を塗らずに解く", BUSY == ["on", ("off", False)], BUSY)
check("頼み文に出来事の説明を足した", "人の流入" in DisplayQuestChoice.prompts[-1],
      DisplayQuestChoice.prompts)
generator_names = ("world_overview", "settlement_name", "settlement_overview",
                   "settlement_structure_description", "area_description", "quest_difficulty")
shapes = []
HOOK_GENERATOR(lambda *a, **k: shapes.append((len(a), sorted(k))),
               **dict(zip(generator_names, ("世界", "町", "概要", "構造", "周辺の描写", 10))))
check("生成のフック：キーワード引数の形のまま渡す（版4）",
      shapes == [(0, sorted(generator_names))], shapes)
check("掲示板の一言", any("依頼が新しく貼り出されている" in t for t in app.texts), app.texts)
check("作らせた回は続きを呼ばず、同じボタンで開き直す", result is None
      and getattr(app, "chosen", []) == [("DisplayQuestChoice", "クエスト掲示板")],
      (result, getattr(app, "chosen", None)))
# 掲示板では、出来事の依頼のボタンに印を付けた写しを出す（題は同じになることがあるので印で見分ける）
import types  # noqa: E402
from instantale_modloader import choices as loader_choices  # noqa: E402


class BoardSpec:
    def __init__(self, cls_name, args):
        self.cls_name, self.args = cls_name, list(args)


offer = next(row["offer"] for key, row in loader_choices._store()["providers"].items()
             if row.get("offer") and "town_incidents" in str(key))
posted = {"text": "【25】依頼50", "spec": BoardSpec("QuestChoiceManager", ["settlement_quest", "50"])}
other = {"text": "【25】依頼50", "spec": BoardSpec("QuestChoiceManager", ["settlement_quest", "49"])}
back = {"text": "戻る", "spec": BoardSpec("JustSetButtonToNormalPhase", [])}
marked = offer(app, types.SimpleNamespace(buttons=[other, posted, back])) or []
check("出来事の依頼のボタンだけ、題の後ろに印を付けた写しを出す（押下はゲームへ）",
      [(c.text, c.base is posted, c.replace, c.on_press) for c in marked]
      == [("【25】依頼50" + module.QUEST_MARK, True, True, None)],
      [(c.text, c.base is posted, c.replace) for c in marked])
check("印の付いた文言には重ねない",
      not offer(app, types.SimpleNamespace(buttons=[dict(posted, text="【25】依頼50" + module.QUEST_MARK)])))
model_lines = rules.view_lines(bucket["events"], 100, {}, stage_days=30, settle_days=30, ended_days=360,
                               quest_title=lambda qid: "依頼" + str(qid))
check("出来事の一覧の依頼の行に題を添える", any("掲示板に出ている（「依頼50」）" in l for l in model_lines), model_lines)
result = board(lambda self, *a: self.execute(*a), DisplayQuestChoice(app), "クエスト掲示板")
check("開き直した回はゲームの掲示板がそのまま出る", result == "board", result)
board(lambda self, *a: self.execute(*a), DisplayQuestChoice(app), "クエスト掲示板")
check("2回目は作らない", app.next_quest == 51, app.next_quest)
app.current_quest_data = app.world.quests["50"]
ui_current = ui.current_quest_id
ui.current_quest_id = lambda _app: "50" if _app.current_quest_data is not None else None


def finish(self):
    app.world.quests["50"].config["status"] = "completed"
    app.current_quest_data = None


ctx.hook("__main__:QuestEndManager.execute")(lambda self, *a: finish(self), type("QE", (), {"app": app})())
ev = rules.events_of(bucket_of(module, app))[0]
check("片付けたら終わる（プレイヤー）", ev["status"] == rules.ENDED and ev["end_by"] == rules.END_PLAYER, ev)
check("収まった一言", any("これで収まるだろう" in t for t in app.texts), app.texts)
check("片付けた依頼は世界に残る（手柄）", "50" in app.world.quests)
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] 良い出来事は依頼を作らず、案内も添えない")
module, ctx, app = fresh()
bucket_store = module._store()["worlds"]
key = bucket_store.playthrough(app)
bucket = bucket_store.load(key)
ev = rules.start(bucket, 100, "0", "始まりの町", rules.KIND_BY_KEY["festival"], FixedRng(0.0))
ev["status"] = rules.ACTIVE
bucket_store.save(key)
board = ctx.hook("__main__:DisplayQuestChoice.execute")
DisplayQuestChoice.prompts = []
next_quest = app.next_quest
result = board(lambda self, *a: self.execute(*a), DisplayQuestChoice(app), "クエスト掲示板")
check("掲示板を開いても依頼を作らせない", result == "board" and app.next_quest == next_quest
      and not DisplayQuestChoice.prompts and rules.live_in(bucket_of(module, app), "0")["quest"] is None,
      (result, app.next_quest, DisplayQuestChoice.prompts))
check("ギルドへの案内を添えない", not any("ギルドに行けば" in t for t in app.texts), app.texts)
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] 起こさない出来事（DISABLED_KINDS と版1 の設定）")
module, ctx, app = fresh(DISABLED_KINDS="epidemic, outlaws、 boom")
keys = [kind["key"] for kind in module.enabled_kinds()]
check("カンマ・読点・空白で区切った英名を外す", not {"epidemic", "outlaws", "boom"} & set(keys)
      and len(keys) == len(rules.KINDS) - 3, keys)
check("版1 の KIND_* で False の分だけ拾う",
      module.legacy_disabled({"KIND_FIRE": False, "KIND_FLOOD": True, "USE_LLM": False}) == {"fire"}
      and module.legacy_disabled(None) == set())
module._LEGACY_DISABLED.update({"fire"})
check("版1 の分も合わせて外す", "fire" not in [kind["key"] for kind in module.enabled_kinds()])
module._LEGACY_DISABLED.clear()

print("[流れ] 頼み文の決まりは段の数と良い悪いで変わる")
rule = module.arrive_rule(rules.KIND_BY_KEY["boom"])
check("4段なら arrive_4 まで書かせる", "arrive_1 / arrive_2 / arrive_3 / arrive_4" in rule
      and "4は収束" in rule and "空にする" not in rule, rule)
rule = module.summary_rule(rules.KIND_BY_KEY["boom"])
check("概要も段ごとに書かせる（にわか景気は4段）", "summary_1 / summary_2 / summary_3 / summary_4" in rule
      and "3は崩壊" in rule and "賑わ" not in rule and "空にする" not in rule, rule)
rule = module.summary_rule(rules.KIND_BY_KEY["epidemic"])
check("困り事の概要は「誰がどう困っているか」で、summary_4 は空にさせる", "困っている" in rule
      and "summary_4: 空にする" in rule, rule)
check("頼み文に段ごとの概要の欄がある", all("summary_{}".format(i) in module.TEXT_FIELDS for i in (1, 2, 3, 4))
      and "summary" not in module.TEXT_FIELDS)
rule = module.arrive_rule(rules.KIND_BY_KEY["harvest"])
check("3段なら arrive_4 を空にさせる", "1は兆し、2は盛況、3は収束" in rule and "arrive_4: 空にする" in rule, rule)

print("[流れ] 店の1行の手掛かりは値段の向きの組ごと")
up, turn = module.effect_hint(rules.KIND_BY_KEY["boom"])
check("プロンプトは前半を shop、崩れた後を shop_turn に書かせる", "上がる" in up and "下がる" not in up
      and turn.startswith("- shop_turn:") and "下がる" in turn and "上がる" not in turn, (up, turn))
up, turn = module.effect_hint(rules.KIND_BY_KEY["epidemic"])
check("向きが変わらない出来事は shop_turn を空にさせる", turn == module.SHOP_TURN_NONE, turn)
feud = {"key": "feud", "stages": ("一", "二"), "effects": [(("food",), "buy", (0, 20))], "inn": None}
check("1段目が 0 の出来事は2段目の向きで書かせる（下がると書かせない）", "上がる" in module.effect_hint(feud)[0]
      and "下がる" not in module.effect_hint(feud)[0], module.effect_hint(feud))
check("宿代だけ動く出来事も宿代の向きを書かせる", "宿代が上がる" in module.effect_hint(rules.KIND_BY_KEY["abductions"])[0])
check("プロンプトに shop_turn の欄がある", "shop_turn" in module.TEXT_FIELDS and "{shop_turn_rule}" in module.TEXT_PROMPT)

print("[流れ] 自然に収まったら依頼を世界から片付ける")
module, ctx, app = fresh(STAGE_DAYS=10, SETTLE_DAYS=10, STEPS_PER_ELAPSE=3)
ui.current_quest_id = lambda _app: None
bucket_store = module._store()["worlds"]
key = bucket_store.playthrough(app)
bucket = bucket_store.load(key)
ev = rules.start(bucket, 100, "0", "始まりの町", rules.KIND_BY_KEY["outlaws"], FixedRng(0.0))
ev["status"] = rules.ACTIVE
bucket_store.save(key)
ctx.hook("__main__:DisplayQuestChoice.execute")(lambda self, *a: None, DisplayQuestChoice(app), "")
check("依頼ができている", "50" in app.world.quests and "50" in app.save_data_dict["quests"])
app.texts = []
elapse(ctx, app, 90)
check("その街に居れば、収まったその場で一言", any("どこかへ流れていったらしい" in t for t in app.texts),
      app.texts)
ev = rules.events_of(bucket_of(module, app))[0]
check("収まった", ev["status"] == rules.ENDED and ev["end_by"] == rules.END_NATURAL, ev)
check("依頼は生きた一覧からもセーブの辞書からも消える", "50" not in app.world.quests
      and "50" not in app.save_data_dict["quests"])
check("街の依頼の並びとダンジョンの土地も消える", "50" not in app.world.areas["0"].quests
      and "150" not in app.world.areas and "150" not in app.save_data_dict["areas"])
check("街そのものは消さない", "0" in app.world.areas)
area_hook = ctx.hook("__main__:AreaMoveManager.execute")
app.texts = []
area_hook(lambda self, *a: None, type("AM", (), {"app": app})())
check("その場で知らせた一言は、着いたときに繰り返さない", not any("らしい" in t for t in app.texts), app.texts)
# よその街に居る間に収まったら、次に着いたときに一言。
bucket = bucket_store.load(key)
away = rules.start(bucket, ui.game_day(app), "0", "始まりの町", rules.KIND_BY_KEY["outlaws"], FixedRng(0.0))
away["status"] = rules.ACTIVE
bucket_store.save(key)
app.player.current_area = "1"
app.texts = []
elapse(ctx, app, 90)
check("よその街に居れば、収まったその場では出さない", not any("らしい" in t for t in app.texts), app.texts)
app.player.current_area = "0"
app.texts = []
area_hook(lambda self, *a: None, type("AM", (), {"app": app})())
check("次に着いたとき収まった一言", any("どこかへ流れていったらしい" in t for t in app.texts), app.texts)
app.texts = []
area_hook(lambda self, *a: None, type("AM", (), {"app": app})())
check("一言は1度だけ", not app.texts, app.texts)
bucket = bucket_store.load(key)
again = rules.start(bucket, 200, "0", "始まりの町", rules.KIND_BY_KEY["unrest"], FixedRng(0.0))
again["status"] = rules.ACTIVE
bucket_store.save(key)
app.texts = []
area_hook(lambda self, *a: None, type("AM", (), {"app": app})())
check("依頼がまだなら、着いたときにギルドへの案内を添える", any("人手を求める依頼" in t for t in app.texts),
      app.texts)
again["quest"] = "99"
bucket_store.save(key)
app.texts = []
area_hook(lambda self, *a: None, type("AM", (), {"app": app})())
check("依頼が出た後は案内を添えない", app.texts and not any("人手を求める依頼" in t for t in app.texts),
      app.texts)
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] 依頼を作らせる間に別のセーブが開かれた")
module, ctx, app = fresh()
bucket_store = module._store()["worlds"]
key = bucket_store.playthrough(app)
bucket = bucket_store.load(key)
ev = rules.start(bucket, 100, "0", "始まりの町", rules.KIND_BY_KEY["outlaws"], FixedRng(0.0))
ev["status"] = rules.ACTIVE
bucket_store.save(key)


def generate_after_load(self):
    self.app.world = copy.copy(self.app.world)      # 読み込みのたびに作り直される世界の実体
    plain_generate(self)


DisplayQuestChoice.generate_random_quest = generate_after_load
real_leave, ui.Screen.busy_leave = ui.Screen.busy_leave, lambda self, app: BUSY.append("leave")
del BUSY[:]
app.texts, app.is_button_enabled = [], True
try:
    result = ctx.hook("__main__:DisplayQuestChoice.execute")(lambda self, *a: self.execute(*a), DisplayQuestChoice(app),
                                                             "クエスト掲示板")
finally:
    DisplayQuestChoice.generate_random_quest, ui.Screen.busy_leave = plain_generate, real_leave
check("出来事の依頼にしない", "50" in app.world.quests and not rules.live_in(bucket_of(module, app), "0").get("quest"),
      bucket_of(module, app))
check("掲示板も一言も出さず、待機表示だけを解く", result is None and not app.texts and BUSY == ["on", "leave"]
      and not getattr(app, "chosen", None), (result, app.texts, BUSY))
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] ほかの冒険者が片付けたら終わる（窓口 quest_claims）")
from instantale_modloader import quest_claims  # noqa: E402
quest_claims.reset()
module, ctx, app = fresh()
bucket_store = module._store()["worlds"]
key = bucket_store.playthrough(app)
bucket = bucket_store.load(key)
ev = rules.start(bucket, 100, "0", "始まりの町", rules.KIND_BY_KEY["outlaws"], FixedRng(0.0))
ev["status"] = rules.ACTIVE
bucket_store.save(key)
DisplayQuestChoice.prompts = []
ctx.hook("__main__:DisplayQuestChoice.execute")(lambda self, *a: self.execute(*a), DisplayQuestChoice(app),
                                                "クエスト掲示板")
rival_quest = rules.live_in(bucket_of(module, app), "0")["quest"]
urgent = quest_claims.urgent(app)
check("困り事の依頼を急ぎとして窓口に置く", [(r["quest"], r["area"], r["owner"]) for r in urgent]
      == [(rival_quest, "0", "338_town_incidents")] and "（" in urgent[0]["why"]
      and (urgent[0]["kind"], urgent[0]["note"]) == ("街の出来事", "放っておくと、さらに悪くなる"), urgent)
with_stage = rules.live_in(bucket_of(module, app), "0")
stage_was, with_stage["stage"] = with_stage["stage"], rules.last_stage(with_stage)
check("最後の段では、これ以上悪くならないことを添える", quest_claims.urgent(app)[0]["note"]
      == "いまがいちばん悪い。依頼を片付ければ収まる", quest_claims.urgent(app))
with_stage["stage"] = stage_was
held, release = threading.Event(), threading.Event()


def hold_lock():
    with bucket_store.lock:                 # 別のスレッドが控えを書いている最中
        held.set()
        release.wait(5)


holder = threading.Thread(target=hold_lock)
holder.start()
held.wait(5)
started = time.monotonic()
urgent = quest_claims.urgent(app)
release.set()
holder.join(5)
check("ほかのスレッドが錠を持っていても待たず、写しで答える", time.monotonic() - started < 1
      and [r["quest"] for r in urgent] == [rival_quest], urgent)


class Owner:
    def superseded(self):
        return False


claim_rows = [{"quest": rival_quest, "area": "0", "title": "依頼", "by": "ガラン", "state": quest_claims.DONE,
               "day": 120}]
quest_claims.declare("another_mod", Owner(), lambda app_: claim_rows)
elapse(ctx, app, 1)
ev = rules.events_of(bucket_of(module, app))[0]
check("ほかの冒険者が片付けたので終わる", ev["status"] == rules.ENDED and ev["end_by"] == rules.END_RIVAL, ev)
check("片付けられた出来事の依頼は世界から片付ける（片付けた側の MOD を外しても掲示板に戻らない）",
      rival_quest not in app.world.quests and rival_quest not in app.save_data_dict["quests"],
      sorted(app.world.quests))
check("片付けた人の名前を出来事に残す", ev.get("end_by_name") == "ガラン", ev)
check("いまいる街なら一言", any("ガラン" in t for t in app.texts), app.texts)
check("終わった出来事は急ぎに置かない", quest_claims.urgent(app) == [], quest_claims.urgent(app))
claim_rows[0]["by"] = "別の冒険者"
check("終わった欄は終えたときの名前で書く", rules.ended_words(ev) == "冒険者のガランが解決した",
      rules.ended_words(ev))
check("名前の無い古い出来事は「ほかの冒険者」", rules.ended_words({"end_by": rules.END_RIVAL})
      == "ほかの冒険者が解決した")
quest_claims.reset()

print("[流れ] LLM の文と、合わないときの引き直し")
answers = [{"fits": "いいえ"}, {"fits": "はい", "name": "黒い咳", "arrive_1": "咳が聞こえる。",
                                "rumor": "灰の都で黒い咳が流行っているらしい。"}]
saved = (llm.create_structure, llm.ask)
llm.create_structure = lambda *a, **k: object()
llm.ask = lambda *a, **k: answers.pop(0) if answers else None
try:
    module, ctx, app = fresh(USE_LLM=True)
    elapse(ctx, app, 0)
    elapse(ctx, app, 30)
    ev = rules.events_of(bucket_of(module, app))[0]
    check("合わないと言われたら別の種類で書かせ直す", len(ev["tries"]) == 2
          and ev["tries"][0] != ev["tries"][1], ev["tries"])
    check("LLM の呼び名で始まる", ev["status"] == rules.ACTIVE and ev["text"].get("name") == "黒い咳", ev)

    module, ctx, app = fresh(USE_LLM=True)
    app.world_dict["world_data"] = {"world_name": "出来事の検査世界"}     # 周回の鍵を世界×主人公にする
    elapse(ctx, app, 0)

    def load_another_save(*_a, **_k):
        app.save_data_dict["player_data"]["name"] = "別の主人公"      # 答えを待つ間に別のセーブを読んだ
        return {"fits": "はい", "name": "別の世界で書いた名前"}

    llm.ask = load_another_save
    elapse(ctx, app, 30)
    app.save_data_dict["player_data"]["name"] = "検査の主人公"
    ev = rules.events_of(bucket_of(module, app))[0]
    check("答えを待つ間に別のセーブを読んだら書かず、答え待ちのまま残す（読み込み直したら頼み直す）",
          ev["status"] == rules.PENDING and not ev.get("text"), ev)
finally:
    llm.create_structure, llm.ask = saved

print("[流れ] 表から消した出来事は収まった扱いで片付ける")
module, ctx, app = fresh()
bucket_store = module._store()["worlds"]
key = bucket_store.playthrough(app)
bucket = bucket_store.load(key)
gone = rules.start(bucket, 100, "0", "始まりの町", rules.KIND_BY_KEY["outlaws"], FixedRng(0.0))
gone["status"] = rules.ACTIVE
gone["kind"] = "deleted_kind"
waiting = rules.start(bucket, 100, "1", "灰の都", rules.KIND_BY_KEY["influx"], FixedRng(0.0))
waiting["kind"] = "deleted_too"
bucket_store.save(key)
DisplayQuestChoice.prompts = []
ctx.hook("__main__:DisplayQuestChoice.execute")(lambda self, *a: self.execute(*a), DisplayQuestChoice(app),
                                                "クエスト掲示板")
check("掲示板を開いても落ちない（依頼は作らない）", not ctx.errors and not DisplayQuestChoice.prompts, ctx.errors)
module.ROLL_PERCENT = 0
elapse(ctx, app, 1)
events = {event["id"]: event for event in rules.events_of(bucket_of(module, app))}
check("進行中は自然に収まった扱いで終える", events[gone["id"]]["status"] == rules.ENDED
      and events[gone["id"]]["end_by"] == rules.END_NATURAL, events.get(gone["id"]))
check("文を書かせる前のものは捨てる", waiting["id"] not in events, sorted(events))
check("エラーなし", not ctx.errors, ctx.errors)
ui.current_quest_id = ui_current

print("[流れ] ほかの MOD から読む・動かす（窓口 town_events）")
module, ctx, app = fresh()
bucket_store = module._store()["worlds"]
key = bucket_store.playthrough(app)
bucket = bucket_store.load(key)
check("出来事が無ければ None", town_events.current(app, "0") is None)
check("出来事が無ければ頼みも受けない", town_events.nudge(app, "0", -1, "test") is None)
ev = rules.start(bucket, 100, "0", "始まりの町", rules.KIND_BY_KEY["epidemic"], FixedRng(0.0))
ev["status"] = rules.ACTIVE
ev["stage"] = 2
bucket_store.save(key)
found = town_events.current(app, "0")
check("いま効いている出来事を答える", found is not None and found["kind"] == "epidemic" and found["good"] is False
      and found["stage"] == 2 and found["last_stage"] == 3 and found["tone"] == "bad"
      and found["by"] == module.OWNER and found["name"], found)
check("よその街は None", town_events.current(app, "1") is None)
texts = len(app.texts)
result = town_events.nudge(app, "0", -1, "test")
check("収まる側へ1段動かす", result is not None and result["stage"] == 1 and result["ended"] is False
      and bucket_of(module, app)["events"][0]["stage"] == 1, result)
check("収まる方へ向かったと知らせる", any("収まる方へ" in t for t in app.texts[texts:]), app.texts[texts:])
texts = len(app.texts)
result = town_events.nudge(app, "0", 1, "test")
check("悪くなる側へ1段動かすと知らせる", result is not None and result["stage"] == 2
      and any("悪い方へ" in t for t in app.texts[texts:]), (result, app.texts[texts:]))
town_events.nudge(app, "0", -1, "test")
texts = len(app.texts)
result = town_events.nudge(app, "0", -1, "test")
ended = bucket_of(module, app)["events"][0]
check("さらに戻すと収まる", result is not None and result["ended"] is True and ended["status"] == rules.ENDED
      and ended["end_by"] == rules.END_PLAYER, (result, ended))
check("収まったと知らせる", any("収まるだろう" in t for t in app.texts[texts:]), app.texts[texts:])
check("収まった後は答えない", town_events.current(app, "0") is None)
fine = rules.start(bucket_of(module, app), 300, "1", "灰の都", rules.KIND_BY_KEY["harvest"], FixedRng(0.0))
fine["status"] = rules.ACTIVE
bucket_store.save(key)
texts = len(app.texts)
result = town_events.nudge(app, "1", 1, "test")
check("良い出来事の段は動かすが、困り事の向きの文は出さない", result is not None and result["stage"] == 2
      and not any("方へ" in t for t in app.texts[texts:]), (result, app.texts[texts:]))
check("エラーなし", not ctx.errors, ctx.errors)

# ================================================================ 設定画面（窓は開かない）
print("[設定画面] 見本の行と様子の文")
tool = load(MOD_NAME + "_tool", os.path.join(MOD_DIR, "tool.py"))
sample = "\n".join(tool.preview_lines({"WINDOW_DAYS": "あいまい", "WINDOW_EFFECTS": "言葉",
                                       "PRICE_STRENGTH_PERCENT": "100", "STAGE_DAYS": "60",
                                       "SETTLE_DAYS": "90"}))
check("見本はいまの欄の値で描く（あいまい・言葉）", "長く続いている" in sample and "値上がり" in sample
      and "発生から" not in sample, sample)
sample = "\n".join(tool.preview_lines({"WINDOW_EFFECTS": "出さない", "STAGE_DAYS": "x"}))
check("打ちかけの値でも落ちない・影響を出さない", "影響" not in sample and "発生から" in sample, sample)
check("設定画面が扱う項目は宣言と同じ", sorted(tool.setting_keys()) == sorted(
    json.load(io.open(os.path.join(MOD_DIR, "mod.json"), encoding="utf-8"))["settings"]),
    tool.setting_keys())
described = tool.describe({"events": [dict(e) for e in tool.SAMPLE_EVENTS], "next_roll_day": None,
                           "cooldown": {"2": 600}}, {})
check("様子の文", "まだ数え始めていない" in described and "土地2（600日目まで）" in described
      and "感染症の流行" in described, described)

# ================================================================ 窓口
print("[窓口] 店の1行・ロードの突き合わせ・画面の開け閉めはローダの窓口に預ける")
from instantale_modloader import loads as loader_loads, shopping as loader_shopping  # noqa: E402
module, ctx, app = fresh()
check("店に入る前の1行は窓口 shopping の ENTER", module.OWNER in loader_shopping.owners(loader_shopping.ENTER),
      loader_shopping.owners(loader_shopping.ENTER))
check("ロードの突き合わせは loads.on_settled（人物が揃うのを待つ判断はローダ）",
      module.OWNER in loader_loads.settled_owners(), loader_loads.settled_owners())
elapse(ctx, app, 0)
elapse(ctx, app, 30)
started = rules.events_of(bucket_of(module, app))
check("店の確かめに使う出来事が起きた", len(started) == 1, started)
if started:
    app.player.current_area = started[0]["area"]
    expected = rules.shop_text(started[0], module.PRICE_STRENGTH_PERCENT)
    app.texts[:] = []
    shop = type("ShoppingStartManagerRemake", (), {"app": app})()
    opened = ctx.hook(loader_shopping.TARGETS[loader_shopping.ENTER])(lambda self, *a: "opened", shop)
    check("店の1行は段の値段の向きの文（動いていなければ出さない）、戻り値は素のまま",
          opened == "opened" and app.texts == ([expected] if expected else []), (opened, app.texts, expected))
    app.player.current_area = "0"
module._store()["view"] = None
opened_views = []


class _View:
    def dismiss(self):
        opened_views.append("closed")


_open_window = module.window.open_window
module.window.open_window = lambda app_, model, write=None, on_dismiss=None: opened_views.append("open") or _View()
press_icon = hudicons._store()["icons"][module.ICON_KEY]["on_press"]
press_icon(app)
press_icon(app)
check("アイコンを押すと開き、もう一度押すと閉じる（panels.Toggle）",
      opened_views == ["open", "closed"] and module._store()["view"] is None, opened_views)
module.window.open_window = _open_window
check("エラーなし", not ctx.errors, ctx.errors)

# ================================================================ ローダの部品
print("[ローダ] ui.remove_quest は5か所から消す")
app = InstantaleApp()
APP = app
DisplayQuestChoice(app).generate_random_quest()
gone = ui.remove_quest(app, "50")
check("5か所", sorted(gone) == sorted(["world.quests", "save_data_dict.quests", "Area.quests",
                                       "world.areas", "save_data_dict.areas"]), gone)
app.next_quest = 60
DisplayQuestChoice(app).generate_random_quest()
app.save_data_dict["areas"]["160"]["size"] = "town"
gone = ui.remove_quest(app, "60")
check("指す土地が街なら土地は残す", "world.areas" not in gone and "160" in app.world.areas, gone)
check("無い依頼は何もしない", ui.remove_quest(app, "999") == [])

print("[ローダ] hudicons の並べ方")
xs = hudicons.positions(0.07, 5, 396.0, 40.0)
check("左右の余白が同じ・等間隔", abs(xs[0] - 0.07) < 1e-9 and abs((1 - xs[-1] - 40 / 396.0) - 0.07) < 1e-9
      and abs((xs[1] - xs[0]) - (xs[4] - xs[3])) < 1e-9, xs)
check("1980 幅の間は約 35px", 34 < (xs[1] - xs[0]) * 396 - 40 < 36, (xs[1] - xs[0]) * 396 - 40)
check("幅が決まっていなければ並べない", hudicons.positions(0.07, 5, 0, 40) == [])
spans = [(12.0, 36.0), (3.0, 37.0), (3.0, 37.0), (3.0, 37.0), (4.0, 36.0)]
xs = hudicons.optical_positions(spans, 396.0, 27.7 + 12.0, 40.0)
seen = [(x * 396 + a, x * 396 + b) for x, (a, b) in zip(xs, spans)]
gaps = [round(seen[i + 1][0] - seen[i][1], 6) for i in range(4)]
check("見えている部分どうしの間が等しい", len(set(gaps)) == 1, gaps)
check("見えている部分の左右の余白が等しい", abs(seen[0][0] - (396 - seen[-1][1])) < 1e-6, seen)
pixels = bytearray(4 * 4 * 2)
for x, light in ((1, 200), (2, 30)):
    for y in range(2):
        at = (y * 4 + x) * 4
        pixels[at:at + 4] = bytes((light, light, light, 255))
check("暗いドットは見えている部分に数えない", hudicons.ink_columns(pixels, 4, 2) == (1, 2),
      hudicons.ink_columns(pixels, 4, 2))

print("[英語] 画面の文は lang/en.json で引ける")
from instantale_modloader import i18n  # noqa: E402

view = module.window
check("ウィンドウの文の原文は incidents.VIEW_WORDS と同じ鍵・同じ原文",
      dict(view.VIEW_WORDS, goods_sep=view.GOODS_SEP) == rules.VIEW_WORDS,
      set(rules.VIEW_WORDS.items()) ^ set(dict(view.VIEW_WORDS, goods_sep=view.GOODS_SEP).items()))
with io.open(os.path.join(MOD_DIR, rules.DEFAULT_FILE), encoding="utf-8") as fh:
    table_rows = json.load(fh)
table_words = {"自然に収まった", "収まる", "悪化する", "移る"} | set(rules.STAGE_NAMES.values())
for row in table_rows:
    table_words |= {row[name] for name in ("end", "ended") if row.get(name)}
    for stage in row["stages"]:
        table_words |= {stage[name] for name in ("name", "into") if stage.get(name)}
check("同梱の表の段の名前・言い方は全部 TABLE_WORDS にある", table_words <= set(view.TABLE_WORDS),
      table_words - set(view.TABLE_WORDS))
win_events = [{"id": 1, "area": "0", "area_name": "始まりの町", "kind": "epidemic", "stage": 2,
               "status": rules.ACTIVE, "started": 100, "stage_day": 160, "quest": "57", "text": {}},
              {"id": 2, "area": "1", "area_name": "灰の都", "kind": "influx", "stage": 1,
               "status": rules.ACTIVE, "started": 170, "stage_day": 170, "quest": None, "text": {}},
              {"id": 3, "area": "2", "area_name": "北の村", "kind": "unrest", "stage": 3,
               "status": rules.ENDED, "started": 10, "stage_day": 50, "ended": 150,
               "end_by": rules.END_NATURAL, "text": {}}]
win_rival = {"57": {"state": "aiming", "by": "ガラン"}}


def win_model(**options):
    return rules.view_model(win_events, 175, win_rival, stage_days=60, settle_days=90, ended_days=360,
                            here="0", words=view.view_words(), term=view.table_word, **options)


plain = rules.view_model(win_events, 175, win_rival, stage_days=60, settle_days=90, ended_days=360, here="0")
check("日本語では訳を渡しても結果が同じ", win_model() == plain, (win_model(), plain))
with i18n.override("en"):
    en = win_model()
    en_vague = win_model(in_words=True, effects=rules.EFFECTS_WORDS)
    solved = module.t(module.SOLVED_TEXT, town="始まりの町", name="感染症の流行")
    marked = module.t(module.QUEST_MARK)
    title = module.t(module.VIEW_TITLE)
first = en["cards"][0]
check("英語: 段の名前と目盛り", first["stage_name"] == "Worsening"
      and first["stages"] == ["Signs", "Worsening", "Severe"], first)
check("英語: 日数の行", first["days"] == "75 days since it began. It worsens in about 45 days.", first["days"])
check("英語: 影響の行", "".join(text for text, _ in first["effects"])
      == "Medicine buy price +50%, Food buy price +20%", first["effects"])
check("英語: ライバルの依頼の行", first["quest"] == ("Being worked on by ガラン, an adventurer.", rules.QUEST_RIVAL),
      first["quest"])
check("英語: 依頼がまだの行", en["cards"][1]["quest"][0]
      == "Not posted yet (it appears when you open the board at the town's guild).", en["cards"][1]["quest"])
check("英語: 終わったもの", en["ended"] == [{"when": "25d ago", "town": "北の村", "name": "騒乱",
                                         "how": "Settled on its own", "by": rules.END_NATURAL}], en["ended"])
check("英語: 現在地の添え", en["here"] == " (感染症の流行 under way in this town)", en["here"])
check("英語: あいまいな日付と言葉の影響", en_vague["cards"][0]["days"]
      == "Going on for a long time. Perhaps it worsens in a while."
      and "".join(text for text, _ in en_vague["cards"][0]["effects"])
      == "Medicine buy price up, Food buy price up", en_vague["cards"][0])
check("英語: 物語欄の文・掲示板の印・アイコンの名前",
      solved == "That should put an end to 感染症の流行 in 始まりの町." and marked == " (Town incident)"
      and title == "Town Incidents", (solved, marked, title))
check("英語: 足した出来事の語は書いたまま", view.table_word("独自の段") == "独自の段")

print("[英語] 表の文は incidents.default.en.json を重ね、数と控えは日本語の表のまま")
module, ctx, app = fresh()
inc = module.incidents
epi = inc.KIND_BY_KEY["epidemic"]
en_epi = inc.localized(epi, "en")
check("同梱の英語の文の表を読んだ（18種類とも）",
      set(inc.KIND_TEXTS.get("en", {})) == {kind["key"] for kind in inc.KINDS}, sorted(inc.KIND_TEXTS.get("en", {})))
check("英語: 呼び名・段の名前・依頼の中身を重ねる", en_epi["name"] == "Epidemic"
      and en_epi["stages"] == ("Signs", "Worsening", "Severe")
      and en_epi["quest"].startswith("a quest to track down"), en_epi)
check("英語: 数・段の調子・品の種類は日本語の表のまま",
      all(en_epi[name] == epi[name] for name in epi if name not in inc.TEXT_FIELDS + ("stages", "arrive")),
      {name: (en_epi[name], epi[name]) for name in epi if en_epi[name] != epi[name]})
check("日本語と表に無い言語は重ねない", inc.localized(epi) is epi and inc.localized(epi, "ja") is epi
      and inc.localized(epi, "zh") is epi)
check("日本語の表に依頼が無い出来事には英語の依頼も重ねない",
      inc.localized(dict(epi, quest=None), "en")["quest"] is None)
check("段の数が違う出来事には段の名前を重ねない",
      inc.localized(dict(epi, stages=("一",), arrive=("a",)), "en")["stages"] == ("一",))
en_ev = {"kind": "epidemic", "stage": 2, "area_name": "始まりの町", "text": {}}
check("英語: 概要は頭を大文字にしてピリオドで終える", inc.text_of(en_ev, "summary", "en")
      == "A disease is spreading through the town and people are falling ill.", inc.text_of(en_ev, "summary", "en"))
check("英語: 噂に街の名前を埋める", inc.text_of(en_ev, "rumor", "en")
      == "They say a disease is going around 始まりの町 and people are falling ill one after another.",
      inc.text_of(en_ev, "rumor", "en"))
check("英語: 街の名前が無ければ that town", "around that town" in inc.text_of(dict(en_ev, area_name=""), "rumor", "en"))
check("英語: 着いたときの文と段の名前", inc.arrive_text(en_ev, "en")
      == "One person after another is falling ill, and the streets are nearly empty."
      and inc.stage_label(en_ev, "en") == "Worsening", (inc.arrive_text(en_ev, "en"), inc.stage_label(en_ev, "en")))
check("日本語の文は変わらない", inc.text_of(en_ev, "summary") == epi["what"] + "。"
      and inc.arrive_text(en_ev) == epi["arrive"][1] and inc.stage_label(en_ev) == "悪化")
check("LLM が書いた文は英語の世界でもそのまま", inc.text_of(dict(en_ev, text={"name": "Black Cough"}), "name", "en")
      == "Black Cough")
marked = dict(en_ev)
inc.mark_stage(marked)
check("控えの段の名前は原文のまま（339_ が読む）", marked["stage_name"] == "悪化", marked)
en_dir = os.path.join(OUT_DIR, "kinds_en")
if os.path.isdir(en_dir):
    shutil.rmtree(en_dir)
os.makedirs(os.path.join(en_dir, rules.EXTRA_DIRNAME))
for name in (rules.DEFAULT_FILE, rules.TEXTS_FILE.format(lang="en")):
    shutil.copy(os.path.join(MOD_DIR, name), os.path.join(en_dir, name))
with io.open(os.path.join(en_dir, rules.EXTRA_DIRNAME, "renamed.json"), "w", encoding="utf-8") as fh:
    fh.write(json.dumps({"key": "epidemic", "name": "大疫", "what": "x", "quest": "q",
                         "stages": [{"name": "一", "tone": "bad", "arrive": "a"}]}, ensure_ascii=False))
saved_kinds = list(rules.KINDS)
rules.reload_kinds(en_dir)
check("kinds\\ で呼び名を替えた出来事には英語の文を重ねない（ほかは重ねる）",
      "epidemic" not in rules.KIND_TEXTS["en"] and "influx" in rules.KIND_TEXTS["en"], sorted(rules.KIND_TEXTS["en"]))
shutil.rmtree(os.path.join(en_dir, rules.EXTRA_DIRNAME))
user_texts = os.path.join(en_dir, rules.USER_TEXTS_FILE.format(lang="en"))
check("手元版の名前は同梱の名前から .default を抜いたもの（gui.user_name の規則）",
      rules.USER_TEXTS_FILE.format(lang="en") == rules.TEXTS_FILE.format(lang="en").replace(".default.", ".", 1))
with io.open(user_texts, "w", encoding="utf-8") as fh:
    fh.write(json.dumps([{"key": "influx", "name": "Crowds"}], ensure_ascii=False))
problems = rules.reload_kinds(en_dir)
check("手元の英語の文の表（incidents.en.json）があればそちらを読む",
      rules.KIND_TEXTS["en"].get("influx", {}).get("name") == "Crowds" and "epidemic" not in rules.KIND_TEXTS["en"]
      and not problems, (rules.KIND_TEXTS["en"], problems))
with io.open(user_texts, "w", encoding="utf-8") as fh:
    fh.write("{ broken")
problems = rules.reload_kinds(en_dir)
check("手元の英語の文の表が読めなければ同梱の表で動かし、理由を残す",
      rules.KIND_TEXTS["en"].get("epidemic", {}).get("name") == "Epidemic"
      and any("incidents.default.en.json を使う" in p for p in problems), problems)
os.remove(user_texts)
with io.open(os.path.join(en_dir, rules.USER_FILE), "w", encoding="utf-8") as fh:
    fh.write(json.dumps([{"key": "influx", "name": "人の流入", "what": "x", "quest": "q",
                          "stages": [{"name": "一", "tone": "bad", "arrive": "a"}]}], ensure_ascii=False))
rules.reload_kinds(en_dir)
check("手元の incidents.json で動くときは英語の文を重ねない", not rules.KIND_TEXTS.get("en"), rules.KIND_TEXTS)
rules.use_kinds(saved_kinds)
rules.KIND_TEXTS.clear()
shutil.rmtree(en_dir)

print("[英語] 会話の文脈・情景・依頼の生成の頼みは英語の文")
bucket_store = module._store()["worlds"]
key = bucket_store.playthrough(app)
bucket = bucket_store.load(key)
ev = inc.start(bucket, 100, "0", "始まりの町", inc.KIND_BY_KEY["epidemic"], FixedRng(0.0))
ev["status"] = inc.ACTIVE
ev["stage"] = 2
other_town = inc.start(bucket, 100, "1", "灰の都", inc.KIND_BY_KEY["influx"], FixedRng(0.0))
other_town["status"] = inc.ACTIVE
other_town["stage"] = 2
bucket_store.save(key)
note_fn = None
for entry in modnpc.registry().values():
    for layer in entry.get("layers") or []:
        if layer.get("owner") == module.OWNER and callable(layer.get("notes")):
            note_fn = layer["notes"]
seen = {}
with i18n.override("en"):
    en_note = note_fn({"app": app, "npc_id": "1"}) or ""
    ctx.hook("scripts.llm.llm_manager:narrator")(lambda *a, **k: seen.update(args=a), "w", "s", "主人公")
ja_note = note_fn({"app": app, "npc_id": "1"}) or ""
check("英語: その土地の出来事と、よその街の噂", en_note
      == "Right now, \"Epidemic\" is happening in this land (Worsening). "
         "One person after another is falling ill, and the streets are nearly empty.\n"
         "Rumor: They say crowds of people from elsewhere are pouring into 灰の都.", en_note)
check("日本語の文脈は変わらない", ja_note.startswith("いまこの土地では「感染症の流行」が起きている（悪化）。")
      and "噂: " in ja_note, ja_note)
check("英語: 情景の素材の見出しはゲームの英語の角括弧の形",
      seen["args"][2].endswith("\n\n[Situation in This Land] Epidemic (Worsening). "
                               "One person after another is falling ill, and the streets are nearly empty."), seen)
board = ctx.hook("__main__:DisplayQuestChoice.execute")
DisplayQuestChoice.prompts = []
app.is_button_enabled = True
with i18n.override("en"):
    board(lambda self, *a: self.execute(*a), DisplayQuestChoice(app), "クエスト掲示板")
check("英語: 依頼の生成の頼み（句点を重ねない）", DisplayQuestChoice.prompts and DisplayQuestChoice.prompts[-1].endswith(
    "\n\n[What Is Happening in This Town Now] Epidemic (Worsening): "
    "a disease is spreading through the town and people are falling ill.\n"
    "Make this quest about the following: a quest to track down and cut off the source of the disease "
    "spreading through this town."), DisplayQuestChoice.prompts)
check("エラーなし", not ctx.errors, ctx.errors)

print("[英語] 文を書かせる頼みの長さと言語、受け取る長さ、英語の「No.」")
long_line = "Coughing echoes from every shuttered window, and the healers' doors stay barred " \
            "while the bells toll for the dead."                         # 90字を超え 220字に収まる
answers = [{"fits": "No."}, {"fits": "Yes", "name": "The Grey Cough", "arrive_1": long_line}]
asked = []
saved = (llm.create_structure, llm.ask)
llm.create_structure = lambda *a, **k: object()
llm.ask = lambda _ctx, _manager, messages, **k: asked.append(messages) or (answers.pop(0) if answers else None)
try:
    module, ctx, app = fresh(USE_LLM=True)
    with i18n.override("en"):
        elapse(ctx, app, 0)
        elapse(ctx, app, 30)
    ev = rules.events_of(bucket_of(module, app))[0]
    check("英語: 「No.」は合わない側に読んで引き直す", len(ev["tries"]) == 2, ev["tries"])
    check("英語: 呼び名と文をそのまま受け取る", ev["text"].get("name") == "The Grey Cough"
          and ev["text"].get("arrive_1") == long_line and len(long_line) > module.LINE_CHARS, ev["text"])
    prompt = asked[0][-1]["content"] if asked else ""
    check("英語: 頼みの長さの句を英語の長さにする", "呼び名。30字まで" in prompt and "常体、150字まで" in prompt
          and "12字まで" not in prompt and "60字まで" not in prompt, prompt)
    check("英語: 頼みの末尾に書く言語の指示", prompt.rstrip().endswith(llm.language_rule("en").strip()), prompt[-200:])
    answers[:] = [{"fits": "はい", "name": "The Grey Cough", "arrive_1": long_line}]
    asked[:] = []
    module, ctx, app = fresh(USE_LLM=True)
    elapse(ctx, app, 0)
    elapse(ctx, app, 30)
    ev = rules.events_of(bucket_of(module, app))[0]
    prompt = asked[0][-1]["content"] if asked else ""
    check("日本語: 頼みは「12字まで」「60字まで」のまま、言語の指示を足さない",
          "呼び名。12字まで" in prompt and "常体、60字まで" in prompt and "30字まで" not in prompt
          and asked[0] == [{"role": "user", "content": prompt}]
          and llm.language_rule("en").strip() not in prompt, prompt[-200:])
    check("日本語: 90字を超える文も捨てずに受け取る", ev["text"].get("arrive_1") == long_line, ev["text"])
finally:
    llm.create_structure, llm.ask = saved

print("[字数] 上限を超えた答えも捨てずに控えと画面へ全文、プロンプトに入れるときだけ言語ごとの上限で切る")
hollow = "The Hollow Choir: Crowspire's Restless Dead Voices"      # 英語の実機で捨てられ、表の名前に替わった 50字
long_arrive = " ".join(["Pale shapes drift between the gravestones at dusk, and the choir's wordless hymn "
                        "seeps through every shutter until the townsfolk stop their ears and pray."] * 2)
long_rumor = " ".join(["They say the dead of 灰の都 sing in the bell tower every night, "
                       "and nobody who climbs the stairs to listen comes back the same."] * 2)
long_quest = " ".join(["a quest to climb Crowspire, find whatever keeps the restless dead singing "
                       "in the old chapel, and lay them to rest before the hymn spreads."] * 2) + "."
runaway = "again " * 400
check("検査の文は英語の上限を超える", len(hollow) > module.NAME_CHARS_BY_LANGUAGE["en"]
      and min(len(long_arrive), len(long_rumor), len(long_quest)) > module.LINE_CHARS_BY_LANGUAGE["en"],
      (len(hollow), len(long_arrive), len(long_rumor), len(long_quest)))
answers = [{"fits": "Yes", "name": hollow, "arrive_1": long_arrive, "summary_1": "line one\n  line two",
            "settled": runaway}]
captured = []
saved = (llm.create_structure, llm.ask, module.window.open_window)
llm.create_structure = lambda *a, **k: object()
llm.ask = lambda *a, **k: answers.pop(0) if answers else None
try:
    module, ctx, app = fresh(USE_LLM=True)
    module.window.open_window = lambda app_, model, write=None, on_dismiss=None: captured.append(model) or _View()
    with i18n.override("en"):
        elapse(ctx, app, 0)
        elapse(ctx, app, 30)
        ev = rules.events_of(bucket_of(module, app))[0]
        hudicons._store()["icons"][module.ICON_KEY]["on_press"](app)
    check("英語: 上限を超えた呼び名を捨てずに控えに全文", ev["text"].get("name") == hollow, ev["text"])
    check("英語: 上限を超えた文も控えに全文", ev["text"].get("arrive_1") == long_arrive, ev["text"])
    check("改行と空白の並びは1つの空白に畳む", ev["text"].get("summary_1") == "line one line two", ev["text"])
    keep = module.LINE_CHARS_BY_LANGUAGE["en"] * module.KEEP_TIMES
    check("暴走した答えは言語ごとの上限の数倍で切る（捨てない）",
          ev["text"].get("settled") == runaway.strip()[:keep] + "…", len(ev["text"].get("settled") or ""))
    check("英語: ウィンドウの札の名前は全文", captured and captured[-1]["cards"]
          and captured[-1]["cards"][0]["name"] == hollow, captured[-1]["cards"] if captured else captured)
    check("英語: 着いた街の物語欄の文は全文", long_arrive in app.texts, app.texts)
finally:
    llm.create_structure, llm.ask, module.window.open_window = saved

module, ctx, app = fresh(ROLL_PERCENT=0)
inc = module.incidents
bucket_store = module._store()["worlds"]
key = bucket_store.playthrough(app)
bucket = bucket_store.load(key)
local_ev = inc.start(bucket, 100, "0", "始まりの町", inc.KIND_BY_KEY["epidemic"], FixedRng(0.0))
local_ev.update(status=inc.ACTIVE, stage=1, text={"name": hollow, "arrive_1": long_arrive, "quest": long_quest})
far_ev = inc.start(bucket, 100, "1", "灰の都", inc.KIND_BY_KEY["influx"], FixedRng(0.0))
far_ev.update(status=inc.ACTIVE, stage=2, text={"rumor": long_rumor})
bucket_store.save(key)
note_fn = None
for entry in modnpc.registry().values():
    for layer in entry.get("layers") or []:
        if layer.get("owner") == module.OWNER and callable(layer.get("notes")):
            note_fn = layer["notes"]
name_cut = hollow[:module.NAME_CHARS_BY_LANGUAGE["en"]] + "…"
line_cut = module.LINE_CHARS_BY_LANGUAGE["en"]
seen = {}
DisplayQuestChoice.prompts = []
app.is_button_enabled = True
with i18n.override("en"):
    en_note = note_fn({"app": app, "npc_id": "1"}) or ""
    ctx.hook("scripts.llm.llm_manager:narrator")(lambda *a, **k: seen.update(args=a), "w", "s", "主人公")
    ctx.hook("__main__:DisplayQuestChoice.execute")(lambda self, *a: self.execute(*a), DisplayQuestChoice(app),
                                                    "クエスト掲示板")
check("英語: 会話の文脈の呼び名・情景・噂は 48字・220字で切る",
      name_cut in en_note and hollow not in en_note and long_arrive[:line_cut] + "…" in en_note
      and long_rumor[:line_cut] + "…" in en_note and long_rumor not in en_note, en_note)
profile = seen.get("args", ("", "", ""))[2]
check("英語: 情景の素材も切る", name_cut in profile and long_arrive[:line_cut] + "…" in profile
      and long_arrive not in profile, profile[-400:])
brief = DisplayQuestChoice.prompts[-1] if DisplayQuestChoice.prompts else ""
check("英語: 依頼の生成の頼みも切る（句点を外してから切る）", name_cut in brief
      and long_quest.rstrip(".")[:line_cut] + "…." in brief, brief[-500:])
check("英語: 掲示板の知らせの名前は全文", any(hollow in text for text in app.texts), app.texts)
check("控えは切らないまま", rules.text_of(rules.event_by_id(bucket_of(module, app), local_ev["id"]), "name") == hollow)

ja_name = "烏の尖塔に夜ごと響く眠らぬ死者たちの嘆きの聖歌"
check("検査の名前は日本語の上限を超える", len(ja_name) > module.NAME_CHARS, len(ja_name))
bucket = bucket_store.load(key)
rules.event_by_id(bucket, local_ev["id"])["text"]["name"] = ja_name
bucket_store.save(key)
ja_note = note_fn({"app": app, "npc_id": "1"}) or ""
check("日本語: 会話の文脈の呼び名は 20字で切る",
      "「{}…」".format(ja_name[:module.NAME_CHARS]) in ja_note and ja_name not in ja_note, ja_note)
captured = []
saved_open = module.window.open_window
module.window.open_window = lambda app_, model, write=None, on_dismiss=None: captured.append(model) or _View()
try:
    module._store()["view"] = None
    hudicons._store()["icons"][module.ICON_KEY]["on_press"](app)
finally:
    module.window.open_window = saved_open
check("日本語: ウィンドウの札の名前は全文",
      captured and any(card["name"] == ja_name for card in captured[-1]["cards"]),
      captured[-1]["cards"] if captured else captured)
check("エラーなし", not ctx.errors, ctx.errors)

print()
if failures:
    print("FAILED: {}".format(failures))
    raise SystemExit(1)
print("all ok")
