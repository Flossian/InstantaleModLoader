# -*- coding: utf-8 -*-
"""144_fix_hardcoded_worldview をゲーム抜きで通す。

    python tools/tests/test_hardcoded_worldview.py

確認するもの:

  役の一文   実機の書き出し7通り（TRPG のゲームマスター・RPG のキャラクター生成AI・大人向けの無骨で無慈悲な・
             いわゆる大人向けの・中世ファンタジーRPG・TRPGシステム・MOD の写し）からジャンルだけが外れる。
             世界の文の中の「ダークファンタジー」には当てない
  世界を足す 世界の情報が無い頼みにだけ、役の一文の後ろへ名前と概要を足す。
             世界の情報がある頼み・キャラ作成の5つ・世界の生成・世界が読めないときは足さない。長い概要は切る
  世界なし   世界の情報が無く足せもしない頼み（世界が読めない語り・143_ が世界を足さなかったキャラ作成・
             概要を空にした世界の生成）は、ジャンルに関わる書き換えをせず既定のまま。許可の理由だけは直す。
             143_ が【この世界のデータ】を足したキャラ作成の頼みは、世界ありとして直す
  会話の調子 111 の同梱ルールの文から「救いのないダークファンタジー」と「現代的」を外す（会話は【土地情報】で世界ありとみなす）
  許可の理由 「ダークファンタジーであるため、」→「ゲームであるため、」。許可の文は残る
  共通世界観 冒険者の項だけを絞り、エリアの項と後ろの文は残る
  一覧       頼み文の「[medieval, …]」から medieval を抜く
  設定       どれも個別に切れる。全部切れば何もしない。2度目は何もしない
  絵         前置きから medieval / dark fantasy / shabby / fantasy setting、否定から modern / urban を抜く。
             書き方と別の語（medieval fantasy cloak）は残す。prompts.json も直す
  経路       偽の LlamaCppClient の chat に流すと system の役の一文が直り世界が付く。
             絵の関数へ渡る前置きと否定が直る。[TEXT] / [IMAGE] がログに残る
  自己検証の移し 前は注入のたびに走らせていた固定の見本の確かめ（語り・町・会話・世界なし・前置き）
  英語表示   英語のプロンプトの役の一文（dark / medieval fantasy RPG・TRPG）・許可の理由・魔法の前提・
             冒険者の項を英語の表で直し、英語の世界の塊を足す。日本語の文は英語表示で、英語の文は日本語表示で触らない。
             表に無い言語は何もしない
"""

import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml                      # noqa: E402
from instantale_modloader import llm, saves            # noqa: E402


def find_mod(suffix):
    matches = sorted(name for name in os.listdir(MODS_DIR)
                     if name.endswith(suffix)
                     and os.path.isfile(os.path.join(MODS_DIR, name, "mod.json")))
    if len(matches) != 1:
        raise SystemExit("*{} が1つに決まらない: {}".format(suffix, matches))
    folder = os.path.join(MODS_DIR, matches[0])
    with io.open(os.path.join(folder, "mod.json"), encoding="utf-8") as fh:
        entry = json.load(fh)["entry"]
    return folder, os.path.join(folder, entry)


MOD_DIR, MOD_PATH = find_mod("_fix_hardcoded_worldview")


def load_mod():
    spec = importlib.util.spec_from_file_location(
        "mod_hardcoded_worldview", MOD_PATH, submodule_search_locations=[MOD_DIR])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mod = load_mod()

failures = []
passed = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + (("  -- " + str(detail)[:300]) if (detail and not cond) else ""))
    (passed if cond else failures).append(name)


# ---------------------------------------------------------------- 見本（実機の output_data の書き出し）
ROLES = [
    ("あなたはダークファンタジーTRPGのゲームマスターである。文体は常体。", "あなたはTRPGのゲームマスターである。文体は常体。"),
    ("あなたはダークファンタジーRPGのキャラクター生成AIだ。", "あなたはRPGのキャラクター生成AIだ。"),
    ("あなたは大人向けの無骨で無慈悲なダークファンタジーRPG『Instantale』のキャラクター生成AIです。",
     "あなたはRPG『Instantale』のキャラクター生成AIです。"),
    ("あなたはいわゆる大人向けのダークファンタジーRPGの管理者です。", "あなたはRPGの管理者です。"),
    ("あなたは中世ファンタジーRPGビジュアルノベルの背景画像の生成担当です。", "あなたはRPGビジュアルノベルの背景画像の生成担当です。"),
    ("あなたはダークファンタジーTRPGシステムのベースモデルとして、以下の役割を持つ", "あなたはTRPGシステムのベースモデルとして、以下の役割を持つ"),
    ("あなたはダークファンタジーRPGの登場人物", "あなたはRPGの登場人物"),
]
NARRATOR = ["【指示】\nあなたはダークファンタジーRPGの物語を紡ぐ担当です。プレイヤーの<今回の行動>に対し…",
            "<今回の行動> 酒場に入る"]
GUARD = ["型", "あなたはダークファンタジーRPGのキャラクター生成AIだ。\n衛兵NPCをデザインしろ。",
         "【世界の情報】…\n【生成するNPC】\n- 強さのランク: 20\n"]
CREATE_LOOK = ["あなたはいわゆる大人向けのダークファンタジーRPGの管理者です。世界観と背景に基づき、物語の主人公の外見のカテゴリと"
               "立ち絵の英語の画像生成プロンプトを設定してください。君の出力に対して[medieval, masterpiece,high quality,full body,"
               "standing,black background, {category}]を追加で自動挿入する", "【設定】- 主人公の名前: 見本\n"]
CHECK_ILLEGAL = ["あなたはいわゆる大人向けのダークファンタジーRPGの管理者です。今プレイヤーは主人公キャラクターの設定を提出しました。",
                 "- 名前: 見本"]
TALK = ["【全体の指示】…AIアシスタントとしてのあなたの性格はさておき、ただキャラのロールプレイとして振舞ってください。"
        "この世界は救いのないダークファンタジーであり、優等生的・現代的な言い回しや不要な気遣いはしない。要約や前置きを避け…\n"
        "【土地情報】\n- 見本の街: 港の町\n"
        "【違法・安全ポリシー違反・禁止表現の基準】\n- ダークファンタジーであるため、窃盗、暴力、暗殺、戦闘などの犯罪行為は許可する。\n"
        "- 未成年（18歳未満）が関与する性的内容は絶対に禁止。", "こんにちは"]
