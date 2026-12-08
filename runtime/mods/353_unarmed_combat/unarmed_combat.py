# -*- coding: utf-8 -*-
"""素手でも筋力に見合ったダメージで戦えるようにする。

素のゲームは、主人公が武器を持っていないとき、素点 `get_base_damage_value(能力, 武器の攻撃力)`
（2 × √(能力 × 武器の攻撃力)）に武器の攻撃力として 1 を渡す。素点は 2√攻撃力 になり、攻撃力 420 でも 41、
敵の防御を超えずダメージは 1 になる（GAME.md §2.10.2）。仲間と敵は武器を見ない 2 × 攻撃力 で戦うので、主人公だけの問題。

この MOD は、主人公が武器を持たない手に限り、その 1 を素手の値（`rules.py`）に差し替える。

    物理  攻撃力 ＋ 格闘の熟練の★ × 2 × レベル係数 ＋ 籠手の防御力 × 籠手の割合
    魔法  魔力

##### ゲームのどこに触るか

- 素点 `scripts.functions:get_base_damage_value` を包み、1手（ローダの窓口 `battles` の ACTION）の中で、
  主人公が武器を持たず、渡る武器の攻撃力が 1 以下のときだけ差し替える。1手の外の呼び出しは触らない
- 物理か魔法かは、渡った能力の値を主人公の `attack_power` / `magic_power` と突き合わせて決める
- 武器と籠手は、ローダの窓口 `combat.attack` と `equipment.worn`（装備欄の MOD が無ければ本体の `equipments`）で読む。
  装備欄の MOD の腕の部位に限らず、身に着けている籠手なら数える（自由枠は数えない）
- 熟練は、素手の物理の素点を使った1手ごとに1回数え、`state/unarmed_combat/` に世界と主人公の組ごとに置く。
  ★が上がった手の後に、物語欄へ1行出す
- 画面左の能力欄の `Atk:N(+0)` の括弧に素手の値を出す（ローダの窓口 `status_text`）
- 素手のとき、人物欄のスキルの箱に熟練の★と回数の1行、マウスを乗せたときの説明に効いている量を出す
  （ローダの窓口 `sheet_text`。描くのは `121_ui_character_sheet`）
- 審判への送信のうち主人公の手番のもの（目印「今、プレイヤーである<名前>は」、英語のプロンプトは
  「Right now, the player <名前> 」）に、素手で戦っていることを1行足す（`llm.wrap_outgoing`。設定 `REFEREE_NOTE`。
  1行はプロンプトの言語ごとに持つ `NOTES`）
"""

from instantale_modloader import (battles, combat, equipment, frames, i18n, llm, sheet_text, state as loader_state,
                                  status_text, ui)

from . import rules

#: 画面の文の訳（`lang/<言語>.json`。TECH.md §5.17）。審判へ送る文は訳さない。
t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること。`tools/check_mods.py` が AST で突き合わせる）
GAUNTLET_PERCENT = 50          # 素手のとき、籠手の防御力を攻撃に足す割合（%）
REFEREE_NOTE = True            # 審判のプロンプトに、素手で戦っていることと熟練を書く

LOG_BASENAME = "unarmed_combat.log"
STATE_DIRNAME = "unarmed_combat"
OWNER = "353_unarmed_combat"
STORE_ATTR = "_instantale_unarmed_combat"

#: 窓口 `status_text` で書き換える順。333 の装備の合算（20）の後、130 の通貨（30）の前。
STATUS_ORDER = 25

#: 審判の送信の目印（主人公の手番。`output_data` の実記録の文面。319 と同じ）。
PLAYER_TURN_MARKER = "今、プレイヤーである{}は"

