# -*- coding: utf-8 -*-
"""144_fix_hardcoded_worldview: 頼み文と絵の世界観の決め打ちを外す（DOC.md）。

ゲームの頼み文の約30種は「あなたはダークファンタジーTRPGのゲームマスターである」のように、
役の一文でジャンルを決め打ちしている。うち約20種には世界の情報が1字も入っていない。
ほかにも、世界を作る頼みの【共通世界観】が冒険者の暗い暮らしを決め、
犯罪の許可の理由を「ダークファンタジーであるため」と書き、
絵の前置きには `medieval` `dark fantasy` `shabby` `fantasy setting` が、
背景の否定には `modern` `urban` が必ず入る（GAME.md §2.35 / §2.36）。

この MOD がすること（どれも設定で個別に切れる）:

  役の一文   「あなたは（いわゆる）（大人向けの）（無骨で無慈悲な）ダークファンタジーTRPG / RPG」と
             「あなたは中世ファンタジーRPG」からジャンルの語を外す。
             `111_` の同梱ルールが会話に足す「この世界は救いのないダークファンタジーであり、
             優等生的・現代的な言い回し…」も「優等生的な言い回し…」にする
  世界を足す 役の一文のある頼みに世界の情報が無ければ、遊んでいる世界の名前と概要を足す。
             キャラ作成の5つ（さいころ・立ち絵の要素・スキル・特質・内容の審査）と世界の生成は足さない
             （作成画面の世界は `143_` が扱う。`app.world_dict` は作成中の世界とは限らない）
  世界なし   世界の情報が無く足せもしない頼みは、ジャンルに関わる書き換えをせずゲームの既定のまま送る
             （概要を空にした世界の生成、世界が読めないときのキャラ作成など）
  許可の理由 「ダークファンタジーであるため、」を「ゲームであるため、」にする（許可そのものは残す）
  魔法の前提 特質の生成の「この世界の誰もが魔法、精霊、神、悪魔…を唱えられるわけでは無し」を外す
             （役の一文と同じ設定）
  共通世界観 【共通世界観】の冒険者の項を、ギルドと冒険者がいることだけにする
             （エリアの項はゲームの仕組みの説明なので残す）
  絵         描く関数へ渡る前置きから medieval / dark fantasy / shabby / fantasy setting の要素を、
             否定から modern / urban の要素を抜く（人物・背景・敵）。
             頼み文の「自動で足す」一覧からも medieval を抜く。人物の prompts.json も同じに直す

頼み文はローダの窓口の後の段 `prompts.window(…, late=True)`（TECH.md §5.18）で、全部の頼みの本文を見る。
late の段は登録の新しい順に走るので、`111_` が足した文も直せるよう `111_` より先に適用する
（`mod.json` の `before`。`111_` が後に登録され、先に走る）。`143_` が足した世界を見るので `143_` よりも先に適用する
（`143_` の `after`）。見分けは本文の語で、`manager_name` は見ない。
前の版は `llm.wrap_outgoing` で、`111_` と `119_` も同じ形だった。`130_` だけが `wrap_outgoing` に残るので、
窓口へ移っても書き換えの並びは前と同じ（`130_` は前も後に走っていた）。

表示の言語:

  ゲームは画面の言語ごとに別のプロンプトのモジュールを使い、英語のプロンプトは日本語版の訳ではない別の文
  （GAME.md §2.12.3）。英語のプロンプトにも同じ決め打ちが英語で入る
  （`You are the game master of a dark fantasy TRPG.`・`Since this is dark fantasy, criminal acts … are allowed.`・
  `[Shared Worldview]- Adventurers: …`）。
  照合の型と置き換えの文は言語ごとの表（`*_LANG`）に持ち、頼みのプロンプトの言語（窓口の `p.lang`）の行を
  `llm.for_language` で引く。表に無い言語は何もしない（日本語の型で探さない）。
  英語の型は、英語のプロンプトの実物（会話・依頼・戦闘の英語のリクエスト）と英語のモジュールの定数の文から写した。
  `111_` の会話の調子の文は英語の行を持たない（`111_` の英語の既定のルールに同じ文が無い）。
"""

from __future__ import annotations

import os
import re
import sys
import time

from instantale_modloader import frames, i18n, imagegen, llm, patch, prompts, read_json, saves, state, ui, write_json

#: 足す世界の塊の文の訳（`lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)

LOG_BASENAME = "hardcoded_worldview.log"

