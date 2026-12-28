# -*- coding: utf-8 -*-
"""世界に居る人物との「対決」の進行を、MOD どうしで分け合う窓口。TECH.md §3.3.50。

かつての仲間や雇われた冒険者が刺客として来る（`339_`）・追手として来る（`336_`）・ライバルが止めに来る（`354_`）は、
どれも「呼び止める → 選ぶ → 会話を閉じる → 戦う → 決着」と進む。
同じ流れを MOD ごとに書くと、立ち絵の片付け・手配度の戻し・体力の戻しのどれかが抜けるので、進行はここが受け持ち、
MOD は「誰が、なぜ来て、どう終わるか」だけを渡す。

    showdown.install(ctx, write)                         # apply() の中
    showdown.provide(owner, ctx, story)                  # story は Story の子の実体
    showdown.launch(app, owner, npc_id, data, …)         # 着いた所で呼び止める。手が空くのを待って始める
    showdown.active(app)                                 # いま進んでいる対決の行 / None
    showdown.engaged(app)                                # 対決が進んでいるか、呼び止めを待っているか

対決の行（`row`）は `state/showdowns/<世界>×<主人公>.json` に控えるので、会話や戦闘の途中で閉じても続きから進む。

| 鍵 | |
|---|---|
| `owner` / `npc` / `name` | 持ち主・相手の id・相手の名前 |
| `phase` | `talk`（会話の中）/ `fight`（戦っている） |
| `data` | 持ち主の控え（JSON にできる辞書）。変えたら `showdown.save(app)` |
| `react` | 仲間の反応。None（聞いていない）/ `asking` / `[{"id", "act", "line"}]` |
| `fight` | 戦う前の値（手配度・体力）。決着で戻す |

仲間の反応:

- 選択肢を選ぶ前に、1回の LLM リクエストで同行者の全員分を決め、台詞つきで見せる
- できることは人物ごとに決まる。納得している・まだ話していない仲間は共に戦うだけ。
  不服の仲間は離脱まで、強盗か殺しで不服なら敵対まで（敵対は1人まで）。
  対決の場で初めて罪を知った仲間は離脱まで。不満を持たない人物（`bonds.exempt`）は共に戦うだけ
- 答えが無ければ共に戦う
- 離脱と敵対は、会話を閉じたところで起きる（会話の間はまだパーティに居る）
- どこまで許すかは `declare_mode` を置いた MOD の設定が決める（`off` / `leave` / `turn`）

戦闘は、ゲームが特定の人物と戦うときと同じ `BattleStartManager(app, "specific", [id, …])`。
ゲームは街での戦闘を衛兵との戦闘として扱い、勝っても逃げても手配度を 10 下げるので、戦う前の値へ戻す。
"""
import json
import random
import re
import sys
import threading
import time

from . import _rewind, absences, arrivals, battles, bonds, choices, combat, crimes, defeat, frames, i18n, llm, modfacility
from . import modnpc, npcs, prompts, state, ui, window_entries, window_put

t = i18n.translator(__file__)

STATE_DIRNAME = "showdowns"
STORE_ATTR = "_instantale_showdowns_store"
_KEY_OVERRIDE_ATTR = "_instantale_showdowns_key_override"
_WINDOW_ATTR = "_instantale_showdown"
OWNER = choices.LOADER_OWNER_PREFIX + "showdown"

TALK = "talk"
FIGHT = "fight"
ASKING = "asking"
STAY, LEAVE, TURN = "stay", "leave", "turn"
MODES = ("off", LEAVE, TURN)

CLAIM_PRIORITY = 60             # 刺客との会話（50）より先に見る
IDLE_TIMEOUT = 60.0
#: 相手の第一声を待つ上限（秒）。初めて会う相手は立ち絵の生成も待つので長い。先に切れると、仲間の台詞が第一声より前に出る。
OPENING_TIMEOUT = 180.0
OPENING_TTL = 120.0
REACT_TIMEOUT = 60.0
SPEAK_TIMEOUT = 40.0
REACT_MANAGER = "mod_showdown_companions"
SPEAK_MANAGER = "mod_showdown_line"
BATTLE_CLS = "BattleStartManager"
SPECIFIC_ENEMY = "specific"
SUMMARY_MANAGER = "guard_battle_summarizer"
#: 敵対した仲間を負かしたときに休ませる日数。
TURNED_REST_DAYS = 90
HP_FIELDS = ("max_hp", "original_max_hp")

FIGHT_LABEL = i18n.mark("受けて立つ")
WAIT_LABEL = i18n.mark("（仲間たちの様子をうかがっている）")
FIGHT_CHOICE = i18n.mark("{name}との対決を受けて立つ")
END_BODY = i18n.mark("話を終え、{name}と向き合う")
LEFT_TEXT = i18n.mark("{name}はパーティを離れた。")
TURNED_TEXT = i18n.mark("{name}は{foe}の側に付いた。")
TURNED_SPARED = i18n.mark("{name}は倒れた{player}にとどめを刺さず、去っていった。")
SUMMARY_LINES = (
    ("プレイヤーキャラはこのエリアで犯罪者として指名手配されている。",
     i18n.mark("プレイヤーキャラは{name}に行く手を阻まれた。{reason}")),
    ("先ほど衛兵に発見されて戦闘が始まり、そして終了した。",
     i18n.mark("先ほど{name}との対決を受けて立って戦闘が始まり、そして終了した。")))
SUMMARY_SPARED = i18n.mark("戦闘はプレイヤーキャラの負けで終わった。プレイヤーキャラは打ち倒されて動けないが、"
                           "とどめは刺されておらず、生きている。死んだとは書かないこと。")
SUMMARY_BEATEN = i18n.mark("{name}は打ち倒されたが、死んではいない。死んだとは書かないこと。")
SUMMARY_SLAIN = i18n.mark("{name}はこの戦いで命を落とした。")
#: 1手の地の文を結果に合わせて書き直すリクエスト。体力が尽きた人物を「死亡」と渡してくる。
REWRITE_MANAGER = "referee_npc_rewrite"
#: 自由入力の判定のリクエスト（docs/game/conversation.md。綴りはゲームのまま）。
FREE_MANAGERS = ("master_ai_facilitator", "master_ai_facilitator_from_conversation",
                 "master_ai_facilitator_in_quest", "master_ai_faciltiator_from_conversation_in_quest")
#: 自由入力の判定の、人物をパーティに入れる操作（`target` が人物の名前）。
JOIN_STEP = "join_to_player_party"
#: 自由入力の行動が終わるのを待つ上限（秒）。
FREE_TIMEOUT = 120.0
#: 相手（`{name}`）と主人公の「死亡」の文型。言語ごとに (相手, 主人公, 倒れただけだと伝える言い方)。
DIED_PATTERNS = {
    "ja": (r"(「{name}」)が死亡", r"('{player}')が死亡", r"\1が戦闘不能（倒れて動けないだけで、死んではいない）"),
    "en": (r"(「{name}」 of [^'\"]*?) died", r"(You) died", r"\1 collapsed, unable to fight on (alive, not dead)"),
}
WHY_LEFT = i18n.mark("{foe}が{player}の前に立ちはだかった場で、これ以上は共に行けないと決めた")
WHY_TURNED = i18n.mark("{foe}が{player}の前に立ちはだかった場で、{player}を止める側に立つと決めた")
PLAYER_FALLBACK = i18n.mark("旅人")

REACT_PROMPT = i18n.mark(
    "あなたはRPGの登場人物たちの反応を決める係です。\n"
    "【状況】\n{situation}\n\n"
    "【{player}に同行している仲間】\n{members}\n\n"
    "それぞれの仲間がこの場でどうするかを、その人物の性格と、{player}への気持ちに照らして決めてください。\n"
    "act は、その仲間に許された行動の中から1つ選ぶこと。\n"
    "- stay: {player}と共に戦う\n"
    "- leave: {player}の元を離れ、戦いには加わらない\n"
    "- turn: {foe}の側に付き、{player}と戦う\n"
    "不服のままの仲間は、許せない気持ちと{player}への情のどちらが強いかで決めること。"
    "情が勝るなら stay、許せない気持ちが勝るなら leave、{foe}に加勢してでも止めたいとまで思うなら turn。\n"
    "納得している仲間は stay にすること。\n"
    "line は、その行動を選んだ人物が口にする台詞。50文字以内で口調に合わせ、「」や名前は付けない。\n"
    "id は書かれているとおりに写し、全員分を1人1件ずつ答えること。")
