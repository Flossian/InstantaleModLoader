# -*- coding: utf-8 -*-
"""132_npc_variety の裏の顔（`twists.py`）とワールドに合わせた表（`worldfit.py`）をゲーム抜きで通す。

    python tools/tests/test_npc_variety_twists.py

確認するもの:

  表       日英の同梱の表が同じ形（件数・割合・drops の位置）。drops と打ち消しの句と軸の名前が `seeds` に実在する。
           因縁の埋め所は `{o}` だけ。壊れた句はその1件だけ捨てる
  抽選     割合どおり。0 で何も付けない。同じ町で同じ句が2度出ない。隠し事も重ならない
           裏の顔を持つ人物・成人だけの種類・性的な題材を扱うワールドで、子どもや十代に見える句を引かない（設定によらない）
           人の姿でない種類に髪や肌の句を渡さない。穏やかだと決まっている種類に狂信・危うさ・隠し事を付けない
  プロンプト  裏の事務所の主を分けて名指しし、合計の人数は変わらない。`truth` は載らない
           裏の顔 0・ワールドに合わせない設定なら、前の版と同じ本文
  返答     欄に無い句を足し、有る句は足さない。別の人物に書かれていれば、本当のことはその人物に付く。辞書でも実体でも通る
  因縁     4人に1組まで。子どもと、同じ名前が2人いる人物は選ばない。双方に相手の名前が入る
  ワールド   種類と句の答えの読み取り（番号で対応・種類の限られる句・台詞・`{o}` の欠け・重なりを採らない）。
           ワールドごとに1度だけ聞き、世界名の分からない間はメモリに持って後で書き出す。概要が変われば作り直す
           画面を描くスレッドでは待たない。失敗は2回まで
  書き直し   町の人物の控えが、名前の付け直しをまたいで人物に結び付く。本当のこと・因縁・口調は書き直しに渡さず末尾に残る
           一括生成のタスクと、初めての会話の直前に書き直す。設定で止まる。使えない答えなら元の文のまま。使い終わった控えは消す
  経路     送る前の抽選が返答の後まで渡り、文字列の返答は触らない。口調に癖が付き、口調の決めてある人物には付かない
"""
import collections
import importlib.util
import json
import os
import random
import re
import shutil
import sys
import tempfile
import threading
import types

from modkit import BaseCtx, find_mod

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import llm, ui             # noqa: E402

MOD_DIR, MOD_PATH = find_mod("_npc_variety")
spec = importlib.util.spec_from_file_location("mod_npc_variety", MOD_PATH, submodule_search_locations=[MOD_DIR])
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)
T, W, R = mod.twist_rules, mod.worldfit, mod.rewrite

failures, passed = [], []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + (("  -- " + str(detail)[:400]) if (detail and not cond) else ""))
    (passed if cond else failures).append(name)


OVERVIEW = "玩具と人が並んで暮らす世界。\n- 箱の外には出られない"
TOWN = ["型", "あなたはダークファンタジーRPGのワールドマップジェネレーターです。",
        "エリアの詳細を生成してください。\n【NPCの生成要素】\n- 名前: NPCの名前を記入。\n【世界のデータ】\n- 世界の概要: " + OVERVIEW
        + "\n- 世界のエリア構造: 箱が並ぶ\n【生成対象エリアのデータ】\n- settlement_name: 風の村\n- settlement_size: city\n"]
SINGLE = ["型", "あなたはキャラクター生成AIだ。",
          "【生成するNPC】\n- 名前: 宿屋の主人\n- 概要: 古い宿を一人で切り盛りしている。\n- 強さのランク: 8\n"]
PLAYER = ["あなたは生成AIです。\n", "**1体のプレイヤーキャラクター**を**ランダムに**生成してください。\n- 今回利用可能な才能点：**30**\n"]
SEEDS = {lang: mod.read_seeds(mod.seeds_path(MOD_DIR, lang), lang) for lang in ("ja", "en")}
TABLE = {lang: T.read(os.path.join(MOD_DIR, name), lang) for lang, name in
         (("ja", T.DEFAULT_FILE_NAME), ("en", T.FILE_NAMES["en"][1]))}


YOUNG_ROWS = {r for _a, rows, _c in SEEDS["ja"]["look"] for r in rows if T.YOUNG.search(r)}


def looks_young(line):
    """人物の文に、子どもや十代に見える外見の句が入っているか。"""
    return any(row in line for row in YOUNG_ROWS)


def kind(name, share, human=True, adventurer=True, gentle=False, adult=False):
    return {"name": name, "share": share, "human_look": human, "adventurer": adventurer, "gentle": gentle, "adult": adult}


KINDS = [kind("人間", 50), kind("ぬいぐるみ", 30, human=False, adventurer=False, gentle=True), kind("機械人形", 20, adult=True)]


def town(seed, lang="ja", **kw):
    plans = {}
    texts, seeds = mod.inject(TOWN, SEEDS[lang], random.Random(seed), lang=lang, table=TABLE[lang], plans=plans, **kw)
    return texts, seeds, plans


def person(name="x", description="", personality=""):
    return {"name": name, "description": description, "personality": personality, "look_description": ""}


class Obj(object):
    """返答の実体の代わり（属性で読み書きする）。"""

    def __init__(self, **fields):
        self.__dict__.update(fields)


def obj(value):
    if isinstance(value, dict):
        return Obj(**{k: obj(v) for k, v in value.items()})
    return [obj(v) for v in value] if isinstance(value, list) else value


def test_tables():
    print("[表]")
    ja, en = TABLE["ja"], TABLE["en"]
    raw = {lang: json.load(open(os.path.join(MOD_DIR, name), encoding="utf-8")) for lang, name in
           (("ja", T.DEFAULT_FILE_NAME), ("en", T.FILE_NAMES["en"][1]))}
    names = T.ROW_SECTIONS + tuple(T.PAIR_SECTIONS)
    for lang in ("ja", "en"):
        check("{}: 句が1つも捨てられていない".format(lang), all(len(TABLE[lang][n]) == len(raw[lang][n]) > 0 for n in names),
              {n: (len(TABLE[lang][n]), len(raw[lang][n])) for n in names})
        axes = {axis for section in mod.SECTIONS for axis, _r, _c in SEEDS[lang][section]}
        rows = {r for section in ("personality", "description") for _a, got, _c in SEEDS[lang][section] for r in got}
        drops = {d for n in ("past", "lie") for r in TABLE[lang][n] for d in r["drops"]}
        check("{}: drops と性格に移す軸が seeds に在る".format(lang), drops and drops | TABLE[lang]["to_personality"] <= axes,
              (drops, axes))
        check("{}: 打ち消しの句が seeds に在る".format(lang), len(TABLE[lang]["not_with_twist"]) == 13
              and TABLE[lang]["not_with_twist"] <= rows, TABLE[lang]["not_with_twist"] - rows)
        check("{}: 子どもに見える句が在る（除く検査が空振りしない）".format(lang),
              any(T.YOUNG.search(r) for _a, got, _c in SEEDS[lang]["look"] for r in got))
        check("{}: 人の姿でない種類にも渡す軸が2本".format(lang),
              sum(any(w in a.lower() for w in T.ANY_BODY_AXES) for a, _r, _c in SEEDS[lang]["look"]) == 2)
    check("日英で件数と割合と drops の位置が同じ", ja["rates"] == en["rates"] and all(
        len(ja[n]) == len(en[n]) for n in names) and all(
        [bool(r["drops"]) for r in ja[n]] == [bool(r["drops"]) for r in en[n]] for n in ("past", "lie")))
    check("英語の表に日本語が残っていない", not re.search(r"[\u3040-\u9fff]", json.dumps(raw["en"], ensure_ascii=False)))
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "t.json")
        json.dump({"zeal": ["よい句", "改行\nの句", 3, "a=b", "長" * 200], "tie": [{"one": "{o}に貸しがある", "other": "名前なし"},
                   {"one": "{o}に貸し", "other": "{o}に借り"}, {"one": "{o}{x}", "other": "{o}"}], "rates": {"lie": 500, "strong": "x"}},
                  open(path, "w", encoding="utf-8"), ensure_ascii=False)
        got = T.read(path)
        check("壊れた句はその1件だけ捨てる", got["zeal"] == ["よい句"] and [r["pair"] for r in got["tie"]] == [("{o}に貸し", "{o}に借り")], got)
        check("割合は 0〜100 に収め、読めなければ既定", got["rates"]["lie"] == 100 and got["rates"]["strong"] == 25
              and got["rates"]["adventurer"] == T.DEFAULT_RATES["adventurer"], got["rates"])
        check("表が無ければ None", T.read(None) is None)