# ---------------------------------------------------------------- 設定
# mod.json の "settings" と同じ名前・同じ既定値（ローダが apply() の前に書き込む）。
ROLE_LINE = True             # 役の一文と会話の調子からジャンルの語を外す
ADD_WORLD = True             # 世界の情報が無い頼みに、遊んでいる世界の名前と概要を足す
POLICY_REASON = True         # 許可の理由を「ゲームであるため」にする
COMMON_WORLD = True          # 【共通世界観】の冒険者の項を絞る
IMAGE_PREFIX = True          # 絵の前置きと否定から決め打ちの語を抜く
LOG_DETAIL = True            # [TEXT] / [IMAGE] を残すか

# ---------------------------------------------------------------- 頼み文
#: 役の一文。「あなたは」に続くジャンルの語だけを外す（世界の文の中の語には当てない）。
ROLE = re.compile(r"あなたは(?:いわゆる)?(?:大人向けの)?(?:無骨で無慈悲な)?"
                  r"(?:ダークファンタジー|中世ファンタジー)(T?RPG)")
#: `111_` の同梱ルールが会話の頼みに足す文（llm_replacements.default.txt の「生成文言改変」）。
TONE_FROM = "この世界は救いのないダークファンタジーであり、優等生的・現代的な言い回しや不要な気遣いはしない。"
TONE_TO = "優等生的な言い回しや不要な気遣いはしない。"
POLICY_FROM = "ダークファンタジーであるため、"
POLICY_TO = "ゲームであるため、"
#: キャラ作成の特質の生成（`create_trait`）の【その他】。魔法・精霊・神がいる世界を前提にしている。
#: 役の一文と同じ設定で外す（GAME.md §2.36）。
MAGIC_FROM = ("この世界の誰もが魔法、精霊、神、悪魔、自然の力を借りた大いなる術を唱えられるわけでは無し、"
              "だからといって代わりに何らか戦いのための明確な力をもつとも限らない。")
MAGIC_TO = "誰もが戦いのための明確な力をもつとは限らない。"
#: 【共通世界観】の冒険者の項。次の「- エリア:」か、次の【見出し】か、文の終わりの手前まで。
#: 町の生成は後ろに「- エリア:」の項が続くが、世界とストーリーの生成は冒険者の項だけで
#: すぐ【予め指定済みの設定】や【手順】が来る（項の中に改行も入る。GAME.md §2.36）。
COMMON = re.compile(r"(- 冒険者: この世界にはギルドとそれに属する職業冒険者たちがいる)が、.*?"
                    r"(?=- エリア:|\s*【|\Z)", re.S)
#: 呼び名は世界に合わせてよいが、施設の種類（type）は決まった値のまま使うと書く。
#: 「呼び名や在り方は合わせてよい」だけだと、町の生成で施設の type に `facility` と書く返答が
#: 続けて出た（Claude。VERIFICATION.md §3.95）。
COMMON_TO = (r"\1。ギルドと冒険者の呼び名や描写は、その世界に合わせてよい。"
             r"ただし施設の種類（type）は guild など決められた値をそのまま使う。")
#: 頼み文の「自動で足す」一覧（`[medieval, masterpiece, ...]`）。
MEDIEVAL_IN_LIST = re.compile(r"\[\s*medieval\s*,\s*")

#: 世界の情報が既に入っている頼みの印。「世界の概要」はコロンまで見る
#: （概要を空にした世界の生成は「面白そうな世界の概要を生成してください」と書くだけで、概要は無い）。
#: 会話は世界の概要を持たず、その土地の説明（【土地情報】）を持つので、それも世界の情報として数える。
WORLD_MARKS = ("世界の概要:", "【世界", "【この世界", "【土地情報】", "world_overview")
#: 世界を足さない頼み。キャラ作成の5つと世界の生成（どちらも作っている世界は app.world_dict と
#: 違うことがある）。概要を空にした世界の生成は、世界の情報が無いのでゲームの既定のまま送る。
NO_WORLD_MARKS = ("プレイヤーキャラクター", "主人公の外見のカテゴリ", "主人公キャラクターの設定を提出",
                  "キャラクターに追加する1つの", "世界そのものを生成する担当")
