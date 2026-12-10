# -*- coding: utf-8 -*-
"""主人公の通常攻撃の審判の頼みに、複数の MOD が書き足す並びをゲーム抜きで通す。

    python tools/tests/test_referee_note_order.py

334_colosseum_custom（窓口 `prompts`）・319_battle_tactics・346_player_trait_effects・353_unarmed_combat
（3本とも窓口 `prompts` の後の段 `late`）が、同じ審判の頼みの末尾に文を足す。
前の版の 319・346・353 は `llm.wrap_outgoing` で足しており、その層は窓口の書き換えの後に、
登録の新しい順（読み込み順の後の MOD が先）で走っていた。後の段も同じ順で走る（TECH.md §5.18）。

  並び   … 読み込み順（334 → 319 → 346 → 353）で `apply()` し、日本語の審判の頼みをローダの窓口の送り口の中身
           （`llm.send_through`）に偽の送信関数で通す。末尾は 334 の一文 → 353 の一言 → 346 の効果の一覧 →
           319 の回避の判定の順（前の版と同じ字）
  英語   … 英語の送り口の頼みでは、英語の目印で英語の文を同じ順に足す

334 は `apply()` が重いので、同じ形の窓口（late でない・最後の user の末尾に空行1つで足す）を置いて代わりにする。
"""
import importlib.util
import io
import json
import os
import shutil
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test", "referee_note_order"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml  # noqa: E402
from instantale_modloader import gates, i18n, llm, prompts, ui  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def find_mod(suffix):
    matches = sorted(name for name in os.listdir(MODS_DIR)
                     if name.endswith(suffix) and os.path.isfile(os.path.join(MODS_DIR, name, "mod.json")))
    if len(matches) != 1:
        raise SystemExit("cannot find one *{} in {}: {}".format(suffix, MODS_DIR, matches))
    folder = os.path.join(MODS_DIR, matches[0])
    with io.open(os.path.join(folder, "mod.json"), encoding="utf-8") as fh:
        entry = json.load(fh)["entry"]
    return folder, os.path.join(folder, entry)


def load(package, folder, entry, extra=()):
    """`folder` を包み `package` として読み、入口のモジュールを返す（`extra` は先に読む同じ包みのモジュール）。"""
    pkg = types.ModuleType(package)
    pkg.__path__ = [folder]
    sys.modules[package] = pkg
    for name in tuple(extra) + (os.path.splitext(os.path.basename(entry))[0],):
        full = "{}.{}".format(package, name)
        sys.modules.pop(full, None)
        spec = importlib.util.spec_from_file_location(full, os.path.join(folder, name + ".py"))
        module = importlib.util.module_from_spec(spec)
        sys.modules[full] = module
        spec.loader.exec_module(module)
    return module


