# -*- coding: utf-8 -*-
"""ローダの窓口 battle_effects（TECH.md §3.3.28）の、品に付かない種類をゲーム抜きで通す。

    python tools/tests/test_battle_effects.py

品の効果（会心・棘など）の戦闘の1手は test_equipment_bonuses.py、特質の答え方は test_player_trait_effects.py。
ここは答える MOD を偽物にして、特質だけに開く種類を確かめる。

  表記・上限   … 名前と値の表記。隙・反動・回復阻害の上限
  脆さ         … 軽減の後に上乗せする
  隙           … 手の最初の一撃で1回だけ引き、その手の敵への一撃をすべて 0 にする。行が出る
  回復         … ゲームの回復（resolve_battle_effect の前後の増え）と、窓口の吸収・再生を直す。窓口の分を二重に直さない
  耐性         … 手が始まる前（審判の戻りを平らにする所）に付いた状態異常も防ぐ。良い効果と味方の手のものは外さない。引くのは1回
  反動         … check_battle_end が終わりを返したときに1回。逃げて預かりに入った者も払う。体力 1 で止まる
"""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test", "battle_effects"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import battle_effects, ui  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


class FakeCtx:
    def __init__(self):
        self.hooks = {}
        self.lines = []

    def logger(self, name, **kw):
        return self.lines.append

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks.setdefault(target, func)
            return func
        return decorator


class FixedRng:
    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value


errors = []
battle_effects.log_exc = errors.append

ctx = FakeCtx()
battle_effects.install(ctx)
handle = ctx.hooks["__main__:BattlePhaseManager.handle_battle_situation"]
calc = ctx.hooks["__main__:BattlePhaseManager.calculate_battle_effect"]
npc_defense = ctx.hooks["scripts.characters:Character.get_npc_defense"]
instant = ctx.hooks["scripts.functions:get_instant_damage"]
resolve = ctx.hooks["__main__:BattlePhaseManager.resolve_battle_effect"]
reduce_status = ctx.hooks["__main__:BattlePhaseManager.reduce_status_turns_and_log"]
start_battle = ctx.hooks["__main__:BattleStartManager.start_battle"]
battle_end = ctx.hooks.get("__main__:BattlePhaseManager.check_battle_end")

player = types.SimpleNamespace(name="試験太郎", current_hp=100, max_hp=300, status={}, experience_level=10)
foe = types.SimpleNamespace(name="ゴブリン", current_hp=500, max_hp=500, status={}, experience_level=5)
said = []
app = types.SimpleNamespace(player=player, party={"player": player}, current_enemy_dict={"ゴブリン1": foe},
                            escaped_member_in_battle={}, in_boss_battle=False, add_text=said.append)
manager = types.SimpleNamespace(app=app)
ui.party_member_ids = lambda _app: []
ui.find_app = lambda: app

answers = {}
battle_effects.declare("test", lambda _app, holder: answers.get(id(holder)))


def give(**found):
    answers[id(player)] = found


def enemy_hit(raw=200):
    """敵の手。主人公への一撃（防具の値で来るので素点で照らす）。"""
    seen = {}

    def turn(self, key, side, action):
        calc(lambda s, a: ({"試験太郎": raw},), self, action)
        seen["hit"] = instant(lambda attack, defense: attack, raw, 0)
    handle(turn, manager, "ゴブリン1", "敵側", {})
    return seen["hit"]


def strike(hits=1, raw=400, defense=100):
    """主人公の手。戻りは敵が受けるダメージの並び。"""
    got = []

    def turn(self, key, side, action):
        for _ in range(hits):
            dealt = instant(lambda attack, d: attack - d, raw, npc_defense(lambda s: defense, foe))
            foe.current_hp -= dealt
            got.append(dealt)
    handle(turn, manager, "試験太郎", "味方陣営", {})
    return got


print("表記・上限")
check("名前", battle_effects.LABELS["ja"]["fragile"] == "脆さ" and battle_effects.LABELS["ja"]["falter"] == "隙"
      and battle_effects.LABELS["ja"]["unmend"] == "回復阻害" and battle_effects.LABELS["ja"]["backlash"] == "反動"
      and battle_effects.LABELS["ja"]["mend"] == "回復促進")
check("値の表記", battle_effects.text_of("fragile", 10, None, "ja") == "受けるダメージ +10%"
      and battle_effects.text_of("falter", 5, None, "ja") == "攻撃が空を切る 5%"
      and battle_effects.text_of("unmend", 30, None, "ja") == "受ける回復 -30%"
      and battle_effects.text_of("backlash", 10, None, "ja") == "戦闘の後 最大体力の 10% を失う")
