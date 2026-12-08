# -*- coding: utf-8 -*-
"""会話から NPC の素性を書き足していく。ゲームの素のプロフィールは消さない。

ゲームが NPC に持たせている `profile` / `personality` は世界生成の時に決まり、
その後の会話でどれだけ人となりが見えても増えない。
人生ログ（`life_log`）は出来事の記録で、
「何が好きか」「誰と繋がっているか」を引くようには出来ていない。

一方、**会話の出来事そのものはゲーム自身が覚えている**。
会話を正規の経路で閉じると `conversation_resolver` が要約を `current_log` へ追記し、
それは同じ相手との次の会話のプロンプトに毎回全文載る（GAME.md §2.25・`213_` の実測。
ただし正規以外の抜け方で要約が走るかは未実測。同節の注意を参照）。
だからこの mod まで出来事のあらすじを覚えると、
同じ事実が
`current_log`・注入プロフィール・`about_player` の3箇所で同一プロンプトに並ぶ。
3者は言い換えの関係なので `102_` でも畳めない。
そこで抽出には出来事の経過を書かないと指示している（`build_messages`）。
この mod が足す価値は「何があったか」ではなく「どういう人物か」で、
出来事はゲームの記録に任せる。

```
    プレイヤーが1行入力
        │
        ├─ conversation_facilitator ── 注入 ── NPC の profile に控えを足す
        │        │                              （人物像 ＋ プレイヤーへの認識）
        │        └─ NPC の返答
        │
        └─ 返答が描画された次のフレーム
                 └─ 自前 LLM ── JSON で受け取る ── state/npc_profiles/<世界名>.json
```

控えは1人につき2欄ある:

    profile        その人物自身の像（性格・嗜好・経歴・目標・秘密）
    about_player   **その人物から見たプレイヤー**（呼び方・感情・約束・貸し借り）

分けているのは、片方に混ぜると要約のたびに弱い方が食われるため。
「前に頼んだ件を覚えている」という手応えは `about_player` が担っていて、
これが人物像の文章に溶けると真っ先に消える。

3つめはいつの話か。
宿泊は数ヶ月飛ぶことがあるのに、ゲームが会話に渡すのは人生ログの日付だけで、
「前にこの人と話したのがいつか」はどこにも無い。
だから日が飛んだ次の会話が数秒前の続きのように始まる。
最後に話したゲーム内の日（`world.days_elapsed`）を控えて経過を添えるが、**日数だけを渡して解釈は指示で縛る**。
そのまま見せると毎回「久しぶり」になるので、
「同じ土地に留まっている間は日々見かけているはず」を併せて言う。
実際に離れていたかはゲーム自身が渡している滞在歴が語れるので、こちらは判定しない。

この2欄はどちらも毎回まるごと書き直されるので、統合のたびに細部が落ちる。
落ちた分の拠り所が3つめの欄 `facts`（追記専用）で、
次の抽出に差し戻して書き戻させる（`recent_facts`）。
ゲームの記憶もこの
mod の2欄も書き換えで更新される以上、**追記でしか伸びない記録はここだけ**になる。

## この mod が守っている決め事

**ゲームのセーブ構造に独自キーを足さない**（TECH.md §6）。
控えは `state/npc_profiles/<世界名>.json` に置く。
`out/` は世界を跨いで残るので、
世界ごとにファイルを分けないと別の世界の人物像が湧く（`306_` と同じ）。

会話5関数へ足す文は、ローダの `modnpc` の notes に預ける（TECH.md §5.7）。
NPC の複製と `profile` への差し込みは関所が行い、NPC 本体も `messages` も触らない。
本体を書き換えるとセーブや別スレッドへ漏れ、
履歴を書き換えると要約・関係性の更新に波及する。

抽出は専用ワーカーで順番に回す。
返答後の次フレームでは、会話と NPC の文字列をコピーしてキューへ渡すだけ。
LLM 待ちの間も Kivy のメインスレッドを止めない。
続けて来たターンは直列に処理し、後の更新は前の控えを読む。

安全側の倒し方は「変更しない」。
捏造された素性の永続化が最悪の壊れ方なので、
空応答・LLM 不在・例外・読めない返却は既存の控えを維持する。

## 受け取りは JSON。**ゲームの構造化出力の経路は使わない**

抽出の結果は「更新後の全文」だけでなく「変わったのか」「何が新しく分かったのか」も要る。
以前は日本語の言い回し（「変更なし」「新しく分かった事は無い」）を照合していたが、
これは小さいモデルほど揺れる。
そこで **JSON オブジェクト1個** を出させて読む（`parse_result`）。

`send_request(manager_name, message, structure, ...)` に
pydantic モデルを渡す経路はゲーム自身が持っているが、こちらからは使わない:

- 引数の形を間違えると例外がゲームの内部スレッドで上がり、**呼び出しが永久に返らない**（GAME.md
  §2.12）。
  この mod の抽出は1本のワーカーで直列に回しているので、
  1回返らないと以後の抽出が全部止まる
- 構造化経路は空 `Literal[]` と `$defs` の肥大という既知の壊れ方を抱えている（`105_` /
  `203_`）。
  他人のスキーマの都合をこの mod が背負う理由が無い

`send_request_with_no_structure` は `str` を返すだけで、
返らない経路もスキーマも増えない。
読めない返却は「変更しない」に倒せば済む。

## 覚えたことは他の mod も読む。**渡すのはファイルで、関数ではない**

依頼の文面を作る `301_` は、依頼主の人物像をこの mod の控えから読む。
ただし **mod が mod を import することはしない**（TECH.md §3.2.3 / §3.7 の作法）。
ローダは mod を `instantale_mod_<フォルダ名>` で登録するので、
番号を振り直した瞬間に名前で掴む側が壊れる。
共有してよいのはローダの `instantale_modloader.*` だけで、
mod どうしは同じ場所を読むことで繋がる。

そのため `state/npc_profiles/<世界名>.json` の形は、
この mod の内部表現ではなく **mod をまたいだ取り決め**として扱う（MODS.md の
`311_` の項に書いてある）。
鍵の並びを `RECORD_KEYS` で固定しているのはこのため。
読む側はファイルが無ければ何も足さない。
この mod を切っていても、まだ一度も会話していなくても成立する。

依頼の報告の手続きをその場で作った発言は、変わらない決まりとして残さない（VERIFICATION.md §3.115）。
記録係に片付いた依頼を渡し、依頼の報告と報酬の手続きの話を事実にしないよう指示する。
"""

import datetime
import sys

from instantale_modloader import board, frames, jobs, llm, modnpc, quest_claims, talks, ui
from instantale_modloader.state import WorldStore, world_key
from instantale_modloader.state import ordered as state_ordered

# ---- 設定（既定値は mod.json の "settings" と一致させること。
#      `tools/check_mods.py` が AST で突き合わせる）------------------------
CONVERSATION_TURNS = 8     # 抽出に載せる直近のやり取りの数
INJECT_CHARS = 1200        # 抽出LLMへの目標長（要約で収める。保存・注入では切らない）
RECORD_PLAYER_MEMORY = True   # 「その人物から見たプレイヤー」を別欄で覚えるか
FACT_LOG_LIMIT = 200       # 判明した事実の追記専用ログの上限件数（0 で記録しない）

