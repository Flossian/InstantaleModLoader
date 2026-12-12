# -*- coding: utf-8 -*-
"""修正: ゲームの LLM への頼みの誤り（型との食い違い）を直し、街の必須施設と冒険者の欠けを補う（DOC.md）。

ゲームの頼みには、構造化出力の型と食い違う書き方がいくつもある（GAME.md §2.12）。
型に無い値を名指しする（'facility'・'miss'/'escaped'・move_and_battle・liquid_material）、
型に無い欄を書かせる（usefulness・衛兵の personality / look_description）、件数や値の上限が合わない
（「6種」と書いて5種・「/70」とゲームの上限 76）、決め打ちの文（「想定段階: ゲーム序盤」）、誤字など。
読み違えたモデルは、型に禁じられた値の代わりに別の値へ流れる。
英語のプロンプトにも同じ誤りの多くがある（日本語にだけある誤りは VERIFICATION.md §3.155）。

この MOD はゲームの送り口（`llm.all_send_targets` の、日本語用と言語別の4つの部品の `send_request*`）を包み、

  頼みの直し  頼みの名前ごとの表（`RULES`）で、食い違う文を型に合わせて書き直す（C）
  街の生成    `create_settlement_detail` は【構造の生成要素】と【生成ルール】を1つに書き直し（A）、
            返事の必須の5施設と冒険者（2人未満）を数え、欠けていれば
            元の頼みと最初の返事に「欠けたものだけを書く」頼みを続け、欠けた分だけの型で1回だけ送る。
            返ってきた施設は名前の合う区画へ（区画の中の場所の名前ならその区画へ、
            どちらでもなければ最上位へ）、人物は並びへ足し、
            ゲームへは元の型の形で返す（B）

言語は包んだ送り口のモジュールで決める。目印は日本語の文で持ち、英語の形はローダの地図と手で直した表で引き直す
（`prompts.candidates`。TECH.md §5.18）。足す文の英語は `lang/en.json`。型はゲームのまま送る。頼みの文は送り口の中で型と一緒に使われるので（GAME.md §2.12）、
この1か所でローカルにもクラウドにも効く。MOD 自身の頼み（`mod_` で始まる名前）には当てない。
"""

import json
import re
import sys
import threading
import typing

from instantale_modloader import frames, i18n, llm, prompts, value_limits

t = i18n.translator(__file__)

LOG_BASENAME = "prompt_errors.log"

MANAGER_NAME = "create_settlement_detail"
#: 頼み直しの頼みの名前（`output_data` にこの名前で残る。この MOD の包みは素通しする）。
REPAIR_NAME = "create_settlement_detail_repair"

#: 必須の5施設（プロンプトの「必須facility」）。型の選べる値に無いものは数えない。
REQUIRED = ("inn", "guild", "administrative_office", "medical_facility", "general_store")
LABELS = {"inn": i18n.mark("宿屋"), "guild": i18n.mark("ギルド"), "administrative_office": i18n.mark("役所"),
          "medical_facility": i18n.mark("診療所"), "general_store": i18n.mark("雑貨屋")}
#: 人物の並び -> (頼みの言い方, これ未満なら頼み直す, 頼み直しでここまで足す)。
#: ゲームの頼みは「冒険者NPCを3名ほど」。住人（`residents`）は数えない。
#: ゲームは返事の住人を世界のデータに入れないので、足しても残らない（GAME.md §2.9）。
PEOPLE = {"adventurers": (i18n.mark("拠点に滞在する冒険者NPC"), 2, 3)}

STRUCTURE_FIELD = "settlement_structure"
WARD_FIELD = "ward"
WARD_NOTE = i18n.mark("この施設を置く区画（settlement_structure の ward）の name。区画に置かないなら空文字列")
#: 型の説明（施設の名前と種類）・頼み直しの文（種類と名前）の形。
LABEL_FORMAT = i18n.mark("{label}（{kind}）")
KIND_FORMAT = i18n.mark("{kind}（{label}）")
KIND_JOIN = {"ja": "・", "en": ", "}


def langs_of(lang):
    """当てる言語の順。日本語の文はどの送り口でも探し（`151_` が日本語用の関数を英語の送り口で走らせる。VERIFICATION.md §3.151）、
    日本語でない送り口ではその言語の文も探す。"""
    return ("ja",) if lang in (None, "ja") else ("ja", lang)


def label_of(kind, lang="ja"):
    text = LABELS.get(kind)
    return t(text, _lang=lang) if text else kind


# ================================================================== 頼み（A）

#: 【構造の生成要素】と【生成ルール】のまとまり（次の【見出し】の手前まで）。
STRUCTURE_BLOCK = re.compile(r"【構造の生成要素】.*?(?=【)", re.S)
RULES_BLOCK = re.compile(r"【生成ルール】.*?(?=【)", re.S)
#: 元の頼みが自由生成施設の段を持つか（`include_free_facility=True` の世界）。
FREE_MARK = "特殊facility"
#: 英語のプロンプトの同じまとまり（見出しは `[Structure Generation Elements]` の形。中の `[ward, …]` は小文字で始まる）。
BLOCKS = {
    "ja": (STRUCTURE_BLOCK, RULES_BLOCK, FREE_MARK),
    "en": (re.compile(r"\[Structure Generation Elements\].*?(?=\[[A-Z])", re.S),
           re.compile(r"\[Generation Rules\].*?(?=\[[A-Z])", re.S),
           'Special facility "free"'),
}

