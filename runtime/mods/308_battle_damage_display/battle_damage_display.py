# -*- coding: utf-8 -*-
"""機能追加: 戦闘で実際に動いた HP を数字で画面に出す。

このゲームの戦闘は地の文だけで進む。
「深手を負わせた」「よろめいた」とは書かれるが、**何点入ったのかはどこにも出ない**。
この mod は1手ごとに HP の増減を測り、地の文の後ろに数行足す:

    ゴブリンの斥候 に 23 のダメージ（残り HP 11/34）
    テストプレイヤー は 8 のダメージを受けた（残り HP 52/60）

味方が敵に与えたぶんも、敵が味方に与えたぶんも、同じ仕組みで出る。
行の頭の記号は `LINE_PREFIX` で選べる（既定は付けない。
候補は環境依存文字を避けてある）。

とどめの一撃は、場から消えた後に測る。
倒した敵は報告より先に `current_enemy_dict` から抜けるので、
「今そこに居る者」だけを見ていると **とどめのダメージだけが丸ごと落ちる**（GAME.md
§2.10）。
台帳には HP だけでなく持ち主そのものを控えてあり、
鍵が場から消えた回にその参照から最後の HP を読んで1行出してから台帳を落とす:

    泥濘の亡者 に 5 のダメージ（撃破）

## ダメージの式は読まない。HP の差を測る

`scripts.functions` に `get_instant_damage(attack, defense)` /
`get_base_damage_value(character_attack, weapon_attack)` があり、
ここを包めば「計算された1発の値」は取れる。
それはやらない。

  * 1手の中で何回呼ばれるか（複数体攻撃・追撃・反撃）が分からない
  * 誰に当たった値なのかが引数から分からない（`attack` と `defense` は数値）
  * 状態異常の継続ダメージや、式を通らない固定ダメージが落ちる

そこで**戦闘に居る全員の HP を、1手の前後で比べる**。
誰が誰にいくつ入れたかをゲームの内部語彙で辿らずに済み、
経路が増えても（毒・反射・自傷・回復）そのまま数字が出る。
TECH.md §6.2。

## 台帳方式: 入れ子でも二重に出ない

素朴に「前後を測って差を出す」と、外側と内側の両方を包んだときに同じ変化が2回出る。
そこで最後に見た HP の台帳を持ち、報告点では必ず

    台帳と今の HP を比べる → 出す → 台帳を今の値で更新する

をする。
更新まで含めて1つの操作なので、内側が先に報告すれば外側には差が残らない。
報告点をいくつ足しても二重にならないので、後から測り漏れの場所を足せる。

報告点は3つ（`out/recon/targets.txt` より）:

    BattlePhaseManager.handle_battle_situation(character_key, character_side,
                                               battle_action)   1手ぶん
    BattlePhaseManager.reduce_status_turns_and_log(character)    毒などの継続分
    BattlePhaseManager.check_battle_end(self)                    取りこぼしの掃除

**`handle_battle_situation` の後**に出すのが要点。
この中で `calculate_battle_effect` → `resolve_battle_effect`（HP を動かす）→
`process_battle_text`（地の文）が回ると読めるので、
その外側で出せば必ず地の文の後ろに付く。
内側の `resolve_battle_effect` を包むと、地の文より先に数字が出かねない。

`check_battle_end` は「戦闘が続くか」を見るためにゲームが節目で呼ぶ。
ここでの報告は台帳に差が無ければ1行も出さないので、普段は何も起きない。
想定外の経路で HP が動いたときだけ、そのぶんが遅れて出る（黙って落とすよりよい）。

## 誰が「敵」で誰が「味方」か

  * 敵  … `app.current_enemy_dict`（GAME.md §2.10。戦闘の実体の有無もここで見る）
  * 味方 … `app.player` と、名簿から引いた同行者（`ui.party_member_ids`）

HP の持ち主が `Character` インスタンスか辞書かは決めつけない。
どちらでも読める形にしてある（`read_number`）。
最大 HP の属性名は `max_hp`（GAME.md §2.10）。
読めなければ残量の括弧を省く。

## 戦闘が変わったら台帳を捨てる

敵の鍵（`current_enemy_dict` のキー）は戦闘をまたいで使い回されうる。
前の戦闘の台帳が残っていると、次の戦闘の1手目で「満タンまで回復した」が出る。
そこで

  * `BattleStartManager.start_battle` の後に台帳を捨てて取り直す
  * `current_enemy_dict` の**入れ物そのものが差し替わった**ら捨てる
  * 鍵は同じでも名前が違えば別人として扱い、その回は報告しない

の3つで囲ってある。
それでも取りこぼしたときに出るのは「1手ぶん数字が出ない」だけで、
ゲームの側には何も起きない。

## 状態異常（バフ・デバフ）も同じ台帳で出す

状態異常の入れ物はゲーム自身の `Character.status`
（`{status_name, description, duration}` の辞書。GAME.md §2.10.2）。
審判が直接付けるもの（泥濘の拘束）も、`319_battle_tactics` が復元して書くもの
（筋力強化・防御の構え）も、同じ場所に同じ形で入る。
そこで HP と同じく**1手の前後で名前の集合を比べ**、増えた名前と消えた名前を出す:

    ゴブリンの斥候 に 筋力低下(与えるダメージが減少) が付いた
    ゴブリンの斥候 の 筋力低下 が切れた

効果の文は `description` をそのまま添える（この mod は効果の意味を知らない）。
出どころを問わないので、319 を外しても審判由来の状態異常はここで出る。

## 表示しないもの

  * 変化が `MIN_AMOUNT` 未満のもの（既定 1。0 点の行は出さない）
  * `SHOW_INTEGRITY` が OFF なら身体の損耗（`physical_integrity`）。HP とは別の
    数字で、1手で動かない回が多いので既定 OFF

## ゲームの状態は一切書き換えない

読むのは HP だけ、書くのは画面のテキストだけ。
セーブにも `world` にも触らない。
"""


