# -*- coding: utf-8 -*-
"""136_cloud_model_override をゲーム抜きで通す。

    python tools/tests/test_cloud_model_override.py

見るのは MOD が自分で決めている所だけ:
送信の1点（`SyncAPIClient.post`）で本文の写しを直すこと、宛先が本家でなければ触らないこと、
差し替え先が断る引数の直し（OpenAI の effort / max_tokens、Claude の sampling・thinking・
tool_choice・effort）。SDK そのものは読み込まない。
"""
import importlib.util
import io
import json
import os
import sys

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)
folder = [n for n in os.listdir(MODS_DIR) if n.endswith("_cloud_model_override")][0]
folder = os.path.join(MODS_DIR, folder)
manifest = json.load(io.open(os.path.join(folder, "mod.json"), encoding="utf-8"))
# ローダと同じくパッケージとして読む（入口が `from . import openai_side` で隣を引くため）。
NAME = "cloud_model_override_under_test"
spec = importlib.util.spec_from_file_location(
    NAME, os.path.join(folder, manifest["entry"]), submodule_search_locations=[folder])
MOD = importlib.util.module_from_spec(spec)
sys.modules[NAME] = MOD
spec.loader.exec_module(MOD)
OA = sys.modules[NAME + ".openai_side"]
CL = sys.modules[NAME + ".claude_side"]
UR = sys.modules[NAME + ".user_role"]
# user role の補いはローダの窓口 `llm.on_request` に載るので、この検査の Ctx では載せずに呼ばれたかだけ控える。
# 中身は末尾で別に確かめる。
UR_INSTALL = UR.install
UR_CALLS = []
UR.install = UR_CALLS.append
for key, spec_ in manifest["settings"].items():
    assert getattr(MOD, key) == spec_["default"], key
    if spec_["type"] == "choice":
        assert spec_["default"] in spec_["values"], key
# 一覧に載せるのはゲームの一覧（main_026 の hud_option の cloud_model_name_list）に無いモデルだけ
GAME_LISTS = {
    "OPENAI_MODEL": ("GPT-", {"gpt-6.1-sol", "gpt-6-sol", "gpt-6-luna", "gpt-6-astra", "gpt-5.6-sol",
                              "gpt-5.6-terra", "gpt-5.6-luna", "gpt-5.5", "gpt-5.4", "gpt-5.4-mini",
                              "gpt-5.4-nano", "gpt-4.1", "gpt-4.1-mini", "gpt-4.1-nano"}),
    "CLAUDE_MODEL": ("Claude ", {"claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-1", "claude-fable-5",
                                 "claude-sonnet-5", "claude-opus-4-8", "claude-opus-4-7", "claude-sonnet-4-6",
                                 "claude-haiku-4-5", "claude-haiku-4-5-20251001"}),
    "GEMINI_MODEL": ("Gemini ", {"gemini-3.1-pro-preview", "gemini-3.5-flash", "gemini-3-flash-preview",
                                 "gemini-3.1-flash-lite", "gemma-4-31b-it", "gemma-4-26b-a4b-it"}),
}
assert set(GAME_LISTS) == set(MOD.MODEL_LISTS)
for key, (head, game) in GAME_LISTS.items():
    spec_ = manifest["settings"][key]
    # off 以外すべてに表示名（Claude Haiku 5.5 の形）を付ける
    named = set(spec_["value_labels"])
    assert named == set(spec_["values"]) - {MOD.OFF}, (key, set(spec_["values"]) ^ named)
    assert all(label.startswith(head) for label in spec_["value_labels"].values()), key
    assert spec_["values"][0] == MOD.OFF and spec_["default"] == MOD.OFF, key
    assert not set(spec_["values"]) & game, (key, set(spec_["values"]) & game)
for name in ("gpt-6.3-astra", "gpt-6.1-terra"):
    assert name in manifest["settings"]["OPENAI_MODEL"]["values"], name
for name in ("claude-fable-5-2", "claude-opus-5-6", "claude-sonnet-5-6"):
    assert name in manifest["settings"]["CLAUDE_MODEL"]["values"], name
assert "gemini-helium" in manifest["settings"]["GEMINI_MODEL"]["values"]
# 提供元が公式に終えたモデルは載せない
RETIRED = {"gemini-4-argon"}
for key in GAME_LISTS:
    assert not set(manifest["settings"][key]["values"]) & RETIRED, key


class Ctx(BaseCtx):
    generation = "gen1"
    mod_dir = folder
    # 本物の `ctx.mod_name` と同じく mod のフォルダ名（窓口に名乗る持ち主）
    mod_name = os.path.basename(folder)

    def __init__(self):
        self.hooks = {}
        self.lines = []
        self.ready = []

    def on_ready(self, fn, *, key=None, **kwargs):
        self.ready.append((key, fn))
        return True

    def log(self, text, level="INFO"):
        self.lines.append(text)


class Client(object):
    def __init__(self, base_url):
        self.base_url = base_url


def orig(self, path, *args, **kwargs):
    return kwargs["body"]


OPENAI = Client("https://api.openai.com/v1/")
LOCAL = Client("http://127.0.0.1:8080/v1")

# ---------------------------------------------------------------- 既定: キャッシュは両方オン
# Claude は差し替え先が off でも、キャッシュのために包む
assert (MOD.OPENAI_CACHE, MOD.CLAUDE_CACHE) == ("stable", "5m")
ctx = Ctx()
MOD.apply(ctx)
assert OA.POST in ctx.hooks and CL.POST in ctx.hooks
assert any("cache stable" in line and "cache 5m" in line for line in ctx.lines), ctx.lines

# ここから下の差し替えの検査は、キャッシュを切って本文の形だけを見る（キャッシュは後ろの節）
MOD.OPENAI_CACHE, MOD.CLAUDE_CACHE = "keep", "off"
MOD.OPENAI_CUSTOM = "gpt-6-luna"           # OpenAI は名前を書いたときだけ差し替える
ctx = Ctx()
MOD.apply(ctx)
# Claude 側は差し替えもキャッシュも切っていても包む（文法が大きすぎるときの迂回）
assert OA.POST in ctx.hooks and CL.POST in ctx.hooks
post = ctx.hooks[OA.POST]

body = {"model": "gpt-5", "input": [], "reasoning": {"effort": "minimal"}}
sent = post(orig, OPENAI, "/responses", body=body)
assert sent == {"model": "gpt-6-luna", "input": [], "reasoning": {"effort": "none"}}, sent
assert body["model"] == "gpt-5" and body["reasoning"]["effort"] == "minimal"   # 呼び出し側は変えない

body = {"model": "gpt-5.5", "input": [], "reasoning": {"effort": "none"}}
assert post(orig, OPENAI, "/responses", body=body)["reasoning"] == {"effort": "none"}
assert post(orig, LOCAL, "/responses", body=body) is body                      # 互換サーバーは素通し

sent = post(orig, OPENAI, "/chat/completions",
            body={"model": "gpt-4.1", "messages": [], "max_tokens": 100})
assert sent == {"model": "gpt-6-luna", "messages": [], "max_completion_tokens": 100}, sent

# GPT-6 Astra は none を断るので low へ。GPT-5 以降は temperature 等を外す
fixed = {"model": "gpt-5.5", "input": [], "reasoning": {"effort": "none"}, "temperature": 0.7}
OA.fix(fixed, "gpt-6-astra", "keep", "/responses")
assert fixed == {"model": "gpt-6-astra", "input": [], "reasoning": {"effort": "low"}}, fixed
# 6.2・6.3 の Astra も none を受けない。minimal も low になる
for name in ("gpt-6.2-astra", "gpt-6.3-astra"):
    for value in ("none", "minimal"):
        fixed = {"model": "gpt-5.5", "input": [], "reasoning": {"effort": value}}
        OA.fix(fixed, name, "keep", "/responses")
        assert fixed == {"model": name, "input": [], "reasoning": {"effort": "low"}}, fixed
    fixed = {"model": "gpt-5.5", "input": [], "reasoning": {"effort": "none"}}
    OA.fix(fixed, name, "high", "/responses")
    assert fixed["reasoning"] == {"effort": "high"}, fixed
fixed = {"model": "gpt-5", "reasoning": {"effort": "minimal"}}
OA.fix(fixed, "gpt-6-sol", "keep", "/responses")
assert fixed["reasoning"] == {"effort": "none"}, fixed
fixed = {"model": "gpt-4.1", "messages": [], "reasoning_effort": "none"}
OA.fix(fixed, "gpt-6-astra", "keep", "/chat/completions")
assert fixed["reasoning_effort"] == "low", fixed
# GPT-6.1 Sol も none を断る（GPT-6 Sol は受ける）
fixed = {"model": "gpt-5.5", "input": [], "reasoning": {"effort": "none"}}
OA.fix(fixed, "gpt-6.1-sol", "keep", "/responses")
assert fixed["reasoning"] == {"effort": "low"}, fixed
assert OA.generation("gpt-6.1-sol") == 6
assert OA.generation("gpt-6-sol") == 6 and OA.generation("gpt-5.6-luna") == 5
assert OA.generation("gpt-4.1") == 4 and OA.generation("o3") == 0