# ---- 文（ゲーム画面の文は常体）
RANK_UP = i18n.mark("格闘の熟練が★{stars}になった。")
#: 審判のプロンプトに足す1行（LLM へ送る文なので訳さない）。
NOTE ="【素手】{name}は武器を持たず、素手で戦っている（格闘の熟練 ★{stars}/5）。武器で打つ攻撃は拳や蹴りに置き換え、魔法などほかの行動は入力のとおりに描写する。"
NOTE_GAUNTLET = "【素手】{name}は武器を持たず、{gauntlet}を着けた素手で戦っている（格闘の熟練 ★{stars}/5）。武器で打つ攻撃は拳や蹴りに置き換え、魔法などほかの行動は入力のとおりに描写する。"

#: 審判の送信の目印と足す1行の、プロンプトの言語ごとの組（`llm.for_language` で引く。表に無い言語は日本語の原文）。
#: ゲームは英語表示では英語の審判のプロンプトを送る（GAME.md §2.12.3）。英語の目印は英語の審判のプロンプトの実物
#: （「Right now, the player <名前> has used the skill ...」）から写した。見出しの【】はゲームの英語のプロンプトと同じ形。
PLAYER_TURN_MARKERS = {"ja": PLAYER_TURN_MARKER, "en": "Right now, the player {} "}
NOTES = {
    "ja": (NOTE, NOTE_GAUNTLET),
    "en": ("【Unarmed】{name} has no weapon and is fighting bare-handed (unarmed mastery ★{stars}/5). "
           "Turn any weapon attack into punches and kicks, and narrate magic and other actions as the input describes.",
           "【Unarmed】{name} has no weapon and is fighting bare-handed while wearing {gauntlet} "
           "(unarmed mastery ★{stars}/5). "
           "Turn any weapon attack into punches and kicks, and narrate magic and other actions as the input describes."),
}
#: 人物欄のスキルの箱の1行（`121_ui_character_sheet` が窓口 `sheet_text` から読んで描く）。
SHEET_LINE = i18n.mark("格闘 ★{stars}({count}/{step})")
SHEET_LINE_TOP = i18n.mark("格闘 ★{stars}")
#: 人物欄のスキルの箱にマウスを乗せたときの説明の1件。
SHEET_NAME = i18n.mark("格闘の熟練 ★{stars}")
SHEET_STARS = i18n.mark("素手の攻撃 +{value}")
SHEET_GAUNTLET = i18n.mark("{gauntlet}: 素手の攻撃 +{value}")
SHEET_NEXT = i18n.mark("次の★まで素手で {left} 回")
SHEET_TEXT = i18n.mark("素手で攻撃した手ごとに上がり、★5 まで。武器を持っている間は効かない。")


