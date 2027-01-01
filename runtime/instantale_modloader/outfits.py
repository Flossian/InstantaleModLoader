# -*- coding: utf-8 -*-
r"""人物の絵を、場面ごとの服装や選んだ衣装の絵に替える連携 API（TECH.md §3.3.46）。

服装を決める MOD（`413_`・`415_`）が「この人物は今どの服装か」を答える関数を登録し、
絵を見せる側（`expressions.show` と、ゲームが絵を載せる入口を包む MOD）がここを通して絵のパスを引く。
MOD どうしは import しない（TECH.md §3.2.3）ので、服装の答えと絵の置き場の決まりをここに置く。

    決める側（apply() の中）   outfits.offer(owner, ctx, fn)     fn(app, 人物のフォルダ) -> 服装の名前か None
                               outfits.follow(owner, ctx)        ゲームが絵を載せた後に、今の服装の絵へ替え続ける
                               outfits.paint(app)                見えている人物の絵を今の服装のものに替える（メインスレッド）
                               outfits.costumes(folder)          置いてある衣装の名前の並び
                               outfits.costume(name)             衣装の名前を、`fn` が返す服装の名前に直す（`costume_of` が逆）
                               outfits.description(folder, name) 衣装の説明（遊ぶ側が書いた文）。無ければ空
    見せる側                   outfits.current(folder)           今の服装の名前。ふだんの服なら None
                               outfits.resolve(path)             ゲームの絵のパスを、今の服装の絵のパスに直す
                               outfits.dress(widget)             部品の絵を今の服装のものに替える（メインスレッド）
                               outfits.route(folder, base)       表情を探すフォルダとふだんの顔（`expressions.show` が使う）
                               outfits.variant(folder, 表情)     服装のフォルダの表情の絵。無ければ None
                               outfits.shows(path, folder)       部品の絵が、その人物の服装の立ち絵か表情か

置き場は立ち絵のフォルダ（`worlds\<世界>\characters\<名前>\`）の下の、服装の名前のフォルダ。

    <服装>\reduced_color_image.png    立ち絵
    <服装>\face_image.png             顔の絵（仲間欄）
    <服装>\expressions\<表情>.png     表情（`expressions` の置き場と同じ形。在れば出す。印も `source.json` も見ない）

遊ぶ側が選んで着せる衣装は、`outfits` フォルダに絵を1枚置けば1着になる。
ファイル名が衣装の名前で、日本語でもよい（png・jpg・jpeg・webp）。服装の名前は `outfits/<衣装>` になる。

    outfits\<衣装>.png                     立ち絵
    outfits\<衣装>.txt                     衣装の説明
    outfits\<衣装>\face_image.png         顔の絵（仲間欄）
    outfits\<衣装>\expressions\<表情>.png  表情

絵は遊ぶ側が置く。ローダも MOD も描かない。
在るファイルだけ替える（顔の絵が無ければ顔はふだんのまま。立ち絵が無ければ立ち絵と表情はふだんのまま）。
服装の表情が無い表情は、その服装の立ち絵を見せる（ふだんの服の表情を混ぜない）。

登録は持ち主ごとに1つ（同じ持ち主の登録は差し替える）。持ち主の名前の順に聞いて、最初に答えた服装を使う。
登録した ctx が用済みになった登録は数えない（`alive`）。登録が1つも無ければ、どの関数も何も替えない。
置き場は `sys` の属性（`_instantale_outfits`）。注入し直しをまたいで残る。
"""
import os
import re
import threading

from . import alive
from . import gates
from . import state

#: 服装の名前に使える形（フォルダ名になる）。
NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,31}$")

#: 服装のフォルダの立ち絵と顔の絵のファイル名（ゲームの人物のフォルダと同じ名前）。
FULLBODY = "reduced_color_image.png"
FACE = "face_image.png"

