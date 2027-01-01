# -*- coding: utf-8 -*-
"""132_npc_variety: NPC を生成する頼み文に、表から引いた具体の特徴を足す。

ゲームが NPC を作る頼み文は2つ。
単体（`master_ai_npc_generater`。名前・概要1行・ランクだけ）と
町（`create_settlement_detail`。世界の概要1つで住民10人前後を1回で書かせる）。
どちらも人を見分ける材料（髪・瞳・肌・体格）を渡していないので、
モデルは役職の型で埋める（宿屋の主人＝皺と灰色のローブ、鍛冶師＝筋肉質でエプロン。
VERIFICATION_LOG.md §2.82）。

「没個性を避けよ」と言う（`111_` の既定ルールに入っている）だけでは動かず、
「髪色を必ず書け」と要素名を足しても値は同じになる（宿屋の主人の瞳は10回とも「鋭い灰色」）。
効いたのは**値を引いて渡す**ことで、指定は 94〜99% で本文に載り、
役職の型の語は 59% → 15%、「鋭い」は 17% → 3% に落ちた（同 §2.82）。

この MOD はその形を実装する。

  ・人物ごとに、外見9軸・性格6軸・来歴9軸の表から語を引く
  ・軸は順を混ぜ、性格と来歴は一部だけ渡す（全部渡すと書き出しが表の語に寄る）
  ・軸には「付く割合」を持たせられる。目立つ特徴（傷・眼帯・入れ墨）は 25% で、
    残りの人物には付けない（細部は LLM も画像生成も描き分けられず、毎回付けると全員が傷物になる）
  ・鍵=値ではなく句点で繋いだ文で渡し、「見出しや「=」は書かない」と言う
    （鍵=値で渡すと本文に「髪=…」が写る。probe で 14 / 105 人）
  ・町は必須施設の主5人・それ以外の施設の主・住民・冒険者を番号で名指しして人数ぶん渡す

仕掛ける場所はローダの窓口の後の段 `prompts.window(…, late=True)`（TECH.md §5.18）。
送り口は向こうが包み、こちらは「この並びをどう書き換えるか」だけを渡す。
見分けは本文の印で行う（MOD が同じ形で組む頼みも当てるので、頼みの名前では絞らない）:

  単体  「【生成するNPC】」の下に `- 名前:` と `- 概要:` がある
        （衛兵・闘技場の敵の頼み文にも「【生成するNPC】」と `- look_description:` はあるが、
        名前と概要は無く「- 強さのランク」だけ。VERIFICATION_LOG.md §2.82）
  町    「【NPCの生成要素】」と `settlement_name:` の両方
  主人公 キャラを作る画面のさいころ（`create_character`）。
        「プレイヤーキャラクター」「ランダムに」「才能点」の3語が同じ本文にある。
        主人公にも種を足すのは、ゲームが世界も種も渡さず、同じ型の傭兵ばかりが出るため（GAME.md §2.35）。
        世界観を渡すのは `143_` で、ここは表の種だけを足す

単体でも、名前か概要が人でない存在（人形・魔物・竜・精霊・亡霊など）を指すなら種を付けない。
表の種は人の外見と来歴なので、付けると人形が人の髪・肌・来歴を持つ人物になり、
ゲームの category は人の10種しか無いので立ち絵も人の姿で描かれる。
仲間と見分けの付かない敵が出た（VERIFICATION.md §3.77 の `132_` の行）。
語で見るので、「人形師」「竜騎士」のような人にも付かないことがある（素のゲームと同じになるだけ）。

版8で、町と単体の人物に裏の顔（狂信・危うさ・訳ありほか。`twists.py`）と、ワールドに合わせた句と住人の種類（`worldfit.py`）を足した。
ここがするのは配線だけ:

  送る前   `run` が抽選し（`inject`）、誰に何を付けたかを `req.memo` に残す
  返答の後 `answer` が、書かれていない句と隠している本当のことを足し、因縁を2人の双方の性格に足す。
           返答の段階で足すので、世界の生成で作られる最初の町（`write_area_data_to_world_dict` を通らない）・
           遊んでいる間の町・一括生成の町のどれにも付く。後から改名された相手の名前は `120_` が文の中も直す
  口調     `npc_detail_generater`（初めて話す時）の返答の `speech_style` に話し方の癖を足す
  書き直し   町の人物の紹介と性格を、詳細が作られる直前に1人ずつ書き直す（`rewrite.py`。設定 `REWRITE`）

裏の顔の多さ 0・ワールドに合わせる設定オフなら、送るプロンプトは版7と同じ。

表は MOD フォルダの `seeds.default.json`。
同じフォルダに `seeds.json` を置けばそちらが優先される（`120_` の名簿と同じ）。
効くのは新しく生まれる NPC だけ。既に世界に居る NPC は変わらない。

表示の言語:
  ゲームは英語表示のとき英語用のプロンプトのモジュールを使う（GAME.md §2.12.3）。
  言語は頼みのプロンプトの言語（窓口の `p.lang`）で決める。
  見分けの印は言語ごとの表（`MARKS_SINGLE` などの `{"ja": …, "en": …}`）から
  `llm.for_language` で引き、表に無い言語では何もしない（日本語の印で探さない）。
  足す見出しと添え書きは `lang/<言語>.json`（TECH.md §5.17）、表の1句の上限・町の人物の呼び方・句の繋ぎ方・
  人でない存在の語は言語ごとの表から `t.pick` で引く（どちらも表に無い言語は英語）。
  表のファイルは `<名前>.<言語>.json`（英語は `seeds.en.json` → `seeds.default.en.json`。表に無い言語も英語の名前）を先に探し、
  無ければ日本語の表へ落ちる（`120_` の名簿と同じ決まり）。日本語表示は前の版と同じ。
  前の版は、表に無い言語の1句の上限と表のファイルが日本語の側だった。

前の版は `llm.wrap_outgoing` だった。late の段は登録の新しい順に走るので、後に適用される `111_`・`119_`・`143_`・`144_`
（どれも late の段へ移った）の後に走り、`130_`（`wrap_outgoing` に残る）はこの後に走る。前の版と同じ並び。
"""

from __future__ import annotations

import os
import random
import re
import threading
import time

from instantale_modloader import i18n, llm, prompts, read_json, state, ui

from . import ages, rewrite, twists as twist_rules, worldfit

#: プロンプトに足す見出しと添え書きの訳（`lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)

LOG_BASENAME = "npc_variety.log"

# ---------------------------------------------------------------- 設定
# mod.json の "settings" と同じ名前・同じ既定値（ローダが apply() の前に書き込む）。
SEED_CHANCE = 100            # 人物ごとに種を付ける割合（%）
LOOK_AXES = 9                # 外見の軸をいくつ渡すか（9で全部）
PERSONALITY_AXES = 3         # 性格の軸をいくつ渡すか（6で全部）
DESCRIPTION_AXES = 3         # 来歴の種をいくつ渡すか（9で全部）
TOWN_OTHER_OWNERS = 4        # 町生成で種を付ける、必須施設以外の主の人数の上限
TOWN_ADVENTURERS = 3         # 町生成で種を付ける冒険者の人数
TWIST_RATE = 100             # 裏の顔（狂信・危うさ・訳ありほか）の多さ（%）。100 で表の割合どおり、0 で付けない
WORK_RATE = 100              # 人と仕事への向き合い方（親身・無関心・厳格など）を付ける割合（%）。0 で付けない
DUTY_RATE = 25               # 支配する側と裏社会の人物に、冷たい立場の使い方の句を付ける割合（%）。0 で付けない
WILD_RATE = 100              # 極端な人物の多さ（%）。100 で表の割合（町の3つに1つ・単体の3%）、0 で付けない
CALM_RATE = 70               # 裏の顔などの無い人物を、平穏な来歴にする割合（%）。0 で暗い句と平穏な句を分けない
TIES = 2                     # 1つの町に作る因縁の組数の上限
TALK_RATE = 33               # 初めて話す人物に、話し方の癖を付ける割合（%）
WORLD_FIT = True             # 住人の種類と句を、ワールドの概要に合わせて作るか
REWRITE = "一括生成だけ"        # 町の人物の紹介と性格を、1人ずつ書き直すか（`rewrite.OFF` / `BULK` / `ALWAYS`）
MATCH_AGE = True             # 全員20歳の年齢を、人物に合った値にするか（`ages`）
LOG_SEEDS = True             # [SEED] を残すか

STORE_ATTR = "_instantale_npc_variety"      # ワールドごとの表の出し入れと裏のスレッド（注入し直しをまたぐ）
MEMO = "132_npc_variety"                    # 送る前の抽選を、返答の後へ渡す鍵
MEMO_AGE = "132_npc_variety_age"            # 年齢の欄を足した頼みの種類（町か単体か）

# ---------------------------------------------------------------- 表
SEEDS_FILE_NAME = "seeds.json"
DEFAULT_SEEDS_FILE_NAME = "seeds.default.json"
SECTIONS = ("look", "personality", "description")
PHRASE_LIMIT = 60            # 表の1句の上限。壊れた1件はその1件だけ捨てる

# ---------------------------------------------------------------- 印
MARK_SINGLE = "【生成するNPC】"
MARK_SINGLE_NAME = "- 名前:"                    # 衛兵・闘技場の頼み文には無い（ランクだけ）
MARK_SINGLE_SUMMARY = "- 概要:"
#: 衛兵・闘技場の敵の頼み文にある語。見えたら触らない（名前の有無と二重に見る）。
NOT_SINGLE_WORDS = ("衛兵NPC", "闘技場で戦う")
#: 単体生成の名前か概要にこれがあれば人でないとみなし、種を付けない。
NON_HUMAN_WORDS = ("人形", "ゴーレム", "オートマタ", "からくり", "機械", "魔導兵",
                   "魔物", "魔獣", "幻獣", "召喚獣", "使い魔", "怪物", "モンスター",
                   "ドラゴン", "竜", "スライム", "精霊", "悪魔", "亡霊", "幽霊", "死霊",
                   "骸骨", "スケルトン", "アンデッド", "ゾンビ")
