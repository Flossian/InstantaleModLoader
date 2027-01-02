# -*- coding: utf-8 -*-
"""5章つづきのサイドストーリーを作って遊び、本編と一緒に読み返せるようにする。遊び方は DOC.md。

    画面左下の「サイドストーリー」 → 新しい物語（筋を裏で書かせる） → 表紙 → 始める
        → 章の街のギルドで掲示板を開く（依頼を作らせる） → 片付ける（分かったことと次の街） → … → 結末と旅の証

控えと決まり・プロンプトは `rules.py`、画面は `window.py`。

##### ゲームのどこに触るか

- 章の依頼は、338・339 と同じくゲームに作らせる（ローダの `quest_generation.on_board`）。筋の中身を頼みに足し、
  題と難易度は、できた後に依頼へ書く（渡した難易度はプロンプトにしか効かない。GAME.md §2.9.1）
- 章の結末は、依頼から帰ったときにゲームが書かせる要約の `summary_for_area`（街の記録になる短い文）を控える。
  問い合わせは増えない。`summary_for_party` は、同行者のこれまでの経歴が混ざるので使わない
- 旅の証は `generate_item_from_item_data` で作る。持ち主に仮の入れ物を渡し、選ぶまで持ち物に入れない
- 本編は読むだけ（`world.story_quests`・`world.story`）。結末は主人公の `story_achievements` に章の順で入っている
- 絵は、ゲームが描いた街と敵の絵を読む。新しくは描かない
"""
import copy
import os
import random
import types

from instantale_modloader import (board, choices, equipment, frames, hudicons, i18n, ids, items, jobs, llm, loads, panels,
                                  quest_bands, quest_claims, quest_ends, quest_generation, saves, state as loader_state, ui,
                                  value_limits)

from . import rules, window

t = i18n.translator(__file__)

OWNER = "359_side_stories"
LOG_BASENAME = "side_stories.log"
STATE_DIRNAME = "side_stories"
STORE_ATTR = "_instantale_side_stories"
ICON_KEY, ICON_ORDER = "side_stories", 7
ICON_FILES = ("icon_book.png", "icon_book_hover.png", "icon_book_click.png")
STORY_MANAGER, GIFT_MANAGER = "mod_side_story", "mod_side_story_gifts"
STORY_TIMEOUT, STORY_MAX_TOKENS = 150, 6000
GIFT_TIMEOUT, GIFT_MAX_TOKENS = 90, 2000
#: 帰還の要約を書かせる関数（GAME.md §2.12）。ストーリークエストでは別の関数が呼ばれる。
SUMMARIZER = "quest_summarizer"
#: 掲示板の依頼のボタンの spec と、その第1引数。
QUEST_CHOICE, TOWN_QUEST, STORY_QUEST = "QuestChoiceManager", "settlement_quest", "story_quest"
RARITY = "legendary"
#: 街の紹介をプロンプトに入れる字数。
TOWN_LIMIT = 260

_RNG = random.Random()

# ---------------------------------------------------------------- 画面の文
TITLE = i18n.mark("サイドストーリー")
MAIN_TAB = i18n.mark("本編")
NEW_TAB = i18n.mark("＋ 新しい物語")
CHAPTER_TAG = i18n.mark("{number}章　{town}")
CHAPTER_ONLY = i18n.mark("{number}章")
OPENING_TAG = i18n.mark("始まり")
ENDING_TAG = i18n.mark("結末")
HEAD_QUEST = i18n.mark("依頼")
HEAD_RESULT = i18n.mark("結末")
HEAD_FOUND = i18n.mark("分かったこと")
HEAD_RUMOR = i18n.mark("噂")
GUILD = i18n.mark("{town}の「{guild}」")
GUILD_FALLBACK = i18n.mark("{town}の冒険者ギルド")
GUILD_ELSEWHERE = i18n.mark("ほかの街の冒険者ギルド")
WILL_POST = i18n.mark("{guild}で掲示板を開くと、この章の依頼が貼り出される。")
POSTED = i18n.mark("{guild}の掲示板に、この章の依頼が貼り出されている。")
#: 掲示板で、メインストーリーと章の依頼に付ける種類の名前と、ゲームの選択肢の文言に足す印（2行目に出す）。
SUB_KIND = i18n.mark("サイドストーリー")
MAIN_MARK = i18n.mark("\n（メインストーリー）")
SUB_MARK = i18n.mark("\n（サイドストーリー）")
BOARD_TEXT = i18n.mark("「{title}」{number}章の依頼が貼り出されている。")
CHAPTER_TEXT = i18n.mark("「{title}」の{number}章を終えた。")
FOUND_TEXT = i18n.mark("分かったこと: {found}")
NEXT_TEXT = i18n.mark("次の章は、{guild}の掲示板から。")
END_TEXT = i18n.mark("「{title}」の物語が終わった。画面左下のMODのボタンの「サイドストーリー」で、結末を読み、旅の証を選べる。")
STARTED_TEXT = i18n.mark("「{title}」の物語が始まった。")
QUIT_TEXT = i18n.mark("「{title}」の物語をやめた。")
TAKEN_TEXT = i18n.mark("旅の証に「{name}」を受け取った。")
WHY_ACTIVE = i18n.mark("「{title}」を進めている間は、新しい物語を始められない。")
WHY_QUEST = i18n.mark("依頼の最中は、新しい物語を作れない。")
WHY_PLACE = i18n.mark("ここでは新しい物語を作れない。街に戻ると作れる。")
WHY_BUSY = i18n.mark("今は受け取れない。少し待ってから、もう一度押す。")
WHY_FULL = i18n.mark("所持品に空きが無い。空けてから、もう一度押す。")
WHY_FAILED = i18n.mark("受け取れなかった。もう一度押す。")

