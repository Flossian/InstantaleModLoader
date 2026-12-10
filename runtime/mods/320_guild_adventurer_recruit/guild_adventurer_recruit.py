# -*- coding: utf-8 -*-
"""ギルドの「冒険者達と話す」で冒険者が減っていたら、補充のボタンを出す。

素のゲームは冒険者をエリアの初回生成で3人作るきりで、補充しない
（GAME.md §2.23。実測でも自然な補充は観測されていない）。
雇う・死ぬで減った町のギルドは、以後ずっと閑散としたまま。
このMODは一覧に「冒険者を募集する」を足し、
押されたら新しい冒険者をLLMで書いてギルドに入れる。

##### 画面の見分け（一覧の種類の印）

冒険者一覧には固有の目印が無い。
並ぶのは `ConversationStartManager` × 人数 + `JustSetButtonToNormalPhase`
（やめる）だけで、これは「会話する」（`DisplayTalkChoice`）の一覧と同じ形
（VERIFICATION.md §3.39）。
spec だけでは区別できないので、どちらの一覧かはローダの窓口 `choices` の印で見る
（`view.listing` / `choices.listing()`。TECH.md §3.3.14）。
印と形（「やめる」が在る）の両方が揃ったときだけ一覧とみなす（GAME.md §2.5 の
「既知以外を既定側に倒さない」）。

##### 数えるのは画面に並んだ人数

`Area.adventurer_npcs` は刈り込まれない（死亡もパーティ加入中も
入ったまま。実測）。素の `len()` は「いま会話できる人数」ではないので、
死亡とパーティを自分で引き直す代わりに、
**ゲーム自身が並べたボタンの数**を数える。
表示の判断はプレイヤーが見ているものと必ず一致する。

##### 生成と登録

中身（名前・人物像）は `llm.ask` の構造化出力で書く。
強さは土地の水準に合わせる: その土地の冒険者の
`config['difficulty_level']`（死んでいても記録は残っているので拾える）と、
土地の依頼の難易度（`318_` が育てた値もここに現れる）の最大値。
ゲーム自身も人物の難易度を 76 で切る（`clamp_npc_difficulty_value`、
VERIFICATION_LOG.md §2.2）ので、プロンプトの目盛り 0〜76 と揃えて上で刈る。

世界への入れ方はローダの `npcs.make_npc`（素データ・組み立て・施設への
配置まで。`902_` が実測で確立した手順）。
`level_of_detail` は 1 にして、HP・スキルは最初の会話の直前に
ゲーム自身の `ensure_npc_detail_generated` に埋めさせる。
そのうえで `Area.adventurer_npcs`（実行時とセーブ側の両方）へ id を足す。
一覧がどちらの名簿から組まれるかは未確定なので、両方に書いて
ログに残す（確認手順は VERIFICATION.md §3.39）。

##### 押された後の流れ

`process_choice` に自前のフェーズを載せ、`execute`（ゲームの
ワーカースレッド）の中でLLMを同期で待ちきる。
別スレッドへ投げないのは `301_` と同じ理由 ― 即座に戻ると
ゲームは行動が終わったと判断し、生成中にプレイヤーが動けてしまう。
終わったら一覧をゲーム自身の `DisplayAdventurerTalkChoice` で開き直す。
新しい冒険者もゲームが正しい spec で並べてくれる。

##### 改名された名前を控える

`120_` は既存の人物と重なる名前を生成の直前に改名する。
LLM は同じ頼み文に同じ名前を返しやすく、実機では同じ名前が
5回続けて返り、5回とも改名された（重なった相手は別の土地の人物で、
頼み文の既存名には載っていなかった）。
改名された人物は改名後の名前で既存名に並ぶので、
LLM の答えそのものは一度も避ける対象として示されない。
そこで改名前の名前を `state/adventurer_recruit/<周回>.json` に
REJECTED_MAX 件まで控え、頼み文の「使えない名前」に並べる。
周回の鍵にするのは、重なる相手がセーブの人物だから
（同じ世界で作り直せば人物も初めからになる）。

作った冒険者はゲーム自身の `npcs` 項目としてセーブに残る。
MODを外しても消えない（DOC.md に明記）。
増えすぎない根拠はボタンの出る条件そのもの ―
一覧が RECRUIT_MIN 人以下のときしか募集できない。
"""