MARK_TOWN = "【NPCの生成要素】"
MARK_TOWN_DATA = "settlement_name:"
#: キャラを作る画面のさいころ（`create_character`）。3語とも同じ本文にある（GAME.md §2.35）。
MARK_PLAYER = ("プレイヤーキャラクター", "ランダムに", "才能点")
# 足す見出しと添え書きの、ほかの言語の形は `lang/<言語>.json`（表に無い言語は英語。TECH.md §5.17）。
# 英語の町のプロンプトは見出しを [ … ] で書くので、英語の町の見出しも [ … ]。
HEAD_SINGLE = i18n.mark("【この人物について決まっていること】")
HEAD_TOWN = i18n.mark("【人物について決まっていること】")
#: 世界に無い物は置き換えさせ、置き換えられなければ使わせない。「置き換えてよい」と許すだけでは、
#: 世界に合わない句がこじつけて残る。句の言い回しは本文にそのまま写るので、世界での呼び名に直させる。
#: 同梱の表は舞台の物を持たないが、この添え書きは手元の seeds.json の句の受け皿として残す（VERIFICATION.md §3.93）。
FOOT_FIT = i18n.mark("句のうち、この世界の概要と雰囲気から自然に連想できない生き物・職業・場所・道具は、"
                     "連想できるものに置き換えて書く。こじつけて残さない。置き換えられない句は使わない。"
                     "句の言い回しはそのまま写さず、この世界で使われる具体的な呼び名・物・場所に直して書く。")
#: 添え書きの前と後ろ（間に `FOOT_FIT` を挟む。組み立ては `foots`）。
FOOT_SINGLE_HEAD = i18n.mark("これらを description・personality・look_description の文章に溶かして書くこと。"
                             "見出しや「=」の形は書かない。")
FOOT_PLAYER_HEAD = i18n.mark("これらを backstory と look（description・image_generation_prompt）に溶かして書くこと。"
                             "見出しや「=」の形は書かない。")
FOOT_PLAYER_TAIL = i18n.mark("スキルと特質も、置き換えた後の内容に合わせる。")
FOOT_TOWN_HEAD = i18n.mark("次の人物は、それぞれ決まっていることを description・personality・look_description "
                           "の文章に溶かして書くこと。見出しや「=」の形は書かない。")
FOOT_TOWN_TAIL = i18n.mark("ここに無い人物は自由でよい。")
#: 裏の顔の書き方。打ち消す一文を添えるモデルがあるので、弱めないように言う（VERIFICATION.md §3.178）。
FOOT_TWIST = i18n.mark("「personality に必ず書く」とある内容は personality に具体的に書き、description と look_description には出さない。"
                       "「description に必ず書く」とある内容は description に書く。"
                       "書いてある度合いを弱めず、優しい一面や良い理由を足して打ち消さない。")
#: 狂信・危うさ・立場の句・極端な人物の付いた頼みにだけ足す。
#: ふつうの向き合い方だけの人物に渡すと、「自分が異常だとは思っていない」と性格の文に写る（VERIFICATION.md §3.178）。
FOOT_UNAWARE = i18n.mark("その人物は自分をおかしいと思っていない。")
#: 句より、ワールドの決まりと住人の種類を優先させる。
FOOT_WORLD = i18n.mark("世界の概要に人物の書き方や、人の種類ごとの性格の決まりがあるなら、それも守る。"
                       "決まりに反する内容が付いた人物は、その決まりの当てはまらない種類の人にする。"
                       "「種類は」とある人物は、その種類の住人として description と look_description を書く。"
                       "「成人」とある人物は、category も外見も大人にする。")
#: 単体生成では種類を割り当てない（名前と概要が先に決まっている）。
FOOT_SINGLE_KINDS = i18n.mark("この世界には、次の種類の住人が暮らしている: {kinds}。名前と概要に合う種類の住人として書く。"
                              "人の姿でない種類なら、髪・肌・体格の句は使わない。")
#: 極端な人物の書き方。何も言わないと、善良で控えめな人物に寄る（VERIFICATION.md §3.178）。
#: 人物の行に「極端な人物」と書くと、その言葉が性格の文に写る。ここで名指しする。
THIS_PERSON = i18n.mark("この人物")
FOOT_WILD = i18n.mark("{who}は、「personality に必ず書く」とある振る舞いを控えめにせず、誰が見てもひと目で分かる言動で書く。"
                      "理由や反対の面を足して和らげない。")
MUST_DESCRIPTION = i18n.mark("description に必ず書く: {phrases}")
MUST_PERSONALITY = i18n.mark("personality に必ず書く: {phrases}")
SPECIES = i18n.mark("種類は{name}")
ADULT = i18n.mark("成人")
#: 種類が書かれていなかった人物の紹介文に足す文。
SPECIES_LINE = i18n.mark("{name}の一人")
FOOT_SINGLE = FOOT_SINGLE_HEAD + FOOT_FIT
FOOT_PLAYER = FOOT_PLAYER_HEAD + FOOT_FIT + FOOT_PLAYER_TAIL
#: 町の頼み文は image_generation_prompt を英語で書かせる。種を付けた町では、Gemma4 26B A4B 系が
#: look_description まで英語で書く回があった（種を付けない町では0。VERIFICATION.md §3.93）。
#: 日本語の町にだけ挟む（ほかの言語の町ではどの項目もその言語で書かせる）。
FOOT_TOWN_LANG = "look_description は日本語の文で書く（英語で書くのは image_generation_prompt だけ）。"
FOOT_TOWN = FOOT_TOWN_HEAD + FOOT_FIT + FOOT_TOWN_LANG + FOOT_TOWN_TAIL

#: 町の必須施設。ゲームの頼み文が「必ずそれぞれ一つずつ存在する」と言う5種。
#: 種別で名指しできる（GAME.md §2.28）。
TOWN_OWNERS = (("inn", "宿屋"), ("guild", "ギルド"),
               ("administrative_office", "役所"), ("medical_facility", "医療施設"),
               ("general_store", "雑貨屋"))

#: 必須施設以外（鍛冶屋・専門店・裏の事務所・自由生成施設など）の主の人数。街の規模ごとに、
#: ゲームのプロンプトが求める施設の数（村1・街2・都市3）に自由生成施設の1を足した数。
#: 多く渡すと施設の数まで引っ張られるおそれがあるので、規模の分だけ渡す（VERIFICATION.md §3.159）。
OTHER_OWNERS_BY_SIZE = {"village": 2, "town": 3, "city": 4}
#: 必須施設以外の種類（ゲームの型の `type` の値）。呼び方に並べて名指しする。
#: 「上の5種以外の施設」とだけ書くと、別の人物の種を写す主が多かった（VERIFICATION.md §3.159）。
OTHER_KINDS = ("blacksmith", "specialty_shop", "training_facility", "underworld_office",
               "slave_market", "colosseum", "free")
#: 街の規模の行。値は言語によらず village / town / city。
TOWN_SIZE = re.compile(r"settlement_size:\s*(\w+)")

# ---------------------------------------------------------------- 言語ごとの表
# 日本語の行は上の定数そのもの。英語の行はゲームの英語のプロンプトの言い回しに合わせる
# （単体は「【NPC to generate】」と `- Name:`、衛兵は「Design a guard NPC」、
# 町は「[NPC Generation Elements]」、主人公は 143_ の MARKS_CHARACTER と同じ3つの句）。
#: 表の言語 → 表のファイル名の組 `(手元, 同梱)`。表に無い言語と日本語は `SEEDS_FILE_NAME` の組だけ。
SEEDS_FILE_NAMES = {"en": ("seeds.en.json", "seeds.default.en.json")}
#: 表の1句の上限。英語は同じ句を書くのに日本語の2〜3倍の字数を使うので 150。
#: 同梱の英語の表の最も長い句は約70字。
PHRASE_LIMITS = {"ja": PHRASE_LIMIT, "en": 150}
#: 単体生成の印 `(見出し, 名前の行, 概要の行)`。
MARKS_SINGLE = {"ja": (MARK_SINGLE, MARK_SINGLE_NAME, MARK_SINGLE_SUMMARY),
                "en": ("【NPC to generate】", "- Name:", "- Overview:")}
NOT_SINGLE = {"ja": NOT_SINGLE_WORDS, "en": ("Design a guard NPC",)}
#: 人でない存在の語。英語は語の境目で、大文字小文字と複数形の s を問わずに見る
#: （「spirited」「machinist」のような別の語に当てない）。
NON_HUMAN = {"ja": NON_HUMAN_WORDS,
             "en": re.compile(r"\b(?:doll|puppet|golem|automaton|automata|clockwork|machine|robot|android|"
                              r"monster|beast|dragon|slime|spirit|elemental|demon|fiend|ghost|specter|"
                              r"spectre|wraith|skeleton|undead|zombie)s?\b", re.I)}
