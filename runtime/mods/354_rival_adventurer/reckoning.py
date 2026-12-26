# -*- coding: utf-8 -*-
"""ライバルが、罪を重ねた主人公を止めに来る。仕様は DOC.md「止めに来るライバル」。

- きっかけは、世間に知られていてまだ償っていない罪の重さ（ローダの窓口 `crimes.weight`）が `RIVAL_STOP_WEIGHT` に届くこと。
  一度来たら、その後に犯した罪だけを数え直す。勢力との敵対では来ない
- 1度目の対決は、負けると衛兵に突き出されて裁判。勝つとライバルは死なず、`RIVAL_REST_DAYS` 日だけ姿を見せない
- 2度目の対決は、1度目の勝ち負けによらず命懸けになる（戦う前に必ず知らせる）。
  負けると、改心の余地なしとしてとどめを刺される（ゲームオーバー）。勝つとライバルが死ぬ。台帳は空になり、次のライバルを選び直す
- 数えるのは決着の付いた対決だけ（逃げた回は数えない）。ライバルが替われば数え直す（台帳の `stop` ごと空になる）
- 1度目だけ、罪を清算すると約束して引き取らせることと、大人しく捕まることができる。
  約束は、手配があれば解き、`PROMISE_DAYS` 日のあいだ新しい罪を重ねないこと。破れば次は戦うしかない
- 依頼の勝負の最中・仲間にしている間・休んでいる間は来ない
- ライバルが何人か居ても、来るのは一度に1人。約束を破られた人、対決をしたことのある人、加えた順に決める。
  誰かが来たら、そのときまでの罪は全員が問い終えたものとする（同じ罪で次々に来ない）。
  罪の重さが届いてから片が付くまでは、ライバルを外せない（`holds`）

進行（呼び止め・仲間の反応・戦闘・決着）はローダの窓口 `showdown` に預け、ここは理由・選択肢・結末だけを持つ。

ふだんも、ライバルのレベルと能力値を主人公に寄せて育てる（`grow`）。対決のときは残りの差を `showdown` が埋める。
"""
import threading

from instantale_modloader import absences, bonds, choices, crimes, frames, i18n, llm, modfacility, npcs, showdown, state, ui, wanted

from . import contest as contests
from . import rivalry

t = i18n.translator(__file__)

PRIORITY = 25               # 着いた所で話しかける MOD どうしの優先度。刺客（20）より先
PROMISE_DAYS = 30           # 約束の日数
GROW_EVERY_DAYS = 10        # ふだんの成長を見る間隔（日）
GROW_FULL_DAYS = 120        # 主人公との差を埋めきるまでの日数の目安
GROW_TELL_DAYS = 30         # 「腕を上げた」と出す間隔（日）
TRIAL_CLS = "TrialStartManager"

#: 態度の段（`rivalry.stance_of`）ごとの、止めに来た理由（プロンプト）。
REASONS = (
    i18n.mark("あなたは{player}を見下している。悪党に落ちた{player}を捕らえれば手柄にも賞金にもなると考えている。"),
    i18n.mark("あなたは{player}の腕を認め始めている。どこの誰とも知れない追手に討たせるくらいなら、自分の手で決着を付けたいと考えている。"),
    i18n.mark("あなたは{player}を対等な好敵手と認めている。競い合ってきた相手がこんな終わり方をするのが許せない。"),
    i18n.mark("あなたは{player}に感服し、慕ってきた。だからこそ、{player}を悪党のままにしておきたくない。"),
)
#: とどめを刺すときの台詞の場面（プロンプト）と、台詞が書けなかったときの文（画面）。
SCENES_DEATH = (
    i18n.mark("{name}は{player}を見下している。二度も罪を重ねた{player}を打ち負かし、改心の余地なしと断じて、とどめを刺す。冷ややかな最後の一言。"),
    i18n.mark("{name}は{player}の腕を認めていた。二度も罪を重ねた{player}を打ち負かし、改心の余地なしと断じて、自分の手でとどめを刺す。惜しみながらも揺るがない最後の一言。"),
    i18n.mark("{name}は{player}を好敵手と認めていた。二度も罪を重ねた{player}を打ち負かし、改心の余地なしと断じて、とどめを刺す。怒りと無念のにじむ最後の一言。"),
    i18n.mark("{name}は{player}を慕っていた。二度も罪を重ねた{player}を打ち負かし、改心の余地なしと断じて、涙をこらえてとどめを刺す。別れの一言。"),
)
LAST_WORDS = (
    i18n.mark("所詮はここまでの奴だったな。もう起き上がるな。"),
    i18n.mark("惜しい腕だった。だが、お前はもう変わらない。"),
    i18n.mark("こんな決着は望んでいなかった。……これで終わりだ。"),
    i18n.mark("あなたに憧れていました。だから、私の手で終わらせます。"),
)
OPENING = i18n.mark("<状況: {player}の悪い評判を聞きつけたあなたが、止めるために{player}の行く手を塞いだ。{reason}{again}"
                    "{player}に罪を突きつける第一声を述べよ>")
