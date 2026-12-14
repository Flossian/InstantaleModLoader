# -*- coding: utf-8 -*-
"""クラフトの画面を、作る前に案と出来の見込みが見える「作業台」にする。

    [クラフトのアイコン]  素のクラフトの画面の代わりに「作業台」の画面
                          （左: 所持品のグリッド・品の詳細・合計 / 中: 土台・素材・道具の置き場と見込み / 右: 案）
    所持品の品を置き場へドラッグして置く。品を押すと左の下に詳細、マウスを乗せるとゲームの詳細の箱
    「案を出す」→ LLM 1回で案を2〜3つ（堅実・標準・大胆）
    「これを作る」→ 品ができて、右の欄にできた品が出る

素のクラフトの実測は GAME.md §2.14.2。この MOD の強さの式（到達点・相性・熟練）は `rules.py`。画面は `window.py`。

##### ゲームのどこに触るか

- クラフトのアイコン（`InstantaleApp.toggle_craft_inventory_window`）を包み、素の画面の代わりに作業台を開く。
  素の画面が開いているとき・ほかの画面が開いているとき・クラフトの最中は、素の処理へ渡す
- ゲームのクラフトのクラスは呼ばない。価値は `rules.py` の式で決め（武器の強さの表だけゲームの `get_weapon_spec` を呼んで作る）、
  品はゲームの `generate_item_from_item_data` で作る（ほかの MOD の品への手入れもそこで働く）
- 器用・知力は、ローダの `abilities.scores`（ほかの MOD の補正を足した値）で読む
- 熟練（作った回数）は `state/craft_overhaul/` に、世界と主人公の組ごとに置く
- 素材にした品は持ち物の辞書から外す。道具は外さない
- 案の絵は、ゲームが品の絵を選ぶ関数（`get_similar_embedding_id`）を同じ外見文で先に呼んで出す
- マウスを乗せた品の詳細は、ゲームの所持品の画面と同じ箱（`ItemDetailBox`）を作って出す
"""

import random
import sys
import threading
import typing

from instantale_modloader import abilities, equipment, frames, i18n, ids, items, llm, panels, \
    state as loader_state, ui

from . import rules, window

t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること。`tools/check_mods.py` が AST で突き合わせる）
ENABLED = True                 # クラフトのアイコンで作業台を開く。切ると素のクラフトの画面
TOOL_MAX = 30                  # 道具が見込みの下限を押し上げる割合の上限（幅に対する %）
BOLD_RARITY = 1                # 大胆の案で、置いた品の最高のレア度から上がる段
TWO_CARDS_BELOW = 12           # 器用と知力の平均がこの数より低いと、案は2つ

# ---- 文（ゲーム画面の文は常体。原文に印を付け、画面に出す所で `t()` で引く。TECH.md §5.17）
TITLE = i18n.mark("作業台")
SUBTITLE = i18n.mark("器用 {dex}・知力 {int}・熟練 ")
STARS = "★{stars}"
TEXT_HINT = i18n.mark("作りたいもの")
ASK_LABEL = i18n.mark("案を出す")
ASK_WAIT = i18n.mark("案を考えている…")
MAKE_WAIT = i18n.mark("作っている…")
RANGE_TEXT = i18n.mark("{lo}〜{hi}")
VALUE_PART = i18n.mark("価値 {value}")
STAT_TEXT = i18n.mark("{label} {lo}〜{hi}")
STAT_FROM = i18n.mark("{label} {now} → {lo}〜{hi}")
SKILL_NEXT = i18n.mark("あと{count}回")
CARDS_FAILED = i18n.mark("案が出なかった")
MAKE_LABEL = i18n.mark("これを作る")
AGAIN_LABEL = i18n.mark("続けて作る")
REASON_NO_RANGE = i18n.mark("強さを見積もれない")
MADE = i18n.mark("{name}を作った。")
MADE_WITH = i18n.mark("{name}を作った。{left}が残った。")
FAILED = i18n.mark("品を作れなかった。")
#: 品の札の種類の行（レア度と種別の呼び名）と、部品をつなぐ区切り。
KIND_TEXT = i18n.mark("{rarity}・{kind}")
LIST_SEP = i18n.mark("・")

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
    "- item_name: {language}の品の名前。{name_limit}字以内。置かれた品と同じ名前にしない。\n"
    "- description: 品の説明を{language}で1〜2文。出来上がった品そのものを書く（見た目、重さや手触り、使ったときの様子）。"
    "どう作ったか・何を足したか・元の品から変わったかどうかは method に書き、ここには書かない。"
    "置かれた品の名前をそのまま引かず、材質として書く。置かれた品の説明にある材質・力・効き目は引き継いでよい。\n"
    "- item_appearance: 英語で短い一文、画像生成プロンプトとして。(例: 'A rusted longsword with a chipped blade and worn leather grip.')\n"
    "- item_type と sub_type: 品の種類。次の組から選ぶ。機能で区別する。\n{types}\n"
    "- method: どう作るかを{language}で1文、{method_limit}字以内。\n"
    "- byproduct_name: 作った後に残る物（削り屑・取り換えた部品など）の{language}の名前。残らなければ空の文字列。\n"
    "- byproduct_description: 残る物の説明を{language}で1文。残らなければ空の文字列。\n"
    "- byproduct_appearance: 残る物の外見を英語で短い一文。残らなければ空の文字列。\n"
    "- byproduct_sub_type: 残る物の種類。{material_types} から選ぶ。残らなければ空の文字列。\n"
    "- use_order: 置かれた土台と素材の番号（no）を、この案で持ち味がいちばん活きる品から順に、全部並べる。"
    "道具は入れない。案ごとに考え、品の値打ちではなく、この案の品にどれだけ向いているかで並べる。\n")
