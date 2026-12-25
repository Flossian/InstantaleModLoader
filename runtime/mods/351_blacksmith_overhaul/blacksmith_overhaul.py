# -*- coding: utf-8 -*-
"""鍛冶屋の装備の強化を、主の腕前と打ち込みで仕上がりが決まる鍛え直しにする。

    [鍛冶屋の主との会話]  「装備の強化を」→ 素の強化の画面の代わりに「鍛冶場」の画面
                          （左: 所持品のグリッドと品の詳細 / 中: 品を載せた台・素材の受け皿・強化段階と鍛え方3つ
                          / 右: 主と仕上がりの見込み）
    「強化する」→ 打ち込みの帯（動く印を「打つ」で3回止める。「お任せで打つ」もある）
              → 仕上がりの帯と主の一言（LLM 1回）→「受け取る」

素の強化の実測と、この MOD の数の決まりは GAME.md §2.13.4・`rules.py`。画面は `window.py`。

##### ゲームのどこに触るか

- 会話の「装備の強化を」（`EquipmentReinforcementStart`）を、窓口 `choices` の `replace` で自前のボタンに差し替える。
  ゲームの強化のクラスは呼ばない
- 主の返事が `upgrade_response` のときは、ゲームが強化のクラスを直に動かす（GAME.md §2.13.4）。
  クラスは通し、素の強化のウィンドウを開く `toggle_reinforcement_inventory_window` だけを鍛冶場に替える
- 攻撃力・防御力はゲームの `get_weapon_spec`、値段はゲームの `get_equipment_price` から作る
- 品の `attributes` の攻撃力・防御力と、`value`・`upgrade_level` を書く（素の強化と同じ欄。セーブに残る）。
  値段の欄（`売価` / `買価`）は素の強化と同じく外す
- 主の好感度はローダの `npcs.set_affinity`、所持金は `ui.add_gold`、暦は進めない
- 鍛えた記録は `state\\blacksmith_overhaul_play\\<世界>×<主人公>.json`、主の得意は `state\\blacksmith_overhaul_world\\<世界>.json`

##### 画面の文の言語

画面に出る文は日本語の原文を `i18n.mark` で持ち、出す所で `t()` に通す（`lang/<言語>.json`。TECH.md §5.17）。
LLM へ送る文（`FAVORITE_PROMPT` / `FINISH_PROMPT` と、その中に埋める値）と、主人公の人生の記録（`RECORD_*`）は訳さない。
品の鍵（攻撃力・防御力）・控えに残る打ち込みの名前・主と店の既定の呼び名は原文のまま持ち、画面に出す所でだけ引く。
"""

import os
import random
import sys
import threading

from instantale_modloader import abilities, choices, equipment, frames, i18n, items, llm, npcs, panels, state as loader_state, ui

from . import rules, window

t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること。`tools/check_mods.py` が AST で突き合わせる）
STRIKE = True                  # 打ち込み（動く印を止める）を出す。切るといつもお任せで打つ
LEVEL_BONUS = 4                # 強化段階ごとの割増（%）
FAVORITE_BONUS = 5             # 主の得意な品の、幅の上端の割増（%）
CAREFUL_RATE = 150             # 丁寧に打つ値段（素の値段に対する %）
BOLD_SPREAD = 25               # 攻めて打つときに、幅を上下へ広げる割合（%）
MATERIAL_MAX = 30              # 素材で下限を押し上げる割合の上限（幅に対する %）
MATERIAL_FROM = 6              # この段からは素材が要る
AFFINITY_GAIN = 2              # 鍛えるたびに上がる主の好感度
FAVORITE_LLM = True            # 主の得意を LLM に選ばせる（切ると店の棚から決める）
FINISH_LINE = True             # 仕上がりの主の一言を LLM に書かせる（切ると決まった一言）

# ---- 文（ゲーム画面の文は常体。原文に印を付けて持ち、出す所で t() に通す）
BUTTON_TEXT = i18n.mark("装備の強化を")
STRIKE_LABEL = i18n.mark("打つ")
AUTO_LABEL = i18n.mark("お任せで打つ")
RECEIVE_LABEL = i18n.mark("受け取る")
GRID_HINT = i18n.mark("+n は強化段階")
EMPTY_NOTE = i18n.mark("武器か防具を台へ運ぶと、鍛え方ごとの仕上がりの幅が出る")
REASON_PICK = i18n.mark("品を選ぶ")
REASON_CAP = i18n.mark("これ以上は鍛えられない")
REASON_MATERIAL = i18n.mark("素材が要る")
REASON_GOLD = i18n.mark("所持金が足りない")
REASON_POINTLESS = {rules.SAME_AS_NORMAL: i18n.mark("ふつうと同じ幅"), rules.FLAT: i18n.mark("伸びしろが無い")}
BACK_LABEL = i18n.mark("鍛え方を選び直す")
TITLE = i18n.mark("鍛冶場")
FORGE_LABEL = i18n.mark("強化する")
HEAD_COUNT = i18n.mark("この店で鍛えた品 {count}")
HEAD_GOLD = i18n.mark("所持金 {gold}")
HEAD_AFFINITY = i18n.mark("好感度 {affinity}　{discount}")
HEAD_DISCOUNT = i18n.mark("値引き {percent}%")
HEAD_NO_DISCOUNT = i18n.mark("値引きなし")
FURNACE_EMPTY = (i18n.mark("素材をここへ運ぶ"), i18n.mark("{level}段目からは要る"))
#: 先頭は素材の名前そのもの（訳さない）。
FURNACE_FILLED = ("{name}", i18n.mark("下限を幅の{percent}%上げる"), i18n.mark("使うとなくなる"))
STRIKE_TEXT = {"会心": i18n.mark("カン！会心の一打。"), "良": i18n.mark("カン、良い一打。"),
               "並": i18n.mark("コン、並の一打。"), "鈍": i18n.mark("ゴツ、鈍い一打。"),
               rules.AUTO_NAME: i18n.mark("主に任せて打たせた。")}
SMITH_CHEER = {"会心": i18n.mark("いい音だ。……次も合わせろ"), "良": i18n.mark("悪くない。続けるぞ"),
               "並": i18n.mark("もう少し寄せろ"), "鈍": i18n.mark("外したな。次で取り返せ")}
SAY = i18n.mark("{name}:「{line}」")
DONE_UP = i18n.mark("{item}を鍛え直した。{stat}は{before}から{after}になった。")
DONE_SAME = i18n.mark("{item}を鍛え直した。{stat}は{before}のまま変わらなかった。")
DONE_DOWN = i18n.mark("{item}を鍛え直した。{stat}は{before}から{after}に下がった。")
PAID = i18n.mark("代金{fee}Gを支払った。")
MATERIAL_USED = i18n.mark("{name}を素材に使った。")
AFFINITY_UP = i18n.mark("{name}の好感度が上がった（{before} → {after}）。")
NO_GOLD = i18n.mark("代金が足りない。")
GONE = i18n.mark("鍛える品が持ち物に見当たらない。")
STALE = i18n.mark("{item}の様子が打ち始めと変わっていたので、打つのをやめた。")
MATERIAL_GONE = i18n.mark("素材が持ち物に見当たらない。")
FINISH_FALLBACK = {"up": i18n.mark("いい仕上がりだ。大事に使え"),
                   "same": i18n.mark("これ以上は鉄が応えなかった。悪く思うな"),
                   "down": i18n.mark("……攻めすぎたな。次はもっと合わせろ")}