def test_draw():
    print("[抽選]")
    count, total = collections.Counter(), collections.Counter()
    repeated = secrets = young = 0
    secret_rows = {r for a, rows, _c in SEEDS["ja"]["description"] if a in TABLE["ja"]["to_personality"] for r in rows}
    for seed in range(600):
        _t, seeds, plans = town(seed)
        phrases = [p for plan in plans.values() for p in plan.personality + plan.description if "air" not in plan.kinds]
        repeated += len(phrases) != len(set(phrases))
        held = [p for plan in plans.values() for p in plan.personality if p in secret_rows]
        secrets += len(held) != len(set(held))
        lines = dict(seeds)
        for key, plan in plans.items():
            group = "underworld" if key == "underworld" else "adventurer" if key.startswith("adv") else "others"
            total[group] += 1
            count.update((group, k) for k in plan.kinds)
            if (plan.twisted or plan.truth) and looks_young(lines[plan.label]):
                young += 1
    near = lambda group, name, want: abs(count[group, name] * 100.0 / total[group] - want) < 4       # noqa: E731
    check("裏の事務所の主は危うさ 45・狂信 15", near("underworld", "danger", 45) and near("underworld", "zeal", 15), count)
    check("冒険者は訳あり 35・狂信 10・危うさ 10・戦い方 70", near("adventurer", "past", 35) and near("adventurer", "zeal", 10)
          and near("adventurer", "danger", 10) and near("adventurer", "fight", 70), count)
    check("ほかは狂信 12・危うさ 8", near("others", "zeal", 12) and near("others", "danger", 8), count)
    check("同じ町で同じ句が2度出ない", repeated == 0, repeated)
    check("隠し事も同じ町で重ならない", secrets == 0, secrets)
    check("裏の顔や嘘を持つ人物は子どもや十代に見えない", young == 0, young)
    double = collections.Counter(k for s in range(300) for key, p in town(s, scale=200)[2].items() if key == "underworld" for k in p.kinds)
    check("多さ 200 でも狂信が消えない", double["zeal"] > 40 and double["danger"] > 150, double)
    airs = [[next(x for x in p.personality if x.startswith("町では")) for p in town(s)[2].values() if "air" in p.kinds]
            for s in range(60)]
    check("町の空気は1つの町に1種・3人・受け止め方は別", all(len(a) == 3 and len(set(a)) == 3
          and len({x.split("。")[0] for x in a}) == 1 for a in airs))
    fit = W.Fit({"kinds": KINDS})
    bad = collections.Counter()
    shares = collections.Counter()
    for seed in range(300):
        _t, seeds, plans = town(seed, fit=fit)
        lines = dict(seeds)
        for key, plan in plans.items():
            name, line = plan.species["name"], lines[plan.label]
            shares[name] += 1
            bad["種類"] += ("種類は" + name) not in line
            if name == "ぬいぐるみ":
                bad["体"] += bool(re.search(r"髪|肌|瞳", line.split(" personality に")[0]))
                bad["穏やか"] += plan.twisted and "past" not in plan.kinds or any(p in secret_rows for p in plan.personality)
                bad["冒険者"] += key.startswith("adv")
            if name == "機械人形":
                bad["成人"] += "成人" not in line or looks_young(line)
    check("種類が書かれ、人の姿でない種類に髪や肌を渡さず、穏やかな種類に歪みを付けず、成人の種類は成人", not +bad, bad)
    check("種類の割合は表のとおり", abs(shares["機械人形"] / sum(shares.values()) - .2) < .06, shares)
    for name, fitted in (("LLM の答え", W.Fit({"mature": True})), ("概要の語", W.Fit(None, "性産業で栄える街")),
                         ("成人だけの1種類", W.Fit({"kinds": [kind("機械人形", 100, adult=True)]}))):
        lines = [line for s in range(120) for _l, line in town(s, fit=fitted, scale=0)[1]]
        check("性的な題材を扱うワールドでは子どもや十代に見える句を引かない（{}・裏の顔 0 でも）".format(name),
              fitted.mature and not any(looks_young(line) for line in lines))
    check("ふつうのワールドでは引く", any(looks_young(line) for s in range(120) for _l, line in town(s, scale=0)[1]))


def one(name, about, seed, lang="ja", **kw):
    plans = {}
    marks = mod.MARKS_SINGLE[lang]
    text = "{}\n{} {}\n{} {}\n- 強さのランク: 8\n".format(marks[0], marks[1], name, marks[2], about)
    texts, _seeds = mod.inject(SINGLE[:2] + [text], SEEDS[lang], random.Random(seed), lang=lang, table=TABLE[lang], plans=plans, **kw)
    return texts[2], plans["single"]


def test_duty():
    print("[立場の使い方]")
    for lang in ("ja", "en"):
        rows = {r for section in ("personality", "description") for _a, got, _c in SEEDS[lang][section] for r in got}
        check("{}: 付いた人物に引かない句が seeds に在る".format(lang), len(TABLE[lang]["not_with_duty"]) == 7
              and TABLE[lang]["not_with_duty"] <= rows, TABLE[lang]["not_with_duty"] - rows)
    hits = {"ja": (("ハルト", "町の徴税官。重い税を取り立てる"), ("巡回衛兵", "城壁の周りを見回る"), ("ゼド", "港で金貸しを営む"),
                   ("役所の書記官", "通行証を扱う"), ("灰狼", "街道で旅人を襲う盗賊たちの頭目"), ("ノラ", "盗賊を捕らえる衛兵隊の隊長")),
            "en": (("Hart", "A tax collector of the port"), ("Patrol guard", "Walks the walls"), ("Zed", "Lends money as a loan shark"))}
    misses = {"ja": (("ミナ", "盗賊に襲われて家を失った農夫"), ("宿屋の主人", "宿を切り盛りしている"), ("オド", "元衛兵の酒場の主人"),
                     ("リタ", "衛兵たちから逃げている少女"), ("ジン", "山賊を討つ冒険者"), ("セナ", "領主の娘"), ("トト", "衛兵に憧れる少年"),
                     ("ウノ", "領主に仕える料理人")),
              "en": (("Mina", "Runs the old inn"), ("Odd", "A former guard who runs a tavern"), ("Sena", "The governor's daughter"),
                     ("Uno", "A farmer robbed by bandits"), ("Dos", "Mends every fence in the village"))}
    for lang in ("ja", "en"):
        for want, people in ((True, hits), (False, misses)):
            for name, about in people[lang]:
                text = "{}\n{} {}\n{} {}\n".format(mod.MARKS_SINGLE[lang][0], mod.MARKS_SINGLE[lang][1], name, mod.MARKS_SINGLE[lang][2], about)
                got = mod.duty_word(text, lang)
                check("{}: {}（{}）は対象{}".format(lang, name, about, "" if want else "でない"), bool(got) is want, got)
    plans = [one("徴税官", "重い税を取り立てる", s, duty=60) for s in range(1000)]
    held = [(text, plan) for text, plan in plans if plan.duty]
    check("対象の人物の6割に付く", abs(len(held) / 10.0 - 60) < 5, len(held))
    must = lambda text: text.split("personality に必ず書く: ")[1]         # noqa: E731
    check("句は性格に必ず書かせる", all(any(d in must(text) for d in TABLE["ja"]["duty"]) for text, _p in held))
    warm = TABLE["ja"]["not_with_twist"] | TABLE["ja"]["not_with_duty"]
    line = lambda text: text.split("【この人物について決まっていること】")[1].split("これらを description")[0]     # noqa: E731
    check("付いた人物に情のある句を渡さない", not any(w in line(text) for text, _p in held for w in warm))
    check("外れた人物には情のある句も出る（根が善人の役人）", any(w in line(text) for text, p in plans if not p.duty and not p.twisted for w in warm))
    check("狂信・危うさ・強い者への態度と重ならない", not any(p.twisted or "strong" in p.kinds for _t, p in held))
    check("外れた人物には狂信・危うさも付く", any(p.twisted for _t, p in plans))
    check("裏の顔 0 でも単独で効き、0 なら付かない", any(one("徴税官", "取り立て", s, duty=60, scale=0)[1].duty for s in range(20))
          and not any(one("徴税官", "取り立て", s)[1].duty for s in range(100)))
    check("ふつうの住人のプロンプトは変わらない", all(one("宿屋の主人", "古い宿の主", s, duty=100)[0] == one("宿屋の主人", "古い宿の主", s)[0]
                                                 for s in range(60)))
    towns = [town(s, duty=60)[2] for s in range(500)]
    share = sum(p["administrative_office"].duty for p in towns) / 5.0
    check("町では役所の主の6割にだけ付く", abs(share - 60) < 7 and not any(
        plan.duty for p in towns for key, plan in p.items() if key != "administrative_office"), share)
    check("町の空気は立場の句と両方書かせる", any({"duty", "air"} <= set(p["administrative_office"].kinds) for p in towns))
    check("概要が穏やかだと決めている種類には付けない", not any(
        p.duty for s in range(200) for p in town(s, duty=100, fit=W.Fit({"kinds": KINDS}))[2].values() if p.species["gentle"]))
    text, plan = next(got for got in (one("Hart", "A tax collector", s, lang="en", duty=100) for s in range(5)))
    check("英語: 英語の句が付く", plan.duty and plan.personality[0] in TABLE["en"]["duty"] and plan.personality[0] in text)
    with tempfile.TemporaryDirectory() as folder:
        shutil.copy(os.path.join(MOD_DIR, T.DEFAULT_FILE_NAME), folder)
        old = json.load(open(os.path.join(MOD_DIR, T.DEFAULT_FILE_NAME), encoding="utf-8"))
        path = os.path.join(folder, T.FILE_NAME)
        del old["duty"], old["not_with_duty"]
        json.dump(dict(old, zeal=["手元の句"]), open(path, "w", encoding="utf-8"), ensure_ascii=False)
        got = mod.Tables(folder, print).twists("ja")
        check("手元の表に節が無ければ同梱の句で補い、ほかは手元のまま", got["duty"] == TABLE["ja"]["duty"]
              and got["not_with_duty"] == TABLE["ja"]["not_with_duty"] and got["zeal"] == ["手元の句"], got["duty"])
        json.dump(dict(old, duty=[]), open(path, "w", encoding="utf-8"), ensure_ascii=False)
        check("空の節を書いた表には補わない", mod.Tables(folder, print).twists("ja")["duty"] == [])


