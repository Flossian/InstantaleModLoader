# -*- coding: utf-8 -*-
"""111_llm_prompt_replace.py をゲーム抜きで通す。

    python tools/tests/test_llm_prompt_replace.py

偽の `LlamaCppClient` と偽の `ctx` を差し込み、次を確認する。

  書式     … タブ / `#offtab:` / `#off:` / コメント / 確率の省略と読み取り
  同梱     … 同梱の `llm_replacements.txt` を警告なしで読めること
  復号     … `\\n` `\\uXXXX` を実際の文字に直すこと（本文は復号済みなので）
  正規表現 … `$1` `${name}` `$&` `$$` の読み替えと、存在しない番号の扱い
  確率     … グループごとに1回だけ抽選すること・合計 100 超・0%
  経路     … 窓口の後の段（`prompts.window(…, late=True)`。全部の頼み）に載り、送り口（`llm.send_through`）で当たること。
             送り口の内側の地点（_apply_chat_template / payload）を直に呼んでも書き換えないこと
             （前の版は `wrap_outgoing` でこの3つの地点を包んでいた）
  1回だけ  … 1回の頼みで抽選は1回だけ（出力の記憶も残してある）
  置き場所 … `state\\` の手元のルール → 旧い置き場（MOD フォルダ）→ 同梱の既定の順。
             設定 `RULES_PATH` の指定が最優先（絶対・相対・フォルダ）。
             指定しない限り外（`settings\\`・プロキシ）は見ないこと
  配布     … 手元のファイルが配布物に入らないこと（＝更新で消えない根拠）
  再読込   … ファイルを書き換えると次のリクエストから効くこと
  壊さない … ルールが無い・読めない・例外が出た場合に文章をそのまま送ること
  繰り返し … 同じ文面の `[REPLACE]` は1プロセスで1行、以後は `[TALLY]` に回数をまとめること。
             `[RULES] 読込` は同じルールファイルなら繰り返さないこと。ログが世代送りされたら書き直すこと

**確率の抽選は
`roll` を差し替えて固定する**（乱数のままでは「1回だけ抽選している」ことを確かめられない）。
実経路の検証は偽クライアントの `chat` を呼んで行うので、
`wrap` した層の引数の受け渡しまで一緒に通る。
"""
import glob
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir))
RUNTIME_DIR = os.path.join(ROOT, "runtime")
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
STATE_DIR = os.path.join(ROOT, "state")   # 手元のルールの置き場（ゲームと同じ判定にするため）

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)


def find_mod(suffix):
    """mod を **番号を除いた名前** で探す（番号は振り直されることがある）。"""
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
    return folder, os.path.join(folder, entry)


MOD_DIR, MOD_PATH = find_mod("_llm_prompt_replace")

# 仕掛ける場所はローダの語彙（`instantale_modloader.llm`）。
# 経路の定数と見張りの間隔はそちらにあるので、
# テストからもそちらを触る（TECH.md §3.2.3）。
from instantale_modloader import llm as ml_llm          # noqa: E402

# ゲームが自分で保存した実プロンプト。
# 無ければ実データの照合だけ飛ばす。
GAME_DIR = r"C:\Program Files\Epic Games\Instantaleq6Ve7"
REAL_FILE_SAMPLE = 1200          # 実データは間引いて読む（全件は1万件を超える）