#: 単体生成の名前か概要にこれがあれば、人を支配する側か裏社会の人物とみなす（`DUTY_RATE`）。
#: 前にその仕事をしていた人物、その家族や使用人、その相手に追われる側・戦う側の人物には当てない。
DUTY_WORDS = {
    "ja": re.compile(
        r"(?<!元)(?<!もと)(?:徴税|税吏|代官|総督|執政|領主|奉行|長官|役人|官吏|官僚|書記官|行政官|監督官|監察官|審問官|"
        r"裁判官|判事|憲兵|衛兵|警備隊|守備隊|秘密警察|看守|牢番|処刑人|密偵|密告|"
        r"元締め|金貸し|高利貸し|頭目|首領|盗賊|山賊|海賊|野盗|密輸|密売|闇商人|闇市|殺し屋|暗殺者|奴隷商|人買い|人さらい|"
        r"詐欺師|ギャング|マフィア|ならず者|裏社会|裏稼業|犯罪組織)"
        r"(?!\w{0,3}?(?:に|から|を|と)(?:追|襲|奪|逃|捕|憎|恨|戦|守|討|怯|苦し|脅|騙|狩|倒|憧|仕え))"
        r"(?!\w{0,3}?の(?:娘|息子|妻|夫|母|父|子|孫|弟|妹|兄|姉|家族|屋敷|館))"),
    "en": re.compile(
        r"(?<!former )(?<!ex-)(?<!by )(?<!by the )(?<!from )(?<!from the )(?<!against )(?<!hunts )(?<!hunting )(?<!fights )"
        r"\b(?:tax (?:collector|officer|official)|magistrate|governor|bailiff|overlord|official|bureaucrat|"
        r"inquisitor|guards?man|guard|watchman|warden|jailer|executioner|secret police|overseer|informant|spy|"
        r"loan ?shark|moneylender|ringleader|crime boss|gang leader|gangster|mobster|bandit|brigand|pirate|thief|smuggler|"
        r"assassin|hitman|slaver|slave trader|kidnapper|swindler|con artist|thug|criminal|mafioso|mafia|black[- ]market(?:eer)?|"
        r"underworld (?:broker|fixer|boss|figure|dealer|contact|merchant|go-between|kingpin))s?\b(?!'s (?:daughter|son|wife|husband|widow|child|mother|father))", re.I)}
#: 町の人物のうち、支配する側とみなす施設の主。裏の事務所の主には、危うさか狂信が6割で付く（`twists` の表）。
DUTY_OWNERS = ("administrative_office",)
#: 極端な人物を役に合わせるための、町の施設の主の役（無い施設は誰にでも合うものから引く）。
WILD_PLACES = {"administrative_office": "office", "medical_facility": "medical", "general_store": "trade",
               "guild": "guild"}
#: 向き合い方の句（`twists` の `work`）を引く、町の人物の役。ほかの施設の主は any（どの施設かは返答まで決まらない）。
WORK_PLACES = {"inn": "inn", "guild": "guild", "administrative_office": "office", "medical_facility": "medical",
               "general_store": "store", "underworld": "outlaw"}
#: `DUTY_WORDS` で見つけた語のうち、裏社会の人物の語（ほかは役人）。
OUTLAW_WORDS = {
    "ja": re.compile(r"元締め|貸し|頭目|首領|賊|野盗|密輸|密売|闇|殺し屋|暗殺者|奴隷商|人買い|人さらい|詐欺師|ギャング|マフィア|ならず者|裏|犯罪"),
    "en": re.compile(r"shark|lender|leader|boss|gang|mob|bandit|brigand|pirate|thief|smuggler|assassin|hitman|slave|kidnap|swindler|con artist|thug|criminal|"
                     r"mafi|black|underworld", re.I)}
#: 前にその仕事をしていた人物と、その家族や使いには当てない（`WORK_WORDS`）。
NOT_NOW = {"ja": r"(?<!元)(?<!もと)(?<!前)", "en": r"(?<!former )(?<!ex-)(?<!by the )(?<!for the )(?<!from the )(?<!to the )"}
NOT_KIN = {"ja": r"(?!\w{0,3}?(?:に|から|を|と)(?:追|襲|憎|恨|戦|守|脅|騙|憧|仕え|雇|救|助け))"
                 r"(?!\w{0,3}?の(?:娘|息子|妻|夫|母|父|子|孫|弟|妹|兄|姉|家族|秘書|補佐|代理|使い|部下|弟子|見習い))",
           "en": r"\b(?!'s )"}
#: 単体生成の名前と概要から、向き合い方の句の役を見分ける語。上から順に見る。役人と裏社会の人物は `DUTY_WORDS` で先に見る。
WORK_WORDS = tuple((role, {lang: re.compile(NOT_NOW[lang] + words + NOT_KIN[lang], re.I) for lang, words in rows.items()})
                   for role, rows in (
    ("inn", {"ja": r"(?:(?:宿屋?|旅籠|酒場)の(?:主|女将|亭主|店主|マスター|経営)|宿主|女将|(?:宿屋?|旅籠|酒場)を(?:営|切り盛り|経営))",
             "en": r"\b(?:innkeeper|tavern ?keeper|landlord|landlady|bartender|(?:owner|keeper) of (?:the |an? )?(?:\w+ )?(?:inn|tavern)|(?:runs|owns) (?:the |an? )?(?:\w+ )?(?:inn|tavern))"}),
    ("medical", {"ja": r"(?:医者|医師|女医|軍医|船医|町医|治療師|治癒師|癒し手|薬師|看護)",
                 "en": r"\b(?:doctor|physician|surgeon|healer|medic|apothecary|nurse)"}),
    ("store", {"ja": r"(?:商人|店主|行商|露天商|雑貨屋|道具屋|(?:店|商店|露店)を(?:営|切り盛り|経営))",
               "en": r"\b(?:merchant|shopkeeper|storekeeper|trader|peddler|vendor)"}),
    ("adventurer", {"ja": r"(?:冒険者(?!ギルド|の宿|たち)|傭兵|賞金稼ぎ)", "en": r"\b(?:adventurer|mercenary|bounty hunter)"})))
#: ギルドの主を指す語。役人の語（「長官」など）より先に見る。
GUILD_WORDS = {
    "ja": re.compile(NOT_NOW["ja"] + r"(?:ギルド(?:の?(?:長|主|マスター)|支部長|の支部長)|組合長)" + NOT_KIN["ja"]),
    "en": re.compile(NOT_NOW["en"] + r"\b(?:guild ?(?:master|leader|head|chief)|(?:head|master|leader) of (?:the |an? )?(?:[\w']+ )?guild)" + NOT_KIN["en"], re.I)}
#: 同じく、単体生成の名前と概要から役を見分ける語。上から順に見る。`DUTY_WORDS` はこの後に見る。
WILD_ROLE_WORDS = (
    ("guild", GUILD_WORDS),
    ("adventurer", {"ja": re.compile(r"冒険者|傭兵|剣士|戦士|狩人|賞金稼ぎ"),
                    "en": re.compile(r"\b(?:adventurer|mercenary|swordsman|warrior|fighter|hunter)s?\b", re.I)}),
    ("medical", {"ja": re.compile(r"医|治療|治癒|薬師|薬草|研究|学者|科学|錬金"),
                 "en": re.compile(r"\b(?:doctor|physician|surgeon|healer|medic|apothecary|researcher|scholar|scientist|alchemist)s?\b", re.I)}),
    ("trade", {"ja": re.compile(r"商人|店主|行商|露店|商店|販売|仕入れ"),
               "en": re.compile(r"\b(?:merchant|shopkeeper|trader|peddler|vendor|seller|dealer)s?\b", re.I)}))
#: 名前と概要に人柄や年若さが書かれている人物は、極端な人物にしない（概要と食い違う）。
WILD_UNFIT = {
    "ja": re.compile(r"優し|穏やか|温厚|温和|誠実|実直|真面目|忠実|落ち着|面倒見|親切|気弱|内気|臆病|寡黙|無口|冷静|冷酷|冷徹|陽気|"
                     r"明るい|頑固|厳格|慎重|性格|子ども|子供|少年|少女|幼|赤ん坊|十代"),
    "en": re.compile(r"\b(?:kind|gentle|calm|honest|loyal|sincere|earnest|composed|timid|shy|quiet|taciturn|stoic|cold|cruel|"
                     r"cheerful|friendly|stubborn|strict|cautious|personality|child|boy|girl|kid|teen\w*|young)\b", re.I)}
#: 名前と概要に不幸な過去や後ろ暗さが書かれている人物は、平穏な来歴にしない（概要と食い違う）。
CALM_UNFIT = {
    "ja": re.compile(r"復讐|復讎|仇|敵討|追われ|逃げ|逃れ|逃亡|亡命|没落|落ちぶれ|滅び|滅ん|滅ぼ|失っ|失い|失踪|喪|亡く|亡き|殺|死ん|孤児|捨てられ|"
                     r"売られ|奴隷|囚人|罪|前科|脱獄|呪|裏切|借金|貧し|貧民|難民|追放|孤独|悲|憎|恨|絶望|闇|裏社会|裏稼業|密か|正体|冷酷|冷徹|残忍|残虐|狂"),
    "en": re.compile(r"\b(?:reveng\w*|aveng\w*|veng\w*|fugitive|flee\w*|fled|escap\w*|exile\w*|fallen|ruin\w*|destroyed|lost|orphan\w*|abandon\w*|"
                     r"sold|slave\w*|prison\w*|convict\w*|crim\w*|curse\w*|betray\w*|debts?|poor|poverty|refugee|banish\w*|lonely|grie\w*|hat(?:e|es|red)|"
                     r"despair\w*|murder\w*|kill\w*|dead|died|death|secret\w*|cruel\w*|cold|ruthless|mad)\b", re.I)}
#: 町生成の印 `(見出し, 町のデータの行)`。
MARKS_TOWN = {"ja": (MARK_TOWN, MARK_TOWN_DATA), "en": ("[NPC Generation Elements]", "settlement_name:")}
MARKS_PLAYER = {"ja": MARK_PLAYER,
                "en": ("one player character", "at random", "Talent points available this time")}
#: 町の人物の呼び方 `(必須施設の主, 住民, 冒険者, それ以外の施設の主)`。必須施設の主は `{label}`（TOWN_OWNERS の日本語）と `{kind}`（種別）。
#: 英語は `{label}` を使わないので訳の表（埋め所が原文と同じ決まり）に載らない。組の表のまま `t.pick` で引く
#: （表に無い言語は英語。前の版は日本語に落ちていた）。
TOWN_ROLE_FORMATS = {"ja": ("{label}({kind})の owner", "residents の{}人目", "adventurers の{}人目",
                            "・".join(OTHER_KINDS) + " の施設のうち{}つ目の owner（あれば）"),
                     "en": ("owner of the {kind}", "person {} in residents", "person {} in adventurers",
                            "owner of facility no. {} among " + ", ".join(OTHER_KINDS) + " (if any)")}