from instantale_modloader import battles, frames, i18n, ui

#: 画面の行の訳（`lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)

LOG_BASENAME = "battle_damage.log"
LOG_TAG = "battle dmg"

# ---------------------------------------------------------------- 何を読むか
# HP の属性名。
# `Character.__init__` の `current_hp=None` から（実測の署名）。
HP_KEY = "current_hp"

# 最大 HP の属性名（GAME.md §2.10）。読めなければ残量の括弧を省く。
MAX_HP_KEY = "max_hp"

# 身体の損耗（HP とは別の数字。`SHOW_INTEGRITY` が ON のときだけ見る）。
INTEGRITY_KEY = "physical_integrity"
MAX_INTEGRITY_KEY = "max_physical_integrity"

# 名前。
# 台帳の鍵が同じでも、これが違えば別人として扱う。
NAME_KEY = "name"

# 状態異常の入れ物（`Character.status`）と、1件の中の効果の文。
STATUS_KEY = "status"
STATUS_DESCRIPTION_KEY = "description"

# ---------------------------------------------------------------- 動作（設定）
# 味方が敵に与えたダメージを出す。
SHOW_DAMAGE_TO_ENEMIES = True

# 敵が自分・味方に与えたダメージを出す。
SHOW_DAMAGE_TO_ALLIES = True

# HP が増えたとき（回復）も出す。
SHOW_HEALING = True

# 残りの HP を括弧で添える。
# 最大 HP が読めないときは現在値だけになる。
SHOW_REMAINING_HP = True

# 身体の損耗（`physical_integrity`）の増減も出す。
# HP とは別の数字なので既定 OFF。
SHOW_INTEGRITY = False

# 状態異常（バフ・デバフ）の付与と解除も出す。
SHOW_STATUS = True

# これ未満の増減は出さない。
# 0 にすると 1 未満の端数の増減も出る（増減が無い者の行は出ない）。
MIN_AMOUNT = 1

