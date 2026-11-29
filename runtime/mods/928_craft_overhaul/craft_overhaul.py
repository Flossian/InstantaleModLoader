# -*- coding: utf-8 -*-
"""クラフトの画面を、作る前に案と出来の見込みが見える「作業台」にする（開発中）。

    [クラフトのアイコン]  素のクラフトの画面の代わりに「作業台」の画面
                          （左: 所持品のグリッド・品の詳細・合計 / 中: 土台・素材・道具の置き場と見込み / 右: 案）
    所持品の品を置き場へドラッグして置く。品を押すと左の下に詳細、マウスを乗せるとゲームの詳細の箱
    「案を出す」→ LLM 1回で案を2〜3つ（堅実・標準・大胆）
    「これを作る」→ 品ができて、右の欄にできた品が出る

素のクラフトの実測と、この MOD の数の決まりは GAME.md §2.14.2・`rules.py`。画面は `window.py`。

##### ゲームのどこに触るか

- クラフトのアイコン（`InstantaleApp.toggle_craft_inventory_window`）を包み、素の画面の代わりに作業台を開く。
  素の画面が開いているとき・ほかの画面が開いているとき・クラフトの最中は、素の処理へ渡す
- ゲームのクラフトのクラスの `execute` は呼ばない。価値はゲームの `calculate_modification` と値段・レベルの関数から作り、
  品はゲームの `generate_item_from_item_data` で作る（ほかの MOD の品への手入れもそこで働く）
- 素材にした品は持ち物の辞書から外す。道具は外さない
- 案の絵は、ゲームが品の絵を選ぶ関数（`get_similar_embedding_id`）を同じ外見文で先に呼んで出す
- マウスを乗せた品の詳細は、ゲームの所持品の画面と同じ箱（`ItemDetailBox`）を作って出す
"""

import random
import sys
import threading
import typing

from instantale_modloader import equipment, frames, ids, items, llm, panels, state as loader_state, ui

from . import rules, window

# ---- 設定（既定値は mod.json の "settings" と一致させること。`tools/check_mods.py` が AST で突き合わせる）
ENABLED = True                 # クラフトのアイコンで作業台を開く。切ると素のクラフトの画面
TOOL_MAX = 30                  # 道具が見込みの下限を押し上げる割合の上限（幅に対する %）
BOLD_RARITY = 1                # 大胆の案で、置いた品の最高のレア度から上がる段
TWO_CARDS_BELOW = 12           # 器用と知力の平均がこの数より低いと、案は2つ

# ---- 文（ゲーム画面の文は常体）
TITLE = "作業台"
SUBTITLE = "攻撃力 {attack}・器用 {dex}・知力 {int}"
TEXT_HINT = "作りたいもの"
ASK_LABEL = "案を出す"
ASK_WAIT = "案を考えている…"
MAKE_WAIT = "作っている…"
RANGE_TEXT = "{lo}〜{hi}"
PRICE_PART = "値段 {price}"
CARDS_FAILED = "案が出なかった"
MAKE_LABEL = "これを作る"
AGAIN_LABEL = "続けて作る"
REASON_NO_RANGE = "強さを見積もれない"
MADE = "{name}を作った。"
MADE_WITH = "{name}を作った。{left}が残った。"
FAILED = "品を作れなかった。"
NOW_BASE = "土台"
NOW_STAT = "今"

IDEA_PROMPT = (
    "あなたはRPGのアイテムクラフトの案を出す係です。"
    "プレイヤーキャラは作業台に品を置きました。置かれた品を使って作れそうな品の案を、方向ごとに1つずつ書いてください。\n"
    "土台は作り替える元の品、素材は作るとなくなる品、道具は作業に使うだけでなくならない品です。"
    "土台が無いときは、素材どうしを合わせて新しい品を作ります。\n"
    "プレイヤーの入力文があればリクエストとして汲みますが、荒唐無稽なもの（ただの剣をわけもなく伝説の武器にするような）は"
    "採らず、置かれた品から現実に作れる物にしてください。\n"
    "この世界にある物・技術だけで書き、置かれた品の説明に無い出来事や由来を足さないでください。\n\n"
    "【案の方向】\n{slants}\n\n"
    "【案の項目】\n"
    "- slant: 案の方向の名前をそのまま（{slant_names}）。\n"
    "- item_name: 日本語の品の名前。12字以内。置かれた品と同じ名前にしない。\n"
    "- description: 品の説明を日本語で1〜2文。\n"
    "- item_appearance: 英語で短い一文、画像生成プロンプトとして。(例: 'A rusted longsword with a chipped blade and worn leather grip.')\n"
    "- item_type と sub_type: 品の種類。次の組から選ぶ。機能で区別する。\n{types}\n"
    "- method: どう作るかを日本語で1文、20字以内。\n"
    "- byproduct_name: 作った後に残る物（削り屑・取り換えた部品など）の日本語の名前。残らなければ空の文字列。\n"
    "- byproduct_description: 残る物の説明を日本語で1文。残らなければ空の文字列。\n"
    "- byproduct_appearance: 残る物の外見を英語で短い一文。残らなければ空の文字列。\n"
    "- byproduct_sub_type: 残る物の種類。{material_types} から選ぶ。残らなければ空の文字列。\n")
IDEA_REQUEST = "【置かれた品】\n{items}\n\n【プレイヤーの入力文】\n{text}"
ROLE_NAMES = {"base": "土台", "material": "素材", "tool": "道具"}
NO_TEXT = "特になし"
LLM_TIMEOUT = 90

