# -*- coding: utf-8 -*-
"""冒険者を引退して、エンディングを迎えられるようにする。遊ぶ側の仕様は DOC.md。

    ギルドの「冒険者を引退する」 → 引退の画面（`window.py`）で生き方を書く → ゲームのエピローグ

決まりとプロンプトの書き換えの形は `rules.py`。

##### ゲームのどこに触るか

- エピローグは自分で作らない。ゲームの `EpilogueManager` に、書いた文を生き方として渡して起こす。
  見込みの評価・結末の抽選・本文・才能点・セーブの削除・エピローグの画面は、市民権などを買ったときと同じ
- `EpilogueManager` は身分の名前（貴族権・市民権・自由権。画面の言語の語）で表を引くので、引退という名前は渡せない（`KeyError`）。
  自由権を渡し、プロンプトの中の、身分を買ったことを述べる文と冒険者の身分の前提を `prompts` の窓口で書き換える。
  書き換えるのは引退のエピローグを起こしている間だけで、市民権などを買ったときのプロンプトには触らない
- `EpilogueManager.execute` は、LLM の返事を待って画面を出すまで戻らない。戻るまでを「起こしている間」とする
- 返事を待つ間は、ゲームと同じ待機表示を出して選択肢と自由入力を塞ぐ。塞がないと、待っている間の行動とその保存が
  セーブの削除と重なる
- `execute` は始まってすぐ、エピローグの画面への切り替えを次のフレームへ予約する。その後で失敗しても、ゲームは元の画面へ戻さず、
  「終わる」の押せない黒い画面で止まる。失敗したら、始めたときの画面へこちらで戻す
- 市民権などを買った後の画面は、入力欄に書いた文も生き方として受け取る。画面にその案内が無いので、文を一行足す
- セーブには書き込まない
"""
from instantale_modloader import choices, frames, i18n, npcs, outfits, panels, prompts, saves, \
    state as loader_state, text_filters, ui

from . import rules, window

t = i18n.translator(__file__)

OWNER = "932_retirement_ending"
LOG_BASENAME = "retirement_ending.log"
STORE_ATTR = "_instantale_retirement_ending"
EPILOGUE_CLASS = "EpilogueManager"
#: ゲームに渡す身分の名前。ゲームは画面の言語の語で表を引くので、渡すときに訳す（`i18n.game`）。
#: プロンプトの身分の文は `rules.BOUGHT` で書き換える。
STATUS = "自由権"
#: ギルドの選択肢の見分け（依頼の一覧を開くボタン）と、「出る」のボタン。
GUILD_SPEC, LEAVE_SPEC = "DisplayQuestChoice", "MovePhaseManager"
#: これまでに片付けた依頼の、いちばん高い難易度（ゲームの属性）。片付けていなければ 0。
CLEARED_ATTR = "highest_cleared_quest_difficulty"
YEAR = 365
MONEY = "{}G"

CHOICE_TEXT = i18n.mark("冒険者を引退する")
GUIDE_TEXT = i18n.mark("（選択肢のほかに、望む生き方を入力欄へ自由に書くこともできる）")
FAILED_TEXT = i18n.mark("引退の物語を書けなかった。")
ABOUT_AGE = i18n.mark("{age}歳　Lv{level}")
ABOUT_YEARS = i18n.mark("旅に出て {years}年")
ABOUT_DAYS = i18n.mark("旅に出て {days}日")
FACT_PLACE = i18n.mark("暮らす土地")
FACT_MONEY = i18n.mark("所持金")
FACT_QUEST = i18n.mark("果たした依頼")
FACT_QUEST_VALUE = i18n.mark("難易度 {value} まで")


def _whole(value):
    return int(value) if frames.is_number(value) else None


def cleared(app):
    """これまでに片付けた依頼の、いちばん高い難易度。1件も片付けていなければ 0。"""
    return _whole(getattr(app, CLEARED_ATTR, None)) or 0


def face_of(app, character):
    src = getattr(character, "image_src", None)
    path = src.get("face") if isinstance(src, dict) else None
    if not isinstance(path, str) or not path.strip():
        return None
    return outfits.resolve(path, app) or path


def money_of(app):
    gold = ui.gold_of(app)
    return ui.rewrite_coins(MONEY.format(ui.money(gold))) if gold is not None else ""


def people_of(app):
    """同行している人。`feeling` は主人公への気持ち。"""
    rows = []
    for member in ui.party_member_ids(app):
        character = ui.character_of(app, member)
        if character is not None:
            rows.append({"id": str(member), "name": ui.character_name(app, member),
                         "feeling": rules.feeling(npcs.player_row(character)), "face": face_of(app, character)})
    return rows


def days_on_road(app):
    """主人公が旅に出てからの日数。分からなければ None。

    日付は世界に1つで、新しい主人公のセーブは世界の骨格から作られ、骨格の日付から始まる（GAME.md §2.32）。
    骨格の日付は 0 とは限らないので引く。人生の記録の始まりの日は、休暇や訓練がさかのぼって書くので使えない。
    """
    today = ui.game_day(app)
    skeleton = saves.read_world(loader_state.world_key(app))
    data = skeleton.get("world_data") if isinstance(skeleton, dict) else None
    start = _whole(data.get("days_elapsed")) if isinstance(data, dict) else None
    return today - start if today is not None and start is not None and today >= start else None


