# -*- coding: utf-8 -*-
"""`119_fix_crime_attribution` をゲーム抜きで通す。

    python tools/tests/test_crime_attribution.py

見ているのは3つ。

  書換     … 対象 system 文を facilitator / summarizer と見分けて置換すること。
             元の並びを壊さないこと。二度当てても増えないこと
  戻り値   … マーカーが `other_or_none` のときだけ逮捕と評判低下を消し、
             欠落・player・未知の形では元の結果を保つこと
  経路     … **ローカル（chat）でもクラウド（`llm_manager` の別名）でも**
             書き換わること。v1 は前者だけで、クラウドでは何もしていなかった。
             今は窓口の後の段（`prompts.window(…, late=True)`）で、送り口（`llm.send_through`）で当たる

経路の口は `instantale_modloader.llm` にあるので、
偽の `LlamaCppClient` と偽の `llm_manager` を立てて `apply(ctx)` をそのまま通す。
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
ROOT = os.path.dirname(os.path.dirname(HERE))
RUNTIME_DIR = os.path.join(ROOT, "runtime")
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import llm as ml_llm          # noqa: E402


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


MOD_DIR, MOD_PATH = find_mod("_fix_crime_attribution")


def load_mod():
    spec = importlib.util.spec_from_file_location(
        "crime_attribution_fix_test", MOD_PATH,
        submodule_search_locations=[MOD_DIR])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = load_mod()


def check(condition, message):
    if not condition:
        raise AssertionError(message)


# --------------------------------------------------------------------------
# 偽のゲーム側（`tools/tests/test_llm_prompt_replace.py` と同じ形）
# --------------------------------------------------------------------------
#: 偽のローカルの送信の送り口。窓口の後の段の書き換えは送り口（`llm.send_through`）で当たる（TECH.md §5.18）。
JA_SEND = "scripts.llm.llm_manager:send_request"


class FakeClient(object):
    """`LlamaCppClient` の3つの地点だけを持つ偽物。本物と同じ入れ子。`chat` は送り口を通して送る。"""

    def __init__(self):
        self.sent = []          # 一番内側に届いた文章

    def chat(self, model, messages, format=None):
        target = ml_llm.language_target(JA_SEND, ml_llm.prompt_language()) or JA_SEND
        return ml_llm.send_through(target, False,
                                   lambda manager_name, message, structure=None: self._send(model, message),
                                   ("m", messages, None), {})

    def _send(self, model, messages):
        prompt = self._apply_chat_template(model, messages)
        return self._post_with_model_loading_retry(
            "/completion", {"prompt": prompt, "json_schema": {}})

    def _apply_chat_template(self, model, messages, timeout=None):
        return "\n".join(m.get("content") or "" for m in messages)

    def _post_with_model_loading_retry(self, url, payload, timeout=None):
        self.sent.append(payload["prompt"])
        return {"content": "ok"}


_PRISTINE = {name: FakeClient.__dict__[name] for name in
             ("chat", "_apply_chat_template", "_post_with_model_loading_retry")}


def revert_client():
    """`wrap` で差し替えたメソッドを素に戻す（テスト間で層を積まないため）。"""
    for name, func in _PRISTINE.items():
        setattr(FakeClient, name, func)


class FakeManager(object):
    """`llm_manager` の別名と `master_ai_*` の偽物。

    本物はモジュール関数なので **self が無い**。
    `__module__` は from-import 元（＝プロバイダの送信モジュール）になるので、
    偽物にもそれを付ける。
    """

    BACKEND = "scripts.llm.request_llm_inference_gemini_test_streaming"

    def __init__(self, summarizer_result=None):
        self.sent = []          # send_request に届いた本文（リストのリスト）
        self.result = summarizer_result

        def send_request(manager_name, message, structure,
                         model=None, max_tokens=30000, timeout=None):
            self.sent.append([m.get("content") or "" for m in message])
            return {"content": "ok"}

        def send_request_with_no_structure(manager_name, message,
                                           model=None, max_tokens=30000,
                                           timeout=30):
            self.sent.append([m.get("content") or "" for m in message])
            return "ok"

        send_request.__module__ = self.BACKEND
        send_request_with_no_structure.__module__ = self.BACKEND
        self.send_request = send_request
        self.send_request_with_no_structure = send_request_with_no_structure

        def master_ai_process_summarizer(*args, **kwargs):
            # 本物と同じく、内側で send_request を呼んでから結果を返す。
            self.send_request("m", kwargs.get("message") or args[1], object())
            return self.result
        self.master_ai_process_summarizer = master_ai_process_summarizer


class FakeCtx(object):
    """`apply(ctx)` が使うぶんだけの ctx。"""

    def __init__(self, client, manager, out_dir, en_manager=None):
        self.client = client
        self.manager = manager
        # 英語のプロンプトのモジュール（`scripts.llm.english.llm_manager`）の偽物。無ければ日本語用と同じものを指す。
        self.en_manager = en_manager
        self.out_dir = out_dir
        self.mod_dir = os.path.join(out_dir, "mod")
        self.lines = []
        self.errors = []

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

    def once(self, write, *args, **kw):
        import instantale_modloader as _ml
        return _ml.ModContext.once(self, write, *args, **kw)

    def manager_for(self, target):
        if self.en_manager is not None and target.startswith("scripts.llm.english."):
            return self.en_manager
        return self.manager

    def wrap(self, target, required=True, **_kw):
        name = target.partition(":")[2].rsplit(".", 1)[-1]
        self.wrapped = getattr(self, "wrapped", [])
        self.wrapped.append(target)

        # llm_manager 側はモジュール関数なので self を差し込まない。
        if "llm_manager" in target:
            manager = self.manager_for(target)

            def decorate_manager(fn):
                original = getattr(manager, name, None)
                if original is None:
                    return fn                 # required=False と同じ扱い

                def wrapper(*args, **kwargs):
                    return fn(original, *args, **kwargs)

                # 本物のローダと同じく、包んだ先の名前を印に付ける。偽物の部品はどれも同じ送り口を指すので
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
        return False


def arm(out_dir, manager=None, en_manager=None):
    """素の偽物に `apply()` を当てて `(client, manager, ctx)` を返す。"""
    revert_client()
    client = FakeClient()
    manager = manager or FakeManager()
    ctx = FakeCtx(client, manager, out_dir, en_manager=en_manager)
    # 窓口の登録と送り口の包みの印を忘れる（ctx ごとに偽の送り口を包み直す。前の ctx の登録を残さない）
    ml_llm.reset_requests()
    M.apply(ctx)
    check(not ctx.errors, "apply must not raise: {}".format(ctx.errors))
    check(any("installed" in line for line in ctx.lines),
          "self-check must pass: {}".format(ctx.lines))
    return client, manager, ctx


# --------------------------------------------------------------------------
# 書き換え（純粋関数）
# --------------------------------------------------------------------------
def test_prompt_rewrite():
    original = [M.LAW_ANCHOR]
    rewritten, kind, reason = M.rewrite_texts(original)
    check(kind == "summarizer" and reason == "rewritten", "summarizer rewrite")
    check(rewritten is not original, "texts must be copied")
    check(M.INJECT_MARKER in rewritten[0], "inject marker")
    check(original[0] == M.LAW_ANCHOR, "original must remain unchanged")

    again, again_kind, again_reason = M.rewrite_texts(rewritten)
    check(again is rewritten, "idempotent rewrite must preserve the list")
    check(again_kind is None and again_reason == "already_injected", "idempotency")

    facilitator, kind, reason = M.rewrite_texts([M.ARREST_ANCHOR])
    check(kind == "facilitator" and reason == "rewritten", "facilitator rewrite")
    check(M.MARK_PLAYER in facilitator[0], "facilitator marker rule")
    # 新しい文面の効果（衛兵が現れる）は置き換えた後も残す。
    check("衛兵が現れ" in facilitator[0], "new arrest effect must survive")

    # 旧い文面も目印として受ける（会話中・クエスト中の facilitator は旧いまま）。
    old, kind, reason = M.rewrite_texts([M.ARREST_ANCHOR_OLD])
    check(kind == "facilitator" and reason == "rewritten", "old facilitator rewrite")
    check(M.ARREST_ANCHOR_OLD not in old[0] and M.MARK_OTHER in old[0],
          "old anchor must be replaced")
    # 旧い文面の効果（懲役刑を受ける）も置き換えた後に残す。
    check("懲役刑を受けることになる" in old[0], "old arrest effect must survive")

    # 新旧が1つずつ並ぶのは知らない形。
    _result, kind, reason = M.rewrite_texts([M.ARREST_ANCHOR, M.ARREST_ANCHOR_OLD])
    check(kind is None and reason == "ambiguous_anchor", "both arrest anchors")

    # 逮捕の説明はあるのに目印が合わない＝ゲームが文面を変えた。
    # `not_target` に混ぜず、ログに出る理由で返す。
    drifted = ["- arrest_player: 知らない文面。"]
    result, kind, reason = M.rewrite_texts(drifted)
    check(result is drifted and kind is None and reason == "anchor_drift",
          "anchor drift: {!r}".format(reason))

    untouched = ["unrelated"]
    result, kind, reason = M.rewrite_texts(untouched)
    check(result is untouched and kind is None and reason == "not_target", "non-target")

    # 目印が両方あるものは知らない形。
    # 素通しして理由を残す。
    _result, kind, reason = M.rewrite_texts([M.LAW_ANCHOR, M.ARREST_ANCHOR])
    check(kind is None and reason == "ambiguous_anchor", "ambiguous anchors")

    # 並びの中の1本だけが対象でも当たる（system 文は複数のうちの1つ）。
    many, kind, _reason = M.rewrite_texts(["前置き", M.LAW_ANCHOR, "後書き"])
    check(kind == "summarizer" and many[0] == "前置き" and many[2] == "後書き",
          "only the anchored text must change")


# 英語の自由行動の facilitator / summarizer の system 文の抜き書き（英語表示の実機で送られた形）。
EN_FACILITATOR = (
    "You are the game master of a TRPG. Your task is to evaluate the player's actions and"
    " translate them into actual in-game processing.\n"
    "【Authority】\n"
    "- start_battle: Start a battle between the player and NPCs.\n"
    "- arrest_player: Guards appear and attempt to arrest the player.\n"
    "- generate_npc: Generate a new NPC on the spot.\n"
    "\n【Output elements】\n- think: In natural language, think through what you as the master should do.\n"
)
EN_SUMMARIZER = (
    "You are responsible for summarizing TRPG events.\n"
    "【Output elements】\n- summary: The summary text.\n"
    "- lawfulness_loss: If the player's actions amounted to a crime or were severely immoral,"
    " and this was noticed by outsiders, decide the amount of reputation loss in the area on a 1–10 scale."
    " 1 is a minor offense, 10 is a heinous crime."
    " If the wrongdoing was successfully concealed, or the action was not illegal at all, specify 0.\n"
    "\n【Notes】\n- Do not mention meta elements.\n"
)


# 英語のモジュールの実物の目印（MOD は地図から引き直す。TECH.md §5.18）と、lang/en.json の印。
INJECT_MARKER_EN = "【Crime attribution MOD】"
ARREST_ANCHOR_EN = "- arrest_player: Guards appear and attempt to arrest the player."
ARREST_ANCHOR_OLD_EN = "- arrest_player: Arrest the player. They will receive a prison sentence."
LAW_ANCHORS_EN = (
    "- lawfulness_loss: If the player's actions amounted to a crime or were severely immoral,"
    " and this was noticed by outsiders, decide the amount of reputation loss in the area on a 1–10 scale."
    " 1 is a minor offense, 10 is a heinous crime."
    " If the wrongdoing was successfully concealed, or the action was not illegal at all, specify 0.",
    "- lawfulness_loss: If the result of the player's actions constitutes a crime or is markedly immoral,"
    " and this has been perceived by outsiders, determine the amount of reputation loss within the area"
    " on a scale of 1–10. 1 is a minor offense, 10 is a heinous crime."
    " If the wrongdoing was successfully concealed, or the action was not illegal at all, specify 0.",
    "- lawfulness_loss: If the result of the player's actions constitutes a crime or is markedly immoral,"
    " and this has been perceived by outsiders, determine the amount of reputation loss within the area"
    " on a 1–10 scale. 1 is a minor offense, 10 is a heinous crime."
    " If the wrongdoing was successfully concealed, or the action was not illegal at all, specify 0.",
)


def has_japanese(text):
    """仮名・漢字を含むか（【】のような記号は数えない）。"""
    return any("぀" <= ch <= "ヿ" or "一" <= ch <= "鿿" for ch in text)


def test_japanese_unchanged():
    """日本語の目印・置き換える本文・書き換えの結果が前の版と1字も変わらないこと。

    前の版の文の sha1 と突き合わせる。日本語の目印を言語を省いて当てた結果と、`ja` を指定した結果も同じ。
    """
    import hashlib
    pinned = {
        "FACILITATOR_REPLACEMENT": "6277a021d0f9a73230fc08e6c03e07c14ab69ea0",
        "FACILITATOR_REPLACEMENT_OLD": "9687740c547f2bde3be2d631bf1afe25ec6ea49e",
        "SUMMARIZER_REPLACEMENT": "ce021b7d19544520b3bc3496370df16e7495faca",
        "INJECT_MARKER": "34eed5880d2055544fbeafb1a4929edf9ef7be9b",
        "ARREST_ANCHOR": "b0b2f87fca3140d0cecf0bada9430734e391fb6a",
        "ARREST_ANCHOR_OLD": "5cd8743621ea914958f85497cbe44fbbdf9648c0",
        "LAW_ANCHOR": "8f9e13a8177e4a2278efc13bd058222222fe7cdf",
    }
    for name, digest in pinned.items():
        got = hashlib.sha1(getattr(M, name).encode("utf-8")).hexdigest()
        check(got == digest, "{} must not change: {}".format(name, got))
    for anchor, expected in ((M.LAW_ANCHOR, M.SUMMARIZER_REPLACEMENT),
                             (M.ARREST_ANCHOR, M.FACILITATOR_REPLACEMENT),
                             (M.ARREST_ANCHOR_OLD, M.FACILITATOR_REPLACEMENT_OLD)):
        default = M.rewrite_texts([anchor])
        japanese = M.rewrite_texts([anchor], "ja")
        check(default[0] == [expected] and japanese[0] == [expected] and default[1:] == japanese[1:],
              "japanese rewrite must stay the same: {!r}".format(default[1:]))


def test_prompt_rewrite_en():
    """英語の目印を英語の組で見分けて、英語の本文に置き換えること。"""
    rewritten, kind, reason = M.rewrite_texts([EN_FACILITATOR], "en")
    check(kind == "facilitator" and reason == "rewritten", "en facilitator: {!r}".format(reason))
    check(INJECT_MARKER_EN in rewritten[0] and ARREST_ANCHOR_EN not in rewritten[0],
          "en facilitator anchor must be replaced")
    check(M.MARK_PLAYER in rewritten[0] and M.MARK_OTHER in rewritten[0], "en marker rule")
    check("Guards appear and attempt to arrest the player." in rewritten[0],
          "en arrest effect must survive")
    check(rewritten[0].startswith(EN_FACILITATOR.split("- arrest_player:")[0])
          and rewritten[0].endswith(EN_FACILITATOR.split("arrest the player.\n", 1)[1]),
          "only the arrest line must change")
    check(not has_japanese(rewritten[0]), "no japanese in the english prompt:\n" + rewritten[0])
    check(M.rewrite_texts(rewritten, "en")[2] == "already_injected", "en idempotency")

    rewritten, kind, reason = M.rewrite_texts([EN_SUMMARIZER], "en")
    check(kind == "summarizer" and reason == "rewritten", "en summarizer: {!r}".format(reason))
    check(INJECT_MARKER_EN in rewritten[0] and LAW_ANCHORS_EN[0] not in rewritten[0],
          "en summarizer anchor must be replaced")
    check(not has_japanese(rewritten[0]), "no japanese in the english summarizer")

    # 旧い逮捕の文面と、評判低下の言い回しの違う文面も当たる。
    for anchor, expected in [(ARREST_ANCHOR_OLD_EN, "facilitator")] + [
            (law, "summarizer") for law in LAW_ANCHORS_EN]:
        result, kind, reason = M.rewrite_texts(["head", anchor, "tail"], "en")
        check(kind == expected and reason == "rewritten" and anchor not in result[1]
              and result[0] == "head" and result[2] == "tail",
              "en anchor {!r}: {!r}".format(anchor[:40], reason))
    old, _kind, _reason = M.rewrite_texts([ARREST_ANCHOR_OLD_EN], "en")
    check("They will receive a prison sentence." in old[0], "old en arrest effect must survive")

    # 数え方は日本語と同じ。
    _r, kind, reason = M.rewrite_texts([ARREST_ANCHOR_EN, LAW_ANCHORS_EN[1]], "en")
    check(kind is None and reason == "ambiguous_anchor", "en ambiguous")
    _r, kind, reason = M.rewrite_texts(["- arrest_player: Something else."], "en")
    check(kind is None and reason == "anchor_drift", "en drift: {!r}".format(reason))

    # 言語の取り違え: 英語の組で日本語の目印を探さない・日本語の組で英語の目印を探さない。
    _r, kind, reason = M.rewrite_texts([M.LAW_ANCHOR], "en")
    check(kind is None and reason == "not_target", "ja anchor in en: {!r}".format(reason))
    _r, kind, reason = M.rewrite_texts([EN_SUMMARIZER], "ja")
    check(kind is None and reason == "not_target", "en anchor in ja: {!r}".format(reason))
    # どちらの言語の印があっても二度目は書き換えない。
    _r, _kind, reason = M.rewrite_texts([INJECT_MARKER_EN + M.LAW_ANCHOR], "ja")
    check(reason == "already_injected", "any marker blocks")

    # 訳の表の無い言語（繁体字）も、地図で目印の形が引ければ書き換える。本文は英語に落ちる（TECH.md §5.17）。
    # 繁体字の評判低下の形は前の行を含む形も地図に在るが、含む側は数えない（1か所が2つに見えない）。
    zh, kind, reason = M.rewrite_texts(["- arrest_player: 衛兵出現，著手逮捕玩家。"], "zh-Hant")
    check(kind == "facilitator" and reason == "rewritten" and INJECT_MARKER_EN in zh[0]
          and "Guards appear and attempt to arrest the player." in zh[0], "zh: {!r}".format(reason))
    _r, kind, reason = M.rewrite_texts(
        ["- memory_recipients: 記憶追加對象的NPC。- lawfulness_loss: 若玩家行動的結果屬於犯罪或明顯不道德，"
         "且外部有人察覺，則以1-10的尺度決定在該區域內的名聲下降量。1為單純的騷擾，5為殴打等輕罪，10為兇惡犯罪。"
         "若作惡仍成功掩蓋、或本來就不構成違法行為，則指定為0。"], "zh-Hant")
    check(kind == "summarizer" and reason == "rewritten", "zh law: {!r}".format(reason))
    _r, kind, reason = M.rewrite_texts(["unrelated"], "zh-Hant")
    check(kind is None and reason == "not_target", "zh unrelated: {!r}".format(reason))
    # 目印の形が1つも引けない言語は書き換えず、逮捕の説明があれば理由を残す。
    _r, kind, reason = M.rewrite_texts(["- arrest_player: ?"], "xx")
    check(kind is None and reason == "no_anchors_for_language", "xx: {!r}".format(reason))


# --------------------------------------------------------------------------
# 戻り値
# --------------------------------------------------------------------------
def test_summarizer_dict():
    result = {
        "summary": M.MARK_OTHER + " 父親がマルタを加害した。",
        "lawfulness_loss": 10,
    }
    returned, reason, previous = M.postprocess_summarizer(result)
    check(returned is result, "dict identity")
    check(reason == "other_loss_zeroed" and previous == 10, "other loss reason")
    check(result["lawfulness_loss"] == 0, "other loss must be zero")
    check(result["summary"] == "父親がマルタを加害した。", "marker must be stripped")

    player = {
        "summary": M.MARK_PLAYER + " リノが店から盗んだ。",
        "lawfulness_loss": 5,
    }
    M.postprocess_summarizer(player)
    check(player["lawfulness_loss"] == 5, "player crime must remain")
    check(player["summary"] == "リノが店から盗んだ。", "player marker strip")

    missing = {"summary": "マーカー無し", "lawfulness_loss": 7}
    _result, reason, _previous = M.postprocess_summarizer(missing)
    check(reason == "marker_missing" and missing["lawfulness_loss"] == 7,
          "missing marker must keep original")


def test_facilitator_dict():
    result = {
        "think": M.MARK_OTHER + " NPCが加害者である。",
        "process": [
            {"type": "npc_say", "statement": "..."},
            {"type": "arrest_player", "charges": "誤判定"},
        ],
    }
    _returned, reason, removed = M.postprocess_facilitator(result)
    check(reason == "other_arrest_removed" and removed == 1, "remove arrest")
    check([item["type"] for item in result["process"]] == ["npc_say"],
          "keep unrelated process")
    check(result["think"] == "NPCが加害者である。", "strip think marker")

    player = {
        "think": M.MARK_PLAYER + " リノが窃盗した。",
        "process": [{"type": "arrest_player"}],
    }
    M.postprocess_facilitator(player)
    check(len(player["process"]) == 1, "real arrest must remain")


def test_object_shape():
    result = types.SimpleNamespace(
        summary=M.MARK_OTHER + " 第三者同士の事件。",
        lawfulness_loss=8,
    )
    _returned, reason, previous = M.postprocess_summarizer(result)
    check(reason == "other_loss_zeroed" and previous == 8, "object reason")
    check(result.lawfulness_loss == 0, "object loss must be writable")
    check(result.summary == "第三者同士の事件。", "object marker strip")


# --------------------------------------------------------------------------
# 経路
# --------------------------------------------------------------------------
def test_local_path(tmp):
    """ローカル（llama.cpp）の chat 経由で書き換わること。"""
    client, _manager, ctx = arm(os.path.join(tmp, "local"))
    client.chat("m", [{"role": "system", "content": M.LAW_ANCHOR},
                      {"role": "user", "content": "何が起きた？"}], {})
    check(len(client.sent) == 1, "one request must reach the client")
    check(M.INJECT_MARKER in client.sent[0], "local prompt must be rewritten")
    check(M.LAW_ANCHOR not in client.sent[0], "the anchor must be replaced")
    # 入れ子の3点で二重に当たらない（当たっても冪等だが、印が効いていること）。
    check(client.sent[0].count(M.INJECT_MARKER) == 1, "one injection per request")
    check(not ctx.errors, ctx.errors)


def test_cloud_path(tmp):
    """クラウド（`llm_manager` の別名）経由で書き換わること。**v2 の修正点**。"""
    _client, manager, ctx = arm(os.path.join(tmp, "cloud"))
    manager.send_request("m", [{"role": "system", "content": M.ARREST_ANCHOR}],
                         object())
    check(len(manager.sent) == 1, "one request must reach the provider")
    check(M.INJECT_MARKER in manager.sent[0][0], "cloud prompt must be rewritten")
    check(M.MARK_PLAYER in manager.sent[0][0], "the marker rule must be sent")

    # 文面のずれは送り口ごとに1度だけログへ残る。
    for _ in range(2):
        manager.send_request("m", [{"role": "system",
                                    "content": "- arrest_player: 知らない文面。"}],
                             object())
    drift_log = io.open(os.path.join(tmp, "cloud", M.LOG_BASENAME),
                        encoding="utf-8").read()
    check(drift_log.count("anchor_drift") == 1,
          "anchor drift must be logged once:\n" + drift_log)
    del manager.sent[1:]

    # structure 無しの別名も同じ。
    manager.send_request_with_no_structure(
        "m", [{"role": "system", "content": M.LAW_ANCHOR}])
    check(M.INJECT_MARKER in manager.sent[1][0], "the _ns alias must rewrite too")

    # message= のキーワード渡しでも当たる（プロバイダによって並びが違う）。
    manager.send_request("m", message=[{"role": "system", "content": M.LAW_ANCHOR}],
                         structure=object())
    check(M.INJECT_MARKER in manager.sent[2][0], "keyword message must rewrite")
    check(not ctx.errors, ctx.errors)

    # ログに頼みの名前が残る（前の版は送り口のプロバイダ名だった）。
    log = io.open(os.path.join(tmp, "cloud", M.LOG_BASENAME),
                  encoding="utf-8").read()
    check("rewritten at m " in log, "the request name must be logged:\n" + log)


def test_cloud_skipped_when_local(tmp):
    """ローカル実行でも送り口で1回だけ書き換えること。

    前の版はローカル実行では `llm_manager` 境界に触らず、LlamaCppClient の3点で書き換えていた（二重適用を避けるため）。
    窓口の後の段は送り口の1か所なので、ローカルでも境界で1回当たる。
    """
    _client, manager, ctx = arm(os.path.join(tmp, "cloud_local"))
    sys.modules[ml_llm.LOCAL_REQUEST_MODULE] = object()   # 印だけ。中身は見ない
    try:
        manager.send_request("m", [{"role": "system", "content": M.LAW_ANCHOR}],
                             object())
    finally:
        del sys.modules[ml_llm.LOCAL_REQUEST_MODULE]
    check(len(manager.sent) == 1 and manager.sent[0][0].count(M.INJECT_MARKER) == 1
          and M.LAW_ANCHOR not in manager.sent[0][0],
          "local runs are rewritten once at the sender: {}".format(manager.sent))
    check(not ctx.errors, ctx.errors)


def test_cloud_round_trip(tmp):
    """クラウドで、置換 → LLM のマーカー → 評判低下の取り消し まで繋がること。"""
    manager = FakeManager(summarizer_result={
        "summary": M.MARK_OTHER + " 父親がマルタを加害した。",
        "lawfulness_loss": 10,
    })
    _client, manager, ctx = arm(os.path.join(tmp, "round"), manager=manager)
    result = manager.master_ai_process_summarizer(
        "m", [{"role": "system", "content": M.LAW_ANCHOR}])
    check(M.INJECT_MARKER in manager.sent[0][0], "prompt must be rewritten")
    check(result["lawfulness_loss"] == 0, "third-party crime must not cost reputation")
    check(result["summary"] == "父親がマルタを加害した。", "marker must be stripped")
    check(not ctx.errors, ctx.errors)


def test_english_route(tmp):
    """英語表示: 英語のモジュールの送信関数で英語の目印が書き換わり、英語の summarizer の戻り値も直ること。

    英語表示ではゲームが `scripts.llm.english.llm_manager` の関数を使う（GAME.md §2.12.3）。
    日本語用だけを名指しで包むと、英語の summarizer の戻り値は直らなかった。
    """
    en_name = "scripts.llm.english.llm_manager"
    en = FakeManager(summarizer_result={
        "summary": M.MARK_OTHER + " A father harmed Marta.",
        "lawfulness_loss": 10,
    })
    for name in M.FACILITATOR_TARGETS + M.SUMMARIZER_TARGETS:
        if not hasattr(en, name):
            setattr(en, name, lambda *args, **kwargs: None)
    language = types.ModuleType("scripts.languages")
    language.language = "en"
    saved = {name: sys.modules.get(name) for name in (en_name, "scripts.languages")}
    sys.modules[en_name] = en
    sys.modules["scripts.languages"] = language
    try:
        _client, manager, ctx = arm(os.path.join(tmp, "english"), en_manager=en)
        for name in M.FACILITATOR_TARGETS + M.SUMMARIZER_TARGETS:
            check("{}:{}".format(en_name, name) in ctx.wrapped,
                  "english {} must be wrapped: {}".format(name, ctx.wrapped))
        result = en.master_ai_process_summarizer(
            "m", [{"role": "system", "content": EN_SUMMARIZER}])
        check(len(en.sent) == 1 and INJECT_MARKER_EN in en.sent[0][0],
              "english prompt must be rewritten: {}".format(en.sent))
        check(not has_japanese(en.sent[0][0]), "no japanese in the english prompt")
        check(result["lawfulness_loss"] == 0, "third-party crime must not cost reputation")
        check(result["summary"] == "A father harmed Marta.", "marker must be stripped")
        check(manager.sent == [], "the japanese sender must stay unused: {}".format(manager.sent))

        # 英語表示で日本語の目印が来ても書き換えない（英語の組だけを探す）。
        en.send_request("m", [{"role": "system", "content": M.LAW_ANCHOR}], object())
        check(en.sent[-1] == [M.LAW_ANCHOR], "japanese anchor must pass in english: {}".format(en.sent[-1]))
        check(not ctx.errors, ctx.errors)
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


def test_untouched_prompt(tmp):
    """対象でない文章はそのまま送ること（何も足さない）。"""
    client, manager, ctx = arm(os.path.join(tmp, "plain"))
    client.chat("m", [{"role": "user", "content": "こんにちは"}], {})
    check(client.sent == ["こんにちは"], client.sent)
    manager.send_request("m", [{"role": "user", "content": "こんにちは"}], object())
    check(manager.sent == [["こんにちは"]], manager.sent)
    check(not ctx.errors, ctx.errors)


def main():
    tmp = tempfile.mkdtemp(prefix="crime_attribution_test_")
    try:
        tests = (
            test_prompt_rewrite,
            test_japanese_unchanged,
            test_prompt_rewrite_en,
            test_summarizer_dict,
            test_facilitator_dict,
            test_object_shape,
        )
        for test in tests:
            test()
            print("ok {}".format(test.__name__))

        route_tests = (
            test_local_path,
            test_cloud_path,
            test_cloud_skipped_when_local,
            test_cloud_round_trip,
            test_english_route,
            test_untouched_prompt,
        )
        for test in route_tests:
            test(tmp)
            print("ok {}".format(test.__name__))
    finally:
        revert_client()
        shutil.rmtree(tmp, ignore_errors=True)
    print("{} crime attribution tests passed".format(len(tests) + len(route_tests)))


if __name__ == "__main__":
    main()