NOTE = i18n.mark("【{player}を止めに来た】あなたは{player}の行いを知り、止めるために来た。\n知っている行い:\n{crimes}\n{reason}{again}")
NOTE_FIRST = i18n.mark("{player}が罪を清算すると約束するか、大人しく捕まるか、戦って決着を付けるかのどれかでなければ引かない。"
                       "この会話の中だけの言い逃れで見逃してはならない。")
AGAIN_BROKEN = i18n.mark("{player}は罪を清算すると約束したのに、それを破った。もう約束には耳を貸さず、力ずくで止めるつもりでいる。")
AGAIN_LAST = i18n.mark("前にも{player}を打ち負かして裁きを受けさせたのに、{player}はまた罪を重ねた。もう改心は信じていない。"
                       "ここで{player}の命を絶つと決めていて、話し合いにも降伏にも応じない。敗れれば自分が命を落とすことも覚悟している。")
AGAIN_LAST_WON = i18n.mark("前に{player}を止めようとして打ち負かされたが、{player}はその後もまた罪を重ねた。もう改心は信じていない。"
                           "ここで{player}の命を絶つと決めていて、話し合いにも降伏にも応じない。敗れれば自分が命を落とすことも覚悟している。")
CRIMES_UNKNOWN = i18n.mark("・悪い噂を聞いている")
REASON = i18n.mark("{name}は、罪を重ねたプレイヤーキャラを止めに来たライバルの冒険者である。")
SCENE_PROMISE = i18n.mark("{name}は罪を重ねた{player}を止めに来た。{player}が罪を清算すると約束したので、今回だけは信じて引き下がる。"
                          "{days}日のあいだ見ていること、破れば次は剣で決着を付けることを告げる一言。")
SCENE_CAUGHT = i18n.mark("{name}は罪を重ねた{player}と戦って打ち負かし、衛兵に引き渡すところである。倒れた{player}への一言。")
CHARGE_UNKNOWN = i18n.mark("数々の悪事")
EVENT_CAUGHT = i18n.mark("ライバルの冒険者{name}に打ち負かされ、衛兵に引き渡された。")
EVENT_SURRENDER = i18n.mark("ライバルの冒険者{name}に付き添われ、自ら衛兵のもとへ出頭した。")

APPEAR_FIRST = i18n.mark("あなたの悪い評判を聞きつけた{name}が、行く手を塞いだ。")
APPEAR_BROKEN = i18n.mark("約束が破られたことを知った{name}が、行く手を塞いだ。")
APPEAR_LAST = i18n.mark("{name}が再び行く手を塞いだ。その目に、もう迷いは無い。\nどちらかが命を落とすまで、この戦いは終わらない。")
FIGHT_LAST = i18n.mark("受けて立つ（負ければ死ぬ）")
PROMISE = i18n.mark("罪を清算すると約束する")
SURRENDER = i18n.mark("大人しく捕まる")
PROMISED_TEXT = i18n.mark("{name}は引き下がった。{days}日のあいだ新しい罪を重ねず、手配があれば解いておくこと。")
BROKEN_TEXT = i18n.mark("{name}との約束を破った。")
KEPT_TEXT = i18n.mark("{name}との約束を守り通した。悪い噂も鎮まったようだ。")
WON_TEXT = i18n.mark("{name}は深手を負って退いた。しばらくは姿を見せないだろう。")
SLAIN_TEXT = i18n.mark("{name}は二度と起き上がらなかった。")
CAUGHT_TEXT = i18n.mark("{name}はあなたを衛兵に引き渡した。")
SURRENDER_TEXT = i18n.mark("あなたは{name}に付き添われ、衛兵のもとへ向かった。")
GREW_TEXT = i18n.mark("{name}が腕を上げたと、冒険者たちの噂になっている。（Lv{before} → Lv{after}）")