HEAD_WORLD = i18n.mark("【この世界】")
#: 足す世界の塊の行（名前・概要・決まり）。ほかの言語の文は lang/ の表から引く（TECH.md §5.17）。
WORLD_NAME_LINE = i18n.mark("- 世界の名前: {name}")
WORLD_OVERVIEW_LINE = i18n.mark("- 世界の概要: {overview}")
WORLD_RULE_LINE = i18n.mark("- 描写・人物・品物は、この世界の技術・文化・雰囲気に合わせる。")

# ---------------------------------------------------------------- 言語ごとの型と文
# 言語コード → 値。上の日本語の定数はそのまま `ja` の行に入れる（ほかの MOD とテストが読む）。
#: 英語の役の一文。日本語の「あなたは（いわゆる）（大人向けの）（無骨で無慈悲な）ダークファンタジーTRPG」に当たる。
#: 英語ではジャンルの語が役の後ろに来る（`You are the game master of a dark fantasy TRPG`）ので、
#: 「You are」から1文の中で最初に来るジャンルの語までを見る。日本語の「あなたはダークファンタジーTRPGシステムの
#: ベースモデルとして」に当たる `As the base model of a dark fantasy TRPG system` も同じ扱い。
#: 外すのはジャンルの語と、その前の調子の語（so-called / adult / mature, rugged, and merciless / gritty, merciless）と
#: 後ろの intended for adult players（日本語の「大人向けの」）。冠詞は後ろの語に合わせて直す（`role_text`）。
ROLE_EN = re.compile(r"(?P<lead>(?:You are|As the base model of)[^.\n【\[]{0,80}? )(?P<art>an?|the) "
                     r"(?:so-called )?(?:adult )?(?:mature, rugged, and merciless |gritty, merciless )?"
                     r"(?:dark|medieval) fantasy (?P<kind>T?RPG)(?: intended for adult players)?")
ROLES = {"ja": ROLE, "en": ROLE_EN}
#: 会話の調子の文（`111_` の同梱ルール）。英語の行は無い。
TONES = {"ja": (TONE_FROM, TONE_TO)}
#: 許可の理由。英語は `Since this is dark fantasy, ` / `Because this is dark fantasy, ` /
#: `Because this is a dark fantasy setting, `（内容の審査）。
POLICIES = {"ja": (re.compile(re.escape(POLICY_FROM)), POLICY_TO),
            "en": (re.compile(r"\b(Since|Because) this is (?:a )?dark fantasy(?: setting)?, "), r"\1 this is a game, ")}
#: 魔法の前提。英語はスキルと特質の生成で動詞だけが違う2つ（have / possess）。
MAGICS = {"ja": (re.compile(re.escape(MAGIC_FROM)), MAGIC_TO),
          "en": (re.compile(r"Not everyone in this world can chant great arts that borrow the powers of magic, "
                            r"spirits, gods, demons, or nature; nor does that mean they necessarily (?:have|possess) "
                            r"some other clearly defined power for battle instead\."),
                 "Not everyone necessarily has a clearly defined power for battle.")}
#: 【共通世界観】の冒険者の項。英語は `[Shared Worldview]` の `- Adventurers: In this world(,) there are guilds and
#: professional adventurers belonging to them / who belong to them, but …`。次の「- Areas:」か次の見出しの手前まで
#: （手前の空白は残す）。
COMMONS = {"ja": (COMMON, COMMON_TO),
           "en": (re.compile(r"(- Adventurers: In this world,? there are guilds and professional adventurers "
                             r"(?:belonging to them|who belong to them)), but .*?(?=\s*- Areas?:|\s*\[|\s*【|\Z)", re.S),
                  r"\1. What guilds and adventurers are called and how they are depicted may follow the world. "
                  r"However, use the facility type values (type) exactly as specified, such as guild.")}
#: 世界の情報が既に入っている頼みの印。英語は日本語の印に当たる見出し（【World information】・[World Data]・
#: [World Structure]・[World Story]・【Region information】・- World overview:）と、
#: 143_ / この MOD が足す英語の見出し（【This world…】）。
WORLD_MARKS_LANG = {"ja": WORLD_MARKS,
                    "en": ("World overview:", "【World", "[World", "【Region information】", "world_overview",
                           "【This world")}
#: 世界を足さない頼み（キャラ作成の5つと世界の生成）。
NO_WORLD_MARKS_LANG = {"ja": NO_WORLD_MARKS,
                       "en": ("one player character", "appearance category",
                              "submitted the protagonist character settings", "to be added to the character",
                              "generating the world itself")}