# 応答の usage（キャッシュの書き込み・読み出し）をログに出す。差し替えない回も測る
class OADetails(object):
    cached_tokens, cache_write_tokens = 1024, 0


class OAUsage(object):
    input_tokens, input_tokens_details = 2000, OADetails()


class OAReply(object):
    usage = OAUsage()


ctx = Ctx()
MOD.apply(ctx)
reply_ = ctx.hooks[OA.POST](lambda self, path, *a, **k: OAReply(), OPENAI, "/responses",
                            body={"model": "gpt-6-luna", "input": []})
assert isinstance(reply_, OAReply)
assert any("[openai] usage: input 2000 / cache write 0 / cache read 1024" in line
           for line in ctx.lines), ctx.lines
assert not any("[openai] gpt-6-luna -> " in line for line in ctx.lines), ctx.lines
assert OA.usage_line(object()) is None

# 推論量の指定は同じモデルでも効く
MOD.OPENAI_EFFORT = "low"
MOD.OPENAI_CUSTOM = "gpt-5.5"
ctx = Ctx()
MOD.apply(ctx)
sent = ctx.hooks[OA.POST](orig, OPENAI, "/responses",
                                  body={"model": "gpt-5.5", "reasoning": {"effort": "none"}})
assert sent == {"model": "gpt-5.5", "reasoning": {"effort": "low"}}, sent
MOD.OPENAI_EFFORT, MOD.OPENAI_CUSTOM = "keep", ""

# 一覧（OPENAI_MODEL）で選んでも差し替える。欄の名前が優先する
MOD.OPENAI_CUSTOM, MOD.OPENAI_MODEL = "", "gpt-6.1-terra"
ctx = Ctx()
MOD.apply(ctx)
sent = ctx.hooks[OA.POST](orig, OPENAI, "/responses",
                          body={"model": "gpt-6.1-sol", "input": [], "reasoning": {"effort": "low"}})
assert sent == {"model": "gpt-6.1-terra", "input": [], "reasoning": {"effort": "low"}}, sent
sent = ctx.hooks[OA.POST](orig, OPENAI, "/responses",
                          body={"model": "gpt-6-luna", "input": [], "reasoning": {"effort": "none"}})
assert sent["reasoning"] == {"effort": "none"}, "Terra は none を受ける"
assert OA.takes_cache_options("gpt-6.1-terra") and OA.takes_cache_options("gpt-6.3-astra")
MOD.OPENAI_CUSTOM = "gpt-6-luna"
ctx = Ctx()
MOD.apply(ctx)
assert ctx.hooks[OA.POST](orig, OPENAI, "/responses", body={"model": "gpt-5.5"})["model"] == "gpt-6-luna"
MOD.OPENAI_MODEL, MOD.OPENAI_CUSTOM = "off", ""

# 名前を書いていなければ OpenAI の送信を包まない（タイトル画面の包みは、前の1行を外すために残る）。
# Claude は文法が大きすぎるときの迂回のために包み、型の無い要求は本文をそのまま渡す
assert MOD.OPENAI_CUSTOM == ""
ctx = Ctx()
MOD.apply(ctx)
assert OA.POST not in ctx.hooks and CL.POST in ctx.hooks, ctx.hooks
plain = {"model": "claude-sonnet-5", "max_tokens": 10, "messages": []}
assert ctx.hooks[CL.POST](orig, OPENAI, "/v1/messages", body=plain) == plain
assert not any("[claude]" in line for line in ctx.lines), ctx.lines
MOD.OPENAI_CUSTOM = "gpt-6-luna"

# ---------------------------------------------------------------- Claude
MOD.CLAUDE_MODEL = "claude-opus-5-5"
ctx = Ctx()
MOD.apply(ctx)
post = ctx.hooks[CL.POST]
body = {"model": "claude-sonnet-5", "max_tokens": 30000, "temperature": 0.7, "top_k": 5,
        "thinking": {"type": "disabled"}, "tool_choice": {"type": "tool", "name": "x"},
        "messages": []}
sent = post(orig, OPENAI, "/v1/messages", body=body)
assert sent == {"model": "claude-opus-5-5", "max_tokens": 30000, "messages": [],
                "tool_choice": {"type": "auto"}, "output_config": {"effort": "low"}}, sent
assert body["model"] == "claude-sonnet-5" and "temperature" in body
assert post(orig, OPENAI, "/v1/messages/count_tokens", body=body) is body       # 送信以外は触らない

# budget_tokens は adaptive へ
fixed = {"model": "x", "thinking": {"type": "enabled", "budget_tokens": 2048}}
CL.fix(fixed, "claude-sonnet-5", "keep")
assert fixed == {"model": "claude-sonnet-5", "thinking": {"type": "adaptive"}}, fixed

# 思考を切れるモデルでは disabled を残す
fixed = {"model": "x", "thinking": {"type": "disabled"}}
CL.fix(fixed, "claude-opus-4-8", "keep")
assert fixed["thinking"] == {"type": "disabled"}

# Sonnet 5.5 は disabled を between_tools で言い直す。xhigh / max では受けないので外す
fixed = {"model": "x", "thinking": {"type": "disabled"}, "temperature": 0.7,
         "tool_choice": {"type": "any"}}
CL.fix(fixed, "claude-sonnet-5-5", "low")
assert fixed == {"model": "claude-sonnet-5-5", "thinking": {"type": "between_tools"},
                 "tool_choice": {"type": "auto"}, "output_config": {"effort": "low"}}, fixed
fixed = {"model": "x", "thinking": {"type": "disabled"}, "output_config": {"effort": "max"}}
CL.fix(fixed, "claude-sonnet-5-5", "keep")
assert "thinking" not in fixed, fixed
assert CL.traits("claude-sonnet-5")["between_tools"] is False
# ゲームで Sonnet 5.5 を選ぶと、ゲーム自身が between_tools で送る（main_026）。
# 受けない差し替え先には disabled へ戻す（Haiku 5.5 は 400 で断った。実機）。切れない先には外す。受ける先はそのまま
game_sonnet55 = {"model": "claude-sonnet-5-5", "thinking": {"type": "between_tools"}, "output_config": {"effort": "low"}}
fixed = dict(game_sonnet55)
changed = CL.fix(fixed, "claude-haiku-5-5", "medium")
assert fixed["thinking"] == {"type": "disabled"} and "thinking between_tools->disabled" in changed, (fixed, changed)
fixed = dict(game_sonnet55, output_config={"effort": "max"})
CL.fix(fixed, "claude-haiku-5-5", "keep")
assert "thinking" not in fixed, fixed
for target in ("claude-opus-5", "claude-sonnet-4-6", "claude-haiku-4-5"):
    fixed = dict(game_sonnet55)
    CL.fix(fixed, target, "keep")
    assert fixed["thinking"] == {"type": "disabled"}, (target, fixed)
for target in ("claude-opus-5-5", "claude-fable-5-1", "my-new-claude"):
    fixed = dict(game_sonnet55)
    CL.fix(fixed, target, "keep")
    assert "thinking" not in fixed, (target, fixed)
fixed = dict(game_sonnet55)
assert CL.fix(fixed, "claude-sonnet-5-5", "keep") == [] and fixed == game_sonnet55, fixed

# Haiku 5.5 は disabled と強制ツール指定を受けるが、sampling は断る。xhigh / max では disabled も断る
fixed = {"model": "x", "thinking": {"type": "disabled"}, "temperature": 0.7,
         "tool_choice": {"type": "any"}}
CL.fix(fixed, "claude-haiku-5-5", "low")
assert fixed == {"model": "claude-haiku-5-5", "thinking": {"type": "disabled"},
                 "tool_choice": {"type": "any"}, "output_config": {"effort": "low"}}, fixed
for target in ("claude-haiku-5-5", "claude-opus-5"):
    fixed = {"model": "x", "thinking": {"type": "disabled"}, "output_config": {"effort": "xhigh"}}
    CL.fix(fixed, target, "keep")
    assert "thinking" not in fixed, (target, fixed)
assert CL.traits("claude-haiku-4-5")["sampling"] is False

# 古い世代は sampling を残し、Haiku 4.5 には effort を送らない
fixed = {"model": "x", "temperature": 0.5, "output_config": {"effort": "high"}}
CL.fix(fixed, "claude-haiku-4-5", "low")
assert fixed == {"model": "claude-haiku-4-5", "temperature": 0.5}, fixed

# Fable 5.2 は 5.1 と同じ。前方一致で claude-fable-5 の行（強制ツール指定を通す）に当てない
for target in ("claude-fable-5-2",):
    assert CL.traits(target) == CL.STRICT, target
    fixed = {"model": "x", "thinking": {"type": "disabled"}, "tool_choice": {"type": "tool", "name": "q"},
             "temperature": 0.7}
    CL.fix(fixed, target, "low")
    assert fixed == {"model": target, "tool_choice": {"type": "auto"}, "output_config": {"effort": "low"}}, fixed
