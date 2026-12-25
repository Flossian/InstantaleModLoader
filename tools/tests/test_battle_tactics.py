# -*- coding: utf-8 -*-
"""319_battle_tactics の数の芯をゲーム抜きで通す。

    python tools/tests/test_battle_tactics.py

主にモジュール直下の純関数を叩く（フックの側は実機で確かめる。
VERIFICATION.md の 3xx の表）。フック越しに通すのは、後始末と型が崩れる経路と、
敵の体力の伸ばし方・1発の置き換えの通し。

  係数     … power の列挙 → ゲームの素点の係数 k。知らない語は normal 扱い
  1発      … 素点 × 素点 ÷ (素点 + 防御) × multiplier。同じ相手の2本目は k で割り戻して組む。
             Lv20 の実測の式で、雑魚は主人公の通常攻撃3発、敵の weak は HP の 3% 前後
  レベル差 … 格上の側の与ダメだけ伸びる（×1.5 / ×2）
  敵の体力 … ゲームの式どおりの HP だけ伸ばし、二度掛けしない
  復元     … 審判の生の戻り（辞書でもオブジェクトでも）から
             text_status の毎ターン効果と AttributeEffect を抜き出せる
  倍率     … AttributeEffect が (状態異常名, 説明, 倍率の帳簿) になる
  対象     … 味方側の手の効果の対象を target_type に合う側へ揃える。敵向けで敵が居なければ
             地の文に名前が出た敵か先頭の敵（全体なら敵全員）、味方向けの敵は落として手番の者か味方全員。
             表に無いスキル・敵の手番は触らない
  英語     … 審判の包みが英語のモジュールにも当たり、英語の目印で英語の文（回避の判定・通常攻撃の頼み）を足す。
             状態異常の名前・防御の文・防御とみなす言葉は英語の行。日本語の世界の文は前の版と同じ
"""
import importlib.util
import io
import os
import sys
import types

from modkit import BaseCtx, find_entry

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)