# 足す世界の塊の見出しと行の英語は lang/en.json にある（前は言語ごとの表 HEADS_WORLD・WORLD_LINES に持っていた）。


def role_text(match):
    """英語の役の一文からジャンルの語を外した文（`ROLE_EN` の置き換え）。冠詞を後ろの語に合わせる。"""
    kind = match.group("kind")
    article = "the" if match.group("art") == "the" else ("an" if kind == "RPG" else "a")
    return "{}{} {}".format(match.group("lead"), article, kind)


#: 役の一文の置き換え（`ROLE` は `あなたは\1`、`ROLE_EN` は `role_text`）。
ROLE_TOS = {"ja": r"あなたは\1", "en": role_text}

# ---------------------------------------------------------------- 絵
POSITIVE_DROP = ("medieval", "dark fantasy", "shabby", "fantasy setting")
NEGATIVE_DROP = ("modern", "urban")
#: 前置き込みの文を受け取る関数と、(前置き, 否定) の位置引数の番号（GAME.md §2.35）。
#: 方式によって無い関数もある（無ければ包まずに進む）。
CREATURE_FUNCS = (("generate_image_anime", 0, 1), ("generate_upscaled_image_anime", 0, 1),
                  ("generate_image_real_lcm", 0, 1), ("image_to_image_anime", 1, 2),
                  ("generate_character_image_from_enemy", 3, 4))
BACKGROUND_MODULE = "image_generation.{}.image_generation_background"
BACKGROUND_FUNCS = (("generate_and_save_background", 2, 3), ("generate_image_real_lcm", 0, 1))


# ================================================================== 頼み文

def clip(value, limit=None):
    """`limit` 字で切って1行に畳んだ文。`limit` が None なら切らず、改行も元のまま。

    文字列でないものは "" にする（`frames.short` は str() にするので、その前で弾く）。
    """
    if not isinstance(value, str):
        return ""
    return frames.short(value, limit, collapse=limit is not None)


def world_block(world_dict, lang=None):
    """足す世界の塊。名前か概要が読めなければ ""。

    概要は切らずに全文足す（同梱のローカル LLM の窓にも収まる。VERIFICATION.md §3.95）。
    文はプロンプトの言語（`lang`。省けば `llm.prompt_language()`）の文を lang/ の表から引く
    （表に無い言語は英語。TECH.md §5.17）。
    """
    if not isinstance(world_dict, dict):
        return ""
    data = world_dict.get("world_data")
    if not isinstance(data, dict):
        return ""
    name = state.world_key_of_dict(world_dict)
    overview = clip(data.get("overview"))
    if not overview:
        return ""
    lang = lang or llm.prompt_language()
    lines = [t(HEAD_WORLD, _lang=lang)]
    if name:
        lines.append(t(WORLD_NAME_LINE, _lang=lang).format(name=clip(name, 80)))
    lines.append(t(WORLD_OVERVIEW_LINE, _lang=lang).format(overview=overview))
    lines.append(t(WORLD_RULE_LINE, _lang=lang))
    return "\n".join(lines)