import sys

from instantale_modloader import choices, frames, i18n, llm, modnpc, npcs, state as state_api, ui
from instantale_modloader.npcs import make_npc

t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること。
#      `tools/check_mods.py` が AST で突き合わせる）------------------------
RECRUIT_MIN = 1     # 一覧がこの人数以下なら募集ボタンを出す
RECRUIT_COUNT = 1   # 1回の募集で作る人数（1人ごとにLLM生成1回）

# ---- 設定にしない定数 ----------------------------------------------------
NONE_CAME = i18n.mark("募集をかけたが、応じる者は現れなかった。")
CAME_TO_GUILD = i18n.mark("{names}がギルドにやって来た。")
NAME_QUOTED = i18n.mark("「{name}」")
NAME_SEP = i18n.mark("、")
RECRUIT_LABEL = i18n.mark("冒険者を募集する")
LIST_TEXT = "冒険者達と話す"        # 開き直しの choice_text。判定には使わない。渡すときはゲームの訳で引く
MARK = "mod_recruit_action"         # 版4までの募集ボタンの印。前の版の印のボタンを落とすためだけに残す
MANAGER_NAME = "mod_adventurer_recruit"   # LLM記録の分かれ目（output_data/）
RECRUIT_TIMEOUT = 90.0              # LLM 1問の待ち。無期限にしない（GAME.md §2.12）
RECRUIT_MAX_TOKENS = 800
DIFFICULTY_FALLBACK = 4             # 土地の水準が読めないときの難易度（902_ と同じ）
DIFFICULTY_MAX = 76                 # ゲームが人物の難易度を切る上限（clamp_npc_difficulty_value。VERIFICATION_LOG.md §2.2）
TAKEN_NAMES_MAX = 15                # プロンプトに並べる既存名の上限
REJECTED_MAX = 10                   # 控える改名前の名前の上限（古いものから落とす）
STATE_DIRNAME = "adventurer_recruit"
#: 控えを世代をまたいで1つだけ持つ（`state.WorldStore` は apply() の外に置く約束）。
STATE_STORE_ATTR = "_instantale_adventurer_recruit_store"

#: 実セーブに出てくる `category` の語彙（立ち絵の生成に使われる英語の句）。
#: これ以外を返されたら先頭の候補へ倒す。
CATEGORIES = npcs.LOOK_CATEGORIES   # 立ち絵の見た目の種類（ローダの npcs が持つ）

#: 冒険者を1人考えさせるプロンプト。`{language}` は名前・経歴などを書かせる言語の名前（`llm.language_name()`）、
#: `{name_example}` は呼び名の例（`NAME_EXAMPLE`）。プロンプトは日本語のまま、出力の言語だけを替える（TECH.md §5.3）。
PROMPT_TEMPLATE = (
    "あなたはRPGの世界に新しく登場する冒険者NPCを1人考える係です。\n"
    "舞台となる土地: {area}\n"
    "土地の様子: {notes}\n"
    "この土地の冒険者の強さの目安: 難易度{difficulty}（0〜76。大きいほど強い）\n"
    "既にいる人物（名前をかぶらせない）: {taken}\n"
    "使えない名前（既にいる人物と重なる）: {rejected}\n"
    "\n"
    "次の項目を考えてください。\n"
    "- name: {language}。通り名と名前を合わせた短い呼び名（例の形式:{name_example}）\n"
    "- profile: {language}。経歴と今ギルドに居る理由。2〜3文\n"
    "- personality: {language}。性格。1〜2文\n"
    "- speech_style: {language}。口調の特徴。1文\n"
    "- look_description: {language}。見た目。1〜2文\n"
    "- category: 英語。次のどれか1つ: {categories}\n"
    "- look: 英語。外見を表す短い句を5つ、カンマ区切り。"
    "1つ目は category と同じ語にする（例: young man, scarred face, "
    "heavy armor, huge axe, battle-worn）\n"
)
#: 呼び名の例。ほかの言語の例は `lang/<言語>.json`（表に無い言語は英語。TECH.md §5.17）。
#: 前の版は言語ごとの表をコードに持ち、表に無い言語では日本語の例を使っていた。
NAME_EXAMPLE = i18n.mark("「鉄拳のグレン」")
#: 日本語の世界のプロンプト（前の版の `PROMPT` と同じ字。`{area}` などは埋める前）。
PROMPT = PROMPT_TEMPLATE.replace("{language}", "日本語").replace("{name_example}", NAME_EXAMPLE)