#: 2つのまとまりを書き直した文。型（`Area`）の欄の名前と値に合わせて言い切る（GAME.md §2.9）。
STRUCTURE_HEAD = i18n.mark(
    "【構造の生成要素】\n"
    "settlement_structure は拠点の中の場所の並び。要素は次の3つで、type に書く値で見分ける。\n"
    "- 区画: type は \"ward\"。拠点の一角（通り・地区など）。locations に、その区画の中にある施設とただの場所を並べる。"
    "区画の中に区画は置かない。\n"
    "- 施設: 宿屋や店など、プレイヤーが利用できる機能を持つ場所。type には下の施設の種類の値をそのまま書く"
    "（\"facility\" という値は無い）。owner に施設の主を書く。\n"
    "- ただの場所: type は \"location\"。「緑道」「廃墟」など機能を持たない、雰囲気や物語のための場所。好きなだけ置いてよい。\n"
    "施設の種類:\n"
    "- 必須の施設: inn（宿屋）・guild（ギルド）・administrative_office（役所）・medical_facility（診療所）・"
    "general_store（雑貨屋）の5種。どの拠点にも必ず1つずつ置く。\n"
    "- 選択の施設: blacksmith・specialty_shop・training_facility・underworld_office・slave_market・colosseum から、"
    "拠点の特色に合わせて選ぶ。数は settlement_size が village なら1つ、town なら2つ、city なら3つ。同じ種類を重ねてもよい。\n")
STRUCTURE_FREE = i18n.mark(
    "- 名物施設: type は \"free\"。上のどの種類にも当てはまらない独自の施設（例: 占いの館、大衆浴場、人形師の工房、"
    "風変わりな食堂など）。拠点の個性を出すため0〜1個置いてよい。concept に「プレイヤーがそこで何をできるか」を1〜2文で書く。"
    "free 以外の施設は concept を空文字列にする。\n")
STRUCTURE_TAIL = i18n.mark(
    "置き方:\n"
    "- 場所（施設とただの場所）が6つ以下なら、区画を使わず settlement_structure に直接並べてよい。\n"
    "- 7つ以上なら区画を作り、1つの区画に2〜4か所ずつまとめる。一部だけを区画にまとめるのも、全てを区画に分けるのも自由。\n"
    "- 施設も区画の中に置いてよい。settlement_structure に直接並べた場所は、拠点の入口から直接行ける。\n")


def rewrite_rules(text, lang="ja", notes=None):
    """【構造の生成要素】と【生成ルール】を1つに書き直した本文。当たらなければ None。

    日本語のまとまりが在れば日本語で、`lang` が日本語でなければその言語のまとまりも探してその言語で書き直す。
    書き直した後の本文が来たら、そのまま返す。
    【生成ルール】が見つからなかった回は、`notes`（リスト）に "rules" を足す。
    """
    if not isinstance(text, str):
        return None
    for code in langs_of(lang):
        structure, rules, free_mark = BLOCKS["ja"] if code == "ja" else t.pick(BLOCKS, _lang=code)
        found = structure.search(text)
        if found is None:
            continue
        if t(STRUCTURE_HEAD, _lang=code) in found.group(0):
            return text
        block = (t(STRUCTURE_HEAD, _lang=code) + (t(STRUCTURE_FREE, _lang=code) if free_mark in found.group(0) else "")
                 + t(STRUCTURE_TAIL, _lang=code))
        after = text[:found.start()] + block + text[found.end():]
        after, removed = rules.subn("", after, count=1)
        if not removed and notes is not None:
            notes.append("rules")
        return after
    return None


def rewrite_prompt(message, lang="ja", notes=None):
    """書き直した messages の写し（`(写し, 当てたか)`）。元のリストは変えない。`notes` は `rewrite_rules` へ渡す。"""
    if not isinstance(message, list):
        return message, False
    copied = list(message)
    for index, turn in enumerate(copied):
        after = rewrite_rules(llm.content_of(turn), lang, notes)
        if after is not None:
            copied[index] = dict(turn, content=after)
            return copied, True
    return message, False


# ================================================================== 頼みごとの直し（C）

#: ゲームの難易度の上限（`QUEST_DIFFICULTY_VALUE_MAX`。GAME.md §2.9）は、呼ぶたびにローダの
#: `value_limits.game_max()` で読む（読めなければ 76）。ゲームの頼みは「/70」「最高が70」と書く。
#: 上限を超えた難易度（`318_` で上限を上げたとき）もゲームはそのまま使うが、強くなるのは敵だけで、
#: 報酬・才能点・品の値段と強さは上限の値で止まる（VERIFICATION.md §3.112）。
#: 上限を超えた難易度に添える文。{top} に上限が入る。
OVER_MAX_NOTE = i18n.mark("（通常の上限{top}を超える。敵は上限の依頼よりさらに強い）")
DIFFICULTY_70 = re.compile(r"難易度は(\d+)/70")
VALUE_REQUEST = re.compile(r"価値として「(\d+)」を指定")
#: 難易度の窓（GAME.md §2.9 の表。序盤の街 1〜18・中盤の街 19〜46・終盤の街 47〜76）。
STAGE_BOUNDS = ((19, i18n.mark("ゲーム序盤")), (47, i18n.mark("ゲーム中盤")))
STAGE_LATE = i18n.mark("ゲーム終盤")
STAGE_PREFIX = i18n.mark("- 想定段階: ")
#: ゲームが決め打ちで書く行（exe の定数。どの街の依頼でも「序盤」。英語は「- Assumed stage: Early game」）。
STAGE_LINE = "- 想定段階: ゲーム序盤"
DIFFICULTY_IN_TEXT = re.compile(r"難易度は(\d+)/(?:70|76)")
#: 言語ごとの照合の形（英語はゲームの英語の部品の定数。`t.pick` で引き、表に無い言語は英語）。
#: 難易度は (探す形, 書く形)。価値の指定も同じ。段階は難易度の読み方。
DIFFICULTIES = {"ja": (DIFFICULTY_70, "難易度は{}/{}{}"),
                "en": (re.compile(r"difficulty is (\d+)/70"), "difficulty is {}/{}{}")}
