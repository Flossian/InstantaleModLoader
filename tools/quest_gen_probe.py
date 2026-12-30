# -*- coding: utf-8 -*-
"""依頼の生成（掲示板の `random_quest_generator` と、町を作るときの `settlement_quest_generator`）が
ローカル LLM で失敗する回を、ゲーム抜きで再現して録る。

    python tools\\quest_gen_probe.py                      # 最新の記録を 20 回投げる
    python tools\\quest_gen_probe.py --runs 40 --record 3 # output_data の 3.json を 40 回
    python tools\\quest_gen_probe.py --record all --runs 10
    python tools\\quest_gen_probe.py --town --max-items      # 町を作るときの依頼（3件で1つの返答）
    python tools\\quest_gen_probe.py --commissions --runs 1 # 339_ の指名の依頼の注文を、種類ごとに投げる
    python tools\\quest_gen_probe.py --base-url http://127.0.0.1:51990  # 既に立っているサーバ

実プレイでは、同じ頼みが 100〜120 秒かかって失敗し、ゲームが送り直す回が多い
（約35回中15回。成功は 20〜30 秒。VERIFICATION.md §3.81）。
ゲームで「生成 → 片付ける」を繰り返すのは手間なので、同じ頼みを llama-server へ直に繰り返し投げる。

## 実機に合わせているもの

- 頼み文: ゲーム自身の記録 `output_data\\unknown\\unknown\\random_quest_generator\\N.json` の messages
  （`--town` なら `settlement_quest_generator\\N.json`）
- 型: 頼み文の system に埋め込まれた辞書の書き方から取り出す（`105_` の解析）。grammar の元（`json_schema`）に渡す
- 送る直前の書き換え: `105_` の型の圧縮と `111_` の置換を、実機の `chat` と同じに当てる
- サーバ: ゲームの config.json が指すモデルを、`127_` が書き換えた後と同じ引数で起こす
- 送り方: `/apply-template` で書式を当て、`/completion` に `prompt` と `json_schema` と `n_predict=16384`
  （ゲームの `LlamaCppClient._apply_chat_template` → `_post_with_model_loading_retry` と同じ並び）

ゲームは終了しておくこと（VRAM とポートを取り合う）。

## 出力

- 標準出力: 1回1行（秒・トークン・止まった理由・JSON として読めたか）と集計
- `out\\quest_gen_probe_<時刻>.jsonl`: 1回ごとの記録（途中で止めても残る）
- `out\\quest_gen_probe_<時刻>_fail<N>.txt`: 失敗した回の応答の全文
  失敗の回は、切れた位置（どの欄を書いていたか）と末尾の繰り返しも記録する
"""

from __future__ import annotations

import argparse
import datetime
import glob
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RUNTIME_DIR = os.path.join(ROOT, "runtime")
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
OUT_DIR = os.path.join(ROOT, "out")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from epithet_probe import read_sampling                              # noqa: E402
from llm_ctx_probe import (find_game_dir, http_json, pick_build_dir, popen_server,  # noqa: E402
                           read_live_config, running, wait_ready)
from npc_variety_probe import apply_replacements, load_replace_rules  # noqa: E402

MANAGER = "random_quest_generator"
#: 町を作るときの依頼（`--town`）。1つの返答に `quest_1`〜`quest_3` の3件が入る。
TOWN_MANAGER = "settlement_quest_generator"
#: ゲームが渡す出力の上限（216_ の実測 `options={n_predict=16384}`）。
N_PREDICT = 16384
#: ゲームが渡す起動引数（`out\\llm_speed.log` の LAUNCH と同じ）。サンプリングは config.json から。
#: 127_ の書き換え（`--parallel` とチェックポイント）は 127_ 自身の `rewrite_argv` を通して足す。
CTX_SIZE = 16384
SERVER_FLAGS = ["--ctx-size", str(CTX_SIZE), "--reasoning-budget", "0",
                "--chat-template-kwargs", '{"enable_thinking": false}',
                "--no-mmproj", "--n-gpu-layers", "999", "--cache-reuse", "256"]