def model_of(app, draft):
    player = getattr(app, "player", None)
    age, level = (_whole(getattr(player, name, None)) for name in ("age", "experience_level"))
    days = days_on_road(app)
    about = []
    if age is not None and level is not None:
        about.append(t(ABOUT_AGE, age=age, level=level))
    if days:
        about.append(t(ABOUT_YEARS, years=days // YEAR) if days >= YEAR else t(ABOUT_DAYS, days=days))
    facts = [(t(FACT_PLACE), ui.area_name(app, ui.current_area(app))), (t(FACT_MONEY), money_of(app)),
             (t(FACT_QUEST), t(FACT_QUEST_VALUE, value=cleared(app)))]
    people = people_of(app)
    known = {row["id"] for row in people}
    return {"name": ui.player_name(app), "face": face_of(app, player), "about": about,
            "facts": [row for row in facts if row[1]], "people": people,
            "text": draft.get("text") or "", "chosen": known & set(draft.get("chosen") or ())}


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    # `active` は引退のエピローグを起こしている間の、主人公の様子。`draft` は書きかけ（閉じても残す）
    store = loader_state.process_store(STORE_ATTR, {"window": None, "active": None, "draft": {}})
    screen = ui.Screen(ctx, write, tag="retirement ending")
    shown = panels.Toggle(store, "window", lambda text: ctx.log_exc("retirement ending: " + text))

    def draft_of(app):
        """この周回の書きかけ。別の世界か主人公に替わっていたら捨てる。"""
        key = (loader_state.world_key(app), ui.player_name(app))
        if store["draft"].get("key") != key:
            store["draft"] = {"key": key, "text": "", "chosen": set()}
        return store["draft"]

    # ------------------------------------------------------------ 画面
    def offer(app, view):
        if view.find(GUILD_SPEC) is None or view.find(LEAVE_SPEC) is None or not cleared(app):
            return []
        return [choices.Choice(t(CHOICE_TEXT), on_press=open_window, place=choices.before(LEAVE_SPEC))]

    def open_window(app):
        draft = draft_of(app)
        handlers = {"change": lambda text, chosen: draft.update(text=text, chosen=chosen),
                    "retire": lambda text, chosen: screen.guarded(lambda: retire(app, text, chosen))}
        shown.open(app, lambda _app, on_dismiss: window.RetireWindow(
            app, model_of(app, draft), handlers, title=t(CHOICE_TEXT), on_dismiss=on_dismiss))

    # ------------------------------------------------------------ 引退する
    def retire(app, text, chosen):
        wish = rules.plain(text)
        if not wish or store["active"] is not None or ui.busy_signals(app):
            return
        info = {"age": _whole(getattr(getattr(app, "player", None), "age", None)), "money": money_of(app),
                "people": [(row["name"], row["feeling"]) for row in people_of(app) if row["id"] in chosen]}
        shown.close()
        before = ui.screen_name(app)
        write("retiring: {} character(s) of wish, {} companion(s)".format(len(wish), len(info["people"])))
        screen.run_phase(app, wish, epilogue, wish, info, label="retire", busy_off_on_error=True,
                         on_error=lambda app: failed(app, before))

    def epilogue(app, wish, info):
        """ゲームのエピローグを起こす。ゲームの別スレッドで走る。"""
        manager = ui.cls_of(EPILOGUE_CLASS)
        if manager is None:
            raise RuntimeError("no {} in the game".format(EPILOGUE_CLASS))
        screen.busy_on(app)                 # 投げたときは `run_phase` が解く
        store["active"] = info
        try:
            manager(app, i18n.game(STATUS)).execute(wish)
        finally:
            store["active"] = None
        screen.busy_off(app, restore=False)     # もうエピローグの画面。選択肢は塗り直さない
        store["draft"] = {}
        write("the epilogue is over")

    def failed(app, before):
        def back():
            now = ui.screen_name(app)
            if before is not None and now != before:
                app.root.current = before
            write("the epilogue failed: screen {} -> {}".format(now, before))

        # ゲームの切り替えも次のフレームなので、先に頼まれたそちらの後に走る
        screen.schedule(back)
        screen.say(app, t(FAILED_TEXT))
        screen.refresh(app)

    # ------------------------------------------------------------ プロンプト
    pages = prompts.window(OWNER, ctx, (rules.EVALUATOR, rules.GENERATOR), write=write)

    @pages.edit
    def rewrite(p):
        info = store["active"]
        if info is None:
            return
        lang = p.lang if p.lang in rules.BOUGHT else i18n.FALLBACK_LANG
        said = t(rules.RETIRED, _lang=lang) + ("" if lang in ("ja", "zh-Hant") else " ")
        hits = (p.sub(rules.PREMISE[lang], "", role="system", count=1),
                p.sub(rules.BOUGHT[lang], lambda _m: said, role="system", count=1))
        if not all(hits):
            write("WARN {} ({}): premise {}, status {}".format(p.manager, p.lang, *hits))
        extra = rules.moment(t, lang, info)
        if extra:
            p.rule(extra, sep="\n\n")

    # ------------------------------------------------------------ 身分を買った後の画面の案内
    def guide(text, _app):
        return text + "\n" + t(GUIDE_TEXT) if rules.asks(text) else text

    choices.provide(ctx, screen, offer=offer, owner=OWNER)
    text_filters.on(OWNER, ctx, guide, write=write)
    if store["window"] is not None:
        screen.schedule(shown.close)        # 注入し直しの前の画面は、前の世代の関数を呼ぶ
    write("ready")