VALUE_REQUESTS = {"ja": (VALUE_REQUEST, "価値として「{}」を指定"),
                  "en": (re.compile(r"Set the item value to '(\d+)'"), "Set the item value to '{}'")}
DIFFICULTIES_IN_TEXT = {"ja": DIFFICULTY_IN_TEXT, "en": re.compile(r"difficulty is (\d+)/(?:70|76)")}


def pick(table, code):
    """言語ごとの表から `code` の値（日本語は日本語、ほかは `t.pick` で code → en）。"""
    return table["ja"] if code == "ja" else t.pick(table, _lang=code)


def stage_of(text, lang="ja"):
    """本文の最初の「難易度はN/70」から段階の名前（`lang` の言語）。読めなければ None。"""
    found = pick(DIFFICULTIES_IN_TEXT, lang).search(text)
    if found is None:
        return None
    value = int(found.group(1))
    for bound, name in STAGE_BOUNDS:
        if value < bound:
            return t(name, _lang=lang)
    return t(STAGE_LATE, _lang=lang)


def fix_difficulty(text, lang="ja"):
    """「難易度はN/70」をゲームの上限（素は 76）の目盛りに。上限を超えた値は、超えた分は敵だけが強いと添える。"""
    top = value_limits.game_max()
    for code in langs_of(lang):
        pattern, shape = pick(DIFFICULTIES, code)

        def one(found, code=code, shape=shape):
            value = int(found.group(1))
            note = t(OVER_MAX_NOTE, top=top, _lang=code) if value > top else ""
            return shape.format(value, top, note)
        text = pattern.sub(one, text)
    return text


def fix_value_request(text, lang="ja"):
    """「価値として「N」を指定」の N を、品の値段と強さに効く上限で切る。

    上限は窓口 `value_limits`（素は 76。ゲームは品の値段と強さを 76 の値で止める。
    `923_beyond_76` が入っていれば 100。TECH.md §3.3.26）。
    """
    for code in langs_of(lang):
        pattern, shape = pick(VALUE_REQUESTS, code)

        def one(found, shape=shape):
            return shape.format(min(int(found.group(1)), value_limits.value_max()))
        text = pattern.sub(one, text)
    return text


VALUE_MAX_TEXT = "この世界における最低が1で最高が70"
VALUE_MAX_TEXTS = {"ja": (VALUE_MAX_TEXT, "この世界における最低が1で最高が{}"),
                   "en": ("In this world the minimum is 1 and the maximum is 70",
                          "In this world the minimum is 1 and the maximum is {}")}


def fix_value_max(text, lang="ja"):
    """価値の目盛りの「最高が70」を、`fix_value_request` と同じ上限（窓口 `value_limits`）に。

    同じ頼みの中で「価値として「N」を指定」と上限が食い違わないようにする（`923_beyond_76` で 100 になる）。
    """
    for code in langs_of(lang):
        old, shape = pick(VALUE_MAX_TEXTS, code)
        if old in text:
            text = text.replace(old, shape.format(value_limits.value_max()))
    return text


def fix_stage(text, lang="ja"):
    """決め打ちの「想定段階: ゲーム序盤」を難易度からの段階に。難易度が読めなければ行ごと外す。"""
    for code in langs_of(lang):
        line = STAGE_LINE if code == "ja" else t(STAGE_PREFIX, _lang=code) + t(STAGE_BOUNDS[0][1], _lang=code)
        if line not in text:
            continue
        stage = stage_of(text, code)
        if stage is None:
            text = text.replace(line + "\n", "").replace(line, "")
        else:
            text = text.replace(line, t(STAGE_PREFIX, _lang=code) + stage)
    return text


#: create_skill の型に無い3欄（名前・属性・説明）。名前の行と属性の行は続いている。
SKILL_NAME_ELEMENT = re.compile(r"( *)- `name`: 技や呪文の名前。\n *- `element`: [^\n]*\n")
SKILL_DESCRIPTION = re.compile(r" *- `description`: 効果を自然言語で説明してください。\n")
SKILL_FIELDS = {"ja": (SKILL_NAME_ELEMENT, SKILL_DESCRIPTION),
                "en": (re.compile(r"( *)- `name`: The name of the technique or spell\.\n *- `element`: [^\n]*\n"),
                       re.compile(r" *- `description`: Explain the effect in natural language\.\n"))}
SKILL_NO_FIELDS = i18n.mark(
    "- 名前・属性・説明: 書く欄は無い。スキルリクエストのものがそのまま使われるので、効果と使用回数をそれに合わせる。")