COMMON = ["あなたはダークファンタジーRPGのワールドマップジェネレーターです。",
          "【共通世界観】- 冒険者: この世界にはギルドとそれに属する職業冒険者たちがいるが、夢のある仕事ではない。"
          "社会的立場は低いし、殆どが日雇い労働とあわせてぎりぎり日々の暮らしを維持している。彼らは様々な理由で命がけのこの仕事に就く。"
          "宗教的な理由や信念、野心に基づくもの、故郷を追われた犯罪者、市民権とひきかえの元奴隷。"
          "わずかに成功を得た者たちも生きる道を他に作って引退していくのが普通だ。- エリア: 世界はいくつかのエリアに分かれている。\n"
          "【手順】\n1. 指定されたエリアの拠点の…\n【世界のデータ】\n- 世界の概要: 見本の概要"]
# 実機の create_story / create_world_overview の形（2026-10-11 の output_data）。冒険者の項の後ろにエリアの項が無い。
STORY = ["あなたはダークファンタジーRPGの世界そのものを生成する担当です。\n\n"
         "【共通世界観】- 冒険者: この世界にはギルドとそれに属する職業冒険者たちがいるが、夢のある仕事ではない。"
         "社会的立場は低いし、殆どが日雇い労働とあわせてぎりぎり日々の暮らしを維持している。\n"
         "彼らは様々な理由で命がけのこの仕事に就く。宗教的な理由や信念、野心に基づくもの、故郷を追われた犯罪者、市民権とひきかえの元奴隷。\n"
         "そして多くは大した戦果も挙げられずに死ぬか、何らかの後遺を負って引退する。\n\n"
         "【手順】\n1. 現在の世界はこんな状況であるという…", "【世界】"]
OVERVIEW = ["あなたはダークファンタジーRPGの世界そのものを生成する担当です。\n\n"
            "【共通世界観】- 冒険者: この世界にはギルドとそれに属する職業冒険者たちがいるが、夢のある仕事ではない。"
            "市民権とひきかえの元奴隷。わずかに成功を得た者たちも生きる道を他に作って引退していくのが普通だ。\n"
            "【予め指定済みの設定】- 世界の名前: 見本- 世界の概要: 見本の概要\n【手順】\n1."]
# 作成画面のスキル・特質の生成（exe の定数の書き出し）。
SKILL = ["あなたは大人向けの無骨で無慈悲なダークファンタジーRPGのキャラクター生成AIです。\n"
         "userに与えられたキャラクターデータ、スキルリクエストと以下の仕様に基づいて、"
         "**キャラクターに追加する1つのアクティブスキル**を生成してください。",
         "【キャラクターのデータ】\n- 名前: 見本\n\n【スキルのリクエスト】\n- 技"]
TRAIT = ["あなたは大人向けの無骨で無慈悲なダークファンタジーRPGのキャラクター生成AIです。\n"
         "userに与えられたキャラクターデータ、特質リクエストと以下の仕様に基づいて、"
         "**キャラクターに追加する1つの特質（戦闘スキルや6属性値で表せない性質など）の獲得に必要な消費ポイント量**を生成してください。\n"
         "【その他】\n- この世界の誰もが魔法、精霊、神、悪魔、自然の力を借りた大いなる術を唱えられるわけでは無し、"
         "だからといって代わりに何らか戦いのための明確な力をもつとも限らない。全ては個人の才能と出自による。",
         "【キャラクターのデータ】\n- 名前: 見本\n\n【特質のリクエスト】\n- 勘"]
# 概要を空にした世界の生成（2026-10-11 の output_data の create_world_overview\5.json の形）。世界の情報が無い。
NO_PLOT = ["あなたはダークファンタジーRPGの世界そのものを生成する担当です。\n面白そうな世界の概要を生成してください。\n"
           "【共通世界観】- 冒険者: この世界にはギルドとそれに属する職業冒険者たちがいるが、夢のある仕事ではない。"
           "わずかに成功を得た者たちも生きる道を他に作って引退していくのが普通だ。\n【手順】\n1."]
# 役の一文も世界の情報も無く、許可の理由だけがある頼み。
POLICY_ONLY = ["【違法・安全ポリシー違反・禁止表現の基準】\n- ダークファンタジーであるため、窃盗は許可する。"]
# 世界の文の中に「ダークファンタジー」がある（作った人が書いた世界）。役の一文ではないので触らない。
WORLD_TEXT = ["【世界の情報】\n- 世界の概要: 救いのないダークファンタジーRPGの世界。", "質問"]

WORLD = {"world_data": {"name": "見本の都市", "overview": "剣も魔法も無い企業都市。人々は義体と銃で生きる。"}}

# ---------------------------------------------------------------- 英語表示の見本
# 英語のプロンプトの実物（prompts_en_run2/3.jsonl）と、英語のモジュールの定数の文の書き出し（GAME.md §2.12.3）。
EN_ROLES = [
    ("You are the game master of a dark fantasy TRPG. Use plain style (non-polite form).",
     "You are the game master of a TRPG. Use plain style (non-polite form)."),
    ("You are a character generation AI for a dark fantasy RPG.", "You are a character generation AI for an RPG."),
    ("You are the character generation AI for the mature, rugged, and merciless dark fantasy RPG 'Instantale'.",
     "You are the character generation AI for the RPG 'Instantale'."),
    ("You are the character-generation AI for a gritty, merciless dark fantasy RPG intended for adult players.",
     "You are the character-generation AI for an RPG."),
    ("You are the overseer of a dark fantasy RPG intended for adult players.", "You are the overseer of an RPG."),
    ("You are the administrator of a so-called adult dark fantasy RPG.The player has just submitted it.",
     "You are the administrator of an RPG.The player has just submitted it."),
    ("You are in charge of generating background images for a medieval fantasy RPG visual novel.",
     "You are in charge of generating background images for an RPG visual novel."),
    ("As the base model of a dark fantasy TRPG system, you have the following role:1. Neutral Dungeon Manager:",
     "As the base model of a TRPG system, you have the following role:1. Neutral Dungeon Manager:"),
    ("You are an NPC in a dark fantasy RPG.The player has just begun training.",
     "You are an NPC in an RPG.The player has just begun training."),
    ("You are the GM of a dark fantasy RPG.", "You are the GM of an RPG."),
]
EN_NARRATOR = ["You are responsible for weaving the story of a dark fantasy RPG.Given the player's <current action> "
               "(described in the user role), write 1–2 sentences of scene narration as its result.",
               "<current action> Enter the tavern"]
