# -*- coding: utf-8 -*-
"""店の売買の画面を「商談台」にする。遊ぶ側の仕様は DOC.md。

    [売買する]  ゲームの売買の画面の上に、商談台の画面を重ねる
                （左: 店の品 / 中: 店主・買う台・売る台・差し引き / 右: 所持品）
    品を台へドラッグして載せ、「取引する」でまとめて売り買いする。「値切る」で額を持ちかける

式は `rules.py`、LLM への文は `talk.py`、画面は `window.py`。

##### ゲームのどこに触るか

- ゲームの2列の画面は開いたままにし、その上に自分の画面を重ねる。
  取引では裏の画面の品の部品（`InventoryItem`）を動かす。
  `Item.buy` / `Item.sell` → `place_new_item` → `change_inventory` の順はゲームの承認のボタンと同じなので、
  品が動いたことを見ているほかの MOD の処理もそのまま働く（GAME.md §2.13.1.3）
- 開くのは、いま居る施設の主が相手の店だけ。
  盗品の買取・受け渡し・保管庫・MOD の人物の店は、ゲームの画面のまま
- 値切った額は、取引の直前に品の `買価` / `売価` へ書く。持ち主が替わるとゲームと値段の関所が付け直すので残らない
- 探し物と目玉は値段の段（`prices.adjust`）で、その店に居る間だけ掛かる
- 画面を重ねている間は、裏の品の部品がマウスに反応して詳細の箱を出すのを止める（`InventoryItem.on_mouse_pos`）
- 控えは `state/trade_overhaul/` に、世界と主人公の組ごとに置く（店ごとの取引の点・探し物・目玉・その日の根気）
"""
import os
import random
import sys
import threading
import time

from instantale_modloader import abilities, arrivals, equipment, expressions, frames, i18n, items, llm, modnpc, \
    npcs, panels, prices, saves, shop_info, state as loader_state, twin_windows, ui

from . import rules, talk, window

t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること。`tools/check_mods.py` が AST で突き合わせる）
ENABLED = True                 # 「売買する」で商談台を開く。切るとゲームの売買の画面
HAGGLE_MAX = 25                # 値切りで動かせる額の上限（台の品の額の合計に対する %）。0 で値切りなし
SEEK_ENABLED = True            # 店主が探している品を高く買い取る
SPECIAL_PCT = 30               # 目玉の品の値引き（%）。0 で目玉なし

# ---- 文（ゲーム画面の文は常体。原文に印を付け、画面に出す所で `t()` で引く。TECH.md §5.17）
TITLE = i18n.mark("商談台")
AFFINITY_TEXT = i18n.mark("好感度 {value}")
RESTOCK_TEXT = i18n.mark("入荷まで{days}日")
RESTOCK_SOON = i18n.mark("まもなく入荷")
UNTIL_TEXT = i18n.mark("あと{days}日")
SEEK_MANY = i18n.mark("{name}（{count}つ）")
RATE_TEXT = "×{rate}"
MONEY = "{}G"
#: 差し引きの額。符号は付けず、主人公が払うか受け取るかを言葉で出す（ボタン・差し引きの欄・つまみの上の額）。
NET_PAY = i18n.mark("支払い {amount}")
NET_GET = i18n.mark("受け取り {amount}")
#: 差し引きの欄の見出し（額は大きな字で別に出す）。
NET_HEAD_PAY = i18n.mark("支払い")
NET_HEAD_GET = i18n.mark("受け取り")
TOTAL_TEXT = i18n.mark("計 {amount}")
BUY_PRICE = i18n.mark("買値")
SELL_PRICE = i18n.mark("売値")
BASE_ROW = i18n.mark("元の値")
HAGGLED_ROW = i18n.mark("値切った額")
NO_PRICE = i18n.mark("この店では売れない。")
WORN_NOTE = i18n.mark("身に着けている品は売れない。")
SPECIAL_HEAD = i18n.mark("目玉")
SEEK_HEAD = i18n.mark("探し物")
KIND_TEXT = i18n.mark("{rarity}・{kind}")
HAGGLE_LABEL = i18n.mark("値切る")
#: 値切りを使い切った日の、値切るボタンの下の行。
HAGGLE_DONE = i18n.mark("今日は終了")
DEAL_LABEL = i18n.mark("取引する")
#: 台の下のボタン。値切りの欄のボタンと同じ名前にする（額は隣の差し引きの欄に出ている）。
DEAL_PAY = i18n.mark("購入")
DEAL_GET = i18n.mark("売却")
#: 値切りの欄のボタン。取り決めた額で、主人公が払うなら購入、受け取るなら売却。
TAKE_PAY = i18n.mark("購入（{amount}）")
TAKE_GET = i18n.mark("売却（{amount}）")
ASK_LABEL = i18n.mark("交渉（{amount}）")
BACK_LABEL = i18n.mark("戻る")
WAIT_LABEL = i18n.mark("返事を待っている…")
MARK_NOW = i18n.mark("今の額")
MARK_LAST = i18n.mark("前の持ちかけ")
NO_GOLD = i18n.mark("所持金が足りない")
NO_ROOM_MINE = i18n.mark("所持品に入りきらない")
NO_ROOM_SHOP = i18n.mark("店の棚に入りきらない")
NO_HOLD = i18n.mark("棚からあふれた品は取引できない")
DEAL_FAILED = i18n.mark("{items}は取引できなかった。")
ANSWER_YES = i18n.mark("はい")
ANSWER_NO = i18n.mark("いいえ")
LIST_SEP = i18n.mark("、")
#: 見込みの内訳の呼び名（鍵は `rules.modifiers`）。
CHANCE_LABELS = {"charisma": i18n.mark("魅力"), "affinity": i18n.mark("好感度"), "tone": i18n.mark("店主の応じ方"),
                 "stars": i18n.mark("お得意さま"), "tries": i18n.mark("断られた"), "words": i18n.mark("前の言い分")}
#: 次の ★ で増える特典。
STAR_GAINS = (i18n.mark("次の★で、値切りが通りやすくなる"), i18n.mark("次の★で、目玉が2品になる"),
              i18n.mark("次の★で、探している品をもっと高く買い取る"))
#: LLM の返事が無いときの店主の台詞。
PLAIN_LINES = {"accept": i18n.mark("わかった、その額でいい。"), "counter": i18n.mark("そこまでは無理だ。間を取ろう。"),
               "refuse": i18n.mark("その額では売り買いできない。")}
#: 返事ごとの店主の表情（差分の絵があれば使う。先に見つかったもの）。
MOODS = {"accept": ("smile",), "counter": ("sad", "surprised"), "refuse": ("angry", "sad")}
TYPE_NAMES = {"weapon": i18n.mark("武器"), "wearable": i18n.mark("防具"), "healing_item": i18n.mark("回復"),
              "consumable": i18n.mark("消耗品"), "utility": i18n.mark("道具"), "material": i18n.mark("素材")}

