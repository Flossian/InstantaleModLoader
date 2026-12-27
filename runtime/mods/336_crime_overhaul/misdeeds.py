# -*- coding: utf-8 -*-
"""罪を記録に書き、償いを記録に付ける。仕様は DOC.md「罪の記録」。

手配されなかった悪事はゲームの数値のどこにも残らないので、ローダの窓口 `crimes`（TECH.md §3.3.47）に書く。
書くのはこのファイルだけで、機能のファイルは `env.misdeed` / `env.atone` を呼ぶ。

| いつ | 段階 | 知れ渡り方 |
|---|---|---|
| 裏の仕事を片付けた（`office`） | 種類ごと（`JOB_STAGES`） | 手配度が下がれば発覚、証拠隠滅を頼んで噂になれば噂、どちらも無ければ秘密 |
| 店の品を盗んだ（`theft`） | 盗み | 抜き取れば秘密、見つかれば発覚 |
| 牢・処刑場から逃げた（`prison` / `rescue`） | 破壊工作 | 発覚 |
| 自由行動の罪（`loot` が要約に相乗りさせた答え） | 答えの段階 | 手配度が下がれば発覚、下がらなければ答えのとおり |

償いは、罰金を納めた・無罪になった・刑期を務め上げた の3つ。その土地で知られている罪だけが済んだことになる。
"""
from instantale_modloader import bonds, crimes, i18n, llm, loads, ui, wanted

from . import underworld

t = i18n.translator(__file__)

#: 裏の仕事の種類（`underworld.KINDS` の `key`）→ 罪の段階。
JOB_STAGES = {"smuggling": crimes.THEFT, "grave_robbing": crimes.THEFT, "sabotage": crimes.SABOTAGE,
              "jailbreak": crimes.SABOTAGE, "robbery": crimes.ROBBERY, "assassination": crimes.KILLING}
#: 記録が始まる前から残っている手配の重さ → 罪の段階（重い順）。
OLD_WANTED_STAGES = ((60, crimes.ROBBERY), (20, crimes.SABOTAGE), (0, crimes.THEFT))

#: 記録に残す行いの名前（名詞）。プロンプトの言語で書く。
ESCAPE = i18n.mark("牢からの脱獄")
EXECUTION_ESCAPE = i18n.mark("処刑場からの逃亡")
OLD_WANTED = i18n.mark("手配されるような罪")


def job_spread(rumored, lowered):
    """裏の仕事の知れ渡り方。"""
    if rumored:
        return crimes.RUMOR
    return crimes.FOUND if lowered else crimes.SECRET


def old_stage(weight):
    """記録が始まる前の手配の重さを、罪の段階に直す。"""
    return next(stage for line, stage in OLD_WANTED_STAGES if weight >= line)


def install(env):
    ctx, write = env.ctx, env.write
    crimes.install(ctx, write)
    bonds.install(ctx, write)

    def misdeed(app, what, stage, spread, *, area=None, target="", seen=None, written=False, **fields):
        """罪を1つ記録する。`what` は原文（`fields` で埋める）。`written` なら、もうプロンプトの言語で書いてある文。"""
        text = what if written else t(what, _lang=llm.prompt_language(), **fields)
        row = crimes.record(app, text, stage, spread=spread, area=area, target=target, seen=seen, by=env.owner)
        if row is not None:
            write("crime: #{} stage {} {} in area {} {!r} target={!r} seen={}".format(
                row["id"], stage, spread, row["area"], row["what"], row["target"], row["seen"]))
        return row

    def job_done(app, job, area_id, seen, *, rumored, lowered):
        """裏の仕事を片付けた。"""
        kind = underworld.KIND_BY_KEY.get(job.get("kind"))
        if kind is None:
            return None
        return misdeed(app, underworld.prompt_name(kind), JOB_STAGES[kind["key"]], job_spread(rumored, lowered),
                       area=area_id, seen=seen, written=True)

    def atone(app, area_id, how):
        """その土地で知られている罪を償った。"""
        count = crimes.settle(app, area=area_id, how=how)
        if count:
            write("crime: {} settled in area {} ({})".format(count, area_id, how))

    env.misdeed, env.job_done, env.atone = misdeed, job_done, atone

    def escaped(app, how=None, **_kw):
        """牢を出た。逃げたのなら罪を重ね、務め上げたのなら償った。"""
        area_id = ui.area_id_of(ui.current_area(app))
        if how == "release":
            atone(app, area_id, "prison")
        elif how == "escape":
            misdeed(app, ESCAPE, crimes.SABOTAGE, crimes.FOUND, area=area_id, seen=())
        elif how == "rescue":
            misdeed(app, EXECUTION_ESCAPE, crimes.SABOTAGE, crimes.FOUND)

    env.on_prison("exit", escaped)

    def old_crimes(app):
        """記録が始まる前から手配されている土地。何をしたかは分からない。"""
        for area_id, lawfulness in (ui.lawfulness_by_area(getattr(app, "player", None)) or {}).items():
            weight = wanted.weight_of(lawfulness)
            if weight:
                yield {"what": t(OLD_WANTED, _lang=llm.prompt_language()), "stage": old_stage(weight),
                       "spread": crimes.FOUND, "area": area_id, "day": crimes.UNKNOWN_DAY}

    def settled(call):
        count = crimes.import_once(call.app, env.owner, old_crimes)
        if count:
            write("crime: {} old warrant(s) carried into the record".format(count))

    loads.on_settled(env.owner + ":misdeeds", ctx, settled, kinds=(loads.LOAD, loads.NEW_GAME), write=write,
                     catch_up=True)