# 記録係に渡す、片付いた依頼の件数。新しいものから数える。
# 依頼が片付いた後も NPC が報告の手続きを求めると、その発言が「決まり」として残った（実機）。
# 判断の材料で、NPC に教えるものではない。伏せた依頼（ローダの窓口 `board`）は入れない。
FINISHED_QUESTS_TOLD = 5
FINISHED_QUESTS_HEADING = "【片付いている依頼（記録の判断にだけ使う）】"
FINISHED_QUESTS_BODY = (
    "{player}はこれらを片付け、報酬も受け取っている。"
    "これらの報告や手続きがまだ残っているように記録しない。"
    "この一覧を人物像や記録に書き足さない。")
TELL_ELAPSED_DAYS = True   # 前に話してからのゲーム内日数を会話に伝えるか

#: 会話の相手の `profile` に控えを足す順（ローダの `modnpc` の notes。小さいほど先）。
#: 自分で包んでいたときの重なり（外側から 321・317・403・311・326・301）を保つ。TECH.md §3.3.21。
NOTES_PRIORITY = -3

LOG_BASENAME = "npc_profile.log"

# 世界ごとの控えを置くフォルダ。
# `state/` の下（`ctx.state_path`）。
# `out/` は消してよい場所なので、遊びの続きである人物像は置かない。
# `301_` も同じ名前でここを読む。
STATE_DIRNAME = "npc_profiles"

# 世界ごとのファイル名は `instantale_modloader.state.world_filename` が作る。
# ここに同じ規則を写さないこと（`301_` が同じファイルを読むので、
# 1文字でもずれると引けなくなる。TECH.md §3.2.3）。

# 自前の `manager_name`。
# これを付けると自分のプロンプトも `output_data/<世界>/<PC>/<manager_name>/N.json` に残り、
# 抽出の検証がオフラインでできる（GAME.md §2.12）。
MANAGER_EXTRACT = "mod_npc_profile_extract"

# 旧版 `slots` の読み取り順。
# 移行にだけ使い、新しいプロフィールは分類しない。
LEGACY_SLOTS = ("好み", "嫌悪", "経歴", "人間関係", "目標", "秘密", "約束")

# 新情報が無いときの応答。
# **JSON が読めなかったときの受け皿**でだけ使う。
# 普段は `{"changed": false}` で判断する（`parse_result`）。
NO_CHANGE = "変更なし"
EMPTY_WORDS = ("なし", "特になし", "不明", "無し", "該当なし", "none", NO_CHANGE)

#: 英語の答えの空の語（小文字。末尾の「.」「!」は落として比べる）。日本語の世界の判定には効かない形にする。
EMPTY_WORDS_EN = ("none", "nothing", "n/a", "no change", "no changes", "unchanged", "nothing new",
                  "no new information", "nothing to add", "nothing to record")
#: 英語の答えで「新しく分かったことは無い」と言っている印（小文字の部分一致。`_parse_plain`）。
NO_NEWS_MARKS_EN = ("no new information", "nothing new", "no new facts", "no new details",
                    "nothing to add", "nothing to record")
#: 上の印を見る答えの長さの上限（字）。
NO_NEWS_MAX_CHARS_EN = 200

PROFILE_HEADING = "【会話から形成された追加プロフィール】"
ABOUT_PLAYER_HEADING = "【この人物から見た{player}】"

#: 会話の相手の `profile` に足す控えの見出しと但し書きの、言語ごとの形（言語コード → 文）。
#: ゲームのプロンプトの途中に入るので、その言語の文を持つ。表に無い言語は日本語の形。
#: 英語の見出しはゲームの英語の第一声・語りのプロンプトの【…】の形に揃える。
PROFILE_HEADINGS = {"ja": PROFILE_HEADING, "en": "【Additional profile formed through conversations】"}
ABOUT_PLAYER_HEADINGS = {"ja": ABOUT_PLAYER_HEADING, "en": "【{player} as seen by this person】"}

# 控えの鍵と、ファイルに書くときの並び。
# 順番を保つ（増えた鍵を後ろに足すだけにすると、
# 後から見比べたときに人物ごとの形が揃う）。
RECORD_KEYS = ("name", "updated", "profile", "about_player", "facts", "day")

# 最後に話したゲーム内日（`world.days_elapsed`。GAME.md §2.16）。
# 控えの鍵は末尾に足す（上の註のとおり、既にある鍵の位置を動かさない）。
DAY_KEY = "day"

# 経過日数の但し書き。
# 日数だけを渡して、解釈の仕方は指示で与える。
# 宿泊は数ヶ月飛ぶことがあるので、日数をそのまま見せると必ず「久しぶり」になる。
# 一方で同じ街に居る限り日々顔は合わせているはずで、
# そこはゲーム自身が渡している滞在歴（`area_residency`）が語れる。
# だからこちらは「地続きに再開しない」「不在明けの再会にもしない」の2つだけを言う。
ELAPSED_HEADING = "【前に{player}と話してからの日数】"
ELAPSED_BODY = (
    "{span}。前回の会話はそれだけ前の出来事なので、続きをこの場で"
    "そのまま再開しているかのようには話さない。ただし同じ土地に留まっている"
    "間は日々見かけているはずなので、長く離れていた相手との再会のようにも"
    "扱わない。人は日数を数えていないので、何日ぶりかを具体的な数で口にしない。")

# 経過日数を大まかな言い方に丸める段（上限の日数, 言い方）。
# 生の日数を渡すと、モデルによっては「677日ぶり」とそのまま口にする。
# 人が覚えている粒度に落としてから渡す。
ELAPSED_SPANS = (
    (1, "前日"),
    (6, "数日前"),
    (12, "1週間ほど前"),
    (24, "半月ほど前"),
    (45, "ひと月ほど前"),
    (150, "数か月前"),
    (270, "半年ほど前"),
    (450, "1年ほど前"),
    (1000, "1年以上前"),
)
ELAPSED_SPAN_LONGEST = "何年も前"

#: 経過日数の但し書きの、言語ごとの形（`ELAPSED_HEADING` / `ELAPSED_BODY` / `ELAPSED_SPANS` / `ELAPSED_SPAN_LONGEST`）。
#: 会話のプロンプトに入る形だけ。抽出のプロンプト（日本語のまま）は日本語の言い方を使う。
ELAPSED_HEADINGS = {"ja": ELAPSED_HEADING, "en": "【Time since you last talked with {player}】"}
ELAPSED_BODIES = {
    "ja": ELAPSED_BODY,
    "en": ("{span}. The last conversation took place that long ago, so do not talk as if you were picking it up "
           "right where it left off. However, as long as you both stay in the same land, you would have been "
           "seeing each other day to day, so do not treat this as a reunion after a long separation either. "
           "People do not count the days, so do not say the exact number of days."),
}
ELAPSED_SPANS_BY_LANGUAGE = {
    "ja": (ELAPSED_SPANS, ELAPSED_SPAN_LONGEST),
    "en": (((1, "The day before"), (6, "A few days ago"), (12, "About a week ago"), (24, "About half a month ago"),
            (45, "About a month ago"), (150, "A few months ago"), (270, "About half a year ago"),
            (450, "About a year ago"), (1000, "Over a year ago")), "Years ago"),
}