def test_work():
    print("[人と仕事への向き合い方]")
    raw = {lang: json.load(open(os.path.join(MOD_DIR, name), encoding="utf-8"))["work"]
           for lang, name in (("ja", T.DEFAULT_FILE_NAME), ("en", T.FILE_NAMES["en"][1]))}
    for lang in ("ja", "en"):
        rows = [row for got in TABLE[lang]["work"].values() for row in got]
        check("{}: 句が1つも捨てられず、重ならない".format(lang), TABLE[lang]["work"] == raw[lang] and len(rows) == len(set(rows))
              and set(raw[lang]) == set(T.WORK_ROLES), len(rows))
        axes = {axis for axis, _r, _c in SEEDS[lang]["personality"]}
        check("{}: 付けない性格の軸が seeds に在る".format(lang), len(TABLE[lang]["not_with_work"]) == 1
              and TABLE[lang]["not_with_work"] <= axes, TABLE[lang]["not_with_work"] - axes)
    check("日英で役ごとの句の数が同じで、どの役も16句以上", all(
        len(TABLE["ja"]["work"][role]) == len(TABLE["en"]["work"][role]) >= 16 for role in T.WORK_ROLES))
    check("台詞・年若い者・性別の語が入っていない", not any(
        re.search(r"[「」]|娘|息子|男|女", row) or T.YOUNG.search(row) for rows in TABLE["ja"]["work"].values() for row in rows))
    towns = [town(s, duty=25, work=100) for s in range(600)]
    plans = [got[2] for got in towns]
    want = {"inn": "inn", "guild": "guild", "administrative_office": "office", "medical_facility": "medical",
            "general_store": "store", "underworld": "outlaw"}
    check("役に合う句だけが付く", all(p.work == want.get(key, "adventurer" if key.startswith("adventurer") else "any")
                                and p.personality[0] in TABLE["ja"]["work"][p.work] for got in plans for key, p in got.items() if p.work))
    check("裏の顔・立場の句・強い者への態度の無い人物の全員に付く", all(
        bool(p.work) is not (p.twisted or p.duty or "strong" in p.kinds) for got in plans for p in got.values()))
    check("全部の句が出る", {row for got in plans for p in got.values() for row in p.personality} >= {
        row for rows in TABLE["ja"]["work"].values() for row in rows})
    for key, low, high in (("administrative_office", 20, 30), ("underworld", 0, 0)):
        cold = sum(p[key].duty for p in plans) / 6.0
        check("{}: 冷たい立場の句は {}〜{}%".format(key, low, high), low <= cold <= high, cold)
    check("裏の事務所の主の4割ほどは、狂信でも危うくもない", abs(sum(not p["underworld"].twisted for p in plans if "underworld" in p)
                                                 / float(sum("underworld" in p for p in plans)) - 0.4) < 0.07)
    check("強い者への態度も残る", any("strong" in p.kinds for got in plans for p in got.values())
          and not any("strong" in got["guild"].kinds for got in plans))
    check("町の空気とは両方付く", any({"work", "air"} <= set(p.kinds) for got in plans for p in got.values()))
    distant = next(rows for axis, rows, _c in SEEDS["ja"]["personality"] if axis in TABLE["ja"]["not_with_work"])
    lines = ["\n".join(got[0]).split("ギルド(guild)の owner: ")[1].splitlines()[0] for got in towns if got[2]["guild"].work]
    check("接し方と食い違う軸を渡さない", lines and not any("。{}。".format(word) in line for line in lines for word in distant))
    check("裏の顔 0 でも単独で効き、0 なら付かない", all(p.work for p in town(1, scale=0, work=100)[2].values())
          and not any(p.work for s in range(50) for p in town(s)[2].values()))
    check("概要が穏やかだと決めている種類には付けない", not any(
        p.work for s in range(100) for p in town(s, work=100, fit=W.Fit({"kinds": KINDS}))[2].values() if p.species and p.species["gentle"]))
    roles = {"ja": (("冒険者ギルドの長", "guild"), ("港町のギルド長", "guild"), ("ギルドの支部長", "guild"), ("元ギルド長の老人", "any"),
                    ("ギルド長の娘", "any"), ("冒険者ギルドの受付", "any"), ("ギルド長に憧れる新人", "any"), ("穏やかなギルド長", ""),
                    ("古い宿屋の主人", "inn"), ("酒場を切り盛りする女将", "inn"), ("宿屋に泊まる旅人", "any"), ("宿屋の主人の娘", "any"),
                    ("町の医者", "medical"), ("薬師の弟子", "any"), ("旅の行商人", "store"), ("雑貨屋の店主", "store"),
                    ("商人を襲う盗賊", "outlaw"), ("港の金貸し", "outlaw"), ("裏社会の顔役", "outlaw"), ("役所の書記官", "office"),
                    ("城壁を見回る衛兵", "office"), ("腕の立つ傭兵", "adventurer"), ("新米の冒険者", "adventurer"),
                    ("畑を耕す農夫", "any"), ("元気な少年", ""), ("優しい宿屋の主人", "")),
             "en": (("Guild master of the port", "guild"), ("The head of the adventurers' guild", "guild"), ("A former guild master", "any"),
                    ("The guild master's daughter", "any"), ("A clerk at the guild", "any"), ("A gentle guild master", ""),
                    ("Runs the old inn", "inn"), ("The innkeeper's son", "any"), ("The town doctor", "medical"), ("A traveling merchant", "store"),
                    ("A bandit on the highway", "outlaw"), ("An underworld broker", "outlaw"), ("A black-market merchant", "outlaw"),
                    ("A priest of the underworld", "any"), ("A tax collector", "office"), ("A seasoned mercenary", "adventurer"), ("A farmer", "any"))}
    for lang in ("ja", "en"):
        marks = mod.MARKS_SINGLE[lang]
        got = {about: mod.work_role("{}\n{} X\n{} {}\n".format(marks[0], marks[1], marks[2], about), lang) or "" for about, _r in roles[lang]}
        check("{}: 名前と概要から役を見分ける".format(lang), got == dict(roles[lang]), {k: v for k, v in got.items() if v != dict(roles[lang])[k]})
    text, plan = next(got for got in (one("ノルド", "古い宿屋の主人", s, work=100) for s in range(60)) if got[1].work)
    check("単体の人物にも性格に必ず書かせる", plan.work == "inn" and plan.personality[0] in text.split("personality に必ず書く: ")[1])


def test_wild():
    print("[極端な人物]")
    roles = ("adventurer", "trade", "office", "medical", "guild", "any")
    ja, en = TABLE["ja"], TABLE["en"]
    raw = json.load(open(os.path.join(MOD_DIR, T.DEFAULT_FILE_NAME), encoding="utf-8"))
    check("句が1つも捨てられず、名前が重ならない", len(ja["wild"]) == len(raw["wild"]) == len(en["wild"]) == 64
          and all(len({r[k] for r in table["wild"]}) == 64 for table in (ja, en) for k in ("name", "person", "talk")))
    check("日英で側と役の並びが同じで、知らない役が無い", [(r["side"], r["roles"]) for r in ja["wild"]] == [
        (r["side"], r["roles"]) for r in en["wild"]] and all(set(r["roles"]) <= set(roles) for r in ja["wild"]))
    check("どの側にも、どの役に合う人物も居る", all(any(r["side"] == side and role in r["roles"] for r in ja["wild"])
                                         for side in ("bad", "odd", "good") for role in roles))
    check("台詞・年若い者・性別の語が入っていない", not any(re.search(r"[「」]|娘|息子|男|女", r["person"] + r["talk"])
                                             or T.YOUNG.search(r["person"]) for r in ja["wild"]))
    for lang in ("ja", "en"):
        axes = {axis for axis, _r, _c in SEEDS[lang]["description"]}
        check("{}: 付けない来歴の軸が seeds に在る".format(lang), len(TABLE[lang]["not_with_wild"]) == 4
              and TABLE[lang]["not_with_wild"] <= axes, TABLE[lang]["not_with_wild"] - axes)
    sides = collections.Counter(T.draw_wild(ja, random.Random(s), "office")["side"] for s in range(2000))
    check("側の比は 40・35・25", abs(sides["bad"] / 20.0 - 40) < 4 and abs(sides["good"] / 20.0 - 25) < 4, sides)
    drawn = [T.draw_wild(ja, random.Random(s), "trade") for s in range(500)]
    check("役に合うものか、誰にでも合うものだけを引く", all({"trade", "any"} & set(r["roles"]) for r in drawn)
          and 0.45 < sum("trade" in r["roles"] for r in drawn) / 500.0 < 0.85)
    towns = [town(s, wild=100) for s in range(900)]
    held = [[key for key, p in plans.items() if p.wild] for _t, _s, plans in towns]
    check("町では3つに1つに、1人だけ現れる", max(map(len, held)) == 1 and abs(sum(map(len, held)) / 9.0 - 33) < 5, sum(map(len, held)))
    check("裏の事務所の主は選ばず、主も冒険者も選ばれる", {"administrative_office", "inn", "adventurer1"} <= {k for h in held for k in h}
          and ["underworld"] not in held)
    picked = [(p, dict(seeds)[p.label], texts[2]) for texts, seeds, plans in towns for p in plans.values() if p.wild]
    talks = {r["person"]: r["talk"] for r in ja["wild"]}
    check("性格に必ず書かせ、書き方も添える", all(
        p.personality[0] in line and mod.FOOT_WILD.format(who=p.label) in text and "極端" not in text for p, line, text in picked))
    check("口調はプロンプトに載せない", not any(p.talk in text for p, _l, text in picked) and all(talks[p.personality[0]] == p.talk for p, _l, _t in picked))
    lost = {r for axis, rows, _c in SEEDS["ja"]["personality"] for r in rows}
    check("ほかの性格・裏の顔・町の空気・幼い見た目を重ねない", not any(len(p.kinds) != 1 or len(p.personality) != 1 or p.truth
          or set(line.split(" personality に")[0].split("。")) & lost or looks_young(line) for p, line, _t in picked))
    check("極端な人物が居ない町には書き方を添えない", all(mod.FOOT_WILD.split("}")[1] not in texts[2] for texts, _s, plans in towns
                                                 if not any(p.wild for p in plans.values())))
    check("町の空気は、ほかの3人に付く", all(sum("air" in p.kinds for p in plans.values()) == 3 for _t, _s, plans in towns))
    check("裏の顔 0 でも単独で効き、0 なら付かない", any(p.wild for s in range(30) for p in town(s, wild=300, scale=0)[2].values())
          and not any(p.wild for s in range(100) for p in town(s)[2].values()))
    check("概要が穏やかだと決めている種類は、善人だけ", all(
        next(r for r in ja["wild"] if r["person"] == p.personality[0])["side"] == "good"
        for s in range(600) for p in town(s, wild=300, fit=W.Fit({"kinds": KINDS}))[2].values() if p.wild and p.species["gentle"]))
    share = sum(one("冒険者", "ギルドで仕事を受けている", s, wild=100)[1].wild for s in range(3000)) / 30.0
    check("単体では3%", 2 < share < 4.2, share)
    known = lambda name, about, lang="ja": mod.wild_role("{}\n{} {}\n{} {}\n".format(         # noqa: E731
        mod.MARKS_SINGLE[lang][0], mod.MARKS_SINGLE[lang][1], name, mod.MARKS_SINGLE[lang][2], about), lang)
    got = [known(*row) for row in (("ギド", "駆け出しの冒険者"), ("店主", "雑貨を売る"), ("徴税官", "税を集める"), ("研究者", "町の外れに住む"),
                                   ("旅人", "道を行く"), ("エル", "落ち着いた物腰の治療師"), ("ミナ", "店を手伝う少女"))]
    check("単体は語から役を見分け、人柄や年若さが書かれていれば選ばない", got == ["adventurer", "trade", "office", "medical", "any", None, None], got)
    text, plan = next(g for g in (one("X", "Y", s, wild=3400) for s in range(9)) if g[1].wild)
    check("単体では「この人物は」と名指しする", mod.FOOT_WILD.format(who="この人物") in text)
    got = [known(*row, lang="en") for row in (("Gid", "A rookie adventurer"), ("Ann", "A kind healer"), ("Bo", "A tax collector"), ("Cy", "Walks the road"))]
    check("英語も同じ", got == ["adventurer", None, "office", "any"], got)
    for lang, mark in (("ja", "口調は、"), ("en", "Manner of speaking: ")):
        _text, plan = next(g for g in (one("X", "Y", s, lang=lang, wild=3400) for s in range(9)) if g[1].wild)
        who = person("X", personality="別の文。" if lang == "ja" else "Something else.")
        notes = T.finish([("single", who)], {"single": plan}, lang)
        check("{}: 返答の後に、書き落とした性格と口調が足される".format(lang), plan.personality[0] in who["personality"]
              and mark + plan.talk in who["personality"] and ("single", "talk") in notes, who)
        check("{}: 口調の決めてある人物になり、話し方の癖は足されない".format(lang), bool(mod.FIXED_SPEECH[lang].search(who["personality"])))
    with tempfile.TemporaryDirectory() as folder:
        shutil.copy(os.path.join(MOD_DIR, T.DEFAULT_FILE_NAME), folder)
        old = {k: v for k, v in raw.items() if k not in ("wild", "not_with_wild")}
        json.dump(dict(old, duty=["手元の立場の句"]), open(os.path.join(folder, T.FILE_NAME), "w", encoding="utf-8"), ensure_ascii=False)
        got = mod.Tables(folder, print).twists("ja")
        check("手元の表に無い節だけを補う", got["wild"] == ja["wild"] and got["duty"] == ["手元の立場の句"], got["duty"])
    bad = T.read(None)
    check("表が無ければ None のまま", bad is None)


