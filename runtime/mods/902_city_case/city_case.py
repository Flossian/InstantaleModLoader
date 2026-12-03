# -*- coding: utf-8 -*-
"""街を回って調べる事件: 容疑者の供述を、街で取った裏で崩す。

ギルドで噂を聞くと事件が1件始まり、容疑者が数人、街に現れる。
容疑者は3つのこと（その晩の居場所・被害に遭った者との関わり・手口の品）を語り、そのいくつかは嘘。
施設の主から聞いた話を供述に突きつけ、食い違っていれば供述が崩れる。
3本崩れた者は自白し、2本崩した時点でギルドに告発もできる（2本崩れる無実の者が1人居るので、外れうる）。

##### 役割の分け方

| | |
|---|---|
| `plot` | 誰がどの供述で嘘をつき、どの話がそれを崩すか（番号だけの筋） |
| `lines` | 筋に載せる定型文と、AI に書かせるときの指定・検査 |
| `writer` | AI へのリクエスト（あらましと人となり・容疑者1人ずつ・施設の主の話に分ける） |
| `case` | 事件の控え（聞いた供述・手に入れた話・崩した供述・告発） |
| `record` | 事件簿とギルドの信用 |
| `view` / `window` | 手帳・問い詰め・事件簿の画面 |
| ここ | ゲームとの出入り（選択肢・会話への差し込み・人物の生成と片付け・保存） |

##### 設計の柱

1. 判定は AI に任せない。食い違うかどうかは事件を組んだ時点で決まっていて、突きつけたときに表を引くだけ。
2. 真相は最初に決めきり、`state/city_case/<世界>×<主人公>.json` に持つ。
3. AI に渡すのは言い回しの指定だけで、誰が嘘をついているかは渡さない（`lines.orders_for`）。
4. セーブを汚さない。容疑者は事件のために作り、決着で消す。施設の `config` にも書かない。

容疑者は事件のために生成する。既存の NPC を犯人に仕立てると、愛着のある相手が犯人にされうる。
作れなければ事件を始めない。遊び方と検証の記録は DOC.md。
"""

import datetime
import importlib
import json
import os
import random
import threading
import time

from instantale_modloader import choices, frames, hudicons, panels, talks, ui
from instantale_modloader import state as loader_state

from . import case as case_mod
from . import ledger
from . import lines
from . import patterns
from . import plot as plot_mod
from . import record as record_mod
from . import view as view_mod
from . import window
from . import world as game
from . import writer

# この MOD 専用の乱数器（グローバルの `random` を引くとゲーム自身の乱数列がずれる。TECH.md §6.1）。
_RNG = random.Random()

LOG_BASENAME = "city_case.log"

#: 控えの置き場（`state/` 直下）。中身は周回（世界×主人公）ごとに3ファイル。
#: 進行中の事件が `<世界>×<主人公>.json`、作った NPC の台帳が `.cast.json`、事件簿が `.record.json`。
STATE_DIRNAME = "city_case"
#: この MOD が作った NPC の台帳。NPC 自身に印を持たせられない（項目を足すと並びが壊れる。GAME.md §2.23）
#: ので、掃除の手がかりはここにしか無い。消すと片付けられなくなる。
CAST_SUFFIX = ".cast.json"
RECORD_SUFFIX = ".record.json"

#: 控えと画面を載せておくプロセス側の棚（`apply()` をまたいで持つ。TECH.md §3.5）。
STORE_ATTR = "_instantale_city_case_stores"

#: 自前のボタンに付ける印（ローダの窓口 `choices` の `Choice(marks=...)`）。押下の振り分けには使わない。
#: 他の MOD と別のキーにすること。
MARK = "mod_city_case_action"

#: 画面左下の MOD の一覧に出す行（ローダの `hudicons`）。
ICON_KEY = "city_case"
#: HUD の一覧の行の絵（普段・乗せた時・押した時）。`tools/draw_hud_icons.py` が書き出す。
ICON_FILES = ("icon_notebook.png", "icon_notebook_hover.png", "icon_notebook_click.png")
ICON_ORDER = 30

# ---------------------------------------------------------------- 設定（mod.json）

#: 事件を受けられる施設。告発もここで行う。
START_FACILITY_TYPE = "guild"
#: 解決したときの報酬（ギルドの信用の段で増え、期限を過ぎた回数で減る）。
REWARD_GOLD = 500
#: 犯人を退場させるか。切ると真相が分かるだけで、犯人は町に残る。
ARREST_CULPRIT = True
#: 容疑者の人数（犯人を含む）。3人から。
SUSPECT_COUNT = 4
#: 犯人がもう一度動くまでの日数。0 なら期限を置かない。
DEADLINE_DAYS = 10
#: 事件の文を LLM に書かせるか。切ると `patterns/cast.json` の顔ぶれと定型文になる。
#: 筋は入れても切っても同じ（コードが決めている）。
USE_LLM = True
#: LLM の返事を待つ秒数（1リクエストごと）。超えたら、その1本は定型文のまま。
LLM_TIMEOUT = 120
#: 聞き込み中に走る会話の経路を計測するか（届かないときの切り分け用）。
WATCH_CONVERSATION = False

# ---------------------------------------------------------------- 事件の型
#: 容疑者が「その晩に居た」と挙げる施設の種類。並び順は優先順位で、町に在って主の居るものを上から使う。
VENUE_POOL = ("inn", "underworld_office", "guild", "administrative_office",
              "medical_facility", "blacksmith", "general_store", "specialty_shop")
#: 手口の品の出どころになる店の種類。
SHOP_POOL = ("general_store", "specialty_shop", "blacksmith", "medical_facility")
#: 挙げる施設の数の上限。多いと回る先が増えるだけになる。
VENUE_LIMIT = 3
#: 筋を組み直す回数。試算では 3〜4人・施設1〜3 のどの組でも足りる（DOC.md）。
PLOT_ATTEMPTS = 300
#: 待機表示を強制的に解くまでの上乗せ（秒）。押せない画面のまま放置しないための最後の網。
BUSY_GRACE = 15
#: 聞き込みの印が古くなったら使わない。
ASK_TTL = 300.0

# ---------------------------------------------------------------- 画面に出す文言
START_LABEL = "気になる噂を聞く"
ACCUSE_LABEL = "犯人を告発する"
NOTEBOOK_LABEL = "捜査手帳を開く"
LEAVE_LABEL = "やめる（もう少し考える）"
GIVE_UP_LABEL = "諦める（調べを打ち切る）"
#: 決まった接頭辞を付ける（名前は事件ごとに変わるので、窓口の掃除が前方一致で拾えるように）。
ACCUSE_ONE_PREFIX = "告発する ― "
ACCUSE_ONE_LABEL = ACCUSE_ONE_PREFIX + "{name}（崩した供述 {count}）"
CONFRONT_PREFIX = "問い詰める ― "
CONFRONT_LABEL = CONFRONT_PREFIX + "{name}"
#: 前の版が出していたボタンの文言（セーブに焼かれた残骸の掃除に使う）。
OLD_LABELS = ("調べの進み具合を確かめる", "根拠 ― ", "この根拠で告発する", "告発する相手を選び直す")
OUR_LABELS = (START_LABEL, ACCUSE_LABEL, NOTEBOOK_LABEL, ACCUSE_ONE_PREFIX, CONFRONT_PREFIX,
              LEAVE_LABEL, GIVE_UP_LABEL) + OLD_LABELS
FAREWELL = "（その場を離れた）"


def quoted(text):
    """かぎ括弧に入れる台詞。終わりの句点を落とす（ゲームは句点で行を分けるので、閉じる括弧だけが次の行に落ちる）。"""
    return str(text or "").rstrip().rstrip("。")

START_TEXT = "掲示板の隅に、まだ依頼になっていない噂が貼られている。"
OPENED_TEXT = "「この町で盗みが続いている。誰がやっているのか、調べてほしい」"
ROSTER_HEAD_TEXT = "名の挙がっているのはこの者たちだ。"
ROSTER_LINE_TEXT = "  ・{name}（{tell}）"
ROSTER_LINE_AT_TEXT = "  ・{name}（{tell}）― {place}に居る"
NOTED_TEXT = "（捜査手帳に書き留めた）"
HEARD_TEXT = "【供述】{name}"
HEARD_LINE_TEXT = "  ・{label}: 「{text}」"
GAINED_TEXT = "【聞いた話】{source}: {text}"
ACCUSE_TEXT = "誰の仕業だったのかを告げる。"
#: 誰を名指ししたかには触れない（本数は手帳に出ているので、この文は何も教えない）。
THIN_TEXT = "「それだけでは、その者だと決められん」――話は取り合ってもらえなかった。"
PRESENT_TEXT = "{name}に「{source}」の話を突きつけた。"
BROKEN_TEXT = "{name}の供述が崩れた。「{retort}」"
MISS_TEXT = "{name}は動じない。「{retort}」"
SILENCED_TEXT = "{name}は警戒して口を閉ざした。"
CONFESSED_TEXT = "{name}「{line}」"
RIGHT_TEXT = "{name}は言い逃れをやめた。町の者に引き渡される。"
WRONG_TEXT = "{name}は連れて行かれた。だが、その後も町の者の顔は晴れない。"
REWARD_TEXT = "報酬として{gold}ゴールドを受け取った。"
RANK_UP_TEXT = "ギルドの信用が上がった（{rank}）。"
RANK_DOWN_TEXT = "ギルドの信用が下がった（{rank}）。"
NO_CASE_TEXT = "（いまは調べていることは無い）"
STRIKE_TEXT = "町で{crime}がまた起きた。下手人はまだ捕まっていない。"
#: 決着したあと、容疑者が町を去る文。黙って消すと「居たはずの人が消えた」という不具合に見える。
DEPARTED_TEXT = "騒ぎが収まると、事件で名の挙がった者たちは町を離れていった。"
ABANDON_TEXT = "「すまない、この件からは手を引く」――調べはそこで途切れた。"
WRITING_TEXT = "（噂の出どころを当たっている……）"
WRITING_SLOW_TEXT = "（今日は誰も口を割らなかった。出直すことにする）"
#: 断る理由ごとに文を分ける（同じ文が別々の理由で出ると切り分けられない）。
NO_PLACE_TEXT = "「この町には、聞いて回れる場所が無い」"
NO_CAST_TEXT = "（噂は立ち消えになった ― out/city_case.log を見ること）"

#: ここが真の間は選択肢を足さない（表はローダが持つ）。
BUSY_FLAGS = ui.BUSY_FLAGS
#: 施設の選択肢だと見なす目印（spec のクラス名）。
FACILITY_MARK = "MovePhaseManager"