#: ゲームが立ち絵として載せるファイル名（ふだんの服へ戻すときに探す順）。
FULLBODY_NAMES = (FULLBODY, "generated_image.png")

#: 表情の置き場のフォルダ名（`expressions.FOLDER` と同じ。服装の名前には使えない）。
EXPRESSIONS = "expressions"

#: 選んで着せる衣装の置き場のフォルダ名（服装の名前には使えない）と、衣装の立ち絵に使える形式（探す順）。
WARDROBE = "outfits"
COSTUME_EXTS = (".png", ".jpg", ".jpeg", ".webp")
#: 衣装の説明の拡張子。
DESCRIPTION_EXT = ".txt"

#: 立ち絵の部品（HUD の属性。GAME.md §2.5）と、仲間欄の枠の並び（GAME.md §2.6）。
PORTRAIT_WIDGETS = ("character_image", "character_image_right")
PARTY_CELLS = "party_cells"
#: ゲームが絵を載せる入口と、その直後に替える部品（立ち絵の部品の並び, 仲間欄も替えるか）。
#: 仲間欄は、仲間の一覧が変わったときに走る関数だけを包む（0.1 秒ごとの `update_party_member` は包まない）。
ENTRIES = {
    "image": ("__main__:InstantaleApp.update_character_image", PORTRAIT_WIDGETS[:1], False),
    "sheet": ("__main__:InstantaleApp.toggle_character_sheet_window", PORTRAIT_WIDGETS[1:], False),
    "party": ("scripts.hud.new_hud:InstanTaleHUD.update_party_display", (), True),
}
GATES = {kind: gates.Gate("outfits." + kind, entry[0], "_instantale_outfits_" + kind) for kind, entry in ENTRIES.items()}

#: 人物のフォルダの親のフォルダ名と、世界のフォルダの親のフォルダ名。
CHARACTERS = "characters"
WORLDS = "worlds"

STORE_ATTR = "_instantale_outfits"


def _store():
    store = state.process_store(STORE_ATTR, {"offers": {}})
    store.setdefault("failed", set())       # 例外を記録した持ち主（同じ失敗を呼ぶたびに書かない）
    return store


def _norm(path):
    return os.path.normcase(os.path.normpath(str(path)))


def is_valid_name(name):
    """場面ごとの服装の名前に使えるか（選んで着せる衣装は `costume_of` で見分ける）。"""
    return isinstance(name, str) and bool(NAME_PATTERN.match(name)) and name not in (EXPRESSIONS, WARDROBE)


# ---- 選んで着せる衣装 ------------------------------------------------------

def _is_costume_name(name):
    return isinstance(name, str) and bool(name.strip()) and not name.startswith(".") \
        and not any(mark in name for mark in "/\\:") and name.lower() != EXPRESSIONS


def costume(name):
    """衣装の名前（ファイル名から拡張子を除いたもの）を、服装の名前に直す。"""
    return "{}/{}".format(WARDROBE, name)


def costume_of(outfit):
    """服装の名前が衣装ならその衣装の名前。場面ごとの服装・None なら None。"""
    head, _sep, name = outfit.partition("/") if isinstance(outfit, str) else ("", "", "")
    return name if head == WARDROBE and _is_costume_name(name) else None


def costumes(character_folder):
    """その人物に置いてある衣装の名前の並び（名前の順）。同じ名前で形式の違う絵は1着と数える。"""
    try:
        files = sorted(os.listdir(os.path.join(character_folder, WARDROBE)))
    except (OSError, TypeError):
        return []
    found = {}
    for filename in files:
        name, ext = os.path.splitext(filename)
        if ext.lower() in COSTUME_EXTS and _is_costume_name(name):
            found.setdefault(name.lower(), name)
    return sorted(found.values())