assert CL.traits("claude-fable-5")["no_forced"] is False
assert CL.sent_effort("claude-fable-5-2", "keep", "claude-sonnet-5") == "high（既定）"

# 5.6 の2つも思考を切れない。前方一致で claude-opus-5 / claude-sonnet-5 の行（思考を切る指定を通す）に当てない
for target in ("claude-opus-5-6", "claude-sonnet-5-6"):
    assert CL.traits(target) == CL.STRICT, target
    for kind in ("disabled", "between_tools"):
        fixed = {"model": "x", "thinking": {"type": kind}, "tool_choice": {"type": "any"},
                 "temperature": 0.7}
        CL.fix(fixed, target, "low")
        assert fixed == {"model": target, "tool_choice": {"type": "auto"},
                         "output_config": {"effort": "low"}}, fixed
    assert CL.sent_effort(target, "keep", "claude-sonnet-5") == "medium（既定）", target

# 知らない名前はいちばん厳しい側
assert CL.traits("claude-someday-9") == CL.STRICT
assert CL.traits("claude-opus-5")["no_disable"] is False
assert CL.traits("claude-opus-5-5")["no_disable"] is True

# ログは LOG_LIMIT 回まで
MOD.LOG_LIMIT = 1
ctx = Ctx()
MOD.apply(ctx)
for _ in range(3):
    ctx.hooks[CL.POST](orig, OPENAI, "/v1/messages",
                               body={"model": "claude-sonnet-5", "messages": []})
assert sum("[claude]" in line for line in ctx.lines) == 1, ctx.lines
MOD.LOG_LIMIT, MOD.CLAUDE_MODEL = 3, "off"

# ---------------------------------------------------------------- 印の置き方（prefix_cache）
# 先頭から一致した所に置く。最初の1回は置かない。一致が延びても境目は動かさない
PC = sys.modules[NAME + ".prefix_cache"]
SHARED = "定" * 1200
prefixes = PC.Prefixes()
turn1 = [("system", SHARED + "一回目の状況", True), ("user", "やあ", True)]
turn2 = [("system", SHARED + "二回目の状況と続き", True), ("user", "やあ", True)]
turn3 = [("system", SHARED + "二回目の状況と続きのさらに先", True), ("user", "やあ", True)]
assert prefixes.cut(turn1) is None
assert prefixes.cut(turn2) == (0, 1200), prefixes.families
assert prefixes.cut(turn3) == (0, 1200), "一致が延びても境目は動かさない"
assert prefixes.cut([("user", "別の種類の頼み" * 10, True)]) is None, "短い一致は別の種類"
# 一致が境目より短くなったら引き直す
turn4 = [("system", SHARED[:1100] + "変わった", True)]
assert prefixes.cut(turn4) == (0, 1100), prefixes.families[0]
# 印を置けない区切り（assistant の発言など）に当たったら、手前の置ける区切りの終わりまで戻す
segs = [("system", SHARED, True), ("assistant", "返事" * 300, False)]
assert PC.locate(segs, 1500) == (0, 1200)
assert PC.locate(segs, 900) is None, "最小に届かなければ置かない"
assert PC.common_chars([("system", "ab", True)], [("user", "ab", True)]) == 0, "役が違えばそこで止める"

# ---------------------------------------------------------------- Claude のプロンプトキャッシュ
# 差し替え先が off でもキャッシュだけで仕掛ける。前回と同じ所までに印を付け、呼び出し側は変えない
class Usage(object):
    input_tokens, cache_creation_input_tokens, cache_read_input_tokens = 10, 0, 900


class Reply(object):
    usage = Usage()


MOD.CLAUDE_CACHE = "5m"
ctx = Ctx()
MOD.apply(ctx)
assert CL.POST in ctx.hooks
seen = {}


def reply(self, path, *args, **kwargs):
    seen["body"] = kwargs["body"]
    return Reply()


def talk(system, *messages):
    body = {"model": "claude-sonnet-5", "system": system,
            "messages": [{"role": "user", "content": m} for m in messages]}
    ctx.hooks[CL.POST](reply, OPENAI, "/v1/messages", body=body)
    return body, seen["body"]


body, sent = talk(SHARED + "一回目", "やあ")
assert sent["system"] == SHARED + "一回目", "最初の1回は印を置かない"
body, sent = talk(SHARED + "二回目", "やあ")
assert sent["system"] == [
    {"type": "text", "text": SHARED, "cache_control": {"type": "ephemeral"}},
    {"type": "text", "text": "二回目"}], sent["system"]
assert body["system"] == SHARED + "二回目", "呼び出し側は変えない"
assert any("cache mark 1200/" in line for line in ctx.lines), ctx.lines
assert any("cache read 900" in line for line in ctx.lines), ctx.lines

# 1h は ttl を付ける。ゲームが自分で cache_control を付けていたら触らない
fixed = {"system": [{"type": "text", "text": SHARED}], "messages": []}
prefixes = PC.Prefixes()
assert CL.mark_shared_prefix(dict(fixed), prefixes, "1h") == []
changed = CL.mark_shared_prefix(fixed, prefixes, "1h")
assert changed == ["cache mark 1200/1200 1h"], changed
assert fixed["system"] == [{"type": "text", "text": SHARED,
                            "cache_control": {"type": "ephemeral", "ttl": "1h"}}], fixed
assert CL.mark_shared_prefix(fixed, prefixes, None) == [], "付いていれば触らない"

# 差し替えと一緒に効く。usage が読めない応答でも落ちない
MOD.CLAUDE_MODEL = "claude-opus-5-5"
ctx = Ctx()
MOD.apply(ctx)
for tail in ("一", "二"):
    sent = ctx.hooks[CL.POST](orig, OPENAI, "/v1/messages",
                              body={"model": "claude-sonnet-5", "system": SHARED + tail, "messages": []})
assert sent["model"] == "claude-opus-5-5" and "cache_control" in sent["system"][0], sent
MOD.CLAUDE_MODEL, MOD.CLAUDE_CACHE = "off", "off"

# ---------------------------------------------------------------- OpenAI のプロンプトキャッシュ
assert OA.version("gpt-6.1-sol") == (6, 1) and OA.version("gpt-6-luna") == (6, 0)
assert OA.version("gpt-5.6-terra") == (5, 6) and OA.version("o3") is None
assert OA.takes_cache_options("gpt-6-luna") and OA.takes_cache_options("gpt-5.6-luna")
assert not OA.takes_cache_options("gpt-5.5") and not OA.takes_cache_options("my-model")


def ask(system, user="やあ", model="gpt-5.5"):
    return ctx.hooks[OA.POST](orig, OPENAI, "/responses", body={
        "model": model, "text": {"format": {"type": "json_schema"}},
        "input": [{"role": "system", "content": system}, {"role": "user", "content": user}]})


# off: 印を置かずに explicit へ（書き込みの割増しが無くなる）
MOD.OPENAI_CACHE = "off"
ctx = Ctx()
MOD.apply(ctx)
sent = ask(SHARED + "一回目")
assert sent["prompt_cache_options"] == {"mode": "explicit"}, sent
assert "prompt_cache_breakpoint" not in json.dumps(sent), sent

# stable: 2回目から前回と同じ所までに印
MOD.OPENAI_CACHE = "stable"
ctx = Ctx()
MOD.apply(ctx)
sent = ask(SHARED + "一回目")
assert sent["prompt_cache_options"] == {"mode": "explicit"}
assert sent["input"][0]["content"] == SHARED + "一回目", "最初の1回は印を置かない"
sent = ask(SHARED + "二回目")
assert sent["input"][0]["content"] == [
    {"type": "input_text", "text": SHARED, "prompt_cache_breakpoint": {"mode": "explicit"}},
    {"type": "input_text", "text": "二回目"}], sent["input"][0]
assert sent["input"][1] == {"role": "user", "content": "やあ"}

# GPT-5.5 以前へ送るときと、chat.completions の経路では触らない
MOD.OPENAI_CUSTOM = "gpt-5.5"
ctx = Ctx()
MOD.apply(ctx)
sent = ask(SHARED + "一回目")
assert "prompt_cache_options" not in sent, sent
assert OA.apply_cache({"input": []}, "gpt-6-luna", "off", PC.Prefixes(), "/chat/completions") == []
MOD.OPENAI_CUSTOM, MOD.OPENAI_CACHE = "gpt-6-luna", "keep"

# keep（既定）は何も足さない
ctx = Ctx()
MOD.apply(ctx)
assert "prompt_cache_options" not in ask(SHARED + "一回目", model="gpt-6-luna")