# ---------------------------------------------------------------- 会話に差し込む文
#: 容疑者が語る供述。会話の中で必ず言わせる（控えに入る条件が「何か尋ねた」なので、その1回で言わせる）。
#: 文は控えのものをそのまま渡す。嘘かどうかは渡さない。
SUSPECT_TEXT = ("【この人物の立場】この者は町で起きた{crime}の件で名が挙がっている。"
                "身に覚えは無いと言い、この会話の中で**自分から**次の3つを語る。\n{said}\n"
                "**この3つの内容は変えないこと。**ここに書かれていない人物を名指しで疑うことはしない。")
SUSPECT_SAID_TEXT = "・{label}: 「{text}」"
SILENT_TEXT = ("【この人物の様子】この者は町で起きた{crime}の件で問い詰められて警戒しており、"
               "その件については何も話さない。")
#: 第一声では中身を言わせない（会話に入って即抜けるだけで話が手に入るのを止める）。
TEASE_TEXT = ("【この人物の様子】この人物は町で起きた{crime}のあった頃のことを"
              "覚えているが、**尋ねられるまでは自分から詳しく話さない**。"
              "尋ねられていない段階では、何か言いたげな素振りを見せるにとどめること。")
SUSPECT_TEASE_TEXT = ("【この人物の様子】この者は町で起きた{crime}の件で名が挙がっていて、"
                      "言い分を持っているが、**尋ねられるまでは自分から詳しく話さない**。"
                      "尋ねられていない段階では、何か言いたげな素振りを見せるにとどめること。")
KNOWS_TEXT = ("【この人物が必ず話すこと】この人物は、この会話の中で"
              "**自分から**次のことを話す: {fact}。"
              "自分が見た・聞いたこととして具体的に語ること。**この内容は変えないこと。**"
              "誰の仕業かは知らないので、名指しはしない。")

#: 計測する会話まわりの LLM 入口（リコンの署名より）。知識を差し込む2つは別に扱う。
CONVERSATION_ENTRIES = (
    "conversation_resolver",
    "conversation_facilitator_in_quest",
    "conversation_join_message",
    "conversation_become_family_response",
    "master_ai_facilitator_from_conversation",
    "conversation_summarizer_in_conversation",
)

ACCUSE_PREFIX = "accuse_"
CONFRONT_MARK_PREFIX = "confront_"


def has_clock():
    """Kivy の `Clock` が使えるか。オフライン検証では使えない。"""
    try:
        importlib.import_module("kivy.clock")
        return True
    except Exception:
        return False


money = ui.money          # 金額の表示（`309_` と共有）
coins = ui.rewrite_coins  # 通貨の表記を今の表記へ（`130_`。`309_` と共有）


def _stores():
    """事件の控え・台帳・事件簿と、開いている画面。`apply()` の外に置く（`WorldStore` の docstring）。

    `apply()` は1プロセスで何度も呼ばれる（TECH.md §3.6）。
    中で作ると注入し直すたびにキャッシュと錠が別物になる。
    """
    return loader_state.process_store(STORE_ATTR, {"cases": None, "casts": None, "records": None,
                                                   "view": None})