check("英語の名前はローダの表から引いた値", battle_effects.LABELS["en"]["critical"] == "Critical"
      and battle_effects.LABELS["en"]["desperate"] == "Last Stand"
      and battle_effects.TARGET_LABELS["en"]["boss"] == "boss fights" and battle_effects.ON_HIT["en"] == "on hit ")
check("英語の値の表記", battle_effects.text_of("desperate", 20, None, "en") == "-20% damage taken (at 30% HP or less)"
      and battle_effects.text_of("slayer", 30, "boss", "en") == "boss fights +30%"
      and battle_effects.text_of("venom", 30, None, "en") == "on hit 30%"
      and battle_effects.text_of("curse", 10, None, "en") == "+10%, costs 3% HP per attack")
check("ja と en 以外の lang は今までどおり日本語", battle_effects.text_of("evade", 5, None, "zh-Hant") == "一撃をかわす 5%")
from instantale_modloader import i18n as _i18n  # noqa: E402

check("今の言語で引く口（日本語）", battle_effects.label_text("evade") == "軽業"
      and battle_effects.value_text("evade", 5) == "一撃をかわす 5%" and battle_effects.label_text("odd") == "odd")
with _i18n.override("zh-Hant"):
    check("今の言語で引く口（表に無い言語は英語）", battle_effects.label_text("evade") == "Nimble"
          and battle_effects.value_text("slayer", 30, "boss") == "boss fights +30%")
for lang, want in (("ja", "ja"), ("en", "en"), ("zh-Hant", "en"), ("ru", "en")):
    with _i18n.override(lang):
        check("状態異常の名前は世界の言語で書く（{} → {}）".format(lang, want),
              battle_effects._status_name("venom") == battle_effects.STATUS_NAMES[want]["venom"])
with _i18n.override("zh-Hant"):
    check("v1.23.0 の名前 language は前のまま（en 以外は ja）", battle_effects.language() == ui.language())
check("代償の種類", set(battle_effects.COST_KINDS) == {"fragile", "falter", "unmend", "backlash"}
      and all(kind in battle_effects.KINDS for kind in battle_effects.COST_KINDS))
check("隙・反動は 50、回復阻害は 90 で止まる",
      battle_effects.merge([{"falter": 40, "backlash": 30, "unmend": 60}, {"falter": 40, "backlash": 30, "unmend": 60}])
      == {"falter": 50, "backlash": 50, "unmend": 90})
check("回復の増減", battle_effects.heal_rate({"mend": 30, "unmend": 50}) == -20
      and battle_effects.healed(100, -20) == 80 and battle_effects.healed(100, -100) == 0
      and battle_effects.healed(0, 30) == 0)

print("脆さ")
give(fragile=20)
check("受けるダメージ +20%（200 → 240）", enemy_hit() == 240)
give(fragile=20, reduce=15)
check("軽減の後に上乗せ（200 × 0.85 × 1.2 = 204）", enemy_hit() == 204)
give()
check("効果が無ければ触らない", enemy_hit() == 200)

print("隙")
battle_effects.RNG = FixedRng(0.0)
said.clear()
foe.current_hp = 500
give(falter=10)
check("引けば、その手の敵への一撃がすべて 0", strike(hits=2) == [0, 0])
check("行は手に1回", sum("空を切った" in text for text in said) == 1, said)
check("敵の体力は減らない", foe.current_hp == 500, foe.current_hp)
battle_effects.RNG = FixedRng(0.99)
said.clear()
check("引かなければ普段どおり", strike() == [300] and not any("空を切った" in text for text in said))
from instantale_modloader import i18n  # noqa: E402

battle_effects.RNG = FixedRng(0.0)
for lang in ("en", "zh-Hant"):
    said.clear()
    with i18n.override(lang):
        strike()
    check("行は今の言語で出す（{}。表に無い言語は英語）".format(lang),
          any("試験太郎's attack goes wide" in text for text in said), said)
give(falter=10, critical=100)
said.clear()


def critical_turn(self, key, side, action):
    calc(lambda s, a: ({},), self, {"instant_damage": [{"target": "ゴブリン1", "power": "normal"}]})
    foe.current_hp -= instant(lambda attack, d: attack - d, 400, npc_defense(lambda s: 100, foe))