def test_prompt():
    print("[プロンプト]")
    texts, seeds, plans = town(3)
    labels = [label for label, _line in seeds]
    before = [label for label, _l in mod.inject(TOWN, SEEDS["ja"], random.Random(3), lang="ja")[1]]
    check("裏の顔の有無で人数は変わらない", len(labels) == len(before) == 12, (len(labels), len(before)))
    check("裏の事務所の主を分けて名指しし、それ以外の並びから外す", labels[5].startswith("underworld_office の owner")
          and not any("underworld_office" in label for label in labels[6:]), labels[5:9])
    unaware = mod.FOOT_UNAWARE if any(p.odd for p in plans.values()) else ""
    check("添え書きは「ここに無い人物は自由でよい」で終わる", (mod.FOOT_TWIST + unaware + mod.FOOT_WORLD + mod.FOOT_TOWN_TAIL) in texts[2])
    for lang in ("ja", "en"):
        seen = {}
        for s in range(300):
            text, plan = one("X", "町の徴税官" if lang == "ja" else "A tax collector", s, lang=lang, duty=50, wild=1000, work=100)
            odd = any(k.split(":")[0] in ("zeal", "danger", "duty", "wild") for k in plan.kinds)
            seen.setdefault(odd, set()).add(mod.t(mod.FOOT_UNAWARE, _lang=lang) in text)
        check("{}: 自分をおかしいと思っていない、は癖の強い人物の頼みにだけ足す".format(lang), seen == {True: {True}, False: {False}}, seen)
    truths = [p.truth for s in range(40) for p in town(s)[2].values() if p.truth]
    joined = "".join(town(s)[0][2] for s in range(40))
    check("本当のことはプロンプトに載らない", truths and not any(t in joined for t in truths), len(truths))
    check("system は変わらない", texts[:2] == TOWN[:2])
    check("2度目は触らない", mod.classify(texts) is None)
    secret = [p for s in range(40) for p in town(s)[1] if re.search("人を殺したことがある", p[1])]
    check("隠し事は性格に書かせる", secret and all("人を殺した" in line.split("personality に必ず書く")[-1] and "人を殺した"
          not in line.split(" personality に必ず書く")[0] for _l, line in secret), secret[:1])
    texts, seeds, plans = town(3, scale=0)
    check("裏の顔 0 なら住人の種類だけ（必ず書く句は隠し事だけ）", all(not p.kinds and not p.description for p in plans.values())
          and "underworld_office の owner" not in texts[2], plans)
    plain = mod.inject(TOWN, SEEDS["ja"], random.Random(3), lang="ja")
    check("表を渡さなければ前の版と同じ本文", "必ず書く" not in plain[0][2] and mod.FOOT_TOWN in plain[0][2])
    plans = {}
    texts, seeds = mod.inject(PLAYER, SEEDS["ja"], random.Random(1), lang="ja", table=TABLE["ja"], plans=plans)
    check("主人公には裏の顔を付けない", texts and not plans and "必ず書く" not in texts[1])
    got = [mod.inject(SINGLE, SEEDS["ja"], random.Random(s), lang="ja", table=TABLE["ja"], fit=W.Fit({"kinds": KINDS}))[0][2]
           for s in range(60)]
    check("単体: 種類は割り当てず、居る種類を伝える", all("次の種類の住人が暮らしている: 人間、ぬいぐるみ、機械人形" in g
          and "種類は人間。" not in g for g in got), got[0][-300:])
    check("単体: 冒険者の訳ありと戦い方は付かない", not any(p in g for g in got for p in TABLE["ja"]["fight"]))
    texts, seeds, plans = [None] * 3, None, {}
    en = [t.replace("【NPCの生成要素】", "[NPC Generation Elements]") for t in TOWN]
    texts, seeds = mod.inject(en, SEEDS["en"], random.Random(4), lang="en", table=TABLE["en"], fit=W.Fit({"kinds": [
        kind("Human", 60), kind("Doll", 40, human=False)]}), plans=plans)
    added = texts[2][len(en[2]):]
    check("英語: 足した文に日本語が無く、種類と必ず書く句が載る", not re.search(r"[\u3040-\u30ff\u4e00-\u9fff。]", added)
          and "Kind: " in added and "Must be in personality: " in added and "owner of the underworld_office (if any)" in added, added[:600])


def test_calm():
    print("[平穏な来歴]")
    pool = {}
    for lang in ("ja", "en"):
        seeds = SEEDS[lang]
        rows = {s: {a: r for a, r, _c in seeds[s]} for s in mod.SECTIONS}
        dark = {r for s in mod.SECTIONS for got in seeds["_dark"][s].values() for r in got}
        calm = {r for s in mod.SECTIONS for got in seeds["_calm"][s].values() for r in got}
        pool[lang] = dark, calm
        raw = json.load(open(mod.seeds_path(MOD_DIR, lang), encoding="utf-8"))
        check("{}: dark と calm の句が1つも捨てられていない".format(lang), all(
            isinstance(block, list) or (set(block.get("dark", ())) == seeds["_dark"][s].get(a, set())
                                        and block.get("calm", []) == seeds["_calm"][s].get(a, []))
            for s in mod.SECTIONS for a, block in raw[s].items()) and len(dark) > 90 and len(calm) > 90, (len(dark), len(calm)))
        check("{}: calm は rows のどの句とも重ならない".format(lang), not calm & {r for s in rows.values() for got in s.values() for r in got})
        check("{}: calm の句に子どもに見える人物・句点・= が無い".format(lang), not any("。" in r or r.endswith(".") for r in calm))
        gendered = [r for r in calm if re.search(r"妻|夫|娘|息子|嫁|婿|男|女|父|母", r) or re.search(
            r"\b(?:he|she|his|her|him|man|woman|wife|husband|son|daughter|mother|father|sister|brother)\b", r, re.I)]
        check("{}: calm の句に性別を決める語が無い".format(lang), not gendered, gendered)
        stance = TABLE[lang]["stance"] + [r for got in TABLE[lang]["work"].values() for r in got]
        check("{}: not_with_calm の句が stance か work に在る".format(lang), len(TABLE[lang]["not_with_calm"]) == 2
              and TABLE[lang]["not_with_calm"] <= set(stance), TABLE[lang]["not_with_calm"])
    check("日英で dark の位置と calm の数が同じ", all(
        [[r in SEEDS["ja"]["_dark"][s].get(a, ()) for r in rows] for a, rows, _c in SEEDS["ja"][s]]
        == [[r in SEEDS["en"]["_dark"][s].get(a, ()) for r in rows] for a, rows, _c in SEEDS["en"][s]]
        and [len(SEEDS["ja"]["_calm"][s].get(a, ())) for a, _r, _c in SEEDS["ja"][s]]
        == [len(SEEDS["en"]["_calm"][s].get(a, ())) for a, _r, _c in SEEDS["en"][s]] for s in mod.SECTIONS))
    held = lambda line, rows: {r for r in rows if r in re.split(r"[。:] ?|\. ?", line.replace("に必ず書く: ", "。"))}       # noqa: E731
    dark, calm = pool["ja"]
    count, bad = collections.Counter(), []
    for seed in range(400):
        _t, seeds, plans = town(seed, calm=70, duty=25, wild=100, work=100)
        lines = dict(seeds)
        for key, plan in plans.items():
            line = lines[plan.label]
            count["人"] += 1
            count["平穏"] += plan.calm
            count["平穏な句"] += bool(plan.calm and held(line, calm))
            count["暗い句"] += bool(not plan.calm and held(line, dark))
            if held(line, dark if plan.calm else calm):
                bad.append((plan.kinds, line))
            if plan.calm and (plan.twisted or plan.truth or plan.duty or plan.villain or key == "underworld"
                              or any(r in p for p in plan.personality for r in TABLE["ja"]["not_with_calm"])):
                bad.append((plan.kinds, "平穏にしない人物"))
    check("暗い句と平穏な句が同じ人物に出ない。裏の顔などのある人物は平穏にしない", not bad, bad[:2])
    check("平穏な人物・平穏な句・暗い句がどれも出る（空振りしない）", count["平穏"] > count["人"] * .25 and count["平穏な句"] > 500
          and count["暗い句"] > 500, count)
    check("割合 0 なら平穏な句が出ない", not any(held(line, calm) for s in range(80) for _l, line in town(s, work=100)[1]))
    for name, about, want in (("宿屋の主人", "町で宿を営んでいる", True), ("鍛冶師", "一族を滅ぼされ、復讐を誓っている", False),
                              ("灰狼", "街道で旅人を襲う盗賊たちの頭目", False), ("ミナ", "孤児院で育った薬師", False)):
        plans = [one(name, about, s, calm=100, scale=0)[1] for s in range(20)]
        check("単体: {}（{}）は平穏に{}".format(name, about, "なる" if want else "ならない"), all(p.calm is want for p in plans))
    for name, about, want in (("Innkeeper", "Runs the old inn", True), ("Smith", "Sworn to avenge a murdered clan", False)):
        check("en 単体: {} は平穏に{}".format(name, "なる" if want else "ならない"),
              all(one(name, about, s, lang="en", calm=100, scale=0)[1].calm is want for s in range(20)))
    for table in (TABLE["ja"], None):
        lines = [mod.inject(PLAYER, SEEDS["ja"], random.Random(s), lang="ja", table=table, calm=100)[1][0][1] for s in range(80)]
        check("主人公にも効く", not any(held(line, dark) for line in lines) and any(held(line, calm) for line in lines))
    lines = [mod.inject(SINGLE, SEEDS["ja"], random.Random(s), lang="ja", calm=100)[1][0][1] for s in range(80)]
    check("裏の顔の表が無くても効く", not any(held(line, dark) for line in lines) and any(held(line, calm) for line in lines))
    with tempfile.TemporaryDirectory() as folder:
        for name, data in (("seeds.default.json", {"description": {"過去": {"rows": ["店を失った", "旅をした"], "dark": ["店を失った", "無い句"],
                                                   "calm": ["宴を開いた", "旅をした", "a=b"]}, "空": {"rows": ["恨みがある"], "dark": ["恨みがある"]}}}),
                           ("seeds.json", {"description": {"過去": ["店を失った", "手元の句"], "手元の軸": ["x"]}})):
            json.dump(data, open(os.path.join(folder, name), "w", encoding="utf-8"), ensure_ascii=False)
        base = mod.read_seeds(os.path.join(folder, "seeds.default.json"), "ja")
        check("rows に無い dark・rows と重なる calm・壊れた calm は捨てる", base["_dark"]["description"] == {"過去": {"店を失った"}, "空": {"恨みがある"}}
              and base["_calm"]["description"] == {"過去": ["宴を開いた"]}, (base["_dark"], base["_calm"]))
        check("句の残らない軸は付けず、元の表は変えない", mod.calm_tables(base)["description"] == [("過去", ["旅をした", "宴を開いた"], 100)]
              and len(base["description"]) == 2, mod.calm_tables(base)["description"])
        notes = []
        mine = mod.SeedFile(folder, notes.append).current("ja")
        check("区別を書いていない手元の表には、同じ名前の軸に同梱の区別を当てる",
              mod.calm_tables(mine)["description"] == [("過去", ["手元の句", "宴を開いた"], 100), ("手元の軸", ["x"], 100)]
              and any("平穏な句" in n for n in notes), (mod.calm_tables(mine)["description"], notes))
        json.dump({"description": {"過去": {"rows": ["店を失った"], "calm": ["手元の平穏"]}}},
                  open(os.path.join(folder, "seeds.json"), "w", encoding="utf-8"), ensure_ascii=False)
        mine = mod.SeedFile(folder, notes.append).current("ja")
        check("自分で区別を書いた表は、書いたとおり", mine["_calm"]["description"] == {"過去": ["手元の平穏"]} and not mine["_dark"]["description"])
    table = TABLE["ja"]
    npcs = {i: dict(npc("人{}".format(i)), description="") for i in range(12)}
    skip = set(range(8))
    made = [T.tie_people({k: dict(v) for k, v in npcs.items()}, list(npcs), table, random.Random(s), 2, skip=skip) for s in range(30)]
    check("平穏な人物は因縁に選ばず、組数は全員の数で決める", all(len(m) == 2 and not {x for row in m for x in row[:2]} & skip for m in made))
    made = T.tie_people(dict(npcs), list(npcs), table, random.Random(1), 2, skip=set(range(11)))
    check("残りが1人なら因縁を作らない", made == [], made)
    axes = dict((name, (what, rows)) for name, what, rows in W.axes_of(table, SEEDS["ja"]))
    what, rows = axes["seed:過去の一件"]
    check("ワールドに合わせた作り直しに平穏な句も渡し、暗くしないよう伝える",
          set(SEEDS["ja"]["_calm"]["description"]["過去の一件"]) <= set(rows) and what.endswith(W.SEED_AXIS_CALM), what)