# ---------------------------------------------------------------- タイトル画面の1行
# 出すのは、API キーでクラウドを使っていて、そのプロバイダを差し替えているときだけ
NAMES = MOD.model_names(folder)
assert NAMES["claude-haiku-5-5"] == "Claude Haiku 5.5" and NAMES["gpt-6.1-terra"] == "GPT-6.1 Terra", NAMES
assert NAMES["gemini-4-hydrogen"] == "Gemini 4 Hydrogen", NAMES
assert len(NAMES) == sum(len(manifest["settings"][k]["value_labels"]) for k in MOD.MODEL_LISTS), NAMES
cloud = {"inference": "cloud_api_key", "provider": "Claude API", "model": "claude-sonnet-5"}
t = MOD.title_text(cloud, "gpt-6-luna", "claude-haiku-5-5", NAMES, claude_effort="medium")
assert t == "LLM: Claude Haiku 5.5 / effort: medium", t
t = MOD.title_text(cloud, "gpt-6-luna", "claude-sonnet-5-5", NAMES)
assert t == "LLM: claude-sonnet-5-5 / effort: high（既定）", "keep でゲームが付けない（Sonnet 5）なら差し替え先の既定"
t = MOD.title_text(dict(cloud, model="claude-opus-5-5"), None, "claude-haiku-5-5", NAMES)
assert t == "LLM: Claude Haiku 5.5 / effort: low", "keep でゲームが low を付けるモデル（Opus 5.5）はそのまま"
t = MOD.title_text(cloud, None, "claude-opus-5-5", NAMES)
assert t == "LLM: claude-opus-5-5 / effort: medium（既定）", "Opus 5.5 / Haiku 5.5 の既定は medium"
assert MOD.title_text(cloud, None, "my-claude", NAMES) == "LLM: my-claude / effort: 既定", "既定の分からない名前"
assert MOD.title_text(cloud, None, "claude-haiku-4-5", NAMES, claude_effort="low") ==     "LLM: claude-haiku-4-5", "推論量を受けないモデルには付けない"
openai_cloud = dict(cloud, provider="OpenAI API", model="gpt-5.5")
t = MOD.title_text(openai_cloud, "gpt-6-luna", None, NAMES)
assert t == "LLM: gpt-6-luna / effort: none", "keep ならゲームが組む値（gpt-5.5 は none）"
t = MOD.title_text(openai_cloud, "gpt-6-astra", None, NAMES)
assert t == "LLM: gpt-6-astra / effort: low", "差し替え先の読み替え（Astra は none を断る）を通す"
t = MOD.title_text(dict(openai_cloud, model="gpt-5"), "gpt-6-luna", None, NAMES)
assert t == "LLM: gpt-6-luna / effort: none", "gpt-5 の minimal も読み替える"
t = MOD.title_text(dict(openai_cloud, model="gpt-4.1"), "gpt-6-luna", None, NAMES)
assert t == "LLM: gpt-6-luna", "推論量を送らない経路では付けない"
t = MOD.title_text(openai_cloud, "gpt-6-luna", None, NAMES, openai_effort="high")
assert t == "LLM: gpt-6-luna / effort: high", t
assert MOD.title_text(cloud, "gpt-6-luna", "my-claude", NAMES, claude_effort="low") ==     "LLM: my-claude / effort: low", "一覧に無い名前はそのまま"
assert MOD.title_text(cloud, "gpt-6-luna", None, NAMES) is None, "そのプロバイダを差し替えていなければ出さない"
assert MOD.title_text(dict(cloud, inference="local"), "gpt-6-luna", "claude-sonnet-5-5", NAMES) is None
assert MOD.title_text(dict(cloud, provider="Gemini API(Experimental)"), "gpt-6-luna", "x", NAMES) is None
assert MOD.title_text(None, "gpt-6-luna", None, NAMES) is None
t = MOD.title_text(dict(openai_cloud, model="gpt-6-sol"), "gpt-6-luna", None, NAMES)
assert t == "LLM: gpt-6-luna / effort: none", "ゲームの一覧の GPT-6 系も none を組む（main_026）"
t = MOD.title_text(openai_cloud, "gpt-6.1-terra", None, NAMES)
assert t == "LLM: GPT-6.1 Terra / effort: none", "Terra は none を受ける"
t = MOD.title_text(openai_cloud, "gpt-6.3-astra", None, NAMES)
assert t == "LLM: GPT-6.3 Astra / effort: low", t
# Gemini: ゲームは 3.5 Flash などで thinking_budget 0 を組む（実機）。受ける先には budget 0、受けない先には最も浅い段階
gemini_cloud = dict(cloud, provider="Gemini API(Experimental)", model="gemini-3.5-flash")
t = MOD.title_text(gemini_cloud, None, None, NAMES, gemini_target="gemini-4-carbon")
assert t == "LLM: Gemini 4 Carbon / effort: low", t
t = MOD.title_text(gemini_cloud, None, None, NAMES, gemini_target="gemini-helium")
assert t == "LLM: Gemini Helium / effort: budget 0", t
t = MOD.title_text(gemini_cloud, None, None, NAMES, gemini_target="gemini-4-hydrogen")
assert t == "LLM: Gemini 4 Hydrogen / effort: budget 0", t
t = MOD.title_text(gemini_cloud, None, None, NAMES, gemini_target="gemini-3.5-flash-lite")
assert t == "LLM: Gemini 3.5 Flash-Lite / effort: minimal", "3.5 Flash-Lite は budget 0 を断る"
t = MOD.title_text(gemini_cloud, None, None, NAMES, gemini_target="gemini-4-carbon", gemini_effort="xhigh")
assert t == "LLM: Gemini 4 Carbon / effort: high", "Carbon は xhigh を受けない"
t = MOD.title_text(dict(gemini_cloud, model="gemma-4-31b-it"), None, None, NAMES, gemini_target="gemini-4-hydrogen")
assert t == "LLM: Gemini 4 Hydrogen / effort: low", "ゲームの Gemma は minimal を組む。Hydrogen は受けないので low"
assert MOD.title_text(gemini_cloud, None, "claude-haiku-5-5", NAMES) is None, "Gemini を差し替えていなければ出さない"

# 差し替えていないときも出す（既定はオフ）。ゲームが選んだモデルと、ゲームが組む推論量
U = dict(unswapped=True)
t = MOD.title_text(dict(cloud, model="claude-sonnet-5-5"), None, None, NAMES, claude_effort="high", **U)
assert t == "LLM: claude-sonnet-5-5 / effort: low", "推論量の設定は差し替えるときだけ効く"
t = MOD.title_text(cloud, None, None, NAMES, **U)
assert t == "LLM: claude-sonnet-5 / effort: high（既定）", t
t = MOD.title_text(dict(cloud, model="claude-haiku-4-5-20251001"), None, None, NAMES, **U)
assert t == "LLM: claude-haiku-4-5-20251001", "推論量を受けないモデルには付けない"
for model, effort in (("gpt-5.5", "none"), ("gpt-6-astra", "low"), ("gpt-6.1-sol", "low"),
                      ("gpt-5.6-luna", "none"), ("gpt-5", "minimal")):
    t = MOD.title_text(dict(openai_cloud, model=model), None, None, NAMES, openai_effort="high", **U)
    assert t == "LLM: {} / effort: {}".format(model, effort), t
assert MOD.title_text(dict(openai_cloud, model="gpt-4.1"), None, None, NAMES, **U) == "LLM: gpt-4.1"
t = MOD.title_text(cloud, None, "claude-haiku-5-5", NAMES, claude_effort="medium", **U)
assert t == "LLM: Claude Haiku 5.5 / effort: medium", "差し替えているときは今までどおり"
assert MOD.title_text(dict(cloud, inference="local"), None, None, NAMES, **U) is None
t = MOD.title_text(gemini_cloud, None, None, NAMES, gemini_effort="high", **U)
assert t == "LLM: gemini-3.5-flash / effort: budget 0", "Gemini も差し替えないときはゲームの値"
t = MOD.title_text(dict(gemini_cloud, model="gemini-3.1-pro-preview"), None, None, NAMES, **U)
assert t == "LLM: gemini-3.1-pro-preview / effort: low", "3.1 Pro はゲームが low を組む"
t = MOD.title_text(dict(gemini_cloud, model="gemma-4-31b-it"), None, None, NAMES, **U)
assert t == "LLM: gemma-4-31b-it / effort: minimal", t
assert MOD.title_text(dict(cloud, provider="Alibaba Cloud"), None, None, NAMES, **U) is None
assert MOD.title_text(dict(cloud, model=None), None, None, NAMES, **U) is None, "モデルが読めなければ出さない"
assert MOD.TITLE_MODEL_UNSWAPPED is False, "既定は出さない"

# apply() はタイトル画面を包み、開いている画面へは on_ready で付ける。世代を鍵に混ぜる
ctx = Ctx()
MOD.apply(ctx)
from instantale_modloader import llm, ui
assert ui.TITLE_INIT in ctx.hooks
assert ctx.ready and ctx.ready[-1][0] == "136_cloud_model_override:title:gen1", ctx.ready

# 設定を読む部品（ローダの llm.game_choice）
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "config.json")
    with io.open(path, "w", encoding="utf-8-sig") as fh:
        json.dump({"ai_setting": {"llm_inference": "cloud_api_key", "cloud_model_setting": {
            "cloud_llm_provider": "Claude API", "cloud_llm": "claude-sonnet-5"}}}, fh)
    assert llm.game_choice(path) == cloud, llm.game_choice(path)
    assert llm.game_choice(os.path.join(tmp, "missing.json")) is None

