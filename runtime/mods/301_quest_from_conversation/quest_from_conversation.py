# -*- coding: utf-8 -*-
"""機能追加: NPC との会話から依頼を受注する。

会話の画面に 「依頼を受ける（話を切り上げる）」 を足す。
押すと個別の依頼が一覧で並び、
選ぶとゲーム本来の受注画面（`QuestChoiceManager`）に入る。
一覧の先頭には 「この話から依頼を作る」 があり、
いま交わしている会話の内容から依頼を1件その場で生成する。

## ボタンの仕組み（206_ の計測で確定）

    app.buttons = [{'text': '会話する', 'spec': PhaseSpec('DisplayTalkChoice', [])},
                   {'text': 'テストNPC B', 'spec': PhaseSpec('ConversationStartManager', ['73'])},
                   {'text': '出る',      'spec': PhaseSpec('MovePhaseManager', ['20','134','7'])}]
    app.to_display_buttons   表示中の文字列
    app.display_button_map   表示位置 -> buttons の添字
    app.refresh_choice_buttons(reset_page=True)   並べ直す

`PhaseSpec(cls_name, args)` は**マネージャのインスタンスではなくその作り方**を持つ。
押されると `getattr(__main__, cls_name)(app, *args)` が組み立てられ、
`app.process_choice(それ, ボタン文字列)` に渡る。
したがって依頼の一覧は

    {'text': '【45】瘴霧の夜警依頼',
     'spec': PhaseSpec('QuestChoiceManager', ['normal_quest', '18'])}

と書くだけでよい。
受注画面も承諾処理もゲーム本来の実装がそのまま動く。

## 自前のクラスを cls_name にしない

`PhaseSpec.to_dict()` が存在する ＝ **ボタンはセーブに焼き込まれうる**。
`cls_name='ModQuestOfferManager'` のような自前のクラス名を書くと、
mod を入れずに次回起動すると `getattr(__main__, ...)` が失敗する。
注入はプロセスと一緒に消える（TECH.md §2）以上、これは必ず起きる状況。

そこで**自前のボタンには無害な既存クラス（`JustSetButtonToNormalPhase`）を持たせ**、
ボタンはローダの窓口 `choices` の宣言型の口に預ける（TECH.md §3.3.14）。
窓口が組み直しのたびに作り、押下はボタンに持たせた処理を呼ぶ。保存の間は窓口が外すので、セーブには残らない。
mod が無ければ、前の版の残骸のボタンは「選択肢を元に戻す」だけの無害な動作になる。

## 会話内容からの生成

ゲーム自身の `DisplayQuestChoice.generate_random_quest()` をそのまま呼ぶ。
これは「いまこの土地に依頼を1件作って登録する」入口で、
クエストエリアの生成・id の採番・依頼の一覧への登録・セーブまで面倒を見てくれる（自前で
`index['quest']` を進めたりエリアを作ったりする必要が無い）。

その内側で走る依頼の生成（`llm_manager_world_generate:random_quest_generator`）には、
ローダの窓口 `quest_generation` に渡して**この会話の書き起こしを添える**（TECH.md §3.3.30）。
引数の書き換えだけなので出力スキーマ（QuestStructure）はゲームのものが
1 バイトも変わらない。
GAME.md §3「ゲーム自身のヘルパを探す」と同じ手口。

印は1回で使い切る。
掲示板から普通に生成した依頼は素通しする。

## 依頼人の人物像（`311_npc_profile_memory` を入れている場合）

同じ相手と何度も話していると、あちらが
`state/npc_profiles/<世界名>.json` に人物像を貯めている。
それを読むだけ添えて、`client_statement` の口ぶりをその人物に寄せる。
依頼の中身は今の会話だけから決めさせる（人物像を中身に使わせると、
話していない用件を持ち出す）。

mod を import はしない。
ローダは mod を `instantale_mod_<フォルダ名>` で登録するので、
番号を振り直した瞬間に名前で掴む側が壊れる（TECH.md §3.2.3）。
繋がるのは同じファイルを読むことによってで、ファイルが無ければ何も添えない。

## 片付いた依頼を依頼人との会話に伝える

依頼を片付けてから依頼人と話しても、あちらは「まだ出発していないのか」と言う。
会話のプロンプトに毎回載るのは
`profile` / `personality` / `current_log` / `relationship` の4つで（GAME.md §2.25）、
このうち会話の外の出来事が入るのは `current_log` だけ。
そこを書くのは会話終了時の `conversation_resolver` なので、
依頼の結末はこの経路に入らない。

`quest.config['status']` は片付くと `'incomplete'` から `'completed'` へ変わる。
その事実だけを、会話5関数の `character_instance` を浅く複製して
`profile` の末尾に添える。
どの依頼がこの相手のものかは掲示板の絞り込みと同じ `quest_belongs_to()` で判じる。
判定を2つ持つと、掲示板に出る依頼と会話で言及される依頼がずれる。

複製するのは**受け取ったオブジェクト**で、控えておいた元の人物ではない。
`311_` も同じ第4引数を書き換えるので、
届く `character_instance` はあちらが人物像を足した複製であることがある。
元から組み直すと、その層を捨てることになる。

適用順は宣言しない。
`mod.json` に `"before"` を書くと、`_sort_dependencies` の報告は
`problems` に積まれるので、相手を切っただけでこちらに問題が出る。
どちらが外側でも成り立つように作る（`talking_npc_id` が相手の id の引き方を持つ）。

依頼人のいない依頼（ゲームが作る依頼の多く）は、依頼の街の住人に噂として伝える（`town_quests_of`）。
掲示板に出さない依頼（ローダの窓口 `board`）は誰の仕業かを伏せる。VERIFICATION.md §3.115。

## 依頼から戻った後の会話

依頼の間は暦が進まないので、出発前の会話が「たった今の続き」になる（VERIFICATION.md §3.115）。
出発前に話していた相手にだけ、離れていたことを伝える（題は書かない）。
完了と噂の文には、報酬まで済んでいて手続きは要らないことを書く。
依頼人と戻って最初に話すときは「自分から切り出す必要は無い」を付けない。
プロフィールの文だけでは第一声と返事に効かないので、第一声は `messages`、
返事の決まりは `response_prompt_instruction` にも足す（`modnpc` の `prompt` の口）。

## 英語表示

どの文もゲームのプロンプトの途中に入るので、英語表示では英語の文（`*_EN`）を入れる（TECH.md §5.3）。
会話を切り上げるときの `end_text`、プロフィールに足す節、第一声の状況、返事の決まり、依頼の生成の自由記述欄が対象。
"""

import os
import sys
import threading
import time

from instantale_modloader import (arrivals, board, choices, confinement, frames, i18n, llm, loads, modnpc,
                                  quest_claims, quest_clients, quest_ends, quest_generation, talks, ui)
from instantale_modloader.state import (PLAYTHROUGH_SEP, UNKNOWN_WORLD, WorldStore, key_in_world,
                                        other_playthroughs, playthrough_key, retire_entries,
                                        world_filename, world_key)

t = i18n.translator(__file__)

LOG_BASENAME = "quest_offer.log"

# 「どの依頼がどの NPC 発か」の控え。
# セーブには書かない。
# 置き場は `state/`（`ctx.state_path`）。
# 消すと受注済みの依頼の出所が分からなくなる、遊びの続きに要るデータなので、
# ログと同じ場所には置かない。
# クエスト辞書に独自キーを足すとセーブに焼かれるうえ、
# 再読み込み後に
# `Quest` インスタンスがそのキーを持つ保証が無い（`Quest.__init__` が何を写すかは読めない）。
# mod 側に持てば、ゲームのデータを一切汚さずに済む。
# 中身の鍵は周回の鍵（世界×主人公。`state.playthrough_key`。TECH.md §5.4）。
# 依頼の id はセーブと同じ寿命で、同じ世界で主人公を作り直すと振り直される。
# 世界名だけの鍵だと、前の主人公の依頼の出所が新しい主人公の同じ id の依頼に付く。
# 世界名だけの鍵の分は `adopt_clients` が移す。
CLIENTS_BASENAME = "quest_clients.json"

# 会話から開いた掲示板を、その NPC 発の依頼だけに絞る。
FILTER_BY_NPC = True
# 掲示板のゲームの「クエストを探す」の spec。依頼が0件でも掲示板にはこれがあるので、掲示板かどうかの見分けに使う。
SEARCH_CLS = "QuestSearchManager"

# ボタンの文字列（原文。画面に出す所で `t()` に通す）。
OFFER_LABEL = i18n.mark("依頼を受ける")
# 会話中はこちら。
# 押すと会話が終わるので、それが分かる文言にしておく（黙って会話を切ると、
# プレイヤーからは不具合に見える）。
CONVERSATION_OFFER_LABEL = i18n.mark("依頼を受ける（話を切り上げる）")
GENERATE_LABEL = i18n.mark("この話から依頼を作る")
# 相手の名前が引けたときの生成ボタン（`GENERATE_LABEL` の後ろに名前を括弧で付けた形）。
GENERATE_NAMED_LABEL = i18n.mark("この話から依頼を作る（{name}）")
# ゲーム自身の「やめる」と同じ字。ゲームの訳の表で引く（`i18n.game`）。
CANCEL_LABEL = "やめる"
# 題の引けない依頼の呼び名。データは原文のまま持ち、画面に出す所でだけ引く。
UNTITLED_QUEST = i18n.mark("依頼")

# 版6までがセーブに焼いたボタンの文言（ローダの窓口 `choices` が、無害な spec で印の無いものを外す）。
# 生成ボタンは「この話から依頼を作る（NPC名）」と後ろが変わるので前方一致で照合する。
# 焼いたのは日本語の原文だけなので訳は足さない（今のボタンは保存の間は窓口が外し、セーブに残らない）。
OUR_LABELS = (OFFER_LABEL, CONVERSATION_OFFER_LABEL, GENERATE_LABEL)

# 会話を終わらせてから掲示板を開くまでの待ち。
# 会話の終了処理は要約のために LLM を回すことがあるので、状態が落ちるのを見張る。
END_POLL = 0.3
END_TIMEOUT = 120.0

# 会話を閉じるときにゲームへ渡す end_text（`302_` の手口を反映）。
# ここは `'<行動: 会話を終了する>'` という自由記述なので、
# 事情を書いておけば **会話の要約とライフログに「依頼の話のために切り上げた」がそのまま残る**。
# 引数の意味を推測せずに済み、記録も正しくなる。
END_TEXT = "<行動: 依頼の話を切り出すため、会話を切り上げた>"
#: `END_TEXT` の英語の文。ゲームが英語の会話ログに書く記法（`<Action: End Conversation>`）と同じ形にする。
END_TEXT_EN = "<Action: Cut the conversation short to bring up a quest>"
END_TEXTS = {"ja": END_TEXT, "en": END_TEXT_EN}

# 「依頼を受ける」をどこに出すか。両方入れておいてよい（重複しないよう
# 相互に確認する）。
#
#   "conversation" NPC と話している画面。「会話を終了する」の手前に出す。
#                  会話中の app.buttons は ['会話を終了する'] の1個だけだと
#                  実測できたので、「行動」メニューを経由する必要は無い
#   "facility"     施設の選択肢に「会話する」と並べて出す
#
# 会話中の「行動」メニュー（`toggle_to_action_in_conversation`）には出さない
# （この版のゲームではその欄が大きさ 0 で画面に出ない。GAME.md §2.6）。
#
# 会話中だけに出す。この機能の値打ちは「話の流れから依頼になる」ことで、
# 施設に出すとゲーム本来の「クエスト掲示板」（`DisplayQuestChoice`）と同じ動作の
# 重複ボタンになるだけ。
OFFER_SITES = ("conversation",)


# 施設側から入ったときも「この話から依頼を作る」を使えるようにするため、
# 会話が終わるときに書き起こしを控えておく。
# 何手か移動したら忘れる。
KEEP_TRANSCRIPT_MOVES = 3

# 依頼を作る機能を出すか。
# False なら既存の依頼から選ぶだけになる。
ENABLE_GENERATION = True

# 個別依頼の一覧はゲーム自身の `DisplayQuestChoice` が組む。
# `QuestChoiceManager` の `quest_type` 引数は、クエスト辞書の `quest_type` フィールド
# （`'normal_quest'` / `'random_quest'`）とは別の語彙で、セーブのフィールド値をそのまま渡すと
# `KeyError` になりゲームが落ちる（GAME.md §2.9）。自前では組まない。

