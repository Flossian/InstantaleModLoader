# -*- coding: utf-8 -*-
"""追手（手配されていると、土地を跨いで追手が来る）。遊び方は DOC.md「追手」。

`316_bounty_hunter` を取り込んだもの（316 は取込済）。振る舞いは 316 の版8 のまま。
ここに書くのは**なぜこの形にしたか**だけ。設定は `env.cfg.HUNTER_*` / `BOUNTY_*` をその場で読む。

##### 追手を発明しない（`enemy_type='guard'` を借りる）

ゲームには手配された者へ衛兵を差し向ける仕掛けが元からある
（GAME.md §2.20 / VERIFICATION_LOG.md §2.51）。

    BattleStartManager(app, 'guard', None) -> execute -> start_battle
      -> create_guard_enemies -> guard_npc_generator / generate_enemy_instance…

だからこの機能がするのは「このマネージャを組んで `process_choice` に乗せる」だけ。
敵を自分で作らないので、`Character` の33項目もセーブへの書き込みも無い。

強さも同じで、`create_guard_enemies` の中から呼ばれる2箇所に届く**難易度の数1つ**を
差し替えるだけ。式は発明しない（レベルも能力値もゲームがそこから決める）。
組むのと差し替えはローダの窓口 `guards`（TECH.md §3.3.10。脱獄の決行（`prison`）と共有）。

##### 契機は「決める」だけ。起こすのは画面が整った合図の中

契機（土地・施設・日数・自由行動）は**どれも場面の途中**で来る。
土地の移動は `辿り着いた。` より前に `execute` が返り、
宿泊は部屋を選んだ後の日数送りで発火し、
自由行動は `in_free_input` が立ったまま呼ばれる。

以前は「手が空くのを待つ」ポーリングで凌いでいたが、
自由入力の後には推論・画像生成・場面移動が続くので、
**静かな瞬間は場面の途中にも現れる**。当て推量だった。

そこで契機では控え（`memo["due"]`）を置くだけにして、起こすのは

    InstantaleApp.refresh_choice_buttons     ← ゲームが選択肢を組み直した合図

の中だけにした。この入口は画面が変わるたびに1回来て、そのとき本文は流れ終わっていて、
並んでいる選択肢から**今どの場面か**も読める（実測。VERIFICATION_LOG.md §2.56）。
まだ場面の中なら控えを残し、次に画面が整ったときに出る。

##### 割り込まない相手

| 相手 | 見分け方 |
| --- | --- |
| 多段の場面（宿泊・訓練・賭博ほか） | 並んでいる選択肢のクラス名（`SEQUENCE_MARKS`）。旗でも手待ちでも捕まらない。`Display...Choice` は品書きなので数えない |
| 戦闘 | 旗と `current_enemy_dict`。戦闘中は控えすら置かない（置くと戦闘の直後に次の戦闘が始まる） |
| ゲーム自身の衛兵 | `BattleStartManager.__init__` を包み、自分が組んだぶん（`memo["building"]`）以外で `enemy_type='guard'` のものを数える。出たら控えを落とし、1回の遭遇として数える。依頼中の戦闘と闘技場は数えない（数えるとクエスト1回で追手が止まる） |
| 服役中 | 刑が始まったら（`ImprisonmentStartManager.execute`）決まっていた追手を落とし、牢を出るまで抽選も起こすこともしない。牢の中は、服役の選択肢が並んでいるか、ほかの機能がローダの窓口 `confinement` で知らせているか（脱獄の一覧）で見る。服役の年は暦が進むので、見ないとその間に追手が決まり、脱獄の一覧を開いた画面で起きた |
| 服役明け | `ImprisonmentEndManager.execute`（釈放）の後に追手の間を数え直す。釈放を通らずに牢の外へ出たとき（脱獄）は、牢の外の画面に戻ったところで服役中の印を下ろす |
| 決まった後に軽くなった | 起こす直前に手配を測り直し、出す条件を割っていたら出さない（釈放でその土地が平常に戻った・罰金を納めた など） |

##### 作り替えるのは自分の戦闘の中だけ

難易度の差し替えも改名も、**自分が組んだマネージャの `start_battle` の中**でしか開かない
（改名は `memo["phase"]` と同一のインスタンスか、難易度は `guards` が組んだマネージャに付けた印で見る）。
以前は時間で開けていて、その窓の中でゲームが出した衛兵まで強くして改名していた。

改名は敵が揃った直後（最初の1手より前）。
鍵は戦闘中の1手ごとの識別に使われる（GAME.md §2.10）ので、
**入れ物は作り直さず** `clear` + `update` で中身だけ入れ替える。

##### 倒しても手配度は増やさない

ゲームは衛兵との戦闘の後にその土地の手配度を 10 下げる（手配の有無に関わらず）。
そのままだと追手が追手を呼ぶので、出す直前の値を控えて戻す（`HUNTER_KEEP_WANTED`）。

戻すのは**下がった側だけ**、**追手を出した土地だけ**。
下がる時機は一定ではない（戦闘の終わりの回と、それより後の回がある）ので、
戦闘の終わりと、その後に画面が整うたびに見る。逃げて終わった回もここで拾われる。
見張る回数は戦闘の外の合図だけで数える（手番ごとの合図で尽きないように）。

##### 押されていないぶんを補う

ボタンから入る戦闘では、押下の流れの中でゲームが選択肢を塗り直す。
こちらは押さずに起こすのでその1手が抜け、
選択肢の多い画面から入ると**右の欄（溢れたぶんを出す欄）が開いたまま**残り、
戦闘の情報欄と重なる。
取り残された右の欄はローダの窓口 `choices` がどの場面でも畳み直す（TECH.md §3.3.14）。

##### 時計を見ない

区切りは**合図の回数**と**ゲーム内の日数**だけ。
秒で区切ると、待っている間にゲームが何をしていたかと無関係に時間だけが過ぎる
（実機で踏んだ不具合はどれも「秒は経ったが場面は終わっていない」形だった）。

`Clock.schedule_once(..., 0)` を使うが、これは待ちではなく次のフレームまで譲るもの。
追手を起こす前に、ゲームが選択肢を塗り終えるまでフレームを譲ることがある（上限は `PAINT_WAIT_FRAMES`）。

##### 倒すと前金

追手に勝つと、追手の難易度での依頼1件の報酬（ゲームの `get_quest_reward`）× 割合の前金が入る。
勝ったかどうかはゲームの `end_type`（`'won'`）で見る。逃げた回（`'escaped'`）は何も無い。
窓口 `wanted.hunt_ended` へも勝敗つきで知らせる（ほかの MOD が追手の戦闘に何かを足せる）。

##### 記録・控え

記録は `out/bounty_hunter_send.log`。来た回も、来なかった回とその理由も1行ずつ。
控えは `state/bounty_hunter/<世界名>.json`（316 の頃と同じ置き場と形。取り込んだ後もそのまま読む）。

`BattleStartManager` の組み立て・始まりと `BattleEndManager.end_phase` はローダの窓口 `battles` に預ける
（引数は窓口が受け取った形のまま元の関数へ渡す。TECH.md §3.3.21）。
"""