TAIL_CHARS = 600

# ------------------------------------------------------------------ 頼み
def records_dir(game_dir, manager=MANAGER):
    return os.path.join(str(game_dir), "output_data", "unknown", "unknown", manager)


def record_paths(game_dir, which, manager=MANAGER):
    folder = records_dir(game_dir, manager)
    paths = sorted(glob.glob(os.path.join(folder, "*.json")),
                   key=lambda p: int(os.path.basename(p).split(".")[0]))
    if not paths:
        raise SystemExit("記録が無い: {}".format(folder))
    if which == "all":
        return paths
    chosen = []
    for number in str(which).split(","):
        wanted = os.path.join(folder, "{}.json".format(number.strip()))
        if not os.path.isfile(wanted):
            raise SystemExit("記録が無い: {}".format(wanted))
        chosen.append(wanted)
    return chosen


def load_compact_module():
    """`105_` を読む（型の取り出しと圧縮は実機と同じ関数を使う）。"""
    matches = sorted(name for name in os.listdir(MODS_DIR) if name.endswith("_fix_schema_compact"))
    folder = os.path.join(MODS_DIR, matches[0])
    with io.open(os.path.join(folder, "mod.json"), encoding="utf-8") as fh:
        entry = json.load(fh)["entry"]
    spec = importlib.util.spec_from_file_location("schema_compact_mod", os.path.join(folder, entry))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class NoSchema(Exception):
    """プロンプトに型が書かれていない記録（型を別に渡す送り先の物）。"""


def read_requests(game_dir, which, manager, compact_mod, replace):
    """`[(記録, 送る messages, json_schema, 元の messages)]`。型の読めない記録は、番号で選んだとき以外は飛ばす。"""
    named = which not in (None, "", "latest", "all")
    paths = record_paths(game_dir, which if named else "all", manager)
    if not named and which != "all":
        paths = paths[::-1]             # いちばん新しい、読める記録
    found, skipped = [], 0
    for path in paths:
        try:
            found.append((path,) + build_request(path, compact_mod, replace))
        except NoSchema as exc:
            if named:
                raise SystemExit(str(exc))
            skipped += 1
            continue
        if not named and which != "all":
            break
    if skipped:
        print("  型の読めない記録を飛ばした: {} 件".format(skipped))
    if not found:
        raise SystemExit("型の読める記録が無い: {}".format(records_dir(game_dir, manager)))
    return found


def build_request(path, compact_mod, replace):
    """`(送る messages, json_schema, 元の messages)`。型が読めなければ `NoSchema`。"""
    with io.open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    original = [{"role": m["role"], "content": m["content"]} for m in data["messages"]]
    schema = None
    sent = []
    for message in original:
        text = message["content"]
        start = compact_mod.find_schema_start(text)
        if schema is None and start >= 0:
            schema, _end = compact_mod.parse_literal(text, start)
        result = compact_mod.compact_embedded_schema(text)
        sent.append({"role": message["role"], "content": result[0] if result else text})
    if not isinstance(schema, dict):
        raise NoSchema("型が頼み文から読めない: {}".format(path))
    sent, _hits = apply_replacements(replace, sent)
    return sent, schema, original


