# -*- coding: utf-8 -*-
"""Claude API 宛ての差し替えとプロンプトキャッシュ。入口（`cloud_model_override.py`）の `apply()` から `install()` を呼ぶ。

設定の値は引数で受け取り、入口の定数は読まない。

## 名前だけでは通らないもの

新しい世代は `temperature` / `top_p` / `top_k` と
`thinking.budget_tokens` を断る。Opus 5.6 / 5.5・Sonnet 5.6・Fable 系は思考を切れず、
強制ツール指定（`tool_choice` の `any` / `tool`）も断る。
Sonnet 5.5 も `disabled` を断るが、`between_tools` で思考を切れる。
Opus 5 / Haiku 5.5 / Sonnet 5.5 は、effort が `xhigh` / `max` だと思考を切る指定を断る。
モデルごとの違いは `TRAITS` の表にまとめ、`fix()` は表を引くだけにしてある。

## プロンプトキャッシュ

ゲームは Claude へ `cache_control` を送らない（送信モジュールの定数に無い。
応答の `cache_read_input_tokens` は読んで価格に入れている）。
設定で、前回の同じ種類の頼みと先頭から一致した所に印を付ける（`mark_shared_prefix`。
置き方の理由は `prefix_cache.py`。system の末尾では、末尾が毎回変わるので当たらない）。
差し替え先を `off` にしていても、キャッシュだけを効かせられる。

## 文法が大きすぎるとき

構造化出力の型が大きすぎて API に断られた要求は、型の選択肢を文字列の欄に置き換えて送り直す
（`claude_grammar.py`。依頼の生成がゲームの既定のモデルでも断られるため）。
SDK が説明文へ書き移した `const` も、送る前に `enum` へ戻す（同じファイル。町の生成の送り直しを減らす）。
同じく書き移された数の範囲（`minimum` / `maximum` / `maxItems`）は API が縛らないので、
応答をゲームの型で読む前に範囲へ寄せる（`claude_bounds.py`）。
差し替えもキャッシュも切っていても、この3つは効かせる。

## 返答が途中で切れるとき

ゲームは型のある頼みを `max_tokens` 16384 で送り、`stop_reason` が `max_tokens` なら送り直さずに失敗させる
（世界の生成なら生成ごと。VERIFICATION.md §3.178）。
思考を切れないモデルでは、思考と、型に合わず API の中で捨てられた出力も上限に数えられるので、
返答が短くても切れることがある。手当ては2段。

  * 思考を切れないモデルへ送るときは、上限を `ROOM_TOKENS` まで広げる（`widen`）
  * それでも切れたら、上限を広げて1回だけ送り直す（`CutWatch`。どのモデルでも）

`schema_enforcement_failed` はゲームが合計3回まで送るので触らない。
どちらも、差し替えを切っていても効かせる。
"""

from instantale_modloader import frames, i18n

from . import claude_bounds, claude_grammar
from .prefix_cache import Prefixes, dump as _dump

t = i18n.translator(__file__)

#: SDK で、全リクエストが最後に通る1点。
POST = "anthropic._base_client:SyncAPIClient.post"

# --------------------------------------------------------------------------
# モデルごとの制約
# --------------------------------------------------------------------------
# sampling:     temperature / top_p / top_k を断る
# budget:       thinking {type: enabled, budget_tokens} を断る
# no_disable:   thinking {type: disabled} を断る（思考を切れない）
# between_tools: disabled の代わりに thinking {type: between_tools} で思考を切れる
# off_upto_high: 思考を切る指定（disabled / between_tools）は effort が high 以下のときだけ受ける
# no_forced:    tool_choice の any / tool を断る
# effort:       output_config.effort を受ける
STRICT = {"sampling": True, "budget": True, "no_disable": True,
          "between_tools": False, "off_upto_high": False, "no_forced": True, "effort": True}
