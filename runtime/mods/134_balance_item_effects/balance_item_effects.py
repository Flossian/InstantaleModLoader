# -*- coding: utf-8 -*-
"""アイテムの効果を、分類ごとに作り直す。

## 何をする MOD か

素のゲームのアイテムは、分類や細分が違っても効き方がほとんど同じか、効き方そのものが無い。
この MOD は分類ごとに効き方を決め直す。
ファイルは分類ごとに分け、この入口が方針（設定・文言・フックの設置）を持つ。

| ファイル | 分類 |
| --- | --- |
| `healing.py` | 回復アイテム（`healing_item` / `consumable` の食料・飲み物・医薬品・ポーション・薬草・きのこ） |
| `buffs.py` | ポーションのバフ（種類の決め方・量・効いている1件） |
| `party.py` / `menu.py` | 使う相手に仲間を選ぶ（右クリックのメニュー） |

## 回復アイテム

素のゲームの回復アイテムは細分に関係なく全部同じ動きをする。
`attributes` の `疲労負荷`（スタミナ。`physical_integrity`）を払って `回復` ぶん HP を戻す。
その `疲労負荷` は品の `value` 3〜75 の全域で 9〜11 しか無く（GAME.md §2.13.2）、
スタミナの上限はレベル1で 10（§2.19）。
**序盤は回復アイテム1つでスタミナが尽きる**うえ、食料も薬も同じ物になっている。

細分（`attributes["item_detail"]`）で効き方を分け、スタミナは払わない。

| 細分 | 効き方 | `attributes` に書くもの |
| --- | --- | --- |
| `food` / `drink` | スタミナ回復 | `スタミナ回復: N` |
| `medicine` | HP 回復 | `回復: N%`（最大 HP に対する割合。生成時に確定） |
| `potion` | HP 回復（医薬品の 1/4）＋ 状態異常の解除 ＋ バフ1つ | `回復: N%` / `状態異常: 解除` / `怪力: 筋力 +N` など |
| `plant` / `mushroom` | HP とスタミナが増減。**幅は生成時に決めて品に書く** | `HP増減: ±N%` / `スタミナ増減: ±N` |

スタミナの量は `value`（1〜70 の価値段階。その土地の依頼の難易度と同じ）から組む。
スタミナの上限はレベルとほぼ同じ速さで伸びる（Lv1 で 10、Lv30 で 26、Lv73 で 50）ので、
`value` に比例させておけば、その土地で買った食料はその土地に居るレベルの
半分ほどを戻す釣り合いになる。

HP は**最大 HP に対する割合**で書く（`回復: 25%`）。
素のゲームの `回復` は価値段階 3 で 9、70 で 349 と 40 倍近く伸びるのに、HP は序盤でも
数百・Lv60 で 1400 ほどで、固定値だと序盤の薬が数% しか戻らない。
割合なら HP の伸び方（未計測）に寄りかからずに済み、スタミナ（上限がレベルに追従する）と
同じ釣り合いになる。価値段階の意味を残すため、割合の中に価値段階を入れる:

    医薬品     = (20% + 価値段階 × 0.3%) × レア度 × ±10%
    ポーション = その 1/4
    薬草       = 医薬品の底の 0.5〜1.0 倍。向きは 7 割で増

レア度倍率は 6 段（common 0.8 / rare 0.9 / magical 1.0 / epic 1.1 / legendary 1.25 / mythic 1.5）で、
スタミナと HP の両方に掛かる。乱数（±10%）はどれも**生成時に1回**引いて品に書く。
同じ品を使えば毎回同じ量。量に直すのは使う時で、使う人の最大 HP を底にする。

薬草・きのこの増減は**生成した時点で乱数を引いて `attributes` に書く**。
使う時に引くと、同じ品を見て買ったのに結果が違う「見えないくじ」になる。
書いておけば説明欄にそのまま出るし、セーブにも残る。

### 本体をどう通すか（`226_` の実測より）

右クリックの「消費」は `Item.consume` → 本体が `usable`（スタミナ ≥ `疲労負荷`）を決める →
別スレッドで `ItemConsumeManager.consume_item(item, usable)`。
`consume_item` は `attributes` を**使う時に**読み、
スタミナを払い、HP を戻し、持ち物から外し、「…を消費した。HPを N だけ回復した。」を出す。
`usable` が偽なら「駄目だ...体がもたない。」だけ出して何もしない。
上限（`update_max_hp` / `update_max_physical_integrity`）はこの間に走らない。

そこで本体は**呼ぶ**（持ち物から外す・画面を塗る手順を本体に任せる）が、
効果は本体に何もさせない:

  * `疲労負荷` は品に **0 で書き残す**（本体の `usable` が常に真になり、払う量も 0）。
    説明欄では 0 の行を伏せる
  * `回復` は `consume_item` の**間だけ 0** にして呼び、戻す（`healing.Silenced`）
  * 本体が出す1行は、同じスレッドの `add_text` で差し替える
    （品の名前を含む最初の1行だけ。差し替えたら旗を立てる）
  * 持ち物の数が減っていれば（＝本体が消費したら）、こちらの効果を乗せる

「本体を呼ばずに全部書く」ほうが素直に見えるが、
品を外す・グリッドを空ける・窓を塗り直す手順は本体しか知らない。
効果だけを 0 にして通すほうが、本体の更新にも強い。

### 触らないもの

`scroll`（巻物）と、細分の無い品（本体同梱の `healing_herb`）は素のまま。
値段は `129_` が付ける（食料は `回復` を失うので価値段階の軸に落ちる。それでよい）。

## ポーションのバフ

飲むとバフが1つ付く。能力値のバフはローダの窓口 `abilities`、戦闘の効果のバフは `battle_effects` に答える
（能力値にも状態異常の入れ物にも書き込まない）。
切れるのは、日付が変わったときか、別のポーションを飲んだとき。戦闘や手番の数では数えない。
1人に1つで、控えは周回ごとの `state/potion_buffs/` に置く。

状態異常の入れ物（`Character.status`）に入れないのは、ゲームが手番ごとに数を減らして消し、
その説明を戦闘のプロンプトに渡すため。
いま効いているバフの名前は、人物欄の健康状態の箱に出す（ローダの窓口 `sheet_text` の `STATUS`。描くのは `121_`）。

## 仲間に使う

品は持ち主（主人公）の持ち物から減り、効き目は使う相手に付く。
相手は `party.py` が選び、`consume_item` が受け取る。選ばれていなければ持ち主が使う。
割合の回復・上限・状態異常・バフは、どれも相手の値で決める。
この MOD が効き方を決めない品（巻物・細分の無い品）には、「仲間」を出さない。

使った品は、消えるまで1秒ほど持ち物に残る（GAME.md §2.13.2）。
その間にもう一度使うと1つの品が2回効くので、使っている途中の品の2回目は通さない。
"""