#: 裏の事務所の主の呼び方。裏の顔を付ける時だけ、ほかの施設と分けて名指しする。
UNDERWORLD_ROLE = {"ja": "underworld_office の owner（あれば）", "en": "owner of the underworld_office (if any)"}
#: 口調の決まりが書いてある人物には、話し方の癖を足さない。
FIXED_SPEECH = {"ja": re.compile(r"一人称|二人称|口調|語尾|話し方|敬語"),
                "en": re.compile(r"first[- ]person|speech|speaks|tone of voice|manner of speaking", re.I)}
#: 句の繋ぎ `(間, 終わり)`。同じ「。」が英語では間と終わりで違うので、組の表のまま `t.pick` で引く。
JOINERS = {"ja": ("。", "。"), "en": (". ", ".")}
#: 同じ物を指す軸の名前に含まれる語（`cluster`）。表の軸の名前で見るので言語を分けない。
KIN_WORDS = ("髪", "hair")

RNG = random.Random()


def heads(lang):
    """足す見出し `(単体と主人公, 町)` の、言語 `lang` の形。種が付いた本文を見分ける印にも使う。"""
    return t(HEAD_SINGLE, _lang=lang), t(HEAD_TOWN, _lang=lang)


def foots(lang):
    """添え書き `(単体, 主人公, 町)` の、言語 `lang` の形。

    日本語は前と同じ字（`FOOT_SINGLE` / `FOOT_PLAYER` / `FOOT_TOWN`）。
    ほかの言語は前と後ろと `FOOT_FIT` を lang/ の表から引いて空白1つでつなぎ、`FOOT_TOWN_LANG` を挟まない。
    """
    if lang == t.source:
        return FOOT_SINGLE, FOOT_PLAYER, FOOT_TOWN
    fit = t(FOOT_FIT, _lang=lang)
    return (t(FOOT_SINGLE_HEAD, _lang=lang) + " " + fit,
            t(FOOT_PLAYER_HEAD, _lang=lang) + " " + fit + " " + t(FOOT_PLAYER_TAIL, _lang=lang),
            t(FOOT_TOWN_HEAD, _lang=lang) + " " + fit + " " + t(FOOT_TOWN_TAIL, _lang=lang))


# ================================================================== 表を読む

def seed_file_names(lang=None):
    """表の言語 `lang` で探すファイル名の組 `[(手元, 同梱), ...]`。先頭ほど優先。省けば日本語の組だけ。

    `SEEDS_FILE_NAMES` に無い言語（日本語を除く）は英語の組を先に探す（前の版は日本語の組だけだった）。
    """
    if lang in SEEDS_FILE_NAMES:
        names = [SEEDS_FILE_NAMES[lang]]
    elif lang and lang != t.source:
        names = [SEEDS_FILE_NAMES["en"]]
    else:
        names = []
    return names + [(SEEDS_FILE_NAME, DEFAULT_SEEDS_FILE_NAME)]


def seeds_path(mod_dir, lang=None):
    """手元の表が在ればそれ、無ければ同梱。どちらも無ければ None。

    `lang` は表の言語。省けば日本語の表（前の版と同じ）。
    その言語の表（`SEEDS_FILE_NAMES`）が手元にも同梱にも無ければ、日本語の表へ落ちる。
    """
    if not mod_dir:
        return None
    for user_name, bundled_name in seed_file_names(lang):
        user = os.path.join(mod_dir, user_name)
        if os.path.isfile(user):
            return user
        bundled = os.path.join(mod_dir, bundled_name)
        if os.path.isfile(bundled):
            return bundled
    return None


def bundled_path_of(mod_dir, path):
    """`path`（手元か同梱の表）と同じ言語の同梱の表のパス。表のファイルでなければ None。"""
    if not mod_dir or not path:
        return None
    name = os.path.basename(path)
    for lang in list(SEEDS_FILE_NAMES) + [None]:
        user_name, bundled_name = seed_file_names(lang)[0]
        if name in (user_name, bundled_name):
            return os.path.join(mod_dir, bundled_name)
    return None


def usable(value, limit=None):
    """表の1句として使える文字列か。`limit` は字数の上限（省けば `PHRASE_LIMIT`）。"""
    if not isinstance(value, str):
        return False
    got = value.strip()
    return bool(got) and len(got) <= (PHRASE_LIMIT if limit is None else limit) and not any(
        ord(ch) < 0x20 or ch in "=\n" for ch in got)


def read_seeds(path, lang=None):
    """表を読む。`{section: [(軸名, [句, ...], 付く割合), ...]}`。読めなければ全部空。

    軸は `["句", ...]` か `{"chance": 25, "rows": ["句", ...], "drops": {"句": ["軸名", ...]}}`。
    `chance` はその軸が人物ごとに付く割合（省くと 100）。
    `drops` は「この句を引いたら、後ろに来る軸のうちこれらは付けない」
    （「髪は短く刈っている」を引いたら「髪型」を省く、のように矛盾する組を避ける。
    節をまたいでもよい: 「まだ子ども」で来歴の「家族」を省く）。
    `weights` は役ごとの句の出やすさ（`{"weights": {"guild": {"五十路を過ぎている": 8}}}`）。書いていない句は 1、0 なら出ない。
    役は `not_for` の役か、町の施設の種別（`TOWN_OWNERS` の鍵と `underworld`）。種別の方を先に見る。
    `dark` と `calm` は、平穏な来歴の人物が引かない句（`rows` の中の句）と、その人物だけが引く句（`rows` に無い句）。
    `not_for` は「この役の人物にはこれらの句を出さない」
    （`{"not_for": {"owner": ["まだ子どもと言ってよい年頃"]}}` で、施設の主に子どもを出さない）。
    句の並びの代わりに `true` を書くと、その役にはその軸ごと付けない
    （単体生成は概要に年齢が書かれているので、年齢の軸を渡すと食い違う）。
    役は `owner`（町の必須施設の主）/ `resident` / `adventurer` / `single`（単体生成）/
    `player`（さいころの主人公）。
    知らない鍵は無視する。軸の名前は表示に使わない（並びの順と `drops` の宛先にだけ使う）。
    句の重複は1度だけ数える。`drops` は `tables["_drops"][section][(軸名, 句)]`、
    `dark` と `calm` は `tables["_dark"][section][軸名]` と `tables["_calm"][section][軸名]`、
    `weights` は `tables["_weights"][section][軸名][役]`、`not_for` は `tables["_not_for"][section][軸名][役]` に入る。`not_for` に書かれていた役は `tables["_roles"]`。
    `lang` は1句の上限（`PHRASE_LIMITS`）を引く言語。省けば `llm.prompt_language()`。表に無い言語は英語の上限
    （前の版は日本語の上限だった）。
    """
    limit = t.pick(PHRASE_LIMITS, _lang=lang or llm.prompt_language())
    empty = {section: [] for section in SECTIONS}
    if not path:
        return empty
    # 手で直す表なので BOM 付きも読む。在るのに読めなければローダが modloader.log に残す（read_json）。
    data = read_json(path)
    if not isinstance(data, dict):
        return empty
    tables = {"_drops": {section: {} for section in SECTIONS},
              "_not_for": {section: {} for section in SECTIONS},
              "_dark": {section: {} for section in SECTIONS},
              "_calm": {section: {} for section in SECTIONS},
              "_weights": {section: {} for section in SECTIONS},
              "_roles": set()}
    for section in SECTIONS:
        axes = []
        block = data.get(section)
        if isinstance(block, dict):
            for axis, rows in block.items():
                chance = 100
                drops = {}
                not_for = {}
                dark = calm = weights = None
                if isinstance(rows, dict):
                    weights = rows.get("weights")
                    dark, calm = rows.get("dark"), rows.get("calm")
                    chance = rows.get("chance", 100)
                    drops = rows.get("drops") if isinstance(rows.get("drops"), dict) else {}
                    not_for = rows.get("not_for") if isinstance(rows.get("not_for"), dict) else {}
                    rows = rows.get("rows")
                    if not isinstance(chance, (int, float)) or isinstance(chance, bool):
                        chance = 100
                    chance = max(0, min(100, int(chance)))
                if not isinstance(rows, list):
                    continue
                picked, seen = [], set()
                for row in rows:
                    got = row.strip() if isinstance(row, str) else row
                    if usable(got, limit) and got not in seen:
                        seen.add(got)
                        picked.append(got)
                if picked:
                    axes.append((str(axis), picked, chance))
                    # 空の並びでも「書いた」とみなす（`inherit_calm`）
                    if isinstance(dark, list):
                        tables["_dark"][section][str(axis)] = {row for row in dark if isinstance(row, str) and row in picked}
                    if isinstance(calm, list):
                        calm = tables["_calm"][section][str(axis)] = list(dict.fromkeys(
                            row.strip() for row in calm if usable(row, limit) and row.strip() not in seen))
                        picked = picked + calm              # `drops` と `not_for` は平穏な句にも書ける
                    for row, targets in drops.items():
                        if row in picked and isinstance(targets, list):
                            tables["_drops"][section][(str(axis), row)] = [
                                str(t) for t in targets if isinstance(t, str)]
                    for role, table in (weights.items() if isinstance(weights, dict) else ()):
                        if isinstance(table, dict):
                            tables["_weights"][section].setdefault(str(axis), {})[str(role)] = {
                                row: max(0, weight) for row, weight in table.items()
                                if row in picked and isinstance(weight, (int, float)) and not isinstance(weight, bool)}
                    for role, banned in not_for.items():
                        tables["_roles"].add(str(role))     # 空の並びでも「書いた」とみなす（`inherit_role_limits`）
                        if banned is True or banned == "*":
                            tables["_not_for"][section].setdefault(str(axis), {})[str(role)] = "*"
                        elif isinstance(banned, list):
                            got = {b for b in banned if isinstance(b, str) and b in picked}
                            if got:
                                tables["_not_for"][section].setdefault(str(axis), {})[str(role)] = got
        tables[section] = axes
    return tables