# ---------------------------------------------------------------- ゲームのプロンプトに入る文（リクエストの言語で引く）
BRIEF = i18n.mark(
    "\n\n【この依頼の中身（最優先で反映すること）】\n"
    "これは、{player}が追っている物語「{title}」の{number}章にあたる依頼である。\n"
    "起きていること: {situation}\n出向く場所: {place}\n最後に倒す相手: {foe}\n{more}"
    "- 依頼の中身は、上に書いたことだけとする。別件を新たに作らない\n"
    "- quest_title は必ず「{quest}」とする\n"
    "- area は上の出向く場所、boss は上の最後に倒す相手とする。相手の素性と、そこに居る理由も変えない\n"
    "- request_summary と client_statement は、この困りごとに遭っている街の人の言葉とする。依頼人は、物語の裏にあることを知らない")
BRIEF_BEFORE = i18n.mark("これまでに{player}が知ったこと: {found}\n")
BRIEF_LAST = i18n.mark("この物語の黒幕: {villain}。boss は黒幕本人とする\n")


def _store():
    return loader_state.process_store(STORE_ATTR, {
        "worlds": None, "worker": None, "view": None, "making": {}, "failed": {}, "told": None})


def towns_of(app):
    """街 `{id: Area}`。ほかの街とつながる土地だけ（依頼のダンジョンはつながりを持たない）。"""
    return {str(key): area for key, area in (ui.world_areas(app) or {}).items() if getattr(area, "connections", None)}


def without_guild(area):
    """施設ができているのに、ギルドの無い街か。まだ訪ねていない街は施設が無く、着くまで分からない。"""
    return any(ui.facilities_of(node) for node in ui.nodes_of(area)) and ui.guild_of(area)[1] is None


def picture_in(app, kind, names, filename):
    """世界の絵のうち、`names` の順で最初に見つかったもの。無ければ None。"""
    base = os.path.join(saves.worlds_dir(), loader_state.world_key(app), kind)
    for name in names:
        if not isinstance(name, str) or not name or name in (".", "..") or "/" in name or "\\" in name:
            continue
        path = os.path.join(base, name, filename)
        if os.path.isfile(path):
            return path
    return None


def place_picture(app, *names):
    """街・施設・ダンジョンの絵。土地は入口の絵。"""
    return picture_in(app, "backgrounds", [one for name in names if name for one in ("{} - 入口".format(name), name)],
                      "image.png")


def foe_picture(app, name):
    return picture_in(app, "monsters", (name,), "reduced_color_image.png")


def boss_of(quest):
    """依頼のボスの名前。"""
    boss = ui.quest_value(quest, "boss", None)
    data = boss.get("data") if isinstance(boss, dict) else getattr(boss, "data", None)
    name = data.get("name") if isinstance(data, dict) else getattr(data, "name", None) or getattr(boss, "name", None)
    return name if isinstance(name, str) else None