import threading

from instantale_modloader import (abilities, battle_effects, durations, frames, i18n, item_use, items, loads, saving,
                                  sheet_text, state, text_filters, ui)

from . import buffs, healing, party

#: 画面に出す文の訳（`lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること。
#      `tools/check_mods.py` が AST で突き合わせる）------------------------
STAMINA_BASE = 3.0          # 食料のスタミナ回復の底
STAMINA_PER_VALUE = 0.35    # 価値段階 1 あたりの上乗せ
DRINK_RATE = 0.7            # 飲み物は食料のこの割合
STAMINA_VARIANCE = 0.1      # スタミナ回復の幅。±この割合で生成時に1回引く
HP_BASE_PCT = 20.0          # 医薬品の HP 回復の底（最大 HP の %）
HP_PCT_PER_VALUE = 0.3      # 価値段階 1 あたりの上乗せ（%）
HP_VARIANCE = 0.1           # HP 回復の幅。±この割合で生成時に1回引く
POTION_HP_RATE = 0.25       # ポーションの HP 回復は医薬品のこの割合（解除が本分。同量だと医薬品を選ぶ理由が無い）
RARITY_COMMON = 0.8         # レア度倍率（6段）。スタミナと HP の両方に掛かる
RARITY_RARE = 0.9
RARITY_MAGICAL = 1.0
RARITY_EPIC = 1.1
RARITY_LEGENDARY = 1.25
RARITY_MYTHIC = 1.5
HERB_GOOD_CHANCE = 0.7      # 薬草・きのこの増減が「増」になる確率（HP とスタミナで別々に引く）
HERB_MIN_RATE = 0.5         # 増減の大きさの下限（食料・医薬品の量に対する割合）
POTION_CLEARS_STATUS = True # ポーションで状態異常（`Character.status`）を消す
POTION_CLEARS_BUFFS = False # 消すときに、良い効果（敏捷強化・防御の構えなど）も一緒に消す
POTION_BUFFS = True         # ポーションを飲むとバフが1つ付く
POTION_BUFF_POWER = 1.0     # バフの強さの倍率。品を作った時点で掛けて品に書く
REWORK_ON_SIGHT = True      # 既にセーブに在る品も、画面に出た時点で作り直す