# ---------------------------------------------------------------- 文法が大きすぎるときの迂回
GR = sys.modules[NAME + ".claude_grammar"]
EFFECT_SHAPES = [{"$ref": "#/$defs/Damage"}, {"$ref": "#/$defs/Buff"}]
QUEST = {
    "type": "object", "additionalProperties": False, "required": ["title", "enemies"],
    "properties": {
        "title": {"type": "string"},
        "enemies": {"type": "array", "items": {"$ref": "#/$defs/Enemy"}},
        "loot": {"anyOf": [{"$ref": "#/$defs/Damage"}, {"type": "string"}]}},
    "$defs": {
        "Enemy": {"type": "object", "additionalProperties": False, "properties": {
            "skills": {"type": "array", "items": {"$ref": "#/$defs/Skill"}}}},
        "Skill": {"type": "object", "additionalProperties": False, "properties": {
            "effects": {"type": "array", "items": {"anyOf": EFFECT_SHAPES}}}},
        "Damage": {"type": "object", "title": "Damage", "additionalProperties": False,
                   "properties": {"type": {"type": "string", "enum": ["damage"]}}},
        "Buff": {"type": "object", "title": "Buff", "additionalProperties": False,
                 "properties": {"type": {"type": "string", "enum": ["buff"]},
                                "turns": {"type": "integer"}}}}}

# 深い選択肢（効果の2択）が先、浅い選択肢（loot）が後
order = GR.candidates(QUEST)
assert order == [("$defs", "Skill", "properties", "effects", "items"), ("properties", "loot")], order
narrow = GR.loosen(QUEST, order[:1])
item = narrow["$defs"]["Skill"]["properties"]["effects"]["items"]
assert item["type"] == "string" and item["description"].startswith(GR.MARK), item
assert '"const":"buff"' in item["description"] and "title" not in item["description"], item
assert "Buff" not in narrow["$defs"] and "Damage" in narrow["$defs"], sorted(narrow["$defs"])  # loot が Damage を使う
assert "anyOf" in QUEST["$defs"]["Skill"]["properties"]["effects"]["items"]  # 元の型は変えない

# 読み戻し: 印の欄だけ object に戻す。読めない文字列はそのまま
answer = {"title": "{\"not\": \"decoded\"}", "enemies": [{"skills": [
    {"effects": ["{\"type\": \"buff\", \"turns\": 3}", "broken{"]}]}]}
back = GR.decode(json.loads(json.dumps(answer)), narrow, narrow)
assert back["enemies"][0]["skills"][0]["effects"] == [{"type": "buff", "turns": 3}, "broken{"], back
assert back["title"] == answer["title"], back


class Block(object):
    def __init__(self, text):
        self.type, self.text = "text", text


class Message(object):
    def __init__(self, text):
        self.content = [Block(text)]
        self.usage = None


class Api(object):
    """文法の上限を真似る。効果の選択肢が残っていたら断り、通れば効果を文字列で返す。"""

    def __init__(self):
        self.calls = []

    def __call__(self, self_, path, *args, **kwargs):
        schema = kwargs["body"]["output_config"]["format"]["schema"]
        self.calls.append(schema)
        if "anyOf" in json.dumps(schema["$defs"]["Skill"]):
            raise RuntimeError("Error code: 400 - The compiled grammar is too large, which would cause ...")
        reply = Message(json.dumps(answer))
        parser = kwargs.get("options", {}).get("post_parser")
        return parser(reply) if callable(parser) else reply


MOD.CLAUDE_MODEL, MOD.CLAUDE_CACHE = "off", "off"
ctx = Ctx()
MOD.apply(ctx)
post = ctx.hooks[CL.POST]
api = Api()
parsed = []
request = {"model": "claude-haiku-5-5", "max_tokens": 100, "messages": [],
           "output_config": {"format": {"type": "json_schema", "schema": QUEST}}}
answer = post(api, OPENAI, "/v1/messages", body=request,
             options={"post_parser": lambda message: parsed.append(json.loads(message.content[0].text)) or "parsed"})
assert answer == "parsed" and len(api.calls) == 2, (answer, len(api.calls))
assert parsed[0]["enemies"][0]["skills"][0]["effects"][0] == {"type": "buff", "turns": 3}, parsed
assert any("grammar too large; sent with 1 choice(s)" in line for line in ctx.lines), ctx.lines
assert request["output_config"]["format"]["schema"] is QUEST  # 呼び出し側の本文は変えない
# 同じ型の2回目は最初から置き換えて送る（断られない）
api.calls[:] = []
post(api, OPENAI, "/v1/messages", body=request, options={})
assert len(api.calls) == 1 and "anyOf" not in json.dumps(api.calls[0]["$defs"]["Skill"]), api.calls


# 別の理由の 400 は送り直さない。型の無い要求も送り直さない
def other_error(self_, path, *args, **kwargs):
    raise RuntimeError("Error code: 400 - max_tokens is too large")


fresh = dict(request, output_config={"format": {"type": "json_schema", "schema": dict(QUEST, title="Other")}})
try:
    post(other_error, OPENAI, "/v1/messages", body=fresh, options={})
    raise AssertionError("別の理由の 400 を握った")
except RuntimeError as exc:
    assert "max_tokens" in str(exc)

# ---------------------------------------------------------------- SDK が説明文へ移した const を戻す
# SDK は Literal の1値（const）を外して説明文に `{const: ward}` と書く。そのままだと自由な文字列として縛られる
AREA = {
    "type": "object", "additionalProperties": False, "required": ["places"],
    "properties": {"places": {"type": "array", "items": {"anyOf": [
        {"$ref": "#/$defs/Ward"}, {"$ref": "#/$defs/Place"}]}}},
    "$defs": {
        "Ward": {"type": "object", "properties": {
            "type": {"type": "string", "title": "Type", "description": "{const: ward}"},
            "name": {"type": "string", "description": "区画の名前"}}},
        "Place": {"type": "object", "properties": {
            "type": {"type": "string", "description": "場所の種類\n\n{const: location}"},
            "level": {"type": "integer", "description": "{const: 3}"},
            "size": {"type": "integer", "description": "{maximum: 10, minimum: 1}"},
            "kind": {"type": "string", "enum": ["a"], "description": "{const: b}"}}}}}
fixed_area, restored = GR.restore_const(AREA)
ward_type = fixed_area["$defs"]["Ward"]["properties"]["type"]
place = fixed_area["$defs"]["Place"]["properties"]
assert restored == 2, restored
assert ward_type == {"type": "string", "title": "Type", "enum": ["ward"]}, ward_type
assert place["type"] == {"type": "string", "description": "場所の種類", "enum": ["location"]}, place["type"]
assert "enum" not in place["level"] and "enum" not in place["size"], place  # 文字列の欄だけ・const だけ
assert place["kind"]["enum"] == ["a"], place["kind"]  # 縛りのある欄は触らない
assert "enum" not in AREA["$defs"]["Ward"]["properties"]["type"]  # 元の型は変えない
assert GR.restore_const(QUEST) == (QUEST, 0)  # 戻すものが無ければ元のまま

MOD.CLAUDE_MODEL, MOD.CLAUDE_CACHE = "off", "off"
ctx = Ctx()
MOD.apply(ctx)
sent = []
post = ctx.hooks[CL.POST]
area_request = {"model": "claude-haiku-5-5", "max_tokens": 100, "messages": [],
                "output_config": {"format": {"type": "json_schema", "schema": AREA}}}
post(lambda self_, path, *args, **kwargs: sent.append(kwargs["body"]), OPENAI, "/v1/messages",
     body=area_request, options={})
assert sent[0]["output_config"]["format"]["schema"] == fixed_area, sent
assert any("const->enum 2" in line for line in ctx.lines), ctx.lines  # 差し替えが off でも戻す
assert area_request["output_config"]["format"]["schema"] is AREA  # 呼び出し側の本文は変えない

# ---------------------------------------------------------------- SDK が説明文へ移した数の範囲に寄せる
BD = sys.modules[NAME + ".claude_bounds"]
assert BD.bounds({"description": "回数\n\n{maximum: 10, minimum: 1}"}) == {"maximum": 10, "minimum": 1}
assert BD.bounds({"description": "{example: 火}"}) == {} and BD.bounds({"description": "回数"}) == {}
SKILLS = {
    "type": "object", "additionalProperties": False, "required": ["skills", "tags"],
    "properties": {
        "skills": {"type": "array", "items": {"$ref": "#/$defs/Skill"}},
        "tags": {"type": "array", "items": {"type": "string"}, "description": "{maxItems: 2, minItems: 2}"},
        "loose": {"anyOf": [{"type": "integer", "description": "{minimum: 0}"}, {"type": "null"}]}},
    "$defs": {
        "Skill": {"type": "object", "additionalProperties": False, "required": ["max_uses", "effects"],
                  "properties": {
                      "max_uses": {"type": "integer", "description": "{maximum: 10, minimum: 1}"},
                      "effects": {"type": "array", "items": {"anyOf": [
                          {"$ref": "#/$defs/Status"}, {"$ref": "#/$defs/Buff"}]}}}},
        "Status": {"type": "object", "additionalProperties": False, "required": ["type", "duration"],
                   "properties": {"type": {"type": "string", "description": "{const: status}"},
                                  "duration": {"type": "integer", "description": "{maximum: 5, minimum: 3}"},
                                  "flag": {"type": "boolean", "description": "{minimum: 1}"}}},
        "Buff": {"type": "object", "additionalProperties": False, "required": ["type", "duration"],
                 "properties": {"type": {"type": "string", "description": "{const: buff}"},
                                "duration": {"type": "integer", "description": "{maximum: 5, minimum: 2}"},
                                "rate": {"type": "number", "description": "{exclusiveMaximum: 1}"}}}}}