TRAITS = (
    # 前方一致なので、長い名前を先に並べる。
    # 5.6 の2つは思考を切れない（Sonnet 5.6 は between_tools も断る）・強制ツール指定を断る。
    # 行が無いと、前方一致で claude-opus-5 / claude-sonnet-5 の行（思考を切る指定を通す）に当たる。
    ("claude-opus-5-6", STRICT),
    ("claude-sonnet-5-6", STRICT),
    ("claude-opus-5-5", STRICT),
    ("claude-sonnet-5-5", dict(STRICT, between_tools=True, off_upto_high=True)),
    ("claude-haiku-5-5", dict(STRICT, no_disable=False, off_upto_high=True,
                              no_forced=False)),
    # Fable 5.2 は 5.1 と同じ面（思考を切れない・強制ツール指定を断る）。
    # 表に無いと、前方一致で claude-fable-5 の行（強制ツール指定を通す）に当たっていた。
    ("claude-fable-5-2", STRICT),
    ("claude-fable-5-1", STRICT),
    ("claude-fable-5", dict(STRICT, no_forced=False)),
    ("claude-opus-5", dict(STRICT, no_disable=False, off_upto_high=True, no_forced=False)),
    ("claude-sonnet-5", dict(STRICT, no_disable=False, no_forced=False)),
    ("claude-opus-4-8", dict(STRICT, no_disable=False, no_forced=False)),
    ("claude-opus-4-7", dict(STRICT, no_disable=False, no_forced=False)),
    ("claude-opus-4-6", {"sampling": False, "budget": False, "no_disable": False,
                         "between_tools": False, "off_upto_high": False,
                         "no_forced": False, "effort": True}),
    ("claude-sonnet-4-6", {"sampling": False, "budget": False, "no_disable": False,
                           "between_tools": False, "off_upto_high": False,
                           "no_forced": False, "effort": True}),
    ("claude-haiku-4-5", {"sampling": False, "budget": False, "no_disable": False,
                          "between_tools": False, "off_upto_high": False,
                          "no_forced": False, "effort": False}),
)

#: 型のある頼みの `max_tokens` をここまで広げる（ゲームは 16384）。
#: SDK の待ちの上限（ストリームでない送信は10分）に収まる大きさにしてある。
ROOM_TOKENS = 32768

#: キャッシュの設定値 -> cache_control の ttl（None は API の既定の5分）。
CACHE_TTL = {"5m": None, "1h": "1h"}


def traits(model):
    """差し替え先の制約。知らない名前は**いちばん厳しい側**に倒す。

    一覧に無い名前を書くのは新しいモデルを試すときなので、
    新しい世代の制約を当てておく方が 400 を踏みにくい。
    """
    for prefix, found in TRAITS:
        if model == prefix or model.startswith(prefix + "-"):
            return found
    return STRICT


# --------------------------------------------------------------------------
# 要求本文の手直し
# --------------------------------------------------------------------------
def fix(body, target, effort):
    """本文を target 向けに直す。書き換えた項目名の列を返す。"""
    changed = []
    body["model"] = target
    found = traits(target)

    if found["sampling"]:
        for key in ("temperature", "top_p", "top_k"):
            if key in body:
                del body[key]
                changed.append("-" + key)

    thinking = body.get("thinking")
    if isinstance(thinking, dict):
        kind = thinking.get("type")
        if kind == "enabled" and found["budget"]:
            # 固定の予算は廃止。同じ「考える」は adaptive で表す。
            new = {"type": "adaptive"}
            if "display" in thinking:
                new["display"] = thinking["display"]
            body["thinking"] = new
            changed.append("thinking enabled->adaptive")
        elif kind in ("disabled", "between_tools"):
            # 思考を切る指定。ゲームは Sonnet 5.5 を選んでいると between_tools で送る（main_026）。
            # 差し替え先が受けない書き方なら、受ける書き方へ直すか外す（Haiku 5.5 は between_tools を 400 で断った）
            config = body.get("output_config")
            sent = effort if effort != "keep" else (
                config.get("effort") if isinstance(config, dict) else None)
            if found["off_upto_high"] and sent in ("xhigh", "max"):
                # この推論量では切る指定そのものを断る。
                del body["thinking"]
                changed.append("-thinking " + kind)
            elif found["between_tools"]:
                # 切り方が別の名前になっただけ。ゲームの「考えない」をそのまま通す。
                if kind != "between_tools":
                    body["thinking"] = {"type": "between_tools"}
                    changed.append("thinking disabled->between_tools")
            elif found["no_disable"]:
                # 切れないモデルには指定ごと外す（既定で adaptive になる）。
                # 速さは effort で抑える。
                del body["thinking"]
                changed.append("-thinking " + kind)
            elif kind == "between_tools":
                body["thinking"] = {"type": "disabled"}
                changed.append("thinking between_tools->disabled")

    choice = body.get("tool_choice")
    if (found["no_forced"] and isinstance(choice, dict)
            and choice.get("type") in ("any", "tool")):
        new = {"type": "auto"}
        if "disable_parallel_tool_use" in choice:
            new["disable_parallel_tool_use"] = choice["disable_parallel_tool_use"]
        body["tool_choice"] = new
        changed.append("tool_choice {}->auto".format(choice.get("type")))

    changed += widen(body, target)

    config = body.get("output_config")
    if found["effort"]:
        if effort != "keep":
            config = dict(config) if isinstance(config, dict) else {}
            if config.get("effort") != effort:
                config["effort"] = effort
                body["output_config"] = config
                changed.append("effort ->{}".format(effort))
    elif isinstance(config, dict) and "effort" in config:
        config = dict(config)
        del config["effort"]
        if config:
            body["output_config"] = config
        else:
            del body["output_config"]
        changed.append("-effort")
    return changed


