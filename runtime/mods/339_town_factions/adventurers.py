# -*- coding: utf-8 -*-
"""勢力が、世界に居る冒険者を刺客に差し向ける。仕様は DOC.md「冒険者の刺客」。

新しく作る刺客（`hunter.py`）とは別に、その勢力の一員・雇われた冒険者・かつての仲間から選ぶ。
進行（呼び止め・仲間の反応・戦闘・決着）はローダの窓口 `showdown` に預け、ここは誰を選ぶかと、勢力の見られ方だけを持つ。

- 選ぶのは、Lv が主人公に近い冒険者とかつての仲間。
  その勢力に内心で反感を持つ人物・死んだ人物・休んでいる人物・同行者は選ばない。
  合う人物が居なければ、`hunter.py` が前と同じに新しく作る
- 負かした冒険者は死なず、90 日休んでから元の暮らしに戻る
- 新しく作った刺客でも、同じ勢力に属する仲間が不服のままなら、仲間の反応のために `showdown` を通す（`MadeHunter`）
"""
from instantale_modloader import bonds, combat, i18n, showdown, ui

t = i18n.translator(__file__)

#: 主人公との Lv の差がこれを超える冒険者は選ばない（かつての仲間は対決で強さを合わせるので見ない）。
LEVEL_GAP = 10
#: 抽選に入れる人数。Lv の近い順。
NEAREST = 5
TOPIC_KEY = "faction:{}"
#: 見られ方の段（`rules.standing_stage`）のうち、主人公を敵とみなしている段。
HOSTILE_STAGE = -2

APPEAR_MEMBER = i18n.mark("{faction}に属する冒険者、{name}が行く手を塞いだ。")
APPEAR_HIRED = i18n.mark("{faction}に雇われた冒険者、{name}が行く手を塞いだ。")
APPEAR_FORMER = i18n.mark("かつての仲間、{name}が行く手を塞いだ。{faction}に雇われたのだという。")
WIN_TEXT = i18n.mark("{name}は深手を負って退いた。{faction}の者たちにもすぐに伝わるだろう。")
SENDER = i18n.mark("{faction}（主人公を敵とみなしている勢力）")
SENDER_MEMBER = i18n.mark("自分の属する{faction}（主人公を敵とみなしている勢力）")
TOPIC = i18n.mark("{name}は{faction}に属しているが、その{faction}は{player}を敵とみなし、刺客を差し向けている。"
                  "{name}は自分の勢力と{player}との板挟みになっていることを{player}に打ち明け、どうするつもりなのかを問う。")
INCIDENT = i18n.mark("{faction}が差し向けた{name}")


class Challenger(showdown.Challenger):
    """勢力に差し向けられた冒険者。"""

    def __init__(self, env):
        self.env = env

    def sender(self, app, row, lang):
        text = SENDER_MEMBER if row["data"].get("member") else SENDER
        return t(text, _lang=lang, faction=row["data"].get("faction_name") or "")

    def started(self, app, row):
        self.env.appeared(app)
        self.env.write("hunter: adventurer {} {!r} appears for {} (former={}, member={})".format(
            row["npc"], row["name"], row["data"].get("faction_name"), row["data"].get("former"),
            row["data"].get("member")))

    def allowed(self, app, row, npc_id):
        return self.env.allowed(app, row, npc_id)

    def scale(self, app, row):
        cfg = self.env.cfg()
        factor = self.env.rules.party_hp_factor(len(bonds.party(app)), cfg["HUNTER_PARTY_HP_PERCENT"])
        # 体力の率は、敵の体力に率を掛ける MOD（`319_`）が居るときの代わりの値。居なければ仲間の分だけ（`hunter.raise_for_party` と同じ）
        percent = cfg["HUNTER_HP_PERCENT"] if combat.enemy_scaler() else 100
        return percent * factor, cfg["HUNTER_DAMAGE_PERCENT"]

    def won(self, app, row):
        self.env.beaten(app, row)
        showdown.say(app, t(WIN_TEXT, name=row["name"], faction=row["data"].get("faction_name") or ""))


class MadeHunter(showdown.Story):
    """新しく作った刺客。戦闘と決着は `hunter.py` が前と同じに受け持ち、ここは仲間の反応だけを見る。"""

    own_battle = True
    rest_days = 0

    def __init__(self, env):
        self.env = env

    def opening(self, app, row, lang):
        return self.env.opening(app, row["data"], lang)

    def started(self, app, row):
        self.env.met(app, row["npc"])

    def situation(self, app, row, lang):
        return self.env.situation(app, row["npc"], lang)

    def scale(self, app, row):
        return 100, self.env.cfg()["HUNTER_DAMAGE_PERCENT"]

    def allowed(self, app, row, npc_id):
        return self.env.allowed(app, row, npc_id)