#: 答えの欄を切る字数（言語コード → 欄 → 字数）。日本語の値は前の版の値。
#: 英語の値は、同じ文の数の英語が日本語のおよそ2〜3倍の字数になる見積もりで置いた（名前は英語の通り名つきで収まる長さ）。
#: 表に無い言語は英語の値を使う（日本語より短い字数で切らないため）。
TEXT_LIMITS = {
    "ja": {"name": 24, "profile": 400, "personality": 400, "speech_style": 120, "look_description": 400},
    "en": {"name": 40, "profile": 900, "personality": 500, "speech_style": 240, "look_description": 600},
}


def text_limit(field, lang=None):
    """答えの欄 `field` を切る字数。`lang` を省けば今のプロンプトの言語。表に無い言語は英語の値（`t.pick`）。"""
    return t.pick(TEXT_LIMITS, _lang=lang or llm.prompt_language())[field]


def build_message(area, notes, difficulty, taken, rejected, lang=None):
    """`llm.ask` に渡す messages。日本語の世界では前の版と同じ1件の user。ほかの言語は出力の言語の指示を1行足す。

    `lang` は名前・経歴などを書かせる言語（省けば `llm.output_language()`）。呼び名の例もその言語で引く。
    """
    lang = lang or llm.output_language()
    prompt = PROMPT_TEMPLATE.format(
        area=area, notes=notes, difficulty=difficulty, taken=taken, rejected=rejected,
        categories=" / ".join(CATEGORIES), language=llm.language_name(lang),
        name_example=t(NAME_EXAMPLE, _lang=lang))
    return llm.add_language_rule([{"role": "user", "content": prompt}], lang)


