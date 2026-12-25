# -*- coding: utf-8 -*-
"""327_inn_quality をゲーム抜きで通す。

    python tools/tests/test_inn_quality.py

偽ゲームは `test_vacation_custom.py` と同じ実測に合わせてある（宿泊1回＝活動1回、
宿代と日数は `VacationStartManager.execute` の中で1回）。

確認するもの:

  活動の数 … 簡易寝台は素のまま（活動の後に活動が並ばない）。
             高級個室は活動の後に活動がもう一度並び、3回目の後には並ばない。
             並ぶのはゲームの活動の cls / args の写し。連泊で残りが積み直る
  常連     … 宿泊のたびに記録が増え、好感度が等級ぶん上がり、累計 20 で止まる。
             `"player"` の欄が無い主には足さず記録だけ。金が足りない宿泊は数えない
  保存     … 記録はゲームの保存が通ったときに書く。保存の前にロードし直すと、
             好感度と一緒に記録も戻る（上限を使い切らない）。保存が投げたら書かない
  周回     … 記録は世界×主人公ごと。世界名だけの記録は見つけた時点の主人公へ移し、
             同じ世界で作り直した主人公には渡さない
  1行      … 宿の主との会話の頼み文（ローダの modnpc の関所）の相手の素性にだけ入る。
             本人には書かない。話している間の会話でない頼みには入らない
  社交     … 部屋を問わず 同行者 → 好感度の高い相手 → ランダム。設定 OFF なら触らない。
             ゲームは施設の主を選ぶ（実測）ので、LLM へ渡る `npc_list` と
             `VacationSocializeResolveManager` の `npc_id_list` を同じ1人に差し替える。
             場面の場所は、同行者なら泊まっている宿、ほかの相手ならその人の居る施設にそろえる。
             相手が同行者の場面の頼みだけ、選択肢の行を言い替えて同行者の1行を足す（締めの頼みと
             ほかの相手の場面は触らない。行が見つからない場面は WARN を1回）
"""
import copy
import importlib.util
import io
import json
import os
import shutil
import sys
import types

from modkit import BaseCtx, find_entry

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test",
                                        "inn_quality"))

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml                      # noqa: E402


failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


# ---------------------------------------------------------------- 偽ゲーム
GAME_PRICES = {"kennel": 0, "bunk": 10, "private_room": 100, "luxury_suite": 1000}
CHAT_TARGET = "llama_cpp_runtime_completion:LlamaCppClient.chat"
CONVERSATION_TARGET = "scripts.llm.llm_manager:conversation_facilitator"
OPENING_TARGET = "scripts.llm.llm_manager:conversation_starter"


def install_fake_llm_manager():
    """会話の関数を持つ `scripts.llm.llm_manager` を差し込む。

    ローダの `modnpc` の関所は、いま差し込まれている素の関数の署名で引数を名前に直す。
    モジュールが無いと素通りするので、先頭4引数の並び（GAME.md §2.25）だけ揃えて置く。
    """
    name = "scripts.llm.llm_manager"
    module = sys.modules.get(name) or types.ModuleType(name)

    # 引数の並びは実際の署名（out/recon/targets.txt）と同じにする（modnpc は名前で開いて渡す）
    def conversation_facilitator(messages, character_life_log, player, character_instance, worldview,
                                 world_story, area_residency, area_achievements, response_list,
                                 negotiate_response_list, response_prompt_instruction, retrieved_knowledge,
                                 job_knowledge="", reply_only=False):
        return "返答"

    def conversation_starter(messages, character_life_log, player, character_instance, *args, **kwargs):
        return "第一声"
    module.conversation_facilitator = conversation_facilitator
    module.conversation_starter = conversation_starter
    sys.modules[name] = module


install_fake_llm_manager()


class PhaseSpec:
    def __init__(self, cls_name, args):
        self.cls_name = cls_name
        self.args = list(args)

    def to_dict(self):
        return {"cls_name": self.cls_name, "args": list(self.args)}


class Facility:
    def __init__(self, fid, owner, characters=(), name=""):
        self.id = fid
        self.name = name
        self.owner = owner
        self.facility_type = "inn"
        self.characters = list(characters)


class Node:
    def __init__(self, facilities):
        self.facilities = {f.id: f for f in facilities}


class Area:
    def __init__(self, nodes):
        self.id = "1"
        self.nodes = {str(i): n for i, n in enumerate(nodes)}


class Character:
    def __init__(self, name, relationship, location=None):
        self.name = name
        self.relationship = relationship
        self.location = location


class Player:
    def __init__(self, location, area):
        self.gold = 100000
        self.location = location
        self.current_area = area


class World:
    def __init__(self, save_data_dict=None, app=None):
        self.name = "テスト世界"
        self.days_elapsed = 100
        self.characters = {
            "7": Character("エリン", {"player": {"affinity": 0}}),
            "8": Character("ボブ", {}),
            "9": Character("仲間", {"player": {"affinity": 30}}),
            "10": Character("友人", {"player": {"affinity": 25}}),
            "11": Character("店主", {"player": {"affinity": 3}}),
        }