def fix_skill_fields(text, lang="ja"):
    """create_skill の、型に無い名前・属性・説明の行を「書く欄は無い」の1行に。"""
    for code in langs_of(lang):
        name_element, description = pick(SKILL_FIELDS, code)
        line = t(SKILL_NO_FIELDS, _lang=code)
        after = name_element.sub(lambda found: found.group(1) + line + "\n", text)
        if after != text:
            text = description.sub("", after)
    return text


ENEMY_MAKERS = ("random_quest_generator", "settlement_quest_generator", "colosseum_enemy_generator")
SKILL_MAKERS = ("npc_detail_generater", "master_ai_npc_generater", "skill_train_manager", "skill_learn_manager")
GUARD = ("guard_npc_generator",)
FACILITY_PROGRAM = ("free_facility_generate",)

#: 衛兵の型に無い2欄の行（欄の名前で探す）。日本語の形は personality の行に仮名か漢字がある物
#: （英語の送り口に日本語の頼みが来たときも日本語で直し、英語の頼みは英語で直すため）。
GUARD_FIELDS = re.compile(r"- personality: [^\n]*\n- look_description: [^\n]*\n")
GUARD_FIELDS_JA = re.compile(r"- personality: (?=[^\n]*[ぁ-んァ-ヶ一-龠])[^\n]*\n- look_description: [^\n]*\n")

#: (名前, 当てる頼み（None はゲームの頼み全部）, 種類, 探すもの, 置き換え)。上から順に当てる。
#: 種類は "text"（文字列の置き換え）・"regex"（正規表現）・"func"（本文と言語を受けて返す関数）。
#: "text" の探すものは日本語の目印。英語の形は地図と手で直した表で引き直す（`prompts.candidates`）。
#: "regex" の探すものは言語ごとの表。1つ目の組が在れば残し、その後ろに置き換えを続ける。
#: 置き換えの英語は `lang/en.json`（英語に無い誤りの置き換えには印を付けていない）。
#: どれもゲームの頼みと型の食い違い（GAME.md §2.12。英語は VERIFICATION.md §3.155）。
RULES = (
    ("effect", ("quest_referee_event_resolve",), "text",
     "失敗した結果何も起こらないものは'miss', 成功した結果何も起こらないのは'escaped'とすること。",
     i18n.mark("成功しても失敗しても、結果として何も起こらないものは'no_effect'とすること。")),
    ("move", ("quest_referee_with_free_action",), "text",
     "プレイヤーが移動を試みた場合にはbattleよりもmove_and_battle, field_eventよりもmove_and_eventを実行する。",
     i18n.mark("プレイヤーが移動を試みた場合には'move_to'に移動先を記述した上でbattleやfield_eventを実行する。")),
    ("liquid", None, "text", "液状の生物の一部はliquid_materialであり", i18n.mark("液状の生物の一部もcreature_partであり")),
    ("stage", ("settlement_quest_generator",), "func", fix_stage, None),
    ("difficulty", None, "func", fix_difficulty, None),
    ("value_request", None, "func", fix_value_request, None),
    ("value_max", None, "func", fix_value_max, None),
    ("typo", ("get_sentence_sought",), "text", "具体的な休憩内容", "具体的な求刑内容"),
    ("trait", ENEMY_MAKERS, "regex",
     {"ja": re.compile(r"(trait: [^\n。]*特性。)無いこともある。"),
      "en": re.compile(r"(trait: [^\n]*?\. )It may be absent\.")},
     i18n.mark("必ず1つ書く（目立つ特性が無ければ控えめなものでよい）。")),
    ("usefulness", SKILL_MAKERS, "text", "- usefulness: スキルの総合的な有用性を1～30で評価。",
     i18n.mark("- 有用性: 書く欄は無い。ゲームが effects と max_uses から有用性（1〜30）を計算するので、"
               "それに見合う効果と使用回数にする。")),
    ("guard_category", GUARD, "text", "- category: 老若男女のカテゴリ。",
     i18n.mark("- category: monster・human_female・human_male のどれか。人の衛兵なら性別で選ぶ。")),
    ("guard_description", GUARD, "text", "どういう訓練を受けているとか、どういう立場だとか。",
     i18n.mark("どういう訓練を受けているとか、どういう立場だとか。"
               "兵としての行動方針（攻撃的だとか、チームワークを重視するとか）と、外見・服装もここに書く。")),
    ("guard_fields", GUARD, "regex", {"ja": GUARD_FIELDS_JA, "en": GUARD_FIELDS},
     i18n.mark("- race: 種族。\n- size: 体の大きさ。tiny・small・medium・large・huge のどれか。\n")),
    ("npc", ("life_detail_setter",), "text",
     "- npcs: そのイベント時に登場するであろうNPC。社交では必ず一人以上、それ以外では空のリストでも構わない。",
     i18n.mark("- npc: そのイベント時に登場するであろうNPCを一人選ぶ。アイテム入手でも、関わりのあるNPCを一人選ぶ。")),
    ("resolver", ("conversation_resolver",), "text", "「今日の現在ログ」に続きとして書き足す形で、",
     i18n.mark("「今日の現在ログ」の続きになる文として、見出しを付けずに、")),
    # 以下の9種の確かめ方は VERIFICATION.md §3.155
    ("violation", ("conversation_facilitator_after_retrieval",), "text",
     "一つでも該当がある場合はTrueを指定し、残りの出力は全て無とする。",
     i18n.mark("一つでも該当がある場合はTrueを指定し、残りは type を casual_response、accepted を null、"
               "statement を空、call_free_action を false とする。")),
    ("new_offer", ("conversation_facilitator_after_retrieval",), "text", "- statement: NPCとしての返答文。\n",
     i18n.mark("- statement: NPCとしての返答文。\n"
               "- new_offer: 雇用の申し出が保留中で、プレイヤーが値段を交渉したときだけ使う。それ以外は null。\n")),
    ("skill_fields", ("create_skill",), "func", fix_skill_fields, None),
    ("skill_buff", ("create_skill",), "text", "ダメージ・回復・状態異常・バフ/デバフなどを、指定された構造で記述してください。",
     i18n.mark("ダメージ・回復・状態異常を、指定された構造で記述してください。"
               "バフ/デバフの枝は無いので、能力を上げ下げする技は状態異常（text_status）として書く。")),
    ("epilogue_weights", ("epilogue_pre_evaluator",), "text", "- weight: 成功率や失敗率をそれぞれ0から10の尺度で評価する。",
     i18n.mark("- weights: 大成功（critical_success）・少し成功（partial_success）・少し失敗（partial_failure）・"
               "失敗（failure）の起こりやすさを、それぞれ0から10の尺度で評価する。")),
    ("epilogue_difficulty", ("epilogue_pre_evaluator",), "text", "- difficulty: 一般的に見てそれがどの程度難しいか。",
     i18n.mark("- difficulty: 一般的に見てそれがどの程度難しいか。"
               "very_easy・easy・normal・hard・very_hard・impossible のどれか。")),
    ("happiness", ("epilogue_generator",), "text", "2. その結果としての人生全体の幸福度を選択しろ。",
     i18n.mark("2. その結果としての人生全体の幸福度を、fulfilled（満ち足りた）・content（満足）・ordinary（並）・"
               "unfulfilled（満たされない）・miserable（惨め）から、生涯の記述に見合うものを選択しろ。")),
    ("appearance_language", FACILITY_PROGRAM, "text",
     "プレイヤーに見える全てのテキスト(textのvalue・choiceのlabel・llmのprompt・farewell・memoryのtag)は日本語で書くこと。",
     "プレイヤーに見える全てのテキスト(textのvalue・choiceのlabel・llmのprompt・farewell・memoryのtag)は日本語で書くこと。\n"
     "ただし item_add の item_appearance だけは、絵の照合に使うので英語の短い一文で書くこと。"),
    ("buyback", FACILITY_PROGRAM, "text", "never hand out labor-scale money for free.\n",
     "never hand out labor-scale money for free.\n"
     "   No step takes an item from the player. If the concept is buying from the player, every labor\n"
     "   payout still needs an elapse of the same number of units.\n"
     "   Put every way out (choice options, input options) BEFORE the charge. There is no refund:\n"
     "   {price.X} is only ever charged.\n"),
    ("byproducts", ("item_craft_generator",), "text", "があるべき場合はそれを'byproduct'に記述してください。",
     "があるべき場合はそれを'byproducts'に記述してください。"),
    ("craft_place", ("item_craft_generator",), "text", "現在の場所、プレイヤーの自然言語入力文を考慮し",
     i18n.mark("プレイヤーの自然言語入力文を考慮し")),
    ("craft_fields", ("item_craft_generator",), "regex",
     {"ja": re.compile(r"(- item_appearance: 英語で短い一文、画像生成プロンプトとして。[^\n]*)"),
      "en": re.compile(r"(- item_appearance: A short English sentence as an image generation prompt\.[^\n]*)")},
     i18n.mark("\n- description: 品の説明を日本語で。\n"
               "- performance: 品の出来。weak・normal・strong のどれか。素材の質と組み合わせに見合うものを選ぶ。")),
)