MEMBER_LINES = i18n.mark(
    "id: {id}\n名前: {name}\n性格: {personality}\n口調: {speech}\n{player}への好感度: {affinity}\n"
    "許された行動: {acts}{views}{crimes}")
MEMBER_VIEW = i18n.mark("\n{player}の行いについて前に話した時の言葉: 「{words}」（{view}）")
VIEW_WORDS = {bonds.ACCEPT: i18n.mark("納得している"), bonds.RESENT: i18n.mark("不服のまま")}
MEMBER_CRIMES = i18n.mark("\n知っている{player}の行い:\n{crimes}")
SPEAK_PROMPT = i18n.mark(
    "あなたはRPGの登場人物「{name}」です。次の場面で{name}が口にする台詞を1つ書いてください。\n"
    "【人物像】\n{profile}\n性格: {personality}\n口調: {speech}\n{player}への好感度: {affinity}（0 が何とも思っていない、マイナスは嫌い）\n"
    "{extra}\n【場面】\n{scene}\n\n"
    "80文字以内で、性格と口調に合わせること。「」や発言者名は付けないこと。場面に書かれた結末を変えないこと。")

_stores = state.SysWorldStore(STORE_ATTR, STATE_DIRNAME, _KEY_OVERRIDE_ATTR)
_RNG = random.Random()


def _window():
    return state.process_store(_WINDOW_ATTR, {"stories": {}, "modes": {}, "errors": [], "asking": set(),
                                              "waiting": None, "closing": False, "tools": None, "enemy": None})


class Story(object):
    """対決の1種類の筋。持ち主が子を作り、要る所だけ書き替える。`row` は対決の行。"""

    #: 負かした相手を休ませる日数（0 なら休ませない）。
    rest_days = 90
    #: 相手の体力・手配度・決着を持ち主が自分で受け持つか（`339_` が作る刺客）。
    #: 真なら、ここが受け持つのは呼び止め・仲間の反応・会話を閉じる所・敵対した仲間だけ。
    own_battle = False

    def opening(self, app, row, lang):
        """相手が呼び止める第一声のプロンプト（会話の記法の1行）。"""
        raise NotImplementedError

    def note(self, app, row, lang):
        """相手との会話に足す文。"""
        return ""

    def situation(self, app, row, lang):
        """仲間の反応を決めるプロンプトの【状況】。"""
        return self.note(app, row, lang)

    def reason(self, app, row, lang):
        """戦闘の締めの要約に入れる、相手が来た理由の1文。"""
        return ""

    def options(self, app, row):
        """選択肢 `[(文言, fn(app, row))]`。`fight` を含める。"""
        return [(t(FIGHT_LABEL), fight)]

    def started(self, app, row):
        """会話を始めた。"""

    def allowed(self, app, row, npc_id):
        """その仲間に許す行動を足す（`LEAVE` / `TURN` の並び）。勢力の刺客の側に属する仲間など。"""
        return ()

    def scale(self, app, row):
        """`(体力の率, 一撃の率)`（％）。相手の装備の分を補う。"""
        return 100, 100

    def slays(self, app, row):
        """相手の体力が尽きたら、そのまま死ぬか。真なら休ませず、死亡の印を残す（命を懸けた対決）。敵に回った仲間は死なない。"""
        return False

    def won(self, app, row):
        """主人公が勝った（相手はもう休みに入っている。`slays` なら死んでいる）。"""

    def escaped(self, app, row):
        """主人公が逃げた。相手を倒した後、敵に回った仲間に負けて生き延びたときも呼ぶ。"""

    def spares(self, app, row):
        """いま主人公が負けたら生き延びるか（地の文に「死亡」と書かせないため、戦っている間に尋ねる）。"""
        return False

    def lost(self, app, row):
        """主人公が相手に負けた。None ならゲームオーバー。`{"text", "then"}` なら生き延びる。"""
        return None


def provide(owner, ctx, story):
    """対決の筋を登録する。同じ持ち主の登録は差し替える。"""
    window_put(_window()["stories"], owner, (ctx, story))


def declare_mode(owner, ctx, fn):
    """仲間の反応をどこまで許すか（`off` / `leave` / `turn`）を答える関数を登録する。"""
    window_put(_window()["modes"], owner, (ctx, fn))


def mode():
    """いまの設定。誰も置いていなければ `turn`。"""
    for _owner, (_ctx, fn) in window_entries(_window()["modes"], newest_first=True):
        try:
            value = fn()
        except Exception:
            continue
        if value in MODES:
            return value
    return TURN


def _story(owner):
    for name, (_ctx, story) in window_entries(_window()["stories"]):
        if name == str(owner):
            return story
    return None


def active(app):
    """いま進んでいる対決の行（控えそのもの）。無ければ None。"""
    _key, bucket = _stores.bucket(app)
    row = bucket.get("active") if bucket else None
    return row if isinstance(row, dict) and _story(row.get("owner")) is not None else None


def engaged(app):
    """対決が進んでいるか、呼び止めを待っているか。真の間は `launch` しても入らない。

    `launch` の偽は「その人物では始められない」のこともあるので、相手を選ぶ前にこちらで確かめ、真ならその回を見送る。
    """
    waiting = _window()["waiting"]
    return active(app) is not None or (waiting is not None and time.monotonic() - waiting < IDLE_TIMEOUT + 10)


def save(app):
    key, bucket = _stores.bucket(app)
    if key is not None:
        _rewind.save(_stores, key)


def _put(app, row):
    key, bucket = _stores.bucket(app)
    if key is None:
        return False
    store = _stores.store()
    with store.lock:
        bucket["active"] = row
        _rewind.save(_stores, key)
    return True


def finish(app):
    """対決を終える（控えを消す）。"""
    _put(app, None)


def player_name(app, lang=None):
    return ui.player_name(app, t(PLAYER_FALLBACK, _lang=lang or llm.prompt_language()))


# ============================================================ 強さ
def strength_of(app, npc_id):
    """人物の今の強さ `{"level", "scores"}`。読めなければ None。`match_strength` の `start` に渡す。"""
    found = ui.character_of(app, npc_id)
    level, scores = getattr(found, "experience_level", None), getattr(found, "original_ability_scores", None)
    if not isinstance(scores, dict) or not scores:
        scores = getattr(found, "ability_scores", None)
    if not frames.is_number(level) or not isinstance(scores, dict) or not scores:
        return None
    return {"level": int(level), "scores": dict(scores)}


def match_strength(app, npc_id, share=1.0, start=None):
    """人物のレベルと能力値を主人公に寄せて育てる。変わったら `(前のLv, 後のLv)`、変わらなければ None。

    主人公より高ければ下げない。能力値は全部に同じ倍率を掛け、得意と不得意の形を保つ。
    `share` は差をどれだけ埋めるか（1.0 で全部）。
    少しずつ何度も育てるなら、始めた時の強さ（`strength_of`）を `start` に渡し、`share` を始めた時からの割合にする。
    今の値から毎回足すと、能力値の伸びが丸めで消える。
    体力と攻撃力・魔力はゲームの式（docs/game/battle.md）で組み直す。
    """
    found, player = ui.character_of(app, npc_id), getattr(app, "player", None)
    now, goal, mine = strength_of(app, npc_id), getattr(player, "experience_level", None), getattr(player, "ability_scores", None)
    if now is None or not frames.is_number(goal) or not isinstance(mine, dict):
        return None
    level, held = now["level"], now["scores"]
    begun, base = (start["level"], start["scores"]) if start else (level, held)
    theirs, ours = _average(base), _average(mine)
    share = max(0.0, min(1.0, float(share)))
    after = level
    if goal > begun:
        step = int(round((goal - begun) * share))
        after = max(level, min(int(goal), begun + (step if start else max(1, step))))
    # 丸めの端数で毎回少しずつ伸びないよう、わずかな差は揃っているとみなす
    factor = 1.0 + (ours / theirs - 1.0) * share if theirs > 0 and ours > theirs * 1.02 else 1.0
    scores = dict(held)
    if factor > 1.0:
        for name, value in base.items():
            if frames.is_number(value) and frames.is_number(held.get(name, 0)):
                scores[name] = max(held.get(name, 0), int(round(value * factor)))
    if after == level and scores == held:
        return None
    found.experience_level = after
    found.original_ability_scores = dict(scores)
    found.ability_scores = dict(scores)
    rate = (after + 5) / 5.0
    top = max(1, int(round(scores.get("constitution", 10) * 4 * rate)))
    found.original_max_hp = found.max_hp = found.current_hp = top
    found.attack_power = int(round(scores.get("strength", 10) * rate))
    found.magic_power = int(round(scores.get("intelligence", 10) * rate))
    return level, after