# 主人公の人生の記録（セーブに残り、ゲームが訳さずに LLM へ渡す）。画面の文ではないので `t()` に通さず、世界の言語の文を書く
# （`record_texts`。ローダの `npcs.add_life_record`）。前の版は英語の世界にも日本語の文を書いていた。
RECORD_MARK = "〈鍛冶の記録〉"
RECORD_TEXT = "{player}は{area}の{place}で{item}を鍛え直した（{stat} {before}→{after}）。"
#: 日本語でない世界の人生の記録の文と予備の呼び名（言語コード → 鍵 → 文）。表に無い言語は英語の文。
#: 店の呼び名と数の名前は世界の言語の形で埋める。鍛冶の記録の印はゲームの訳の表に無いので、349 の `〈Work log〉` に倣った英語。
RECORD_TEXTS = {"en": {
    "mark": "〈Smithing log〉",
    "text": "{player} reforged {item} at {place} in {area} ({stat} {before}→{after}).",
    "player": "the protagonist",
    "area": "this land",
}}
#: 主・店の名前が引けないときの呼び名。控えと LLM への文には原文のまま入り、画面に出す所でだけ `display_name()` で引く。
SMITH_FALLBACK = i18n.mark("鍛冶屋の主")
PLACE_FALLBACK = i18n.mark("鍛冶屋")
#: 画面の文の部品（品の種類・補正の並びの区切り、項目の間の空き）。
LIST_SEP = i18n.mark("・")
GAP = i18n.mark("　")
#: 打ち込みの画面の帯・仕上がりの帯・主の札の文。
STRIKE_COUNT = i18n.mark("{zone}{count}")
STRIKE_BAND_SUB = i18n.mark("強化段階 {before} → {after}　{way}　{stat} {lo}〜{hi}")
STRIKE_BAND_RIGHT = i18n.mark("打ち込み {count} / {total}　印の速さ {speed}（器用 {dex}）")
FINISH_SUB = i18n.mark("強化段階 {level} / {cap}")
FINISH_RIGHT = i18n.mark("{stat} {before} → {after}（{sign}{diff}）")
FINISH_RIGHT2 = i18n.mark("打ち込み {strikes}　{price}")

FAVORITE_PROMPT = (
    "次の鍛冶屋の主が最も得意とする品の種類を、候補から1つだけ選び、favorite に候補の呼び名をそのまま書く。\n"
    "候補: {names}\n\n名前: {owner}\n職業: {job}\n人物像: {profile}\n店: {place}　{description}")
FINISH_PROMPT = (
    "あなたは鍛冶屋の主「{owner}」として、たった今の仕事の後の一言だけを書く。\n"
    "職業: {job}\n性格: {personality}\n口調: {speech}\n人物像: {profile}\n\n"
    "状況: {player}が持ち込んだ{item}を、{player}に槌を合わせさせて鍛え直した。"
    "打ち込みは{strikes}。{stat}は{change}。\n\n"
    "決まり: 台詞だけを1〜2文、{limit}字以内で書く。鍵括弧・名前・地の文・数字は書かない。")
#: 主の一言の、プロンプトに書く字数の上限。言語ごとに持ち、`t.pick` で引く（表に無い言語は英語の値。TECH.md §5.17）。
#: 英語は、同じ1〜2文の台詞が英語で収まる長さとして、全角1字を英字2.5字と見積もった値。
#: 取り出した一言は物語欄にだけ出すので切らない。
FINISH_LIMITS = {"ja": 60, "en": 150}
#: 主の一言から剥がす括弧（日本語の鍵括弧と、英語の引用符）。
FINISH_QUOTES = "「」『』\"' “”"


def finish_limit(lang=None):
    """プロンプトの言語 `lang`（省けば今のプロンプトの言語）の、プロンプトに書く字数の上限。表に無い言語は英語の値。"""
    return t.pick(FINISH_LIMITS, _lang=lang or llm.prompt_language())


def record_texts(lang=None):
    """人生の記録の文の表（世界の言語 `lang`。省けば今の世界の言語）。日本語の世界は None（`RECORD_TEXT` の日本語の文）。

    表に無い言語は英語の文（TECH.md §5.17）。
    """
    lang = lang or i18n.context().world
    return None if lang == i18n.SOURCE_LANG else t.pick(RECORD_TEXTS, _lang=lang)


def clean_finish_line(raw, owner):
    """LLM の答えから主の一言を1行取り出す。名前の前置き・括弧・末尾の「。」を外す（長さは切らない）。無ければ None。"""
    if not isinstance(raw, str):
        return None
    for text in llm.strip_fence(raw).splitlines():
        text = text.strip()
        if owner and (text.startswith(owner + ":") or text.startswith(owner + "：")):
            text = text[len(owner) + 1:].strip()
        text = text.strip(FINISH_QUOTES).rstrip("。")
        if text:
            return text
    return None
LLM_TIMEOUT = 60

# ---- コード側の決まり
LOG_BASENAME = "blacksmith_overhaul.log"
PLAY_DIRNAME = "blacksmith_overhaul_play"
WORLD_DIRNAME = "blacksmith_overhaul_world"
STORE_ATTR = "_instantale_blacksmith_overhaul"
MARK = "mod_blacksmith_overhaul"
BLACKSMITH_TYPE = "blacksmith"
GAME_CLS = "EquipmentReinforcementStart"
#: 素の強化のウィンドウを開け閉めする関数。
GAME_WINDOW_TARGET = "__main__:InstantaleApp.toggle_reinforcement_inventory_window"
#: そのウィンドウの表示の辞書（HUD の属性。`{'TorF': True, …}`）。
GAME_WINDOW_DATA = "visible_reinforcement_inventory_data"
STRIKE_SCREEN = "strike"
FINISH_SCREEN = "finish"
GRID_COLS, GRID_ROWS = 4, 6
SPEC_SAMPLES = 24
FORGE_SOUND = "Assets/sounds/sounds/ui/拠点/鍛冶.wav"
HISTORY_LIMIT = 30

money = ui.money
coins = ui.rewrite_coins


def _store():
    """世代をまたぐ入れ物。プロセスに1つ。"""
    return loader_state.process_store(STORE_ATTR, {
        "play": None, "world": None, "rng": random.Random(), "window": None, "band": None, "band_model": None,
        "standing": None, "pending": set()})


def display_name(text, fallback):
    """既定の呼び名（原文）のときだけ画面の言語に引く。人名・店の名前はゲームの名前のまま出す。"""
    return t(fallback) if text == fallback else text


def game_window_shown(app):
    """素の強化のウィンドウが見えているか（`hud.visible_reinforcement_inventory_data['TorF']`。GAME.md §2.13.4）。

    `app.is_popup_window_opened` では見ない。ほかのウィンドウが後始末を通らずに消えると立ったまま残り
    （GAME.md §2.13.1）、開く操作を閉じる操作と取り違える。
    """
    data = frames.attr(ui.find_hud(app), GAME_WINDOW_DATA, None)
    return bool(data.get("TorF")) if isinstance(data, dict) else False


def image_of(character, key):
    """人物の絵のパス（`image_src` の `face` / `fullbody`）。描かれていない・ファイルが無いなら None。

    無いファイルを立ち絵に出すと、部品が白い四角になって背景を覆う。
    """
    src = getattr(character, "image_src", None)
    path = src.get(key) if isinstance(src, dict) else None
    return path if isinstance(path, str) and path.strip() and os.path.isfile(path) else None