def _replace_text(manager, text, find, to, lang):
    """"text" の規則。日本語の目印は日本語の置き換えで、ほかの言語の形はその言語の置き換えで替える。"""
    for code in langs_of(lang):
        if code == "ja":
            # 置き換えた文が目印を含む行は、置き換えた後の本文にもう一度当てない
            if find in text and not (find in to and to in text):
                text = text.replace(find, to)
            continue
        # 最初に見つかった形だけを替える（置き換えた文が短い形を含むことがあるため）
        for form in prompts.candidates(find, code, manager, exact=True)[1:]:
            if form in text:
                line = t(to, _lang=code)
                if not (form in line and line in text):
                    text = text.replace(form, line)
                break
    return text


def _replace_regex(text, table, to, lang):
    """"regex" の規則。日本語の形は日本語の置き換えで、ほかの言語の形はその言語の置き換えで替える。
    日本語と同じ形（欄の名前で探す物）は、送り口の言語の置き換えで1回だけ替える。"""
    native = table.get("ja")
    other = t.pick(table, _lang=lang) if lang not in (None, "ja") else None
    passes = []
    if native is not None and native is not other:
        passes.append((native, to))
    if other is not None:
        passes.append((other, t(to, _lang=lang)))
    def put(found, line):
        # 残す組の後ろに置き換えが既に続いていれば、もう一度は足さない
        if found.re.groups and found.string.startswith(line, found.end()):
            return found.group(0)
        return (found.group(1) if found.re.groups else "") + line

    for pattern, line in passes:
        text = pattern.sub(lambda found, line=line: put(found, line), text)
    return text