def widen(body, model, always=False):
    """型のある頼みの `max_tokens` を `ROOM_TOKENS` まで広げる。書き換えた項目名の列を返す。

    広げるのは思考を切れないモデルだけ（`always` ならどのモデルでも）。もう足りていれば触らない。
    """
    limit = body.get("max_tokens")
    if not frames.is_number(limit) or limit >= ROOM_TOKENS or claude_grammar.schema_of(body) is None:
        return []
    if not always and not traits(model)["no_disable"]:
        return []
    body["max_tokens"] = ROOM_TOKENS
    return ["max_tokens {}->{}".format(limit, ROOM_TOKENS)]


class CutWatch(object):
    """返答が `max_tokens` で切れたかを、ゲームの型で読む前に見る（1回の送信ごとに1つ作る）。

    切れた JSON をゲームの型で読ませると、送り直す前に例外になりうる。
    1回目は切れていたら読ませずに返し、送り直した分（`last`）は切れていてもゲームに任せる。
    """

    def __init__(self):
        self.cut = self.last = False
        self.output = None

    def watch(self, kwargs):
        """`options` の `post_parser` の前に見る手を挟んだ kwargs の写しを返す。"""
        options = dict(kwargs.get("options") or {})
        parser = options.get("post_parser")

        def post_parser(response):
            self.cut = getattr(response, "stop_reason", None) == "max_tokens"
            self.output = getattr(getattr(response, "usage", None), "output_tokens", None)
            if self.cut and not self.last:
                return response
            return parser(response) if callable(parser) else response

        options["post_parser"] = post_parser
        return dict(kwargs, options=options)


def segments(body):
    """本文を、API が控えを組む順（tools → system → messages）の区切りの列にする。

    戻りは `(区切りの列, 置き場の列)`。区切りは `(役, 本文, 印を置けるか)`、
    置き場は印を付けるときに本文のどこを書き換えるか（`(場所, 番号, ブロックの番号 or None)`）。
    印を置けるのは文字のブロックだけ。tools と出力の形は比べるためだけに入れる
    （変われば控えも変わるので、違う種類として見分けたい）。
    """
    segs, spots = [], []
    for key in ("tools", "output_format"):
        if body.get(key):
            segs.append((key, _dump(body[key]), False))
            spots.append(None)
    config = body.get("output_config")
    if isinstance(config, dict) and config.get("format"):
        segs.append(("format", _dump(config["format"]), False))
        spots.append(None)

    def add(role, content, where):
        if isinstance(content, str):
            segs.append((role, content, True))
            spots.append(where + (None,))
        elif isinstance(content, list):
            for index, block in enumerate(content):
                if isinstance(block, dict) and block.get("type") == "text" \
                        and isinstance(block.get("text"), str):
                    segs.append((role, block["text"], True))
                else:
                    segs.append((role, _dump(block), False))
                spots.append(where + (index,))

    add("system", body.get("system"), ("system", None))
    for number, message in enumerate(body.get("messages") or []):
        if isinstance(message, dict):
            add(str(message.get("role")), message.get("content"), ("messages", number))
    return segs, spots


def _split_blocks(blocks, index, chars, mark):
    """文字のブロックの列の index 番目を chars 字で分け、前半に印を付けた新しい列を返す。"""
    block = blocks[index]
    text = block["text"]
    head = dict(block, text=text[:chars], cache_control=mark)
    rest = [{"type": "text", "text": text[chars:]}] if chars < len(text) else []
    return list(blocks[:index]) + [head] + rest + list(blocks[index + 1:])