handle(critical_turn, manager, "試験太郎", "味方陣営", {})
check("空振りの手では会心の行も出ない", not any("会心" in text for text in said), said)
battle_effects.RNG = FixedRng(0.99)

print("回復")


def heal_by(amount):
    def game_resolve(self, *args):
        player.current_hp += amount
    return game_resolve


player.current_hp, player.max_hp = 100, 300
give(unmend=50)
said.clear()
handle(lambda s, k, side, a: resolve(heal_by(100), s), manager, "試験太郎", "味方陣営", {})
check("回復阻害: ゲームの回復 100 → 50", player.current_hp == 150, player.current_hp)
check("回復阻害: 行が出る", any("阻害され" in text and "50" in text for text in said), said)
give(mend=30)
player.current_hp = 100
handle(lambda s, k, side, a: resolve(heal_by(100), s), manager, "試験太郎", "味方陣営", {})
check("回復促進: 100 → 130", player.current_hp == 230, player.current_hp)
player.current_hp = 250
handle(lambda s, k, side, a: resolve(heal_by(40), s), manager, "試験太郎", "味方陣営", {})
check("回復促進: 最大体力で止まる", player.current_hp == 300, player.current_hp)
give(unmend=50)
player.current_hp = 100
handle(lambda s, k, side, a: resolve(heal_by(-30), s), manager, "ゴブリン1", "敵側", {})
check("減った手は触らない", player.current_hp == 70, player.current_hp)

give(unmend=50, lifesteal=50)
player.current_hp, foe.current_hp = 100, 500


def lifesteal_turn(self, key, side, action):
    def game_resolve(manager_self, *args):
        foe.current_hp -= instant(lambda attack, d: attack - d, 400, npc_defense(lambda s: 100, foe))
    resolve(game_resolve, self)


handle(lifesteal_turn, manager, "試験太郎", "味方陣営", {})
check("吸収も直し、二重には直さない（300 の 50% = 150 → 75）", player.current_hp == 175, player.current_hp)

give(unmend=50, regen=10)
player.current_hp = 100
reduce_status(lambda s, c: None, manager, player)
check("再生も直す（最大 300 の 10% = 30 → 15）", player.current_hp == 115, player.current_hp)

give()
player.status = {}
battle_effects._mark(player, "venom", 3)
player.current_hp = 200
import threading  # noqa: E402
sys._instantale_probe_dry_run_thread = threading.get_ident()
try:
    reduce_status(lambda s, c: None, manager, player)
finally:
    sys._instantale_probe_dry_run_thread = None
check("試し打ちの最中は毒刃で体力を削らない", player.current_hp == 200, player.current_hp)
reduce_status(lambda s, c: None, manager, player)
check("  → 試し打ちでなければ削る", player.current_hp < 200, player.current_hp)
player.status = {}

print("耐性: 手が始まる前に付く状態異常")
convert = ctx.hooks["__main__:BattlePhaseManager.convert_llm_output_to_instruction_dict"]
DOWN = {"status_name": "賢さ低下", "description": "受けるダメージが増加", "duration": 3}
UP = {"status_name": "耐久強化", "description": "受けるダメージが減少", "duration": 3}


def referee(actor, *names):
    """審判の戻りを平らにする所。319 と同じく、その中で主人公に状態異常を書く。"""
    def orig(self, actor, skill, response):
        for name in names:
            player.status[name] = dict(UP if name == "耐久強化" else DOWN)
            battle_effects.mark_boon(app, player, name, name == "耐久強化")
        return "flat"
    return convert(orig, manager, actor, "技", {})


def quiet_turn(key="ゴブリン1", side="敵側", body=lambda self: None):
    handle(lambda s, k, sd, a: resolve(body, s), manager, key, side, {})


saved_rng, battle_effects.RNG = battle_effects.RNG, FixedRng(0.5)
give(resist=60)
player.status = {"毒": {"duration": 2}}
said.clear()
check("戻りはそのまま", referee(foe, "賢さ低下") == "flat")
check("能力低下を防ぎ、前から在ったものは残す", set(player.status) == {"毒"}, player.status)
check("行は手が始まるまで出さない", not said, said)
quiet_turn()
check("その敵の手の行に出る", len(said) == 1 and "賢さ低下を防いだ" in said[0], said)
quiet_turn()
check("次の手には持ち越さない", len(said) == 1, said)

referee(foe, "耐久強化", "賢さ低下")
check("良い効果は外さない", set(player.status) == {"毒", "耐久強化"}, player.status)