class VacationStartManager:
    def __init__(self, app, months, quality):
        self.app, self.months, self.quality = app, months, quality

    def execute(self, choice_text):
        price = GAME_PRICES[self.quality]
        if self.app.player.gold < price:
            self.app.add_text("金が足りない...")
            return None
        self.app.player.gold -= price
        self.app.elapse_days(int(self.months) * 30)
        self.app.buttons = [
            {"text": "訓練する", "spec": PhaseSpec("VacationTrainManager", [self.months, self.quality])},
            {"text": "休養をとる", "spec": PhaseSpec("VacationRestManager", [self.months, self.quality])},
            {"text": "宿泊を終える", "spec": PhaseSpec("VacationEndManager", [])},
        ]
        self.app.refresh_choice_buttons(reset_page=True)


class Activity:
    def __init__(self, app, months, quality):
        self.app, self.months, self.quality = app, months, quality

    def execute(self, choice_text):
        self.app.done.append(type(self).__name__)
        self.app.buttons = [
            {"text": "まだ宿泊する", "spec": PhaseSpec("VacationStartManager", [self.months, self.quality])},
            {"text": "宿泊を終える", "spec": PhaseSpec("VacationEndManager", [])},
        ]
        self.app.refresh_choice_buttons(reset_page=True)


class VacationTrainManager(Activity):
    pass


class VacationRestManager(Activity):
    pass


class VacationSocializeResolveManager:
    # 引数名はゲームと同じ（recon の signatures.json）。キーワード引数で作る版も通すため。
    def __init__(self, app, months, quality, life_overview_narration, event_choice_text,
                 event_scene_depiction, location_name, npc_id_list):
        app.resolved.append(list(npc_id_list))
        app.resolved_locations.append(location_name)


class VacationSocializeManager(Activity):
    """社交。ゲームは施設の主を相手にし、場所はその施設（実測。宿の名簿は見ない）。

    `app.game_facility` があれば、ゲームがその施設を選んだことにする（既定は泊まっている宿）。
    """

    def execute(self, choice_text):
        facility = getattr(self.app, "game_facility", None) or self.app.player.location
        owner = self.app.world.characters[facility.owner]
        seen = []

        def generator(player, life_log, area_data, intro, choice, location, npc_list):
            seen.append([(n["instance"].name, n.get("life_log_dict")) for n in npc_list])
            self.app.scene_locations.append(location)

        self.app.scene_hook(generator, None, None, None, None, None, facility.name,
                            [{"instance": owner, "life_log_dict": {"1日前": "x"}}])
        self.app.social.append(seen[-1])
        main = sys.modules["__main__"]
        if getattr(self.app, "keyword_resolve", False):
            # キーワード引数で作るビルド（327 版6 は受け取った形のまま npc_id_list だけを差し替える）。
            main.VacationSocializeResolveManager(
                app=self.app, months=self.months, quality=self.quality,
                life_overview_narration="", event_choice_text="", event_scene_depiction="",
                location_name=facility.name, npc_id_list=[facility.owner])
        else:
            main.VacationSocializeResolveManager(self.app, self.months, self.quality,
                                                 "", "", "", facility.name, [facility.owner])
        return Activity.execute(self, choice_text)


class VacationEndManager:
    def __init__(self, app):
        self.app = app

    def execute(self, choice_text):
        self.app.buttons = [{"text": "出る", "spec": PhaseSpec("MovePhaseManager", [])}]
        self.app.refresh_choice_buttons(reset_page=True)


class JustSetButtonToNormalPhase:
    def __init__(self, app, *args):
        pass


class InstantaleApp:
    def __init__(self):
        self.world = World()
        inn = Facility("50", "7", ["7"], name="宿")
        shop = Facility("60", "11", ["11", "10"], name="店")
        self.world.characters["7"].location = inn
        self.world.characters["11"].location = shop
        self.world.characters["10"].location = shop
        self.player = Player(inn, Area([Node([inn, shop])]))
        self.party = ["player"]
        self.social = []
        self.resolved = []
        self.resolved_locations = []
        self.scene_locations = []
        self.game_facility = None
        self.scene_hook = None
        self.buttons = []
        self.display_button_map = None
        self.to_display_buttons = []
        self.texts = []
        self.done = []
        self.in_conversation = None
        self.chat_hook = None
        self.conversation_hook = None
        self.opening_hook = None
        self.autosave = True
        self.fail_save = False
        self.saved = {}

    def add_text(self, context):
        self.texts.append(context)

    def elapse_days(self, days):
        self.world.days_elapsed += days

    def refresh_choice_buttons(self, reset_page=False):
        self.to_display_buttons = [e["text"] for e in self.buttons]

    def process_choice(self, function, choice_text=""):
        # ゲームに任意セーブは無く、行動のたびにセーブを上書きする。
        result = function.execute(choice_text)
        if self.autosave:
            self.save_game()
        return result

    def save_game(self):
        """セーブに入るのは好感度（relationship）。327 の記録は入らない。"""
        if self.fail_save:
            raise RuntimeError("save failed")
        self.saved = {key: copy.deepcopy(c.relationship)
                      for key, c in self.world.characters.items()}

    def press(self, text):
        entry = next(e for e in self.buttons if e["text"] == text)
        data = entry["spec"].to_dict()
        cls = getattr(sys.modules["__main__"], data["cls_name"])
        return self.process_choice(cls(self, *data["args"]), text)

    def labels(self):
        return [e["text"] for e in self.buttons]

    def send_prompt(self, prompt):
        """会話でない頼み（抽出・依頼の生成など）を LLM の送信口へ1回流す。届いた本文を返す。"""
        messages = [{"role": "system", "content": "GM"},
                    {"role": "user", "content": prompt}]
        sent = []

        def orig(_self, _model, msgs, _format=None, *a, **k):
            sent.append(msgs)

        if self.chat_hook is None:       # 送信口を包む MOD が無い
            orig(object(), "model", messages, None)
        else:
            self.chat_hook(orig, object(), "model", messages, None)
        return sent[-1]

    def talk(self, npc_id):
        """その人物との返事の頼みを、ローダの `modnpc` の関所越しに1回組む。

        `response_prompt_instruction` に足された分を返す（足されなければ空）。
        """
        hook = self.conversation_hook
        if hook is None:
            return ""
        seen = {}

        def orig(messages, character_life_log, player, character_instance, worldview, world_story,
                 area_residency, area_achievements, response_list, negotiate_response_list,
                 response_prompt_instruction, retrieved_knowledge, job_knowledge="", reply_only=False):
            seen["rule"] = response_prompt_instruction
            seen["profile"] = getattr(character_instance, "profile", "")
            return "返答"

        base = "返事の決まり"
        hook(orig, [{"role": "user", "content": "こんにちは"}], [], None, self.world.characters[npc_id],
             "", "", "", "", [], [], base, "")
        self.last_profile = seen.get("profile") or ""
        rule = seen.get("rule") or ""
        return rule[len(base):].lstrip() if rule.startswith(base) else rule

    def opening(self, npc_id):
        """その人物の第一声の頼みを1回組み、`messages` の最後の本文を返す。"""
        hook = self.opening_hook
        if hook is None:
            return ""
        seen = {}

        def orig(messages, character_life_log, player, character_instance, *a, **k):
            seen["last"] = messages[-1]["content"]
            return "第一声"

        hook(orig, [{"role": "user", "content": "<行動: 話しかける>"}], [], None, self.world.characters[npc_id])
        return seen.get("last") or ""