# ---- コード側の決まり
OWNER = "930_trade_overhaul"
LOG_BASENAME = "trade_overhaul.log"
STORE_ATTR = "_instantale_trade_overhaul"
STATE_DIRNAME = "trade_overhaul"
HAGGLE_MANAGER = "mod_trade_overhaul_haggle"
SEEK_MANAGER = "mod_trade_overhaul_seek"
SHOP_CHOICE = "売買する"
SITUATION = "shop"
DETAIL_BOX = ("scripts.hud.new_hud", "ItemDetailBox")
LLM_TIMEOUT = 90
#: 商談台を重ねる見直しを続ける秒数。ゲームの画面が出るまで（値段の MOD が品を調べる間、画面は遅れて出る）と、
#: 出てから品が並ぶまで。
OPEN_WAIT, GRID_WAIT = 180, 2
#: 値切りの帯の色の刻み。
BAR_PIECES = 40
#: つまみの始めの位置（今の額からつまみの右の端までの割合）。
FIRST_RATIO = 0.4


class _BoxItem(object):
    """ゲームの詳細の箱に渡す、品の部品の代わり。箱は `item_instance` と品の属性を読む。"""

    def __init__(self, item):
        self.item_instance = item

    def __getattr__(self, name):
        return getattr(self.item_instance, name)


def money(amount):
    return ui.rewrite_coins(MONEY.format(int(amount)))


def net_text(net):
    """差し引きの字。主人公が払うなら「支払い 〇G」、受け取るなら「受け取り 〇G」、0 なら「0G」。"""
    if net > 0:
        return t(NET_PAY, amount=money(net))
    if net < 0:
        return t(NET_GET, amount=money(-net))
    return money(0)


def net_head(net):
    """差し引きの欄の見出し。払うなら「支払い」、受け取るなら「受け取り」、0 なら None（見出しは画面の既定）。"""
    return t(NET_HEAD_PAY) if net > 0 else t(NET_HEAD_GET) if net < 0 else None


def deal_text(net):
    """台の下の取引のボタン。払うなら「購入」、受け取るなら「売却」、0 なら「取引する」。"""
    return t(DEAL_PAY) if net > 0 else t(DEAL_GET) if net < 0 else t(DEAL_LABEL)


def take_text(net):
    """値切りの欄の取引のボタン。払うなら「購入（〇G）」、受け取るなら「売却（〇G）」、0 なら「取引する」。"""
    if net > 0:
        return t(TAKE_PAY, amount=money(net))
    if net < 0:
        return t(TAKE_GET, amount=money(-net))
    return t(DEAL_LABEL)


def net_tone(net):
    return rules.LOSS if net > 0 else rules.GAIN if net < 0 else rules.EVEN


def _items_of(inventory, tries=5):
    """持ち物の辞書の `(鍵, 品)` の並び。別スレッドが品を足している最中なら取り直す。"""
    for _ in range(tries):
        try:
            return list((inventory or {}).items())
        except RuntimeError:
            continue
    return []