def description(character_folder, name):
    """衣装の説明。立ち絵と同じ名前の `.txt` の中身で、無ければ空。メモ帳で書ける形（UTF-8・UTF-16・Shift_JIS）を読む。"""
    if not character_folder or not _is_costume_name(name):
        return ""
    try:
        with open(os.path.join(character_folder, WARDROBE, name + DESCRIPTION_EXT), "rb") as fh:
            raw = fh.read()
    except OSError:
        return ""
    for encoding in ("utf-16",) if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp932"):
        try:
            return raw.decode(encoding).replace("\r\n", "\n").strip()
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace").strip()


def _outfit_folder(root, outfit):
    return os.path.join(root, *outfit.split("/"))


def _fullbody(root, outfit):
    """服装の立ち絵のパス。無ければ None。"""
    folder = _outfit_folder(root, outfit)
    paths = [folder + ext for ext in COSTUME_EXTS] if costume_of(outfit) else [os.path.join(folder, FULLBODY)]
    return next((path for path in paths if os.path.isfile(path)), None)


def _is_fullbody(outfit, filename):
    """`parse` が分けた服装とファイル名が、立ち絵のものか。"""
    return filename.lower() in FULLBODY_NAMES or costume_of(outfit) == os.path.splitext(filename)[0]


# ---- 登録 ------------------------------------------------------------------

def offer(owner, ctx, fn):
    """`owner` が服装を答える関数を登録する。`fn(app, 人物のフォルダ)` は服装の名前か None を返す。"""
    store = _store()
    store["offers"][str(owner)] = (ctx, fn)
    store["failed"].discard(str(owner))


def withdraw(owner):
    """登録を下げる。"""
    _store()["offers"].pop(str(owner), None)


def owners():
    """いま数えている登録の持ち主。"""
    return sorted(owner for owner, (ctx, _fn) in _store()["offers"].items() if alive(ctx))


def reset():
    """登録を全部捨てる（検査用）。"""
    for gate in GATES.values():
        gate.reset()
    store = _store()
    store["offers"].clear()
    store["failed"].clear()


def _app():
    from . import ui
    return ui.find_app()


def current(character_folder, app=None):
    """その人物の今の服装の名前。ふだんの服・登録が無い・服装のフォルダ（衣装なら立ち絵）が無いなら None。"""
    if not character_folder:
        return None
    store = _store()
    offers = store["offers"]
    if not offers:
        return None
    for owner in sorted(offers):
        ctx, fn = offers[owner]
        if not alive(ctx):
            continue
        if app is None:
            app = _app()
        try:
            name = fn(app, character_folder)
        except Exception:
            # 絵を載せるたびに呼ばれるので、持ち主ごとに1回だけ書く
            log_exc = getattr(ctx, "log_exc", None)
            if owner not in store["failed"] and callable(log_exc):
                store["failed"].add(owner)
                log_exc("outfits: the offer of {} failed (logged once)".format(owner))
            continue
        if costume_of(name) is not None:
            if _fullbody(character_folder, name) is not None:
                return name
        elif is_valid_name(name) and os.path.isdir(os.path.join(character_folder, name)):
            return name
    return None


# ---- パス ------------------------------------------------------------------