def rewrite(texts, world_dict=None, *, role=True, add_world=True, policy=True, common=True,
            image=True, lang=None):
    """本文の並びを書き換える。`(新しい並び or None, したことの並び)`。

    したことは `role` / `tone` / `magic` / `world` / `policy` / `common` / `list`（記録用）。

    ジャンルに関わる書き換え（役の一文・会話の調子・魔法の前提・【共通世界観】・「自動で足す」一覧）は、
    頼みに世界の情報があるか、ここで世界を足せたときだけする。
    世界の情報が無い・読めない頼みはゲームの既定（ダークファンタジー）のまま送る
    （ジャンルだけ外すと、生成 AI が世界観を何も知らない頼みになる。2026-10-11 の決定。VERIFICATION.md §3.95）。
    キャラ作成の頼みに世界を足すのは `143_` で、`143_` が足した【この世界のデータ】もここで世界の情報として見る
    （`143_` が後に適用され、窓口の後の段で先に足す。`143_` の `mod.json` の `after`）。
    許可の理由はジャンルではないので、世界の有無に関わらず直す。
    型と足す文はプロンプトの言語（`lang`。省けば `llm.prompt_language()`）の行（docstring の「表示の言語」）。
    表に無い型は使わない（その言語では何もしない）。
    """
    if not texts:
        return None, []
    role_re = llm.for_language(ROLES, lang)
    joined = "\n".join(texts)
    has_world = any(m in joined for m in llm.for_language(WORLD_MARKS_LANG, lang) or ())
    block = ""
    role_at = next((i for i, t in enumerate(texts) if role_re.search(t)), None) if role_re else None
    if (role and add_world and not has_world and role_at is not None
            and not any(m in joined for m in llm.for_language(NO_WORLD_MARKS_LANG, lang) or ())):
        block = world_block(world_dict, lang)
    genre = has_world or bool(block)
    role_to = llm.for_language(ROLE_TOS, lang)
    tone = llm.for_language(TONES, lang)
    magic = llm.for_language(MAGICS, lang)
    policy_rule = llm.for_language(POLICIES, lang)
    common_rule = llm.for_language(COMMONS, lang)

    new_texts = list(texts)
    done = []

    def mark(name):
        if name not in done:
            done.append(name)

    for index, text in enumerate(new_texts):
        fixed = text
        if role and genre:
            if role_re is not None:
                fixed, count = role_re.subn(role_to, fixed)
                if count:
                    mark("role")
            if tone and tone[0] in fixed:
                fixed = fixed.replace(tone[0], tone[1])
                mark("tone")
            if magic:
                fixed, count = magic[0].subn(magic[1], fixed)
                if count:
                    mark("magic")
        if policy and policy_rule:
            fixed, count = policy_rule[0].subn(policy_rule[1], fixed)
            if count:
                mark("policy")
        if common and genre and common_rule:
            fixed, count = common_rule[0].subn(common_rule[1], fixed)
            if count:
                mark("common")
        if image and genre:
            fixed, count = MEDIEVAL_IN_LIST.subn("[", fixed)
            if count:
                mark("list")
        new_texts[index] = fixed

    if block:
        new_texts[role_at] = new_texts[role_at].rstrip("\n") + "\n\n" + block + "\n"
        mark("world")
    if new_texts == list(texts):
        return None, []
    return new_texts, done


# ================================================================== 絵

def drop_tokens(prompt, words):
    """カンマ区切りの文から、`words` のどれかと同じ要素だけを抜く。抜かなければそのまま返す。

    要素の前後の空白は元のまま残す（`full-body, masterpiece,high quality, ...` の書き方を崩さない）。
    `medieval fantasy cloak` のような別の語は抜かない。大文字小文字は見ない。
    """
    if not isinstance(prompt, str):
        return prompt
    lowered = prompt.lower()
    if not any(word in lowered for word in words):
        return prompt
    parts = prompt.split(",")
    kept = [part for part in parts if part.strip().lower() not in words]
    if len(kept) == len(parts):
        return prompt
    got = ",".join(kept)
    # 先頭の要素を抜いたとき、次の要素の前の空白が頭に残る。
    return got.lstrip() if parts[0].strip().lower() in words else got


def fix_prompts_json(world, name, note=None, base=""):
    r"""`worlds\<world>\characters\<name>\prompts.json` からも同じ語を抜く。直したら真。"""
    if not (isinstance(world, str) and world and isinstance(name, str) and name):
        return False
    path = os.path.join(saves.worlds_dir(base), world, "characters", name, "prompts.json")
    # 読み書きはローダの作法で（BOM 付きも読み、隣の一時ファイルから差し替える。TECH.md §3.5）。
    data = read_json(path)
    if not isinstance(data, dict):
        return False
    changed = False
    for key, words in (("positive_prompt", POSITIVE_DROP), ("negative_prompt", NEGATIVE_DROP)):
        before = data.get(key)
        after = drop_tokens(before, words)
        if after != before:
            data[key] = after
            changed = True
    if not changed or not write_json(path, data, indent=2):
        return False
    if note is not None:
        note("[IMAGE] prompts.json {}: 決め打ちの語を抜いた".format(name))
    return True


# ================================================================== 本体