import sys

from instantale_modloader import (arrivals, battles, choices, confinement, durations, frames, guards, i18n, llm,
                                  loads, showdown, ui, wanted)
from instantale_modloader.state import WorldStore, world_key

from . import bounty, hunt, outlaw_rules

t = i18n.translator(__file__)

LOG_BASENAME = "bounty_hunter_send.log"

# 通算日数と最後に追手が来た日の控え。世界ごとに1つ。
# セーブには書かない（`state/` は遊びの続きの置き場。TECH.md §3.11）。
# 316 の頃と同じ名前（取り込んだ後も同じファイルを読む）。
STATE_DIRNAME = "bounty_hunter"

# ゲーム自身の衛兵の戦闘を指す語（実測。GAME.md §2.20）。
# 依頼中の遭遇・ボス（'in_quest'）と闘技場（'colosseum'）は衛兵ではないので数えない。
GUARD_ENEMY_TYPE = "guard"

# 寿命はどれも**画面が整った合図の回数**で数える（秒は数えない）。
DUE_MAX_SIGNALS = 20        # 決めたのに出せないまま過ぎたら捨てる
ARM_MAX_SIGNALS = 20        # 出したのに戦闘が始まらないまま過ぎたら控えを降ろす
PROTECT_MAX_SIGNALS = 10    # 倒したぶんの手配度を見張る間（長いと戦闘の外の罪まで戻す）
PAINT_WAIT_FRAMES = 60      # 追手を起こす前に、選択肢が塗り終わるのを待つフレームの数

# `process_choice` に渡す文字列（押されたボタンの文字の代わり）。
# 画面のボタンとしては使わない（TECH.md §6.2）。
CHOICE_TEXT = "追手"

#: 追手に勝ったときの1行。
BOUNTY_TEXT = i18n.mark("倒した追手の懐から、賞金の前金{amount}ゴールドを抜き取った。")
#: 設定 `HUNTER_ANNOUNCE`（入口の定数）の既定の文。値がこれと同じときだけ訳を引く（手で書いた文は書いたまま）。
DEFAULT_ANNOUNCE_TEXT = i18n.mark("首にかけられた賞金を目当てに、追手が行く手を塞いだ。")
#: 設定 `HUNTER_NAME` の既定の名前。値がこれと同じときだけ訳を引く（`DEFAULT_ANNOUNCE_TEXT` と同じ）。
#: 原文のまま付けていたころは、英語のゲームで敵が `賞金稼ぎ1` になった（2026-12-08 の実機）。
#: 連番はゲームと同じく空白なしで付ける（英語のゲームの敵も `Gravehound1`。`renamed_keys`）。
DEFAULT_HUNTER_NAME = i18n.mark("賞金稼ぎ")
#: ゲームの `BattleEndManager(app, end_type)` で勝ったときの `end_type`（GAME.md §2.10）。
WON_END_TYPE = "won"
#: 依頼の報酬を引くゲームのヘルパの置き場（`get_quest_reward(難易度)`）。
FUNCTIONS_MODULE = "scripts.functions"

# 追手を出せない状態。ゲーム自身の旗で、既に別の場面が進んでいることの合図。
# 全部は見ない（`in_shopping` はロード後に立ちっぱなしのことがある。GAME.md §2.7）。
BLOCKING_FLAGS = ("in_battle", "in_boss_battle", "in_colosseum_battle",
                  "in_conversation", "in_free_input")

# そのうち戦闘の旗（ローダの `ui.BATTLE_FLAGS`）。**戦闘中は控えすら置かない**
# （置くと、その戦闘が終わった瞬間に次の戦闘が始まる）。
BATTLE_FLAGS = ui.BATTLE_FLAGS

# 服役の選択肢の目印（`ImprisonmentStartManager` / `ImprisonmentPhaseManager` / `ImprisonmentEndManager`。GAME.md §2.20）。
IMPRISONMENT_MARK = "Imprisonment"