# 生成に使う会話の直近何発言ぶんを渡すか。字数では切らない（長さは発言数で決まる。VERIFICATION.md §3.95）。
CONVERSATION_TURNS = 12

# 生成が終わってから受注画面に入るまでの余韻（秒）。
# テキストの流し込みを待つ。
SETTLE = 0.4

# 版6までの自前のボタンに付けていた印のキー（いまは窓口が組むので付けない）。
# セーブから戻った前の版の印のボタンを片付けるためだけに残す（`refresh_choice_buttons`）。
MARK = "mod_action"

# 仲間になっている NPC を依頼人から外すか。
# 外すと、パーティに居る相手との会話には
# 「依頼を受ける」も「この話から依頼を作る」も出ない。
#
# 同行している相手に依頼を出してもらうと、
# 受注した時点でその相手はもう隣に居る。
# 依頼人が現地へ付いて来ている形になり、依頼として成り立たない。
# 名簿の読み方はローダに寄せてある（`ui.party_ids`。`302_` と共有。GAME.md §2.8）。
EXCLUDE_PARTY_MEMBERS = True

# 依頼人の人物像を、生成のプロンプトに添えるか。
USE_NPC_MEMORY = True

# `311_npc_profile_memory` が覚えた人物像の置き場所。
# mod を import しない。
# ローダは mod を `instantale_mod_<フォルダ名>` で登録するので、
# 番号を振り直した瞬間に名前で掴む側が壊れる（TECH.md §3.2.3）。
# 共有してよいのはローダの `instantale_modloader.*` だけなので、
# mod どうしは同じ場所を読むことで繋ぐ。
# ファイルが無ければ何も添えない。
# 向こうを切っていても、まだ一度も会話していなくても成立する。
NPC_MEMORY_DIRNAME = "npc_profiles"

# 上のファイルから読む欄と、プロンプトでの見出し。
# 向こうの `RECORD_KEYS` のうち本文を持つ2つ。
# 増えたら**ここに足すのはこちらの判断**（知らない欄を勝手に載せない）。
NPC_MEMORY_FIELDS = (("profile", "人物像"), ("about_player", "冒険者への態度"))
#: 上の見出しの英語（英語表示のゲームの依頼の生成のプロンプトに入る。鍵は `NPC_MEMORY_FIELDS` の欄の名前）。
NPC_MEMORY_LABELS_EN = {"profile": "Profile", "about_player": "Attitude toward the adventurer"}

# 添える人物像は切らない。長さは `311_` が書かせるときの目安で決まる。

# ------------------------------------ 片付いた依頼を依頼人との会話に伝える
# 会話のプロンプトに毎回載る4つの欄に、依頼の結末が入る場所は無い（GAME.md §2.25）。
# 切ると、片付けた後でも依頼人は「まだ出発していないのか」と言い続ける。
TELL_COMPLETED_QUESTS = True

#: 会話の相手の `profile` に片付いた依頼を足す順（ローダの `modnpc` の notes。小さいほど先）。
#: 自分で包んでいたときの重なり（外側から 321・317・403・311・326・301）を保つ。TECH.md §3.3.21。
NOTES_PRIORITY = -1

# 一度に伝える件数。新しいものから数える。
# プロンプトは実測で既に 6,200〜8,100 字ある（GAME.md §2.25）ので、
# 依頼の履歴でそこを埋めない。
# 会話で意味を持つのは直近に片付けたものだけ。
MAX_COMPLETED_TOLD = 3

# 添える本文。
# 見出しで囲って解釈の仕方を指示で与える組み方は `311_` の
# `PROFILE_HEADING` / `ELAPSED_BODY` と同じ。
#
# 言うのは「完了しているという事実」と「記憶と食い違ったらこちらを取る」の2つだけ。
# `current_log` の要約は「依頼を頼んだ」で止まっているので、
# 事実を並べるだけでは古い記憶の方が勝つ。
# 逆に「この話をしろ」とは言わない。
# 言うと、別の用件で話しかけても毎回依頼の話から始まる。
COMPLETED_HEADING = "【この人物が出した依頼のうち、既に片付いているもの】"
COMPLETED_ITEM = "・{title}"
COMPLETED_BODY = (
    "これらはいずれも完了済みで、{player}は頼まれた事柄を果たし終えている。"
    "報酬の受け取りまで済んでいて、追加の報告や手続きは要らない。"
    "{player}が終えたと言えば、そのとおりに受ける。"
    "過去のやり取りの記憶にこれと食い違う内容があっても、"
    "片付いているという事実の方を正しいものとして話す。")
# 戻って最初の会話では付けない。頼んだ本人が結末に触れないのは不自然なので（VERIFICATION.md §3.115）。
COMPLETED_QUIET = "ただし、この話題を自分から切り出す必要は無い。"

# ------------------------------------ 街で片付けた依頼を住人との会話に伝える
# ゲームが作る依頼の依頼人は実在の人物と結びついていない（GAME.md §2.9）。
# 名前の一部で照らすと同名の別人を拾うので（VERIFICATION.md §3.115）、依頼人としては伝えず、
# 依頼の街に居る人物に噂として伝える。
TELL_TOWN_QUESTS = True

# 一度に伝える件数。新しいものから数える。上の依頼人の分とは別に数える。
MAX_TOWN_TOLD = 3

# 依頼の要約は頭の1行を切らずに添える。題だけでは何があったのかが伝わらない。

TOWN_HEADING = "【この街で{player}が片付けたと噂になっている依頼】"
TOWN_ITEM = "・{title}：{summary}"
TOWN_BODY = (
    "この人物はこれらを街の噂として聞いている。依頼人本人ではないので、頼んだ側として話さない。"
    "報酬の受け取りまで済んでいて、追加の報告や手続きは要らない。"
    "{player}が終えたと言えば、そのとおりに受ける。"
    "ただし、この話題を自分から切り出す必要は無い。")

# ------------------------------------ 依頼の前の会話を、たった今の続きにしない
# 依頼の間は暦が進まないので、出発前の会話が相手の「今日の現在ログ」に残ったまま戻ってくる（GAME.md §2.25）。
# 相手は「さっきの件は…」と続きのつもりで話す。
# 依頼が終わった時点で現在ログに会話が残っている相手にだけ、離れていたことを伝える。
# 何をしていたかは書かない。無関係な相手に依頼の中身を教えないため（VERIFICATION.md §3.115）。
TELL_QUEST_ABSENCE = True

ABSENCE_HEADING = "【これまでの会話の後の出来事】"
ABSENCE_BODY = (
    "{player}は、この人物と最後に話した後、しばらくこの場を離れて用を済ませ、戻ってきた。"
    "これまでの会話は離れる前のもので、日付が同じでも、たった今の続きとして扱わない。"
    "何をしていたかは、ここに書かれていること以外は知らない。")

# プロフィールの文だけでは第一声が前の会話の続きになる（実機。VERIFICATION.md §3.115）。
# 第一声は `conversation_starter` の `messages`（`<行動: 話しかける>` の1行）に状況として足す。
OPENING_RETURNED = (
    "<状況: {player}はあなたと最後に話した後、しばらくこの場を離れて用を済ませ、今戻ってきた。"
    "前の話はたった今のことではない。「さっき」「また来たのか」とは言わず、戻ってきた相手への第一声を述べよ>")
OPENING_REPORTED = (
    "<状況: {player}はあなたの依頼「{title}」を片付け、報酬も受け取って戻ってきた。"
    "依頼人として、片付いたことを踏まえた第一声を述べよ。早かったとは言わない>")

# 返事の決まりは `response_prompt_instruction`（プロンプトの【返答の要素】）に足す。
# プロフィールに「手続きは要らない」と書いても「受付で手続きをしておく」と返した（実機）。
# 足すのは、片付いた依頼を知らせている相手だけ。伏せた噂の相手には足さない。
REPORT_SITES = frozenset(("conversation_facilitator", "conversation_facilitator_after_retrieval"))
REPORT_RULE = (
    "  - {player}が依頼を終えたと伝えてきた場合: casual_responseとして返答を記述。"
    "プロフィールに片付いたと書かれている依頼なら、既に片付いていて、"
    "報酬も依頼を終えた時点で{player}の手元に渡っている。"
    "報告や報酬の手続きを求めず、受付などの別の窓口へ回さず、報酬の話も持ち出さない。"
    "日付が同じでも相応の時間をかけて片付けたものとして扱い、早かったとは言わない。")

#: 依頼の終わりの控え（`state/quest_returns/<世界×主人公>.json`）。ゲームのセーブには書かない。
RETURNS_DIRNAME = "quest_returns"
RETURNS_STORE_ATTR = "__instantale_quest_returns_store__"
#: 「戻って最初の会話」を待っている依頼の上限。依頼人に会わないまま増え続けないように。
MAX_FRESH_QUESTS = 20

# 掲示板に出さない依頼（`336_` の裏の仕事・処刑場からの脱出。ローダの窓口 `board`）は、誰の仕業かを伏せる。
SECRET_HEADING = "【この街で最近あったらしい出来事（誰の仕業かは知られていない）】"
SECRET_BODY = (
    "この人物はこれらが起きたらしいと噂で聞いているだけで、誰がやったかは知らず、{player}の仕業だとは思っていない。"
    "ただし、この話題を自分から切り出す必要は無い。")

# ---- 英語表示の文（TECH.md §5.3。`llm.for_language` で引き、行の無い言語は上の日本語の文）----
# どれもゲームの英語のプロンプトの途中（会話の相手の profile・第一声・【返答の要素】・依頼の生成の自由記述欄）に入る。
# 見出しは英語の会話のプロンプト（conversation_starter・conversation_resolver）と同じ【…】の形にする。
# 依頼は英語のゲームの呼び方（`Quest`。画面の訳と同じ）で書く。
# 英語の文は文の間に空白が要るので、後ろに付ける `COMPLETED_QUIET_EN` は頭に空白を持つ。
COMPLETED_HEADING_EN = "【Quests this person gave that have already been settled】"
COMPLETED_ITEM_EN = "- {title}"
COMPLETED_BODY_EN = (
    "All of these are complete, and {player} has finished what was asked. "
    "The reward has already been received, and no further report or paperwork is needed. "
    "If {player} says they finished it, accept that as it is. "
    "Even if your memory of past exchanges contradicts this, "
    "speak treating the fact that it is settled as the correct one.")
COMPLETED_QUIET_EN = " However, there is no need to bring this topic up yourself."
TOWN_HEADING_EN = "【Quests {player} is rumored to have settled in this town】"
TOWN_ITEM_EN = "- {title}: {summary}"
TOWN_BODY_EN = (
    "This person has heard of these only as town rumors. They are not the client, so they do not speak as the one who asked. "
    "The reward has already been received, and no further report or paperwork is needed. "
    "If {player} says they finished it, accept that as it is. "
    "However, there is no need to bring this topic up yourself.")
ABSENCE_HEADING_EN = "【What happened after the earlier conversations】"
ABSENCE_BODY_EN = (
    "After last speaking with this person, {player} left this place for a while to take care of some business, and has come back. "
    "The earlier conversations took place before leaving; even if the date is the same, do not treat them as a continuation of just now. "
    "This person knows nothing of what {player} was doing beyond what is written here.")
OPENING_RETURNED_EN = (
    "<Situation: After last speaking with you, {player} left this place for a while to take care of some business, "
    "and has just come back. The earlier talk was not just now. "
    "Without saying \"a moment ago\" or \"back again?\", say your first line to someone who has returned>")
OPENING_REPORTED_EN = (
    "<Situation: {player} has settled your quest \"{title}\", received the reward, and come back. "
    "As the client, say a first line that reflects that it has been settled. Do not say it was quick>")
REPORT_RULE_EN = (
    "  - If {player} says they have finished a quest: write the reply in casual_response. "
    "If the profile says that quest has been settled, it is already settled, "
    "and the reward reached {player} when the quest was finished. "
    "Do not ask for a report or a reward procedure, do not send them to the reception or any other desk, "
    "and do not bring up the reward. "
    "Even if the date is the same, treat it as having been settled over a fitting amount of time, and do not say it was quick.")