def last_character(app):
    """世界に居る人物の id のうち、いちばん大きい番号（ゲームは番号を順に振る）。読めなければ None。"""
    people = getattr(getattr(app, "world", None), "characters", None)
    numbers = [int(npc_id) for npc_id in list(people) if str(npc_id).isdigit()] if isinstance(people, dict) else []
    return max(numbers) if numbers else None


def _average(scores):
    values = [value for value in scores.values() if frames.is_number(value)]
    return sum(values) / float(len(values)) if values else 0.0


# ============================================================ 進行（MOD から呼ぶ）
def launch(app, owner, npc_id, data=None, *, appear="", priority=20, cancel_if=None):
    """手が空くのを待って、`npc_id` に呼び止めさせる。待ちに入れたら True。

    `appear` は呼び止める直前に物語欄へ出す行。`cancel_if()` は取りやめる理由（文字列）か None。
    取りやめたら何も控えない（次の機会に `launch` し直す）。待つ間に別のセーブを読み込んだときも取りやめる。
    待ちに入れても始まるとは限らないので、「来た」と数える処理は `Story.started` に書く。
    """
    tools = _window()["tools"]
    if tools is None:
        return False
    return tools.launch(app, owner, str(npc_id), dict(data or {}), appear, priority, cancel_if)


def fight(app, row=None):
    """会話を閉じて戦いに入る（選択肢の処理から呼ぶ）。"""
    _window()["tools"].fight(app)


def close(app, then=None, *, end_text=None, moves_on=False):
    """会話を閉じ、仲間の離脱を起こしてから `then(app)` を呼ぶ。戦わずに終わる選択肢の処理から呼ぶ。

    `then` を呼ぶ前に対決の控えは消える。
    `then` が次の場面（裁判など）へ進めるなら `moves_on` を真にする。偽なら、最後に元の選択肢を描き直す。
    """
    _window()["tools"].close(app, then, end_text, moves_on)


def say(app, text):
    _window()["tools"].screen.say(app, text)


def speak(app, npc_id, scene, *, extra=""):
    """場面に合う台詞を1つ、その人物として LLM に書かせて物語欄に出す。書いた台詞を返す（書けなければ ""）。

    LLM を待つので、待機表示を出した処理の中（`run` に渡した関数など）から呼ぶ。`scene` はプロンプトの言語の文。
    """
    changed = state.other_save(app)
    line = compose(app, npc_id, scene, extra=extra)
    if changed():
        return ""
    if line:
        say(app, bonds.spoken(app, npc_id, line))
    return line


def compose(app, npc_id, scene, *, extra=""):
    """`speak` の台詞を書かせるだけで、画面には出さない（LLM を待つ）。書けなければ ""。"""
    return _window()["tools"].compose(app, str(npc_id), scene, extra)


def party_factor(app, percent):
    """主人公の仲間1人につき `percent`％ ずつ、1人で来た相手の体力を増やす倍率。"""
    return 1.0 + len(bonds.party(app)) * max(0, percent) / 100.0


def run(app, label, fn, then=None):
    """選択肢の処理のうち LLM を待つものを、待機表示を出してゲームの別スレッドで走らせる。

    次の場面（裁判など）へ進めるなら、始める処理を `then(app)` に渡す。`fn` の後、待機表示を解いてから呼び、元の選択肢は描き直さない
    （`fn` の中で始めると、始めた場面の後ろで元の選択肢が押せる状態に戻る）。
    `fn` が例外で終わったとき・その間に別のセーブを読み込んだときは呼ばない。
    """
    _window()["tools"].run(app, label, fn, then)


def later(app, label, fn, then=None):
    """手が空くのを待ってから `run` する（戦闘の終わりの処理の中から呼ぶ）。待つ間に別のセーブを読み込んだら取りやめる。"""
    changed = state.other_save(app)
    _window()["tools"].screen.when_idle(app, lambda: None if changed() else run(app, label, fn, then),
                                        cancel_if=changed, proceed_on_timeout=True, tag="showdown")


def _undo(bucket, day):
    """`day` より後に始まった対決を外す。変えたら真。"""
    row = bucket.get("active")
    if not isinstance(row, dict) or not _rewind.later(row.get("day"), day):
        return False
    bucket["active"] = None
    return True


def install(ctx, write=None):
    """進行の部品を今の世代に立てる。何本の MOD が呼んでもよい。"""
    if callable(getattr(ctx, "logger", None)):
        write = ctx.logger("showdown.log")
    _stores.bind(ctx, write)
    _rewind.watch(ctx, _stores, _undo, write)
    absences.install(ctx, write)
    bonds.install(ctx, write)
    window = _window()
    if window["tools"] is not None and getattr(window["tools"], "ctx", None) is ctx:
        return
    known = window["tools"]
    if known is not None and getattr(known, "generation", None) == getattr(ctx, "generation", object()):
        return
    window["tools"] = _Tools(ctx, write)


