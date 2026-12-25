# -*- coding: utf-8 -*-
"""世界に居る冒険者が、賞金を目当てに追手として来る。仕様は DOC.md「冒険者の追手」。

追手が来る条件と間隔は `hunter.py` のまま。来ると決まったとき、`HUNTER_ADVENTURER_PCT` の確率で、
Lv の近い冒険者かかつての仲間を選ぶ。合う人物が居なければ、いつもの追手が来る。
進行（呼び止め・仲間の反応・戦闘・決着）はローダの窓口 `showdown` に預ける（`339_` の冒険者の刺客と同じ筋）。
"""
from instantale_modloader import crimes, i18n, modfacility, showdown, ui

t = i18n.translator(__file__)

LEVEL_GAP = 10              # 主人公との Lv の差がこれを超える冒険者は来ない（かつての仲間は見ない）
NEAREST = 5                 # 抽選に入れる人数。Lv の近い順
PRIORITY = 20               # 着いた所で話しかける MOD どうしの優先度（`339_` の刺客と同じ）
HP_PERCENT = 125            # 追手の体力（`showdown` が強さを揃えた値に対する割合。%）
PARTY_HP_PERCENT = 75       # 主人公の仲間1人につき増やす体力（%）
DAMAGE_PERCENT = 20         # 敵の一撃に率を掛ける MOD が居るときの一撃（%）

APPEAR = i18n.mark("賞金を目当てに、冒険者の{name}が行く手を塞いだ。")
APPEAR_FORMER = i18n.mark("かつての仲間、{name}が行く手を塞いだ。あなたの首に懸かった賞金を追ってきたのだという。")
WON_TEXT = i18n.mark("{name}は深手を負った。しばらくは追ってこられないだろう。")
PAY = i18n.mark("賞金より高く払う（{price}G）")
PAID = i18n.mark("{name}は金を受け取り、賞金には見切りを付けて去っていった。")
SENDER = i18n.mark("{player}の首に賞金を懸けた者")
NOTE_CRIMES = i18n.mark("\n聞いている{player}の行い:\n{crimes}")


class Bounty(showdown.Challenger):
    """賞金を目当てに来た冒険者。"""

    def __init__(self, env, began, ended):
        self.env = env
        self.began = began
        self.ended = ended

    def started(self, app, row):
        self.began(app)

    def sender(self, app, row, lang):
        return t(SENDER, _lang=lang, player=showdown.player_name(app, lang))

    def pay_label(self, price):
        return t(PAY, price=price)

    def paid_text(self, name):
        return t(PAID, name=name)

    def note(self, app, row, lang):
        told = crimes.story(app, crimes.public(app, unsettled=True), lang)
        return super(Bounty, self).note(app, row, lang) + (
            t(NOTE_CRIMES, _lang=lang, player=showdown.player_name(app, lang), crimes=told) if told else "")

    def scale(self, app, row):
        return HP_PERCENT * showdown.party_factor(app, PARTY_HP_PERCENT), DAMAGE_PERCENT

    def won(self, app, row):
        showdown.say(app, t(WON_TEXT, name=row["name"]))
        self.ended(app, row["data"], "won")

    def escaped(self, app, row):
        self.ended(app, row["data"], "escaped")


def install(env, owner, began, ended, write):
    """追手の筋を登録する。`began(app)` は冒険者が現れた、`ended(app, plan, end_type)` は戦闘が終わった知らせ。

    戻り値は `send(app, plan, cancel_if)`。冒険者を差し向けられたら True（待つ間に取りやめることがある。現れたら `began`）。
    """
    showdown.install(env.ctx, write)
    showdown.provide(owner, env.ctx, Bounty(env, began, ended))

    def send(app, plan, cancel_if):
        pct = env.cfg.HUNTER_ADVENTURER_PCT
        if pct <= 0 or env.cfg._RNG.random() * 100.0 >= pct:
            return False
        if ui.current_quest_id(app) is not None or not modfacility.is_top_screen(getattr(app, "buttons", None)):
            write("bounty: no adventurer can stop the player here; the usual hunters come")
            return False
        rows = [row for row in showdown.candidates(app, gap=LEVEL_GAP) if env.outlaw_of(app, row["id"]) is None]
        pool = [row for row in rows if row["former"]] + [row for row in rows if not row["former"]][:NEAREST]
        if not pool:
            write("bounty: no adventurer fits; the usual hunters come")
            return False
        chosen = env.cfg._RNG.choice(pool)
        name = ui.character_name(app, chosen["id"])
        write("bounty: adventurer {} {!r} comes (former={})".format(chosen["id"], name, chosen["former"]))
        return showdown.launch(app, owner, chosen["id"], dict(plan, former=chosen["former"]), priority=PRIORITY,
                               cancel_if=cancel_if,
                               appear=t(APPEAR_FORMER if chosen["former"] else APPEAR, name=name))

    return send