SECRET_HEADING_EN = "【Events that apparently happened in this town recently (no one knows who did them)】"
SECRET_BODY_EN = (
    "This person has only heard rumors that these happened; they do not know who did them "
    "and do not think it was {player}'s doing. "
    "However, there is no need to bring this topic up yourself.")
#: 依頼の生成の `area_description` に足す文（`conversation_brief`。日本語の文は関数の中）。
BRIEF_EN = (
    "\n\n【Origin of this quest (reflect this with top priority)】\n"
    "Below is the record of a conversation in which the client \"{npc}\" brought a matter to the adventurer.\n"
    "Make the trouble or favor raised in this conversation the content of the quest as it is.\n"
    "Do not create a separate matter that does not appear in the conversation.\n"
    "- client_name must be \"{npc}\".\n"
    "- request_summary must be what was asked in this conversation, written as a quest request.\n"
    "- client_statement must be the client's inner thoughts and circumstances as read from this conversation.\n"
    "- Design the area that serves as the stage along the places mentioned in the conversation.\n"
    "--- Conversation record ---\n{transcript}\n--- End of record ---")
BRIEF_PERSONA_EN = (
    "\n\n【What is known about the client \"{npc}\" from past conversations】\n"
    "Match the tone and motives of client_statement to this profile.\n"
    "However, do not make anything written here the content of the quest "
    "(decide the content of the quest only from the conversation record above).\n"
    "--- Profile ---\n{persona}\n--- End of profile ---")

#: プロンプトに入る呼び名の予備（題の無い依頼・名前の引けない依頼人・書き起こしの話者）。
QUEST_TITLE_FALLBACKS = {"ja": "依頼", "en": "Untitled quest"}
CLIENT_FALLBACKS = {"ja": "依頼人", "en": "the client"}
PLAYER_FALLBACKS = {"ja": "プレイヤー", "en": "Player"}
#: 街の噂の1行で、要約が空のときに落とす区切り（`TOWN_ITEM` の後ろ）。
ITEM_SEPARATORS = {"ja": "：", "en": ": "}


def for_language(table, default, lang=None):
    """言語ごとの表から言語 `lang` の値（`llm.for_language`）。その言語の行が無ければ `default`。

    `lang` はリクエストの言語（`modnpc` の `info["lang"]`）。省けば今のプロンプトの言語。
    """
    found = llm.for_language(table, lang)
    return default if found is None else found


def prompt_text(japanese, english, lang=None):
    """日本語の文と英語の文から、言語 `lang`（省けば今のプロンプトの言語）の文を選ぶ（英語以外の言語は日本語の文）。"""
    return for_language({"en": english}, japanese, lang)

# 自前ボタンに持たせる無害な spec は `ui.SAFE_CLS`（`JustSetButtonToNormalPhase`）。
# mod 無しで押されても選択肢が戻るだけ。

# 世界ごとのファイル名は `instantale_modloader.state.world_filename` が作る。
# ここに同じ規則を写さないこと。
# `311_` と1文字でも違うと**同じファイルを指せなくなる**（読む側と書く側で別の名前になる）。
# 写した版が実際にずれた経緯は state.py の docstring と TECH.md §3.2.3 にある。