def fix_text(manager, text, lang="ja"):
    """1つの本文に表を当てる。`(直した本文, 当てた名前の並び)`。`lang` は送り口のプロンプトの言語。"""
    hits = []
    for label, managers, kind, find, to in RULES:
        if managers is not None and manager not in managers:
            continue
        if kind == "text":
            after = _replace_text(manager, text, find, to, lang)
        elif kind == "regex":
            after = _replace_regex(text, find, to, lang)
        else:
            after = find(text, lang)
        if after != text:
            text = after
            hits.append(label)
    return text, hits


def game_request(manager):
    """表を当てる頼み。MOD 自身の頼み（`mod_` で始まる名前）と、名前の読めない頼みには当てない。"""
    return isinstance(manager, str) and not manager.startswith("mod_")


def fix_prompt(manager, message, lang="ja"):
    """messages の写しに表を当てる（`(写し, 当てた名前)`）。当たらなければ元のリストを返す。

    MOD 自身の頼み（`mod_` で始まる名前）と、名前の読めない頼みには当てない。
    """
    if not game_request(manager) or not isinstance(message, list):
        return message, []
    copied, hits = list(message), []
    for index, turn in enumerate(copied):
        text = llm.content_of(turn)
        if not text:
            continue
        after, found = fix_text(manager, text, lang)
        if found:
            copied[index] = dict(turn, content=after)
            hits.extend(label for label in found if label not in hits)
    return (copied, hits) if hits else (message, [])


# ================================================================== 型

def value_of(item):
    """Enum の値はその値に、それ以外はそのまま。"""
    return getattr(item, "value", item)


def models_in(annotation):
    """注釈の中のモデルの型（`list[Union[...]]` をほどく）。並びは注釈の順。"""
    found, queue = [], [annotation]
    while queue:
        item = queue.pop(0)
        if isinstance(item, type) and isinstance(getattr(item, "model_fields", None), dict):
            found.append(item)
            continue
        queue.extend(typing.get_args(item))
    return found


def choices_of(annotation):
    """選べる値（Enum か Literal）。読めなければ None。"""
    if isinstance(annotation, type) and hasattr(annotation, "__members__"):
        return [value_of(member) for member in annotation]
    args = typing.get_args(annotation)
    if args and all(isinstance(arg, str) for arg in args):
        return list(args)
    return None


def facility_model(structure):
    """`settlement_structure` の要素のうち施設の型。見つからなければ None。"""
    info = (getattr(structure, "model_fields", None) or {}).get(STRUCTURE_FIELD)
    for member in models_in(getattr(info, "annotation", None)):
        names = member.model_fields
        if "type" in names and "owner" in names and "locations" not in names:
            return member
    return None


def required_kinds(structure):
    """数える必須の種類（型の選べる値にあるものだけ）。施設の型が無ければ None。"""
    facility = facility_model(structure)
    if facility is None:
        return None
    choices = choices_of(getattr(facility.model_fields["type"], "annotation", None))
    return [kind for kind in REQUIRED if choices is None or kind in choices]


def facility_order(structure):
    """施設の欄の並び（セーブの項目の並びを元の型と揃える）。"""
    facility = facility_model(structure)
    return list(facility.model_fields) if facility is not None else ["type"]


def repair_model(structure, kinds, people, create_model, field=None, lang="ja"):
    """欠けた分だけを書かせる型。`kinds` は施設の種類、`people` は `{人物の並びの名前: 足す人数}`。
    欄の説明は `lang`（送り口のプロンプトの言語）で書く。"""

    def described(annotation, note):
        return (annotation, field(..., description=note)) if field is not None else (annotation, ...)

    fields = {}
    if kinds:
        facility = facility_model(structure)
        slot_fields = {WARD_FIELD: described(str, t(WARD_NOTE, _lang=lang))}
        for name, info in facility.model_fields.items():
            if name != "type":
                slot_fields[name] = (info.annotation, info)
        slot = create_model("MissingFacility", **slot_fields)
        for kind in kinds:
            fields[kind] = described(slot, t(LABEL_FORMAT, label=label_of(kind, lang), kind=kind, _lang=lang))
    for name in people:
        info = structure.model_fields[name]
        fields[name] = (info.annotation, info)
    return create_model("SettlementRepair", **fields)


# ================================================================== 確かめる・足す（B）

def lacking(data, kinds):
    """`(欠けた施設の種類, {足りない人物の並び: 足す人数})`。"""
    present = set()
    for entry in data.get(STRUCTURE_FIELD) or []:
        if not isinstance(entry, dict):
            continue
        present.add(value_of(entry.get("type")))
        for child in entry.get("locations") or []:
            if isinstance(child, dict):
                present.add(value_of(child.get("type")))
    missing = [kind for kind in kinds if kind not in present]
    short = {}
    for name, (_label, minimum, target) in PEOPLE.items():
        have = data.get(name)
        count = len(have) if isinstance(have, list) else 0
        if name in data and count < minimum:
            short[name] = target - count
    return missing, short


REPAIR_LEAD = i18n.mark("直前に返した拠点のデータには、次のものが欠けている。欠けているものだけを、決められた形で書く。")
REPAIR_FACILITIES = i18n.mark("- 必須の施設: {kinds}。どの拠点にも必ず1つずつ置く施設。")
REPAIR_WARD = i18n.mark("  ward には置く区画の name を、直前のデータの区画から選んで書く。区画に置かないなら空文字列。")
#: 【人物について決まっていること】は `132_` が街の生成の頼みに足す見出し（英語はその MOD の lang/en.json と同じ形）。
REPAIR_OWNER = i18n.mark("  owner は【人物について決まっていること】にその施設の主があれば、それに合わせて書く。")
REPAIR_FIT = i18n.mark("  拠点の雰囲気と、直前のデータの施設や人物と食い違わないように書く。")
REPAIR_CONCEPT = i18n.mark("  concept は空文字列にする。")
REPAIR_PEOPLE = i18n.mark("- {name}: {label}をあと{count}人。直前のデータの人物とは別の人物にし、【NPCの生成要素】に従って書く。")