def apply(ctx):
    log_path = ctx.out_path(LOG_BASENAME)
    write = ctx.logger(LOG_BASENAME)

    def note(line):
        if LOG_DETAIL:
            write(line)

    def run(texts, site, lang):
        """1回の頼みの本文の並び（空でない本文だけ）を書き換えた並び。変えなければ None。

        `lang` は型と足す文の言語（窓口の `p.lang`。前の版は `llm.prompt_language()` だった）。
        """
        started = time.monotonic()
        role_re = llm.for_language(ROLES, lang)
        world_dict = None
        if ADD_WORLD and ROLE_LINE and role_re is not None and any(role_re.search(text) for text in texts):
            world_dict = getattr(ui.find_app(), "world_dict", None)
        new_texts, done = rewrite(texts, world_dict, role=ROLE_LINE, add_world=ADD_WORLD,
                                  policy=POLICY_REASON, common=COMMON_WORLD, image=IMAGE_PREFIX, lang=lang)
        if new_texts is None:
            return None
        head = next((t for t in texts if role_re is not None and role_re.search(t)), texts[0])
        note("[TEXT] {} {} | {} ({:.1f}ms)".format(
            site, "+".join(done), clip(head, 40), (time.monotonic() - started) * 1000))
        return new_texts

    # 全部の頼みの本文を見る（`managers` は None）。本文は頼み全体で見分けるので、空でない本文を並びのまま `run` に渡す
    # （`p.batch`）。
    window = prompts.window(getattr(ctx, "mod_name", None) or "144_fix_hardcoded_worldview", ctx, None,
                            write=write, late=True)

    @window.edit
    def edit(p):
        p.batch(lambda texts: run(texts, p.site, p.lang))

    #: この apply() で包んだ素の関数（id）。人物と背景のモジュールは同じ関数の写し
    #: （`generate_image_real_lcm`）を持ち、ローダは包むと写しを全部張り替えるので、
    #: 2つ目を包むと同じ関数に層が2段重なっていた。
    wrapped_raw = set()

    def strip_hook(target, positive_at, negative_at, kind):
        # 方式によって無い関数がある（sdcppcuda の `generate_upscaled_image_anime` は main_023 から無い）。
        # 読み込まれた方式に名前が無ければ包まない。包もうとすると台帳の「対象が見つからない」に載り、
        # GUI がゲームの更新を疑う警告を出していた。読み込まれる前はローダの保留に任せる。
        module_name, _, func = target.partition(":")
        module = sys.modules.get(module_name)
        if module is not None and getattr(module, func, None) is None and \
                not patch.still_loading(module_name):
            return
        current = getattr(module, func, None) if module is not None else None
        if current is not None:
            raw = id(patch.unwrap(current)[0])
            if raw in wrapped_raw:
                return
            wrapped_raw.add(raw)

        @ctx.wrap(target, required=False, safe=True)
        def strip(orig, *args, **kwargs):
            if IMAGE_PREFIX:
                for name, index, words in (("positive_prompt", positive_at, POSITIVE_DROP),
                                           ("negative_prompt", negative_at, NEGATIVE_DROP)):
                    before = frames.arg(args, kwargs, name, index)
                    after = drop_tokens(before, words)
                    if after != before:
                        args, kwargs, _done = frames.replace_arg(args, kwargs, name, index, after)
                        note("[IMAGE] {} {} {}: 決め打ちの語を抜いた".format(
                            kind, target.rpartition(":")[2], name))
            return orig(*args, **kwargs)

    # 人物の側を先に包む。背景のモジュールが持つ同じ関数の写しは `wrapped_raw` で飛ばす。
    # 背景のモジュール名はローダに口が無い（人物の側の `imagegen.creature_targets` だけ）ので自分で組む。
    for func, positive_at, negative_at in CREATURE_FUNCS:
        for target in imagegen.creature_targets(func):
            strip_hook(target, positive_at, negative_at, "creature")
    for family in imagegen.families():
        for func, positive_at, negative_at in BACKGROUND_FUNCS:
            strip_hook("{}:{}".format(BACKGROUND_MODULE.format(family), func),
                       positive_at, negative_at, "background")

    # 人物の絵はゲームが前置き込みの文を prompts.json に書いてから描く。
    # 描いた後で、その記録からも同じ語を抜く（記録と絵を食い違わせない）。
    @imagegen.wrap_creature(ctx, "generate_character_image", required=False, safe=True)
    def generate_character_image(orig, *args, **kwargs):
        result = orig(*args, **kwargs)
        if IMAGE_PREFIX:
            fix_prompts_json(frames.arg(args, kwargs, "world_name", 0),
                             frames.arg(args, kwargs, "name", 1), note)
        return result

    # 書き換えの確かめは固定の入力なので tools/tests/test_hardcoded_worldview.py にある（TECH.md §6.1）。
    ctx.log("hardcoded worldview: armed on the late prompt window (all requests) | log {}".format(log_path))