# ---- コード側の決まり
OWNER = "928_craft_overhaul"
LOG_BASENAME = "craft_overhaul.log"
STORE_ATTR = "_instantale_craft_overhaul"
IDEA_MANAGER = "mod_craft_overhaul_ideas"
GRID_COLS, GRID_ROWS = 4, 6
SAMPLES = 24
IDEA_CACHE = 20
IMAGE_MODULES = ("Embedding.get_similar_id", "__main__")
IMAGE_FN = "get_similar_embedding_id"
DETAIL_BOX = ("scripts.hud.new_hud", "ItemDetailBox")
ABILITY_KEYS = {"dex": ("dexterity", "dex", "器用"), "int": ("intelligence", "int", "知力")}
#: できた品の行に出さない属性。
HIDDEN_ATTRIBUTES = ("item_detail", "売価", "買価")


class _BoxItem(object):
    """ゲームの詳細の箱に渡す、所持品の品のウィジェットの代わり。箱は `item_instance` と品の属性を読む。"""

    def __init__(self, item):
        self.item_instance = item

    def __getattr__(self, name):
        return getattr(self.item_instance, name)


def _items_of(inv, tries=5):
    """持ち物の辞書の `(鍵, 品)` の並び。作っている間は別スレッドが品を足すので、回している最中に辞書が
    変わったら取り直す（`RuntimeError: dictionary changed size during iteration`）。取れなければ空。"""
    for _ in range(tries):
        try:
            return list(inv.items())
        except RuntimeError:
            continue
    return []