def mark_shared_prefix(body, prefixes, ttl):
    """前回の同じ種類の頼みと先頭から一致した所に cache_control を付ける。書き換えた項目名の列を返す。

    置き方は `prefix_cache.py`。ゲームが自分で cache_control を付けていたら触らない。
    """
    if "cache_control" in _dump(body.get("system")) + _dump(body.get("messages")):
        return []
    segs, spots = segments(body)
    cut = prefixes.cut(segs)
    if cut is None:
        return []
    index, chars = cut
    place, number, block = spots[index]
    mark = {"type": "ephemeral"}
    if ttl:
        mark["ttl"] = ttl
    if place == "system":
        content = body["system"]
    else:
        messages = list(body["messages"])
        message = dict(messages[number])
        messages[number] = message
        body["messages"] = messages
        content = message["content"]
    blocks = [{"type": "text", "text": content}] if block is None else content
    blocks = _split_blocks(blocks, 0 if block is None else block, chars, mark)
    if place == "system":
        body["system"] = blocks
    else:
        message["content"] = blocks
    total = sum(len(s[1]) for s in segs)
    shared = sum(len(s[1]) for s in segs[:index]) + chars
    return ["cache mark {}/{}{}".format(shared, total, " " + ttl if ttl else "")]


#: ゲームが推論量（low）を付けて送るモデル（main_026 の送信モジュールの定数）。他は付けない。
GAME_EFFORT_LOW = ("claude-fable-5", "claude-fable-5-1", "claude-opus-5-5", "claude-sonnet-5-5")

#: 推論量を送らないときの API の既定が medium のモデル。表にある他のモデルは high。
DEFAULT_MEDIUM = ("claude-opus-5-6", "claude-sonnet-5-6", "claude-opus-5-5", "claude-haiku-5-5")

#: 推論量を送らず API の既定に任せるときの書き方（タイトル画面）。値の分からない名前は「既定」だけ。
DEFAULT_TEXT = i18n.mark("既定")
DEFAULT_MARK = i18n.mark("（既定）")


def default_effort(model):
    """推論量を送らないときに API が使う値（印つき）。表に無い名前は「既定」だけ。"""
    for prefix, _found in TRAITS:
        if model == prefix or model.startswith(prefix + "-"):
            return ("medium" if prefix in DEFAULT_MEDIUM else "high") + t(DEFAULT_MARK)
    return t(DEFAULT_TEXT)


def sent_effort(target, setting, game_model=None):
    """実際に送る推論量（タイトル画面に出す）。推論量を受けないモデル（Haiku 4.5）なら None。

    keep は「ゲームの組んだ値のまま」で、`game_model` から決まる（ゲームが付けないなら API の既定）。
    差し替えないときは target に game_model を、setting に keep を渡す。
    """
    if not traits(target)["effort"]:
        return None
    if setting and setting != "keep":
        return setting
    return "low" if game_model in GAME_EFFORT_LOW else default_effort(target)


def usage_line(result):
    """応答の usage から、キャッシュの書き込みと読み出しの数を1行にする。読めなければ None。"""
    usage = getattr(result, "usage", None)
    if usage is None:
        return None
    return "input {} / cache write {} / cache read {}".format(
        getattr(usage, "input_tokens", None),
        getattr(usage, "cache_creation_input_tokens", None),
        getattr(usage, "cache_read_input_tokens", None))