def answer_for(plans, table_people):
    wards = [{"facilities": [{"type": k, "name": k, "owner": p} for k, p in table_people["wards"]]}]
    return {"settlement_structure": {"wards": wards, "note": "x"}, "residents": table_people["residents"],
            "adventurers": table_people["adventurers"]}


def test_finish():
    print("[返答]")
    people = {"wards": [("inn", person("宿")), ("underworld_office", person("裏")), ("blacksmith", person("鍛")), ("inn", person("宿2")),
                        ("free", person("自由"))], "residents": [person("住1"), person("住2")], "adventurers": [person("冒1"), person("冒2")]}
    for name, build in (("辞書", lambda v: v), ("実体", obj)):
        result = build(answer_for(None, json.loads(json.dumps(people))))
        keys = [k for k, _p in T.town_people(result, dict(mod.TOWN_OWNERS))]
        check("{}: 人物の対応付け".format(name), keys == ["inn", "underworld", "other1", None, "other2",
                                                  "adventurer1", "adventurer2"], keys)
    check("裏の事務所を分けない時は、それ以外の主に数える",
          [k for k, _p in T.town_people(answer_for(None, people), dict(mod.TOWN_OWNERS), False)][1:3] == ["other1", "other2"])
    seen, truth = TABLE["ja"]["past"][0]["pair"]
    plan = T.Plan("冒険者1")
    plan.description, plan.truth, plan.personality = [seen, "戦いでは真っ先に踏み込み、一撃で終わらせようとする"], truth, ["痛みに鈍い"]
    me, you = person("甲", "若い冒険者。" + seen + "。", "陽気"), person("乙", "老いた冒険者", "寡黙")
    notes = T.finish([("a", me), ("b", you)], {"a": plan})
    check("書かれている句は足さず、無い句と本当のことを足す", me["description"].count(seen) == 1 and "真っ先に踏み込み" in me["description"]
          and me["personality"] == "陽気。痛みに鈍い。" + T.close(truth, "ja") and you == person("乙", "老いた冒険者", "寡黙"), (me, notes))
    me, you = person("甲", "若い冒険者", "陽気"), person("乙", "老いた冒険者。" + seen + "。", "寡黙")
    plan = T.Plan()
    plan.description, plan.truth = [seen], truth
    T.finish([("a", me), ("b", you)], {"a": plan})
    check("別の人物に書かれていたら、本当のことはその人物に付く", me == person("甲", "若い冒険者", "陽気") and truth[:20] in you["personality"], (me, you))
    check("言い換えて書かれた句は書かれたと見る", T.cover("仲間に細かく指図し、従わない者がいると自分の動きまで乱れる",
          "真っ白な髪を短く刈った少年冒険者。盗みで故郷を追われた。仲間に細かく指図する。") >= T.WRITTEN)
    check("関係の無い文は書かれていないと見る", T.cover("欲しい物など何も無いと話している", "遠い町から来た陰気な女性。冒険者に恋人を奪われた。") < T.WRITTEN)
    plan, line = T.Plan(), "{}の一人".format
    plan.species = KINDS[2]
    me, you = person("甲", "若い冒険者"), person("乙", "機械人形の給仕")
    T.finish([("a", me), ("b", you)], {"a": plan, "b": plan}, "ja", line)
    check("種類が書かれていない人物の紹介文にだけ種類を補う", me["description"] == "若い冒険者。機械人形の一人。" and you["description"] == "機械人形の給仕", (me, you))
    names = ["人間", "獣人", "機械人形"]
    for text, more in (("店を営む猫の獣人", 0), ("騒ぎを嫌う人間の女性", 0), ("人間の若い男の姿をした給仕", 0), ("人間嫌いの店主", 1), ("無口な店主", 1)):
        me = person("甲", text)
        T.finish([("a", me)], {"a": plan}, "ja", line, names)
        check("別の種類で書かれた人物に種類を補わない: {}".format(text), me["description"].count("機械人形の一人") == more, me)
    me = person("A", "A human woman who runs the inn", "Calm")
    T.finish([("a", me)], {"a": plan}, "en", "One of the {}".format, ["Human", "Doll"])
    check("英語: 別の種類で書かれた人物に種類を補わない", me["description"] == "A human woman who runs the inn", me)
    me = dict(person("甲", "機械人形の少女。幼い頃に捨てられた"), category="teenage girl", look_description="十代半ばに見える少年のような体",
              image_generation_prompt="1girl, teenage girl, red hair")
    T.finish([("a", me)], {"a": plan}, "ja", line)
    check("成人だけの種類の人物は、種別も文も大人に直る。昔の話はそのまま", me["category"] == "young woman" and me["description"].startswith(
        "機械人形の若い女性。幼い頃に捨てられた") and me["look_description"] == "二十代に見える若い男性のような体" and "teen" not in me["image_generation_prompt"], me)
    plan = T.Plan()
    plan.species = KINDS[0]
    keep = ("少女の頃に村を失った。", "少年時代は盗みで食べた。", "十代の頃に家を出た。", "拾った少女を育てている。", "少年の父親として働く。",
            "十代の娘がいる。", "When she was a girl, she lost her village.", "As a child, she sang.", "Orphaned as a child.",
            "She raises a boy alone.", "She misses her child.", "He has a teenage son.")
    turn = ("無口な少女。", "少女の頃のままの姿。", "少女の父親は鍛冶屋だ。", "十代の娘。", "少年を思わせる顔。", "A quiet girl.",
            "Dressed as a girl.", "She hides her child body.", "A teenage girl with a boy's build.")

    def described(text):
        one = dict(person("甲", text), category="young woman")
        T.grow_up(one)
        return one["description"]

    check("紹介文の昔の話と子どものことは直さない", [t for t in keep if described(t) != t] == [], [described(t) for t in keep])
    check("いまの姿の話と、どちらとも取れる形は直す", [t for t in turn if described(t) == t or re.search("少女|少年|(?<!二)十代|girl|boy", described(t))] == [],
          [described(t) for t in turn])
    past = dict(person("甲", "x"), category="young woman", look_description="少女の頃の面影")
    check("外見の欄は形によらず直す", T.grow_up(past) and "少女" not in past["look_description"], past)
    human = ("人間", "人族", "人類", "ヒト", "只人", "人", "普通の人間", "Human", "humans", "ordinary human")
    check("ふつうの人間の呼び名は、名前の全体で見る", all(T.PLAIN_HUMAN.search(n) for n in human)
          and not any(T.PLAIN_HUMAN.search(n) for n in ("機械人間", "人間型の機械", "半人間", "humanoid", "Half-human", "Superhuman")))
    child = dict(person("乙", "少女"), category="teenage girl")
    T.finish([("a", child)], {"a": plan}, "ja", line)
    check("ほかの種類の子どもは直さない", child["category"] == "teenage girl" and child["description"] == "少女")
    T.finish([("a", me)], {"a": plan}, "ja", line)
    check("ふつうの人間には補わない", "人間" not in me["description"])
    me = person("A", "A young traveler", "Cheerful.")
    plan = T.Plan()
    plan.description, plan.personality = [TABLE["en"]["fight"][0]], [TABLE["en"]["zeal"][1]]
    T.finish([("a", me)], {"a": plan}, "en")
    check("英語は空白でつなぎ、ピリオドで閉じる", me["description"] == "A young traveler. " + TABLE["en"]["fight"][0] + "."
          and me["personality"].startswith("Cheerful. Believes only pain"), me)
    check("英語: 語の形が変わっても書かれたと見る", T.cover(TABLE["en"]["fight"][0],
          "A scarred mercenary who always charges in first during a fight, trying to end things with a single blow.") >= T.WRITTEN)
    check("英語: 関係の無い文は書かれていないと見る", T.cover(TABLE["en"]["zeal"][5],
          "A quiet innkeeper with grey eyes who keeps every room clean and remembers what each guest likes to drink.") < T.WRITTEN)