IDEA_REQUEST = "【置かれた品】\n{items}\n\n【プレイヤーの入力文】\n{text}"
#: 案の品の名前と作り方の字数の上限 `(名前, 作り方)`。言語ごとに持ち、プロンプトの言語で `t.pick` で引く
#: （表に無い言語は英語の値。TECH.md §5.17。前の版は日本語の値に落としていた）。
#: 英語は、同じ内容が英語で収まる長さとして見積もった値（名前は2〜4語、作り方は短い1文）。
IDEA_LIMITS = {"ja": (12, 20), "en": (28, 50)}


def idea_prompt(slants, slant_names, types, material_types, lang=None):
    """案のプロンプト（system）。品の名前・説明・作り方を書く言語と字数の上限は、今のプロンプトの言語で埋める。

    日本語の世界では今までと同じ文になる（`llm.language_name()` は「日本語」）。
    """
    name_limit, method_limit = t.pick(IDEA_LIMITS, _lang=lang or llm.prompt_language())
    return IDEA_PROMPT.format(slants=slants, slant_names=slant_names, types=types, material_types=material_types,
                              language=llm.language_name(lang), name_limit=name_limit, method_limit=method_limit)
#: LLM へ渡す置き場の呼び名（プロンプトの文なので訳さない。画面の呼び名は `window.ROLE_TITLES`）。
ROLE_NAMES = {"base": "土台", "material": "素材", "tool": "道具"}
NO_TEXT = "特になし"
#: プロンプトに入れるプレイヤーの入力文の上限（貼り付けた長文の暴走よけ）。言語ごとに持ち、`t.pick` で引く
#: （表に無い言語は英語の値）。英語は半角の字なので日本語より長くする（日本語の値のままでは同じ内容の英語が途中で切れる）。
REQUEST_TEXT_LIMITS = {"ja": 200, "en": 500}
LLM_TIMEOUT = 90


def request_text_limit(lang=None):
    """プレイヤーの入力文をプロンプトに入れるときの上限（`lang` を省けば今のプロンプトの言語）。"""
    return t.pick(REQUEST_TEXT_LIMITS, _lang=lang or llm.prompt_language())


def idea_cuts(lang=None):
    """案の文を切る字数（`rules.IDEA_CUTS` の1行。`lang` を省けば今のプロンプトの言語。表に無い言語は英語の値）。

    前の版は表に無い言語で何も渡さず、`rules.tidy_candidates` が日本語の値で切っていた。
    """
    return t.pick(rules.IDEA_CUTS, _lang=lang or llm.prompt_language())

# ---- コード側の決まり
OWNER = "352_craft_overhaul"
LOG_BASENAME = "craft_overhaul.log"
STORE_ATTR = "_instantale_craft_overhaul"
IDEA_MANAGER = "mod_craft_overhaul_ideas"
GRID_COLS, GRID_ROWS = 4, 6
SAMPLES = 24
#: 武器の強さの表を作るとき、レベルごとに呼ぶ回数（まん中の値を採る）。
TABLE_SAMPLES = 9
#: 表を作る間の乱数の種。
TABLE_SEED = 928
IDEA_CACHE = 20
#: 案の use_order の件数の上限（土台1つと素材）。
ORDER_LIMIT = 1 + rules.MATERIAL_SLOTS
STATE_DIRNAME = "craft_overhaul"
IMAGE_MODULES = ("Embedding.get_similar_id", "__main__")
IMAGE_FN = "get_similar_embedding_id"
DETAIL_BOX = ("scripts.hud.new_hud", "ItemDetailBox")
ABILITY_KEYS = {"dex": ("dexterity", "dex", "器用"), "int": ("intelligence", "int", "知力")}
#: できた品の行に出さない属性。
HIDDEN_ATTRIBUTES = ("item_detail", "売価", "買価")


def is_hidden_attribute(name):
    """できた品の行に出さない属性か。値段の鍵は綴りによらず隠す（英語の世界の `Sell Price` / `Buy Price` も）。"""
    if name in HIDDEN_ATTRIBUTES:
        return True
    return any(items.attr_is(name, key) for key in HIDDEN_ATTRIBUTES if key != "item_detail")


def type_name(item_type):
    """種別の画面の呼び名。表に無い種別は種別の名前のまま（訳さない）。"""
    name = rules.TYPE_NAMES.get(item_type)
    return t(name) if name else (item_type or "")


def kind_text(rarity, item_type):
    """札の種類の行。レア度は日本語の画面でも英語の名前のまま出す。"""
    return t(KIND_TEXT, rarity=rules.rarity_of(rarity), kind=type_name(item_type))


def stat_text(stat):
    """装備の見込みの行。`stat` は `{label, lo, hi, now}`（`label` は品の属性の鍵で、ゲームの表で引く）。"""
    label = i18n.game(stat["label"])
    if stat.get("now") is not None:
        return t(STAT_FROM, label=label, now=stat["now"], lo=stat["lo"], hi=stat["hi"])
    return t(STAT_TEXT, label=label, lo=stat["lo"], hi=stat["hi"])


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