def stop_of(bucket):
    """台帳の `stop`（無ければ作る）。

    `losses`＝主人公が負けた回数、`wins`＝主人公が勝った回数、`mark`＝前に来たときまでの罪の番号、`day`＝前に来た日、
    `promise`＝約束 `{"day", "mark"}`、`broken`＝約束を破ったまま、`grow_day` / `grow_told`＝成長を見た日・知らせた日、
    `grow`＝成長を始めた日と、その時の強さ `{"day", "level", "scores"}`、
    `past`＝変える前の値の控え（`rivalry.keep_stop`。古いセーブを読み込んだときに戻す）。
    """
    found = bucket.get("stop")
    if not isinstance(found, dict):
        found = bucket["stop"] = rivalry.new_stop()
    return found


def comes(stop, weight, need):
    """止めに来る条件が揃ったか。`weight` は前に来た後に犯した、知られている罪の重さ。"""
    if stop.get("broken"):
        return True
    return not stop.get("promise") and need > 0 and weight >= need


def is_last(stop):
    """どちらかが死ぬまで戦う対決か。前に一度でも決着が付いていれば、勝ち負けによらずそうなる。"""
    return int(stop.get("losses") or 0) + int(stop.get("wins") or 0) >= 1


def promise_result(stop, day, new_crimes, still_wanted):
    """約束の行方。`"broken"` / `"kept"` / None（まだ途中）。"""
    promise = stop.get("promise")
    if not isinstance(promise, dict):
        return None
    if new_crimes:
        return "broken"
    if not frames.is_number(day) or not frames.is_number(promise.get("day")) or day - promise["day"] < PROMISE_DAYS:
        return None
    return "broken" if still_wanted else "kept"


def grow_share(passed):
    """育て始めてから `passed` 日で、主人公との差のどれだけを埋めるか。"""
    return max(0.0, min(1.0, passed / float(GROW_FULL_DAYS)))