LOG_BASENAME = "item_effects.log"
LOG_LIMIT = 300

#: 効いているバフの控え。`state/potion_buffs/<世界>×<主人公>.json` に `{人物の鍵: 1件}`（1件の形は `buffs.entry_of`）。
#: 人物の鍵は `abilities.holder_key`（主人公は `player`、ほかは人物の id）。
STATE_DIRNAME = "potion_buffs"
ACTIVE = state.SysWorldStore("__instantale_134_potion_buffs_store__", STATE_DIRNAME,
                             "__instantale_134_potion_buffs_key__")
#: 書き換えたがまだ `state\` へ書いていない周回の鍵。ゲームの保存が通ったら書く（GAME.md §2.16）。
#: その場で書くと、保存の前に落ちたときに、品はセーブに残ったままバフだけが付く。
PENDING_ATTR = "__instantale_134_potion_buffs_pending__"


def pending():
    return state.process_store(PENDING_ATTR, {})


def write_pending():
    """まだ書いていない控えを `state\\` へ書く（ゲームの保存が通った後）。錠は呼ぶ側が持つ。"""
    store = ACTIVE.store()
    for key in sorted(pending()):
        # 読み直しで捨てた控えは書かない（空の控えで上書きしない）
        if store.cached(key) is None or store.save(key):
            pending().pop(key, None)


def forget_unsaved():
    """ロードと新規開始。まだ書いていない控えを捨て、次に引くときに `state\\` から読み直す。捨てた鍵の並び。"""
    store = ACTIVE.store()
    with store.lock:
        dropped = sorted(pending())
        pending().clear()
        store.forget()
    return dropped

# 画面に出す文言。分類ごとの語彙はそれぞれのファイルが持ち、文はここ。
# 値は日本語の原文で、表示言語の文は `t()` で引く（英語は lang/en.json）。
TEXTS = {
    "consumed": i18n.mark("{name}を消費した。"),
    "used_on": i18n.mark("{target}に{name}を使った。"),
    "stamina_up": i18n.mark("スタミナが{n}回復した。"),
    "stamina_down": i18n.mark("スタミナが{n}減った。"),
    "hp_up": i18n.mark("HPが{n}回復した。"),
    "hp_down": i18n.mark("HPが{n}減った。"),
    "cleared": i18n.mark("状態異常が消えた。"),
    "nothing": i18n.mark("何も起きなかった。"),
    "buff_gone": i18n.mark("{buff}の効果は消えた。"),
    "buff_on": i18n.mark("{buff}の効果が付いた（{value}）。"),
    "buff_over": i18n.mark("{buff}の効果が切れた。"),
    "buff_over_other": i18n.mark("{name}に付いていた{buff}の効果が切れた。"),
    "buff_note": i18n.mark("{item}。日付が変わるか、別のポーションを飲むと切れる。"),
}

# 再注入しても1組だけ持つ（件数）。
STORE_ATTR = "_instantale_item_effects_store"

# 分類ごとのファイルが公開している読み方。検査と他の分類から同じ名前で引けるように。
kind_of = healing.kind_of
is_reworked = healing.is_reworked
effect_of = healing.effect_of


def language():
    """品に書く鍵の綴りの言語。世界の言語が日本語なら `"ja"`、ほかは `"en"`（TECH.md §5.17「言語の文脈」）。

    前は `ui.language`（画面の言語で、en 以外を ja に丸める）で、繁体字・ru の世界にも日本語の鍵を書いていた。
    名前はこのモジュールから引く側のために残した。
    """
    return "ja" if i18n.context().world == "ja" else "en"


def labels_of():
    return healing.LABELS[language()]