# **多段の場面**の目印（選択肢のクラス名に含まれる語。GAME.md §2.2）。
# 宿泊のように旗でも手待ちでも捕まらない場面があり、
# そこへ割り込むと続きの場面が消える（実機で踏んだ）。
SEQUENCE_MARKS = (
    "Vacation", "Training", "Labor", "Imprisonment", "Trial", "Begging",
    "Colosseum", "HighLow", "Slot", "RussianRoulette",
    "Quest", "Battle", "Loot", "Conversation", "Utterance",
    "Employ", "Citizenship", "MedicalTreatment", "Reinforcement",
    "Enchantment", "Craft", "Shopping", "Execution", "SkillChoice",
    "FreeInput", "Epilogue", "GameOver", "DieFromOldAge",
)


def renamed_keys(keys, name):
    """`{古い鍵: 新しい鍵}`。連番は元の鍵から写す（実測は `衛兵1`〜`衛兵3`）。

    ぶつかる鍵は付け替えない（同じ鍵の敵が2体になるほうが害が大きい）。
    """
    if not name:
        return {}
    taken, mapping = set(keys), {}
    for order, key in enumerate(keys, start=1):
        text = str(key)
        digits = ""
        while text and text[-1].isdigit():
            digits, text = text[-1] + digits, text[:-1]
        new_key = name + (digits or str(order))
        if new_key == key or new_key in taken:
            continue
        taken.add(new_key)
        mapping[key] = new_key
    return mapping


def hunter_name(setting):
    """追手の名前の画面の形。既定の名前（`DEFAULT_HUNTER_NAME`）のときだけ今の言語に引き、手で書いた名前は書いたまま。"""
    name = str(setting or "").strip()
    return t(DEFAULT_HUNTER_NAME) if name == DEFAULT_HUNTER_NAME else name


def rename_enemies(enemies, name):
    """敵の鍵と名前を付け替える。付け替えた数を返す。

    **入れ物は作り直さない。**
    ゲーム側がこの辞書を握っているので、
    別の辞書に入れ替えると握っている先が古いままになる。
    """
    if not isinstance(enemies, dict) or not enemies or not name:
        return 0
    mapping = renamed_keys(list(enemies), name)
    if not mapping:
        return 0
    rebuilt = {}
    for key, character in enemies.items():
        try:
            character.name = name
        except Exception:
            pass                      # 名前が書けない敵も鍵だけは付け替える
        rebuilt[mapping.get(key, key)] = character
    enemies.clear()
    enemies.update(rebuilt)
    return len(mapping)


def sequence_in(names):
    """多段の場面の最中なら、その目印になったクラス名。無ければ `None`。

    `Display...Choice`（品書き）は数えない。
    数えると、宿屋やギルドに立っているだけで追手が来なくなる。
    """
    for name in names or ():
        if not name or name.startswith("Display"):
            continue
        if any(mark in name for mark in SEQUENCE_MARKS):
            return name
    return None


def sequence_on_screen(app):
    """今並んでいる選択肢から、多段の場面の最中かを見る。"""
    buttons = getattr(app, "buttons", None)
    if not isinstance(buttons, (list, tuple)):
        return None
    return sequence_in([ui.spec_cls_name(entry) for entry in buttons])


def fighting(app):
    """いま戦闘中か。理由の一覧を返す（空なら戦闘中ではない）。旗に加えて敵が居ることも数える。"""
    reasons = ui.battle_flags(app)
    enemies = getattr(app, "current_enemy_dict", None)
    if isinstance(enemies, dict) and enemies:
        reasons.append("current_enemy_dict")
    return reasons


def blocked_by(app):
    """追手を出せない理由。空なら出せる。"""
    reasons = ui.busy_flags(app, flags=BLOCKING_FLAGS)
    enemies = getattr(app, "current_enemy_dict", None)
    if isinstance(enemies, dict) and enemies:
        reasons.append("current_enemy_dict")
    scene = sequence_on_screen(app)
    if scene:
        reasons.append("場面の最中({})".format(scene))
    return reasons