def mentions_role(tables, role):
    """表のどこかの `not_for` に、その役を書いているか（空の並びで書いたものも数える）。"""
    return role in (tables.get("_roles") or ())


def inherit_role_limits(tables, bundled, role):
    """`role` を一度も書いていない手元の表に、同梱の表のその役の `not_for` を、同じ名前の軸にだけ当てる。

    `player`（ランダムで作る主人公）の指定を持たない古い同梱の表を書き換えて
    `seeds.json` として使っていると、主人公に年齢の軸が付き、143 の年齢と食い違う。
    当てた軸の名前を返す（`"節/軸"`）。手元の表が `role` を書いていれば何もしない（手元の表どおり）。
    """
    if mentions_role(tables, role):
        return []
    done = []
    for section in SECTIONS:
        names = {axis: set(rows) for axis, rows, _chance in tables.get(section) or []}
        source = ((bundled.get("_not_for") or {}).get(section) or {})
        for axis, roles in source.items():
            banned = roles.get(role)
            if axis not in names or not banned:
                continue
            if banned != "*":
                banned = {row for row in banned if row in names[axis]}
                if not banned:
                    continue
            tables.setdefault("_not_for", {}).setdefault(section, {}).setdefault(axis, {})[role] = banned
            done.append("{}/{}".format(section, axis))
    return done


def inherit_calm(tables, bundled):
    """`dark` も `calm` も書いていない手元の表に、同梱の表のものを、同じ名前の軸にだけ当てる。当てた軸の名前を返す。

    当てないと、前の版の表を写して使っている間は、平穏な来歴の人物にも暗い句が付く。
    """
    if any((tables.get(key) or {}).get(section) for key in ("_dark", "_calm") for section in SECTIONS):
        return []
    done = []
    for section in SECTIONS:
        for axis, rows, _chance in tables.get(section) or []:
            dark = bundled["_dark"][section].get(axis, set()) & set(rows) if "_dark" in bundled else set()
            calm = [row for row in bundled["_calm"][section].get(axis, ()) if row not in rows] if "_calm" in bundled else []
            if dark:
                tables["_dark"][section][axis] = dark
            if calm:
                tables["_calm"][section][axis] = calm
            if dark or calm:
                done.append("{}/{}".format(section, axis))
    return done


def inherit_weights(tables, bundled):
    """`weights` を一度も書いていない手元の表に、同梱の表のものを、同じ名前の軸にだけ当てる。当てた軸の名前を返す。"""
    if any((tables.get("_weights") or {}).values()):
        return []
    done = []
    for section in SECTIONS:
        for axis, _rows, _chance in tables.get(section) or []:
            weights = ((bundled.get("_weights") or {}).get(section) or {}).get(axis)
            if weights:
                tables["_weights"][section][axis] = weights
                done.append("{}/{}".format(section, axis))
    return done


def calm_tables(tables):
    """平穏な来歴の人物が引く表の写し。暗い句を除き、平穏な句を足す。句の残らない軸は付けない。"""
    got = dict(tables)
    for section in SECTIONS:
        dark, calm = ((tables.get(key) or {}).get(section) or {} for key in ("_dark", "_calm"))
        rows = [(axis, [row for row in rows if row not in dark.get(axis, ())] + list(calm.get(axis, ())), chance)
                for axis, rows, chance in tables.get(section) or []]
        got[section] = [axis for axis in rows if axis[1]]
    return got


def table_size(tables):
    """`(軸の数, 句の数)`。空の判定と記録用。"""
    axes = sum(len(tables.get(section) or []) for section in SECTIONS)
    phrases = sum(len(rows) for section in SECTIONS
                  for _axis, rows, _chance in (tables.get(section) or []))
    return axes, phrases


class SeedFile(object):
    """表のファイル。変わっていたら読み直す（ゲームを止めずに編める）。"""

    def __init__(self, mod_dir, report):
        self.mod_dir = mod_dir
        self.report = report
        self.path = None
        self.stamp = None
        self.tables = {section: [] for section in SECTIONS}
        self.lock = threading.Lock()

    def current(self, lang=None):
        """今の表。`lang` は表の言語（省けば日本語の表）。言語が変わって読むファイルが替われば読み直す。"""
        with self.lock:
            self._reload_if_changed(lang)
            return self.tables

    def _reload_if_changed(self, lang=None):
        path = seeds_path(self.mod_dir, lang)
        try:
            stamp = os.stat(path).st_mtime if path else None
        except OSError:
            stamp = None
        if path == self.path and stamp == self.stamp:
            return
        self.path = path
        self.stamp = stamp
        self.tables = read_seeds(path, lang)
        bundled = bundled_path_of(self.mod_dir, path)
        if path and bundled and os.path.normcase(path) != os.path.normcase(bundled):
            base = read_seeds(bundled, lang)
            shared = inherit_calm(self.tables, base)
            if shared:
                self.report("[TABLE] {} に平穏な句と暗い句の区別が無い。同梱の表の区別を同じ名前の軸に当てた: {}".format(
                    os.path.basename(path), ", ".join(shared)))
            weighted = inherit_weights(self.tables, base)
            if weighted:
                self.report("[TABLE] {} に役ごとの出やすさの指定が無い。同梱の表の指定を同じ名前の軸に当てた: {}".format(
                    os.path.basename(path), ", ".join(weighted)))
            inherited = inherit_role_limits(self.tables, base, "player")
            if inherited:
                self.report("[TABLE] {} に主人公（player）の指定が無い。同梱の表の指定を同じ名前の軸に当てた: {}".format(
                    os.path.basename(path), ", ".join(inherited)))
        axes, phrases = table_size(self.tables)
        if not path:
            self.report("[TABLE] 表が無い（{} も {} も無い）。何も足さない".format(
                SEEDS_FILE_NAME, DEFAULT_SEEDS_FILE_NAME))
        elif not axes:
            self.report("[TABLE] {} が読めないか空。何も足さない".format(
                os.path.basename(path)))
        else:
            self.report("[TABLE] {} を読んだ: {}軸 {}句".format(
                os.path.basename(path), axes, phrases))


# ================================================================== 種を組む

def pick_axes(axes, count, rng):
    """軸の並びから `count` 本を順を混ぜて選ぶ。付く割合を持つ軸は先に抽選する。

    割合の抽選を先にするのは、外れた軸のぶん本数が減らないようにするため
    （`count` は「渡す本数の上限」で、割合で外れた軸は最初から無かったことになる）。
    """
    if count <= 0 or not axes:
        return []
    order = [axis for axis in axes
             if axis[2] >= 100 or (axis[2] > 0 and rng.randrange(100) < axis[2])]
    rng.shuffle(order)
    return cluster(order[:count], axes)


def cluster(picked, axes):
    """同じ物を指す軸（名前に「髪」か「hair」を含む: 髪色・長さ・髪型）は隣り合わせにする。

    順を混ぜたまま散らばると「髪を片側に流している。三十路に見える。濃い茶色の髪。」のように
    読みにくい文になる。最初に出た位置へ表の順で寄せる。
    """
    kin = [axis for axis in picked if any(word in axis[0].lower() for word in KIN_WORDS)]
    if len(kin) < 2:
        return picked
    rank = {axis[0]: index for index, axis in enumerate(axes)}
    kin.sort(key=lambda axis: rank.get(axis[0], 0))
    first = min(picked.index(axis) for axis in kin)
    rest = [axis for axis in picked if axis not in kin]
    return rest[:first] + kin + rest[first:]


def compose_person(tables, rng, *, look_axes=None, personality_axes=None,
                   description_axes=None, role=None, lang=None, place=None):
    """人物1人ぶんの決まりごとを、句点で繋いだ1本の文にする。空なら ""。

    引き方は `draw_person`。
    繋ぎ方は `lang`（省けば `llm.prompt_language()`）の `JOINERS`。表に無い言語は英語の繋ぎ。

    鍵=値の形にしない（本文に写る）。軸の名前も載せない。
    """
    return join_phrases([row for _axis, row in draw_person(
        tables, rng, look_axes=look_axes, personality_axes=personality_axes,
        description_axes=description_axes, role=role, place=place)], lang)


def join_phrases(phrases, lang=None):
    between, end = t.pick(JOINERS, _lang=lang or llm.prompt_language())
    return between.join(phrases) + (end if phrases else "")


def draw_row(rows, weights, rng):
    """句を1つ引く。`weights`（句 → 出やすさ）に無い句は 1。全部 0 なら、出やすさを見ずに引く。"""
    numbers = [weights.get(row, 1) for row in rows] if weights else []
    return rng.choices(rows, numbers)[0] if any(numbers) else rng.choice(rows)