#: 名前が引けないときの言い方（会話のプロンプトに入る形）。
NPC_FALLBACKS = {"ja": "その相手", "en": "that person"}
PLAYER_FALLBACKS = {"ja": "冒険者", "en": "the adventurer"}

#: `INJECT_CHARS` は全角の字数で決めた目安。抽出のプロンプトに書く上限は、英語では同じ中身が収まる長さにする
#: （言語コード → 倍率。ゲームの訳の表で、15字以上の文の英語は日本語の約 2.0〜2.2 倍、上位1割で 2.75 倍。その間の 2.5 倍）。
#: 表に無い言語は日本語の字数のまま。
INJECT_SCALE = {"ja": 1, "en": 2.5}

#: 抽出のプロンプト（日本語のまま）に、日本語でない世界でだけ足す決まり。記録は会話のプロンプトに入るので、その言語で書かせる。
RECORD_LANGUAGE_RULE = "- profile・about_player・new_facts はすべて{language}で書く"

# 抽出LLMに書かせる JSON の鍵。
KEY_CHANGED = "changed"
KEY_PROFILE = "profile"
KEY_ABOUT_PLAYER = "about_player"
KEY_NEW_FACTS = "new_facts"

# `about_player` の目標長。
# `INJECT_CHARS` から導く（設定を増やさない）。
ABOUT_PLAYER_RATIO = 2

# 抽出のときに差し戻す「判明済みの事実」の上限（件数）。
# 設定にはしない。
# 増やすほど落ちた事実が戻りやすいが、抽出の頼み文が伸びる。
# 1人あたりの `facts` は数件〜20件程度なので、40件あればほぼ全部が載る。
# 文字数では切らない（1件は抽出が書く短い文。VERIFICATION.md §3.95）。
FACT_RECALL = 40
FACTS_HEADING = "【既に記録した事実】"

# 構造化出力に渡す制限時間（秒）。
# 必ず渡す。
# 抽出は1本のワーカーで直列に回しているので、
# 1回返らないと以後の抽出が全部止まる（GAME.md §2.12）。
EXTRACT_TIMEOUT = 120

# 待ち行列へ積んだままにする仕事の上限。
# ワーカーが（返らない推論などで）止まったときに、
# 会話を続けるだけで際限なく溜まるのを防ぐ。
# 溢れたら古い方を捨てる。
# 新しい会話ほど人物像に効くため。
MAX_PENDING = 8

# ワーカーと控えの置き場所。
# **`apply()` の中で作ってはいけない**（TECH.md §3.4）。
# `apply()` は再注入と遅延当て直しで最大8回走り、
# そのたびにワーカーの控えが `None` に戻る。
# 前の世代のワーカーがまだ生きている間に2本目が起動し、
# しかも控えの錠が別インスタンスになるので、
# 2本が同じ `state/npc_profiles/<世界>.json` を排他なしで
# read-modify-write できてしまう。
# 注入し直すとこのモジュール自体が読み込み直されるため、モジュール変数では足りない。
# `sys` に置けば世代をまたいで同じ1組を共有できる（`118_` と同じ手）。
STATE_STORE_ATTR = "__instantale_npc_profile_memory_store__"


def ordered_bucket(bucket):
    """控えを書く前に、1件ずつ `RECORD_KEYS` の並びへ直す。

    順が動くと `state/` の差分を読んだときに全行が動いて見える。
    """
    return {npc_id: ordered_record(record) for npc_id, record in bucket.items()}


def ordered_record(record):
    """控え1件を `RECORD_KEYS` の並びに直す。知らない鍵は落とさず後ろへ回す。

    並びを固定するのは、この JSON が mod をまたいだ取り決めだから（`301_` が読む）。
    人物ごとに鍵の順が違うと、差分を見たときに何が増えたのか分からない。
    旧版の `slots` のような知らない鍵を捨てないのは、
    移行を1度きりにせず何度でもやり直せるようにするため。
    並べ方はローダの `state.ordered`（同じ答え）。
    """
    return state_ordered(record, RECORD_KEYS)


def elapsed_days(record, today):
    """前に話してからのゲーム内日数。分からない・同じ日・巻き戻りなら `None`。

    巻き戻り（古いセーブを読み込んだ）で負になった場合も `None` に倒す。
    「-30日ぶりだ」と言わせるより、何も言わせない方が害が小さい。
    """
    if not isinstance(record, dict) or today is None:
        return None
    before = record.get(DAY_KEY)
    if isinstance(before, bool) or not isinstance(before, (int, float)):
        return None
    days = int(today) - int(before)
    return days if days > 0 else None


def form_of(table, lang="ja"):
    """言語ごとの形の表から、言語 `lang` の形。表に無い言語は日本語の形（`llm.for_language` の `fallback`）。"""
    return llm.for_language(table, lang or "ja", fallback="ja")


def elapsed_span(days, lang="ja"):
    """経過日数を `ELAPSED_SPANS` の大まかな言い方にする。`lang` を渡すとその言語の言い方（表に無ければ日本語）。"""
    spans, longest = form_of(ELAPSED_SPANS_BY_LANGUAGE, lang)
    for limit, span in spans:
        if days <= limit:
            return span
    return longest


def elapsed_note(days, player_name, lang="ja"):
    """経過日数の但し書き。日数が無ければ空文字。`lang` は会話のプロンプトの言語（省けば日本語）。"""
    if not days:
        return ""
    return "{}\n{}".format(form_of(ELAPSED_HEADINGS, lang).format(player=player_name),
                           form_of(ELAPSED_BODIES, lang).format(span=elapsed_span(days, lang)))


def inject_chars(lang=None):
    """抽出のプロンプトに書く人物像の上限。`INJECT_CHARS` に言語 `lang`（省けば今のプロンプトの言語）の倍率を掛ける。"""
    scale = llm.for_language(INJECT_SCALE, lang) or 1
    return int(round(INJECT_CHARS * scale))


def recent_facts(record):
    """控えの `facts` から、抽出に差し戻すぶんを古い順で返す。

    人物像は毎回まるごと書き直される。
    統合のたびに細部が落ちるので、
    一度確定した事実でも数ターン後には本文から消えている。
    落ちた事実は `facts` に残っているのに、**抽出LLMはそれを見ていなかった**。
    だから書き戻せず、
    しかも既に記録した事実かどうかも判らないので同じ事実を毎ターン報告し直していた（同じ内容の言い換えが4回並ぶ）。
    ここで差し戻すと、その両方が同時に閉じる。

    件数で頭打ちにし、溢れたら古い方から落とす。
    """
    log = record.get("facts") if isinstance(record, dict) else None
    if not isinstance(log, list):
        return []
    texts = []
    for item in reversed(log):
        # 追記の形は `{"at":…, "text":…}`。
        # 素の文字列で書かれていても拾う（このファイルは
        # mod をまたいだ取り決めなので、形を決めつけない）。
        text = item.get("text") if isinstance(item, dict) else item
        if isinstance(text, str) and text.strip():
            texts.append(text.strip())
        if len(texts) >= FACT_RECALL:
            break
    texts.reverse()             # 書き出すのは古い順
    return texts