def status_effect(name, *ticks, **more):
    return dict({"type": "text_status", "status_name": name, "target": [player.name],
                 "effects_per_turn": [{"type": tick, "power": "weak"} for tick in ticks]}, **more)


def reply_turn(response, skill="技", actor=foe, side="敵側", key="ゴブリン1"):
    """審判の返答が付ける状態異常を、ゲームと同じく `resolve_battle_effect` の中で書く1手。"""
    names = list(battle_effects.reply_statuses(actor, skill, response))
    convert(lambda s, a, k, r: "flat", manager, actor, skill, response)
    quiet_turn(key, side, lambda self: player.status.update({name: {"duration": 3} for name in names}))


player.status = {}
reply_turn({"additional_effects": [
    status_effect("清めの雨", "instant_heal"), status_effect("防御強化", "instant_damage"),
    status_effect("加護", "instant_heal", "instant_damage"), status_effect("守りの結界"),
    {"type": "remove_text_status", "status_name": "毒", "target": [player.name]}]})
check("審判の分は毎ターンの効果で決める。名前は見ず、決まらないものは防ぐ", set(player.status) == {"清めの雨"}, player.status)
check("良いものの名前を答える", battle_effects.boons(app, player) == {"清めの雨"}, battle_effects.boons(app, player))
reply_turn({"additional_effects": [status_effect("清めの雨", "instant_damage")]})
check("同じ名前が悪い効果で付き直せば、良い側から外す", battle_effects.boons(app, player) == set())
healing_skill = {"name": "祈り", "effects": [{"type": "instant_heal"}, {
    "type": "text_status", "status_name": "余韻", "effects_per_turn": [{"type": "instant_heal"}]}]}
use = {"skill_effects": [{"effect_id": 2, "targets": [player.name]}], "additional_effects": []}
for label, actor_skills, skill, response in (
        ("引数の名前", {"祈り": healing_skill}, "祈り", use), ("引数の辞書", {}, healing_skill, use),
        ("返答の skill", {"祈り": healing_skill}, None, dict(use, skill="祈り"))):
    player.status, player.skills = {}, actor_skills
    reply_turn(response, skill, player, "味方陣営", "試験太郎")
    check("スキルの効果も見る（{}）".format(label), battle_effects.boons(app, player) == {"余韻"}, player.status)
check("使っていない効果は数えない", battle_effects.reply_statuses(
    player, healing_skill, {"skill_effects": [{"effect_id": 1}, {"effect_id": 9}, {"effect_id": None}]}) == {})
player.status = {}
check("消えたものは答えない", battle_effects.boons(app, player) == set())
player.status = {"余韻": {}, "構え": {}}
battle_effects.mark_boon(app, player, "構え")
player.status = {"構え": {}}
battle_effects.mark_boon(app, player, "構え")
player.status = {"余韻": {}, "構え": {}}
player.status = {"加護": {}}
battle_effects.mark_boon(app, player, "加護")
def expire(_self, character):
    character.status = {}
reduce_status(expire, manager, player)
player.status = {"加護": {}}
check("期限で消えた後に別の経路で付いた同じ名前は、良い側にしない", battle_effects.boons(app, player) == set())
battle_effects.mark_boon(app, player, "加護")
player.status = {}
start_battle(lambda s: None, manager)
player.status = {"加護": {}}
check("戦闘の始まりにも落とす", battle_effects.boons(app, player) == set())
player.status = {"敏捷強化": {}, "余韻": {}}
battle_effects.mark_boon(app, player, "敏捷強化")
reply_turn({"additional_effects": [status_effect("余韻", "instant_heal")]})
check("審判の回復と MOD の強化が並ぶ", battle_effects.boons(app, player) == {"敏捷強化", "余韻"})
reply_turn({"additional_effects": [status_effect("敏捷強化"), status_effect("余韻")]})
check("効果の無い付け直しは、MOD の強化は残し、審判の回復は外す", battle_effects.boons(app, player) == {"敏捷強化"},
      battle_effects.boons(app, player))