def apply(ctx):
    write = ctx.logger("adventurer_recruit.log")
    state = {"recruiting": False, "offered": None}
    screen = ui.Screen(ctx, write, tag="adventurer recruit", mark=MARK)
    store = getattr(sys, STATE_STORE_ATTR, None)
    if not isinstance(store, dict):
        store = {"worlds": state_api.WorldStore(ctx, STATE_DIRNAME)}
        setattr(sys, STATE_STORE_ATTR, store)
    worlds = store["worlds"].rebind(ctx, write)

    # ================================================== 冒険者一覧の見分け
    # どちらの一覧が出ているかはローダの窓口 `choices` が見分ける（`view.listing` / `choices.listing()`）。
    # 包みは全 MOD の適用の後に boot が立てるが、ここで呼んでも同じ世代では1回だけ。
    choices.install_listing(ctx)

    def offer(app, view):
        """冒険者の一覧なら、人数が閾値以下のとき「やめる」の手前に募集ボタンを出す（窓口 `choices` の `offer`）。"""
        if view.listing != choices.LISTING_ADVENTURER:
            return None
        buttons = view.buttons
        names = [ui.spec_cls_name(entry) for entry in buttons]
        at = screen.back_button_index(buttons)
        if at is None:
            return None                 # 「やめる」が無い＝一覧が組み上がっていない
        count = names.count("ConversationStartManager")
        if count > RECRUIT_MIN or state["recruiting"]:
            return None
        if state.get("offered") != count:
            state["offered"] = count
            write("offered {!r} (adventurers listed: {})".format(RECRUIT_LABEL, count))
        return [choices.Choice(t(RECRUIT_LABEL), place=choices.at(at), on_press=on_button_press)]

    def refresh_choice_buttons(self, _buttons):
        """組み直しの前（窓口の `refresh`）。冒険者の一覧でない画面に来たら出した人数の控えを捨てる。"""
        try:
            buttons = getattr(self, "buttons", None)
            if not isinstance(buttons, list):
                return
            # 版4までの印の付いた募集ボタン（窓口が印を付け直したもの）。いまは窓口が組むので落とす
            old = [entry for entry in buttons if isinstance(entry, dict) and entry.get(MARK)]
            if old:
                buttons[:] = [entry for entry in buttons if not any(entry is d for d in old)]
                write("dropped {} recruit button(s) with the older mark".format(len(old)))
            if choices.listing() != choices.LISTING_ADVENTURER:
                state["offered"] = None
        except Exception:
            ctx.log_exc("adventurer recruit: cannot look at the choices")

    # ================================================== 押されたら募集する
    def on_button_press(self):
        """募集ボタンが押された（窓口がボタンに持たせた処理として呼ぶ）。

        `process_choice` に渡してゲームと同じ経路を通す（`ui.Screen.run_phase`）。
        """
        if state["recruiting"]:
            return None                 # 連打。生成中は無反応でよい
        write("pressed {!r}".format(RECRUIT_LABEL))
        screen.run_phase(self, t(RECRUIT_LABEL), recruit)
        return None

    def our_labels(app=None):
        """前の版が焼いた募集ボタンの文言。今の言語と英語の訳も含める（英語で焼かれたボタンも外す）。"""
        return (RECRUIT_LABEL, t(RECRUIT_LABEL), t.lookup(RECRUIT_LABEL, "en"))

    # 選択肢と押下はローダの窓口 `choices`（TECH.md §3.3.14 の宣言型の口）に預ける。
    choices.provide(ctx, screen, refresh=refresh_choice_buttons, offer=offer, labels=our_labels)

    # ================================================== 土地の水準を読む
    def difficulty_for(app, area):
        """新しい冒険者の難易度。土地の水準の最大値、読めなければ既定。

        冒険者の記録は死んでいても `Area.adventurer_npcs` に残っているので
        拾える。依頼の難易度も見るのは、`318_` が育てた土地では
        依頼のほうが今の水準を映しているから。
        """
        found = []
        roster = frames.attr(area, "adventurer_npcs", None)
        for member in (roster if isinstance(roster, (list, tuple)) else []):
            config = frames.attr(
                ui.character_of(app, ui.element_id(member)), "config", None)
            value = config.get("difficulty_level") if isinstance(config, dict) else None
            if isinstance(value, int) and not isinstance(value, bool):
                found.append(value)
        quest_ids = frames.attr(area, "quests", None)
        stores = ui.quest_stores(app)
        for quest_id in (quest_ids if isinstance(quest_ids, (list, tuple)) else []):
            for store in stores:
                quest = store.get(str(quest_id), store.get(quest_id))
                if quest is None:
                    continue
                value = ui.quest_value(quest, "difficulty")
                if isinstance(value, int) and not isinstance(value, bool):
                    found.append(value)
                break
        target = max(found) if found else DIFFICULTY_FALLBACK
        return min(max(target, 0), DIFFICULTY_MAX)

    def taken_names(app, area, made):
        """名前をかぶらせないための既存名。土地の冒険者 + 今回作った分。"""
        names = []
        roster = frames.attr(area, "adventurer_npcs", None)
        for member in (roster if isinstance(roster, (list, tuple)) else []):
            name = getattr(ui.character_of(app, ui.element_id(member)),
                           "name", None)
            if isinstance(name, str) and name.strip():
                names.append(name.strip())
        names.extend(name for _npc_id, name in made)
        return names[-TAKEN_NAMES_MAX:]

    # ================================================== 改名前の名前の控え
    def rejected_names(key):
        """この周回で改名された、LLM の答えそのものの名前（古い順）。"""
        names = worlds.load(key).get("rejected")
        if not isinstance(names, list):
            return []
        return [name for name in names if isinstance(name, str) and name]

    def remember_rejected(key, name):
        """改名前の名前を控えの末尾へ。同じ名前は末尾へ移し、上限を超えた分は古いほうから落とす。"""
        with worlds.lock:
            names = [old for old in rejected_names(key) if old != name]
            names.append(name)
            worlds.load(key)["rejected"] = names[-REJECTED_MAX:]
            worlds.save(key)

    # ================================================== LLMに1人書かせる
    def compose(app, area, difficulty, made, key):
        """冒険者1人ぶんの項目。書けなければ None。"""
        structure = llm.create_structure(
            ctx, "ModNewAdventurer",
            {"name": (str, ...), "profile": (str, ...),
             "personality": (str, ...), "speech_style": (str, ...),
             "look_description": (str, ...), "category": (str, ...),
             "look": (str, ...)},
            label="adventurer recruit")
        if structure is None:
            write("生成の部品が無い（send_request / create_model）。募集できない")
            return None
        taken = taken_names(app, area, made)
        rejected = rejected_names(key)
        # 書かせる言語（出力の言語。TECH.md §5.3）。前の版はプロンプトの言語を渡していて、ru 表示では英語で書かせていた。
        lang = llm.output_language()
        # 土地名と土地の説明は募集のプロンプトの材料なので切らない（空白を畳むだけ。英語の説明が 240 字で欠けていた）。
        message = build_message(
            area=npcs.clean_text(getattr(area, "name", None), None) or "名も無い土地",
            notes=npcs.clean_text(npcs.area_notes(area), None) or "（記録なし）",
            difficulty=difficulty,
            taken="、".join(taken) if taken else "（いない）",
            rejected="、".join(rejected) if rejected else "（なし）", lang=lang)
        data = llm.ask(ctx, MANAGER_NAME, message,
                       timeout=RECRUIT_TIMEOUT, structure=structure,
                       max_tokens=RECRUIT_MAX_TOKENS,
                       label="adventurer recruit", write=write)
        if not isinstance(data, dict):
            return None
        name = npcs.clean_name(data.get("name"), text_limit("name", lang))
        if not name:
            write("compose: no usable name in {!r}".format(data))
            return None
        category = npcs.clean_category(data.get("category"))
        return {"name": name,
                "profile": npcs.clean_text(data.get("profile"), text_limit("profile", lang)),
                "personality": npcs.clean_text(data.get("personality"), text_limit("personality", lang)),
                "speech_style": npcs.clean_text(data.get("speech_style"), text_limit("speech_style", lang)),
                "look_description": npcs.clean_text(data.get("look_description"),
                                                    text_limit("look_description", lang)),
                "category": category,
                "look": npcs.clean_look(data.get("look"), category),
                "job": "adventure",
                # 実セーブの生成直後の個体に合わせる（GAME.md §2.23）。
                # age は全NPCが 20 の定数。関係値は「初対面」の初期値（ローダの modnpc が持つ）。
                "age": 20,
                "experience_level": npcs.exp_level(difficulty),
                # 英語の世界のセーブの関係は英語の語（`Wary` / `Stranger`）。ローダの `modnpc.default_relationship`
                "relationship": modnpc.default_relationship()}

    # ================================================== 名簿へ入れる
    def enroll(app, area, area_id, npc_id):
        """`Area.adventurer_npcs` へ足す。実行時とセーブ側の両方。

        どこに書くかはローダが1つだけ持つ（`npcs.enroll`）。
        ここに残しているのは**ログの文言だけ**で、
        それは VERIFICATION_LOG.md に引用がある形。
        """
        wrote = npcs.enroll(app, area, area_id, npc_id)
        write("enroll: {} -> adventurer_npcs of area {} via {}".format(
            npc_id, area_id, wrote or "nothing (roster not found)"))
        return bool(wrote)

    # ================================================== 募集の本体
    def recruit_all(app):
        area = ui.current_area(app)
        if area is None:
            write("recruit: current area unknown")
            return []
        area_id = ui.area_id_of(area)
        guild_id, _guild = ui.guild_of(area)
        if guild_id is None:
            write("recruit: no guild in area {}".format(area_id))
            return []
        difficulty = difficulty_for(app, area)
        write("recruit: area={} guild={} difficulty={} count={}".format(
            area_id, guild_id, difficulty, RECRUIT_COUNT))
        key = state_api.playthrough_key(app)
        made = []
        for _index in range(max(1, RECRUIT_COUNT)):
            fields = compose(app, area, difficulty, made, key)
            if fields is None:
                break
            npc_id = make_npc(app, fields, area_id, guild_id,
                              config={"level_of_detail": 1,
                                      "difficulty_level": difficulty},
                              write=write)
            if npc_id is None:
                break
            if made and npc_id == made[-1][0]:
                # 同じ id が返った＝前の1人を上書きしている。ここで止める
                # （連続採番が進まない事故は `902_` の実機記録にある）。
                write("recruit: {} was returned twice; stopping".format(npc_id))
                break
            enroll(app, area, area_id, npc_id)
            # 告知には生まれた後の名前を使う。LLM の答えのままにしない。
            # `120_` は既存の人物と重なる名前を生成の直前に改名する
            # （冒頭「改名された名前を控える」）。
            name = ui.character_name(app, npc_id, fallback=fields["name"])
            if name != fields["name"]:
                write("recruit: {} was renamed {!r} -> {!r}; "
                      "{!r} goes to the unusable names".format(
                          npc_id, fields["name"], name, fields["name"]))
                remember_rejected(key, fields["name"])
            made.append((npc_id, name))
        return made

    def reopen_list(app):
        """一覧をゲーム自身に開き直させる。新しい冒険者も正しい spec で並ぶ。"""
        cls = ui.cls_of("DisplayAdventurerTalkChoice")
        if cls is None:
            write("reopen: DisplayAdventurerTalkChoice not found")
            return
        try:
            manager = cls(app)
        except Exception:
            ctx.log_exc("adventurer recruit: cannot rebuild the list")
            return
        screen.start_phase(app, manager, i18n.game(LIST_TEXT))

    def settle(app, then):
        """LLMを待った後の後始末をメインスレッドで。手が空くのを待つ。"""
        screen.when_idle(app, then, proceed_on_timeout=True,
                         tag="recruit settle")

    def finish(app, made):
        if not made:
            screen.busy_off(app)
            settle(app, lambda: screen.say(
                app, t(NONE_CAME)))
            return
        names = t(NAME_SEP).join(t(NAME_QUOTED, name=name) for _npc_id, name in made)
        write("recruited: {}".format(made))
        screen.busy_off(app, restore=False)

        def announce():
            screen.say(app, t(CAME_TO_GUILD, names=names))
            reopen_list(app)

        settle(app, announce)

    def recruit(app):
        """`execute`（ワーカースレッド）の中で同期でやりきる。"""
        if state["recruiting"]:
            return
        state["recruiting"] = True
        screen.busy_on(app)
        try:
            made = recruit_all(app)
        except Exception:
            ctx.log_exc("adventurer recruit: recruiting failed")
            made = []
        state["recruiting"] = False
        finish(app, made)

    ctx.log("adventurer recruit: installed (min={}, count={})".format(
        RECRUIT_MIN, RECRUIT_COUNT))