class FakeCtx(BaseCtx):
    # 窓口に名乗る持ち主の名前（本物は apply() の間フォルダ名を返す）。
    mod_name = os.path.basename(os.path.dirname(find_entry("_inn_quality")))
    manager = types.SimpleNamespace(
        send_request=lambda *a, **k: None,
        send_request_with_no_structure=lambda *a, **k: None)

    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.state_dir = os.path.join(out_dir, "state")
        self.hooks = {}
        self.errors = []

    def write_json(self, path, data, *, indent=1):
        return ml.write_json(path, data, indent=indent)

    def wrap(self, target, **kw):
        """同じ先を2本目が包んだら重ねる（ゲームの中と同じく、後から包んだ方が外側）。

        ローダの `modnpc` の関所も `save_game` と `World.__init__` を包むので、
        上書きにすると 327 自身の包みが消える。
        """
        def decorator(func):
            inner = self.hooks.get(target)
            if inner is None:
                self.hooks[target] = func
            else:
                def stacked(orig, *args, **kwargs):
                    return func(lambda *a, **k: inner(orig, *a, **k), *args, **kwargs)
                self.hooks[target] = stacked
            return func
        return decorator

    def resolve(self, target):
        name = target.rpartition(":")[2].rsplit(".", 1)[-1]
        owner = self.manager if "llm_manager" in target else None
        return owner, name, getattr(owner, name, None)


def install(hooks, targets):
    for target, owner, name in targets:
        hook = hooks.get(target)
        if hook is None:
            continue
        original = getattr(owner, name)

        def make(hook=hook, original=original):
            def method(self, *args, **kwargs):
                return hook(original, self, *args, **kwargs)
            return method

        setattr(owner, name, make())