SKILLS, _ = GR.restore_const(SKILLS)
assert BD.has_bounds(SKILLS) and not BD.has_bounds(QUEST)
changes = []
got = BD.clamp({"skills": [{"max_uses": 12, "effects": [
    {"type": "status", "duration": 2, "flag": False},   # 選択肢が status に決まるので 3 へ
    {"type": "buff", "duration": 2, "rate": 1.5},        # buff の範囲では 2 は内側。number の exclusive は触らない
    {"type": "other", "duration": 0}]}],                  # 選択肢が決まらないので触らない
    "tags": ["a", "b", "c"], "loose": -1}, SKILLS, SKILLS, changes)
skill = got["skills"][0]
assert skill["max_uses"] == 10, skill
assert [e["duration"] for e in skill["effects"]] == [3, 2, 0], skill
assert skill["effects"][0]["flag"] is False and skill["effects"][1]["rate"] == 1.5, skill
assert got["tags"] == ["a", "b"] and got["loose"] == 0, got
assert changes == ["12->10", "2->3", "items 3->2", "-1->0"], changes
assert BD.clamp({"tags": ["a"]}, SKILLS, SKILLS, []) == {"tags": ["a"]}  # 下限に足りない配列は触らない

# 送信口: 文字列にした欄も、読み戻した後に寄せる。寄せたことはログに出る
class SkillApi(object):
    def __init__(self):
        self.calls = 0

    def __call__(self, self_, path, *args, **kwargs):
        self.calls += 1
        schema = kwargs["body"]["output_config"]["format"]["schema"]
        if "anyOf" in json.dumps(schema["$defs"]["Skill"]):
            raise RuntimeError("Error code: 400 - The compiled grammar is too large, which would cause ...")
        reply = Message(json.dumps({"skills": [{"max_uses": 0, "effects": [
            json.dumps({"type": "status", "duration": 9})]}], "tags": []}))
        return kwargs["options"]["post_parser"](reply)


MOD.CLAUDE_MODEL, MOD.CLAUDE_CACHE = "off", "off"
ctx = Ctx()
MOD.apply(ctx)
parsed = []
skill_api = SkillApi()
ctx.hooks[CL.POST](skill_api, OPENAI, "/v1/messages",
                   body={"model": "claude-haiku-5-5", "max_tokens": 100, "messages": [],
                         "output_config": {"format": {"type": "json_schema", "schema": SKILLS}}},
                   options={"post_parser": lambda message: parsed.append(json.loads(message.content[0].text))})
assert skill_api.calls == 2, skill_api.calls
assert parsed[0]["skills"][0] == {"max_uses": 1, "effects": [{"type": "status", "duration": 5}]}, parsed
assert any("clamped to the type's range: 0->1, 9->5" in line for line in ctx.lines), ctx.lines

# ---------------------------------------------------------------- 途中で切れた返答（max_tokens）
FORM = {"format": {"type": "json_schema", "schema": {"type": "object", "properties": {}}}}


def limited(model, limit=16384, **more):
    return dict({"model": model, "max_tokens": limit, "messages": [], "output_config": FORM}, **more)


# 広げるのは、思考を切れないモデルへの型のある頼みだけ。足りていれば触らない
for model, want in (("claude-sonnet-5-6", 32768), ("claude-opus-5-6", 32768), ("claude-fable-5-2", 32768),
                    ("my-new-claude", 32768), ("claude-haiku-5-5", 16384), ("claude-opus-5", 16384)):
    body = limited(model)
    assert bool(CL.widen(body, model)) == (want != 16384) and body["max_tokens"] == want, (model, body)
body = limited("claude-sonnet-5-6", 64000)
assert CL.widen(body, "claude-sonnet-5-6") == [] and body["max_tokens"] == 64000
body = {"model": "claude-sonnet-5-6", "max_tokens": 32, "messages": []}
assert CL.widen(body, "claude-sonnet-5-6", always=True) == [] and body["max_tokens"] == 32, "型の無い頼みは触らない"
body = limited("claude-haiku-5-5")
assert CL.widen(body, "claude-haiku-5-5", always=True) and body["max_tokens"] == 32768
# ローカルの振り分けの MOD は fix() だけを呼ぶので、fix() の中でも広がる
body = limited("claude-haiku-5-5")
assert "max_tokens 16384->32768" in CL.fix(body, "claude-sonnet-5-6", "low"), body


class CutApi(object):
    """`stops` の順に、その stop_reason で返す。切れた返答の本文は途中までの JSON。"""

    def __init__(self, *stops):
        self.stops, self.bodies = list(stops), []

    def __call__(self, self_, path, *args, **kwargs):
        self.bodies.append(kwargs["body"])
        stop = self.stops[len(self.bodies) - 1]
        if isinstance(stop, Exception):
            raise stop
        reply = Message('{"a": 1}' if stop == "end_turn" else '{"a": ')
        reply.stop_reason = stop
        parser = kwargs.get("options", {}).get("post_parser")
        return parser(reply) if callable(parser) else reply


def cut_post(api, request, **options):
    ctx = Ctx()
    MOD.apply(ctx)
    return ctx, ctx.hooks[CL.POST](api, OPENAI, "/v1/messages", body=request, options=options)


def read_json(message):
    return json.loads(message.content[0].text)


# 差し替えない Sonnet 5.6: 最初から広げて送る。切れたら1回だけ送り直し、途中の JSON は読ませない
api, request = CutApi("max_tokens", "end_turn"), limited("claude-sonnet-5-6")
ctx, got = cut_post(api, request, post_parser=read_json)
assert got == {"a": 1} and [b["max_tokens"] for b in api.bodies] == [32768, 32768], (got, api.bodies)
assert sum("reply cut at max_tokens (" in line for line in ctx.lines) == 1, ctx.lines
assert request == limited("claude-sonnet-5-6"), "呼び出し側の本文は変えない"
# 思考を切れるモデル: 1回目はゲームの上限のまま、送り直す回だけ広げる。ほかの欄は同じ
api = CutApi("max_tokens", "end_turn")
ctx, got = cut_post(api, limited("claude-haiku-5-5", thinking={"type": "disabled"}))
assert got.stop_reason == "end_turn" and [b["max_tokens"] for b in api.bodies] == [16384, 32768], api.bodies
assert dict(api.bodies[1], max_tokens=16384) == api.bodies[0], api.bodies
# 2回とも切れたら、ゲームに任せる（3回目は送らない）
api = CutApi("max_tokens", "max_tokens")
ctx, got = cut_post(api, limited("claude-sonnet-5-6"))
assert got.stop_reason == "max_tokens" and len(api.bodies) == 2, api.bodies
assert any("cut at max_tokens again" in line for line in ctx.lines), ctx.lines
# 送り直した分が切れていても、ゲームの型で読む手は呼ぶ（例外はそのまま通す）
try:
    cut_post(CutApi("max_tokens", "max_tokens"), limited("claude-sonnet-5-6"), post_parser=read_json)
    raise AssertionError("読めない JSON を握った")
except ValueError:
    pass
# ほかの止まり方は送り直さない（schema_enforcement_failed はゲームが送り直す）
for stop in ("end_turn", "refusal", "schema_enforcement_failed", None):
    api = CutApi(stop)
    ctx, got = cut_post(api, limited("claude-sonnet-5-6"))
    assert len(api.bodies) == 1 and got.stop_reason == stop, (stop, api.bodies)
# 型の無い頼みは、切れていても送り直さない
api = CutApi("max_tokens")
cut_post(api, {"model": "claude-sonnet-5-6", "max_tokens": 32, "messages": []})
assert [b["max_tokens"] for b in api.bodies] == [32], api.bodies
# 送り直しが API に断られたら、その例外が通る
try:
    cut_post(CutApi("max_tokens", RuntimeError("529 overloaded")), limited("claude-sonnet-5-6"))
    raise AssertionError("送り直しの例外を握った")
except RuntimeError as exc:
    assert "529" in str(exc)


# 文法が大きすぎて置き換えた頼みが切れたら、置き換えたまま送り直す
class CutGrammarApi(Api):
    def __call__(self, self_, path, *args, **kwargs):
        options = dict(kwargs.get("options") or {})
        parser = options.get("post_parser")

        def stamp(message):
            message.stop_reason = "max_tokens" if len(self.calls) == 2 else "end_turn"
            return parser(message)
        return Api.__call__(self, self_, path, *args, **dict(kwargs, options=dict(options, post_parser=stamp)))