# ---------------------------------------------------------------- 文言
# 各行の頭に付ける記号。既定は付けない。
#
# 候補は環境依存文字を入れない。cp932 に在り、かつ先頭バイトが NEC 特殊
# （0x87）・NEC 選定 IBM 拡張（0xED-0xEE）・IBM 拡張（0xFA-0xFC）でない字だけを
# 選んである（＝ JIS X 0208 の範囲。VERIFICATION.md §3.14）。
# 候補を増やすときは、その字で上の判定を通してから足すこと。
LINE_PREFIX = "なし"

# `LINE_PREFIX` がこの値なら何も付けない。
# 空文字を選択肢にできないので名前で表している。
# GUI は空欄を「未指定」（`None`）として扱い、
# `allow_null` でない設定では弾かれる（`tools/gui.py` の `_ok`）。
# 一覧は読み取り専用なので、空文字を選べたとしても一度選んだら戻せない。
NO_PREFIX = "なし"

# 記号と本文の間に挟むもの。
# **選択肢の側に空白を持たせない**。
# JSON でも GUI の一覧でも見えず、消えたことに気付けないため。
PREFIX_SEPARATOR = " "

# 行の文は原文で持ち、出す所で `t()` に通して画面の言語で引く。
DAMAGE_TO_ENEMY_TEXT = i18n.mark("{name} に {amount} のダメージ")
DAMAGE_TO_ALLY_TEXT = i18n.mark("{name} は {amount} のダメージを受けた")
HEAL_TEXT = i18n.mark("{name} は {amount} 回復した")

# 出どころ付きの版。
# `319_battle_tactics` が状態異常の毎ターンの増減を控えてくる
# （`ui.take_damage_notes`）ので、合う増減にはこちらを使う。
# 地の文と切り離れて出る数字に理由が付き、新しいバグに見えなくなる。
DAMAGE_TO_ENEMY_WITH_CAUSE_TEXT = i18n.mark("{name} に {cause} で {amount} のダメージ")
DAMAGE_TO_ALLY_WITH_CAUSE_TEXT = i18n.mark("{name} は {cause} で {amount} のダメージを受けた")
HEAL_WITH_CAUSE_TEXT = i18n.mark("{name} は {cause} で {amount} 回復した")
# 状態異常の付与と解除。`{status}` は「名前(効果)」（効果が無ければ名前だけ）。
STATUS_GAINED_TEXT = i18n.mark("{name} に {status} が付いた")
STATUS_LOST_TEXT = i18n.mark("{name} の {status} が切れた")
STATUS_WITH_EFFECT_TEXT = "{status}({effect})"
INTEGRITY_DAMAGE_TEXT = i18n.mark("{name} の負傷が {amount} 深くなった")
INTEGRITY_HEAL_TEXT = i18n.mark("{name} の負傷が {amount} 癒えた")
REMAINING_TEXT = i18n.mark("（残り HP {hp}/{max}）")
REMAINING_TEXT_NO_MAX = i18n.mark("（残り HP {hp}）")

# とどめの一撃に添える。
# 残量（0/804）を出しても読み手に何も足さないため。
DEFEATED_TEXT = i18n.mark("（撃破）")

# 1回の報告で出す行数の上限。
# 全体攻撃で敵が並んでも画面を埋めないため。
MAX_LINES = 12

# ---------------------------------------------------------------- 台帳の鍵
ENEMY_SIDE = "enemy"
ALLY_SIDE = "ally"


def line_prefix():
    """各行の頭に付ける文字列。既定（`なし`）では空。

    設定は `apply()` の直前にモジュールの定数へ書き込まれるので、**呼ばれた時点の
    `LINE_PREFIX` を読む**（値を握り込まない）。
    """
    if not LINE_PREFIX or LINE_PREFIX == NO_PREFIX:
        return ""
    return LINE_PREFIX + PREFIX_SEPARATOR