def _store():
    """世代をまたぐ入れ物。プロセスに1つ。"""
    return loader_state.process_store(STORE_ATTR, {"rng": random.Random(), "window": None, "worlds": None})


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    store = _store()
    if store["worlds"] is None:
        store["worlds"] = loader_state.WorldStore(ctx, STATE_DIRNAME, write=write)
    worlds = store["worlds"].rebind(ctx, write)
    rng = store["rng"]
    screen = ui.Screen(ctx, write, tag="trade", mark="mod_trade_overhaul")
    save_soon = ui.saver(ctx, write, "trade")
    shown = panels.Toggle(store, key="window", log_exc=lambda text: ctx.log_exc("trade: " + text))
    lock = threading.Lock()
    asking = set()                  # 探し物を頼んでいる最中の店
    #: 画面を開いている間の状態。`serial` は開くたびに進む（前に開いたときの返事を捨てるため）。
    view = {"serial": 0, "win": None, "shop": None}
    #: いま居る店の探し物と目玉（値段の段が品ごとに読む）。`key` が替われば読み直す。
    tariff = {"key": None, "seeks": {}, "specials": {}, "plain": frozenset(), "rev": 0}

    def fresh_view():
        view.update({"trays": {rules.BUY: [], rules.SELL: []}, "spots": {}, "selected": {}, "question": None,
                     "haggling": False, "waiting": False, "deal": None, "ratio": FIRST_RATIO, "words": "",
                     "line": "", "mood": None, "spilled": {}})
    fresh_view()

    def later(fn):
        screen.schedule(lambda: screen.guarded(fn))

    # ------------------------------------------------------------ ゲームを読む
    def shop_of(app):
        """いま居る店 `{"facility", "keeper_id", "keeper", "key"}`。商談台を開く店でなければ None。"""
        facility = ui.current_facility(app)
        choices = getattr(facility, "choices", None)
        if facility is None or not isinstance(choices, dict) or ui.choice_key(choices, SHOP_CHOICE) is None:
            return None
        keeper_id, keeper = ui.facility_owner(app, facility)
        if keeper is None or keeper_id is None or modnpc.is_mod_npc(keeper_id):
            return None
        return {"facility": facility, "keeper_id": keeper_id, "keeper": keeper,
                "key": "{}/{}".format(ui.area_id_of(ui.current_area(app)), getattr(facility, "id", ""))}

    def holder(side):
        """品の向きの、いまの持ち主（買う品は店主、売る品は主人公）。"""
        app = ui.find_app()
        return view["shop"]["keeper"] if side == rules.BUY else getattr(app, "player", None)

    def attributes(item):
        found = getattr(item, "attributes", None)
        return found if isinstance(found, dict) else {}

    def price_of(item, side):
        """品の今の額。額が付いていなければ None。"""
        value = frames.to_number(items.attr_get(attributes(item), prices.BUY if side == rules.BUY else prices.SELL))
        return int(round(value)) if value is not None and value >= 0 else None

    def kind_of(item):
        return rules.kind_of(attributes(item).get("item_detail"))

    def size_of(item):
        return (max(1, int(frames.to_number(getattr(item, "width_slots", 1)) or 1)),
                max(1, int(frames.to_number(getattr(item, "height_slots", 1)) or 1)))

    def worn(app):
        """身に着けている品の `id()` の集まり。ゲームの装備の辞書と、装備欄の MOD の品の両方。"""
        return {id(item) for _part, item in equipment.worn(app, getattr(app, "player", None)) or ()}

    def refusal(app, item, worn_now):
        """主人公の品をこの店に売れない理由。売れるなら空文字。"""
        if id(item) in worn_now:
            return t(WORN_NOTE)
        if price_of(item, rules.SELL) is None:
            return t(NO_PRICE)
        return shop_info.ask(shop_info.REFUSAL, app, item) or ""

    def keeper_info(app, shop):
        keeper = shop["keeper"]
        row = npcs.player_row(keeper) or {}
        return {"keeper": getattr(keeper, "name", None), "facility": getattr(shop["facility"], "name", None),
                "area": ui.area_name(app, ui.current_area(app), limit=None),
                "profile": getattr(keeper, "profile", None), "personality": getattr(keeper, "personality", None),
                "speech": getattr(keeper, "speech_style", None), "relation": row.get("relationship"),
                "feeling": row.get("affinity_text"), "affinity": npcs.affinity_value(keeper),
                "life_log": npcs.life_log_text(app, keeper) or talk.NONE_TEXT}

    # ------------------------------------------------------------ 店ごとの控え
    def shops_of(app):
        """この周回の `(鍵, {店の鍵: 控え})`。世界が読めなければ鍵は None（読み書きしない）。"""
        key = worlds.playthrough(app)
        if not key or key == loader_state.UNKNOWN_WORLD:
            return None, {}
        return key, worlds.load(key).setdefault("shops", {})

    def record_of(app, shop_key):
        with worlds.lock:
            return dict(shops_of(app)[1].get(shop_key) or {})

    def change_record(app, shop_key, fn):
        """店の控えを書き換えて保存する。`fn(控え)` の戻り値を返す。"""
        day = ui.game_day(app)
        with worlds.lock:
            key, shops = shops_of(app)
            if key is None or day is None:
                write("WARN record: the world or the day is unknown; not kept")
                return None
            result = fn(shops.setdefault(shop_key, {}))
            for old in [k for k, row in shops.items() if k != shop_key and rules.forgettable(row, day)]:
                del shops[old]
            worlds.save(key)
        tariff["rev"] += 1
        return result

    # ------------------------------------------------------------ 値段の段
    def tariff_now(app):
        """いま居る店の探し物 `{種類: 倍率}` と目玉 `{品の id: 値引き}`。"""
        facility = ui.current_facility(app)
        day = ui.game_day(app)
        key = (id(facility), day, tariff["rev"], ENABLED, SEEK_ENABLED, SPECIAL_PCT)
        if tariff["key"] != key:
            shop = shop_of(app) if ENABLED and facility is not None else None
            record = record_of(app, shop["key"]) if shop is not None else {}
            stars = rules.stars_of(record.get("points"))
            tariff["seeks"] = {row["kind"]: rules.seek_rate(row, stars) for row in rules.live_seeks(record, day)} \
                if SEEK_ENABLED else {}
            tariff["specials"] = rules.live_specials(record, day) if SPECIAL_PCT > 0 else {}
            tariff["key"] = key
        return tariff

    def layer(item, key, price):
        """関所の段。目玉は買値を引き、探し物は売値に倍率を掛ける。触らないなら None。"""
        app = ui.find_app()
        if app is None:
            return None
        now = tariff_now(app)
        if key == prices.BUY:
            percent = now["specials"].get(str(getattr(item, "id", None)))
            return price * (100 - percent) / 100.0 if percent else None
        if not now["seeks"] or id(item) in now["plain"]:
            return None
        rate = now["seeks"].get(rules.kind_of((prices.read_item(item)[1] or {}).get("item_detail")))
        return price * rate if rate else None

    def price_note(item, key):
        if key == prices.BUY:
            return t(SPECIAL_HEAD), ""
        kind = kind_of(item)
        return t(SEEK_HEAD), t(rules.KINDS[kind]["name"]) if kind else ""

    prices.install(ctx, write)
    prices.adjust(OWNER, layer, temporary=True, write=write, note=price_note)

    def settle_tariff(app):
        """売る台の品のうち、探している数を超えた分は素の売値にする。"""
        day = ui.game_day(app)
        left = {row["kind"]: row["left"] for row in rules.live_seeks(record_of(app, view["shop"]["key"]), day)}
        plain = set()
        for _key, item in tray_items(rules.SELL):
            kind = kind_of(item)
            if kind in left:
                if left[kind] <= 0:
                    plain.add(id(item))
                left[kind] -= 1
        if frozenset(plain) != tariff["plain"]:
            tariff["plain"] = frozenset(plain)
            prices.refresh("trade desk")

    # ------------------------------------------------------------ 探し物と目玉
    def begin_seek(app, shop):
        """探し物を決め直す頃なら、裏で LLM に頼む。棚がまだ空の店は、次に品が並んだときに頼む。"""
        day = ui.game_day(app)
        shelf = _items_of(items.inventory_of(shop["keeper"]))
        if not SEEK_ENABLED or day is None or not shelf or not rules.seek_due(record_of(app, shop["key"]), day):
            return
        playthrough = worlds.playthrough(app)
        token = (playthrough, shop["key"])
        with lock:
            if token in asking:
                return
            asking.add(token)
        barred = {kind for kind in (kind_of(item) for _key, item in shelf) if kind}
        prompt = talk.seek_prompt(keeper_info(app, shop), getattr(shop["facility"], "description", None), barred)

        def run():
            answers = []
            try:
                structure = llm.create_structure(ctx, "ModTradeSeek", {name: (str, ...) for name in talk.SEEK_FIELDS},
                                                 label="trade")
                if structure is not None:
                    answers = talk.read_seeks(llm.ask(
                        ctx, SEEK_MANAGER, llm.add_language_rule([{"role": "user", "content": prompt}]),
                        timeout=LLM_TIMEOUT, structure=structure, label="trade", write=write))
            except Exception:
                ctx.log_exc("trade: the seek request failed")
            finally:
                with lock:
                    asking.discard(token)
            later(lambda: done(answers))

        def done(answers):
            app_now = ui.find_app()
            if app_now is None or worlds.playthrough(app_now) != playthrough:
                return                              # 待つ間に別の周回へ移った
            def put(record):
                if rules.seek_due(record, day):
                    record["seek"] = rules.make_seeks(answers, barred, day, rng)
                return record.get("seek")
            found = change_record(app_now, shop["key"], put)
            write("seek: {} answers {} -> {}".format(shop["key"], answers, found))
            if view["shop"] is not None and view["shop"]["key"] == shop["key"]:
                settle_tariff(app_now)
                prices.refresh("trade seek")
                refresh_window()
        threading.Thread(target=run, name="trade_overhaul_seek", daemon=True).start()

    def begin_special(app, shop):
        """目玉の品を決め直す頃なら決める。"""
        day = ui.game_day(app)
        if SPECIAL_PCT <= 0 or day is None:
            return
        ids = [str(getattr(item, "id", "")) for _key, item in _items_of(items.inventory_of(shop["keeper"]))
               if price_of(item, rules.BUY)]
        if not ids or not rules.special_due(record_of(app, shop["key"]), day, ids):
            return

        def put(row):
            row["special"] = rules.make_specials(ids, rules.stars_of(row.get("points")), day, SPECIAL_PCT, rng)
            return row["special"]
        found = change_record(app, shop["key"], put)
        write("special: {} -> {}".format(shop["key"], found))

    # ------------------------------------------------------------ 台
    def tray_items(side):
        """台の品 `[(鍵, 品)]`。持ち物から無くなった品は外す。"""
        inventory = items.inventory_of(holder(side)) or {}
        keys = [key for key in view["trays"][side] if inventory.get(key) is not None]
        view["trays"][side][:] = keys
        return [(key, inventory[key]) for key in keys]

    def tray_spots(side, pairs):
        got = rules.arrange([(size_of(item), view["spots"].get((side, key))) for key, item in pairs], *rules.TRAY)
        return got if got is not None else [(0, 0)] * len(pairs)

    def fits(side, pairs, item, spot=None):
        """台に品を足せる位置。`spot` を渡せばその位置だけを見る。置けなければ None。"""
        entries = list(zip([size_of(i) for _k, i in pairs], tray_spots(side, pairs)))
        got = rules.arrange(entries + [(size_of(item), spot)], *rules.TRAY)
        return got[-1] if got is not None and (spot is None or got[-1] == tuple(spot)) else None

    def changed():
        """台の中身が変わった。取り決めた額は元へ戻る。"""
        app = ui.find_app()
        view.update({"deal": None, "haggling": False, "question": None, "ratio": FIRST_RATIO})
        settle_tariff(app)

    def entries_of():
        """取引の品 `[(向き, 鍵, 品, 額)]`。売る品、買う品の順。"""
        return [(side, key, item, price_of(item, side) or 0)
                for side in (rules.SELL, rules.BUY) for key, item in tray_items(side)]

    def deal_now(app):
        """今の取り決め `{"sign", "list", "volume", "standing", "weight", "last"}`。台か額が変わっていれば作り直す。"""
        entries = entries_of()
        sign = tuple((side, key, price) for side, key, _item, price in entries)
        deal = view["deal"]
        if deal is None or deal["sign"] != sign:
            net = sum(price if side == rules.BUY else -price for side, _key, _item, price in entries)
            deal = view["deal"] = {"sign": sign, "list": net, "volume": sum(row[3] for row in entries),
                                   "standing": net, "weight": None, "last": None}
        return deal

    def trouble(app, deal):
        """取引できない理由。できるなら空文字。"""
        gold = ui.gold_of(app) or 0
        if deal["standing"] > gold:
            return t(NO_GOLD)
        leaving = {side: {id(item) for _key, item in tray_items(side)} for side in (rules.BUY, rules.SELL)}
        for side, note in ((rules.BUY, NO_ROOM_MINE), (rules.SELL, NO_ROOM_SHOP)):
            other = rules.SELL if side == rules.BUY else rules.BUY
            coming = [size_of(item) for _key, item in tray_items(side)]
            # 数えるのはゲームのマスの分だけ（画面の上で右に足した列の品は、ゲームのマスを使っていない）
            game_cols = view["grids"][other]["game_cols"]
            staying = [((w, h), (x, grid_rows(other) - y - h)) for _key, item, x, y, w, h in view["grids"][other]["rows"]
                       if id(item) not in leaving[other] and x + w <= game_cols]
            if coming and not rules.receive(staying, coming, game_cols, grid_rows(other)):
                return t(note)
        # 売り買いはゲームの画面の部品で行う。ゲームが棚に置けなかった品（右に足した列の品）には部品が無いことがある
        found = board(app)
        if found is not None and any(id(item) not in found["widgets"] for _s, _k, item, _p in entries_of()):
            return t(NO_HOLD)
        return ""

    def grid_rows(side):
        """グリッドの段の数。"""
        return view["grids"][side]["size"]

    # ------------------------------------------------------------ 裏のゲームの画面
    def board(app):
        """ゲームの売買の画面の `{BUY: 店の品のグリッド, SELL: 所持品のグリッド, "widgets": {id(品): 部品}}`。無ければ None。"""
        from kivy.core.window import Window
        shop = view["shop"] or shop_of(app)
        if shop is None:
            return None
        player = getattr(app, "player", None)
        groups = {}
        for node in ui.walk_widgets(Window):
            owner = frames.attr(node, "obtainer", None)
            if owner is None or not callable(frames.attr(node, "place_new_item", None)):
                continue
            side = rules.SELL if owner is player else rules.BUY if owner is shop["keeper"] else None
            if side is not None and node.parent is not None:
                groups.setdefault(id(node.parent), {})[side] = node
        for found in groups.values():
            if rules.BUY in found and rules.SELL in found:
                found["widgets"] = {id(child.item_instance): child for child in list(found[rules.BUY].parent.children)
                                    if frames.attr(child, "item_instance", None) is not None}
                return found
        return None

    def read_grids(app, found):
        """両側の持ち物の並び。`rows` は `[(鍵, 品, x, 下からの y, 幅, 高さ)]`。

        `cols` は画面の列の数、`game_cols` はゲームのグリッドの列の数。品がゲームのマスに入りきらないときは、
        入らない品を右に足した列に置き、`cols` が `game_cols` より大きくなる（`rules.arrange_spill`）。
        """
        out = {}
        hidden = set()
        try:
            hidden = {id(item) for _part, item in equipment.gear(app, getattr(app, "player", None)) or ()}
        except Exception:
            pass                                    # `worn` が同じ失敗をログに残す
        for side in (rules.BUY, rules.SELL):
            cols, rows = int(found[side].cols), int(found[side].rows)
            pairs = [(key, item) for key, item in _items_of(items.inventory_of(holder(side)))
                     if not (side == rules.SELL and id(item) in hidden)]
            wants = []
            for _key, item in pairs:
                w, h = size_of(item)
                pos = getattr(item, "grid_pos", None)
                spot = None
                if isinstance(pos, (list, tuple)) and len(pos) >= 2:
                    x, y = frames.to_number(pos[0]), frames.to_number(pos[1])
                    if x is not None and y is not None:
                        spot = (int(x), rows - int(y) - h)
                wants.append(((w, h), spot))
            got, shown = rules.arrange_spill(wants, cols, rows)
            # 描き直すたびに読むので、足した列の数が変わったときだけ残す
            if shown > cols and view["spilled"].get(side) != shown:
                write("WARN grid: the {} side does not fit in {}x{}; {} column(s) added on the screen".format(
                    side, cols, rows, shown - cols))
            view["spilled"][side] = shown
            out[side] = {"cols": shown, "game_cols": cols, "size": rows, "rows": [
                (key, item, x, rows - y - size[1], size[0], size[1])
                for (key, item), (size, _want), (x, y) in zip(pairs, wants, got)]}
        return out

    def close_game(app):
        """ゲームの売買の画面を閉じる。外側を押したときと同じ手順（GAME.md §2.13.1.3）。"""
        if not twin_windows.is_open(app):
            return
        hud = ui.find_hud(app)
        close = getattr(hud, "turnoff_window_visibility", None)
        target = getattr(hud, twin_windows.TWIN_DATA_ATTR, None)
        if not callable(close) or not isinstance(target, dict):
            write("WARN close: cannot close the game's trade screen")
            return
        close(hud, target)
        after = getattr(hud, "on_backdrop_callback", None)
        if callable(after):
            after()

    # ------------------------------------------------------------ 画面の中身
    def kind_text(item):
        kind = kind_of(item)
        name = rules.KINDS[kind]["name"] if kind else TYPE_NAMES.get(getattr(item, "item_type", None))
        return t(KIND_TEXT, rarity=getattr(item, "rarity", None) or "common", kind=t(name) if name else "")

    def price_rows(item, side):
        """値段の内訳の行。"""
        found = prices.breakdown(item, prices.BUY if side == rules.BUY else prices.SELL)
        if found is None:
            return []
        rows = [{"label": t(HAGGLED_ROW if found["haggled"] else BASE_ROW), "detail": "", "value": money(found["base"]),
                 "tone": rules.EVEN}]
        for step in found["steps"]:
            up = step["after"] > step["before"]
            percent = int(round((step["after"] / float(step["before"]) - 1) * 100)) if step["before"] else 0
            rows.append({"label": step["label"], "detail": step["detail"], "value": "{:+d}%".format(percent),
                         "tone": rules.GAIN if up == (side == rules.SELL) else rules.LOSS})
        return rows

    def detail_model(app, side, item, worn_now):
        price = price_of(item, side)
        out = {"name": getattr(item, "name", "") or "", "rarity": getattr(item, "rarity", None),
               "kind": kind_text(item), "description": getattr(item, "description", "") or "",
               "rows": price_rows(item, side), "actions": [], "note": "",
               "total_label": t(BUY_PRICE if side == rules.BUY else SELL_PRICE),
               "total": money(price) if price is not None else ""}
        if side == rules.SELL:
            out["note"] = refusal(app, item, worn_now)
            return out
        question = view["question"]
        if question is not None and question["item"] is item:
            out["ask"] = {"text": question["text"], "yes": t(ANSWER_YES), "no": t(ANSWER_NO)}
        elif not view["waiting"]:
            out["actions"] = [row["label"] for row in actions_of(app, item)]
        return out

    def actions_of(app, item):
        found = board(app)
        widget = found["widgets"].get(id(item)) if found is not None else None
        return shop_info.ask_all(shop_info.ACTIONS, app, widget) if widget is not None else []

    def seek_model(app, record, day):
        stars = rules.stars_of(record.get("points"))
        rows = rules.live_seeks(record, day) if SEEK_ENABLED else []
        worn_now = worn(app)
        held = {kind_of(item) for _key, item in _items_of(items.inventory_of(getattr(app, "player", None)))
                if not refusal(app, item, worn_now)}
        done, need = rules.star_progress(record.get("points"))
        return {"rows": [{"name": t(SEEK_MANY, name=t(rules.KINDS[row["kind"]]["name"]), count=row["left"])
                          if row["left"] > 1 else t(rules.KINDS[row["kind"]]["name"]),
                          "reason": row.get("reason") or "", "held": row["kind"] in held,
                          "rate": RATE_TEXT.format(rate=rules.seek_rate(row, stars))} for row in rows],
                "until": t(UNTIL_TEXT, days=record["seek"]["until"] - day) if rows else "",
                "stars": "★" * stars + "☆" * (len(rules.STAR_AT) - stars), "ratio": done / float(need),
                "next": t(STAR_GAINS[stars]) if stars < len(STAR_GAINS) else ""}

    def picture_paths(app):
        """店の背景と、今の表情の店主の絵。ふだんの顔は会話の立ち絵と同じもの（表情差分と同じ工程の絵）。"""
        shop, world = view["shop"], loader_state.world_key(app)
        back = os.path.join(saves.worlds_dir(), world, "backgrounds", str(getattr(shop["facility"], "name", "")),
                            "image.png")
        folder = expressions.character_dir(world, getattr(shop["keeper"], "name", None))
        face = None
        for mood in MOODS.get(view["mood"], ()) if folder else ():
            face = face or expressions.image(folder, mood)
        return back, face or expressions.portrait_path(shop["keeper"])

    def chance_rows(app, record, day, weight):
        player, keeper = getattr(app, "player", None), view["shop"]["keeper"]
        scores = None
        try:
            scores = abilities.scores(app, player)
        except Exception:
            ctx.log_exc("trade: cannot read the ability scores through the loader")
        charisma = frames.to_number((scores or {}).get("charisma"))
        if charisma is None:
            charisma = ui.ability_score(player, "charisma")
        stance = shop_info.ask(shop_info.STANCE, app) or {}
        return rules.modifiers(charisma, npcs.affinity_value(keeper), stance.get("tone"),
                               rules.PATIENCE - rules.patience_left(record, day), rules.stars_of(record.get("points")),
                               weight)

    def odds_at(deal, rows, ratio):
        """つまみの位置の `(持ちかける差し引き, 見込み)`。"""
        asked = rules.asked_net(deal["list"], deal["volume"], ratio, HAGGLE_MAX, deal["standing"])
        return asked, rules.chance(rules.percent_of(deal["list"], deal["volume"], asked), rows)

    def ratio_of(deal, net):
        return rules.clamp(rules.percent_of(deal["list"], deal["volume"], net) / float(HAGGLE_MAX or 1), 0.0, 1.0)

    def haggle_model(app, record, day, deal, blocked):
        rows = chance_rows(app, record, day, deal["weight"])
        patience = rules.patience_left(record, day)
        marks = [{"ratio": ratio_of(deal, deal["standing"]), "text": t(MARK_NOW), "tone": "gold"}]
        if deal["last"] is not None and deal["last"] != deal["standing"]:
            marks.append({"ratio": ratio_of(deal, deal["last"]), "text": t(MARK_LAST), "tone": "dim"})
        limit = odds_at(deal, rows, 1.0)[0]
        return {"patience": patience, "patience_max": rules.PATIENCE, "ratio": view["ratio"], "words": view["words"],
                "parts": [(t(CHANCE_LABELS[key]), "{:+d}".format(amount),
                           rules.GAIN if amount > 0 else rules.LOSS) for key, amount in rows if amount],
                "can_ask": patience > 0 and not view["waiting"] and limit < deal["standing"],
                "can_take": not blocked and not view["waiting"], "busy": view["waiting"],
                "waiting": t(WAIT_LABEL) if view["waiting"] else "", "back": t(BACK_LABEL),
                "take": take_text(deal["standing"]), "marks": marks,
                "tones": [odds_at(deal, rows, (index + 0.5) / BAR_PIECES)[1] / 100.0 for index in range(BAR_PIECES)]}

    def build_model(app):
        shop, day = view["shop"], ui.game_day(app)
        record = record_of(app, shop["key"])
        found = board(app)
        if found is not None:
            view["grids"] = read_grids(app, found)
        worn_now = worn(app)
        busy = view["waiting"] or view["haggling"]
        specials = tariff_now(app)["specials"]
        seeks = tariff["seeks"]
        sides, details = {}, {}
        for side in (rules.BUY, rules.SELL):
            pairs = tray_items(side)
            on_tray = {key for key, _item in pairs}
            rows = []

            def info(key, item, x, y, w, h, tray):
                price = price_of(item, side)
                open_now = price is not None if side == rules.BUY else not refusal(app, item, worn_now)
                able = open_now and not busy and (key in on_tray or fits(side, pairs, item) is not None)
                special = side == rules.BUY and str(getattr(item, "id", None)) in specials
                wanted = side == rules.SELL and open_now and kind_of(item) in seeks and id(item) not in tariff["plain"]
                return {"key": key, "side": side, "image": getattr(item, "image_src", None),
                        "rarity": getattr(item, "rarity", None), "w": w, "h": h, "x": x, "y": y,
                        "price": str(price) if price is not None and open_now else "",
                        "tone": rules.GAIN if special or wanted else rules.EVEN, "special": special, "wanted": wanted,
                        "selected": view["selected"].get(side) == key, "dim": not tray and (key in on_tray or not open_now),
                        "accepts": (side,) if able else ()}
            for key, item, x, y, w, h in view["grids"][side]["rows"]:
                rows.append(info(key, item, x, y, w, h, False))
                if view["selected"].get(side) == key:
                    details[side] = detail_model(app, side, item, worn_now)
            tray = [info(key, item, spot[0], spot[1], size_of(item)[0], size_of(item)[1], True)
                    for (key, item), spot in zip(pairs, tray_spots(side, pairs))]
            total = sum(price_of(item, side) or 0 for _key, item in pairs)
            sides[side] = ({"cols": view["grids"][side]["cols"], "game_cols": view["grids"][side]["game_cols"],
                            "rows": view["grids"][side]["size"], "items": rows},
                           {"cells": rules.TRAY, "items": tray, "total": t(TOTAL_TEXT, amount=money(total)) if tray else ""})
        deal = deal_now(app)
        gold = ui.gold_of(app) or 0
        blocked = trouble(app, deal) if deal["sign"] else ""
        patience = rules.patience_left(record, day)
        stance = shop_info.ask(shop_info.STANCE, app) or {}
        back, face = picture_paths(app)
        affinity = npcs.affinity_value(shop["keeper"])
        restock = shop_info.ask(shop_info.RESTOCK, app)
        model = {"subtitle": getattr(shop["facility"], "name", "") or "", "gold": money(gold),
                 "restock": "" if restock is None else t(RESTOCK_TEXT, days=restock) if restock > 0 else t(RESTOCK_SOON),
                 "shop": sides[rules.BUY][0], "mine": sides[rules.SELL][0], "buy": sides[rules.BUY][1],
                 "sell": sides[rules.SELL][1], "shop_detail": details.get(rules.BUY),
                 "mine_detail": details.get(rules.SELL), "seek": seek_model(app, record, day),
                 "keeper": {"background": back, "portrait": face, "name": getattr(shop["keeper"], "name", "") or "",
                            "affinity": t(AFFINITY_TEXT, value=int(affinity)) if affinity is not None else "",
                            "mood": stance.get("label") or "",
                            "mood_tone": {1: rules.GAIN, -1: rules.LOSS}.get(stance.get("tone"), "dim"),
                            "line": view["line"] or stance.get("line") or ""},
                 "net": {"head": net_head(deal["standing"]), "text": money(abs(deal["standing"])),
                         "tone": net_tone(deal["standing"]),
                         "after": money(gold - deal["standing"]), "note": blocked},
                 "haggle_button": {"text": t(HAGGLE_LABEL), "sub": "" if patience > 0 else t(HAGGLE_DONE),
                                   "enabled": bool(deal["volume"]) and patience > 0 and HAGGLE_MAX > 0},
                 "deal_button": {"text": deal_text(deal["standing"]), "enabled": bool(deal["sign"]) and not blocked},
                 "haggle": None}
        if view["haggling"] and deal["volume"]:
            model["haggle"] = haggle_model(app, record, day, deal, blocked)
        return model

    def refresh_window():
        app = ui.find_app()
        if view["win"] is None or view["shop"] is None or app is None or shown.current() is None:
            return
        view["win"].render(build_model(app))

    # ------------------------------------------------------------ 押したとき
    def item_of(key, side):
        return (items.inventory_of(holder(side)) or {}).get(key) if view["shop"] is not None else None

    def select(key, side):
        """品を押した。同じ品をもう一度押すと選択を解く。"""
        view["selected"][side] = None if view["selected"].get(side) == key else key
        view["question"] = None
        refresh_window()

    def put(key, side, spot=None):
        """品を台へ載せる（台の中なら位置を替える）。置けなければ何もしない。"""
        item = item_of(key, side)
        if item is None or view["waiting"] or view["haggling"]:
            return
        others = [(k, i) for k, i in tray_items(side) if k != key]
        found = fits(side, others, item, spot)
        if found is None:
            return
        view["spots"][(side, key)] = found
        if key not in view["trays"][side]:
            view["trays"][side].append(key)
            view["selected"][side] = key
            changed()
        refresh_window()

    def take(key, side):
        if key in view["trays"][side] and not view["waiting"] and not view["haggling"]:
            view["trays"][side].remove(key)
            view["spots"].pop((side, key), None)
            changed()
            refresh_window()

    def drop(key, side, zone, cell):
        if zone is None:
            take(key, side)
        else:
            put(key, side, cell)

    def quick(key, side):
        if key in view["trays"][side]:
            take(key, side)
        else:
            put(key, side)

    def hover(key, side):
        """マウスを乗せた品の、ゲームの詳細の箱。作れなければ None。"""
        item = item_of(key, side)
        cls = getattr(sys.modules.get(DETAIL_BOX[0]), DETAIL_BOX[1], None)
        if item is None or cls is None:
            return None
        box = cls()
        box.update_content(_BoxItem(item))
        return box

    def action(index):
        """店の品にする、買う以外のこと。確かめの文があれば先に出す。"""
        app = ui.find_app()
        key = view["selected"].get(rules.BUY)
        item = item_of(key, rules.BUY)
        rows = actions_of(app, item) if item is not None else []
        if index >= len(rows):
            return
        if rows[index].get("confirm"):
            view["question"] = {"item": item, "text": rows[index]["confirm"], "key": rows[index]["key"]}
            refresh_window()
        else:
            run_action(rows[index])

    def confirm(yes):
        question, view["question"] = view["question"], None
        if yes and question is not None:
            rows = [row for row in actions_of(ui.find_app(), question["item"]) if row["key"] == question["key"]]
            if rows:
                run_action(rows[0])
                return
        refresh_window()

    def run_action(row):
        write("action: {}".format(row["key"]))
        result = row["run"]()
        if result is True:
            view["leave_game"] = True               # ゲームの画面は知らせた側が閉じる
            shown.close()
            return
        changed()
        # ゲームの本文は裏に隠れているので、結果の文は店主の台詞の所に出す
        if isinstance(result, str) and result:
            view["line"] = result
        refresh_window()

    # ------------------------------------------------------------ 値切り
    def haggle():
        deal = deal_now(ui.find_app())
        view["haggling"] = True
        start = ratio_of(deal, deal["standing"])
        view["ratio"] = start + (1 - start) * FIRST_RATIO
        refresh_window()

    def back():
        view["haggling"] = False
        refresh_window()

    def slide(ratio):
        app = ui.find_app()
        view["ratio"] = ratio
        deal = deal_now(app)
        rows = chance_rows(app, record_of(app, view["shop"]["key"]), ui.game_day(app), deal["weight"])
        asked, odds = odds_at(deal, rows, ratio)
        return {"odds": "{}%".format(odds), "chance": odds / 100.0, "amount": net_text(asked),
                "ask": t(ASK_LABEL, amount=money(abs(asked)))}

    def set_words(text):
        view["words"] = text if isinstance(text, str) else ""

    def ask(ratio):
        """額を持ちかける。LLM に言い分の重みと台詞を聞き、成否はこちらで決める。"""
        app = ui.find_app()
        deal = deal_now(app)
        day, shop = ui.game_day(app), view["shop"]
        record = record_of(app, shop["key"])
        asked = odds_at(deal, [], ratio)[0]
        if view["waiting"] or asked >= deal["standing"] or rules.patience_left(record, day) <= 0:
            return
        words, serial = view["words"].strip(), view["serial"]
        entries = entries_of()
        player = getattr(app, "player", None)
        # 言い返す額は頼む前に決めて LLM に渡す（台詞の額と取り決める額を揃える）
        share = rng.random()
        prompt = talk.haggle_prompt(
            keeper_info(app, shop), ui.player_name(app, fallback="プレイヤー"), getattr(player, "profile", None),
            [(side, getattr(item, "name", ""), getattr(item, "description", "")) for side, _k, item, _p in entries],
            talk.ask_text(deal["standing"], asked, {row[0] for row in entries}, money,
                          counter=rules.counter_net(deal["standing"], asked, share)), words)
        view["waiting"] = True
        refresh_window()

        def run():
            answer = None
            try:
                structure = llm.create_structure(ctx, "ModTradeHaggle", dict(talk.HAGGLE_FIELDS), label="trade")
                if structure is not None:
                    answer = talk.read_haggle(llm.ask(
                        ctx, HAGGLE_MANAGER, llm.add_language_rule([{"role": "user", "content": prompt}]),
                        timeout=LLM_TIMEOUT, structure=structure, label="trade", write=write), words)
            except Exception:
                ctx.log_exc("trade: the haggle request failed")
            later(lambda: done(answer))

        def done(answer):
            if view["serial"] != serial:
                return                              # 待つ間に画面を閉じた。根気は減らさない
            view["waiting"] = False
            app_now = ui.find_app()
            if deal_now(app_now) is not deal:
                refresh_window()                    # 待つ間に品か額が変わった
                return
            # 黙って持ちかけた回は、前の言い分の印象が残る（画面に出ている見込みのまま）
            weight = answer["weight"] if words and answer else deal["weight"]
            rows = chance_rows(app_now, record, day, weight)
            odds = rules.chance(rules.percent_of(deal["list"], deal["volume"], asked), rows)
            roll = rng.uniform(0, 100)
            result, standing, left = rules.settle(roll, odds, deal["standing"], asked,
                                                  rules.patience_left(record, day), share)
            write("haggle: {} net {} -> {} asked {} weight {} odds {}% roll {:.0f} patience {} parts {}".format(
                result, deal["standing"], standing, asked, weight, odds, roll, left, rows))
            change_record(app_now, shop["key"], lambda row: rules.spend_patience(row, day, left))
            deal.update({"standing": standing, "last": asked, "weight": weight})
            view.update({"line": (answer or {}).get(result) or t(PLAIN_LINES[result]), "mood": result, "words": ""})
            start = ratio_of(deal, standing)
            view["ratio"] = max(start, min(view["ratio"], 1.0)) if result != "accept" \
                else start + (1 - start) * FIRST_RATIO
            refresh_window()
        threading.Thread(target=run, name="trade_overhaul_haggle", daemon=True).start()

    # ------------------------------------------------------------ 取引
    def room(grid, width, height):
        """グリッドに置ける空きがあるか。"""
        return any(grid.is_valid_placement(x, y, width, height)
                   for y in range(int(grid.rows) - height + 1) for x in range(int(grid.cols) - width + 1))

    def put_back(grid, item, widget):
        """渡せなかった品を元のグリッドへ戻す。元のマスが先に渡した品で埋まっていれば、空いている所へ置く。"""
        width, height = size_of(item)
        pos = getattr(item, "grid_pos", None)
        try:
            if isinstance(pos, (list, tuple)) and len(pos) >= 2 \
                    and grid.is_valid_placement(int(pos[0]), int(pos[1]), width, height):
                grid.place_existing_item(widget)
            elif room(grid, width, height):
                grid.place_new_item(widget)
            else:
                # 品は持ち主の手元に在る。次に画面を開いたときにゲームが並べ直す
                write("WARN deal: no room to put {!r} back".format(getattr(item, "name", None)))
        except Exception:
            ctx.log_exc("trade: cannot put the item back")

    def move(source, target, side, key, item, widget):
        """代金の動いた品を相手へ移す。移せなければ、持ち物と部品を元の側へ戻して偽を返す。"""
        taker = holder(rules.SELL if side == rules.BUY else rules.BUY)
        mine, theirs = items.inventory_of(holder(side)), items.inventory_of(taker)
        spot, placed = getattr(item, "grid_pos", None), False
        spot = list(spot) if isinstance(spot, (list, tuple)) else spot
        try:
            target.place_new_item(widget)
            placed = True
            widget.change_inventory(target)
            return True
        except Exception:
            ctx.log_exc("trade: cannot move the item")
        if any(held is item for _key, held in _items_of(theirs)):
            # 品は渡っていて、残りの後始末だけが落ちた
            if mine.get(key) is item:
                del mine[key]
            widget.inventory, item.obtainer = target, taker
            return True
        if placed:
            # 取ったマスを空ける（ゲームの `clear_current_slots` は部品の `inventory` のマスを空ける）
            widget.inventory = target
            try:
                widget.clear_current_slots()
            except Exception:
                ctx.log_exc("trade: cannot free the slots")
        widget.inventory = source
        mine.setdefault(key, item)
        item.grid_pos = spot
        return False

    def hand_over(app, found, side, key, item, widget, price):
        """品1つを売り買いする。できなければ、品・額・所持金を元へ戻して偽を返す。

        代金が通ったかは所持金が動いたかで見る。ゲームの `Item.sell` は所持金だけを動かし、
        品の持ち主は続く `change_inventory` で替わる（`Item.buy` は中で持ち主も替える）。
        """
        source, target = found[side], found[rules.SELL if side == rules.BUY else rules.BUY]
        if not room(target, *size_of(item)):
            put_back(source, item, widget)
            return False
        keeper = view["shop"]["keeper"]
        before, keeper_gold = dict(attributes(item)), getattr(keeper, "gold", None)

        def restore():
            found_now = attributes(item)
            found_now.clear()
            found_now.update(before)
            item.obtainer = holder(side)
            put_back(source, item, widget)
            return False
        items.attr_set(attributes(item), prices.BUY if side == rules.BUY else prices.SELL, price)
        gold, raised = ui.gold_of(app) or 0, False
        try:
            item.buy() if side == rules.BUY else item.sell()
        except Exception:
            raised = True
            ctx.log_exc("trade: the game could not {} the item".format(side))
        # 額が 0 の品は所持金が動かないので、例外が出なければ通ったとみなす
        if (ui.gold_of(app) or 0) == gold and (raised or price >= 1):
            return restore()
        if move(source, target, side, key, item, widget):
            return True
        ui.set_gold(app, gold, on_error=write)
        if keeper_gold is not None:
            keeper.gold = keeper_gold
        return restore()

    def deal_pressed():
        """「取引する」。台の品をまとめて売り買いする。売る品を先に渡す（その代金で買えるように）。"""
        app = ui.find_app()
        deal = deal_now(app)
        if view["waiting"] or not deal["sign"] or trouble(app, deal):
            return
        found = board(app)
        entries = entries_of()
        if found is None or any(id(item) not in found["widgets"] for _s, _k, item, _p in entries):
            write("WARN deal: the game's trade screen does not hold the items")
            return
        amounts = rules.split([(side, price) for side, _k, _i, price in entries], deal["standing"])
        day, seeks = ui.game_day(app), dict(tariff_now(app)["seeks"])
        jobs = [(side, key, item, amount, kind_of(item) if id(item) not in tariff["plain"] else None)
                for (side, key, item, _p), amount in zip(entries, amounts)]
        gold = ui.gold_of(app) or 0
        for _side, _key, item, _amount, _kind in jobs:
            try:
                found["widgets"][id(item)].clear_current_slots()
            except Exception:
                # 置かれていない品の部品はマスを持たない。空けるマスが無いだけなので、取引は続ける
                ctx.log_exc("trade: cannot free the slots of {!r}".format(getattr(item, "name", "")))
        # 大きい品から置く（`rules.receive` と同じ順）
        jobs.sort(key=lambda job: (job[0] == rules.BUY, -size_of(job[2])[0] * size_of(job[2])[1], -size_of(job[2])[1]))
        failed, kinds, paid = [], [], 0
        for side, key, item, amount, kind in jobs:
            name = getattr(item, "name", "") or ""
            if not hand_over(app, found, side, key, item, found["widgets"][id(item)], amount):
                failed.append(name)
                write("WARN deal: {} {!r} for {} did not go through".format(side, name, amount))
                continue
            paid += amount if side == rules.BUY else -amount
            if side == rules.SELL and kind in seeks:
                kinds.append(kind)
            write("deal: {} {!r} for {}".format(side, name, amount))
        after = ui.gold_of(app) or 0
        write("deal: gold {} -> {} (net {}, list {})".format(gold, after, paid, deal["list"]))
        if abs(gold - after - paid) > 1:
            write("WARN deal: the gold moved {} instead of {}".format(gold - after, paid))
        if len(failed) < len(jobs):
            delivered = change_record(app, view["shop"]["key"], lambda row: rules.record_deal(row, day, kinds))
            write("deal: delivered {} of {}".format(delivered, kinds))
            view["mood"] = "accept"
        missed = t(DEAL_FAILED, items=t(LIST_SEP).join(failed)) if failed else ""
        if missed:
            screen.say(app, missed)
        view.update({"trays": {rules.BUY: [], rules.SELL: []}, "spots": {}, "selected": {}, "line": missed})
        changed()
        prices.refresh("trade deal")
        ui.refresh_status(app)
        save_soon(app, "trade")
        refresh_window()

    # ------------------------------------------------------------ 画面の開け閉め
    HANDLERS = {"select": select, "drop": drop, "quick": quick, "hover": hover, "haggle": haggle, "back": back,
                "ask": ask, "slide": slide, "words": set_words, "deal": deal_pressed, "action": action,
                "confirm": confirm}

    def opener(app, on_dismiss):
        def closed():
            on_dismiss()
            leave = view.pop("leave_game", False)
            view.update({"serial": view["serial"] + 1, "win": None, "shop": None})
            tariff["plain"] = frozenset()
            write("closed")
            if not leave:
                screen.guarded(lambda: close_game(app))
        win = window.DeskWindow(app, build_model(app), {
            name: (lambda *args, _fn=fn: screen.guarded(lambda: _fn(*args))) if name not in ("slide", "hover") else fn
            for name, fn in HANDLERS.items()}, title=t(TITLE), on_dismiss=closed, write=write)
        view["win"] = win
        return win.view

    def open_desk(app, shop):
        """商談台を重ねる。ゲームの画面に品がまだ並んでいなければ、何もせずに False。"""
        found = board(app)
        if found is None:
            return False
        fresh_view()
        view.pop("leave_game", None)
        view.update({"serial": view["serial"] + 1, "shop": shop, "win": None})
        tariff["plain"] = frozenset()
        begin_special(app, shop)
        begin_seek(app, shop)
        prices.refresh("trade open")
        view["grids"] = read_grids(app, found)
        opened = shown.open(app, opener)
        write("open: {} -> {}".format(shop["key"], opened is not None))
        if opened is None:
            view.update({"shop": None, "win": None})
        return True

    def desk_shop(call):
        """開く画面が商談台を重ねる売買なら、その店。違えば None。"""
        if not ENABLED or call.situation != SITUATION or call.app is None:
            return None
        shop = shop_of(call.app)
        return shop if shop is not None and call.left is shop["keeper"] else None

    def opening(call):
        """ゲームの売買の画面が開く前。重ねるのは `appeared` で、ここでは重ね損ねたときの見直しを始める。"""
        app, shop = call.app, desk_shop(call)
        if shop is None:
            return
        serial = view["serial"] = view["serial"] + 1
        wait = {"until": time.monotonic() + OPEN_WAIT, "seen": False}

        def look():
            if view["serial"] != serial:            # もう重ねた（`open_desk` が進める）か、開き直した
                return
            if twin_windows.is_open(app):
                now = shop_of(app)
                if now is None or now["key"] != shop["key"] or open_desk(app, now):
                    return
                if not wait["seen"]:
                    wait.update({"seen": True, "until": time.monotonic() + GRID_WAIT})
            if time.monotonic() < wait["until"]:
                screen.schedule(look)
            elif wait["seen"]:
                write("WARN open: the game's grids were not found; leaving the game's screen")
        screen.schedule(look)

    def appeared(call):
        """ゲームの売買の画面が描かれる直前。その場で重ね、ゲームの画面だけの絵を見せない。"""
        shop = desk_shop(call)
        if shop is not None and not open_desk(call.app, shop):
            write("open: the game's grids are not laid out yet; trying again on the next frame")

    def game_closed(_call):
        """ゲームの画面が先に閉じた。商談台も閉じる。"""
        if shown.current() is not None:
            later(lambda: shown.current() is not None and not twin_windows.is_open(ui.find_app()) and shown.close())

    twin_windows.on(OWNER, ctx, (twin_windows.OPEN,), before=opening, write=write)
    twin_windows.on(OWNER, ctx, (twin_windows.SHOWN,), after=appeared, write=write)
    twin_windows.on(OWNER, ctx, (twin_windows.CLOSE, twin_windows.HIDDEN), after=game_closed, write=write)

    def arrived(_call):
        """店に着いたら、手が空いてから探し物を頼む（売買を押すまでに済ませる）。"""
        app = ui.find_app()
        if app is None or not ENABLED or not SEEK_ENABLED or shop_of(app) is None:
            return

        def ask_now():
            shop = shop_of(app)
            if shop is not None:
                begin_seek(app, shop)
        screen.when_idle(app, ask_now, proceed_on_timeout=True, tag="trade seek")

    arrivals.on(OWNER, ctx, (arrivals.FACILITY,), after=arrived, write=write)

    @ctx.wrap("scripts.hud.new_hud:InventoryItem.on_mouse_pos", required=False, safe=True)
    def on_mouse_pos(orig, self, *args, **kwargs):
        if view["win"] is not None:
            return None
        return orig(self, *args, **kwargs)

    ctx.log("trade overhaul: enabled={} haggle max {}% seek={} special {}%".format(
        ENABLED, HAGGLE_MAX, SEEK_ENABLED, SPECIAL_PCT))