def load_module(path):
    spec = importlib.util.spec_from_file_location("battle_tactics_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mod = load_module(find_entry("_battle_tactics"))

failures = []


def check(label, ok, detail=""):
    if ok:
        print("  ok    {}".format(label))
    else:
        failures.append(label)
        print("  FAIL  {} {}".format(label, detail))


# ---------------------------------------------------------------- 係数
check("k: weak and extreme follow the game's table",
      mod.game_k("weak") == 1.0 and mod.game_k("extreme") == 2.45)
check("k: unknown word falls to normal", mod.game_k("colossal") == mod.GAME_K["normal"])

# ---------------------------------------------------------------- レベル差
check("level: within the fair gap nothing changes",
      mod.level_multiplier(0) == 1.0 and mod.level_multiplier(10) == 1.0)
check("level: the elite gap is x1.5 and the outclass gap x2, and stays there",
      mod.level_multiplier(15) == 1.5 and mod.level_multiplier(20) == 2.0
      and mod.level_multiplier(40) == 2.0)
check("level: ramps between the steps",
      1.0 < mod.level_multiplier(12) < 1.5 and 1.5 < mod.level_multiplier(17) < 2.0)
check("level: the lower side's damage is not divided",
      mod.level_multiplier(-15) == 1.0 and mod.level_multiplier(-40) == 1.0)
check("level: unreadable levels count as fair",
      mod.level_gap(None, 30) == 0 and mod.level_gap("x", None) == 0)

# ---------------------------------------------------------------- 1発
check("hit: defense equal to the raw lets half through",
      mod.hit_damage([("weak", 1)], 200, 200, 10 ** 4) == 100)
check("hit: no defense lets the raw through",
      mod.hit_damage([("weak", 1)], 200, 0, 10 ** 4) == 200)
check("hit: the referee's multiplier scales the blow (the game ignores it)",
      mod.hit_damage([("weak", 2)], 200, 200, 10 ** 4) == 200
      and mod.hit_damage([("normal", 0.67)], 240, 0, 10 ** 4) == 161)
# 同じ相手の2本目。ゲームは最後の裁き（extreme）の素点しか渡さない（実測 1185 → 2613〜3127）
check("hit: two rulings on one target are rebuilt from the last one's raw",
      mod.hit_damage([("weak", 2), ("extreme", 1)], 2450, 0, 10 ** 5) == 2000 + 2450)
check("hit: an enemy blow is scaled by the enemy setting",
      mod.hit_damage([("weak", 1)], 1000, 0, 10 ** 3, enemy=True)
      == round(1000 * mod.ENEMY_DAMAGE / 100.0))
check("hit: an enemy another mod answers for uses that mod's percent (the hunter of 339)",
      mod.hit_damage([("weak", 1)], 1000, 0, 10 ** 4, enemy=True, enemy_percent=20) == 200
      and mod.hit_damage([("weak", 1)], 1000, 0, 10 ** 4, enemy=False, enemy_percent=20) == 1000)
check("hit: the higher side gets the level multiplier",
      mod.hit_damage([("weak", 1)], 200, 0, 10 ** 4, attacker_level=75, defender_level=60) == 300
      and mod.hit_damage([("weak", 1)], 200, 0, 10 ** 4, attacker_level=60, defender_level=75) == 200)
check("hit: never below the floor",
      mod.hit_damage([("weak", 0.01)], 10, 10 ** 6, 10 ** 6) == 10 ** 4)
check("hit: broken inputs do not raise",
      mod.hit_damage([], None, "x", None) == 1
      and mod.hit_damage([("weak", "x")], 100, 0, 0) == 100)
check("hit: a weapon bonus joins the base before k",
      mod.hit_damage([("strong", 1)], 150, 0, 10 ** 4, bonus=50) == 225)
_low = mod.hit_damage([("weak", 1)], 200, 100, 10 ** 3, in_mult=0.5)
check("hit: guarding halves what gets through",
      _low == round(200 * 200 / 300.0 * 0.5), "guarded={}".format(_low))

# Lv20 の実測の式（GAME.md §2.10.4）。主人公は筋力16・耐久15、武器と防具は価値20（攻撃力・防御力 89）。
# 雑魚は基準点 11.37 の balanced。通常攻撃は weak×1.5（VERIFICATION.md §3.77 の試算と同じ置き方）
_m = (20 + 5) / 5.0
_hero_raw = 2 * (16 * _m * 89) ** 0.5
_mob_hp = mod.scaled_hp(round(11.37 * 4 * _m), 11.37, 20)
_blow = mod.hit_damage([("weak", 1.5)], _hero_raw, 11.37 * _m, _mob_hp,
                       attacker_level=20, defender_level=20)
# 素点の揺らぎ（±5%）を除いた値で 3.0 発ぶん。揺らぎ込みでは3発か4発
check("hit: a Lv20 mob falls to about three basic attacks",
      _mob_hp and 2.8 <= _mob_hp / float(_blow) <= 3.2, "blow={} hp={}".format(_blow, _mob_hp))
_taken = mod.hit_damage([("weak", 1)], 2 * 11.37 * _m, 89, 15 * 4 * _m, enemy=True,
                        attacker_level=20, defender_level=20)
check("hit: a Lv20 mob's weak blow takes about 3% of the hero's HP",
      0.02 <= _taken / (15 * 4 * _m) <= 0.04, "taken={}".format(_taken))

# ---------------------------------------------------------------- 敵の体力
check("enemy hp: the game's own HP is stretched",
      mod.scaled_hp(760, 12, 74) == 1900)
check("enemy hp: an already stretched HP is left alone",
      mod.scaled_hp(1900, 12, 74) is None)
check("enemy hp: 100% and unreadable values change nothing",
      mod.scaled_hp(760, 12, 74, percent=100) is None
      and mod.scaled_hp(760, None, 74) is None and mod.scaled_hp("x", 12, 74) is None
      and mod.scaled_hp(760, 12, None) is None)

# ---------------------------------------------------------------- 出どころの受け渡し
from instantale_modloader import ui as _ui                     # noqa: E402

_ui.note_damage("エリス", 29, "泥の浸食")
check("notes: an exact match returns the label and is consumed",
      _ui.take_damage_notes("エリス", 29) == "泥の浸食"
      and _ui.take_damage_notes("エリス", 29) is None)
_ui.note_damage("エリス", 29, "泥の浸食")
_ui.note_damage("エリス", 46, "燃焼")
check("notes: a summed report joins the labels",
      _ui.take_damage_notes("エリス", 75) == "泥の浸食・燃焼")
_ui.note_damage("エリス", 29, "泥の浸食")
check("notes: a mismatch takes nothing",
      _ui.take_damage_notes("エリス", 100) is None
      and _ui.take_damage_notes("カイ", 29) is None
      and _ui.take_damage_notes("エリス", 29) == "泥の浸食")

# ---------------------------------------------------------------- 毎ターン
check("per-turn: intensity 3 is the baseline",
      mod.per_turn_amount(1000, "weak", 3) == 30)
check("per-turn: intensity stretches 2/3 to 4/3",
      (mod.per_turn_amount(1000, "weak", 1), mod.per_turn_amount(1000, "weak", 5))
      == (18, 42))
check("per-turn: at least 1", mod.per_turn_amount(3, "weak", 1) == 1)

# ---------------------------------------------------------------- 復元
sample = {
    "narration": "...",
    "additional_effects": [
        {"type": "text_status", "target": ["エリス"], "status_name": "泥濘の拘束",
         "description": "...", "duration": 3, "intensity": 2,
         "effects_per_turn": [
             {"type": "instant_damage", "target": ["エリス"], "power": "weak"}]},
        {"type": "reduction", "target": ["エリス"], "attribute_type": "str",
         "power": "strong"},
        {"type": "instant_heal", "target": ["エリス"], "power": "weak"},
    ],
}
extras = mod.extract_extras(sample)
check("extract: two effects survive, the plain heal does not", len(extras) == 2,
      repr(extras))
check("extract: the status keeps its per-turn recipe",
      extras[0] == {"kind": "status", "targets": ["エリス"],
                    "status_name": "泥濘の拘束",
                    "per_turn": [("instant_damage", "weak")],
                    "intensity": 2, "duration": 3}, repr(extras[0]))
check("extract: the attribute effect keeps its shape",
      extras[1] == {"kind": "attribute", "targets": ["エリス"],
                    "type": "reduction", "attribute_type": "str",
                    "power": "strong"}, repr(extras[1]))

# pydantic のモデルを模したオブジェクトでも同じに読めること。
as_objects = types.SimpleNamespace(
    additional_effects=[types.SimpleNamespace(
        type="text_status", target=["灰の王"], status_name="燃焼",
        description="...", duration=4, intensity=5,
        effects_per_turn=[types.SimpleNamespace(
            type="instant_damage", target=["灰の王"], power="strong")])])
extras = mod.extract_extras(as_objects)
check("extract: object form reads the same",
      extras and extras[0]["per_turn"] == [("instant_damage", "strong")]
      and extras[0]["intensity"] == 5, repr(extras))

# スキル側の強化・弱体（変換が捨てる）。effect_id は 1 始まり、期限はスキルの duration
_skills = {"強者への追従": {"effects": [{"type": "buff", "target_type": "self", "attribute_type": "dex",
                                          "power": "strong", "duration": 2}]},
           "砂塵の足掻き": {"effects": [{"type": "debuff", "target_type": "single_enemy",
                                          "attribute_type": "dex", "power": "normal"}]},
           "放浪の連撃": {"effects": [{"type": "instant_damage", "power": "strong"}]}}
_buff = mod.skill_extras(_skills, {"skill": "強者への追従",
                                   "skill_effects": [{"effect_id": 1, "targets": ["メイ"]}]})
check("skill extras: a buff becomes an enhancement with the skill's duration",
      _buff == [{"kind": "attribute", "targets": ["メイ"], "type": "enhancement",
                 "attribute_type": "dex", "power": "strong", "duration": 2}], repr(_buff))
_debuff = mod.skill_extras(_skills, types.SimpleNamespace(
    skill="砂塵の足掻き", skill_effects=[types.SimpleNamespace(effect_id=1, targets="霧の声")]))
check("skill extras: a debuff becomes a reduction; no duration falls to the default",
      _debuff and _debuff[0]["type"] == "reduction" and _debuff[0]["targets"] == ["霧の声"]
      and _debuff[0]["duration"] is None, repr(_debuff))
_own = {"skill_effects": [{"effect_id": 1, "targets": ["エリス"]}]}
check("skill extras: the player's reply has no skill, so the converted skill is used (name or record)",
      [mod.skill_extras(_skills, _own, _given)[0]["attribute_type"] for _given in
       ("強者への追従", dict(_skills["強者への追従"], name="強者への追従"), types.SimpleNamespace(name="強者への追従"))]
      == ["dex"] * 3 and mod.skill_extras(_skills, _own) == [])
check("skill extras: the skill in the reply wins over the argument",
      mod.skill_extras(_skills, dict(_own, skill="砂塵の足掻き"), "強者への追従")[0]["type"] == "reduction")
_venom = {"毒霧": {"effects": [{"type": "text_status", "status_name": "猛毒", "duration": 4, "intensity": 2,
                               "effects_per_turn": [{"type": "instant_damage", "power": "weak"}]}]}}
check("skill extras: a status of the skill keeps its per-turn effects",
      mod.skill_extras(_venom, dict(_own, skill="毒霧"))
      == [{"kind": "status", "targets": ["エリス"], "status_name": "猛毒", "per_turn": [("instant_damage", "weak")],
           "intensity": 2, "duration": 4}], mod.skill_extras(_venom, dict(_own, skill="毒霧")))
check("skill extras: damage skills, unknown skills and bad effect ids yield nothing",
      mod.skill_extras(_skills, {"skill": "放浪の連撃", "skill_effects": [{"effect_id": 1, "targets": ["x"]}]}) == []
      and mod.skill_extras(_skills, {"skill": "無い", "skill_effects": [{"effect_id": 1}]}) == []
      and mod.skill_extras(_skills, {"skill": "強者への追従", "skill_effects": [{"effect_id": 9}]}) == []
      and mod.skill_extras(None, {"skill": "強者への追従"}) == [])

check("extract: garbage yields nothing",
      mod.extract_extras(None) == [] and mod.extract_extras({"additional_effects": 3}) == [])

check("per-turn: description says the size, not the number",
      mod.per_turn_description([("instant_damage", "weak")]) == "毎ターン小ダメージ"
      and mod.per_turn_description([("instant_damage", "strong"),
                                    ("instant_heal", "weak")])
      == "毎ターン大ダメージ・毎ターン小回復")

# ---------------------------------------------------------------- 倍率
name, description, book = mod.attribute_recipe("reduction", "str", "strong")
check("attribute: str reduction lowers outgoing damage",
      name == "筋力低下" and abs(book["out_mult"] - 0.80) < 1e-9, repr(book))
name, description, book = mod.attribute_recipe("enhancement", "con", "weak")
check("attribute: con enhancement lowers incoming damage",
      name == "耐久強化" and abs(book["in_mult"] - 0.90) < 1e-9, repr(book))
check("attribute: unknown attributes are skipped",
      mod.attribute_recipe("enhancement", "luck", "weak") is None)

# 仲間の武器: 素点の基礎へ 2×√(能力 × 武器) × 率 を足す。上乗せにしかならない
check("ally gear: a weapon adds 2*sqrt(ability*weapon) at the rate",
      abs(mod.ally_gear_bonus(260, 323, percent=50) - 2 * (260 * 323) ** 0.5 * 0.5) < 1e-9)
check("ally gear: the rate comes from the setting by default",
      mod.ally_gear_bonus(260, 323) == mod.ally_gear_bonus(260, 323, percent=mod.ALLY_GEAR_PERCENT))
check("ally gear: rate 0 and broken inputs add nothing",
      mod.ally_gear_bonus(260, 323, percent=0) == 0 and mod.ally_gear_bonus(None, 323) == 0
      and mod.ally_gear_bonus("x", 323) == 0 and mod.ally_gear_bonus(260, None) == 0)
check("gear defense: the armor is added at the rate",
      mod.gear_defense(260, 268, percent=50) == 260 + 134 and mod.gear_defense(294, 100, percent=100) == 394
      and mod.gear_defense(294, None) == 294 and mod.gear_defense(294, 0) == 294
      and mod.gear_defense(294, 500, percent=0) == 294)

# ---------------------------------------------------------------- フック
# 数の芯とは別に、後始末と型が崩れる経路だけをフック越しに通す。
import instantale_modloader as _ml                             # noqa: E402

OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test"))


class _Ctx(BaseCtx):
    """`apply()` を通すだけの ctx。ログの書き方は本物を借りる。"""
    _mod = "319_battle_tactics"

    def out_path(self, *parts):
        path = os.path.join(OUT_DIR, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path


def _fresh():
    path = os.path.join(OUT_DIR, mod.LOG_BASENAME)
    if os.path.exists(path):
        os.remove(path)
    ctx = _Ctx()
    # 1手・1手の効果・戦闘の始まりはローダの窓口 `battles` が包む。関所は1つの世代に1枚なので、
    # 偽の ctx を作り直すたびに忘れさせて、新しい ctx に包みを渡す。
    _ml.gates.reset_all()
    _ml.llm.reset_requests()
    mod.apply(ctx)
    return ctx


def _log():
    path = os.path.join(OUT_DIR, mod.LOG_BASENAME)
    if not os.path.exists(path):
        return ""
    with io.open(path, encoding="utf-8") as fh:
        return fh.read()


# 継続回復が上限に当たった回。`max_hp_of` は float を返す。
_ctx = _fresh()
check("hooks: the action, its effect and the battle start go to the battles window",
      all(_ml.battles.owners(kind) == [mod.OWNER]
          for kind in (_ml.battles.ACTION, _ml.battles.EFFECT, _ml.battles.START)),
      [(kind, _ml.battles.owners(kind)) for kind in (_ml.battles.ACTION, _ml.battles.EFFECT, _ml.battles.START)])
_king = types.SimpleNamespace(name="灰の王", max_hp=1560, current_hp=1550,
                              experience_level=60, status={"再生": {}})
_app = types.SimpleNamespace(current_enemy_dict={"灰の王": _king}, player=None)
_phase = types.SimpleNamespace(app=_app)
_ctx.hooks["__main__:BattlePhaseManager.convert_llm_output_to_instruction_dict"](
    lambda *a, **k: {}, _phase, None, None,
    {"additional_effects": [
        {"type": "text_status", "target": ["灰の王"], "status_name": "再生",
         "description": "...", "duration": 3, "intensity": 3,
         "effects_per_turn": [{"type": "instant_heal", "target": ["灰の王"],
                               "power": "weak"}]}]})
_ctx.hooks["__main__:BattlePhaseManager.reduce_status_turns_and_log"](
    lambda *a, **k: None, _phase, _king)
check("per-turn: a heal that hits the ceiling stays an int",
      _king.current_hp == 1560 and type(_king.current_hp) is int,
      repr(_king.current_hp))
check("per-turn: nothing was swallowed", not _ctx.errors, _ctx.errors)
# 倒れた者（体力0）は継続回復で起き上がらない
_king.current_hp = 0
_ctx.hooks["__main__:BattlePhaseManager.reduce_status_turns_and_log"](
    lambda *a, **k: None, _phase, _king)
check("per-turn: a heal does not raise the fallen", _king.current_hp == 0, repr(_king.current_hp))

# 仲間の自己強化スキルが、状態異常と与ダメの倍率になる（期限はスキルの duration）。
_ctx = _fresh()
_mei = types.SimpleNamespace(name="メイ", max_hp=1108, current_hp=1108, experience_level=68,
                             status={}, skills=_skills)
_app = types.SimpleNamespace(current_enemy_dict={}, player=_mei)
_ctx.hooks["__main__:BattlePhaseManager.convert_llm_output_to_instruction_dict"](
    lambda *a, **k: {}, types.SimpleNamespace(app=_app), _mei, None,
    {"skill": "強者への追従", "skill_effects": [{"effect_id": 1, "targets": ["メイ"]}],
     "additional_effects": []})
check("skill buff: written as a status with the skill's duration",
      _mei.status.get("敏捷強化", {}).get("duration") == 2, repr(_mei.status))
check("skill buff: logged as a restored attribute effect",
      "restored attribute effect: '敏捷強化' on メイ" in _log(), _log())
check("skill buff: nothing was swallowed", not _ctx.errors, _ctx.errors)

# 1手の本体が投げても、その手は閉じる（構えが武装される）。
_ctx = _fresh()
_hero = types.SimpleNamespace(name="エリス", max_hp=1560, current_hp=1560,
                              experience_level=62, status={})
_app = types.SimpleNamespace(current_enemy_dict={}, player=_hero,
                             add_text=lambda text: None)
_saved_find_app = _ui.find_app
_ui.find_app = lambda: _app
try:
    def _raising_turn(*args, **kwargs):
        _ctx.hooks["scripts.llm.llm_manager_battle:"
                   "referee_player_any_input_new_new"](
            lambda *a, **k: None, None, _hero, "盾を構えて守る")
        raise RuntimeError("the game's turn failed")

    try:
        _ctx.hooks["__main__:BattlePhaseManager.handle_battle_situation"](
            _raising_turn, types.SimpleNamespace(app=_app), "エリス", "味方側",
            None)
        _raised = False
    except RuntimeError:
        _raised = True
finally:
    _ui.find_app = _saved_find_app
check("close: the game's exception still reaches the caller", _raised)
check("close: the action is closed and the guard armed",
      "guard armed: エリス" in _log(), _log())

# 戦闘の開始で敵の HP を3つ組で伸ばす。2回目（戦闘中のセーブから読み直した敵など）は触らない。
_ctx = _fresh()
_goblin = types.SimpleNamespace(name="ゴブリン", experience_level=20, max_hp=227, current_hp=227,
                                original_max_hp=227, status={},
                                ability_scores={"constitution": 11.37})
_hero = types.SimpleNamespace(name="エリス", max_hp=300, current_hp=300, original_max_hp=300,
                              experience_level=20, status={})
_app = types.SimpleNamespace(current_enemy_dict={"ゴブリン1": _goblin}, player=_hero,
                             add_text=lambda text: None)
_start = _ctx.hooks["__main__:BattleStartManager.start_battle"]
check("enemy hp: start_battle returns the game's result",
      _start(lambda self: "started", types.SimpleNamespace(app=_app)) == "started")
_stretched = (_goblin.original_max_hp, _goblin.max_hp, _goblin.current_hp)
check("enemy hp: all three HP fields are stretched together",
      _stretched == (568, 568, 568), repr(_stretched))
_start(lambda self: None, types.SimpleNamespace(app=_app))
check("enemy hp: a second start does not stretch again",
      (_goblin.original_max_hp, _goblin.max_hp, _goblin.current_hp) == _stretched)
check("enemy hp: the hero is untouched", (_hero.max_hp, _hero.current_hp) == (300, 300))
check("enemy hp: the stretch is logged", "enemy hp: ゴブリン 227 -> 568" in _log(), _log())

# 1発の置き換えを1手の流れで通す（calculate の素点 → get_instant_damage）。
_phase = types.SimpleNamespace(app=_app)
_calc = _ctx.hooks["__main__:BattlePhaseManager.calculate_battle_effect"]
_damage = _ctx.hooks["scripts.functions:get_instant_damage"]
_defense = _ctx.hooks["scripts.characters:Character.get_npc_defense"]
_got = {}


def _enemy_turn(*args, **kwargs):
    action = {"instant_damage": [{"target": "エリス", "power": "weak", "multiplier": 1,
                                  "category": "physical"}]}
    _calc(lambda self, a: [{"エリス": 114}] + [{}] * 7, _phase, action)
    _got["enemy"] = _damage(lambda a, d: a - d, 114, 89)


def _hero_turn(*args, **kwargs):
    action = {"instant_damage": [{"target": "ゴブリン1", "power": "weak", "multiplier": 1.5,
                                  "category": "physical"}]}
    _calc(lambda self, a: [{"ゴブリン1": 169}] + [{}] * 7, _phase, action)
    defense = _defense(lambda self: 57, _goblin)
    _got["hero"] = _damage(lambda a, d: a - d, 169, defense)


_saved_find_app = _ui.find_app
_ui.find_app = lambda: _app
try:
    _turn = _ctx.hooks["__main__:BattlePhaseManager.handle_battle_situation"]
    _turn(_enemy_turn, _phase, "ゴブリン1", "敵側", None)
    _turn(_hero_turn, _phase, "エリス", "味方側", None)
finally:
    _ui.find_app = _saved_find_app
check("turn: an enemy blow uses the game's raw and the armor, scaled for enemies",
      _got.get("enemy") == mod.hit_damage([("weak", 1)], 114, 89, 300, enemy=True) == 8,
      repr(_got))
check("turn: the hero's blow applies the referee's multiplier to the ratio",
      _got.get("hero") == mod.hit_damage([("weak", 1.5)], 169, 57, 568) == 190, repr(_got))
check("turn: both blows are logged", _log().count("hit: ") == 2, _log())
check("turn: nothing was swallowed", not _ctx.errors, _ctx.errors)

# 敵の1手が仲間と主人公に当たる。仲間の防御値（get_npc_defense）を読んだ後、
# 主人公の防具の値が偶然同じでも、主人公の1発を仲間に当てない
_ctx = _fresh()
_mei2 = types.SimpleNamespace(name="メイ", experience_level=20, max_hp=1000, current_hp=1000,
                              status={})
_hero = types.SimpleNamespace(name="エリス", max_hp=300, current_hp=300, experience_level=20,
                              status={})
_app = types.SimpleNamespace(current_enemy_dict={"ゴブリン1": _goblin}, player=_hero,
                             party_members={"メイ": _mei2}, add_text=lambda text: None)
_phase = types.SimpleNamespace(app=_app)


def _sweep_turn(*args, **kwargs):
    action = {"instant_damage": [
        {"target": "メイ", "power": "weak", "multiplier": 1, "category": "physical"},
        {"target": "エリス", "power": "weak", "multiplier": 1, "category": "physical"}]}
    _ctx.hooks["__main__:BattlePhaseManager.calculate_battle_effect"](
        lambda self, a: [{"メイ": 150, "エリス": 137}] + [{}] * 7, _phase, action)
    damage = _ctx.hooks["scripts.functions:get_instant_damage"]
    defense = _ctx.hooks["scripts.characters:Character.get_npc_defense"](lambda self: 94, _mei2)
    damage(lambda a, d: a - d, 150, defense)
    damage(lambda a, d: a - d, 137, 94)          # 主人公は防具の値で来る


_saved_find_app = _ui.find_app
_ui.find_app = lambda: _app
try:
    _ctx.hooks["__main__:BattlePhaseManager.handle_battle_situation"](
        _sweep_turn, _phase, "ゴブリン1", "敵側", None)
finally:
    _ui.find_app = _saved_find_app
check("turn: a stale defense value does not steer the next blow to its old holder",
      "-> メイ " in _log() and "-> エリス " in _log(), _log())
check("turn: the sweep swallowed nothing", not _ctx.errors, _ctx.errors)

# 同名の敵が並ぶ戦闘（`Character.name` に連番は付かない。GAME.md §2.10）。
# 片方に付いた効果は、もう片方の手番で帳簿ごと消えず、もう片方の与ダメにも掛からない。
_ctx = _fresh()
_guard1 = types.SimpleNamespace(name="衛兵", experience_level=20, max_hp=568, current_hp=568,
                                status={})
_guard2 = types.SimpleNamespace(name="衛兵", experience_level=20, max_hp=568, current_hp=568,
                                status={})
_hero = types.SimpleNamespace(name="エリス", experience_level=20, max_hp=300, current_hp=300,
                              status={})
_app = types.SimpleNamespace(current_enemy_dict={"衛兵1": _guard1, "衛兵2": _guard2},
                             player=_hero, add_text=lambda text: None)
_phase = types.SimpleNamespace(app=_app)
_ctx.hooks["__main__:BattlePhaseManager.convert_llm_output_to_instruction_dict"](
    lambda *a, **k: {}, _phase, None, None,
    {"additional_effects": [
        {"type": "text_status", "target": ["衛兵1"], "status_name": "泥の浸食",
         "description": "...", "duration": 3, "intensity": 3,
         "effects_per_turn": [{"type": "instant_damage", "target": ["衛兵1"],
                               "power": "weak"}]},
        {"type": "reduction", "target": ["衛兵1"], "attribute_type": "str",
         "power": "strong"}]})
# text_status はゲームが `resolve_battle_effect` の中で status へ書く
_guard1.status["泥の浸食"] = {"status_name": "泥の浸食", "description": "...", "duration": 3}
_tick = _ctx.hooks["__main__:BattlePhaseManager.reduce_status_turns_and_log"]
_tick(lambda *a, **k: None, _phase, _guard2)
_tick(lambda *a, **k: None, _phase, _guard1)
check("same-named enemies: the other one's turn does not drop the per-turn effect",
      _guard1.current_hp == 568 - mod.per_turn_amount(568, "weak", 3)
      and _guard2.current_hp == 568, (_guard1.current_hp, _guard2.current_hp))
# 継続ダメージの「体力1で止める」が、倒れた者を1へ戻さない
_hp_before = _guard1.current_hp
_guard1.current_hp = 0
_tick(lambda *a, **k: None, _phase, _guard1)
check("per-turn: a damage tick does not raise the fallen to 1",
      _guard1.current_hp == 0, repr(_guard1.current_hp))
_guard1.current_hp = _hp_before
_got = {}


def _guard_blow(who):
    def turn(*args, **kwargs):
        action = {"instant_damage": [{"target": "エリス", "power": "weak", "multiplier": 1,
                                      "category": "physical"}]}
        _ctx.hooks["__main__:BattlePhaseManager.calculate_battle_effect"](
            lambda self, a: [{"エリス": 114}] + [{}] * 7, _phase, action)
        _got[who] = _ctx.hooks["scripts.functions:get_instant_damage"](lambda a, d: a - d, 114, 89)
    return turn


_turn = _ctx.hooks["__main__:BattlePhaseManager.handle_battle_situation"]
_turn(_guard_blow("衛兵2"), _phase, "衛兵2", "敵側", None)
_turn(_guard_blow("衛兵1"), _phase, "衛兵1", "敵側", None)
check("same-named enemies: a strength drop weakens only the one it was put on",
      _got.get("衛兵2") == mod.hit_damage([("weak", 1)], 114, 89, 300, enemy=True)
      and _got.get("衛兵1") == mod.hit_damage([("weak", 1)], 114, 89, 300, out_mult=0.8,
                                              enemy=True)
      and _got["衛兵1"] != _got["衛兵2"], repr(_got))
check("same-named enemies: nothing was swallowed", not _ctx.errors, _ctx.errors)

# 主人公のスキルの強化と、スキルが付ける毎ターンの効果（どちらも返答に skill が無い）
_hero.skills = {"祈り": {"effects": [
    {"type": "buff", "target_type": "self", "attribute_type": "str", "power": "normal", "duration": 4},
    {"type": "text_status", "status_name": "余韻", "duration": 3, "intensity": 2,
     "effects_per_turn": [{"type": "instant_heal", "power": "weak"}]}]}}
_hero.status, _hero.current_hp = {}, 100
_ctx.hooks["__main__:BattlePhaseManager.convert_llm_output_to_instruction_dict"](
    lambda *a, **k: {}, _phase, _hero, "祈り",
    {"skill_effects": [{"effect_id": 1, "targets": ["エリス"]}, {"effect_id": 2, "targets": ["エリス"]}]})
check("the player's own buff skill lands with the skill's duration",
      _hero.status.get("筋力強化", {}).get("duration") == 4, _hero.status)
_hero.status["余韻"] = {"status_name": "余韻", "description": "...", "duration": 3}
_tick(lambda *a, **k: None, _phase, _hero)
check("a healing status of a skill heals each turn",
      _hero.current_hp == 100 + mod.per_turn_amount(300, "weak", 2), _hero.current_hp)
_convert = _ctx.hooks["__main__:BattlePhaseManager.convert_llm_output_to_instruction_dict"]


def _again(*effects):
    _convert(lambda *a, **k: {}, _phase, _hero, None, {"additional_effects": [
        dict({"type": "text_status", "target": ["エリス"], "duration": 3, "intensity": 2}, **_e) for _e in effects]})


_heals = {"status_name": "余韻", "effects_per_turn": [{"type": "instant_heal", "power": "weak"}]}
_empty = {"status_name": "余韻", "effects_per_turn": []}
_again(_heals, _empty)
_hero.current_hp = 100
_tick(lambda *a, **k: None, _phase, _hero)
check("the same name twice in a reply: the one with an effect counts", _hero.current_hp > 100, _hero.current_hp)
_again(_empty, dict(_empty, status_name="筋力強化"))
_hero.current_hp = 100
_tick(lambda *a, **k: None, _phase, _hero)
check("put on again without per-turn effects: the old ones end", _hero.current_hp == 100, _hero.current_hp)
_got.clear()


def _hero_blow(*args, **kwargs):
    _ctx.hooks["__main__:BattlePhaseManager.calculate_battle_effect"](
        lambda self, a: [{"衛兵1": 114}] + [{}] * 7, _phase,
        {"instant_damage": [{"target": "衛兵1", "power": "weak", "multiplier": 1, "category": "physical"}]})
    _ctx.hooks["scripts.characters:Character.get_npc_defense"](lambda s: 89, _guard1)
    _ctx.hooks["scripts.functions:get_instant_damage"](lambda a, d: a - d, 114, 89)


_turn(_hero_blow, _phase, "エリス", "味方陣営", None)
check("a name-only repeat leaves the ability multiplier", "mults=(1.15," in _log(), _log()[-400:])
check("the player's skill effects: nothing was swallowed", not _ctx.errors, _ctx.errors)

# ---------------------------------------------------------------- 窓口の耐性との噛み合わせ
# ローダの `battle_effects` は MOD の外側に当たる。能力の低下はこの MOD が手の始まる前に書くので、
# 防げば同じ手のダメージにも倍率が掛からず、防げなければ今までどおり掛かる。
from instantale_modloader import battle_effects as _fx  # noqa: E402


class _Outer(_Ctx):
    """ローダの窓口の層を受け取る ctx。"""


def _resisted_turn(chance, kind="reduction"):
    """敵の弱体の技と一撃を1手で通す。(主人公の status の名前, 当たったダメージ, 本文)"""
    ctx = _fresh()
    outer = _Outer()
    _fx.install(outer)
    _fx.declare("test_resist", lambda _a, holder: {"resist": chance} if holder is hero and chance else None)
    goblin = types.SimpleNamespace(name="ゴブリン", experience_level=20, max_hp=568, current_hp=568, status={})
    hero = types.SimpleNamespace(name="エリス", experience_level=20, max_hp=300, current_hp=300, status={})
    said = []
    app = types.SimpleNamespace(current_enemy_dict={"ゴブリン1": goblin}, player=hero, add_text=said.append)
    phase = types.SimpleNamespace(app=app)
    got = {}

    def through(target, orig):
        """ゲームの関数を、この MOD の層、窓口の層の順に包んだもの。"""
        inner = ctx.hooks.get(target)
        mid = orig if inner is None else (lambda *a, **k: inner(orig, *a, **k))
        hook = outer.hooks.get(target)
        return mid if hook is None else (lambda *a, **k: hook(mid, *a, **k))

    def turn(self, key, side, action):
        through("__main__:BattlePhaseManager.calculate_battle_effect",
                lambda s, a: [{"エリス": 114}] + [{}] * 7)(
                    self, {"instant_damage": [{"target": "エリス", "power": "weak", "multiplier": 1,
                                               "category": "physical"}]})
        got["hit"] = through("scripts.functions:get_instant_damage", lambda a, d: a - d)(114, 89)

    saved = _ui.find_app
    _ui.find_app = lambda: app
    try:
        through("__main__:BattlePhaseManager.convert_llm_output_to_instruction_dict", lambda *a, **k: {})(
            phase, goblin, None,
            {"additional_effects": [{"type": kind, "target": ["エリス"], "attribute_type": "wis",
                                     "power": "extreme"}]})
        through("__main__:BattlePhaseManager.handle_battle_situation", turn)(phase, "ゴブリン1", "敵側", None)
    finally:
        _ui.find_app = saved
        _fx.forget("test_resist")
    check("resist: nothing was swallowed", not ctx.errors and not outer.errors, (ctx.errors, outer.errors))
    return sorted(hero.status), got["hit"], "\n".join(said)


_plain = mod.hit_damage([("weak", 1)], 114, 89, 300, enemy=True)
_worse = mod.hit_damage([("weak", 1)], 114, 89, 300, in_mult=1.4, enemy=True)
_status, _hit, _text = _resisted_turn(0)
check("resist: without it the drop lands and raises the blow of the same turn",
      _status == ["賢さ低下"] and _hit == _worse != _plain, (_status, _hit, _plain, _worse))
_status, _hit, _text = _resisted_turn(100)
check("resist: a blocked drop leaves neither the status nor its multiplier",
      _status == [] and _hit == _plain and "賢さ低下を防いだ" in _text, (_status, _hit, _text))
_status, _hit, _text = _resisted_turn(100, "enhancement")
check("resist: a boost the referee gave on the enemy's turn stays",
      _status == ["賢さ強化"] and "防いだ" not in _text, (_status, _text))

# ---------------------------------------------------------------- 回避と見切り
check("evasion: 2.5% per point of Dexterity over the attacker",
      abs(mod.evasion_chance(30, 12, 20, 20) - 0.45) < 1e-9)
check("evasion: the stat part stops at its cap, weaker foes add on top, the total stops at 90%",
      mod.evasion_chance(40, 10, 20, 20) == 0.5
      and abs(mod.evasion_chance(40, 10, 30, 20) - 0.8) < 1e-9
      and mod.evasion_chance(40, 10, 40, 20) == 0.9)
check("evasion: a stronger attacker takes the same rate away (uphill)",
      abs(mod.evasion_chance(30, 12, 20, 30) - 0.15) < 1e-9
      and mod.evasion_chance(13, 12, 20, 30) == 0.0)
_saved = mod.EVASION_UPHILL
mod.EVASION_UPHILL = False
check("evasion: uphill OFF leaves the stat part alone",
      abs(mod.evasion_chance(30, 12, 20, 30) - 0.45) < 1e-9)
mod.EVASION_UPHILL = _saved
check("evasion: unreadable stats count as no edge",
      mod.evasion_chance(None, None, None, None) == 0.0)
_roll = (0.3, 0.1, 0.45, 0.25)
check("evasion outcome: dodge first, then graze, else the blow lands",
      mod.evasion_outcome(_roll) == "evade"
      and mod.evasion_outcome((0.5, 0.1, 0.45, 0.25)) == "graze"
      and mod.evasion_outcome((0.5, 0.3, 0.45, 0.25)) is None)
check("evasion hint: one sentence for the referee",
      mod.evasion_hint("エリス", _roll) == "- エリス: この手番に受ける攻撃は身のこなしで完全にかわす（傷を負わない）"
      and mod.evasion_hint("エリス", (0.5, 0.1, 0.45, 0.25))
      == "- エリス: この手番に受ける攻撃は当たるが、急所を外して浅い傷で済む（かわしはしない。傷は負う）",
      mod.evasion_hint("エリス", _roll))
check("evasion hint: nothing to say when nothing happens",
      mod.evasion_hint("エリス", (0.9, 0.9, 0.45, 0.25)) is None)

# 審判を呼ぶ前に振り、頼み文へ足し、同じ判定でその手のダメージを 0 にする。
_ctx = _fresh()
_goblin = types.SimpleNamespace(name="ゴブリン", experience_level=20, max_hp=568, current_hp=568,
                                status={}, ability_scores={"dexterity": 12, "wisdom": 12})
_hero = types.SimpleNamespace(name="エリス", experience_level=20, max_hp=300, current_hp=300,
                              status={}, ability_scores={"dexterity": 30, "wisdom": 13})
_said = []
_app = types.SimpleNamespace(current_enemy_dict={"ゴブリン1": _goblin}, player=_hero,
                             add_text=_said.append)
_phase = types.SimpleNamespace(app=_app)
# 回避の判定は窓口 `prompts` の後の段で足す（TECH.md §5.18）。審判の送信は、ローダの窓口の送り口の中身
# （`llm.send_through`）に偽の送信関数で通す。`_chat(orig, self, model, messages)` は送られた messages を orig に渡す。
_BATTLE_SEND = "scripts.llm.llm_manager_battle:send_request"
_BATTLE_SEND_EN = "scripts.llm.english.llm_manager_battle:send_request"


def _sender(target):
    def chat(orig, _self, model, messages, *a, **k):
        return _ml.llm.send_through(target, False, lambda manager_name, message, structure=None: orig(None, model, message),
                                    ("referee_npc", messages, None), {})
    return chat


_chat = _sender(_BATTLE_SEND)
_sent = {}


class _Rolls(object):
    def __init__(self, values):
        self.values = list(values)

    def random(self):
        return self.values.pop(0)


def _enemy_referee(player, combat_log, actor_name, actor, side, party, enemies):
    _chat(lambda self, model, messages, *a, **k: _sent.setdefault("messages", messages),
          None, "model", [{"role": "system", "content": "今、プレイヤーの**敵側**である'ゴブリン'の行動ターンです。"},
                     {"role": "user", "content": "本文"}])
    return {"skill": "通常攻撃"}


def _enemy_turn(*args, **kwargs):
    action = {"instant_damage": [{"target": "エリス", "power": "normal", "multiplier": 1,
                                  "category": "physical"}]}
    _ctx.hooks["__main__:BattlePhaseManager.calculate_battle_effect"](
        lambda self, a: [{"エリス": 137}] + [{}] * 7, _phase, action)
    _sent["damage"] = _ctx.hooks["scripts.functions:get_instant_damage"](lambda a, d: a - d, 137, 89)


_saved_rng, _saved_find_app = mod._RNG, _ui.find_app
mod._RNG = _Rolls([0.1, 0.9])            # エリスの回避 0.1 < 45%
_ui.find_app = lambda: _app
try:
    _ctx.hooks["scripts.llm.llm_manager_battle:referee_npc"](
        _enemy_referee, None, "log", "ゴブリン", _goblin, "敵側", {}, {})
    _outside = _chat(lambda self, model, messages, *a, **k: messages, None, "model",
                     [{"role": "user", "content": "別の頼み"}])
    _ctx.hooks["__main__:BattlePhaseManager.handle_battle_situation"](
        _enemy_turn, _phase, "ゴブリン1", "敵側", None)
finally:
    mod._RNG, _ui.find_app = _saved_rng, _saved_find_app
_last = _sent.get("messages", [{}])[-1].get("content", "")
check("evasion: the referee is told before it writes the turn",
      mod.EVASION_HEADER in _last and "- エリス:" in _last and _last.startswith("本文"), _last)
check("evasion: the Japanese referee text is the same as before (blank line, header, one line per character)",
      _last == "本文\n\n" + mod.EVASION_HEADER + "\n- エリス: この手番に受ける攻撃は" + mod.EVASION_WORDS["evade"], _last)
check("evasion: other requests are left alone", _outside[-1]["content"] == "別の頼み", _outside)
check("evasion: the same roll makes the blow miss", _sent.get("damage") == 0, _sent)
check("evasion: the line comes after the turn", _said == ["（エリスは攻撃をかわした）"], _said)
check("evasion: logged", "EVADED" in _log() and "evasion: told the referee" in _log(), _log())
check("evasion: nothing was swallowed", not _ctx.errors, _ctx.errors)

# 英語の画面では地の文の後ろの行も英語（lang/en.json。TECH.md §5.17）。
# 英語の審判のプロンプトには英語の目印で当て、英語の文を足す（英語の referee_npc の実物の文面）。
from instantale_modloader import i18n as _i18n                # noqa: E402


def _enemy_referee_en(player, combat_log, actor_name, actor, side, party, enemies):
    _chat(lambda self, model, messages, *a, **k: _sent.setdefault("messages", messages),
          None, "model", [{"role": "system", "content": "【Instructions】It is now the action turn of 'ゴブリン', "
                                                        "who belongs to the player's 敵側.Referring to the combat log"},
                          {"role": "user", "content": "body"}])
    return {"skill": "Normal Attack"}


_ctx = _fresh()
_chat = _sender(_BATTLE_SEND_EN)                               # 英語の審判の送り口で受ける
_said[:] = []
_sent.clear()
mod._RNG = _Rolls([0.1, 0.9])
_ui.find_app = lambda: _app
try:
    with _i18n.override("en"):
        _ctx.hooks["scripts.llm.llm_manager_battle:referee_npc"](
            _enemy_referee_en, None, "log", "ゴブリン", _goblin, "敵側", {}, {})
        _ctx.hooks["__main__:BattlePhaseManager.handle_battle_situation"](
            _enemy_turn, _phase, "ゴブリン1", "敵側", None)
finally:
    mod._RNG, _ui.find_app = _saved_rng, _saved_find_app
_last = _sent.get("messages", [{}])[-1].get("content", "")
check("evasion in English: the line after the turn is English", _said == ["(エリス dodged the attack)"], _said)
check("evasion in English: the referee is told in English",
      _last == "body\n\n" + "【Evasion Results (already decided by the game; always narrate exactly as stated)】\n"
      "Among the characters targeted by attacks this turn, the following dodge the attack or take only"
      " a shallow wound. Choose the targets as you normally would."
      + "\n- エリス: attacks against them this turn "
      + "are dodged completely through nimble movement (no wound is taken)", _last)
check("evasion in English: logged with the English marker",
      "evasion: told the referee (It is now the action turn of 'ゴブリン'," in _log(), _log())
_said[:] = []
_sent.clear()
mod._RNG = _Rolls([0.1, 0.9])
_ui.find_app = lambda: _app
try:
    with _i18n.override("en"):
        _ctx.hooks["scripts.llm.llm_manager_battle:referee_npc"](
            _enemy_referee, None, "log", "ゴブリン", _goblin, "敵側", {}, {})
finally:
    mod._RNG, _ui.find_app = _saved_rng, _saved_find_app
check("evasion in English: a Japanese prompt gets nothing (the English marker is not there)",
      _sent.get("messages", [{}])[-1].get("content") == "本文", _sent)
_said[:] = []

# 回避した手では画面を揺らさない。1手の中でも、閉じた直後でも。当たった手は揺らす。
_SHAKE = "scripts.hud.new_hud:InstanTaleHUD.shake_window"


def _shake_turn(rolls):
    """敵の1手を流し、手の中と閉じた直後に揺れを1回ずつ呼ぶ。揺れた回数を返す。"""
    global _ctx
    _ctx = _fresh()
    shaken = []

    def turn(*args, **kwargs):
        _enemy_turn()
        _ctx.hooks[_SHAKE](lambda self, root: shaken.append("in"), None, "root")

    mod._RNG = _Rolls(rolls)
    _ui.find_app = lambda: _app
    try:
        _ctx.hooks["scripts.llm.llm_manager_battle:referee_npc"](
            _enemy_referee, None, "log", "ゴブリン", _goblin, "敵側", {}, {})
        _ctx.hooks["__main__:BattlePhaseManager.handle_battle_situation"](
            turn, _phase, "ゴブリン1", "敵側", None)
        _ctx.hooks[_SHAKE](lambda self, root: shaken.append("after"), None, "root")
    finally:
        mod._RNG, _ui.find_app = _saved_rng, _saved_find_app
    return shaken


_said[:] = []
check("shake: an evaded blow does not shake the screen, in or just after the action",
      _shake_turn([0.1, 0.9]) == [] and "shake: skipped, all evaded (in the action)" in _log()
      and "shake: skipped, all evaded (just after the action)" in _log(), _log())
_said[:] = []
check("shake: a landed blow still shakes", _shake_turn([0.9, 0.9]) == ["in", "after"], _log())
_said[:] = []
check("shake: a grazed blow still shakes", _shake_turn([0.9, 0.0]) == ["in", "after"], _log())
check("shake: nothing was swallowed", not _ctx.errors, _ctx.errors)

# 既定では敵は避けない（主人公の手では振らない）。
_ctx = _fresh()
mod._RNG = _Rolls([])
_ui.find_app = lambda: _app
try:
    _ctx.hooks["scripts.llm.llm_manager_battle:referee_player_attack_new_new"](
        lambda *a, **k: "attacked", "log", _hero, {}, {})
finally:
    mod._RNG, _ui.find_app = _saved_rng, _saved_find_app
check("evasion: enemies do not dodge by default", "evasion rolled" not in _log(), _log())

# 同じ名前の敵は1体ずつ判定し、文は連番付きの鍵の名前で書く。
_twins = [types.SimpleNamespace(name="衛兵", experience_level=20, max_hp=300, current_hp=300, status={},
                                ability_scores={"dexterity": 40, "wisdom": 10}, get_npc_defense=None) for _ in range(2)]
_twin_app = types.SimpleNamespace(current_enemy_dict={"衛兵1": _twins[0], "衛兵2": _twins[1]}, player=_hero,
                                  add_text=_said.append)
_said[:] = []
_ctx = _fresh()
_saved_enemy_evasion, mod.ENEMY_EVASION = mod.ENEMY_EVASION, True
mod._RNG = _Rolls([0.0, 0.99, 0.99, 0.99])            # 衛兵1 はかわす、衛兵2 は当たる
_ui.find_app = lambda: _twin_app
_twin_hits = []


def _player_turn(*args, **kwargs):
    action = {"instant_damage": [{"target": key, "power": "normal", "multiplier": 1, "category": "physical"}
                                 for key in ("衛兵1", "衛兵2")]}
    _ctx.hooks["__main__:BattlePhaseManager.calculate_battle_effect"](
        lambda self, a: [{"衛兵1": 137, "衛兵2": 138}] + [{}] * 7, None, action)
    for raw in (137, 138):
        _twin_hits.append(_ctx.hooks["scripts.functions:get_instant_damage"](lambda a, d: a - d, raw, 10))


try:
    _ctx.hooks["scripts.llm.llm_manager_battle:referee_player_attack_new_new"](
        lambda *a, **k: "attacked", "log", _hero, {}, {})
    _ctx.hooks["__main__:BattlePhaseManager.handle_battle_situation"](
        _player_turn, types.SimpleNamespace(app=_twin_app), "エリス", "味方陣営", None)
finally:
    mod._RNG, _ui.find_app, mod.ENEMY_EVASION = _saved_rng, _saved_find_app, _saved_enemy_evasion
check("evasion: enemies with the same name roll one by one",
      len(_twin_hits) == 2 and _twin_hits[0] == 0 and _twin_hits[1] > 0, _twin_hits)
check("evasion: the line names the enemy with its number", _said == ["（衛兵1は攻撃をかわした）"], _said)
check("evasion: both enemies are in the log with their numbers",
      "衛兵1 evade" in _log() and "衛兵2 evade" in _log(), _log())
check("evasion: nothing was swallowed (twins)", not _ctx.errors, _ctx.errors)

# 防御ボタンの連打。2発目は捨て、次のスキル一覧が出たらまた押せる（実機で 0.18 秒差の2発が1巡を2回走らせた）。
# 防御のボタンは窓口 `choices` の宣言型の口（`offer`）が組み、押下は窓口がボタンに持たせた処理を呼ぶ。
from instantale_modloader import choices as _choices          # noqa: E402


class _PhaseSpec(object):
    """窓口が自前のボタンに載せる無害な spec を組むのに使う（ゲームの `PhaseSpec` の代役）。"""

    def __init__(self, cls_name, args):
        self.cls_name, self.args = cls_name, list(args)


if not isinstance(getattr(sys.modules["__main__"], "PhaseSpec", None), type):
    sys.modules["__main__"].PhaseSpec = _PhaseSpec

_ctx = _fresh()
_chosen = []
_cancel = {"text": "やめる", "spec": types.SimpleNamespace(cls_name=mod.CANCEL_MANAGER_CLS, args=[])}
_guard_app = types.SimpleNamespace(
    player=_hero, current_enemy_dict={"灰の王": object()}, in_battle=True, add_text=lambda text: None,
    buttons=[_cancel], display_button_map=None,
    function_correspond_to_input=None,
    process_choice=lambda manager, text: _chosen.append(text))
_provider = _choices._store()["providers"][_Ctx._mod]


def _guard_screen():
    """スキル一覧を開いた形にして、窓口が組む並び（防御・やめる）を作る。"""
    _ctx.hooks["__main__:SkillChoicePhaseManager.display_skill_choices"](lambda self: None, object())
    picked = _provider["offer"](_guard_app, _choices.View(_guard_app, [_cancel])) or []
    buttons = [_cancel]
    for choice in picked:
        _choices._place(buttons, _choices._entry_of(_Ctx._mod, choice, None), choice.place, {})
    _guard_app.buttons = buttons
    return [entry.get("text") for entry in buttons]


check("guard: the skill list gets the guard before the cancel",
      _guard_screen() == [mod.GUARD_BUTTON_LABEL, "やめる"], _guard_app.buttons)
_press = _ctx.hooks["__main__:InstantaleApp.on_button_press"]
_press(lambda *a, **k: None, _guard_app, 0)
_press(lambda *a, **k: None, _guard_app, 0)
check("guard: a second press while the turn runs is ignored",
      "guard button ignored" in _log() and _log().count("guard button pressed") == 1, _log())
check("guard: no guard once a button was pressed (the skill list is over)",
      not (_provider["offer"](_guard_app, _choices.View(_guard_app, [_cancel])) or []))
_guard_screen()
_press(lambda *a, **k: None, _guard_app, 0)
check("guard: the next skill list lets it be pressed again", _log().count("guard button pressed") == 2, _log())
old = [{"text": mod.GUARD_BUTTON_LABEL, "spec": types.SimpleNamespace(cls_name=_ui.SAFE_CLS, args=[]),
        mod.MARK: "guard"}, _cancel]
_guard_app.buttons = old
_provider["refresh"](_guard_app, old)
check("guard: a guard button with the older mark is dropped", _guard_app.buttons == [_cancel], _guard_app.buttons)
with _i18n.override("en"):
    check("guard in English: the button reads Guard", _guard_screen() == ["Guard", "やめる"], _guard_app.buttons)
check("guard: the remnant label stays the original words", mod.GUARD_BUTTON_LABEL == "防御")

# 防御ボタンの手番は、審判が出したダメージを入れない（敵の攻撃を描いて主人公の手の結果にすることがある。実機）。
_ctx = _fresh()
_got = {}


def _guard_turn(*args, **kwargs):
    action = {"instant_damage": [{"target": "エリス", "power": "normal", "multiplier": 1,
                                  "category": "physical"}]}
    _ctx.hooks["__main__:BattlePhaseManager.calculate_battle_effect"](
        lambda self, a: [{"エリス": 644}] + [{}] * 7, _phase, action)
    _got["self"] = _ctx.hooks["scripts.functions:get_instant_damage"](lambda a, d: a - d, 644, 201)


_ui.find_app = lambda: _app
try:
    _ctx.hooks["scripts.llm.llm_manager_battle:referee_player_any_input_new_new"](
        lambda *a, **k: {"narration": "..."}, "log", _hero, mod.GUARD_COMMAND, {}, {})
    _ctx.hooks["__main__:BattlePhaseManager.handle_battle_situation"](
        _guard_turn, _phase, "エリス", "味方陣営", None)
finally:
    _ui.find_app = _saved_find_app
check("guard turn: the hero's own guard deals no damage", _got.get("self") == 0, _got)
check("guard turn: logged", "GUARD-TURN" in _log(), _log())
_ctx2 = _fresh()
_ui.find_app = lambda: _app
try:
    _ctx2.hooks["scripts.llm.llm_manager_battle:referee_player_any_input_new_new"](
        lambda *a, **k: {}, "log", _hero, "盾を構えつつ斬りかかる", {}, {})
finally:
    _ui.find_app = _saved_find_app
check("guard turn: a free input with guard words is not a guard turn", "GUARD-TURN" not in _log())

# 味方側の手が味方に当たった分（反動・巻き込み）は敵の一撃と同じ率に抑え、自分の分は体力 1 で止める。
def _own_side_hit(actor_name, target, raw, command=None):
    """`actor_name` の手が `target` に `raw` の素点で当たったときの `(最終ダメージ, ログ)`。"""
    global _ctx
    _ctx = _fresh()
    got = {}

    def turn(*args, **kwargs):
        action = {"instant_damage": [{"target": target, "power": "normal", "multiplier": 1,
                                      "category": "physical"}]}
        _ctx.hooks["__main__:BattlePhaseManager.calculate_battle_effect"](
            lambda self, a: [{target: raw}] + [{}] * 7, _phase, action)
        got["hit"] = _ctx.hooks["scripts.functions:get_instant_damage"](lambda a, d: a - d, raw, 0)

    saved = _ui.find_app, _ui.party_member_ids, _ui.character_of
    _ui.find_app = lambda: _app
    _ui.party_member_ids = lambda app: ["7"]
    _ui.character_of = lambda app, member_id: _mei2
    try:
        if command is None:
            _ctx.hooks["scripts.llm.llm_manager_battle:referee_player_attack_new_new"](
                lambda *a, **k: {"narration": "..."}, "log", _hero, {}, {})
        else:
            _ctx.hooks["scripts.llm.llm_manager_battle:referee_player_any_input_new_new"](
                lambda *a, **k: {"narration": "..."}, "log", _hero, command, {}, {})
        _ctx.hooks["__main__:BattlePhaseManager.handle_battle_situation"](
            turn, _phase, actor_name, "味方陣営", None)
    finally:
        _ui.find_app, _ui.party_member_ids, _ui.character_of = saved
    return got.get("hit"), _log()


_saved_hp = getattr(_hero, "current_hp", None)
_hero.current_hp = 5000
_plain = mod.hit_damage([("normal", 1)], 644, 0, _hero.max_hp)
_hit, _text = _own_side_hit("エリス", "エリス", 644)
check("backlash: a recoil on oneself is held to the enemy blow rate",
      _hit == mod.hit_damage([("normal", 1)], 644, 0, _hero.max_hp, enemy=True) and _hit < _plain,
      (_hit, _plain))
check("backlash: logged", "backlash-self x{:g}%".format(mod.ENEMY_DAMAGE) in _text, _text)
_hero.current_hp = 3
check("backlash: a recoil on oneself stops at 1 HP", _own_side_hit("エリス", "エリス", 644)[0] == 2)
_hero.current_hp = 5000
_hit, _text = _own_side_hit("エリス", "メイ", 644)
check("backlash: a blow that lands on a companion is held too", "backlash-ally" in _text, _text)
_free, _text = _own_side_hit("エリス", "メイ", 644, command="メイを斬る")
check("backlash: a free input aimed at a companion lands in full",
      "backlash" not in _text and _free > _hit, (_free, _hit, _text))
check("backlash: a recoil during a free input is still held",
      "backlash-self" in _own_side_hit("エリス", "エリス", 644, command="捨て身で突っ込む")[1])
check("backlash: nothing was swallowed", not _ctx.errors, _ctx.errors)
_hero.current_hp = _saved_hp

# ---------------------------------------------------------------- 通常攻撃の頼み
# 通常攻撃の審判の頼み文にだけ一文を足す。仲間・敵の審判の似た行には当てない（実記録の文面）。
# 足すのは窓口 `prompts` の `Prompt` の上（TECH.md §5.18）。


def _steady(text, lang="ja"):
    """`text` を1件の user の発言にした頼みで `steady_basic_attack` を呼び、書き換えた後の本文を返す。"""
    req = types.SimpleNamespace(manager_name=mod.BASIC_ATTACK_MANAGER, lang=lang,
                                message=[{"role": "user", "content": text}])
    prompt = _ml.prompts.Prompt(req, mod.OWNER)
    mod.steady_basic_attack(prompt)
    return prompt.messages[0]["content"]


_attack = ("【生成要素】\n- modifications: これまでの戦闘の流れから、今回の効果に対してもっともらしい修正がある場合にそれを記入する。\n"
           + mod.BASIC_ATTACK_LINE + "\n- vfx: 画面に表示するvfxを選択する。")
_npc = ("- additional_effects: 戦闘の状況や流れからスキル詳細とは別の追加効果が発生すると考えられる場合、"
        "その内容を記入する。追加が無い場合は空のリストを返す。")
_asked = _steady(_attack)
check("basic attack: the rule follows the additional_effects line",
      mod.BASIC_ATTACK_LINE + mod.BASIC_ATTACK_RULE + "\n- vfx" in _asked, _asked)
check("basic attack: asking twice adds it once",
      _steady(_asked) == _asked)
check("basic attack: other referees and other text are untouched",
      _steady(_npc) == _npc and _steady("x") == "x")


def _told(messages, hints):
    """`messages` の頼みで `tell_evasion` を呼び、(足した目印, 書き換えた後の本文の並び) を返す。"""
    req = types.SimpleNamespace(manager_name="referee_npc", lang="ja", message=messages)
    prompt = _ml.prompts.Prompt(req, mod.OWNER)
    told = mod.tell_evasion(prompt, hints)
    return told, [turn.get("content") for turn in prompt.messages]


_hints = {"である'ゴブリン'の行動ターン": "【回避】A", "である'スライム'の行動ターン": "【回避】B"}
_turns = [{"role": "system", "content": "今、敵側である'ゴブリン'の行動ターンです。"},
          {"role": "user", "content": "本文\n"}, {"role": "assistant", "content": ""}]
check("evasion hint: goes to the last non-empty text, as wrap_outgoing did (an empty turn is skipped, no strip)",
      _told(_turns, _hints) == (["である'ゴブリン'の行動ターン"],
                                ["今、敵側である'ゴブリン'の行動ターンです。", "本文\n\n\n【回避】A", ""]),
      _told(_turns, _hints))
check("evasion hint: not added twice, and not to requests without the marker",
      _told([{"role": "user", "content": "本文\n\n【回避】A である'ゴブリン'の行動ターン"}], _hints)[0] == []
      and _told([{"role": "user", "content": "別の頼み"}], _hints) == ([], ["別の頼み"])
      and _told([], _hints) == ([], []))

_ctx = _fresh()
check("evasion: the referee note is the late stage of the prompts window (not wrap_outgoing)",
      mod.OWNER + "@prompts:late:*" in _ml.llm.request_owners() and _ml.llm.CHAT_TARGET not in _ctx.hooks,
      (_ml.llm.request_owners(), sorted(_ctx.hooks)))

# ---------------------------------------------------------------- 攻撃とスキルの対象
# 味方側の手の効果の対象を、効果の向きに合う側へ揃える。純関数の側。
# 敵は (辞書の鍵, 表示名)。審判の対象は鍵で書く（同じ名前の敵が並ぶと連番付き。GAME.md §2.10.1）。
_bt = mod.enemy_targets
_king, _gob1, _gob2 = ("灰の王", "灰の王"), ("ゴブリン1", "ゴブリン"), ("ゴブリン2", "ゴブリン")
check("target: an enemy target is left alone",
      _bt(["ゴブリン1"], [_gob1], "エリスがゴブリンを斬る") is None)
check("target: an ally-only target moves to the key of the enemy named in the narration",
      _bt(["メイ"], [_king, _gob1], "エリスの刃がゴブリンを裂く") == ["ゴブリン1"])
check("target: the earliest name wins, then the longer word, then the earlier enemy",
      _bt(["メイ"], [_gob1, ("ゴブリン王", "ゴブリン王"), _king], "灰の王の前でゴブリン王が倒れる") == ["灰の王"]
      and _bt(["メイ"], [_gob1, ("ゴブリン王", "ゴブリン王")], "ゴブリン王が倒れる") == ["ゴブリン王"]
      and _bt(["メイ"], [_gob1, _gob2], "ゴブリンが倒れる") == ["ゴブリン1"]
      and _bt(["メイ"], [_gob1, _gob2], "ゴブリン2が倒れる") == ["ゴブリン2"])
check("target: with no name in the narration, the first enemy",
      _bt(["エリス"], [_king, _gob1], "刃が空を切る") == ["灰の王"])
check("target: allies mixed with an enemy are dropped",
      _bt(["メイ", "ゴブリン1"], [_gob1]) == ["ゴブリン1"])
check("target: the enemy's display name also counts as the enemy",
      _bt(["ゴブリン"], [_gob1]) is None)
check("target: an empty target and no enemies are left alone",
      _bt([], [_gob1]) is None and _bt(["メイ"], []) is None and _bt(None, [_gob1]) is None)
check("target: a bare string target is read as one name",
      _bt("メイ", [_gob1]) == ["ゴブリン1"])
check("target: an area attack on allies only moves to every enemy",
      _bt(["メイ"], [_gob1, _gob2], "ゴブリン2が倒れる", everyone=True) == ["ゴブリン1", "ゴブリン2"])

_at = mod.ally_targets
check("target: an ally effect without enemies is left alone",
      _at(["メイ", "エリス"], [_gob1], ["エリス"]) is None and _at([], [_gob1], ["エリス"]) is None)
check("target: enemies are dropped from an ally effect",
      _at(["エリス", "ゴブリン1"], [_gob1], ["メイ"]) == ["エリス"])
check("target: an ally effect on enemies only goes to the fallback",
      _at(["ゴブリン"], [_gob1], ["メイ"]) == ["メイ"])
check("target: with no fallback the effect loses its target rather than buff the enemy",
      _at(["ゴブリン1"], [_gob1], []) == [])

_et = mod.effect_targets
check("target: effects are sorted by target_type",
      _et(["メイ"], "single_enemy", [_gob1]) == ["ゴブリン1"]
      and _et(["メイ"], "all_enemies", [_gob1, _gob2]) == ["ゴブリン1", "ゴブリン2"]
      and _et(["ゴブリン1"], "self", [_gob1], actor_name="メイ") == ["メイ"]
      and _et(["ゴブリン1"], "single_ally", [_gob1], actor_name="メイ") == ["メイ"]
      and _et(["ゴブリン1"], "all_allies", [_gob1], actor_name="メイ", allies=["エリス", "メイ"])
      == ["エリス", "メイ"])
check("target: a heal on allies and an unknown target_type are left alone",
      _et(["エリス"], "all_allies", [_gob1], actor_name="メイ", allies=["エリス", "メイ"]) is None
      and _et(["エリス"], "single_enemy_or_ally", [_gob1]) is None
      and _et(["エリス"], None, [_gob1]) is None)

# フック越し。主人公の通常攻撃（戻りは pydantic のモデル相当）と、仲間の手（辞書）。
_ctx = _fresh()
_hero = types.SimpleNamespace(name="エリス", max_hp=300, current_hp=300, experience_level=20, status={})
_mei = types.SimpleNamespace(name="メイ", max_hp=300, current_hp=300, experience_level=20, status={})
_goblin = types.SimpleNamespace(name="ゴブリン", max_hp=200, current_hp=200, experience_level=20, status={})
_fallen = types.SimpleNamespace(name="灰の王", max_hp=200, current_hp=0, experience_level=20, status={})
_enemies = {"灰の王1": _fallen, "ゴブリン1": _goblin}
_effect = types.SimpleNamespace(effect_id=1, targets=["メイ"], modifications=[])
_reply = types.SimpleNamespace(narration="エリスの刃が空を切る", skill_effects=[_effect],
                               additional_effects=[])
_got = _ctx.hooks["scripts.llm.llm_manager_battle:referee_player_attack_new_new"](
    lambda *a, **k: _reply, "log", _hero, {}, _enemies)
check("target hook: the hero's attack on an ally moves to a standing enemy's key",
      _got is _reply and _effect.targets == ["ゴブリン1"], repr(_effect.targets))
check("target hook: logged",
      "target fixed: エリス's 通常攻撃 #1 (single_enemy) at ['メイ'] moved to ['ゴブリン1']" in _log(), _log())

_npc_reply = {"narration": "メイがゴブリンへ斬りかかる", "skill": "通常攻撃",
              "skill_effects": [{"effect_id": 1, "targets": ["エリス"], "modifications": []}]}
_ctx.hooks["scripts.llm.llm_manager_battle:referee_npc"](
    lambda *a, **k: _npc_reply, _hero, "log", "メイ", _mei, "味方陣営", {}, _enemies)
check("target hook: an ally's basic attack on the hero moves to the enemy",
      _npc_reply["skill_effects"][0]["targets"] == ["ゴブリン1"], repr(_npc_reply))

# 仲間のスキルは本人の `skills` の表で効果の向きを引く。
_mei.skills = {
    "癒しの祈り": {"effects": [{"type": "instant_heal", "power": "normal", "target_type": "all_allies"}]},
    "見切りの構え": {"effects": [{"type": "buff", "power": "normal", "target_type": "self",
                                  "attribute_type": "dex", "duration": 2},
                                 {"type": "debuff", "power": "normal", "target_type": "single_enemy",
                                  "attribute_type": "dex", "duration": 2}]},
}
_skill_reply = {"narration": "メイが祈る", "skill": "癒しの祈り",
                "skill_effects": [{"effect_id": 1, "targets": ["エリス"], "modifications": []}]}
_ctx.hooks["scripts.llm.llm_manager_battle:referee_npc"](
    lambda *a, **k: _skill_reply, _hero, "log", "メイ", _mei, "味方陣営", {}, _enemies)
check("target hook: an ally's heal on the hero is untouched",
      _skill_reply["skill_effects"][0]["targets"] == ["エリス"], repr(_skill_reply))

_buff_reply = {"narration": "メイがゴブリンの動きを読む", "skill": "見切りの構え",
               "skill_effects": [{"effect_id": 1, "targets": ["ゴブリン1"], "modifications": []},
                                 {"effect_id": 2, "targets": ["エリス"], "modifications": []}]}
_ctx.hooks["scripts.llm.llm_manager_battle:referee_npc"](
    lambda *a, **k: _buff_reply, _hero, "log", "メイ", _mei, "味方陣営", {}, _enemies)
check("target hook: an ally's self buff on the enemy goes back to the ally, the debuff to the enemy",
      [e["targets"] for e in _buff_reply["skill_effects"]] == [["メイ"], ["ゴブリン1"]], repr(_buff_reply))

_heal_reply = {"narration": "メイが祈る", "skill": "癒しの祈り",
               "skill_effects": [{"effect_id": 1, "targets": ["ゴブリン1"], "modifications": []}]}
_saved_find_app = _ui.find_app
_ui.find_app = lambda: types.SimpleNamespace(current_enemy_dict=_enemies, player=_hero)
_saved_members = _ui.party_member_ids, _ui.character_of
_ui.party_member_ids = lambda app: ["7"]
_ui.character_of = lambda app, member_id: _mei
try:
    _ctx.hooks["scripts.llm.llm_manager_battle:referee_npc"](
        lambda *a, **k: _heal_reply, _hero, "log", "メイ", _mei, "味方陣営", {}, _enemies)
finally:
    _ui.find_app = _saved_find_app
    _ui.party_member_ids, _ui.character_of = _saved_members
check("target hook: an ally's party heal on the enemy goes to the whole party",
      _heal_reply["skill_effects"][0]["targets"] == ["エリス", "メイ"], repr(_heal_reply))

_unknown_reply = {"narration": "メイが何かをする", "skill": "知らない技",
                  "skill_effects": [{"effect_id": 1, "targets": ["エリス"], "modifications": []}]}
_ctx.hooks["scripts.llm.llm_manager_battle:referee_npc"](
    lambda *a, **k: _unknown_reply, _hero, "log", "メイ", _mei, "味方陣営", {}, _enemies)
_noskill_reply = {"narration": "メイが動く",
                  "skill_effects": [{"effect_id": 1, "targets": ["エリス"], "modifications": []}]}
_ctx.hooks["scripts.llm.llm_manager_battle:referee_npc"](
    lambda *a, **k: _noskill_reply, _hero, "log", "メイ", _mei, "味方陣営", {}, _enemies)
check("target hook: a skill missing from the table, or no skill at all, is untouched",
      _unknown_reply["skill_effects"][0]["targets"] == ["エリス"]
      and _noskill_reply["skill_effects"][0]["targets"] == ["エリス"], repr((_unknown_reply, _noskill_reply)))

# 主人公のスキルは審判の引数で来る（名前でも、表の1件でも読む）。
_hero.skills = {"雷鳴": {"effects": [{"type": "instant_damage", "power": "strong",
                                      "target_type": "all_enemies"}]}}
_hero_skill = types.SimpleNamespace(effect_id=1, targets=["メイ"], modifications=[])
_ctx.hooks["scripts.llm.llm_manager_battle:referee_player_skill_new_new"](
    lambda *a, **k: types.SimpleNamespace(narration="雷が落ちる", skill_effects=[_hero_skill]),
    "log", _hero, "雷鳴", {}, {"ゴブリン1": _goblin, "ゴブリン2": _goblin})
check("target hook: the hero's area skill on an ally hits every enemy (skill by name)",
      _hero_skill.targets == ["ゴブリン1", "ゴブリン2"], repr(_hero_skill.targets))
_hero_skill2 = {"effect_id": 1, "targets": ["エリス"], "modifications": []}
_ctx.hooks["scripts.llm.llm_manager_battle:referee_player_skill_new_new"](
    lambda *a, **k: {"narration": "x", "skill_effects": [_hero_skill2]},
    "log", _hero, {"name": "斬撃", "effects": [{"type": "instant_damage", "target_type": "single_enemy"}]},
    {}, _enemies)
check("target hook: the hero's skill handed as a table entry is read too",
      _hero_skill2["targets"] == ["ゴブリン1"], repr(_hero_skill2))

_enemy_reply = {"narration": "ゴブリンが棍棒を振るう", "skill": "通常攻撃",
                "skill_effects": [{"effect_id": 1, "targets": ["ゴブリン1"], "modifications": []}]}
_ctx.hooks["scripts.llm.llm_manager_battle:referee_npc"](
    lambda *a, **k: _enemy_reply, _hero, "log", "ゴブリン1", _goblin, "敵側", {}, _enemies)
check("target hook: the enemy's turn is untouched",
      _enemy_reply["skill_effects"][0]["targets"] == ["ゴブリン1"], repr(_enemy_reply))

_kw_reply = {"narration": "メイがゴブリンへ", "skill": "通常攻撃",
             "skill_effects": [{"effect_id": 1, "targets": ["メイ"], "modifications": []}]}
_ctx.hooks["scripts.llm.llm_manager_battle:referee_npc"](
    lambda *a, **k: _kw_reply, player=_hero, combat_log="log", actor_name="メイ", actor=_mei,
    side="味方陣営", party={}, current_enemy_dict=_enemies)
check("target hook: keyword arguments are read too",
      _kw_reply["skill_effects"][0]["targets"] == ["ゴブリン1"], repr(_kw_reply))
check("target hook: nothing was swallowed", not _ctx.errors, _ctx.errors)

# ---------------------------------------------------------------- 英語の世界
# 英語表示ではゲームが scripts.llm.english の審判を使う（GAME.md §2.12.3）。
# 英語のモジュールとゲームの訳の表を差し込む（test_llm_languages.py・test_i18n_game_match.py と同じ形）。
print("[English world]")
# 防御のボタンが流す英語の文（lang/en.json）。
_EN_GUARD_COMMAND = "Focus entirely on defense and guard myself"
check("japanese stays: the defaults give the same words as before",
      mod.attribute_recipe("reduction", "str", "strong")[:2] == ("筋力低下", "与えるダメージが減少")
      and mod.per_turn_description([("instant_damage", "weak"), ("instant_heal", "strong")])
      == "毎ターン小ダメージ・毎ターン大回復"
      and mod.t(mod.GUARD_COMMAND, _lang="ja") == "防御に徹して身を守る")
# 表に無い言語は英語の文に落ちる（前の版は日本語の原文に落ちていた。TECH.md §5.17）。
check("other languages: a language without a table falls back to English",
      mod.t(mod.GUARD_COMMAND, _lang="zh-Hant") == _EN_GUARD_COMMAND
      and mod.attribute_recipe("reduction", "str", "strong", "zh-Hant")[:2] == ("Strength Down", "Deals less damage"))
check("english: status names and descriptions",
      mod.attribute_recipe("reduction", "str", "strong", "en")[:2] == ("Strength Down", "Deals less damage")
      and mod.attribute_recipe("enhancement", "con", "weak", "en")[:2] == ("Constitution Up", "Takes less damage")
      and mod.per_turn_description([("instant_damage", "weak"), ("instant_heal", "strong")], "en")
      == "Minor damage each turn, Heavy healing each turn")
check("english: the guard command holds an English guard word",
      mod.is_guard_input(_EN_GUARD_COMMAND, "en") and mod.t(mod.GUARD_COMMAND, _lang="en") == _EN_GUARD_COMMAND)
check("english: guard words match at the start of a word",
      mod.is_guard_input("I raise my Shield", "en") and mod.is_guard_input("a defensive stance", "en")
      and mod.is_guard_input("Brace for it!", "en"))
check("english: a guard word inside another word is not a guard",
      not mod.is_guard_input("I embrace her", "en") and not mod.is_guard_input("keep my distance", "en")
      and not mod.is_guard_input("for instance", "en"))
check("japanese stays: guard words still match anywhere in the input",
      mod.is_guard_input("大きく盾を掲げる", "ja") and mod.is_guard_input(mod.GUARD_COMMAND, "ja")
      and not mod.is_guard_input("斬りかかる", "ja"))
# 英語の `referee_player_attack_new_new` の実物の行と、lang/en.json の頼み（行の後ろに空白1つでつなぐ）。
_EN_ATTACK_LINE = ("- additional_effects: If, based on the situation and flow of the battle, you judge that some additional "
                   "effect different from the original one occurs, record its content here. "
                   "If there is no additional effect, return an empty list.")
_EN_ATTACK_RULE = (" The damage of the Normal Attack itself is already dealt through skill_effects, so do not add it here"
                   " again as instant_damage. Express how heavy the blow is through modifications.")
_en_attack = ("【Generation Items】\n- modifications: If, based on the flow of battle up to now, there is any plausible "
              "adjustment to the effect this time, record it here.\n" + _EN_ATTACK_LINE
              + "\n- vfx: Select the VFX to display on screen.")
_en_npc = ("- additional_effects: If, based on the situation and flow of the battle, you judge that additional effects "
           "separate from the skill details occur, record their content here. If there are no additional effects, "
           "return an empty list.")
_asked = _steady(_en_attack, "en")
check("english basic attack: the English rule follows the English line",
      _EN_ATTACK_LINE + _EN_ATTACK_RULE + "\n- vfx" in _asked
      and mod.BASIC_ATTACK_RULE not in _asked, _asked)
check("english basic attack: once only, and the npc referee's line is untouched",
      _steady(_asked, "en") == _asked and _steady(_en_npc, "en") == _en_npc)

_JA_BATTLE, _EN_BATTLE = "scripts.llm.llm_manager_battle", "scripts.llm.english.llm_manager_battle"
_REFEREES = ("referee_npc", "referee_player_attack_new_new", "referee_player_skill_new_new",
             "referee_player_any_input_new_new", "referee_player_any_input_new_new_with_skill")
_fake_names = (_JA_BATTLE, _EN_BATTLE, "scripts.languages")
_saved_modules = {name: sys.modules.get(name) for name in _fake_names}
for _name in (_JA_BATTLE, _EN_BATTLE):
    _module = types.ModuleType(_name)
    for _referee in _REFEREES:
        setattr(_module, _referee, (lambda *a, **k: None))
    sys.modules[_name] = _module
_texts = {"通常攻撃": {"ja": "通常攻撃", "en": "Normal Attack"}}
_languages = types.SimpleNamespace(language="en", translate_dict=_texts, pattern_dict=[],
                                   tr=lambda text: (_texts.get(text) or {}).get(_languages.language) or text)
sys.modules["scripts.languages"] = _languages
_i18n.reset()
try:
    _ctx = _fresh()
    check("english: every referee is wrapped in the English module too",
          all(_EN_BATTLE + ":" + name in _ctx.hooks and _JA_BATTLE + ":" + name in _ctx.hooks for name in _REFEREES),
          sorted(h for h in _ctx.hooks if "referee" in h))
    _hero = types.SimpleNamespace(name="Veyra", max_hp=300, current_hp=300, experience_level=20, status={})
    _mei = types.SimpleNamespace(name="Mira", max_hp=300, current_hp=300, experience_level=20, status={})
    _hound = types.SimpleNamespace(name="Gravehound", max_hp=200, current_hp=200, experience_level=20, status={})
    _en_enemies = {"Gravehound1": _hound}
    _en_reply = {"narration": "Mira lunges at the Gravehound", "skill": "Normal Attack",
                 "skill_effects": [{"effect_id": 1, "targets": ["Veyra"], "modifications": []}]}
    _ctx.hooks[_EN_BATTLE + ":referee_npc"](
        lambda *a, **k: _en_reply, _hero, "log", "Mira", _mei, "味方陣営", {}, _en_enemies)
    check("english: an ally's Normal Attack on the hero moves to the enemy (no skills table needed)",
          _en_reply["skill_effects"][0]["targets"] == ["Gravehound1"], repr(_en_reply))
    _en_app = types.SimpleNamespace(current_enemy_dict=_en_enemies, player=_hero, add_text=lambda text: None)
    _ui.find_app = lambda: _en_app
    try:
        with _i18n.override("en"):
            _ctx.hooks[_EN_BATTLE + ":referee_player_any_input_new_new"](
                lambda *a, **k: {}, "log", _hero, "I raise my shield and hold the line", {}, {})
    finally:
        _ui.find_app = _saved_find_app
    check("english: a defensive free input starts the guard, with the English status",
          "guard begins: Veyra (free input)" in _log()
          and _hero.status.get("Guard Stance", {}).get("description")
          == "Bracing to take less damage until their next action.",
          (_log(), _hero.status))
    check("the guard status is recorded as a good effect", _fx.boons(_en_app, _hero) == {"Guard Stance"},
          _fx.boons(_en_app, _hero))
    _ctx = _fresh()
    _ui.find_app = lambda: _en_app
    try:
        with _i18n.override("en"):
            _ctx.hooks[_EN_BATTLE + ":referee_player_any_input_new_new"](
                lambda *a, **k: {}, "log", _hero, _EN_GUARD_COMMAND, {}, {})
            _ctx.hooks["__main__:BattlePhaseManager.handle_battle_situation"](
                lambda *a, **k: None, types.SimpleNamespace(app=_en_app), "Veyra", "味方陣営", None)
    finally:
        _ui.find_app = _saved_find_app
    check("english: the guard button's English command is a guard turn",
          "guard armed: Veyra" in _log(), _log())
    _ctx = _fresh()
    _hero.status = {}
    _ui.find_app = lambda: _en_app
    _languages.language = "ja"
    try:
        _ctx.hooks[_JA_BATTLE + ":referee_player_any_input_new_new"](
            lambda *a, **k: {}, "log", _hero, "I raise my shield and hold the line", {}, {})
    finally:
        _ui.find_app = _saved_find_app
        _languages.language = "en"
    check("japanese stays: English guard words do nothing in a Japanese world",
          "guard begins" not in _log() and not _hero.status, (_log(), _hero.status))
    check("english: nothing was swallowed", not _ctx.errors, _ctx.errors)
finally:
    for _name, _module in _saved_modules.items():
        if _module is None:
            sys.modules.pop(_name, None)
        else:
            sys.modules[_name] = _module
    _i18n.reset()

print()
if failures:
    print("FAILED: {}".format(", ".join(failures)))
    raise SystemExit(1)
print("all ok")