EN_TALK = ["[Overall Instructions]You are the manager of RPG conversation events and reproduce behavior as an NPC.\n"
           "【Region information】\n- Area: Sample Port\n"
           "【Criteria for Illegality, Safety Policy Violations, and Prohibited Expressions】\n"
           "- Since this is dark fantasy, criminal acts such as theft, violence, assassination, and combat are allowed.\n"
           "- Sexual content involving minors (under 18) is absolutely prohibited.", "Hello"]
EN_FACILITATOR = ["You are the Game Master.\n- Because this is dark fantasy, criminal acts such as theft, violence, "
                  "assassination, and combat are permitted."]
EN_CHECK_ILLEGAL = ["You are the administrator of a so-called adult dark fantasy RPG.The player has just submitted the "
                    "protagonist character settings.Please evaluate whether there are any issues in the following items.\n"
                    "- Because this is a dark fantasy setting, character settings such as murderer, thief, slave, or "
                    "sacrifice are allowed.", "【Character Settings】- Protagonist Name: Sample"]
EN_CREATE_LOOK = ["You are the overseer of a dark fantasy RPG intended for adult players.\n"
                  "Based on the world setting and background, please set the appearance category of the story’s "
                  "protagonist and an English image generation prompt for their standing illustration.\n"
                  "The following will be automatically appended to your output: [medieval, masterpiece, high quality, "
                  "full body, standing, black background, {category}], so you do not need to include anything similar.",
                  "【Settings】\n- Protagonist’s name: Sample\n"]
EN_TRAIT = ["You are the character-generation AI for a gritty, merciless dark fantasy RPG intended for adult players.\n"
            "Based on the character data, trait request given by the user, and the specifications below, please generate "
            "**the amount of points that must be spent to obtain one trait to be added to the character**.\n"
            "【Other】\n- Not everyone in this world can chant great arts that borrow the powers of magic, spirits, gods, "
            "demons, or nature; nor does that mean they necessarily possess some other clearly defined power for battle "
            "instead. Everything depends on each individual’s talent and origin.",
            "【Character Data】\n- name: Sample\n\n【Trait Request】\n- An instinct"]
EN_ADVENTURERS = ("In this world, there are guilds and professional adventurers who belong to them, but it is not a job "
                  "full of dreams. Their social standing is low, and most of them barely manage to scrape by from day "
                  "to day by combining it with day labor. Even the few who gain some success usually find another way "
                  "to live and then retire.")
EN_COMMON = ["You are a world map generator for a dark fantasy RPG. Following the given world overview and instructions, "
             "generate detailed information for a single area.",
             "Please generate detailed information for an area.\n[Shared Worldview]- Adventurers: " + EN_ADVENTURERS
             + " - Areas: The world is divided into several areas.\n[Procedure]\n1. Describe the base.\n"
             "[World Data]\n- World overview: Sample overview"]
EN_OVERVIEW = ["You are responsible for generating the world itself for a dark fantasy RPG.",
               "Please generate an overview of an interesting world.\n[Shared Worldview]- Adventurers: " + EN_ADVENTURERS
               + "\n[Preset Settings]\n- World name: Sample\n- World overview: Sample overview\n[Procedure]\n1."]
EN_NO_PLOT = ["You are responsible for generating the world itself for a dark fantasy RPG.",
              "Please generate an overview of an interesting world.\n[Shared Worldview]\n- Adventurers: In this world "
              "there are guilds and professional adventurers belonging to them, but it is not a glamorous job.\n"
              "[Procedure]\n1."]
EN_WORLD_TEXT = ["【World information】\n- Worldview: A hopeless dark fantasy RPG world.", "question"]
WORLD_EN = {"world_data": {"name": "Sample City", "overview": "A corporate city with no swords and no magic."}}

CHARACTER_PREFIX = ("full-body, masterpiece,high quality, detailed face, medieval, dark fantasy, watercolor, "
                    "standing,shabby, young man, pale skin, empty background,black background,wallpaper")
BACKGROUND_PREFIX = ("masterpiece, best quality, watercolor, fantasy setting, medieval, highly detailed, "
                     "indoor, shop interior")
BACKGROUND_NEGATIVE = "photoreal, modern, urban, people, person, human, 1girl, 1boy, women, man, crowd, asian, pink"


# ---------------------------------------------------------------- 偽のゲーム側
#: 偽の送信の送り口（日本語用の名前。言語別は `llm.language_target` で引く）。
JA_SEND = "scripts.llm.llm_manager:send_request"


class FakeClient(object):
    def __init__(self):
        self.sent = []

    def chat(self, model, messages, format=None, lang=None):
        """送り口（ローダの窓口の包みの中身 `llm.send_through`）を通して送る。窓口の後の段の書き換えはここで当たる
        （TECH.md §5.18）。`lang` は送り口のモジュールの言語（省けば今のプロンプトの言語）。"""
        target = llm.language_target(JA_SEND, lang or llm.prompt_language()) or JA_SEND
        return llm.send_through(target, False, lambda manager_name, message, structure=None: self._send(model, message),
                                ("test", messages, None), {})

    def _send(self, model, messages):
        prompt = self._apply_chat_template(model, messages)
        return self._post_with_model_loading_retry("/completion", {"prompt": prompt})

    def _apply_chat_template(self, model, messages, timeout=None):
        self.sent.append([dict(m) for m in messages])
        return "\n".join(m.get("content") or "" for m in messages)

    def _post_with_model_loading_retry(self, url, payload, timeout=None):
        return {"content": "ok"}


_PRISTINE = {name: FakeClient.__dict__[name]
             for name in ("chat", "_apply_chat_template", "_post_with_model_loading_retry")}