def install(env):
    ctx, cfg = env.ctx, env.cfg
    #: ローダの窓口（`arrivals` / `durations` / `loads` / `wanted` / `choices`）での持ち主の名前。
    owner = env.owner + ":hunter"
    write = ctx.logger(LOG_BASENAME)
    screen = ui.Screen(ctx, write, tag="bounty hunter")
    # 「次のフレーム・メインスレッド」。ゲームの外ではその場で実行される（TECH.md §5.1.3）。
    schedule = ui.scheduler(ctx, "bounty hunter")

    # 控え。`world` はどの世界のぶんを読んでいるかで、切り替わったら読み直す。
    memo = {"world": None, "days": 0.0, "last": None,
            # 追手の1回ぶん。`phase` は自分が組んだマネージャそのもので、
            # ゲーム自身の衛兵と取り違えないための唯一の手がかり。
            "phase": None, "arm_signals": 0, "building": False,
            "protect": None,
            # 出した追手1回ぶんの中身（難易度と重さ）。戦闘が始まったら `hunting` へ移す。
            "hunt_plan": None,
            # いま追手の戦闘の最中か。終わりで窓口（`wanted.hunt_ended`）へ知らせて捨てる。
            "hunting": None,
            # 「出すと決まった」控え。起こすのは画面が整った合図の中。
            "due": None,
            # この画面で抽選を1回済ませたか（1つの行動で何度も回さない）。
            "rolled": False,
            # 刑が始まってから牢を出るまで。立っている間は抽選も起こすこともしない。
            "jailed": False}

    def difficulty(total):
        return hunt.difficulty_of(total, cfg.HUNTER_DIFFICULTY_BASE,
                                  cfg.HUNTER_DIFFICULTY_PER_WANTED, cfg.HUNTER_DIFFICULTY_MAX)

    def should_send(here, total):
        return hunt.should_send(here, total, cfg.HUNTER_START_WANTED, cfg.HUNTER_START_TOTAL)

    # ------------------------------------------------------------ 控えの出し入れ
    # 控えの出し入れ（場所・読み・キャッシュ・書き）は `state.WorldStore` に
    # 1つだけある。MOD ごとに写すとずれるため。
    memo_store = WorldStore(ctx, STATE_DIRNAME, write=write)

    def load_memo(app):
        """世界が変わっていたら読み直す。読めなければ 0 日から始める。"""
        key = world_key(app)
        if key == memo["world"]:
            return
        saved = memo_store.load(key)
        memo["world"] = key
        memo["jailed"] = False          # 別の世界・読み直した世界。牢の中なら画面から拾い直す（`imprisoned`）
        memo["due"] = None              # 前の世界で決まった追手を持ち越さない
        memo["protect"] = None          # 前の世界の手配度の見張りを持ち越さない（同じ id の土地へ書き戻しうる）
        memo["days"] = saved.get("days", 0.0) or 0.0
        memo["last"] = saved.get("last")
        write("控えを読んだ: 世界={} 通算={}日 前回={}".format(
            key, memo["days"], memo["last"]))

    def jail_reason(app):
        """いま牢の中だと画面か窓口から分かるなら、その理由。"""
        names = [ui.spec_cls_name(entry) for entry in (getattr(app, "buttons", None) or [])]
        if any(name and IMPRISONMENT_MARK in name and not name.startswith("Display") for name in names):
            return "服役の選択肢が並んでいる"
        why, by = confinement.why(app)
        if why:
            return "{}（{}）".format(why, by)
        return None

    def imprisoned(app):
        """服役中なら理由。刑が始まってから牢を出るまで、追手は決めないし起こさない。"""
        reason = jail_reason(app)
        if reason:
            memo["jailed"] = True       # ロードで戻った牢の中も、ここで拾い直す
            return reason
        return "服役中" if memo["jailed"] else None

    def save_memo(app):
        memo_store.save(world_key(app),
                        {"days": memo["days"], "last": memo["last"]})

    # ------------------------------------------------------ 難易度の差し替え
    # 差し替えはローダの `guards`（組んだマネージャの `start_battle` の中だけ開く）。
    guards.install(ctx)

    def arm(phase, level):
        """この追手1回ぶんを開く。**目印は組んだマネージャそのもの**。"""
        memo["phase"] = phase
        guards.arm(phase, level)
        memo["arm_signals"] = 0

    def in_flight():
        """追手を出したが、まだ敵が揃っていない状態か。

        数えるのは合図の回数。
        戦闘が始まっていればその合図には戦闘の画面が出ているので、
        ここで数が伸びるのは**始まらなかったとき**だけになる。
        """
        if memo["phase"] is None:
            return False
        if memo["arm_signals"] > ARM_MAX_SIGNALS:
            write("追手が出ないまま画面が{}回変わった。控えを降ろす".format(
                ARM_MAX_SIGNALS))
            disarm()
            return False
        return True

    def disarm():
        if memo["phase"] is not None:
            guards.arm(memo["phase"], None)
        memo["phase"] = None
        memo["hunt_plan"] = None

    # -------------------------------------------------- 倒したぶんを戻す
    def protect(app):
        """追手を出す直前の手配度を控える。戻す相手はこの土地1つだけ。"""
        memo["protect"] = None
        if not cfg.HUNTER_KEEP_WANTED:
            return
        player = getattr(app, "player", None)
        area_id = ui.area_id_of(ui.current_area(app))
        before = ui.lawfulness_of(ui.area_record(player, area_id))
        if before is None:
            write("手配度が読めない土地（{}）。倒したぶんは戻せない".format(area_id))
            return
        memo["protect"] = {"area": area_id, "value": before, "signals": 0}

    def restore(app, why):
        """下がっていたら控えの値へ戻す。戻したら True。

        **下がった側だけ**を戻す。
        戦闘の最中に手配が軽くなった（罰金を払った）のなら、それは追手の話ではない。
        """
        guard = memo["protect"]
        if guard is None:
            return False
        if guard["signals"] > PROTECT_MAX_SIGNALS:
            memo["protect"] = None
            return False
        player = getattr(app, "player", None)
        entry = ui.area_record(player, guard["area"])
        now_value = ui.lawfulness_of(entry)
        if now_value is None or now_value >= guard["value"]:
            return False
        if ui.set_lawfulness(entry, guard["value"]):
            memo["protect"] = None          # 戻したら見張りは閉じる
            write("{}: 追手を倒したぶんの手配度を戻した 土地={} {} -> {}".format(
                why, guard["area"], now_value, guard["value"]))
            return True
        write("{}: 手配度を書き戻せなかった 土地={} {}".format(
            why, guard["area"], now_value))
        return False

    def count_signal(app):
        """合図が来たときに、控えの寿命を1つずつ進め、抽選の権利を戻す。

        手配度の見張りは**戦闘中の合図では進めない**。
        合図は戦闘の手番ごとにも来るので、数えると長い戦闘の間に見張りが尽き、
        手配度が下がる戦闘の後には何も戻らない。
        """
        memo["rolled"] = False
        keys = ("due",) if fighting(app) else ("due", "protect")
        for key in keys:
            record = memo[key]
            if isinstance(record, dict):
                record["signals"] = record.get("signals", 0) + 1
        if memo["phase"] is not None:
            memo["arm_signals"] += 1

    # ------------------------------------------------------------ 出すか決める
    def measure(app):
        """(今いる土地の重さ, 合計) を返す。"""
        by_area = ui.lawfulness_by_area(getattr(app, "player", None))
        here = hunt.area_weight(by_area, ui.area_id_of(ui.current_area(app)))
        return here, hunt.total_weight(by_area)

    def visit(trigger, app, enabled):
        """契機を1つ通す。**戻す側は契機が切ってあっても働く。**

        戦闘の終わりで捕まえ損ねた手配度は、次にここへ来たときに拾う
        （逃げて終わった回がこれで拾われる。見張っている1分の間だけ）。
        """
        if app is None:
            return
        load_memo(app)
        restore(app, trigger)
        if enabled and cfg.HUNTER_ENABLED:
            consider(trigger, app)

    def consider(trigger, app):
        """出すかどうかを決めるだけ。**ここでは起こさない。**

        起こすのはゲームが「選択肢を組み直した」と言ってきたとき
        （`refresh_choice_buttons`）。
        契機の瞬間はまだ本文も場面も動いている最中でありうる。
        """
        jailed = imprisoned(app)
        if jailed:
            if memo["due"] is not None:
                memo["due"] = None
                write("{}: {}。決まっていた追手を落とした".format(trigger, jailed))
            return
        here, total = measure(app)
        if not should_send(here, total):
            return
        battle = fighting(app)
        if battle:
            write("{}: {} なので出さない".format(trigger, ", ".join(battle)))
            return
        if in_flight():
            write("{}: 追手が既に向かっている。見送る".format(trigger))
            return
        if memo["due"] is not None:
            return
        if not hunt.ready(memo["days"], memo["last"], cfg.HUNTER_COOLDOWN_DAYS):
            write("{}: 手配 ここ{} 合計{} だが、前回から{:.0f}日（{}日空ける）".format(
                trigger, here, total, memo["days"] - (memo["last"] or 0),
                cfg.HUNTER_COOLDOWN_DAYS))
            return
        if memo["rolled"]:
            # 1つの行動で契機が何度も来る（土地の移動は日数送りと到着の2回、
            # 日数送り自体も複数回来る）。そのたびに回すと実効の発生率が
            # `1-(1-p)^n` になって設定より高くなる。画面が変わるまで1回だけ。
            return
        memo["rolled"] = True
        # 訳ありの裏稼業の冒険者を連れていると上がる（`outlaws`）
        chance = outlaw_rules.hunter_chance(cfg.HUNTER_CHANCE_PCT, outlaw_rules.along(env, app), cfg)
        if cfg._RNG.random() * 100.0 >= chance:
            write("{}: 手配 ここ{} 合計{} で抽選に外れた（発生率{}%）".format(
                trigger, here, total, chance))
            return
        level = difficulty(total)
        memo["due"] = {"trigger": trigger, "here": here, "total": total,
                       "difficulty": level, "signals": 0}
        write("{}: 追手が決まった。手配 ここ{} 合計{} 難易度{}。"
              "画面が整うのを待つ".format(trigger, here, total, level))

    def sheltered(app):
        """衛兵と追手が来ない施設（裏の事務所）に居るなら、その名前。"""
        sanctuary = getattr(env, "sanctuary", None)
        return sanctuary(app) if callable(sanctuary) else None

    def adventurer_stays_away(app):
        """冒険者の追手が現れるのを待つ間に、来る理由が無くなったら、その理由。"""
        reason = imprisoned(app) or sheltered(app)
        if reason:
            return reason
        return None if cfg.HUNTER_ENABLED and should_send(*measure(app)) else "手配が軽くなった"

    def standing_down(app):
        """起こすのをやめる理由。無ければ `None`。"""
        reasons = blocked_by(app)
        return ", ".join(reasons) if reasons else None

    def launch(app):
        """ゲームの衛兵の戦闘を起こす。**画面が整った合図の中からだけ呼ぶ。**"""
        load_memo(app)                  # 決まった後に別の世界を読んでいたら、ここで控えを落とす
        due = memo["due"]
        if due is None:
            return
        if not cfg.HUNTER_ENABLED:
            memo["due"] = None
            write("{}: 追手を切った。決まっていた追手は出さない".format(due["trigger"]))
            return
        if due["signals"] > DUE_MAX_SIGNALS:
            memo["due"] = None
            write("{}: 画面が{}回変わっても出せなかった。今回は出さない".format(
                due["trigger"], DUE_MAX_SIGNALS))
            return
        jailed = imprisoned(app)
        if jailed:
            memo["due"] = None
            write("{}: {}。追手は出さない".format(due["trigger"], jailed))
            return
        if showdown.engaged(app):
            # 世界に居る人物との対決が進んでいる・待っている。控えを残すと続けて2人に襲われるので、今回は見送る。
            memo["due"] = None
            write("{}: ほかの対決があるので、今回は出さない".format(due["trigger"]))
            return
        reason = standing_down(app)
        if reason:
            # まだ場面の中。控えは残すので、次に画面が整ったときに出る。
            return
        place = sheltered(app)
        if place:
            # 衛兵と追手が来ない施設（裏の事務所）の中。控えは残し、出て画面が整ったところで出る（`sanctuary`）。
            if not due.get("held"):
                due["held"] = True
                write("{}: {} の中なので、出るまで待つ".format(due["trigger"], place))
            return
        memo["due"] = None
        # 決めてから起こすまでの間に手配が軽くなっていれば出さない。強さは今の重さで決め直す。
        here, total = measure(app)
        if not should_send(here, total):
            write("{}: 決まった後に手配が軽くなった（ここ{} 合計{}）。出さない".format(
                due["trigger"], here, total))
            return
        due = dict(due, here=here, total=total, difficulty=difficulty(total))
        # 世界に居る冒険者が賞金を目当てに来ることがある（`bounty`）。合う人物が居なければ、いつもの追手。
        # 追手の間は、冒険者が現れたとき（`adventurer_began`）に数える。待つ間に取りやめたら数えない。
        if send_adventurer(app, {"difficulty": due["difficulty"], "here": here, "total": total},
                           lambda: adventurer_stays_away(app)):
            return
        memo["building"] = True
        try:
            phase = guards.build(app)
        finally:
            memo["building"] = False
        if phase is None:
            write("BattleStartManager を組めなかった。追手は出せない")
            return
        arm(phase, due["difficulty"])
        memo["hunt_plan"] = {"difficulty": due["difficulty"], "here": due["here"],
                             "total": due["total"]}
        protect(app)
        announce = cfg.HUNTER_ANNOUNCE
        if announce == DEFAULT_ANNOUNCE_TEXT:
            announce = t(DEFAULT_ANNOUNCE_TEXT)
        if announce.strip():
            screen.say(app, announce)
        if screen.start_phase(app, phase, CHOICE_TEXT):
            memo["last"] = memo["days"]
            save_memo(app)
            write("{}: 追手を出した。手配 ここ{} 合計{} 難易度{} "
                  "（通算{:.0f}日目）".format(
                      due["trigger"], due["here"], due["total"],
                      due["difficulty"], memo["days"]))
        else:
            disarm()
            memo["protect"] = None      # 戦闘が無いので、手配度の見張りも閉じる（残すと後の罪を戻してしまう）
            write("{}: 戦闘を起こせなかった。控えを降ろした".format(due["trigger"]))

    @ctx.wrap("__main__:ImprisonmentStartManager.execute", required=False, safe=True)
    def sentenced(orig, self, *args, **kwargs):
        """刑が始まった。牢を出るまで追手は決めない。決まっていた追手も落とす。"""
        result = orig(self, *args, **kwargs)
        app = getattr(self, "app", None) or ui.find_app()
        if app is not None:
            load_memo(app)
            dropped = memo["due"] is not None
            memo["due"] = None
            memo["jailed"] = True
            write("刑が始まった。{}牢を出るまで追手は来ない".format(
                "決まっていた追手を落とし、" if dropped else ""))
        return result

    @ctx.wrap("__main__:ImprisonmentEndManager.execute", required=False, safe=True)
    def released(orig, self, *args, **kwargs):
        """釈放。刑を務めた区切りなので、決まっていた追手を落とし、追手の間を数え直す。"""
        result = orig(self, *args, **kwargs)
        app = getattr(self, "app", None) or ui.find_app()
        if app is not None:
            load_memo(app)
            dropped = memo["due"] is not None
            memo["due"] = None
            memo["jailed"] = False
            memo["last"] = memo["days"]
            save_memo(app)
            write("釈放された。{}追手の間を数え直す（次は{}日後から）".format(
                "決まっていた追手を落とし、" if dropped else "", cfg.HUNTER_COOLDOWN_DAYS))
        return result

    def battle_start_init(call):
        """**ゲーム自身が衛兵を出したこと**を知る唯一の入口（組み立ての後。ローダの窓口 `battles.BUILD`）。

        自分が組んだぶんは `memo["building"]` で見分ける
        （この時点では `memo["phase"]` にまだ入っていない）。
        衛兵かどうかは `enemy_type` で見る。依頼中の遭遇・ボス・闘技場も
        同じマネージャを通るので、見ないとクエストの戦闘1回でクールダウンがやり直しになる
        （クエスト中は暦が進まないので、そのまま日数ぶん追手が来なくなる）。
        """
        # 引数 (app, enemy_type, enemy_content) は窓口が名前でも位置でも読んで渡す。
        app = call.app
        enemy_type = call.enemy_type
        if not memo["building"]:
            # 別の戦闘が始まった。前の追手の戦闘が終わりを通らずに消えていても（負けた・ロードした）、
            # 次の戦闘の終わりを追手の戦闘と取り違えない。
            memo["hunting"] = None
        if not memo["building"] and cfg.HUNTER_YIELD_TO_GUARDS \
                and enemy_type == GUARD_ENEMY_TYPE:
            # **1回の遭遇として数える。**
            # 秒で猶予を置くのをやめ、追手と同じクールダウン（ゲーム内の日数）に乗せた。
            # ゲームの衛兵と戦った直後に追手が来るのは、
            # プレイヤーから見れば「連続で2回襲われた」で、出どころの違いは見えない。
            target = app if app is not None else ui.find_app()
            if target is not None:
                load_memo(target)
                memo["last"] = memo["days"]
                memo["due"] = None
                save_memo(target)
            write("ゲーム自身が衛兵を出した（{!r}）。1回の遭遇として数える"
                  "（次は{}日後から）".format(enemy_type, cfg.HUNTER_COOLDOWN_DAYS))

    def start_battle_before(call):
        """自分が組んだマネージャの戦闘なら、追手の戦闘の最中に入る。それ以外は何もしない。"""
        if memo["phase"] is None or call.obj is not memo["phase"]:
            return None
        memo["hunting"] = memo["hunt_plan"]
        return True

    def start_battle_after(call):
        """敵が揃ったら名前を付け替える（難易度は、この中で `guards` が差し替える）。

        ここが最初の1手より前の唯一の足場で、
        `create_guard_enemies` はこの中から呼ばれる（実測）。
        自分が組んだマネージャかどうか（前の処理が `call.memo` に残す）で見分けるので、
        ゲーム自身の衛兵を強くしたり改名したりすることはない。
        """
        if not call.memo:
            return
        enemies = getattr(call.app, "current_enemy_dict", None)
        name = hunter_name(cfg.HUNTER_NAME)
        renamed = rename_enemies(enemies, name)
        write("追手が出そろった: {}{}".format(
            list(enemies) if isinstance(enemies, dict) else "?",
            "（{}体を{}に改名）".format(renamed, name) if renamed else ""))
        disarm()

    def battle_end(call):
        """戦闘の終わり。ここと、その数秒後の2回だけ手配度を見る。

        ゲームがどの時点で下げるのかは測っていないので、
        **時機を1点に決め打ちしない**（`end_phase` の中で下がるなら1回目で、
        後の段で下がるなら2回目で戻る）。
        """
        app = call.app
        if memo["protect"] is not None:
            restore(app, "戦闘終了")
        plan, memo["hunting"] = memo["hunting"], None
        if plan is not None:
            # 追手の戦闘の終わりを窓口へ知らせる（TECH.md §3.3.9）。勝ち負けはゲームの `end_type`（窓口が orig の後に読む）。
            outcome = call.end_type
            reached = wanted.hunt_ended(app, dict(plan, by=owner, outcome=outcome))
            write("追手の戦闘が終わった: {!r} 難易度{} 知らせた先={}".format(
                outcome, plan["difficulty"], reached or "なし"))
            try:
                pay_purse(app, plan, outcome)
            except Exception:
                ctx.log_exc("bounty hunter: 前金を渡せなかった")

    # 戦闘の組み立て・始まり・終わり（`BattleEndManager` だけ）はローダの窓口 `battles`（TECH.md §3.3.21）。
    # 脱獄（`prison`）も同じ節目に載せるので、持ち主は機能ごとに分ける。追手を先に登録する
    # （前の包みでは追手が内側だった。前の処理は登録の新しい順、後の処理は古い順に呼ばれる）。
    battles.on(owner, ctx, (battles.BUILD,), after=battle_start_init, write=write)
    battles.on(owner, ctx, (battles.START,), before=start_battle_before, after=start_battle_after,
               write=write)
    battles.on(owner, ctx, (battles.END_NORMAL,), after=battle_end, write=write)

    def quest_reward(level):
        """その難易度の依頼1件の報酬（ゲームのヘルパ）。引けなければ None。"""
        reward = getattr(sys.modules.get(FUNCTIONS_MODULE), "get_quest_reward", None)
        if not callable(reward) or not frames.is_number(level):
            return None
        value = reward(max(1, int(round(level))))
        if not frames.is_number(value):
            return None
        return int(value)

    def pay_purse(app, plan, outcome):
        """追手に勝ったら前金を渡す。逃げた・負けた回は何もしない。"""
        if not cfg.BOUNTY_ENABLED or app is None:
            return
        level = plan.get("difficulty")
        if outcome != WON_END_TYPE:
            write("前金: {!r} で終わったので無し（難易度{}）".format(outcome, level))
            return
        reward = quest_reward(level)
        amount = hunt.purse(reward, cfg.BOUNTY_PURSE_PCT)
        if amount <= 0:
            write("前金: 0G（難易度{} 依頼1件の報酬{} の {}%）".format(
                level, reward, cfg.BOUNTY_PURSE_PCT))
            return
        before = ui.gold_of(app)
        after = ui.add_gold(app, amount)
        if after is None:
            write("前金: {}G を足せなかった".format(amount))
            return
        write("前金: 難易度{} 依頼1件の報酬{} の {}% = {}G。所持金 {} -> {}".format(
            level, reward, cfg.BOUNTY_PURSE_PCT, amount, before, after))

        def show():
            ui.refresh_status(app)
            screen.say(app, ui.rewrite_coins(t(BOUNTY_TEXT, amount=ui.money(amount))))
        schedule(show)

    def adventurer_began(app):
        """冒険者の追手が現れた。いつもの追手と同じく、ここから次までの間を数える。"""
        load_memo(app)
        memo["last"] = memo["days"]
        save_memo(app)

    def adventurer_ended(app, plan, end_type):
        """冒険者の追手との戦闘が終わった。前金と窓口への知らせは、いつもの追手と同じ。"""
        wanted.hunt_ended(app, {"difficulty": plan.get("difficulty"), "here": plan.get("here"),
                                "total": plan.get("total"), "by": owner, "outcome": end_type})
        pay_purse(app, plan, end_type)

    send_adventurer = bounty.install(env, env.owner + ":bounty", adventurer_began, adventurer_ended, write)

    def refresh_choice_buttons(self):
        """**画面が整った合図**。追手を起こすのはここだけ（VERIFICATION_LOG.md §2.56）。

        `set_buttons_to_normal` は1〜2秒早く、まだ本文を流している最中なので使わない。
        """
        count_signal(self)
        if memo["jailed"] and getattr(self, "buttons", None) and not jail_reason(self) \
                and not fighting(self) and not sequence_on_screen(self):
            # 釈放を通らずに牢の外の普段の画面へ戻った（脱獄）。ここから追手が来うる。
            # 会話・戦闘などの場面の最中は下ろさない（牢の中の会話もここに入る）
            memo["jailed"] = False
            write("牢の外の画面に戻った。服役中の印を下ろす")
        if memo["protect"] is not None:
            # 戦闘の終わりで捕まえ損ねた手配度をここで拾う
            # （下がる時機が一定でないため。逃げて終わった回もここに来る）。
            load_memo(self)
            restore(self, "画面が整った")
        if memo["due"] is not None:
            # 1フレーム置く。今はゲームが選択肢を描き終えた直後で、
            # ここから `process_choice` に入ると同じ流れの中で画面を2度触ることになる。
            # さらに、ゲームが選択肢を塗り終えるまで待つ（`launch_when_painted`）。
            schedule(lambda: launch_when_painted(self, PAINT_WAIT_FRAMES))

    # 選択肢と押下はローダの窓口 `choices`（TECH.md §3.3.14）に預ける。
    # 336 の宣言型のボタンとは別の持ち主にする（組み直しの後の合図だけを受ける）。
    choices.provide(ctx, screen, after=refresh_choice_buttons, owner=owner)

    def launch_when_painted(app, frames_left):
        """ゲームがこの画面の選択肢を塗り終えてから追手を起こす。待つのはフレームの数だけ。

        合図はワーカーのスレッドから来て、ゲームの塗り（`update_ui`）はその後のフレームで走る。
        先に起こすと遅れた塗りが前の画面の選択肢を描き、5つ以上だと右の欄が開いたまま
        戦闘の情報欄に最後まで重なった（実機。釈放の直後に追手が来た回。VERIFICATION.md §3.83）。
        """
        if ui.choices_painted(app) or frames_left <= 0:
            if frames_left <= 0:
                write("選択肢が塗り終わらないまま{}フレーム過ぎた。そのまま起こす".format(
                    PAINT_WAIT_FRAMES))
            launch(app)
            return
        schedule(lambda: launch_when_painted(app, frames_left - 1))

    # ------------------------------------------------------------ 出す場面（4つ）
    # 着いた後・日数が進んだ後はローダの窓口（`arrivals` / `durations.on_days`。TECH.md §3.3.21）
    def area_arrival(call):
        try:
            visit("到着(土地)", call.app, cfg.HUNTER_ON_AREA_ARRIVAL)
        except Exception:
            ctx.log_exc("bounty hunter: 土地への到着で失敗")

    def facility_arrival(call):
        try:
            visit("到着(施設)", call.app, cfg.HUNTER_ON_FACILITY_ARRIVAL)
        except Exception:
            ctx.log_exc("bounty hunter: 施設への到着で失敗")

    arrivals.on(owner, ctx, (arrivals.AREA,), after=area_arrival, write=write)
    arrivals.on(owner, ctx, (arrivals.FACILITY,), after=facility_arrival, write=write)

    def after_days(call):
        """暦を数えるのはここだけ。`HUNTER_ON_DAYS` が OFF でも数は数える。

        数えるのは**暦が実際に動いた日数**（関所が測る前後の `ui.game_day` の差。`call.moved`）。
        暦が読めないときは関所が渡した日数（`call.granted`）になる。
        """
        try:
            app = call.app
            load_memo(app)
            if call.moved > 0:
                memo["days"] += float(call.moved)
                save_memo(app)
            visit("日数経過", app, cfg.HUNTER_ON_DAYS)
        except Exception:
            ctx.log_exc("bounty hunter: 日数の経過で失敗")

    durations.on_days(owner, ctx, after=after_days, write=write)

    def new_game_before(call):
        """新しい主人公を始めたら、通算日数を読み直させる（TECH.md §5.4）。

        控えのファイルはローダが退避する。世界名が同じなので `load_memo` は読み直さず、
        前の主人公の日数を数え続けて次の `save_memo` で書き戻す作りになっていた。
        """
        if call.world and memo["world"] == call.world:
            memo["world"] = None
            write("新しい主人公を始めたので、世界 {} の控えを読み直す".format(call.world))

    loads.on(owner + ":new_game", ctx, (loads.NEW_GAME,), before=new_game_before, write=write)

    # 言語別のモジュールの同じ関数にも当てる（`llm.wrap_prompt`。TECH.md §5.3）
    @llm.wrap_prompt(ctx, "scripts.llm.llm_manager:master_ai_facilitator", required=False,
                     safe=True)
    def free_action(orig, *args, **kwargs):
        result = orig(*args, **kwargs)
        try:
            visit("自由行動", ui.find_app(), cfg.HUNTER_ON_FREE_ACTION)
        except Exception:
            ctx.log_exc("bounty hunter: 自由行動で失敗")
        return result

    # 条件と難易度・場面の見分け・改名の固定の入力での確かめは tools/tests/test_bounty_hunter.py（TECH.md §6.1）。

    def hunted_line(_app):
        """全域手配の線（ローダの窓口 `wanted`）。追手が来ない設定なら線は無い。

        設定は呼ばれたときに読む（GUI で変えたら次の問い合わせから効く）。
        """
        triggers = (cfg.HUNTER_ON_AREA_ARRIVAL, cfg.HUNTER_ON_FACILITY_ARRIVAL,
                    cfg.HUNTER_ON_DAYS, cfg.HUNTER_ON_FREE_ACTION)
        if not cfg.HUNTER_ENABLED or cfg.HUNTER_CHANCE_PCT <= 0 or not any(triggers):
            return None
        return max(1, int(cfg.HUNTER_START_TOTAL))

    wanted.declare_hunted(owner, ctx, hunted_line)

    ctx.log("bounty hunter installed ({}); 条件 ここ{}/合計{} 発生率{}% 難易度{}+{}×重さ"
            "(上限{}) 場面={} 名前={} 倒しても手配は増やさない={} log={}".format(
                "on" if cfg.HUNTER_ENABLED else "off",
                cfg.HUNTER_START_WANTED, cfg.HUNTER_START_TOTAL, cfg.HUNTER_CHANCE_PCT,
                cfg.HUNTER_DIFFICULTY_BASE, cfg.HUNTER_DIFFICULTY_PER_WANTED,
                cfg.HUNTER_DIFFICULTY_MAX,
                [name for name, on in (("土地", cfg.HUNTER_ON_AREA_ARRIVAL),
                                       ("施設", cfg.HUNTER_ON_FACILITY_ARRIVAL),
                                       ("日数", cfg.HUNTER_ON_DAYS),
                                       ("自由行動", cfg.HUNTER_ON_FREE_ACTION)) if on],
                cfg.HUNTER_NAME, cfg.HUNTER_KEEP_WANTED,
                ctx.out_path(LOG_BASENAME)))