def _store():
    """世代をまたぐ入れ物。プロセスに1つ。"""
    return loader_state.process_store(STORE_ATTR, {
        "rng": random.Random(), "window": None, "bench_window": None, "ideas": {}})


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    store = _store()
    screen = ui.Screen(ctx, write, tag="craft", mark="mod_craft_overhaul")
    save_soon = ui.saver(ctx, write, "craft")
    shown = panels.Toggle(store, key="window", log_exc=lambda text: ctx.log_exc("craft: " + text))
    #: 画面を開いている間の状態。
    view = {"base": None, "materials": [], "tool": None, "text": "", "cards": None, "asking": False,
            "making": False, "failed": False, "result": None, "samples": {}, "spec": {}, "manager": None,
            "chosen": None, "selected": None, "box_failed": False}

    def config():
        return rules.Config(tool_max=TOOL_MAX, bold_rarity=BOLD_RARITY, two_cards_below=TWO_CARDS_BELOW)

    def later(fn):
        try:
            from kivy.clock import Clock
            Clock.schedule_once(lambda _dt: screen.guarded(fn), 0)
        except Exception:
            fn()

    # ------------------------------------------------------------ ゲームを読む
    def player_of(app):
        return getattr(app, "player", None) if app is not None else None

    def game_fn(name):
        return getattr(sys.modules.get("scripts.functions"), name, None)

    def call_game(name, value, default=None):
        fn = game_fn(name)
        if not callable(fn):
            return default
        try:
            return fn(value)
        except Exception:
            ctx.log_exc("craft: {}({}) failed".format(name, value))
            return default

    def ability(app, which):
        scores = getattr(player_of(app), "ability_scores", None)
        if isinstance(scores, dict):
            for key in ABILITY_KEYS[which]:
                if key in scores:
                    return rules.number(scores[key], 10)
        return 10

    def inventory(app):
        return items.inventory_of(player_of(app)) or {}

    def worn_ids(app):
        """身に着けている品（ゲームの装備の辞書と、装備欄の MOD の品）。作業台には置かせない。"""
        found = set()
        equipments = getattr(player_of(app), "equipments", None)
        if isinstance(equipments, dict):
            for value in equipments.values():
                found.add(id(value))
        return found

    def slot_ids(app):
        """装備欄（`333_`）に入っている品。持ち物の辞書に残っていても、位置は装備欄の座標なので並べない。"""
        try:
            worn = equipment.gear(app, player_of(app))
        except Exception:
            worn = None
        return {id(item) for _part, item in worn or ()}

    def info_of(item):
        data = items.to_dict(item)
        return data if isinstance(data, dict) else None

    def price_of(info):
        """品1つの値段（素のクラフトが合計に使う数）。装備は装備の表、ほかは品の表を価値で引く。"""
        value = int(rules.number(info.get("value"), 1))
        name = "get_equipment_price" if rules.is_equipment(info.get("item_type")) else "get_other_item_price"
        return rules.number(call_game(name, value), None)

    def level_of_price(item_type, price):
        name = "get_equipment_level_from_price" if rules.is_equipment(item_type) \
            else "get_other_item_level_from_price"
        return rules.number(call_game(name, price), None)

    def manager_of(app):
        """ゲームのクラフトのマネージャ（倍率の関数を持つ）。開いている間は使い回す。"""
        if view["manager"] is None:
            cls = getattr(sys.modules.get("__main__"), "ItemCraftManager", None)
            if cls is None:
                return None
            try:
                view["manager"] = cls(app)
            except Exception:
                ctx.log_exc("craft: cannot make the ItemCraftManager")
                return None
        return view["manager"]

    def value_samples(app, item_type, total):
        """素の式で出る成果物の価値の見本（同じ素材でも1割ほど散る）。開いている間は使い回す。"""
        key = (bool(rules.is_equipment(item_type)), item_type == rules.MATERIAL, round(float(total), 2))
        if key in view["samples"]:
            return view["samples"][key]
        manager = manager_of(app)
        found = []
        if manager is not None and total > 0:
            for _ in range(SAMPLES):
                try:
                    mult = manager.calculate_modification(item_type, total)
                except Exception:
                    ctx.log_exc("craft: calculate_modification({}, {}) failed".format(item_type, total))
                    break
                if not frames.is_number(mult):
                    break
                level = level_of_price(item_type, total * mult)
                if level is None:
                    break
                found.append(int(level))
        view["samples"][key] = found
        return found

    def spec_samples(value):
        value = int(value)
        if value not in view["spec"]:
            found = []
            for _ in range(SAMPLES):
                spec = call_game("get_weapon_spec", value)
                if not frames.is_number(spec):
                    break
                found.append(spec)
            view["spec"][value] = found
        return view["spec"][value]

    # ------------------------------------------------------------ 置いた品
    def placed(app):
        """置いた品を持ち物と突き合わせる。無くなった品は外す。`{base, materials, tool}`（鍵と辞書の組）。"""
        inv = inventory(app)
        barred = worn_ids(app) | slot_ids(app)

        def get(key):
            item = inv.get(key) if key is not None else None
            if item is None or id(item) in barred:
                return None
            return info_of(item)
        base = get(view["base"])
        if view["base"] is not None and base is None:
            view["base"] = None
        kept = []
        for key in view["materials"]:
            info = get(key)
            if info is not None:
                kept.append((key, info))
        view["materials"] = [key for key, _info in kept]
        tool = get(view["tool"])
        if view["tool"] is not None and tool is None:
            view["tool"] = None
        return {"base": (view["base"], base) if base else None, "materials": kept,
                "tool": (view["tool"], tool) if tool else None}

    def totals(put):
        """素材の合計と、それに使った品の値段。土台も素材も合計に入る。道具は入らない。"""
        prices = []
        for entry in ([put["base"]] if put["base"] else []) + list(put["materials"]):
            price = price_of(entry[1])
            if price is not None:
                prices.append(price)
        return rules.total_price(prices)

    def size_of(info):
        return int(info.get("width_slots") or 1), int(info.get("height_slots") or 1)

    def role_of(key):
        if key is None:
            return None
        if key == view["base"]:
            return "base"
        if key == view["tool"]:
            return "tool"
        return "material" if key in view["materials"] else None

    def accepts_of(put, key, info):
        """品を置ける置き場の名前の並び。土台はどの品でも1つ、素材は4つまでで置き場に収まる限り、道具は道具だけ。"""
        found = []
        if rules.fits("base", [size_of(info)]):
            found.append("base")
        others = [size_of(i) for k, i in put["materials"] if k != key]
        if rules.fits("material", others + [size_of(info)]):
            found.append("material")
        if info.get("item_type") == rules.UTILITY and rules.fits("tool", [size_of(info)]):
            found.append("tool")
        return found

    def combo(put):
        def sign(entry):
            return rules.item_sign(entry[0], entry[1]) if entry else None
        return rules.combo_key(sign(put["base"]), [sign(entry) for entry in put["materials"]], sign(put["tool"]),
                               view["text"])

    def ranges_for(app, put, total, item_type, slant, rarity):
        """案1つの見込み `{v_lo, v_hi, lo, hi, label, now, now_label}`。出せなければ None。"""
        samples = value_samples(app, item_type, total)
        if not samples:
            return None
        tool = put["tool"][1] if put["tool"] else None
        base_level = level_of_price(item_type, total) or 1
        lift = rules.tool_lift((tool or {}).get("value"), base_level, config()) if tool else 0
        v_lo, v_hi = rules.slant_range(min(samples), max(samples), slant, lift)
        base = put["base"][1] if put["base"] else None
        out = {"v_lo": v_lo, "v_hi": v_hi, "lift": lift}
        if rules.is_equipment(item_type):
            stat = rules.stat_range(spec_samples(v_lo), spec_samples(v_hi), rarity)
            if stat is not None:
                label = rules.stat_label(item_type)
                now = None
                if base and base.get("item_type") == item_type:
                    now = rules.number((base.get("attributes") or {}).get(label), None)
                out.update({"lo": stat[0], "hi": stat[1], "label": label,
                            "now": int(round(now)) if now is not None else None, "now_label": NOW_STAT})
                return out
        now = int(rules.number(base.get("value"), 0)) if base else None
        out.update({"lo": v_lo, "hi": v_hi, "label": rules.VALUE_LABEL, "now": now or None, "now_label": NOW_BASE})
        return out

    # ------------------------------------------------------------ 画面の中身
    def placed_items(inv, in_slots):
        """所持品のグリッドの並び `[(鍵, 品, 辞書, x, y, 幅, 高さ)]`（y は下から）。

        持ち物の `grid_pos` は、ゲームが所持品の画面を組むまで古いまま残ることがある（重なった品・置けない品は
        ゲームが上の段の左から空きを探して置き直す）。同じ置き方をして、置き直した品は `grid_pos` に書き戻す。
        """
        used = [[False] * GRID_ROWS for _ in range(GRID_COLS)]

        def free(x, y, w, h):
            if x < 0 or y < 0 or x + w > GRID_COLS or y + h > GRID_ROWS:
                return False
            return all(not used[i][j] for i in range(x, x + w) for j in range(y, y + h))

        def take(x, y, w, h):
            for i in range(x, x + w):
                for j in range(y, y + h):
                    used[i][j] = True

        out, later_items = [], []
        for key, item in _items_of(inv):
            if id(item) in in_slots:
                continue
            info = info_of(item)
            if info is None:
                continue
            w, h = int(info.get("width_slots") or 1), int(info.get("height_slots") or 1)
            pos = info.get("grid_pos")
            if isinstance(pos, (list, tuple)) and len(pos) >= 2:
                x, y = int(rules.number(pos[0], -1)), int(rules.number(pos[1], -1))
                if free(x, y, w, h):
                    take(x, y, w, h)
                    out.append((key, item, info, x, y, w, h))
                    continue
            later_items.append((key, item, info, w, h))
        for key, item, info, w, h in later_items:
            spot = next(((x, y) for y in range(GRID_ROWS - h, -1, -1) for x in range(GRID_COLS - w + 1)
                         if free(x, y, w, h)), None)
            if spot is None:
                write("WARN grid: no room for {!r}".format(info.get("name")))
                continue
            take(spot[0], spot[1], w, h)
            try:
                item.grid_pos = [spot[0], spot[1]]
            except Exception:
                ctx.log_exc("craft: cannot write grid_pos")
            out.append((key, item, info, spot[0], spot[1], w, h))
        return out

    def kind_text(rarity, item_type):
        return "{}・{}".format(rules.rarity_of(rarity), rules.TYPE_NAMES.get(item_type, item_type or ""))

    def card_models(app, put, total):
        cards = view["cards"] or {}
        base = put["base"][1] if put["base"] else None
        material_rarities = [info.get("rarity") for _k, info in put["materials"]]
        rows = []
        for slant in rules.SLANTS:
            card = cards.get(slant)
            if card is None:
                continue
            rarity = rules.card_rarity(slant, (base or {}).get("rarity"), material_rarities, config())
            found = ranges_for(app, put, total, card["item_type"], slant, rarity)
            kinds = {base.get("item_type")} if base else {info.get("item_type") for _k, info in put["materials"]}
            changed = card["item_type"] not in kinds
            extra = card.get("byproduct") or {}
            row = {"key": slant, "slant": rules.SLANT_NAMES[slant], "changed": changed, "name": card["name"],
                   "type": rules.TYPE_NAMES.get(card["item_type"], card["item_type"]),
                   "kind": kind_text(rarity, card["item_type"]), "method": card.get("method") or "",
                   "left": extra.get("name") or "", "left_image": extra.get("image"),
                   "button": MAKE_LABEL, "enabled": found is not None and not view["making"],
                   "reason": MAKE_WAIT if view["making"] else REASON_NO_RANGE, "lo": None,
                   "rarity": rarity, "ranges": found, "image": card.get("image"),
                   "description": card.get("description") or "", "range_text": ""}
            row["w"], row["h"] = rules.cells_of(card["item_type"], card["sub_type"])
            if found is not None:
                row.update({"lo": found["lo"], "hi": found["hi"], "now": found["now"],
                            "now_label": found["now_label"], "label": found["label"],
                            "range_text": RANGE_TEXT.format(lo=found["lo"], hi=found["hi"])})
            rows.append(row)
        if rows and view["chosen"] not in [row["key"] for row in rows]:
            view["chosen"] = rows[0]["key"]
        for row in rows:
            row["chosen"] = row["key"] == view["chosen"]
        # 帯の目盛りは、同じ数の名前の案でそろえる
        for label in {row.get("label") for row in rows if row.get("lo") is not None}:
            same = [row for row in rows if row.get("label") == label and row.get("lo") is not None]
            scale = [r["lo"] for r in same] + [r["hi"] for r in same] + [r["now"] for r in same if r.get("now")]
            span = max(1, max(scale) - min(scale))
            for row in same:
                row["scale_lo"], row["scale_hi"] = min(scale) - span * 0.08, max(scale) + span * 0.08
        return rows

    def forecast_model(app, put, total):
        """方向ごとの見込みの帯。土台があれば土台の種類、無ければ装備でない品として、素の式の幅から出す。"""
        if total <= 0:
            return None
        base = put["base"][1] if put["base"] else None
        item_type = (base or {}).get("item_type") or rules.MATERIAL
        material_rarities = [info.get("rarity") for _k, info in put["materials"]]
        rows, found = [], None
        for slant in rules.slants_for(rules.card_count(ability(app, "dex"), ability(app, "int"), config())):
            rarity = rules.card_rarity(slant, (base or {}).get("rarity"), material_rarities, config())
            found = ranges_for(app, put, total, item_type, slant, rarity)
            if found is None:
                return None
            rows.append({"name": rules.SLANT_NAMES[slant], "rarity": rarity, "lo": found["lo"], "hi": found["hi"]})
        scale = [r["lo"] for r in rows] + [r["hi"] for r in rows] + ([found["now"]] if found.get("now") else [])
        span = max(1, max(scale) - min(scale))
        return {"label": found["label"], "now": found["now"], "now_label": found["now_label"], "rows": rows,
                "scale_lo": min(scale) - span * 0.08, "scale_hi": max(scale) + span * 0.08}

    def build_model(app):
        inv = inventory(app)
        in_slots = slot_ids(app)
        worn = worn_ids(app)
        put = placed(app)
        busy = view["asking"] or view["making"]
        total = totals(put)
        entries = ([put["base"]] if put["base"] else []) + list(put["materials"])
        entry_prices = [price_of(info) for _key, info in entries]
        used = rules.shares(entry_prices)
        share_rows = [{"name": info.get("name") or "", "price": rules.number(price, 0), "used": amount,
                       "top": bool(used) and amount == max(used)}
                      for (_key, info), price, amount in zip(entries, entry_prices, used)]
        if view["selected"] not in inv:
            view["selected"] = None
        grid_items, detail, ghost = [], None, None
        for key, item, info, x, y, w, h in placed_items(inv, in_slots):
            can_place = id(item) not in worn
            accepts = accepts_of(put, key, info) if can_place and not busy else []
            role = role_of(key)
            grid_items.append({"key": key, "image": info.get("image_src"), "rarity": info.get("rarity"),
                               "x": x, "y": y, "w": w, "h": h, "role": role, "accepts": accepts,
                               "dim": not can_place or role in ("base", "material"),
                               "selected": key == view["selected"]})
            if key != view["selected"]:
                continue
            price = price_of(info)
            stat = rules.stat_label(info.get("item_type"))
            now = (info.get("attributes") or {}).get(stat) if rules.is_equipment(info.get("item_type")) else None
            parts = [rules.TYPE_NAMES.get(info.get("item_type"), info.get("item_type") or "")]
            if now is not None:
                parts.append("{} {}".format(stat, now))
            if price is not None:
                parts.append(PRICE_PART.format(price=int(round(price))))
            detail = {"name": info.get("name") or "", "rarity": info.get("rarity"), "kind": "・".join(parts),
                      "description": info.get("description") or ""}
            if role is None and can_place and price is not None and ("base" in accepts or "material" in accepts):
                # 置いていない品を押したら、置いたときに合計がどう増えるかを薄い行で出す
                ghost = {"name": info.get("name") or "", "price": price,
                         "used": rules.shares(entry_prices + [price])[-1],
                         "add": int(round(rules.added_by(entry_prices, price)))}

        def zone_item(key, info, spot):
            w, h = size_of(info)
            return {"key": key, "image": info.get("image_src"), "rarity": info.get("rarity"), "x": spot[0],
                    "y": spot[1], "w": w, "h": h, "accepts": [] if busy else accepts_of(put, key, info),
                    "selected": key == view["selected"]}

        spots = rules.pack([size_of(info) for _k, info in put["materials"]], *rules.ZONES["material"]) or []
        zones = {
            "base": {"cells": rules.ZONES["base"],
                     "items": [zone_item(put["base"][0], put["base"][1], (0, 0))] if put["base"] else []},
            "material": {"cells": rules.ZONES["material"], "slots": rules.MATERIAL_SLOTS,
                         "items": [zone_item(key, info, spot) for (key, info), spot in zip(put["materials"], spots)]},
            "tool": {"cells": rules.ZONES["tool"],
                     "items": [zone_item(put["tool"][0], put["tool"][1], (0, 0))] if put["tool"] else []}}
        any_placed = bool(put["base"] or put["materials"])
        if view["asking"]:
            ask = {"text": ASK_LABEL, "enabled": False, "note": ASK_WAIT}
        elif view["making"]:
            ask = {"text": ASK_LABEL, "enabled": False, "note": MAKE_WAIT}
        else:
            ask = {"text": ASK_LABEL, "enabled": any_placed}
        attack = rules.number(getattr(player_of(app), "attack_power", None), None)
        subtitle = SUBTITLE.format(attack="—" if attack is None else int(attack), dex=int(ability(app, "dex")),
                                   int=int(ability(app, "int")))
        cards = card_models(app, put, total) if view["cards"] else []
        return {"subtitle": subtitle, "flow": (any_placed and not view["result"], bool(cards)),
                "grid": {"cols": GRID_COLS, "rows": GRID_ROWS, "cell": window.cell_px(), "items": grid_items},
                "zones": zones, "text": view["text"], "text_hint": TEXT_HINT, "editable": not busy,
                "forecast": forecast_model(app, put, total),
                "ask": ask, "cards": cards, "cards_note": CARDS_FAILED if view["failed"] else "",
                "result": view["result"], "detail": detail,
                "shares": {"rows": share_rows, "total": int(round(total)), "ghost": ghost}}

    # ------------------------------------------------------------ 画面の開け閉め
    def reset_view():
        """開くたびに置いた品と案を空にする。`asking`・`making` は残す（前に開いたときの案や生成の別スレッドが
        まだ走っていれば、終わったときにその処理が戻す。ここで戻すと、同じ素材でもう一度作れてしまう）。"""
        view.update({"base": None, "materials": [], "tool": None, "text": "", "cards": None,
                     "failed": False, "result": None, "samples": {}, "spec": {}, "manager": None,
                     "chosen": None, "selected": None})

    def remember_window(app, on_dismiss):
        win = window.BenchWindow(app, build_model(app), on_select=select, on_drop=drop, on_text=set_text,
                                 on_ask=ask_ideas, on_make=make, on_again=again, on_choose=choose,
                                 on_hover=hover_box, on_dismiss=on_dismiss, title=TITLE, write=write)
        store["bench_window"] = win
        return win.view

    def refresh_window():
        win = store.get("bench_window")
        app = ui.find_app()
        if win is None or app is None or store.get("window") is None:
            return
        win.render(build_model(app))

    def toggle_bench(app):
        if shown.current() is not None:
            shown.close()
            write("closed")
            return
        reset_view()
        store["bench_window"] = None
        opened = shown.open(app, remember_window)
        write("open -> {}".format(bool(opened)))

    def lookup_cards(app):
        """置いた品が変わった後。同じ組み合わせの案が控えにあれば出し、無ければ案を消す。"""
        put = placed(app)
        found = store["ideas"].get(combo(put))
        view["cards"] = dict(found) if found else None
        view["failed"] = False
        view["result"] = None

    def select(key):
        """品を押した。左の下の「品の詳細」に出す品を替える。"""
        if key == view["selected"]:
            return
        view["selected"] = key
        refresh_window()

    def drop(key, role):
        """品を置き場へ置いた（`role` は `base`・`material`・`tool`）。None なら置き場から戻した。

        土台と道具に先の品があれば入れ替わる（先の品は所持品へ戻る）。置けない置き場なら何もしない。
        """
        app = ui.find_app()
        if app is None or view["asking"] or view["making"]:
            return
        was = role_of(key)
        if was == role:
            return
        if role is not None:
            put = placed(app)
            item = inventory(app).get(key)
            info = info_of(item) if item is not None else None
            if info is None or id(item) in (worn_ids(app) | slot_ids(app)) or role not in accepts_of(put, key, info):
                return
        if was == "base":
            view["base"] = None
        elif was == "tool":
            view["tool"] = None
        elif was == "material":
            view["materials"].remove(key)
        if role == "base":
            view["base"] = key
        elif role == "tool":
            view["tool"] = key
        elif role == "material":
            view["materials"].append(key)
        write("drop: {} {} -> {}".format(key, was, role))
        lookup_cards(app)
        refresh_window()

    def hover_box(key):
        """マウスを乗せた品の詳細の箱。ゲームの所持品の画面と同じ箱を作って返す。作れなければ None。"""
        app = ui.find_app()
        item = inventory(app).get(key) if app is not None else None
        cls = getattr(sys.modules.get(DETAIL_BOX[0]), DETAIL_BOX[1], None)
        if item is None or cls is None:
            if cls is None and not view["box_failed"]:
                view["box_failed"] = True
                write("WARN hover: {} not found".format(DETAIL_BOX[1]))
            return None
        try:
            box = cls()
            box.update_content(_BoxItem(item))
            return box
        except Exception:
            if not view["box_failed"]:
                view["box_failed"] = True
                ctx.log_exc("craft: cannot make the item detail box")
            return None

    def set_text(text):
        view["text"] = text if isinstance(text, str) else ""

    def choose(slant):
        """案の行を押した。下の欄に出す案を替える。"""
        if view["making"] or slant == view["chosen"]:
            return
        view["chosen"] = slant
        refresh_window()

    def again():
        view["result"] = None
        view["cards"] = None
        refresh_window()

    # ------------------------------------------------------------ 案
    def idea_structure():
        fields = {name: (str, ...) for name in (
            "slant", "item_name", "description", "item_appearance", "item_type", "sub_type", "method",
            "byproduct_name", "byproduct_description", "byproduct_appearance", "byproduct_sub_type")}
        card = llm.create_structure(ctx, "CraftOverhaulIdea", fields, label="craft")
        if card is None:
            return None
        return llm.create_structure(ctx, "CraftOverhaulIdeas", {"candidates": (typing.List[card], ...)},
                                    label="craft")

    def item_line(role, info):
        return "- {{'role': '{}', 'name': '{}', 'item_type': '{}', 'description': '{}', 'rarity': '{}'}}".format(
            ROLE_NAMES[role], info.get("name") or "", info.get("item_type") or "",
            frames.short(str(info.get("description") or ""), 200), rules.rarity_of(info.get("rarity")))

    def ask_ideas():
        """「案を出す」。同じ組み合わせの案が控えにあればそれを出し、無ければ別スレッドで LLM に頼む。"""
        app = ui.find_app()
        if app is None or view["asking"] or view["making"]:
            return
        put = placed(app)
        if not (put["base"] or put["materials"]):
            return
        key = combo(put)
        found = store["ideas"].get(key)
        if found:
            view["cards"], view["failed"], view["result"] = dict(found), False, None
            refresh_window()
            return
        structure = idea_structure()
        if structure is None:
            view["failed"] = True
            write("WARN ideas: cannot make the structure")
            refresh_window()
            return
        slants = rules.slants_for(rules.card_count(ability(app, "dex"), ability(app, "int"), config()))
        base = put["base"][1] if put["base"] else None
        lines = ([item_line("base", base)] if base else []) + \
            [item_line("material", info) for _k, info in put["materials"]] + \
            ([item_line("tool", put["tool"][1])] if put["tool"] else [])
        system = IDEA_PROMPT.format(
            slants="\n".join("- {}: {}".format(name, rules.SLANT_BRIEFS[name]) for name in slants),
            slant_names="・".join(slants),
            types="\n".join("  - {}: {}".format(name, " / ".join(subs)) for name, subs in items.ITEM_TYPES.items()),
            material_types=" / ".join(items.ITEM_TYPES.get(rules.MATERIAL, ())))
        text = view["text"].strip() or NO_TEXT
        request = IDEA_REQUEST.format(items="\n".join(lines), text=frames.short(text, 200))
        base_kind = None
        if base:
            base_kind = {"item_type": base.get("item_type"),
                         "sub_type": game_sub_type(base)}
        materials_only = base is None and all(info.get("item_type") == rules.MATERIAL
                                              for _k, info in put["materials"])
        view["asking"], view["failed"], view["result"], view["cards"] = True, False, None, None
        refresh_window()
        write("ideas: asking for {} ({} placed, text {!r})".format("/".join(slants), len(lines), text))

        def run():
            cards = {}
            try:
                raw = llm.ask(ctx, IDEA_MANAGER, [{"role": "system", "content": system},
                                                  {"role": "user", "content": request}],
                              timeout=LLM_TIMEOUT, structure=structure, label="craft", write=write)
                cards = rules.tidy_candidates(raw, slants, items.ITEM_TYPES, base_kind, materials_only)
                for card in cards.values():
                    preview_image(card, card.get("item_type"), card.get("sub_type"))
                    if card.get("byproduct"):
                        preview_image(card["byproduct"], rules.MATERIAL, card["byproduct"].get("sub_type"))
            except Exception:
                ctx.log_exc("craft: the idea request failed")

            def done():
                view["asking"] = False
                app_now = ui.find_app()
                if app_now is None or combo(placed(app_now)) != key:
                    refresh_window()            # 待つ間に閉じて開き直した・置き直した
                    return
                if cards:
                    ideas = store["ideas"]
                    ideas[key] = cards
                    while len(ideas) > IDEA_CACHE:
                        ideas.pop(next(iter(ideas)))
                    view["cards"] = dict(cards)
                else:
                    view["failed"] = True
                write("ideas: {}".format(", ".join("{}={}({})".format(s, c["name"], c["item_type"])
                                                   for s, c in cards.items()) or "none"))
                refresh_window()
            later(done)

        threading.Thread(target=run, name="craft_overhaul_ideas", daemon=True).start()

    def preview_image(card, item_type, sub_type):
        """案の品（と残る物）の絵を先に選ぶ。ゲームが品を作るときと同じ関数を同じ外見文で呼ぶので、できる品も同じ絵になる
        （絵を散らす MOD は、同じ外見文に同じ絵を返す）。選べなければ絵なしで出す。"""
        folder = rules.image_folder(item_type, sub_type)
        fn = None
        for name in IMAGE_MODULES:
            fn = getattr(sys.modules.get(name), IMAGE_FN, None)
            if callable(fn):
                break
        if folder is None or not callable(fn):
            return
        try:
            key = fn(card["appearance"], folder)
        except Exception:
            ctx.log_exc("craft: cannot pick the image for {!r}".format(card.get("name")))
            return
        path = rules.image_path(folder, key)
        if path:
            card["image"] = path

    def game_sub_type(info):
        """持ち物の品の細分（`item_detail`）を、生成の入口の語彙（`ITEM_TYPES`）に直す。直せなければ None。"""
        detail = (info.get("attributes") or {}).get("item_detail")
        subs = items.ITEM_TYPES.get(info.get("item_type"), ())
        if detail in subs:
            return detail
        if isinstance(detail, str):
            for sub in subs:
                if detail.startswith(sub + "_") or detail.endswith("_" + sub):
                    return sub
        return None

    # ------------------------------------------------------------ 作る
    def make(slant):
        """「これを作る」。価値を決め、別スレッドでゲームの生成の入口を呼ぶ。"""
        app = ui.find_app()
        if app is None or view["asking"] or view["making"] or not view["cards"]:
            return
        card = view["cards"].get(slant)
        put = placed(app)
        if card is None or not (put["base"] or put["materials"]):
            return
        total = totals(put)
        base = put["base"][1] if put["base"] else None
        rarity = rules.card_rarity(slant, (base or {}).get("rarity"),
                                   [info.get("rarity") for _k, info in put["materials"]], config())
        found = ranges_for(app, put, total, card["item_type"], slant, rarity)
        maker = getattr(app, "generate_item_from_item_data", None)
        if found is None or not callable(maker):
            write("WARN make: no range or no maker for {!r}".format(card["name"]))
            return
        value = rules.pick_value(found["v_lo"], found["v_hi"], store["rng"].random())
        left_value = None
        if card.get("byproduct"):
            manager = manager_of(app)
            try:
                mult = manager.calculate_modification(rules.MATERIAL, total) if manager is not None else None
            except Exception:
                mult = None
            if frames.is_number(mult):
                left_value = level_of_price(rules.MATERIAL, total * mult / rules.BYPRODUCT_DIVISOR)
        used = ([put["base"][0]] if put["base"] else []) + [key for key, _info in put["materials"]]
        inv_now = inventory(app)
        used_items = {key: inv_now.get(key) for key in used}
        plan = {"card": dict(card), "slant": slant, "rarity": rarity, "value": value, "left_value": left_value,
                "used": used, "used_items": used_items, "range": (found["v_lo"], found["v_hi"]), "total": total}
        view["making"] = True
        refresh_window()
        write("make: {!r} {} value {} ({}..{}) rarity {} total {:.2f}".format(
            card["name"], slant, value, found["v_lo"], found["v_hi"], rarity, total))

        def run():
            made, left = None, None
            try:
                if not still_there(app, used_items):
                    write("WARN make: the placed items changed before making {!r}".format(card["name"]))
                    later(lambda: finish(app, plan, None, None))
                    return
                made = create(app, maker, card["name"], card.get("description") or "", card["item_type"],
                              card["sub_type"], value, card["appearance"], rarity)
                extra = card.get("byproduct")
                if made is not None and extra and left_value:
                    left = create(app, maker, extra["name"], extra.get("description") or "", rules.MATERIAL,
                                  extra["sub_type"], int(left_value), extra["appearance"], rules.RARITIES[0])
            except Exception:
                ctx.log_exc("craft: making the item failed")
            later(lambda: finish(app, plan, made, left))

        threading.Thread(target=run, name="craft_overhaul_make", daemon=True).start()

    def still_there(app, used_items):
        """置いた品が、置いたときと同じ品のまま持ち物にあるか（ロードや別の処理で入れ替わっていないか）。"""
        inv = inventory(app)
        return all(item is not None and inv.get(key) is item for key, item in used_items.items())

    def create(app, maker, name, description, item_type, sub_type, value, appearance, rarity):
        """ゲームの生成の入口で主人公の持ち物に品を作る。作れなければ None。"""
        player = player_of(app)
        inv = items.inventory_of(player)
        before = set(inv or {})
        call = (name, description, item_type, sub_type, int(value), appearance, rarity, player)
        made = items.made_item("generate_item_from_item_data", maker(*call), call, {})
        inv = items.inventory_of(player)
        if not isinstance(inv, dict):
            return None
        new = [key for key in inv if key not in before]
        if new:
            return inv[new[-1]]
        if made is None:
            write("WARN make: generate_item_from_item_data made nothing for {!r}".format(name))
            return None
        inv[ids.claim(app, "item", write=write)] = made      # ゲームが入れない作りなら台帳の鍵で入れる
        return made

    def finish(app, plan, made, left):
        """品ができた後（メインスレッド）。素材を外し、記録して、できた品を右の欄に出す。"""
        view["making"] = False
        card = plan["card"]
        if made is None:
            screen.say(app, FAILED)
            view["failed"] = True
            refresh_window()
            return
        inv = inventory(app)
        for key, item in plan["used_items"].items():
            if item is None or inv.get(key) is not item:
                write("WARN make: {} is not the placed item any more; left as it is".format(key))
                continue
            try:
                del inv[key]
            except Exception:
                ctx.log_exc("craft: cannot take a material")
        info = info_of(made) or {}
        left_info = info_of(left) if left is not None else None
        rows = []
        attributes = info.get("attributes") or {}
        for name, value in attributes.items():
            if name not in HIDDEN_ATTRIBUTES:
                rows.append((str(name), str(value)))
        rows.append((rules.VALUE_LABEL, str(info.get("value"))))
        made_key = next((key for key, value in inv.items() if value is made), None)
        view.update({"base": None, "materials": [], "cards": None, "failed": False, "selected": made_key,
                     "result": {"name": info.get("name") or card["name"], "image": info.get("image_src"),
                                "key": made_key, "left": (left_info or {}).get("name") or "",
                                "left_image": (left_info or {}).get("image_src"),
                                "rarity": info.get("rarity"), "w": int(info.get("width_slots") or 1),
                                "h": int(info.get("height_slots") or 1),
                                "kind": kind_text(info.get("rarity"), info.get("item_type")),
                                "rows": rows, "description": info.get("description") or "",
                                "again": AGAIN_LABEL}})
        if left_info:
            screen.say(app, MADE_WITH.format(name=info.get("name") or card["name"], left=left_info.get("name") or ""))
        else:
            screen.say(app, MADE.format(name=info.get("name") or card["name"]))
        write("made: {!r} {} value {} rarity {} attrs {} | left {!r} value {} | used {} | image {} (card: {})".format(
            info.get("name"), info.get("item_type"), info.get("value"), info.get("rarity"), attributes,
            (left_info or {}).get("name"), (left_info or {}).get("value"), plan["used"], info.get("image_src"),
            "same" if info.get("image_src") == card.get("image") else card.get("image")))
        ui.refresh_status(app)
        refresh_window()
        save_soon(app, "craft")

    # ------------------------------------------------------------ クラフトのアイコン
    def game_window_open(app):
        hud = ui.find_hud(app)
        layout = frames.attr(hud, "craft_inventory_layout", None) if hud is not None else None
        opacity = frames.to_number(frames.attr(layout, "opacity", 0)) if layout is not None else 0
        return bool(opacity and opacity > 0)

    @ctx.wrap("__main__:InstantaleApp.toggle_craft_inventory_window", required=False, safe=True)
    def toggle_craft_inventory_window(orig, self, *args, **kwargs):
        mine_open = shown.current() is not None
        why = {"enabled": ENABLED, "game_open": game_window_open(self),
               "popup": bool(getattr(self, "is_popup_window_opened", False)),
               "crafting": bool(getattr(self, "is_crafting_item", False))}
        if not mine_open and (not why["enabled"] or why["game_open"] or why["popup"] or why["crafting"]):
            write("icon: game screen ({})".format(", ".join("{}={}".format(k, v) for k, v in why.items())))
            return orig(self, *args, **kwargs)
        write("icon: workbench (open={})".format(mine_open))
        later(lambda: toggle_bench(self))
        return None

    ctx.log("craft overhaul: enabled={} tool {}% bold rarity +{} two cards below {}".format(
        ENABLED, TOOL_MAX, BOLD_RARITY, TWO_CARDS_BELOW))