def load_mod():
    spec = importlib.util.spec_from_file_location(
        "mod_llm_prompt_replace", MOD_PATH, submodule_search_locations=[MOD_DIR])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_neighbour_part(suffix, filename):
    """他の mod の部品のファイルを読む（`127_` のスキーマ圧縮の関数を借りるため）。"""
    folder, _path = find_mod(suffix)
    spec = importlib.util.spec_from_file_location(
        "neighbour" + suffix + "_" + filename[:-3], os.path.join(folder, filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mod = load_mod()

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print("{} {}{}".format("ok  " if ok else "FAIL", name,
                           "" if ok else "  <- " + str(detail)))


# --------------------------------------------------------------------------
# 偽のゲーム側
# --------------------------------------------------------------------------
#: 偽のローカルの送信の送り口と頼みの名前。窓口の後の段の書き換えは送り口（`llm.send_through`）で当たる（TECH.md §5.18）。
JA_SEND = "scripts.llm.llm_manager:send_request"
LOCAL_MANAGER = "local_request"


class FakeClient(object):
    """`LlamaCppClient` の3つの地点だけを持つ偽物。

    本物と同じ入れ子（`chat` → `_apply_chat_template` → `_post_...`）にしてある。
    `chat` は送り口（ローダの窓口の包みの中身 `llm.send_through`）を通して送る。前の版の MOD は `wrap_outgoing` で
    この3つの地点を包んでいたが、今は窓口の後の段なので、地点を直に呼んでも書き換わらない。
    """

    def __init__(self):
        self.sent = []          # 実際に送られた（＝一番内側に届いた）文章

    def chat(self, model, messages, format=None, lang=None):
        """`lang` は送り口のモジュールの言語（省けば今のプロンプトの言語）。"""
        target = ml_llm.language_target(JA_SEND, lang or ml_llm.prompt_language()) or JA_SEND
        return ml_llm.send_through(target, False,
                                   lambda manager_name, message, structure=None: self._send(model, message),
                                   (LOCAL_MANAGER, messages, None), {})

    def _send(self, model, messages):
        prompt = self._apply_chat_template(model, messages)
        return self._post_with_model_loading_retry("/completion",
                                                   {"prompt": prompt, "json_schema": {}})

    def _apply_chat_template(self, model, messages, timeout=None):
        return "\n".join(m.get("content") or "" for m in messages)

    def _post_with_model_loading_retry(self, url, payload, timeout=None):
        self.sent.append(payload["prompt"])
        return {"content": "ok"}


class FakeLlmManager(object):
    """`llm_manager` が持つ `send_request*` の別名の偽物。

    本物はモジュール関数なので **self が無い**。
    インスタンス属性の関数として持たせて、
    `FakeCtx.wrap` もこちらには self を差し込まない。
    `__module__` は from-import 元（＝送信モジュール）の名前になるので、
    偽物にもそれを付ける。
    MOD はここから site（プロバイダ名）を採る。
    """

    BACKEND = "scripts.llm.request_llm_inference_gemini_test_streaming"

    def __init__(self, backend=None):
        self.sent = []          # 実際に送られた本文（リストのリスト）

        def send_request(manager_name, message, structure,
                         model=None, max_tokens=30000, timeout=None):
            self.sent.append([m.get("content") or "" for m in message])
            return {"content": "ok"}

        def send_request_with_no_structure(manager_name, message,
                                           model=None, max_tokens=30000,
                                           timeout=30):
            self.sent.append([m.get("content") or "" for m in message])
            return "ok"

        send_request.__module__ = backend or self.BACKEND
        send_request_with_no_structure.__module__ = backend or self.BACKEND
        self.send_request = send_request
        self.send_request_with_no_structure = send_request_with_no_structure


class FakeCtx(object):
    """`apply(ctx)` が使うぶんだけの ctx。`wrap` は偽クライアントに当てる。

    `mod_dir` も `state_dir` も**本物を指さない**。
    本物を渡すと同梱のルールや手元のルールで動いてしまい、
    テストがその中身に左右される（同梱ルールは `test_real_prompts` で当てる）。
    """

    #: 真なら、部品（`llm_manager_battle` など）ごとに別の送信口を持つ（main_026 の形。各部品の
    #: `send_request` を言語の包みで包み直すので別の関数になる）。偽なら全部が `manager` を指す（main_025 まで）。
    SPLIT = False

    def manager_for(self, target):
        module = target.partition(":")[0]
        if not self.SPLIT or module == "scripts.llm.llm_manager":
            return self.manager
        return self.managers.setdefault(module, FakeLlmManager())

    def __init__(self, client, out_dir, mod_dir=None):
        self.client = client
        self.manager = FakeLlmManager()     # llm_manager の別名（クラウド経路）
        self.managers = {}                  # SPLIT のときの部品ごとの送信口
        self.out_dir = out_dir
        self.runtime_dir = os.path.join(out_dir, "runtime")
        self.mod_dir = mod_dir or os.path.join(out_dir, "mod")
        self.state_dir = os.path.join(out_dir, "state")   # 手元のルールの置き場
        self.game_dir = os.path.join(out_dir, "game")
        self.api = 1
        self.lines = []
        self.errors = []

    # -- ローダの API --------------------------------------------------------
    def log(self, msg, level="INFO"):
        self.lines.append("{} {}".format(level, msg))

    def log_exc(self, msg):
        import traceback
        self.errors.append(msg + "\n" + traceback.format_exc())

    def out_path(self, *parts):
        path = os.path.join(self.out_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    # ログは本物の `ctx.logger` をそのまま借りる。
    # ここを自前で書くと、
    # 検査だけが別のログ処理を通ることになる（`write_json` と同じ理由）。
    _mod = None

    def logger(self, name, **kw):
        import instantale_modloader as _ml
        return _ml.ModContext.logger(self, name, **kw)

    # 閉じるときの `on_stop` をつなぐ処理（版8）。ゲームが無いので控えるだけで走らせない。
    def on_ready(self, fn, key=None, **kw):
        self.ready = getattr(self, "ready", [])
        self.ready.append((key, fn))

    def wrap(self, target, required=True, **_kw):
        name = target.partition(":")[2].rsplit(".", 1)[-1]

        # llm_manager の別名はモジュール関数なので self を差し込まず、
        # インスタンス（＝偽モジュール）の属性を入れ替える。
        if "llm_manager" in target:
            manager = self.manager_for(target)

            def decorate_manager(fn):
                original = getattr(manager, name)

                def wrapper(*args, **kwargs):
                    return fn(original, *args, **kwargs)

                # 本物のローダと同じく、包んだ先の名前を印に付ける。偽物の部品はどれも同じ送信口を指すので
                # （main_025 までと同じ形）、ローダはこの印で別名を見分けて二重に包まない。
                setattr(wrapper, "__instantale_patch__", target)
                wrapper.__original__ = original
                setattr(manager, name, wrapper)
                return fn
            return decorate_manager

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
            manager = self.manager_for(target)
            return manager, name, getattr(manager, name, None)
        return type(self.client), name, getattr(type(self.client), name, None)

    def superseded(self):
        return False              # テスト中に注入し直しは起きない


def revert_client():
    """`wrap` で差し替えたメソッドを素に戻す（テスト間で層を積まないため）。"""
    for name in ("chat", "_apply_chat_template", "_post_with_model_loading_retry"):
        setattr(FakeClient, name, getattr(_PRISTINE, name))


class _Pristine(object):
    pass


_PRISTINE = _Pristine()
for _name in ("chat", "_apply_chat_template", "_post_with_model_loading_retry"):
    setattr(_PRISTINE, _name, FakeClient.__dict__[_name])


def arm(rules_text, out_dir, roll=None, settings=None):
    """偽 MOD フォルダにルールを置いて `apply(ctx)` を通す。

    `(client, ctx, rules_path)` を返す。
    `roll` を渡すと抽選を固定する。
    ログの控え（書いた文面と数えた回数。1プロセスに1組）は捨てて、新しい起動から始める
    （残すと、前の検査で書いた文面の `[REPLACE]` が数えるだけになる）。
    """
    fresh_process()
    revert_client()
    mod.LOG_REPLACE = True
    mod.LOG_RULES = True
    for name, value in (settings or {}).items():
        setattr(mod, name, value)
    if roll is not None:
        mod._roll = roll

    # 既定側（`llm_replacements.default.txt`）に置く。
    # 手元のファイルが優先されることは `test_self_contained` で別に見る。
    mod_dir = os.path.join(out_dir, "mod")
    os.makedirs(mod_dir, exist_ok=True)
    rules_path = os.path.join(mod_dir, "llm_replacements.default.txt")
    if rules_text is None:
        if os.path.isfile(rules_path):
            os.remove(rules_path)
    else:
        with io.open(rules_path, "w", encoding="utf-8") as fh:
            fh.write(rules_text)
    client = FakeClient()
    ctx = FakeCtx(client, out_dir)
    # 窓口の登録と送り口の包みの印を忘れる（ctx ごとに偽の送り口を包み直す。前の ctx の登録を残さない）
    ml_llm.reset_requests()
    mod.apply(ctx)
    return client, ctx, rules_path


def fresh_process():
    """ログの控えを捨てる（ゲームを起動し直した形）。"""
    attr = getattr(mod, "LOG_STORE_ATTR", None)
    if attr and hasattr(sys, attr):
        delattr(sys, attr)


def reapply(out_dir):
    """同じ注入の中で遅れて当て直す boot の形。ルールファイルも控えもそのまま。"""
    revert_client()
    client = FakeClient()
    ctx = FakeCtx(client, out_dir)
    # 窓口の登録と送り口の包みの印を忘れる（ctx ごとに偽の送り口を包み直す。前の ctx の登録を残さない）
    ml_llm.reset_requests()
    mod.apply(ctx)
    return client, ctx


def read_log(out_dir):
    path = os.path.join(out_dir, "prompt_bloat.log")
    if not os.path.isfile(path):
        return ""
    with io.open(path, encoding="utf-8") as fh:
        return fh.read()


def reset_settings():
    mod.LOG_REPLACE = True
    mod.LOG_RULES = True
    mod._roll = _REAL_ROLL


_REAL_ROLL = mod._roll


# --------------------------------------------------------------------------
# 1. 書式
# --------------------------------------------------------------------------
def test_format():
    lines = [
        "\ufeff# コメント",
        "",
        "#tab:標準",
        "#off:切った行=>効かない",
        "  古い=>新しい  ",
        "確率つき=>替わった=>60",
        "確率0=>替わらない=>0",
        "確率のふり=>替わった=>200",          # 0-100 の外＝置換後の一部として扱う
        "#offtab:切ったタブ",
        "無効タブの中=>効かない",
        "#tab:また有効",
        "戻った=>効く",
        "壊れた行",
    ]
    rules, warnings = mod.parse_rules(lines)
    froms = [rule.from_text for rule in rules]
    check("書式: 有効な行だけ読む",
          froms == ["古い", "確率つき", "確率0", "確率のふり", "戻った"], froms)
    check("書式: 前後の空白を落とす", rules[0].to_text == "新しい", rules[0].to_text)
    check("書式: 確率を読む",
          [rule.prob for rule in rules] == [100, 60, 0, 100, 100],
          [rule.prob for rule in rules])
    check("書式: 0-100 の外は置換後の一部",
          rules[3].to_text == "替わった=>200", rules[3].to_text)
    check("書式: 壊れた行は警告して捨てる",
          len(warnings) == 1 and "壊れた行" in warnings[0], warnings)


def test_decode():
    rules, warnings = mod.parse_rules([
        "改行=>1行目\\n2行目",
        "\\u3042い=>う\\u3048",
        "本物の円記号=>C:\\\\Users",
        "知らない逃げ=>そのまま\\d+",
    ])
    by_from = {rule.from_text: rule for rule in rules}
    check("復号: 置換後の \\n は改行になる",
          by_from["改行"].to_text == "1行目\n2行目", repr(by_from["改行"].to_text))
    check("復号: 置換前は素の形と復号した形の両方を登録",
          "\\u3042い" in by_from and "あい" in by_from, sorted(by_from))
    check("復号: 復号した側の置換後も復号済み",
          by_from["あい"].to_text == "うえ", by_from["あい"].to_text)
    check("復号: \\\\ は本物の円記号1つ",
          by_from["本物の円記号"].to_text == "C:\\Users",
          by_from["本物の円記号"].to_text)
    check("復号: 知らないエスケープはそのまま残す",
          by_from["知らない逃げ"].to_text == "そのまま\\d+",
          by_from["知らない逃げ"].to_text)
    check("復号: 警告は出ない", not warnings, warnings)

    # `unescape` を単体でも通す（代理対＝ensure_ascii が絵文字に使う形）。
    check("復号: 代理対を1文字に戻す",
          mod.unescape("\\ud83d\\ude00") == "\U0001F600",
          repr(mod.unescape("\\ud83d\\ude00")))


def test_regex():
    rules, warnings = mod.parse_rules([
        "regex:(残り: -?\\d+)  - 効果:=>$1\\n  - 効果:",
        "regex:(?P<名>[A-Z]+)さん=>${名}様",
        "regex:(あ)(い)=>$2$1",
        "regex:値=>$$100",
        "regex:(だけ)=>$&$&",
        "regex:(1つだけ)=>$3 は無い",
        "regex:(壊れ=>閉じ括弧が無い",
    ])
    check("正規表現: 不正なパターンは警告して捨てる",
          len(rules) == 6 and any("不正な正規表現" in w for w in warnings), warnings)
    check("正規表現: 存在しない後方参照を警告する",
          any("後方参照" in w for w in warnings), warnings)

    def apply_one(rule, text):
        got, _count = rule.replace(text)
        return got

    check("正規表現: $1 と \\n",
          apply_one(rules[0], "残り: -1  - 効果: なし") == "残り: -1\n  - 効果: なし",
          repr(apply_one(rules[0], "残り: -1  - 効果: なし")))
    check("正規表現: ${名前}", apply_one(rules[1], "ABさん") == "AB様",
          apply_one(rules[1], "ABさん"))
    check("正規表現: 番号の入れ替え", apply_one(rules[2], "あい") == "いあ",
          apply_one(rules[2], "あい"))
    check("正規表現: $$ は $ 1つ", apply_one(rules[3], "値") == "$100",
          apply_one(rules[3], "値"))
    check("正規表現: $& は一致全体", apply_one(rules[4], "だけ") == "だけだけ",
          apply_one(rules[4], "だけ"))
    check("正規表現: 無い番号は文字として出す",
          apply_one(rules[5], "1つだけ") == "$3 は無い",
          apply_one(rules[5], "1つだけ"))


def test_sample_rules():
    """書式を1つずつ含めた見本を、読む・抽選する・替えるまで通す。

    前は MOD が注入のたびに apply() の中で回していた固定の入力の確かめ（TECH.md §6.1）。
    タブ・無効タブ・コメント・確率・0%・エスケープ・正規表現の後方参照を1つの本文に当てる。
    """
    lines = [
        "#tab:標準",
        "#off:切った行=>効かない",
        "古い言い方=>新しい言い方",
        "念のため=>必ず替える=>100",
        "絶対に替えない=>替わってしまった=>0",
        "改行を入れる=>入れた\\n次の行",
        "regex:(残り: -?\\d+)  - 効果:=>$1\\n  - 効果:",
        "#offtab:切ったタブ",
        "この行は切ったタブの中=>効かない",
    ]
    text = ("古い言い方。念のため。絶対に替えない。改行を入れる。"
            "この行は切ったタブの中。残り: -1  - 効果: なし")
    expected = ("新しい言い方。必ず替える。絶対に替えない。入れた\n次の行。"
                "この行は切ったタブの中。残り: -1\n  - 効果: なし")
    rules, warnings = mod.parse_rules(lines)
    check("見本: 警告は出ない", not warnings, warnings)
    check("見本: 規則は5つ", len(rules) == 5, len(rules))
    chosen, skipped = mod.decide(mod.group_rules(rules), text, roll=lambda denom: 0)
    got, _hits = mod.apply_chosen(text, chosen)
    check("見本: 置換の結果", got == expected, repr(got))
    check("見本: 0% の規則だけ見送る",
          len(skipped) == 1 and "確率0" in skipped[0][3], skipped)

    # 同じ「置換前」が2行あるときは1回の抽選でどちらかに決まる（合計 120 > 100）。
    pair, _warnings = mod.parse_rules(["同じ前=>Aへ=>60", "同じ前=>Bへ=>60"])
    pair_groups = mod.group_rules(pair)
    check("見本: 同じ置換前は1グループ", len(pair_groups) == 1, len(pair_groups))
    outcomes = []
    for value in (0, 70):
        chosen, _skipped = mod.decide(pair_groups, "同じ前", roll=lambda denom, v=value: v)
        outcomes.append(mod.apply_chosen("同じ前", chosen)[0])
    check("見本: 抽選値で両方の枝を通る", outcomes == ["Aへ", "Bへ"], outcomes)

    # ボディの形で書かれた規則は復号した形も登録する。
    escaped, _warnings = mod.parse_rules(["\\u3042い=>う\\u3048"])
    check("見本: 復号した形も登録する",
          len(escaped) == 2 and escaped[1].from_text == "あい"
          and escaped[1].to_text == "うえ",
          [(r.from_text, r.to_text) for r in escaped])


# --------------------------------------------------------------------------
# 2. 確率
# --------------------------------------------------------------------------
def test_probability():
    rules, _warnings = mod.parse_rules([
        "同じ前=>Aへ=>60",
        "同じ前=>Bへ=>60",
        "別の前=>Cへ=>30",
    ])
    groups = mod.group_rules(rules)
    check("確率: 同じ置換前は1グループ",
          [len(g) for g in groups] == [2, 1], [len(g) for g in groups])

    picked = []
    for value in (0, 59, 60, 119):
        chosen, _skipped = mod.decide(groups, "同じ前", roll=lambda d, v=value: v)
        text, _hits = mod.apply_chosen("同じ前", chosen)
        picked.append(text)
    check("確率: 合計120なら必ずどちらかに置換",
          picked == ["Aへ", "Aへ", "Bへ", "Bへ"], picked)

    # 合計が 100 以下のグループは「置換しない」枝がある（分母は 100）。
    chosen, skipped = mod.decide(groups, "別の前", roll=lambda d: 29)
    check("確率: 30%が当たると置換", len(chosen) == 1 and chosen[0][1] == 100, chosen)
    chosen, skipped = mod.decide(groups, "別の前", roll=lambda d: 30)
    check("確率: 外れると置換しない",
          not chosen and len(skipped) == 1 and "確率判定" in skipped[0][3],
          (chosen, skipped))

    zero, _warnings = mod.parse_rules(["出ない=>出た=>0"])
    chosen, skipped = mod.decide(mod.group_rules(zero), "出ない", roll=lambda d: 0)
    check("確率: 0% は抽選せず見送る",
          not chosen and "確率0" in skipped[0][3], (chosen, skipped))

    # 抽選はグループごとに1回。
    # 当たった置換前が本文に2箇所あっても両方替わる。
    one, _warnings = mod.parse_rules(["猫=>犬=>50"])
    chosen, _skipped = mod.decide(mod.group_rules(one), "猫と猫", roll=lambda d: 0)
    text, hits = mod.apply_chosen("猫と猫", chosen)
    check("確率: 当たったら本文の全箇所を替える",
          text == "犬と犬" and hits[0][1] == 2, (text, hits))


# --------------------------------------------------------------------------
# 3. 経路（実際に wrap して偽クライアントを呼ぶ）
# --------------------------------------------------------------------------
RULES = "\n".join([
    "#tab:試験",
    "古い言い方=>新しい言い方",
    "半分=>替わった=>50",
])


def test_paths(tmp):
    out_dir = os.path.join(tmp, "paths")
    os.makedirs(out_dir, exist_ok=True)
    client, ctx, _path = arm(RULES, out_dir, roll=lambda d: 0)

    client.chat("model", [{"role": "system", "content": "古い言い方をする"},
                          {"role": "user", "content": "半分の話"}])
    check("経路: chat で messages が替わる",
          client.sent == ["新しい言い方をする\n替わったの話"], client.sent)
    check("経路: 例外を握り潰していない", not ctx.errors, ctx.errors)
    log = read_log(out_dir)
    check("経路: [REPLACE] が site（頼みの名前）付きで残る",
          log.count("[REPLACE] " + LOCAL_MANAGER) == 2, log)
    entry = ml_llm._requests_store()["hooks"].get(mod.OWNER + "@prompts:late:*")
    check("経路: 全部の頼みの、窓口の後の段に1つ載る（前の wrap_outgoing と同じ重なり）",
          entry is not None and entry["late"] and entry["managers"] is None,
          sorted(ml_llm._requests_store()["hooks"]))

    # 送り口を通らない経路（テンプレート適用と payload を直接呼ぶ）。窓口の後の段は送り口で当てるので、
    # 送り口の内側の地点を直に呼んでも書き換えない（前の版は `wrap_outgoing` でこの地点を包んでいた）。
    client2, _ctx2, _path = arm(RULES, out_dir, roll=lambda d: 0)
    prompt = client2._apply_chat_template("model", [{"role": "user", "content": "古い言い方"}])
    check("経路: 送り口の内側の _apply_chat_template は包まない", prompt == "古い言い方", prompt)

    client3, _ctx3, _path = arm(RULES, out_dir, roll=lambda d: 0)
    client3._post_with_model_loading_retry("/completion", {"prompt": "古い言い方"})
    check("経路: 送り口の内側の payload は包まない", client3.sent == ["古い言い方"], client3.sent)


def test_cloud_split_senders(tmp):
    """main_026 の形: 部品ごとに `send_request` が別の関数でも、戦闘・世界の生成・キャラの作成の頼みが替わる。

    ローダは前は `llm_manager` だけを包み、同じ関数を指す別名を掴み直していた。
    部品ごとに別の関数になると、`llm_manager` を通らない頼みに届かなかった（VERIFICATION.md §3.100）。
    """
    out_dir = os.path.join(tmp, "cloud_split")
    os.makedirs(out_dir, exist_ok=True)
    FakeCtx.SPLIT = True
    try:
        _client, ctx, _path = arm(RULES, out_dir, roll=lambda d: 0)
        for module in ("scripts.llm.llm_manager_battle", "scripts.llm.llm_manager_world_generate",
                       "scripts.llm.llm_manager_character_create"):
            sender = ctx.manager_for(module + ":send_request")
            sender.send_request("x", [{"role": "user", "content": "古い言い方をする"}], object())
            check("クラウド（部品ごとに別の送信口）: {} の頼みが替わる".format(module.rsplit(".", 1)[-1]),
                  sender.sent == [["新しい言い方をする"]], sender.sent)
        battle = ctx.manager_for("scripts.llm.llm_manager_battle:send_request")
        battle.send_request_with_no_structure("x", [{"role": "user", "content": "古い言い方"}])
        check("クラウド（部品ごとに別の送信口）: 戦闘の send_request_with_no_structure も替わる",
              battle.sent[-1] == ["新しい言い方"], battle.sent[-1])
        ctx.manager.send_request("x", [{"role": "user", "content": "古い言い方"}], object())
        check("クラウド（部品ごとに別の送信口）: llm_manager の頼みは1回だけ替わる",
              ctx.manager.sent == [["新しい言い方"]], ctx.manager.sent)
    finally:
        FakeCtx.SPLIT = False


def test_cloud_senders_rebuilt(tmp):
    """ゲームが `set_ai_models` で送り口を新しい関数に置き直しても、ローダが包み直して頼みが替わる。

    main_026 は「開始する」のたびに4つの部品の `send_request*` を作り直すので、当てた包みが外れていた
    （2回目からキャラの作成の頼みに MOD の書き換えが届かなかった。VERIFICATION.md §3.100）。
    """
    out_dir = os.path.join(tmp, "cloud_rebuilt")
    os.makedirs(out_dir, exist_ok=True)
    FakeCtx.SPLIT = True
    ml_llm._WATCHES[:] = []
    try:
        _client, ctx, _path = arm(RULES, out_dir, roll=lambda d: 0)
        senders = [ctx.manager] + [ctx.manager_for(m + ":send_request") for m in (
            "scripts.llm.llm_manager_battle", "scripts.llm.llm_manager_world_generate",
            "scripts.llm.llm_manager_character_create")]
        for sender in senders:
            FakeLlmManager.__init__(sender)        # 作り直し: 包みの無い新しい関数に置き直す
        creator = senders[-1]
        creator.send_request("x", [{"role": "user", "content": "古い言い方"}], object())
        check("作り直し: 包み直す前はキャラの作成の頼みが替わらない（直す前の形）",
              creator.sent == [["古い言い方"]], creator.sent)
        count = ml_llm.rearm_watches(ctx)
        check("作り直し: 7つの送り口を包み直す", count == 7, (count, ctx.lines[-3:]))
        for sender in senders:
            del sender.sent[:]
            sender.send_request("x", [{"role": "user", "content": "古い言い方"}], object())
            check("作り直し: 包み直した後は頼みが1回だけ替わる",
                  sender.sent == [["新しい言い方"]], sender.sent)
        check("作り直し: もう一度呼んでも二重に包まない", ml_llm.rearm_watches(ctx) == 0)
        check("作り直し: 例外を握り潰していない", not ctx.errors, ctx.errors)
    finally:
        FakeCtx.SPLIT = False
        ml_llm._WATCHES[:] = []


def test_cloud_path(tmp):
    """外部APIキー経路でも置換されること。

    クラウドは LlamaCppClient を通らず、
    送信モジュールもプロバイダごとに違う（v1 で素通りの報告 → v3 の
    Gemini 実測を経て、v4 からプロバイダに依存しない
    `llm_manager:send_request*` の別名を包む）。
    境界で見えるのは第2引数の message だけ。
    site はラップした元関数の `__module__` から採る。
    """
    out_dir = os.path.join(tmp, "cloud")
    os.makedirs(out_dir, exist_ok=True)

    _client, ctx, _path = arm(RULES, out_dir, roll=lambda d: 0)
    ctx.manager.send_request("quest_referee",
                             [{"role": "user", "content": "古い言い方をする"}],
                             object())
    check("クラウド: send_request の message が替わる",
          ctx.manager.sent == [["新しい言い方をする"]], ctx.manager.sent)

    ctx.manager.send_request_with_no_structure(
        "narrator", [{"role": "system", "content": "半分の話"},
                     {"role": "user", "content": "古い言い方"}])
    check("クラウド: send_request_with_no_structure でも替わる",
          ctx.manager.sent[-1] == ["替わったの話", "新しい言い方"],
          ctx.manager.sent[-1])
    check("クラウド: 例外を握り潰していない", not ctx.errors, ctx.errors)

    # site は頼みの名前（前の版は送信モジュール名から request_llm_inference_ を落としたもの）。
    log = read_log(out_dir)
    check("クラウド: [REPLACE] が頼みの名前の site 付きで残る",
          "[REPLACE] quest_referee " in log and "[REPLACE] narrator " in log, log)

    # message= のキーワード渡しでも同じ（未実測のモジュールに備えて、
    # 位置に決め打ちしていないことを固定する）。
    _client2, ctx2, _path = arm(RULES, out_dir, roll=lambda d: 0)
    ctx2.manager.send_request("quest_referee",
                              message=[{"role": "user", "content": "古い言い方"}],
                              structure=object())
    check("クラウド: message= のキーワード渡しでも替わる",
          ctx2.manager.sent == [["新しい言い方"]], ctx2.manager.sent)

    # 抽選は1回だけ（確率付きルールの分母が経路の数で増えないこと）。
    draws = []

    def counting_roll(denom):
        draws.append(denom)
        return 0

    _client3, ctx3, _path = arm("#tab:t\n半分=>替わった=>50\n", out_dir,
                                roll=counting_roll)
    ctx3.manager.send_request("m", [{"role": "user", "content": "半分の話"}],
                              object())
    check("クラウド: 抽選は1回", len(draws) == 1, draws)
    check("クラウド: 置換は1度だけ当たる",
          ctx3.manager.sent == [["替わったの話"]], ctx3.manager.sent)

    # ローカル実行（llama.cpp の送信モジュールが import されている）でも、送り口で1回だけ抽選して置き換える。
    # 前の版はこの地点を素通しし、LlamaCppClient 側の3点で書き換えていた（窓口の後の段は送り口の1か所）。
    del draws[:]
    _client4, ctx4, _path = arm("#tab:t\n半分=>替わった=>50\n", out_dir,
                                roll=counting_roll)
    sys.modules[ml_llm.LOCAL_REQUEST_MODULE] = object()      # 印だけ。中身は見ない
    try:
        ctx4.manager.send_request("m", [{"role": "user", "content": "半分の話"}],
                                  object())
    finally:
        del sys.modules[ml_llm.LOCAL_REQUEST_MODULE]
    check("クラウド: ローカル実行でも送り口で抽選は1回", len(draws) == 1, draws)
    check("クラウド: ローカル実行でも送り口で1度だけ置き換える",
          ctx4.manager.sent == [["替わったの話"]], ctx4.manager.sent)


def test_alias_appears_late(tmp):
    """`llm_manager` の別名が注入の後から生えても包まれること。

    起動直後の注入では llm_manager に
    send_request がまだ無い（プロバイダの初期化時に生える）。
    無かったぶんは見張りが5秒ごとに（テストでは短縮）当て直す。
    """
    out_dir = os.path.join(tmp, "late")
    mod_dir = os.path.join(out_dir, "mod")
    os.makedirs(mod_dir, exist_ok=True)
    with io.open(os.path.join(mod_dir, "llm_replacements.default.txt"),
                 "w", encoding="utf-8") as fh:
        fh.write(RULES)

    revert_client()
    mod.LOG_REPLACE = True
    mod.LOG_RULES = True
    mod._roll = lambda denom: 0
    old_poll = ml_llm.ALIAS_POLL_SECONDS
    ml_llm.ALIAS_POLL_SECONDS = 0.02
    try:
        ctx = FakeCtx(FakeClient(), out_dir)
        send = ctx.manager.send_request
        send_ns = ctx.manager.send_request_with_no_structure
        del ctx.manager.send_request
        del ctx.manager.send_request_with_no_structure

        ml_llm.reset_requests()
        mod.apply(ctx)
        check("後生え: 無い間は属性を作らない",
              not hasattr(ctx.manager, "send_request"), vars(ctx.manager).keys())

        # プロバイダの初期化に相当。
        # 生えたら見張りが包む。
        ctx.manager.send_request = send
        ctx.manager.send_request_with_no_structure = send_ns
        # 15 秒は「壊れたときに止まらない」ためだけの上限。
        # 見張りは 0.02 秒ごとに回るので通る回は一瞬で抜ける（VERIFICATION.md
        # §4「CI だけで落ちるもの」）。
        deadline = time.time() + 15.0
        while time.time() < deadline and (
                ctx.manager.send_request is send
                or ctx.manager.send_request_with_no_structure is send_ns):
            time.sleep(0.01)
        check("後生え: 生えたら両方とも包まれる",
              ctx.manager.send_request is not send
              and ctx.manager.send_request_with_no_structure is not send_ns,
              "watcher did not arm in time")

        ctx.manager.send_request(
            "m", [{"role": "user", "content": "古い言い方"}], object())
        check("後生え: 置換が効く",
              ctx.manager.sent == [["新しい言い方"]], ctx.manager.sent)
        check("後生え: 例外を握り潰していない", not ctx.errors, ctx.errors)
    finally:
        ml_llm.ALIAS_POLL_SECONDS = old_poll
        reset_settings()


def test_single_pass(tmp):
    """1回の頼みで抽選が2回起きないこと。

    前の版は `chat` → `_apply_chat_template` → `_post_...` の3段とも仕掛かっていて、
    歯止めが無ければ 50% のルールが3回抽選された。今は送り口の1か所（窓口の後の段）。
    抽選の回数をそのまま数える。
    """
    out_dir = os.path.join(tmp, "single")
    os.makedirs(out_dir, exist_ok=True)
    draws = []

    def counting_roll(denom):
        draws.append(denom)
        return 0

    client, ctx, _path = arm("#tab:t\n半分=>替わった=>50\n", out_dir, roll=counting_roll)
    client.chat("model", [{"role": "user", "content": "半分の話"}])
    check("1回だけ: 1回の頼みで抽選は1回", len(draws) == 1, draws)
    check("1回だけ: 置換は1度だけ当たる", client.sent == ["替わったの話"], client.sent)

    # 同じ文章をもう一度渡すと、
    # こちらが作ったものとして素通しになる（印が届かない経路＝別スレッドで送られた場合の歯止め）。
    del draws[:]
    done = []

    def send():
        done.append(client._apply_chat_template(
            "model", [{"role": "user", "content": "替わったの話"}]))

    thread = threading.Thread(target=send)
    thread.start()
    thread.join()
    check("1回だけ: 自分が作った文章は別スレッドでも触らない",
          not draws and done == ["替わったの話"], (draws, done))

    # 印は呼び出しの後に必ず降りる（次のリクエストが素通しにならないこと）。
    del draws[:]
    client.chat("model", [{"role": "user", "content": "半分の話"}])
    check("1回だけ: 次のリクエストでは抽選し直す", len(draws) == 1, draws)


# --------------------------------------------------------------------------
# 4. 置き場所と再読込
# --------------------------------------------------------------------------
def test_self_contained(tmp):
    r"""読む先の優先順と、**指定しない限り外を見ない**こと。

    以前は MOD フォルダの中だけを読んでいた。
    手で書いたルールは遊びの続き（`state\\` の定義そのもの）なので置き場を移し、
    MOD のフォルダは**読むだけ**の旧い置き場として残してある
    （前の版で書いたルールが、更新した瞬間に黙って効かなくなるのを避けるため）。
    """
    home = os.path.join(tmp, "contained")
    mod_dir = os.path.join(home, "mod")
    state_dir = os.path.join(home, "state")
    os.makedirs(mod_dir, exist_ok=True)
    default_path = os.path.join(mod_dir, "llm_replacements.default.txt")
    legacy_path = os.path.join(mod_dir, "llm_replacements.txt")
    state_path = os.path.join(state_dir, mod.STATE_DIRNAME, "llm_replacements.txt")

    def put(path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with io.open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    check("置き場所: どれも無ければ同梱の既定の場所",
          mod.rules_path(mod_dir, state_dir) == default_path,
          mod.rules_path(mod_dir, state_dir))
    put(legacy_path, "#tab:t\n中=>旧い置き場が効いた\n")
    check("置き場所: 旧い置き場（MOD フォルダ）も読む",
          mod.rules_path(mod_dir, state_dir) == legacy_path,
          mod.rules_path(mod_dir, state_dir))
    put(state_path, "#tab:t\n中=>state のルールが効いた\n")
    check("置き場所: state\\ が旧い置き場に優先する",
          mod.rules_path(mod_dir, state_dir) == state_path,
          mod.rules_path(mod_dir, state_dir))
    check("置き場所: 書く先は state\\（同梱の既定には書かない）",
          mod.rules_target(mod_dir, state_dir) == state_path,
          mod.rules_target(mod_dir, state_dir))
    check("置き場所: 候補は4つ（指定・state・旧い置き場・同梱）",
          mod.rules_candidates(mod_dir, state_dir) == [state_path, legacy_path, default_path],
          mod.rules_candidates(mod_dir, state_dir))
    check("置き場所: mod_dir も state_dir も無ければ None（apply() の外）",
          mod.rules_path(None) is None, mod.rules_path(None))

    # 指定（`RULES_PATH`）は最優先。絶対・相対・フォルダの3通り。
    elsewhere = os.path.join(tmp, "別の場所", "別名.txt")
    put(elsewhere, "#tab:t\n中=>指定したファイルが効いた\n")
    check("置き場所: 指定（絶対パス）が最優先",
          mod.rules_path(mod_dir, state_dir, elsewhere) == elsewhere,
          mod.rules_path(mod_dir, state_dir, elsewhere))
    check("置き場所: 指定したファイルへ書く",
          mod.rules_target(mod_dir, state_dir, elsewhere) == elsewhere,
          mod.rules_target(mod_dir, state_dir, elsewhere))
    put(os.path.join(state_dir, mod.STATE_DIRNAME, "別の束.txt"), "#tab:t\n中=>別の束が効いた\n")
    check("置き場所: 指定（相対）は state のこの MOD のフォルダから",
          mod.rules_path(mod_dir, state_dir, "別の束.txt")
          == os.path.join(state_dir, mod.STATE_DIRNAME, "別の束.txt"),
          mod.rules_path(mod_dir, state_dir, "別の束.txt"))
    folder = os.path.dirname(elsewhere)
    check("置き場所: 指定がフォルダならその中の llm_replacements.txt",
          mod.rules_target(mod_dir, state_dir, folder)
          == os.path.join(folder, "llm_replacements.txt"),
          mod.rules_target(mod_dir, state_dir, folder))
    put(os.path.join(folder, "llm_replacements.txt"), "#tab:t\n中=>フォルダ指定が効いた\n")
    check("置き場所: フォルダ指定でもそのファイルを読む",
          mod.rules_path(mod_dir, state_dir, folder)
          == os.path.join(folder, "llm_replacements.txt"),
          mod.rules_path(mod_dir, state_dir, folder))
    check("置き場所: 指定が空なら既定の置き場",
          mod.rules_path(mod_dir, state_dir, "   ") == state_path,
          mod.rules_path(mod_dir, state_dir, "   "))
    check("置き場所: 指定した先が無ければ次の候補へ倒れる",
          mod.rules_path(mod_dir, state_dir, os.path.join(tmp, "無い.txt")) == state_path,
          mod.rules_path(mod_dir, state_dir, os.path.join(tmp, "無い.txt")))

    # ---- ここから実経路。外に紛らわしいものを置いても読まない
    # （配布フォルダの settings\ と、プロキシ風のフォルダ・目印）。
    for directory, text in (
            (os.path.join(home, "settings"), "#tab:t\n外=>settings が効いた\n"),
            (os.path.join(home, "InstantaleLlmProxy"), "#tab:t\n外=>プロキシが効いた\n"),
            (os.path.join(tmp, "InstantaleLlmProxy"), "#tab:t\n外=>親のプロキシが効いた\n")):
        put(os.path.join(directory, "llm_replacements.txt"), text)
    put(os.path.join(home, "llm_proxy_dir.txt"), os.path.join(tmp, "InstantaleLlmProxy"))
    os.remove(state_path)
    os.remove(legacy_path)

    # 外のルールはどれも「外」を置換する。効いていなければ「外」が残る。
    client, ctx, _path = arm("#tab:t\n中=>同梱の既定が効いた\n", home, roll=lambda d: 0)
    client.chat("model", [{"role": "user", "content": "中と外"}])
    check("置き場所: 同梱の既定が効く",
          client.sent == ["同梱の既定が効いたと外"], client.sent)
    check("置き場所: 外部（settings\\・プロキシ）は参照しない",
          "が効いた" not in client.sent[-1].replace("同梱の既定が効いた", ""),
          client.sent)

    # 旧い置き場に置くと、次のリクエストでそちらへ切り替わる。
    put(legacy_path, "#tab:t\n中=>旧い置き場が効いた\n")
    client.chat("model", [{"role": "user", "content": "中と外"}])
    check("置き場所: 旧い置き場を置くと次のリクエストで切り替わる",
          client.sent[-1] == "旧い置き場が効いたと外", client.sent)

    # state\ に置くと、旧い置き場より優先される（設定画面の保存がこれをする）。
    put(state_path, "#tab:t\n中=>state のルールが効いた\n")
    client.chat("model", [{"role": "user", "content": "中と外"}])
    check("置き場所: state\\ を置くと旧い置き場より優先される",
          client.sent[-1] == "state のルールが効いたと外", client.sent)
    log = read_log(home)
    check("置き場所: 切り替えを [RULES] に残す",
          "[RULES] 読む先を切り替えた" in log, log)

    # 消せば1つずつ下の候補へ戻る。
    os.remove(state_path)
    client.chat("model", [{"role": "user", "content": "中と外"}])
    check("置き場所: state\\ を消すと旧い置き場に戻る",
          client.sent[-1] == "旧い置き場が効いたと外", client.sent)
    os.remove(legacy_path)
    client.chat("model", [{"role": "user", "content": "中と外"}])
    check("置き場所: 旧い置き場も消すと同梱の既定に戻る",
          client.sent[-1] == "同梱の既定が効いたと外", client.sent)

    # 設定で外を指せば、そのときだけ外を読む（指定は最優先）。
    client, ctx, _path = arm("#tab:t\n中=>同梱の既定が効いた\n", home, roll=lambda d: 0,
                             settings={"RULES_PATH": os.path.join(
                                 tmp, "InstantaleLlmProxy", "llm_replacements.txt")})
    client.chat("model", [{"role": "user", "content": "中と外"}])
    check("置き場所: 指定すればプロキシのルールも読める",
          client.sent[-1] == "中と親のプロキシが効いた", client.sent)
    mod.RULES_PATH = ""

    # 流用の切り替えは廃止のまま（`mod_settings.json` に古い値が残っていても効かない）。
    check("置き場所: 設定 USE_PROXY_RULES は廃止", not hasattr(mod, "USE_PROXY_RULES"),
          getattr(mod, "USE_PROXY_RULES", None))


def test_not_shipped():
    """**手元のルールは配布物に入らない。** これが「更新で消えない」の根拠。

    `make_dist.bat` が `llm_replacements.txt` を除外していることを見る（配布物に入ってしまうと、
    次の更新でそのルールを上書きしてしまう）。
    同じ形の手元版は 111 のほかにもある（120 の `npc.json`、132 の `seeds.json`）ので、
    名前は `gui.py` の `SHIPPED_DEFAULTS` から導いて全部を見る。コミットに紛れないよう `.gitignore` も見る。
    `gui.py` は tkinter と Win32 を読むので import せず、構文木から辞書の鍵だけ取る。
    """
    import ast
    with io.open(os.path.join(ROOT, "make_dist.bat"), encoding="utf-8",
                 errors="replace") as fh:
        script = fh.read()
    with io.open(os.path.join(ROOT, "tools", "gui.py"), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    shipped = []
    for node in tree.body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", None) == "SHIPPED_DEFAULTS"):
            shipped = [key.value for key in node.value.keys]
    check("配布: SHIPPED_DEFAULTS が読める", "llm_replacements.default.txt" in shipped, shipped)
    xf = [line for line in script.splitlines()
          if line.startswith('robocopy "runtime\\mods" ') and "/XF" in line]
    check("配布: runtime\\mods を写す robocopy が1本", len(xf) == 1, xf)
    excluded = xf[0].split("/XF", 1)[1] if xf else ""
    with io.open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as fh:
        ignored = [line.strip() for line in fh if line.strip() and not line.startswith("#")]
    for default_name in shipped:
        # `gui.user_name` と同じ規則（`npc.default.json` → `npc.json`）。
        stem, _dot, ext = default_name.rpartition(".default.")
        user = stem + "." + ext
        check("配布: make_dist.bat が {} を除外している".format(user),
              '"{}"'.format(user) in excluded.split("/", 1)[0], excluded)
        check("配布: .gitignore が {} を除外している".format(user),
              "/runtime/mods/*/" + user in ignored, ignored)
    check("配布: 同梱される既定は .default.txt",
          os.path.isfile(os.path.join(MOD_DIR, "llm_replacements.default.txt")), None)


def test_bundled_rules():
    """同梱の既定（`llm_replacements.default.txt`）が警告なしで読めること。

    ルールを書き換えたときにここが落ちる（＝書式を間違えた）。
    手元のルールを置いている環境ではそちらを読む（ゲームと同じ判定＝`rules_path`）。
    """
    path = mod.rules_path(MOD_DIR, STATE_DIR)
    if not os.path.isfile(path):
        print("skip 同梱: ルールファイルが無い")
        return
    with io.open(path, encoding="utf-8", errors="replace") as fh:
        rules, warnings = mod.parse_rules(fh.read().splitlines())
    groups = mod.group_rules(rules)
    check("同梱: 警告なしで読める（{}行 / {}グループ）".format(len(rules), len(groups)),
          not warnings, warnings)
    # 当ててみる。
    # 当たらないルールがあってもよいが、**例外は許さない**。
    sample = "\n".join(rule.from_text for rule in rules)
    chosen, _skipped = mod.decide(groups, sample, roll=lambda d: 0)
    text, hits = mod.apply_chosen(sample, chosen)
    check("同梱: 当てても落ちない（{}箇所）".format(len(hits)),
          isinstance(text, str) and (not rules or hits), len(hits))


def test_real_prompts():
    """記録済みの実プロンプトに、同梱のルールをそのまま当ててみる。

    見るのは2つ。
    **当たること**（書式の取り違えがあれば1件も当たらない）と、**`127_` のスキーマ圧縮が壊れないこと** ― この MOD は `127_` より外側に居るので、
    置換した本文をあちらのスキーマ解析が読むことになる（`mod.json` の `after`）。
    `output_data/` が無い環境では飛ばす。
    """
    found = mod.rules_path(MOD_DIR, STATE_DIR)
    files = sorted(glob.glob(os.path.join(
        GAME_DIR, "output_data", "*", "*", "*", "*.json")))
    if not os.path.isfile(found) or not files:
        print("skip 実データ: ルールファイルか output_data/ が無い")
        return
    files = files[::max(1, len(files) // REAL_FILE_SAMPLE)]

    with io.open(found, encoding="utf-8", errors="replace") as fh:
        rules, _warnings = mod.parse_rules(fh.read().splitlines())
    groups = mod.group_rules(rules)
    compact = load_neighbour_part("_llm_response_speed", "schema_compact.py")

    fired = {}
    schema_messages = 0
    still_compacts = 0
    broken = []
    for path in files:
        try:
            with io.open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            continue
        messages = [m for m in (data.get("messages") or []) if isinstance(m, dict)]
        texts = [m.get("content") for m in messages if isinstance(m.get("content"), str)]
        if not texts:
            continue
        # 確率は 0 を返して先頭を選ぶ（当たりうるルールを全部通したいので）。
        chosen, _skipped = mod.decide(groups, "\n".join(texts), roll=lambda d: 0)
        for text in texts:
            replaced, hits = mod.apply_chosen(text, chosen)
            for rule, count, _denom in hits:
                fired[rule.disp_from] = fired.get(rule.disp_from, 0) + count
            if compact.find_schema_start(text) < 0:
                continue
            if compact.compact_embedded_schema(text) is None:
                continue                      # 素でも圧縮しない形（短いスキーマなど）。ここでは問わない
            schema_messages += 1
            if compact.compact_embedded_schema(replaced) is None:
                broken.append(os.path.basename(os.path.dirname(path)))
            else:
                still_compacts += 1

    check("実データ: 実在のルールが当たる（{}種 / {}ファイル）".format(
        len(fired), len(files)), len(fired) >= 1, sorted(fired)[:3])
    check("実データ: 置換後も 127_ がスキーマを圧縮できる（{}件）".format(schema_messages),
          schema_messages and not broken, broken[:5])
    check("実データ: 圧縮できた件数が減らない",
          still_compacts == schema_messages, (still_compacts, schema_messages))


# --------------------------------------------------------------------------
# 言語ごとのルール
# --------------------------------------------------------------------------
# 英語表示のゲームが送ったプロンプトの抜き書き（英語の既定のルールが狙う所。鍵は manager）。
EN_PROMPT_EXCERPTS = {
    "conversation_starter": (
        "You are the manager of conversation events in an RPG.Right now, the player character 'A' has chosen"
        " 'Talk' to 'B', who is **NPC**.Referring to the life log and current log, assume this conversation"
        " begins immediately after the current log, and write the brief line that B would say."
        " (Example: '...Who are you?')This is small talk with no system-level effect, so do not make them say"
        " anything that would lead to a concrete action.Follow the descriptions of personality, relationships,"
        " and feelings very closely.\n- Speech style: None\n"),
    "conversation_facilitator": (
        "[Overall Instructions]You are reproducing behavior as an NPC in an RPG conversation event."
        "Follow the descriptions of personality and emotions quite strongly. If the character dislikes the"
        " player, they may even resent speaking to them.They will not become unnaturally friendly, nor take"
        " an interest in the player character or ask questions. Regardless of your personality as an AI"
        " assistant, simply behave as the character in roleplay.\nQuotation marks and speaker names are"
        " unnecessary.\n- Instruction: If you intend to answer the question but need additional knowledge,"
        " choose retrieve and select the relevant knowledge as targets.[Elements of a Reply]\n"
        "- Temporary Status: {}- Story Achievements: []\n- Speech Style: None\n"),
    "conversation_resolver": (
        "You are the GM of an RPG.Now, the conversation between the player character 'A' and the NPC 'B' has"
        " ended.Continuing from the 'today's current log', summarize the content of the conversation (the"
        " history written by user and assistant) concisely without losing any information.Describe"
        " objectively who talked with whom, where, and about what.Do not add any content that does not"
        " actually exist, whether imagined or merely plausible.【Basic information】\n"),
    "quest_referee_with_free_action": (
        "- Use a third-person, intense tone, but at the same time, your position is only to objectively"
        " describe the situation and observations of the player characters. You must never ask questions"
        " with intent, nor express opinions or suggestions.- Use a third-person, intense tone, but at the"
        " same time, your position is only to objectively describe the situation and observations of the"
        " player characters. You must never ask questions with intent, nor express opinions or suggestions."
        " Also, do not make meta statements such as 'player' or 'event'.- Example sentences: ['Yet there is"
        " nothing there...]\n"
        "2. If this involves movement, write that destination into 'move_to'.2. Choose the type of"
        " processing that matches the description.\n"
        "- If the player attempts to move, execute move_and_battle rather than battle, and move_and_event"
        " rather than field_event. However, if you clearly want to block movement, you do not need to"
        " follow this.\n"),
    "referee_npc": "  - uses_left: 16  - effects:\nIt is now the action turn.【Instructions】\n",
    "quest_summarizer": "Describe the area.- Facilities: a shrine.- Geography: hills.\n",
}


def test_language_paths(tmp):
    r"""言語ごとのルールの置き場。英語と表に無い言語は `.en` の付いた名前、日本語は前の版と同じ。"""
    home = os.path.join(tmp, "language_paths")
    mod_dir = os.path.join(home, "mod")
    state_dir = os.path.join(home, "state")
    os.makedirs(mod_dir, exist_ok=True)
    state_en = os.path.join(state_dir, mod.STATE_DIRNAME, "llm_replacements.en.txt")
    legacy_en = os.path.join(mod_dir, "llm_replacements.en.txt")
    default_en = os.path.join(mod_dir, "llm_replacements.default.en.txt")

    japanese = mod.rules_candidates(mod_dir, state_dir)
    check("言語: 省いたときと ja は日本語の候補（前の版と同じ）",
          japanese == mod.rules_candidates(mod_dir, state_dir, lang="ja")
          == [os.path.join(state_dir, mod.STATE_DIRNAME, "llm_replacements.txt"),
              os.path.join(mod_dir, "llm_replacements.txt"),
              os.path.join(mod_dir, "llm_replacements.default.txt")], japanese)
    check("言語: 英語の候補は .en の付いた名前",
          mod.rules_candidates(mod_dir, state_dir, lang="en") == [state_en, legacy_en, default_en],
          mod.rules_candidates(mod_dir, state_dir, lang="en"))
    # 表に無い言語は英語のファイル（TECH.md §5.17。前の版は日本語のファイルだった）
    check("言語: 表に無い言語は英語の候補",
          mod.rules_candidates(mod_dir, state_dir, lang="zh-Hant") == [state_en, legacy_en, default_en]
          and mod.rules_language("zh-Hant") == "en" and mod.rules_language("ja") is None
          and mod.rules_language(None) is None,
          mod.rules_candidates(mod_dir, state_dir, lang="zh-Hant"))
    check("言語: 英語の書く先は state\\ の英語の手元の名前",
          mod.rules_target(mod_dir, state_dir, lang="en") == state_en,
          mod.rules_target(mod_dir, state_dir, lang="en"))
    check("言語: 英語のファイルが無ければ英語の同梱の既定の場所（日本語へ落ちない）",
          mod.rules_path(mod_dir, state_dir, lang="en") == default_en,
          mod.rules_path(mod_dir, state_dir, lang="en"))

    # 指定（`RULES_PATH`）: ファイルは拡張子の前に .en、フォルダは中の英語の手元の名前。
    elsewhere = os.path.join(home, "別の場所", "別名.txt")
    check("言語: 指定のファイルは 別名.en.txt",
          mod.rules_target(mod_dir, state_dir, elsewhere, lang="en")
          == os.path.join(home, "別の場所", "別名.en.txt"),
          mod.rules_target(mod_dir, state_dir, elsewhere, lang="en"))
    check("言語: 日本語の指定はそのまま",
          mod.rules_target(mod_dir, state_dir, elsewhere) == elsewhere,
          mod.rules_target(mod_dir, state_dir, elsewhere))
    folder = os.path.dirname(elsewhere)
    os.makedirs(folder, exist_ok=True)
    check("言語: 指定のフォルダは中の llm_replacements.en.txt",
          mod.rules_target(mod_dir, state_dir, folder, lang="en")
          == os.path.join(folder, "llm_replacements.en.txt"),
          mod.rules_target(mod_dir, state_dir, folder, lang="en"))


def test_language_route(tmp):
    """英語表示では英語のルール、日本語表示では日本語のルールを当てる（リクエストのたびに言語を見る）。"""
    out_dir = os.path.join(tmp, "language_route")
    mod_dir = os.path.join(out_dir, "mod")
    os.makedirs(mod_dir, exist_ok=True)
    with io.open(os.path.join(mod_dir, "llm_replacements.default.en.txt"), "w", encoding="utf-8") as fh:
        fh.write("#tab:t\nold wording=>new wording\n")
    import types
    saved = sys.modules.get("scripts.languages")
    language = types.ModuleType("scripts.languages")
    language.language = "en"
    sys.modules["scripts.languages"] = language
    try:
        client, ctx, _path = arm("#tab:t\n古い言い方=>新しい言い方\n", out_dir, roll=lambda d: 0)
        client.chat("model", [{"role": "user", "content": "old wording / 古い言い方"}])
        check("言語: 英語表示は英語のルールだけを当てる",
              client.sent[-1] == "new wording / 古い言い方", client.sent)
        check("言語: 起動の記録に英語のルールの置き場が出る",
              any("llm_replacements.default.en.txt" in line for line in ctx.lines), ctx.lines)
        language.language = "ja"
        client.chat("model", [{"role": "user", "content": "old wording / 古い言い方"}])
        check("言語: 日本語表示に戻すと日本語のルールを当てる",
              client.sent[-1] == "old wording / 新しい言い方", client.sent)
        # 表に無い言語（繁体字のプロンプトのモジュール）は英語のルール（前の版は日本語のルールだった）
        language.language = "zh-Hant"
        client.chat("model", [{"role": "user", "content": "old wording / 古い言い方"}])
        check("言語: 表に無い言語は英語のルールを当てる",
              client.sent[-1] == "new wording / 古い言い方", client.sent)
        language.language = "ja"
        log = read_log(out_dir)
        check("言語: 読んだルールのファイルを言語ごとに [RULES] に残す",
              "llm_replacements.default.en.txt" in log and "llm_replacements.default.txt" in log, log)
        check("言語: 例外を握り潰していない", not ctx.errors, ctx.errors)
    finally:
        if saved is None:
            sys.modules.pop("scripts.languages", None)
        else:
            sys.modules["scripts.languages"] = saved


def test_bundled_rules_en():
    """同梱の英語の既定が警告なしで読め、全部のルールが英語のゲームのプロンプトの抜き書きに当たること。

    抜き書きに当たらないルールがあれば、ゲームの英語の文面とルールの写し間違い。
    日本語の既定は英語の抜き書きに当たらない（言語ごとに分けた理由）。
    """
    path = os.path.join(MOD_DIR, "llm_replacements.default.en.txt")
    check("英語の同梱: ファイルが在る", os.path.isfile(path), path)
    if not os.path.isfile(path):
        return
    with io.open(path, encoding="utf-8") as fh:
        rules, warnings = mod.parse_rules(fh.read().splitlines())
    check("英語の同梱: 警告なしで読める（{}行）".format(len(rules)), rules and not warnings, warnings)
    groups = mod.group_rules(rules)
    fired = set()
    for text in EN_PROMPT_EXCERPTS.values():
        chosen, _skipped = mod.decide(groups, text, roll=lambda d: 0)
        replaced, hits = mod.apply_chosen(text, chosen)
        fired.update(rule.disp_from for rule, _count, _denom in hits)
        check("英語の同梱: 置き換えた後に日本語が混ざらない",
              not any("぀" <= ch <= "ヿ" or "一" <= ch <= "鿿" for ch in replaced),
              replaced)
    missing = [rule.disp_from[:60] for rule in rules if rule.disp_from not in fired]
    check("英語の同梱: 全部のルールが英語のプロンプトに当たる", not missing, missing)

    with io.open(os.path.join(MOD_DIR, "llm_replacements.default.txt"), encoding="utf-8-sig") as fh:
        ja_rules, _warnings = mod.parse_rules(fh.read().splitlines())
    ja_groups = mod.group_rules(ja_rules)
    ja_fired = []
    for text in EN_PROMPT_EXCERPTS.values():
        chosen, _skipped = mod.decide(ja_groups, text, roll=lambda d: 0)
        ja_fired += [rule.disp_from for rule, _c, _d in mod.apply_chosen(text, chosen)[1]
                     if not rule.disp_from.startswith("(uses_left")]
    check("英語の同梱: 日本語の既定は英語のプロンプトに当たらない（言語によらない uses_left を除く）",
          not ja_fired, ja_fired)


def test_reload(tmp):
    out_dir = os.path.join(tmp, "reload")
    os.makedirs(out_dir, exist_ok=True)
    client, ctx, path = arm("#tab:t\n前=>後\n", out_dir, roll=lambda d: 0)
    client.chat("model", [{"role": "user", "content": "前の話"}])
    first = client.sent[-1]

    # ルールを書き換える。
    # ゲームを再起動せずに次のリクエストから効くこと。
    with io.open(path, "w", encoding="utf-8") as fh:
        fh.write("#tab:t\n前=>もっと後\n")
    os.utime(path, (os.path.getmtime(path) + 2, os.path.getmtime(path) + 2))
    client.chat("model", [{"role": "user", "content": "前の話"}])
    check("再読込: 保存すると次のリクエストから効く",
          first == "後の話" and client.sent[-1] == "もっと後の話", client.sent)

    # ファイルを消すと置換を止める（前のルールを握り続けない）。
    os.remove(path)
    client.chat("model", [{"role": "user", "content": "前の話"}])
    check("再読込: 消えたら置換を止める", client.sent[-1] == "前の話", client.sent)

    # 後から置き直しても拾う（場所は固定なので探索は要らない）。
    with io.open(path, "w", encoding="utf-8") as fh:
        fh.write("#tab:t\n前=>また後\n")
    client.chat("model", [{"role": "user", "content": "前の話"}])
    check("再読込: 置き直せば次のリクエストから効く",
          client.sent[-1] == "また後の話", client.sent)


def test_harmless(tmp):
    out_dir = os.path.join(tmp, "harmless")
    os.makedirs(out_dir, exist_ok=True)

    # ルールが1つも無い（全部コメント）。
    client, ctx, _path = arm("# なにも無い\n#tab:空\n", out_dir)
    client.chat("model", [{"role": "user", "content": "そのまま"}])
    check("壊さない: ルールが無ければ素通し",
          client.sent == ["そのまま"] and not ctx.errors, (client.sent, ctx.errors))

    # 置換の途中で例外が出ても文章はそのまま送り、記録に残す。
    client, ctx, _path = arm("#tab:t\n前=>後\n", out_dir, roll=lambda d: 0)
    broken = mod.RuleFile.current

    def explode(self):
        raise RuntimeError("試験用")

    mod.RuleFile.current = explode
    try:
        client.chat("model", [{"role": "user", "content": "前の話"}])
    finally:
        mod.RuleFile.current = broken
    # 例外はローダの窓口が握り、MOD の記録に WARN を書く（前の版は `wrap_outgoing` が ctx.log_exc に残した）
    check("壊さない: 置換が失敗しても送る",
          client.sent[-1] == "前の話" and "WARN llm requests" in read_log(out_dir),
          (client.sent, read_log(out_dir)[-300:]))

    # 本文が str でないメッセージ・dict でないメッセージに触らない。
    client, ctx, _path = arm("#tab:t\n前=>後\n", out_dir, roll=lambda d: 0)
    messages = [{"role": "user", "content": None}, {"role": "user"},
                {"role": "user", "content": "前の話"}]
    client.chat("model", messages)
    result = client.sent[-1]
    check("壊さない: content が無いものに触らない", "後の話" in result and not ctx.errors, (result, ctx.errors))
    check("壊さない: 元の messages を書き換えない",
          messages[2]["content"] == "前の話", messages[2])


def test_tally_left_over(tmp):
    """最後の `[TALLY]` の後に数えた回数を落とさないこと（版8）。

    閉じたときは `on_stop` / `atexit` から `flush_at_exit` が書く。
    落ちた・止められたときは推論のたびに控えのファイルへ残し、次の起動の最初の apply で書く。
    """
    out_dir = os.path.join(tmp, "left_over")
    os.makedirs(out_dir, exist_ok=True)
    pending = os.path.join(out_dir, mod.PENDING_NAME)
    client, ctx, _path = arm("#tab:t\n前=>後\n", out_dir, roll=lambda d: 0)
    check("残り: 閉じるときの書き出しを on_ready に積む",
          any(key == "111_llm_prompt_replace:on_stop" for key, _fn in getattr(ctx, "ready", [])),
          getattr(ctx, "ready", None))
    for _ in range(3):
        client.chat("model", [{"role": "user", "content": "前の話"}])
    check("残り: 数えるだけにした回数を控えのファイルへ残す", os.path.isfile(pending), pending)

    # 閉じたとき。
    mod.flush_at_exit()
    log = read_log(out_dir)
    closing = [line for line in log.splitlines() if "（閉じるとき）" in line]
    check("残り: 閉じるときに [TALLY] を書く",
          len(closing) == 1 and "書かずに数えた 2回" in closing[0], closing)
    check("残り: 書いたら控えのファイルを消す", not os.path.isfile(pending), pending)
    mod.flush_at_exit()
    check("残り: 2回目は何も書かない",
          read_log(out_dir).count("（閉じるとき）") == 1, read_log(out_dir))

    # 落ちたとき: 前の起動（別の pid）が残した控えを、次の起動の最初の apply で書く。
    with open(pending, "w", encoding="utf-8") as fh:
        json.dump({"pid": -1, "at": "2026-09-30T10:00:00",
                   "rows": [["REPLACE", "前", "後", 5, 12]]}, fh, ensure_ascii=False)
    arm("#tab:t\n前=>後\n", out_dir, roll=lambda d: 0)
    log = read_log(out_dir)
    left =[line for line in log.splitlines() if "前の起動" in line]
    check("残り: 前の起動の控えを [TALLY] に書く",
          len(left) == 1 and "pid -1" in left[0] and "5回" in left[0]
          and "\"前\"->\"後\" 12(+5)" in left[0], left)
    check("残り: 書いたら前の起動の控えを消す", not os.path.isfile(pending), pending)

    # 同じプロセスの控え（遅れて当て直す boot）は前の起動として読まない。
    client, _ctx, _path = arm("#tab:t\n前=>後\n", out_dir, roll=lambda d: 0)
    for _ in range(2):
        client.chat("model", [{"role": "user", "content": "前の話"}])
    reapply(out_dir)
    check("残り: 同じプロセスの控えは前の起動として書かない",
          read_log(out_dir).count("前の起動") == 1, read_log(out_dir))

    # 落ちた前の起動と同じ pid が回ってきても（Windows は pid を使い回す）、前の起動の控えとして読む。
    with open(pending, "w", encoding="utf-8") as fh:
        json.dump({"pid": os.getpid(), "proc": "{}-前の起動".format(os.getpid()),
                   "at": "2026-09-30T11:00:00",
                   "rows": [["REPLACE", "前", "後", 3, 15]]}, fh, ensure_ascii=False)
    arm("#tab:t\n前=>後\n", out_dir, roll=lambda d: 0)
    check("残り: pid が同じでもプロセスの印が違えば前の起動の控えとして書く",
          read_log(out_dir).count("前の起動") == 2 and "3回" in read_log(out_dir), read_log(out_dir)[-300:])


def test_log_repeats(tmp):
    """同じ文面の行を繰り返さないこと（版8）。

    版7までは推論のたびに同じ `[REPLACE]` を書き、apply のたびに `[RULES] 読込` を書いていた。
    """
    out_dir = os.path.join(tmp, "repeats")
    os.makedirs(out_dir, exist_ok=True)
    client, ctx, _path = arm("#tab:t\n前=>後\n", out_dir, roll=lambda d: 0)
    for _ in range(3):
        client.chat("model", [{"role": "user", "content": "前の話"}])
    log = read_log(out_dir)
    check("繰り返し: 置換は毎回効く", client.sent == ["後の話"] * 3, client.sent)
    check("繰り返し: 同じ文面の [REPLACE] は1行だけ", log.count("[REPLACE] " + LOCAL_MANAGER) == 1, log)
    check("繰り返し: 間隔に届くまで [TALLY] は出ない", "[TALLY]" not in log, log)

    # 件数の違う置き換えは別の文面なので書く。
    client.chat("model", [{"role": "user", "content": "前の前の話"}])
    log = read_log(out_dir)
    check("繰り返し: 文面が違えば書く",
          log.count("[REPLACE] " + LOCAL_MANAGER) == 2 and "2箇所" in log, log)

    # 遅れて当て直す boot。数えた2回を頭で書き出し、同じファイルの読込は繰り返さない。
    client, ctx = reapply(out_dir)
    log = read_log(out_dir)
    tally = [line for line in log.splitlines() if "[TALLY]" in line]
    check("当て直し: 数えた回数を [TALLY] に書き出す",
          len(tally) == 1 and "書かずに数えた 2回" in tally[0]
          and "\"前\"->\"後\" 4(+2)" in tally[0], tally)
    check("当て直し: 同じファイルなら [RULES] 読込 を繰り返さない",
          log.count("[RULES] 読込") == 1, log)
    client.chat("model", [{"role": "user", "content": "前の話"}])
    log = read_log(out_dir)
    check("当て直し: 前の boot で書いた文面は書かない",
          log.count("[REPLACE] " + LOCAL_MANAGER) == 2 and client.sent == ["後の話"], (log, client.sent))

    # 間隔: 数えるだけにした推論が TALLY_CALLS 回たまったら書く。
    saved = mod.TALLY_CALLS
    mod.TALLY_CALLS = 3
    try:
        for _ in range(2):
            client.chat("model", [{"role": "user", "content": "前の話"}])
    finally:
        mod.TALLY_CALLS = saved
    tally = [line for line in read_log(out_dir).splitlines() if "[TALLY]" in line]
    check("間隔: 推論の数が間隔に届いたら [TALLY] を書く",
          len(tally) == 2 and "\"前\"->\"後\" 7(+3)" in tally[-1], tally)

    # 間隔: 最初に数えてから TALLY_SECONDS 秒たった後の推論で書く。
    saved = mod.TALLY_SECONDS
    mod.TALLY_SECONDS = 0
    try:
        client.chat("model", [{"role": "user", "content": "前の話"}])
    finally:
        mod.TALLY_SECONDS = saved
    tally = [line for line in read_log(out_dir).splitlines() if "[TALLY]" in line]
    check("間隔: 時間がたったら次の推論で [TALLY] を書く",
          len(tally) == 3 and "\"前\"->\"後\" 8(+1)" in tally[-1], tally)

    # 注入し直した形（ログはそのまま）。数えた分が無ければ何も書かない。
    reapply(out_dir)
    log = read_log(out_dir)
    check("注入し直し: 同じログ・同じファイルなら [RULES] 読込 を書かない",
          log.count("[RULES] 読込") == 1, log)
    check("注入し直し: 数えた分が無ければ [TALLY] は出ない",
          sum(1 for line in log.splitlines() if "[TALLY]" in line) == 3, log)

    # ルールファイルを書き換えたら、読込の行を書く。
    path = os.path.join(out_dir, "mod", "llm_replacements.default.txt")
    with io.open(path, "w", encoding="utf-8") as fh:
        fh.write("#tab:t\n前=>後ろ\n")
    os.utime(path, (os.path.getmtime(path) + 2, os.path.getmtime(path) + 2))
    client, _ctx = reapply(out_dir)
    client.chat("model", [{"role": "user", "content": "前の話"}])
    log = read_log(out_dir)
    check("書き換え: 中身が変われば [RULES] 読込 を書く", log.count("[RULES] 読込") == 2, log)
    check("書き換え: 置き換え先が変われば [REPLACE] を書く",
          log.count("[REPLACE] " + LOCAL_MANAGER) == 3 and "\"後ろ\"" in log, log)

    # 注入のときにログが世代送りされた形。新しいログに読込の行と最初の [REPLACE] を書き直す。
    log_path = os.path.join(out_dir, "prompt_bloat.log")
    os.replace(log_path, log_path + ".1")
    client, _ctx = reapply(out_dir)
    for _ in range(2):
        client.chat("model", [{"role": "user", "content": "前の話"}])
    log = read_log(out_dir)
    check("世代送り: 新しいログに [RULES] 読込 を書く", log.count("[RULES] 読込") == 1, log)
    check("世代送り: 新しいログに最初の [REPLACE] を書く",
          log.count("[REPLACE] " + LOCAL_MANAGER) == 1 and "\"後ろ\"" in log, log)


def test_settings(tmp):
    out_dir = os.path.join(tmp, "settings_off")
    os.makedirs(out_dir, exist_ok=True)
    client, ctx, _path = arm("#tab:t\n前=>後\n", out_dir, roll=lambda d: 0,
                             settings={"LOG_REPLACE": False, "LOG_RULES": False})
    client.chat("model", [{"role": "user", "content": "前の話"}])
    log = read_log(out_dir)
    check("設定: 記録を切っても置換は効く", client.sent == ["後の話"], client.sent)
    check("設定: 切った記録は出ない",
          "[REPLACE]" not in log and "[RULES] 読込" not in log, log)
    reset_settings()

    # 宣言（mod.json）とコードの既定値がずれていないこと（check_mods.py と同じ判定）。
    with io.open(os.path.join(MOD_DIR, "mod.json"), encoding="utf-8") as fh:
        declared = json.load(fh)["settings"]
    fresh = load_mod()
    mismatch = [name for name, spec in declared.items()
                if getattr(fresh, name) != spec["default"]]
    check("設定: mod.json とコードの既定値が一致", not mismatch, mismatch)
    check("設定: 宣言は記録2つと置き場の指定だけ",
          sorted(declared) == ["LOG_REPLACE", "LOG_RULES", "RULES_PATH"], sorted(declared))
    check("設定: 置き場の指定の既定は空（＝state\\ の既定の場所）",
          declared["RULES_PATH"]["default"] == "", declared["RULES_PATH"])


def main():
    tmp = tempfile.mkdtemp(prefix="instantale_replace_")
    try:
        test_format()
        test_decode()
        test_regex()
        test_sample_rules()
        test_probability()
        test_paths(tmp)
        test_cloud_path(tmp)
        test_cloud_split_senders(tmp)
        test_cloud_senders_rebuilt(tmp)
        test_alias_appears_late(tmp)
        test_single_pass(tmp)
        test_self_contained(tmp)
        test_not_shipped()
        test_bundled_rules()
        test_language_paths(tmp)
        test_language_route(tmp)
        test_bundled_rules_en()
        test_real_prompts()
        test_reload(tmp)
        test_harmless(tmp)
        test_log_repeats(tmp)
        test_tally_left_over(tmp)
        test_settings(tmp)
    finally:
        revert_client()
        reset_settings()
        shutil.rmtree(tmp, ignore_errors=True)

    failed = [name for name, ok, _detail in RESULTS if not ok]
    print("\n{} / {} ok".format(len(RESULTS) - len(failed), len(RESULTS)))
    for name in failed:
        print("  FAILED: {}".format(name))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