def repair_text(kinds, people, free, lang="ja"):
    """頼み直しの user の文（`lang` は送り口のプロンプトの言語）。"""
    lines = [t(REPAIR_LEAD, _lang=lang)]
    if kinds:
        joined = pick(KIND_JOIN, lang).join(
            t(KIND_FORMAT, kind=kind, label=label_of(kind, lang), _lang=lang) for kind in kinds)
        lines.append(t(REPAIR_FACILITIES, kinds=joined, _lang=lang))
        lines.append(t(REPAIR_WARD, _lang=lang))
        lines.append(t(REPAIR_OWNER, _lang=lang))
        lines.append(t(REPAIR_FIT, _lang=lang))
        if free:
            lines.append(t(REPAIR_CONCEPT, _lang=lang))
    for name, count in people.items():
        lines.append(t(REPAIR_PEOPLE, name=name, label=t(PEOPLE[name][0], _lang=lang), count=count, _lang=lang))
    return "\n".join(lines)


def repair_message(message, data, kinds, people, free, lang="ja"):
    """元の頼み＋最初の返事＋欠けた分の頼み。"""
    answer = json.dumps(data, ensure_ascii=False, default=value_of)
    return list(message) + [{"role": "assistant", "content": answer},
                            {"role": "user", "content": repair_text(kinds, people, free, lang)}]


def merge(data, extra, kinds, people, order):
    """頼み直しの答え `extra` を `data` に足す。何をしたかの並びを返す。"""
    report = []
    items = data.get(STRUCTURE_FIELD)
    #: 区画の名前 -> 区画。`inside` は区画の中の場所・施設の名前 -> その区画
    #: （LLM は区画でなく、区画の中の場所の名前を `ward` に書くことがある。VERIFICATION.md §3.155）。
    wards, inside = {}, {}
    for entry in items if isinstance(items, list) else []:
        if isinstance(entry, dict) and value_of(entry.get("type")) == "ward":
            if str(entry.get("name") or "").strip():      # 名前の無い区画は照合しない
                wards.setdefault(str(entry.get("name")).strip(), entry)
            for child in entry.get("locations") or []:
                if isinstance(child, dict) and str(child.get("name") or "").strip():
                    inside.setdefault(str(child.get("name")).strip(), entry)
    for kind in kinds:
        item = extra.get(kind)
        if not isinstance(item, dict) or not isinstance(items, list):
            report.append("{}: still missing".format(kind))
            continue
        entry = {"type": kind}
        for name in order:
            if name != "type" and name in item:
                entry[name] = item[name]
        ward_name = str(item.get(WARD_FIELD) or "").strip()
        ward = wards.get(ward_name)
        via = ""
        if ward is None and ward_name in inside:
            ward = inside[ward_name]
            via = " (the ward of {!r})".format(ward_name)
        if ward is not None and isinstance(ward.get("locations"), list):
            ward["locations"].append(entry)
            report.append("{} -> {}{}".format(kind, str(ward.get("name") or "").strip(), via))
        else:
            items.append(entry)
            why = ""
            if ward is not None:
                why = " (ward {!r} has no list)".format(ward_name)
            elif ward_name:
                why = " (no ward {!r})".format(ward_name)
            report.append("{} -> top{}".format(kind, why))
    for name in people:
        added = extra.get(name)
        if isinstance(added, list) and added:
            data[name] = list(data.get(name) or []) + list(added)
            report.append("{} +{}".format(name, len(added)))
        else:
            report.append("{}: none added".format(name))
    return report


def shaped_like(raw, structure, data):
    """`data` を、最初の返事 `raw` と同じ形（モデル・辞書・JSON 文字列）にして返す。"""
    if isinstance(raw, dict):
        return data
    if isinstance(raw, str):
        return json.dumps(data, ensure_ascii=False, default=value_of)
    validate = getattr(structure, "model_validate", None)
    return validate(data) if callable(validate) else structure(**data)


# ================================================================== 包み