def _looks_like_json_attempt(body):
    """JSON を書こうとして失敗した返却か。

    そうであれば受け皿へ落とさない。
    丸ごと人物像として保存すると、壊れた
    JSON がそのままプロフィールになって以後の会話に注入される。
    """
    return "{" in body and ('"' + KEY_PROFILE + '"' in body
                            or "'" + KEY_PROFILE + "'" in body
                            or '"' + KEY_CHANGED + '"' in body)


def parse_result(result):
    """抽出LLMの返却を控えの更新内容に直す。

    戻り値は次のいずれか:

        None                    読めなかった。何も変更しない
        {}                      変更なし（`changed` が false）
        {"profile": str, "about_player": str, "new_facts": [str, ...]}

    JSON を1個だけ書かせているが、モデルは前置きを足すことも囲みを付けることもある。
    前後の地の文は落とし、最初の `{` から最後の `}` までを読む。
    """
    if not isinstance(result, str):
        return None
    # 囲みを剥がして JSON を1つ取り出すところはローダの語彙（`llm`）。
    # 素の文章の受け皿がここに在るので、剥がした本文も手元に要る。
    body = llm.strip_fence(result)
    if not body:
        return None

    data = llm.parse_json(body)
    if data is None:
        # JSON のつもりで書かれた壊れた返却は捨てる。
        # 素の文章なら受け皿へ。
        return None if _looks_like_json_attempt(body) else _parse_plain(body)
    return normalize_update(data)


def normalize_update(data):
    """辞書1つを控えの更新内容に直す。構造化出力と JSON の共通の出口。

    どちらの経路で来たかによって受け入れる形が変わらないようにする。
    戻り値は `parse_result` と同じ（`{}` は変更なし）。
    """
    if not isinstance(data, dict):
        return None
    if not llm.truthy(data.get(KEY_CHANGED, True)):
        return {}
    update = {}
    for key in (KEY_PROFILE, KEY_ABOUT_PLAYER):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            update[key] = value.strip()
    facts = data.get(KEY_NEW_FACTS)
    if isinstance(facts, list):
        update[KEY_NEW_FACTS] = [fact.strip() for fact in facts
                                 if isinstance(fact, str) and fact.strip()]
    # 何を書くのか1つも決まっていないなら、変更なしと同じに倒す。
    if not update.get(KEY_PROFILE) and not update.get(KEY_ABOUT_PLAYER):
        return {}
    return update


def _parse_plain(body):
    """JSON を書かなかったモデルのための受け皿。本文を丸ごと人物像として扱う。

    JSON を出させる前の版と同じ判定。
    **新しい判断はここに足さない**。
    ここが太ると「どちらの経路で決まったのか」が読めなくなる。
    """
    plain = body.strip(" 　。()（）「」[]【】").lower()
    if plain in EMPTY_WORDS:
        return {}
    if (("新たに判明" in body or "新しく分かった" in body)
            and any(word in body for word in ("無い", "ない", "ありません",
                                              "存在しません", "見当たりません"))):
        return {}
    # 英語の答え（英語の世界）の同じ2つの判定。日本語の語には当たらない形にしてある
    # （印は短い答えだけで見る。長い人物像の文の中の言い回しで本文ごと捨てない）
    if plain.rstrip(".! ") in EMPTY_WORDS_EN or (
            len(plain) <= NO_NEWS_MAX_CHARS_EN and any(mark in plain for mark in NO_NEWS_MARKS_EN)):
        return {}
    return {KEY_PROFILE: body}