def rules_of():
    """設定を分類ごとのファイルへ渡す形にまとめる（設定はこの入口だけが読む）。"""
    return {
        # レア度の6段の並びはローダの `items.RARITIES`（common〜mythic）
        "rarity": dict(zip(items.RARITIES, (
            float(RARITY_COMMON), float(RARITY_RARE), float(RARITY_MAGICAL),
            float(RARITY_EPIC), float(RARITY_LEGENDARY), float(RARITY_MYTHIC)))),
        "stamina_base": float(STAMINA_BASE),
        "stamina_per_value": float(STAMINA_PER_VALUE),
        "drink_rate": float(DRINK_RATE),
        "stamina_variance": float(STAMINA_VARIANCE),
        "hp_base_pct": float(HP_BASE_PCT),
        "hp_pct_per_value": float(HP_PCT_PER_VALUE),
        "hp_variance": float(HP_VARIANCE),
        "potion_hp_rate": float(POTION_HP_RATE),
        "herb_good_chance": float(HERB_GOOD_CHANCE),
        "herb_min_rate": float(HERB_MIN_RATE),
        "potion_clears_status": bool(POTION_CLEARS_STATUS),
    }


def rework(item, why="", rng=None):
    """品1つを作り直す。書いた効果の辞書か、何もしなければ False（記録は呼ぶ側）。

    `rng` を省くと `healing.RNG`（MOD 専用の乱数）から引く。
    バフの無いポーション（バフの無い版で作り直した品）には、バフの行だけを足す。
    """
    effects = healing.rework(item, rules_of(), labels_of(), rng)
    added = add_buff(item, rng)
    if added:
        effects = dict(effects or {}, **added)
    return effects


def add_buff(item, rng=None):
    """作り直し済みのポーションにバフの行を書く。書いた行 `{鍵: 値}` か None。"""
    if not POTION_BUFFS or kind_of(item) != "potion":
        return None
    field, attributes = healing.read_item(item)
    if not is_reworked(attributes) or buffs.read(attributes) is not None:
        return None
    rarity = field("rarity")
    step = items.RARITIES.index(rarity) if rarity in items.RARITIES else 0
    kind = buffs.choose(field("name"), field("description"), healing.RNG if rng is None else rng)
    lang = language()
    key = buffs.NAMES[lang][kind]
    value = buffs.value_text(kind, buffs.amount_of(kind, step, POTION_BUFF_POWER), lang)
    buffs.stamp(attributes, key, value, healing.burden_key(attributes))
    return {key: value}


def buff_of(item):
    """飲むと付くバフ `(種類, 量)`。切っているとき・ポーションでないときは None。"""
    if not POTION_BUFFS or kind_of(item) != "potion":
        return None
    return buffs.read(healing.read_item(item)[1])


def active_buff(app, holder):
    """その人物にいま効いているバフの1件。無ければ None。"""
    if not POTION_BUFFS:
        return None
    who = abilities.holder_key(app, holder)
    if who is None:
        return None
    _key, bucket = ACTIVE.bucket(app)
    entry = (bucket or {}).get(who)
    return entry if buffs.active(entry, ui.game_day(app)) else None


def put_buff(app, holder, buff, item_name):
    """飲んだ人のバフを置き換えて控える。控えられたら True。ファイルへは次の保存で書く。

    品を使う処理はワーカースレッドで、日送りの片付けは別のスレッドで走るので、控えの錠の中で書き換える。
    """
    who = abilities.holder_key(app, holder)
    today = ui.game_day(app)
    store = ACTIVE.store()
    if who is None or today is None or store is None:
        return False
    with store.lock:
        key, bucket = ACTIVE.bucket(app)
        if bucket is None:
            return False
        bucket[who] = buffs.entry_of(buff[0], buff[1], item_name, today)
        pending()[key] = True
    return True


def drop_expired(app):
    """切れたバフを控えから外す。外した `[(人物の鍵, 1件)]`。ファイルへは次の保存で書く。"""
    store = ACTIVE.store()
    if store is None:
        return []
    today = ui.game_day(app)
    with store.lock:
        key, bucket = ACTIVE.bucket(app)
        gone = [(who, entry) for who, entry in (bucket or {}).items() if not buffs.active(entry, today)]
        for who, _entry in gone:
            bucket.pop(who, None)
        if gone:
            pending()[key] = True
    return [(who, entry) for who, entry in gone if isinstance(entry, dict) and entry.get("kind") in buffs.KINDS]