class Reckoning(showdown.Story):
    """罪を重ねた主人公を止めに来たライバル。`row["data"]` は `{"stance", "last", "won", "broken"}`。

    `last`＝命懸けの対決、`won`＝前の対決は主人公が勝っている。
    """

    def __init__(self, env):
        self.env = env

    @property
    def rest_days(self):
        return self.env.setting("RIVAL_REST_DAYS")

    # -------------------------------------------------- プロンプト
    def fields(self, app, row, lang):
        player = showdown.player_name(app, lang)
        data = row["data"]
        again = (AGAIN_LAST_WON if data.get("won") else AGAIN_LAST) if data.get("last") \
            else AGAIN_BROKEN if data.get("broken") else ""
        return {"player": player, "name": row["name"],
                "reason": t(REASONS[self.stance(row)], _lang=lang, player=player),
                "again": t(again, _lang=lang, player=player) if again else ""}

    @staticmethod
    def stance(row):
        return max(0, min(len(REASONS) - 1, int(row["data"].get("stance") or 0)))

    def opening(self, app, row, lang):
        return t(OPENING, _lang=lang, **self.fields(app, row, lang))

    def note(self, app, row, lang):
        fields = self.fields(app, row, lang)
        told = crimes.story(app, crimes.public(app, unsettled=True), lang) or t(CRIMES_UNKNOWN, _lang=lang)
        first = not row["data"].get("last") and not row["data"].get("broken")
        return t(NOTE, _lang=lang, crimes=told, **fields) + (
            t(NOTE_FIRST, _lang=lang, player=fields["player"]) if first else "")

    def situation(self, app, row, lang):
        return t(REASON, _lang=lang, name=row["name"]) + "\n" + (
            crimes.story(app, crimes.public(app, unsettled=True), lang) or t(CRIMES_UNKNOWN, _lang=lang))

    def reason(self, app, row, lang):
        return t(REASON, _lang=lang, name=row["name"])

    # -------------------------------------------------- 始まり
    def started(self, app, row):
        self.env.came(app, row["npc"])
        if not row["data"].get("last"):
            return

        def work():
            """2度目に負けたときの台詞は、倒れた瞬間に LLM を待てないので、始まったときに書いておく。"""
            lang = llm.prompt_language()
            line = showdown.compose(app, row["npc"], t(
                SCENES_DEATH[self.stance(row)], _lang=lang, name=row["name"], player=showdown.player_name(app, lang)))
            if line and showdown.active(app) is row:
                row["data"]["last_words"] = line
                showdown.save(app)
        threading.Thread(target=work, name="rival_last_words", daemon=True).start()

    # -------------------------------------------------- 選択肢
    def options(self, app, row):
        if row["data"].get("last"):
            return [(t(FIGHT_LAST), showdown.fight)]
        found = super(Reckoning, self).options(app, row)      # 「受けて立つ」はローダの文言
        if not row["data"].get("broken"):
            found += [(t(PROMISE), self.promise), (t(SURRENDER), self.surrender)]
        return found

    def promise(self, app, row):
        changed = state.other_save(app)

        def work(app):
            lang = llm.prompt_language()
            showdown.speak(app, row["npc"], t(SCENE_PROMISE, _lang=lang, name=row["name"], days=PROMISE_DAYS,
                                              player=showdown.player_name(app, lang)))
            if not changed():
                showdown.close(app, then)

        def then(app):
            """約束を控えるのは、会話を閉じた後（閉じられなければ選択肢へ戻る）。"""
            self.env.promised(app, row["npc"])
            showdown.say(app, t(PROMISED_TEXT, name=row["name"], days=PROMISE_DAYS))
        showdown.run(app, t(PROMISE), work)

    def surrender(self, app, row):
        def then(app):
            showdown.say(app, t(SURRENDER_TEXT, name=row["name"]))
            self.try_in_court(app, row, EVENT_SURRENDER)
        showdown.close(app, then, moves_on=True)

    def try_in_court(self, app, row, event):
        """裁判を起こす（ゲームの「大人しく捕まる」と同じマネージャ）。"""
        lang = llm.prompt_language()
        rows = crimes.public(app, unsettled=True)[-4:]
        charge = " / ".join(item["what"] for item in rows) or t(CHARGE_UNKNOWN, _lang=lang)
        manager = ui.cls_of(TRIAL_CLS)
        if manager is None:
            self.env.write("reckoning: {} not found; no trial".format(TRIAL_CLS))
            choices.repaint(app)
            return
        if not self.env.screen.start_phase(app, manager(app, charge, t(event, _lang=lang, name=row["name"])),
                                           t(SURRENDER)):
            choices.repaint(app)

    # -------------------------------------------------- 決着
    def scale(self, app, row):
        return showdown.party_factor(app, self.env.setting("RIVAL_PARTY_HP_PERCENT")) \
            * self.env.setting("RIVAL_HP_PERCENT"), self.env.setting("RIVAL_DAMAGE_PERCENT")

    def slays(self, app, row):
        return bool(row["data"].get("last"))

    def won(self, app, row):
        if npcs.is_dead(ui.character_of(app, row["npc"])):
            self.env.slain(app, row["npc"])
            showdown.say(app, t(SLAIN_TEXT, name=row["name"]))
            return
        self.env.beaten(app, row["npc"])
        showdown.say(app, t(WON_TEXT, name=row["name"]))

    def spares(self, app, row):
        return not row["data"].get("last")

    def lost(self, app, row):
        if row["data"].get("last"):
            line = row["data"].get("last_words") or t(LAST_WORDS[self.stance(row)])
            showdown.say(app, bonds.spoken(app, row["npc"], line))
            return None

        def work(app):
            lang = llm.prompt_language()
            showdown.speak(app, row["npc"], t(SCENE_CAUGHT, _lang=lang, name=row["name"],
                                              player=showdown.player_name(app, lang)))

        def then(app):
            showdown.say(app, t(CAUGHT_TEXT, name=row["name"]))
            self.try_in_court(app, row, EVENT_CAUGHT)

        def settled(app):
            """負けを数えるのは、戦闘が片付いて保存へ進んだ後。"""
            self.env.lost(app, row["npc"])
            showdown.later(app, row["name"], work, then)
        return {"then": settled}