def npc(name, category="young man", area="7"):
    return {"name": name, "category": category, "personality": "陽気", "description": "", "initial_location": {"area": area}}


def test_ties():
    print("[因縁]")
    for seed in range(60):
        npcs = {str(i): npc("人{}".format(i)) for i in range(9)}
        npcs["9"], npcs["10"], npcs["11"] = npc("子", "young girl"), npc("同じ"), npc("同じ")
        made = T.tie_people(npcs, list(npcs), TABLE["ja"], random.Random(seed), 4)
        used = [i for one, other, _p in made for i in (one, other)]
        if not (len(made) == 2 and len(set(used)) == 4 and not {"9", "10", "11"} & set(used) and all(
                npcs[b]["name"] in npcs[a]["personality"] and npcs[a]["name"] in npcs[b]["personality"]
                and "{o}" not in npcs[a]["personality"] for a, b, _p in made)):
            check("2組・別々の4人・子どもと同名を選ばず、双方に相手の名前", False, (seed, made))
            break
    else:
        check("2組・別々の4人・子どもと同名を選ばず、双方に相手の名前", True)
    check("3人の町には作らない", T.tie_people({str(i): npc("人{}".format(i)) for i in range(3)}, ["0", "1", "2"], TABLE["ja"],
                                      random.Random(1), 4) == [])


def test_answers():
    print("[ワールドの答え]")
    got = W.read_kinds({"mature": "no", "kinds": [
        {"name": "人間", "share": "60%", "human_look": "yes", "adventurer": "yes", "gentle": "no", "adult": "no"},
        {"name": "玩具", "share": 40, "human_look": "no", "adventurer": False, "gentle": True, "adult": "いいえ"},
        {"name": "人間", "share": 10}, {"name": "", "share": 5}, {"name": "0人", "share": 0}]})
    check("種類の答え", [(k["name"], k["share"], k["human_look"], k["gentle"], k["adult"]) for k in got["kinds"]]
          == [("人間", 60, True, False, False), ("玩具", 40, False, True, False)] and got["mature"] is False, got)
    check("読めない答えは None", W.read_kinds(None) is None and W.read_kinds({"kinds": []}) is None)
    doll, people = [kind("人間", 70), kind("人形", 30)], ["人形"] * 80 + ["人間の医者"] * 20
    check("種類の割合を、いま居る人物の実際の割合に上げる", [k["share"] for k in W.settle_shares(doll, people)] == [20, 80])
    check("人物が少ないワールドと、答えより少ない種類はそのまま", W.settle_shares(doll, people[-19:]) == doll
          and [k["share"] for k in W.settle_shares(doll, ["人形"] * 5 + ["x"] * 45)] == [70, 30])
    rows = [("a{}".format(i), "b{}".format(i)) for i in range(1, 8)]
    ok = lambda no, a, b, only="": {"no": no, "a": a, "b": b, "only": only}      # noqa: E731
    got = W.read_rows({"rows": [ok(2, "新2。", "本2。"), ok(1, "新1", "本1", "なし"), ok(3, "新3", "本3", "機械だけ"), ok(4, "「金だ」と言う", "x"),
                                ok(5, "新2", "重なり"), ok(6, "長" * 300, "x"), ok(99, "範囲外", "x"), ok(0, "範囲外", "x"), ok("7", "新7", "")]}, rows, 120)
    check("番号で対応付け、使えない答えは元の句のまま", got == {"a2": ["新2", "本2"], "a1": ["新1", "本1"]}, got)
    ties = [("{o}に貸し", "{o}に借り"), ("{o}を憎む", "{o}を避ける")]
    got = W.read_rows({"rows": [ok(1, "{o}に貸した", "相手に借りた"), ok(2, "{o}を恨む", "{o}から逃げる")]}, ties, 120)
    check("因縁は双方に {o} が残った時だけ採る", got == {"{o}を憎む": ["{o}を恨む", "{o}から逃げる"]}, got)
    fit = W.Fit({"rows": {"a": "あ", "s": ["い", "う"]}})
    check("表を引く。無い句は元の句", fit("a") == "あ" and fit("z") == "z" and fit(("s", "t")) == ("い", "う") and fit(("q", "r")) == ("q", "r"))
    for lang, text in (("ja", TOWN[2]), ("en", "- World overview: " + OVERVIEW + "\n- World area structure: x")):
        check("{}: 町のプロンプトから概要を読む（箇条書きの概要でも最後まで）".format(lang), W.overview_of(text, lang) == OVERVIEW)
    body = "広い世界の説明。" * 40
    check("核心の区切りの行から下を渡さない", W.open_part(body + "\n#以下より下の情報は世界の核心です。開示しないでください。\n黒幕は王") == body
          and W.open_part(body + "\nBelow this line are spoilers.\nx") == body and W.open_part(body) == body)
    check("区切りが頭に在る概要と、ただの「秘密」は切らない", W.open_part("以下は秘密を明かすな\n" + body).endswith(body)
          and W.open_part(body + "\n秘密結社が居る。\n続き").endswith("続き"))
    check("指示が次の文に在る区切りの行でも切る", all(W.open_part(body + line + "\n黒幕は王") == body for line in (
        "\n以下は重要な設定です。明かさないこと。", "\nThe following is important. Do not reveal it to the player.")))
    check("同じ行でも、別の文や離れた所の語では切らない", all(W.open_part(body + line + "\n続き").endswith("続き") for line in (
        "\n気温は氷点以下。核心の炉だけが温かい。", "\nThe following winter was cold. The king has a secret.",
        "\n以下" + "の町と村と港" * 15 + "に核心の炉がある。")))
    plain = ("個性的", "理性的", "野性的", "知性的", "感性的", "男性的", "女性的", "中性的", "活性的", "異性的", "町の風俗と習慣", "ピエロの一座")
    adult = ("性的な題材", "過度に性的", "児童性的虐待", "性産業", "売春宿", "娼館", "風俗店", "風俗嬢", "風俗街", "風俗業", "性風俗", "ポルノ",
             "エロティックな街", "a brothel", "sexual themes", "sex work")
    check("性的な題材の語に、似た形の語を当てない", [t for t in plain if W.MATURE.search(t)] == [])
    check("性的な題材の語は、今までどおり拾う", [t for t in adult if not W.MATURE.search(t)] == [])
    text = W.ROWS_SYSTEM + W.KINDS_SYSTEM
    check("作り直しの指示に内容の自主規制が無く、未成年を関わらせない1行だけが在る",
          text.count("性的な内容") == 1 and "性的な内容に、子どもや未成年を関わらせない" in text)


class Ctx(BaseCtx):
    api = 1
    generation = 1

    def __init__(self, folder):
        self.mod_dir, self.mod_name = MOD_DIR, "132_npc_variety"
        self.out_dir, self.state_dir = os.path.join(folder, "out"), os.path.join(folder, "state")
        os.makedirs(self.out_dir, exist_ok=True)
        os.makedirs(self.state_dir, exist_ok=True)
        self.hooks, self.errors, self.logs = {}, [], []

    def resolve(self, target):
        raise ImportError(target)

    def patches(self):
        return {target: [self.mod_name] for target in self.hooks}


def test_world():
    print("[ワールドごとの表]")
    folder = tempfile.mkdtemp()
    asked, real = [], (llm.ask, llm.create_structure)
    fail = {"kinds": 0}
    gate = threading.Event()
    gate.set()

    def ask(ctx, manager, message, **kw):
        asked.append((manager, message, threading.current_thread().name))
        gate.wait(5)
        if manager == W.MANAGER_KINDS:
            if fail["kinds"]:
                fail["kinds"] -= 1
                return None
            return {"mature": False, "kinds": [kind("人間", 50), kind("玩具", 50, human=False, adventurer=False)]}
        rows = [json.loads(line) for line in message[1]["content"].splitlines() if line.startswith("{")]
        return {"rows": [dict(r, a=r["a"] + "改", b=r.get("b", "") + "改", only="") for r in rows]}

    shapes = {}

    def create(ctx, name, fields, **kw):
        shapes[name] = {key: value[0] for key, value in fields.items()}
        return type(name, (), {})

    llm.ask, llm.create_structure = ask, create
    try:
        ctx, notes = Ctx(folder), []
        extra = mod.Tables(MOD_DIR, notes.append)
        store = W.new_store()
        make = lambda: W.WorldFit(ctx, store, extra.axes, lambda lang: 200, notes.append)      # noqa: E731
        worlds = make()
        other = types.SimpleNamespace(save_data_dict=None, world_dict={"world_data": {"name": "別", "overview": "別の世界"}, "npcs": {}})
        got = {}
        # 裏のスレッドから（ゲームの生成と同じ）
        thread = threading.Thread(target=lambda: got.update(fit=worlds.fit(OVERVIEW, "ja", other, wait=True)))
        thread.start()
        thread.join(20)
        check("住人の種類の答えを待ってから町を作る", [k["name"] for k in got["fit"].kinds] == ["人間", "玩具"], notes)
        store["rows_worker"].drain(20)
        axes = extra.axes("ja")
        kinds = dict(shapes.get("NpcVarietyKind") or {}, mature=(shapes.get("NpcVarietyKinds") or {}).get("mature"))
        check("はい・いいえは真偽値で受ける（文字列だとローカルのモデルが書き続ける）",
              all(kinds.get(k) is bool for k in ("human_look", "adventurer", "gentle", "adult", "mature")), kinds)
        check("軸ごとに1回ずつ聞く（裏の顔9・来歴9）", len(axes) == 18 and sum(m == W.MANAGER_ROWS for m, *_ in asked) == 18,
              (len(axes), len(asked)))
        check("概要を渡し、埋め所が残っていない", all(OVERVIEW in m[0]["content"] and not re.search(r"\{(overview|language|samples)\}", m[0]["content"])
              and not re.search(r"\{(what|count|rows)\}", m[1]["content"]) for _n, m, _t in asked))
        check("世界名の分からない間はファイルに書かない", not os.path.isdir(os.path.join(ctx.state_dir, "npc_variety"))
              or not os.listdir(os.path.join(ctx.state_dir, "npc_variety")))
        fit = worlds.fit(OVERVIEW, "ja", other)
        source = TABLE["ja"]["zeal"][0]
        check("作り直した句が引ける", fit(source) == source + "改" and fit(TABLE["ja"]["tie"][0]["pair"])[1].endswith("改"), fit(source))
        check("話し方の癖は作り直さない", fit(TABLE["ja"]["talk"][0]) == TABLE["ja"]["talk"][0])
        app = types.SimpleNamespace(save_data_dict=None, world_dict={"world_data": {"name": "箱庭", "overview": OVERVIEW},
                                    "npcs": {"1": {"name": "見本の人", "profile": "ここに居る人"}}})
        count = len(asked)
        worlds.fit(OVERVIEW, "ja", app)
        path = os.path.join(ctx.state_dir, "npc_variety", "箱庭.json")
        check("世界名が分かったら書き出し、聞き直さない", os.path.isfile(path) and len(asked) == count)
        store = W.new_store()
        worlds = make()
        fit = worlds.fit(OVERVIEW, "ja", app)
        check("起動し直してもファイルから引き、聞き直さない", fit(source) == source + "改" and fit.kinds and len(asked) == count)
        app.world_dict["world_data"]["overview"] = "すっかり変わった世界"
        fit = worlds.fit("すっかり変わった世界", "ja", app)
        check("画面を描くスレッドでは待たない（最初は元の句・種類なし）", not fit.kinds or len(asked) > count)
        store["kinds_worker"].drain(20)
        store["rows_worker"].drain(20)
        check("概要が変わったら作り直す", len(asked) == count + 19, len(asked) - count)
        check("いま居る人物の見本を渡す", any("見本の人: ここに居る人" in m[0]["content"] for n, m, _t in asked if n == W.MANAGER_KINDS))
        store, fail["kinds"] = W.new_store(), 9
        worlds, count = make(), sum(m == W.MANAGER_KINDS for m, *_ in asked)
        for _ in range(5):
            worlds.fit("聞けない世界", "ja", other)
            store["kinds_worker"].drain(20)
        store["rows_worker"].drain(20)
        check("失敗は2回まで", sum(m == W.MANAGER_KINDS for m, *_ in asked) - count == 2)
        count = len(asked)
        fit = worlds.fit("まだ聞いていない世界", "ja", other, enabled=False)
        check("オフなら聞かず、元の句", len(asked) == count and fit(source) == source and not fit.kinds)
    finally:
        llm.ask, llm.create_structure = real
        shutil.rmtree(folder, ignore_errors=True)