def draw_person(tables, rng, *, look_axes=None, personality_axes=None, description_axes=None, role=None, place=None):
    """人物1人ぶんの句を引く。`[(軸の名前, 句), ...]`。

    外見 → 性格 → 来歴の順は固定で、それぞれの中の順だけ混ぜる
    （外見が先に来るほうが look_description に落ちやすい）。
    `drops` は**後ろに来る軸にだけ**効く（髪は表の順に寄せるので長さ → 髪型の順になる）。
    節はまたぐ（外見の「まだ子ども」で来歴の「家族」を省ける）。
    `role` を渡すと、表の `not_for` でその役に出さないとした句を引かない
    （句が全部消えた軸は付けない）。
    `place`（町の人物の鍵）と `role` で、表の `weights`（句の出やすさ）を引く。
    """
    counts = (("look", LOOK_AXES if look_axes is None else look_axes),
              ("personality", PERSONALITY_AXES if personality_axes is None else personality_axes),
              ("description", DESCRIPTION_AXES if description_axes is None else description_axes))
    phrases = []
    drops_of = tables.get("_drops") or {}
    not_for = tables.get("_not_for") or {}
    dropped = set()          # 人物1人の間ずっと効く（節をまたぐ。年齢 → 家族など）
    for section, count in counts:
        for axis, rows, _chance in pick_axes(tables.get(section) or [], count, rng):
            if axis in dropped:
                continue
            banned = ((not_for.get(section) or {}).get(axis) or {}).get(role) if role else None
            if banned == "*":
                continue
            if banned:
                rows = [r for r in rows if r not in banned]
                if not rows:
                    continue
            weights = ((tables.get("_weights") or {}).get(section) or {}).get(axis) or {}
            row = draw_row(rows, weights.get(place) or weights.get(role), rng)
            phrases.append((axis, row))
            dropped.update((drops_of.get(section) or {}).get((axis, row), ()))
    return phrases


def planned_line(tables, table, plan, rng, *, look_axes=None, personality_axes=None, description_axes=None,
                 role=None, lang=None, fit=None, used=None, place=None):
    """裏の顔（`twists.Plan`）を持つ人物1人ぶんの文。`compose_person` の後ろに「必ず書く」句を足した形。

    性格と来歴の本数は、足した句の分だけ減らす（少なくとも1本は残す）。
    性格に書かせる軸（隠し事）は `plan.personality` へ移す。紹介文は遊ぶ側が最初に読むため。
    移した句は `used`（同じ町で引いた句の集合）に足し、次の人物には引かない。
    """
    fit = fit or (lambda value: value)
    lang = lang or llm.prompt_language()
    used = set() if used is None else used
    left = lambda count, used: max(1, count - used) if count > 0 else 0       # noqa: E731
    drawn = draw_person(
        twist_rules.trim(calm_tables(tables) if plan.calm else tables, table, plan, used), rng, look_axes=look_axes, role=role, place=place,
        personality_axes=left(PERSONALITY_AXES if personality_axes is None else personality_axes, len(plan.personality)),
        description_axes=left(DESCRIPTION_AXES if description_axes is None else description_axes, len(plan.description)))
    look = {row[0] for row in tables.get("look") or ()}
    phrases = []
    if plan.species:
        phrases.append(t(SPECIES, _lang=lang, name=plan.species["name"]))
        if plan.species.get("adult"):
            phrases.append(t(ADULT, _lang=lang))
    for axis, row in drawn:
        if axis in table["to_personality"]:
            used.add(row)
            plan.personality.append(fit(row))
        else:
            phrases.append(fit(row))
            if axis not in look:
                plan.hints.append(fit(row))
    parts = [join_phrases(phrases, lang)]
    for text, rows in ((MUST_DESCRIPTION, plan.description), (MUST_PERSONALITY, plan.personality)):
        if rows:
            parts.append(t(text, _lang=lang, phrases=join_phrases(rows, lang)))
    return " ".join(part for part in parts if part)


def wants_seed(rng, chance=None):
    chance = SEED_CHANCE if chance is None else chance
    if chance <= 0:
        return False
    if chance >= 100:
        return True
    return rng.randrange(100) < chance


def other_owner_count(text, limit=None):
    """町の本文から、必須施設以外の主に渡す種の数。規模が読めなければ上限のまま。"""
    limit = max(0, TOWN_OTHER_OWNERS if limit is None else limit)
    found = TOWN_SIZE.search(text or "")
    return min(limit, OTHER_OWNERS_BY_SIZE.get(found.group(1).lower(), limit)) if found else limit


def town_roles(residents=0, adventurers=None, lang=None, others=None, underworld=False):
    """町で名指しする人物の呼び方。`[(鍵, 呼び方), ...]`。

    `others` は必須施設以外の主の人数（省けば設定の上限）。
    `residents`（町の返答の住人）は既定で名指ししない。ゲームは住人をワールドに入れないので
    （GAME.md §2.9）、句を付けてもプロンプトと思考が長くなるだけになる（VERIFICATION.md §3.178）。
    `underworld` なら、そのうちの1人を裏の事務所の主（鍵は `underworld`）として分けて名指しする。

    呼び方は `lang`（省けば `llm.prompt_language()`）の `TOWN_ROLE_FORMATS`。表に無い言語は英語。
    """
    adventurers = TOWN_ADVENTURERS if adventurers is None else adventurers
    others = TOWN_OTHER_OWNERS if others is None else others
    owner, resident, adventurer, other = t.pick(TOWN_ROLE_FORMATS, _lang=lang or llm.prompt_language())
    roles = [(kind, owner.format(label=label, kind=kind)) for kind, label in TOWN_OWNERS]
    if underworld and others > 0:
        roles.append(("underworld", t.pick(UNDERWORLD_ROLE, _lang=lang or llm.prompt_language())))
        others -= 1
        for sep in ("・", ", "):
            other = other.replace("underworld_office" + sep, "")
    roles += [("other{}".format(i), other.format(i))
              for i in range(1, max(0, others) + 1)]
    roles += [("resident{}".format(i), resident.format(i))
              for i in range(1, max(0, residents) + 1)]
    roles += [("adventurer{}".format(i), adventurer.format(i))
              for i in range(1, max(0, adventurers) + 1)]
    return roles


def role_class(key):
    """役の鍵 → 表の `not_for` で使う役の名（owner / resident / adventurer / single）。"""
    if key.startswith("resident"):
        return "resident"
    if key.startswith("adventurer"):
        return "adventurer"
    return "owner"


# ================================================================== 見分けと差し込み

def classify(texts, lang=None):
    """1回の推論の本文の並びから、対象の種類と user 本文の位置を返す。無ければ None。

    `("single", index)` / `("town", index)` / `("player", index)`。
    既に種が付いている（同じ本文が2度通った）ときも None。
    `lang` は印を引く言語（省けば `llm.prompt_language()`）。表に無い言語は None。
    """
    marks_single = llm.for_language(MARKS_SINGLE, lang)
    marks_town = llm.for_language(MARKS_TOWN, lang)
    marks_player = llm.for_language(MARKS_PLAYER, lang)
    not_single = llm.for_language(NOT_SINGLE, lang) or ()
    if not (marks_single and marks_town and marks_player):
        return None
    seeded = heads(lang or llm.prompt_language())
    mark_single, mark_name, mark_summary = marks_single
    mark_town, mark_town_data = marks_town
    joined = "\n".join(texts)
    if any(head in joined for head in seeded):
        return None
    for index, text in enumerate(texts):
        if all(word in text for word in marks_player):
            return "player", index
    if not any(word in joined for word in not_single):
        for index, text in enumerate(texts):
            start = text.find(mark_single)
            if start < 0:
                continue
            block = text[start:]
            if mark_name in block and mark_summary in block:
                return "single", index
    if mark_town in joined:
        for index, text in enumerate(texts):
            if mark_town in text and mark_town_data in text:
                return "town", index
    return None


def find_word(subject, words):
    """`words`（語の並びか、正規表現）で `subject` を探し、見つかった語を返す。無ければ None。

    語の並びは並びの順に部分一致で見る（前の版と同じ）。正規表現は最初に当たった所を返す。
    """
    if hasattr(words, "search"):
        found = words.search(subject)
        return found.group(0) if found else None
    for word in words or ():
        if word in subject:
            return word
    return None


def subject_word(text, words, lang=None):
    """単体生成の本文の名前と概要の行から、言語ごとの語の表 `words` の語を探して返す。無ければ None。

    `lang` は印と語を引く言語（省けば `llm.prompt_language()`）。表に無い言語は None。
    """
    marks = llm.for_language(MARKS_SINGLE, lang)
    if not marks:
        return None
    mark_single, mark_name, mark_summary = marks
    start = text.find(mark_single)
    if start < 0:
        return None
    subject = " ".join(line.strip() for line in text[start:].splitlines()
                       if line.strip().startswith((mark_name, mark_summary)))
    return find_word(subject, t.pick(words, _lang=lang or llm.prompt_language()))


def non_human_word(text, lang=None):
    """単体生成の名前と概要にある、人でない存在を指す語。無ければ None。"""
    return subject_word(text, NON_HUMAN, lang)


def duty_word(text, lang=None):
    """単体生成の名前と概要にある、人を支配する側か裏社会の人物を指す語。無ければ None。"""
    return subject_word(text, DUTY_WORDS, lang)


def work_role(text, lang=None):
    """単体生成の人物に向き合い方の句を引く役（`twists.WORK_ROLES`）。人柄や年若さが書かれていて句と食い違うなら None。"""
    if subject_word(text, WILD_UNFIT, lang):
        return None
    if subject_word(text, GUILD_WORDS, lang):
        return "guild"
    found = duty_word(text, lang)
    if found:
        return "outlaw" if find_word(found, t.pick(OUTLAW_WORDS, _lang=lang or llm.prompt_language())) else "office"
    return next((role for role, words in WORK_WORDS if subject_word(text, words, lang)), "any")


def calm_fits(text, lang=None):
    """単体生成の人物を平穏な来歴にしてよいか。概要に不幸な過去や後ろ暗さがあるか、裏社会の人物なら False。"""
    if subject_word(text, CALM_UNFIT, lang):
        return False
    found = duty_word(text, lang)
    return not (found and find_word(found, t.pick(OUTLAW_WORDS, _lang=lang or llm.prompt_language())))


def wild_role(text, lang=None):
    """単体生成の人物を極端な人物にする時の役。人柄や年若さが書かれていて合わないなら None。"""
    if subject_word(text, WILD_UNFIT, lang):
        return None
    for role, words in WILD_ROLE_WORDS:
        if subject_word(text, words, lang):
            return role
    return "office" if duty_word(text, lang) else "any"


