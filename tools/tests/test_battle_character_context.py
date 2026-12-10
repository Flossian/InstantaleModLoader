# -*- coding: utf-8 -*-
"""401_battle_character_context.py をゲーム抜きで通す。

    python tools/tests/test_battle_character_context.py

偽の app / World / Character / send_request を差し込み、次を確認する。

  門     … `in_battle` が立っている時だけ、referee の名前の推論にだけ足す
  追記   … 最後の user message の末尾へ足し、呼び出し元の list / dict は壊さない
  上限   … 1項目ずつの上限と、同行者全員ぶんの合計上限が効く
  控え   … runtime に無い項目だけ `World.generate_character` の保存辞書から補う
  手番   … 仲間の手番（`referee_npc`）だけ、手番の人物の決まりを塊の末尾に足す
  英語   … 英語の送り口・審判にも当たり、見出しと地の文は英語の文

ゲームが起動していなくても走るので、mod を編集したらまずこれを通すこと。
"""
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml            # noqa: E402


def find_mod(suffix):
    """mod は **番号を除いた名前** で探す（番号は振り直されることがある）。"""
    matches = sorted(name for name in os.listdir(MODS_DIR)
                     if name.endswith(suffix)
                     and os.path.isfile(os.path.join(MODS_DIR, name, "mod.json")))
    if not matches:
        raise SystemExit("cannot find *{} in {}".format(suffix, MODS_DIR))
    if len(matches) > 1:
        raise SystemExit("ambiguous: {} in {}".format(matches, MODS_DIR))
    folder = os.path.join(MODS_DIR, matches[0])
    with io.open(os.path.join(folder, "mod.json"), encoding="utf-8") as fh:
        entry = json.load(fh)["entry"]
    return os.path.join(folder, entry)


MOD_PATH = find_mod("_battle_character_context")

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


# ---------------------------------------------------------------- 偽ゲーム
# ここで定義したクラスは __main__ の属性になる。
# `ui.find_app()` は `__main__` の中から InstantaleApp のインスタンスを探すので、
# これで本番と同じ引き方になる。
class Character(object):
    def __init__(self, character_id, name, **fields):
        self.id = character_id
        self.name = name
        self.current_hp = 40
        self.max_hp = 40
        self.equipments = {}
        self.inventory = {}
        for key, value in fields.items():
            setattr(self, key, value)


class World(object):
    def __init__(self, characters):
        self.characters = characters


class InstantaleApp(object):
    def __init__(self, characters, party):
        self.world = World(characters)
        self.party = party
        self.in_battle = False
        self.in_boss_battle = False
        self.in_colosseum_battle = False


class Ctx(object):
    """ローダの `ctx` の代わり。`wrap` は対象ごとに関数を控えるだけ。"""

    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.state_dir = os.path.join(out_dir, "state")
        self.hooks = {}
        self.errors = []
        self.notes = []
        # 窓口に名乗る持ち主の名前（本物は apply() の間だけフォルダ名）。
        self.mod_name = os.path.basename(os.path.dirname(MOD_PATH))

    def out_path(self, *parts):
        path = os.path.join(self.out_dir, *parts)
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        return path

    _mod = None

    def logger(self, name, **kw):
        # 本物の logger をそのまま借りる（検査だけ別のログ処理を通らないように）。
        real = ml.ModContext.logger(self, name, **kw)

        def write(message):
            self.notes.append(str(message))
            return real(message)
        return write

    def log(self, message, level="INFO"):
        pass

    def log_exc(self, message):
        self.errors.append(message)

    def resolve(self, target):
        # 見張りに回さず、その場で当てさせる。
        return (None, None, object())

    def wrap(self, target, required=True, safe=False, alias_scan=True):
        def decorate(fn):
            self.hooks[target] = fn
            return fn
        return decorate