def apply(ctx):
    log_path = ctx.out_path(LOG_BASENAME)
    # いま控える。`ctx.mod_dir` は `apply()` の外では `None` になる
    mod_dir = getattr(ctx, "mod_dir", None)

    write = ctx.logger(LOG_BASENAME, stamp=False)

    shelf = _stores()
    shelf.setdefault("records", None)
    shelf.setdefault("view", None)
    if shelf["cases"] is None:
        shelf["cases"] = loader_state.WorldStore(
            ctx, STATE_DIRNAME, default=case_mod.empty, write=write)
        shelf["casts"] = loader_state.WorldStore(
            ctx, STATE_DIRNAME, suffix=CAST_SUFFIX, default=list, write=write)
    if shelf["records"] is None:
        shelf["records"] = loader_state.WorldStore(
            ctx, STATE_DIRNAME, suffix=RECORD_SUFFIX, default=record_mod.empty, write=write)
    cases = shelf["cases"].rebind(ctx, write)
    casts = shelf["casts"].rebind(ctx, write)
    records = shelf["records"].rebind(ctx, write)

    screen = ui.Screen(ctx, write, tag="city case", mark=MARK)
    # MOD のボタンではゲームは保存しない。事件の控え・台帳とセーブ（NPC・報酬）を揃えるため、自分で保存を呼ぶ
    save_soon = ui.saver(ctx, write, "city case")
    view_toggle = panels.Toggle(shelf, "view", log_exc=lambda text: ctx.log_exc("city case: " + text))
    # `accusing` は告発の画面に居るか、`writing` は最初のリクエストを待っているか、
    # `bg` は残りの文を裏で書かせているか。どれも画面と進行の状態で、控え（`state/`）には持たない。
    state = {"accusing": False, "asking": None, "app": None, "swept": None,
             "deadline": None, "patterns": None, "declined": None, "ignored": None,
             "incident": None, "writing": False, "bg": False}

    def stamp():
        return datetime.datetime.now().isoformat(timespec="milliseconds")

    # ------------------------------------------------------------ 控え
    def key_of(app):
        """いまの周回の鍵（世界×主人公）。世界名だけの控えが残っていれば先に移す。

        事件を台帳・事件簿より先に引く。
        ローダの `other_playthroughs` は `<世界>×<主人公>.cast.json` の語幹を
        `<主人公>.cast` という別の主人公の周回と読むので、
        接尾辞つきを先に移すと、同じ主人公の事件が「別の周回が在る世界の控え」として移されない。
        """
        key = cases.playthrough(app)
        casts.playthrough(app)
        records.playthrough(app)
        return key

    def current(app):
        """いまの周回の事件。控えは周回ごとに分かれている（`WorldStore`）。"""
        found = cases.load(key_of(app))
        name = game.world_name(app)
        if case_mod.is_stale(found):
            # 供述を崩す形になる前の版が組んだ事件。続きは遊べないので、人物を片付けて打ち切る
            found = drop_and_retire(app, found, "it was built by an older form of this mod")
        elif case_mod.is_active(found) and name and not case_mod.belongs_to(found, name):
            found = drop_and_retire(app, found, "it belongs to another world ({!r})".format(
                found.get("world")))
        elif case_mod.is_active(found) and not reachable(app, found):
            found = drop_and_retire(app, found, "a facility its talk depends on is gone")
        return found

    def reachable(app, found):
        """まだ聞いていない話の持ち主の施設が、この町に残っているか。"""
        if found.get("area") != game.area_id(app):
            return True             # 別の町に居るだけ。判断はその町へ戻ってから
        available = game.facility_types_in(app, found.get("area"))
        return all(card.get("venue") in available for card in found.get("cards", [])
                   if card.get("owner") is not None and not card.get("have"))

    def drop_and_retire(app, found, why):
        """控えを捨て、その事件の人物も片付ける。

        捨てるだけだと人物は台帳に残り、掃除（`sweep`）は読み込み直後の1回だけなので、
        次に世界を読み込むまで町に立ち続ける。
        """
        retire(app, case_mod.suspect_ids(found), "the case was dropped")
        return drop(app, found, why)

    def drop(app, found, why):
        write("[{}] dropping the case: {}".format(stamp(), why))
        empty = case_mod.empty()
        cases.save(key_of(app), empty)
        return empty

    def store(app):
        cases.save(key_of(app))

    # ------------------------------------------------------------ 台帳と後始末
    def book(app):
        """この周回で作った NPC の台帳。セーブの外に持つ（`ledger` の冒頭）。"""
        return casts.load(key_of(app))

    def book_store(app):
        casts.save(key_of(app))

    def enroll(app, npc_id, name):
        """作った1体を台帳に控える。作った直後に呼ぶ。

        事件の控えに書く前に落ちても掃除できるように、ここで確定させる。
        """
        if ledger.add(book(app), npc_id, name):
            book_store(app)

    def retire(app, npc_ids, why, made_now=False):
        """役目を終えた NPC を世界から消して、台帳からも外す。

        `set_dead` で印を立てるだけだと、繰り返し遊ぶぶんセーブに溜まり続ける（1件4体・1体あたり 1.4〜8KB）。
        消せる根拠は `world.remove_npc` の冒頭。

        もう本人を指していない id は消さずに台帳から外す（`same_person`）。
        `remove_npc` は名前を照合しないので、ここで見ないと別人を消す。
        `made_now` は同じ呼び出しの中で作ったばかりの者を片付けるときに立て、照合しない。
        作ったばかりなので id が別人に振られる隙は無い。
        採番が進まず上書きされた者は名前が台帳とずれるので、照合すると消し損ねる（`cast_for`）。
        """
        rows = book(app)
        npcs = game.save_npcs(app)
        done, kept, lost = [], [], []
        for npc_id in list(npc_ids):
            if not made_now and not same_person(npcs, rows, npc_id):
                ledger.drop(rows, npc_id)
                lost.append(str(npc_id))
            elif game.remove_npc(app, npc_id, write=write):
                ledger.drop(rows, npc_id)
                done.append(str(npc_id))
            else:
                kept.append(str(npc_id))
        if done or kept or lost:
            book_store(app)
            write("[{}] retired {} npc(s) ({}): {}{}{}".format(
                stamp(), len(done), why, done,
                "; could not remove {}".format(kept) if kept else "",
                "; no longer the listed person, dropped from the ledger only "
                "{}".format(lost) if lost else ""))
        return done

    def same_person(npcs, rows, npc_id):
        """台帳の id が、いまも控えた本人を指しているか。

        id は使い回される。
        作った直後に台帳は書くが、セーブはゲームが次の行動で書く（GAME.md §2.16）。
        その間に落ちると、セーブからは NPC も採番の前進も消えて台帳だけが残る。
        その id はゲームや他の MOD が後で別人に振りうる。
        人名は世界で1つにしているので、名前の一致で本人かを見分ける。

        台帳に名前の無い者（名前で拾った置き去り）は、拾った時点で名前が合っている。
        素データが1つも見えないとき（読み込みの途中など）は判断せず、消しに行く側へ倒す。
        `remove_npc` が何も見つけなければ台帳に残るので、前の扱いと変わらない。
        """
        if not npcs:
            return True
        data = npcs.get(str(npc_id))
        if not isinstance(data, dict):
            return False
        listed = ledger.name_of(rows, npc_id)
        return not listed or data.get("name") == listed

    def sweep(app):
        """置き去りを掃除する。進行中の事件のキャストには手を出さない。

        対象は2つ。
        台帳に載っているのに事件から外れた者と、
        台帳より前に作られた者（名前が下地と完全一致するもの。
        `ledger.legacy_ids`）。
        後者を名前で拾うのは、印を NPC 自身に持たせられないため。
        項目を足すと33項目の並びが壊れる（GAME.md §2.23）。

        遊んでいる最中に走らせない。
        **世界が読み込まれた直後の1回だけ**で、
        事件の最中に人が消えると何が起きたか分からなくなる。
        """
        name = game.world_name(app)
        key = key_of(app)       # 台帳と事件の控えは周回の鍵で分かれているので、掃除済みの印も周回で持つ
        if not name or state["swept"] == key:
            return
        state["swept"] = key
        found = current(app)
        active = set(case_mod.suspect_ids(found)) if case_mod.is_active(found) else set()

        stale = [i for i in ledger.ids(book(app), kept=False)
                 if i not in active]
        # 名前で拾う掃除からは、**台帳に載っている者を全部外す**。
        # 「残す」と決めた者を拾ってしまわないように。
        known = set(ledger.ids(book(app))) | active
        npcs = game.save_npcs(app)
        legacy = ledger.legacy_ids(
            npcs, {base["name"] for base in (book_of(app).get("cast") or [])},
            skip=known)
        if legacy:
            write("[{}] found {} npc(s) with a cast name but no ledger entry "
                  "(made before the ledger existed): {}".format(
                      stamp(), len(legacy), legacy))
        target = stale + legacy
        if target:
            retire(app, target, "left over from an earlier case")


    def notebook(app):
        return records.load(key_of(app))

    # ------------------------------------------------------------ 材料を引く
    def book_of(app):
        """材料の束（`patterns/*.json`）。一度だけ読む。"""
        if state["patterns"] is None:
            state["patterns"] = patterns.load(
                mod_dir, defaults=BUILT_IN, write=write)
        return state["patterns"]

    def incident(found=None):
        """この事件の題材。

        進行中の事件は控えに入れた題材を先に見る（`case.build` の註）。
        控えに無ければ `state`、それも無ければ同梱の受け皿。
        """
        kept = (found or {}).get("incident")
        if isinstance(kept, dict) and kept:
            return kept
        return state.get("incident") or BUILT_IN["incidents"][0]

    def crime(found=None):
        """文中に差し込む短い語（「盗み」「付け火」）。"""
        return incident(found).get("noun", "盗み")

    def world_names(app):
        """世界に居る人物の名前（人名は世界で1つ。立ち絵は名前のフォルダで使い回される）。"""
        return {data.get("name") for data in (game.save_npcs(app) or {}).values()
                if isinstance(data, dict) and data.get("name")}

    def venues_in(app, area):
        """`(容疑者が挙げる施設の種類の並び, 品の出どころの店の種類 か None)`。主の居る施設だけ。"""
        here = game.facility_types_in(app, area)
        shop = next((kind for kind in SHOP_POOL if kind in here), None)
        venues = [kind for kind in VENUE_POOL if kind in here and kind != shop][:VENUE_LIMIT]
        if not venues and shop:
            venues, shop = [shop], None     # 店しか無い町。品の話は言い直しから出す
        return venues, shop

    def plan(app):
        """事件を1件、町に出す前に組む。戻り値は `(組んだもの, None)` か `(None, 断りの文)`。

        ここで決めるのは筋（`plot`）・題材・顔ぶれまで。NPC はまだ作らない。
        LLM に人となりを書かせるなら、書かせたのと同じ顔ぶれで始める（組み直すと別物になる）。
        """
        area = game.area_id(app)
        venues, shop = venues_in(app, area)
        if not venues:
            write("[{}] no facility with an owner to name in area {}".format(stamp(), area))
            return None, NO_PLACE_TEXT
        book = book_of(app)
        talk = book.get("talk") or {}
        found = patterns.draw_incident(book, _RNG) or patterns.read_incidents(BUILT_IN)[0]
        state["incident"] = found
        count = max(plot_mod.LEAST_SUSPECTS, SUSPECT_COUNT)
        axes = patterns.draw_axes(book, _RNG, patterns.axes_wanted(count))
        rules = {"nights": book.get("nights") or [], "stays": book.get("stays") or [],
                 "ties": talk.get("ties") or [], "secrets": talk.get("secrets") or {},
                 "axes": axes, "talk": talk}
        drawn, reasons = plot_mod.draw(_RNG, count, len(venues), bool(shop), rules,
                                       attempts=PLOT_ATTEMPTS)
        if drawn is None:
            write("[{}] could not lay out a plot ({} venue(s), shop={}): {}".format(
                stamp(), len(venues), shop, reasons))
            return None, NO_CAST_TEXT
        # 人名は世界で1つ（立ち絵は名前のフォルダで使い回される）。世界に居る名前は使わない
        taken = world_names(app)
        pool = [p for p in (book.get("cast") or []) if p.get("name") not in taken]
        if len(pool) < count:
            write("[{}] only {} unused built-in people for {} suspects".format(
                stamp(), len(pool), count))
            return None, NO_CAST_TEXT
        members = [dict(base, traits=dict(drawn["traits"][index], sex=base["sex"]))
                   for index, base in enumerate(_RNG.sample(pool, count))]
        return {"area": area, "venues": venues, "shop": shop, "incident": found,
                "item": _RNG.choice(found.get("means") or ["その道具"]), "axes": axes,
                "rules": rules, "plot": drawn, "members": members}, None

    def spec_of(member, axes):
        """生成に渡す形にする。特徴は立ち絵の語にも足す。"""
        traits = member["traits"]
        looks_of = patterns.tables_for(axes)[3]
        looks = [member["look"]]
        for axis in axes:
            word = looks_of.get((axis["id"], traits.get(axis["id"])))
            if word:
                looks.insert(0, word)
        return {"name": member["name"], "category": member["category"],
                "job": member["job"], "profile": member["profile"],
                "personality": member["personality"],
                "look_description": member["profile"],
                "look": ["1{}, solo, {}, highly detailed".format(
                    "man" if traits.get("sex") == "man" else "woman",
                    ", ".join(looks))],
                "ability_scores": {"strength": 10, "dexterity": 10,
                                   "constitution": 10, "intelligence": 10,
                                   "wisdom": 10, "charisma": 10},
                "experience_level": 9, "age": 20}

    def place_notes(app, area):
        """頼み文に添えるその町の実データ。

        架空の宿屋を書かれるより、
        いま歩いている町の宿屋の名前が出るほうが「その町の事件」になる。
        **取れなかったものは黙って省く**。
        説明の無い世界もあるし、ここで落ちて事件が始まらないほうが困る。
        """
        try:
            return {
                "world_notes": game.world_notes(app),
                "area_notes": game.area_notes(app, area),
                "facilities": game.facility_notes(app, area),
                "residents": game.resident_names(app, area),
            }
        except Exception:
            ctx.log_exc("city case: cannot read the town for the prompt")
            return {}

    def write_people(app, planned):
        """最初のリクエスト: あらましと容疑者の人となり。失敗したら None を返すだけ。

        渡すのは見た目の指定だけで、誰が犯人かも供述の中身も渡さない（`writer` の冒頭）。
        """
        if not USE_LLM or not writer.available():
            if USE_LLM:
                write("[{}] no provider can take a request yet; using the built-in cast".format(stamp()))
            return None
        axes = planned["axes"]
        words, _facts, _hints, _looks, shorts = patterns.tables_for(axes)
        people = []
        for member in planned["members"]:
            traits = member["traits"]
            sex = SEX_WORDS.get(traits.get("sex"), "")
            detail = [(axis.get("label") or axis["id"], words.get((axis["id"], traits.get(axis["id"])), ""))
                      for axis in axes] + [("性別", sex)]
            people.append({"words": lines.tell_of(traits, axes, shorts, sex),
                           "detail": [(k, v) for k, v in detail if v]})
        structure = writer.people_structure(ctx)
        if structure is None:
            write("[{}] could not build the response structure".format(stamp()))
            return None
        area = planned["area"]
        message = writer.build_people_prompt(
            game.world_name(app), game.area_name(app, area), people,
            incident=planned["incident"], place=place_notes(app, area))
        write("[{}] asking {} for the premise and {} people".format(
            stamp(), writer.MANAGER_NAME, len(people)))
        payload = writer.ask(ctx, message, structure, timeout=LLM_TIMEOUT, write=write)
        if payload is None:
            return None
        written = writer.read_people(payload, len(people), write=write)
        if not written:
            write("[{}] the response did not carry a usable cast; using the built-in one".format(stamp()))
            return None
        clash = [p["name"] for p in written if p.get("name") in world_names(app)]
        if clash:
            write("[{}] the response reused name(s) already in this world {}; using the "
                  "built-in cast".format(stamp(), clash))
            return None
        return {"people": written, "premise": writer.read_premise(payload)}

    def dress(members, material):
        """書かせた人となりを顔ぶれに載せる。特徴（`traits`）には触らない。"""
        if not material:
            return members
        out = []
        for member, person in zip(members, material["people"]):
            fresh = dict(member)
            fresh.update({"name": person["name"], "job": person["job"],
                          "profile": person["profile"], "personality": person["personality"],
                          "look": person["look"]})
            out.append(fresh)
        return out

    def open_case(app, planned, material=None):
        """組んだ事件を町に出す: 容疑者を作り、筋に名前と文を載せて控えに入れる。"""
        area, venues, shop = planned["area"], planned["venues"], planned["shop"]
        axes, rules, drawn = planned["axes"], planned["rules"], planned["plot"]
        found_incident, item = planned["incident"], planned["item"]
        members = dress(planned["members"], material)
        made = cast_for(app, area, [spec_of(m, axes) for m in members])
        if not made:
            screen.say(app, NO_CAST_TEXT)
            return
        made = [str(npc_id) for npc_id in made]
        # 文に載せる名前は、ゲームに入った後のものにする。
        # 渡した名前が世界の誰かと重なると、作った瞬間に別の名前へ付け替えられることがある。
        members = [dict(m) for m in members]
        for member, npc_id in zip(members, made):
            actual = game.name_of(app, npc_id)
            if actual and actual != member["name"]:
                write("[{}] {} was renamed on creation: {!r} -> {!r}".format(
                    stamp(), npc_id, member["name"], actual))
                member["name"] = actual
        names = [m["name"] for m in members]
        words, _facts, hints, _looks, shorts = patterns.tables_for(axes)
        venue_names = {index: game.place_name(app, area, kind) or kind for index, kind in enumerate(venues)}
        shop_name = (game.place_name(app, area, shop) or shop) if shop else ""
        composed = lines.compose(drawn, rules, _RNG, names, venue_names,
                                 found_incident.get("victim", ""), item, words)

        suspects = []
        for who, npc_id in enumerate(made):
            statements = []
            for slot in lines.SLOTS:
                entry, text = drawn["statements"][who][slot], composed["statements"][who][slot]
                statements.append({"slot": slot, "text": text["text"], "lie": bool(entry["lie"]),
                                   "retort": text["retort"],
                                   "venue": venues[entry["venue"]] if slot == "place" else None})
            traits = members[who]["traits"]
            suspects.append({"id": npc_id, "miss": composed["miss"][who],
                             "tell": lines.tell_of(traits, axes, shorts, SEX_WORDS.get(traits.get("sex"), "")),
                             "confession": composed["confession"][who], "statements": statements})
        cards, speakers = [], {}
        for card in drawn["cards"]:
            row = {"id": card["id"], "kind": card["kind"], "text": composed["cards"][card["id"]],
                   "source": "", "owner": None, "venue": None,
                   "breaks": [[made[who], slot] for who, slot in card["breaks"]], "giver": None}
            if card["kind"] == plot_mod.WORD:
                row["giver"] = [made[card["giver"][0]], card["giver"][1]]
                row["source"] = names[card["giver"][0]]
            else:
                kind = shop if card["kind"] == plot_mod.SALE else venues[card["venue"]]
                place = shop_name if card["kind"] == plot_mod.SALE else venue_names[card["venue"]]
                owner = game.owner_in(app, area, kind)
                row.update({"owner": str(owner), "venue": kind,
                            "source": "{}　{}".format(place, game.name_of(app, owner) or "").strip()})
                speakers[card["id"]] = "{}の主".format(place)
            cards.append(row)

        found = case_mod.build(
            game.world_name(app), area, made[drawn["culprit"]], suspects, cards, REWARD_GOLD,
            incident=found_incident, item=item,
            shop={"type": shop, "name": shop_name} if shop else None,
            day=ui.game_day(app), deadline_days=DEADLINE_DAYS)
        found["premise"] = ((material or {}).get("premise") or found_incident.get("premise")
                            or OPENED_TEXT)
        if material is not None:
            # 残りの文（容疑者1人ずつの供述と、施設の主の話）は裏で1本ずつ書かせる。
            # 指定を控えに置き、書けたものから外す。途中で閉じても、残った指定から続けられる。
            found["orders"] = {
                "voices": {made[who]: {
                    "person": {key: members[who].get(key, "") for key in
                               ("name", "job", "profile", "personality")},
                    "orders": lines.orders_for(drawn, rules, who, names, venue_names,
                                               found_incident.get("victim", ""), item, composed)}
                    for who in range(len(made))},
                "facts": lines.fact_orders(drawn, rules, names, venue_names, speakers, item, composed,
                                           hints, tuple(SEX_WORDS.values()))}
        cases.save(key_of(app), found)

        write("\n" + "=" * 72)
        write("[{}] case opened in area {} ({}) culprit={} heavy={} venues={} shop={} item={!r}".format(
            stamp(), area, found_incident.get("id"), names[drawn["culprit"]], names[drawn["heavy"]],
            venues, shop, item))
        for who, suspect in enumerate(suspects):
            write("    suspect {} {!r} [{}]".format(suspect["id"], names[who], suspect["tell"]))
            for entry in suspect["statements"]:
                source = drawn["statements"][who][entry["slot"]]
                write("        {:<5} {} {!r}{}".format(
                    entry["slot"], "LIE by {}".format(source["by"]) if entry["lie"] else "true",
                    entry["text"], " -> gives {}".format(source["yields"]) if source.get("yields") else ""))
        for row in cards:
            write("    card {} [{}] owner={} breaks={} {!r}".format(
                row["id"], row["kind"], row["owner"], row["breaks"], row["text"]))

        screen.say(app, found["premise"])
        screen.say(app, ROSTER_HEAD_TEXT)
        for suspect, name in zip(suspects, names):
            place = game.facility_of(app, area, suspect["id"])
            shape = ROSTER_LINE_AT_TEXT if place else ROSTER_LINE_TEXT
            screen.say(app, shape.format(name=name, tell=suspect["tell"], place=place))
        noted(app)
        save_soon(app, "case opened")
        write_rest(app)

    def noted(app):
        """手帳に書き足したことを知らせる（本文に1行と、MOD の一覧の赤い点）。"""
        screen.say(app, NOTED_TEXT)
        hudicons.notify(ICON_KEY, playthrough=key_of(app))

    def cast_for(app, area, specs):
        """事件のキャストを作る。必ず生成する。

        既存の NPC を犯人に仕立てるのは、機能としては動くが受け入れられない。
        プレイヤーが愛着を持っている相手が犯人にされうるからで、**その1点だけでこの遊びは成立しなくなる**。

        推理の面でも既存 NPC は使えない。
        手がかりは「犯人はこういう者だった」という特徴の突き合わせで、
        そのためには容疑者の特徴が分かっていなければならない。
        世界に元から居る NPC にその情報は無い。

        作れなければ事件を始めない。
        既存 NPC に落とすと両方の問題が戻ってくる。
        始まらないほうがましだと判断している。
        """
        spots = [fid for fid, _kind in game.facilities_in(app, area)]
        if not spots:
            write("[{}] no facility to place the cast in area {}".format(
                stamp(), area))
            return []
        made = []
        for index, spec in enumerate(specs):
            # 全員を同じ場所に立たせない（その施設だけ不自然に人が増える）。
            spot = spots[index % len(spots)]
            npc_id = game.make_npc(app, spec, area, spot, write=write)
            if not npc_id:
                continue
            if npc_id in made:
                # 同じ id が返った＝前の人物を上書きしている。
                # 実機で3人とも 47 になり、容疑者が全員同じ人物になった。
                # `generate_npc` の採番は連続で呼ぶと進まないことがある。
                # 気付かずに進めると「選択肢が全部同じ」になるので、ここで止める。
                write("[{}] make_npc returned {} again; the previous cast "
                      "member was overwritten. stopping.".format(
                          stamp(), npc_id))
                break
            # 作った直後に台帳へ控える。
            # 事件の控えに書く前に落ちても、次の起動で掃除できるようにするため。
            # 名前はゲームに入った後のものを読む（名前の重なりを直す MOD が、作った瞬間に付け替えることがある）
            enroll(app, npc_id, game.name_of(app, npc_id) or spec.get("name"))
            made.append(npc_id)
        if len(made) < len(specs):
            write("[{}] only made {} of {} cast member(s); not starting a case"
                  .format(stamp(), len(made), len(specs)))
            # 作れた分は世界に残る。
            # 消して片付ける。
            # 中途半端な登場人物を町に置きっぱなしにしない。
            retire(app, made, "the cast could not be completed", made_now=True)
            return []
        return made

    # ------------------------------------------------------------ 残りの文を裏で書かせる
    def pending(found):
        orders = found.get("orders") or {}
        return len(orders.get("voices") or {}) + (1 if orders.get("facts") else 0)

    def write_rest(app):
        """控えに残っている指定を、1本ずつ順に LLM へ送る。

        1リクエストに載るのは容疑者1人ぶんか、施設の主の話だけ。
        返ったものは検査し、通った文だけを控えに載せる（`apply_written`）。
        送ったものは、返事が使えなくても指定から外す（その1本は定型文のまま）。
        注入し直しや終了で途切れたぶんは指定が残るので、次の世代がここから続ける。
        """
        if state["bg"] or state["writing"] or not USE_LLM:
            return
        found = current(app)
        if not case_mod.is_active(found) or not pending(found) or not writer.available():
            return
        orders = json.loads(json.dumps(found["orders"]))
        jobs = [("voice", npc_id, job) for npc_id, job in sorted((orders.get("voices") or {}).items())]
        if orders.get("facts"):
            jobs.append(("facts", None, orders["facts"]))
        key = key_of(app)
        noun, victim, item = crime(found), incident(found).get("victim", ""), found.get("item", "")
        state["bg"] = True
        write("[{}] writing the rest in the background: {} request(s)".format(stamp(), len(jobs)))

        def deliver(fn):
            if has_clock():
                screen.schedule(fn)
            else:
                fn()

        def run():
            try:
                shapes = {"voice": writer.voice_structure(ctx), "facts": writer.facts_structure(ctx)}
                for kind, npc_id, job in jobs:
                    if ctx.superseded():
                        return
                    got = None
                    try:
                        if shapes[kind] is None:
                            write("[{}] could not build the response structure ({})".format(stamp(), kind))
                        elif kind == "voice":
                            raw = writer.ask(ctx, writer.build_voice_prompt(
                                job["person"], job["orders"], crime=noun, victim=victim, item=item),
                                shapes[kind], timeout=LLM_TIMEOUT, write=write)
                            got = writer.read_voice(raw, job["orders"], write=write,
                                                    who=job["person"].get("name", ""))
                        else:
                            raw = writer.ask(ctx, writer.build_facts_prompt(job, crime=noun),
                                             shapes[kind], timeout=LLM_TIMEOUT, write=write)
                            got = writer.read_facts(raw, job, write=write)
                    except Exception:
                        ctx.log_exc("city case: writing a {} request failed".format(kind))
                    if ctx.superseded():
                        return
                    deliver(lambda kind=kind, npc_id=npc_id, got=got:
                            apply_written(app, key, kind, npc_id, got))
            finally:
                # 届けた文が控えに載ってから旗を下ろす（先に下ろすと、載る前の指定でもう一度送り始める）
                deliver(lambda: state.__setitem__("bg", False))

        if has_clock():
            threading.Thread(target=run, name="city_case_writer", daemon=True).start()
        else:
            run()

    def apply_written(app, key, kind, npc_id, got):
        """書かせた文を控えに載せる（メインスレッド）。もう見せた文は差し替えない。

        聞いた供述・崩れた供述の言い直し・手に入れた話は、画面に出た文のまま固定する。
        会話に差し込んでいる最中の相手の供述も動かさない（差し込んだ文と控える文がずれる）。
        """
        if key_of(app) != key:
            return                      # 別の周回を読み込んでいた
        found = current(app)
        orders = found.get("orders") if case_mod.is_active(found) else None
        if not orders:
            return
        got = got or {}
        if kind == "voice":
            if (orders.get("voices") or {}).pop(str(npc_id), None) is None:
                return
            suspect = case_mod.suspect_by_id(found, npc_id)
            talking = str((state.get("asking") or {}).get("npc")) == str(npc_id)
            for entry in (suspect or {}).get("statements", []):
                slot = entry["slot"]
                if slot in got and not suspect.get("heard") and not talking:
                    entry["text"] = got[slot]
                if slot + "_back" in got and not entry.get("broken"):
                    entry["retort"] = got[slot + "_back"]
            for line in ("miss", "confession"):
                if suspect is not None and got.get(line):
                    suspect[line] = got[line]
        else:
            orders.pop("facts", None)
            for card_id, text in got.items():
                card = case_mod.card_by_id(found, card_id)
                if card is not None and not card.get("have"):
                    card["text"] = text
        write("[{}] wrote {}{}: {} line(s) accepted, {} request(s) left".format(
            stamp(), kind, " " + str(npc_id) if npc_id else "", len(got), pending(found)))
        if not pending(found):
            found.pop("orders", None)
        store(app)

    # ------------------------------------------------------------ 手帳の画面
    def names_of(app, found):
        return {str(s["id"]): game.name_of(app, s["id"]) or "" for s in found.get("suspects", [])}

    def face_of(app, npc_id):
        src = getattr(game.character_of(app, npc_id), "image_src", None)
        path = src.get("face") if isinstance(src, dict) else None
        return path if isinstance(path, str) and path.strip() else None

    def model_of(app, confront=None, flash=None):
        found = current(app)
        day = ui.game_day(app)
        if not case_mod.is_active(found):
            return view_mod.build(found, notebook(app), day=day)
        area = found.get("area")
        ids = case_mod.suspect_ids(found)
        waiting = case_mod.waiting_owners(found)
        leads = []
        for card in found.get("cards", []):
            if str(card.get("owner")) in waiting and not card.get("have") \
                    and card in case_mod.offered_by(found, card.get("owner")) \
                    and card.get("source") not in leads:
                leads.append(card.get("source"))
        return view_mod.build(
            found, notebook(app), names=names_of(app, found),
            places={i: game.facility_of(app, area, i) for i in ids},
            faces={i: face_of(app, i) for i in ids}, leads=leads, day=day,
            accuse_at=game.place_name(app, area, START_FACILITY_TYPE) or "",
            confront=confront, flash=flash, pending=pending(found))

    def open_book(app, confront=None):
        """手帳を開く。`confront` を渡すと、その相手を問い詰める形で開く。"""
        def opener(app_, on_dismiss):
            return window.open_window(
                app_, model_of(app_, confront=confront),
                on_present=(lambda card_id, npc_id, slot: present(app_, card_id, npc_id, slot))
                if confront is not None else None,
                on_dismiss=on_dismiss, write=write)
        hudicons.notify(ICON_KEY, False, playthrough=key_of(app))
        return view_toggle.open(app, opener)

    def present(app, card_id, npc_id, slot):
        """話を供述に突きつける（画面から）。戻り値は描き直す中身。決着したら None。"""
        found = current(app)
        if not case_mod.is_active(found):
            return None
        name = game.name_of(app, npc_id) or ""
        card = case_mod.card_by_id(found, card_id) or {}
        out = case_mod.present(found, card_id, npc_id, slot, day=ui.game_day(app))
        store(app)
        write("[{}] presented {} to {} ({}) {} -> {}{}{}".format(
            stamp(), card_id, npc_id, name, slot, out["result"],
            " gained {}".format(out["gained"]["id"]) if out["gained"] else "",
            " CONFESSED" if out["confessed"] else " silenced" if out["silenced"] else ""))
        if out["result"] != "void":
            screen.say(app, PRESENT_TEXT.format(name=name, source=card.get("source", "")))
        if out["confessed"]:
            screen.say(app, CONFESSED_TEXT.format(name=name, line=quoted(out["retort"])))
            resolve(app, found, npc_id, case_mod.SOLVED, case_mod.CONFESSED)
            return None
        if out["result"] == "broken":
            screen.say(app, BROKEN_TEXT.format(name=name, retort=quoted(out["retort"])))
            if out["gained"]:
                screen.say(app, GAINED_TEXT.format(source=out["gained"].get("source", ""),
                                                   text=out["gained"].get("text", "")))
        elif out["result"] == "miss":
            screen.say(app, MISS_TEXT.format(name=name, retort=quoted(out["retort"])))
            if out["silenced"]:
                screen.say(app, SILENCED_TEXT.format(name=name))
                repaint(app, "suspect silenced")
        flash = dict(out, name=name, gained_text=(out["gained"] or {}).get("text", ""))
        return model_of(app, confront=npc_id, flash=flash)

    def here_ids(app):
        """いま居る施設に居る人物の id。"""
        roster = frames.attr(ui.current_facility(app), "characters")
        return {str(ui.element_id(member)) for member in (roster if isinstance(roster, list) else [])}

    # ------------------------------------------------------------ 告発
    def launch(app):
        """告発する相手を選ばせる（ギルド）。自前のボタンだけで組む。"""
        found = current(app)
        if not case_mod.is_active(found):
            screen.say(app, NO_CASE_TEXT)
            return
        state["accusing"] = True
        screen.say(app, ACCUSE_TEXT)
        write("[{}] accusation opened at {} ({} suspect(s))".format(
            stamp(), game.facility_type(app), len(found.get("suspects", []))))
        repaint(app, "accuse")

    def cancel_accusation(app):
        """告発をやめて調べに戻る。事件は続く。"""
        state["accusing"] = False
        screen.say(app, FAREWELL)
        repaint(app, "accuse cancel")

    def accuse_action(npc_id):
        def run(app):
            found = current(app)
            if not case_mod.is_active(found) or case_mod.suspect_by_id(found, npc_id) is None:
                return
            verdict = case_mod.judge(found, npc_id)
            if verdict == case_mod.THIN:
                # 決着させない。崩した本数は手帳に出ているので、この結果は何も教えない
                case_mod.note_thin(found)
                store(app)
                write("[{}] accused {} with {} broken statement(s): thin".format(
                    stamp(), npc_id, case_mod.broken_count(found, npc_id)))
                screen.say(app, THIN_TEXT)
                repaint(app, "thin accusation")
                return
            resolve(app, found, npc_id, verdict, case_mod.ACCUSED)
        return run

    def confront_action(npc_id):
        def run(app):
            found = current(app)
            if case_mod.is_active(found) and case_mod.can_confront(found, npc_id, ui.game_day(app)):
                open_book(app, confront=str(npc_id))
        return run

    def abandon(app):
        """調べを打ち切る。事件そのものを終わりにする。真相はその場では明かさない。"""
        found = current(app)
        state["accusing"] = False
        if not case_mod.is_active(found):
            repaint(app, "nothing to abandon")
            return
        screen.say(app, ABANDON_TEXT)
        settle(app, found, None, None, case_mod.ABANDONED)

    def resolve(app, found, npc_id, verdict, ending):
        """告発か自白の決着。一度きり。"""
        name = game.name_of(app, npc_id) or ""
        screen.say(app, (RIGHT_TEXT if verdict == case_mod.SOLVED else WRONG_TEXT).format(name=name))
        settle(app, found, npc_id, verdict, ending)

    def settle(app, found, npc_id, verdict, ending):
        """決着の後始末: 報酬・事件簿・信用・人物の片付け・控えを空に戻す。"""
        state["accusing"] = False
        key = key_of(app)
        names = names_of(app, found)             # 人物を消す前に名前を引く
        solved = case_mod.close(found, npc_id, verdict, ending)
        book = notebook(app)
        before = record_mod.rank_of(book)
        reward = record_mod.reward_for(found.get("reward"), book, found.get("strikes")) if solved else 0
        if reward:
            after = game.add_gold(app, reward)
            write("    gold -> {}".format(after))
            if after is not None:
                screen.say(app, coins(REWARD_TEXT.format(gold=money(reward))))
            else:
                reward = 0
        _entry, change = record_mod.add(book, found, names, day=ui.game_day(app), reward=reward,
                                        town=game.area_name(app, found.get("area")))
        records.save(key)
        rank = record_mod.rank_of(book)
        write("[{}] case closed: accused={} verdict={} ending={} strikes={} misses={} reward={} "
              "trust {:+d} -> {} ({})".format(stamp(), npc_id, verdict, ending, found.get("strikes"),
                                             found.get("misses"), reward, change, rank["points"],
                                             rank["name"]))
        if rank["index"] != before["index"]:
            screen.say(app, (RANK_UP_TEXT if rank["index"] > before["index"] else RANK_DOWN_TEXT)
                       .format(rank=rank["name"]))
        view_toggle.close()             # 問い詰めの画面が開いたままなら閉じる（相手はもう居ない）
        close_cast(app, found)
        cases.save(key, case_mod.empty())
        hudicons.notify(ICON_KEY, playthrough=key)
        repaint(app, "case closed")

    def repaint(app, tag):
        """選択肢を組み直して画面に塗る。

        `refresh_choice_buttons` を呼ぶだけでは足りない。
        押下と同じ流れの中で差し替えると `app.buttons` は変わるのに画面は古いままになり、
        見えているものと押せるものが食い違う（GAME.md §2.3）。
        窓口の `choices.repaint` は次のフレーム・メインスレッドで「組み直す→塗る」までやる。
        組み直しの中で、窓口が `claim` / `offer` を呼び、`state['accusing']` を見て並べ直す。

        `Clock` の無い環境（`tools/` のオフライン検証）では予約が効かないので、
        その場で組み直す。
        **押した結果が画面に出ないより出るほうがよい**。
        """
        if has_clock():
            choices.repaint(app)
        else:
            screen.refresh(app)

    def close_cast(app, found):
        """決着したらキャストを世界から消す。当てても外しても同じ。

        以前は犯人に `is_dead` を立て、無実の者は町に残していた。
        町に住人が増えていく味はあったが、**繰り返し遊ぶとセーブが太り続ける**。
        1件4体、1体あたり 1.4〜8KB で、`npcs` はセーブの約2割。
        害はバイト数より、
        町が見知らぬ人で埋まって土地の人物一覧やゲームの組む文脈に効いてくることのほう。

        `ARREST_CULPRIT` を切っている場合は、犯人だけ町に残す。
        「真相が分かるだけで犯人は町に残る」という設定の意味を保つため。
        無実の者は設定に関わらず引き上げる。
        """
        culprit = str(found.get("culprit"))
        leaving, staying = [], []
        for npc_id in case_mod.suspect_ids(found):
            if ARREST_CULPRIT or str(npc_id) != culprit:
                leaving.append(npc_id)
            else:
                staying.append(npc_id)
        # 残すと決めた者は台帳に「残す」と書く。
        # 台帳から外すだけでは、
        # 次の起動で「台帳より前に作られた者」として名前で拾われて消える。
        for npc_id in staying:
            ledger.keep(book(app), npc_id)
        if staying:
            book_store(app)
            write("[{}] keeping {} in town (ARREST_CULPRIT is off)".format(
                stamp(), staying))
        gone = retire(app, leaving, "the case is closed")
        if gone:
            screen.say(app, DEPARTED_TEXT)
        save_soon(app, "case closed")

    # ------------------------------------------------------------ ボタン
    def decline(app, why, buttons=None):
        """ボタンを出さなかった理由を残す。同じ理由は繰り返さない。

        「ギルドに立っているのに出ない」を外から詰めるのは難しい。
        塗り直すたびに書くとログが溢れるので、理由が変わったときだけ1行出す。
        """
        mark = "{}|{}|{}".format(why, game.facility_type(app), game.area_id(app))
        if state.get("declined") == mark:
            return False
        state["declined"] = mark
        write("[{}] no button: {} (facility={!r} area={!r} location={})".format(
            stamp(), why, game.facility_type(app), game.area_id(app),
            type(getattr(getattr(app, "player", None), "location", None)
                 ).__name__))
        # 画面の中身をそのまま添える。
        # 「施設の画面と見なせない」ときは、
        # 何が並んでいるのかが分からないと次の手が打てない。
        for entry in (buttons or [])[:8]:
            write("      {!r:<28} spec={}".format(
                (entry.get("text") if isinstance(entry, dict) else entry),
                ui.spec_cls_name(entry)))
        return False

    def busy_reasons(app, buttons):
        """ボタンを出せない理由。画面が施設の選択肢なら、旗より画面を信じる。

        実機で `in_shopping` が立ちっぱなしだった（セーブをロードした後、
        ギルドに立って施設の選択肢が出ているのに下りない）。
        旗だけを見ていると、その世界では二度とボタンが出ない。

            no button: busy: ['in_shopping'] (facility='guild' area='7')
                  'クエスト掲示板'  spec=DisplayQuestChoice
                  '出る'          spec=MovePhaseManager
                  '会話する'       spec=DisplayTalkChoice

        `107_fix_battle_flag_stuck` が直した「戦闘中の印が下りない」と同じ形で、
        旗はセーブに焼かれて残る。

        旗は「別の画面が出ている」ことの当て推量にすぎず、
        こちらには `ui.is_facility_screen` という直接の判定がある。
        施設の選択肢が現に出ているなら、旗のほうが古い。
        挿す先はその選択肢そのものなので、別の画面へ紛れ込む心配も無い。
        """
        flags = ui.busy_flags(app, BUSY_FLAGS)
        if flags and ui.is_facility_screen(buttons):
            if state.get("ignored") != tuple(flags):
                state["ignored"] = tuple(flags)
                write("[{}] {} is set but the facility choices are on screen; "
                      "trusting the screen".format(stamp(), flags))
            return []
        return flags

    def gate(app, buttons):
        """自前の選択肢を出してよい画面か。だめなら理由を1行残して False。"""
        if not ui.is_facility_screen(buttons):
            return decline(app, "not a facility screen", buttons)
        stuck = busy_reasons(app, buttons)
        if stuck:
            return decline(app, "busy: {}".format(stuck), buttons)
        # 書かせている間（`busy_on` の待機表示）も同じものを出す。並びを組み替えないので、
        # 解けた瞬間に古い並びが見えない。押下はゲームの待機表示と `start` の旗が止める
        return True

    def accusing_here(app, found, kind):
        """告発の画面を出す場面か（事件の町の、告発を受け付ける施設で、告発の途中）。"""
        return bool(state.get("accusing")) and kind == START_FACILITY_TYPE \
            and case_mod.is_active(found) and found.get("area") == game.area_id(app)

    def settle_state(app, buttons):
        """組み直しの前（窓口 `choices` の `refresh`）。掃除・待ちの点検・期限・告発の畳み。

        ボタンは足さない（`claim` / `offer` が状態から組む）。
        """
        state["app"] = app
        try:
            sweep(app)                  # 置き去りの掃除は周回ごとに1回だけ（`sweep` が番をしている）
        except Exception:
            ctx.log_exc("city case: cannot sweep leftover cast")
        if state.get("writing") and overdue():
            # `Clock` の予約だけに頼ると、それが飛ばなかったときにロックが残る。ここは塗り直すたびに必ず通る
            give_up(app)
        if not isinstance(buttons, list):
            return
        # 版2までの印の付いた自前のボタン（窓口が印を付け直したもの）。いまは窓口が組むので落とす
        old = [entry for entry in buttons if isinstance(entry, dict) and entry.get(MARK) is not None
               and not choices.ours(entry)]
        if old:
            buttons[:] = [entry for entry in buttons if not any(entry is gone for gone in old)]
            write("dropped {} button(s) with the older mark: {}".format(
                len(old), [entry.get("text") for entry in old]))
        if not ui.is_facility_screen(buttons) or busy_reasons(app, buttons) or state.get("writing"):
            return
        found = current(app)
        # 施設を移ったら告発は畳む。別の場所で告発の途中が生き残ると、戻ったときに何をしていたか分からない
        if state.get("accusing") and not accusing_here(app, found, game.facility_type(app)):
            state["accusing"] = False
        day = ui.game_day(app)
        if case_mod.strike_due(found, day):
            count = case_mod.strike(found, day, DEADLINE_DAYS)
            store(app)
            write("[{}] the culprit struck again (#{}) on day {}; next deadline {}".format(
                stamp(), count, day, found.get("deadline")))
            screen.say(app, STRIKE_TEXT.format(crime=crime(found)))
            hudicons.notify(ICON_KEY, playthrough=key_of(app))
        # 途切れた書き込みの続き（注入し直し・再開の後）
        write_rest(app)

    def as_choices(wanted, place=None):
        out = []
        for label, action in wanted:
            kwargs = {"place": place} if place is not None else {}
            # 印は押下の振り分けには使わない（窓口がボタンに持たせた処理を呼ぶ）。
            # ほかの MOD と検査が、材料の id を持つボタンを見分けるための印
            out.append(choices.Choice(label, on_press=act(action), marks={MARK: action}, **kwargs))
        return out

    def act(action):
        def on_press(app):
            fn = action_for(action)
            if fn is None:
                write("WARN no action for {!r}".format(action))
                return None
            try:
                fn(app)
            except Exception:
                ctx.log_exc("city case: action failed ({})".format(action))
            return None
        return on_press

    def claim(app, view):
        """告発は専用の画面にする（窓口 `choices` の `claim`。ゲームの選択肢は窓口が下に残す）。"""
        found = current(app)
        if not accusing_here(app, found, game.facility_type(app)) or not gate(app, view.buttons):
            return None
        wanted = []
        for suspect in found.get("suspects", []):
            wanted.append((ACCUSE_ONE_LABEL.format(
                name=game.name_of(app, suspect["id"]),
                count=case_mod.broken_count(found, suspect["id"])),
                ACCUSE_PREFIX + str(suspect["id"])))
        wanted.append((LEAVE_LABEL, "cancel"))
        wanted.append((GIVE_UP_LABEL, "abandon"))
        return as_choices(wanted)

    def offer(app, view):
        """条件が揃っていれば施設の選択肢に足す（窓口 `choices` の `offer`。組み直しのたびに呼ばれる）。

        ゲームの「出る」（`FACILITY_MARK`）の手前に置く。告発の途中は `claim` が画面を持つ。
        """
        if not gate(app, view.buttons):
            return None
        found = current(app)
        kind = game.facility_type(app)
        if accusing_here(app, found, kind):
            return None
        wanted = []
        if not case_mod.is_active(found):
            if kind == START_FACILITY_TYPE:
                wanted.append((START_LABEL, "start"))
        elif found.get("area") != game.area_id(app):
            return None                     # 事件の町の外では出さない
        else:
            # 供述を聞いた相手が同じ施設に居れば、その場で問い詰められる
            here, day = here_ids(app), ui.game_day(app)
            for suspect in found.get("suspects", []):
                if str(suspect["id"]) in here and case_mod.can_confront(found, suspect["id"], day):
                    wanted.append((CONFRONT_LABEL.format(name=game.name_of(app, suspect["id"])),
                                   CONFRONT_MARK_PREFIX + str(suspect["id"])))
            if kind == START_FACILITY_TYPE:
                wanted.append((ACCUSE_LABEL, "accuse"))
                wanted.append((NOTEBOOK_LABEL, "notebook"))
        return as_choices(wanted, place=choices.before(FACILITY_MARK))

    def start(app):
        """依頼を受ける。最初のリクエスト（あらましと人となり）を待つあいだ画面を止めない。

        筋と顔ぶれは待ちに入る前に組む。後で組み直すと、書かせた人物と実際に立つ人物が別物になる。
        残りの文は事件を始めてから裏で書かせる（`write_rest`）。
        """
        if case_mod.is_active(current(app)) or state.get("writing"):
            return
        screen.say(app, START_TEXT)
        planned, refusal = plan(app)
        if planned is None:
            screen.say(app, refusal)
            return
        if not USE_LLM or not writer.available():
            open_case(app, planned)
            return
        if not has_clock():
            # `Clock` が無いと別スレッドから戻る先が無い（オフライン検証）。その場で待って始める
            open_case(app, planned, write_people(app, planned))
            return

        state["writing"] = True
        deadline = state["deadline"] = time.monotonic() + LLM_TIMEOUT + BUSY_GRACE
        screen.say(app, WRITING_TEXT)
        # ゲーム自身と同じ待機表示にする。押せるままだと、書いている最中に町を出られてしまう
        screen.busy_on(app)
        # 必ず解ける保証を先に置く（予約にはこの書き込みの期限を持たせる。`give_up`）
        screen.schedule(lambda: give_up(app, deadline), LLM_TIMEOUT + BUSY_GRACE)
        # 書かせ始めた周回と土地。待ちを諦めた後に遅れて返った結果は、ここと違えば使わない
        origin = (key_of(app), planned["area"])

        def compose():
            material = None
            try:
                material = write_people(app, planned)
            except Exception:
                ctx.log_exc("city case: writing the people failed")
            # 注入し直されていたら、ここで降りる（TECH.md §3.6.1）
            if ctx.superseded():
                # 材料は捨てるが、画面は返す。ここで解かないと、期限（`give_up`）まで押せないままになる
                write("[{}] a newer injection arrived; dropping this material".format(stamp()))
                screen.schedule(lambda: give_up(app, deadline))
                return
            screen.schedule(lambda: finish_start(app, planned, material, origin))

        threading.Thread(target=compose, name="city_case_people", daemon=True).start()

    def overdue():
        """待ちが期限を過ぎたか。"""
        deadline = state.get("deadline")
        return bool(deadline) and time.monotonic() > deadline

    def release(app, restore=True):
        """待機表示を解く。二度呼んでも害が無い。"""
        if not state.get("writing"):
            return False
        state["writing"] = False
        state["deadline"] = None
        screen.busy_off(app, restore=restore)
        return True

    def give_up(app, deadline=None):
        """待ち時間を過ぎても返ってこないとき、操作だけ返す。

        事件は始めない（書き込みが後から返れば `finish_start` が始める）。
        **押せない画面のまま放置しないこと**だけがここの役目。

        呼ばれる口が2つある。
        `Clock` の予約と、画面を塗り直すたびの点検（`offer`）。
        予約が飛ばないことがあるので、後者が最後の砦。

        予約は取り消さないので、前の書き込みの予約が後の書き込みの最中に届きうる。
        予約は自分の書き込みの期限（`deadline`）を持って来て、いまの期限と違えば何もしない。
        そうしないと、後の書き込みを期限前に解いてしまう。
        点検の口は `overdue` で期限を見ているので、期限を持たずに呼ぶ。
        """
        if deadline is not None and state.get("deadline") != deadline:
            return
        if release(app):
            write("[{}] the material did not come back within {}s; unlocking "
                  "the screen".format(stamp(), LLM_TIMEOUT + BUSY_GRACE))
            screen.say(app, WRITING_SLOW_TEXT)

    def finish_start(app, planned, material, origin=None):
        """書かせ終わってから事件を始める（メインスレッド）。"""
        if origin is not None and origin != (key_of(app), game.area_id(app)):
            release(app)
            write("[{}] the material came back after the player left {!r}; dropping it".format(
                stamp(), origin))
            return
        # 塗り直させない（この直後に事件の文と選択肢を出すので、元の選択肢が一瞬見える）
        release(app, restore=False)
        if case_mod.is_active(current(app)):
            write("[{}] a case started while the material was being written; "
                  "dropping the material".format(stamp()))
            repaint(app, "case already open")
            return
        open_case(app, planned, material)
        repaint(app, "case opened")

    ACTIONS = {"start": start, "accuse": launch, "notebook": open_book,
               "cancel": cancel_accusation, "abandon": abandon}

    def action_for(mark):
        """印から処理を引く。相手ごとの処理は接頭辞で見分けて、その場で作る。"""
        if not mark:
            return None
        if mark in ACTIONS:
            return ACTIONS[mark]
        if mark.startswith(ACCUSE_PREFIX):
            return accuse_action(mark[len(ACCUSE_PREFIX):])
        if mark.startswith(CONFRONT_MARK_PREFIX):
            return confront_action(mark[len(CONFRONT_MARK_PREFIX):])
        return None

    # ================================================================ フック
    # 選択肢の組み直しと押下は包まない。ローダの窓口 `choices`（TECH.md §3.3.14 の宣言型の口）に預ける。
    choices.provide(ctx, screen, refresh=settle_state, claim=claim, offer=offer, labels=OUR_LABELS)

    def toggle_opener(app, on_dismiss):
        hudicons.notify(ICON_KEY, False, playthrough=key_of(app))
        return window.open_window(app, model_of(app), on_dismiss=on_dismiss, write=write)

    # 絵のパスは apply() の間に組む（`ctx.mod_dir` はフックの中では読めない）。
    icon_dir = getattr(ctx, "mod_dir", None) or os.path.dirname(os.path.abspath(__file__))
    hudicons.add(ctx, ICON_KEY, view_toggle.on_press(toggle_opener), order=ICON_ORDER,
                 label=window.TITLE, write=write,
                 images=tuple(os.path.join(icon_dir, name) for name in ICON_FILES))

    # ------------------------------------------------------------ 会話
    def npc_id_of(character):
        return (ui.element_id(frames.attr(character, "id"))
                if character is not None else "")

    #: 会話の相手が入っている属性の心当たり。
    #: `ConversationEndManager.__init__(self, app, in_conversation_id, ...)` なので1つ目が本命（`ui.conversation_partner` の記述より、
    #: 実セーブで確認）。
    PARTNER_ATTRS = ("in_conversation_id", "conversation_id", "character_id")

    def partner_of(manager):
        """閉じた会話の相手の id。分からなければ空文字。

        `frames.attr` は属性が無いと `MISSING`（`'<missing>'` という文字列）を返す。
        そのまま
        id として扱うと「相手が居るが誰とも一致しない」になり、**手がかりが永久に立たなくなる**（この検査を書いていて踏んだ）。
        分からないことは、分かった気にならずに空文字で返す。
        """
        for name in PARTNER_ATTRS:
            value = frames.attr(manager, name)
            if value is None or value == frames.MISSING:
                continue
            found = ui.element_id(value)
            if found and found != frames.MISSING:
                return found
        return ""

    def conversation_note(app, character):
        """会話に差し込む一文と、会話を閉じたときに控えへ入れるもの。

        戻り値は `(差し込む文, 控えるもの)`。控えるものは `{"npc", "hear", "cards"}` で、
        口を閉ざしている相手は文だけ（控えるものは None）。関わりの無い相手は `(None, None)`。

        - 容疑者 … 供述3本を語る。崩れた供述は言い直しのほうを語る。閉じると供述が手帳に入る
        - 施設の主・店の主 … いま聞ける話を語る（`case.offered_by`）。閉じると話が手に入る
        """
        found = current(app)
        if not case_mod.is_active(found):
            return None, None
        npc_id = npc_id_of(character)
        if not npc_id:
            return None, None
        suspect = case_mod.suspect_by_id(found, npc_id)
        if suspect is not None:
            if case_mod.is_silent(found, npc_id, ui.game_day(app)):
                return SILENT_TEXT.format(crime=crime(found)), None
            said = "\n".join(SUSPECT_SAID_TEXT.format(
                label=view_mod.SLOT_LABELS.get(entry["slot"], ""),
                text=entry["retort"] if entry.get("broken") else entry["text"])
                for entry in suspect.get("statements", []))
            return SUSPECT_TEXT.format(crime=crime(found), said=said), \
                {"npc": str(npc_id), "hear": True, "cards": []}
        offered = case_mod.offered_by(found, npc_id)
        if offered:
            return KNOWS_TEXT.format(fact="。また、".join(card["text"].rstrip("。") for card in offered)), \
                {"npc": str(npc_id), "hear": False, "cards": [card["id"] for card in offered]}
        return None, None

    @ctx.wrap("scripts.llm.llm_manager:conversation_starter", required=False)
    def conversation_starter(orig, *args, **kwargs):
        """容疑者と話の持ち主との会話の第一声に、匂わせだけを差し込む。

        渡す messages のコピーだけを書き換える（GAME.md §2.5）。中身は言わせない。
        控えに入れるのは実際に何か尋ねたとき（`brief`）だけにして、会話に入って即抜けるだけで
        話が手に入るのを止める。画面に出たことと控えに入ることが一致する。
        """
        messages = frames.arg(args, kwargs, "messages", 0)
        if not isinstance(messages, list) or not messages:
            return orig(*args, **kwargs)
        app = state.get("app") or ui.find_app()
        character = frames.arg(args, kwargs, "character_instance", 3)
        line, note = (conversation_note(app, character) if app is not None else (None, None))
        if line is None:
            return orig(*args, **kwargs)
        try:
            last = messages[-1]
            if not isinstance(last, dict) or "content" not in last:
                return orig(*args, **kwargs)
            found = current(app)
            if note is None:
                tease = line                                    # 口を閉ざしている
            else:
                tease = (SUSPECT_TEASE_TEXT if note.get("hear") else TEASE_TEXT).format(crime=crime(found))
            replacement = dict(last)
            replacement["content"] = "{}\n{}".format(last["content"], tease)
            args, kwargs, _ = frames.replace_arg(args, kwargs, "messages", 0,
                                                 list(messages[:-1]) + [replacement])
        except Exception:
            ctx.log_exc("city case: cannot brief the conversation")
        return orig(*args, **kwargs)

    def brief(args, kwargs, index, name, where="", character_at=3):
        """`retrieved_knowledge` に、この人物が語ることを足す（ゲーム自身が持つ差し込み口）。

        受け答えを組むときに読まれるので、プレイヤーが直接尋ねたときに効く。
        位置引数の番号は版で動きうるので、キーワードを先に見る（`frames.arg` / `frames.replace_arg`）。
        """
        app = state.get("app") or ui.find_app()
        character = frames.arg(args, kwargs, "character_instance", character_at)
        line, note = (conversation_note(app, character) if app is not None else (None, None))
        if line is None:
            return args, kwargs
        if note is not None:
            # 話し始めた時点で覚えておく。会話が閉じたときに控えへ入れる（判定は「聞きに行った」行動）
            state["asking"] = dict(note, at=time.monotonic())
        args, kwargs, wrote = frames.replace_arg(
            args, kwargs, name, index, _with_line(frames.arg(args, kwargs, name, index), line))
        if wrote:
            write("    briefed {} for {} via {}".format(
                where, npc_id_of(character), "keyword " + name if name in kwargs else "arg[{}]".format(index)))
        else:
            write("    WARN could not brief {}: {} args, kwargs={}".format(where, len(args), sorted(kwargs)))
        return args, kwargs

    def _with_line(value, line):
        """知識の入れ物に1行足す。文字列でも配列でも受ける。"""
        if isinstance(value, (list, tuple)):
            return list(value) + [line]
        if isinstance(value, str):
            return (value + "\n" + line) if value.strip() else line
        return line

    #: `retrieved_knowledge` の位置（リコンの署名。0 起点）。
    KNOWLEDGE_AT = {
        "conversation_facilitator": 11,
        "conversation_facilitator_after_retrieval": 10,
    }

    @ctx.wrap("scripts.llm.llm_manager:conversation_facilitator",
              required=False)
    def conversation_facilitator(orig, *args, **kwargs):
        try:
            args, kwargs = brief(args, kwargs,
                                 KNOWLEDGE_AT["conversation_facilitator"],
                                 "retrieved_knowledge", "facilitator")
        except Exception:
            ctx.log_exc("city case: cannot brief the witness (facilitator)")
        return orig(*args, **kwargs)

    @ctx.wrap("scripts.llm.llm_manager:conversation_facilitator_after_retrieval",
              required=False)
    def conversation_facilitator_after_retrieval(orig, *args, **kwargs):
        try:
            args, kwargs = brief(
                args, kwargs,
                KNOWLEDGE_AT["conversation_facilitator_after_retrieval"],
                "retrieved_knowledge", "after_retrieval")
        except Exception:
            ctx.log_exc("city case: cannot brief the witness (retrieval)")
        return orig(*args, **kwargs)

    # ------------------------------------------------------------------
    # 聞き込み中にどの経路が実際に走るのかを計測する自由入力で尋ねても知識が届かなかった（実機）。
    # フックは全部解決しているので、
    # 「呼ばれていない」か「引数の並びが違う」のどちらか。
    # 推測で当てにいかず、1回で確定させる。
    # 候補は会話まわりの LLM 入口すべて（リコンの署名より）。
    # 聞き込みの最中だけ、呼ばれた名前と引数の形を残す。
    # ------------------------------------------------------------------
    def watch(name):
        @ctx.wrap("scripts.llm.llm_manager:" + name, required=False)
        def watcher(orig, *args, **kwargs):
            try:
                app = state.get("app") or ui.find_app()
                if app is not None and case_mod.is_active(current(app)):
                    write("    [conv] {}({} args{})".format(
                        name, len(args),
                        ", kwargs=" + str(sorted(kwargs)) if kwargs else ""))
                    for index, value in enumerate(args):
                        if isinstance(value, str) and len(value) > 12:
                            write("        arg[{}] str: {}".format(
                                index, frames.repr_value(value)))
            except Exception:
                ctx.log_exc("city case: conversation watch failed")
            return orig(*args, **kwargs)
        return watcher

    if WATCH_CONVERSATION:
        for _name in CONVERSATION_ENTRIES:
            watch(_name)

    def finish_asking(app, partner=None):
        """会話が閉じた後に、聞いた供述と手に入れた話を控えに入れて画面に出す。

        閉じた会話が、印を付けた会話と同じものかを確かめる（相手の id と、印の古さ）。
        印は LLM の呼び出しで立つが、会話が閉じられずに終わることがある。
        """
        asking = state.get("asking")
        if not asking:
            return
        if partner and str(partner) != str(asking.get("npc")):
            write("    [conv] conversation with {} closed, but the note is for {}; leaving it".format(
                partner, asking.get("npc")))
            return
        state["asking"] = None
        if time.monotonic() - asking.get("at", 0) > ASK_TTL:
            write("    [conv] dropping a stale note for {}".format(asking.get("npc")))
            return
        found = current(app)
        if not case_mod.is_active(found):
            return
        changed = False
        npc_id = asking.get("npc")
        if asking.get("hear") and case_mod.hear(found, npc_id):
            changed = True
            suspect = case_mod.suspect_by_id(found, npc_id)
            write("[{}] heard {} ({})".format(stamp(), npc_id, game.name_of(app, npc_id)))
            screen.say(app, HEARD_TEXT.format(name=game.name_of(app, npc_id)))
            for entry in suspect.get("statements", []):
                screen.say(app, HEARD_LINE_TEXT.format(
                    label=view_mod.SLOT_LABELS.get(entry["slot"], ""), text=quoted(entry["text"])))
        for card_id in asking.get("cards") or []:
            if case_mod.obtain(found, card_id):
                changed = True
                card = case_mod.card_by_id(found, card_id)
                write("[{}] obtained {} from {}".format(stamp(), card_id, npc_id))
                screen.say(app, GAINED_TEXT.format(source=card.get("source", ""), text=card.get("text", "")))
        if changed:
            store(app)
            noted(app)
            repaint(app, "notebook changed")

    def conversation_end(call):
        """会話が閉じたら、分かったことを出す（「会話を終了する」の後。ローダの窓口 `talks` の END）。

        判定は会話の中身ではなく「聞きに行った」という行動で済んでいるので、
        ここでは**残っている announcement を流すだけ**。
        相手はマネージャの属性から読む（`partner_of`。窓口の `call.partner` は読む所が違う）。
        """
        try:
            if state.get("asking"):
                app = call.app
                partner = partner_of(call.obj)
                # 会話の後始末（テキストの流し込み・要約）と噛み合わないよう、
                # 手が空いてから出す。
                # **要約の流し込み中に `add_text` するとこちらの出力が押し流される**（`300_` の実測。
                # `ui.when_idle`）。
                # `Clock` の無い環境（`tools/` のオフライン検証）では予約が効かないので、
                # その場で出す。
                # **出さないより出すほうがよい**（何が分かったのかが消えてしまう）。
                # `finish_asking` は二度呼んでも何もしないので、
                # 取りこぼしも二重出力も起きない。
                if has_clock():
                    screen.when_idle(app, lambda: finish_asking(app, partner))
                else:
                    finish_asking(app, partner)
        except Exception:
            ctx.log_exc("city case: cannot close the interview")

    talks.on(ctx.mod_name or "902_city_case", ctx, (talks.END,), after=conversation_end, write=write)

    ctx.log("city case: start at {} reward={} arrest={} suspects={} deadline={} log={}"
            .format(START_FACILITY_TYPE, REWARD_GOLD, ARREST_CULPRIT,
                    SUSPECT_COUNT, DEADLINE_DAYS, log_path))


