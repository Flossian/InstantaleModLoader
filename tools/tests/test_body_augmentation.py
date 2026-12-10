# -*- coding: utf-8 -*-
"""350_body_augmentation の規則をゲーム抜きで通す。

    python tools/tests/test_body_augmentation.py

  見立て … LLM の答えの検算（表に無い部位・能力値・特殊効果を落とす、断りの理由、名前の長さ）。伸びと代償は重ねない
  量     … レア度・仕立て・違法で量の段が動く。特殊効果は設定のレア度から、違法は必ず。違法には暴走か侵食が付く
  代償   … 能力値の代償の幅。戦闘の代償は合法なら能力値と片方（見立てごとに固定）、違法は両方。量と表示
  料金   … 料金・日数・取り外しの割合。違法の割増
  失敗   … 仕立てとレア度で上がり、耐久と判断で下がる。下限と上限
  枠     … 合法は1つめだけ、違法は2つめに重ねられる
  合計   … 能力値と戦闘の効果の足し方。同調・痛覚遮断
  サイクル … 侵食・傷が開く・自己修復のサイクル（日数と依頼の終わり）、上限
  世界観 … 判定の検算と、設定の語の優先
  施設の主 … 治療院・裏の事務所の主の素性に足す文と返事の決まり、ボタンの名前
  設定   … mod.json の既定値と入口の定数が一致する
  英語   … 画面の片と言葉が英語の表で引ける。既定でない語と LLM へ送る文は原文のまま
"""
import ast
import contextlib
import importlib.util
import json
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
MODS_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime", "mods"))
RUNTIME_DIR = os.path.dirname(MODS_DIR)
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)     # rules.py はローダの `battle_effects` の値（毒の割合など）を読む


def find_mod(suffix):
    matches = sorted(name for name in os.listdir(MODS_DIR)
                     if name.endswith(suffix) and os.path.isfile(os.path.join(MODS_DIR, name, "mod.json")))
    if len(matches) != 1:
        raise SystemExit("cannot find the mod *{}: {}".format(suffix, matches))
    return os.path.join(MODS_DIR, matches[0])


MOD_DIR = find_mod("_body_augmentation")
PACKAGE = "instantale_mod_test_body_augmentation"