def apply(ctx):
    # 世界ごとの控えの置き場。
    # ここで1回だけ引くのが要点で、`ctx.state_path()` は `out/` に同じ名前が在れば移してくるので、
    # フォルダごと引き取れる（1ファイルずつ移すと、
    # まだ触っていない世界の控えが `out/` に残り、
    # `known_world_files()` の一覧が実際より少なく見える）。
    state_dir = ctx.state_path(STATE_DIRNAME)
    # 世代をまたいで1組だけ持つ（STATE_STORE_ATTR の説明を参照）。
    store = getattr(sys, STATE_STORE_ATTR, None)
    if not isinstance(store, dict):
        store = {
            "state": {
                "warned_world": False,  # 世界名で控えが引けなかったことを1度だけ残す
                "last_extract_skip": None,  # 抽出を始められない理由の連続重複を抑える
            },
            # 世界名 -> 控え（書くのはこの mod だけ）。
            # 出し入れと錠はローダの語彙（`state.WorldStore`）。
            "worlds": WorldStore(ctx, STATE_DIRNAME, order=ordered_bucket),
            # 抽出を回す背景スレッド。作るのは `extract` が出来てから。
            "worker": None,
        }
        setattr(sys, STATE_STORE_ATTR, store)
    state = store["state"]

    write = ctx.logger(LOG_BASENAME)
    owner = ctx.mod_name or "311_npc_profile_memory"
    worlds = store["worlds"].rebind(ctx, write)
    data_lock = worlds.lock

    # ボタンは出さないので `mark` は要らない。
    # `schedule` と例外の握りだけ借りる。
    screen = ui.Screen(ctx, write, tag="npc profile")

    # ------------------------------------------------------------ 世界と人物

    character_of = ui.character_of

    def name_of(app, npc_id, lang=None):
        # 文言に混ぜるので、引けないときは id ではなく「その相手」（プロンプトの言語の言い方。`NPC_FALLBACKS`）。
        return ui.character_name(app, npc_id, fallback=form_of(NPC_FALLBACKS, lang or llm.prompt_language()))

    def npc_id_of(app, character_instance):
        """相手の id。`world.characters` の鍵から引く。`.id` には頼らない。

        `world.characters` は id で引ける辞書になっている（`306_` の
        `character_of` がこの形で名前を引けている）。
        一方 `character_instance.id` が在るかは確かめられていない。
        無ければ `getattr` は黙って None を返し、**注入が理由も残さず素通りする**。
        確かな方を先に試し、属性は保険に下げる。
        """
        characters = getattr(getattr(app, "world", None), "characters", None)
        if isinstance(characters, dict):
            for key, value in characters.items():
                if value is character_instance:
                    return str(key)
        value = getattr(character_instance, "id", None)
        return str(value) if value is not None else ""

    #: 注入の結末。直前と同じ内容なら書かない（会話は1ターンに何度も回る）。
    note_inject = ctx.logger(LOG_BASENAME, dedup=True)

    def note_extract_skip(message):
        """抽出前の早期終了を1回だけ残す。正常にキューへ積めば次回も記録する。"""
        if state["last_extract_skip"] == message:
            return
        state["last_extract_skip"] = message
        write("extract skipped: " + message)

    # ------------------------------------------------------------ 控えの読み書き
    # 場所・読み・キャッシュ・書き・錠は `worlds`（`state.WorldStore`）が持つ。
    # フォルダを作るのは最初に触ったときで、`apply()` では作らない
    # （一度も会話していない人の `state/` に空のフォルダを置かないため）。
    def known_world_files():
        """診断用。ディレクトリにある世界ファイル名（拡張子なし）の一覧。"""
        return worlds.worlds()

    def load_bucket(key):
        """1世界分の控え `{npc_id: レコード}`。一度読んだら覚えておく。

        注入のフックは LLM を呼ぶたびに走るので、
        そのたびに JSON を読み直すと会話1ターンで何度もディスクを叩くことになる。
        書くのはこの mod だけなので、
        書いた内容をそのまま控えれば足りる（`306_` と同じ）。
        """
        return worlds.load(key)

    def save_bucket(key, bucket):
        """1世界分を書き出す。書けたか書けなかったかの2つしか起こさない。

        並びは `ordered_bucket`、書き方は `ctx.write_json()`
        （隣に書いてから差し替えるので、途中で落ちても控えが壊れない）。
        """
        return worlds.save(key, bucket)

    def bucket_of(app):
        """この世界の控え `{npc_id: レコード}`。

        世界の見分けは名前で行っている（`306_` と同じ制約）。
        **名前は外部のデータ改変ツールで書き換えられる**ので、
        書き換えられた世界では控えが行方不明になる。
        名前に代わる安定した id が見つかっていないので名前のままにしてあるが、
        そうなったことが分かるように1度だけ残す。
        """
        key = world_key(app)
        bucket = load_bucket(key)
        if not bucket and not state["warned_world"]:
            others = known_world_files()
            if others:
                state["warned_world"] = True
                write("no profiles for world {!r}; directory has {}".format(
                    key, others))
        return bucket

    def flatten_slots(slots):
        """旧版の分類別控えを、情報を落とさず1本のプロフィールへ移す。"""
        if not isinstance(slots, dict):
            return ""
        lines = []
        for label in LEGACY_SLOTS:
            facts = slots.get(label)
            if not isinstance(facts, list):
                continue
            values = [fact.strip() for fact in facts
                      if isinstance(fact, str) and fact.strip()]
            if values:
                lines.append("{}: {}".format(label, "／".join(values)))
        return "\n".join(lines)

    def record_for(key, npc_id, npc_name):
        """世界名と人物 id だけで引く。ワーカーからゲームオブジェクトを触らない。

        旧版の分類別 `slots` しか無い控えは、
        ここを最初に通ったときに `profile` へ移す。
        **移した後も `slots` は消さない**（この
        mod を古い版に戻しても遊べるように）。
        """
        with data_lock:
            bucket = load_bucket(key)
            record = bucket.get(str(npc_id))
            if not isinstance(record, dict):
                return {}
            profile = record.get("profile")
            if isinstance(profile, str) and profile.strip():
                return record
            profile = flatten_slots(record.get("slots"))
            if not profile:
                return record
            record["profile"] = profile
            if save_bucket(key, bucket):
                write("migrated: {!r} ({}) slots -> profile ({} chars)".format(
                    npc_name, npc_id, len(profile)))
            return record

    def _field(record, name):
        value = record.get(name) if isinstance(record, dict) else None
        return value.strip() if isinstance(value, str) and value.strip() else ""

    def record_of(app, npc_id):
        """この世界のこの人物の控え。旧 `slots` は初回に自動移行する。"""
        key = world_key(app)
        if not load_bucket(key):
            bucket_of(app)  # 世界名不一致の診断だけ残す
            return {}
        return record_for(key, npc_id, name_of(app, npc_id))

    def append_facts(record, facts):
        """判明した事実を追記専用で残す。要約統合で消えた分の控え。

        `profile` は毎回まるごと書き直されるので、
        統合の過程で落ちた事実はどこにも残らない。
        捏造を疑ったときに「いつの会話で出たのか」を辿れるようにしておく。
        上限を超えたら古い方から落とす（増え続けさせない）。

        **この控えは次の抽出に差し戻す**（`recent_facts`）。
        この mod とゲームを通じて、書き換えではなく追記で伸びる記録はここだけなので、
        落ちた事実を書き戻せる拠り所もここしかない。
        """
        if FACT_LOG_LIMIT <= 0 or not facts:
            return
        log = record.get("facts")
        if not isinstance(log, list):
            log = []
        stamp = datetime.datetime.now().isoformat(timespec="seconds")
        known = {item.get("text") for item in log if isinstance(item, dict)}
        for fact in facts:
            if fact in known:
                continue
            known.add(fact)
            log.append({"at": stamp, "text": fact})
        record["facts"] = log[-FACT_LOG_LIMIT:]

    def update_record(key, npc_id, npc_name, update, day=None):
        """抽出の結果を控えへ書く。空・変更なしなら既存を維持する。

        日も一緒に書く。
        控えを起こすのはここだけなので、`stamp_day` が作れない初回の日はここで入る。
        """
        if not update:
            return
        profile = update.get(KEY_PROFILE, "")
        about = update.get(KEY_ABOUT_PLAYER, "") if RECORD_PLAYER_MEMORY else ""
        if not profile and not about:
            return
        with data_lock:
            bucket = load_bucket(key)
            record = bucket.get(str(npc_id))
            if not isinstance(record, dict):
                record = {}
                bucket[str(npc_id)] = record
            old_profile = _field(record, "profile")
            old_about = _field(record, "about_player")
            # 空の欄は「書かない」なので、比べるのは書く欄だけ。
            # 空の about を既存と比べると、RECORD_PLAYER_MEMORY が切・抽出が about を返さない回に毎回書き直す。
            if (not profile or profile == old_profile) and (not about or about == old_about) \
                    and not update.get(KEY_NEW_FACTS):
                return
            record["name"] = npc_name
            record["updated"] = datetime.datetime.now().isoformat(timespec="seconds")
            if day is not None:
                record[DAY_KEY] = day
            if profile:
                record["profile"] = profile
            if about:
                record["about_player"] = about
            append_facts(record, update.get(KEY_NEW_FACTS) or ())
            if save_bucket(key, bucket):
                write("updated: {!r} ({}) profile {} -> {} chars, "
                      "about_player {} -> {} chars, +{} facts".format(
                          npc_name, npc_id, len(old_profile),
                          len(_field(record, "profile")), len(old_about),
                          len(_field(record, "about_player")),
                          len(update.get(KEY_NEW_FACTS) or ())))

    def player_name_of(app, lang=None):
        # 読み方はローダの `ui.player_name`。代わりの語は頼みの文に入るので、この MOD の語を渡す。
        return ui.player_name(app, form_of(PLAYER_FALLBACKS, lang or llm.prompt_language()), limit=40)

    def game_day(app):
        """いまのゲーム内日数。読めなければ `None`（そのときは何も言わない）。

        読むところはローダの語彙（`ui.game_day`）。
        ここに残すのは「言うかどうか」の設定だけ。
        """
        return ui.game_day(app) if TELL_ELAPSED_DAYS else None

    def stamp_day(key, npc_id, day):
        """最後に話したゲーム内日を控える。同じ日なら書かない。

        起点は「会話したこと」であって「記録が変わったこと」ではないので、
        人物像が1文字も変わらなかったターンでも控える（そうしないと「変更なし」が続いた分だけ経過日数が伸び続ける）。
        日が変わるのは宿泊や移動のときだけなので、書き込みは会話1回につき多くて1度。

        控えがまだ無い相手には作らない。
        何も分かっていない相手の控えをここで起こすと、
        LLM が居ない・抽出が落ちたときに「日付だけの控え」が残る。
        この mod の安全側の倒し方は「変更しない」なので、
        初回の記録は抽出が実って
        `update_record` が書くときだけにする（あちらも日を書く）。
        """
        if day is None:
            return
        with data_lock:
            bucket = load_bucket(key)
            record = bucket.get(str(npc_id))
            if not isinstance(record, dict) or record.get(DAY_KEY) == day:
                return
            record[DAY_KEY] = day
            save_bucket(key, bucket)

    def memory_block(record, player_name, today=None, lang="ja"):
        """控えを、プロフィール欄に足す本文にする。空なら空文字。

        人物像とプレイヤーへの認識を見出しで分ける。
        1つに繋げると、会話の LLM が「この人物の設定」と「相手についての記憶」を混同して、プレイヤーの経歴を
        NPC 自身の経歴として話し始める。
        見出しと但し書きは会話のプロンプトの言語 `lang` の形（省けば日本語。`PROFILE_HEADINGS` ほか）。
        """
        blocks = []
        profile = _field(record, "profile")
        if profile:
            blocks.append(form_of(PROFILE_HEADINGS, lang) + "\n" + profile)
        about = _field(record, "about_player") if RECORD_PLAYER_MEMORY else ""
        if about:
            blocks.append(form_of(ABOUT_PLAYER_HEADINGS, lang).format(player=player_name)
                          + "\n" + about)
        # 経過日数はいちばん後ろに置く。
        # 人物像より後に読ませたいのは、
        # これが人物の設定ではなく「いつの話か」の但し書きだから。
        note = elapsed_note(elapsed_days(record, today), player_name, lang)
        if note:
            blocks.append(note)
        return "\n\n".join(blocks)

    def profile_notes(info):
        """会話5関数の相手の `profile` に足す控え。

        ローダの `modnpc` の notes から呼ばれる（複製と差し替えは関所が1回だけ行う。TECH.md §5.7）。
        素通りするときも黙っては降りない。
        素通りした理由がログに残らないと、注入が効いていないことに気付けない。
        """
        label = info.get("site")
        app = info.get("app") or ui.find_app()
        if app is None:
            note_inject("{}: no running app".format(label))
            return None
        npc_id = str(info.get("npc_id") or "") or npc_id_of(app, info.get("character"))
        if not npc_id:
            note_inject("{}: cannot name the character ({})".format(
                label, type(info.get("character")).__name__))
            return None
        # 言語はローダが渡すリクエストの言語（送り口のモジュールの言語）。前の版のローダには無いので今のプロンプトの言語
        lang = info.get("lang") or llm.prompt_language()
        addition = memory_block(record_of(app, npc_id), player_name_of(app, lang),
                                game_day(app), lang)
        if not addition:
            note_inject("{}: nothing recorded for {!r} ({})".format(
                label, name_of(app, npc_id), npc_id))
            return None
        note_inject("{}: {!r} ({}) +{} chars into profile".format(
            label, name_of(app, npc_id), npc_id, len(addition)))
        return addition

    # ------------------------------------------------------------ LLM 呼び出し
    def ask(manager_name, messages):
        """`send_request_with_no_structure` を1回。`str` が返る（GAME.md §2.12）。

        送信モジュールを名指ししない。
        プロバイダのモジュールは使う1つだけが import される（GAME.md §2.12）。
        `llm.ask` が `llm_manager` の別名から引く（TECH.md §5.3）。

        `timeout` も必ず渡す。
        抽出は1本のワーカーで直列に回しているので、
        1回返らないと以後の抽出が全部止まる（下の `ask_structured` と同じ）。
        """
        # 出力上限は INJECT_CHARS に比例。
        # 日本語は1字≒1〜2tok なので ×3。
        return llm.ask(ctx, manager_name, messages, timeout=EXTRACT_TIMEOUT,
                       max_tokens=INJECT_CHARS * 3, label="npc profile",
                       write=write)

    # -- 構造化出力（使えるときだけ）---------------------------------------
    # grammar が JSON の形をトークン単位で強制するので、
    # 頼み文だけで JSON を書かせるより確実。
    # 使えなければ黙って上の `ask` に降りる。
    # 呼び方（プロバイダを名指ししない・`timeout` を必ず渡す・返却を辞書に均す）はローダに集約してある（`llm.ask`。
    # `313_` / `902_` と共有。TECH.md §5.3）。
    def ask_structured(manager_name, messages):
        """構造化出力で1回。使えない・読めないなら `None`（呼び側が降りる）。

        返却の型に **`Literal` は使わない**（空の `Literal[]` は
        pydantic が拒否してゲームごと落ちる。
        `203_probe_create_model` が押さえた実際の落ち方）。
        `changed` も `bool` ではなく `str` にして、
        真偽の読み取りは `llm.truthy` で持つ。
        """
        import typing

        structure = llm.create_structure(
            ctx, "NpcProfileUpdate",
            {KEY_CHANGED: (str, ...),
             KEY_PROFILE: (str, ...),
             KEY_ABOUT_PLAYER: (str, ...),
             KEY_NEW_FACTS: (typing.List[str], ...)},
            label="npc profile")
        if structure is None:
            return None
        return llm.ask(ctx, manager_name, messages, timeout=EXTRACT_TIMEOUT,
                       structure=structure, max_tokens=INJECT_CHARS * 3,
                       label="npc profile", write=write)

    # ------------------------------------------------------------ 抽出の材料
    def transcribe(app, npc_id):
        """いまの会話の書き起こし。ゲーム自身の整形関数を使う（`306_` と同じ）。"""
        history = getattr(app, "current_conversation_history", None)
        if not isinstance(history, list) or not history:
            return ""
        recent = history[-CONVERSATION_TURNS:]
        player = getattr(app, "player", None)
        npc = character_of(app, npc_id)
        context_manager = sys.modules.get("scripts.llm.context_manager")
        to_text = (getattr(context_manager, "conversation_history_to_text", None)
                   if context_manager else None)
        if to_text is not None and npc is not None:
            try:
                text = to_text(recent, player, npc)
                if isinstance(text, str) and text.strip():
                    return text.strip()
            except Exception as exc:
                write("conversation_history_to_text failed: {}: {}".format(
                    type(exc).__name__, exc))
        lines = []
        for turn in recent:
            if not isinstance(turn, dict):
                continue
            lines.append("{}: {}".format(turn.get("role", "?"),
                                         frames.short(turn.get("content"), None)))
        return "\n".join(lines)

    def finished_quests(app):
        """主人公が片付けた依頼の題。新しいものから `FINISHED_QUESTS_TOLD` 件。読めなければ空。"""
        if FINISHED_QUESTS_TOLD <= 0:
            return []
        try:
            hidden = board.kept_off(app)
            others = {row["quest"] for row in quest_claims.claims(app, quest_claims.DONE)}
            done = []
            for quest_id in ui.quest_ids(app):
                quest = ui.quest_of(app, quest_id)
                status = ui.quest_status(quest) if quest is not None else None
                if status == ui.QUEST_COMPLETED \
                        and str(quest_id) not in hidden and str(quest_id) not in others:
                    # 題は抽出のプロンプトの材料なので切らない（英語の題が 60 字で欠けていた）。
                    done.append((quest_id, frames.short(ui.quest_value(quest, "quest_title", "依頼"), None)))
            done.sort(key=lambda pair: ui.id_sort_key(pair[0]))
            return [title for _qid, title in done[-FINISHED_QUESTS_TOLD:]]
        except Exception:
            ctx.log_exc("npc profile: cannot read the finished quests")
            return []

    def snapshot_of(app, npc_id):
        """ワーカーへ渡す不変データ。ゲームオブジェクトは持ち出さない。"""
        npc = character_of(app, npc_id)
        if npc is None:
            note_extract_skip("NPC {!r} is not in world.characters".format(npc_id))
            return None
        history = getattr(app, "current_conversation_history", None)
        if not isinstance(history, list):
            note_extract_skip("current_conversation_history is {}".format(
                type(history).__name__))
            return None
        if not history:
            note_extract_skip("current_conversation_history is empty")
            return None
        transcript = transcribe(app, npc_id)
        if not transcript:
            note_extract_skip("conversation transcript is empty for {!r}".format(
                npc_id))
            return None
        return {
            "world": world_key(app),
            "finished_quests": finished_quests(app),
            "npc_id": str(npc_id),
            "npc_name": name_of(app, npc_id),
            "player_name": player_name_of(app),
            # ゲームの欄は切らない（VERIFICATION.md §3.95）。書き起こしの長さは `CONVERSATION_TURNS` で決まる。
            "game_profile": frames.short(getattr(npc, "profile", ""), None),
            "personality": frames.short(getattr(npc, "personality", ""), None),
            "job": frames.short(getattr(npc, "job", ""), None),
            "transcript": transcript,
            # ゲーム内の日付もここで採る。
            # ワーカーは `app` を触らないので、
            # 日を跨ぐ処理に必要な値は全部この写しに乗せておく。
            "day": game_day(app),
            # プロンプトの言語もここで採る（記録を書かせる言語と字数の上限。`build_messages`）。
            "lang": llm.prompt_language(),
        }

    def build_messages(snapshot, record):
        """抽出の頼み文。**返すのは JSON オブジェクト1つだけ**と指示する。

        構造化出力が使える版では grammar が形を強制するが、
        頼み文の側でも同じ形を書いておく。
        ゲーム自身がスキーマをプロンプト本文にも埋めるのと同じ考えで、
        降りた先（`send_request_with_no_structure`）でも同じ読み取り（`parse_result`）で済む。

        出来事の経過は書かせない。
        会話のあらすじはゲーム自身が `current_log` に覚えて次の会話にも載せるので、
        こちらまで語り直すと同じ事実が1つのプロンプトに3回並ぶ（GAME.md §2.25）。
        この mod が書くのは、会話から分かったこと（続く性格・関係・約束）だけ。

        判明済みの事実は差し戻す。
        人物像は毎回まるごと書き直されるので、
        見せなければ落ちた事実は戻らない（`recent_facts`）。
        差し戻す先は抽出の頼み文だけで、**会話のプロンプトは1文字も増えない**。
        """
        npc_name = snapshot["npc_name"]
        player_name = snapshot["player_name"]
        # 日本語でない世界では、記録は会話のプロンプトに入るのでその言語で書かせ、上限の字数もその言語の長さにする。
        # 写しに言語が無ければ（古い形の写し）日本語の世界と同じ。
        lang = snapshot.get("lang") or llm.BASE_PROMPT_LANGUAGE
        limit_chars = inject_chars(lang)
        about_chars = max(1, limit_chars // ABOUT_PLAYER_RATIO)
        fields = [
            '"{}": 記録に加えるものが有れば "true"、何も無ければ "false"'.format(
                KEY_CHANGED),
            '"{}": 更新後の{}自身の人物像の全文（{}文字以内）'.format(
                KEY_PROFILE, npc_name, limit_chars),
        ]
        if RECORD_PLAYER_MEMORY:
            fields.append(
                '"{}": 更新後の、{}から見た{}についての記録の全文（{}文字以内）'
                .format(KEY_ABOUT_PLAYER, npc_name, player_name, about_chars))
        fields.append('"{}": この会話で新しく判明した事実だけの配列。'
                      '{}に有るものは入れない。依頼の報告の仕方、報酬の受け取り方、依頼の後の手続きの話は入れない。'
                      '無ければ []'.format(
                          KEY_NEW_FACTS, FACTS_HEADING))
        instruction = (
            "あなたは人物の記録係だ。現在の記録と新しい会話を統合し、"
            "更新後の記録を **JSON オブジェクト1つ** で出力せよ。\n\n"
            "【出力する項目】\n- {fields}\n\n"
            "【決まり】\n"
            "- JSON の前後に説明・見出し・コードフェンスを書いてはならない\n"
            "- 会話に出ていない事を推測で補ってはならない\n"
            "- 出来事の経過や会話のあらすじ（誰が何を言った・どうしたの時系列）を"
            "書いてはならない。会話そのものの記録はゲームが別に残している。"
            "書くのは会話から分かった、この先も変わらずに残ることだけ\n"
            "- 依頼の報告の仕方、報酬の受け取り方、依頼の後の手続きについてこの人物がその場で"
            "求めたことや案内したことは、変わらない決まりや事実として書かない\n"
            "- 記録に加えるものが何も無ければ {changed} を \"false\" にし、"
            "他の項目には現在の記録をそのまま写す\n"
            "- 固定の分類は使わず、継続的な性格、価値観、嗜好、経歴、関係、"
            "目標、秘密、約束を自然な人物像として簡潔に統合する\n"
            "- {about} には、呼び方、抱いている感情、交わした約束、貸し借り、"
            "頼まれた用件だけを書く。何をどう話したかの経過は書かない\n"
            "- {facts}は確定済みの記録である。要約の過程でこれらが人物像から"
            "抜け落ちていたら書き戻すこと。固有名・数値・金額・約束・条件は"
            "言い換えず、そのままの形で残す\n"
            "- 重複はまとめ、既存の記録と新しい会話が矛盾するときは新しい会話を優先する\n"
            "- 書き足すのではなく要約して統合し、各項目を指定の文字数以内に収める"
        ).format(fields="\n- ".join(fields), changed=KEY_CHANGED,
                 about=KEY_ABOUT_PLAYER, facts=FACTS_HEADING)
        if llm.language_rule(lang):
            instruction += "\n" + RECORD_LANGUAGE_RULE.format(language=llm.language_name(lang))
        blocks = [
            "【{}の素性（ゲームの記録）】\n- プロフィール: {}\n- 人格: {}\n- 役割: {}"
            .format(npc_name, snapshot["game_profile"], snapshot["personality"],
                    snapshot["job"]),
            "【現在の人物像】\n{}".format(
                _field(record, "profile") or "（まだ記録が無い）"),
        ]
        if RECORD_PLAYER_MEMORY:
            blocks.append("【現在の、{}から見た{}についての記録】\n{}".format(
                npc_name, player_name,
                _field(record, "about_player") or "（まだ記録が無い）"))
        # 判明済みの事実を差し戻す（`recent_facts` の説明）。
        # 人物像は毎回書き直されるので、ここで見せないと落ちた事実は二度と戻らない。
        recalled = recent_facts(record)
        if recalled:
            blocks.append("{}\n{}".format(
                FACTS_HEADING, "\n".join("- " + fact for fact in recalled)))
        # 前の会話からの経過日数。
        # これが無いと、日を跨いだ会話でも
        # `about_player` が「今しがた約束した」の口調で書かれる。
        # 生の日数は控えに書き写されて会話へ漏れるので、会話と同じ言い方に丸める。
        gap = elapsed_days(record, snapshot.get("day"))
        if gap:
            blocks.append("【前回の会話からの経過】\n前回の会話は{}。".format(
                elapsed_span(gap)))
        finished = snapshot.get("finished_quests")
        if finished:
            blocks.append("{}\n{}\n{}".format(
                FINISHED_QUESTS_HEADING, "\n".join("- " + title for title in finished),
                FINISHED_QUESTS_BODY.format(player=player_name)))
        blocks.append("【新しい会話】\n{}".format(snapshot["transcript"]))
        return llm.add_language_rule([
            {"role": "user", "content": instruction + "\n\n" + "\n\n".join(blocks)},
            {"role": "user", "content": "<行動: 記録を更新する。依頼の報告の仕方、報酬の受け取り方、"
                                        "依頼の後の手続きの話は、人物像にも事実にも入れない>"},
        ], lang)

    def extract(snapshot):
        record = record_for(snapshot["world"], snapshot["npc_id"],
                            snapshot["npc_name"])
        messages = build_messages(snapshot, record)
        # 頼み文を組んだ後に日を控える。
        # 先に控えると経過が 0 日になり、
        # 「日が飛んだこと」を抽出LLMに伝えられなくなる。
        stamp_day(snapshot["world"], snapshot["npc_id"], snapshot.get("day"))
        # 構造化出力を先に試し、使えない版では頼み文だけの JSON に降りる。
        update = normalize_update(ask_structured(MANAGER_EXTRACT, messages))
        if update is None:
            update = parse_result(ask(MANAGER_EXTRACT, messages))
        if not update:
            write("extract: nothing to change for {!r} ({})".format(
                snapshot["npc_name"], snapshot["npc_id"]))
            return
        update_record(snapshot["world"], snapshot["npc_id"],
                      snapshot["npc_name"], update, snapshot.get("day"))

    def note_finished(snapshot):
        write("extract: finished {!r} ({})".format(
            snapshot["npc_name"], snapshot["npc_id"]))

    def note_dropped(snapshot):
        # ワーカーが（返らない推論などで）止まっている間に会話を続けても際限なく溜めない。
        # 溢れたぶんは古い方から捨てる（捨てる判断は `jobs.Worker`）。
        write("extract: dropped the oldest job for {!r} ({}) "
              "- {} already waiting".format(
                  snapshot["npc_name"], snapshot["npc_id"], MAX_PENDING))

    # 抽出は背景で1件ずつ（LLM を待つのでゲームのスレッドでは回せない）。
    # 待ち行列・直列のスレッド・溢れたら古い方から捨てる・仕事が無ければ畳む、は
    # ローダの語彙（`jobs.Worker`）。ここに残すのは何をログに出すかだけ。
    # 注入し直したときは、ログを出す2つの関数も今の世代へ付け替える。
    worker = store["worker"] = jobs.rebind(
        store["worker"]
        or jobs.Worker(ctx, extract, name="npc_profile", label="npc profile",
                       max_pending=MAX_PENDING,
                       on_drop=note_dropped, on_done=note_finished),
        ctx, extract, write, on_drop=note_dropped, on_done=note_finished)

    def enqueue_extract(app, npc_id):
        snapshot = snapshot_of(app, npc_id)
        if snapshot is None:
            return
        if worker.enqueue(snapshot):
            state["last_extract_skip"] = None
            write("extract queued: {!r} ({}) {} transcript chars".format(
                snapshot["npc_name"], snapshot["npc_id"],
                len(snapshot["transcript"])))

    def schedule_extract(app):
        """返答が描画された次のフレームで抽出をキューへ渡す。

        Clock が行うのは会話データのコピーと enqueue だけ。
        LLM 待ちは専用ワーカーなので、メインスレッドも会話画面も止めない。
        """
        if app is None:
            app = ui.find_app()
        if app is None:
            note_extract_skip("no running app")
            return
        npc_id = getattr(app, "in_conversation", None)
        if not isinstance(npc_id, str) or not npc_id:
            note_extract_skip("in_conversation is {!r}".format(npc_id))
            return
        if not screen.schedule(lambda: enqueue_extract(app, npc_id)):
            note_extract_skip("could not schedule next-frame snapshot")

    # ============================================================ フック
    def turn_done(call):
        """1ターンが終わったところ（依頼中の会話も同じ扱い。相手は同じ NPC）。ターンの結果には手を触れない。

        相手は返答が描かれた後の `in_conversation` を `schedule_extract` が読む（`call.partner` は orig の前の値）。
        """
        try:
            schedule_extract(call.app)
        except Exception:
            ctx.log_exc("npc profile: cannot schedule extraction")

    # 会話の1手の後はローダの窓口 `talks` が1枚だけ包む（TECH.md §3.3.21）。
    talks.on(owner, ctx, (talks.TURN, talks.TURN_IN_QUEST), after=turn_done, write=write)

    # 会話5関数へ足す文は、ローダの `modnpc` の notes に預ける（自分で包まない）。
    # 足す順は前に自分で包んでいたときの重なりと同じ（`NOTES_PRIORITY`）。
    modnpc.install(ctx, write=write)
    modnpc.register(owner, modnpc.ANY, notes=profile_notes, priority=NOTES_PRIORITY, write=write)

    ctx.log("npc profile memory: state={}/".format(state_dir))