def skipped_word(texts, lang=None):
    """単体生成なのに人でないので種を付けない回なら、その語。記録用。"""
    found = classify(texts, lang)
    if found is None or found[0] != "single":
        return None
    return non_human_word(texts[found[1]], lang)


def add_foot(foot, more, lang=None):
    """添え書きに文を足す。日本語はそのまま、ほかの言語は空白1つでつなぐ（`foots` と同じ）。"""
    if not more:
        return foot
    return foot + ("" if (lang or llm.prompt_language()) == t.source else " ") + more


def twist_foot(plans, fit, lang=None, single=False):
    """裏の顔と住人の種類についての添え書き。どちらも付いていなければ ""。"""
    lang = lang or llm.prompt_language()
    rows = []
    if any(plan.personality or plan.description for plan in plans.values()):
        rows.append(t(FOOT_TWIST, _lang=lang))
        if any(plan.odd for plan in plans.values()):
            rows.append(t(FOOT_UNAWARE, _lang=lang))
    rows += [t(FOOT_WILD, _lang=lang, who=plan.label or t(THIS_PERSON, _lang=lang)) for plan in plans.values() if plan.wild]
    if single and fit.kinds:
        rows.append(t(FOOT_SINGLE_KINDS, _lang=lang, kinds=("、" if lang == t.source else ", ").join(
            kind["name"] for kind in fit.kinds)))
    if rows or any(plan.species for plan in plans.values()):
        rows.append(t(FOOT_WORLD, _lang=lang))
    return ("" if lang == t.source else " ").join(rows)


def inject(texts, tables, rng=None, *, chance=None, residents=0, adventurers=None, other_owners=None,
           look_axes=None, personality_axes=None, description_axes=None, lang=None,
           table=None, fit=None, scale=100, plans=None, duty=0, wild=0, work=0, calm=0):
    """本文の並びに種を足す。`(新しい並び or None, 付けた種の [(呼び方, 文)])`。

    変えないときは None（ローダの `rewrite` の約束）。
    `table`（`twists.read` の表）を渡すと、町と単体の人物に裏の顔と住人の種類も付ける（主人公には付けない）。
    `fit` はワールドに合わせた表（`worldfit.Fit`）、`scale` は裏の顔の多さ、
    `duty` は支配する側と裏社会の人物に立場の句を付ける割合（%）、`wild` は極端な人物の多さ（%。100 で表の割合）、
    `work` は人と仕事への向き合い方を付ける割合（%）、`calm` は平穏な来歴にする割合（%。主人公にも効く）。
    付けたものは `plans`（辞書）に `{人物の鍵: twists.Plan}` で入る（返答の後の書き足しに使う）。
    `lang` は印・見出し・添え書き・呼び方を引く言語（省けば `llm.prompt_language()`）。
    """
    rng = RNG if rng is None else rng
    found = classify(texts, lang)
    if found is None:
        return None, []
    kind, index = found
    if not any(tables.get(section) for section in SECTIONS):
        return None, []
    head_single, head_town = heads(lang or llm.prompt_language())
    foot_single, foot_player, foot_town = foots(lang or llm.prompt_language())
    compose = lambda role, calm=calm, place=None: compose_person(       # noqa: E731
        calm_tables(tables) if calm > 0 and rng.random() * 100 < calm else tables, rng, look_axes=look_axes, personality_axes=personality_axes,
        description_axes=description_axes, role=role, lang=lang, place=place)
    fit = worldfit.Fit() if fit is None else fit
    used = set()

    def planned(key, plan, role):
        if plans is not None:
            plans[key] = plan
        return planned_line(tables, table, plan, rng, look_axes=look_axes, personality_axes=personality_axes,
                            description_axes=description_axes, role=role, lang=lang, fit=fit, used=used, place=key)

    seeds = []
    if kind == "single":
        if non_human_word(texts[index], lang):
            return None, []
        if wants_seed(rng, chance):
            ease = calm if calm > 0 and calm_fits(texts[index], lang) else 0
            if table is None:
                line = compose("single", ease)
            else:
                extreme = None
                if wild > 0 and rng.random() * 100 < table["rates"]["wild_single"] * wild / 100.0:
                    role = wild_role(texts[index], lang)
                    extreme = role and twist_rules.draw_wild(table, rng, role)
                plan = twist_rules.plan_person(table, twist_rules.Deck(table, rng), rng, role="single",
                                               scale=scale, mature=fit.mature, fit=fit,
                                               duty=duty if duty_word(texts[index], lang) else 0, wild=extreme,
                                               job=work_role(texts[index], lang) if work > 0 else None, work=work, calm=ease)
                line = planned("single", plan, "single")
                foot_single = add_foot(foot_single, twist_foot({"single": plan}, fit, lang, single=True), lang)
            if line:
                seeds.append(("この人物", line))
        if not seeds:
            return None, []
        block = "{}\n{}\n{}\n".format(head_single, seeds[0][1], foot_single)
    elif kind == "player":
        if wants_seed(rng, chance):
            line = compose("player")
            if line:
                seeds.append(("主人公", line))
        if not seeds:
            return None, []
        block = "{}\n{}\n{}\n".format(head_single, seeds[0][1], foot_player)
    else:
        roles = [row for row in town_roles(residents, adventurers, lang, other_owner_count(texts[index], other_owners),
                                           underworld=table is not None and scale > 0) if wants_seed(rng, chance)]
        town = {} if table is None else twist_rules.plan_town(
            table, [(key, label, key if key == "underworld" else role_class(key)) for key, label in roles], rng,
            scale=scale, kinds=fit.kinds, mature=fit.mature, fit=fit, duty=dict.fromkeys(DUTY_OWNERS, duty),
            wild=table["rates"]["wild_town"] * wild / 100.0, places=WILD_PLACES, work=work, calm=calm,
            jobs={key: WORK_PLACES.get(key) or ("adventurer" if role_class(key) == "adventurer" else "any") for key, _label in roles},
            join=t.pick(JOINERS, _lang=lang or llm.prompt_language())[0])
        for key, label in roles:
            line = planned(key, town[key], role_class(key)) if key in town else compose(role_class(key), place=key)
            if line:
                seeds.append((label, line))
        if not seeds:
            return None, []
        if town:
            tail = t(FOOT_TOWN_TAIL, _lang=lang or llm.prompt_language())
            foot_town = add_foot(foot_town[:-len(tail)].rstrip(), twist_foot(town, fit, lang), lang)
            foot_town = add_foot(foot_town, tail, lang)
        block = "{}\n{}\n{}\n".format(
            head_town, foot_town,
            "\n".join("- {}: {}".format(label, line) for label, line in seeds))
    new_texts = list(texts)
    new_texts[index] = texts[index].rstrip("\n") + "\n" + block
    return new_texts, seeds


# ================================================================== 本体

class Tables(object):
    """裏の顔の表（`twists.default.json`）と、同梱の来歴の表。ファイルが変わっていたら読み直す。"""

    def __init__(self, mod_dir, report):
        self.mod_dir = mod_dir
        self.report = report
        self.lock = threading.Lock()
        self.kept = {}

    def _read(self, name, reader):
        path = os.path.join(self.mod_dir, name)
        try:
            stamp = os.stat(path).st_mtime
        except OSError:
            return None
        with self.lock:
            kept = self.kept.get(name)
            if kept is None or kept[0] != stamp:
                kept = self.kept[name] = (stamp, reader(path))
                if kept[1] is None:
                    self.report("[TABLE] {} が読めない".format(name))
            return kept[1]

    def twists(self, lang, bundled=False):
        """裏の顔の表。手元 → 同梱 → 日本語の順で探す。`bundled` なら同梱だけ。無ければ None。

        手元の表に、後から増えた節（`twists.ADDED_SECTIONS`）そのものが無ければ、同じ言語の同梱の表から補う。
        空の節を書いた表には補わない。
        """
        if not self.mod_dir:
            return None
        names = [] if lang == t.source else [twist_rules.FILE_NAMES.get(lang) or twist_rules.FILE_NAMES["en"]]
        for user_name, bundled_name in names + [(twist_rules.FILE_NAME, twist_rules.DEFAULT_FILE_NAME)]:
            for name in (bundled_name,) if bundled else (user_name, bundled_name):
                got = self._read(name, lambda path: twist_rules.read(path, lang))
                if got is not None:
                    if name == user_name and got["missing"]:
                        base = self._read(bundled_name, lambda path: twist_rules.read(path, lang)) or {}
                        got = dict(got, **{key: base[key] for section in got["missing"]
                                           for key in (section,) + twist_rules.ADDED_SECTIONS[section] if key in base})
                    return got
        return None

    def axes(self, lang):
        """ワールドに合わせて作り直す軸（同梱の表の句だけ）。"""
        seeds = None
        for _user, name in seed_file_names(lang) if self.mod_dir else ():
            seeds = self._read(name, lambda path: read_seeds(path, lang))
            if seeds is not None:
                break
        return worldfit.axes_of(self.twists(lang, bundled=True), seeds)


def summary(plans):
    """記録用の、誰に何が付いたか。"""
    rows = []
    for plan in plans.values():
        names = list(plan.kinds) + ([plan.species["name"]] if plan.species else [])
        if names:
            rows.append("{}={}".format(plan.label or "この人物", "+".join(names)))
    return " / ".join(rows)


