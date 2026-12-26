# -*- coding: utf-8 -*-
"""新しく作る世界で、街・世界・組織の名前が似た言葉に偏るのを減らす。

ゲームのプロンプトは「村または街、都市などの名前を生成する」と頼むだけで、名前の材料が無い。
生成 AI はどの世界でも似た言葉（灰・鐘・鉄・霧など）で名前を組む。

##### すること

    create_world_overview_from_plot(world_name, world_overview)
      ├ 概要に言葉の手がかりがあるかと、世界の雰囲気を短く聞く（`rules.ask_messages`）
      ├ 雰囲気に合わない響きを外し、名前の響きと材料を抽選する（`rules.choose`）
      └ orig → プロンプトの【注意】の前に【名前の付け方】の段を足す（ローダの窓口 `prompts.window`）

概要が空の経路（`create_world_overview`）は聞かずに抽選する。
聞けない・読めないときは手がかりが無いものとして抽選し、世界の生成は止めない。

抽選の結果は、同じスレッドの送信にだけ足す（`threading.local`）。
ゲームは世界の生成のプロンプトを、包んだ関数と同じスレッドから送る。

日本語表示のプロンプトだけに足す。英語表示は名前の表を用意していないので触らない。
"""
import random
import threading

from instantale_modloader import frames, llm, prompts

from . import rules

LOG_BASENAME = "place_names.log"
PLOT_TARGET = "scripts.llm.llm_manager_world_generate:create_world_overview_from_plot"
NO_PLOT_TARGET = "scripts.llm.llm_manager_world_generate:create_world_overview"
WORLD_MANAGER = "create_world_overview"      # 頼みの名前。概要の有無によらず同じ（GAME.md §2.27）
MANAGER_ASK = "mod_place_names_ask"
#: 339 と同じ送り口（構造つき）に当てる。
TARGETS = llm.send_targets("llm_manager", "llm_manager_world_generate", ns=False)
TIMEOUT = 60
#: ゲームが使う `random` の並びを動かさないように別に持つ。
RNG = random.Random()


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    owner = ctx.mod_name
    here = threading.local()

    def ask(name, overview):
        """`(種類, 言葉, 雰囲気)`。聞けなければ手がかり無しで、何も外さない。"""
        shape = llm.create_structure(ctx, "PlaceNameLanguage",
                                     {field: (str, ...) for field in rules.ASK_FIELDS}, label="place names")
        if shape is None:
            write("ask: no structure (the LLM is not ready); drawing at random")
            return rules.NONE, "", rules.PLAIN
        answer = llm.ask(ctx, MANAGER_ASK, rules.ask_messages(name, overview), timeout=TIMEOUT,
                         structure=shape, label="place names", write=write)
        return rules.read_answer(answer, "{}\n{}".format(name, overview)) + (rules.read_tone(answer),)

    def with_plan(orig, args, kwargs, name="", overview=""):
        here.plan = None
        if llm.prompt_language() != "ja":
            write("skipped: only the Japanese prompt is supported")
            return orig(*args, **kwargs)
        try:
            kind, language, tone = ask(name, overview) if overview else (rules.NONE, "", rules.PLAIN)
            here.plan = rules.choose(RNG, kind, language, name, tone)
            write("plan: kind={} language={!r} tone={} sound={!r}".format(kind, language, tone, here.plan["sound"]))
        except Exception:
            ctx.log_exc("place names: cannot decide the names; the world is generated as usual")
        try:
            return orig(*args, **kwargs)
        finally:
            here.plan = None

    @llm.wrap_prompt(ctx, PLOT_TARGET, safe=True)
    def create_world_overview_from_plot(orig, *args, **kwargs):
        name = frames.arg(args, kwargs, "world_name", 0)
        overview = frames.arg(args, kwargs, "world_overview", 1)
        return with_plan(orig, args, kwargs, *(value.strip() if isinstance(value, str) else ""
                                               for value in (name, overview)))

    @llm.wrap_prompt(ctx, NO_PLOT_TARGET, required=False, safe=True)
    def create_world_overview(orig, *args, **kwargs):
        return with_plan(orig, args, kwargs)

    generate = prompts.window(owner, ctx, WORLD_MANAGER, write=write, targets=TARGETS)

    @generate.edit
    def add_names(p):
        plan = getattr(here, "plan", None)
        if plan is None or p.lang != "ja":
            return
        for index, turn in enumerate(p.messages):
            if not isinstance(turn, dict) or turn.get("role") != "user":
                continue
            added = rules.with_block(p.content(index), plan)
            if added is not None and p.set(index, added):
                write("added: {}".format(rules.BLOCK.format(**plan).replace("\n", " / ")))
                return
        write("WARN the world generation prompt was left untouched")