def dungeon_of(app, quest):
    area = ui.quest_value(quest, "area", None)
    name = area.get("name") if isinstance(area, dict) else getattr(area, "name", None)
    return name if isinstance(name, str) else None


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    store = _store()
    if store["worlds"] is None:
        store["worlds"] = loader_state.WorldStore(ctx, STATE_DIRNAME, default=rules.new_bucket,
                                                  normalize=rules.normalize, write=write)
    worlds = store["worlds"].rebind(ctx, write)
    screen = ui.Screen(ctx, write, tag="side stories")
    shown = panels.Toggle(store, "view", lambda text: ctx.log_exc("side stories: " + text))
    #: 貼り出している章の依頼 `{依頼の id: 難易度}` の写し（周回の鍵ごと）。窓口は錠を待たずに読む。
    posted = {}

    # ------------------------------------------------------------ 控え
    def save(key, bucket):
        worlds.save(key)
        note_posted(key, bucket)

    def note_posted(key, bucket):
        posted[key] = {one["quest"]: one.get("difficulty") for story in bucket["stories"]
                       if story["status"] == rules.ACTIVE
                       for one in story["chapters"] if one.get("quest") and one.get("done") is None}

    def quest_of(app, chapter):
        """章の依頼。無い・別の依頼に置き換わっていれば None（古いセーブでは、同じ id が別の依頼に振られる）。"""
        quest = ui.quest_of(app, str(chapter.get("quest")))
        return quest if quest is not None and ui.quest_value(quest, "quest_title", "") == chapter["quest_title"] else None

    def ledger(app):
        """`(周回の鍵, 控え)`。古いセーブを開いた後の巻き戻しと、依頼の行方の反映もここで済ませる。錠の中で呼ぶ。"""
        key = worlds.playthrough(app)
        bucket = worlds.load(key)
        day = ui.game_day(app)
        changed, ended = rules.rewind(bucket, day), None
        if choices.ready(app):                      # ロードの途中は依頼が揃っておらず、消えたのと見分けられない
            running = rules.active(bucket)
            changed = rules.settle(bucket, day, lambda one: ui.quest_status(quest_of(app, one))) or changed
            ended = running if running is not None and running["status"] == rules.DONE else None
        if changed:
            write("ledger: matched to day {}: {}".format(day, [
                (one["id"], one["status"], rules.current(one)) for one in bucket["stories"]]))
            worlds.hold(key)                        # 見ただけで元のセーブに戻せるように、書くのは次のゲームの保存のとき
            save(key, bucket)
            if ended is not None:                   # 帰る途中で画面を開いた。`quest_ended` より先に終わりを知った
                ask_gifts(app, key, ended)
        elif key not in posted:
            note_posted(key, bucket)
        return key, bucket

    def on_world(_call):
        """世界を作り直す前に、窓口に置いた難易度を下げる。残すと、開いた世界の同じ id の依頼に、前の世界の値が付く。"""
        posted.clear()

    def on_load(_call):
        """ロードのたびに読み直す。前のセーブに合わせて外した記録を、次に開いたセーブへ持ち越さない。"""
        with worlds.lock:
            worlds.forget()
            posted.clear()
        screen.schedule(shown.close)

    def match_gifts(app):
        """受け取った旅の証が開いたセーブにまだ無ければ、また選べるようにする。

        番号はファイルから読む。ゲームは読み込むときに、手元の番号を世界のファイルの番号まで進める（GAME.md §2.28）。
        """
        key = worlds.playthrough(app)
        bucket = worlds.load(key)
        if not any(story.get("taken_id") for story in bucket["stories"]):
            return
        index = (saves.read_save(loader_state.world_key(app)) or {}).get("index")
        if rules.untake(bucket, index.get("item") if isinstance(index, dict) else None):
            write("gifts: not in this save yet, offered again")
            worlds.hold(key)
            save(key, bucket)

    def on_settled(call):
        """ロードが済んだら控えを読んで窓口に置き、章の依頼の難易度を決めた値に戻す。

        街の難易度を上げ下げするMODはロードの途中で書き直すので、窓口に置くのが間に合わない。
        """
        with worlds.lock:
            match_gifts(call.app)
            key, _bucket = ledger(call.app)
        for quest_id, difficulty in posted.get(key, {}).items():
            if ui.quest_of(call.app, quest_id) is not None and difficulty is not None:
                ui.set_quest_value(call.app, quest_id, "difficulty", difficulty)

    def say_when_idle(app, lines, tag):
        changed = loader_state.other_save(app)
        screen.when_idle(app, lambda: [screen.say(app, line) for line in lines], cancel_if=changed,
                         proceed_on_timeout=True, tag="side stories " + tag)

    def redraw():
        """開いている画面を、いまの控えで描き直す。どのスレッドからでも呼べる。"""
        def draw():
            view = shown.current()
            if view is not None:
                view.refresh()
        screen.schedule(draw)

    def guild_words(app, chapter):
        area = (ui.world_areas(app) or {}).get(chapter.get("board") or chapter["area"])
        if without_guild(area):
            return t(GUILD_ELSEWHERE)
        town = ui.area_name(app, area, limit=None) if chapter.get("board") else chapter["town"]
        name = ui.facility_name(app, ui.guild_of(area)[1]) if area is not None and ui.guild_of(area)[1] else ""
        return t(GUILD, town=town, guild=name) if name else t(GUILD_FALLBACK, town=town)

    # ------------------------------------------------------------ 筋を書かせる
    def why_not(app, bucket):
        """新しい物語を作れない理由。作れるなら None。"""
        story = rules.active(bucket)
        if story is not None:
            return t(WHY_ACTIVE, title=story["title"])
        if ui.current_quest_id(app) is not None:
            return t(WHY_QUEST)
        return None if ui.area_id_of(ui.current_area(app)) in towns_of(app) else t(WHY_PLACE)

    def mark(key):
        """左下のボタンに印を付ける。画面を開いている間は、もう見えているので付けない。"""
        if store["view"] is None:
            hudicons.notify(ICON_KEY, playthrough=key)

    def lengths(table):
        return t.pick(table, _lang=llm.prompt_language())

    def create(app, kind, wish):
        """筋を裏で書かせる。画面の「物語を作る」と「作り直す」。"""
        wish = frames.short(wish or "", 200, collapse=True).strip()
        with worlds.lock:
            key, bucket = ledger(app)
            if why_not(app, bucket) or key in store["making"]:
                return
            old, bucket["draft"] = bucket["draft"], None
            used = bucket["themes"] + ([old["theme"]] if old and old.get("theme") else [])
            theme = "" if wish else rules.pick_theme(_RNG, kind, used)
            if old is not None:
                save(key, bucket)
        areas = towns_of(app)
        start = ui.area_id_of(ui.current_area(app))
        path = rules.route({one: [str(near) for near in area.connections] for one, area in areas.items()
                            if one == str(start) or not without_guild(area)}, start, _RNG)
        towns = [(one, ui.area_name(app, areas[one], limit=None)) for one in path]
        player = app.player
        hero = {"name": ui.player_name(app, fallback="主人公"), "profile": getattr(player, "profile", None) or "（不明）",
                "personality": getattr(player, "personality", None)}
        rows = [(name, frames.short(str((getattr(areas[one], "descriptions", None) or {}).get("overview") or ""),
                                    TOWN_LIMIT, collapse=True)) for one, name in towns]
        text = rules.story_prompt(_RNG, kind, theme, wish, lengths(rules.LENGTHS), llm.prompt_language(), hero,
                                  ui.world_overview(app) or "（不明）", rows)
        store["making"][key] = True
        store["failed"].pop(key, None)
        write("story: writing a {} story (theme {!r}, wish {!r}) through {}".format(
            kind, theme, wish, [name for _one, name in towns]))
        worker.enqueue({"what": "story", "app": app, "key": key, "kind": kind, "theme": theme, "wish": wish,
                        "towns": towns, "place": ui.facility_name(app, ui.current_facility(app), limit=None),
                        "messages": llm.add_language_rule([{"role": "system", "content": rules.SYSTEM},
                                                           {"role": "user", "content": text}]),
                        "changed": loader_state.other_save(app)})
        redraw()

    def story_structure():
        chapter = llm.create_structure(ctx, "ModSideStoryChapter", {name: (str, ...) for name in rules.CHAPTER},
                                       label="side stories")
        if chapter is None:
            return None
        fields = {name: (str, ...) for name in rules.HEAD}
        fields.update(("chapter{}".format(index + 1), (chapter, ...)) for index in range(rules.CHAPTERS))
        fields.update((name, (str, ...)) for name in rules.TAIL)
        return llm.create_structure(ctx, "ModSideStory", fields, label="side stories")

    def write_story(job):
        structure = story_structure()
        answer = llm.ask(ctx, STORY_MANAGER, job["messages"], timeout=STORY_TIMEOUT, structure=structure,
                         max_tokens=STORY_MAX_TOKENS, label="side stories", write=write) if structure else None
        reason = job["changed"]()
        if reason:
            write("story: dropped ({})".format(reason))
            return
        story = rules.read_story(answer, job["towns"], lengths(rules.LENGTHS))
        if story is None:
            write("WARN story: no usable answer")
            store["failed"][job["key"]] = True
            return
        story.update(kind=job["kind"], theme=job["theme"], wish=job["wish"], place=job["place"])
        with worlds.lock:
            bucket = worlds.load(job["key"])
            bucket["draft"] = story
            save(job["key"], bucket)
        write("story: {!r}: key {!r} / question {!r} / answer {!r} / villain {!r} / aim {!r}".format(
            *[story[name] for name in ("title",) + rules.HEAD[:5]]))
        for index, one in enumerate(story["chapters"]):
            write("  {} {}: {!r} {!r} at {!r} against {!r} -> {!r}".format(
                index + 1, one["town"], one["quest_title"], one["situation"], one["place"], one["foe"], one["found"]))
        write("  ending {!r}".format(story["ending"]))
        mark(job["key"])

    # ------------------------------------------------------------ 旅の証
    def ask_gifts(app, key, story):
        """旅の証の3品を裏で作らせる。もうあれば何もしない。"""
        if story.get("gifts") or (key, story["id"]) in store["making"]:
            return
        found = None
        for _region, item in equipment.worn(app, app.player):
            detail = items.attr_get(getattr(item, "attributes", None) or {}, "item_detail")
            found = found or (rules.weapon_sub(detail) if getattr(item, "item_type", None) == "weapon" else None)
        weapon, armor = found or "medium", _RNG.choice(sorted(rules.ARMORS))
        medium = lengths(rules.GIFT_LENGTHS)
        text = rules.GIFT_ASK.format(tale=rules.tale_of(story), weapon=rules.WEAPONS[weapon], armor=rules.ARMORS[armor],
                                     s=medium[0], m=medium[1])
        store["making"][(key, story["id"])] = True
        store["failed"].pop((key, story["id"]), None)
        worker.enqueue({"what": "gifts", "app": app, "key": key, "story": story["id"],
                        "subs": {"weapon": ("weapon", weapon), "armor": ("wearable", armor),
                                 "accessory": ("wearable", "accessory")},
                        "value": min(value_limits.value_max(), story["chapters"][-1].get("difficulty") or 1),
                        "messages": llm.add_language_rule([{"role": "system", "content": rules.GIFT_SYSTEM},
                                                           {"role": "user", "content": text}]),
                        "changed": loader_state.other_save(app)})

    def make_item(app, kind, sub, value, row):
        """品を1つ作り、セーブと同じ形の辞書で返す。持ち物には入れない。作れなければ None。"""
        holder = types.SimpleNamespace(name="", inventory={})
        call = (row["name"], row["description"], kind, sub, int(value), row["look"], RARITY, holder)
        try:
            made = items.made_item("generate_item_from_item_data", app.generate_item_from_item_data(*call), call, {})
        except Exception:
            ctx.log_exc("side stories: cannot make {!r}".format(row["name"]))
            return None
        data = items.to_dict(made) if made is not None else None
        if data:
            # 高いレア度の品の名前を付け直すMODがあっても、物語に合わせた名前と説明を残す
            data.update(name=row["name"], description=row["description"])
        return data

    def write_gifts(job):
        row = llm.create_structure(ctx, "ModSideStoryGift", {name: (str, ...) for name in rules.GIFT_FIELDS},
                                   label="side stories")
        structure = row and llm.create_structure(ctx, "ModSideStoryGifts", {kind: (row, ...) for kind in rules.GIFTS},
                                                 label="side stories")
        answer = llm.ask(ctx, GIFT_MANAGER, job["messages"], timeout=GIFT_TIMEOUT, structure=structure,
                         max_tokens=GIFT_MAX_TOKENS, label="side stories", write=write) if structure else None
        found = rules.read_gifts(answer, lengths(rules.GIFT_LENGTHS))
        made = [make_item(job["app"], *job["subs"][kind], job["value"], found[kind])
                for kind in rules.GIFTS] if found and not job["changed"]() else []
        reason = job["changed"]()
        if reason:
            write("gifts: dropped ({})".format(reason))
            return
        if len(made) != len(rules.GIFTS) or not all(made):
            write("WARN gifts: no usable answer for story {}".format(job["story"]))
            store["failed"][(job["key"], job["story"])] = True
            return
        with worlds.lock:
            key, bucket = ledger(job["app"])
            story = rules.find(bucket, job["story"])
            if key != job["key"] or story is None or story["status"] != rules.DONE or story.get("gifts"):
                return
            story["gifts"] = made
            save(key, bucket)
        write("gifts: story {}: {}".format(job["story"], [(one.get("name"), one.get("attributes")) for one in made]))
        mark(job["key"])

    def work(job):
        """裏の仕事1件。終われば（しくじっても）画面を描き直す。"""
        try:
            (write_story if job["what"] == "story" else write_gifts)(job)
        finally:
            store["making"].pop(job["key"] if job["what"] == "story" else (job["key"], job["story"]), None)
            redraw()

    worker = store["worker"] = jobs.rebind(
        store["worker"] or jobs.Worker(ctx, work, name="side_stories", label="side stories", write=write),
        ctx, work, write)

    # ------------------------------------------------------------ 章の依頼
    def plan(app):
        """掲示板を開いた（ローダの `quest_generation.on_board`）。いまの章の街で、依頼がまだ無ければ作らせる。

        章の街にギルドが無いと分かったら、どの街の掲示板でも作らせる。
        """
        here = str(ui.area_id_of(ui.current_area(app)))
        with worlds.lock:
            _key, bucket = ledger(app)
            sweep(app, bucket)
            story = rules.active(bucket)
            index = rules.current(story) if story is not None else None
            if index is None or story["chapters"][index].get("quest"):
                return None
            home = story["chapters"][index]["area"]
            if home != here and not without_guild((ui.world_areas(app) or {}).get(home)):
                return None
            story = copy.deepcopy(story)
        return lambda: post(app, story, index, here if home != here else None)

    def sweep(app, bucket):
        """やめた物語の依頼を片付ける。やめた時には消さない（掲示板を開いたままだと、消えた依頼を受けられてしまう）。"""
        for story in bucket["stories"]:
            for chapter in story["chapters"] if story["status"] == rules.QUIT else ():
                if ui.quest_status(quest_of(app, chapter)) == ui.QUEST_COMPLETED:
                    continue
                if quest_of(app, chapter) is not None and ui.remove_quest(app, chapter["quest"]):
                    write("sweep: removed quest {} of {!r}".format(chapter["quest"], story["title"]))

    def post(app, story, index, elsewhere):
        """章の依頼を1つ作らせて貼り出す。出した知らせの1行。作れなければ None。

        `elsewhere` は、章の街でない街の掲示板に貼り出すときの、その街の id。
        """
        chapter, code = story["chapters"][index], llm.prompt_language()
        player = ui.player_name(app, fallback="主人公")
        more = t(BRIEF_BEFORE, _lang=code, player=player, found=story["chapters"][index - 1]["found"]) if index else ""
        if index == rules.CHAPTERS - 1:
            more += t(BRIEF_LAST, _lang=code, villain=story["villain"])
        brief = t(BRIEF, _lang=code, player=player, title=story["title"], number=index + 1, more=more,
                  situation=chapter["situation"], place=chapter["place"], foe=chapter["foe"], quest=chapter["quest_title"])
        level = getattr(app.player, "experience_level", None)
        difficulty = rules.difficulty(level if frames.is_number(level) else 1, index, value_limits.value_max())
        quest_id = quest_generation.make(app, OWNER, ctx, brief=brief, difficulty=difficulty, tag="chapter", write=write)
        if quest_id is None:
            write("chapter: no quest was made for chapter {} of {!r}".format(index + 1, story["title"]))
            return None
        for name, value in (("quest_title", chapter["quest_title"]), ("difficulty", difficulty)):
            ui.set_quest_value(app, quest_id, name, value, on_error=lambda msg: write("WARN chapter: " + msg))
        quest = ui.quest_of(app, quest_id)
        with worlds.lock:
            key, bucket = ledger(app)
            kept = rules.find(bucket, story["id"])
            if kept is None or kept["status"] != rules.ACTIVE or rules.current(kept) != index:
                ui.remove_quest(app, quest_id)      # 作っている間に物語が無くなった
                return None
            kept["chapters"][index].update(
                quest=str(quest_id), made=ui.game_day(app), difficulty=difficulty,
                request=frames.short(str(ui.quest_value(quest, "request_summary", "") or ""), None, collapse=True))
            if elsewhere is not None:
                kept["chapters"][index]["board"] = elsewhere
            save(key, bucket)
        write("chapter: {} of {!r} is quest {} (difficulty {}, boss {!r}, at {!r})".format(
            index + 1, story["title"], quest_id, difficulty, boss_of(quest), dungeon_of(app, quest)))
        redraw()
        return t(BOARD_TEXT, title=story["title"], number=index + 1)

    quest_generation.on_board(OWNER, ctx, plan, write=write)
    quest_claims.declare_reserved(OWNER, ctx, lambda app: list(posted.get(worlds.playthrough(app)) or ()))
    quest_bands.declare_fixed(OWNER, ctx, lambda app: dict(posted.get(worlds.playthrough(app)) or {}))

    # ------------------------------------------------------------ 掲示板での見分け
    def kind_note(app, quest_id):
        """掲示板の画面（356）に渡す、章の依頼の種類の名前。"""
        return {"kind": t(SUB_KIND)} if quest_id in (posted.get(worlds.playthrough(app)) or ()) else None

    def offer(app, view):
        """ゲームの一覧で、メインストーリーと章の依頼のボタンに印を足した写しを出す（338 の「（街の出来事）」と同じ形）。"""
        ours, out = posted.get(worlds.playthrough(app)) or (), []
        for entry in view.buttons:
            args = ui.spec_args(entry) if ui.spec_cls_name(entry) == QUEST_CHOICE else None
            if not isinstance(args, (list, tuple)) or len(args) < 2:
                continue
            # ストーリークエストは街の依頼と id が重なる（GAME.md §2.9）
            mark_of = MAIN_MARK if args[0] == STORY_QUEST else SUB_MARK if args[0] == TOWN_QUEST and str(args[1]) in ours else None
            text = entry.get("text") or ""
            if mark_of and not text.endswith((mark_of, t(mark_of))):
                out.append(choices.Choice(text + t(mark_of), base=entry, replace=True))
        return out or None

    board.declare_notes(OWNER, ctx, kind_note)
    choices.provide(ctx, screen, offer=offer, owner=OWNER)

    # ------------------------------------------------------------ 結末を控える
    def keep_summary(orig, *args, **kwargs):
        """帰還の要約から、章の結末にする文を控える。返すものは変えない。"""
        result = orig(*args, **kwargs)
        try:
            found = llm.as_dict(result)
            text = found.get("summary_for_area") if isinstance(found, dict) else None
            quest = frames.arg(args, kwargs, "quest_data", 0)
            if isinstance(text, str) and text.strip():
                store["told"] = {"title": ui.quest_value(quest, "quest_title", None), "text": text.strip()}
        except Exception:
            ctx.log_exc("side stories: cannot keep the summary")
        return result

    llm.wrap_prompt(ctx, "scripts.llm.llm_manager:" + SUMMARIZER, required=False)(keep_summary)

    def quest_ended(call):
        """依頼から帰った。章の依頼なら章を終える。"""
        app, quest = call.app, call.quest
        told, store["told"] = store["told"], None
        title = ui.quest_value(quest, "quest_title", None)
        result = told["text"] if told and told["title"] in (title, None) else None
        if app is None or not title:
            return
        with worlds.lock:
            key = worlds.playthrough(app)
            bucket = worlds.load(key)
            # いまの章とは限らない。要約を待つ間に画面を開くと、`settle` が先に章を終えている
            story, index = rules.chapter_of(bucket, call.quest_id, title)
            if story is None or ui.quest_status(quest_of(app, story["chapters"][index])) != ui.QUEST_COMPLETED:
                return
            rules.finish(story, index, ui.game_day(app), result, boss_of(quest), dungeon_of(app, quest))
            save(key, bucket)
            story = copy.deepcopy(story)
            chapter = story["chapters"][index]
        write("chapter: {} of {!r} is done (ending kept: {})".format(index + 1, story["title"], bool(result)))
        lines = [t(CHAPTER_TEXT, title=story["title"], number=index + 1), t(FOUND_TEXT, found=chapter["found"])]
        if story["status"] == rules.DONE:
            lines.append(t(END_TEXT, title=story["title"]))
            ask_gifts(app, key, story)
        else:
            lines.append(t(NEXT_TEXT, guild=guild_words(app, story["chapters"][index + 1])))
        mark(key)
        say_when_idle(app, lines, "chapter")

    quest_ends.on(OWNER, ctx, after=quest_ended, write=write)

    # 読み込みの後の処理は旅の証も作らせるので、上の部品がそろってから登録する
    loads.on(OWNER, ctx, (loads.WORLD,), before=on_world, write=write)
    loads.on(OWNER, ctx, (loads.LOAD, loads.NEW_GAME), after=on_load, write=write)
    loads.on_settled(OWNER, ctx, on_settled, write=write, catch_up=True)

    # ------------------------------------------------------------ 画面のボタン
    def begin(app):
        with worlds.lock:
            key, bucket = ledger(app)
            story = rules.start(bucket, ui.game_day(app)) if ui.game_day(app) is not None else None
            if story is not None:
                save(key, bucket)
        if story is None:
            return None
        write("story: started {} {!r}".format(story["id"], story["title"]))
        say_when_idle(app, [t(STARTED_TEXT, title=story["title"]),
                            t(WILL_POST, guild=guild_words(app, story["chapters"][0]))], "start")
        return story["id"]

    def discard(app):
        with worlds.lock:
            key, bucket = ledger(app)
            bucket["draft"] = None
            save(key, bucket)

    def leave(app, story_id):
        """物語をやめる。貼り出されている依頼は、次に掲示板を開くときに片付ける（`sweep`）。"""
        with worlds.lock:
            key, bucket = ledger(app)
            story = rules.find(bucket, story_id)
            index = rules.current(story) if story is not None and story["status"] == rules.ACTIVE else None
            if index is None or not may_leave(app, story):
                return
            worlds.hold(key)                        # 保存せずに開き直せば、やめる前に戻る
            story["status"], story["ended"] = rules.QUIT, ui.game_day(app)
            save(key, bucket)
        write("story: quit {} {!r} at chapter {}".format(story["id"], story["title"], index + 1))
        say_when_idle(app, [t(QUIT_TEXT, title=story["title"])], "quit")

    def may_leave(app, story):
        """章の依頼の最中はやめられない。"""
        index = rules.current(story)
        running = ui.current_quest_id(app)
        return running is None or index is None or str(running) != story["chapters"][index].get("quest")

    def take(app, story_id, index):
        """旅の証を受け取る。受け取れなければ理由の文。"""
        if ui.busy_signals(app):
            return t(WHY_BUSY)
        with worlds.lock:
            key, bucket = ledger(app)
            story = rules.find(bucket, story_id)
            if story is None or not story.get("gifts") or story.get("taken") is not None:
                return None
            data = copy.deepcopy(story["gifts"][index])
            player = app.player
            inventory = items.inventory_of(player) or {}
            worn = [item for _region, item in equipment.gear(app, player) or ()]
            size = (int(data.get("width_slots") or 1), int(data.get("height_slots") or 1))
            spot = rules.free_spot([(getattr(item, "grid_pos", None), (int(getattr(item, "width_slots", 1) or 1),
                                                                      int(getattr(item, "height_slots", 1) or 1)))
                                    for item in list(inventory.values()) if not any(item is one for one in worn)], size)
            if spot is None:
                return t(WHY_FULL)
            data["grid_pos"] = list(spot)
            item_id = ids.claim(app, "item", write=write)
            if not items.rebuild(app, player, {item_id: data}, write=write):
                return t(WHY_FAILED)
            worlds.hold(key)                        # 品の入ったセーブと一緒に書く
            story["taken"], story["taken_day"], story["taken_id"] = index, ui.game_day(app), item_id
            save(key, bucket)
        write("gifts: took {!r} as {} for story {}".format(data.get("name"), item_id, story_id))
        screen.say(app, t(TAKEN_TEXT, name=data.get("name")))
        return None

    def again(app, story_id):
        with worlds.lock:
            key, bucket = ledger(app)
            story = rules.find(bucket, story_id)
            if story is not None and story["status"] == rules.DONE and not story.get("gifts"):
                ask_gifts(app, key, story)

    # ------------------------------------------------------------ 画面の中身
    def quest_scene(app, index, town, title, rows, foe=None, current=False):
        return {"tag": t(CHAPTER_TAG, number=index + 1, town=town), "title": title, "rows": [r for r in rows if r[1]],
                "picture": place_picture(app, town), "short": t(CHAPTER_ONLY, number=index + 1), "town": town,
                "chapter": True, "foe": foe,
                "foe_picture": foe_picture(app, foe) if foe else None, "state": "now" if current else "done"}

    def dark(index=None):
        return {"state": "dark", "chapter": index is not None,
                "short": t(CHAPTER_ONLY, number=index + 1) if index is not None else t(ENDING_TAG)}

    def story_page(app, key, story):
        first = story["chapters"][0]
        now = rules.current(story)
        scenes = [{"tag": t(OPENING_TAG), "short": t(OPENING_TAG), "title": story["title"], "state": "done",
                   "rows": [("", story["opening"], "text")], "picture": place_picture(app, story.get("place"), first["town"]),
                   "quit": story["status"] == rules.ACTIVE and may_leave(app, story)}]
        for index, one in enumerate(story["chapters"]):
            if now is not None and index > now:
                scenes.append(dark(index))
                continue
            rows = [(t(HEAD_QUEST), one.get("request") or one["situation"], "dim" if index != now else "text")]
            if index == now:
                rows.append(("", t(POSTED if one.get("quest") else WILL_POST, guild=guild_words(app, one)), "gold"))
            else:
                rows += [(t(HEAD_RESULT), one.get("result"), "text"), (t(HEAD_FOUND), one["found"], "text")]
            scenes.append(quest_scene(app, index, one["town"], one["quest_title"], rows, one.get("boss"), index == now))
        if now is None:
            last = story["chapters"][-1]
            gifts = [{"name": one.get("name"), "description": one.get("description"), "image": one.get("image_src"),
                      "kind": one.get("item_type"), "detail": (one.get("attributes") or {}).get("item_detail"),
                      "color": ui.rarity_text_color(one.get("rarity")), "power": power_of(one)}
                     for one in story.get("gifts") or ()]
            scenes.append({"tag": t(ENDING_TAG), "short": t(ENDING_TAG), "title": story["title"], "state": "done",
                           "rows": [("", story["ending"], "text")], "gifts": gifts, "taken": story.get("taken"),
                           "making": (key, story["id"]) in store["making"],
                           "picture": place_picture(app, last.get("dungeon"), last["town"])})
        else:
            scenes.append(dark())
        return {"kind": "story", "id": story["id"], "scenes": scenes, "at": now + 1 if now is not None else len(scenes) - 1}

    def power_of(data):
        for name in ("攻撃力", "防御力"):
            value = items.attr_get(data.get("attributes") or {}, name)
            if frames.is_number(value):
                return "{} {}".format(i18n.game(name), int(value))
        return ""

    def main_page(app):
        """本編。達成した章といまの章だけを見せる。"""
        quests = sorted((getattr(app.world, "story_quests", None) or {}).items(), key=lambda row: ui.id_sort_key(row[0]))
        story = getattr(app.world, "story", None) or {}
        results = getattr(app.player, "story_achievements", None) or []
        areas = ui.world_areas(app) or {}
        now = next((i for i, (_k, quest) in enumerate(quests) if ui.quest_status(quest) != ui.QUEST_COMPLETED), None)
        towns = [ui.area_name(app, areas.get(str(ui.quest_value(quest, "neighboring_settlement_id", ""))), limit=None)
                 for _k, quest in quests]
        scenes = [{"tag": t(OPENING_TAG), "short": t(OPENING_TAG), "title": loader_state.world_key(app), "state": "done",
                   "rows": [("", story.get("world_situation") or "", "text")],
                   "picture": place_picture(app, *[ui.area_name(app, one, limit=None) for one in towns_of(app).values()])}]
        for index, (_id, quest) in enumerate(quests):
            if now is not None and index > now:
                scenes.append(dark(index))
                continue
            rows = [(t(HEAD_QUEST), ui.quest_value(quest, "request_summary", ""), "dim" if index != now else "text")]
            if index == now:
                rows += [(t(HEAD_RUMOR), story.get("current_rumor"), "text"),
                         ("", t(POSTED, guild=guild_words(app, {"area": str(ui.quest_value(
                             quest, "neighboring_settlement_id", "")), "town": towns[index]})), "gold")]
            else:
                rows.append((t(HEAD_RESULT), results[index] if index < len(results) else None, "text"))
            scenes.append(quest_scene(app, index, towns[index], ui.quest_value(quest, "quest_title", ""), rows,
                                      boss_of(quest) if index != now else None, index == now))
        return {"kind": "story", "id": "main", "scenes": scenes, "at": now + 1 if now is not None else len(scenes) - 1}

    def model_of(app, tab):
        with worlds.lock:
            key, bucket = ledger(app)
            bucket = copy.deepcopy(bucket)
        stories = [one for one in reversed(bucket["stories"]) if one["status"] != rules.QUIT]
        has_main = bool(getattr(app.world, "story_quests", None))
        tabs = ([("main", t(MAIN_TAB))] if has_main else []) + [(one["id"], one["title"]) for one in stories] \
            + [("new", t(NEW_TAB))]
        making = key in store["making"]
        if tab not in [one[0] for one in tabs]:
            waiting = next((one["id"] for one in stories if one["status"] == rules.ACTIVE
                            or (one["status"] == rules.DONE and one.get("taken") is None)), None)
            tab = "new" if making or bucket["draft"] else waiting or tabs[0][0]
        if tab == "main":
            page = main_page(app)
        elif tab == "new":
            names = [ui.area_name(app, area, limit=None) for area in towns_of(app).values()]
            here = ui.area_name(app, ui.current_area(app), limit=None)
            draft = bucket["draft"]
            page = {"kind": "new", "why": why_not(app, bucket), "making": making, "failed": bool(store["failed"].get(key)),
                    "pictures": {rules.SELF: place_picture(app, here, *names),
                                 rules.WORLD: place_picture(app, *[one for one in reversed(names) if one != here])}}
            if draft is not None and not making and page["why"] is None:
                page.update(kind="cover", story={name: draft[name] for name in ("title", "opening", "kind", "wish")},
                            town=draft["chapters"][0]["town"], picture=place_picture(app, draft["chapters"][0]["town"]))
        else:
            page = story_page(app, key, next(one for one in stories if one["id"] == tab))
        return {"tabs": tabs, "tab": tab, "page": page}

    def opener(app, on_dismiss):
        def guarded(fn):
            return lambda *args: screen.guarded(lambda: fn(app, *args))
        return window.StoryWindow(app, lambda tab: model_of(app, tab), {
            "create": guarded(create), "begin": lambda: begin(app), "discard": guarded(discard),
            "leave": guarded(leave), "take": lambda *args: take(app, *args), "again": guarded(again)},
            on_dismiss=on_dismiss)

    mod_dir = getattr(ctx, "mod_dir", None) or os.path.dirname(os.path.abspath(__file__))
    hudicons.add(ctx, ICON_KEY, shown.on_press(opener), order=ICON_ORDER, label=lambda: t(TITLE),
                 images=tuple(os.path.join(mod_dir, name) for name in ICON_FILES), write=write)
    if store["view"] is not None:
        screen.schedule(shown.close)                # 注入し直しの前の画面は、前の世代の関数を呼ぶ
    ctx.log("side stories: state {}".format(worlds.dir_path()))