def apply(ctx):
    log_path = ctx.out_path(LOG_BASENAME)
    # 表は MOD のフォルダの中。
    # `ctx.mod_dir` は apply() の外では None になるので、ここで控える。
    mod_dir = ctx.mod_dir
    owner = getattr(ctx, "mod_name", None) or "132_npc_variety"
    write = ctx.logger(LOG_BASENAME)
    seeds = SeedFile(mod_dir, write)
    extra = Tables(mod_dir, write)
    worlds = worldfit.WorldFit(ctx, state.process_store(STORE_ATTR, worldfit.new_store()), extra.axes,
                               lambda lang: twist_rules.LIMITS.get(lang, twist_rules.LIMITS["en"]), write)

    store = state.process_store(STORE_ATTR, worldfit.new_store())
    aging = ages.install(ctx, owner, lambda: MATCH_AGE, write, store)
    people_drafts = rewrite.install(ctx, store, lambda: REWRITE, write, aging)

    def world_of(kind, text, lang, app):
        """この頼みのワールドの表。概要は町ならプロンプトから、単体なら遊んでいるワールドから読む。

        町のプロンプトから読めない時は、遊んでいるワールドの表を使わない（一括生成では別のワールドの町を作る）。
        同梱の句で作り、遊んでいるワールドの概要は、子どもに見える句を引かないかの判断にだけ使う。
        """
        overview = worldfit.overview_of(text, lang) if kind == "town" else ""
        try:
            playing = ui.world_overview(app) if app is not None and not overview else ""
            if kind == "town" and not overview:
                write("[WORLD] 町のプロンプトから世界の概要を読めない。同梱の句で作る")
                return worldfit.Fit(None, playing)
            return worlds.fit(overview or playing, lang, app, enabled=WORLD_FIT, wait=kind == "town")
        except Exception:
            # ワールドの表のために NPC の生成を落とさない
            ctx.log_exc("npc variety: could not read the table for this world; using the bundled phrases")
            return worldfit.Fit(None, overview)

    def run(texts, site, lang, req=None):
        """1回の頼みの本文の並び（空でない本文だけ）に種を足した並び。変えなければ None。

        `lang` は印・表・足す文の言語（窓口の `p.lang`。前の版は `llm.prompt_language()` だった）。
        """
        tables = seeds.current(lang)
        found = classify(texts, lang)
        table, fit, plans = None, None, {}
        if found is not None and found[0] != "player" and not (found[0] == "single" and non_human_word(texts[found[1]], lang)):
            table = extra.twists(lang)
            if table is not None:
                fit = world_of(found[0], texts[found[1]], lang, getattr(req, "app", None))
                if TWIST_RATE <= 0 and DUTY_RATE <= 0 and WILD_RATE <= 0 and WORK_RATE <= 0 and not WORLD_FIT and not fit.mature:
                    table = None                # 前の版と同じプロンプト
        started = time.monotonic()
        new_texts, made = inject(texts, tables, lang=lang, table=table, fit=fit, scale=TWIST_RATE, plans=plans,
                                 duty=DUTY_RATE, wild=WILD_RATE, work=WORK_RATE, calm=CALM_RATE)
        if new_texts is None:
            word = skipped_word(texts, lang)
            if word and LOG_SEEDS:
                write("[SKIP] {} single | 人でない（{}）ので種を付けない".format(site, word))
            return None
        if req is not None and (plans or found[0] == "town"):
            req.memo[MEMO] = {"plans": plans, "lang": lang, "kind": found[0], "fit": fit}
        kind = {"この人物": "single", "主人公": "player"}.get(
            made[0][0], "town") if len(made) == 1 else "town"
        if LOG_SEEDS:
            write("[SEED] {} {} | {}人 ({:.1f}ms)".format(
                site, kind, len(made), (time.monotonic() - started) * 1000))
            for label, line in made:
                write("    {}: {}".format(label, line))
            if summary(plans):
                write("[TWIST] {}".format(summary(plans)))
        return new_texts

    def ask_age(texts, lang, req):
        """町と単体の返答の型に、人物の年齢の欄を足す（`ages.with_age`）。本文は変えない。"""
        found = classify(texts, lang) if MATCH_AGE else None
        if found is None or found[0] == "player" or getattr(req, "structure", None) is None:
            return
        if found[0] == "single" and non_human_word(texts[found[1]], lang):
            return
        try:
            req.structure = ages.with_age(req.structure, lang) or req.structure
        except Exception:
            ctx.log_exc("npc variety: could not add the age to the answer; it will be taken from the appearance")
        # 欄を足せなくても、生まれた時点の年齢は外見の年頃から決める
        req.memo[MEMO_AGE] = found[0]

    # 窓口の後の段（TECH.md §5.18）。本文は頼み全体で見分けるので、空でない本文を並びのまま `run` に渡す（`p.batch`）。
    window = prompts.window(owner, ctx, None, write=write, late=True)

    @window.edit
    def edit(p):
        if p.manager in worldfit.MANAGERS or p.manager == rewrite.MANAGER:
            return                              # 自分の頼み。世界の概要に印の語があっても触らない
        p.batch(lambda texts: ask_age(texts, p.lang, p.req) or run(texts, p.site, p.lang, p.req))

    @window.answer
    def answer(req):
        complete(req)
        kind, result = req.memo.get(MEMO_AGE), req.result
        if not kind or result is None or isinstance(result, str):
            return
        try:
            plans = (req.memo.get(MEMO) or {}).get("plans") or {}
            people = [("single", result)] if kind == "single" else twist_rules.town_people(
                result, dict(TOWN_OWNERS), "underworld" in plans)
            aging.remember([(person, bool(key in plans and plans[key].species and plans[key].species.get("adult")))
                            for key, person in people])
        except Exception:
            ctx.log_exc("npc variety: could not read the ages in the answer")

    def complete(req):
        """返答に書かれていない句と、隠している本当のことを足す（`twists.finish`）。"""
        memo = req.memo.get(MEMO)
        if not memo:
            return
        result = req.result
        if result is None or isinstance(result, str):
            write("[TWIST] 返答が読める形でないので書き足さない（{}）".format(type(result).__name__))
            return
        try:
            species_line = lambda name: t(SPECIES_LINE, _lang=memo["lang"], name=name)       # noqa: E731
            people = ([("single", result)] if twist_rules.is_person(result) else []) if memo["kind"] == "single" else \
                twist_rules.town_people(result, dict(TOWN_OWNERS), "underworld" in memo["plans"])
            parts = {}
            notes = twist_rules.finish(people, memo["plans"], memo["lang"], species_line,
                                       [kind["name"] for kind in memo["fit"].kinds] if memo["fit"] else (), parts)
        except Exception:
            ctx.log_exc("npc variety: could not complete the answer; leaving it as it is")
            return
        if LOG_SEEDS and notes:
            write("[TWIST] 返答 {}人 | 書き足した句 {} / 別の人物に書かれていた句 {} / 本当のこと {} / 種類 {} / 大人に直した人物 {}".format(
                len(people), *(sum(1 for _key, what in notes if what == name)
                               for name in ("added", "moved", "truth", "species", "grown"))))

        if memo["kind"] == "town" and TIES > 0 and memo["plans"]:
            try:
                tie(people, memo["fit"], memo["lang"], memo["plans"])
            except Exception:
                ctx.log_exc("npc variety: could not write the ties between the residents")
        if memo["kind"] == "town" and REWRITE != rewrite.OFF:
            try:
                people_drafts.remember([rewrite.draft(person, memo["plans"].get(key), parts[index], memo["lang"], species_line)
                                        for index, (key, person) in enumerate(people)])
            except Exception:
                ctx.log_exc("npc variety: could not keep the drafts of the residents")

    def tie(people, fit, lang, plans):
        """町の人物2人ずつに因縁を足す（どちらかだけが知っている形にならないように、双方の性格へ）。"""
        table = extra.twists(lang)
        if not table or not table["tie"]:
            return
        npcs = dict(enumerate(person for _key, person in people))
        calm = {index for index, (key, _person) in enumerate(people) if key in plans and plans[key].calm}
        for one, other, phrase in twist_rules.tie_people(npcs, list(npcs), table, RNG, TIES, fit=fit, lang=lang, skip=calm):
            if LOG_SEEDS:
                write("[TIE] {!r} と {!r} | {}".format(
                    twist_rules.field(npcs[one], "name"), twist_rules.field(npcs[other], "name"), phrase))

    # 初めて話す人物の口調（`speech_style`）の後ろに、話し方の癖を足す。
    talk = prompts.window(owner, ctx, "npc_detail_generater", write=write)

    @talk.answer
    def talk_answer(req):
        table = extra.twists(req.lang) if TALK_RATE > 0 and RNG.randrange(100) < TALK_RATE else None
        result = req.result
        if not table or not table["talk"] or result is None or isinstance(result, str):
            return
        style = twist_rules.field(result, "speech_style")
        about = next((turn.get("content") for turn in reversed(req.message or []) if isinstance(turn, dict)
                      and turn.get("role") == "user" and isinstance(turn.get("content"), str)), "")
        if not isinstance(style, str) or not style.strip() or t.pick(FIXED_SPEECH, _lang=req.lang).search(about):
            return
        phrase = RNG.choice(table["talk"])
        try:
            twist_rules.add(result, "speech_style", phrase, req.lang)
        except Exception:
            ctx.log_exc("npc variety: could not add the manner of speaking")
            return
        if LOG_SEEDS:
            write("[TALK] {} + {}".format(style.strip(), phrase))

    # 見分けと差し込みの確かめは固定の入力なので tools/tests/test_npc_variety.py にある（TECH.md §6.1）。
    tables = seeds.current(llm.prompt_language())
    axes, phrases = table_size(tables)
    ctx.log("npc variety: armed on the late prompt window (all requests) | {} | twists {}% work {}% duty {}% wild {}% calm {}% ties {} talk {}% world {} rewrite {} | log {}".format(
        "{}軸 {}句 from {}".format(axes, phrases, os.path.basename(seeds.path))
        if axes else "no table (nothing will be added)",
        TWIST_RATE, WORK_RATE, DUTY_RATE, WILD_RATE, CALM_RATE, TIES, TALK_RATE, "on" if WORLD_FIT else "off", REWRITE, log_path))