def load_runaway_module():
    """`139_` を読む（`--max-items` は MOD と同じ表と関数で上限を付ける）。"""
    matches = sorted(name for name in os.listdir(MODS_DIR)
                     if name.endswith("_fix_quest_generation_runaway"))
    folder = os.path.join(MODS_DIR, matches[0])
    with io.open(os.path.join(folder, "mod.json"), encoding="utf-8") as fh:
        entry = json.load(fh)["entry"]
    spec = importlib.util.spec_from_file_location("quest_runaway_mod", os.path.join(folder, entry))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_speed_module():
    """`127_` を読む（起動引数は MOD と同じ関数で書き換える。旗をサーバが知っているかも MOD が見る）。"""
    matches = sorted(name for name in os.listdir(MODS_DIR) if name.endswith("_llm_response_speed"))
    folder = os.path.join(MODS_DIR, matches[0])
    with io.open(os.path.join(folder, "mod.json"), encoding="utf-8") as fh:
        entry = json.load(fh)["entry"]
    # 127_ は同じフォルダの schema_compact を相対 import で読むので、フォルダをパッケージとして読む
    spec = importlib.util.spec_from_file_location("llm_speed_mod", os.path.join(folder, entry),
                                                  submodule_search_locations=[folder])
    module = importlib.util.module_from_spec(spec)
    sys.modules["llm_speed_mod"] = module
    spec.loader.exec_module(module)
    return module


# ------------------------------------------------------------------ 失敗の読み取り
def open_path(text):
    """途中で切れた JSON の、いま書いている位置（鍵と添え字の並び）。"""
    stack = []          # [("obj", 直近の鍵) | ("arr", 添え字)]
    in_string = escape = False
    key_buffer = None
    last_string = ""
    for char in text:
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
                last_string = key_buffer or ""
                key_buffer = None
            else:
                if key_buffer is not None:
                    key_buffer += char
            continue
        if char == '"':
            in_string = True
            key_buffer = ""
        elif char == "{":
            stack.append(["obj", None])
        elif char == "[":
            stack.append(["arr", 0])
        elif char in "}]":
            if stack:
                stack.pop()
        elif char == ":":
            if stack and stack[-1][0] == "obj":
                stack[-1][1] = last_string
        elif char == ",":
            if stack and stack[-1][0] == "arr":
                stack[-1][1] += 1
    path = []
    for kind, value in stack:
        path.append(str(value) if kind == "obj" else "[{}]".format(value))
    return "/".join(p for p in path if p not in ("None",)) + (" (文字列の途中)" if in_string else "")


def repeated_tail(text, max_unit=200, min_repeats=3):
    """末尾で同じ並びが続いていれば `(並び, 回数)`。無ければ None。"""
    tail = text[-4000:]
    best = None
    for unit in range(2, max_unit + 1):
        piece = tail[-unit:]
        count = 1
        while tail.endswith(piece * (count + 1)):
            count += 1
        if count >= min_repeats and (best is None or unit * count > len(best[0]) * best[1]):
            best = (piece, count)
    return best


_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def schema_errors(value, node, root, path="$", limit=20):
    """型（pydantic が吐く JSON Schema の範囲）に照らした食い違いの一覧。空なら型どおり。

    見るのは type / properties / required / enum / const / $ref / anyOf / items と、件数の上限。
    jsonschema が手元に無いので、ゲームの型が使っている範囲だけを見る。
    """
    errors = []

    def add(message):
        if len(errors) < limit:
            errors.append(message)

    def walk(value, node, path):
        if len(errors) >= limit or not isinstance(node, dict):
            return
        if "$ref" in node:
            name = node["$ref"].rsplit("/", 1)[-1]
            walk(value, (root.get("$defs") or {}).get(name, {}), path)
            return
        if "anyOf" in node:
            for option in node["anyOf"]:
                trial = schema_errors(value, option, root, path, limit=1)
                if not trial:
                    return
            add("{}: どの候補（anyOf）にも当たらない: {}".format(path, json.dumps(value, ensure_ascii=False)[:80]))
            return
        if "const" in node and value != node["const"]:
            add("{}: {!r} は {!r} でない".format(path, value, node["const"]))
        if "enum" in node and value not in node["enum"]:
            add("{}: {!r} は候補 {} に無い".format(path, value, node["enum"]))
        kind = node.get("type")
        if kind == "integer":
            if isinstance(value, bool) or not isinstance(value, int):
                add("{}: 整数でない: {!r}".format(path, value))
        elif kind == "number":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                add("{}: 数でない: {!r}".format(path, value))
        elif kind in _TYPES and not isinstance(value, _TYPES[kind]):
            add("{}: {} でない: {}".format(path, kind, type(value).__name__))
            return
        if isinstance(value, dict):
            props = node.get("properties") or {}
            for key in node.get("required") or []:
                if key not in value:
                    add("{}: 必須の {} が無い".format(path, key))
            for key, sub in value.items():
                if key in props:
                    walk(sub, props[key], "{}.{}".format(path, key))
        elif isinstance(value, list):
            if "maxItems" in node and len(value) > node["maxItems"]:
                add("{}: {}件（上限 {}）".format(path, len(value), node["maxItems"]))
            for index, item in enumerate(value):
                walk(item, node.get("items") or {}, "{}[{}]".format(path, index))

    walk(value, node, path)
    return errors