def install(ctx, target, effort, cache, log):
    """送信の1点を包む。

    `cache` は設定の値（`off` / `5m` / `1h`）。`CACHE_TTL` に無い値は `off` と同じ。
    差し替えもキャッシュも切っていても包む（文法が大きすぎるときの迂回と、途中で切れた返答の送り直しのため）。
    required / safe の理由は `openai_side.install` と同じ。
    """
    caching = cache in CACHE_TTL
    prefixes = Prefixes()
    #: 型ごとに、通った置き換え（選択肢の在り処の列）。
    loosened = {}

    @ctx.wrap(POST, required=False, safe=True, alias_scan=False)
    def claude_post(orig, self, *args, **kwargs):
        # 並びは (self, path, *, cast_to, body, ...)。body はキーワードだけで来る。
        path = frames.arg(args, kwargs, "path", 0)
        body = kwargs.get("body")
        if not (isinstance(body, dict) and body.get("model")
                and str(path or "").rstrip("/").endswith("/messages")):
            return orig(self, *args, **kwargs)
        source = body.get("model")
        sent_to = target or source
        body = dict(body)
        changed = []
        # 上限を広げるのは差し替えないときも（ゲームの一覧にも思考を切れないモデルがある）
        changed += fix(body, target, effort) if target else widen(body, source)
        if caching:
            changed += mark_shared_prefix(body, prefixes, CACHE_TTL[cache])
        schema = claude_grammar.schema_of(body)
        if schema is not None:
            schema, restored = claude_grammar.restore_const(schema)
            if restored:
                body = claude_grammar.with_schema(body, schema)
                changed.append("const->enum {}".format(restored))
        key = claude_grammar.schema_key(schema) if schema is not None else None
        known = loosened.get(key) if key is not None else None
        watch = CutWatch()
        if schema is not None:
            kwargs = watch.watch(kwargs)
            if claude_bounds.has_bounds(schema):
                kwargs = claude_bounds.with_clamp(kwargs, schema, report_clamp)
        if known:
            changed.append("grammar: {} choice(s) as string".format(len(known)))
        if source != sent_to or changed:
            log.swap("claude", source, sent_to, path, changed)
        result = send(orig, self, args, kwargs, body, schema, key)
        if watch.cut:
            result = resend_cut(orig, self, args, kwargs, body, schema, key, sent_to, watch)
        if caching and log.wants("usage"):
            # 当たったかは応答の usage でしか分からない。
            # ここで投げると safe=True が素の送信をやり直し、同じ頼みを2回払うので握る。
            try:
                line = usage_line(result)
            except Exception:
                line = None
            if line:
                log.write("usage", "[claude] usage: " + line)
        return result

    def send(orig, self, args, kwargs, body, schema, key):
        """1回送る。文法が大きすぎて断られたら、選択肢を文字列の欄にして送り直す。"""
        known = loosened.get(key) if key is not None else None
        if known:
            narrow = claude_grammar.loosen(schema, known)
            return orig(self, *args, **dict(claude_grammar.with_decoder(kwargs, narrow),
                                            body=claude_grammar.with_schema(body, narrow)))
        try:
            return orig(self, *args, **dict(kwargs, body=body))
        except Exception as exc:
            if schema is None or not claude_grammar.too_large(exc):
                raise
            return resend_loosened(orig, self, args, kwargs, body, schema, key, exc)

    def resend_cut(orig, self, args, kwargs, body, schema, key, model, watch):
        """`max_tokens` で切れた返答を捨て、上限を広げて1回だけ送り直す。また切れたらゲームに任せる。"""
        body = dict(body)
        output, limit = watch.output, body.get("max_tokens")
        widen(body, model, always=True)
        ctx.log("cloud model override: [claude] reply cut at max_tokens (output {} / limit {});"
                " sending once more (limit {})".format(output, limit, body.get("max_tokens")))
        watch.last = True
        result = send(orig, self, args, kwargs, body, schema, key)
        if watch.cut:
            ctx.log("cloud model override: [claude] reply cut at max_tokens again (output {})".format(
                watch.output), level="WARN")
        return result

    def report_clamp(changes):
        # ゲームの型で読む直前に呼ばれる。ここで投げると safe=True が素の送信をやり直すので握る。
        try:
            log.write("clamp", "[claude] clamped to the type's range: " + ", ".join(changes[:8]))
        except Exception:
            pass

    def resend_loosened(orig, self, args, kwargs, body, schema, key, first):
        """選択肢を深いものから1つずつ文字列の欄にして送り直す。通ったら覚える。"""
        paths = []
        last = first
        for place in claude_grammar.candidates(schema)[:claude_grammar.MAX_STEPS]:
            paths.append(place)
            narrow = claude_grammar.loosen(schema, paths)
            try:
                result = orig(self, *args, **dict(
                    claude_grammar.with_decoder(kwargs, narrow),
                    body=claude_grammar.with_schema(body, narrow)))
            except Exception as exc:
                if not claude_grammar.too_large(exc):
                    raise
                last = exc
                continue
            loosened[key] = list(paths)
            ctx.log("cloud model override: [claude] grammar too large; sent with {} choice(s)"
                    " as string: {}".format(len(paths), ", ".join("/".join(map(str, p)) for p in paths)))
            return result
        ctx.log("cloud model override: [claude] grammar still too large after {} choice(s)"
                " as string".format(len(paths)), level="WARN")
        raise last