def parse(path):
    """人物の絵のパスを `(人物のフォルダ, 服装か None, 表情か None, ファイル名)` に分ける。人物の絵でなければ None。

    読める形は、人物のフォルダの直下・その表情の置き場・服装のフォルダの直下・その表情の置き場と、
    衣装の置き場の直下の立ち絵・衣装のフォルダの直下・その表情の置き場。
    人物のフォルダは `worlds/<世界>/characters/<名前>`（`characters` という名前の世界や人物を読み違えない）。
    服装の名前は小文字に直して返す（衣装は `outfits/<衣装>` で、衣装の名前はそのまま）。
    """
    if not isinstance(path, str) or not path:
        return None
    path = os.path.normpath(path)
    filename = os.path.basename(path)
    parent = os.path.dirname(path)
    chain = []
    # 人物のフォルダまで、深くても3段（衣装の置き場・衣装・表情の置き場）しか遡らない
    for _ in range(4):
        upper = os.path.dirname(parent)
        if os.path.basename(upper).lower() == CHARACTERS \
                and os.path.basename(os.path.dirname(os.path.dirname(upper))).lower() == WORLDS:
            break
        chain.insert(0, os.path.basename(parent))
        upper = os.path.dirname(parent)
        if upper == parent:
            return None
        parent = upper
    else:
        return None
    if not os.path.basename(parent):
        return None
    outfit, expression = None, None
    if chain and chain[-1].lower() == EXPRESSIONS:
        chain = chain[:-1]
        stem, ext = os.path.splitext(filename)
        if ext.lower() != ".png":
            return None
        expression = stem
    if chain and chain[0].lower() == WARDROBE:
        if len(chain) == 1 and expression is None:
            name, ext = os.path.splitext(filename)
            if ext.lower() not in COSTUME_EXTS:
                return None
        elif len(chain) == 2:
            name = chain[1]
        else:
            return None
        outfit = costume(name)
        if costume_of(outfit) is None:
            return None
    elif chain:
        if len(chain) != 1 or not is_valid_name(chain[0].lower()):
            return None
        outfit = chain[0].lower()
    return parent, outfit, expression, filename


def owns(path, character_folder):
    """絵のパスが、その人物のフォルダ（服装と表情の置き場を含む）のものか。"""
    got = parse(path)
    return got is not None and bool(character_folder) and _norm(got[0]) == _norm(character_folder)


def shows(path, character_folder):
    """絵のパスが、その人物の服装の立ち絵か表情か（`expressions.show` が、服装の絵を出している部品を見分ける）。"""
    got = parse(path)
    if got is None or got[1] is None or not character_folder or _norm(got[0]) != _norm(character_folder):
        return False
    return got[2] is not None or _is_fullbody(got[1], got[3])


def variant(outfit_folder, expression):
    """服装のフォルダの表情の絵のパス。ふだんの顔・一覧に無い名前・ファイルが無いなら None。

    `expressions.image` と違い、印も `source.json` も見ない。服装のフォルダの絵は置いた人が決めたもので、
    描く側に描かせた表情をフォルダごと移した絵も出す。
    """
    from . import expressions
    if not outfit_folder or not expressions.is_name(expression) or expression == expressions.NEUTRAL:
        return None
    path = os.path.join(outfit_folder, EXPRESSIONS, expression + ".png")
    return path if os.path.isfile(path) else None


def _casual_base(root):
    for name in FULLBODY_NAMES:
        path = os.path.join(root, name)
        if os.path.isfile(path):
            return path
    return None


def resolve(path, app=None):
    """ゲームの人物の絵のパスを、今の服装で見せる絵のパスに直す。人物の絵でなければ None。

    - 立ち絵と顔の絵は、服装のフォルダに同じ役のファイルが在ればそれ、無ければふだんの服の絵
    - 表情は、服装の立ち絵が在れば、服装の同じ表情（無ければ服装の立ち絵）。
      服装を脱いだときは、ふだんの服の同じ表情（`expressions.image`。無ければふだんの立ち絵）
    - 替える先が無いとき・もう合っているときは、渡されたパスをそのまま返す
    """
    got = parse(path)
    if got is None:
        return None
    root, shown, expression, filename = got
    if not _store()["offers"]:
        return path
    outfit = current(root, app)
    dressed = _fullbody(root, outfit) if outfit is not None else None
    if expression is not None:
        if dressed is not None:
            return variant(_outfit_folder(root, outfit), expression) or dressed
        if shown is None:
            return path
        from . import expressions
        return expressions.image(root, expression) or _casual_base(root) or path
    if _is_fullbody(shown, filename):
        if dressed is not None:
            return dressed
        if shown is None:
            return path
        return _casual_base(root) or path
    if outfit is not None:
        want = os.path.join(_outfit_folder(root, outfit), filename)
        if os.path.isfile(want):
            return want
    if shown is None:
        return path
    want = os.path.join(root, filename)
    return want if os.path.isfile(want) else path