def compose(item_name, planned, clear, buff=None, lost=None, target=None):
    """使ったときの1行。`target` は使う相手の名前（持ち主が自分で使うなら None）。"""
    parts = [t(TEXTS["used_on"], target=target, name=item_name) if target
             else t(TEXTS["consumed"], name=item_name)]
    if planned["stamina"] > 0:
        parts.append(t(TEXTS["stamina_up"], n=planned["stamina"]))
    elif planned["stamina"] < 0:
        parts.append(t(TEXTS["stamina_down"], n=-planned["stamina"]))
    if planned["hp"] > 0:
        parts.append(t(TEXTS["hp_up"], n=planned["hp"]))
    elif planned["hp"] < 0:
        parts.append(t(TEXTS["hp_down"], n=-planned["hp"]))
    if clear and planned["clear"]:
        parts.append(t(TEXTS["cleared"]))
    if buff:
        # 同じ種類の飲み直しは、付いた行だけで足りる
        if lost and lost["kind"] != buff[0]:
            parts.append(t(TEXTS["buff_gone"], buff=t(buffs.TITLES[lost["kind"]])))
        parts.append(t(TEXTS["buff_on"], buff=t(buffs.TITLES[buff[0]]), value=buffs.shown_value(*buff)))
    if len(parts) == 1:
        parts.append(t(TEXTS["nothing"]))
    # 日本語は句点で続け、ほかの言語（表が無ければ英語の訳）は空白で区切る
    return "".join(parts) if t.lang() == "ja" else " ".join(parts)