class _Tools(object):
    def __init__(self, ctx, write):
        self.ctx = ctx
        self.generation = getattr(ctx, "generation", None)
        self.write = write or (lambda text: None)
        self.screen = ui.Screen(ctx, self.write, tag="showdown")
        arrivals.install(ctx, write)
        arrivals.install_opening(ctx, write)
        defeat.install(ctx)
        modnpc.install(ctx, write=write)
        modnpc.register(OWNER, modnpc.ANY, notes=self.notes, write=write)
        choices.provide(ctx, self.screen, claim=self.claim, after=self.cover, priority=CLAIM_PRIORITY, owner=OWNER)
        battles.on(OWNER, ctx, (battles.BUILD,), after=self.battle_built, write=write)
        battles.on(OWNER, ctx, (battles.END_NORMAL, battles.END_FREE), before=self.battle_ending,
                   after=self.battle_ended, write=write)
        battles.on(OWNER, ctx, (battles.ACTION,), before=self.watch_enemy, write=write)
        self.save_soon = ui.saver(ctx, self.write, "showdown")
        defeat.declare(OWNER, ctx, self.fallen)
        combat.declare_enemy(combat.ENEMY_HP, self.enemy_hp, owner=OWNER, write=write)
        combat.declare_enemy(combat.ENEMY_DAMAGE, self.enemy_damage, owner=OWNER, write=write)
        summary = prompts.window(OWNER, ctx, SUMMARY_MANAGER, write=write, late=True)
        summary.edit(self.rewrite_summary)
        prompts.window(OWNER, ctx, REWRITE_MANAGER, write=write, late=True).edit(self.rewrite_fall)
        prompts.window(OWNER, ctx, FREE_MANAGERS, write=write).answer(self.take_over)
        arrivals.on(OWNER, ctx, (arrivals.FACILITY,), before=self.arriving, write=write)

    # -------------------------------------------------- 呼び止める
    def arriving(self, call):
        """施設を移るとき、会話も戦闘も無いのに残っている控えを捨てる（自由入力で会話が閉じた後など）。"""
        app, row = call.app, active(call.app)
        if row is not None and not getattr(app, "in_battle", None) and not getattr(app, "in_conversation", None):
            self.write("showdown: {} dropped (no talk and no battle)".format(row.get("npc")))
            finish(app)

    def launch(self, app, owner, npc_id, data, appear, priority, cancel_if):
        window = _window()
        if engaged(app):
            return False
        story, manager_cls = _story(owner), ui.cls_of("ConversationStartManager")
        if story is None or manager_cls is None or ui.character_of(app, npc_id) is None:
            return False
        window["waiting"] = time.monotonic()
        arrivals.offer(app, OWNER, priority)
        changed = state.other_save(app)

        def gone():
            reason = changed() or (cancel_if() if cancel_if is not None else None)
            if not reason and not modfacility.is_top_screen(getattr(app, "buttons", None)):
                reason = "not on the facility screen"
            if reason:
                window["waiting"] = None
                arrivals.withdraw(app, OWNER)
            return reason

        def start():
            if gone():
                return
            window["waiting"] = None
            top, doing = arrivals.winner(app), ui.busy_flags(app, on_quest=True)
            if doing or top not in (None, OWNER):
                self.write("showdown: {} not launched ({})".format(npc_id, doing or "yielded to {}".format(top)))
                if doing:
                    arrivals.withdraw(app, OWNER)
                return
            row = {"owner": str(owner), "npc": npc_id, "name": ui.character_name(app, npc_id), "phase": TALK,
                   "data": data, "react": None, "fight": None, "day": ui.game_day(app), "last_id": last_character(app)}
            if not _put(app, row):
                arrivals.withdraw(app, OWNER)
                return
            if appear:
                self.screen.say(app, appear)
            arrivals.opening(app, OWNER, npc_id, lambda call: story.opening(
                call.app or app, row, getattr(call, "lang", None) or llm.prompt_language()),
                ttl=OPENING_TTL, write=self.write)
            self.write("showdown: {} {!r} begins ({})".format(npc_id, row["name"], owner))
            try:
                app.process_choice(manager_cls(app, npc_id), row["name"])
            except Exception:
                self.ctx.log_exc("showdown: cannot start the talk")
                arrivals.cancel_opening(OWNER)
                arrivals.withdraw(app, OWNER)
                finish(app)
                return
            story.started(app, row)
            self.ask_companions(app, row)

        self.screen.when_idle(app, start, timeout=IDLE_TIMEOUT, cancel_if=gone, tag="showdown")
        return True

    def notes(self, info):
        app = info.get("app") or ui.find_app()
        row = active(app) if app is not None else None
        if row is None or str(info.get("npc_id")) != row["npc"]:
            return None
        return _story(row["owner"]).note(app, row, info.get("lang") or llm.prompt_language()) or None

    # -------------------------------------------------- 仲間の反応
    def allowed(self, app, row, npc_id):
        """その仲間に許された行動。"""
        found, limit = [STAY], mode()
        if limit == "off" or bonds.is_exempt(app, npc_id):
            return found
        stage = bonds.resented(app, npc_id)
        extra = tuple(_story(row["owner"]).allowed(app, row, npc_id) or ())
        views = bonds.views(app, npc_id)
        # 居合わせておらず、まだ話もしていない重い罪が世間に知られている（この場で初めて突きつけられる）
        news = any(npc_id not in (c.get("seen") or ()) and c["stage"] >= crimes.SABOTAGE
                   and not any(other >= c["stage"] for other in views) for c in crimes.public(app, unsettled=True))
        if stage is not None or news or LEAVE in extra or TURN in extra:
            found.append(LEAVE)
        if limit == TURN and ((stage is not None and stage >= crimes.ROBBERY) or TURN in extra):
            found.append(TURN)
        return found

    def ask_companions(self, app, row):
        """仲間の反応を聞きに行く（別のスレッド）。同行者が居ない・設定がオフなら、聞かずに空にする。"""
        members = bonds.party(app)
        if not members or mode() == "off":
            row["react"] = []
            save(app)
            return
        allowed = {npc_id: self.allowed(app, row, npc_id) for npc_id in members}
        row["react"] = ASKING
        save(app)
        token = (row["npc"], row.get("day"))
        _window()["asking"].add(token)

        def work():
            try:
                found = self.decide(app, row, allowed)
            except Exception:
                self.ctx.log_exc("showdown: cannot ask the companions")
                found = None

            def show():
                # 見せるまで「尋ねている」のまま。先に下ろすと、待つ間に選択肢が組み直されて聞き直してしまう
                _window()["asking"].discard(token)
                self.show_reactions(app, row, found)
            self.screen.schedule(lambda: self.screen.when_idle(
                app, show, timeout=OPENING_TIMEOUT, proceed_on_timeout=True, tag="companions"))

        threading.Thread(target=work, name="showdown_companions", daemon=True).start()

    def decide(self, app, row, allowed):
        lang = llm.prompt_language()
        player = player_name(app, lang)
        blocks = []
        for npc_id, acts in allowed.items():
            character = ui.character_of(app, npc_id)
            told = "".join(t(MEMBER_VIEW, _lang=lang, player=player, words=view.get("words") or "……",
                             view=t(VIEW_WORDS[view["view"]], _lang=lang))
                           for _stage, view in sorted(bonds.views(app, npc_id).items()))
            known = crimes.story(app, crimes.known_to(app, npc_id, unsettled=True), lang)
            blocks.append(t(MEMBER_LINES, _lang=lang, id=npc_id, name=ui.character_name(app, npc_id), player=player,
                            personality=getattr(character, "personality", "") or "",
                            speech=getattr(character, "speech_style", "") or "",
                            affinity=npcs.affinity_of(app, npc_id) or 0, acts=" / ".join(acts), views=told,
                            crimes=t(MEMBER_CRIMES, _lang=lang, player=player, crimes=known) if known else ""))
        reply = llm.create_structure(self.ctx, "CompanionReply", {"id": (str, ...), "act": (str, ...), "line": (str, ...)},
                                     label="companions")
        structure = llm.create_structure(self.ctx, "ModShowdownCompanions", {"replies": (list[reply], ...)},
                                         label="companions") if reply is not None else None
        if structure is None:
            return None
        prompt = t(REACT_PROMPT, _lang=lang, player=player, foe=row["name"], members="\n\n".join(blocks),
                   situation=_story(row["owner"]).situation(app, row, lang))
        data = llm.ask(self.ctx, REACT_MANAGER, llm.add_language_rule([{"role": "user", "content": prompt}]),
                       timeout=REACT_TIMEOUT, structure=structure, label="companions", write=self.write)
        return read_reactions(data, allowed)

    def show_reactions(self, app, row, found):
        now = active(app)
        if now is not row:
            # 待つ間にセーブを読み直した。行は同じ中身の別の実体なので、選択肢を組み直して `claim` に聞き直させる
            if now is not None and now["phase"] == TALK and now.get("react") == ASKING:
                choices.repaint(app)
            return
        if row.get("react") != ASKING:
            return
        if row["phase"] != TALK:
            found = None                # 答えを待たずに戦いが始まった。いまの戦闘は全員が共に戦う
        row["react"] = found or []
        save(app)
        for item in row["react"]:
            if item.get("line"):
                self.screen.say(app, bonds.spoken(app, item["id"], item["line"]))
        self.write("showdown: companions {}".format([(r["id"], r["act"]) for r in row["react"]]))
        choices.repaint(app)

    # -------------------------------------------------- 選択肢
    def claim(self, app, view):
        row = active(app)
        if row is None or row["phase"] != TALK or view.end_entry is None or str(view.partner) != row["npc"]:
            return None
        if row.get("react") is None or (row.get("react") == ASKING
                                        and (row["npc"], row.get("day")) not in _window()["asking"]):
            row["react"] = row.get("react") or ASKING      # 会話の途中で起動し直した。聞き直す
            self.ask_companions(app, row)
        if row.get("react") == ASKING:
            return [choices.Choice(t(WAIT_LABEL))]
        end = view.end_entry
        out = []
        for index, (label, fn) in enumerate(_story(row["owner"]).options(app, row)):
            def press(app, fn=fn):
                self.end_entry = end
                fn(app, row)
                return None
            # 先頭の選択肢は「会話を終了する」を元にする（MOD の無い起動では会話が普通に閉じる）
            out.append(choices.Choice(label, on_press=press, base=end if index == 0 else None))
        return out

    def cover(self, app):
        """会話を閉じてから次へ移るまでに組み直された選択肢を、待機表示で覆い直す。"""
        if _window()["closing"]:
            self.screen.busy_on(app)

    def run(self, app, label, fn, then=None):
        self.screen.busy_on(app)
        changed = state.other_save(app)

        def go_on(_dt=None):
            self.screen.busy_off(app, restore=False)
            try:
                then(app)
            except Exception:
                self.ctx.log_exc("showdown: cannot go on to the next scene")
                choices.repaint(app)

        def body(app):
            moves_on = False
            try:
                fn(app)
                moves_on = then is not None and not changed()
            finally:
                if moves_on:
                    # この処理のスレッドが終わってから始める。待機表示はそれまで出したままにする
                    self.screen.schedule(go_on)
                elif not _window()["closing"]:
                    self.screen.busy_off(app)
                    choices.repaint(app)
        self.screen.run_phase(app, label, body, label="showdown", busy_off_on_error=True)

    def end_entry_of(self, app):
        _partner, entry = ui.conversation_partner(choices.game_buttons(app))
        return entry or getattr(self, "end_entry", None)

    def leave_talk(self, app, follow, end_text=None):
        """会話をゲーム自身の経路で閉じ（立ち絵の片付けも要約もそこで起きる）、離脱を起こしてから `follow(app)`。"""
        row, window = active(app), _window()

        def give_up(why):
            """この対決はもう無い。待機表示だけ解いて、いまの画面の選択肢を描く。"""
            self.write("showdown: the talk is not closed ({})".format(why))
            self.screen.busy_off(app, restore=False)
            choices.repaint(app)
        if row is None:
            give_up("no showdown")
            return
        lang, changed = i18n.context().world, state.other_save(app)
        text = end_text or i18n.action_text(t(END_BODY, name=row["name"], _lang=lang), lang)
        window["closing"] = True

        def go(app):
            window["closing"] = False
            if changed():
                give_up(changed())
                return
            try:
                follow(app)
            except Exception:
                self.ctx.log_exc("showdown: cannot go on after the talk")
                self.screen.busy_off(app)
                finish(app)

        def abort(reason):
            window["closing"] = False
            self.write("showdown: could not close the talk ({})".format(reason))
            self.screen.busy_off(app)

        self.screen.busy_on(app)
        self.screen.end_conversation(app, self.end_entry_of(app), go, end_text=text, on_abort=abort)

    def part(self, app, row, fighting):
        """離脱・敵対した仲間をパーティから外し、決別を控える。敵に加わる id を返す。

        戦わずに終わった（`fighting` が偽）なら、相手の側に付くと決めていた仲間も、離れただけとして控える。
        """
        foes, lang = [], llm.prompt_language()
        for item in list(row.get("react") or ()) if row.get("react") != ASKING else ():
            if item["act"] == STAY or item["id"] not in bonds.party(app):
                continue
            turned = item["act"] == TURN and fighting
            bonds.leave(app, item["id"], t(WHY_TURNED if turned else WHY_LEFT, _lang=lang, foe=row["name"],
                                           player=player_name(app, lang)), item.get("line") or "", attacked=turned)
            bonds.part_company(app, item["id"])
            name = ui.character_name(app, item["id"])
            if turned:
                foes.append(item["id"])
                self.screen.say(app, t(TURNED_TEXT, name=name, foe=row["name"]))
            else:
                self.screen.say(app, t(LEFT_TEXT, name=name))
        self.screen.paint_party(app)
        return foes

    def close(self, app, then, end_text, moves_on=False):
        def follow(app):
            row = active(app)
            if row is not None:
                self.part(app, row, False)
            finish(app)
            self.screen.busy_off(app, restore=False)
            try:
                if then is not None:
                    then(app)
            finally:
                if then is None or not moves_on:
                    choices.repaint(app)
        self.leave_talk(app, follow, end_text)

    # -------------------------------------------------- 戦う
    def dismiss(self, app, row):
        """会話の間に同行者になっていた相手を、敵として戦う前にパーティから外す。"""
        if row["npc"] in bonds.party(app):
            self.write("showdown: {} had joined the party; taken out before the battle".format(row["npc"]))
            bonds.part_company(app, row["npc"])
            self.screen.paint_party(app)

    def fight(self, app):
        def follow(app):
            row = active(app)
            cls = ui.cls_of(BATTLE_CLS)
            if row is None or cls is None:
                self.screen.busy_off(app)
                return
            self.dismiss(app, row)
            foes = [row["npc"]] + self.part(app, row, True)
            if not _story(row["owner"]).own_battle:
                match_strength(app, row["npc"])
            row["foes"], row["ready"] = foes, True
            save(app)
            phase = cls(app, SPECIFIC_ENEMY, foes)
            self.screen.busy_off(app, restore=False)
            self.write("showdown: {} battle starts with {}".format(row["npc"], foes))
            self.screen.start_phase(app, phase, t(FIGHT_CHOICE, name=row["name"]))
        self.leave_talk(app, follow)

    def talking(self, app):
        """対決の相手との会話の最中なら、その行。"""
        row = active(app) if app is not None else None
        if row is None or row["phase"] != TALK or _window()["closing"] \
                or str(getattr(app, "in_conversation", None)) != row["npc"]:
            return None
        return row

    def take_over(self, req):
        """自由入力で対決の相手に斬りかかった答えから戦闘を抜き、行動が終わってから、受けて立つのと同じ処理へ進める。

        ゲームに戦闘を始めさせると、会話が開いたまま戦うことになる。読み直すと会話の立ち絵が敵の絵に重なり、
        離れた仲間が戦闘の後に戻り、相手が死んだ後も会話の続きのリクエストが送られる（docs/game/conversation.md）。
        """
        app = req.app
        row = self.talking(app)
        data = llm.as_dict(req.result) if row is not None else None
        steps = data.get("process") if data is not None else None
        kinds = [frames.field(step, "type") for step in steps] if isinstance(steps, (list, tuple)) else []
        if "start_battle" not in kinds:
            return
        names = [str(name).strip() for step, kind in zip(steps, kinds) if kind == "start_battle"
                 for name in frames.field(step, "player_opponents") or ()]
        made = self.stand_ins(app, row, names)
        if made is None:
            self.write("showdown: a battle with someone else {} is left to the game".format(names))
            return
        # 戦闘と一緒に、敵として出す人物の生成・続きを待つ判定・相手がパーティに入る操作も抜く
        foes = {row["name"], ui.character_name(app, row["npc"])} | {
            str(getattr(ui.character_of(app, npc_id), "name", "") or "").strip() for npc_id in made}
        keep = [index for index, kind in enumerate(kinds) if kind not in ("start_battle", "generate_npc", "roll_the_dice")
                and not (kind == JOIN_STEP and str(frames.field(steps[index], "target") or "").strip() in foes)]
        if not edit_answer(req, data, keep):
            self.write("showdown: could not take the battle out of the answer")
            return
        self.retire(app, made)
        self.write("showdown: attacked in words {}; the stand-ins {} are dismissed".format(names, made))
        changed = state.other_save(app)

        def gone():
            # 行動が終わると、ゲームが自分で会話を閉じることがある。閉じていても戦いへ進む
            here = str(getattr(app, "in_conversation", None) or row["npc"]) == row["npc"]
            return changed() or (None if here and active(app) is row and row["phase"] == TALK and not _window()["closing"]
                                 else "the showdown went on without it")
        self.screen.schedule(lambda: self.screen.when_idle(
            app, lambda: self.fight(app), timeout=FREE_TIMEOUT, cancel_if=gone, tag="showdown"))

    def stand_ins(self, app, row, names):
        """自由入力の戦闘の敵の名前が対決の相手を指すなら、相手の代わりに作られた人物の id（居なければ空）。別の人物が相手なら None。"""
        last, foe = row.get("last_id"), (row["name"], ui.character_name(app, row["npc"]))
        people = getattr(getattr(app, "world", None), "characters", None)
        made, others = [], False
        for npc_id, found in list(people.items()) if isinstance(people, dict) else ():
            npc_id = str(npc_id)
            if npc_id == row["npc"] or str(getattr(found, "name", "") or "").strip() not in names:
                continue
            if last is not None and npc_id.isdigit() and int(npc_id) > last:
                made.append(npc_id)
            else:
                others = True
        return None if others and not any(name in foe for name in names) else made

    @staticmethod
    def retire(app, npc_ids):
        """相手の代わりに作られた人物を、街に残らないよう退場させる（GAME.md §2.22）。"""
        for npc_id in npc_ids:
            config = getattr(ui.character_of(app, npc_id), "config", None)
            if isinstance(config, dict):
                config["is_dead"] = True

    @staticmethod
    def enemy_lists(call):
        """ゲームが敵の id を読む並び（書き換えると、組み立ての後の戦闘に効く）。"""
        found = []
        for value in (call.enemy_content, frames.field(getattr(call, "obj", None), "enemy_content")):
            if isinstance(value, list) and not any(value is other for other in found):
                found.append(value)
        return found

    def aim(self, app, row, call):
        """対決の会話中に自由入力で斬りかかると、ゲームは相手に似せた人物をその場で作って戦わせることがある。本物の相手に差し替える。

        差し替えるのは、敵がみな対決の始まった後に作られた人物のときだけ（居合わせた別の人物に斬りかかった回は触らない）。
        ふだんは `take_over` が先に引き取るので、ここへは答えを直せなかった回だけ来る。
        """
        content, lists, last = call.enemy_content, self.enemy_lists(call), row.get("last_id")
        if row["phase"] != TALK or call.enemy_type != SPECIFIC_ENEMY or not lists or not content or last is None \
                or str(getattr(app, "in_conversation", None)) != row["npc"] \
                or not all(str(npc_id).isdigit() and int(npc_id) > last for npc_id in content):
            return
        made = [str(npc_id) for npc_id in content]
        if row["npc"] in made:
            return
        for value in lists:
            value[:] = [row["npc"]]
        self.retire(app, made)
        self.write("showdown: the enemy made on the spot {} is replaced with {}".format(made, row["npc"]))

    def join_battle(self, app, row, call):
        """自由入力から始まった戦闘を、受けて立った戦闘（`fight`）と同じ形に揃える。

        相手の側に付いた仲間は、ゲームが敵の id を読む並びへ足す（足せなければ、離れるだけにする）。
        """
        lists = self.enemy_lists(call)
        self.dismiss(app, row)
        for npc_id in self.part(app, row, bool(lists)):
            for value in lists:
                if npc_id not in value:
                    value.append(npc_id)
        if not _story(row["owner"]).own_battle:
            match_strength(app, row["npc"])
        self.write("showdown: {} fights without the choice; enemies {}".format(row["npc"], lists[:1]))

    def battle_built(self, call):
        """戦闘を組んだ後。戦う前の手配度と体力を控える（受けて立った戦闘も、自由入力から始まった戦闘も）。"""
        app, content = call.app, call.enemy_content
        row = active(app) if app is not None else None
        if row is None:
            return
        self.aim(app, row, call)
        if call.enemy_type != SPECIFIC_ENEMY or not isinstance(content, (list, tuple)) \
                or row["npc"] not in [str(npc_id) for npc_id in content]:
            if row["phase"] == FIGHT:
                finish(app)             # 別の戦闘が始まった。前の対決は終わっている
            return
        _window()["enemy"] = None
        if not row.pop("ready", False) and row["phase"] == TALK:
            self.join_battle(app, row, call)
        area_id = str(ui.area_id_of(ui.current_area(app)))
        law = ui.lawfulness_of(ui.area_record(getattr(app, "player", None), area_id))
        hp = {}
        for npc_id in [str(value) for value in content]:
            found = ui.character_of(app, npc_id)
            hp[npc_id] = {name: getattr(found, name, None) for name in HP_FIELDS}
        row["phase"], row["foes"] = FIGHT, [str(value) for value in content]
        own = _story(row["owner"]).own_battle
        if own:
            hp.pop(row["npc"], None)
        row["fight"] = {"area": area_id, "law": law, "hp": hp, "own": own}
        if not own and not combat.enemy_scaler():
            self.raise_hp(app, row)
        save(app)
        self.write("showdown: {} fight armed in area {} (law {})".format(row["npc"], area_id, law))

    def raise_hp(self, app, row):
        """体力の率を掛ける MOD が居ないときだけ、自分で体力を伸ばす。"""
        rate = _story(row["owner"]).scale(app, row)[0] / 100.0
        found = ui.character_of(app, row["npc"])
        top = getattr(found, "max_hp", None)
        if rate > 1.0 and frames.is_number(top):
            found.max_hp = found.current_hp = int(round(top * rate))

    def enemy_rates(self, app, enemy):
        """いま戦っている対決の敵なら `(体力の率, 一撃の率)`。ほかの敵なら None。

        敵に回った仲間は、体力は元のまま、一撃は相手と同じ率にする
        （答えないと、窓口 `combat` のほかの答え〔敵全体の率〕が掛かり、相手より硬くなる）。
        持ち主が戦闘を受け持つ対決（`own_battle`）では、相手の率はその持ち主が答える。
        """
        row = active(app)
        if row is None or row["phase"] != FIGHT or enemy is None:
            return None
        name = enemy.get("name") if isinstance(enemy, dict) else getattr(enemy, "name", None)
        story = _story(row["owner"])
        for npc_id in row.get("foes") or [row["npc"]]:
            if enemy is not ui.character_of(app, npc_id) and not (name and name == ui.character_name(app, npc_id)):
                continue
            hp, damage = story.scale(app, row)
            if npc_id != row["npc"]:
                return 100, damage
            return None if story.own_battle else (hp, damage)
        return None

    def enemy_hp(self, app, enemy):
        rates = self.enemy_rates(app, enemy)
        return rates[0] if rates is not None else None

    def enemy_damage(self, app, enemy):
        rates = self.enemy_rates(app, enemy)
        return rates[1] if rates is not None else None

    def rewrite_summary(self, p):
        """戦闘の締めの要約を、衛兵との戦闘の決め打ちから対決に直す。"""
        app = ui.find_app()
        row = active(app) if app is not None else None
        if row is None or row["phase"] != FIGHT or _story(row["owner"]).own_battle:
            return
        reason = _story(row["owner"]).reason(app, row, p.lang) or ""
        tails = ([SUMMARY_SLAIN if _story(row["owner"]).slays(app, row) else SUMMARY_BEATEN] if row.get("downed") else []) \
            + ([SUMMARY_SPARED] if row.get("spared") else [])
        for old, new in SUMMARY_LINES:
            text = t(new, _lang=p.lang, name=row["name"], reason=reason)
            if old == SUMMARY_LINES[-1][0]:
                text += "".join(t(tail, _lang=p.lang, name=row["name"]) for tail in tails)
            p.replace(old, text)

    def rewrite_fall(self, p):
        """1手の地の文の書き直しで、死なない人物の「死亡」を「戦闘不能」に直す。"""
        app = ui.find_app()
        row = active(app) if app is not None else None
        forms = DIED_PATTERNS.get(p.lang)
        if row is None or row["phase"] != FIGHT or forms is None:
            return
        foe, player, fallen = forms
        story = _story(row["owner"])
        for npc_id in row.get("foes") or [row["npc"]]:
            if not (npc_id == row["npc"] and (story.own_battle or story.slays(app, row))):
                p.sub(foe.replace("{name}", re.escape(ui.character_name(app, npc_id))), fallen, role="system")
        if story.spares(app, row):
            p.sub(player.replace("{player}", re.escape(player_name(app, p.lang))), fallen, role="system")

    def unmark(self, app, row, slain=False):
        """体力が尽きた相手にゲームが付けた死亡の印を外す（GAME.md §2.22）。外した相手が居たか。

        `slain` なら、対決の相手の印は残す（付いていなければ付ける）。
        """
        found_any = False
        for npc_id in (row.get("fight") or {}).get("hp") or {}:
            config = getattr(ui.character_of(app, npc_id), "config", None)
            if slain and npc_id == row["npc"]:
                if isinstance(config, dict):
                    config["is_dead"] = True
                continue
            if isinstance(config, dict) and config.get("is_dead"):
                config["is_dead"] = False
                found_any = True
        return found_any

    def watch_enemy(self, call):
        """1手の前。対決の相手として戦っている実体を控える（倒れた敵は、1手の中で `current_enemy_dict` から消える）。

        戦闘の途中のセーブを読み直すと、敵は世界の人物とは別の `Character` になり、世界の人物の体力は減らない（docs/game/crime.md）。
        """
        app = call.app
        row = active(app) if app is not None else None
        enemies = getattr(app, "current_enemy_dict", None)
        if row is None or row["phase"] != FIGHT or not isinstance(enemies, dict):
            return
        found, name = ui.character_of(app, row["npc"]), ui.character_name(app, row["npc"])
        for enemy in list(enemies.values()):
            if enemy is found or (name and frames.field(enemy, "name") == name):
                _window()["enemy"] = (row["npc"], enemy)
                return

    def is_downed(self, app, row, end_type):
        """対決の相手が倒れたか。命懸けの対決は、勝って終わったなら倒したとみなす。"""
        watched = _window().get("enemy")
        fought = watched[1] if watched and watched[0] == row["npc"] else None
        for one in (ui.character_of(app, row["npc"]), fought):
            hp = frames.field(one, "current_hp") if one is not None else None
            if frames.is_number(hp) and hp <= 0:
                return True
        return end_type == "won" and self.slays(app, row)

    def battle_ending(self, call):
        """戦闘の終了処理の前。終了処理は中で保存するので、死亡の印はその前に外す。"""
        app = call.app
        row = active(app) if app is not None else None
        if row is None or row["phase"] != FIGHT or defeat.surrendering():
            return
        row["downed"] = self.is_downed(app, row, call.end_type)
        self.unmark(app, row, slain=row["downed"] and self.slays(app, row))

    def slays(self, app, row):
        """体力が尽きた相手が、そのまま死ぬ対決か。"""
        story = _story(row["owner"])
        return bool(not story.own_battle and story.slays(app, row))

    def restore(self, app, row, slain=False):
        """戦う前の体力と手配度へ戻す。`slain` なら相手は死んだままで、残りの体力は 0 以下にする。"""
        self.unmark(app, row, slain)
        kept = row.get("fight") or {}
        for npc_id, values in (kept.get("hp") or {}).items():
            found = ui.character_of(app, npc_id)
            for name, value in values.items():
                if found is not None and frames.is_number(value):
                    setattr(found, name, value)
            if found is not None and not npcs.is_dead(found):
                absences.heal(found)
            elif slain and npc_id == row["npc"] and frames.is_number(getattr(found, "current_hp", None)):
                found.current_hp = min(0, found.current_hp)
        if not kept.get("own"):
            self.restore_law(app, kept)

    def restore_law(self, app, kept):
        record = ui.area_record(getattr(app, "player", None), kept.get("area"))
        if record is None:
            return
        law = kept.get("law")
        ui.set_lawfulness(record, law if frames.is_number(law) else 10)

    def rest_all(self, app, row, slain=False):
        """負けた側を休ませる。`slain` なら相手は死んでいるので、敵に回った仲間だけ。"""
        story = _story(row["owner"])
        for npc_id in row.get("foes") or [row["npc"]]:
            if npc_id == row["npc"] and (story.own_battle or slain):
                continue
            days = story.rest_days if npc_id == row["npc"] else TURNED_REST_DAYS
            if days:
                absences.rest(app, npc_id, days, why="injury", by=row["owner"])

    def battle_ended(self, call):
        app = call.app
        row = active(app) if app is not None else None
        if row is None or row["phase"] != FIGHT or defeat.surrendering():
            return
        downed = bool(row.pop("downed", False)) or self.is_downed(app, row, call.end_type)
        _window()["enemy"] = None
        won = call.end_type == "won" or downed
        story = _story(row["owner"])
        slain = downed and self.slays(app, row)
        self.restore(app, row, slain)
        if won:
            self.rest_all(app, row, slain)
        finish(app)
        self.save_soon(app, "battle end")
        self.write("showdown: {} {} ({})".format(row["npc"], "slain" if slain else "beaten" if won else "escaped from", call.end_type))
        (story.won if won else story.escaped)(app, row)

    def fallen(self, app):
        """主人公が倒れた（窓口 `defeat`）。筋が生き延びさせるなら、逃走と同じ終わり方で戦闘を閉じる。"""
        row = active(app)
        if row is None or row["phase"] != FIGHT:
            return None
        turned = [npc_id for npc_id in row.get("foes") or () if npc_id != row["npc"]]
        if turned and self.is_downed(app, row, None):
            return self.fallen_to_turned(app, row, turned[0])
        answer = _story(row["owner"]).lost(app, row)
        if not isinstance(answer, dict):
            self.write("showdown: {} lost for good".format(row["npc"]))
            finish(app)
            return None
        row["spared"] = True

        def then(app):
            self.restore(app, row)
            finish(app)
            self.save_soon(app, "spared")
            self.write("showdown: {} lost and spared".format(row["npc"]))
            if callable(answer.get("then")):
                answer["then"](app)

        return {"hp": answer.get("hp") or 1, "text": answer.get("text"), "then": then}

    def fallen_to_turned(self, app, row, npc_id):
        """相手を倒した後、敵に回った仲間に負けた。相手はもう居ないので `lost` は呼ばず、勝ったときと同じく休ませる。

        生き延びるかは、相手に負けたときと同じ（戦っている間の地の文が `spares` に合わせて書かれている）。
        """
        story, slain = _story(row["owner"]), self.slays(app, row)
        if not story.spares(app, row):
            self.write("showdown: lost for good to {}, after {} fell".format(npc_id, row["npc"]))
            finish(app)
            return None
        row["spared"] = row["downed"] = True
        self.unmark(app, row, slain)        # この後の終了処理の中で保存される

        def then(app):
            self.restore(app, row, slain)
            if story.rest_days and not slain and not story.own_battle:
                absences.rest(app, row["npc"], story.rest_days, why="injury", by=row["owner"])
            finish(app)
            self.save_soon(app, "spared")
            self.write("showdown: {} fell, then lost to {} and spared".format(row["npc"], npc_id))
            self.screen.say(app, t(TURNED_SPARED, name=ui.character_name(app, npc_id), player=player_name(app, i18n.context().screen)))
            story.escaped(app, row)
        return {"hp": 1, "then": then}

    # -------------------------------------------------- 台詞
    def compose(self, app, npc_id, scene, extra):
        lang = llm.prompt_language()
        found = ui.character_of(app, npc_id)
        structure = llm.create_structure(self.ctx, "ModShowdownLine", {"line": (str, ...)}, label="showdown line")
        prompt = t(SPEAK_PROMPT, _lang=lang, name=ui.character_name(app, npc_id), player=player_name(app, lang),
                   profile=getattr(found, "profile", "") or "", personality=getattr(found, "personality", "") or "",
                   speech=getattr(found, "speech_style", "") or "", affinity=npcs.affinity_of(app, npc_id) or 0,
                   scene=scene, extra=extra + "\n" if extra else "")
        try:
            data = llm.ask(self.ctx, SPEAK_MANAGER, llm.add_language_rule([{"role": "user", "content": prompt}]),
                           timeout=SPEAK_TIMEOUT, structure=structure, label="showdown line", write=self.write)
        except Exception:
            self.ctx.log_exc("showdown: cannot write a line")
            data = None
        return str(data.get("line") or "").strip() if isinstance(data, dict) else ""