api = CutGrammarApi()
answer = {"title": "x", "enemies": [{"skills": [{"effects": ["{\"type\": \"buff\"}"]}]}]}
ctx, got = cut_post(api, dict(request, model="claude-haiku-5-5",
                              output_config={"format": {"type": "json_schema", "schema": QUEST}}),
                    post_parser=read_json)
assert len(api.calls) == 3, len(api.calls)   # 断られる・切れる・通る
assert "anyOf" not in json.dumps(api.calls[2]["$defs"]["Skill"])
assert got["enemies"][0]["skills"][0]["effects"] == [{"type": "buff"}], got
MOD.CLAUDE_MODEL, MOD.CLAUDE_CACHE = "claude-opus-5-5", "5m"

# ---------------------------------------------------------------- Gemini
GM = sys.modules[NAME + ".gemini_side"]


class GenaiClient(object):
    """google.genai の BaseApiClient の代わり。宛先は `_http_options.base_url` と `vertexai` で決まる。"""

    def __init__(self, base_url, vertexai=False):
        self._http_options = {"base_url": base_url}
        self.vertexai = vertexai


GEMINI = GenaiClient("https://generativelanguage.googleapis.com/")
VERTEX = GenaiClient("https://us-central1-aiplatform.googleapis.com/", vertexai=True)


def genai_orig(self, http_method, path, request_dict, http_options=None):
    return path, request_dict


# ゲームが Gemma を選んだときの本文（SDK 1.52 の形: generationConfig の中の thinkingConfig は snake_case）
def game_request(level="minimal"):
    return {"contents": [{"role": "user", "parts": [{"text": "やあ"}]}],
            "systemInstruction": {"parts": [{"text": "決まり"}]},
            "generationConfig": {"temperature": 0.7, "maxOutputTokens": 8000,
                                 "responseMimeType": "application/json",
                                 "thinkingConfig": {"thinking_level": level}}}


# 差し替えなし（既定）は包まない
assert MOD.GEMINI_MODEL == "off"
ctx = Ctx()
MOD.apply(ctx)
assert GM.STREAMED not in ctx.hooks and GM.REQUEST not in ctx.hooks

MOD.GEMINI_MODEL = "gemini-4-carbon"
ctx = Ctx()
MOD.apply(ctx)
streamed, request = ctx.hooks[GM.STREAMED], ctx.hooks[GM.REQUEST]
original = game_request()
path, sent = streamed(genai_orig, GEMINI, "post", "models/gemini-3.5-flash:streamGenerateContent?alt=sse",
                      original, None)
assert path == "models/gemini-4-carbon:streamGenerateContent?alt=sse", path
assert sent["generationConfig"]["thinkingConfig"] == {"thinking_level": "low"}, "Gemini 4 は minimal を受けない"
assert sent["generationConfig"]["temperature"] == 0.7 and sent["contents"] == original["contents"]
assert original["generationConfig"]["thinkingConfig"] == {"thinking_level": "minimal"}, "呼び出し側は変えない"
assert any("[gemini] gemini-3.5-flash -> gemini-4-carbon" in line and "thinking_level minimal->low" in line
           for line in ctx.lines), ctx.lines
# 一括の generateContent も同じ。生成以外のパスと Vertex AI 宛ては触らない
path, sent = request(genai_orig, GEMINI, "post", "models/gemini-3.5-flash:generateContent", game_request(), None)
assert path == "models/gemini-4-carbon:generateContent", path
count = game_request()
assert request(genai_orig, GEMINI, "post", "models/gemini-3.5-flash:countTokens", count, None) == \
    ("models/gemini-3.5-flash:countTokens", count)
assert streamed(genai_orig, VERTEX, "post", "models/gemini-3.5-flash:streamGenerateContent?alt=sse",
                count, None)[0].startswith("models/gemini-3.5-flash")
# ゲームが 3.1 Pro で送る LOW（列挙型の大文字）はそのまま通す
path, sent = streamed(genai_orig, GEMINI, "post", "models/gemini-3.1-pro-preview:streamGenerateContent?alt=sse",
                      game_request("LOW"), None)
assert sent["generationConfig"]["thinkingConfig"] == {"thinking_level": "LOW"}, sent

# 段階の寄せ方: 受けない段階は近い端へ。minimal を受けるモデルはそのまま
assert GM.fit_level("gemini-3.6-flash", "minimal") == "minimal"
assert GM.fit_level("gemini-3.8-flash", "minimal") == "low"
assert GM.fit_level("gemini-4-hydrogen", "xhigh") == "xhigh"
assert GM.fit_level("gemini-helium", "minimal") == "minimal"
assert GM.fit_level("gemini-helium", "xhigh") == "xhigh"
assert GM.fit_level("gemini-4-carbon", "xhigh") == "high"
assert GM.fit_level("gemini-someday-9", "minimal") == "low", "知らない名前は新しい世代の幅"
assert GM.fit_level("gemini-4-carbon", "weird") == "weird", "読めない値はそのまま"
assert GM.traits("gemini-3.5-flash-lite") != GM.traits("gemini-3.5-flash"), "長い名前を先に引く"
# 段階の指定は差し替えるときだけ効く
fixed = game_request()
assert GM.fix(fixed, "gemini-4-hydrogen", "xhigh") == ["thinking_level minimal->xhigh"]
# 思考の上限 0（ゲームで 3.5 Flash などを選んだとき。実機）は、受ける先には keep でそのまま送る
# （Helium・Hydrogen・3.6 Flash は受けて思考せずに答えた。実測）。受けない先・測れていない先には最も浅い段階で送る
fixed = {"generationConfig": {"thinkingConfig": {"thinking_budget": 0}}}
for target in ("gemini-helium", "gemini-4-hydrogen"):
    assert GM.fix(fixed, target, "keep") == [] and fixed["generationConfig"]["thinkingConfig"] == {
        "thinking_budget": 0}, (target, fixed)
for target, level in (("gemini-3.5-flash-lite", "minimal"), ("gemini-4-carbon", "low"), ("gemini-3.8-flash", "low"),
                      ("gemini-someday-9", "low")):
    fixed = {"generationConfig": {"thinkingConfig": {"thinking_budget": 0}}}
    assert GM.fix(fixed, target, "keep") == ["-thinking_budget 0", "thinking_level None->" + level], (target, fixed)
    assert fixed["generationConfig"]["thinkingConfig"] == {"thinking_level": level}, (target, fixed)
fixed = {"generationConfig": {"thinkingConfig": {"thinkingBudget": 0}, "temperature": 1}}
assert GM.fix(fixed, "gemini-4-carbon", "medium") == ["-thinking_budget 0", "thinking_level None->medium"], fixed
assert fixed["generationConfig"] == {"thinkingConfig": {"thinking_level": "medium"}, "temperature": 1}, fixed
# 段階の指定が無い本文には、指定があるときだけ足す。Gemma には触らない
fixed = {"contents": []}
assert GM.fix(fixed, "gemini-4-carbon", "keep") == [] and fixed == {"contents": []}
GM.fix(fixed, "gemini-4-carbon", "high")
assert fixed["generationConfig"] == {"thinkingConfig": {"thinking_level": "high"}}, fixed
fixed = game_request()
assert GM.fix(fixed, "gemma-4-31b-it", "high") == [] and fixed == game_request()
# 差し替え先がゲームの選択と同じで直すものも無ければ、本文はそのまま
MOD.GEMINI_MODEL = "gemini-3.6-flash"
ctx = Ctx()
MOD.apply(ctx)
same = game_request()
assert ctx.hooks[GM.STREAMED](genai_orig, GEMINI, "post", "models/gemini-3.6-flash:streamGenerateContent?alt=sse",
                              same, None)[1] is same
MOD.GEMINI_MODEL = "off"


# -- user role の補い（元の 406_user_role_fix） ------------------------------
# 差し替えの設定と関わりなく、いつも仕掛ける（切る設定は無い。v1.24.0 で USER_ROLE_FIX を外した）
assert not hasattr(MOD, "USER_ROLE_FIX")
assert "USER_ROLE_FIX" not in manifest["settings"]
del UR_CALLS[:]
ctx = Ctx()
MOD.apply(ctx)
assert UR_CALLS == [ctx], UR_CALLS
UR.install = UR_INSTALL

SYSTEM = {"role": "system", "content": "s"}
# system の直後へ足し、元の並びは壊さない
message = [SYSTEM, {"role": "assistant", "content": "a"}]
rewritten = UR.rewrite("shop_item_generator_ordinary", message)
assert rewritten == [SYSTEM, {"role": "user", "content": "＜売買する＞"}, {"role": "assistant", "content": "a"}], rewritten
assert message == [SYSTEM, {"role": "assistant", "content": "a"}], "元の message は書き換えない"
assert UR.rewrite("epilogue_generator", [SYSTEM]) == [
    SYSTEM, {"role": "user", "content": "＜エピローグを生成する＞"}]