def build(ctx, env):
    """`env` は入口の道具（`owner` / `write` / `worlds` / `ledger` / `screen` / `setting` / `in_party` / `rival_name`）。

    戻り値は入口が呼ぶ処理 `{"arrived", "days", "holds"}`。
    """
    write = env.write
    showdown.install(ctx, write)
    OWNER = env.owner + ":reckoning"

    def edit(app, npc_id, fn):
        """その人の控えの `stop` を書き替える。`fn(控え, stop)`。"""
        with env.worlds.lock:
            key, bucket = env.ledger(app)
            row = rivalry.person(bucket, npc_id)
            if row is not None:
                stop = stop_of(row)
                rivalry.keep_stop(row, ui.game_day(app))
                fn(row, stop)
                env.worlds.save(key)

    def came(app, npc_id):
        """止めに来た。ここまでの罪は、ほかのライバルももう問わない。"""
        mark, day = crimes.last_id(app), ui.game_day(app)
        with env.worlds.lock:
            rivalry.note_asked(env.ledger(app)[1], mark, day)
            for other in rivalry.ids(env.ledger(app)[1]):
                if other != str(npc_id):
                    edit(app, other, lambda _row, stop: stop.update(mark=mark))
        edit(app, npc_id, lambda _row, stop: stop.update(mark=mark, day=day, broken=False, promise=None))

    def promised(app, npc_id):
        mark, day = crimes.last_id(app), ui.game_day(app)
        edit(app, npc_id, lambda _row, stop: stop.update(promise={"day": day, "mark": mark}))
        write("reckoning: promised on day {} (crimes up to #{})".format(day, mark))

    def lost(app, npc_id):
        def change(_row, stop):
            stop["losses"] = int(stop.get("losses") or 0) + 1
            write("reckoning: lost to the rival {} time(s)".format(stop["losses"]))
        edit(app, npc_id, change)

    def beaten(app, npc_id):
        """負かしたライバルは休む。その間は依頼も狙わない。"""
        day = ui.game_day(app)

        def change(row, stop):
            stop["wins"] = int(stop.get("wins") or 0) + 1
            row["target"] = None
            if frames.is_number(day):
                row["away_until"] = int(day) + int(env.setting("RIVAL_REST_DAYS"))
        edit(app, npc_id, change)

    def slain(app, _npc_id):
        """ライバルが死んだ。その人を台帳から外す（ほかに居なければ、次に依頼を片付けたときから新しいライバルを選ぶ）。"""
        with env.worlds.lock:
            key, bucket = env.ledger(app)
            if env.drop_gone(app, bucket):
                env.worlds.save(key)

    env.came, env.promised, env.lost, env.beaten, env.slain = came, promised, lost, beaten, slain
    showdown.provide(OWNER, ctx, Reckoning(env))

    def the_rival(app):
        """別の筋を持つ人物なので、刺客や追手の候補にはしない。"""
        with env.worlds.lock:
            return rivalry.ids(env.ledger(app)[1])

    showdown.block(OWNER, ctx, the_rival)

    def watch_promise(app):
        """約束の行方を見る。破れば次は戦うしかなく、守り通せば知られている罪は清算されたことになる。"""
        day, found = ui.game_day(app), []
        with env.worlds.lock:
            key, bucket = env.ledger(app)
            for row in rivalry.everyone(bucket):
                stop = stop_of(row)
                mark = (stop.get("promise") or {}).get("mark") or 0
                result = promise_result(stop, day, any(crime["id"] > mark for crime in crimes.public(app)),
                                        wanted.total_weight(getattr(app, "player", None)) > 0)
                if result is None:
                    continue
                rivalry.keep_stop(row, day)
                stop["promise"] = None
                stop["broken"] = result == "broken"
                found.append((result, env.rival_name(app, row)))
            if found:
                env.worlds.save(key)
        for result, name in found:
            write("reckoning: the promise was {}".format(result))
            if result != "broken":
                crimes.settle(app, how="promise")
            text = t(BROKEN_TEXT if result == "broken" else KEPT_TEXT, name=name)
            env.screen.when_idle(app, lambda text=text: showdown.say(app, text), proceed_on_timeout=True, tag="reckoning")

    def waiting(app, bucket):
        """止めに来る条件の揃った人の控えと罪の重さ `[(控え, 重さ)]`。来る順に並べる。"""
        rows = [(row, crimes.weight(app, since_id=int(stop_of(row).get("mark") or 0)))
                for row in rivalry.everyone(bucket)]
        promised_to = [row for row, _weight in rows if stop_of(row).get("promise")]
        rows = [(row, weight) for row, weight in rows if comes(stop_of(row), weight, env.setting("RIVAL_STOP_WEIGHT"))
                and (stop_of(row).get("broken") or not promised_to)]       # 約束の間は、ほかの人も待つ
        return sorted(rows, key=lambda found: (not stop_of(found[0]).get("broken"), not is_last(stop_of(found[0]))))

    def holds(app):
        """ライバルを外せない間か（対決の最中・誰かが止めに来る条件が揃っている・約束の途中）。

        対決の最中は、設定を切っていても外させない。相手が居なくなると、約束や勝ち負けを控えられない。
        """
        row = showdown.active(app)
        if row is not None and row.get("owner") == OWNER:
            return True
        if not env.setting("RIVAL_STOP_ENABLED"):
            return False
        with env.worlds.lock:
            bucket = env.ledger(app)[1]
            return bool(waiting(app, bucket)) or any(stop_of(row).get("promise") for row in rivalry.everyone(bucket))

    def arrived(app):
        """施設に着いた。止めに来る条件が揃っていれば対決を始める。始めたら True。"""
        if not env.setting("RIVAL_STOP_ENABLED"):
            return False
        watch_promise(app)
        with env.worlds.lock:
            key, bucket = env.ledger(app)
            if env.drop_gone(app, bucket):
                env.worlds.save(key)        # 居なくなった人を台帳から外した
            found = [(rivalry.id_of(row), env.rival_name(app, row), dict(stop_of(row)), rivalry.stance_of(row), weight)
                     for row, weight in waiting(app, bucket)]
            busy = "a contest is on" if contests.anyone_running(bucket) is not None \
                else "not the facility screen" if not modfacility.is_top_screen(getattr(app, "buttons", None)) \
                else (ui.busy_flags(app, on_quest=True) or [None])[0]
        for npc_id, name, stop, stance, weight in found:
            why = busy or ("in the party" if env.in_party(app, npc_id)
                           else "resting" if absences.is_away(app, npc_id) else None)
            if why:
                write("reckoning: {} would come (weight {}) but {}".format(name, weight, why))
                continue
            last = is_last(stop)
            won = last and not stop.get("losses")
            broken = bool(stop.get("broken"))
            appear = t(APPEAR_LAST if last else APPEAR_BROKEN if broken else APPEAR_FIRST, name=name)
            began = showdown.launch(app, OWNER, npc_id, {"stance": stance, "last": last, "won": won, "broken": broken},
                                    appear=appear, priority=PRIORITY)
            write("reckoning: {} comes to stop the player (weight {}, stance {}, last {}, won {}, broken {}) -> {}".format(
                name, weight, stance, last, won, broken, began))
            return began
        return False

    def days(app):
        """日が進んだ後。約束を見て、ライバルを育てる。"""
        if env.setting("RIVAL_STOP_ENABLED"):
            watch_promise(app)
        if env.setting("RIVAL_GROWS"):
            grow(app)

    def grow(app):
        day = ui.game_day(app)
        if not frames.is_number(day) or showdown.active(app) is not None:
            return
        with env.worlds.lock:
            key, bucket = env.ledger(app)
            news = [grow_one(app, row, day) for row in rivalry.everyone(bucket)]
            if any(changed for changed, _text in news):
                env.worlds.save(key)
        for _changed, text in news:
            if text:
                env.screen.when_idle(app, lambda text=text: showdown.say(app, text), proceed_on_timeout=True,
                                     tag="reckoning")

    def grow_one(app, row, day):
        """1人を主人公に寄せて育てる。`(控えを変えたか, 知らせる文)`。"""
        stop, npc_id = stop_of(row), rivalry.id_of(row)
        since, begun = stop.get("grow_day"), stop.get("grow")
        if not frames.is_number(since) or since > day or not isinstance(begun, dict) or begun["day"] > day:
            begun = showdown.strength_of(app, npc_id)
            if begun is None:
                return False, ""
            stop["grow_day"], stop["grow"] = day, dict(begun, day=day)
            return True, ""
        if day - since < GROW_EVERY_DAYS or env.in_party(app, npc_id):
            return False, ""
        stop["grow_day"] = day
        result = showdown.match_strength(app, npc_id, grow_share(day - begun["day"]), begun)
        if result is None:
            return True, ""
        name, told = env.rival_name(app, row), stop.get("grow_told")
        write("reckoning: {} grew Lv{} -> Lv{} over {} day(s)".format(name, result[0], result[1], day - since))
        if result[1] <= result[0] or frames.is_number(told) and told <= day and day - told < GROW_TELL_DAYS:
            return True, ""
        stop["grow_told"] = day
        return True, t(GREW_TEXT, name=name, before=result[0], after=result[1])

    return {"arrived": arrived, "days": days, "holds": holds}