def _store():
    """世代をまたぐ入れ物。プロセスに1つ。"""
    return loader_state.process_store(STORE_ATTR, {"worlds": None})


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    store = _store()
    if store["worlds"] is None:
        store["worlds"] = loader_state.WorldStore(ctx, STATE_DIRNAME, default=rules.new_skill, write=write)
    worlds = store["worlds"].rebind(ctx, write)
    #: 1手の間だけ立つ。`struck` は素手の物理の素点を使ったか。
    turn = {"open": False, "struck": False}
    said = set()

    def warn_once(key, line):
        if key not in said:
            said.add(key)
            write("WARN " + line)

    # ------------------------------------------------------------ 主人公の装備と熟練
    def player_of(app):
        return frames.attr(app, "player", None) if app is not None else None

    def worn_items(app, player):
        try:
            return [item for _region, item in equipment.worn(app, player, free=False)]
        except Exception:
            ctx.log_exc("unarmed combat: cannot read the worn items")
            return []

    def armed(app, player, items):
        """武器を持っているか。窓口 `combat` の答え（装備欄の合算）か、身に着けている品の武器で見る。"""
        if combat.attack(app, player):
            return True
        return any(rules.is_weapon(item) for item in items)

    def skill_of(app):
        """熟練の記録 `(鍵, {count})`。世界名が読めないときは鍵が None で、記録は空（読み書きしない）。"""
        key = loader_state.playthrough_key(app)
        if not key or key == loader_state.UNKNOWN_WORLD:
            return None, rules.new_skill()
        return key, worlds.load(key)

    def stars_of(app):
        return rules.stars_of(rules.skill_count(skill_of(app)[1]))

    def unarmed_now(app):
        """素手なら `{player, stars, gauntlet, gauntlet_value}`、武器を持っているか読めなければ None。"""
        player = player_of(app)
        if player is None:
            return None
        items = worn_items(app, player)
        if armed(app, player, items):
            return None
        gauntlet, value = rules.gauntlet_of(items)
        return {"player": player, "stars": stars_of(app), "gauntlet": gauntlet, "gauntlet_value": value}

    def physical_value(app, now):
        player = now["player"]
        return rules.unarmed_value(frames.attr(player, "attack_power", None),
                                   frames.attr(player, "experience_level", None), now["stars"],
                                   now["gauntlet_value"], GAUNTLET_PERCENT)

    # ------------------------------------------------------------ 素点
    @ctx.wrap("scripts.functions:get_base_damage_value", required=False, safe=True)
    def get_base_damage_value(orig, *args, **kwargs):
        """主人公の素点。素手の手だけ、武器の攻撃力 1 を素手の値に差し替える（通るのは主人公の手だけ。GAME.md §2.10.2）。

        引数は (character_attack, weapon_attack)。受け取った形のまま渡し、`weapon_attack` だけを差し替える。
        """
        try:
            if turn["open"]:
                args, kwargs = substitute(args, kwargs)
        except Exception:
            ctx.log_exc("unarmed combat: cannot substitute the bare hand")
        return orig(*args, **kwargs)

    def substitute(args, kwargs):
        power = frames.arg(args, kwargs, "character_attack", 0)
        weapon = frames.arg(args, kwargs, "weapon_attack", 1)
        weapon_value = rules.number(weapon)
        if weapon_value is None or weapon_value > 1 or rules.number(power, 0) <= 0:
            return args, kwargs
        app = ui.find_app()
        now = unarmed_now(app)
        if now is None:
            return args, kwargs
        player = now["player"]
        kind = rules.kind_of_power(power, frames.attr(player, "attack_power", None),
                                   frames.attr(player, "magic_power", None))
        if kind == "unknown":
            warn_once("unknown:{}".format(power),
                      "the ability {!r} is neither attack_power {!r} nor magic_power {!r}; "
                      "counted as physical".format(power, frames.attr(player, "attack_power", None),
                                                   frames.attr(player, "magic_power", None)))
        physical = kind != "magical"
        value = rules.unarmed_value(power, frames.attr(player, "experience_level", None), now["stars"],
                                    now["gauntlet_value"], GAUNTLET_PERCENT, physical=physical)
        if value is None:
            return args, kwargs
        args, kwargs, _ = frames.replace_arg(args, kwargs, "weapon_attack", 1, value)
        if physical:
            turn["struck"] = True
        write("bare hand: {} {:g} x {:g} -> {:g} (stars {}{})".format(
            "physical" if physical else "magical", rules.number(power), weapon_value, value, now["stars"],
            ", gauntlet {:g} at {}%".format(now["gauntlet_value"], GAUNTLET_PERCENT)
            if physical and now["gauntlet"] is not None else ""))
        return args, kwargs

    # ------------------------------------------------------------ 1手と熟練
    def action_before(call):
        turn["open"], turn["struck"] = True, False

    def action_after(call):
        struck = turn["struck"]
        turn["open"], turn["struck"] = False, False
        if not struck or getattr(call, "error", None) is not None:
            return
        app = call.app or ui.find_app()
        try:
            count_blow(app)
        except Exception:
            ctx.log_exc("unarmed combat: cannot count the blow")

    def count_blow(app):
        with worlds.lock:
            key, record = skill_of(app)
            if key is None:
                warn_once("unknown world", "the world is unknown; the blow is not counted")
                return
            before = rules.stars_of(rules.skill_count(record))
            record["count"] = rules.skill_count(record) + 1
            worlds.save(key)
        count = record["count"]
        stars = rules.stars_of(count)
        write("blow: count {} stars {} -> {} (next in {})".format(count, before, stars, rules.to_next(count)))
        if stars > before:
            say(app, t(RANK_UP, stars=stars))
            status_text.repaint(app)

    def say(app, text):
        try:
            app.add_text(text)
        except Exception:
            ctx.log_exc("unarmed combat: add_text failed")

    battles.on(OWNER, ctx, (battles.ACTION,), before=action_before, after=action_after, always=True,
               write=write)

    # ------------------------------------------------------------ 能力欄
    def status_line(text, app):
        """能力欄の `Atk:N(+0)` の括弧に素手の値を出す（ローダの窓口 `status_text`）。"""
        if app is None or not isinstance(text, str) or "(+0)" not in text:
            return None
        now = unarmed_now(app)
        if now is None:
            return None
        restated = rules.restate_attack(text, physical_value(app, now))
        return None if restated == text else restated

    status_text.on(OWNER, ctx, status_line, order=STATUS_ORDER, write=write)

    # ------------------------------------------------------------ 人物欄
    def sheet_entry(app, character):
        """人物欄のスキルの箱に出す格闘の熟練（ローダの窓口 `sheet_text`）。主人公が素手のときだけ。"""
        player = player_of(app)
        if player is None or character is not player:
            return None
        now = unarmed_now(app)
        if now is None:
            return None
        count = rules.skill_count(skill_of(app)[1])
        stars = rules.stars_of(count)
        step = rules.next_step(count)
        line = (t(SHEET_LINE_TOP, stars=stars) if step is None
                else t(SHEET_LINE, stars=stars, count=count, step=step))
        effects = []
        if stars:
            effects.append(t(SHEET_STARS, value=rules.shown(
                rules.star_bonus(frames.attr(player, "experience_level", None), stars))))
        gauntlet = rules.gauntlet_bonus(now["gauntlet_value"], GAUNTLET_PERCENT)
        if now["gauntlet"] is not None and rules.shown(gauntlet) > 0:
            effects.append(t(SHEET_GAUNTLET, gauntlet=frames.attr(now["gauntlet"], "name", None) or "",
                             value=rules.shown(gauntlet)))
        if step is not None:
            effects.append(t(SHEET_NEXT, left=step - count))
        return {"line": line,
                "detail": {"name": t(SHEET_NAME, stars=stars), "effects": effects, "text": t(SHEET_TEXT)}}

    sheet_text.on(OWNER, ctx, sheet_entry, section=sheet_text.SKILLS, write=write)

    # ------------------------------------------------------------ 審判への一言
    def rewrite_outgoing(texts, site):
        if not REFEREE_NOTE:
            return None
        app = ui.find_app()
        if app is None or not getattr(app, "in_battle", 0):
            return None
        now = unarmed_now(app)
        name = frames.attr(now["player"], "name", None) if now else None
        if not name:
            return None
        gauntlet = frames.attr(now["gauntlet"], "name", None) if now["gauntlet"] is not None else None
        # 目印と1行は今のプロンプトの言語の組（英語表示では英語の審判のプロンプトに英語の1行）
        bare, gloved = llm.for_language(NOTES, fallback="ja")
        marker = llm.for_language(PLAYER_TURN_MARKERS) or PLAYER_TURN_MARKER
        note = (gloved.format(name=name, gauntlet=gauntlet, stars=now["stars"]) if gauntlet
                else bare.format(name=name, stars=now["stars"]))
        result = rules.add_note(texts, marker.format(name), note)
        if result is not None:
            write("referee: told it {} fights bare-handed ({})".format(name, site))
        return result

    llm.wrap_outgoing(ctx, rewrite_outgoing, label="unarmed combat")

    ctx.log("unarmed combat: gauntlet={}% referee_note={} (log -> {})".format(
        GAUNTLET_PERCENT, REFEREE_NOTE, LOG_BASENAME))