# system が無ければ末尾へ
rewritten = UR.rewrite("free_facility_summary", [{"role": "assistant", "content": "a"}])
assert rewritten[-1] == {"role": "user", "content": "＜行動記録を要約する＞"}, rewritten
# user が既にある・対象外のリクエスト・message が空なら触らない
assert UR.rewrite("epilogue_pre_evaluator", [SYSTEM, {"role": "user", "content": "u"}]) is None
assert UR.rewrite("conversation_facilitator", [SYSTEM]) is None
assert UR.rewrite("epilogue_pre_evaluator", []) is None
assert UR.rewrite(None, [SYSTEM]) is None
assert set(UR.USER_TEXTS) == {"shop_item_generator_ordinary", "epilogue_pre_evaluator",
                              "epilogue_generator", "free_facility_summary"}
# リクエストの言語で札を選ぶ。英語は英語の札（lang/en.json）、日本語・省略は日本語の札のまま、
# 表に無い言語は英語の札（TECH.md §5.17）
assert UR.rewrite("shop_item_generator_ordinary", [SYSTEM], "en") == [
    SYSTEM, {"role": "user", "content": "<Trade>"}]
assert UR.rewrite("free_facility_summary", [SYSTEM], "en")[-1]["content"] == "<Summarize the action log>"
for lang in ("ja", None):
    assert UR.rewrite("epilogue_pre_evaluator", [SYSTEM], lang)[-1]["content"] == "＜エピローグを評価する＞", lang
assert UR.rewrite("epilogue_pre_evaluator", [SYSTEM], "ru")[-1]["content"] == "<Evaluate the epilogue>"
UR_EN = json.load(io.open(os.path.join(folder, "lang", "en.json"), encoding="utf-8"))
assert all(UR_EN.get(text) for text in list(UR.USER_TEXTS.values()) + list(UR.TAIL_USER_TEXTS.values())), UR_EN
assert UR.user_text_for("conversation_facilitator", "en") is None

# 家族になろうの返事: 最後の発言が user でなければ末尾へボタンの文言を足す。元の message は書き換えない
FAMILY = "conversation_become_family_response"
family = [{"role": "user", "content": "指示"}, {"role": "user", "content": "<行動: 話しかける>"},
          {"role": "assistant", "content": "発言"}]
rewritten = UR.rewrite_tail(FAMILY, family)
assert rewritten == family + [{"role": "user", "content": "家族になろう"}], rewritten
assert len(family) == 3, "元の message は書き換えない"
assert UR.rewrite_tail(FAMILY, family, "en")[-1] == {"role": "user", "content": "Let's be family."}
for lang in ("ja", None):
    assert UR.rewrite_tail(FAMILY, family, lang)[-1]["content"] == "家族になろう", lang
assert UR.rewrite_tail(FAMILY, family, "ru")[-1]["content"] == "Let's be family."
assert UR.rewrite_tail(FAMILY, [SYSTEM])[-1]["content"] == "家族になろう", "system で終わっても足す"
# 末尾が user・対象外・空・list でないなら触らない
assert UR.rewrite_tail(FAMILY, family + [{"role": "user", "content": "u"}]) is None
assert UR.rewrite_tail("conversation_recruitment_response", family) is None
assert UR.rewrite_tail(FAMILY, []) is None
assert UR.rewrite_tail(FAMILY, None) is None
assert UR.rewrite_tail(None, family) is None
assert not set(UR.TAIL_USER_TEXTS) & set(UR.USER_TEXTS)

# 送り口はローダの窓口 `llm.on_request` が包む。窓口の見張り（watch_aliases）は立てずに、
# 包みの関数を直に取り出して呼ぶ。届くのは llm_manager の send_request と send_request_with_no_structure
# 補うのは Gemini・Claude の送信モジュールが在るときだけ。ローカル・GPT 系には足さない
MANAGER_TARGET = "scripts.llm.llm_manager:send_request"
watched = []
UR_llm = UR.llm
saved = (UR_llm.watch_aliases, UR_llm.request_modules, UR_llm.is_local_runtime)
try:
    UR_llm.reset_requests()
    UR_llm.watch_aliases = lambda ctx_, targets, install, **kw: watched.append((targets, install, kw))
    ctx = Ctx()
    UR.install(ctx)
    assert UR_llm.request_owners() == [Ctx.mod_name], UR_llm.request_owners()
    (targets, install, kw), = watched
    assert MANAGER_TARGET in targets, targets
    for target in targets:
        install(target)
    send = ctx.hooks[MANAGER_TARGET]
    ns_send = ctx.hooks[MANAGER_TARGET + "_with_no_structure"]
    battle_send = ctx.hooks["scripts.llm.llm_manager_battle:send_request"]
    sent = []

    def manager_orig(*args, **kwargs):
        sent.append((args, kwargs))
        return "reply"

    for modules, local, added in ((["scripts.llm.llm_request_claude"], False, True),
                                  (["scripts.llm.llm_request_gemini"], False, True),
                                  (["scripts.llm.llm_request_openai"], False, False),
                                  (["scripts.llm.llm_request_claude"], True, False)):
        del sent[:]
        del ctx.lines[:]
        UR_llm.request_modules = lambda modules=modules: list(modules)
        UR_llm.is_local_runtime = lambda local=local: local
        assert send(manager_orig, "epilogue_generator", [SYSTEM]) == "reply"
        (args, _kwargs), = sent
        assert (len(args[1]) == 2) is added, (modules, local, args)
        assert bool(ctx.lines) is added, ctx.lines
        if added:
            assert ctx.lines == ["cloud model override: inserted user role for epilogue_generator"], ctx.lines
    # キーワードで来た message も来た側のまま差し替える。ほかの送り口と対象外の頼みには当てない
    UR_llm.request_modules = lambda: ["scripts.llm.llm_request_claude"]
    UR_llm.is_local_runtime = lambda: False
    del sent[:]
    send(manager_orig, manager_name="epilogue_generator", message=[SYSTEM], x=2)
    (args, kwargs), = sent
    assert args == () and kwargs == {"manager_name": "epilogue_generator", "x": 2,
                                     "message": [SYSTEM, {"role": "user", "content": "＜エピローグを生成する＞"}]}, kwargs
    del sent[:]
    battle_send(manager_orig, "epilogue_generator", [SYSTEM])
    send(manager_orig, "conversation_facilitator", [SYSTEM])
    assert [len(args[1]) for args, _kwargs in sent] == [1, 1], sent
    # 英語のモジュールの送り口で来たリクエストには英語の札を足す（Request.lang）
    english_send = ctx.hooks.get("scripts.llm.english.llm_manager:send_request")
    assert english_send is not None, sorted(ctx.hooks)
    del sent[:]
    english_send(manager_orig, "epilogue_generator", [SYSTEM])
    (args, _kwargs), = sent
    assert args[1] == [SYSTEM, {"role": "user", "content": "<Generate the epilogue>"}], args
    # user role の無い4件は send_request だけ。構造なしの送り口では足さない（前に包んでいた範囲のまま）
    del sent[:]
    ns_send(manager_orig, "epilogue_generator", [SYSTEM])
    (args, _kwargs), = sent
    assert args[1] == [SYSTEM], args
    # 家族になろうの返事は構造なしの送り口で、プロバイダを問わず末尾へ足す（ローカル・GPT 系も）
    for modules, local in ((["scripts.llm.llm_request_gemini"], False),
                           (["scripts.llm.llm_request_openai"], False),
                           (["scripts.llm.llm_request_claude"], True)):
        del sent[:]
        del ctx.lines[:]
        UR_llm.request_modules = lambda modules=modules: list(modules)
        UR_llm.is_local_runtime = lambda local=local: local
        ns_send(manager_orig, FAMILY, family)
        (args, _kwargs), = sent
        assert args[1] == family + [{"role": "user", "content": "家族になろう"}], (modules, local, args)
        assert ctx.lines == ["cloud model override: appended user turn for " + FAMILY], ctx.lines
    english_ns = ctx.hooks.get("scripts.llm.english.llm_manager:send_request_with_no_structure")
    assert english_ns is not None, sorted(ctx.hooks)
    del sent[:]
    english_ns(manager_orig, FAMILY, family)
    (args, _kwargs), = sent
    assert args[1][-1] == {"role": "user", "content": "Let's be family."}, args
    # 末尾がもう user なら素通し。戦闘の送り口には当てない
    del sent[:]
    ns_send(manager_orig, FAMILY, family + [{"role": "user", "content": "u"}])
    battle_send(manager_orig, FAMILY, family)
    assert [len(args[1]) for args, _kwargs in sent] == [4, 3], sent
finally:
    UR_llm.watch_aliases, UR_llm.request_modules, UR_llm.is_local_runtime = saved
    UR_llm.reset_requests()


# 英語表示では「既定」の印が英語になる（日本語は原文のまま）
from instantale_modloader import i18n  # noqa: E402
assert CL.default_effort("claude-opus-5-5") == "medium（既定）" and CL.default_effort("my-claude") == "既定"
with i18n.override("en"):
    assert CL.default_effort("claude-opus-5-5") == "medium (default)", CL.default_effort("claude-opus-5-5")
    assert CL.default_effort("my-claude") == "Default"

print("ok")