def load(name):
    if PACKAGE not in sys.modules:
        package = types.ModuleType(PACKAGE)
        package.__path__ = [MOD_DIR]
        sys.modules[PACKAGE] = package
    full = "{}.{}".format(PACKAGE, name)
    spec = importlib.util.spec_from_file_location(full, os.path.join(MOD_DIR, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[full] = module
    spec.loader.exec_module(module)
    return module


rules = load("rules")
prompts = load("prompts")

FAILURES = []


def check(cond, what):
    if not cond:
        FAILURES.append(what)
        print("FAIL", what)


INFO = {"name": "人工筋繊維", "description": "伸縮する繊維の束", "item_type": "material", "rarity": "rare",
        "value": 12, "detail": "other_material"}


def test_appraisal():
    raw = {"usable": "true", "part": "arms", "name": "強化義腕ほげほげほげほげほげ", "description": "x" * 100,
           "boost": "strength, 器用, nonsense", "cost": "charisma", "special": "teleport", "finish": "weird"}
    got = rules.normalize_appraisal(raw)
    check(got and got["part"] == "arms", "part kept")
    check(got["name"] == "強化義腕ほげほげほげほげほげ", "name kept whole (cut only for the life log)")
    check(got["description"] == "x" * 100, "description kept whole (screen only)")
    long_reason = "紙は体に入らない" * 20
    check(rules.normalize_appraisal({"usable": "false", "reason": long_reason})["reason"] == long_reason,
          "reason kept whole (ledger only)")
    long_name = "強化義腕ほげほげほげほげほげほげほげほげ"
    check(rules.life_name(long_name, "ja") == long_name[:rules.NAME_LIMIT] + "…",
          "life log name cut at NAME_LIMIT with an ellipsis")
    check(rules.life_name("強化義腕ほげほげほげほげ", "ja") == "強化義腕ほげほげほげほげ",
          "a name a little over the asked 12 is not cut in the life log")
    check(rules.NAME_LIMIT > prompts.ask_limit("name", "ja"), "life log limit leaves room over the asked length")
    check(rules.life_name("短い名", "ja") == "短い名", "short life log name untouched")
    check(rules.life_name("x" * 60, "en") == "x" * 40 + "…", "english life log name cut at the english limit")
    check(got["boost"] == ["strength", "dexterity"], "boost from keys and names: {}".format(got["boost"]))
    check(got["cost"] == "charisma", "cost from the answer: {}".format(got["cost"]))
    check(got["special"] == "pierce", "unknown special -> the part's first")
    check(got["finish"] == rules.PROCESSED, "unknown finish -> processed")
    check(rules.normalize_appraisal({"usable": "true", "part": "tail", "name": "x"}) is None, "bad part -> None")
    check(rules.normalize_appraisal({"usable": "true", "part": "腕", "name": "x"})["part"] == "arms", "japanese part")
    refused = rules.normalize_appraisal({"usable": "false", "reason": "紙は体に入らない"})
    check(refused == {"usable": False, "reason": "紙は体に入らない", "rule": rules.APPRAISAL_RULE}, "refused")
    check(got["rule"] == rules.APPRAISAL_RULE, "rule version on usable")
    check(rules.normalize_appraisal("text") is None, "not a dict")
    got = rules.normalize_appraisal({"usable": "true", "part": "head", "name": "x", "special": "painblock"})
    check(got["special"] == "painblock" and got["boost"] == ["intelligence", "strength"] and got["cost"] == "wisdom",
          "head defaults (one boost -> the part's, then the first left) {}".format(got))
    check(got["restricted"] is False, "not restricted unless told")
    check(got["drawback"] == "falter", "head drawback default {}".format(got))
    got = rules.normalize_appraisal({"usable": "true", "part": "arms", "name": "x", "restricted": "true",
                                     "boost": "strength, dexterity"})
    check(got["restricted"] is True and got["boost"] == ["strength", "dexterity"], "restricted and two boosts")
    got = rules.normalize_appraisal({"usable": "true", "part": "body", "name": "x", "drawback": "FRAGILE"})
    check(got["drawback"] == "fragile", "drawback from the answer")
    got = rules.normalize_appraisal({"usable": "true", "part": "body", "name": "x", "drawback": "反動"})
    check(got["drawback"] == "backlash", "drawback from the japanese name")
    got = rules.normalize_appraisal({"usable": "true", "part": "organs", "name": "x", "drawback": "weak"})
    check(got["drawback"] == "unmend", "unknown drawback -> part default")
    got = rules.normalize_appraisal({"usable": "true", "part": "arms", "name": "x", "boost": "charisma",
                                     "cost": "charisma"})
    check(got["boost"] == ["charisma", "strength"] and got["cost"] == "dexterity",
          "cost equal to boost -> part default {}".format(got))
    check(rules.normalize_appraisal({"usable": "true", "part": "legs", "name": "x", "special": "painblock"})
          ["special"] == "evade", "special of another part is dropped")


def test_costs():
    check(rules.cost_for("arms", ["strength"], "wisdom") == "wisdom", "any ability can be the cost")
    check(rules.cost_for("arms", ["dexterity"], "dexterity") == "charisma" or
          rules.cost_for("arms", ["dexterity"], "dexterity") not in ("dexterity",), "never the boosted one")
    check(rules.cost_for("arms", ["strength"], None) == "dexterity", "no answer -> part default")
    check(rules.cost_for("arms", ["dexterity"], None) == "strength", "default boosted -> first free ability")
    check(rules.cost_for("arms", ["strength"], "nonsense") == "dexterity", "unknown -> part default")
    for part in rules.PARTS:
        check(rules.PART_BOOST[part] != rules.PART_COST[part], "default boost differs from cost: " + part)
    check(rules.cost_range("common", False) == (0, 1) and rules.cost_range("magical", False) == (0, 1),
          "legal low 0..1")
    check(rules.cost_range("epic", False) == (1, 2) and rules.cost_range("mythic", False) == (1, 2), "legal high 1..2")
    check(rules.cost_range("rare", True) == (1, 3) and rules.cost_range("legendary", True) == (2, 4),
          "illegal 1..3 / 2..4")
    for part in rules.PARTS:
        check(rules.PART_COST[part] != "charisma", "default cost is not charisma: " + part)
        check(rules.PART_DRAWBACK[part] in rules.DRAWBACKS, "default drawback: " + part)

    class Fixed(object):
        def __init__(self, pick):
            self.pick = pick

        def randint(self, low, high):
            return low if self.pick == "low" else high

    record = rules.make_record(appraisal(), INFO, None, False, 0, 1, "", rng=Fixed("low"))
    check("strength" not in record["abilities"], "cost 0 leaves no cost")
    record = rules.make_record(appraisal(), INFO, None, False, 0, 1, "", rng=Fixed("high"))
    check(record["abilities"]["strength"] == -1, "cost 1")
    record = rules.make_record(appraisal(), dict(INFO, rarity="mythic"), None, True, 0, 1, "", rng=Fixed("high"))
    check(record["abilities"]["strength"] == -4, "illegal up to 4")
    check(rules.cost_piece(appraisal(), "rare", False) == ("筋力 0〜−1", rules.MINUS), "estimate 0..-1")
    check(rules.cost_piece(appraisal(), "epic", True) == ("筋力 −2〜−4", rules.MINUS), "estimate -2..-4")


def test_drawbacks():
    ability = appraisal()                     # 腕・義腕は能力値の側
    battle = dict(appraisal(), name="義手")   # 腕・義手は戦闘の側
    check(rules.cost_side(ability) == rules.COST_ABILITY and rules.cost_side(battle) == rules.COST_BATTLE,
          "sides of the test appraisals")
    check(rules.cost_side(dict(ability)) == rules.cost_side(ability), "the side is fixed per appraisal")
    legal = rules.build_effects(ability, "epic", False)
    check(legal["drawback"] == {} and legal["abilities"]["strength"] == -2, "legal ability side {}".format(legal))
    legal = rules.build_effects(dict(battle, drawback="fragile"), "epic", False)
    check(legal["drawback"] == {"fragile": 5} and "strength" not in legal["abilities"],
          "legal battle side {}".format(legal))
    check(rules.cost_piece(battle, "epic", False) is None, "no ability estimate on the battle side")
    check(rules.build_effects(dict(battle, drawback="unmend"), "common", False)["drawback"] == {"unmend": 15},
          "legal unmend 15")
    low = rules.build_effects(dict(ability, drawback="falter"), "magical", True)
    check(low["drawback"] == {"falter": 3} and low["abilities"]["strength"] == -3, "illegal low both {}".format(low))
    falter = [rules.drawback_amount("falter", r, i) for r, i in (("common", False), ("magical", True), ("epic", True))]
    check(falter == [2, 3, 5], "falter is light (whole turns miss) {}".format(falter))
    heavy = rules.make_record(dict(ability, drawback="falter"), dict(INFO, rarity="epic"), None, True, 0, 1, "")
    check(rules.battle_totals([heavy] * 6).get("falter") == 20, "this MOD's falter stops at 20%")
    check(rules.PART_DRAWBACK["legs"] == "fragile" and rules.PART_DRAWBACK["head"] == "falter",
          "only the head defaults to falter")
    high = rules.build_effects(dict(battle, drawback="unmend"), "epic", True)
    check(high["drawback"] == {"unmend": 45} and high["abilities"]["strength"] == -4, "illegal high both {}".format(high))
    check(rules.build_effects(ability, "rare", True)["drawback"] == {"backlash": 10}, "missing drawback -> part default")
    record = rules.make_record(dict(battle, drawback="fragile"), INFO, None, True, 0, 1, "")
    check(record["drawback"] == {"fragile": 10}, "record keeps the drawback")
    check(rules.battle_totals([record, record]) == {"pierce": 40, "critical": 50, "fragile": 20},
          "drawbacks add up {}".format(rules.battle_totals([record, record])))
    costs = [text for text, _kind in rules.effect_pieces(record, costs=True)]
    check("脆さ（受けるダメージ +10%）" in costs, "drawback in the costs {}".format(costs))
    check(("脆さ 10%", rules.MINUS) in rules.effect_pieces(record, compact=True), "compact drawback")
    check(all(text != "脆さ（受けるダメージ +10%）" for text, _k in rules.effect_pieces(record, costs=False)),
          "drawback not among the effects")
    _stats, lines = rules.total_pieces([record])
    check(("脆さ 10%", rules.MINUS) in lines, "drawback in the totals {}".format(lines))
    for kind in rules.DRAWBACKS:
        check(kind in rules.DRAWBACK_HINTS and kind in rules.DRAWBACK_NAMES, "named drawback " + kind)


def test_opposed():
    check(rules.drawback_for("fragile", "reduce") == "backlash", "fragile vs reduce -> backlash")
    check(rules.drawback_for("unmend", "regen") == "backlash", "unmend vs regen -> backlash")
    check(rules.drawback_for("fragile", "thorns") == "fragile", "no clash keeps the drawback")
    check(rules.drawback_for("fragile", None) == "fragile", "no special keeps the drawback")
    for part, specials in rules.PART_SPECIALS.items():
        for special in specials:
            for kind in rules.DRAWBACKS:
                got = rules.drawback_for(kind, special)
                check(got in rules.DRAWBACKS and special not in rules.OPPOSED.get(got, ()),
                      "{} {} {} -> {}".format(part, special, kind, got))
    check(set(rules.OPPOSED) <= set(rules.DRAWBACKS) and set(rules.DRAWBACK_FALLBACK) == set(rules.DRAWBACKS),
          "opposed table keys")
    for part, special, kind in (("body", "reduce", "fragile"), ("organs", "regen", "unmend"),
                                ("legs", "desperate", "fragile"), ("arms", "lifesteal", "unmend")):
        found = appraisal(part, special=special, boost=(rules.PART_BOOST[part],))
        effects = rules.build_effects(dict(found, drawback=kind), "epic", True)
        check(special in effects["battle"] and effects["drawback"] == {"backlash": 15},
              "{} {} drops {} {}".format(part, special, kind, effects))
    sync = rules.build_effects(dict(appraisal("head", special="sync"), drawback="fragile"), "epic", True)
    check("fragile" not in sync["drawback"] and rules.SYNC in sync["special"], "sync drops fragile {}".format(sync))
    body = {"part": "body", "battle": {"reduce": 8}}
    legs = {"part": "legs", "drawback": {"fragile": 10}}
    check(rules.battle_totals([body, legs]) == {"fragile": 2}, "fragile 10 - reduce 8 {}".format(
        rules.battle_totals([body, legs])))
    check(rules.battle_totals([body, dict(legs, drawback={"fragile": 5})]) == {"reduce": 3}, "reduce 8 - fragile 5")
    check(rules.battle_totals([body, dict(legs, drawback={"fragile": 8})]) == {}, "even -> neither")
    _stats, lines = rules.total_pieces([body, legs])
    check([text for text, _kind in lines] == ["脆さ 2%"], "one line in the totals {}".format(lines))


def appraisal(part="arms", finish=rules.PROCESSED, special="pierce", boost=("dexterity",), cost="strength"):
    boost = list(boost)
    return {"usable": True, "part": part, "name": "義腕", "description": "", "boost": boost,
            "cost": rules.cost_for(part, boost, cost), "special": special, "finish": finish}


def test_amounts():
    two = appraisal(boost=("dexterity", "constitution"))

    def pairs(**kw):
        found = []
        for rarity in rules.RARITIES:
            got = rules.build_effects(two, rarity, **kw)["abilities"]
            found.append((got.get("dexterity", 0), got.get("constitution", 0)))
        return found

    legal = pairs(illegal=False)
    check(legal == [(1, 0), (1, 1), (2, 1), (2, 2), (3, 2), (3, 3)], "legal amounts {}".format(legal))
    overlimit = pairs(illegal=True)
    check(overlimit == [(2, 1), (2, 2), (3, 2), (3, 3), (4, 3), (4, 4)], "overlimit amounts {}".format(overlimit))
    forbidden = pairs(illegal=True, forbidden=True)
    check(forbidden == [(2, 2), (3, 2), (3, 3), (4, 3), (4, 4), (4, 4)], "forbidden amounts {}".format(forbidden))
    check(len(set(legal[:3])) == 3 and len(set(overlimit[:3])) == 3, "common to magical all differ")
    raw = rules.build_effects(appraisal(finish=rules.RAW, boost=("dexterity", "constitution")), "epic", False)
    check(raw["abilities"] == {"dexterity": 2, "constitution": 1, "strength": -2},
          "raw drops one tier (epic -> magical): {}".format(raw["abilities"]))
    check(rules.build_effects(appraisal(finish=rules.RAW), "epic", True)["abilities"]["dexterity"] == 3,
          "illegal raw does not drop")
    check(rules.build_effects(appraisal(), "epic", False, forbidden=True)["special"] != {}
          or rules.build_effects(appraisal(), "epic", False, forbidden=True)["battle"] != {},
          "forbidden is illegal (special always)")
    check(rules.build_effects(appraisal(), "rare", False)["abilities"]["strength"] == -1, "estimate: legal low -1")
    check(rules.build_effects(appraisal(), "epic", False)["abilities"]["strength"] == -2, "estimate: legal high -2")
    check(rules.build_effects(appraisal(), "mythic", True)["abilities"]["strength"] == -4, "estimate: illegal high -4")
    check("strength" not in rules.build_effects(appraisal(), "rare", False, loss=0)["abilities"], "loss 0")
    effects = rules.build_effects(two, "legendary", False)["abilities"]
    check(effects["dexterity"] == 3 and effects["constitution"] == 2, "second boost from the table: {}".format(effects))
    check("constitution" not in rules.build_effects(two, "common", False)["abilities"], "no second at common")


def test_procedure():
    plain, banned = {"restricted": False}, {"restricted": True}
    check(rules.procedure(plain, "legal", rules.OVERLIMIT) == {"illegal": False, "forbidden": False, "allowed": True},
          "medical: normal whatever the method")
    check(rules.procedure(plain, "illegal", rules.NORMAL) == {"illegal": False, "forbidden": False, "allowed": True},
          "underworld normal is legal")
    check(rules.procedure(plain, "illegal", rules.OVERLIMIT)["illegal"] is True, "underworld overlimit is illegal")
    check(rules.procedure(banned, "legal", rules.NORMAL) == {"illegal": True, "forbidden": True, "allowed": False},
          "medical refuses forbidden items")
    check(rules.procedure(banned, "illegal", rules.NORMAL) == {"illegal": True, "forbidden": True, "allowed": True},
          "underworld takes forbidden items whatever the method")
    check(rules.procedure(banned, None, rules.NORMAL)["allowed"] is True, "view only shows the underworld's terms")
    record = rules.make_record(appraisal(), INFO, None, False, 0, 1, "", forbidden=True)
    check(record["illegal"] is True and record["forbidden"] is True, "forbidden record is illegal")
    check(rules.make_record(appraisal(), INFO, None, True, 0, 1, "")["forbidden"] is False, "overlimit record")
    check(rules.methods_for(plain, "illegal") == [rules.NORMAL, rules.OVERLIMIT]
          and rules.methods_for(banned, "illegal") == [rules.NORMAL]
          and rules.methods_for(plain, "legal") == [rules.NORMAL], "two buttons only for plain items at the underworld")


def test_battle_texts():
    for kind in rules.BATTLE_STRENGTH:
        text = rules.battle_text(kind, 10)
        check(kind in rules.OWN_BATTLE_TEXTS and text.count("（") == 1 and text.count("）") == 1,
              "every battle effect says what it does, without nested brackets: {}".format(text))
    check(rules.battle_text("reduce", 8) == "軽減（受けるダメージ −8%）", rules.battle_text("reduce", 8))
    record = rules.make_record(dict(appraisal(), drawback="fragile"), dict(INFO, rarity="epic"), None, True, 0, 1, "")
    _stats, lines = rules.total_pieces([record])
    hints = rules.total_hints([record])
    check(len(hints) == len(lines) and hints[0].startswith(lines[0][0].split(" ")[0] + "（"),
          "a hint for each total line {} / {}".format(lines, hints))


def test_injury_words():
    check(rules.fail_injury_words(30) == "怪我 +30", rules.fail_injury_words(30))
    check(rules.fail_injury_words(60, 45) == "怪我 +60・治療不可", "reaching the lost line is said")
    check(rules.fail_note("arms") == "失敗すると腕の怪我で筋力と器用が下がり、アイテムを失う", rules.fail_note("arms"))
    check(rules.fail_note("organs") == "失敗すると内臓の怪我で耐久が下がり、アイテムを失う", rules.fail_note("organs"))
    check(rules.fail_injury(False) == 30 and rules.fail_injury(True) == 60, "fail injury")
    check(set(rules.INJURY_ABILITIES) == set(rules.PARTS), "every part has the abilities an injury lowers")
    check(rules.DRAWBACK_NAMES["unmend"] == "回復阻害", "unmend is named 回復阻害")


def test_install_plan():
    config = rules.Config()
    item = dict(appraisal(boost=("dexterity", "constitution")), restricted=False)
    bucket = rules.new_bucket()
    normal = rules.install_plan(item, INFO, bucket, "illegal", rules.NORMAL, config, {}, 10 ** 6)
    over = rules.install_plan(item, INFO, bucket, "illegal", rules.OVERLIMIT, config, {}, 10 ** 6)
    check(normal["illegal"] is False and over["illegal"] is True, "underworld normal / overlimit")
    check(normal["fee"] == rules.install_fee(INFO, False, config) and normal["days"] == 10
          and normal["fail"] == 8.0, "underworld normal costs the same as the medical facility")
    check(("器用 +1", rules.PLUS) in normal["effects"] and ("器用 +2", rules.PLUS) in over["effects"],
          "effects by method {} / {}".format(normal["effects"], over["effects"]))
    check(normal["slot"] == 0 and over["slot"] == 0, "empty part")
    bucket["augments"]["arms"][0] = rules.make_record(item, INFO, None, False, 0, 1, "")
    normal = rules.install_plan(item, INFO, bucket, "illegal", rules.NORMAL, config, {}, 10 ** 6)
    over = rules.install_plan(item, INFO, bucket, "illegal", rules.OVERLIMIT, config, {}, 10 ** 6)
    check(normal["slot"] is None and over["slot"] == 1, "a filled part: only the overlimit stacks")
    check(over["fail"] == 45.0, "stacking adds to the failure chance {}".format(over["fail"]))
    poor = rules.install_plan(item, INFO, rules.new_bucket(), "legal", rules.NORMAL, config, {}, 10)
    check(poor["enough"] is False and rules.install_plan(item, INFO, rules.new_bucket(), "legal", rules.NORMAL,
                                                         config, {}, None)["enough"] is True, "gold")
    banned = dict(item, restricted=True)
    at_medical = rules.install_plan(banned, INFO, rules.new_bucket(), "legal", rules.NORMAL, config)
    check(at_medical["proc"]["allowed"] is False, "medical refuses")
    at_under = rules.install_plan(banned, INFO, rules.new_bucket(), "illegal", rules.NORMAL, config)
    check(at_under["illegal"] and ("器用 +3", rules.PLUS) in at_under["effects"],
          "forbidden at the underworld {}".format(at_under["effects"]))


def test_specials():
    low = rules.build_effects(appraisal(), "magical", False)
    check(low["battle"] == {} and low["special"] == {}, "no special below epic")
    check(rules.build_effects(appraisal(), "epic", False)["battle"] == {"pierce": 20}, "epic special")
    check(rules.build_effects(appraisal(), "legendary", False)["battle"] == {"pierce": 35}, "legendary special")
    check(rules.build_effects(appraisal(), "common", False, special_min=0)["battle"] == {"pierce": 20},
          "setting lowers the rarity")
    check(rules.build_effects(appraisal(), "mythic", False, special_min=5)["battle"] == {"pierce": 50},
          "setting raises the rarity")
    head = rules.build_effects(appraisal("head", special="painblock", boost=("intelligence",)), "legendary", False)
    check(head["special"] == {"painblock": 75} and head["battle"] == {}, "own special {}".format(head))
    arms = rules.build_effects(appraisal(), "common", True)
    check(arms["battle"] == {"pierce": 20, "critical": 25} and arms["special"] == {"rampage": 1},
          "illegal arms: special + rampage {}".format(arms))
    organs = rules.build_effects(appraisal("organs", special="selfrepair", boost=("constitution",), cost="wisdom"),
                                 "epic", True)
    check(organs["special"] == {"selfrepair": 1, "erosion": 1} and organs["abilities"]["constitution"] == 3 + 1,
          "illegal organs: special + erosion {}".format(organs))
    for part, pool in rules.PART_SPECIALS.items():
        for kind in pool:
            check(kind in rules.BATTLE_STRENGTH or kind in rules.OWN_STRENGTH, "known special " + kind)
            check(kind in rules.SPECIAL_HINTS and kind in rules.SPECIAL_NAMES, "named special " + kind)


def test_fees():
    config = rules.Config()
    check(rules.install_fee(INFO, False, config) == 200 * 2 + 20 * 12, "legal fee")
    check(rules.install_fee(INFO, True, config) == int(round((200 * 2 + 20 * 12) * 1.5)), "illegal fee")
    check(rules.install_days(INFO, False, config) == 10, "legal days")
    check(rules.install_days(INFO, True, config) == 3, "illegal days")
    record = rules.make_record(appraisal(), INFO, {"name": "x"}, True, 0, 1, "裏")
    check(rules.remove_fee(record, config) == (200 * 2 + 20 * 12) // 2, "remove at medical uses legal fee")
    check(rules.remove_fee(record, config, at_underworld=True) == int(round((200 * 2 + 20 * 12) * 1.5 / 2)),
          "remove at underworld uses illegal fee")
    check(rules.remove_days(record, config) == 5, "remove days half")
    custom = rules.Config(fee_base=1000, days_percent=200, fee_per_value=True, special_min=0)
    check(custom.fee_per_value == 20 and custom.special_min == 0, "bool is not a number")
    check(rules.install_days(INFO, False, custom) == 20, "days percent")


def test_fail():
    config = rules.Config()
    check(rules.fail_percent(INFO, rules.PROCESSED, False, False, {}, config) == 8.0, "processed rare 8%")
    check(rules.fail_percent(dict(INFO, rarity="mythic"), rules.RAW, False, False, {}, config) == 21.0, "raw mythic")
    strong = rules.fail_percent(INFO, rules.PROCESSED, False, False, {"constitution": 31, "wisdom": 31}, config)
    check(strong == 1.0, "floor 1%: {}".format(strong))
    illegal = rules.fail_percent(INFO, rules.PROCESSED, True, True, {"constitution": 11, "wisdom": 11}, config)
    check(illegal == 45.0, "illegal overload 45%: {}".format(illegal))
    floor = rules.fail_percent(INFO, rules.PROCESSED, True, False, {"constitution": 99, "wisdom": 99}, config)
    check(floor == 10.0, "illegal floor 10%: {}".format(floor))
    check(rules.fail_percent(INFO, rules.PROCESSED, True, True, {}, rules.Config(illegal_fail=99)) == 90.0, "cap 90%")


def test_slots_and_totals():
    bucket = rules.new_bucket()
    check(rules.free_slot(bucket, "arms", False) == 0, "empty -> slot 0")
    bucket["augments"]["arms"][0] = rules.make_record(appraisal(), INFO, None, False, 0, 1, "")
    check(rules.free_slot(bucket, "arms", False) is None, "legal cannot stack")
    check(rules.free_slot(bucket, "arms", True) == 1, "illegal stacks")
    bucket["augments"]["arms"][1] = rules.make_record(appraisal(), dict(INFO, rarity="epic"), None, True, 1, 1, "")
    check(rules.free_slot(bucket, "arms", True) is None, "full")
    check(rules.has_illegal(bucket), "has illegal")
    records = [r for _p, _s, r in rules.records_of(bucket)]
    totals = rules.ability_totals(records)
    check(totals == {"strength": -1 - 4, "dexterity": 1 + 3}, "ability totals {}".format(totals))
    battle = rules.battle_totals(records)
    check(battle == {"pierce": 35, "critical": 35, "backlash": 15}, "battle totals {}".format(battle))
    stats, lines = rules.total_pieces(records)
    check(("器用", "+4", rules.PLUS) in stats, "total pieces {}".format(stats))
    check(not any(text.startswith(("暴走", "侵食")) for text, _kind in lines), "no wear in totals {}".format(lines))
    check(lines[-1] == ("反動 15%", rules.MINUS), "drawback last {}".format(lines))
    fixed, changed = rules.normalize_bucket({"augments": {"arms": [None]}, "history": None})
    check(changed and fixed["augments"]["arms"] == [None, None] and fixed["history"] == [], "normalize")
    ordered = rules.order_bucket(fixed)
    check(list(ordered["augments"]) == list(rules.PARTS) and ordered["recheck"] is False
          and "wear_days" not in ordered, "order")
    # 刻みの経過が周回に1つだった頃の控え（30日ごと）は、その値を各改造へ移し、量を1サイクルの量に直す
    worn = dict(bucket["augments"]["arms"][0], part="organs", wear_days=None, special={"selfrepair": 6, "erosion": 4})
    old = {"augments": {"arms": [dict(bucket["augments"]["arms"][0], wear_days=None), None], "organs": [worn, None]},
           "history": [], "wear_days": 47}
    moved, changed = rules.normalize_bucket(old)
    check(changed and "wear_days" not in moved and moved["augments"]["arms"][0]["wear_days"] == 7,
          "old carry moves to each augmentation")
    check(moved["augments"]["organs"][0]["special"] == {"selfrepair": 2, "erosion": 1}, "old amounts per cycle")
    kept, _changed = rules.normalize_bucket({"augments": {"organs": [dict(worn, special={"selfrepair": 2}), None]},
                                             "history": []})
    check(kept["augments"]["organs"][0]["special"] == {"selfrepair": 2}, "a new bucket keeps its amounts")
    flagged, _changed = rules.normalize_bucket({"augments": {}, "history": [], "recheck": True})
    check(rules.order_bucket(flagged)["recheck"] is True, "recheck survives a save")


def test_sync_and_painblock():
    def one(part, special, rarity="epic"):
        return rules.make_record(appraisal(part, special=special, boost=(rules.PART_BOOST[part],)),
                                 dict(INFO, rarity=rarity), None, False, 0, 1, "")
    records = [one("head", "sync"), one("arms", "pierce"), one("body", "reduce")]
    check(rules.battle_totals(records)["reduce"] == 5 + 1 * 3, "sync adds 1% per augmented part")
    full = [one(part, "sync" if part == "head" else rules.PART_SPECIALS[part][0]) for part in rules.PARTS]
    plain = [dict(record, special={}) for record in full]
    for key in rules.ABILITIES:
        check(rules.ability_totals(full).get(key, 0) - rules.ability_totals(plain).get(key, 0) == 1,
              "full set +1 " + key)
        check(rules.ability_totals(records).get(key, 0)
              == rules.ability_totals([dict(r, special={}) for r in records]).get(key, 0), "no bonus at 3 parts " + key)
    pain = [one("head", "painblock", "legendary")]
    base = rules.ability_totals(pain)
    got = rules.ability_totals(pain, {"strength": 4, "dexterity": 0})
    check(got.get("strength", 0) - base.get("strength", 0) == 3 and got.get("dexterity") == base.get("dexterity"),
          "painblock 75% of 4 -> 3: {} / {}".format(got, base))
    both = pain + [one("sanity", "painblock", "mythic")]
    check(rules.ability_totals(both, {"strength": 4}).get("strength", 0)
          - rules.ability_totals(both).get("strength", 0) == 4, "painblock capped at 100%")


def test_wear():
    erosion = rules.make_record(appraisal("organs", special="regen", boost=("constitution",)), INFO, None, True, 0, 1, "")
    repair = rules.make_record(appraisal("body", special="selfrepair", boost=("strength",)),
                               dict(INFO, rarity="epic"), None, False, 0, 1, "")
    check(erosion["wear_days"] == 0, "a new augmentation starts its own cycle")

    pain = rules.make_record(appraisal("head", special="painblock", boost=("intelligence",)),
                             dict(INFO, rarity="legendary"), None, False, 0, 1, "")

    def wear(start, records, moved, cycles=0):
        events, _carries = rules.wear_events(records, moved, cycles)
        return rules.apply_wear(start, records, events)

    start = {"head": 20, "organs": 0, "arms": 100, "legs": 0}
    check(wear(start, [erosion], 20) == {"organs": 2}, "erosion +1 per 10-day cycle")
    check(wear(start, [erosion], 9) == {}, "no cycle before 10 days")
    check(wear({"organs": 98}, [erosion], 90) == {"organs": 99}, "erosion stops at 99")
    check(wear({"organs": 120}, [erosion], 90) == {}, "erosion leaves a lost part alone")
    check(wear(start, [repair], 30) == {"head": 17}, "selfrepair -1 per cycle, not the lost arm")
    check(wear({"organs": 0}, [repair, erosion], 10) == {}, "erosion before selfrepair in the same cycle")
    check(wear(start, [], 150) == {}, "nothing without records")
    # 痛覚遮断は負傷（10 以上）の部位の傷が開く。99 で止まり、失った部位は触らない
    check(wear({"head": 10, "arms": 9, "legs": 99, "body": 120, "organs": 50}, [pain], 10) == {"head": 11, "organs": 51},
          "painblock worsens hurt parts only")
    check(wear({"organs": 9}, [repair, pain, erosion], 10) == {"organs": 10},
          "erosion, then painblock, then selfrepair in the same cycle")
    # 依頼の終わりは日数によらず5サイクル。経過の日数は変えない
    check(wear(start, [erosion], 0, rules.QUEST_CYCLES) == {"organs": 5}, "a quest is 5 cycles")
    check(rules.wear_events([dict(erosion, wear_days=7)], 0, 5)[1] == [7], "a quest keeps the days of the cycle")
    events, carries = rules.wear_events([dict(erosion, wear_days=8)], 3, 5)
    check([time for time, _index, _kind in events] == [2, 4, 5, 6, 7, 8] and carries == [1], "days, then quest cycles")
    # サイクルは改造ごと。後から入れた改造は、先の改造のサイクルに引きずられない
    late = dict(erosion, wear_days=0)
    early = dict(repair, wear_days=5)
    events, carries = rules.wear_events([early, late], 5)
    check(events == [(5, 0, rules.SELFREPAIR)] and carries == [0, 5], "each augmentation has its own cycle")
    plain = rules.make_record(appraisal(), INFO, None, False, 0, 1, "")
    check(rules.wear_events([dict(plain, wear_days=7)], 100, 5) == ([], [7]), "no cycle without cycle effects")
    marks = rules.wear_marks([dict(erosion, wear_days=8), dict(repair, wear_days=8)])
    check(marks == {"organs": [("次の侵食まで 2日（怪我 +1。依頼で +5）", rules.MINUS)],
                    "body": [("次の自己修復まで 2日（全部位の怪我 −1。依頼で −5）", rules.PLUS)]},
          "wear marks: days left and amounts {}".format(marks))
    check(rules.wear_marks([pain]) == {"head": [("次の悪化まで 10日（負傷の部位 +1。依頼で +5）", rules.MINUS)]},
          "wear marks: painblock")
    check(rules.wear_marks([erosion])["organs"][0][0].startswith("次の侵食まで 10日"), "wear marks: fresh cycle")
    check(rules.wear_marks([erosion, erosion])["organs"][0][0].endswith("（怪我 +2。依頼で +10）"),
          "wear marks: same day adds up")
    check(len(rules.wear_marks([erosion, dict(erosion, wear_days=5)])["organs"]) == 2,
          "wear marks: different days stay apart")
    # 痛覚遮断の代償に「傷が開く」が出る。合計の欄には出さない
    check(("傷が開く（10日ごとに負傷の部位の怪我 +1。依頼で +5）", rules.MINUS) in rules.effect_pieces(pain, costs=True),
          "painblock shows its wound as a cost")
    check(("傷が開く", rules.MINUS) in rules.effect_pieces(pain, compact=True)
          and not any(text.startswith("傷が開く") for text, _kind in rules.effect_pieces(pain, costs=False)),
          "the short form on the card, not among the effects")
    _stats, lines = rules.total_pieces([pain])
    check(("痛覚遮断 75%", rules.PLUS) in lines and not any(text.startswith("傷が開く") for text, _kind in lines),
          "no wound in totals {}".format(lines))
    check(rules.wear_marks([]) == {}, "wear marks: nothing without records")
    rampage = rules.make_record(appraisal(), INFO, None, True, 0, 1, "")
    check(rules.rampage_parts([rampage, erosion]) == ["arms"], "rampage parts")
    check(rules.wear_marks([rampage]) == {"arms": [("敵を倒すたびに怪我 +1", rules.MINUS)]}, "wear marks: rampage")


def test_theme():
    check(rules.normalize_theme({"theme": "magic", "title": "魔導施術とても長い題です", "illegal": "禁術禁術禁術禁"})
          == {"theme": "magic", "title": "魔導施術とても長い題", "illegal": "禁術禁術禁術"}, "theme cut")
    check(rules.normalize_theme({"theme": "machine", "title": "躯体改造", "illegal": "非正規改造"})["illegal"]
          == "非正規改造", "a word a little over the asked length is kept")
    check(rules.normalize_theme({"theme": "機械"})["theme"] == "machine", "japanese theme")
    check(rules.normalize_theme({"theme": "space"}) is None, "unknown theme")
    detected = {"theme": "magic", "title": "刻印術", "illegal": "外法"}
    words = rules.words_for("magic", detected)
    check(words["title"] == "刻印術" and words["illegal"] == "外法", "detected words")
    check(rules.words_for("machine", detected)["title"] == "人体改造", "detected words only for the same theme")
    words = rules.words_for("magic", detected, title="手術", illegal="")
    check(words["title"] == "手術" and words["illegal"] == "外法", "setting wins")


def test_labels():
    check(rules.underworld_label({"illegal": "違法", "augment": "改造"}) == "違法の改造", "plain label")
    check(rules.underworld_label({"illegal": "禁術改造", "augment": "改造"}) == "禁術改造", "label already has the word")
    record = {"part": "arms", "abilities": {"strength": 2, "dexterity": -1, "charisma": 1},
              "battle": {"pierce": 20}, "special": {"rampage": 1, "sync": 2}}
    kinds = [kind for _text, kind in rules.effect_pieces(record)]
    check(kinds == [rules.PLUS] * 4 + [rules.MINUS] * 2, "plus first: {}".format(kinds))
    costs = [text for text, _kind in rules.effect_pieces(record, costs=True)]
    check(costs == ["器用 −1", "暴走（敵を倒すたびに腕の怪我 +1）"], "costs {}".format(costs))


def test_treatment_done():
    check(rules.treatment_done(608, 698) is True, "treated: 90 days")
    check(rules.treatment_done(571, 571) is False, "refused: day unchanged")
    check(rules.treatment_done(None, 698) is None and rules.treatment_done(571, None) is None, "unreadable")
    check(rules.treatment_done(True, 2) is None, "bool is not a day")


def test_owner_notes():
    words = rules.words_for(rules.MAGIC)
    check(rules.button_label("legal", words) == "魔導施術", "clinic button")
    check(rules.button_label("illegal", words) == "禁術の施術", "underworld button")
    legal = rules.owner_note("legal", words, "白百合の診療所")
    check(legal.startswith("【魔導施術の請け負い】あなたの営む白百合の診療所では"), "clinic note {}".format(legal))
    check("禁術の施術は扱わない。" in legal and "禁術の施術を見つければ、役人へ届け出る" in legal,
          "clinic reports {}".format(legal))
    quiet = rules.owner_note("legal", words, "白百合の診療所", reports=False)
    check("扱わない。" in quiet and "届け出" not in quiet, "no report when the law does not drop {}".format(quiet))
    illegal = rules.owner_note("illegal", words, "黒錆の取次所")
    check("表の治療院が扱わない禁術の施術を" in illegal and "役人には届けない" in illegal,
          "underworld note {}".format(illegal))
    check(illegal == rules.owner_note("illegal", words, "黒錆の取次所", reports=False), "underworld ignores reports")
    check(rules.owner_note(None, words, "x") is None and rules.owner_rule(None, words, "x", "y") is None,
          "not an owner")
    rule = rules.owner_rule("illegal", words, "アリス", "黒錆の取次所")
    check(rule.startswith("  - アリスが魔導施術や取り外しを頼んできた場合")
          and "黒錆の取次所の「禁術の施術」で申し込む" in rule and "この施設" not in rule, "rule {}".format(rule))
    for text in (legal, quiet, illegal, rule):
        check("{" not in text and "}" not in text, "no placeholder left {}".format(text))


def test_batch():
    raw = {"items": [
        {"index": "1", "usable": "true", "part": "arms", "name": "義腕"},
        {"index": "2", "usable": "false", "reason": "装身具"},
        {"index": "2", "usable": "true", "part": "head", "name": "重複"},    # 重複は先を採る
        {"index": "9", "usable": "true", "part": "head", "name": "範囲外"},
        {"index": "x", "usable": "true", "part": "head", "name": "番号なし"},
        {"index": "3", "usable": "true", "part": "tail", "name": "部位が無い"},
        "text"]}
    got = rules.normalize_batch(raw, 3)
    check(sorted(got) == [0, 1], "batch keys {}".format(sorted(got)))
    check(got[0]["part"] == "arms" and got[1]["usable"] is False, "batch values")
    check(rules.normalize_batch(None, 3) == {} and rules.normalize_batch({"items": "x"}, 3) == {}, "batch junk")
    check([len(c) for c in rules.chunks(list(range(23)))] == [10, 10, 3], "chunks of ten")
    check(rules.current_appraisal({"usable": True}) is None, "old appraisal is redone")
    check(rules.current_appraisal(got[0]) is got[0], "current appraisal kept")
    check(rules.current_appraisal(None) is None, "no appraisal")
    for kind in ("weapon", "wearable", "healing_item", "consumable"):
        check(rules.item_info({"name": "x", "item_type": kind}) is not None, "{} is appraised".format(kind))


def test_free_spot():
    check(rules.free_spot([], (1, 1)) == (0, 0), "empty grid")
    check(rules.item_size({"width_slots": 2, "height_slots": 2}) == (2, 2), "size from a dict")
    check(rules.item_size({}) == (1, 1) and rules.item_size(object()) == (1, 1), "size falls back to 1x1")
    full = [((x, y), (1, 1)) for x in range(4) for y in range(6)]
    check(rules.free_spot(full, (1, 1)) is None, "full grid")
    one_gap = [p for p in full if p[0] != (3, 5)]
    check(rules.free_spot(one_gap, (1, 1)) == (3, 5), "the only gap")
    check(rules.free_spot(one_gap, (1, 2)) is None, "a tall item does not fit one cell")
    # 縦長の品（1x4）は y から上へ4マス。欄の上に出る位置は置き直す品として詰める
    tall = [((0, 0), (1, 4)), ((1, 4), (1, 4))]
    check(rules.free_spot(tall, (1, 1)) == (2, 0), "overflowing item is repacked first: {}".format(
        rules.free_spot(tall, (1, 1))))
    overlap = [((0, 0), (1, 1)), ((0, 0), (1, 1))]
    check(rules.free_spot(overlap, (1, 1)) == (2, 0), "overlapping item is repacked first")
    check(rules.free_spot([((None, 1), (1, 1))] + one_gap, (1, 1)) is None, "repacking fills the last gap")
    check(rules.free_spot([(["x"], (1, 1))], (1, 1)) == (1, 0), "unreadable position is repacked")


def test_candidate_notes():
    tally = {"pending": 2, "refused": 5, "failed": 1, "unknown": 0}
    note = rules.candidate_note(tally, True)
    check(note == "鑑定中 2個・適合しない 5個・鑑定に失敗 1個（開き直すと頼み直す）", note)
    check(rules.candidate_note({"unknown": 3}, False) == "未鑑定 3個（施設で開くと鑑定する）", "view only")
    check(rules.candidate_note({"unknown": 3}, False, hint=False) == "未鑑定 3個", "view only, hint shown above")
    check(rules.candidate_note({}, True) == "", "nothing hidden")
    check(rules.candidate_empty({"pending": 1}, True) == "鑑定している……", "empty while pending")
    check("クラフト" in rules.candidate_empty({"refused": 2}, True), "craft hint")
    check("クラフト" in rules.candidate_empty({}, True), "craft hint with an empty bag")
    check("治療院" in rules.candidate_empty({"unknown": 2}, False), "view only, not appraised yet")


def test_prompts():
    other = dict(INFO, name="銀細工の髪飾り")
    message = prompts.appraise_message([INFO, other], "剣と魔法の世界", False)
    text = message[0]["content"]
    check(isinstance(message, list) and "1. 名前: 人工筋繊維" in text and "2. 名前: 銀細工の髪飾り" in text,
          "numbered items")
    check("arms（腕）" in text and "【体に適合する品】" in text and "index:" in text, "fit rule and index")
    check("cost:" in text and "painblock=" in text and "一点もの" in text, "cost asked, own specials listed")
    check(set(prompts.APPRAISE_FIELDS) == {"index", "usable", "part", "name", "description", "boost", "cost",
                                           "drawback", "special", "finish", "restricted", "reason"}, "fields")
    check("drawback:" in text and "fragile=" in text and "charisma にしない" in text, "drawback asked, charisma bias")
    check("restricted:" in text and "軍用" in text and "boost: 伸びる能力値を2つ" in text, "restricted and two boosts asked")
    check(prompts.appraise_message([INFO], "", True) == prompts.appraise_message([INFO], "", False),
          "the appraisal does not depend on the facility")
    check("machine" in prompts.theme_message("")[0]["content"], "theme message")
    long_overview = "鋼と蒸気の都が空に浮かぶ世界。" * 150 + "末尾の一文。"
    check(long_overview in prompts.appraise_message([INFO], long_overview, False)[0]["content"]
          and long_overview in prompts.theme_message(long_overview)[0]["content"],
          "the world overview is passed whole (materials are not cut)")


@contextlib.contextmanager
def english():
    """英語の表で引く間。能力値の名前はゲームの表（`i18n.game`）で引くので、ゲームの訳の口の偽物も置く。"""
    from instantale_modloader import i18n
    names = {"筋力": "Str", "器用": "Dex", "耐久": "Con", "知力": "Int", "判断": "Wis", "魅力": "Cha"}
    fake = types.ModuleType("scripts.languages")
    fake.language = "en"
    fake.tr = lambda text: names.get(text, text)
    package = types.ModuleType("scripts")
    package.languages = fake
    saved = {name: sys.modules.get(name) for name in ("scripts", "scripts.languages")}
    sys.modules["scripts"], sys.modules["scripts.languages"] = package, fake
    try:
        with i18n.override("en"):
            yield
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


def test_english():
    entry = load("body_augmentation")
    record = rules.make_record(dict(appraisal("organs", special="selfrepair", boost=("constitution",)),
                                    drawback="unmend"), dict(INFO, rarity="epic"), None, True, 0, 1, "")
    item = dict(appraisal(boost=("dexterity", "constitution")), restricted=False)
    with english():
        check(rules.battle_text("reduce", 8) == "Ward (damage taken −8%)", rules.battle_text("reduce", 8))
        check(rules.battle_text("venom", 20).endswith("Poison takes {}% of max HP each turn)".format(
            rules.battle_effects.VENOM_RATE)), rules.battle_text("venom", 20))
        check(rules.battle_text("fragile", 10, compact=True) == "Fragile 10%", "compact in english")
        check(rules.special_text("erosion", 1, "organs")
              == ("Erosion (Organs injury +1 every 10 days; +5 per quest)", rules.MINUS), "erosion in english")
        check(("Con +4", rules.PLUS) in rules.effect_pieces(record), "ability names from the game's table")
        check(rules.fail_note("arms") == "On failure, the injury to your Arms lowers Str and Dex and the item is lost",
              rules.fail_note("arms"))
        check(rules.cost_piece(appraisal(), "rare", False) == ("Str 0 to −1", rules.MINUS), "cost range in english")
        plan = rules.install_plan(item, INFO, rules.new_bucket(), "illegal", rules.OVERLIMIT, rules.Config(), {}, 10 ** 6)
        check([text for text, _kind in plan["costs"] if text.startswith("Str ")] == ["Str −1 to −3"],
              "the estimate replaces the ability cost in english too {}".format(plan["costs"]))
        check(rules.wear_marks([record])["organs"][0][0] == "Next Erosion in 10 days (injury +1; +5 per quest)",
              "wear mark in english")
        check(rules.candidate_note({"pending": 2, "refused": 5}, True) == "Appraising 2, Unsuitable 5",
              rules.candidate_note({"pending": 2, "refused": 5}, True))
        check(rules.days_words(7) == "7 days" and rules.days_words(60) == "2 months", "days in english")
        shown = entry.shown_words(rules.MACHINE, rules.words_for(rules.MACHINE))
        check(shown["title"] == "Body Augmentation" and shown["label"] == "Illegal Augmentation"
              and entry.shown_button("illegal", shown) == "Illegal Augmentation", "default words {}".format(shown))
        detected = rules.words_for(rules.MAGIC, {"theme": "magic", "title": "刻印術", "illegal": "外法"})
        kept = entry.shown_words(rules.MAGIC, detected)
        check(kept["title"] == "刻印術" and kept["label"] == "外法の施術" and kept["install"] == "Undergo procedure",
              "detected words stay as written {}".format(kept))
        # 英語の会話のプロンプトに入る主の素性と決まりは英語の文で、言葉は画面の形
        legal = rules.owner_note("legal", shown, "Whitelily Clinic")
        check(legal.startswith("【Body Augmentation Services】At Whitelily Clinic, which you run,")
              and "You do not handle Illegal Augmentation." in legal
              and "you report it to the authorities." in legal, "owner note in english {}".format(legal))
        quiet = rules.owner_note("legal", shown, "Whitelily Clinic", reports=False)
        check("authorities" not in quiet, "no report sentence in english when the law does not drop")
        underworld = rules.owner_note("illegal", shown, "Rust Office")
        check("you have Illegal Augmentation, which the legitimate clinics do not handle" in underworld,
              "underworld note in english {}".format(underworld))
        rule = rules.owner_rule("illegal", shown, "Alice", "Rust Office")
        check(rule == ("  - If Alice asks for Body Augmentation or a removal: do not perform the procedure within the "
                       "conversation; tell them to apply with \"Illegal Augmentation\" at Rust Office. Do not promise "
                       "any fee or number of days."), "owner rule in english {}".format(rule))
        for text in (legal, quiet, underworld, rule):
            check("{" not in text and "}" not in text and not entry._has_japanese(text),
                  "english owner text has no placeholder or japanese {}".format(text))
        # 英語で答えた呼び方は英語の組み方でつなぐ
        english_words = rules.words_for(rules.MAGIC, {"theme": "magic", "title": "Hex Grafting", "illegal": "Outlaw"})
        check(entry.shown_words(rules.MAGIC, english_words)["label"] == "Outlaw Procedure",
              entry.shown_words(rules.MAGIC, english_words))
        # 自前のプロンプトは本文が日本語のまま、答えの言語と字数だけが英語の値
        text = prompts.appraise_message([INFO], "", False)[0]["content"]
        check("arms（腕）" in text and "（30字以内の英語。" in text and "（100字以内の英語）" in text
              and "理由を50字以内で" in text and text.endswith("新しく作る名前は英語で書く。"), "appraisal prompt in english")
        theme_text = prompts.theme_message("")[0]["content"]
        check("（20字以内の英語）" in theme_text and "（12字以内の英語）" in theme_text
              and theme_text.endswith("新しく作る名前は英語で書く。"), "theme prompt in english")
        check(rules.normalize_appraisal({"usable": "true", "part": "腕", "name": "x"})["part"] == "arms",
              "japanese part names still match")
        long_name = "Reinforced Myofiber Bundle of the Old Guard"
        got = rules.normalize_appraisal({"usable": "true", "part": "arms", "name": long_name, "description": "d" * 200})
        check(got["name"] == long_name and got["description"] == "d" * 200,
              "english name and description kept whole {}".format(got))
        check(rules.life_name(long_name) == long_name[:40] + "…", "english life log name cut at 40")
        theme = rules.normalize_theme({"theme": "magic", "title": "Arcane Body Reconstruction Art",
                                       "illegal": "Forbidden Grafting"})
        check(theme["title"] == "Arcane Body Reconstruction Art" and theme["illegal"] == "Forbidden Grafting",
              "english theme words are not cut at the japanese length {}".format(theme))
        check(rules.text_limit("name", "ja") == rules.NAME_LIMIT, "japanese limits by code")
    check(rules.battle_text("reduce", 8) == "軽減（受けるダメージ −8%）", "back to japanese")
    check(entry.shown_words(rules.MAGIC, rules.words_for(rules.MAGIC))["label"] == "禁術の施術", "japanese words")
    check(rules.owner_note("legal", rules.words_for(rules.MACHINE), "P").startswith("【人体改造の請け負い】"),
          "owner note back to japanese")
    check(rules.underworld_label({"illegal": "Outlaw", "augment": "Procedure"}, lang="en") == "Outlaw Procedure"
          and rules.underworld_label({"illegal": "違法", "augment": "改造"}, lang="ja") == "違法の改造",
          "label format by language")
    check(rules.normalize_theme({"theme": "magic", "title": "Arcane Body Reconstruction Art"})["title"]
          == "Arcane Bod", "japanese world keeps the japanese limit")
    for key in ("install", "fail", "remove"):
        line = entry.RECORD_TEXTS["en"][key].format(player="P", area="A", part="arms", name="N")
        check("{" not in line and not entry._has_japanese(line), "english life log line {}".format(line))
    # 記録の文は世界の言語で選ぶ。日本語は前と同じ日本語の文、表に無い言語は英語の文（TECH.md §5.17。前の版は日本語の文）
    check(entry.record_texts("ja") is None and entry.record_texts("en") is entry.RECORD_TEXTS["en"]
          and entry.record_texts("zh-Hant") is entry.RECORD_TEXTS["en"], "life log texts by world language")
    check(entry.RECORD_MARK == "〈施術の記録〉"
          and entry.RECORD_INSTALL.format(player="P", area="A", part="腕", name="N") == "PはAで腕にNを組み込んだ。",
          "japanese life log line is unchanged")
    check(rules.shown_part("arms", "en") == "Arms" and rules.shown_part("arms", "ja") == "腕"
          and rules.shown_part("arms", "zh-Hant") == "Arms",
          "part names in the world language {}".format(rules.shown_part("arms", "en")))


def test_settings_match():
    manifest = json.load(open(os.path.join(MOD_DIR, "mod.json"), encoding="utf-8"))
    tree = ast.parse(open(os.path.join(MOD_DIR, "body_augmentation.py"), encoding="utf-8").read())
    values = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                values[node.targets[0].id] = ast.literal_eval(node.value)
            except Exception:
                pass
    for name, spec in manifest["settings"].items():
        check(values.get(name) == spec["default"], "setting {} default".format(name))
    world = values.get("WORLD_SETTINGS") or ()
    check(set(world) == set(manifest["settings"]), "every setting can be set per world")
    check(manifest["settings"]["SPECIAL_MIN_RARITY"]["values"] == list(rules.RARITIES), "rarity choices")


def test_life_log_cuts_the_name():
    """人生の記録を書く関数（`record_life`）だけが施術の名前を切る（`rules.life_name`）。"""
    tree = ast.parse(open(os.path.join(MOD_DIR, "body_augmentation.py"), encoding="utf-8").read())
    found = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == "record_life"]
    calls = [node.func.attr for fn in found for node in ast.walk(fn)
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)]
    check(len(found) == 1 and "life_name" in calls, "record_life cuts the name with rules.life_name")


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    if FAILURES:
        print("{} failure(s)".format(len(FAILURES)))
        return 1
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