def judge(content, schema):
    """`(読めたか, 理由)`。JSON として読め、型に照らして全項目が型どおりなら読めた。"""
    try:
        data = json.loads(content)
    except ValueError as exc:
        return False, "JSON として読めない: {}".format(str(exc)[:80])
    if not isinstance(data, dict):
        return False, "辞書でない"
    errors = schema_errors(data, schema, schema)
    if errors:
        return False, "型と食い違う: {}".format("; ".join(errors[:3]))
    return True, "ok"


def count_lists(quest):
    """依頼1件の配列の件数。上限に張り付いていないか（無理に止めていないか）を見る。"""
    enemies = [e for e in quest.get("enemies") or [] if isinstance(e, dict)]
    return {
        "events": len(quest.get("events") or []),
        "enemies": len(enemies),
        "types": [str(e.get("type")) for e in enemies],
        "locations": len((quest.get("area") or {}).get("locations") or []),
        "drops": [len(((e.get("data") or {}).get("drops")) or []) for e in enemies],
    }


def count_reply(data):
    """返答の件数。町の返答は `quest_1`〜`quest_3` ごとに数える。"""
    if "enemies" in data:
        return count_lists(data)
    return {name: count_lists(quest) for name, quest in data.items() if isinstance(quest, dict)}


# ------------------------------------------------------------------ 送信
# ------------------------------------------------------------------ 339_ の指名の依頼
#: 注文を試す勢力。1つ目が依頼主、2つ目が相手、3つ目は関わらせない勢力。
COMMISSION_BOOK = {
    "factions": [{"id": "f1", "name": "灰冠騎士団", "kind": "騎士団", "note": "街道と砦を守り、規律と誓いを重んじる"},
                 {"id": "f2", "name": "黒縄商会", "kind": "商人の組合", "note": "金貸しと密売で街を縛り、逆らう者を力で黙らせる"},
                 {"id": "f3", "name": "星詠みの塔", "kind": "学者の集まり", "note": "空の動きを読み、争いには加わらない"}],
    "relations": {"f1|f2": {"stage": -2}, "f1|f3": {"stage": 0}, "f2|f3": {"stage": 0}}}


def commission_requests(request, keys):
    """記録1件の土地の描写の後ろを、339_ の種類ごとの注文に差し替えた頼み。"""
    matches = sorted(name for name in os.listdir(MODS_DIR) if name.endswith("_town_factions"))
    folder = os.path.join(MODS_DIR, matches[0])
    spec = importlib.util.spec_from_file_location("commission_probe_mod", os.path.join(folder, "town_factions.py"),
                                                  submodule_search_locations=[folder])
    module = importlib.util.module_from_spec(spec)
    sys.modules["commission_probe_mod"] = module
    spec.loader.exec_module(module)
    commission = sys.modules["commission_probe_mod.commission"]
    _path, messages, schema, original = request
    out = []
    for kind in commission.KINDS:
        if keys and kind["key"] not in keys:
            continue
        brief = commission.brief_text(COMMISSION_BOOK, "f1", kind, "f2" if kind["rival"] else None, "ja")
        sent = []
        for message in messages:
            text = message["content"]
            start, end = text.find("- area_description: "), text.find("\n\n【要件】")
            if message["role"] == "user" and 0 <= start < end:
                cut = text.find("\n\n【", start)     # 記録に入っていた、ほかの MOD の注文は外す
                text = text[:min(cut, end)] + brief + text[end:]
            sent.append({"role": message["role"], "content": text})
        out.append((kind["key"], sent, schema, original))
    return out