def apply(ctx):
    mod_owner = ctx.mod_name or "134_balance_item_effects"
    # 件数は注入をまたいで数える（ローダの `state.process_store`。足りない鍵と型の変わった鍵だけを埋める）
    store = state.process_store(STORE_ATTR, {"reworked": 0, "consumed": 0, "refused": 0})

    write = ctx.logger(LOG_BASENAME, stamp=False)
    # 品ごとの記録は LOG_LIMIT 行で打ち切り、超えたら1回だけ断りを書く。
    # 数は注入の間ずっと持ち、手で注入し直したら新しいログで数え直す（ctx.logger の span="injection"）
    note = ctx.logger(LOG_BASENAME, stamp=False, cap=LOG_LIMIT, span="injection",
                      cap_notice="... 以降は件数だけ数える（LOG_LIMIT={}）".format(LOG_LIMIT))

    def name_of(item):
        field, attributes = healing.read_item(item)
        return "{!r}/{}/{}".format(
            field("name"), (attributes or {}).get("item_detail"), field("rarity"))

    # 同じスレッドで走っている `consume_item` の控え。
    # `add_text` の差し替えは、この控えを持つスレッドの、品の名前を含む最初の1行だけ。
    active = {}
    # いま `consume_item` を通っている品。{スレッド: 品}
    using, using_lock = {}, threading.Lock()
    # `回復` を 0 にしている間の控え。{スレッド: Silenced}。間にゲームが保存したら元の値で保存させる（`save_game`）
    silenced = {}

    def save_before(call):
        """本体の consume_item の中で保存が走っても、セーブには元の `回復` を入れる（ローダの窓口 `saving`）。

        0 のまま保存し、品を外さずに終わる（断られた）と、読み込んだ後その品は二度と回復しない。
        バフの控えの錠も `save_after` まで持つ（保存の途中で付いたバフを、品の入っていないセーブと揃えて書かない）。
        本体は品を使う処理の中で、品を減らした後に保存する。回復とバフもその保存に入れる（`consume_item` の `settle`）。
        """
        lock = ACTIVE.store().lock
        lock.acquire()
        quiet = list(silenced.values())
        try:
            for entry in quiet:
                entry.restore()
            ticket = active.get(threading.get_ident())
            if ticket is not None:
                ticket["settle"]()
        except Exception:
            lock.release()
            raise
        return lock, quiet

    def save_after(call):
        """保存が済んだら（投げた回も）伏せ直す。バフの控えは、保存が通った回だけ書く。"""
        if not call.memo:
            return
        lock, quiet = call.memo
        try:
            for entry in quiet:
                if entry in silenced.values():
                    entry.silence()
            if call.error is None:
                write_pending()
        finally:
            lock.release()

    ACTIVE.bind(ctx, write)      # 下の2つが控えの錠を使う
    saving.on(mod_owner, ctx, before=save_before, after=save_after, always=True)

    def world_init(_call):
        dropped = forget_unsaved()
        if dropped:
            write("load: unsaved buffs of {} dropped".format(dropped))

    def in_use(item):
        return any(one is item for one in list(using.values()))

    chosen = party.Party(ctx, note, lambda item: rework_one(item, "use_on"), in_use)
    loads.on(mod_owner, ctx, (loads.WORLD,), before=chosen.drop, after=world_init, write=write)
    loads.on(mod_owner, ctx, (loads.TITLE,), before=chosen.drop, write=write)

    # ---- 品を作り直す --------------------------------------------------
    def rework_one(item, why, rng=None):
        # 前の版が英語の世界の品に残した回復量の鍵を先に片付ける（`healing.tidy`）
        if kind_of(item) is not None and healing.tidy(item):
            note("tidy {} {}".format(why, name_of(item)))
        effects = rework(item, why, rng)
        if effects:
            store["reworked"] += 1
            note("{} {} -> {}".format(why, name_of(item), effects))
            return True
        return False

    # ---- 生成の経路（`129_` と同じ3本。ローダの窓口 `items.on_made`）-------
    # 戻り値が品でない入口（`(Item, 鍵)` か None）も、窓口が品を取り出して1品ずつ渡す。
    # 出どころは生成の3入口だけに絞る（クラフトの置き場とマスターAIの名付けは今までどおり画面に出た時点で直す）。
    items.on_made(ctx, lambda call: rework_one(call.item, call.source), owner=mod_owner, write=write,
                  sources=(items.GENERATED, items.GENERATED_DICT, items.GENERATED_READY_MADE))

    # ---- 説明欄: 作り直し済みの品の `疲労負荷: 0` を伏せる -----------------
    # 描く間だけ伏せ、描き終えたら（投げた回も）並びごと戻す（ローダの窓口 `items.on` の DETAIL）。
    # 画面に出た時点の作り直し（下の `on_sight`）より先に登録する。before は登録の新しい順に呼ばれるので、
    # 作り直してから伏せる順になる。
    def hide_burden(call):
        _field, attributes = healing.read_item(call.item)
        hidden = healing.Hidden(attributes, () if POTION_BUFFS else buffs.keys())
        hidden.__enter__()
        return hidden

    def show_burden(call):
        if call.memo is not None:
            call.memo.__exit__(None, None, None)

    items.on(mod_owner, ctx, (items.DETAIL,), before=hide_burden, after=show_burden, always=True,
             write=write)

    # ---- 既にセーブに在る品（画面に出た時点で直す。`items.on_sight`）---------
    # 2列の画面（左右の持ち主）・所持品の画面・説明欄。`call.where` は window/left など。
    if REWORK_ON_SIGHT:
        items.on_sight(ctx, lambda call: rework_one(call.item, call.where), owner=mod_owner, write=write)
    else:
        items.off_sight(mod_owner)

    # ---- 使う ------------------------------------------------------------
    def refresh(app):
        """HUD の数字を塗り直す。本体は自分の変更ぶんしか塗っていない（ローダの `ui.refresh_status`。次のフレームで塗る）。"""
        ui.refresh_status(app, later=True)

    @ctx.wrap("__main__:ItemConsumeManager.consume_item", safe=True)
    def consume_item(orig, self, *args, **kwargs):
        # 並びは (self, item_instance, usable)
        item_instance = frames.arg(args, kwargs, "item_instance", 0)
        kind = kind_of(item_instance)
        if kind is None:
            return orig(self, *args, **kwargs)
        ident = threading.get_ident()
        with using_lock:
            again = in_use(item_instance)
            if not again:
                using[ident] = item_instance
        if again:
            note("already in use: {}".format(name_of(item_instance)))
            return None
        try:
            return consume_on(orig, self, item_instance, kind, args, kwargs)
        finally:
            using.pop(ident, None)

    def consume_on(orig, self, item_instance, kind, args, kwargs):
        """本体に品だけを減らさせ、効き目は使う相手に付ける。"""
        field, attributes = healing.read_item(item_instance)
        # 作り直し済みの品は `rework_one` の中で何もしない（前の版の鍵の片付けだけが走る）
        rework_one(item_instance, "consume")

        app = frames.attr(self, "app", None) or ui.find_app()
        owner = field("obtainer")
        if owner is None:
            owner = frames.attr(app, "player", None)
        # 品は持ち主（`owner`）から減り、効き目は使う相手（`target`）に付く。選ばれていなければ同じ人。
        target = chosen.take(item_instance)
        if target is None:
            target = owner
        # 割合で書かれた HP は、使う人の最大 HP から量に直す。
        hp_delta, stamina_delta, clear = effect_of(item_instance, target)
        keep = () if POTION_CLEARS_BUFFS else battle_effects.boons(app, target)
        planned = healing.plan(target, hp_delta, stamina_delta, clear, keep)
        item_name = frames.text_of(item_instance, "name") or ""
        buff = buff_of(item_instance)
        if buff and (abilities.holder_key(app, target) is None or ACTIVE.bucket(app)[1] is None):
            buff = None         # 誰に付けるか、どの周回かが分からない。付いたと書かない
        if buff and ui.game_day(app) is None:
            note("WARN: no game day; buff {} of {} not added".format(buff, name_of(item_instance)))
            buff = None         # 切れる日が決まらない
        ticket = {"name": item_name, "shown": False, "settled": False,
                  "text": compose(item_name, planned, clear, buff, active_buff(app, target),
                                  None if target is owner else frames.text_of(target, "name"))}
        before = healing.inventory_size(owner)

        def held():
            bag = items.inventory_of(owner)
            return None if bag is None else any(one is item_instance for one in bag.values())

        was_held = held()

        def settle():
            """使った品が持ち物から消えていたら、決めた量とバフを1回だけ反映する。

            数では見ない。保存の前に別の MOD が品を足し引きしても外れないように。
            """
            if not ticket["settled"] and was_held and held() is False:
                reflect()

        def reflect():
            ticket["settled"] = True
            healing.commit(target, planned, keep)
            if buff:
                put_buff(app, target, buff, item_name)

        ticket["settle"] = settle

        # 本体には何も回復させない。`回復` を間だけ 0 に、`usable` は真で通す
        # （渡されていなかった呼び方でも真にするので insert=True）。
        call_args, call_kwargs, _ = frames.replace_arg(args, kwargs, "usable", 1, True, insert=True)
        ident = threading.get_ident()
        active[ident] = ticket
        try:
            with healing.Silenced(attributes, labels_of()) as quiet:
                silenced[ident] = quiet
                try:
                    result = orig(self, *call_args, **call_kwargs)
                finally:
                    silenced.pop(ident, None)
        finally:
            active.pop(ident, None)

        after = healing.inventory_size(owner)
        consumed = ticket["settled"] or before is None or after is None or after < before
        if not consumed:
            store["refused"] += 1
            note("refused {} (inventory {} -> {})".format(name_of(item_instance),
                                                          before, after))
            return result

        if not ticket["settled"]:
            reflect()
        store["consumed"] += 1
        note("consumed {} kind={} planned={} buff={} owner={}{}".format(
            name_of(item_instance), kind, planned, buff,
            frames.short(frames.attr(owner, "name", ""), 30),
            "" if target is owner else " used_on={}".format(frames.short(frames.attr(target, "name", ""), 30))))
        if not ticket["shown"]:
            # 本体が1行も出さなかった（版が変わった等）。こちらで出す。
            adder = frames.attr(app, "add_text", None)
            if callable(adder):
                try:
                    adder(ticket["text"])
                except Exception:
                    ctx.log_exc("item effects: add_text failed")
        refresh(app)
        return result

    def use_text(context, app):
        """使った品の名前が入った1行を、作り直した効き目の文に替える（ローダの窓口 `text_filters`）。"""
        ticket = active.get(threading.get_ident())
        if (ticket is not None and not ticket["shown"]
                and isinstance(context, str) and ticket["name"]
                and ticket["name"] in context):
            ticket["shown"] = True
            return ticket["text"]
        return None

    text_filters.on(mod_owner, ctx, use_text)

    # ---- 所持品の画面を持つ MOD への答え（ローダの窓口 `item_use`）-----------
    def give(app, widget, member_id):
        """仲間に使う。使い始めたら真（品は呼び出しの中で持ち物から消える）。"""
        chosen.use_on(widget, member_id)
        return not party.held_by_player(app, items.unwrap(widget))

    def effect_after(app, item, target):
        """使った後の HP とスタミナの見込み。量がまだ決まっていない品（使う時に作り直す品）は None。"""
        if kind_of(item) is None:
            return None
        if REWORK_ON_SIGHT:
            rework_one(item, "preview")
        if not is_reworked(healing.read_item(item)[1]):
            return None
        hp_delta, stamina_delta, clear = effect_of(item, target)
        planned = healing.plan(target, hp_delta, stamina_delta, clear)
        out = {}
        for key, delta, name, top in (("hp", hp_delta, "current_hp", "max_hp"),
                                      ("stamina", stamina_delta, "physical_integrity", "max_physical_integrity")):
            now, cap = (healing.num(frames.attr(target, part, None)) for part in (name, top))
            if delta and now is not None:
                out[key] = (int(now), int(now + planned[key]), int(cap or now))
        return out

    item_use.declare(item_use.GIVE, give, owner=mod_owner, write=write)
    item_use.declare(item_use.EFFECT, effect_after, owner=mod_owner, write=write)

    # ---- 飲んで付いたバフ --------------------------------------------------
    def buff_answer(read):
        """効いているバフを窓口の答えの形にする関数。無ければ None を返す。"""
        def answer(app, holder):
            entry = active_buff(app, holder)
            return read(entry) if entry else None
        return answer

    def buff_title(app, holder):
        entry = active_buff(app, holder)
        return t(buffs.TITLES[entry["kind"]]) if entry else ""

    def buff_row(app, character):
        """人物欄の健康状態の箱に出す1件。"""
        entry = active_buff(app, character)
        if not entry:
            return None
        title = t(buffs.TITLES[entry["kind"]])
        return {"line": title,
                "detail": {"name": title, "effects": [buffs.shown_value(entry["kind"], entry["amount"])],
                           "text": t(TEXTS["buff_note"], item=entry.get("item") or "")}}

    def after_days(call):
        """日付が変わったら切れたバフを外し、1行ずつ出す。"""
        for who, entry in drop_expired(call.app):
            title = t(buffs.TITLES[entry["kind"]])
            note("buff over {} {}".format(who, entry))
            if who == ui.PLAYER_ID:
                text = t(TEXTS["buff_over"], buff=title)
            else:
                text = t(TEXTS["buff_over_other"], name=ui.character_name(call.app, who), buff=title)
            if POTION_BUFFS:
                try:
                    call.app.add_text(text)
                except Exception:
                    ctx.log_exc("item effects: add_text failed")

    abilities.declare(mod_owner, buff_answer(buffs.ability_answer), label=buff_title)
    battle_effects.declare(mod_owner, buff_answer(buffs.battle_answer))
    sheet_text.on(mod_owner, ctx, buff_row, section=sheet_text.STATUS, write=write)
    durations.on_days(mod_owner, ctx, after=after_days, write=write)

    write("---- installed  healing: stamina={:g}+{:g}*value drink={:g} var={:g} | "
          "hp={:g}%+{:g}%*value var={:g} potion={:g} | rarity={} herb good={:g} min={:g} "
          "potion_clears={} clears_buffs={} buffs={} x{:g} on_sight={} ----"
          .format(float(STAMINA_BASE), float(STAMINA_PER_VALUE), float(DRINK_RATE),
                  float(STAMINA_VARIANCE), float(HP_BASE_PCT), float(HP_PCT_PER_VALUE),
                  float(HP_VARIANCE), float(POTION_HP_RATE),
                  [float(RARITY_COMMON), float(RARITY_RARE), float(RARITY_MAGICAL),
                   float(RARITY_EPIC), float(RARITY_LEGENDARY), float(RARITY_MYTHIC)],
                  float(HERB_GOOD_CHANCE), float(HERB_MIN_RATE),
                  bool(POTION_CLEARS_STATUS), bool(POTION_CLEARS_BUFFS),
                  bool(POTION_BUFFS), float(POTION_BUFF_POWER),
                  bool(REWORK_ON_SIGHT)))
    ctx.log("item effects: installed (healing: stamina {:g}+{:g}*value, hp {:g}%+{:g}%*value, "
            "on_sight={})".format(float(STAMINA_BASE), float(STAMINA_PER_VALUE),
                                  float(HP_BASE_PCT), float(HP_PCT_PER_VALUE),
                                  bool(REWORK_ON_SIGHT)))