def edit_answer(req, data, keep):
    """自由入力の判定の答えを、`process` の `keep` 番目の操作だけにして終わらせる。書き換えられたら真。

    答えの形（モデルの実体・辞書・JSON 文字列）はプロバイダと版で変わる。
    """
    raw = req.result
    if isinstance(raw, str):
        req.result = json.dumps(dict(data, process=[data["process"][index] for index in keep], finished=True), ensure_ascii=False)
        return True
    steps = frames.field(raw, "process")
    if not isinstance(steps, (list, tuple)):
        return False
    return frames.set_field(raw, "process", [steps[index] for index in keep]) and frames.set_field(raw, "finished", True)


def read_reactions(data, allowed):
    """LLM の答えを `[{"id", "act", "line"}]` に直す。許されていない行動は `stay`、敵対は1人まで（2人目からは離脱）。

    id を正しく写さないモデルがある。全員分の件数がそろっていれば、尋ねた順に当てる。
    """
    rows = data.get("replies") if isinstance(data, dict) else None
    rows = rows if isinstance(rows, list) else []
    ids = [str(frames.field(item, "id") or "").strip() for item in rows]
    if len(ids) == len(allowed) and set(ids) != set(allowed):
        ids = list(allowed)
    found, turned = {}, False
    for npc_id, item in zip(ids, rows):
        act = str(frames.field(item, "act") or "").strip().lower()
        if npc_id not in allowed or npc_id in found:
            continue
        kept = act if act in allowed[npc_id] else STAY
        if kept == TURN and turned:
            kept = LEAVE
        turned = turned or kept == TURN
        # 許されていない行動の台詞は、共に戦うことと食い違うので出さない
        line = str(frames.field(item, "line") or "").strip() if kept == act or kept == LEAVE else ""
        found[npc_id] = {"id": npc_id, "act": kept, "line": line}
    return [found.get(npc_id) or {"id": npc_id, "act": STAY, "line": ""} for npc_id in allowed]