def commission_findings(key, quest):
    """できた依頼に、依頼主と相手の名前がどこに出るか。`(合っていたか, 1行)`。"""
    owner, rival, other = (row["name"] for row in COMMISSION_BOOK["factions"])
    foes = [json.dumps(foe, ensure_ascii=False) for foe in list(quest.get("enemies") or []) + [quest.get("boss")]]
    paper = json.dumps([quest.get(name) for name in ("quest_title", "client_name", "request_summary", "client_statement")],
                       ensure_ascii=False)
    whole = json.dumps(quest, ensure_ascii=False)
    aimed = key in ("strike", "hunt", "sabotage", "raid", "foil", "rescue")
    counts = {"依頼主": owner in (quest.get("request_summary") or ""), "依頼人": owner in (quest.get("client_name") or ""),
              "相手": rival in (quest.get("request_summary") or ""), "敵に相手の名前": sum(rival in foe for foe in foes),
              "敵の数": len(foes), "ボスが相手": rival in json.dumps(quest.get("boss"), ensure_ascii=False)}
    ok = counts["依頼主"] and other not in whole and (
        counts["相手"] and counts["ボスが相手"] if aimed else rival not in whole)
    return ok, "{} {} {}\n         依頼人: {}\n         {}\n         ボス: {}".format(
        quest.get("quest_title"), json.dumps(counts, ensure_ascii=False), "" if owner in paper else "依頼主の名前が無い",
        quest.get("client_name"), quest.get("request_summary"),
        " / ".join(re.findall(r'"name": "([^"]+)"', json.dumps(quest.get("boss"), ensure_ascii=False))[:1]))


def generate(base, messages, schema, sampling, timeout):
    applied = http_json(base + "/apply-template", {"messages": messages}, timeout=60)
    prompt = applied.get("prompt")
    if not isinstance(prompt, str):
        raise RuntimeError("apply-template の答えに prompt が無い: {}".format(list(applied)))
    body = {"prompt": prompt, "json_schema": schema, "n_predict": N_PREDICT,
            "cache_prompt": True}
    body.update(sampling)
    started = time.time()
    got = http_json(base + "/completion", body, timeout=timeout)
    seconds = time.time() - started
    timings = got.get("timings") or {}
    return {"seconds": round(seconds, 2), "content": got.get("content") or "",
            "stop_type": got.get("stop_type"), "tokens": got.get("tokens_predicted")
            or timings.get("predicted_n"), "prompt_tokens": timings.get("prompt_n"),
            "tok_per_s": timings.get("predicted_per_second")}