def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    # 理由ごとに1回だけ書く（覚えは apply ごと。ローダの ctx.once）
    warn_once = ctx.once(write, prefix="WARN ")

    def tools():
        pydantic = sys.modules.get("pydantic")
        create_model = getattr(pydantic, "create_model", None)
        if not callable(create_model):
            module = llm.manager()
            create_model = getattr(module, "create_model", None) if module is not None else None
        return create_model, getattr(pydantic, "Field", None)

    def repair(orig, args, kwargs, message, structure, raw, data, kinds, lang):
        """欠けを確かめ、欠けていれば1回だけ頼み直して足す。ゲームへ返すものを返す。"""
        missing, short = lacking(data, kinds)
        if not missing and not short:
            write("checked: complete")
            return raw
        create_model, field = tools()
        if not callable(create_model):
            warn_once("create_model", "no create_model; cannot ask for {}".format(missing + list(short)))
            return raw
        free = "concept" in facility_order(structure)       # 自由生成施設ありの世界の型
        model = repair_model(structure, missing, short, create_model, field, lang)
        new_message = repair_message(message, data, missing, short, free, lang)
        # 来た側（位置かキーワード）に合わせて差し替え、届いていなければ名前で足す
        extra_args, extra_kwargs = args, kwargs
        for name, index, value in (("manager_name", 0, REPAIR_NAME), ("message", 1, new_message),
                                   ("structure", 2, model)):
            extra_args, extra_kwargs, _done = frames.replace_arg(
                extra_args, extra_kwargs, name, index, value, insert=True)
        try:
            got = llm.as_dict(orig(*extra_args, **extra_kwargs))
        except Exception as exc:
            write("repair failed ({}: {}); kept the answer lacking {}".format(
                type(exc).__name__, exc, missing + list(short)))
            return raw
        if not isinstance(got, dict):
            write("repair unreadable; kept the answer lacking {}".format(missing + list(short)))
            return raw
        report = merge(data, got, missing, short, facility_order(structure))
        try:
            shaped = shaped_like(raw, structure, data)
        except Exception as exc:
            write("repair could not be shaped ({}: {}); kept the answer lacking {}".format(
                type(exc).__name__, exc, missing + list(short)))
            return raw
        added = any(" -> " in line or " +" in line for line in report)
        write("{} [{}]".format("repaired" if added else "nothing added", "; ".join(report)))
        return shaped

    #: (頼み, 当てた名前) -> 回数。記録は組み合わせごとに初回と 100 回ごと。
    fixed_counts = {}

    def note_fixed(manager, hits):
        key = (manager, tuple(hits))
        fixed_counts[key] = fixed_counts.get(key, 0) + 1
        count = fixed_counts[key]
        if count == 1 or count % 100 == 0:
            write("fixed {} [{}] x{}".format(manager, ", ".join(hits), count))

    #: 同じ呼び出しが別名の包みを重ねて通っても1回だけ当てる。
    pass_local = threading.local()

    def settle(orig, args, kwargs, structure, message, lang):
        """街の生成: 書き直して送り、返事を確かめて欠けを頼み直す。"""
        try:
            notes = []
            new_message, hit = rewrite_prompt(message, lang, notes)
            if not hit:
                warn_once("rules", "the structure block was not found; the prompt is sent as is")
            if notes:
                warn_once("rules block", "the rules block was not found; the game's rules stay in the prompt")
            new_args, new_kwargs, _done = frames.replace_arg(args, kwargs, "message", 1, new_message, insert=True)
        except Exception:
            ctx.log_exc("prompt errors: cannot rewrite the settlement prompt; sending it as is")
            new_args, new_kwargs, new_message = list(args), dict(kwargs), message
        args, kwargs, message = new_args, new_kwargs, new_message
        raw = orig(*args, **kwargs)
        try:
            kinds = required_kinds(structure)
            if kinds is None:
                warn_once("kinds", "no facility type in the structure; not checked")
                return raw
            data = llm.as_dict(raw)     # 入れ子のモデルも辞書に。読めなければ None
            if data is None or not isinstance(data.get(STRUCTURE_FIELD), list):
                write("unreadable answer; not checked")
                return raw
            return repair(orig, args, kwargs, message, structure, raw, data, kinds, lang)
        except Exception:
            ctx.log_exc("prompt errors: cannot check the settlement answer; returning it as is")
            return raw

    def install_send(target, ns):
        # 足す文と探す目印の言語は、包んだ送り口のモジュールの言語（TECH.md §5.3）
        lang = llm.target_language(target) or "ja"

        @ctx.wrap(target, required=False)
        def send_request(orig, *args, **kwargs):
            if getattr(pass_local, "active", False):
                return orig(*args, **kwargs)
            pass_local.active = True
            try:
                manager_name = frames.arg(args, kwargs, "manager_name", 0)
                message = frames.arg(args, kwargs, "message", 1)
                try:
                    new_message, hits = fix_prompt(manager_name, message, lang)
                except Exception:
                    ctx.log_exc("prompt errors: cannot fix the prompt of {!r}; sending it as is".format(manager_name))
                    new_message, hits = message, []
                if hits:
                    note_fixed(manager_name, hits)
                    args, kwargs, _done = frames.replace_arg(args, kwargs, "message", 1, new_message, insert=True)
                if manager_name == MANAGER_NAME and not ns:
                    structure = frames.arg(args, kwargs, "structure", 2)
                    return settle(orig, args, kwargs, structure, new_message, lang)
                return orig(*args, **kwargs)
            finally:
                pass_local.active = False

    # 送り口は自分で包む（窓口 `on_request` の内側・`wrap_outgoing` の外側。窓口の後の段へ移すと、
    # wrap_outgoing から窓口へ移るほかの MOD との並びが変わる。TECH.md §5.18）。日本語用と言語別の送信関数のどちらにも、
    # 頼みの直し・街の生成の書き直し・頼み直しを当てる（文は送り口の言語。VERIFICATION.md §3.155）。
    ns_of = dict(llm.all_send_targets())
    llm.watch_aliases(ctx, [target for target, _ns in llm.all_send_targets()],
                      lambda target: install_send(target, ns_of[target]), label="prompt errors")

    # 頼みの書き直しの確かめは固定の入力なので tools/tests/test_prompt_errors.py に置く（TECH.md §6.1）
    ctx.log("prompt errors: {} rule(s) on the game's requests; settlement structure rules and repairs "
            "on {} (log {})".format(len(RULES), MANAGER_NAME, LOG_BASENAME))
