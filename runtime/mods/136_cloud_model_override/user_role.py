# -*- coding: utf-8 -*-
"""Gemini・Claude の売買・エピローグ・自由施設の要約に、不足している user role を補う。家族になろうの返事の末尾にも user を足す。

素のゲームは売買・エピローグ・自由施設の要約の4件を system role だけで組んで送る。
Gemini は返答が無く裏で落ち、Claude は system を別の欄へ移すので messages が空になり 400 で断られる（DOC.md「user role の補い」）。
家族になろうの返事（`conversation_become_family_response`）は、末尾が NPC の発言（assistant）のまま送られる。
Gemini は model の発言で終わる頼みを 400 で断り、Claude もプレフィルとして 400 で断る。
雇いたいの返事は末尾にボタンの文言の user が付くので、それに揃えて足す。

他のファイルと違い、SDK の送信ではなく `llm_manager` の送り口で書き換える（ローダの窓口 `llm.on_request`）。
足す本文をリクエストの種類（manager 名）で選ぶためで、SDK の送信からは manager 名が見えない。
どちらも遊び方を変えない不具合の直しなので設定を持たず、差し替えの設定とも関わりなく、いつも効く（v1.24.0 で設定 `USER_ROLE_FIX` を外した）。
user role の無い4件は Gemini・Claude で送るときだけ補う（GPT 系とローカルは system だけでも返答できる）。
末尾の user はプロバイダを問わず足す（末尾が NPC の発言のままだと、返事でなく前の発言の続きとして書かれうる）。

元は `406_user_role_fix`（MoririnJP 様の提供を共同で仕上げた MOD）で、この MOD に取り込んだ。
"""

from instantale_modloader import llm


USER_TEXTS = {
    "shop_item_generator_ordinary": "＜売買する＞",
    "epilogue_pre_evaluator": "＜エピローグを評価する＞",
    "epilogue_generator": "＜エピローグを生成する＞",
    "free_facility_summary": "＜行動記録を要約する＞",
}
#: 言語別のプロンプトのモジュールが組んだリクエストに足す本文（言語コード → manager 名 → 本文）。
#: ゲームの英語のプロンプトの user の行は `<Action: Talk>` の形なので、それに揃えた札にする。
#: 表に無い言語・manager は `USER_TEXTS` の日本語の札を足す（TECH.md §5.3 の `for_language`）。
USER_TEXTS_BY_LANGUAGE = {
    "en": {
        "shop_item_generator_ordinary": "<Trade>",
        "epilogue_pre_evaluator": "<Evaluate the epilogue>",
        "epilogue_generator": "<Generate the epilogue>",
        "free_facility_summary": "<Summarize the action log>",
    },
}
#: 末尾が user でなければ、末尾へ user を1件足すリクエスト（manager 名 → 本文）。
#: 本文はゲームのボタンの文言（雇いたいの返事の末尾の user も `雇いたい` とボタンの文言そのまま）。
TAIL_USER_TEXTS = {
    "conversation_become_family_response": "家族になろう",
}
#: 言語別の末尾の本文（言語コード → manager 名 → 本文）。英語はゲームの英語のボタンの文言。
TAIL_USER_TEXTS_BY_LANGUAGE = {
    "en": {
        "conversation_become_family_response": "Let's be family.",
    },
}
# user role が無いと返答できない送信モジュール（名前の一部）。GPT 系は system だけでも返答できるので入れない。
NEEDS_USER = ("gemini", "claude")


def needs_user_runtime():
    """Gemini か Claude で送るときだけ補い、ローカル LLM と GPT 系には触れない。"""
    try:
        return any(part in name.lower() for name in llm.request_modules() for part in NEEDS_USER)
    except Exception:
        return False


def add_user_role(message, user_text):
    """元の message を壊さず、system の直後へ user を1件だけ足す。"""
    rewritten = list(message)
    user_message = {"role": "user", "content": user_text}
    for index, item in enumerate(rewritten):
        if isinstance(item, dict) and item.get("role") == "system":
            rewritten.insert(index + 1, user_message)
            return rewritten
    rewritten.append(user_message)
    return rewritten


def user_text_for(manager_name, lang=None):
    """足す本文。リクエストの言語 `lang`（`Request.lang`）の札があればそれ、無ければ日本語の札。足さない manager は None。"""
    if not isinstance(manager_name, str) or manager_name not in USER_TEXTS:
        return None
    by_language = llm.for_language(USER_TEXTS_BY_LANGUAGE, lang) if lang else None
    text = by_language.get(manager_name) if isinstance(by_language, dict) else None
    return text or USER_TEXTS[manager_name]


def rewrite(manager_name, message, lang=None):
    """補うなら user を足した新しい messages、触らないなら None。`lang` はリクエストの言語（省けば日本語の札）。"""
    user_text = user_text_for(manager_name, lang)
    if user_text is None:
        return None
    if not isinstance(message, list) or not message:
        return None
    if any(isinstance(item, dict) and item.get("role") == "user" for item in message):
        return None
    return add_user_role(message, user_text)


def tail_text_for(manager_name, lang=None):
    """末尾に足す本文。`lang` の札があればそれ、無ければ日本語の札。足さない manager は None。"""
    if not isinstance(manager_name, str) or manager_name not in TAIL_USER_TEXTS:
        return None
    by_language = llm.for_language(TAIL_USER_TEXTS_BY_LANGUAGE, lang) if lang else None
    text = by_language.get(manager_name) if isinstance(by_language, dict) else None
    return text or TAIL_USER_TEXTS[manager_name]


def rewrite_tail(manager_name, message, lang=None):
    """最後の発言が user でなければ、末尾へ user を1件足した新しい messages。触らないなら None。"""
    user_text = tail_text_for(manager_name, lang)
    if user_text is None or not isinstance(message, list) or not message:
        return None
    last = message[-1]
    if isinstance(last, dict) and last.get("role") == "user":
        return None
    return list(message) + [{"role": "user", "content": user_text}]


def install(ctx):
    """送り口はローダの窓口 `llm.on_request` が包む（後から生える送り口の見張りも窓口が持つ）。

    届く範囲は `llm_manager` の2つの送り口（`targets`。言語別のモジュールの同じ送り口にも窓口が当てる）。
    家族になろうの返事は `send_request_with_no_structure` で送られる。
    user role の無い4件は、前に自分で包んでいた `send_request` だけに当てる（`req.ns` で分ける）。
    窓口はローカル実行でも呼ぶので、クラウドかどうかはここで見る。
    この MOD は自分のログファイルを持たないので、窓口の WARN も `ctx.log` へ書く。
    """
    def add_user(req):
        lang = getattr(req, "lang", None)
        rewritten = rewrite_tail(req.manager_name, req.message, lang)
        if rewritten is not None:
            ctx.log("cloud model override: appended user turn for {}".format(req.manager_name))
            return rewritten
        if req.ns or llm.is_local_runtime() or not needs_user_runtime():
            return None
        rewritten = rewrite(req.manager_name, req.message, lang)
        if rewritten is not None:
            ctx.log("cloud model override: inserted user role for {}".format(req.manager_name))
        return rewritten

    llm.on_request(ctx.mod_name or "136_cloud_model_override", ctx, add_user,
                   managers=tuple(USER_TEXTS) + tuple(TAIL_USER_TEXTS), targets=llm.send_targets("llm_manager"),
                   write=ctx.log)