def test_route():
    print("[経路]")
    folder = tempfile.mkdtemp()
    old = (ui.find_app, mod.WORLD_FIT, mod.TALK_RATE)
    ui.find_app = lambda *a, **k: None
    mod.WORLD_FIT = False
    try:
        ctx = Ctx(folder)
        mod.apply(ctx)
        target = "scripts.llm.llm_manager:send_request"
        turns = lambda texts: [{"role": "system", "content": t} for t in texts[:-1]] + [      # noqa: E731
            {"role": "user", "content": texts[-1]}]
        sent = []

        def send(manager, message, structure=None, reply=None):
            return llm.send_through(target, False, lambda m, msg, s=None: (sent.append(msg), reply)[1], (manager, message, None), {})

        result = obj(answer_for(None, {"wards": [("inn", person("宿")), ("underworld_office", person("裏"))],
                                       "residents": [person("住{}".format(i)) for i in range(3)],
                                       "adventurers": [person("冒{}".format(i)) for i in range(3)]}))
        send("create_settlement_detail", turns(TOWN), reply=result)
        office = result.settlement_structure.wards[0].facilities[1].owner
        prompt = sent[-1][-1]["content"]
        line = next(row for row in prompt.splitlines() if row.startswith("- underworld_office の owner"))
        wanted = line.split("personality に必ず書く: ")[1].rstrip("。").split("。")[0]
        check("プロンプトで名指しした句が、返答の同じ人物の性格に入る", wanted in office.personality, (wanted, office.personality))
        check("例外なし", not ctx.errors, ctx.errors)
        send("create_settlement_detail", turns(TOWN), reply="{}")
        check("文字列の返答は触らない", not ctx.errors)
        # 町のプロンプトから概要を読めない時、遊んでいるワールドの表を引かない
        fits, real_fit, real_overview = [], W.WorldFit.fit, ui.world_overview
        W.WorldFit.fit = lambda self, overview, *a, **k: fits.append(overview) or W.Fit(None, overview)
        ui.world_overview = lambda _app: "遊んでいるワールドの概要"
        ui.find_app = lambda *a, **k: types.SimpleNamespace()
        try:
            send("create_settlement_detail", turns([t.replace("- 世界の概要:", "- 概要:") for t in TOWN]), reply="{}")
            blind = list(fits)
            send("create_settlement_detail", turns(TOWN), reply="{}")
        finally:
            W.WorldFit.fit, ui.world_overview = real_fit, real_overview
            ui.find_app = lambda *a, **k: None
        check("概要を読めない町は、遊んでいるワールドの表を引かず同梱の句で作る", blind == [] and fits == [OVERVIEW], (blind, fits))
        own = turns(TOWN)
        send(W.MANAGER_KINDS, own, reply=None)
        check("自分の頼みには種を付けない", sent[-1][-1]["content"] == TOWN[-1])
        mod.TALK_RATE = 100
        about = [{"role": "system", "content": "口調を作る"}, {"role": "user", "content": "【甲の情報】\n- 性格: 陽気\n"}]
        reply = Obj(speech_style="粗野", skills=[])
        send("npc_detail_generater", about, reply=reply)
        check("口調に癖が1つ付く", reply.speech_style.startswith("粗野。") and reply.speech_style[3:].rstrip("。") in TABLE["ja"]["talk"], reply.speech_style)
        reply = Obj(speech_style="粗野", skills=[])
        send("npc_detail_generater", [about[0], {"role": "user", "content": "【甲の情報】\n- 性格: 一人称は「余」\n"}], reply=reply)
        check("口調の決めてある人物には付けない", reply.speech_style == "粗野")
        for kind in ("実体", "辞書"):
            named = lambda name: dict(person(""), name=name, category="young man", personality="陽気")      # noqa: E731
            result = answer_for(None, {"wards": [("inn", named("宿")), ("guild", named("ギ")), ("general_store", named("雑"))],
                                       "residents": [named("住{}".format(i)) for i in range(4)],
                                       "adventurers": [named("冒{}".format(i)) for i in range(3)]})
            result = obj(result) if kind == "実体" else result
            send("create_settlement_detail", turns(TOWN), reply=result)
            people = dict((T.field(p, "name"), T.field(p, "personality")) for _k, p in T.town_people(result, dict(mod.TOWN_OWNERS)))
            tied = [name for name, text in people.items() if any(other in text for other in people if other != name)]
            check("{}: 最初の町でも、返答の段階で因縁が双方に付く".format(kind), len(tied) == 2, people)
            residents = [T.field(p, "personality") for p in T.field(result, "residents")]
            check("{}: ワールドに入らない住人には何も足さない".format(kind), residents == ["陽気"] * 4, residents)
        check("ワールドに入らない住人をプロンプトで名指ししない", "residents の" not in sent[-1][-1]["content"]
              and "adventurers の3人目" in sent[-1][-1]["content"])
        check("例外なし（全部通した後）", not ctx.errors, ctx.errors)
    finally:
        ui.find_app, mod.WORLD_FIT, mod.TALK_RATE = old
        shutil.rmtree(folder, ignore_errors=True)