def load_mod():
    spec = importlib.util.spec_from_file_location("battle_character_context_under_test",
                                                  MOD_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MOD = load_mod()

from instantale_modloader import llm, loads  # noqa: E402

SEND_TARGET = "scripts.llm.llm_manager_battle:send_request"
NO_STRUCTURE_TARGET = "scripts.llm.llm_manager_battle:send_request_with_no_structure"
GENERATE = "__main__:World.generate_character"
# タイトルへ戻るのはローダの窓口 `loads` の TITLE が包む。
RETURN_TO_TITLE = loads.TARGETS[loads.TITLE]

APP = None   # __main__ の属性として ui.find_app() に見つけてもらう


def build(app):
    """mod を当て、包まれた send_request を返す。"""
    global APP
    APP = app
    out_dir = tempfile.mkdtemp(prefix="battle_context_test_")
    ctx = Ctx(out_dir)
    # 送り口とタイトルへ戻るのはローダの窓口が包む。偽の ctx は世代を持たないので、
    # 包みの印と登録を忘れさせないと、この ctx に包みが渡らない。
    llm.reset_requests()
    loads.reset()
    MOD.apply(ctx)

    sent = {}

    def original(manager_name, message, *args, **kwargs):
        sent["manager_name"] = manager_name
        sent["message"] = message
        return "ok"

    hook = ctx.hooks[SEND_TARGET]

    def send(manager_name, message, *args, **kwargs):
        return hook(original, manager_name, message, *args, **kwargs)

    return ctx, send, sent, out_dir


def user_message(text="今の一手を裁いてください。"):
    return [{"role": "system", "content": "あなたは戦闘の審判です。"},
            {"role": "user", "content": text}]


def appended_block(sent):
    for item in sent["message"]:
        content = item.get("content", "")
        if MOD.MARKER in content:
            return content[content.index(MOD.MARKER):]
    return ""


def party_of(count, **fields):
    characters = {"player": Character("player", "主人公")}
    party = ["player"]
    for n in range(count):
        cid = str(80 + n)
        characters[cid] = Character(cid, "同行者{}".format(n), **fields)
        party.append(cid)
    return InstantaleApp(characters, party)


# ---------------------------------------------------------------- 門
print("戦闘中だけ足す")
app = party_of(1, profile="剣士。")
ctx, send, sent, out_dir = build(app)

message = user_message()
send("referee_player_attack_new_new", message)
check("戦闘中でなければ足さない", MOD.MARKER not in appended_block(sent),
      sent["message"])

app.in_battle = True
send("conversation_starter", message)
check("referee 以外の推論には触らない", appended_block(sent) == "", sent["message"])

send("referee_player_attack_new_new", message)
check("戦闘中の referee には足す", MOD.MARKER in appended_block(sent))
check("元の list を書き換えない", message[1]["content"] == "今の一手を裁いてください。",
      message[1]["content"])
check("最後の user の末尾へ足す",
      sent["message"][1]["content"].startswith("今の一手を裁いてください。"),
      sent["message"][1]["content"][:60])

sent["message"] = None
send("referee_player_attack_new_new", sent["message"] or user_message())
already = [{"role": "user", "content": "本文" + MOD.MARKER + "既に在る"}]
send("referee_player_attack_new_new", already)
check("印が既に在れば二重に足さない",
      sent["message"] is already, sent["message"])

shutil.rmtree(out_dir, ignore_errors=True)


# ---------------------------------------------------------------- 上限
print("上限")
long_text = "あ" * 5000
app = party_of(3, profile=long_text, personality=long_text, speech_style=long_text,
               job=long_text, tactics=long_text, traits=long_text, status=long_text)
app.in_battle = True
ctx, send, sent, out_dir = build(app)
send("referee_player_attack_new_new", user_message())
block = appended_block(sent)

profile_line = [l for l in block.split("\n") if l.startswith("  profile: ")]
check("profile は1項目の上限で切れる",
      profile_line and len(profile_line[0]) <= len("  profile: ") + 800 + 1,
      profile_line[:1])
check("同行者ぶんの合計は上限の中に収まる",
      len(block) <= MOD.BLOCK_TOTAL_CHARS + 400, len(block))
check("溢れても3人ぶんの見出しは残る",
      block.count("- party_member: ") == 3, block.count("- party_member: "))
check("足した文字数をログに残す",
      any("appended 3 character(s)," in note for note in ctx.notes),
      [n for n in ctx.notes if "appended" in n][:2])
shutil.rmtree(out_dir, ignore_errors=True)


# ---------------------------------------------------------------- 装備と控え
print("装備と保存辞書の控え")
app = party_of(1)
npc = app.world.characters["80"]
npc.equipments = {"weapon": "item_0"}
npc.inventory = {"item_0": {"name": "鉄の剣", "description": "よく研がれている。",
                            "attributes": {"attack": 12}}}
app.in_battle = True
ctx, send, sent, out_dir = build(app)
send("referee_player_attack_new_new", user_message())
block = appended_block(sent)
check("weapon は 名前(説明) の形で載る", "  weapon: 鉄の剣(よく研がれている。)" in block, block)
check("attributes は別の行に分ける", "  weapon_attributes: " in block, block)

# runtime に speech_style が無い NPC は、ロード時の保存辞書から補う。
bare = party_of(1)
bare.in_battle = True
ctx2, send2, sent2, out_dir2 = build(bare)
ctx2.hooks[GENERATE](lambda self, cid, cv: None, object(), "80",
                     {"speech_style": "ぶっきらぼうに話す。"})
send2("referee_player_attack_new_new", user_message())
check("runtime に無い項目は保存辞書から補う",
      "  speech_style: ぶっきらぼうに話す。" in appended_block(sent2),
      appended_block(sent2))

ctx2.hooks[RETURN_TO_TITLE](lambda self: None, object())
send2("referee_player_attack_new_new", user_message())
check("タイトルへ戻ると控えを捨てる",
      "  speech_style: " not in appended_block(sent2), appended_block(sent2))
shutil.rmtree(out_dir, ignore_errors=True)
shutil.rmtree(out_dir2, ignore_errors=True)


# ---------------------------------------------------------------- 装備欄（ローダの窓口 equipment.gear）
# 装備欄の MOD（333_）が答えれば、weapon / wearable の代わりに部位ごとに書く。主人公も装備の行だけ載せる
print("装備欄の全部位")
from instantale_modloader import equipment  # noqa: E402
app = party_of(1)
app.player = app.world.characters["player"]
app.in_battle = True
npc = app.world.characters["80"]
npc.equipments = {"weapon": "item_212"}                       # 装備欄の品は持ち物の辞書に居ない
worn = {
    "80": [("right_hand", {"name": "星詠みの魔導杖", "description": "星が宿る。", "attributes": {"attack": 323}}),
           ("accessory1", {"name": "古びた真鍮の指輪", "description": "くすんでいる。"})],
    "player": [("head", {"name": "革の兜"}), ("right_hand", {"name": "鋼の剣", "description": "重い。"})],
}
equipment.declare(equipment.GEAR, lambda a, holder: worn.get(str(holder.id)), owner="test_slots")
ctx, send, sent, out_dir = build(app)
send("referee_npc", user_message())
block = appended_block(sent)
check("仲間は部位ごとに 名前(説明) で載る", "  right_hand: 星詠みの魔導杖(星が宿る。)" in block, block)
check("部位の属性は本文の直後の行", "  right_hand_attributes: " in block, block)
check("2 つ目の部位も載る", "  accessory1: 古びた真鍮の指輪(くすんでいる。)" in block, block)
check("id だけの weapon 行を出さない", "item_id=" not in block and "  weapon:" not in block, block)
mine = block[block.index("- player:"):block.index("- party_member:")] if "- player:" in block else ""
check("主人公の枠が載る", "- player: 主人公" in mine and "  head: 革の兜" in mine, block)
check("主人公の枠は装備だけ（HP・人物は本体が渡す）", "HP:" not in mine, mine)
check("人数には主人公の枠を数えない", any("appended 1 character(s)" in n for n in ctx.notes), ctx.notes[-2:])

worn.pop("player")                                             # 主人公が装備欄を使っていない
send("referee_npc", user_message())
check("主人公の枠は答えがあるときだけ", "- player:" not in appended_block(sent), appended_block(sent))

worn["player"] = [("head", {"name": "革の兜"})]
solo = party_of(0)
solo.player = solo.world.characters["player"]
solo.in_battle = True
ctx3, send3, sent3, out_dir3 = build(solo)
send3("referee_player_attack_new_new", user_message())
check("仲間が居なくても主人公の枠は載る",
      "- player: 主人公" in appended_block(sent3) and "パーティーメンバーなし" in appended_block(sent3),
      appended_block(sent3))

equipment.forget("test_slots")                                    # 装備欄の MOD が居ない
npc.inventory = {"item_212": {"name": "星詠みの魔導杖", "description": "星が宿る。"}}
ctx4, send, sent, out_dir4 = build(app)                           # 偽ゲームを app へ戻す（build(solo) で切り替わった）
send("referee_npc", user_message())
check("窓口が None なら weapon / wearable の読み方のまま",
      "  weapon: 星詠みの魔導杖(星が宿る。)" in appended_block(sent) and "- player:" not in appended_block(sent),
      appended_block(sent))
check("例外を残さない", ctx.errors == [] and ctx3.errors == [] and ctx4.errors == [],
      ctx.errors + ctx3.errors + ctx4.errors)
for folder in (out_dir, out_dir3, out_dir4):
    shutil.rmtree(folder, ignore_errors=True)


# ---------------------------------------------------------------- 仲間の手番の行動者
# referee_npc(player, combat_log, actor_name, actor, side, party, current_enemy_dict) の中で送り口が呼ばれる
print("仲間の手番の行動者")
NPC_TURN = "scripts.llm.llm_manager_battle:referee_npc"
app = party_of(1, profile="短剣使い。")
app.player = app.world.characters["player"]
app.in_battle = True
ally = app.world.characters["80"]
wolf = Character(None, "狼")
ctx, send, sent, out_dir = build(app)
referee = ctx.hooks.get(NPC_TURN)
check("referee_npc を包む", referee is not None, sorted(ctx.hooks))


def turn(actor_name, actor, manager="referee_npc"):
    def orig(player, combat_log, actor_name, actor, side, party, enemies):
        send(manager, user_message())
        return {"narration": "…"}
    return referee(orig, app.player, "戦闘開始！", actor_name, actor, "味方陣営", app.party, {"狼1": wolf})


turn("同行者0", ally)
block = appended_block(sent)
rule = MOD.TURN_RULE.format(actor="同行者0", player="主人公")
check("仲間の手番は決まりを足す", rule in block, block[-200:])
check("決まりは塊の末尾", block.endswith(rule), block[-120:])
check("ログに手番の人物を残す", any("turn of 同行者0" in n for n in ctx.notes), ctx.notes[-1:])

turn("主人公", app.player)
check("主人公の手には足さない", "【この手番の行動者】" not in appended_block(sent), appended_block(sent)[-120:])
turn("狼1", wolf)
check("敵の手には足さない", "【この手番の行動者】" not in appended_block(sent), appended_block(sent)[-120:])
turn("同行者0", ally, manager="referee_npc_rewrite")
check("referee_npc の外の審判には足さない", "【この手番の行動者】" not in appended_block(sent),
      appended_block(sent)[-120:])
send("referee_npc", user_message())
check("審判が終われば控えを残さない", "【この手番の行動者】" not in appended_block(sent),
      appended_block(sent)[-120:])
check("例外を残さない（手番）", ctx.errors == [], ctx.errors)
shutil.rmtree(out_dir, ignore_errors=True)


# ---------------------------------------------------------------- 他の戦闘フラグ
print("in_battle が落ちている間の他の戦闘フラグ")
app = party_of(1, profile="剣士。")
app.in_battle = False
app.in_boss_battle = True
ctx, send, sent, out_dir = build(app)
send("referee_player_attack_new_new", user_message())
check("in_battle が落ちていれば足さない", MOD.MARKER not in appended_block(sent), sent["message"])
check("構造化なしの送り口にも仕掛ける",
      NO_STRUCTURE_TARGET in ctx.hooks, sorted(ctx.hooks))
shutil.rmtree(out_dir, ignore_errors=True)


# ---------------------------------------------------------------- 英語の世界
# 英語表示ではゲームが scripts.llm.english の送り口と審判を使う（GAME.md §2.12.3）。
# 窓口 `on_request` は言語別の送り口にも立ち、`req.lang` が "en" になる
print("英語の世界")
import re  # noqa: E402
import types  # noqa: E402

# 英語の見出し・地の文（lang/en.json の文）
EN_MARKER = "【Party Member Combat Information】"
EN_MEMBERS_INTRO = "For party members, refer to the following character and equipment information first.\n"
EN_NO_MEMBERS = "No party members"
EN_TURN_RULE = ("【Actor This Turn】\n"
                "Only '{actor}' acts this turn. Write the narration about the action of '{actor}', with '{actor}' "
                "as the subject. Do not describe attacks or actions by the player ({player}) or other members "
                "(at most, mention that they are present).")

EN_SEND = "scripts.llm.english.llm_manager_battle:send_request"
EN_NPC_TURN = "scripts.llm.english.llm_manager_battle:referee_npc"
saved_en = sys.modules.get("scripts.llm.english.llm_manager_battle")
fake_en = types.ModuleType("scripts.llm.english.llm_manager_battle")
fake_en.referee_npc = lambda *a, **k: None
sys.modules["scripts.llm.english.llm_manager_battle"] = fake_en
try:
    app = party_of(1, profile="A wandering duelist.")
    app.player = app.world.characters["player"]
    app.in_battle = True
    ally = app.world.characters["80"]
    ctx, send, sent, out_dir = build(app)
    en_sent = {}

    def en_original(manager_name, message, *args, **kwargs):
        en_sent["message"] = message
        return "ok"

    def send_en(manager_name, message):
        return ctx.hooks[EN_SEND](en_original, manager_name, message)

    check("英語の送り口にも窓口が立つ", EN_SEND in ctx.hooks, sorted(ctx.hooks))
    check("referee_npc の包みは英語のモジュールにも当たる", EN_NPC_TURN in ctx.hooks, sorted(ctx.hooks))
    english_user = [{"role": "system", "content": "【Premise】You are responsible for managing damage calculation."},
                    {"role": "user", "content": "【Combat Log So Far】\nBattle start!"}]
    send_en("referee_player_attack_new_new", english_user)
    content = en_sent["message"][1]["content"]
    added = content[len("【Combat Log So Far】\nBattle start!"):]
    check("英語の送信には英語の見出しと前置き", added.startswith("\n\n" + EN_MARKER + "\n")
          and EN_MEMBERS_INTRO in added and MOD.MARKER not in added, added[:200])
    check("英語の塊に日本語の地の文が入らない（名前と値は元のまま）",
          not re.search("[ぁ-んァ-ン一-龥]", added.replace("同行者0", "")), added)
    send_en("referee_player_attack_new_new", [{"role": "user", "content": "x" + EN_MARKER}])
    check("英語の見出しが既に在れば二重に足さない", en_sent["message"][0]["content"] == "x" + EN_MARKER,
          en_sent["message"])

    def en_turn(actor_name, actor):
        def orig(player, combat_log, actor_name, actor, side, party, enemies):
            send_en("referee_npc", english_user)
            return {"narration": "..."}
        return ctx.hooks[EN_NPC_TURN](orig, app.player, "Battle start!", actor_name, actor, "味方陣営",
                                      app.party, {"Gravehound1": Character(None, "Gravehound")})

    en_turn("同行者0", ally)
    block = en_sent["message"][1]["content"]
    check("英語の仲間の手番は英語の決まりを塊の末尾に足す",
          block.endswith(EN_TURN_RULE.format(actor="同行者0", player="主人公"))
          and "【この手番の行動者】" not in block, block[-300:])

    solo = party_of(0)
    solo.player = solo.world.characters["player"]
    solo.in_battle = True
    ctx2, send2, sent2, out_dir2 = build(solo)
    ctx2.hooks[EN_SEND](en_original, "referee_npc", english_user)
    check("英語の送信で仲間が居なければ英語の1行", en_sent["message"][1]["content"].endswith(
        EN_MARKER + "\n" + EN_NO_MEMBERS), en_sent["message"][1]["content"][-120:])
    send2("referee_npc", user_message())
    check("日本語の送信は今までどおり日本語の塊",
          appended_block(sent2) == MOD.MARKER + "\nパーティーメンバーなし", appended_block(sent2))
    check("例外を残さない（英語）", ctx.errors == [] and ctx2.errors == [], ctx.errors + ctx2.errors)
    shutil.rmtree(out_dir, ignore_errors=True)
    shutil.rmtree(out_dir2, ignore_errors=True)

    # 英語の送信は日本語の字数の 2.5 倍まで載せる（英語の値が無く、日本語の字数で欠けていた）。
    # 表に無い言語は英語の倍率（TECH.md §5.17。前の版は日本語の値だった）。
    check("字数: 日本語は今の値、英語と表に無い言語は 2.5 倍",
          MOD.chars_for(800, "ja") == 800 and MOD.chars_for(800, "en") == 2000
          and MOD.chars_for(6000, "en") == 15000 and MOD.chars_for(800, "zh-Hant") == 2000)
    long_en = "word " * 1000
    big = party_of(3, profile=long_en, personality=long_en, speech_style=long_en,
                   job=long_en, tactics=long_en, traits=long_en, status=long_en)
    big.player = big.world.characters["player"]
    big.in_battle = True
    big_npc = big.world.characters["80"]
    big_npc.equipments = {"weapon": "item_0"}
    big_npc.inventory = {"item_0": {"name": "N" * 500, "description": "d" * 1500}}
    ctx3, send3, sent3, out_dir3 = build(big)
    ctx3.hooks[EN_SEND](en_original, "referee_player_attack_new_new", english_user)
    en_block = en_sent["message"][1]["content"]
    en_profile = [l for l in en_block.split("\n") if l.startswith("  profile: ")]
    check("英語: profile は 2.5 倍の上限まで載る",
          en_profile and len("  profile: ") + 800 + 1 < len(en_profile[0]) <= len("  profile: ") + 2000 + 1,
          [len(l) for l in en_profile])
    check("英語: 装備の名前と説明も 2.5 倍の上限で切る",
          "  weapon: " + "N" * 300 + "…(" + "d" * 1000 + "…)" in en_block, en_block[:400])
    check("英語: 同行者ぶんの合計は 2.5 倍の上限の中に収まる",
          MOD.BLOCK_TOTAL_CHARS < len(en_block) <= MOD.BLOCK_TOTAL_CHARS * 2.5 + 400 + len(english_user[1]["content"]),
          len(en_block))
    send3("referee_player_attack_new_new", user_message())
    ja_block = appended_block(sent3)
    ja_profile = [l for l in ja_block.split("\n") if l.startswith("  profile: ")]
    check("同じ仲間でも日本語の送信は今の上限で切る",
          ja_profile and len(ja_profile[0]) <= len("  profile: ") + 800 + 1
          and "  weapon: " + "N" * 120 + "…(" + "d" * 400 + "…)" in ja_block, ja_block[:400])
    check("例外を残さない（英語の上限）", ctx3.errors == [], ctx3.errors)
    shutil.rmtree(out_dir3, ignore_errors=True)
finally:
    if saved_en is None:
        sys.modules.pop("scripts.llm.english.llm_manager_battle", None)
    else:
        sys.modules["scripts.llm.english.llm_manager_battle"] = saved_en


print()
if failures:
    print("FAILED: {}".format(", ".join(failures)))
    sys.exit(1)
print("all ok")