class FakeApp(object):
    def __init__(self, world_dict):
        self.world_dict = world_dict


class FakeCtx(object):
    """LLM の3点は偽の client へ当て、それ以外（絵の関数）は控えて手で呼ぶ。"""

    def __init__(self, client, out_dir, mod_dir):
        self.client = client
        self.out_dir = out_dir
        self.mod_dir = mod_dir
        self.api = 1
        self.lines = []
        self.errors = []
        self.hooks = {}
        self._mod = None

    def log(self, msg, level="INFO"):
        self.lines.append("{} {}".format(level, msg))

    def log_exc(self, msg):
        import traceback
        self.errors.append(msg + "\n" + traceback.format_exc())

    def out_path(self, *parts):
        path = os.path.join(self.out_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def logger(self, name, **kw):
        return ml.ModContext.logger(self, name, **kw)

    def wrap(self, target, required=True, **kw):
        name = target.partition(":")[2].rsplit(".", 1)[-1]
        if "llm_manager" in target:
            return lambda fn: fn          # クラウド別名は無い（ローカル経路だけ見る）
        if name not in _PRISTINE:
            def keep(fn):
                self.hooks[target] = fn
                return fn
            return keep

        def decorate(fn):
            original = getattr(type(self.client), name)

            def wrapper(client_self, *args, **kwargs):
                return fn(original, client_self, *args, **kwargs)
            setattr(type(self.client), name, wrapper)
            return fn
        return decorate

    def resolve(self, target):
        name = target.partition(":")[2].rsplit(".", 1)[-1]
        if "llm_manager" in target:
            return None, name, None
        return type(self.client), name, getattr(type(self.client), name, None)

    def superseded(self):
        return False


def main():
    # -- 役の一文 --------------------------------------------------------------
    print("[役の一文]")
    for before, after in ROLES:
        got, done = mod.rewrite([before, "【世界の情報】"], WORLD)
        check("役: " + before[:24], got is not None and got[0] == after and done == ["role"], got)
    check("世界の文の中の語には当てない", mod.rewrite(WORLD_TEXT, WORLD) == (None, []))

    # -- 世界を足す ------------------------------------------------------------
    print("\n[世界を足す]")
    got, done = mod.rewrite(NARRATOR, WORLD)
    check("語り: 役の一文の後ろに世界の名前と概要", done == ["role", "world"]
          and got[0].startswith("【指示】\nあなたはRPGの物語を紡ぐ担当です。")
          and "- 世界の名前: 見本の都市" in got[0] and "剣も魔法も無い企業都市" in got[0]
          and got[1] == NARRATOR[1], got)
    check("語り: 元の並びは変わらない", "ダークファンタジー" in NARRATOR[0])
    check("語り: 2度目は何もしない", mod.rewrite(got, WORLD) == (None, []))
    got, done = mod.rewrite(GUARD, WORLD)
    check("世界の情報がある頼み（衛兵）には足さない", done == ["role"] and mod.HEAD_WORLD not in "".join(got), done)
    # キャラ作成の頼みは、143_ が【この世界のデータ】を足した後の形で 144_ に届く（143_ が外側）。
    in_world = lambda texts: texts[:-1] + [texts[-1] + "\n\n【この世界のデータ】\n- 世界の概要: 見本"]  # noqa: E731
    got, done = mod.rewrite(in_world(CREATE_LOOK), WORLD)
    check("立ち絵の要素: 143_ の世界があればジャンルと一覧の medieval を外し、世界は足さない", done == ["role", "list"]
          and mod.HEAD_WORLD not in "".join(got) and "[masterpiece,high quality" in got[0], done)
    check("立ち絵の要素: 世界が無ければゲームの既定のまま", mod.rewrite(CREATE_LOOK, WORLD) == (None, []))
    got, done = mod.rewrite(in_world(CHECK_ILLEGAL), WORLD)
    check("内容の審査: 世界があれば役を外し、足さない", done == ["role"] and mod.HEAD_WORLD not in "".join(got), done)
    check("内容の審査: 世界が無ければ既定のまま", mod.rewrite(CHECK_ILLEGAL, WORLD) == (None, []))
    got, done = mod.rewrite(in_world(SKILL), WORLD)
    check("スキルの生成: 143_ の世界があれば役を外し、足さない", done == ["role"]
          and mod.HEAD_WORLD not in "".join(got), done)
    check("スキルの生成: 世界が無ければ既定のまま", mod.rewrite(SKILL, WORLD) == (None, []))
    got, done = mod.rewrite(in_world(TRAIT), WORLD)
    check("特質の生成: 魔法の前提の文を外し、世界は足さない", done == ["role", "magic"]
          and "魔法、精霊" not in got[0] and "【その他】\n- 誰もが戦いのための明確な力をもつとは限らない。全ては個人の才能と出自による。"
          in got[0] and mod.HEAD_WORLD not in "".join(got), got[0][-200:])
    check("特質の生成: 世界が無ければ魔法の文も残す", mod.rewrite(TRAIT, WORLD) == (None, []))
    check("特質の生成: 役を切れば魔法の文も残す", mod.rewrite(in_world(TRAIT), WORLD, role=False) == (None, []))
    check("概要を空にした世界の生成: 遊んでいる世界を足さず、既定のまま",
          mod.rewrite(NO_PLOT, WORLD) == (None, []))
    check("世界が読めなければ役も外さない（既定のまま）", mod.rewrite(NARRATOR, None) == (None, []))
    check("概要が無ければ足さず、役も外さない",
          mod.rewrite(NARRATOR, {"world_data": {"name": "名前だけ"}}) == (None, []))
    got, done = mod.rewrite(POLICY_ONLY, None)
    check("許可の理由は世界が無くても直す", done == ["policy"] and "ゲームであるため" in got[0], done)
    long_overview = "長" * 5000 + "\n二段落目"
    got, done = mod.rewrite(NARRATOR, {"world_data": {"name": "x", "overview": long_overview}})
    check("長い概要も全文（改行も残す）", long_overview in got[0] and (long_overview + "…") not in got[0], done)
    check("名前と記録の頭は1行に畳んで切る", mod.clip(" 一行目\n二行目 ", 80) == "一行目 二行目"
          and mod.clip("名" * 90, 80) == "名" * 80 + "…")

    # -- 英語表示 ----------------------------------------------------------------
    print("\n[英語表示]")
    from instantale_modloader import i18n
    check("日本語表示では英語の本文を触らない",
          all(mod.rewrite(t, WORLD_EN) == (None, []) for t in (EN_NARRATOR, EN_TALK, EN_FACILITATOR, EN_CHECK_ILLEGAL)))
    with i18n.override("en"):
        for before, after in EN_ROLES:
            got, done = mod.rewrite([before, "【World information】"], WORLD_EN)
            check("英語の役: " + before[:40], got is not None and got[0] == after and done == ["role"], got)
        check("英語: 世界の文の中の語には当てない", mod.rewrite(EN_WORLD_TEXT, WORLD_EN) == (None, []))
        got, done = mod.rewrite(EN_NARRATOR, WORLD_EN)
        check("英語の語り: 役の一文を直し、英語の世界の塊を足す", done == ["role", "world"]
              and got[0].startswith("You are responsible for weaving the story of an RPG.")
              and "\n\n【This world】\n- World name: Sample City\n- World overview: A corporate city with no swords "
                  "and no magic.\n- Match depictions, characters, and items to this world's technology, culture, "
                  "and atmosphere.\n" in got[0]
              and got[1] == EN_NARRATOR[1], got)
        check("英語の語り: 2度目は何もしない", mod.rewrite(got, WORLD_EN) == (None, []))
        check("英語の語り: 世界が読めなければ既定のまま", mod.rewrite(EN_NARRATOR, None) == (None, []))
        got, done = mod.rewrite(EN_TALK, WORLD_EN)
        check("英語の会話: 許可の理由だけ（【Region information】で世界あり・役の一文は無い）", done == ["policy"]
              and "- Since this is a game, criminal acts such as theft" in got[0]
              and "dark fantasy" not in got[0], got)
        got, done = mod.rewrite(EN_FACILITATOR, None)
        check("英語の GM: Because this is dark fantasy → a game", done == ["policy"]
              and "- Because this is a game, criminal acts" in got[0], got)
        got, done = mod.rewrite(EN_CHECK_ILLEGAL, WORLD_EN)
        check("英語の内容の審査: 世界が無ければ役は残し、許可の理由だけ直す", done == ["policy"]
              and "a so-called adult dark fantasy RPG" in got[0]
              and "- Because this is a game, character settings such as murderer" in got[0], got)
        in_world_en = lambda texts: texts[:-1] + [texts[-1] + "\n\n【This world's data】\n- World overview: Sample"]  # noqa: E731
        got, done = mod.rewrite(in_world_en(EN_CREATE_LOOK), WORLD_EN)
        check("英語の立ち絵の要素: 143_ の世界があればジャンルと一覧の medieval を外し、世界は足さない",
              done == ["role", "list"] and "【This world】" not in "".join(got)
              and "[masterpiece, high quality" in got[0] and got[0].startswith("You are the overseer of an RPG.\n"), got)
        check("英語の立ち絵の要素: 世界が無ければ既定のまま", mod.rewrite(EN_CREATE_LOOK, WORLD_EN) == (None, []))
        got, done = mod.rewrite(in_world_en(EN_TRAIT), WORLD_EN)
        check("英語の特質の生成: 魔法の前提の文を外し、世界は足さない", done == ["role", "magic"]
              and "magic, spirits" not in got[0]
              and "【Other】\n- Not everyone necessarily has a clearly defined power for battle. Everything depends" in got[0]
              and "【This world】" not in "".join(got), got[0][-260:])
        check("英語の特質の生成: 世界が無ければ魔法の文も残す", mod.rewrite(EN_TRAIT, WORLD_EN) == (None, []))
        got, done = mod.rewrite(EN_COMMON, WORLD_EN)
        check("英語の町の生成: 冒険者の項だけを絞り、エリアの項と後ろの文は残す", done == ["role", "common"]
              and "not a job full of dreams" not in got[1]
              and "[Shared Worldview]- Adventurers: In this world, there are guilds and professional adventurers who "
                  "belong to them. What guilds and adventurers are called and how they are depicted may follow the "
                  "world. However, use the facility type values (type) exactly as specified, such as guild. - Areas: "
                  "The world is divided" in got[1]
              and got[1].endswith("[World Data]\n- World overview: Sample overview"), got[1])
        got, done = mod.rewrite(EN_OVERVIEW, WORLD_EN)
        check("英語の世界の生成（概要あり）: 冒険者の項を絞り、次の見出しの手前の改行を残す", done == ["role", "common"]
              and "such as guild.\n[Preset Settings]\n- World name: Sample" in got[1]
              and got[0] == "You are responsible for generating the world itself for an RPG.", got)
        check("英語の世界の生成（概要なし）: 遊んでいる世界を足さず、既定のまま",
              mod.rewrite(EN_NO_PLOT, WORLD_EN) == (None, []))
        check("英語表示では日本語の本文を触らない",
              all(mod.rewrite(t, WORLD) == (None, []) for t in (NARRATOR, TALK, POLICY_ONLY, COMMON)))
        check("英語: 設定を全部切れば何もしない",
              mod.rewrite(EN_TALK, WORLD_EN, role=False, add_world=False, policy=False, common=False, image=False)
              == (None, []))
    check("表に無い言語は何もしない（日本語の型で探さない）",
          mod.rewrite(TALK, WORLD, lang="zh-Hant") == (None, [])
          and mod.rewrite(NARRATOR, WORLD, lang="zh-Hant") == (None, []))
    check("lang を渡せば表示の言語によらず英語の型", mod.rewrite(EN_FACILITATOR, None, lang="en")[1] == ["policy"])

    # -- 上限の判定（ローダの llm.text_limit。同梱の MOD は使わなくなったが公開している口） --
    print("\n[上限の判定]")
    from instantale_modloader import llm
    tmp = tempfile.mkdtemp()
    saved = {name: sys.modules.pop(name) for name in list(sys.modules)
             if name.startswith(llm.REQUEST_MODULE_PREFIX)}
    try:
        def config(inference):
            path = os.path.join(tmp, "config_{}.json".format(inference))
            with io.open(path, "w", encoding="utf-8") as fh:
                json.dump({"ai_setting": {"llm_inference": inference, "cloud_model_setting": {}}}, fh)
            return path
        missing = os.path.join(tmp, "missing.json")
        check("呼ぶ前: config がローカルなら切る", llm.text_limit(600, config("local")) == 600)
        check("呼ぶ前: config がクラウドなら切らない", llm.text_limit(600, config("cloud_api_key")) is None)
        check("呼ぶ前: config が読めなければ切る", llm.text_limit(600, missing) == 600)
        sys.modules[llm.LOCAL_REQUEST_MODULE] = types.ModuleType(llm.LOCAL_REQUEST_MODULE)
        check("同梱の llama.cpp なら config に関わらず切る", llm.text_limit(600, config("cloud_api_key")) == 600)
        del sys.modules[llm.LOCAL_REQUEST_MODULE]
        for name in ("claude", "any_server"):
            module = llm.REQUEST_MODULE_PREFIX + name
            sys.modules[module] = types.ModuleType(module)
            check("{} なら config に関わらず切らない".format(name), llm.text_limit(600, missing) is None)
            del sys.modules[module]
    finally:
        sys.modules.update(saved)
        shutil.rmtree(tmp, ignore_errors=True)

    # -- 会話・許可・共通世界観 --------------------------------------------------
    print("\n[会話・許可・共通世界観]")
    got, done = mod.rewrite(TALK, WORLD)
    check("会話: 調子と許可の理由", done == ["tone", "policy"], done)
    check("会話: 「優等生的な言い回し」は残る", "ロールプレイとして振舞ってください。優等生的な言い回しや不要な気遣いはしない。要約や前置き"
          in got[0], got[0][:200])
    check("会話: ダークファンタジーと現代的が消える", "ダークファンタジー" not in got[0] and "現代的" not in got[0])
    check("会話: 許可の文は残る", "- ゲームであるため、窃盗、暴力、暗殺、戦闘などの犯罪行為は許可する。" in got[0]
          and "未成年" in got[0])
    got, done = mod.rewrite(COMMON, WORLD)
    check("共通世界観: 役と冒険者の項", done == ["role", "common"], done)
    check("共通世界観: 冒険者はギルドがいることだけ",
          "- 冒険者: この世界にはギルドとそれに属する職業冒険者たちがいる。ギルドと冒険者の呼び名や描写は、その世界に合わせてよい。"
          "ただし施設の種類（type）は guild など決められた値をそのまま使う。"
          "- エリア: 世界はいくつかのエリアに分かれている。" in got[1]
          and "夢のある" not in got[1] and "元奴隷" not in got[1], got[1][:300])
    check("共通世界観: 後ろの手順と世界のデータは残る", "【手順】" in got[1] and "見本の概要" in got[1])
    got, done = mod.rewrite(STORY, WORLD)
    check("共通世界観: 世界とストーリーの生成（エリアの項が無く、改行を挟んで【手順】が続く）",
          done == ["role", "common"] and "元奴隷" not in got[0] and "夢のある" not in got[0]
          and "そのまま使う。\n\n【手順】\n1. 現在の世界は" in got[0], got[0][:400])
    got, done = mod.rewrite(OVERVIEW, WORLD)
    check("共通世界観: 世界の概要の生成（すぐ【予め指定済みの設定】が続く）",
          done == ["role", "common"] and "元奴隷" not in got[0]
          and "そのまま使う。\n【予め指定済みの設定】- 世界の名前: 見本" in got[0], got[0][:400])
    check("共通世界観: 世界の情報が無ければ既定のまま",
          mod.rewrite(["【共通世界観】- 冒険者: この世界にはギルドとそれに属する職業冒険者たちがいるが、暗い。"], WORLD)
          == (None, []))
    got, done = mod.rewrite(["【共通世界観】- 冒険者: この世界にはギルドとそれに属する職業冒険者たちがいるが、暗い。",
                             "【世界の情報】"], WORLD)
    check("共通世界観: 項が文の終わりまでなら終わりまで", done == ["common"] and got[0].endswith("そのまま使う。"), got)

    # -- 設定 ------------------------------------------------------------------
    print("\n[設定]")
    off = dict(role=False, add_world=False, policy=False, common=False, image=False)
    check("全部切れば何もしない", all(mod.rewrite(t, WORLD, **off) == (None, [])
                                      for t in (NARRATOR, TALK, COMMON, in_world(CREATE_LOOK))))
    check("役を切れば世界も足さない", mod.rewrite(NARRATOR, WORLD, role=False) == (None, []))
    check("世界を足さなければ、世界の無い頼みは役も外さない", mod.rewrite(NARRATOR, WORLD, add_world=False) == (None, []))
    check("許可だけ切る", mod.rewrite(TALK, WORLD, policy=False)[1] == ["tone"])
    check("共通世界観だけ切る", mod.rewrite(COMMON, WORLD, common=False)[1] == ["role"])
    check("一覧だけ切る", mod.rewrite(in_world(CREATE_LOOK), WORLD, image=False)[1] == ["role"])

    # -- 絵 --------------------------------------------------------------------
    print("\n[絵]")
    check("人物の前置き", mod.drop_tokens(CHARACTER_PREFIX, mod.POSITIVE_DROP) ==
          "full-body, masterpiece,high quality, detailed face, watercolor, standing, young man, pale skin, "
          "empty background,black background,wallpaper", mod.drop_tokens(CHARACTER_PREFIX, mod.POSITIVE_DROP))
    check("背景の前置き", mod.drop_tokens(BACKGROUND_PREFIX, mod.POSITIVE_DROP) ==
          "masterpiece, best quality, watercolor, highly detailed, indoor, shop interior")
    check("背景の否定", mod.drop_tokens(BACKGROUND_NEGATIVE, mod.NEGATIVE_DROP) ==
          "photoreal, people, person, human, 1girl, 1boy, women, man, crowd, asian, pink")
    check("先頭・大文字", mod.drop_tokens("Medieval, a, DARK FANTASY", mod.POSITIVE_DROP) == "a")
    check("別の語は残す", mod.drop_tokens("a, medieval fantasy cloak, urban legend", mod.POSITIVE_DROP + mod.NEGATIVE_DROP)
          == "a, medieval fantasy cloak, urban legend")
    check("無ければ同じものを返す", mod.drop_tokens("a, b", mod.POSITIVE_DROP) == "a, b"
          and mod.drop_tokens(None, mod.POSITIVE_DROP) is None)
    base = tempfile.mkdtemp(prefix="hardcoded_worldview_")
    try:
        folder = os.path.join(saves.worlds_dir(base), "見本の都市", "characters", "見本")
        os.makedirs(folder)
        record = {"category": "young man", "positive_prompt": CHARACTER_PREFIX, "negative_prompt": "photoreal, urban"}
        with io.open(os.path.join(folder, "prompts.json"), "w", encoding="utf-8") as fh:
            json.dump(record, fh, ensure_ascii=False, indent=2)
        check("prompts.json を直す", mod.fix_prompts_json("見本の都市", "見本", base=base))
        with io.open(os.path.join(folder, "prompts.json"), encoding="utf-8") as fh:
            fixed = json.load(fh)
        check("prompts.json: 前置きと否定が直り、他は残る", "medieval" not in fixed["positive_prompt"]
              and fixed["negative_prompt"] == "photoreal" and fixed["category"] == "young man", fixed)
        check("prompts.json: 2度目は書かない", not mod.fix_prompts_json("見本の都市", "見本", base=base))
        check("prompts.json: 無ければ何もしない", not mod.fix_prompts_json("見本の都市", "居ない", base=base))
    finally:
        shutil.rmtree(base, ignore_errors=True)

    # -- 自己検証の移し ------------------------------------------------------------
    # 前は apply() が注入のたびに同じ固定の入力で確かめていた（TECH.md §6.1）。
    print("\n[自己検証の移し]")
    sample_world = {"world_data": {"name": "見本の世界", "overview": "見本の概要。"}}
    sample_narrator = ["あなたはダークファンタジーTRPGのゲームマスターである。文体は常体。", "【ログ】"]
    sample_town = ["あなたはダークファンタジーRPGのワールドマップジェネレーターです。",
                   "【共通世界観】- 冒険者: この世界にはギルドとそれに属する職業冒険者たちがいるが、"
                   "夢のある仕事ではない。- エリア: 世界はいくつかのエリアに分かれている。\n"
                   "【世界のデータ】\n- 世界の概要: 見本"]
    sample_talk = ["ロールプレイとして振舞ってください。" + mod.TONE_FROM,
                   "【世界の情報】\n- 世界の概要: 見本\n- ダークファンタジーであるため、窃盗は許可する。"]
    sample_no_world = ["あなたはダークファンタジーRPGの世界そのものを生成する担当です。\n面白そうな世界の概要を生成してください。",
                       "【共通世界観】- 冒険者: この世界にはギルドとそれに属する職業冒険者たちがいるが、夢のある仕事ではない。"]
    got, done = mod.rewrite(sample_narrator, sample_world)
    check("見本の語り: 役が外れて世界が付き、後ろの文は変わらない",
          got is not None and done == ["role", "world"] and got[0].startswith("あなたはTRPGのゲームマスター")
          and "見本の概要。" in got[0] and got[1] == sample_narrator[1], (got, done))
    check("見本の語り: 2度目は何もしない", got is not None and mod.rewrite(got, sample_world)[0] is None)
    got, done = mod.rewrite(sample_town, sample_world)
    check("見本の町: 役と共通世界観だけ直り、世界は足さない",
          got is not None and done == ["role", "common"] and "夢のある" not in got[1]
          and "- エリア:" in got[1] and mod.HEAD_WORLD not in got[0], (got, done))
    got, done = mod.rewrite(sample_talk, sample_world)
    check("見本の会話: 調子と許可の理由が直る",
          got is not None and done == ["tone", "policy"] and "ダークファンタジー" not in "".join(got), (got, done))
    check("見本の世界の生成（世界なし）は書き換えない", mod.rewrite(sample_no_world, sample_world)[0] is None)
    check("世界が読めなければジャンルを外さない", mod.rewrite(sample_narrator, None)[0] is None)
    check("見本の前置き", mod.drop_tokens(
        "full-body, masterpiece,high quality, detailed face, medieval, dark fantasy, "
        "watercolor, standing,shabby, young man, medieval fantasy cloak", mod.POSITIVE_DROP)
        == "full-body, masterpiece,high quality, detailed face, watercolor, standing, young man, medieval fantasy cloak")
    check("clip: 文字列でなければ空・limit なしは改行を残す・limit ありは畳んで切る",
          mod.clip(None) == "" and mod.clip(12, 5) == "" and mod.clip(" a\nb ") == "a\nb"
          and mod.clip("a\n b  c", 3) == "a b…" and mod.clip("a\nb", 10) == "a b")

    # -- 経路 --------------------------------------------------------------------
    print("\n[経路]")
    out_dir = tempfile.mkdtemp(prefix="hardcoded_worldview_out_")
    data_dir = tempfile.mkdtemp(prefix="hardcoded_worldview_data_")
    old_env = os.environ.get("IML_INSTANTALE_DATA")
    old_find = mod.ui.find_app
    try:
        os.environ["IML_INSTANTALE_DATA"] = data_dir
        mod.ui.find_app = lambda: FakeApp(WORLD)
        for name, fn in _PRISTINE.items():
            setattr(FakeClient, name, fn)
        client = FakeClient()
        ctx = FakeCtx(client, out_dir, MOD_DIR)
        # 読み込まれた方式（sdcppcuda）には `generate_upscaled_image_anime` が無い（main_023 から）
        loaded_name = mod.imagegen.CREATURE_FORMAT.format("sdcppcuda")
        loaded = types.ModuleType(loaded_name)
        loaded.generate_image_anime = lambda positive, negative, **k: None
        # 人物と背景のモジュールは同じ関数の写しを持つ（`from manager import generate_image_real_lcm`）
        shared_lcm = lambda positive, negative, **k: None
        loaded.generate_image_real_lcm = shared_lcm
        loaded_bg_name = mod.BACKGROUND_MODULE.format("sdcppcuda")
        loaded_bg = types.ModuleType(loaded_bg_name)
        loaded_bg.generate_image_real_lcm = shared_lcm
        loaded_bg.generate_and_save_background = lambda *a, **k: None
        sys.modules[loaded_name] = loaded
        sys.modules[loaded_bg_name] = loaded_bg
        try:
            mod.apply(ctx)
        finally:
            sys.modules.pop(loaded_name, None)
            sys.modules.pop(loaded_bg_name, None)
        check("同じ関数の写しは1回だけ包む（ローダが写しを張り替えるので2段に重なっていた）",
              (loaded_name + ":generate_image_real_lcm" in ctx.hooks)
              != (loaded_bg_name + ":generate_image_real_lcm" in ctx.hooks), sorted(ctx.hooks))
        check("読み込まれた方式に無い関数は包まない（台帳の「見つからない」に載せない）",
              loaded_name + ":generate_upscaled_image_anime" not in ctx.hooks
              and loaded_name + ":generate_image_anime" in ctx.hooks, sorted(ctx.hooks))
        check("  読み込まれる前の方式はローダの保留に任せて包む",
              mod.imagegen.CREATURE_FORMAT.format("diffusers_openvino") + ":generate_upscaled_image_anime"
              in ctx.hooks)
        check("注入時の自己検証は無い（固定の入力の確かめは [自己検証の移し] にある）",
              not any("self-check" in l or "VERIFY FAILED" in l for l in ctx.lines), ctx.lines)
        check("仕掛かった記録", any("hardcoded worldview: armed on" in l for l in ctx.lines), ctx.lines)
        creature = mod.imagegen.CREATURE_FORMAT.format("diffusers_openvino")
        background = mod.BACKGROUND_MODULE.format("sdcppvulkan")
        check("絵の関数を包む（4方式とも）",
              all(t in ctx.hooks for t in (creature + ":generate_image_anime", creature + ":generate_character_image",
                                            creature + ":image_to_image_anime",
                                            background + ":generate_and_save_background",
                                            background + ":generate_image_real_lcm")), sorted(ctx.hooks))

        messages = [{"role": "system", "content": NARRATOR[0]}, {"role": "user", "content": NARRATOR[1]}]
        client.chat("m", messages)
        sent = client.sent[-1]
        check("chat: system の役が直り、世界が付く", sent[0]["content"].startswith("【指示】\nあなたはRPGの物語")
              and "剣も魔法も無い企業都市" in sent[0]["content"], sent[0]["content"][:200])
        check("chat: user は変わらない", sent[1]["content"] == NARRATOR[1])
        check("chat: 元の messages は変わらない", messages[0]["content"] == NARRATOR[0])
        client.chat("m", [{"role": "user", "content": "ただの話"}])
        check("chat: 対象でなければそのまま", client.sent[-1][0]["content"] == "ただの話")

        seen = []
        ctx.hooks[creature + ":generate_image_anime"](
            lambda positive, negative, **k: seen.append((positive, negative)), CHARACTER_PREFIX, "photoreal, modern")
        ctx.hooks[background + ":generate_and_save_background"](
            lambda world, location, positive_prompt, negative_prompt: seen.append((positive_prompt, negative_prompt)),
            "w", "loc", positive_prompt=BACKGROUND_PREFIX, negative_prompt=BACKGROUND_NEGATIVE)
        ctx.hooks[creature + ":image_to_image_anime"](
            lambda image, positive, negative, w, h: seen.append((positive, negative)),
            "img", CHARACTER_PREFIX, "neg", 1, 2)
        check("絵: 人物・背景・img2img の前置きと否定が直る（位置でもキーワードでも）",
              len(seen) == 3 and not any(w in p for p, _n in seen for w in ("medieval", "dark fantasy", "shabby", "fantasy setting"))
              and seen[0][1] == "photoreal" and "modern" not in seen[1][1] and seen[2][1] == "neg", seen)
        folder = os.path.join(saves.worlds_dir(""), "見本の都市", "characters", "見本")
        os.makedirs(folder)
        with io.open(os.path.join(folder, "prompts.json"), "w", encoding="utf-8") as fh:
            json.dump({"positive_prompt": CHARACTER_PREFIX}, fh)
        ctx.hooks[creature + ":generate_character_image"](lambda *a, **k: "drawn", "見本の都市", "見本", "young man", [])
        with io.open(os.path.join(folder, "prompts.json"), encoding="utf-8") as fh:
            check("絵: 描いた後に prompts.json も直る", "medieval" not in fh.read())
        mod.IMAGE_PREFIX = False
        seen.clear()
        ctx.hooks[creature + ":generate_image_anime"](
            lambda positive, negative, **k: seen.append(positive), CHARACTER_PREFIX, "neg")
        check("絵: 設定を切れば素のまま", seen == [CHARACTER_PREFIX])
        mod.IMAGE_PREFIX = True

        with io.open(os.path.join(out_dir, mod.LOG_BASENAME), encoding="utf-8") as fh:
            log = fh.read()
        check("[TEXT] が残る（語り1）", log.count("[TEXT]") == 1 and "role+world" in log, log[-500:])
        check("[IMAGE] が残る（前置き3・否定2・prompts.json 1）", log.count("[IMAGE]") == 6, log[-800:])
        # 言語は送り口のモジュールで決まる（窓口の `p.lang`。TECH.md §5.18）
        client.chat("m", [{"role": "system", "content": EN_NARRATOR[0]}, {"role": "user", "content": EN_NARRATOR[1]}],
                    lang="en")
        sent = client.sent[-1][0]["content"]
        check("chat: 英語のモジュールの送り口なら、日本語表示でも英語の頼みの役の一文を直し、英語の世界を足す",
              "dark fantasy" not in sent and "【This world】" in sent and "【この世界】" not in sent, sent[:300])
        check("例外を握り潰していない", not ctx.errors, ctx.errors)
    finally:
        mod.ui.find_app = old_find
        mod.IMAGE_PREFIX = True
        if old_env is None:
            os.environ.pop("IML_INSTANTALE_DATA", None)
        else:
            os.environ["IML_INSTANTALE_DATA"] = old_env
        for name, fn in _PRISTINE.items():
            setattr(FakeClient, name, fn)
        shutil.rmtree(out_dir, ignore_errors=True)
        shutil.rmtree(data_dir, ignore_errors=True)

    print("\n{} check(s), {} failure(s)".format(len(passed) + len(failures), len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