def _employ_price(character):
    """ゲームの雇い賃。読めなければ 500。"""
    config = getattr(character, "config", None)
    difficulty = config.get("difficulty_level") if isinstance(config, dict) else None
    fn = getattr(sys.modules.get("scripts.functions"), "get_npc_employ_price", None)
    try:
        value = fn(min(76, max(0, int(difficulty))))
        return int(value) if frames.is_number(value) and value > 0 else 500
    except Exception:
        return 500


# ============================================================ 雇われた冒険者・かつての仲間
class Challenger(Story):
    """雇われて主人公を討ちに来た、世界に居る冒険者。`339_` の刺客と `336_` の追手が子を作る。

    かつての仲間なら、思いとどまらせる・雇い賃より高く払う を選べ、負けても1度だけとどめを刺されない。
    """

    PERSUADE = i18n.mark("思いとどまらせる")
    PAY = i18n.mark("雇い賃より高く払う（{price}G）")
    PERSUADED = i18n.mark("{name}は武器を収め、背を向けて去っていった。")
    REFUSED = i18n.mark("{name}の決意は変わらない。")
    PAID = i18n.mark("{name}は金を受け取り、雇い主には取り逃がしたと伝えると言って去っていった。")
    SPARED = i18n.mark("{name}はとどめを刺さず、倒れた{player}に背を向けて去っていった。次は無いだろう。")
    SCENE_PERSUADED = i18n.mark("{name}は{sender}に雇われて、かつての仲間である{player}を討ちに来た。"
                                "しかし{player}の言葉に心を動かされ、戦わずに去ることにした。去り際の一言。")
    SCENE_REFUSED = i18n.mark("{name}は{sender}に雇われて、かつての仲間である{player}を討ちに来た。"
                              "{player}に思いとどまるよう言われたが、心を決めていて退かない。戦う前の一言。")
    SCENE_SPARED = i18n.mark("{name}は{sender}に雇われて、かつての仲間である{player}と戦い、打ち負かした。"
                             "しかしとどめは刺さず、今回だけは見逃して去る。倒れた{player}への一言。")
    OPENING = i18n.mark("<状況: {player}の行く手を、あなたが塞いだ。あなたは{sender}に雇われ、{player}を討ちに来た。"
                        "{past}名乗りと共に勝負を挑む第一声を述べよ>")
    PAST_FORMER = i18n.mark("あなたと{player}は、かつて同じパーティで旅をした仲間だった。そのことにも触れよ。")
    NOTE = i18n.mark("【{player}を討つ依頼】あなたは{sender}に雇われ、{player}を討つために来た。{past}"
                     "話が済めば戦って決着をつけるつもりでいる。戦いをやめると口約束をしてはならない。")
    NOTE_FORMER = i18n.mark("{player}とはかつて同じパーティで旅をした仲で、そのことを忘れてはいない。それでも依頼を受けてここに来た。")
    REASON = i18n.mark("{name}は{sender}に雇われて、プレイヤーキャラを討ちに来た。")

    def sender(self, app, row, lang):
        """雇い主の呼び名。"""
        raise NotImplementedError

    def is_former(self, row):
        return bool(row["data"].get("former"))

    def _fields(self, app, row, lang):
        return {"player": player_name(app, lang), "name": row["name"], "sender": self.sender(app, row, lang)}

    def opening(self, app, row, lang):
        fields = self._fields(app, row, lang)
        past = t(self.PAST_FORMER, _lang=lang, player=fields["player"]) if self.is_former(row) else ""
        return t(self.OPENING, _lang=lang, past=past, **fields)

    def note(self, app, row, lang):
        fields = self._fields(app, row, lang)
        past = t(self.NOTE_FORMER, _lang=lang, player=fields["player"]) if self.is_former(row) else ""
        return t(self.NOTE, _lang=lang, past=past, **fields)

    def reason(self, app, row, lang):
        return t(self.REASON, _lang=lang, **self._fields(app, row, lang))

    def situation(self, app, row, lang):
        fields = self._fields(app, row, lang)
        return self.reason(app, row, lang) + (
            t(self.NOTE_FORMER, _lang=lang, player=fields["player"]) if self.is_former(row) else "")

    # -------------------------------------------------- 選択肢
    def options(self, app, row):
        found = [(t(FIGHT_LABEL), fight)]
        if not self.is_former(row):
            return found
        if not row["data"].get("persuaded") or row["data"].get("agreed"):
            found.append((t(self.PERSUADE), self.persuade))
        if bonds.parting(app, row["npc"]) is None:      # 決別した人物は、金では動かない
            found.append((self.pay_label(ui.money(self.price(app, row))), self.pay))
        return found

    def pay_label(self, price):
        return t(self.PAY, price=price)

    def paid_text(self, name):
        return t(self.PAID, name=name)

    def price(self, app, row):
        return _employ_price(ui.character_of(app, row["npc"])) * 2

    def persuade_chance(self, app, row):
        """思いとどまらせられる確率（％）。好感度と別れ方で決まる。必ずは避けられない。"""
        left = bonds.parting(app, row["npc"])
        chance = 20 + (npcs.affinity_of(app, row["npc"]) or 0) * 0.6
        if left is not None:
            chance -= 40 if left.get("attacked") else 20
        return max(5, min(80, int(round(chance))))

    def go_away(self, app, row, how, text, price=0):
        """戦わずに去らせる。会話を閉じられなければ選択肢へ戻るので、支払いも知らせも閉じた後に行う。"""
        def then(app):
            if price:
                ui.add_gold(app, -price, refresh=True)
            say(app, text)
            self.called_off(app, row, how)
        close(app, then)

    def persuade(self, app, row):
        gone = t(self.PERSUADED, name=row["name"])
        if row["data"].get("agreed"):               # 応じた後、会話を閉じられなかった
            self.go_away(app, row, "persuaded", gone)
            return
        chance = self.persuade_chance(app, row)
        roll = _RNG.randint(1, 100)
        row["data"]["persuaded"] = True
        save(app)

        def work(app):
            lang, changed = llm.prompt_language(), state.other_save(app)
            done = roll <= chance
            speak(app, row["npc"], t(self.SCENE_PERSUADED if done else self.SCENE_REFUSED, _lang=lang,
                                     **self._fields(app, row, lang)))
            if changed():
                return
            if not done:
                say(app, t(self.REFUSED, name=row["name"]))
                return
            row["data"]["agreed"] = True
            save(app)
            self.go_away(app, row, "persuaded", gone)
        run(app, t(self.PERSUADE), work)

    def pay(self, app, row):
        price = self.price(app, row)
        if (ui.gold_of(app) or 0) < price:
            say(app, t(i18n.mark("金が足りない。")))
            choices.repaint(app)
            return
        self.go_away(app, row, "paid", self.paid_text(row["name"]), price)

    def called_off(self, app, row, how):
        """戦わずに去った。"""

    # -------------------------------------------------- 負けたとき
    def spares(self, app, row):
        return self.is_former(row) and not bonds.spared(app, row["npc"])

    def lost(self, app, row):
        if not self.spares(app, row):
            return None
        bonds.spare(app, row["npc"])

        def work(app):
            lang, changed = llm.prompt_language(), state.other_save(app)
            speak(app, row["npc"], t(self.SCENE_SPARED, _lang=lang, **self._fields(app, row, lang)))
            if changed():
                return
            say(app, t(self.SPARED, name=row["name"], player=player_name(app, i18n.context().screen)))
            self.called_off(app, row, "spared")
        # 台詞は LLM を待つので、戦闘の終わりの処理の中では書かず、手が空いてから書く
        return {"then": lambda app: later(app, row["name"], work)}