def apply(ctx):
    log_path = ctx.out_path(LOG_BASENAME)
    clients_path = ctx.state_path(CLIENTS_BASENAME)
    state = {
        "owner": None,           # 窓口 `choices` の持ち主の名前（`provide` が返す）
        "npc_id": None,          # 会話の開始で控えた相手。相手の引き方は talking_partner
        "generating": False,
        # 会話が終わった後も「この話から依頼を作る」を使えるようにするための控え。
        # {"text": 書き起こし, "npc_id": ..., "npc_name": ..., "moves": 残り手数,
        #  "world": world_key}
        "last_talk": None,
        # 会話から開いた掲示板を絞り込む相手。
        # {"npc_id":..., "npc_name":...} ゲーム本来の「クエスト掲示板」から開いたときは
        # None のままにして一切手を触れない。
        "filter_npc": None,
        # 会話から開いた掲示板を表示している間だけ True。
        # 依頼が0件だと依頼ボタンの有無では掲示板だと判定できないので、印で持つ。
        # 何か押されたら降りる（押せばその画面からは離れる）。
        "board_open": False,
        # 絞り込みを掛けてから、ゲームが組んだ掲示板（依頼か「クエストを探す」のある一覧）を見たか。
        # 見る前に掲示板でない一覧が来たら、ゲームが受注を断った（疲労など）と見る。
        "board_seen": False,
        # 直前の押下が依頼ボタンだったか。次の画面（受ける / やめとく）の押下では絞り込みを残す。
        "quest_pressed": False,
    }

    write = ctx.logger(LOG_BASENAME)
    owner = ctx.mod_name or "301_quest_from_conversation"

    # 選択肢・spec の読み取り・画面の塗り替え・会話の閉じ方は
    # `instantale_modloader.ui` に集約してある（`300_` / `302_` と共有）。
    # 特に **画面を塗るのは `refresh_choice_buttons` ではなく HUD 側**という
    # `302_` の実測結果は、この mod にも要る（下の `apply_buttons`）。
    screen = ui.Screen(ctx, write, tag="quest offer", mark=MARK)

    find_app = ui.find_app
    cls_of = ui.cls_of
    spec_cls_name = ui.spec_cls_name
    spec_args = ui.spec_args
    say = screen.say
    button = screen.button
    # 選択肢を差し替えて画面に反映する。必ず次のフレームで行う（`ui.Screen.apply_buttons`。GAME.md §2.3）。
    apply_buttons = screen.apply_buttons

    def start_phase(app, action, choice_text):
        """ゲームの経路（`process_choice`）で `dispatch` を起こす。使えなければ直接やる。

        **`app.buttons` を書いて `refresh_choice_buttons()` を直接呼ぶだけでは画面が塗り替わらない**（GAME.md
        §2.3）。ゲーム自身は選択肢を変えるとき必ず `process_choice(マネージャ, 文字列)` を通すので、同じ経路に乗せる。
        使い捨てのフェーズと例外の受け方（`PhaseSpec` に載せない注意も）はローダの `ui.Screen.run_phase`。
        """
        screen.run_phase(app, choice_text, dispatch, action, choice_text, label=action)

    def dispatch(app, action, choice_text):
        if action == "offer":
            open_quest_board(app, choice_text)
        elif action == "generate":
            generate_from_conversation(app)

    # ------------------------------------------------------------ 依頼の候補
    # 現在地は **エリアのオブジェクトとは限らない**（NPC 側のセーブでは
    # `"7"` という id の文字列だった。`302_` が形を決めつけて2度外した箇所）。
    # `ui.current_area` は id でもオブジェクトでも引き当てる。
    current_area = ui.current_area

    def quests_here(app):
        """この土地の未完了の依頼を (id, Quest) で返す。照合も記録もしない（組み直しのたびに呼ぶ）。"""
        world = getattr(app, "world", None)
        quests = getattr(world, "quests", None)
        area = current_area(app)
        if not isinstance(quests, dict) or area is None:
            return []
        area_id = str(getattr(area, "id", ""))
        found = []
        for qid, quest in quests.items():
            config = getattr(quest, "config", None)
            if isinstance(config, dict) and config.get("status") != "incomplete":
                continue
            if str(getattr(quest, "neighboring_settlement_id", "")) != area_id:
                continue
            found.append((str(qid), quest))
        found.sort(key=lambda pair: _difficulty_of(pair[1]))
        return found

    def _difficulty_of(quest):
        value = getattr(quest, "difficulty", 0)
        return value if isinstance(value, int) else 0

    # ------------------------------------------------- 会話の書き起こし
    def transcribe(app, npc_id):
        """`app.current_conversation_history` を生成プロンプトに載せる形にする。

        ゲーム自身が `context_manager.conversation_history_to_text` を持っているので、
        まずそれを使う。
        無ければ role/content から素朴に組む。
        """
        history = getattr(app, "current_conversation_history", None)
        if not isinstance(history, list) or not history:
            return ""
        recent = history[-CONVERSATION_TURNS:]
        player = getattr(app, "player", None)
        npc = npc_of(app, npc_id)
        context_manager = sys.modules.get("scripts.llm.context_manager")
        to_text = getattr(context_manager, "conversation_history_to_text", None) \
            if context_manager else None
        if to_text is not None and npc is not None:
            try:
                text = to_text(recent, player, npc)
                if isinstance(text, str) and text.strip():
                    return text.strip()
            except Exception as exc:
                write("conversation_history_to_text failed: {}: {}".format(
                    type(exc).__name__, exc))
        player_name = frames.short(getattr(player, "name", for_language(PLAYER_FALLBACKS, "プレイヤー")), 40)
        npc_name = frames.short(getattr(npc, "name", "NPC"), 40)
        lines = []
        for message in recent:
            if not isinstance(message, dict):
                continue
            speaker = player_name if message.get("role") == "user" else npc_name
            lines.append("{}: {}".format(speaker, frames.short(message.get("content"), None)))
        return "\n".join(lines)

    def talking_partner(app):
        """いま会話している相手の id。引けなければ None。

        ロードで会話の途中から再開すると `ConversationStartManager.__init__` は通らない。
        そのとき `state["npc_id"]` は空か、タイトルへ戻る前の別の相手のまま残っている。
        だからゲームが持っている方を先に見る。
        `app.in_conversation` は相手の id の文字列で（GAME.md §2.6）、
        次が画面の「会話を終了する」の `args[0]`（`ui.conversation_partner`）。
        控えは最後の後ろ盾にとどめる。
        """
        in_conversation = getattr(app, "in_conversation", None)
        if isinstance(in_conversation, str) and in_conversation:
            return in_conversation
        partner, _entry = ui.conversation_partner(getattr(app, "buttons", None))
        return partner or state["npc_id"]

    def current_talk(app):
        """「この話」として使える会話を (書き起こし, npc_id, NPC名) で返す。

        会話中ならその場の履歴。
        会話を抜けた後なら終了時に控えた分（施設の選択肢から入ったときはこちら）。
        どちらも無ければ空。

        会話中は控えた分に落とさない。
        控えは前の会話のもので、相手が今と同じとは限らない。
        落とすと、いま話している相手の画面に別人の書き起こしと名前が出て、
        依頼人もその別人になる。
        控えは別の世界でも使わない（id は世界ごとに振られるので、同じ id でも別人）。
        """
        if getattr(app, "in_conversation", False):
            npc_id = talking_partner(app)
            text = transcribe(app, npc_id) if npc_id else ""
            if text:
                npc = npc_of(app, npc_id)
                return text, npc_id, frames.short(getattr(npc, "name", ""), None)
            return "", None, ""
        last = state["last_talk"]
        if last is not None and last.get("moves", 0) > 0 \
                and last.get("world") == world_key(app):
            return last["text"], last["npc_id"], last["npc_name"]
        return "", None, ""

    def remember_talk(app):
        """会話が終わる直前に書き起こしを控える。

        `finish_conversation` の後では
        `current_conversation_history` が片付けられている可能性がある。
        だから必ず元の処理より前に取る。
        """
        npc_id = talking_partner(app)
        if npc_id is None:
            return
        # 同行している相手の話は控えない。
        # 控えると、会話を出た後に施設側から「この話から依頼を作る」で
        # 拾えてしまう（`OFFER_SITES` に "facility" を入れている場合）。
        if is_party_member(app, npc_id):
            note_skip("party member {!r} ({}): talk not remembered".format(
                frames.short(getattr(npc_of(app, npc_id), "name", ""), 40),
                npc_id))
            return
        text = transcribe(app, npc_id)
        if not text:
            return
        npc = npc_of(app, npc_id)
        state["last_talk"] = {
            "text": text,
            "npc_id": npc_id,
            "npc_name": frames.short(getattr(npc, "name", ""), None),
            "moves": KEEP_TRANSCRIPT_MOVES,
            "world": world_key(app),
        }
        write("remembered talk with {!r} ({} chars, valid for {} moves)".format(
            state["last_talk"]["npc_name"], len(text), KEEP_TRANSCRIPT_MOVES))

    npc_of = ui.character_of

    # 名簿の読み方はローダに寄せてある（`302_` と共有。GAME.md §2.8）。
    # `app.party` が list とも dict とも限らず、
    # 実行時とセーブで形が違うので、自前で読まない。
    party_ids = ui.party_ids

    def is_party_member(app, npc_id):
        """その相手はいま同行しているか。設定が切なら常に False。

        同行している相手に依頼を出してもらうと、
        受注した時点でその相手はもう隣に居る。
        依頼人が現地へ付いて来ている形になるので、既定では依頼人から外す。
        """
        if not EXCLUDE_PARTY_MEMBERS or not npc_id:
            return False
        try:
            return str(npc_id) in party_ids(app)
        except Exception:
            # 名簿が読めないことを理由にボタンを消さない。
            # 消す側に倒すと、名簿の形が変わった版で機能が丸ごと出なくなる。
            ctx.log_exc("quest offer: cannot read the party roster")
            return False


    # ------------------------------------ どの依頼がどの NPC 発かの控え

    def npc_memory(app, npc_id):
        """`311_npc_profile_memory` が覚えている依頼人の人物像。無ければ空文字。

        読むだけ。
        書かない。
        （あちらの持ち物なので、こちらが触ると「MOD が足したものは MOD が片付ける」が成立しなくなる。）
        ディレクトリも作らない。
        `311_` を切っている人の `state/` に、
        使われない空のフォルダを置かないため（`ctx.state_path()` は親を作るのでここでは使わない）。
        置き場所を分ける前の `out/` から拾い直すのはあちらの仕事で、
        こちらは在るものを読むだけ。
        """
        if not USE_NPC_MEMORY or not npc_id:
            return ""
        path = os.path.join(ctx.state_dir, NPC_MEMORY_DIRNAME,
                            world_filename(world_key(app)))
        # 読みは `ctx.read_json` を通す。
        # 結果はどちらも「添えない」で同じだが、
        # 「無い（`311_` を入れていない・初対面）」は黙って、
        # 「**在るのに読めない**」は記録してから倒れる。
        # 人物像が添わらない原因が「記録がまだ無い」のか「読めなかった」のかを後から見分けられる（`ctx.read_json` はディレクトリを作らないので、
        # 相手を切っている人の `state/` に空のフォルダを置く心配もない）。
        data = ctx.read_json(path, None)
        record = data.get(str(npc_id)) if isinstance(data, dict) else None
        if not isinstance(record, dict):
            return ""
        lines = []
        for key, label in NPC_MEMORY_FIELDS:
            label = prompt_text(label, NPC_MEMORY_LABELS_EN.get(key, label))
            value = record.get(key)
            if isinstance(value, str) and value.strip():
                lines.append("{}: {}".format(label, value.strip()))
        return "\n".join(lines)

    # 控えの写し。`None` = まだ一度も読んでいない。
    # 触るのは1件ずつの `.get()` だけで、走査はしない。
    # 書くのは行動のスレッド、読むのは LLM のスレッドなので、
    # 走査していると「読んでいる最中に大きさが変わった」に当たりうる。
    # "checked" は世界名だけの鍵の分を移すかを確かめた周回の鍵（プロセスで1度）。
    clients = {"data": None, "checked": set()}
    # 移すのは会話への注入（LLM のスレッド）からも、依頼の控え（行動のスレッド）からも起こる。
    # 移し終えるまで片方を待たせ、移す前の写しへ書き足させない。
    clients_lock = threading.Lock()

    def load_clients():
        """「どの依頼がどの NPC 発か」の控え。一度読んだら覚えておく。

        会話への注入は LLM が回るたびに走り、
        その中で依頼1件ごとに `quest_belongs_to` を通る。
        読むたびにファイルを開くと、会話1ターンで何十回もディスクを叩くことになる。
        **このファイルを書くのはこの mod だけ**なので、
        書いた内容をそのまま持てば足りる（`311_` の `load_bucket` が同じ理由で同じことをしている）。

        このファイルは全周回ぶんが1つなので、読めない1回を黙って {} に倒すと、
        次の remember_client が全周回の出所を空で書き直してしまう。
        「無い（初回）」だけを黙って倒し、
        「在るのに読めない」は記録に残す（ctx.read_json）。
        """
        data = clients["data"]
        if data is not None:
            return data
        data = ctx.read_json(clients_path, {})
        if not isinstance(data, dict):
            data = {}
        clients["data"] = data
        return data

    def adopt_clients(key, world):
        """世界名だけの鍵 `world` の分を、周回の鍵 `key` へ移す。

        決まりはローダの `WorldStore.adopt` と同じ（TECH.md §5.4）。
        あちらはファイルごとに移すが、この控えは1つのファイルの中の鍵なので、ここで写す。
        見つかった時点で遊んでいる主人公のものとみなし、元の鍵は消す
        （残すと同じ世界で作り直した次の主人公にもう一度渡る）。
        その世界に別の主人公の周回が在れば移さない。
        `state/` のどこかの周回のファイル（`state.other_playthroughs`）と、
        この控えの中の同じ世界の別の周回の鍵の両方を見る。
        持ち主が移し損ねても依頼の出所が分からなくなるだけで、
        他の主人公の依頼の出所を渡すより損が小さい。
        移すのは `key` の分がまだ無いときだけ。確かめるのは1つの鍵につき1度。
        書き直すときは鍵の並びを保つ（`world` の位置に `key` を置く）。
        """
        if not key or not world or key == world or UNKNOWN_WORLD in (key, world):
            return
        # 確かめ終えた鍵でも錠は取る。移している最中に素通りすると、
        # 呼び側が移す前の写しへ書き足し、元の鍵ごと書き戻してしまう。
        with clients_lock:
            if key in clients["checked"]:
                return
            clients["checked"].add(key)
            data = load_clients()
            old = data.get(world)
            if key in data or not isinstance(old, dict) or not old:
                return
            prefix = world + PLAYTHROUGH_SEP
            others = sorted(set(other_playthroughs(ctx.state_dir, key))
                            | {k for k in data if k != key and k.startswith(prefix)})
            if others:
                write("left the clients of the world-only key {!r}: another protagonist "
                      "played this world ({})".format(world, ", ".join(others)))
                return
            moved = {(key if k == world else k): value for k, value in data.items()}
            # 写しを差し替える。書き換えると、LLM のスレッドが読んでいる最中の辞書が動く。
            if not ctx.write_json(clients_path, moved):
                write("WARN could not move the clients of the world-only key {!r} to {!r}"
                      .format(world, key))
                return
            clients["data"] = moved
            write("moved {} client(s) of the world-only key {!r} to {!r}".format(
                len(old), world, key))

    def clients_key(app):
        """控えの中の鍵（周回の鍵）。世界名だけの鍵の分が残っていれば先に移す。

        301 は `World.__init__` を包まないので、`app` から引いてよい。
        """
        key = playthrough_key(app)
        adopt_clients(key, world_key(app))
        return key

    def new_game_before(call):
        """新しい主人公を始める前に、その世界の前の周回の依頼の出所を外す（TECH.md §5.4）。

        このファイルは全周回ぶんが1つなので、ローダの退避（ファイルごと）が届かない。
        外した分は消さずに `_retired` へ書き残す（`state.retire_entries`）。
        同じ名前で作り直すと周回の鍵が同じになり、前の主人公の依頼の id が新しい依頼に当たる。
        """
        world = getattr(call, "world", None)
        if not world:
            return
        with clients_lock:
            data = load_clients()
            dropped = {k: v for k, v in data.items() if key_in_world(k, world)}
            if not dropped:
                return
            kept = {k: v for k, v in data.items() if k not in dropped}
            if retire_entries(ctx.state_dir, world, CLIENTS_BASENAME, dropped, write=write) is None:
                return
            if not ctx.write_json(clients_path, kept):
                write("WARN could not drop the clients of the previous playthrough in {!r}".format(world))
                return
            clients["data"] = kept
            clients["checked"] = {k for k in clients["checked"] if not key_in_world(k, world)}
            write("new game in {!r}: retired the clients of {}".format(world, ", ".join(sorted(dropped))))

    loads.on(owner + ":new_game", ctx, (loads.NEW_GAME,), before=new_game_before, write=write)

    def remember_client(app, quest_id, npc_id, npc_name):
        """この依頼はこの NPC 発、と控える。セーブには触らない。"""
        key = clients_key(app)
        data = load_clients()
        bucket = data.setdefault(key, {})
        bucket[str(quest_id)] = {"npc_id": str(npc_id) if npc_id else "",
                                 "npc_name": npc_name or ""}
        # 途中で落ちても控えが壊れない書き方（`ctx.write_json`）。
        # 素朴に open(..., "w") で書くと、依頼の出所が丸ごと読めなくなる。
        # **失敗は例外ではなく戻り値で返る**（TECH.md §3.11.1）ので、
        # try で囲っても何も捕まらない。
        # 囲っていた版は、書けなかった回にも
        # `remembered client` の成功ログを出していた。
        if ctx.write_json(clients_path, data):
            write("remembered client: quest {!r} <- {!r} ({})".format(
                quest_id, npc_name, npc_id))
        else:
            # 書けなかったので、手元の写しはディスクと食い違っている。
            # 捨てて次に読み直させる。
            # 持ち続けると、この起動の間だけ出所が在るように見えて、
            # 次の起動で消えるという掴みにくい消え方をする。
            clients["data"] = None
            write("WARN could not remember the client of quest {!r} "
                  "(the offer will look like nobody's)".format(quest_id))

    def other_clients(app):
        """ほかの MOD が依頼人を知っている依頼。`{依頼の id: 行}`（ローダの窓口 `quest_clients`）。"""
        return {row["quest"]: row for row in quest_clients.clients(app)}

    def quest_belongs_to(app, quest_id, npc_id, npc_name, others=None):
        """この依頼はこの NPC のものか。

        3つの根拠を使う:

        1. mod の控え: 会話から生成した依頼。
           これが本命で確実
        2. ほかの MOD の控え（ローダの窓口 `quest_clients`）: `336_` の裏の仕事と処刑場からの脱出。
           `others` を渡せばそれを使う（依頼を何件も判じるときに、窓口へ1回だけ聞く）
        3. **`client_name` の完全な一致**: 元から世界にあった依頼のうち、
           たまたま依頼人がこの NPC である場合を拾う。
           ゲームが生成する依頼人名は実在 NPC と結びついていないことが多いので、
           あくまで補助。名前の一部では照らさない（同名の別人を拾う。VERIFICATION.md §3.115）
        """
        key = clients_key(app)
        record = load_clients().get(key, {}).get(str(quest_id))
        if not isinstance(record, dict):
            record = (other_clients(app) if others is None else others).get(str(quest_id))
        if isinstance(record, dict):
            if npc_id and record.get("npc_id") == str(npc_id):
                return True
            if npc_name and record.get("npc_name") == npc_name:
                return True
        if npc_name:
            quest = quest_of(app, str(quest_id))
            if quest is not None:
                client = quest_value(quest, "client_name", "")
                if isinstance(client, str) and client.strip() == npc_name.strip():
                    return True
        return False

    # ============================================================ 一覧を出す
    def end_conversation_then(app, follow_up):
        """会話をゲーム自身の経路で終わらせてから `follow_up` を走らせる。

        これを飛ばして掲示板を開くと、
        `ConversationEndManager` が走らないまま会話状態（`app.in_conversation`）が残り、**NPC の立ち絵が消えずに付いてくる**（GAME.md
        §2.5）。
        会話は終了処理を通さないと閉じられない。
        立ち絵の片付けも関係値の更新もその中にある。

        起こし方は「画面にある『会話を終了する』ボタンの
        spec をそのまま使い、**`end_text` だけ差し替える**」。
        引数（`in_conversation_id` / `finisher`）を推測せずに済み、
        要約とライフログには「依頼の話のために切り上げた」が残る。
        待ちと後始末は `ui.Screen.end_conversation` が持っている。
        """
        entry = ui.find_spec_button(getattr(app, "buttons", None),
                                    "ConversationEndManager")
        if entry is None:
            write("end conversation: no ConversationEndManager button; aborting")
            # 待機表示は必ず解く。
            # ここは `show_busy` を出したまま呼ばれる経路（`open_quest_board`）が
            # あり、解かずに降りると点のアニメーションが 0.3 秒ごとに描き直され、
            # 送信ボタンも `is_button_enabled` も落ちたまま戻らない。
            # 再起動以外に抜ける手が無くなる。
            clear_busy(app)
            say(app, t("（今は依頼の話を切り出せない）"))
            return
        screen.end_conversation(
            app, entry, follow_up, end_text=for_language(END_TEXTS, END_TEXT),
            on_abort=lambda _reason: (clear_busy(app),
                                      say(app, t("（今は依頼の話を切り出せない）"))),
            poll=END_POLL, timeout=END_TIMEOUT)

    def open_quest_board(app, choice_text=OFFER_LABEL, client=None):
        """「依頼を受ける」が押されたとき。ゲーム自身の掲示板を開く。

        自前で `PhaseSpec('QuestChoiceManager', [quest_type, id])` を並べる実装はゲームを落とした
        （`quest_type` の語彙が違う。GAME.md §2.9）。
        その組み立てはこちらの仕事ではない。

        `DisplayQuestChoice` はゲーム自身のクエスト掲示板で、
        一覧の組み立ても受注画面への受け渡しも全部持っている。
        そこへ渡してしまえば、正しい
        `quest_type` を知る必要が無くなる（`300_` が会話フェーズをゲーム本来の経路で起こしたのと同じ考え方）。
        """
        # 会話中なら、まず会話を正しく閉じる。
        # 閉じずに掲示板へ移ると立ち絵が残って付いてくる（`end_conversation_then` の説明）。
        if getattr(app, "in_conversation", False):
            write("open board: still in conversation; closing it first")
            # 会話の終了処理は `buttons_backup`（会話相手の一覧）を復元する。
            # そのまま掲示板へ移ると、途中で NPC 一覧が一瞬見える（GAME.md §2.4）。
            # 待機表示を出したまま繋いで隠す。
            # 出すのはゲーム自身と同じ点のアニメーションなので、
            # 割り込みが挟まったようには見えない。
            # 絞り込む相手は閉じる前に決める。閉じた後の控えは、書き起こしが空のときや
            # 控えを残さない設定（KEEP_TRANSCRIPT_MOVES=0）では前の会話の相手か空になる
            partner = talking_partner(app)
            client = ((partner, frames.short(getattr(npc_of(app, partner), "name", ""), 40))
                      if partner else None)
            show_busy(app)
            end_conversation_then(app, lambda a: open_quest_board(a, choice_text, client))
            return

        display_cls = cls_of("DisplayQuestChoice")
        if display_cls is None:
            write("open board: DisplayQuestChoice not found")
            say(app, t("（依頼の一覧を開けなかった）"))
            return
        # これは「会話から開いた掲示板」なので、その相手の依頼だけに絞る。
        # 印を立てるのはここだけ。
        # ゲーム本来の「クエスト掲示板」から開いたときは None のままなので、
        # そちらは全件のまま何も変わらない。
        if FILTER_BY_NPC:
            if client is not None:
                filter_id, filter_name = client
            else:
                _t, filter_id, filter_name = current_talk(app)
            if filter_id or filter_name:
                state["filter_npc"] = {"npc_id": filter_id, "npc_name": filter_name}
                state["board_seen"] = False
                write("open board: filtering for {!r} (id={!r})".format(
                    filter_name, filter_id))
        # 待機表示を出したまま来ている場合はここで解く。
        # 掲示板が自分で並べ直すので、
        # こちらの点のアニメーションが上から塗ってしまわないよう掲示板を起こす前に止める。
        # `restore=False` は「元の選択肢は塗り直さない」＝ NPC 一覧を出さないため。
        if screen.is_busy():
            clear_busy(app, restore=False)
        state["board_open"] = state["filter_npc"] is not None
        write("open board: process_choice(DisplayQuestChoice, {!r})".format(choice_text))
        try:
            app.process_choice(display_cls(app), choice_text)
        except Exception:
            ctx.log_exc("quest offer: opening the quest board failed")
            say(app, t("（依頼の一覧を開けなかった）"))

    # ======================================================= 会話から生成する
    # 待機表示になっているかを見るための一行。生成の前後で記録する。
    wait_state = screen.busy_state

    # ------------------------------------------------------ 待機表示（「...」）
    # **ゲームがどう待機表示を出しているかは
    # `ui.Screen` が持つ**（点のアニメーション・`is_button_enabled`・送信ボタンの塞ぎ方。
    # GAME.md §2.4）。
    # `305_` も同じ待ち方をするので、二重に持たない（TECH.md §6）。
    show_busy = screen.busy_on
    clear_busy = screen.busy_off

    def generate_from_conversation(app):
        """ゲーム自身の生成経路を、会話の書き起こしを添えて呼ぶ。

        別スレッドに投げてはいけない。
        ここで最後までやりきる。

        別スレッドに投げて即座に戻ると、`process_choice` は「この行動は終わった」と判断して操作を戻すので、
        LLM が裏で回っている最中にプレイヤーが移動も会話もできてしまう。

        ゲーム自身の長い処理（会話の開始・依頼の生成）はどれも `process_choice` が
        `execute` を走らせている間ずっと待機表示（ボタンが「…」になる）を出しっぱなしにする。
        `process_choice` はメインスレッド、
        `execute` は別スレッドで、**`execute` は既に専用スレッドで走っている**。
        だからここで同期的に待っても UI スレッドは止まらないし、
        待機表示はゲーム自身の仕組みがそのまま面倒を見る。

        ＝ 自前で待機 UI を作らない。
        ゲームの行動の寿命に合わせるだけ。
        """
        if state["generating"]:
            say(app, t("……いま話をまとめているところだ。"))
            return
        display_cls = cls_of("DisplayQuestChoice")
        if display_cls is None:
            write("generate: DisplayQuestChoice not found")
            say(app, t("（依頼を作れなかった）"))
            return

        transcript, npc_id_at_start, npc_name = current_talk(app)
        if not transcript:
            write("generate: empty conversation transcript")
            say(app, t("（まだ話が足りない）"))
            return

        # 会話中に押されたのか（＝生成が終わっても会話に戻る）を控える。
        in_conversation = bool(getattr(app, "in_conversation", False))

        # 人物像はここで読んでおく。
        # 生成のフックは `execute` の別スレッドで走るので、
        # ゲームの状態（`world_key`）を触るのはこちら側に寄せる。
        persona = npc_memory(app, npc_id_at_start)
        state["generating"] = True
        # 生成の `area_description` に会話の書き起こしを足す（ローダの窓口。1回で使い切る。TECH.md §3.3.30）。
        quest_generation.offer(owner, ctx, brief=conversation_brief(npc_name, transcript, persona),
                               after=generated, tag="inject", write=write)

        def finish(quest_id):
            state["generating"] = False
            quest_generation.cancel(owner)
            write("generate: finished -> {}".format(wait_state(app)))
            if quest_id is None:
                clear_busy(app)
                schedule(app, lambda: say(app, t("（依頼にはならなかった）")))
                return
            quest = quest_of(app, quest_id)
            title = quest_value(quest, "quest_title", UNTITLED_QUEST)
            shown_title = t(UNTITLED_QUEST) if title == UNTITLED_QUEST else title
            # 依頼人はこの会話の相手にする。
            # 生成側は client_name を自由に決めてしまうので、
            # ここで会話の相手に上書きする（両方の格納先に）。
            if npc_name:
                ui.set_quest_value(app, quest_id, "client_name", npc_name,
                                   on_error=lambda msg: ctx.log_exc("quest offer: " + msg))
            # この依頼はこの NPC 発、と mod 側に控える（セーブには触らない）。
            # 次にこの NPC と話したとき、その依頼だけを出すための根拠になる。
            remember_client(app, quest_id, npc_id_at_start, npc_name)
            write("generate: -> quest {!r} {!r} (client={!r})".format(
                quest_id, title, npc_name))
            # 受注画面へは自分で飛ばない。
            # `QuestChoiceManager` を自前で組み立てると
            # `quest_type` の語彙が合わずに落ちる（GAME.md §2.9）。
            if in_conversation:
                # 会話は閉じない。
                # 待機表示を解いて会話画面へ戻すだけ。
                # 依頼は世界に登録済みなので、受注は「依頼を受ける」から後でできる。
                clear_busy(app)
                schedule(app, lambda: say(
                    app, t("「{title}」の話がまとまった。（依頼として受けられる）", title=shown_title)))
                return
            # 会話の外から作った場合は、ゲーム自身の掲示板を開き直す。
            # 作ったばかりの依頼もゲームが正しい spec で並べてくれる。
            clear_busy(app, restore=False)
            schedule(app, lambda: (say(app, t("「{title}」の話がまとまった。", title=shown_title)),
                                   open_quest_board(app, t(OFFER_LABEL))))

        settled = False
        try:
            show_busy(app)
            say(app, t("――話を整理して、依頼として書き起こしている……"))
            write("=" * 78)
            write("generate: npc={!r} transcript={} chars in_conversation={!r}".format(
                npc_name, len(transcript), in_conversation))
            started = time.monotonic()
            before = set(quest_ids(app))
            try:
                display_cls(app).generate_random_quest()
            except Exception:
                ctx.log_exc("quest offer: generate_random_quest failed")
                added = []
            else:
                # 数として並べる。
                # 素の sorted は辞書順なので "10" < "9" になり、
                # 1回の生成で複数増えた回だけ「いちばん新しい id」を取り違える。
                added = sorted(set(quest_ids(app)) - before, key=ui.id_sort_key)
                write("generate: took {:.1f}s; new quest ids={}".format(
                    time.monotonic() - started, added))
            finish(added[-1] if added else None)
            settled = True
        finally:
            if not settled:
                # 依頼の読み直しや後始末（`remember_client` ほか）が投げた回。
                # 生成中の印が残ると依頼ボタンが二度と足されず、
                # 待機表示が残ると画面が押せないままになる。
                state["generating"] = False
                quest_generation.cancel(owner)
                if screen.is_busy():
                    clear_busy(app)

    def schedule(app, fn):
        """LLM を待った後の後始末をメインスレッドで走らせる。

        手が空くのを待つ（`300_` の実測を反映）。
        情景描写や会話の要約を流し込んでいる最中に
        `add_text` や掲示板の開き直しをすると押し流される。
        既に行動は確定しているので、待ちきれなくても実行する。
        """
        screen.when_idle(app, fn, settle=SETTLE, proceed_on_timeout=True,
                         tag="settle")

    def quest_id_of_button(entry):
        """依頼ボタンが指しているクエスト id。

        `QuestChoiceManager.__init__(self, app, quest_type, quest_id)` なので
        `args = (quest_type, quest_id)`。
        読むだけなので、`quest_type` の語彙を知らなくても id は取れる。
        """
        if spec_cls_name(entry) != "QuestChoiceManager":
            return None
        args = spec_args(entry)
        if not args or len(args) < 2:
            return None
        return str(args[1])

    def is_native_button(entry):
        """ゲーム自身が組んだボタンか。MOD が足したものは余分なキーを持つ。

        ゲームがボタンに入れるのは `text` と
        `spec` だけ（`PhaseSpec.to_dict()` がその2つしか書かないことからも分かる）。
        こちらの `mod_action` も `302_` の印も `member_id` も、
        全部あとから足した余分なキー。
        だからキーの集合を見れば、MOD が足したものかどうかが分かる。
        spec のクラス名では見分けられない。
        自前ボタンは MOD 間の申し合わせでどれも無害な
        `JustSetButtonToNormalPhase` を持つため。
        """
        return isinstance(entry, dict) and set(entry) <= {"text", "spec"}

    def restrict_board(app, buttons):
        """会話から開いた掲示板を「その NPC の依頼 ＋ やめる」だけにする。

        会話の流れで受注する画面なので、**通常のクエスト画面のボタンは出さない**。
        落ちるのは:

          * ゲーム自身の「クエストを探す」（`QuestSearchManager`）。ここで
            土地の依頼を新規生成されると、会話から来た文脈と噛み合わない
          * 他の MOD が掲示板に足したボタン（`is_native_button` が False）

        残すのは依頼ボタンと戻り道だけ。
        戻り道はゲーム自身の「やめる」をそのまま使う（`JustSetButtonToNormalPhase`）。
        見つからないときだけ同じ spec で作る。
        押した先の動きはゲームのものと同一になる。

        ゲーム本来の「クエスト掲示板」から開いたとき（`filter_npc` が
        None）は何もしない。
        そちらは全件・全ボタンのままでよい。
        """
        target = state["filter_npc"] if FILTER_BY_NPC else None
        if target is None or not isinstance(buttons, list):
            return False
        if any(quest_id_of_button(entry) is not None
               or spec_cls_name(entry) == SEARCH_CLS for entry in buttons):
            state["board_seen"] = True
        elif not state["board_seen"]:
            # 掲示板を見る前に掲示板でない一覧が来た（疲労でゲームが受注を断り、施設のボタンのままのときなど）。
            # 間引くと施設のボタンが「やめる」1つになるので触らず、絞り込みも解く。
            # 見た後なら、間引き終えた掲示板（依頼が0件で戻り道だけ）
            write("filter cleared: the game did not open the board ({})".format(
                [entry.get("text") if isinstance(entry, dict) else entry for entry in buttons]))
            state["filter_npc"] = None
            return False
        npc_id = target.get("npc_id")
        npc_name = target.get("npc_name")

        quests, dropped, back = [], [], None
        for entry in buttons:
            quest_id = quest_id_of_button(entry)
            if quest_id is not None:
                if quest_belongs_to(app, quest_id, npc_id, npc_name):
                    quests.append(entry)
                else:
                    dropped.append(entry.get("text"))
                continue
            if back is None and is_native_button(entry) and spec_cls_name(entry) == ui.SAFE_CLS:
                back = entry               # ゲーム自身の「やめる」
                continue
            dropped.append(entry.get("text") if isinstance(entry, dict) else entry)

        if back is None:
            back = button(i18n.game(CANCEL_LABEL))    # 印は付けない＝ゲームと同じ挙動
        wanted = quests + ([back] if back is not None else [])
        if [id(b) for b in buttons] == [id(b) for b in wanted]:
            return False
        buttons[:] = wanted
        write("quest board: restricted to {!r} -> {} quest(s), dropped {}".format(
            npc_name, len(quests), dropped))
        return True

    def recheck_board(app):
        """次のフレームでもう一度間引く。

        他の MOD が同じ `update_button_display` を包んでいる場合、**読み込み順が後ろの MOD ほど外側**なので、
        その追加はこちらの間引きより後に起きる。
        次のフレームまで待てば、同じ押下で足されたものは出揃っている。
        """
        buttons = getattr(app, "buttons", None)
        if not isinstance(buttons, list):
            return
        # 掲示板を離れていたら触らない（受注画面・施設メニュー等）。
        if not any(quest_id_of_button(b) is not None for b in buttons):
            return
        if restrict_board(app, buttons):
            apply_buttons(app, None, "quest board recheck")

    # ------------------- ゲームの掲示板を、その NPC 発の依頼だけに絞る＋生成を足す
    @ctx.wrap("__main__:DisplayQuestChoice.update_button_display", required=False)
    def quest_board_buttons(orig, self, *args, **kwargs):
        """掲示板が並び終えた後に、絞り込みと自前項目の追加をする。

        依頼ボタンは作らず、ゲームが作ったものを間引くだけ。
        `quest_type` の語彙を知らずに済ませるのが設計の要点なので、
        組み立てには絶対に回らない（組み立てると
        `quest_type` の語彙が合わずに落ちる。GAME.md §2.9）。
        id は spec の `args[1]` から読むだけで取れる。

        絞るのは会話から開いたときだけ（`state["filter_npc"]`）。
        ゲーム本来の「クエスト掲示板」から開いたときは何も間引かない。
        """
        result = orig(self, *args, **kwargs)
        try:
            app = getattr(self, "app", None) or find_app()
            if app is None:
                return result
            buttons = getattr(app, "buttons", None)
            if not isinstance(buttons, list):
                write("quest board: app.buttons is {}; leaving it alone".format(
                    type(buttons).__name__))
                return result

            # 掲示板には「この話から依頼を作る」を出さない。
            # 会話画面に直接置いてあり、そちらなら会話を閉じずに生成できる。
            # 掲示板は「既にある依頼を選ぶ場所」に徹する。
            changed = restrict_board(app, buttons)

            # 他の MOD が同じ `update_button_display` を包んでこちらより外側でボタンを足す場合（読み込み順が後ろの MOD ほど外側）、
            # ここでの間引きはその追加より先に終わってしまう。
            # 次のフレームでもう一度掛け直して、後から足されたものも落とす。
            if state["filter_npc"] is not None:
                screen.schedule(lambda: recheck_board(app), 0)

            if changed:
                # **`refresh` だけでは画面が塗り替わらない**（GAME.md §2.3）。
                # しかもここはゲームが掲示板を組み終えた直後。
                # 描画はもう済んでいるので、次のフレームで塗り直す必要がある。
                # `execute` は別スレッドで走ることがあるため、
                # Clock 経由でメインスレッドに渡すのも必須。
                # `app.buttons` は上で直接いじってあるので、
                # 差し替えはせず塗り直しだけ頼む（entries=None）。
                apply_buttons(app, None, "quest board")
        except Exception:
            ctx.log_exc("quest offer: cannot adjust the quest board")
        return result

    # ---------------------------------------------- quests へのアクセス（両形式）
    # クエストは2箇所にある（`206_` の計測）。
    # 読むのはどちらでもよいが、書くときは必ず両方。
    # その作法はローダに集約してある（`ui.quest_stores` ほか。
    # `305_` / `307_` と共有。TECH.md §3.2.3）。
    quest_ids = ui.quest_ids
    quest_of = ui.quest_of
    quest_value = ui.quest_value

    # ------------------------- 片付いた依頼を会話のプロフィールに添える
    def player_name_of(app):
        # 文言に混ぜるので、引けないときは空にせず一般名詞に倒す。
        return ui.player_name(app, fallback="冒険者", limit=40)

    def talking_npc_id(app, npc):
        """会話の相手の id。**`world.characters` との同一性では引かない。**

        `311_` も同じ第4引数を書き換えるので、
        あちらが外側に居ると、届く `character_instance` は浅い複製になる。
        複製は `world.characters` のどの値とも同一ではないから、
        同一性で走査する引き方（`311_` の `npc_id_of`）はそのとき必ず空振りする。
        `.id` は複製にも写るので先に見る
        （Character が `id` を持つことは実測済み。`out/events.log` の属性ダンプ）。

        属性が読めなかったときの後ろ盾を2つ置く。
        `app.in_conversation` は相手の id の文字列で、
        `state["npc_id"]` は `ConversationStartManager` で控えた分。

        `.id` が鍵と同じ値かは、先頭の1体でしか確かめられていない（GAME.md §2.7）。
        素のオブジェクトが届いたときは同一性でも引けるので、
        両方引けた回だけ突き合わせて、食い違ったら記録する。
        当て推量で動き続けるより、ずれていることが見えている方がよい。
        """
        by_attr = getattr(npc, "id", None)
        by_attr = str(by_attr) if by_attr is not None and str(by_attr) else ""
        by_identity = ""
        characters = getattr(getattr(app, "world", None), "characters", None)
        if isinstance(characters, dict):
            for key, candidate in characters.items():
                if candidate is npc:
                    by_identity = str(key)
                    break
        if by_attr and by_identity and by_attr != by_identity:
            note_inject("WARN character id disagrees: .id={!r} but "
                        "world.characters key={!r}".format(by_attr, by_identity))
            return by_identity
        if by_attr:
            return by_attr
        if by_identity:
            return by_identity
        in_conversation = getattr(app, "in_conversation", None)
        if isinstance(in_conversation, str) and in_conversation:
            return in_conversation
        return state["npc_id"] or ""

    def completed_quests_of(app, npc_id, npc_name, lang=None):
        """この NPC が出した依頼のうち、片付いているもののタイトル（題の無い依頼の呼び名は言語 `lang` の語）。

        判定は `config['status'] == 'completed'` の1点だけ。
        観測できているのは `'incomplete'` と `'completed'` の2値だけなので
        （`206_` の census。`out/quest_flow.log`）、達成と放棄は見分けない。
        いつ終わったかも見ない。
        依頼の終わりは `quest_ends` で控えるが、使うのは依頼から戻った後の会話だけ。
        ここでやるのは事実を1つ運ぶことだけ。

        誰の依頼かは掲示板の絞り込みと**同じ** `quest_belongs_to` で判じる。

        `quest_of` は先に見つかった側を返す。
        `config` を持たない形で入っている依頼は黙って飛ばす
        （読めないものを完了扱いにしない）。
        """
        if not TELL_COMPLETED_QUESTS or MAX_COMPLETED_TOLD <= 0:
            return []
        found = []
        others = other_clients(app)
        for quest_id in quest_ids(app):
            quest = quest_of(app, quest_id)
            if quest is None:
                continue
            if ui.quest_status(quest) != ui.QUEST_COMPLETED:
                continue
            if not quest_belongs_to(app, quest_id, npc_id, npc_name, others):
                continue
            found.append((quest_id,
                          frames.short(quest_value(quest, "quest_title",
                                                   for_language(QUEST_TITLE_FALLBACKS, "依頼", lang)), 60)))
        # 新しいものから数える。
        # id は採番順なので、大きいものほど後に作られた依頼。
        # 並べ直すのは、`quest_ids` が返す順が2つの格納先の合併で決まるため
        # （素の `sorted` は辞書順で "10" < "9" になる。`ui.id_sort_key`）。
        found.sort(key=lambda pair: ui.id_sort_key(pair[0]))
        return [title for _qid, title in found[-MAX_COMPLETED_TOLD:]]

    def town_quests_of(app, npc_id, npc_name, lang=None):
        """いまいる街で片付いた依頼のうち、この NPC のものでない分を `(表に出る分, 伏せる分)` で返す。

        どちらも新しいものから `MAX_TOWN_TOLD` 件まで、`(題, 要約)` の並び。
        街は依頼の `neighboring_settlement_id`（掲示板と同じ。`quests_here`）。
        伏せる分は掲示板に出さない依頼（ローダの窓口 `board`）。
        主人公以外が片付けた依頼（ローダの窓口 `quest_claims`）は数えない。
        """
        if not TELL_TOWN_QUESTS or MAX_TOWN_TOLD <= 0:
            return [], []
        area_id = ui.area_id_of(current_area(app))
        if not area_id:
            return [], []
        others = other_clients(app)
        hidden = board.kept_off(app)
        done_by_others = {row["quest"] for row in quest_claims.claims(app, quest_claims.DONE)}
        public, secret = [], []
        for quest_id in quest_ids(app):
            quest = quest_of(app, quest_id)
            if quest is None or str(quest_value(quest, "neighboring_settlement_id", "")) != area_id:
                continue
            if ui.quest_status(quest) != ui.QUEST_COMPLETED:
                continue
            if str(quest_id) in done_by_others or quest_belongs_to(app, quest_id, npc_id, npc_name, others):
                continue
            (secret if str(quest_id) in hidden else public).append((quest_id, quest))

        def newest(rows):
            rows.sort(key=lambda pair: ui.id_sort_key(pair[0]))
            untitled = for_language(QUEST_TITLE_FALLBACKS, "依頼", lang)
            # 依頼名は会話のプロンプトの材料なので切らない（英語の名前が 60 字で欠けていた）。
            return [(frames.short(quest_value(quest, "quest_title", untitled), None), summary_of(quest))
                    for _qid, quest in rows[-MAX_TOWN_TOLD:]]
        return newest(public), newest(secret)

    def summary_of(quest):
        """依頼の要約の頭の1行。MOD が足した【…】の注記（`336_` の裏の仕事の倍率など）は落とす。"""
        text = quest_value(quest, "request_summary", "")
        if not isinstance(text, str):
            return ""
        line = text.strip().split("\n", 1)[0]
        while "【" in line and "】" in line[line.index("【"):]:
            start = line.index("【")
            line = line[:start] + line[line.index("】", start) + 1:]
        return line.strip()

    # ------------------------------------ 依頼の終わりの控え
    # 置き場は `sys`（`apply()` は1プロセスで何度も走る。`WorldStore` の決まり。TECH.md §3.5）。
    returns = getattr(sys, RETURNS_STORE_ATTR, None)
    if returns is None:
        returns = WorldStore(ctx, RETURNS_DIRNAME, write=write)
        setattr(sys, RETURNS_STORE_ATTR, returns)
    returns.rebind(ctx, write)

    def remember_quest_end(app):
        """依頼が終わる時点で、出発前の会話が現在ログに残っている相手と、終わった依頼を控える。

        `day` が変われば現在ログは人生ログへ移る（GAME.md §2.25）ので、`waiting` はその日だけ使う。
        `fresh` は依頼人と話すまで残す。
        """
        characters = getattr(getattr(app, "world", None), "characters", None)
        waiting = sorted((str(key) for key, character in list(characters.items())
                          if getattr(character, "current_log", None)), key=ui.id_sort_key) \
            if isinstance(characters, dict) else []
        quest_id = ui.current_quest_id(app)
        key = returns.playthrough(app)
        with returns.lock:
            bucket = returns.load(key)
            fresh = list(bucket.get("fresh") or [])
            if quest_id is not None and str(quest_id) not in fresh:
                fresh.append(str(quest_id))
            bucket.update(day=ui.game_day(app), waiting=waiting, fresh=fresh[-MAX_FRESH_QUESTS:])
            returns.save(key)
        write("quest end: quest {!r}, {} character(s) spoke before leaving".format(quest_id, len(waiting)))

    def spoke_before_leaving(app, npc_id):
        """今日の依頼に出る前に話したきりの相手か。一緒に行った仲間は外す。"""
        if not TELL_QUEST_ABSENCE or not npc_id:
            return False
        bucket = returns.load(returns.playthrough(app))
        if bucket.get("day") != ui.game_day(app) or str(npc_id) not in (bucket.get("waiting") or ()):
            return False
        try:
            return str(npc_id) not in party_ids(app)
        except Exception:
            # 同行者に「離れていた」と言わない側に倒す。
            ctx.log_exc("quest offer: cannot read the party roster")
            return False

    def awaits_first_report(app, npc_id, npc_name, lang=None):
        """この相手が依頼人で、片付いたばかりの依頼があれば、その題（戻って最初の会話か）。無ければ None。"""
        others = other_clients(app)
        for quest_id in returns.load(returns.playthrough(app)).get("fresh") or ():
            quest = quest_of(app, quest_id)
            if ui.quest_status(quest) == ui.QUEST_COMPLETED \
                    and quest_belongs_to(app, quest_id, npc_id, npc_name, others):
                return frames.short(quest_value(quest, "quest_title",
                                                for_language(QUEST_TITLE_FALLBACKS, "依頼", lang)), 60)
        return None

    def forget_return_for(app, npc_id):
        """話し終えたら、この相手の分を控えから外す。次からはふつうの会話。"""
        if not npc_id:
            return
        # 名前は切らない（`quest_notes` と同じ。照合に使う）。
        npc_name = ui.character_name(app, npc_id, limit=None, fallback="")
        others = other_clients(app)
        key = returns.playthrough(app)
        with returns.lock:
            bucket = returns.load(key)
            waiting = [row for row in bucket.get("waiting") or () if row != str(npc_id)]
            fresh = [quest_id for quest_id in bucket.get("fresh") or ()
                     if not quest_belongs_to(app, quest_id, npc_id, npc_name, others)]
            if waiting != (bucket.get("waiting") or []) or fresh != (bucket.get("fresh") or []):
                bucket.update(waiting=waiting, fresh=fresh)
                returns.save(key)

    def completed_block(app, npc_id, npc_name, lang=None):
        """プロフィール欄に足す本文。言うことが無ければ空文字。

        `lang` は足す先のリクエストの言語（`modnpc` の `info["lang"]`。省けば今のプロンプトの言語）。
        """
        player = player_name_of(app)
        parts = []
        if spoke_before_leaving(app, npc_id):
            parts.append("{}\n{}".format(prompt_text(ABSENCE_HEADING, ABSENCE_HEADING_EN, lang),
                                         prompt_text(ABSENCE_BODY, ABSENCE_BODY_EN, lang).format(player=player)))
        titles = completed_quests_of(app, npc_id, npc_name, lang)
        if titles:
            body = prompt_text(COMPLETED_BODY, COMPLETED_BODY_EN, lang).format(player=player)
            if awaits_first_report(app, npc_id, npc_name, lang) is None:
                body += prompt_text(COMPLETED_QUIET, COMPLETED_QUIET_EN, lang)
            item = prompt_text(COMPLETED_ITEM, COMPLETED_ITEM_EN, lang)
            parts.append("{}\n{}\n{}".format(
                prompt_text(COMPLETED_HEADING, COMPLETED_HEADING_EN, lang),
                "\n".join(item.format(title=title) for title in titles),
                body))
        # 同行している相手は噂で聞く側ではない（その場に居たことがある）。
        if not is_party_member(app, npc_id):
            public, secret = town_quests_of(app, npc_id, npc_name, lang)
            item = prompt_text(TOWN_ITEM, TOWN_ITEM_EN, lang)
            separator = for_language(ITEM_SEPARATORS, "：", lang)
            for rows, heading, body in ((public, prompt_text(TOWN_HEADING, TOWN_HEADING_EN, lang),
                                         prompt_text(TOWN_BODY, TOWN_BODY_EN, lang)),
                                        (secret, prompt_text(SECRET_HEADING, SECRET_HEADING_EN, lang),
                                         prompt_text(SECRET_BODY, SECRET_BODY_EN, lang))):
                if rows:
                    parts.append("{}\n{}\n{}".format(
                        heading.format(player=player),
                        "\n".join(item.format(title=title, summary=summary).rstrip(separator)
                                  for title, summary in rows),
                        body.format(player=player)))
        return "\n\n".join(parts)

    #: 注入の結末。直前と同じ内容なら書かない（会話は1ターンに何度も回る）。
    note_inject = ctx.logger(LOG_BASENAME, dedup=True)

    #: ボタンを出さなかった理由。同じ理由が続く間は書かない（`refresh_choice_buttons` は並べ直しのたびに走る）。
    note_skip = ctx.logger(LOG_BASENAME, dedup=True, tag="no offer:")

    def quest_notes(info):
        """会話5関数の相手の `profile` に足す、片付いた依頼の事実。

        ローダの `modnpc` の notes から呼ばれる（複製と差し替えは関所が1回だけ行う。TECH.md §5.7）。
        素通りするときも黙っては降りない。
        理由が残らないと、注入が効いていないことに気付けない。
        """
        if not TELL_COMPLETED_QUESTS and not TELL_TOWN_QUESTS and not TELL_QUEST_ABSENCE:
            return None
        label = info.get("site")
        npc = info.get("character")
        app = info.get("app") or find_app()
        if app is None:
            note_inject("{}: no running app".format(label))
            return None
        npc_id = talking_npc_id(app, npc)
        # 名前は切らない（`current_talk` と `remember_client` も切らない）。
        # 依頼人の名前としてセーブの client_name に書き、`quest_belongs_to` の名前照合にも使うので、
        # どこかで切ると長い名前で「…」付きの名前が残り、照合も外れる。
        npc_name = ui.character_name(app, npc_id, limit=None, fallback="") if npc_id else ""
        if not npc_name:
            npc_name = frames.short(getattr(npc, "name", ""), None)
        if not npc_id and not npc_name:
            note_inject("{}: cannot name the character ({})".format(
                label, type(npc).__name__))
            return None
        # 言語はローダが渡すリクエストの言語（包んだ会話の関数のモジュールの言語）。前の版のローダには無いので今のプロンプトの言語
        addition = completed_block(app, npc_id, npc_name, info.get("lang"))
        if not addition:
            note_inject("{}: no completed quest for {!r} ({})".format(
                label, npc_name, npc_id))
            return None
        note_inject("{}: {!r} ({}) +{} chars into profile".format(
            label, npc_name, npc_id, len(addition)))
        return addition

    def opening_situation(app, npc_id, npc_name, lang=None):
        """第一声に足す状況（言語 `lang` の文）。足すことが無ければ None。依頼の題は依頼人にだけ渡す。"""
        player = player_name_of(app)
        title = awaits_first_report(app, npc_id, npc_name, lang) if TELL_COMPLETED_QUESTS else None
        if title is not None:
            return prompt_text(OPENING_REPORTED, OPENING_REPORTED_EN, lang).format(player=player, title=title)
        if spoke_before_leaving(app, npc_id):
            return prompt_text(OPENING_RETURNED, OPENING_RETURNED_EN, lang).format(player=player)
        return None

    def knows_finished_quests(app, npc_id, npc_name):
        """この相手に片付いた依頼を知らせているか（依頼人の節か、表の噂の節）。"""
        if completed_quests_of(app, npc_id, npc_name):
            return True
        return not is_party_member(app, npc_id) and bool(town_quests_of(app, npc_id, npc_name)[0])

    def quest_prompt(info):
        """第一声の状況と、依頼を終えたと言われたときの決まりを足す（ローダの `modnpc` の `prompt`）。

        `messages` と `response_prompt_instruction` は引数の写しなので、ゲームの会話履歴には残らない。
        """
        site, args = info.get("site"), info.get("args")
        app = info.get("app") or find_app()
        if app is None or not isinstance(args, dict):
            return
        npc_id = str(info.get("npc_id") or "")
        # 足す文の言語はリクエストの言語（`quest_notes` と同じ）
        lang = info.get("lang")
        # 名前は切らない（`quest_notes` と同じ。照合に使う）。
        npc_name = ui.character_name(app, npc_id, limit=None, fallback="") if npc_id else ""
        if site == "conversation_starter":
            messages = args.get("messages")
            if isinstance(messages, list) and messages and isinstance(messages[-1], dict) \
                    and isinstance(messages[-1].get("content"), str):
                situation = opening_situation(app, npc_id, npc_name, lang)
                if situation:
                    last = dict(messages[-1], content=messages[-1]["content"] + "\n" + situation)
                    args["messages"] = messages[:-1] + [last]
                    note_inject("opening: {!r} ({}) {}".format(npc_name, npc_id, situation[:40]))
        elif site in REPORT_SITES:
            text = args.get("response_prompt_instruction")
            if isinstance(text, str) and knows_finished_quests(app, npc_id, npc_name):
                args["response_prompt_instruction"] = (
                    text.rstrip() + "\n"
                    + prompt_text(REPORT_RULE, REPORT_RULE_EN, lang).format(player=player_name_of(app)))
                note_inject("{}: report rule for {!r} ({})".format(site, npc_name, npc_id))

    # ================================================================ フック
    def offer_slot(buttons):
        """「依頼を受ける」を挿す位置と、そこがどの画面かを返す。

        判定は文字列ではなく spec のクラス名で行う。
        表記や言語設定に依存しないし、
        依頼一覧そのもの（`QuestChoiceManager` が並ぶ）にはどちらの目印も無いので入れ子にならない。

            ConversationEndManager がある → 会話画面
                実測: 会話中の app.buttons は ['会話を終了する'] の1個だけ。
                その 手前 に挿す（会話終了は最後に置きたい）
            DisplayTalkChoice がある       → 施設のルートメニュー
                会話相手を選べる場所 ＝ 施設のルート。「会話する」の 隣
        """
        for index, entry in enumerate(buttons):
            name = spec_cls_name(entry)
            if name == "ConversationEndManager" and "conversation" in OFFER_SITES:
                return index, "conversation"
            if name == "DisplayTalkChoice" and "facility" in OFFER_SITES:
                return index + 1, "facility"
        return None, None

    def refresh_choice_buttons(self, _buttons):
        """会話から開いた掲示板を、組み直しのたびに間引き直す（ローダの窓口 `choices` から、組み直しの前に呼ばれる）。

        **ボタンを出したい MOD は必ず描画経路を通る**ので、
        読み込み順が後ろで（＝こちらより外側で）足されたものもここで落ちる。
        掲示板かどうかは依頼ボタンの有無で見る。
        受注画面（受ける/やめとく）には依頼ボタンが無いので、そちらは巻き込まない。
        """
        try:
            buttons = getattr(self, "buttons", None)
            on_board = state["board_open"] or (
                isinstance(buttons, list)
                and any(quest_id_of_button(b) is not None for b in buttons))
            if isinstance(buttons, list) and state["filter_npc"] is not None and on_board:
                if restrict_board(self, buttons):
                    screen.schedule(lambda: apply_buttons(self, None,
                                                          "quest board recheck"), 0)
            if isinstance(buttons, list):
                # 版6までの印の付いた自前のボタン（窓口が印を付け直したもの）。いまは窓口が組むので落とす
                old = [b for b in buttons if isinstance(b, dict) and MARK in b and not choices.ours(b)]
                if old:
                    buttons[:] = [b for b in buttons if not any(b is d for d in old)]
                    write("dropped {} offer button(s) with the older mark: {}".format(
                        len(old), [b.get("text") for b in old]))
        except Exception:
            ctx.log_exc("quest offer: cannot restrict the quest board")

    def offer(app, view):
        """会話に「この話から依頼を作る」と「依頼を受ける（話を切り上げる）」を出す（窓口 `choices` が組み直しのたびに呼ぶ）。

        会話画面か施設のルートメニューかは**文字列ではなく spec で**判定する（`offer_slot`）。
        人物が揃うまで（ロードの途中）は窓口がこの関数を呼ばないので、仲間かどうかを見誤らない（VERIFICATION.md §3.102）。
        """
        at, where = offer_slot(view.buttons)
        if at is None:
            return None
        confined, by = confinement.why(app)
        if confined:
            # 主人公が閉じ込められている（牢の中の会話など。ローダの窓口 `confinement`）。
            # 依頼を受ければ牢から出られてしまうので、どちらも出さない。
            note_skip("confined by {} ({}): no quest offer".format(by, confined))
            return None
        if where == "conversation" and is_party_member(app, view.partner):
            # 同行している相手には出さない。相手は画面の「会話を終了する」から読む（`ui.conversation_partner`）。
            note_skip("party member {!r} ({}): not a client".format(
                ui.character_name(app, view.partner), view.partner))
            return None
        if where == "conversation":
            refused, by = quest_clients.declined(app, view.partner)
            if refused:
                # 依頼人にならない相手（事件のあいだだけ居る人物など。ローダの窓口 `quest_clients`）。
                # 依頼を作っても、相手が居なくなれば依頼人の居ない依頼が残る。
                note_skip("{!r} ({}) is not a client, says {} ({})".format(
                    ui.character_name(app, view.partner), view.partner, by, refused))
                return None
        if where == "conversation":
            place = choices.before("ConversationEndManager")     # 会話終了は最後に置きたい
            label = t(CONVERSATION_OFFER_LABEL)
        else:
            place = choices.after("DisplayTalkChoice")           # 「会話する」の隣
            label = t(OFFER_LABEL)
        out = []
        if where == "conversation" and ENABLE_GENERATION:
            # 会話画面には「この話から依頼を作る」も置く。
            # 掲示板を経由しないので会話を閉じずに生成できる。依頼は世界に登録されるので、受注は後から掲示板でできる。
            transcript, _id, npc_name = current_talk(app)
            if transcript:
                generate = t(GENERATE_NAMED_LABEL, name=npc_name) if npc_name else t(GENERATE_LABEL)
                out.append(choices.Choice(generate, place=place,
                                          on_press=lambda app: press(app, "generate", generate)))
        if where == "conversation" and FILTER_BY_NPC and not quests_of_partner(app, view.partner):
            # 絞り込んだ掲示板が「やめる」だけになる相手には出さない。
            note_skip("{!r} ({}) has no quest on the board here".format(
                ui.character_name(app, view.partner), view.partner))
        else:
            out.append(choices.Choice(label, place=place, on_press=lambda app: press(app, "offer", label)))
        if not out:
            return None
        shown = (where, tuple(choice.text for choice in out))
        if state.get("last_offer") != shown:
            state["last_offer"] = shown
            write("offering {} in the {} menu".format(list(shown[1]), where))
        return out

    def quests_of_partner(app, npc_id):
        """会話の相手が出した、この土地の掲示板に出る未完了の依頼の id。

        掲示板の絞り込み（`restrict_board`）と同じ `quest_belongs_to` で判じる。
        相手の名前は押したときの絞り込みと同じく 40 字で切る（`current_talk`）。
        掲示板に出さない依頼（ローダの窓口 `board`）は数えない。押しても一覧に出ない。
        """
        if not npc_id:
            return []
        npc_name = frames.short(getattr(npc_of(app, npc_id), "name", ""), 40)
        hidden = board.kept_off(app)
        others = other_clients(app)
        return [qid for qid, _quest in quests_here(app)
                if qid not in hidden and quest_belongs_to(app, qid, npc_id, npc_name, others)]

    def press(app, action, text):
        """自前のボタンが押された（窓口が押されたボタンの処理として呼ぶ）。"""
        write("pressed {!r} ({})".format(text, action))
        # 直接やらずにゲームの経路（process_choice）に乗せる。
        # でないと画面が塗り替わらない。
        # `start_phase` の説明を参照。
        start_phase(app, action, text)
        return None

    def look_at_press(self, entry, _button_index):
        """どのボタンが押されても先に通る（窓口の `intercept`）。押下は握らない。"""
        # 何を押してもその画面からは離れる。
        # 掲示板の印はここで降ろす（受注画面まで間引きを持ち込まないため）。
        state["board_open"] = False
        action = entry.get(MARK) if isinstance(entry, dict) else None
        if action is None and choices.ours(entry) and entry[choices.CHOICE_KEY].get("owner") == state["owner"]:
            action = "declared"          # 窓口が組んだこの MOD のボタン（会話の依頼の2つ）。ほかの MOD のは素の押下と同じに扱う
        after_quest = state["quest_pressed"]
        state["quest_pressed"] = False
        if action is None:
            # ゲーム本来の「クエスト掲示板」が押されたら絞り込みを解く。
            # そちらは全件が出るべきで、こちらの都合を持ち込まない。
            if spec_cls_name(entry) == "DisplayQuestChoice" and state["filter_npc"]:
                write("filter cleared: the game's own quest board was opened")
                state["filter_npc"] = None
            elif quest_id_of_button(entry) is not None:
                # 一覧の依頼を押した。次の受注画面の押下までは同じ一覧の中に居る。
                state["quest_pressed"] = True
            elif not after_quest and state["filter_npc"]:
                # 一覧の外（「やめる」で戻った先など）の押下。残すと、後で開いた別の掲示板
                # （`336_` の裏の依頼掲示板など）まで会話の相手で絞られ、「やめる」だけになる。
                write("filter cleared: pressed outside the board")
                state["filter_npc"] = None
        return False

    # 選択肢と押下はローダの窓口 `choices`（TECH.md §3.3.14）に預ける。
    # 会話の依頼の2つは宣言型の口（`offer`）。
    # 掲示板の間引きはゲームのボタンを間引くので `refresh` のまま
    state["owner"] = choices.provide(ctx, screen, refresh=refresh_choice_buttons, intercept=look_at_press,
                                     offer=offer, labels=OUR_LABELS)

    @ctx.wrap("__main__:ConversationStartManager.__init__", required=False)
    def conversation_start(orig, self, *args, **kwargs):
        # 誰と話しているか。
        # 生成した依頼の依頼人にする。
        character_id = frames.arg(args, kwargs, "character_id", 1)   # (app, character_id)
        state["npc_id"] = str(character_id) if character_id is not None else None
        return orig(self, *args, **kwargs)

    def finish_conversation(call):
        """会話を閉じる前に書き起こしを控える（ローダの窓口 `talks` の `FINISH` の前。TECH.md §3.3.21）。

        施設の選択肢から「依頼を受ける」に入る経路では、
        押された時点で既に会話は終わっている。
        `current_conversation_history` が片付けられた後では手遅れなので、
        必ず元の処理より前に取る。相手（`call.partner`）も窓口が元の処理の前に読んでいる。
        """
        try:
            app = call.app
            if app is not None:
                remember_talk(app)
                forget_return_for(app, call.partner or state["npc_id"])
        except Exception:
            ctx.log_exc("quest offer: cannot remember the talk")
        state["npc_id"] = None

    talks.on(owner, ctx, (talks.FINISH,), before=finish_conversation, write=write)

    def quest_end_before(call):
        """依頼の終わり。依頼のデータはこの中で片付くので、元の処理より前に控える（ローダの窓口 `quest_ends`）。"""
        if call.app is not None:
            remember_quest_end(call.app)

    quest_ends.on(owner, ctx, before=quest_end_before, write=write)

    def before_move(call):
        """施設を移る前（ローダの窓口 `arrivals`。TECH.md §3.3.21）。"""
        # 控えた会話は数手で忘れる。
        # 何十手も前の立ち話から依頼が生えると因果が繋がらないため。
        # 移動したら絞り込みは解く。
        # その場を離れた以上、次に掲示板を開くのは別の文脈のはず。
        if state["filter_npc"] is not None:
            state["filter_npc"] = None
        last = state["last_talk"]
        if last is not None:
            last["moves"] -= 1
            if last["moves"] <= 0:
                write("forgot the talk with {!r}".format(last["npc_name"]))
                state["last_talk"] = None

    arrivals.on(owner, ctx, (arrivals.FACILITY,), before=before_move, write=write)

    # ------------------------------------- 生成プロンプトへ会話を差し込む
    # 生成への差し込みはローダの窓口が1枚だけ包む（`generate_quest` が `offer` で置く。TECH.md §3.3.30）。
    quest_generation.install(ctx, write)

    def conversation_brief(npc_name, transcript, persona):
        """生成の `area_description` に足す文（会話の書き起こしと、過去の会話から分かっている人物像）。

        引数を足すのではなく既存の自由記述欄に載せるだけなので、
        出力スキーマ（QuestStructure）にも呼び出し側にも一切影響しない。
        """
        persona = persona or ""
        client = npc_name or for_language(CLIENT_FALLBACKS, "依頼人")
        if llm.for_language({"en": True}):
            # 英語表示のゲームの生成のプロンプトには英語の文を足す（日本語の文は下のまま）。
            addition = BRIEF_EN.format(npc=client, transcript=transcript)
            if persona:
                addition += BRIEF_PERSONA_EN.format(npc=client, persona=persona)
            return addition
        addition = (
            "\n\n【この依頼の発端 ― 最優先で反映すること】\n"
            "以下は依頼人「{npc}」が冒険者に持ちかけた会話の記録である。\n"
            "この会話で持ち出された困り事・頼み事をそのまま依頼の中身にすること。\n"
            "会話に出てこない別件を新たに作ってはならない。\n"
            "- client_name は必ず「{npc}」とすること。\n"
            "- request_summary は、この会話で頼まれた内容を依頼文にしたものとすること。\n"
            "- client_statement は、この会話から読み取れる依頼人の内心・事情とすること。\n"
            "- 舞台となるエリアは、会話で語られた場所に沿って設計すること。\n"
            "--- 会話の記録 ---\n{transcript}\n--- 記録ここまで ---"
        ).format(npc=npc_name or "依頼人", transcript=transcript)

        # 過去の会話から分かっている依頼人の人となり（`311_` の控え）。
        # この会話の記録より後ろに置く。
        # 依頼の中身を決めるのはあくまで今の会話で、
        # 人物像は client_statement の口ぶりを寄せるためのもの。
        if persona:
            addition += (
                "\n\n【依頼人「{npc}」について過去の会話から分かっていること】\n"
                "client_statement の口ぶりと動機をこの人物像に沿わせること。\n"
                "ただし、ここに書かれた事柄を依頼の中身にしてはならない"
                "（依頼の中身は上の会話の記録だけから決める）。\n"
                "--- 人物像 ---\n{persona}\n--- 人物像ここまで ---"
            ).format(npc=npc_name or "依頼人", persona=persona)

        return addition

    def generated(result):
        """差し込んだ生成が返したもの（窓口の `after`）。"""
        if isinstance(result, dict):
            write("inject: generated {!r} client={!r}".format(
                result.get("quest_title"), result.get("client_name")))
        else:
            write("inject: generator returned {}".format(frames.repr_value(result)))

    # ------------------- 会話5関数に「片付いた依頼」を伝える
    # 5本ともプロフィール欄を通して伝える（引数を足さない）。
    # 出力にも呼び出し側にも影響しないのは
    # `random_quest_generator` の `area_description` と同じ理屈。
    #
    # `master_ai_facilitator_from_conversation` はこの5本を通らないので、
    # そちらには届かない（GAME.md §2.25。`311_` と同じ限界）。
    # 足すのはローダの `modnpc` の notes（自分で包まない）。足す順は前に自分で包んでいたときの
    # 重なりと同じ（`NOTES_PRIORITY`）。
    modnpc.install(ctx, write=write)
    modnpc.register(owner, modnpc.ANY, notes=quest_notes, prompt=quest_prompt, priority=NOTES_PRIORITY, write=write)

    ctx.log("quest from conversation: sites={} generation={} "
            "completed_note={} log={}".format(
                "/".join(OFFER_SITES),
                ENABLE_GENERATION, TELL_COMPLETED_QUESTS, log_path))