def strike_words(names):
    """打ち込みの出来のまとめの画面の形（「会心2・良1」）。LLM へ渡す形は `rules.strike_summary`。"""
    return t(LIST_SEP).join(t(STRIKE_COUNT, zone=t(name), count=count)
                            for name, count in rules.strike_counts(names))


def _new_play():
    return {"items": {}}


def _new_world():
    return {"favorites": {}}


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    store = _store()
    if store["play"] is None:
        store["play"] = loader_state.WorldStore(ctx, PLAY_DIRNAME, default=_new_play, write=write)
        store["world"] = loader_state.WorldStore(ctx, WORLD_DIRNAME, default=_new_world, write=write)
    play = store["play"].rebind(ctx, write)
    worlds = store["world"].rebind(ctx, write)
    screen = ui.Screen(ctx, write, tag="forge", mark=MARK)
    save_soon = ui.saver(ctx, write, "forge")
    shown = panels.Toggle(store, key="window", log_exc=lambda text: ctx.log_exc("forge: " + text))
    band = window.Band(store, write=write)
    standing = window.Standing(store)
    state = {"owner": None}
    #: 画面を開いている間の状態（台に載せた品・受け皿の素材・左の下に詳細を出す品・主・幅の見本）。
    view = {"smith": None, "select": None, "furnace": None, "detail": None, "spec": {}}

    def config():
        return rules.Config(level_bonus=LEVEL_BONUS, favorite_bonus=FAVORITE_BONUS, bold_spread=BOLD_SPREAD,
                            material_max=MATERIAL_MAX, careful_rate=CAREFUL_RATE)

    def later(fn):
        try:
            from kivy.clock import Clock
            Clock.schedule_once(lambda _dt: screen.guarded(fn), 0)
        except Exception:
            fn()

    #: 鍛えている間に出す主の立ち絵。
    portrait = ui.Portrait(store, later)

    # ------------------------------------------------------------ 世界を読む
    def player_of(app):
        return getattr(app, "player", None) if app is not None else None

    def game_fn(name):
        return getattr(sys.modules.get("scripts.functions"), name, None)

    def spec_samples(value):
        """`get_weapon_spec(value)` の見本（同じ値でも1割ほど散る。GAME.md §2.13.2）。開いている間は使い回す。"""
        value = int(value)
        if value in view["spec"]:
            return view["spec"][value]
        fn = game_fn("get_weapon_spec")
        found = []
        if callable(fn):
            for _ in range(SPEC_SAMPLES):
                try:
                    found.append(fn(value))
                except Exception:
                    ctx.log_exc("forge: get_weapon_spec({}) failed".format(value))
                    break
        view["spec"][value] = found
        return found

    def equipment_price(value):
        fn = game_fn("get_equipment_price")
        try:
            return fn(int(value)) if callable(fn) else None
        except Exception:
            ctx.log_exc("forge: get_equipment_price({}) failed".format(value))
            return None

    def dexterity(app):
        """主人公の器用（装備や一時の強化の補正を足した値）。読めなければ 10。"""
        return rules.number(abilities.score(app, player_of(app), "dexterity"), 10)

    def inventory(app):
        return items.inventory_of(player_of(app)) or {}

    def equipped_ids(app):
        return equipment.worn_ids(player_of(app))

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

    def facility_key(app):
        return "{}:{}".format(ui.area_id_of(ui.current_area(app)), getattr(ui.current_facility(app), "id", ""))

    def smith_here(app):
        """いま居る鍛冶屋の主。鍛冶屋でなければ None。"""
        facility = ui.current_facility(app)
        if ui.facility_type_of(facility) != BLACKSMITH_TYPE:
            return None
        owner_id, owner = ui.facility_owner(app, facility)
        level = getattr(owner, "experience_level", None) if owner is not None else None
        # 主の人物が引けない（ロード直後は名簿がほぼ空。npcs.affinity_of の註）なら腕前は分からない。
        # 打てる段は素の上限のまま、画面には「不明」と出す
        stars = rules.stars_of(level) if frames.is_number(level) else None
        try:
            affinity = npcs.affinity_of(app, owner_id) if owner_id else None
        except Exception:
            affinity = None
        favorite = favorite_of(app, owner_id, owner, facility)
        return {"id": owner_id, "name": ui.character_name(app, owner_id, fallback=SMITH_FALLBACK) if owner_id
                else SMITH_FALLBACK, "level": level, "stars": stars,
                "cap": rules.cap_of(stars) if stars else rules.BASE_CAP,
                "affinity": int(affinity) if frames.is_number(affinity) else 0,
                "face": image_of(owner, "face"), "fullbody": image_of(owner, "fullbody"), "favorite": favorite,
                "facility": facility_key(app),
                "place": ui.facility_name(app, facility) or PLACE_FALLBACK}

    # ------------------------------------------------------------ 主の得意
    def favorite_of(app, owner_id, owner, facility):
        """得意（品の細分）。控えに無ければ別スレッドで LLM に頼み、その間は店の棚から決めた仮の答え。

        主の人物が引けないとき（ロード直後）と LLM が答えなかったときの仮の答えは控えに書かない
        （書くと以後ずっと仮の答えのままになる）。次に開いたときに決め直す。
        """
        key = loader_state.world_key(app)
        with worlds.lock:
            found = (worlds.load(key).get("favorites") or {}).get(str(owner_id))
        if found in rules.DETAIL_NAMES:
            return found
        stock = [((getattr(item, "attributes", None) or {}).get("item_detail"))
                 for item in (items.inventory_of(owner) or {}).values()] if owner is not None else []
        fallback = rules.fallback_favorite(owner_id, stock)
        if owner is None or not owner_id:
            write("favorite: {} -> {} (not saved: the owner is not loaded)".format(owner_id, fallback))
            return fallback
        if not FAVORITE_LLM:
            remember_favorite(key, owner_id, fallback, "stock")
            return fallback
        ask_favorite(app, key, owner_id, owner, facility, fallback)
        return fallback

    def remember_favorite(key, owner_id, detail, why):
        with worlds.lock:
            bucket = worlds.load(key)
            bucket.setdefault("favorites", {})[str(owner_id)] = detail
            worlds.save(key)
        write("favorite: {} -> {} ({})".format(owner_id, detail, why))

    def ask_favorite(app, key, owner_id, owner, facility, fallback):
        token = (key, str(owner_id))
        if token in store["pending"]:
            return
        structure = llm.create_structure(ctx, "ForgeFavorite", {"favorite": (str, ...)}, label="forge")

        def field(obj, name):
            # 人物と店の欄は材料なので切らない（TECH.md §5.3）
            value = getattr(obj, name, None)
            return frames.short(value.strip(), None) if isinstance(value, str) and value.strip() else "（不明）"
        prompt = FAVORITE_PROMPT.format(
            names="、".join(rules.DETAIL_NAMES.values()), owner=ui.character_name(app, owner_id, fallback=""),
            job=field(owner, "job"), profile=field(owner, "profile"),
            place=ui.facility_name(app, facility, limit=None) or PLACE_FALLBACK,
            description=field(facility, "description"))
        store["pending"].add(token)

        def run():
            detail = None
            try:
                raw = llm.ask(ctx, "mod_forge_favorite", [{"role": "user", "content": prompt}], timeout=LLM_TIMEOUT,
                              structure=structure, label="forge", write=write)
                detail = rules.normalize_favorite((llm.as_dict(raw) or {}).get("favorite") if raw is not None
                                                  else None)
            except Exception:
                ctx.log_exc("forge: favorite request failed")
            finally:
                store["pending"].discard(token)
            if detail:
                remember_favorite(key, owner_id, detail, "llm")
            else:
                write("favorite: {} -> {} (not saved: the LLM gave no answer)".format(owner_id, fallback))
            if view.get("smith") and view["smith"].get("id") == owner_id:
                view["smith"]["favorite"] = detail or fallback
                later(refresh_window)

        threading.Thread(target=run, name="forge_favorite", daemon=True).start()

    # ------------------------------------------------------------ 画面の中身
    def ledger(app):
        key = play.playthrough(app)
        return key, play.load(key)

    def preview(app, info, smith, material_value=0):
        """選んだ品の鍛え方ごとの幅と値段。`[{way, lo, hi, price, ...}]`。"""
        cfg = config()
        level = rules.level_of(info)
        new_level = level + 1
        stat = rules.stat_key(info.get("item_type"))
        attributes = info.get("attributes") or {}
        now = int(round(rules.number(rules.stat_value(attributes, stat), 0)))
        value = int(rules.number(info.get("value"), 1))
        favorite = attributes.get("item_detail") == smith.get("favorite")
        base = rules.base_range(spec_samples(value + 1), info.get("rarity"), new_level, favorite, cfg)
        if base is None:
            return []
        pct = rules.material_percent(material_value, value, cfg) if material_value else 0
        price_base = equipment_price(value)
        if price_base is None:
            price_base = value * 30
        ranges = {way: rules.way_range(base, now, way, cfg, material=pct) for way in rules.WAYS}
        out = []
        for way in rules.WAYS:
            lo, hi = ranges[way]
            out.append({"way": way, "lo": lo, "hi": hi, "now": now, "material": pct,
                        "note": rules.way_note(way, lo, hi, now), "pointless": rules.pointless(way, ranges, now),
                        "price": rules.price_of(price_base, way, smith.get("affinity"), cfg.careful_rate)})
        return out

    def blocked(row, level, cap, has_material, gold):
        """その鍛え方を押せない理由。押せるなら None（画面のボタンと、押された後の確かめの両方で使う）。"""
        if level >= cap:
            return REASON_CAP
        if level + 1 >= MATERIAL_FROM and not has_material:
            return REASON_MATERIAL
        if row.get("pointless"):
            return REASON_POINTLESS[row["pointless"]]
        if gold is not None and gold < row["price"]:
            return REASON_GOLD
        return None

    def placed_items(inv, in_slots):
        """所持品のグリッドの並び `[(鍵, 品, 辞書, x, y, 幅, 高さ)]`（y は下から）。

        持ち物の `grid_pos` は、ゲームが所持品の画面を組むまで古いまま残ることがある（重なった品・置けない品は
        ゲームが上の段の左から空きを探して置き直し、その位置を `grid_pos` に書く。2026-11-28 の実機）。
        同じ置き方をして、置き直した品は `grid_pos` に書き戻す（次にゲームの画面を開いても同じ並びになる）。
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
        for key, item in inv.items():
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
                write("grid: placed {!r} at {} (was {})".format(info.get("name"), list(spot), info.get("grid_pos")))
            except Exception:
                ctx.log_exc("forge: cannot write grid_pos")
            out.append((key, item, info, spot[0], spot[1], w, h))
        return out

    def detail_model(info, worn):
        """台に載せていない品の詳細（左の下）。鍛えた後の数は出さず、今の数と説明だけ。"""
        attributes = info.get("attributes") or {}
        sub = []
        kind = rules.DETAIL_NAMES.get(attributes.get("item_detail"))
        if kind:
            sub.append((t(kind) + t(GAP), "dim"))
        if info.get("item_type") == "material":
            sub.append((t("素材") + t(GAP), "dim"))
        sub.append((rules.rarity_of(info.get("rarity")), "dim"))
        if worn:
            sub.append((t(GAP) + t("装備中"), "dim"))
        rows = []
        if rules.forgeable(info):
            stat = rules.stat_key(info.get("item_type"))
            rows.append((t(stat), [(str(int(round(rules.number(rules.stat_value(attributes, stat), 0)))), "text")]))
        rows.append((t("価値"), [(str(int(rules.number(info.get("value"), 0))), "text")]))
        bonus = rules.bonus_rows(attributes)
        if bonus:
            # 補正の行の中身（「器用 +4」）は品の鍵と値のまま
            rows.append((t("補正"), [(t(LIST_SEP).join(bonus), "text")]))
        description = info.get("description")
        return {"name": info.get("name") or "", "sub": sub, "rows": rows,
                "desc": description.strip() if isinstance(description, str) else ""}

    def build_model(app):
        smith = view["smith"] or {}
        inv = inventory(app)
        equipped = equipped_ids(app)
        in_slots = slot_ids(app)
        selected_key, furnace_key = view.get("select"), view.get("furnace")
        grid_items = []
        selected_info = None
        selected_item = None
        detail_key = view.get("detail")
        detail = None
        for key, item, info, x, y, w, h in placed_items(inv, in_slots):
            material = info.get("item_type") == "material"
            forgeable = rules.forgeable(info)
            # 前の版が英語の世界の品に書き足した原文の鍵を、鍛冶場に並べるときに片付ける（`rules.tidy_stat`）
            if forgeable and rules.tidy_stat(getattr(item, "attributes", None), rules.stat_key(info.get("item_type"))):
                write("tidy: merged the source-language stat key of {!r}".format(info.get("name")))
            accepts = ["stage"] if forgeable else (["furnace"] if material else [])
            frame = "gold" if key == selected_key else ("material" if key == furnace_key else None)
            grid_items.append({"key": key, "image": info.get("image_src"), "rarity": info.get("rarity"),
                               "x": x, "y": y, "w": w, "h": h, "plus": rules.level_of(info) or None,
                               "frame": frame, "material": material, "accepts": accepts,
                               "dim": not (forgeable or material)})
            if key == selected_key:
                selected_info, selected_item = info, item
            if key == detail_key and key != selected_key:
                detail = detail_model(info, id(item) in equipped)
        furnace_info = info_of(inv.get(furnace_key)) if furnace_key in inv else None
        if furnace_key and furnace_info is None:
            view["furnace"] = None
        material_value = rules.number((furnace_info or {}).get("value"), 0)
        ways, selected, stat_label = [], None, "攻撃力"
        cap = smith.get("cap") or rules.BASE_CAP
        stage = {"level": 0, "cap": cap, "limit": max(cap, 7), "material_from": MATERIAL_FROM}
        if selected_info is not None and rules.forgeable(selected_info):
            stat_label = rules.stat_key(selected_info.get("item_type"))
            level = rules.level_of(selected_info)
            attributes = selected_info.get("attributes") or {}
            rarity = rules.rarity_of(selected_info.get("rarity"))
            sub = []
            kind = rules.DETAIL_NAMES.get(attributes.get("item_detail"))
            if kind:
                sub.append((t(kind) + t(GAP), "dim"))
            sub.append(("{} ×{:g}".format(rarity, rules.RARITY_MULT[rarity]), "dim"))
            if attributes.get("item_detail") == smith.get("favorite"):
                sub.append((t(GAP) + t("得意な品"), "gold"))
            if id(selected_item) in equipped:
                sub.append((t(GAP) + t("装備中"), "dim"))
            value = int(rules.number(selected_info.get("value"), 1))
            now = int(round(rules.number(rules.stat_value(attributes, stat_label), 0)))
            bonus = rules.bonus_rows(attributes)
            description = selected_info.get("description")
            selected = {"name": selected_info.get("name") or "", "sub": sub,
                        "rows": [(t(stat_label), [(str(now), "text")]),
                                 (t("価値"), [("{} → ".format(value), "text"), (str(value + 1), "plus")]),
                                 (t("補正"), [(t("{bonus}（変わらない）", bonus=t(LIST_SEP).join(bonus)), "text")]
                                  if bonus else [(t("なし"), "dim")])],
                        "desc": description.strip() if isinstance(description, str) else ""}
            stage.update({"key": selected_key, "image": selected_info.get("image_src"),
                          "rarity": selected_info.get("rarity"),
                          "w": int(selected_info.get("width_slots") or 1),
                          "h": int(selected_info.get("height_slots") or 1), "level": level})
            rows = preview(app, selected_info, smith, material_value)
            gold = ui.gold_of(app)
            scale = [r["lo"] for r in rows] + [r["hi"] for r in rows] + [now]
            span = max(1, max(scale) - min(scale))
            for row in rows:
                reason = blocked(row, level, cap, bool(furnace_info), gold)
                ways.append({"way": row["way"], "name": t(rules.WAY_NAMES[row["way"]]),
                             "note": t(row["note"]), "lo": row["lo"], "hi": row["hi"],
                             "now": row["now"], "scale_lo": min(scale) - span * 0.08,
                             "scale_hi": max(scale) + span * 0.08, "value": (value, value + 1),
                             "button": t(FORGE_LABEL), "price_text": coins("{}G".format(money(row["price"]))),
                             "enabled": reason is None, "reason": t(reason)})
        else:
            for way in rules.WAYS:
                ways.append({"way": way, "name": t(rules.WAY_NAMES[way]), "note": t(rules.WAY_NOTES[way]),
                             "lo": None, "button": t(FORGE_LABEL), "enabled": False, "reason": t(REASON_PICK)})
        if furnace_info:
            pct = rules.material_percent(material_value, (selected_info or {}).get("value") or material_value,
                                         config())
            notes = [(FURNACE_FILLED[0].format(name=furnace_info.get("name") or ""), "text"),
                     (t(FURNACE_FILLED[1], percent=pct), "plus"), (t(FURNACE_FILLED[2]), "dim")]
            furnace = {"key": furnace_key, "image": furnace_info.get("image_src"), "rarity": furnace_info.get("rarity"),
                       "name": furnace_info.get("name"), "notes": notes}
        else:
            furnace = {"notes": [(t(FURNACE_EMPTY[0]), "dim"), (t(FURNACE_EMPTY[1], level=MATERIAL_FROM), "dim")]}
        smith_view = smith_model(app, smith)
        gold = ui.gold_of(app)
        affinity = smith.get("affinity") or 0
        discount = rules.discount_percent(affinity)
        discount_text = t(HEAD_DISCOUNT, percent=discount) if discount else t(HEAD_NO_DISCOUNT)
        head = [[(display_name(smith.get("place") or PLACE_FALLBACK, PLACE_FALLBACK), "dim"),
                 (t(HEAD_COUNT, count=smith_view["count"]), "text")],
                [(t(HEAD_AFFINITY, affinity=affinity, discount=discount_text), "gold")]]
        if gold is not None:
            head[1].insert(0, (t(HEAD_GOLD, gold=coins("{}G".format(money(gold)))), "text"))
        return {"title": t(TITLE), "head": head, "grid_hint": t(GRID_HINT), "empty_note": t(EMPTY_NOTE),
                "auto": auto_model(ways) if STRIKE else None,
                "grid": {"cols": GRID_COLS, "rows": GRID_ROWS, "cell": panels.cell_px(), "items": grid_items},
                "selected": detail or selected, "stage": stage, "furnace": furnace, "ways": ways,
                "stat_label": t(stat_label),
                "outlook_way": rules.NORMAL, "smith": smith_view}

    def auto_model(ways):
        """右上の「お任せで打つ」。ふつうに打つが押せるときだけ押せる。"""
        normal = next((w for w in ways if w.get("way") == rules.NORMAL), None)
        return {"text": t(AUTO_LABEL), "enabled": bool(normal and normal.get("enabled"))}

    def smith_model(app, smith):
        stars = int(smith["stars"]) if smith.get("stars") else None
        affinity = smith.get("affinity") or 0
        discount = rules.discount_percent(affinity)
        kind = rules.DETAIL_NAMES.get(smith.get("favorite"))
        favorite = t(kind) if kind else "—"
        rows = [(t("得意"), [(t("{kind}　上端 +{percent}%", kind=favorite, percent=FAVORITE_BONUS), "text")]),
                (t("打てる段"), [(t("{cap}段まで（腕前 {skill}）", cap=smith.get("cap") or rules.BASE_CAP,
                                    skill="★{}".format(stars) if stars else t("不明")), "text")])]
        nxt = rules.next_discount(affinity)
        if nxt is not None:
            rows.append((t("値引き"), [(t("好感度 {affinity} で {percent}%", affinity=nxt[0], percent=nxt[1]),
                                        "gold")]))
        else:
            rows.append((t("値引き"), [("{}%".format(discount), "gold")]))
        history = []
        with play.lock:
            _key, bucket = ledger(app)
            records = [r for r in (bucket.get("items") or {}).values()
                       if isinstance(r, dict) and r.get("facility") == smith.get("facility")]
        for record in sorted(records, key=lambda r: -int(rules.number(r.get("day"), 0)))[:8]:
            # 記録の stat は品の鍵（原文）のまま控えにある
            history.append((record.get("name") or "", "+{}".format(record.get("level") or 0),
                            "{} {} → {}".format(t(record.get("stat") or ""), record.get("first"), record.get("now"))))
        level = smith.get("level")
        return {"name": display_name(smith.get("name"), SMITH_FALLBACK), "face": smith.get("face"),
                "fullbody": smith.get("fullbody"),
                "stars_text": "★" * stars + "☆" * (5 - stars) if stars else t("腕前 不明"),
                "level_text": "Lv {}".format(int(level)) if frames.is_number(level) else "",
                "rows": rows, "history": history, "count": len(records)}

    # ------------------------------------------------------------ 画面の開け閉め
    def open_forge(app):
        smith = smith_here(app)
        if smith is None:
            write("open: not at a blacksmith")
            return
        view.update({"smith": smith, "select": None, "furnace": None, "detail": None, "spec": {}})
        store["forge_window"] = None
        opened = shown.open(app, remember_window)
        write("open: {} (★{} cap {} favorite {}) -> {}".format(smith["name"], smith["stars"], smith["cap"],
                                                               smith["favorite"], bool(opened)))

    def remember_window(app, on_dismiss):
        win = window.ForgeWindow(app, build_model(app), on_press=press, on_drop=drop, on_forge=forge,
                                 on_dismiss=on_dismiss, on_auto=forge_auto, write=write)
        store["forge_window"] = win
        return win.view

    def refresh_window():
        win = store.get("forge_window")
        app = ui.find_app()
        if win is None or app is None or store.get("window") is None:
            return
        win.render(build_model(app))

    def press(key):
        """品を押した。左の下にその品の詳細を出す（台にも受け皿にも入れない）。"""
        if view.get("detail") == key:
            return
        view["detail"] = key
        refresh_window()

    def drop(key, source, zone):
        """品を運んで離した。`zone` は台（`stage`）・受け皿（`furnace`）、外へ運んで外したなら None。"""
        app = ui.find_app()
        if app is None:
            return
        info = info_of(inventory(app).get(key))
        if zone == "stage" and info is not None and rules.forgeable(info):
            view["select"] = key
            view["detail"] = key
        elif zone == "furnace" and info is not None and info.get("item_type") == "material":
            view["furnace"] = key
        elif zone is None and source == "stage" and view.get("select") == key:
            view["select"] = None
        elif zone is None and source == "furnace" and view.get("furnace") == key:
            view["furnace"] = None
        else:
            return
        write("drop: {} {} -> {}".format(key, source, zone))
        refresh_window()

    def forge_auto():
        """右上の「お任せで打つ」。ふつうに打つを、打ち込みを飛ばしてお任せ（幅の真ん中）で仕上げる。"""
        forge(rules.NORMAL, auto=True)

    # ------------------------------------------------------------ 打ち込み
    def forge(way, auto=False):
        """「強化する」。画面を閉じ、打ち込みの画面（MOD だけの選択肢）にする。`auto` なら打ち込みを飛ばす。"""
        app = ui.find_app()
        smith = view.get("smith")
        key = view.get("select")
        if app is None or smith is None or key is None:
            return
        if store.get("finishing"):
            # 仕上げの最中の2度目の押下（お任せの連打など）。払いと鍛えが2回になる
            write("forge: ignored a press while finishing")
            return
        info = info_of(inventory(app).get(key))
        if info is None or not rules.forgeable(info):
            return
        furnace_info = info_of(inventory(app).get(view.get("furnace"))) if view.get("furnace") else None
        rows = {row["way"]: row for row in preview(app, info, smith, rules.number((furnace_info or {}).get("value"), 0))}
        row = rows.get(way)
        if row is None:
            return
        stat = rules.stat_key(info.get("item_type"))
        level = rules.level_of(info)
        reason = blocked(row, level, smith.get("cap") or rules.BASE_CAP, bool(furnace_info), ui.gold_of(app))
        if reason is not None:
            write("forge: {} refused ({})".format(way, reason))
            return
        data = {"item": key, "name": info.get("name") or "", "way": way, "lo": row["lo"], "hi": row["hi"],
                "now": row["now"], "price": row["price"], "level": level, "stat": stat,
                "value": int(rules.number(info.get("value"), 1)),
                "material": view.get("furnace") if furnace_info else None,
                "material_name": (furnace_info or {}).get("name"), "smith": smith,
                "sweep": rules.sweep_seconds(dexterity(app)), "strikes": [],
                "image": info.get("image_src"), "rarity": info.get("rarity"),
                "w": int(info.get("width_slots") or 1), "h": int(info.get("height_slots") or 1)}
        write("forge: {} {} {}..{} (now {}) {}G".format(data["name"], way, row["lo"], row["hi"], row["now"],
                                                       row["price"]))
        shown.close()
        show_portrait(app, smith)
        if not STRIKE or auto:
            # 打ち込みを飛ばして、3回ともお任せ（幅の真ん中）で仕上げる
            data["strikes"] = [[rules.AUTO_NAME, rules.AUTO_QUALITY]] * rules.STRIKES
            screen.say(app, t(STRIKE_TEXT[rules.AUTO_NAME]))
            start_finish(app, t(AUTO_LABEL), data)
            return
        choices.open_screen(app, state["owner"], STRIKE_SCREEN, data)

    def start_finish(app, label, data):
        """仕上げのフェーズを始める。`finishing` は押下の側の連打よけで、`finish` の終わりに下ろす。"""
        store["finishing"] = True
        try:
            screen.run_phase(app, label, finish, data, label="finish")
        except Exception:
            store["finishing"] = False
            ctx.log_exc("forge: cannot start the finish")

    def show_portrait(app, smith):
        """会話の外（施設の画面の「装備の強化」）から鍛えるときも、会話から鍛えるときと同じく主の立ち絵を出す
        （ゲームの会話と同じ部品 `update_character_image`。`349_` の務め終えた場面と同じ）。会話中は既に出ている。"""
        owner_id = (smith or {}).get("id")
        if not owner_id or getattr(app, "in_conversation", None) or not (smith or {}).get("fullbody"):
            return
        portrait.show(app, owner_id)

    def strike_screen(app, _view, data):
        if not isinstance(data, dict) or smith_here(app) is None:
            return None
        out = [choices.Choice(t(STRIKE_LABEL), on_press=lambda a: press_strike(a, False)),
               choices.Choice(t(AUTO_LABEL), on_press=lambda a: press_strike(a, True))]
        if not data.get("strikes"):
            # まだ1回も打っていなければ鍛冶場へ戻れる（代金は仕上げで払うので、戻っても何も減らない）
            out.append(choices.Choice(t(BACK_LABEL), on_press=go_back))
        return out

    def strike_data(app):
        """開いている打ち込みの画面の data（写し）。この MOD の打ち込みの画面でなければ None。"""
        opened = choices.opened(app)
        if not (isinstance(opened, dict) and opened.get("owner") == state["owner"]
                and opened.get("name") == STRIKE_SCREEN and isinstance(opened.get("data"), dict)):
            return None
        return dict(opened["data"])

    def go_back(app):
        """打ち込みの画面を閉じて、同じ品・同じ素材を選んだまま鍛冶場を開き直す。"""
        data = strike_data(app)
        if data is None or data.get("strikes") or store.get("finishing"):
            return None
        later(band.hide)
        store["band_model"] = None
        portrait.hide(app)
        choices.close_screen(app, state["owner"])
        write("back: {} {}".format(data.get("name"), data.get("way")))

        def reopen():
            smith = smith_here(app)
            if smith is None:
                return
            inv = inventory(app)
            material = data.get("material")
            # 幅の見本（view["spec"]）は引き継ぐ。取り直すと、戻っただけで幅が動いて見える（2026-11-29 の実機）
            view.update({"smith": smith, "select": data.get("item") if data.get("item") in inv else None,
                         "furnace": material if material and material in inv else None})
            store["forge_window"] = None
            shown.open(app, remember_window)
        later(reopen)
        return None

    def press_strike(app, auto):
        if store.get("finishing"):
            # 3打目の後、帯が下がるまでの押下（全画面で押下を受けている）。仕上げが2回走る
            return None
        data = strike_data(app)
        if not data:
            return None
        strikes = [list(s) for s in data.get("strikes") or []]
        if auto:
            while len(strikes) < rules.STRIKES:
                strikes.append([rules.AUTO_NAME, rules.AUTO_QUALITY])
            screen.say(app, t(STRIKE_TEXT[rules.AUTO_NAME]))
        else:
            fraction = band.fraction()
            if fraction is None:
                # 打った直後で印を止めている間（出来を見せている）の押下は捨てる
                return None
            name, quality = rules.zone_of(fraction)
            strikes.append([name, quality])
            play_sound(app)
            screen.say(app, t(STRIKE_TEXT[name]))
            if len(strikes) < rules.STRIKES:
                smith_name = (data.get("smith") or {}).get("name") or SMITH_FALLBACK
                screen.say(app, t(SAY, name=display_name(smith_name, SMITH_FALLBACK), line=t(SMITH_CHEER[name])))
            write("strike {}: {:.2f} -> {}".format(len(strikes), fraction if fraction is not None else -1, name))
        data["strikes"] = strikes
        data["paused"] = None if auto else fraction
        if len(strikes) >= rules.STRIKES:
            later(band.hide)
            store["band_model"] = None
            start_finish(app, t(STRIKE_LABEL), data)
            return None
        choices.open_screen(app, state["owner"], STRIKE_SCREEN, data)
        return None

    def play_sound(app):
        manager = getattr(app, "sound_manager", None)
        fn = getattr(manager, "play_sound_from_src", None)
        if callable(fn):
            try:
                fn(app, FORGE_SOUND)
            except Exception:
                ctx.log_exc("forge: cannot play the sound")

    # ------------------------------------------------------------ 仕上がり
    def finish(app, data):
        """打ち込みが済んだ（フェーズの中）。済むまでは立ち絵を下げない（打つ画面と仕上がりの画面の間の組み直し）。"""
        store["finishing"] = True
        try:
            finish_forge(app, data)
        finally:
            store["finishing"] = False
            opened = choices.opened(app)
            if not (isinstance(opened, dict) and opened.get("owner") == state["owner"]
                    and opened.get("name") == FINISH_SCREEN):
                portrait.hide(app)

    def stop_forge(app, text):
        """払う前にやめる。訳を出し、打ち込みの帯と画面を片付ける。"""
        screen.say(app, text)
        later(band.hide)
        store["band_model"] = None
        choices.close_screen(app, state["owner"])

    def finish_forge(app, data):
        """代金を払い、品を書き換え、仕上がりの場面にする。"""
        inv = inventory(app)
        item = inv.get(data["item"])
        info = info_of(item)
        if info is None:
            stop_forge(app, t(GONE))
            return
        # 打ち込みの画面は控えに残るので、ロードし直しや再起動の後に古い data のまま仕上げに来ることがある。
        # 払う前に、品の段と素材が打ち始めのままかを確かめる
        material = data.get("material")
        smith = data.get("smith") or {}
        if rules.level_of(info) != int(data["level"]) or int(data["level"]) >= int(smith.get("cap") or rules.BASE_CAP):
            write("WARN finish: {!r} level {} (started at {})".format(data["name"], rules.level_of(info),
                                                                     data["level"]))
            stop_forge(app, t(STALE, item=data["name"]))
            return
        if (material and material not in inv) or (int(data["level"]) + 1 >= MATERIAL_FROM and not material):
            # 要る素材が無い・足した素材が無くなっている（素材で上げた下限のまま鍛えない）
            stop_forge(app, t(MATERIAL_GONE))
            return
        attributes = item.attributes if isinstance(getattr(item, "attributes", None), dict) else None
        if attributes is None:
            write("WARN finish: {!r} has no attributes".format(data["name"]))
            stop_forge(app, t(GONE))
            return
        price = int(data["price"])
        gold = ui.gold_of(app)
        if gold is not None and gold < price:
            stop_forge(app, t(NO_GOLD))
            return
        if price > 0 and ui.add_gold(app, -price, refresh=True) is None:
            stop_forge(app, t(NO_GOLD))
            return
        quality = rules.quality_of([s[1] for s in data["strikes"]])
        jitter = (store["rng"].random() - 0.5) * 0.1
        result = rules.result_of(int(data["lo"]), int(data["hi"]), quality, jitter)
        if data["way"] in (rules.CAREFUL, rules.NORMAL):
            result = max(result, int(data["now"]))
        stat, before = data["stat"], int(data["now"])
        # 鍵は品に在る綴りへ書く（英語の世界の品は `Attack` / `Defense`。原文の鍵を書き足さない）。
        # 値段の欄も綴りによらず外す
        rules.write_stat(attributes, stat, result)
        rules.drop_prices(attributes)
        new_level = int(data["level"]) + 1
        try:
            item.value = int(data["value"]) + 1
            item.upgrade_level = new_level
        except Exception:
            ctx.log_exc("forge: cannot write value / upgrade_level")
        lines = [coins(t(PAID, fee=money(price)))]
        if material and material in inv:
            try:
                del inv[material]
                lines.append(t(MATERIAL_USED, name=data.get("material_name") or ""))
            except Exception:
                ctx.log_exc("forge: cannot take the material")
        tone = "up" if result > before else ("same" if result == before else "down")
        template = {"up": DONE_UP, "same": DONE_SAME, "down": DONE_DOWN}[tone]
        lines.append(t(template, item=data["name"], stat=t(stat), before=before, after=result))
        affinity_line = raise_affinity(app, smith)
        if affinity_line:
            lines.append(affinity_line)
        record_life(app, data, before, result, smith)
        write("finish: {} {} {} -> {} ({}) quality {:.2f} level {} paid {}".format(
            data["name"], data["way"], before, result, tone, quality, new_level, price))
        for text in lines:
            screen.say(app, text)
        changed = loader_state.other_save(app)
        line = finish_line(app, data, before, result, tone, changed)
        if changed():       # 一言を待つ間にセーブが読み込まれた。開いた先に文・画面・保存を出さない
            write("finish: dropped ({})".format(changed()))
            return
        # 控えはすぐファイルになる。品と所持金はメモリにあるので、待つ間に読み込まれても食い違わないようここで書く
        remember(app, data, before, result, new_level, smith)
        screen.say(app, t(SAY, name=display_name(smith.get("name") or SMITH_FALLBACK, SMITH_FALLBACK), line=line))
        ui.refresh_status(app)
        summary = strike_words([s[0] for s in data["strikes"]])
        diff = result - before
        right = t(FINISH_RIGHT, stat=t(stat), before=before, after=result, sign="+" if diff >= 0 else "−",
                  diff=abs(diff))
        finish_data = {"band": {"title": data["name"], "marks": [new_level, max(smith.get("cap") or 5, 7)],
                                "sub": t(FINISH_SUB, level=new_level, cap=smith.get("cap") or 5),
                                "right": right, "right_tone": tone,
                                "right2": t(FINISH_RIGHT2, strikes=summary,
                                            price=coins("{}G".format(money(price))))},
                       "item": {"image": data.get("image"), "rarity": data.get("rarity"), "w": data.get("w"),
                                "h": data.get("h")}}
        choices.open_screen(app, state["owner"], FINISH_SCREEN, finish_data)
        save_soon(app, "forge")

    def raise_affinity(app, smith):
        owner_id = smith.get("id")
        if not owner_id or AFFINITY_GAIN <= 0:
            return None
        try:
            current = npcs.affinity_of(app, owner_id)
            if not frames.is_number(current):
                return None
            target = rules.affinity_after(current, AFFINITY_GAIN)
            if target == int(current):
                return None
            npcs.set_affinity(app, owner_id, target)
            return t(AFFINITY_UP, name=display_name(smith.get("name") or SMITH_FALLBACK, SMITH_FALLBACK),
                     before=int(current), after=target)
        except Exception:
            ctx.log_exc("forge: cannot change the affinity")
            return None

    def remember(app, data, before, result, level, smith):
        with play.lock:
            key, bucket = ledger(app)
            records = bucket.setdefault("items", {})
            record = records.get(data["item"])
            if not rules.same_item(record, data["name"], int(data["level"]), before):
                record = {"first": before}      # 品の id は手放した後に別の品へ使い回される
            record.update({"name": data["name"], "level": level, "stat": data["stat"], "now": result,
                           "facility": smith.get("facility"), "day": ui.game_day(app)})
            records[data["item"]] = record
            while len(records) > HISTORY_LIMIT:
                oldest = min(records, key=lambda k: int(rules.number(records[k].get("day"), 0)))
                records.pop(oldest, None)
            play.save(key)

    def record_life(app, data, before, result, smith):
        try:
            lang = i18n.context().world
            texts = record_texts(lang)
            if texts:
                # 日本語でない世界: その言語の文に、世界の言語の形の店の呼び名・数の名前を埋める
                text = texts["text"].format(player=ui.player_name(app, fallback=texts["player"]),
                                            area=ui.area_name(app, ui.current_area(app), texts["area"], limit=None),
                                            place=smith.get("place") or t(PLACE_FALLBACK, _lang=lang),
                                            item=data["name"], stat=t(data["stat"], _lang=lang),
                                            before=before, after=result)
                mark = texts["mark"]
            else:
                text = RECORD_TEXT.format(player=ui.player_name(app, fallback="主人公"),
                                          area=ui.area_name(app, ui.current_area(app), "この土地", limit=None),
                                          place=smith.get("place") or PLACE_FALLBACK, item=data["name"],
                                          stat=data["stat"], before=before, after=result)
                mark = RECORD_MARK
            # 今日の1行として足す（記録を持たない・今日が読めないときは足さない。ローダの npcs.add_life_record）
            npcs.add_life_record(app, player_of(app), text, mark=mark)
        except Exception:
            ctx.log_exc("forge: cannot write the life log")

    def finish_line(app, data, before, result, tone, changed):
        fallback = t(FINISH_FALLBACK[tone])
        smith = data.get("smith") or {}
        character = ui.character_of(app, smith.get("id")) if smith.get("id") else None
        if not FINISH_LINE or character is None:
            return fallback

        def field(name):
            # 人物の欄は材料なので切らない（TECH.md §5.3）
            value = getattr(character, name, None)
            return frames.short(value.strip(), None) if isinstance(value, str) and value.strip() else "（不明）"
        change = {"up": "前より上がった", "same": "前と変わらなかった", "down": "前より下がった"}[tone]
        limit = finish_limit()
        prompt = FINISH_PROMPT.format(
            owner=smith.get("name") or SMITH_FALLBACK, job=field("job"), personality=field("personality"),
            speech=field("speech_style"), profile=field("profile"),
            player=ui.player_name(app, fallback="主人公"), item=data["name"],
            strikes=rules.strike_summary([s[0] for s in data["strikes"]]), stat=data["stat"], change=change,
            limit=limit)
        screen.busy_on(app)
        try:
            # プロンプトは日本語のまま、台詞の言語の指示を足す（日本語の世界では何も足さない。TECH.md §5.3）
            raw = llm.ask(ctx, "mod_forge_finish_line",
                          llm.add_language_rule([{"role": "user", "content": prompt}]),
                          timeout=LLM_TIMEOUT, label="forge", write=write)
        except Exception:
            ctx.log_exc("forge: finish line failed")
            raw = None
        finally:
            if changed():
                screen.busy_leave(app)
            else:
                screen.busy_off(app, restore=False)
        return clean_line(raw, smith.get("name") or "") or fallback

    def clean_line(raw, owner):
        return clean_finish_line(raw, owner)

    def finish_screen(app, _view, data):
        if not isinstance(data, dict):
            return None
        return [choices.Choice(t(RECEIVE_LABEL), on_press=receive)]

    def receive(app):
        later(band.hide)
        later(standing.hide)
        portrait.hide(app)
        store["band_model"] = None
        if not choices.close_screen(app, state["owner"]):
            choices.repaint(app)
        return None

    # ------------------------------------------------------------ 帯
    def strike_band(data):
        strikes = data.get("strikes") or []
        # 打った回は出来の名前（控えの原文）を引き、まだの回は記号のまま
        names = [t(s[0]) for s in strikes] + ["―"] * (rules.STRIKES - len(strikes))
        sub = t(STRIKE_BAND_SUB, before=data["level"], after=data["level"] + 1,
                way=t(rules.WAY_NAMES.get(data["way"], "")), stat=t(data["stat"]), lo=data["lo"], hi=data["hi"])
        right = t(STRIKE_BAND_RIGHT, count=min(len(strikes) + 1, rules.STRIKES), total=rules.STRIKES,
                  speed=t(rules.sweep_words(data["sweep"])), dex=int(dexterity(ui.find_app())))
        return {"title": data["name"], "sub": sub, "right": right, "right2": t(LIST_SEP).join(names),
                "right2_tone": "gold",
            "gauge": True, "moving": True, "sweep": data["sweep"], "count": len(strikes),
            "paused": data.get("paused")}

    def refreshed(app):
        """組み直しの後。開いている画面に合わせて帯と品の絵を出し入れする。"""
        try:
            opened = choices.opened(app)
            mine = isinstance(opened, dict) and opened.get("owner") == state["owner"]
            name = opened.get("name") if mine else None
            data = opened.get("data") if mine else None
            if name not in (STRIKE_SCREEN, FINISH_SCREEN) and not store.get("finishing"):
                portrait.hide(app)
            model, item = None, None
            if name == STRIKE_SCREEN and isinstance(data, dict):
                model = strike_band(data)
            elif name == FINISH_SCREEN and isinstance(data, dict):
                model = dict(data.get("band") or {})
                item = data.get("item")
            later(lambda: place_band(app, model, item))
        except Exception:
            ctx.log_exc("forge: cannot sync the band")

    def place_band(app, model, item):
        if model is None:
            band.hide()
            standing.hide()
            store["band_model"] = None
            return
        widget = band.current()
        if store.get("band_model") == model and widget is not None and widget.get_root_window() is not None:
            return
        if band.show(app, model, marker_at=rules.marker_at,
                     on_strike=lambda: press_strike(ui.find_app(), False) if model.get("gauge") else None):
            store["band_model"] = model
        if item:
            standing.show(app, item)
        else:
            standing.hide()

    # ------------------------------------------------------------ 会話のボタン
    def offer(app, view_):
        base = view_.find(GAME_CLS)
        if base is None or smith_here(app) is None:
            return None

        def on_press(app_):
            write("pressed {!r}".format(BUTTON_TEXT))
            later(lambda: open_forge(app_))
            return None
        # ゲームのボタンの字（ゲームが自分の表で訳す）を優先し、無いときだけこちらの訳
        return [choices.Choice(base.get("text") or t(BUTTON_TEXT), on_press=on_press, base=base, replace=True)]

    @ctx.wrap(GAME_WINDOW_TARGET, required=False, safe=True)
    def toggle_game_window(orig, self, *args, **kwargs):
        """素の強化のウィンドウの開け閉め。鍛冶屋で開くときは鍛冶場を開く。閉じるときはゲームのまま。"""
        if game_window_shown(self) or smith_here(self) is None:
            return orig(self, *args, **kwargs)
        write("the game asked for its reinforcement window; opening the forge")
        later(lambda: open_forge(self))
        return None

    state["owner"] = choices.provide(ctx, screen, offer=offer, after=refreshed,
                                     screens={STRIKE_SCREEN: strike_screen, FINISH_SCREEN: finish_screen})

    ctx.log("blacksmith overhaul: strike={} level +{}% favorite +{}% careful {}% bold {}% material {}% from {}"
            .format(STRIKE, LEVEL_BONUS, FAVORITE_BONUS, CAREFUL_RATE, BOLD_SPREAD, MATERIAL_MAX, MATERIAL_FROM))