def enemy_label(key, name):
    """敵の行に出す名前。鍵が `name` で始まれば鍵（`<名前>2` の連番付き）、ほかは `name`。

    同じ名前の敵が並ぶと、鍵は連番付きで、ゲームの敵の欄と本文もこの形になる。
    持ち主の `name` は連番なしなので、2体目以降の行が1体目の名前で出ていた（GAME.md §2.10）。
    """
    key = str(key).strip()
    return key if key and name and key.startswith(name) else name


def apply(ctx):
    log_path = ctx.out_path(LOG_BASENAME)

    # 台帳。
    # {(side, key): {"name":…, "hp":…, "max":…, "integrity":…}} `enemies` は
    # `current_enemy_dict` の入れ物の id（差し替わったら捨てる）。
    state = {"ledger": {}, "enemies": None, "reported": 0, "no_max_said": False}

    write = ctx.logger(LOG_BASENAME, tag=LOG_TAG + ":")

    # ------------------------------------------------------------ 読み取り
    def read_value(holder, key):
        """属性でも辞書でも同じように読む。持ち主の型を決めつけない（`frames.field`）。"""
        return frames.field(holder, key)

    def read_number(holder, key):
        """数値として読めるときだけ返す。`bool` は数値として扱わない（`frames.is_number`）。"""
        value = read_value(holder, key)
        return value if frames.is_number(value) else None

    def read_statuses(holder):
        """`{状態異常の名前: 効果の文}`。入れ物が辞書でなければ空。

        1件は `{status_name, description, duration}` の辞書だが、
        文字列だけのビルドでも名前は拾えるようにしておく。
        """
        statuses = read_value(holder, STATUS_KEY)
        if not isinstance(statuses, dict):
            return {}
        found = {}
        for key, entry in statuses.items():
            effect = (read_value(entry, STATUS_DESCRIPTION_KEY)
                      if isinstance(entry, dict) else entry)
            found[str(key)] = (effect.strip().rstrip("。")
                               if isinstance(effect, str) else "")
        return found

    def name_of(holder, fallback):
        name = read_value(holder, NAME_KEY)
        if isinstance(name, str) and name.strip():
            return name.strip()
        return str(fallback)

    def enemy_name(key, holder):
        return enemy_label(key, name_of(holder, key))

    # ------------------------------------------------------------ 戦闘の面々
    def enemy_dict(app):
        found = getattr(app, "current_enemy_dict", None)
        return found if isinstance(found, dict) else None

    def combatants(app):
        """`[(side, key, name, 持ち主)]`。読み取りだけで、順序は敵→味方。

        敵は `current_enemy_dict`（GAME.md §2.10）、
        味方は `app.player` と名簿の同行者。
        どちらも引けなければその側は空になる。
        片方しか読めなくても読めたほうは出す。
        """
        found = []
        enemies = enemy_dict(app)
        if enemies:
            for key, holder in list(enemies.items()):
                found.append((ENEMY_SIDE, str(key), enemy_name(key, holder), holder))

        player = getattr(app, "player", None)
        if player is not None:
            found.append((ALLY_SIDE, ui.PLAYER_ID, name_of(player, ui.PLAYER_ID), player))
        try:
            member_ids = ui.party_member_ids(app)
        except Exception:
            ctx.log_exc("battle dmg: cannot read the party")
            member_ids = []
        for member_id in member_ids:
            member = ui.character_of(app, member_id)
            if member is None:
                continue
            found.append((ALLY_SIDE, str(member_id), name_of(member, member_id), member))
        return found

    def snapshot(holder):
        return {
            "hp": read_number(holder, HP_KEY),
            "max": read_number(holder, MAX_HP_KEY),
            "integrity": read_number(holder, INTEGRITY_KEY),
            "max_integrity": read_number(holder, MAX_INTEGRITY_KEY),
            "status": read_statuses(holder),
            # 持ち主そのものを控える。
            # 倒した敵は報告より先に `current_enemy_dict` から抜けるので、
            # これが無いと**とどめの一撃だけ**が丸ごと落ちる（GAME.md §2.10）。
            # 場から消えた後でも、この参照から最後の HP を読める。
            "holder": holder,
        }

    # ------------------------------------------------------------ 台帳
    def forget(why):
        if state["ledger"]:
            write("ledger cleared ({}; had {} combatant(s))".format(
                why, len(state["ledger"])))
        state["ledger"] = {}
        state["enemies"] = None

    def check_battle_identity(app):
        """`current_enemy_dict` が別の入れ物に差し替わっていたら台帳を捨てる。

        戦闘が変わったのに前の台帳が残っていると、
        次の1手目で「満タンまで回復した」が出る。
        鍵（敵のキー）は戦闘をまたいで使い回されうるため。
        """
        enemies = enemy_dict(app)
        marker = id(enemies) if enemies is not None else None
        if marker is None:
            return
        if state["enemies"] is not None and state["enemies"] != marker:
            forget("a different current_enemy_dict appeared")
        state["enemies"] = marker

    def seed(app):
        """台帳に居ない者を、報告せずに記録する。

        1手の前にこれを通しておかないと、
        初回の変化が「新顔なので報告しない」に飲まれて消える。
        何度呼んでも既に居る者には触らない。
        """
        if app is None:
            return
        check_battle_identity(app)
        ledger = state["ledger"]
        for side, key, name, holder in combatants(app):
            entry = ledger.get((side, key))
            if entry is None or entry.get("name") != name:
                record = snapshot(holder)
                record["name"] = name
                ledger[(side, key)] = record

    # ------------------------------------------------------------ 差を出す
    def wanted(side, delta):
        """その増減を出す設定になっているか。`delta` は減ったぶんが正。"""
        if delta > 0:
            return SHOW_DAMAGE_TO_ENEMIES if side == ENEMY_SIDE else SHOW_DAMAGE_TO_ALLIES
        return SHOW_HEALING

    def amount_text(value):
        """整数は整数のまま、端数があるときだけ小数1桁で出す。"""
        if isinstance(value, float) and abs(value - round(value)) >= 0.05:
            return "{:.1f}".format(value)
        return str(int(round(value)))

    def remaining_text(record, gone=False, side=ALLY_SIDE):
        """残量の括弧。場から消えた相手には残量を出さない。

        倒れて `current_enemy_dict` から抜けた敵に「（残り HP
        0/804）」と付けても読み手には何も足さない。
        HP が尽きているなら「（撃破）」、
        尽きていない（逃げたなど）なら何も付けない。
        見えている事実だけを書く。
        """
        if gone:
            if side == ENEMY_SIDE and record["hp"] is not None and record["hp"] <= 0:
                return t(DEFEATED_TEXT)
            return ""
        if not SHOW_REMAINING_HP or record["hp"] is None:
            return ""
        if record["max"] is None:
            if not state["no_max_said"]:
                state["no_max_said"] = True
                write("note: no max HP attribute found (tried {}); showing the "
                      "current value only".format(MAX_HP_KEY))
            return t(REMAINING_TEXT_NO_MAX, hp=amount_text(record["hp"]))
        return t(REMAINING_TEXT, hp=amount_text(record["hp"]),
                 max=amount_text(record["max"]))

    def hp_line(side, name, delta, record, gone=False):
        # 出どころの控え（`319_` の状態異常など）が合えば行に添える。
        # 合わなければ黙って今までどおり（他人の増減に他人の理由を貼らない）。
        cause = None
        try:
            cause = ui.take_damage_notes(name, abs(delta))
        except Exception:
            pass
        if delta > 0:
            if cause:
                template = (DAMAGE_TO_ENEMY_WITH_CAUSE_TEXT if side == ENEMY_SIDE
                            else DAMAGE_TO_ALLY_WITH_CAUSE_TEXT)
            else:
                template = (DAMAGE_TO_ENEMY_TEXT if side == ENEMY_SIDE
                            else DAMAGE_TO_ALLY_TEXT)
        else:
            template = HEAL_WITH_CAUSE_TEXT if cause else HEAL_TEXT
        return (line_prefix()
                + t(template, name=name, amount=amount_text(abs(delta)), cause=cause)
                + remaining_text(record, gone, side))

    def hp_change(side, name, before, record, gone=False):
        """HP の増減1件ぶんの `(画面の行, 記録の行)`。出さないときは `(None, None)`。

        場に居る相手も消えた相手も同じ規則で扱う（下限も設定も同じ）。
        """
        if before["hp"] is None or record["hp"] is None:
            return None, None
        if before["hp"] <= 0 < record["hp"]:
            # 倒れて 0 以下になった者を起こした回（窓口 `defeat` の HP 1 など）。差は回復ではない
            # （-3210 → 1 が「3211 回復した」と出た。VERIFICATION.md §3.126）。
            write("{} {} stood up: hp {} -> {} (not shown)".format(
                side, name, before["hp"], record["hp"]))
            return None, None
        if gone and (before.get("max") != record.get("max")
                     or (side == ENEMY_SIDE and record["hp"] > before["hp"])):
            # 戦闘の決着で、上乗せした最大体力ごと元の値へ戻した相手や、手当てした相手（窓口 `showdown`）。
            # 差はダメージでも回復でもない
            write("{} {} restored: hp {} -> {}, max {} -> {} (not shown)".format(
                side, name, before["hp"], record["hp"], before.get("max"), record.get("max")))
            return None, None
        delta = before["hp"] - record["hp"]
        if delta == 0 or abs(delta) < MIN_AMOUNT or not wanted(side, delta):
            return None, None
        return (hp_line(side, name, delta, record, gone),
                "{} {} hp {} -> {}{}".format(side, name, before["hp"], record["hp"],
                                             " (left the field)" if gone else ""))

    def integrity_line(name, delta):
        template = INTEGRITY_DAMAGE_TEXT if delta > 0 else INTEGRITY_HEAL_TEXT
        return line_prefix() + t(template, name=name, amount=amount_text(abs(delta)))

    def status_lines(name, before, record):
        """状態異常の増えたぶんと消えたぶん。`(画面の行, 記録の行)` の列。"""
        found = []
        for status, effect in record["status"].items():
            if status in before["status"]:
                continue
            label = (STATUS_WITH_EFFECT_TEXT.format(status=status, effect=effect)
                     if effect else status)
            found.append((line_prefix() + t(STATUS_GAINED_TEXT, name=name, status=label),
                          "{} +status {!r}".format(name, status)))
        for status in before["status"]:
            if status in record["status"]:
                continue
            found.append((line_prefix() + t(STATUS_LOST_TEXT, name=name, status=status),
                          "{} -status {!r}".format(name, status)))
        return found

    def diff_lines(app):
        """台帳と今を比べて出す行を作り、台帳を今の値へ進める。

        比べると同時に更新するのがこの mod の要（入れ子の報告点で二重に出さない）。
        """
        ledger = state["ledger"]
        lines, logged = [], []
        present = combatants(app)
        for side, key, name, holder in present:
            record = snapshot(holder)
            record["name"] = name
            before = ledger.get((side, key))
            ledger[(side, key)] = record
            if before is None or before.get("name") != name:
                continue                      # 新顔。この回は比べる相手が無い
            line, logline = hp_change(side, name, before, record)
            if line is not None:
                lines.append(line)
                logged.append(logline)
            if SHOW_INTEGRITY and before["integrity"] is not None \
                    and record["integrity"] is not None:
                delta = before["integrity"] - record["integrity"]
                if abs(delta) >= MIN_AMOUNT and delta != 0:
                    lines.append(integrity_line(name, delta))
                    logged.append("{} {} integrity {} -> {}".format(
                        side, name, before["integrity"], record["integrity"]))
            if SHOW_STATUS:
                for line, logline in status_lines(name, before, record):
                    lines.append(line)
                    logged.append(logline)

        # 場から消えた者（倒れて `current_enemy_dict` から抜けた敵など）。
        # **控えてある持ち主から最後の変化を測ってから**落とす。
        # ここを黙って捨てると、とどめの一撃だけが出なくなる。
        alive = set((side, key) for side, key, _n, _h in present)
        for key in [k for k in ledger if k not in alive]:
            before = ledger.pop(key)
            holder = before.get("holder")
            if holder is None:
                continue
            side = key[0]
            record = snapshot(holder)
            line, logline = hp_change(side, before.get("name"), before, record,
                                      gone=True)
            if line is not None:
                lines.append(line)
                logged.append(logline)
        return lines, logged

    def report(app, why):
        """1回ぶんの報告。差が無ければ画面には何も出さない。"""
        if app is None:
            return
        check_battle_identity(app)
        lines, logged = diff_lines(app)
        if not lines:
            return
        dropped = 0
        if len(lines) > MAX_LINES:
            dropped = len(lines) - MAX_LINES
            lines = lines[:MAX_LINES]
        state["reported"] += 1
        write("{}: {}{}".format(why, "; ".join(logged),
                                " (+{} line(s) not shown)".format(dropped) if dropped else ""))
        try:
            app.add_text("\n".join(lines))
        except Exception:
            ctx.log_exc("battle dmg: add_text failed")

    # ================================================================ フック
    # 1手と戦闘の始まりはローダの窓口 `battles` が包み、ここは前後の処理だけを渡す
    # （自分で包まない。TECH.md §3.3.21）。after は登録の古い順なので、先に適用される
    # `319_` の後始末（構えの武装・敵の体力の伸ばし）の後に読む今の順のままになる。
    owner = ctx.mod_name or "308_battle_damage_display"

    # 1手ぶん。
    # **元の処理をすべて通してから**出すので、
    # ゲームの地の文の後ろに付く（この中で HP が動き、地の文も出る）。
    # orig が投げた回は報告しない（前の包みと同じ。always=False）。
    def before_action(call):
        try:
            seed(call.app)
        except Exception:
            ctx.log_exc("battle dmg: cannot read the combatants before the action")

    def after_action(call):
        # (character_key, character_side, battle_action)。窓口が orig の前に引数から読んでいる。
        report(call.app, "action by {!r} ({})".format(call.character_key, call.character_side))

    battles.on(owner, ctx, (battles.ACTION,), before=before_action, after=after_action, write=write)

    # 毒などの継続分。
    # 1人ずつ呼ばれるが、台帳が差を吸うので何度出しても重ならない。
    @ctx.wrap("__main__:BattlePhaseManager.reduce_status_turns_and_log",
              required=False, safe=True)
    def reduce_status_turns_and_log(orig, self, *args, **kwargs):
        app = getattr(self, "app", None) or ui.find_app()
        try:
            seed(app)
        except Exception:
            ctx.log_exc("battle dmg: cannot read the combatants before the status turn")
        result = orig(self, *args, **kwargs)
        report(app, "status effects")
        return result

    # 取りこぼしの掃除。
    # 差が無ければ何も出さないので、普段はただ通り抜ける。
    @ctx.wrap("__main__:BattlePhaseManager.check_battle_end",
              required=False, safe=True)
    def check_battle_end(orig, self, *args, **kwargs):
        app = getattr(self, "app", None) or ui.find_app()
        result = orig(self, *args, **kwargs)
        report(app, "battle end check")
        return result

    # 戦闘が始まったら台帳を捨てて取り直す（前の戦闘の残骸で誤報を出さない）。
    def after_start(call):
        forget("a new battle started")
        try:
            seed(call.app)
            write("battle start: {} combatant(s) on the ledger".format(
                len(state["ledger"])))
        except Exception:
            ctx.log_exc("battle dmg: cannot read the combatants at the battle start")

    battles.on(owner, ctx, (battles.START,), after=after_start, write=write)

    ctx.log("battle dmg: log -> {} (enemies={} allies={} heal={} remaining={} "
            "integrity={} status={} min={})".format(
                log_path, SHOW_DAMAGE_TO_ENEMIES, SHOW_DAMAGE_TO_ALLIES,
                SHOW_HEALING, SHOW_REMAINING_HP, SHOW_INTEGRITY, SHOW_STATUS,
                MIN_AMOUNT))