class FakeCtx(object):
    """3本の `apply()` を通すだけの ctx。ログ・控えの書き方は本物を借りる。"""

    def __init__(self, folder):
        self.mod_dir = folder
        self._mod = os.path.basename(folder)
        self.mod_name = self._mod
        self.hooks = {}
        self.errors = []
        self.logs = []
        self.out_dir = OUT_DIR
        self.state_dir = os.path.join(OUT_DIR, "state")

    def out_path(self, *parts):
        path = os.path.join(self.out_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def state_path(self, *parts):
        path = os.path.join(self.state_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    read_json = ml.ModContext.read_json
    write_json = ml.ModContext.write_json

    def logger(self, name, **kw):
        return ml.ModContext.logger(self, name, **kw)

    def warner(self, tag):
        return ml.ModContext.warner(self, tag)

    def once(self, write, *args, **kw):
        return ml.ModContext.once(self, write, *args, **kw)

    def log(self, msg, level="INFO"):
        self.logs.append((level, msg))

    def log_exc(self, msg):
        self.errors.append(msg)

    def superseded(self):
        return False              # 検査の中で注入し直しは起きない（窓口の送り口の見張りが聞く）

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks.setdefault(target, func)
            return func
        return decorator


if os.path.isdir(OUT_DIR):
    shutil.rmtree(OUT_DIR)
os.makedirs(OUT_DIR)
sys.modules["scripts.languages"] = types.SimpleNamespace(language="ja")
gates.reset_all()
llm.reset_requests()
saved_ask, saved_find_app = llm.ask, ui.find_app
llm.ask = lambda *a, **k: None               # 346 の変換を LLM へ送らない

folder319, entry319 = find_mod("_battle_tactics")
folder346, entry346 = find_mod("_player_trait_effects")
folder353, entry353 = find_mod("_unarmed_combat")
mod319 = load("order319", folder319, entry319)
mod346 = load("order346", folder346, entry346, extra=("rules", "charamake"))
mod353 = load("order353", folder353, entry353, extra=("rules",))
rules346 = sys.modules["order346.rules"]

TRAIT = {"name": "坑夫の勘", "description": "地下で罠や崩落の気配を察知できる。", "severity": 3}
hero = types.SimpleNamespace(
    name="エリス", experience_level=20, attack_power=208, magic_power=150, equipments={}, inventory={},
    ability_scores={"dexterity": 12, "wisdom": 12}, status={}, max_hp=300, current_hp=300,
    traits=[dict(TRAIT)], profile="坑道で育った測量士。", current_area=None)
goblin = types.SimpleNamespace(name="ゴブリン", experience_level=20, max_hp=568, current_hp=568, status={},
                               ability_scores={"dexterity": 30, "wisdom": 13})
app = types.SimpleNamespace(player=hero, current_enemy_dict={"ゴブリン1": goblin}, in_battle=1,
                            in_colosseum_battle=True, world=types.SimpleNamespace(name="試験世界"),
                            world_dict={"world_data": {"name": "試験世界"}}, save_data_dict=None,
                            current_quest_data=None, in_boss_battle=None, add_text=lambda text: None)


class Rolls(object):
    def __init__(self, values):
        self.values = list(values)

    def random(self):
        return self.values.pop(0) if self.values else 0.99


try:
    ui.find_app = lambda: app
    # 読み込み順（runtime/mods/load_order.json）: 334 → 319 → 346 → 353
    COLOSSEUM_TEXT = "【闘技場の試合】（334 と同じ形の一文）"
    colosseum = prompts.window("334_colosseum_custom", FakeCtx(os.path.join(MODS_DIR, "334_colosseum_custom")),
                               lambda name: name.startswith("referee_"))

    @colosseum.edit
    def nonlethal(p):
        p.append(COLOSSEUM_TEXT, role="user", last=True, sep="\n\n", strip=False)

    mod319.ENEMY_EVASION = True               # 主人公の手を敵がかわす（既定は味方だけ）
    mod319.STEADY_BASIC_ATTACK = False        # 通常攻撃の行への一文（late でない窓口）は test_battle_tactics で見る
    contexts = [FakeCtx(folder) for folder in (folder319, folder346, folder353)]
    for module, ctx in zip((mod319, mod346, mod353), contexts):
        module.apply(ctx)
    ctx319, ctx346, ctx353 = contexts
    owners = llm.request_owners()
    check("登録は読み込み順（334 の窓口、319・346・353 の後の段）",
          [owner for owner in owners if owner.endswith("@prompts:late:*")]
          == [mod319.OWNER + "@prompts:late:*", os.path.basename(folder346) + "@prompts:late:*",
              mod353.OWNER + "@prompts:late:*"]
          and owners.index("334_colosseum_custom@prompts:<lambda>") < owners.index(mod319.OWNER + "@prompts:late:*"),
          owners)

    # 346 の控え（変換の済んだ特質）をメモリに置く
    worlds = sys.modules["order346.player_trait_effects"].process_store(ctx346)["worlds"]
    fields = rules346.read_traits(hero.traits)
    record = {"name": TRAIT["name"], "severity": 3, "note": "",
              "effects": [{"kind": "ability", "stat": "wisdom", "amount": 2, "condition": "always"}]}
    with worlds.lock:
        worlds.load(worlds.playthrough(app))["traits"][rules346.fingerprint(fields[0])] = record

    referee = ctx319.hooks["scripts.llm.llm_manager_battle:referee_player_attack_new_new"]
    sent = {}

    def ask_referee(target, system, user):
        """319 の審判の包みを通し、中で審判の頼みを窓口の送り口に通す。送られた messages を返す。"""
        def game_referee(combat_log, actor, party, enemies):
            messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
            sent["messages"] = llm.send_through(
                target, False, lambda manager_name, message, structure=None: message,
                ("referee_player_attack_new_new", messages, None), {})
            return {}

        sent.clear()
        mod319._RNG = Rolls([0.1, 0.9])       # ゴブリンが完全にかわす
        referee(game_referee, "log", hero, {}, {"ゴブリン1": goblin})
        return sent.get("messages") or [{}]

    print("日本語")
    ja_user = ("【指示】今、プレイヤーであるエリスは通常攻撃を使った。\n"
               "- 特質: [{'name': '坑夫の勘', 'description': '地下で罠や崩落の気配を察知できる。'}]")
    got = ask_referee("scripts.llm.llm_manager_battle:send_request", "【前提】審判", ja_user)
    note353 = mod353.NOTE.format(name="エリス", stars=0)
    block346 = rules346.note_block([(TRAIT["name"], record)], "ja")
    hint319 = mod319.EVASION_HEADER + "\n- ゴブリン: この手番に受ける攻撃は" + mod319.EVASION_WORDS["evade"]
    expected = "\n\n".join([ja_user, COLOSSEUM_TEXT, note353, block346, hint319])
    check("日本語: 末尾は 334 → 353 → 346 → 319 の順（前の版の wrap_outgoing の層と同じ字）",
          got[-1].get("content") == expected, got[-1].get("content"))
    check("日本語: system は触らない", got[0].get("content") == "【前提】審判", got[0])

    print("英語")
    en_user = ("【Instructions】Right now, the player エリス has used the skill 'Normal Attack'.\n"
               "- traits: [{'name': '坑夫の勘', 'description': '地下で罠や崩落の気配を察知できる。'}]")
    with i18n.override("en"):
        got = ask_referee("scripts.llm.english.llm_manager_battle:send_request", "【Premise】referee", en_user)
        en_note353 = mod353.t(mod353.NOTE, _lang="en").format(name="エリス", stars=0)
        en_block346 = rules346.note_block([(TRAIT["name"], record)], "en")
        en_hint319 = (mod319.t(mod319.EVASION_HEADER, _lang="en") + "\n"
                      + mod319.evasion_hint("ゴブリン", (0.1, 0.9, 1.0, 0.0), "en"))
    content = got[-1].get("content") or ""
    check("英語: 英語の目印で英語の文を同じ順に足す",
          content == "\n\n".join([en_user, COLOSSEUM_TEXT, en_note353, en_block346, en_hint319])
          and "【素手】" not in content and rules346.NOTE_HEAD not in content, content)
    for ctx in contexts:
        check("{}: 握り潰した例外が無い".format(ctx._mod), not ctx.errors, ctx.errors[:2])
finally:
    llm.ask, ui.find_app = saved_ask, saved_find_app

print()
if failures:
    print("{} failure(s)".format(len(failures)))
    sys.exit(1)
print("all ok")