def main():
    ap = argparse.ArgumentParser(description="依頼の生成の失敗をゲーム抜きで再現する。")
    ap.add_argument("--runs", type=int, default=20, help="1つの記録あたりの回数（既定 20）")
    ap.add_argument("--record", default="latest", help="output_data の記録の番号（1,2,3 のように並べてよい） / latest / all")
    ap.add_argument("--town", action="store_true",
                    help="町を作るときの依頼（settlement_quest_generator）の記録を投げる")
    ap.add_argument("--no-replace", action="store_true", help="111_ の置換を当てない（比較用）")
    ap.add_argument("--max-items", action="store_true",
                    help="139_ と同じ件数の上限を型の並びに付けて送る（上限は 139_ の既定値。設定画面で変えた値は読まない。変えるなら --enemies）")
    ap.add_argument("--enemies", type=int, default=None,
                    help="--max-items の敵の上限（139_ の設定 ENEMY_LIMIT）を差し替える（わざと打ち切らせる試し）")
    ap.add_argument("--commissions", nargs="?", const="all", default=None, metavar="種類",
                    help="339_ の指名の依頼の注文を種類ごとに投げ、依頼主と相手の名前が入ったかを数える（strike,raid のように絞れる）")
    ap.add_argument("--save-all", action="store_true", help="成功した回の出力も全文を保存する")
    ap.add_argument("--base-url", help="既に立っているサーバ（http://127.0.0.1:<port>。/v1 は付けない）")
    ap.add_argument("--model-pattern", default=None, help="起こす GGUF の絞り込み（既定は config.json のモデル名）")
    ap.add_argument("--game-dir")
    ap.add_argument("--port", type=int, default=51990)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--tag", default="")
    args = ap.parse_args()

    game_dir = find_game_dir(args.game_dir)
    settings = read_live_config(game_dir).get("ai_setting") or {}
    sampling = read_sampling(settings)
    compact_mod = load_compact_module()
    replace = None if args.no_replace else load_replace_rules()
    requests = read_requests(game_dir, args.record, TOWN_MANAGER if args.town else MANAGER, compact_mod, replace)
    if args.commissions:
        requests = commission_requests(requests[0], None if args.commissions == "all" else args.commissions.split(","))
    if args.max_items:
        runaway = load_runaway_module()
        if args.enemies is not None:
            runaway.ENEMY_LIMIT = args.enemies
        limited = []
        for path, messages, schema, original in requests:
            schema, applied = runaway.with_max_items(schema, runaway.limits())
            limited.append((path, messages, schema, original))
        requests = limited
        print("  件数の上限: {}".format(", ".join(applied)))

    os.makedirs(OUT_DIR, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = os.path.join(OUT_DIR, "quest_gen_probe_{}{}".format(
        stamp, ("_" + args.tag) if args.tag else ""))
    proc = handle = None
    rows = []
    try:
        if args.base_url:
            base = args.base_url.rstrip("/")
        else:
            busy = running("instantale.exe", "llama-server.exe")
            if busy:
                print("  ゲームか LLM サーバが動いている: {}。終了してから実行すること。".format(", ".join(busy)))
                return 2
            pattern = args.model_pattern or ((settings.get("local_model_setting") or {})
                                             .get("local_llm") or {}).get("name") or ""
            models_dir = os.path.join(str(game_dir), "runtime", "models", "llama_cpp")
            found = sorted(name for name in os.listdir(models_dir)
                           if name.lower().endswith(".gguf") and pattern.lower() in name.lower())
            if len(found) != 1:
                print("  --model-pattern {!r} で1つに決まらない: {}".format(pattern, found))
                return 2
            model = os.path.join(models_dir, found[0])
            backend = (settings.get("local_model_setting") or {}).get("llm_backend",
                                                                       "llama-cpp-completion-cuda")
            server = pick_build_dir(game_dir, backend) / "llama-server.exe"
            print("  モデル: {}".format(found[0]))
            print("  起動中（読み込みに数分かかることがある）…", flush=True)
            handle = io.open(base_name + "_server.log", "w", encoding="utf-8", errors="replace")
            command = [str(server), "-m", model, "--host", "127.0.0.1", "--port", str(args.port),
                       "--temp", str(sampling["temperature"]), "--top-p", str(sampling["top_p"]),
                       "--top-k", str(sampling["top_k"])] + SERVER_FLAGS
            command, _changes = load_speed_module().rewrite_argv(command)
            proc = popen_server(command, stdout=handle, stderr=subprocess.STDOUT)
            if not wait_ready(args.port, 600, proc):
                print("  起動しなかった。{} を読むこと。".format(base_name + "_server.log"))
                return 1
            base = "http://127.0.0.1:{}".format(args.port)

        print("  サンプリング: {}  出力の上限: {}".format(sampling, N_PREDICT))
        print("  置換ルール: {}".format(replace[2] if replace else "当てない"))
        jsonl = io.open(base_name + ".jsonl", "a", encoding="utf-8")
        failures = 0
        for path, messages, schema, _original in requests:
            name = os.path.basename(path)
            print("  記録 {}（送る字数 {}）".format(name, sum(len(m["content"]) for m in messages)))
            for run in range(1, args.runs + 1):
                try:
                    got = generate(base, messages, schema, sampling, args.timeout)
                except (urllib.error.URLError, OSError, ValueError, RuntimeError) as exc:
                    print("    {:>3}: 送信に失敗 {}".format(run, exc), flush=True)
                    continue
                ok, why = judge(got["content"], schema)
                row = {"record": name, "run": run, "ok": ok, "why": why,
                       "seconds": got["seconds"], "tokens": got["tokens"],
                       "stop_type": got["stop_type"], "chars": len(got["content"]),
                       "prompt_tokens": got["prompt_tokens"], "tok_per_s": got["tok_per_s"]}
                if ok and args.save_all:
                    keep_path = "{}_ok_{}_{}.json".format(base_name, name.split(".")[0], run)
                    with io.open(keep_path, "w", encoding="utf-8") as fh:
                        fh.write(got["content"])
                    row["file"] = os.path.basename(keep_path)
                if ok:
                    row["counts"] = count_reply(json.loads(got["content"]))
                if ok and args.commissions:
                    row["fits"], row["found"] = commission_findings(name, json.loads(got["content"]))
                if not ok:
                    failures += 1
                    row["at"] = open_path(got["content"])
                    rep = repeated_tail(got["content"])
                    row["repeat"] = {"unit": rep[0], "times": rep[1]} if rep else None
                    row["tail"] = got["content"][-TAIL_CHARS:]
                    fail_path = "{}_fail{}.txt".format(base_name, failures)
                    with io.open(fail_path, "w", encoding="utf-8") as fh:
                        fh.write(got["content"])
                    row["file"] = os.path.basename(fail_path)
                rows.append(row)
                jsonl.write(json.dumps(row, ensure_ascii=False) + "\n")
                jsonl.flush()
                line = "    {:>3}: {:>6.1f}s {:>6} tok {:>5} {} {}".format(
                    run, got["seconds"], got["tokens"] or "?", got["stop_type"] or "?",
                    "OK " if ok else "NG ", json.dumps(row.get("counts"), ensure_ascii=False) if ok else why)
                if not ok:
                    line += "\n         位置: {}  繰り返し: {}".format(
                        row["at"], (repr(row["repeat"]["unit"][:60]) + " ×{}".format(row["repeat"]["times"]))
                        if row["repeat"] else "無し")
                if "found" in row:
                    line += "\n         {} {}".format("合" if row["fits"] else "外", row["found"])
                print(line, flush=True)
        jsonl.close()
    finally:
        if proc is not None:
            proc.kill()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        if handle is not None:
            handle.close()

    if rows:
        ok_rows = [r for r in rows if r["ok"]]
        ng_rows = [r for r in rows if not r["ok"]]
        def stats(group, key):
            values = sorted(r[key] for r in group if isinstance(r.get(key), (int, float)))
            return "{}〜{}（中央 {}）".format(values[0], values[-1], values[len(values) // 2]) if values else "-"
        print()
        print("  成功 {} / 失敗 {}（全 {} 回）".format(len(ok_rows), len(ng_rows), len(rows)))
        print("  成功: 秒 {}  トークン {}".format(stats(ok_rows, "seconds"), stats(ok_rows, "tokens")))
        if ng_rows:
            print("  失敗: 秒 {}  トークン {}".format(stats(ng_rows, "seconds"), stats(ng_rows, "tokens")))
            for r in ng_rows:
                print("    {} #{} {} 位置={} 繰り返し={} -> {}".format(
                    r["record"], r["run"], r["stop_type"], r["at"],
                    (repr(r["repeat"]["unit"][:40]) + "×{}".format(r["repeat"]["times"])) if r["repeat"] else "無し",
                    r["file"]))
        print("  記録: {}.jsonl".format(base_name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