def dress(widget, app=None):
    """部品の絵を今の服装のものに替える。メインスレッドで呼ぶ。

    合っている絵でも、前に見せたときから書き直されていたら読み直す（`expressions.put`）。
    ふだんの服の絵を出している部品でも同じ（登録が在る間）。
    替えた・読み直した絵のパスを返す。何もしなければ None。
    """
    if widget is None or not _store()["offers"]:
        return None
    try:
        want = resolve(getattr(widget, "source", None), app)
        if not want:
            return None
        from . import expressions
        return expressions.put(widget, want)
    except Exception:
        store = _store()
        if "dress" not in store["failed"]:
            store["failed"].add("dress")
            from . import log_exc
            log_exc("outfits: dress failed (logged once)")
        return None


def route(character_folder, base, app=None):
    """表情を探すフォルダとふだんの顔の絵。服装の立ち絵が在ればその服装のもの、無ければ渡されたまま。"""
    if not character_folder or not _store()["offers"]:
        return character_folder, base
    outfit = current(character_folder, app)
    if outfit is None:
        return character_folder, base
    fullbody = _fullbody(character_folder, outfit)
    if fullbody is None:
        return character_folder, base
    return _outfit_folder(character_folder, outfit), fullbody


# ---- 見えている部品 --------------------------------------------------------

def _images_in(widget, limit=64):
    """部品とその下の、絵（`source`）を持つ部品。"""
    from . import frames
    found, pending, seen = [], [widget], set()
    while pending and len(seen) < limit:
        node = pending.pop()
        if node is None or id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(frames.attr(node, "source", None), str):
            found.append(node)
        children = frames.attr(node, "children", None)
        if isinstance(children, (list, tuple)):
            pending.extend(children)
    return found


def paint(app=None, portraits=PORTRAIT_WIDGETS, party=True):
    """見えている人物の絵（会話の立ち絵・キャラクターシート・仲間欄）を今の服装のものに替える。メインスレッドで呼ぶ。

    `portraits` は替える立ち絵の部品（HUD の属性の名前）、`party` は仲間欄も替えるか。
    替えた・読み直した絵のパスの並びを返す。
    """
    from . import frames, ui
    app = app if app is not None else ui.find_app()
    hud = ui.find_hud(app) if app is not None else None
    if hud is None:
        return []
    widgets = [frames.attr(hud, name, None) for name in portraits]
    cells = frames.attr(hud, PARTY_CELLS, None) if party else None
    for cell in cells if isinstance(cells, (list, tuple)) else ():
        widgets.extend(_images_in(cell))
    return [shown for shown in [dress(widget, app) for widget in widgets] if shown]


def follow(owner, ctx, write=None):
    """ゲームが人物の絵を載せた直後とロードの後に、今の服装の絵へ替え続ける。`apply()` の中で呼ぶ。

    服装の答えが変わったときの塗り直しはしない。決める側が `paint` を呼ぶ。
    """
    from . import loads, ui
    schedule = ui.scheduler(ctx, "outfits")

    def painter(portraits, party):
        def after(_call):
            if threading.current_thread() is threading.main_thread():
                paint(None, portraits, party)
            else:
                schedule(lambda: paint(None, portraits, party))
        return after

    def wrapper(kind):
        def entry(orig, self, *args, **kwargs):
            return GATES[kind].run(gates.Call(kind, self, args, kwargs), lambda: orig(self, *args, **kwargs))
        return entry

    for kind, (_target, portraits, party) in ENTRIES.items():
        GATES[kind].on(owner, ctx, after=painter(portraits, party), write=write)
        GATES[kind].install(ctx, wrapper(kind), write)
    loads.on("{}:outfits".format(owner), ctx, loads.LOADED_KINDS, after=painter(PORTRAIT_WIDGETS, True), write=write)