def _fix_random(seed):
    """標準の `random` と、読み込まれていれば numpy の乱数の種を固定する。戻すための状態を返す。"""
    saved = {"random": random.getstate(), "numpy": None}
    random.seed(seed)
    numpy_random = getattr(sys.modules.get("numpy"), "random", None)
    try:
        if numpy_random is not None:
            saved["numpy"] = numpy_random.get_state()
            numpy_random.seed(seed)
    except Exception:
        saved["numpy"] = None
    return saved


def _restore_random(saved):
    random.setstate(saved["random"])
    numpy_random = getattr(sys.modules.get("numpy"), "random", None)
    try:
        if numpy_random is not None and saved.get("numpy") is not None:
            numpy_random.set_state(saved["numpy"])
    except Exception:
        pass


def _store():
    """世代をまたぐ入れ物。プロセスに1つ。"""
    return loader_state.process_store(STORE_ATTR, {
        "rng": random.Random(), "window": None, "bench_window": None, "ideas": {}, "marks": {},
        "worlds": None, "spec_table": None})


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    store = _store()
    if store["worlds"] is None:
        store["worlds"] = loader_state.WorldStore(ctx, STATE_DIRNAME, default=rules.new_skill, write=write)
    worlds = store["worlds"].rebind(ctx, write)
    screen = ui.Screen(ctx, write, tag="craft", mark="mod_craft_overhaul")
    save_soon = ui.saver(ctx, write, "craft")
    shown = panels.Toggle(store, key="window", log_exc=lambda text: ctx.log_exc("craft: " + text))
    #: 画面を開いている間の状態。
    view = {"base": None, "materials": [], "tool": None, "text": "", "cards": None, "asking": False,
            "making": False, "failed": False, "result": None, "spec": {},
            "chosen": None, "selected": None, "box_failed": False, "spots": {}}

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
        player = player_of(app)
        try:
            scores = abilities.scores(app, player)
        except Exception:
            ctx.log_exc("craft: cannot read the ability scores through the loader")
            scores = None
        if not isinstance(scores, dict):
            scores = getattr(player, "ability_scores", None)
        if isinstance(scores, dict):
            for key in ABILITY_KEYS[which]:
                if key in scores:
                    return rules.number(scores[key], 10)
        return 10

    def inventory(app):
        return items.inventory_of(player_of(app)) or {}

    def worn_ids(app):
        """ゲームの装備の辞書にある品。作業台には置かせない（装備欄の MOD の品は `slot_ids`）。"""
        player = player_of(app)
        return rules.worn_ids(getattr(player, "equipments", None), items.inventory_of(player))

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

    def value_of(info):
        """品1つの価値（素材のレベルに使う数）。読めなければ None。"""
        return rules.number(info.get("value"), None)

    def price_of_value(item_type, value):
        """価値から値段（ゲームの種別ごとの表）。副産物の価値を出すのに使う。"""
        name = "get_equipment_price" if rules.is_equipment(item_type) else "get_other_item_price"
        return rules.number(call_game(name, int(value)), None)

    def level_of_price(item_type, price):
        name = "get_equipment_level_from_price" if rules.is_equipment(item_type) \
            else "get_other_item_level_from_price"
        return rules.number(call_game(name, price), None)

    def spec_table():
        """レベルごとの武器の強さ `{レベル: 強さ}`（到達点の換算に使う）。ゲームの関数は同じレベルでも1割ほど散るので、
        何度か呼んだまん中の値を採り、直線に均す（`rules.smooth_table`）。プロセスの間は使い回す。"""
        if store.get("spec_table") is False:
            return None                          # 作れなかった。画面を開き直すまで試し直さない（`reset_view`）
        if store.get("spec_table") is None:
            store["spec_table"] = False
            fn = game_fn("get_weapon_spec")
            if not callable(fn):
                write("WARN reach: get_weapon_spec not found")
                return None
            table = {}
            # 表を作る間だけ乱数の種を固定する（散りの出方を毎回同じにして、到達点が起動ごとに1つ2つ動くのを止める）。
            # 済んだら元の状態へ戻すので、ゲームの乱数の並びは変わらない
            saved = _fix_random(TABLE_SEED)
            try:
                for level in range(1, rules.REACH_CAP + 1):
                    found = sorted(v for v in (fn(level) for _ in range(TABLE_SAMPLES)) if frames.is_number(v))
                    if not found:
                        write("WARN reach: get_weapon_spec({}) gave no number".format(level))
                        return None
                    table[level] = found[len(found) // 2]
            except Exception:
                ctx.log_exc("craft: cannot make the weapon spec table")
                return None
            finally:
                _restore_random(saved)
            table = rules.smooth_table(table)
            store["spec_table"] = table
            write("reach: spec table 1={:.1f} 20={:.1f} 40={:.1f} 60={:.1f} {}={:.1f}".format(
                table[1], table[20], table[40], table[60], rules.REACH_CAP, table[rules.REACH_CAP]))
        return store["spec_table"]

    def skill_of(app):
        """熟練の記録 `(鍵, {count, idle})`。世界と主人公の組ごと。
        世界名が読めないときは、鍵が None で記録は空（ファイルを読み書きしない。どの周回とも共有になるため）。"""
        key = loader_state.playthrough_key(app)
        if not key or key == loader_state.UNKNOWN_WORLD:
            return None, rules.new_skill()
        return key, worlds.load(key)

    def stars_of(app):
        return rules.stars_of(rules.skill_count(skill_of(app)[1]))

    def reach_of(app):
        """到達点（レベル）。武器の強さの表が作れなければ None。"""
        table = spec_table()
        if table is None:
            return None
        rate = abilities.level_rate(player_of(app))
        return rules.reach(rules.arm(ability(app, "dex"), ability(app, "int"), stars_of(app),
                                     1.0 if rate is None else rate), table)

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
        keys = {view["base"], view["tool"]} | set(view["materials"])
        for key in [key for key in view["spots"] if key not in keys]:
            del view["spots"][key]
        return {"base": (view["base"], base) if base else None, "materials": kept,
                "tool": (view["tool"], tool) if tool else None}

    def entries_of(put):
        """素材のレベルに入る品 `[(鍵, 辞書)]`。土台、素材の順。道具は入らない。"""
        return ([put["base"]] if put["base"] else []) + list(put["materials"])

    def values_of(put):
        return [value_of(info) for _key, info in entries_of(put)]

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

    def zone_spots(role, pairs):
        """置き場 `role` の品 `[(鍵, 辞書)]` の位置 (x, 上からの y)。離した場所（`view["spots"]`）を守り、
        位置の無い品と重なった品は上の段の左から空きに置く（`rules.arrange`）。入らなければ左上に重ねる。"""
        cols, rows = rules.ZONES[role]
        got = rules.arrange([(size_of(info), view["spots"].get(key)) for key, info in pairs], cols, rows)
        return got if got is not None else [(0, 0)] * len(pairs)

    def spot_for(role, others, info, cell):
        """品 `info` を置き場 `role` に置く位置。`others` はそのまま残る品 `[(鍵, 辞書)]`。

        `cell`（離したマス）があれば、そこへ置けるときだけその位置（はみ出す分は寄せる）。先の品と重なれば None。
        `cell` が無ければ、上の段の左から空きを探す。空きが無ければ None。
        """
        cols, rows = rules.ZONES[role]
        entries = list(zip([size_of(i) for _k, i in others], zone_spots(role, others)))
        want = rules.clamp_spot(cell, size_of(info), cols, rows) if cell is not None else None
        got = rules.arrange(entries + [(size_of(info), want)], cols, rows)
        if got is None or (want is not None and got[-1] != want):
            return None
        return got[-1]

    def accepts_of(put, key, info):
        """品を置ける置き場の名前の並び。土台はどの品でも1つ、素材は4つまでで置き場に収まる限り、道具は道具だけ。"""
        found = []
        if rules.fits("base", [size_of(info)]):
            found.append("base")
        others = [(k, i) for k, i in put["materials"] if k != key]
        if len(others) < rules.MATERIAL_SLOTS and spot_for("material", others, info, None) is not None:
            found.append("material")
        if info.get("item_type") == rules.UTILITY and rules.fits("tool", [size_of(info)]):
            found.append("tool")
        return found

    def combo(put):
        def sign(entry):
            return rules.item_sign(entry[0], entry[1]) if entry else None
        return rules.combo_key(sign(put["base"]), [sign(entry) for entry in put["materials"]], sign(put["tool"]),
                               view["text"])

    def signs_of(put):
        return [rules.item_sign(key, info) for key, info in entries_of(put)]

    def marks_key(put):
        return rules.items_key(rules.item_sign(*put["base"]) if put["base"] else None,
                               [rules.item_sign(key, info) for key, info in put["materials"]])

    def marks_for(put, slant):
        """案の相性の印（`entries_of` の順）。控えに無い品は ○。"""
        saved = (store["marks"].get(marks_key(put)) or {}).get(slant) or {}
        return [saved.get(sign, rules.GOOD) for sign in signs_of(put)]

    def remember_marks(put, cards):
        """案の `order` から相性の印を作って控える。同じ品の組に控えがあれば、そちらを残す
        （入力文を変えて案を出し直しても、相性は変わらない）。"""
        key = marks_key(put)
        saved = store["marks"].setdefault(key, {})
        signs = signs_of(put)
        for slant, card in cards.items():
            if slant not in saved:
                saved[slant] = dict(zip(signs, rules.marks_of(card.get("order"), len(signs))))
        # 案の控えに残っている品の組の印は捨てない（案だけ残って印が消えると、同じ案の相性が ○ に変わる）
        live = {combo_key[:2] for combo_key in store["ideas"]} | {key}
        for old in [k for k in store["marks"] if k not in live]:
            if len(store["marks"]) <= IDEA_CACHE:
                break
            store["marks"].pop(old)

    def ranges_for(app, put, item_type, slant, rarity, rates):
        """案1つの見込み `{v_lo, v_hi, mat, top, lift, stat}`（`mat` は素材のレベル、`top` は到達点）。出せなければ None。

        `rates` は相性の割合の `(下, 上)`（案を出す前は付き方の幅、出した後はその案の割合を2つ）。
        `stat` は装備のときの `{label, lo, hi, now}`（攻撃力・防御力の見込みと、同じ種類の土台の今の値）。
        """
        values = values_of(put)
        top = reach_of(app)
        if top is None or not [v for v in values if v is not None]:
            return None
        level = rules.material_level(values, top)
        tool = put["tool"][1] if put["tool"] else None
        lift = rules.tool_lift((tool or {}).get("value"), level, config()) if tool else 0
        v_lo, v_hi = rules.gain_range(level, top, rates[0], rates[1], slant, lift)
        # `mat` は丸めない（左の欄の数・帯の白い線・熟練の判定で同じ数を使う）
        out = {"v_lo": v_lo, "v_hi": v_hi, "lift": lift, "mat": level, "top": top, "stat": None}
        if rules.is_equipment(item_type):
            stat = rules.stat_range(spec_samples(v_lo), spec_samples(v_hi), rarity)
            if stat is not None:
                label = rules.stat_label(item_type)
                base = put["base"][1] if put["base"] else None
                now = None
                if base and base.get("item_type") == item_type:
                    # 品に在る綴りから読む（英語の世界の品は `Attack` / `Defense`。TECH.md §3.3.40）
                    now = rules.number(items.attr_get(base.get("attributes") or {}, label), None)
                out["stat"] = {"label": label, "lo": stat[0], "hi": stat[1],
                               "now": int(round(now)) if now is not None else None}
        return out

    def scale_of(rows):
        """帯の目盛りの下と上。素材のレベルと到達点と、帯の両端がみな入る。"""
        marks = [n for row in rows for n in (row["lo"], row["hi"], row["mat"], row["top"])]
        span = max(1, max(marks) - min(marks))
        return min(marks) - span * 0.08, max(marks) + span * 0.08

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

    def card_models(app, put):
        cards = view["cards"] or {}
        base = put["base"][1] if put["base"] else None
        material_rarities = [info.get("rarity") for _k, info in put["materials"]]
        values = values_of(put)
        keys = [key for key, _info in entries_of(put)]
        rows = []
        for slant in rules.SLANTS:
            card = cards.get(slant)
            if card is None:
                continue
            rarity = rules.card_rarity(slant, (base or {}).get("rarity"), material_rarities, config())
            marks = marks_for(put, slant)
            rate = rules.rate_of(marks, values)
            found = ranges_for(app, put, card["item_type"], slant, rarity, (rate, rate))
            kinds = {base.get("item_type")} if base else {info.get("item_type") for _k, info in put["materials"]}
            changed = card["item_type"] not in kinds
            extra = card.get("byproduct") or {}
            row = {"key": slant, "slant": t(rules.SLANT_NAMES[slant]), "changed": changed, "name": card["name"],
                   "type": type_name(card["item_type"]),
                   "kind": kind_text(rarity, card["item_type"]), "method": card.get("method") or "",
                   "left": extra.get("name") or "", "left_image": extra.get("image"),
                   "button": t(MAKE_LABEL), "enabled": found is not None and not view["making"],
                   "reason": t(MAKE_WAIT) if view["making"] else t(REASON_NO_RANGE), "lo": None,
                   "rarity": rarity, "image": card.get("image"), "marks": marks,
                   "marks_by_key": dict(zip(keys, marks)),
                   "description": card.get("description") or "", "range_text": "", "stat_text": ""}
            row["w"], row["h"] = rules.cells_of(card["item_type"], card["sub_type"])
            if found is not None:
                row.update({"lo": found["v_lo"], "hi": found["v_hi"], "mat": found["mat"], "top": found["top"],
                            "label": t(rules.VALUE_LABEL),
                            "range_text": t(RANGE_TEXT, lo=found["v_lo"], hi=found["v_hi"])})
                stat = found["stat"]
                if stat:
                    row["range_text"] = t(RANGE_TEXT, lo=stat["lo"], hi=stat["hi"])
                    row["stat_text"] = stat_text(stat)
            rows.append(row)
        if rows and view["chosen"] not in [row["key"] for row in rows]:
            view["chosen"] = rows[0]["key"]
        for row in rows:
            row["chosen"] = row["key"] == view["chosen"]
        ranged = [row for row in rows if row.get("lo") is not None]
        if ranged:
            scale = scale_of(ranged)
            for row in ranged:
                row["scale_lo"], row["scale_hi"] = scale
        return rows

    def forecast_model(app, put):
        """案を出す前の、方向ごとの価値の見込みの帯。相性が分からないので、印の付き方の下から上までの幅で出す。"""
        values = values_of(put)
        if not [v for v in values if v is not None]:
            return None
        base = put["base"][1] if put["base"] else None
        material_rarities = [info.get("rarity") for _k, info in put["materials"]]
        rates = rules.rate_bounds(values)
        rows = []
        for slant in rules.slants_for(rules.card_count(ability(app, "dex"), ability(app, "int"), config())):
            rarity = rules.card_rarity(slant, (base or {}).get("rarity"), material_rarities, config())
            found = ranges_for(app, put, rules.MATERIAL, slant, rarity, rates)
            if found is None:
                return None
            rows.append({"name": t(rules.SLANT_NAMES[slant]), "rarity": rarity, "lo": found["v_lo"],
                         "hi": found["v_hi"], "mat": found["mat"], "top": found["top"]})
        scale = scale_of(rows)
        return {"label": t(rules.VALUE_LABEL), "rows": rows, "scale_lo": scale[0], "scale_hi": scale[1]}

    def build_model(app):
        inv = inventory(app)
        in_slots = slot_ids(app)
        worn = worn_ids(app)
        put = placed(app)
        busy = view["asking"] or view["making"]
        entries = entries_of(put)
        entry_values = values_of(put)
        top = reach_of(app)
        level = rules.material_level(entry_values, top)
        used = rules.shares(entry_values)
        share_rows = [{"name": info.get("name") or "", "price": rules.number(value, 0), "used": amount,
                       "top": bool(used) and amount == max(used)}
                      for (_key, info), value, amount in zip(entries, entry_values, used)]
        cards = card_models(app, put) if view["cards"] else []
        chosen = next((card for card in cards if card.get("chosen")), None)
        badges = chosen["marks_by_key"] if chosen and not view["result"] else {}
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
            value = value_of(info)
            stat = rules.stat_label(info.get("item_type"))
            now = (items.attr_get(info.get("attributes") or {}, stat) if rules.is_equipment(info.get("item_type"))
                   else None)
            parts = [type_name(info.get("item_type"))]
            if now is not None:
                parts.append("{} {}".format(i18n.game(stat), now))
            if value is not None:
                parts.append(t(VALUE_PART, value=int(round(value))))
            detail = {"name": info.get("name") or "", "rarity": info.get("rarity"), "kind": t(LIST_SEP).join(parts),
                      "description": info.get("description") or ""}
            if role is None and can_place and value is not None and ("base" in accepts or "material" in accepts):
                # 置いていない品を押したら、置いたときに素材のレベルがどう増えるかを薄い行で出す
                ghost = {"name": info.get("name") or "", "price": value,
                         "used": rules.shares(entry_values + [value])[-1],
                         "add": rules.added_by(entry_values, value, top)}

        def zone_item(key, info, spot):
            w, h = size_of(info)
            return {"key": key, "image": info.get("image_src"), "rarity": info.get("rarity"), "x": spot[0],
                    "y": spot[1], "w": w, "h": h, "accepts": [] if busy else accepts_of(put, key, info),
                    "selected": key == view["selected"], "badge": badges.get(key)}

        def zone_items(role, pairs):
            return [zone_item(key, info, spot) for (key, info), spot in zip(pairs, zone_spots(role, pairs))]

        zones = {
            "base": {"cells": rules.ZONES["base"], "items": zone_items("base", [put["base"]] if put["base"] else [])},
            "material": {"cells": rules.ZONES["material"], "slots": rules.MATERIAL_SLOTS,
                         "items": zone_items("material", put["materials"])},
            "tool": {"cells": rules.ZONES["tool"], "items": zone_items("tool", [put["tool"]] if put["tool"] else [])}}
        any_placed = bool(put["base"] or put["materials"])
        if view["asking"]:
            ask = {"text": t(ASK_LABEL), "enabled": False, "note": t(ASK_WAIT)}
        elif view["making"]:
            ask = {"text": t(ASK_LABEL), "enabled": False, "note": t(MAKE_WAIT)}
        else:
            ask = {"text": t(ASK_LABEL), "enabled": any_placed}
        subtitle = [(t(SUBTITLE, dex=int(ability(app, "dex")), int=int(ability(app, "int"))), None),
                    (STARS.format(stars=stars_of(app)), window.GOLD)]
        return {"subtitle": subtitle, "flow": (any_placed and not view["result"], bool(cards)),
                "grid": {"cols": GRID_COLS, "rows": GRID_ROWS, "cell": window.cell_px(), "items": grid_items},
                "zones": zones, "text": view["text"], "text_hint": t(TEXT_HINT), "editable": not busy,
                "forecast": forecast_model(app, put),
                # 作った後、次の品を置くまで（置くと `result` が消えて見込みの帯に替わる）
                "outcome": (view["result"] or {}).get("outcome"),
                "ask": ask, "cards": cards, "cards_note": t(CARDS_FAILED) if view["failed"] else "",
                "result": view["result"], "detail": detail,
                "shares": {"rows": share_rows, "total": level, "ghost": ghost}}

    # ------------------------------------------------------------ 画面の開け閉め
    def reset_view():
        """開くたびに置いた品と案を空にする。`asking`・`making` は残す（前に開いたときの案や生成の別スレッドが
        まだ走っていれば、終わったときにその処理が戻す。ここで戻すと、同じ素材でもう一度作れてしまう）。"""
        if store.get("spec_table") is False:
            store["spec_table"] = None           # 前に作れなかった武器の強さの表を、開き直したときに試し直す
        view.update({"base": None, "materials": [], "tool": None, "text": "", "cards": None,
                     "failed": False, "result": None, "spec": {},
                     "chosen": None, "selected": None, "spots": {}})

    def remember_window(app, on_dismiss):
        win = window.BenchWindow(app, build_model(app), on_select=select, on_drop=drop, on_text=set_text,
                                 on_ask=ask_ideas, on_make=make, on_again=again, on_choose=choose,
                                 on_hover=hover_box, on_dismiss=on_dismiss, title=t(TITLE), write=write)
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
        if found:
            remember_marks(put, found)
        view["cards"] = dict(found) if found else None
        view["failed"] = False
        view["result"] = None

    def select(key):
        """品を押した。左の下の「品の詳細」に出す品を替える。"""
        if key == view["selected"]:
            return
        view["selected"] = key
        refresh_window()

    def drop(key, role, cell=None):
        """品を置き場へ置いた（`role` は `base`・`material`・`tool`）。None なら置き場から戻した。

        `cell` は離したマス (列, 上からの段)。品はそのマスに置く（はみ出す分は寄せる）。素材の置き場で先の品と
        重なるなら置かない（ゲームの所持品と同じく元へ戻る）。`cell` が無ければ上の段の左から空きに置く。
        同じ置き場の中で運んだら、位置だけ替える。土台と道具に先の品があれば入れ替わる（先の品は所持品へ戻る）。
        置けない置き場なら何もしない。
        """
        app = ui.find_app()
        if app is None or view["asking"] or view["making"]:
            return
        was = role_of(key)
        if role is None and was is None:
            return
        spot = None
        if role is not None:
            put = placed(app)
            item = inventory(app).get(key)
            info = info_of(item) if item is not None else None
            if info is None or id(item) in (worn_ids(app) | slot_ids(app)) or role not in accepts_of(put, key, info):
                return
            # 土台と道具は1つだけなので、先の品と入れ替わる（重なりを見ない）
            others = [(k, i) for k, i in put["materials"] if k != key] if role == "material" else []
            spot = spot_for(role, others, info, cell)
            if spot is None:
                write("drop: {} no room at {} in {}".format(key, cell, role))
                return
            if was == role and view["spots"].get(key) == spot:
                return
        moved = was != role
        if moved:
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
        if spot is None:
            view["spots"].pop(key, None)
        else:
            view["spots"][key] = spot
        write("drop: {} {} -> {} at {}".format(key, was, role, spot))
        if moved:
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
        """案の行を押した。下の欄に出す案を替える。画面は変わる所だけ替え、替えられなければ全部を描き直す。"""
        if view["making"] or slant == view["chosen"]:
            return
        view["chosen"] = slant
        win = store.get("bench_window")
        app = ui.find_app()
        if win is None or app is None or store.get("window") is None:
            return
        if view["result"] or not view["cards"] or not win.choose(card_models(app, placed(app))):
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
        fields["use_order"] = (typing.List[int], ...)
        # 上限の無い配列は、grammar で縛る経路（内蔵の llama.cpp と OpenAI 互換サーバー）でモデルが書き足し続けることがある
        # （139・339 と同じ穴）。その経路でだけ、置ける品の数を件数の上限に付ける
        field = getattr(sys.modules.get("pydantic"), "Field", None)
        annotated = getattr(typing, "Annotated", None)
        try:
            grammar = llm.is_grammar_runtime()
        except Exception:
            ctx.log_exc("craft: cannot tell the LLM runtime")
            grammar = False
        if grammar and callable(field) and annotated is not None:
            fields["use_order"] = (annotated[typing.List[int], field(max_length=ORDER_LIMIT)], ...)
        card = llm.create_structure(ctx, "CraftOverhaulIdea", fields, label="craft")
        if card is None:
            return None
        return llm.create_structure(ctx, "CraftOverhaulIdeas", {"candidates": (typing.List[card], ...)},
                                    label="craft")

    def item_line(role, info, no=None):
        head = "'no': {}, ".format(no) if no is not None else ""
        return "- {{{}'role': '{}', 'name': '{}', 'item_type': '{}', 'description': '{}', 'rarity': '{}'}}".format(
            head, ROLE_NAMES[role], info.get("name") or "", info.get("item_type") or "",
            # 品の説明は材料なので切らない（TECH.md §5.3 の「材料は全文」）
            frames.short(str(info.get("description") or ""), None), rules.rarity_of(info.get("rarity")))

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
            remember_marks(put, found)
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
        # 番号は `entries_of` の順（土台、素材）。案の use_order はこの番号で返る
        lines = [item_line("base" if base and index == 0 else "material", info, index + 1)
                 for index, (_k, info) in enumerate(entries_of(put))] + \
            ([item_line("tool", put["tool"][1])] if put["tool"] else [])
        system = idea_prompt(
            slants="\n".join("- {}: {}".format(name, rules.SLANT_BRIEFS[name]) for name in slants),
            slant_names="・".join(slants),
            types="\n".join("  - {}: {}".format(name, " / ".join(subs)) for name, subs in items.ITEM_TYPES.items()),
            material_types=" / ".join(items.ITEM_TYPES.get(rules.MATERIAL, ())))
        text = view["text"].strip() or NO_TEXT
        request = IDEA_REQUEST.format(items="\n".join(lines), text=frames.short(text, request_text_limit()))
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
                # プロンプトは日本語のまま、出力の言語の指示を足す（日本語の世界では何も足さない。TECH.md §5.3）
                raw = llm.ask(ctx, IDEA_MANAGER, llm.add_language_rule([{"role": "system", "content": system},
                                                                        {"role": "user", "content": request}]),
                              timeout=LLM_TIMEOUT, structure=structure, label="craft", write=write)
                cards = rules.tidy_candidates(raw, slants, items.ITEM_TYPES, base_kind, materials_only,
                                              cuts=idea_cuts())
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
                    remember_marks(placed(app_now), cards)
                    view["cards"] = dict(cards)
                else:
                    view["failed"] = True
                write("ideas: {}".format(", ".join("{}={}({}) order {}".format(
                    s, c["name"], c["item_type"], c.get("order")) for s, c in cards.items()) or "none"))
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
        base = put["base"][1] if put["base"] else None
        rarity = rules.card_rarity(slant, (base or {}).get("rarity"),
                                   [info.get("rarity") for _k, info in put["materials"]], config())
        marks = marks_for(put, slant)
        rate = rules.rate_of(marks, values_of(put))
        found = ranges_for(app, put, card["item_type"], slant, rarity, (rate, rate))
        maker = getattr(app, "generate_item_from_item_data", None)
        if found is None or not callable(maker):
            write("WARN make: no range or no maker for {!r}".format(card["name"]))
            return
        value = rules.pick_value(found["v_lo"], found["v_hi"], store["rng"].random())
        left_value = None
        if card.get("byproduct"):
            # 残る物の価値は、できる品と同じ価値の素材の値段の 1/5（できる品の種別の表では引かない。`rules.byproduct_value`）
            left_value = rules.byproduct_value(value, price_of_value, level_of_price)
        used = ([put["base"][0]] if put["base"] else []) + [key for key, _info in put["materials"]]
        inv_now = inventory(app)
        used_items = {key: inv_now.get(key) for key in used}
        plan = {"card": dict(card), "slant": slant, "rarity": rarity, "value": value, "left_value": left_value,
                "used": used, "used_items": used_items, "range": (found["v_lo"], found["v_hi"]),
                "mat": found["mat"], "top": found["top"]}
        view["making"] = True
        refresh_window()
        write("make: {!r} {} value {} ({}..{}) rarity {} level {:.2f} reach {} marks {} rate {:.2f} lift {}".format(
            card["name"], slant, value, found["v_lo"], found["v_hi"], rarity, found["mat"], found["top"],
            "".join(marks), rate, found["lift"]))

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

    def advance_skill(app, plan):
        """作った後の熟練。伸びが出た回は1つ進み、出ない回は何回かに1回だけ進む。右の欄に出す中身を返す。"""
        try:
            with worlds.lock:
                key, record = skill_of(app)
                if key is None:
                    write("WARN skill: the world is unknown; not counted")
                    return None
                before = rules.stars_of(rules.skill_count(record))
                rules.skill_after(record, plan["value"] > plan["mat"])
                worlds.save(key)
            count = rules.skill_count(record)
            stars = rules.stars_of(count)
            left = rules.to_next(count)
            done, need = rules.skill_progress(count)
            rose = stars > before
            top = reach_of(app)
            write("skill: count {} idle {} stars {} -> {} reach {} -> {}".format(
                count, record.get("idle"), before, stars, plan["top"], top))
            # ★が上がった回は、上がった段の帯を満たして見せる（次の段の 0 回目の帯にしない）
            return {"stars": STARS.format(stars=stars), "rose": rose,
                    "done": 1 if rose else done, "need": 1 if rose else need,
                    "note": "" if rose or left is None else t(SKILL_NEXT, count=left),
                    "top": (plan["top"], top) if top is not None and top != plan["top"] else None}
        except Exception:
            ctx.log_exc("craft: cannot advance the skill")
            return None

    def finish(app, plan, made, left):
        """品ができた後（メインスレッド）。素材を外し、記録して、できた品を右の欄に出す。"""
        view["making"] = False
        card = plan["card"]
        if made is None:
            screen.say(app, t(FAILED))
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
            if not is_hidden_attribute(name):
                # 属性の鍵はゲームが自分の表で訳す語（ゲームの詳細の箱と同じ訳になる）
                rows.append((i18n.game(str(name)), str(value)))
        rows.append((t(rules.VALUE_LABEL), str(info.get("value"))))
        made_key = next((key for key, value in inv.items() if value is made), None)
        skill = advance_skill(app, plan)
        # 中の列に残す、選んだ案の見込みの帯と、できた価値（幅のどこに落ちたか）
        lo, hi = plan["range"]
        made_value = rules.number(info.get("value"), plan["value"])
        row = {"name": t(rules.SLANT_NAMES[plan["slant"]]), "rarity": plan["rarity"], "lo": lo, "hi": hi,
               "mat": plan["mat"], "top": plan["top"], "made": made_value}
        scale = scale_of([row])
        outcome = {"label": t(rules.VALUE_LABEL), "rows": [row], "scale_lo": scale[0], "scale_hi": scale[1]}
        view.update({"base": None, "materials": [], "cards": None, "failed": False, "selected": made_key,
                     "result": {"name": info.get("name") or card["name"], "image": info.get("image_src"),
                                "key": made_key, "left": (left_info or {}).get("name") or "",
                                "left_image": (left_info or {}).get("image_src"),
                                "rarity": info.get("rarity"), "w": int(info.get("width_slots") or 1),
                                "h": int(info.get("height_slots") or 1),
                                "kind": kind_text(info.get("rarity"), info.get("item_type")),
                                "rows": rows, "description": info.get("description") or "",
                                "again": t(AGAIN_LABEL), "skill": skill, "outcome": outcome}})
        if left_info:
            screen.say(app, t(MADE_WITH, name=info.get("name") or card["name"], left=left_info.get("name") or ""))
        else:
            screen.say(app, t(MADE, name=info.get("name") or card["name"]))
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