# --------------------------------------------------------------------------
#: 同梱の材料（最後の受け皿）。
#: 事件の材料は `patterns/*.json` から読む（そちらを足せば事件の幅が増える）。
#: ここに置いてあるのは、そのファイルが無い・壊れている・全部弾かれたときに使う最小限の一組。
#: 読めなかった束だけがこれで埋まるので、増やすのは `patterns/` のほう。
#: 下地の人物の名前と profile は特徴に触れない書き方にする（特徴は事件ごとに振る）。
#: 名前に `"` などファイル名に使えない文字を入れないこと（`110_` の対象）。
BUILT_IN = {
    "incidents": [
        {
            "id": "theft",
            "noun": "盗み",
            "premise": "「この町で盗みが続いている。誰がやっているのか、調べてほしい」",
            "brief": "夜ごと家々や店から物が持ち去られている",
            "targets": []
        }
    ],
    "axes": [
        {
            "id": "build",
            "label": "build",
            "values": [
                {
                    "id": "large",
                    "word": "大柄な",
                    "fact": "犯人は大柄だった",
                    "hints": [
                        "大柄",
                        "大きな",
                        "大きい",
                        "がっしり",
                        "大男",
                        "上背",
                        "体格のいい",
                        "屈強"
                    ],
                    "look": "large heavy build"
                },
                {
                    "id": "small",
                    "word": "小柄な",
                    "fact": "犯人は小柄だった",
                    "hints": [
                        "小柄",
                        "小さな",
                        "小さい",
                        "華奢",
                        "痩せ",
                        "細身"
                    ],
                    "look": "small slender build"
                }
            ]
        },
        {
            "id": "hair",
            "label": "hair",
            "values": [
                {
                    "id": "dark",
                    "word": "黒髪の",
                    "fact": "犯人の髪は黒かった",
                    "hints": [
                        "黒髪",
                        "黒い髪",
                        "黒っぽい髪",
                        "暗い色の髪"
                    ],
                    "look": "black hair"
                },
                {
                    "id": "light",
                    "word": "色の淡い髪の",
                    "fact": "犯人の髪は色が淡かった",
                    "hints": [
                        "色の淡い髪",
                        "淡い髪",
                        "明るい髪",
                        "明るい色の髪",
                        "金髪",
                        "白っぽい髪",
                        "薄い色の髪"
                    ],
                    "look": "pale blond hair"
                }
            ]
        }
    ],
    "nights": [
        {"id": "early", "word": "早じまい",
         "fact": "あの日は日暮れ前に{place}を閉めた。夜は誰も入れていない",
         "hints": ["日暮れ前に", "早じまい", "早く閉め", "夜は誰も"]},
        {"id": "brawl", "word": "騒ぎ",
         "fact": "あの晩は遅くに{place}で大きな騒ぎがあった。居合わせた者なら忘れるはずがない",
         "hints": ["騒ぎ", "騒動", "揉め事"]}
    ],
    "stays": [
        {"id": "dusk", "claim": "その晩は日暮れ前に{place}へ寄って、すぐに帰った",
         "fits": ["early", "brawl"], "hints": ["日暮れ前", "すぐに帰", "すぐ帰"]},
        {"id": "quiet", "claim": "その晩は夜更けまで{place}に居た。静かな晩で、変わったことは何も無かった",
         "fits": [], "hints": ["静かな晩", "何も無かった", "変わったことは"]},
        {"id": "saw", "claim": "その晩は{place}に居て、あの騒ぎを間近で見た",
         "fits": ["brawl"], "hints": ["騒ぎを", "騒動を", "間近で見"]}
    ],
    "talk": {
        "deny_tie": ["{victim}とは口をきいたことも無い"],
        "deny_means": ["{item}なんて持っていない。ここ何年も手にしていない"],
        "ties": [
            {"id": "debt", "fact": "{name}は{victim}に金を借りていて、返すよう迫られていた",
             "hints": ["借り", "返す"]},
            {"id": "quarrel", "fact": "{name}は少し前に、{victim}と激しく言い争っていた",
             "hints": ["言い争", "口論"]},
            {"id": "grudge", "fact": "{name}は身内のことで{victim}を恨んでいた", "hints": ["恨", "身内"]}
        ],
        "seen": ["{name}が{item}を抱えて歩いているのを見た"],
        "sale": ["{item}は少し前に一つ出たきりだ。受け取っていったのは{trait}者だった"],
        "secrets": {
            "place": [{"id": "hide", "retort": "……取り立てから隠れていた。居場所を知られたくなかった"}],
            "tie": [{"id": "fear", "retort": "……関わりはあった。言えば疑われると思って黙っていた"}],
            "means": [{"id": "errand", "retort": "……頼まれて運んだだけだ。何に使うのかは聞いていない"}]
        },
        "evasions": {
            "place": ["……ひとりで歩いていただけだ。誰にも会っていない"],
            "tie": ["……恨みはあった。だが、それとこれとは別の話だ"],
            "means": ["……手に入れはした。だが使ってはいない"]
        },
        "lead": ["それより、調べるべき相手は別に居る。{fact}"],
        "confess": ["……もういい。やったのは自分だ"],
        "miss": ["それが何だというんだ"],
        "silent": ["もう話すことは無い。帰ってくれ"]
    },
    "cast": [
        {
            "name": "運び屋のガレス",
            "sex": "man",
            "category": "middle-aged man",
            "job": "adventure",
            "profile": "荷運びで日銭を稼ぐ男。人の出入りを誰よりも見ている。",
            "personality": "口は軽いが、肝心なことは言わない。金の話には目の色を変える。",
            "look": "worn cloak, carrying strap, dim alley background"
        },
        {
            "name": "代書屋のイーサン",
            "sex": "man",
            "category": "young man",
            "job": "adventure",
            "profile": "代書きで日銭を稼ぐ若者。誰の用件も引き受けるので町中の事情に詳しい。",
            "personality": "愛想はいいが、他人の秘密を売ることに罪悪感が無い。",
            "look": "ink-stained fingers, threadbare coat, town street background"
        },
        {
            "name": "流れ者のミレイユ",
            "sex": "woman",
            "category": "young woman",
            "job": "adventure",
            "profile": "少し前に流れ着いた女。何をして暮らしているのか誰も知らない。",
            "personality": "問われたことにしか答えない。目を合わせようとしない。",
            "look": "hooded dark cloak, single travel bag, quiet expression"
        },
        {
            "name": "酒場の常連ドルフ",
            "sex": "man",
            "category": "middle-aged man",
            "job": "adventure",
            "profile": "毎晩どこかの酒場に居る男。仕事をしているところを見た者がいない。",
            "personality": "話し好きで、聞かれてもいないことまで喋る。半分は出鱈目。",
            "look": "ruddy face, disheveled jacket, holding a cup, tavern background"
        },
        {
            "name": "石工のハルカ",
            "sex": "woman",
            "category": "young woman",
            "job": "adventure",
            "profile": "石を刻んで暮らす女。夜遅くまで槌を振るっていることが多い。",
            "personality": "無駄口を叩かない。訊かれたことには正確に答える。",
            "look": "stone dust on apron, tied-back hair, workshop background"
        },
        {
            "name": "薬売りのコルム",
            "sex": "man",
            "category": "middle-aged man",
            "job": "adventure",
            "profile": "町から町へ薬を売り歩く男。この町には数日前に着いたばかり。",
            "personality": "如才ないが、値段の話になると急に細かくなる。",
            "look": "leather satchel, many small bottles, market background"
        },
        {
            "name": "門番あがりのノラ",
            "sex": "woman",
            "category": "middle-aged woman",
            "job": "adventure",
            "profile": "かつて門番を務めていた女。いまは日雇いで食いつないでいる。",
            "personality": "疑り深い。人を値踏みするような目で見る。",
            "look": "old leather guard armor, weathered face, gate background"
        },
        {
            "name": "荷馬車の御者ジン",
            "sex": "man",
            "category": "young man",
            "job": "adventure",
            "profile": "荷馬車を駆って近隣を回る若者。町の外の話をよく知っている。",
            "personality": "せっかちで、話の途中で結論を急ぐ。",
            "look": "travel-worn coat, reins in hand, stable background"
        }
    ]
}

#: 性別の語。
#: 引く軸ではない（人物に付いてくる）。
SEX_WORDS = {"man": "男", "woman": "女"}