reply_turn({"additional_effects": [status_effect("敏捷強化", "instant_damage")]})
check("ダメージが付けば MOD の強化でも外す", battle_effects.boons(app, player) == set())
import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location("instantale_modloader._fresh_effects", battle_effects.__file__)
fresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fresh)
fresh._open_action(app, "ゴブリン1", "敵側")
check("install の前に手を開いても止まらない", fresh._resolve_battle_effect(lambda s: "done", manager) == "done")
player.status = {"構え": {}}
battle_effects.mark_boon(app, player, "構え")
player.status = {"余韻": {}, "構え": {}}
check("消えた分の控えは残さない", battle_effects.boons(app, player) == {"構え"}, battle_effects.boons(app, player))
check("読めない返答でも止まらない", battle_effects.reply_statuses(None, None, None) == {})

player.status = {}
referee(player, "賢さ低下")
check("味方の手で付いたものは外さない", set(player.status) == {"賢さ低下"}, player.status)

battle_effects.RNG = FixedRng(0.7)
player.status = {}
referee(foe, "賢さ低下")
battle_effects.RNG = FixedRng(0.0)
quiet_turn()
check("外れたら、手の中でもう一度は引かない", set(player.status) == {"賢さ低下"}, player.status)

said.clear()
player.status = {}
referee(foe, "賢さ低下")
start_battle(lambda s: None, manager)
quiet_turn()
check("戦闘が変われば控えた行は捨てる", not said, said)
referee(foe, "賢さ低下")
quiet_turn("試験太郎", "味方陣営")
check("別の者の手には出さない", not said, said)

sys._instantale_probe_dry_run_thread = __import__("threading").get_ident()
player.status = {}
referee(foe, "賢さ低下")
del sys._instantale_probe_dry_run_thread
check("試し打ちの間は触らない", set(player.status) == {"賢さ低下"}, player.status)
give()
player.status = {}
referee(foe, "賢さ低下")
check("耐性が無ければ付く", set(player.status) == {"賢さ低下"}, player.status)
player.status = {}
battle_effects.RNG = saved_rng

print("同じ名前の敵の呼び分け")
twin = types.SimpleNamespace(name="ゴブリン", current_hp=500, max_hp=500, status={}, experience_level=5)
app.current_enemy_dict = {"ゴブリン": foe, "ゴブリン2": twin, "別の鍵": types.SimpleNamespace(name="狼")}
check("2体目は連番付きで呼ぶ", battle_effects._shown_name(twin) == "ゴブリン2"
      and battle_effects._shown_name(foe) == "ゴブリン", battle_effects._shown_name(twin))
check("鍵が名前で始まらなければ名前のまま",
      battle_effects._shown_name(app.current_enemy_dict["別の鍵"]) == "狼"
      and battle_effects._shown_name(player) == "試験太郎")
battle_effects._mark(twin, "venom", 3)
reduce_status(lambda s, c: None, manager, twin)
lost = 500 - twin.current_hp
check("毒刃の出どころは連番付きの名前で控える（308 が同じ名前で引く）",
      lost > 0 and ui.take_damage_notes("ゴブリン", lost) is None
      and ui.take_damage_notes("ゴブリン2", lost), (lost, ui._damage_notes))
app.current_enemy_dict = {"ゴブリン1": foe}

print("反動")
check("戦闘の終わりを包む", battle_end is not None)
give(backlash=10)
player.current_hp = 200
said.clear()
start_battle(lambda s: None, manager)
battle_end(lambda s: None, manager)
check("終わっていなければ払わない", player.current_hp == 200, player.current_hp)
battle_end(lambda s: True, manager)
check("終わりで最大体力の 10% を失う（200 → 170）", player.current_hp == 170, player.current_hp)
check("行が出る", any("反動" in text and "30" in text for text in said), said)
battle_end(lambda s: True, manager)
check("同じ戦闘では1回だけ", player.current_hp == 170, player.current_hp)
strike()
battle_end(lambda s: True, manager)
check("次の戦闘の手が来れば、また払う", player.current_hp == 140, player.current_hp)
app.party, app.escaped_member_in_battle = {}, {"player": player}
start_battle(lambda s: None, manager)
battle_end(lambda s: True, manager)
check("逃げて預かりに入った主人公も払う", player.current_hp == 110, player.current_hp)
app.party, app.escaped_member_in_battle = {"player": player}, {}
player.current_hp = 5
start_battle(lambda s: None, manager)
battle_end(lambda s: True, manager)
check("体力 1 で止まる", player.current_hp == 1, player.current_hp)
give()
player.current_hp = 200
start_battle(lambda s: None, manager)
battle_end(lambda s: True, manager)
check("効果が無ければ触らない", player.current_hp == 200, player.current_hp)

check("握り潰した例外が無い", not errors, errors[:2])
print()
if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("all checks passed")