def candidates(app, *, area=None, skip=(), gap=None):
    """刺客・追手に雇われうる冒険者 `[{"id", "former", "level"}]`。主人公と Lv の近い順。

    各地の冒険者の名簿とかつての仲間から、死んだ人・休んでいる人・同行者・主人公の家族・MOD の人物・`skip` を除く。
    Lv の差が `gap` を超える人は外す。ただし、かつての仲間は対決のときに強さを合わせるので差を見ない。
    """
    level = getattr(getattr(app, "player", None), "experience_level", None)
    if not frames.is_number(level):
        return []
    old, here = set(bonds.former(app)), set(bonds.party(app))
    skip = {str(npc_id) for npc_id in skip} | set(blocked(app))
    found = {}
    for area_id, place in (ui.world_areas(app) or {}).items():
        if area is not None and str(area_id) != str(area):
            continue
        for npc_id in getattr(place, "adventurer_npcs", None) or ():
            found[str(npc_id)] = str(npc_id) in old
    found.update({npc_id: True for npc_id in old})
    rows = []
    for npc_id, former in found.items():
        character = ui.character_of(app, npc_id)
        theirs = getattr(character, "experience_level", None)
        if character is None or npc_id in skip or npc_id in here or modnpc.is_mod_npc(npc_id) \
                or npcs.is_dead(character) or npcs.is_family(character) or absences.is_away(app, npc_id) or not frames.is_number(theirs):
            continue
        if gap is not None and not former and abs(theirs - level) > gap:
            continue
        rows.append({"id": npc_id, "former": former, "level": theirs})
    rows.sort(key=lambda row: (abs(row["level"] - level) if not row["former"] else 0, row["id"]))
    return rows


_BLOCK_ATTR = "_instantale_showdown_blocked"


def block(owner, ctx, fn):
    """雇われる候補から外す人物の id を答える関数を登録する（ライバルなど、別の筋を持つ人物）。"""
    window_put(state.process_store(_BLOCK_ATTR, {"owners": {}})["owners"], owner, (ctx, fn))


def blocked(app):
    found = set()
    for _owner, (_ctx, fn) in window_entries(state.process_store(_BLOCK_ATTR, {"owners": {}})["owners"]):
        try:
            found.update(str(npc_id) for npc_id in fn(app) or ())
        except Exception:
            continue
    return found