def test_rewrite():
    print("[1人ずつの書き直し]")
    folder = tempfile.mkdtemp()
    old = (ui.find_app, mod.WORLD_FIT, mod.TALK_RATE, mod.REWRITE, llm.ask, llm.create_structure)
    ui.find_app = lambda *a, **k: None
    mod.WORLD_FIT, mod.TALK_RATE = False, 0
    asked, reply = [], {}

    def ask(ctx, manager, message, **kw):
        asked.append((manager, message))
        return reply.get("next")

    llm.ask, llm.create_structure = ask, lambda *a, **k: type("S", (), {})
    good = {"description": "この町で長く店を続けてきた。朝は早く、昼には帳面を付けている。",
            "personality": "客が来るたびに手を止め、用件を最後まで聞いてから品を出す。急ぐ者には先に包んで渡し、代金は後でよいと言う。\n"
                           "帰り際には必ず次に来る日を訊く。" * 2}
    try:
        # ---- 部品
        head, tail = "几帳面だ。朝が早い。", "本当は追われている。乙に借金がある。"
        check("足した文を末尾から分ける", R.split_tail(head + tail, tail) == (head, tail) and R.split_tail(head, "") == (head, ""))
        renamed = tail.replace("乙", "ヴェルナ")
        check("足した文の中の名前が変わっていても分ける", R.split_tail(head + renamed, tail) == (head, renamed))
        check("別の文に変わっていたら分けない", R.split_tail("すっかり別の話になった。海が好きだ。山も好きだ。", tail) is None)
        plan = T.Plan("甲")
        plan.personality, plan.description, plan.truth, plan.talk = ["嘘が上手い"], ["傷を隠している"], "本当は追われている", "早口"
        plan.calm, plan.hints = True, ["川沿いの生まれ"]
        me = dict(person("甲"), description="傷を隠している。", personality="嘘が上手い")
        parts = {}
        T.finish([("a", me)], {"a": plan}, "ja", None, (), parts)
        record = R.draft(me, plan, parts[0], "ja")
        check("控えに句・材料・足した文が入る", record["personality_must"] == ["嘘が上手い"] and record["description_must"] == ["傷を隠している"]
              and record["hints"] == ["川沿いの生まれ"] and record["calm"] and "追われている" in record["tail"] and "早口" in record["tail"]
              and me["personality"] == "嘘が上手い。" + record["tail"], record)
        who = {"name": "甲", "job": "inn", "look": "白髪", "profile": me["description"], "personality": me["personality"]}
        text = R.messages(record, who, "嘘が上手い。", "広い世界")
        body = text[0]["content"] + text[1]["content"]
        check("頼みに埋め所が残らず、隠している本当のことを渡さない", not re.search(r"\{\w+\}", body) and "追われている" not in body
              and "広い世界" in body and "川沿いの生まれ" in body and R.CALM in body and R.HARD not in body and "宿の主" in body, body[-400:])
        read = lambda **kw: R.read_answer(dict(good, **kw), record, "嘘が上手い。")     # noqa: E731
        check("答えを読む（改行は詰める）", read() and "\n" not in read()[1])
        check("使えない答えを採らない", R.read_answer(None, record, "") is None and read(personality="") is None
              and read(personality="陽気です。毎日よく笑っています。客にも優しいです。") is None and read(description="必ず書くの内容を書いた人物の紹介。") is None
              and read(description="並外れて大柄な老 man である。町の片隅に暮らす。") is None and read(personality="長い。" * 400) is None)
        check("欄の名前の写りは、仮名に接していても採らない", read(description="descriptionはこの町の宿の主である。朝は早い。") is None
              and read(personality=good["personality"] + "以上がpersonalityである。") is None)
        child = R.read_answer({"description": "町の少女である。元気に店を手伝っている。", "personality": good["personality"]}, dict(record, adult=True), "x")
        check("成人だけの種類は、大人の言い方に直す", child and "少女" not in child[0], child)

        check("世界の概要に在る英単語は採り、無い英単語は採らない",
              R.read_answer(dict(good, description="町の AI に仕える整備士である。朝は早い。"), record, "", "町は AI が治める")
              and read(description="町の AI に仕える整備士である。朝は早い。") is None)
        english = dict(record, lang="en", species=[])
        plain = {"description": "She has kept this shop in town for many years.",
                 "personality": "Her cheerful personality hides nothing. She greets every customer by name."}
        check("英語の答えは、普通の語の personality では落とさず、見出しの形なら落とす", R.read_answer(plain, english, "")
              and R.read_answer(dict(plain, personality="personality: She greets every customer by name."), english, "") is None)
        plan = T.Plan("乙")
        plan.species = {"name": "塩の民", "adult": False}
        line = lambda name: name + "の一人"        # noqa: E731
        me = dict(person("乙"), description="背の高い塩の民。", personality="手を止めない。")
        parts = {}
        T.finish([("b", me)], {"b": plan}, "ja", line, ("塩の民",), parts)
        record = R.draft(me, plan, parts[0], "ja", line)
        lost = R.read_answer(good, record, "手を止めない。")
        held = R.read_answer(dict(good, description="塩の民として、この町で長く店を続けてきた。"), record, "手を止めない。")
        check("住人の種類が書き直しで消えたら紹介に足し、残っていれば足さない", lost and lost[0].endswith("塩の民の一人。")
              and held and held[0].count("塩の民") == 1, (lost, held))
        zealot, quiet = T.Plan("甲"), T.Plan("乙")
        zealot.personality, quiet.calm = ["古いやり方だけが町を守ってきたと信じている"], True
        zealot.kinds = ["zeal"]
        pair = [("a", dict(person("甲"), description="店の主。", personality="よく笑う。")),
                ("b", dict(person("乙"), description="町の長。", personality="古いやり方だけが町を守ってきたと信じている。"))]
        parts = {}
        T.finish(pair, {"a": zealot, "b": quiet}, "ja", None, (), parts)
        record = R.draft(pair[1][1], quiet, parts[1], "ja")
        check("ほかの人物の強い句が入った人物は、平穏な人物として書き直さない",
              record["personality_must"] == zealot.personality and record["hard"] and not record["calm"], record)

        # ---- 町の返答から一括生成まで
        ctx = Ctx(folder)
        mod.apply(ctx)
        store = getattr(sys, mod.STORE_ATTR)
        target = "scripts.llm.llm_manager:send_request"
        turns = [{"role": "system", "content": t} for t in TOWN[:-1]] + [{"role": "user", "content": TOWN[-1]}]
        path = os.path.join(ctx.state_dir, "npc_variety", "箱庭.people.json")

        def town():
            """町を1つ作り、その人物が入った世界の辞書を返す。"""
            store["loose"].clear()
            result = obj(answer_for(None, {
                "wards": [(kind_, dict(person("主" + kind_), description="{}の紹介の文。".format(kind_), personality="{}の性格の文。".format(kind_)))
                          for kind_ in ("inn", "guild", "general_store")],
                "residents": [], "adventurers": [dict(person("冒険者{}".format(i)), description="冒険者その{}の紹介。".format(i),
                                                      personality="冒険者その{}の性格。".format(i)) for i in range(3)]}))
            llm.send_through(target, False, lambda m, msg, s=None: result, ("create_settlement_detail", turns, None), {})
            rows = [p for _k, p in T.town_people(result, dict(mod.TOWN_OWNERS))]
            npcs = {str(i): {"name": p.name, "job": "inn", "profile": p.description, "personality": p.personality,
                             "look_description": p.look_description} for i, p in enumerate(rows)}
            npcs["old"] = {"name": "前から居る人", "profile": "ずっと前から住む。", "personality": "静かに暮らす。"}
            return {"world_data": {"name": "箱庭", "overview": OVERVIEW}, "npcs": npcs}

        mod.REWRITE = R.BULK
        world = town()
        check("町の返答で控えが残る（まだファイルには書かない）", len(store["loose"]) == 1 and not os.path.exists(path))
        generate, write_file, talk = ctx.hooks[R.TASK_TARGET], ctx.hooks[R.WRITE_TARGET], ctx.hooks[R.DETAIL_TARGET]
        ran = []
        step = lambda kind_, *ids: generate(lambda _s, t, w: ran.append((t.kind, dict(w["npcs"].get(ids[0], {})) if ids else None)),      # noqa: E731
                                            None, types.SimpleNamespace(kind=kind_, ids=ids, label=""), world)
        write_file(lambda *a: None, "x", {"world_data": {"name": "別の世界"}, "npcs": {"1": {"profile": "別人。", "personality": "別人の性格。"}}})
        check("別のワールドの書き出しでは動かない", len(store["loose"]) == 1 and not os.path.exists(path))

        def broken(_self, _task, _world):
            raise RuntimeError("町を作れなかった")

        try:
            generate(broken, None, types.SimpleNamespace(kind="area", ids=("x",), label=""), world)
            raised = False
        except RuntimeError:
            raised = True
        check("町のタスクが失敗したら、例外はそのまま通し、控えをファイルへ移さない", raised and not os.path.exists(path))
        world["npcs"]["0"]["name"] = "改名した主"
        for npc in world["npcs"].values():
            npc["personality"] = npc["personality"].replace("主inn", "改名した主")
        step("area", "x")
        kept = json.load(open(path, encoding="utf-8"))["people"]
        check("町のタスクの後で、その世界のファイルへ移る", not store["loose"] and len(kept) == 6, len(kept))
        before = {key: dict(npc) for key, npc in world["npcs"].items()}
        for answer_ in (None, good):
            reply["next"] = answer_
            try:
                generate(broken, None, types.SimpleNamespace(kind="npc", ids=("0",), label=""), world)
                raised = False
            except RuntimeError:
                raised = True
            check("人物の詳細の生成が失敗したら、例外は通し、文と控えを元に戻す（書き直し{}）".format("あり" if answer_ else "なし"),
                  raised and world["npcs"]["0"] == before["0"]
                  and len(json.load(open(path, encoding="utf-8"))["people"]) == 6, world["npcs"]["0"])
        reply["next"] = good
        step("npc", "0")
        after = world["npcs"]["0"]
        tail = next(r["tail"] for r in kept if r["profile"] == before["0"]["profile"])
        check("人物のタスクの前に書き直し、名前と外見は変えない", ran[-1][1]["profile"] == good["description"]
              and after["personality"].startswith("客が来るたびに") and after["name"] == "改名した主"
              and after["look_description"] == before["0"]["look_description"], after)
        check("足した文の数が末尾に残る", len(R.END.findall(tail)) == 0 or R.same(after["personality"][-len(tail) - 8:], tail) > 0.4, (tail, after))
        check("使った控えは消える", len(json.load(open(path, encoding="utf-8"))["people"]) == 5)
        count = len(asked)
        step("npc", "0")
        step("npc", "old")
        step("shop", "0")
        check("2度目・控えの無い人物・ほかのタスクでは聞かない", len(asked) == count and world["npcs"]["old"] == before["old"])
        reply["next"] = {"description": "短い", "personality": "短い"}
        step("npc", "1")
        check("使えない答えは2回聞いて、元の文のまま", len(asked) == count + 2 and world["npcs"]["1"] == before["1"] and ran[-1][0] == "npc")
        for index in range(2, 6):
            step("npc", str(index))
        check("全員が済んだら、控えのファイルごと消える", not os.path.exists(path))
        check("自分の頼みの名前で送る", {m for m, _t in asked} == {R.MANAGER})

        # ---- 初めての会話
        reply["next"] = good
        for mode, wanted in ((R.BULK, False), (R.ALWAYS, True)):
            mod.REWRITE = mode
            world = town()
            save = json.loads(json.dumps(world))
            write_file(lambda *a: None, "x", save)
            app = types.SimpleNamespace(save_data_dict=save, world_dict=world)
            npc = save["npcs"]["2"]
            character = types.SimpleNamespace(id="2", name=npc["name"], profile=npc["profile"], personality=npc["personality"])
            seen, was = [], npc["profile"]
            real = ui.world_overview
            ui.world_overview = lambda _app: OVERVIEW

            def fail():
                try:
                    talk(broken_talk, app, character)
                except RuntimeError:
                    seen.append("raised")

            def broken_talk(_self, _character):
                raise RuntimeError("詳細を作れなかった")

            try:
                thread = threading.Thread(target=fail)
                thread.start()
                thread.join(10)
                check("「{}」: 会話の前の生成が失敗したら、文と控えを元に戻す".format(mode), seen == ["raised"]
                      and {save["npcs"]["2"]["profile"], world["npcs"]["2"]["profile"], character.profile} == {was}
                      and len(json.load(open(path, encoding="utf-8"))["people"]) == 6, seen)
                seen.clear()
                thread = threading.Thread(target=lambda: talk(lambda _s, c: seen.append(c.profile), app, character))
                thread.start()
                thread.join(10)
            finally:
                ui.world_overview = real
            texts = {seen[0], save["npcs"]["2"]["profile"], world["npcs"]["2"]["profile"], character.profile}
            check("「{}」: 会話の直前に{}".format(mode, "書き直し、世界・セーブ・人物が揃う" if wanted else "は書き直さない"),
                  texts == {good["description"] if wanted else was}, texts)
            check("「{}」: 控えは消える".format(mode), len(json.load(open(path, encoding="utf-8"))["people"]) == 5)
            os.remove(path)
            store["people"]._buckets.clear()
        mod.REWRITE = R.OFF
        town()
        check("「しない」では控えを残さない", not store["loose"])
        check("例外なし", not ctx.errors, ctx.errors)
    finally:
        ui.find_app, mod.WORLD_FIT, mod.TALK_RATE, mod.REWRITE, llm.ask, llm.create_structure = old
        shutil.rmtree(folder, ignore_errors=True)


for test in (test_tables, test_draw, test_duty, test_work, test_wild, test_calm, test_prompt, test_finish, test_ties, test_answers, test_world, test_route, test_rewrite):
    test()
print("\n{} check(s), {} failure(s)".format(len(passed) + len(failures), len(failures)))
sys.exit(1 if failures else 0)