def install(env):
    """`env` は `hunter.install` の環境に、`appeared` / `met` / `opening` / `situation` を足したもの。"""
    ctx, write, worlds, rules = env.ctx, env.write, env.worlds, env.rules
    showdown.install(ctx, write)
    owner, made_owner = env.owner + ":adventurer", env.owner + ":made"

    def member_of(ledger, npc_id):
        """その人物が一員として属する勢力の id。居なければ None。"""
        row = rules.person_of(ledger or {}, npc_id)
        if row is None or row["role"] not in (rules.MEMBER, rules.OTHER):
            return None
        return row.get("faction") or rules.faction_of_town(ledger, row.get("town"))

    def allowed(app, row, npc_id):
        """自分の勢力が差し向けた刺客で、話し合いの後も不服のままの仲間は、離れることも敵に回ることもある。"""
        faction_id = row["data"].get("faction")
        if member_of(env.ensure(app), npc_id) != faction_id \
                or bonds.topic_view(app, npc_id, TOPIC_KEY.format(faction_id)) != bonds.RESENT:
            return ()
        return showdown.LEAVE, showdown.TURN

    def topic(app, npc_id):
        """自分の勢力が主人公を敵とみなしている仲間が、板挟みを打ち明ける話題。"""
        ledger = env.ensure(app)
        if not ledger or ledger.get("status") != rules.READY:
            return None
        faction_id = member_of(ledger, npc_id)
        faction = rules.faction_by_id(ledger, faction_id) if faction_id else None
        score = ((ledger.get("standing") or {}).get(faction_id) or {}).get("score", 0)
        if faction is None or rules.standing_stage(score) != HOSTILE_STAGE:
            return None
        return {"key": TOPIC_KEY.format(faction_id), "scene": lambda lang: t(
            TOPIC, _lang=lang, name=ui.character_name(app, npc_id), faction=faction["name"],
            player=showdown.player_name(app, lang))}

    bonds.declare_topic(env.owner, ctx, topic)

    def beaten(app, row):
        """冒険者を退けた。その勢力からの見られ方が下がるのは、作った刺客を討ったときと同じ。"""
        key, faction_id = worlds.playthrough(app), row["data"].get("faction")
        with worlds.lock:
            ledger = worlds.load(key)
            moves = rules.hunter_loss(ledger, faction_id, env.cfg()["HUNTER_STANDING_LOSS"])
            rules.apply_moves(ledger, moves)
            _written, changed = rules.record_moves(
                ledger, moves, day=ui.game_day(app), kind=rules.HUNTER,
                incident=env.prompt_text(INCIDENT).format(
                    faction=row["data"].get("faction_name") or "", name=row["name"]))
            worlds.save(key)
        write("hunter: adventurer {} beaten; standing {}".format(row["npc"], moves))
        if changed:
            env.notify(key)

    env.allowed, env.beaten = allowed, beaten
    showdown.provide(owner, ctx, Challenger(env))
    showdown.provide(made_owner, ctx, MadeHunter(env))

    def pick(app, ledger, faction):
        """差し向ける冒険者 `{"id", "former", "member"}`。合う人物が居なければ None。"""
        rows = []
        for row in showdown.candidates(app, gap=LEVEL_GAP):
            known = rules.person_of(ledger, row["id"])
            mine = member_of(ledger, row["id"])
            if known is not None and known["role"] == rules.DISSENTER \
                    and rules.faction_of_town(ledger, known.get("town")) == faction["id"]:
                continue                    # 内心で反感を持つ人物は、命じられても来ない
            if mine is not None and mine != faction["id"]:
                continue                    # よその勢力の一員は、この勢力の仕事を受けない
            rows.append(dict(row, member=mine == faction["id"]))
        pool = [row for row in rows if row["former"]] + [row for row in rows if not row["former"]][:NEAREST]
        return env.pick_rng.choice(pool) if pool else None

    def send(app, ledger, faction, priority, cancel_if):
        """冒険者を1人選んで差し向ける。差し向けたら True。"""
        chosen = pick(app, ledger, faction)
        if chosen is None:
            write("hunter: no adventurer fits {}; a new hunter is made".format(faction["name"]))
            return False
        text = APPEAR_FORMER if chosen["former"] else APPEAR_MEMBER if chosen["member"] else APPEAR_HIRED
        appear = t(text, faction=faction["name"], name=ui.character_name(app, chosen["id"]))
        return showdown.launch(app, owner, chosen["id"], {
            "faction": faction["id"], "faction_name": faction["name"], "former": chosen["former"],
            "member": chosen["member"]}, appear=appear, priority=priority, cancel_if=cancel_if)

    def split(app, faction_id):
        """同行者に、その勢力の一員で不服のままの人物が居るか（作った刺客でも仲間の反応を見る）。"""
        probe = {"data": {"faction": faction_id}}
        return any(allowed(app, probe, npc_id) for npc_id in bonds.party(app))

    def launch_made(app, npc_id, mark, appear, priority, cancel_if):
        """作った刺客に呼び止めさせる。現れたと控えるのは、会話が始まったとき（`MadeHunter.started`）。"""
        return showdown.launch(app, made_owner, npc_id, mark, appear=appear, priority=priority, cancel_if=cancel_if)

    return {"send": send, "split": split, "launch_made": launch_made}