def setup():
    shutil.rmtree(OUT_DIR, ignore_errors=True)
    for attr in list(vars(sys)):
        if attr.startswith("__instantale_inn_quality"):
            delattr(sys, attr)
    classes = {}
    for base in (InstantaleApp, World, VacationStartManager, VacationTrainManager,
                 VacationRestManager, VacationSocializeManager,
                 VacationSocializeResolveManager, VacationEndManager):
        classes[base.__name__] = type(base.__name__, (base,), {})
        setattr(sys.modules["__main__"], base.__name__, classes[base.__name__])
    sys.modules["__main__"].JustSetButtonToNormalPhase = JustSetButtonToNormalPhase
    sys.modules["__main__"].PhaseSpec = PhaseSpec

    path = find_entry("_inn_quality")
    spec = importlib.util.spec_from_file_location("inn_quality_mod", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["inn_quality_mod"] = module
    spec.loader.exec_module(module)
    ctx = FakeCtx(OUT_DIR)
    module.apply(ctx)
    app_cls = classes["InstantaleApp"]
    install(ctx.hooks, [
        ("__main__:InstantaleApp.refresh_choice_buttons", app_cls, "refresh_choice_buttons"),
        ("__main__:InstantaleApp.elapse_days", app_cls, "elapse_days"),
        ("__main__:InstantaleApp.save_game", app_cls, "save_game"),
        ("__main__:World.__init__", classes["World"], "__init__"),
        ("__main__:VacationStartManager.__init__", classes["VacationStartManager"], "__init__"),
        ("__main__:VacationStartManager.execute", classes["VacationStartManager"], "execute"),
        ("__main__:VacationTrainManager.execute", classes["VacationTrainManager"], "execute"),
        ("__main__:VacationRestManager.execute", classes["VacationRestManager"], "execute"),
        ("__main__:VacationSocializeManager.execute", classes["VacationSocializeManager"], "execute"),
        ("__main__:VacationSocializeResolveManager.__init__",
         classes["VacationSocializeResolveManager"], "__init__"),
        ("__main__:VacationEndManager.execute", classes["VacationEndManager"], "execute"),
    ])
    app = app_cls()
    app.chat_hook = ctx.hooks.get(CHAT_TARGET)
    app.conversation_hook = ctx.hooks.get(CONVERSATION_TARGET)
    app.opening_hook = ctx.hooks.get(OPENING_TARGET)
    app.scene_hook = ctx.hooks["scripts.llm.llm_manager:vacation_scene_generator"]
    ml.ui.find_app = lambda: app
    return module, ctx, app


def stay(app, quality, months=1):
    main = sys.modules["__main__"]
    app.process_choice(main.VacationStartManager(app, months, quality), quality)


def record_of(ctx):
    path = os.path.join(ctx.state_dir, "inn_regular")
    files = os.listdir(path) if os.path.isdir(path) else []
    if not files:
        return {}
    with io.open(os.path.join(path, files[0]), encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------- 活動の数
module, ctx, app = setup()

stay(app, "bunk")
check("bunk: game menu shown", app.labels() == ["訓練する", "休養をとる", "宿泊を終える"], app.labels())
app.press("訓練する")
check("bunk: no second activity", app.labels() == ["まだ宿泊する", "宿泊を終える"], app.labels())
app.press("宿泊を終える")

stay(app, "luxury_suite")
app.press("訓練する")
check("luxury: activities again", app.labels() == ["訓練する", "休養をとる", "まだ宿泊する", "宿泊を終える"], app.labels())
entry = app.buttons[0]
check("luxury: copied game spec", entry["spec"].to_dict() == {"cls_name": "VacationTrainManager", "args": [1, "luxury_suite"]}, entry["spec"].to_dict())
# 写し直した活動はゲームのボタン（spec はゲームのまま）。印は付けない（セーブに残っても MOD の無い起動で選べる）
check("luxury: copied as a game button (no mark)", set(entry) == {"text", "spec"}, sorted(entry))
app.press("休養をとる")
check("luxury: third activity offered", app.labels()[:2] == ["訓練する", "休養をとる"], app.labels())
app.press("訓練する")
check("luxury: no fourth activity", app.labels() == ["まだ宿泊する", "宿泊を終える"], app.labels())
check("luxury: three activities ran", app.done[-3:] == ["VacationTrainManager", "VacationRestManager", "VacationTrainManager"], app.done)
app.press("まだ宿泊する")
app.press("訓練する")
check("luxury: refilled on a second night", app.labels()[:2] == ["訓練する", "休養をとる"], app.labels())
app.press("宿泊を終える")
check("after end: no menu", app.labels() == ["出る"], app.labels())

# ---------------------------------------------------------------- 常連
rec = record_of(ctx)["7"]
check("regular: stays counted", rec["stays"] == 3 and rec["by_quality"] == {"bunk": 1, "luxury_suite": 2}, rec)
erin = app.world.characters["7"].relationship["player"]
check("regular: affinity +1 +4 +4", erin["affinity"] == 9 and rec["granted"] == 9, (erin, rec))
check("regular: last_day recorded", rec["last_day"] == app.world.days_elapsed, rec)

for _ in range(4):
    stay(app, "luxury_suite")
    app.press("宿泊を終える")
rec = record_of(ctx)["7"]
check("regular: capped at 20", erin["affinity"] == 20 and rec["granted"] == 20 and rec["stays"] == 7, (erin, rec))

app.player.gold = 5
stay(app, "luxury_suite")
check("regular: unpaid stay not counted", record_of(ctx)["7"]["stays"] == 7, record_of(ctx)["7"])
check("unpaid stay: no menu", app.labels() == ["出る"], app.labels())
app.player.gold = 100000

app.player.location = Facility("51", "8")
stay(app, "bunk")
app.press("宿泊を終える")
rec = record_of(ctx)["8"]
check("regular: owner without 'player' recorded only", rec["stays"] == 1 and rec["granted"] == 0
      and app.world.characters["8"].relationship == {}, rec)

# ロード直後の形: 宿の主が実行時の名簿に居らず、セーブの素データにだけ居る。素データの好感度を上げる
_saved_sdd, _saved_day = getattr(app, "save_data_dict", None), app.world.days_elapsed
app.save_data_dict = {"npcs": {"13": {"name": "カイ", "ability_scores": {},
                                      "relationship": {"player": {"affinity": 2}}}}}
app.player.location = Facility("52", "13")
stay(app, "bunk")
app.press("宿泊を終える")
rec = record_of(ctx)["13"]
raw = app.save_data_dict["npcs"]["13"]["relationship"]["player"]["affinity"]
check("regular: owner only in the save data gains affinity there", raw == 3 and rec["granted"] == 1,
      (raw, rec))
app.save_data_dict, app.world.days_elapsed = _saved_sdd, _saved_day

# ---------------------------------------------------------------- 会話の1行
app.world.days_elapsed += 12
line = "【宿の客として】プレイヤーはエリンの宿にこれまで7回泊まっている（簡易寝台1回・高級個室6回）。最後の宿泊は42日前。"
check("line: innkeeper reply (response_prompt_instruction)", app.talk("7") == line, app.talk("7"))
check("line: not in the innkeeper's profile (facts there were ignored)", line not in app.last_profile,
      app.last_profile)
check("line: innkeeper opening (the last message)",
      app.opening("7") == "<行動: 話しかける>\n" + line, app.opening("7"))
check("line: the innkeeper himself is untouched", not hasattr(app.world.characters["7"], "profile"))
check("line: other npc", "泊まっている" not in app.talk("9"), app.talk("9"))
from instantale_modloader import i18n as _i18n   # noqa: E402
from instantale_modloader import modnpc as _modnpc   # noqa: E402
# 英語の世界のゲームは英語のモジュールの会話関数を呼ぶ。足す行の言語はローダが渡すリクエストの言語
# （`info["lang"]`。包んだ関数のモジュールの言語）なので、英語のモジュールの関数を関所で包んで呼ぶ
EN_CONVERSATION_TARGET = "scripts.llm.english.llm_manager:conversation_facilitator"
_english_manager = types.ModuleType("scripts.llm.english.llm_manager")
_english_manager.conversation_facilitator = sys.modules["scripts.llm.llm_manager"].conversation_facilitator
sys.modules["scripts.llm.english.llm_manager"] = _english_manager
_modnpc._wrap_prompt(ctx, EN_CONVERSATION_TARGET, "conversation_facilitator", None)
_japanese_hook, app.conversation_hook = app.conversation_hook, ctx.hooks[EN_CONVERSATION_TARGET]
with _i18n.override("en"):
    english_line = app.talk("7")
app.conversation_hook = _japanese_hook
sys.modules.pop("scripts.llm.english.llm_manager", None)
check("line: English world gets the English line (game room names, no Japanese)",
      english_line == "【As a guest of the inn】The player has stayed at エリン's inn 7 times so far "
                      "(Simple Bed x1, Luxury Room x6). The last stay was 42 days ago.", english_line)
check("line: Japanese fallbacks unchanged",
      module.regular_line({"stays": 1, "by_quality": {}}, None, "ja")
      == module.REGULAR_LINE.format(name="宿の主", stays=1, rooms="内訳なし", ago="不明"),
      module.regular_line({"stays": 1, "by_quality": {}}, None, "ja"))
# 表に無い言語は英語に落ちる（前の版は日本語に落ちていた。TECH.md §5.17）
check("line: unknown language falls back to English",
      module.regular_line({"stays": 1, "by_quality": {}}, None, "ru")
      == "【As a guest of the inn】The player has stayed at the innkeeper's inn 1 times so far "
         "(no breakdown). The last stay was unknown days ago.",
      module.regular_line({"stays": 1, "by_quality": {}}, None, "ru"))
_saved_line = module.REGULAR_LINE
module.REGULAR_LINE = "{name}/{rooms}/{ago}"
check("line: a hand-written line stays as written (filled words follow the language)",
      module.regular_line({"stays": 1, "by_quality": {"bunk": 2}}, None, "en")
      == "the innkeeper/Simple Bed x2/unknown", module.regular_line({"stays": 1, "by_quality": {"bunk": 2}}, None, "en"))
module.REGULAR_LINE = _saved_line
# 宿の主と話している間に出る、会話でない頼み（311_ の抽出・301_ の依頼の生成など）には入らない
app.in_conversation = "7"
sent = app.send_prompt("この会話から依頼を作る")
check("line: not in other requests during the conversation",
      all("泊まっている" not in m["content"] for m in sent), sent)
app.in_conversation = None

# ---------------------------------------------------------------- 社交の相手
app.player.location = app.world.characters["7"].location
inn = app.player.location


def socialize(quality, party=("player",)):
    app.party = list(party)
    app.social = []
    stay(app, quality)
    app.press("社交する") if "社交する" in app.labels() else None
    return app.social[-1] if app.social else None


for m in (VacationStartManager,):
    pass
# 偽の VacationStartManager は社交のボタンを持たないので足す
main = sys.modules["__main__"]
orig_execute = main.VacationStartManager.execute


def with_social(self, choice_text):
    result = orig_execute(self, choice_text)
    self.app.buttons.insert(0, {"text": "社交する", "spec": PhaseSpec(
        "VacationSocializeManager", [self.months, self.quality])})
    self.app.refresh_choice_buttons(reset_page=True)
    return result


main.VacationStartManager.execute = with_social

seen = socialize("bunk", ("player", "9"))
check("social: companion first, any room", seen == [("仲間", {})], seen)
check("social: npc_id_list follows", app.resolved[-1] == ["9"], app.resolved)
check("social: roster untouched", inn.characters == ["7"], inn.characters)
app.press("宿泊を終える")
app.keyword_resolve = True
seen = socialize("bunk", ("player", "9"))
app.keyword_resolve = False
check("social: npc_id_list follows a keyword call too", app.resolved[-1] == ["9"], app.resolved)
app.press("宿泊を終える")

seen = socialize("luxury_suite")
check("social: no party -> best-liked local", seen == [("友人", {})], seen)
app.press("宿泊を終える")

friend = app.world.characters["10"]
_away = module.absences.is_away if hasattr(module, "absences") else None
if _away:
    module.absences.is_away = lambda a, npc_id: str(npc_id) == "10"
seen = socialize("luxury_suite")
check("social: a friend who is away is not met", seen and seen[0][0] != "友人", seen)
app.press("宿泊を終える")
if _away:
    module.absences.is_away = _away
friend.config = {"is_dead": True}
seen = socialize("luxury_suite")
check("social: a dead friend is not met", seen and seen[0][0] != "友人", seen)
app.press("宿泊を終える")
friend.config = {}

app.world.characters["10"].relationship["player"]["affinity"] = 5
seen = socialize("kennel")
check("social: nobody liked -> random", seen[0][0] in ("友人", "店主", "エリン"), seen)
app.press("宿泊を終える")

module.SOCIAL_PRIORITY = False
seen = socialize("luxury_suite", ("player", "9"))
check("social: off -> untouched", seen == [("エリン", {"1日前": "x"})] and app.resolved[-1] == ["7"], (seen, app.resolved[-1]))
app.press("宿泊を終える")
module.SOCIAL_PRIORITY = True
check("social: log names the swap", "npc_list ['エリン'] -> [仲間]" in io.open(
    os.path.join(OUT_DIR, "inn_quality.log"), encoding="utf-8").read())

# 場面の場所: ゲームが店の主を選んだ回。同行者は泊まっている宿、ほかの相手はその人の居る施設
app.game_facility = app.world.characters["11"].location
app.world.characters["10"].relationship["player"]["affinity"] = 25
seen = socialize("bunk", ("player", "9"))
check("place: companion meets at the inn the hero stays in",
      app.scene_locations[-1] == "宿" and app.resolved_locations[-1] == "宿",
      (app.scene_locations[-1:], app.resolved_locations[-1:]))
app.press("宿泊を終える")
app.game_facility = inn
seen = socialize("luxury_suite")
check("place: a local meets at their own facility",
      seen == [("友人", {})] and app.scene_locations[-1] == "店" and app.resolved_locations[-1] == "店",
      (seen, app.scene_locations[-1:], app.resolved_locations[-1:]))
app.press("宿泊を終える")
module.SOCIAL_PRIORITY = False
app.game_facility = app.world.characters["11"].location
seen = socialize("bunk", ("player", "9"))
check("place: off -> the game's place", app.scene_locations[-1] == "店" and app.resolved_locations[-1] == "店",
      (app.scene_locations[-1:], app.resolved_locations[-1:]))
app.press("宿泊を終える")
module.SOCIAL_PRIORITY = True
app.game_facility = None
check("place: log names the move", "social: scene location 店 -> 宿" in io.open(
    os.path.join(OUT_DIR, "inn_quality.log"), encoding="utf-8").read())

# 場面の場所: 主がほかの施設の名簿にも載っていて、そちらが先に並ぶエリアでも、主の施設を選ぶ
guild = Facility("70", "20", ["20", "11"], name="ギルド")
own_shop = Facility("71", "11", ["11"], name="店")
crowded = types.SimpleNamespace(player=types.SimpleNamespace(current_area=Area([Node([guild]), Node([own_shop])])))
check("place: the owner's own facility beats another roster",
      module.facility_of_npc(crowded, "11") is own_shop and module.facility_of_npc(crowded, "20") is guild)
check("place: a roster-only member falls back to the roster",
      module.facility_of_npc(types.SimpleNamespace(player=types.SimpleNamespace(
          current_area=Area([Node([guild])]))), "11") is guild)

# 場面の頼み: 送り口（ローダの窓口 prompts）に、ゲームの形の messages を流す。
# 英語表示・繁体字表示ではゲームが言語別のモジュールの送り口で送り、窓口はその送り口で言語を決める（GAME.md §2.12.3）
SEND = ctx.hooks["scripts.llm.llm_manager:send_request"]
EN_SEND = ctx.hooks["scripts.llm.english.llm_manager:send_request"]
ZH_SEND = ctx.hooks["scripts.llm.traditional_chinese.llm_manager:send_request"]
SCENE_JA = ("【各生成要素の指示】\n- イベントシーンの場合: 'steps'に短く簡潔なシーンの進行を描写する。"
            "最後のstepで必ずNPCの発言を記述し、それに対する10文字程度の簡潔な応答文の例を1-3つ生成する。"
            "- 拒否の場合: NPC本人の拒否発言を記述。\n\n【指定された参加予定NPC】- 仲間:\n")
SCENE_EN = ("In the final step, always write an NPC line, and then generate 1\u20133 example replies to it, "
            "each being a simple answer of about four words.\n\n"
            "\u3010Designated NPCs scheduled to participate\u3011- Mate:\n")
RESOLVE_JA = "【全体の指示】\n...【参加NPC】- 仲間:\n"
# 繁体字のプロンプト（MOD は言い替えの文を持たないので触らない。前の版も日本語・英語の形が無く触らなかった）
SCENE_ZH = "【指定的預定參與NPC】- 同伴:\n"


def scene_request(text, manager="vacation_scene_generator", send=None):
    sent = []
    message = [{"role": "system", "content": "あなたはTRPGの内部システムである。"},
               {"role": "user", "content": text}]
    (send or SEND)(lambda name, msgs, structure, *a, **k: sent.append(msgs), manager, message, dict)
    return sent[-1][-1]["content"], message[-1]["content"]


def socialize_open(party):
    """社交の頼みが走る間（相手を控えた後）を作る。終わったら宿泊を終える。"""
    holder = {}
    original = app.scene_hook

    def capture(orig, *args, **kwargs):
        result = original(orig, *args, **kwargs)
        holder["ja"] = scene_request(SCENE_JA)
        holder["en"] = scene_request(SCENE_EN, send=EN_SEND)
        holder["zh"] = scene_request(SCENE_ZH, send=ZH_SEND)
        holder["resolve"] = scene_request(RESOLVE_JA)
        holder["other"] = scene_request(SCENE_JA, manager="conversation_facilitator")
        return result
    app.scene_hook = capture
    try:
        socialize("bunk", party)
    finally:
        app.scene_hook = original
    app.press("宿泊を終える")
    return holder


got = socialize_open(("player", "9"))
sent, kept = got["ja"]
check("prompt: companion scene asks for the hero's short line",
      "それに対して主人公が返す短い一言の例を1-3つ、主人公の性別・人柄・これまでの話し方に合う口調で生成する。" in sent
      and "10文字程度" not in sent, sent)
check("prompt: companion scene says who the companion is",
      sent.endswith("【同行者との交流】\n仲間は主人公と旅を共にしている同行者で、同じ宿に泊まっている。"), sent[-80:])
check("prompt: the game's message list is not rewritten", kept == SCENE_JA)
check("prompt: English scene too",
      "generate 1\u20133 examples of a short line the protagonist could say back, in a voice that fits" in got["en"][0]
      and got["en"][0].endswith("仲間 travels with the protagonist as a companion and is staying at the same inn."),
      ascii(got["en"][0]))
# 前の版のつなぎ（選択肢の行を置き換え、末尾の空白を削り、空行を挟んで1行）と1字も違わない
check("prompt: the Japanese scene is the same text as before",
      sent == SCENE_JA.replace("それに対する10文字程度の簡潔な応答文の例を1-3つ生成する。",
                               "それに対して主人公が返す短い一言の例を1-3つ、主人公の性別・人柄・これまでの話し方に合う口調で生成する。",
                               1).rstrip()
      + "\n\n【同行者との交流】\n仲間は主人公と旅を共にしている同行者で、同じ宿に泊まっている。", sent)
check("prompt: the English scene is the same text as before",
      got["en"][0] == SCENE_EN.replace(
          "generate 1–3 example replies to it, each being a simple answer of about four words.",
          "generate 1–3 examples of a short line the protagonist could say back, in a voice that fits "
          "the protagonist's gender, personality and past way of speaking.", 1).rstrip()
      + "\n\n【Socializing with a companion】\n仲間 travels with the protagonist as a companion "
        "and is staying at the same inn.", ascii(got["en"][0]))
check("prompt: a Traditional Chinese scene is untouched and does not warn",
      got["zh"][0] == SCENE_ZH and "WARN social: the options line" not in io.open(
          os.path.join(OUT_DIR, "inn_quality.log"), encoding="utf-8").read(), ascii(got["zh"][0]))
check("prompt: the closing request is untouched", got["resolve"][0] == RESOLVE_JA, got["resolve"][0])
check("prompt: other requests are untouched", got["other"][0] == SCENE_JA)

long_name = "長" * 45
app.world.characters["9"].name = long_name
got = socialize_open(("player", "9"))
app.world.characters["9"].name = "仲間"
check("prompt: a long companion name is sent whole",
      got["ja"][0].endswith("【同行者との交流】\n{}は主人公と旅を共にしている同行者で、同じ宿に泊まっている。".format(long_name)),
      got["ja"][0][-80:])

app.world.characters["10"].relationship["player"]["affinity"] = 25
got = socialize_open(("player",))
check("prompt: a local's scene is untouched", got["ja"][0] == SCENE_JA, got["ja"][0])

changed = SCENE_JA.replace("10文字程度", "15文字程度")
holder = {}
original_hook = app.scene_hook


def capture_changed(orig, *args, **kwargs):
    result = original_hook(orig, *args, **kwargs)
    holder["a"] = scene_request(changed)
    holder["b"] = scene_request(changed)
    return result


app.scene_hook = capture_changed
socialize("bunk", ("player", "9"))
app.scene_hook = original_hook
app.press("宿泊を終える")
log_text = io.open(os.path.join(OUT_DIR, "inn_quality.log"), encoding="utf-8").read()
check("prompt: a changed game text goes out untouched", holder["a"][0] == changed and holder["b"][0] == changed)
check("prompt: a changed game text warns once",
      log_text.count("WARN social: the options line of the scene prompt was not found") == 1)

# ---------------------------------------------------------------- 保存と確定
def load(app):
    """セーブを読み直す。好感度はセーブの値へ戻り、ゲームは World を組み直す。"""
    for key, relationship in app.saved.items():
        app.world.characters[key].relationship = copy.deepcopy(relationship)
    sys.modules["__main__"].World()


def memory_of(key):
    return getattr(sys, module.STORE_ATTR)["worlds"].of(app)[1].get(key)


def affinity(key):
    return app.world.characters[key].relationship["player"]["affinity"]


app.party = ["player"]
app.world.characters["12"] = Character("ダン", {"player": {"affinity": 0}})
app.player.location = Facility("52", "12", ["12"])
app.save_game()
app.autosave = False

stay(app, "luxury_suite")
check("save: affinity moves at once", affinity("12") == 4, affinity("12"))
check("save: record waits for the game's save", "12" not in record_of(ctx), record_of(ctx))
app.save_game()
rec = record_of(ctx).get("12", {})
check("save: record written with the save", rec.get("granted") == 4 and rec.get("stays") == 1, rec)

stay(app, "luxury_suite")
check("load: stay before the reload moved affinity", affinity("12") == 8, affinity("12"))
load(app)
check("load: affinity back to the save", affinity("12") == 4, affinity("12"))
check("load: file untouched", record_of(ctx)["12"]["granted"] == 4, record_of(ctx)["12"])
check("load: unsaved record dropped", memory_of("12")["granted"] == 4
      and memory_of("12")["stays"] == 1, memory_of("12"))

for _ in range(4):
    stay(app, "luxury_suite")
    app.save_game()
check("load: cap still reachable after a reload", affinity("12") == 20
      and record_of(ctx)["12"]["granted"] == 20, (affinity("12"), record_of(ctx)["12"]))

app.world.characters["12"].relationship["player"]["affinity"] = 0
app.player.location = Facility("53", "10", ["10"])
stay(app, "bunk")
app.fail_save = True
try:
    app.save_game()
except RuntimeError:
    pass
check("failed save: nothing written", "10" not in record_of(ctx), record_of(ctx))
app.fail_save = False
app.save_game()
check("failed save: written with the next save", record_of(ctx).get("10", {}).get("stays") == 1,
      record_of(ctx))
# 宿泊の途中で起動し直しても、残りの活動が続く（控えは宿の主の記録と同じファイル）。
stay(app, "luxury_suite")
app.press("訓練する")
app.save_game()
check("resume: the save notes what is left",
      record_of(ctx)[module.STAY_KEY] == {"quality": "luxury_suite", "left": 2, "day": app.world.days_elapsed},
      record_of(ctx))
_store = getattr(sys, module.STORE_ATTR)["state"]
_store.update(stay=None, menu=None)            # 起動し直した形。`sys` の控えは残らない
sys.modules["__main__"].World()
app.save_game()                                # 画面が組まれる前の保存でも消えない
check("resume: a save before the first screen keeps the note", module.STAY_KEY in record_of(ctx))
app.refresh_choice_buttons()                   # 保存されていたボタンが画面に戻る
app.press("休養をとる")
check("resume: activities again after loading", {"訓練する", "休養をとる"} <= set(app.labels()), app.labels())
app.press("訓練する")
check("resume: no more than the room allows", app.labels() == ["まだ宿泊する", "宿泊を終える"], app.labels())
app.save_game()
check("resume: the note is gone when nothing is left", module.STAY_KEY not in record_of(ctx), record_of(ctx))
app.press("宿泊を終える")
# 控えより前の日のセーブ（1回しか活動できない部屋の宿泊の途中）に戻すと、控えは使わない。
stay(app, "luxury_suite")
app.press("訓練する")
app.save_game()
_store.update(stay=None, menu=None)
app.world.days_elapsed -= 30
sys.modules["__main__"].World()
app.refresh_choice_buttons()
app.press("休養をとる")
check("resume: the note of another day is not used", app.labels() == ["まだ宿泊する", "宿泊を終える"], app.labels())
app.save_game()
check("resume: the unused note is dropped at the next save", module.STAY_KEY not in record_of(ctx), record_of(ctx))
app.press("宿泊を終える")
app.world.days_elapsed += 30
app.autosave = True

# ---------------------------------------------------------------- 周回の鍵
# ここまでの主人公は名が無いので、控えは世界名だけのファイル（前の版と同じ場所）に在る。
from instantale_modloader.state import PLAYTHROUGH_SEP, world_filename   # noqa: E402
REGULAR_DIR = os.path.join(ctx.state_dir, "inn_regular")
OLD_FILE = os.path.join(REGULAR_DIR, world_filename("テスト世界"))
HERO_FILE = os.path.join(REGULAR_DIR, world_filename("テスト世界" + PLAYTHROUGH_SEP + "旅人"))
before = record_of(ctx)
check("playthrough: (premise) records sit in the world-only file", os.path.exists(OLD_FILE)
      and before.get("12", {}).get("granted") == 20, sorted(os.listdir(REGULAR_DIR)))

app.player.name = "旅人"
app.player.location = app.world.characters["7"].location
profile = app.talk("12")                 # 返事の頼みに足された1行
check("playthrough: the world-only records move to the hero found playing",
      os.path.exists(HERO_FILE) and not os.path.exists(OLD_FILE) and record_of(ctx) == before,
      sorted(os.listdir(REGULAR_DIR)))
check("playthrough: the moved record still feeds the conversation",
      "ダンの宿にこれまで" in profile, profile)

app.player.name = "別の旅人"
sys.modules["__main__"].World()          # 同じ世界で作り直した主人公を読み込む
app.world.characters["7"].relationship["player"]["affinity"] = 0
stay(app, "luxury_suite")
app.press("宿泊を終える")
mine = os.path.join(REGULAR_DIR, world_filename("テスト世界" + PLAYTHROUGH_SEP + "別の旅人"))
with io.open(mine, encoding="utf-8") as fh:
    fresh = json.load(fh)
check("playthrough: another hero starts from zero", fresh.get("7", {}).get("stays") == 1
      and fresh["7"].get("granted") == 4 and "12" not in fresh, fresh)
with io.open(HERO_FILE, encoding="utf-8") as fh:
    check("playthrough: the first hero's file is untouched", json.load(fh) == before)
app.in_conversation = None

check("no hook errors", not ctx.errors, ctx.errors)

print("\n{} failure(s)".format(len(failures)))
sys.exit(1 if failures else 0)
