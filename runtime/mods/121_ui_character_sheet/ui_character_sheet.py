# -*- coding: utf-8 -*-
"""プレイヤーの人物欄を広げ、手配度・スキル・特性を載せる。

素の人物欄は 810x497（窓 1920x1000 のとき）で、右半分は能力値と空のままの箱、
左半分は出自と健康状態だけ。
キャラクタが持っている手配度・スキル・特性はどこにも出ていない。

やっていることは5つ。

1. 枠を広げる。
   `hud.character_sheet_layout` の四辺を窓に対する割合で置き直す（`PANEL_LEFT` ほか）。
   立ち絵（`character_image_right`）はこのレイアウトの外なので動かない。
   広げるぶんは左・上・下へ出す（右は立ち絵に被る）。
2. 中身を並べ直し、3つ足す。
   手配度・スキル・特性。
   特性はゲームが作って一度も使っていない箱（`character_sheet_empty`）を借り、
   手配度とスキルは Label を2枚足す。
   何を出すかは `sheet.py`。
   スキルの箱には、ほかの MOD がローダの窓口 `sheet_text`（TECH.md §3.3.43）に置いた項目も
   スキル名の後ろに並べ、説明の窓にも件を足す。
3. 健康状態の欄を書き直す。
   ゲームが英語のまま並べた部位と段階を日本語の行にし、
   下がっている能力値は欄にマウスを乗せたときの説明の窓に出す（GAME.md §2.19.1）。
   いま効いているバフと状態異常があれば、名前を2行目に並べる。
   状態異常はゲームの `Character.status`、バフはほかの MOD がローダの窓口 `sheet_text` の `STATUS` に置いたもの。
4. 出自と手配度は、文が箱に収まらないときだけ、マウスを乗せると全文を説明の窓に出す
   （手配度は `MAX_WANTED_LINES` で並べなかった土地も含める）。
5. 能力値の箱にマウスを乗せると、補正の内訳（ローダの `abilities.breakdown`）を出す。補正が無ければ出さない。

### なぜ開くたびに書くのか

人物欄はゲーム自身が開くたびに `size` を入れ直す（閉じるときは 0 にする）。
一度きり書いても次に開いた時点で元の寸法へ戻るので、開いた直後に毎回当てる。
窓の大きさが変わったときも同じ理由で当て直す（`watch_window`）。
子は全て `size_hint` / `pos_hint` で置かれているから、親を広げれば付いてくるし、
閉じれば一緒に消える。
足した箱の出し入れをこちらで管理する必要は無い。

### なぜ倍率ではなく割合なのか

「ゲームが決めた寸法の倍率」で書くと、
**窓を小さくしたときに下の情報欄や本文に食い込む**（VERIFICATION_LOG.md §2.46）。
ゲームの各欄は窓に対する割合で置かれているので、こちらも同じ土俵に乗せる。
四辺を割合で決めれば、どの大きさでも他の欄との位置関係が変わらない。

### 決めつけていないこと

- 書体を発明しない。
  足した Label の書体・文字の大きさ・色・余白は、
  隣の `character_sheet_health_condition` から写す。
  日本語はゲームが読み込んだ書体でないと出ないし、画面の拡縮もゲームの値に付いてくる
- 枠線を自分で引かない。
  `scripts.hud.new_hud:add_border(widget)` を借りる（色も太さも寸法追従もゲームのものになる。
  GAME.md §2.8）
- **誰の人物欄かを決めつけない**。
  開いている相手は `visible_character_sheet_data` の名前で引き当てる。
  プレイヤー以外が出ている場合にプレイヤーの手配度を載せてしまわないようにするため

外したときに枠の寸法は戻らない（ゲームを起動し直せば戻る。TECH.md §3.10）。
"""

import os
import sys

from instantale_modloader import abilities, battle_effects, frames, i18n, loads, sheet_text, ui
from instantale_modloader import hud as hud_window   # 中の hud という名前の変数に隠れないよう別名で
from instantale_modloader.state import playthrough_key, world_filename

from . import sheet

t = i18n.translator(__file__)

#: レベル行と二つ名の間の空き。
EPITHET_GAP = i18n.mark("　")

# ---------------------------------------------------------------- 設定
#: 枠の四辺。
#: 窓に対する割合で持ち、四隅を直に決める（左上が原点。`PANEL_TOP` は上から測る）。
#: 倍率ではなく割合にしてあるのは、
#: 窓の大きさが変わっても他の欄との位置関係が崩れないようにするため。
#: 倍率で持つと、小さい窓では下の情報欄や本文に食い込む。
#: 既定値は実測に基づく（窓 1920x1000）。
#: 右端 0.645 は立ち絵の手前で、下端 0.65 は画面下の情報欄（上端 0.69）の手前。
#: 上端 0.03 は素の位置（0.055 相当）より上。
#: 能力値の箱が書体によってはぎりぎりだったので、上へ広げて縦の余裕に充てている。
#: 左端 0.02 は画面下のステータス欄（Atk/Def の箱）の左端。
#: 箱は `size_hint 0.2, center_x 0.12` で置かれていて、左端は 0.12 - 0.2/2 = 0.02
#: （`212_probe_character_sheet` の採寸）。
#: 広げたぶんは手配度の箱の幅に充てている（`sheet.BOXES`）。
PANEL_LEFT = 0.02
PANEL_RIGHT = 0.645
PANEL_TOP = 0.03
PANEL_BOTTOM = 0.65

#: 手配度に出す行数の上限。
#: 箱に入り切らない分は描かれないだけなので、数だけの上限をここで持つ。
MAX_WANTED_LINES = 24

# ---------------------------------------------------------------- 実装
#: 足したウィジェットの目印（`ui.added_by_a_mod` が見る接頭辞に合わせる）。
MARK = ui.MOD_WIDGET_PREFIX + "character_sheet"

#: 窓の大きさの見張りを `Window` に控える属性名（`ui.window_watcher` が注入し直すたびに付け替える）。
WINDOW_ATTR = MARK + "_on_resize"

#: マウスの位置の見張りを `Window` に控える属性名（注入し直すたびに付け替える）。
MOUSE_ATTR = MARK + "_on_mouse"

#: 説明の窓の目印（注入し直したときに前の世代の窓を見つけて外す）。
DETAIL_MARK = MARK + "_detail"

#: 説明の窓の効果の行の色（名前の白と説明の灰色の間で目に付く色）。
DETAIL_EFFECT = (0.93, 0.80, 0.52, 1)
#: いまの場面で効いていない効果の色。説明の灰色と並ぶと見分けにくいので、効果の色を暗くする。
DETAIL_INACTIVE = (0.45, 0.39, 0.27, 1)
#: 説明の窓で、手配されている土地（手配度 0 未満）の行の色。`317_` の評判の画面の悪名と同じ赤。
DETAIL_ALERT = (0.886, 0.329, 0.282, 1)
#: バフと良い状態異常の名前（350・351 の画面の増える値と同じ緑）。
DETAIL_BOON = (0.59, 0.84, 0.59, 1)
#: 健康状態の欄の「ほか N つ」の色。
STATUS_MORE = (0.55, 0.55, 0.55, 1)


def apply(ctx):
    state = {"reported": False, "hud": None}

    # ------------------------------------------------------------ 寸法
    def is_open(layout):
        """人物欄が開いているか。閉じているときは触らない。

        閉じるときゲームは寸法に 0 を入れる（実測）。
        こちらが入れた寸法は常に 0 より大きいので、
        0 なら「たった今ゲームが閉じた」で確定する。
        """
        size = frames.attr(layout, "size")
        if not isinstance(size, (list, tuple)) or len(size) != 2:
            return False
        try:
            return float(size[0]) > 0 and float(size[1]) > 0
        except (TypeError, ValueError):
            return False

    def widen(layout):
        """枠を窓に対する割合で置き直す。何度呼んでも同じ結果になる。

        ゲームが入れた寸法を基準にしない。
        倍率で持つと、窓が小さいときに下の情報欄や本文へ食い込む。
        四辺を窓の割合で決めれば、リサイズしても他の欄との位置関係が変わらない。
        """
        if not is_open(layout):
            return False
        # 窓の実寸。取れなければ (0, 0)（画面の無い環境では何もしない）。
        width, height = ui.window_size()
        if not width:
            return False
        layout.size = ((PANEL_RIGHT - PANEL_LEFT) * width,
                       (PANEL_BOTTOM - PANEL_TOP) * height)
        layout.pos_hint = {
            "center_x": (PANEL_LEFT + PANEL_RIGHT) / 2.0,
            # Kivy の縦は下が原点。
            # 設定は上から測っているのでひっくり返す。
            "center_y": 1.0 - (PANEL_TOP + PANEL_BOTTOM) / 2.0,
        }
        return True

    def place(widget, spec):
        size_hint, pos_hint = spec
        widget.size_hint = size_hint
        widget.pos_hint = dict(pos_hint)

    # ------------------------------------------------------------ 足す箱
    #: 手本から写す見た目。
    #: 文字の大きさは窓の大きさでゲームが変えるので、
    #: 作るときだけでなく開くたびに写し直す。
    STYLE_ATTRS = ("font_name", "font_size", "color", "padding", "line_height",
                   "max_lines", "shorten")

    def copy_style(label, style):
        """手本の Label から見た目を写し、左上詰めにする。写せない項目は飛ばす。

        書体を写すのは、
        日本語がゲームの読み込んだ書体でしか出ないため（既定の書体では豆腐になる）。

        揃え方だけは手本から写さずここで決める。
        項目が縦に並ぶ欄なので、中央寄せだと1件のときに宙に浮き、
        行が増えるたびに全部動く。
        余白も手本のもの（左右 11）に揃える。
        能力値の箱は左右 46 の余白を持っていて、
        そのまま使うと文字が中央寄せに見える。
        """
        if style is None:
            return
        for name in STYLE_ATTRS:
            value = frames.attr(style, name)
            if value is frames.MISSING:
                continue
            try:
                setattr(label, name, value)
            except Exception:
                pass        # 写せない項目は既定のままでよい
        for name, value in (("halign", "left"), ("valign", "top")):
            try:
                setattr(label, name, value)
            except Exception:
                pass

    def make_label(style):
        """手本から見た目を写した空の Label。"""
        from kivy.uix.label import Label

        label = Label(text="", halign="left", valign="top", markup=False)
        copy_style(label, style)
        # 折り返しは箱の幅に従わせる。
        # `text_size` を寸法に束ねておかないと、
        # 1行が箱を突き抜ける（ゲーム自身の Label も同じ形になっている）。
        label.bind(size=lambda instance, value: setattr(instance, "text_size", value))
        label.text_size = label.size
        setattr(label, MARK, True)
        return label

    def add_border(widget):
        """枠線はゲームの描き方を借りる。引けなければ枠線なしで進む。"""
        module = sys.modules.get(ui.HUD_MODULE)
        for name in ("add_border", "add_border_before"):
            painter = getattr(module, name, None) if module is not None else None
            if not callable(painter):
                continue
            try:
                painter(widget)
                return
            except Exception:
                ctx.log_exc("character sheet: the game's {} failed".format(name))

    def ensure_boxes(layout, style):
        """足した箱を1度だけ作る。同じ親に二度足さない。"""
        boxes = getattr(layout, MARK + "_boxes", None)
        if isinstance(boxes, dict) and all(
                frames.attr(box, "parent") is layout for box in boxes.values()):
            return boxes
        boxes = {}
        for name in sheet.ADDED:
            label = make_label(style)
            place(label, sheet.BOXES[name])
            layout.add_widget(label)
            add_border(label)
            boxes[name] = label
        setattr(layout, MARK + "_boxes", boxes)
        return boxes

    def ensure_reroll(layout):
        """二つ名の引き直しボタンを1度だけ作る。作れない環境では None。

        押すと評判 MOD への頼みのファイルを書く（`request_reroll`）。
        絵柄はサイコロ（ローダの `ui.icon_strokes(sheet.REROLL_ICON)`）。文字ではないので書体は要らない。
        """
        button = getattr(layout, MARK + "_reroll", None)
        if button is not None and frames.attr(button, "parent") is layout:
            return button
        # 大きさは正方形の固定値（ゲームの upx で拡縮）。
        # `place()` で箱の割合を与えない。割合だと窓の形に引きずられて横長に潰れ、
        # 絵柄が歪む（VERIFICATION_LOG.md §2.46）。
        button = ui.make_icon_button(size=24.0,
                                     pos_hint=dict(sheet.REROLL_POS))
        if button is None:
            return None       # kivy Button の無い環境（オフライン検証）ではボタンなし
        setattr(button, MARK, True)
        button.bind(on_release=lambda *_args: request_reroll(button))

        def repaint(*_args):
            ui.paint_icon(button, ui.icon_strokes(sheet.REROLL_ICON), attr=MARK + "_icon",
                          key=("dice",), log_exc=ctx.log_exc)

        button.bind(pos=repaint, size=repaint)
        repaint()
        layout.add_widget(button)
        setattr(layout, MARK + "_reroll", button)
        return button

    def request_reroll(button):
        """二つ名の引き直しを評判 MOD に頼む。

        MOD どうしは呼び合わない（TECH.md §3.2.3）ので、頼みはファイルで渡す。
        評判 MOD は次の照合（移動・日送り・人物欄の開閉）でファイルを消し、
        いまの名を除いて編み直す。押した合図としてボタンは隠す
        （次に人物欄を開いたとき、名が変わっていればまた出る）。
        """
        app = ui.find_app()
        if app is None:
            return
        path = os.path.join(ctx.state_dir, sheet.REPUTATION_DIRNAME,
                            world_filename(playthrough_key(app), sheet.REROLL_SUFFIX))
        if ctx.write_json(path, {"reroll": True}):
            ctx.log("character sheet: 二つ名の引き直しを頼んだ")
        ui.show_widget(button, False)

    # ------------------------------------------------------------ 中身
    def sheet_character(app, hud):
        """人物欄に出ている相手。プレイヤーと決めつけない。

        名前で引き当てる。
        名前が無ければプレイヤーを返す（素の人物欄はプレイヤーのもの）。
        名前があって合う相手が居なければ None（ロード直後は名簿がほぼ空。GAME.md §2.8）。
        プレイヤーを返すと、ほかの人物の欄にプレイヤーの手配度・二つ名・特性を描く。
        """
        player = frames.attr(app, "player")
        player = None if player is frames.MISSING else player
        data = frames.attr(hud, "visible_character_sheet_data")
        name = data.get("name") if isinstance(data, dict) else None
        if not isinstance(name, str) or not name.strip():
            return player
        if getattr(player, "name", None) == name:
            return player
        world = frames.attr(app, "world")
        characters = frames.attr(world, "characters")
        if isinstance(characters, dict):
            for character in characters.values():
                if getattr(character, "name", None) == name:
                    return character
        return None

    def wanted_rows(app, character):
        """手配度の `(箱の文, 全件)`。箱は `MAX_WANTED_LINES` で切り、全件は説明の窓に出す。"""
        areas = ui.world_areas(app)
        sizes, saved = sheet.area_sizes(areas, lambda area_id: ui.area_size(app, area_id))
        every = sheet.wanted_entries(
            areas, sizes, ui.lawfulness_by_area(character), max_lines=None)
        entries = every[:MAX_WANTED_LINES]
        if not state["reported"]:
            # どこから規模を読めたのかは、後で食い違ったときに最初に見る所。
            state["reported"] = True
            ctx.log("character sheet: {} area(s), size from {} ({} shown)".format(
                len(areas or {}), "the save's area table" if saved else "the bgm path",
                len(entries)))
        return sheet.wanted_text(entries), every

    def epithet_text(app, character):
        """世界の二つ名。評判 MOD の控えがあれば出す。無ければ空。

        MOD どうしは import しない（TECH.md §3.2.3）。控えのファイルを読む。
        置き場所は `os.path.join` で組む。`ctx.state_path()` は親フォルダを作るので、
        評判 MOD を使っていない `state/` に空のフォルダを置いてしまう（TECH.md §3.11）。
        二つ名はプレイヤーのものなので、別人の人物欄には出さない。
        控えは周回（世界×主人公）ごとなので、周回の鍵で引く（TECH.md §5.4）。
        世界名だけの控えは読まない。移すのは評判 MOD の仕事で、
        移す前に読むと、同じ世界の前の主人公の二つ名を出しうる。
        移されるまでの間は二つ名が出ないだけで済む。
        """
        player = frames.attr(app, "player")
        if player is frames.MISSING or player is None or character is not player:
            return ""
        path = os.path.join(ctx.state_dir, sheet.REPUTATION_DIRNAME,
                            world_filename(playthrough_key(app)))
        return sheet.epithet_text(
            sheet.reputation_epithet(ctx.read_json(path, None)))

    def trait_effects(app, character):
        """特性の効果 MOD の控えがあれば `{名前: 効果の文}`。無ければ空（名前だけ出す）。

        読み方は二つ名と同じ（フォルダを作らない・周回の鍵で引く・別人の人物欄には出さない）。
        """
        player = frames.attr(app, "player")
        if player is frames.MISSING or player is None or character is not player:
            return {}
        path = os.path.join(ctx.state_dir, sheet.TRAIT_EFFECTS_DIRNAME,
                            world_filename(playthrough_key(app)))
        return sheet.trait_effect_texts(ctx.read_json(path, None))

    def write_epithet(hud, epithet):
        """レベル行の続きに二つ名を書く。無ければ素の行に戻す。

        ゲームはこの欄を開くたびに書き直すが、書き直さないまま
        こちらの塗りだけが2度走ることもある（窓の大きさの変更など）。
        前に足したぶんが残っていたら剥がしてから足す ＝ 何度呼んでも二重にならない。
        """
        info = frames.attr(hud, "character_sheet_basic_info")
        if info is frames.MISSING or info is None:
            return
        base = frames.text_of(info, "text")
        written = getattr(info, MARK + "_written", None)
        if isinstance(written, dict) and base == written.get("full"):
            base = written.get("base", base)
        full = base + t(EPITHET_GAP) + epithet if epithet else base
        try:
            info.text = full
        except Exception:
            return
        setattr(info, MARK + "_written", {"base": base, "full": full})

    def text_width(label, text=None):
        """ラベルの1行目の文字の幅（px）。`text` を渡すと、その文をラベルの書体で測る。測れなければ None。

        ラベル自身のテクスチャは箱の幅（`text_size`）で作られるので、
        文字の幅はそこからは読めない。同じ書体と大きさで測り直す。
        """
        text = frames.text_of(label, "text") if text is None else text
        if not text:
            return None
        line = text.split("\n")[0]
        try:
            from kivy.core.text import Label as CoreLabel

            core = CoreLabel(text=line, font_size=label.font_size,
                             font_name=label.font_name)
            width, _height = core.get_extents(line)
            return float(width)
        except Exception:
            return None

    def place_reroll(hud, reroll):
        """引き直しボタンを二つ名の直後へ置く（`sheet.reroll_pos`）。"""
        layout = frames.attr(hud, "character_sheet_layout")
        info = frames.attr(hud, "character_sheet_basic_info")
        if layout in (None, frames.MISSING) or info in (None, frames.MISSING):
            return
        padding = frames.attr(info, "padding", None)
        try:
            padding_left = float(padding[0])
        except (TypeError, ValueError, IndexError):
            padding_left = 0.0
        try:
            reroll.pos_hint = sheet.reroll_pos(
                text_width(info), padding_left, frames.attr(layout, "width", 0),
                ui.upx(sheet.REROLL_GAP))
        except Exception:
            ctx.log_exc("character sheet: could not place the reroll button")

    def health_fits(hud, box):
        """健康状態の欄の1行に文が入るかを答える関数。幅か文字を測れなければ、いつも入ると答える。

        箱の幅は枠の幅と割合から出す。枠を広げた直後は、箱の `width` がまだ前の値のまま
        （子の寸法は次の組み直しで決まる）。
        """
        try:
            padding = [float(value) for value in box.padding]
            width = (float(frames.attr(hud, "character_sheet_layout").size[0])
                     * sheet.BOXES[sheet.HEALTH_BOX][0][0] - padding[0] - padding[len(padding) // 2])
        except Exception:
            return lambda text: True

        def fits(text):
            measured = text_width(box, text)
            return measured is None or measured <= width
        return fits

    def write_health(hud, character, rows=()):
        """健康状態の欄を、部位と段階を日本語にした行で書き直す。怪我が無ければゲームの文に任せる。

        `rows`（バフと状態異常。`sheet.status_rows`）があるときは、2行目に名前を色つきで並べる。
        ゲームはこの欄を開くたびに書き直すが、書き直さないままこちらの塗りだけが走ることもある
        （`write_epithet` と同じ）。怪我が治った後にこちらの行が残っていたら、ゲームの文へ戻す。
        """
        box = frames.attr(hud, sheet.HEALTH_BOX, None)
        if box is None:
            return
        body_parts = frames.attr(character, "body_parts", None)
        written = getattr(box, MARK + "_health", None)
        if rows:
            from instantale_modloader import panels

            text = panels.markup(sheet.health_pieces(body_parts, rows, health_fits(hud, box)),
                                 {"boon": DETAIL_BOON, "alert": DETAIL_ALERT, "more": STATUS_MORE})
        else:
            text = sheet.health_text(body_parts)
            if text is None:
                if written is not None and frames.text_of(box, "text") == written:
                    text = sheet.health_fine_text()
        try:
            if text is not None:
                box.text = text
            # 色は markup で付ける。付けない間は切っておく（ゲームの文の角括弧を記号として読ませない）
            if bool(frames.attr(box, "markup", False)) != bool(rows):
                box.markup = bool(rows)
        except Exception:
            return
        if text is not None:
            setattr(box, MARK + "_health", text)

    def health_details(character):
        """健康状態の説明の行。能力値は補正を足す前の値で比べる（補正はローダの連携 API が後から足す）。"""
        return sheet.health_details(
            frames.attr(character, "body_parts", None),
            frames.attr(character, "original_ability_scores", None),
            abilities.raw(character, "ability_scores"))

    def ability_details(app, character):
        """能力値の補正の内訳の件。読めなければ空（説明を出さないだけ）。"""
        try:
            return sheet.ability_details(abilities.breakdown(app, character))
        except Exception:
            ctx.log_exc("character sheet: cannot read the ability bonuses")
            return []

    def paint(app, hud, boxes, reroll=None):
        character = sheet_character(app, hud)
        if character is None:
            # 前に開いた人物の説明を、この人の欄に出さない
            state["character"], state["details"], state["rows"] = None, {}, []
            return
        # ほかの MOD が置いたバフ（ローダの窓口 `sheet_text`）と、ゲームの状態異常
        rows = []
        try:
            rows = sheet.status_rows(sheet_text.entries(app, character, sheet_text.STATUS),
                                     frames.attr(character, "status", None),
                                     battle_effects.boons(app, character))
        except Exception:
            ctx.log_exc("character sheet: cannot read the running effects")
        state["rows"] = rows
        write_health(hud, character, rows)
        wanted, every_wanted = wanted_rows(app, character)
        boxes["wanted"].text = wanted
        epithet = epithet_text(app, character)
        write_epithet(hud, epithet)
        if reroll is not None:
            # 二つ名が出ているときだけ押せる（無い名は引き直せない）。
            ui.show_widget(reroll, bool(epithet))
            if epithet:
                place_reroll(hud, reroll)
        skills = frames.attr(character, "skills")
        traits = frames.attr(character, "traits")
        # ほかの MOD がスキルの箱に足す項目（ローダの窓口 `sheet_text`。TECH.md §3.3.43）
        try:
            extra = sheet_text.entries(app, character, sheet_text.SKILLS)
        except Exception:
            ctx.log_exc("character sheet: cannot read the sheet_text entries")
            extra = []
        boxes["skills"].text = sheet.list_text(i18n.game(sheet.SKILLS_HEADING),
                                               sheet.names_of(skills) + sheet.window_lines(extra))
        # 既定を None にして「無い」も「None が入っている」も1つの判定で弾く
        # （ゲームが箱を作る前は `character_sheet_empty` が None）。
        # 踏むと `safe=True` で落ちはしないが、そこで降りるためこの後の塗りが全部飛ぶ。
        traits_box = frames.attr(hud, sheet.TRAITS_BOX, None)
        if traits_box is not None:
            traits_box.text = sheet.list_text(t(sheet.TRAITS_HEADING), sheet.names_of(traits))
        # マウスを乗せたときの説明（`on_mouse`）。開いた人物のものを控える。
        state["character"] = character
        state["details"] = {
            "traits": sheet.trait_details(traits, trait_effects(app, character)),
            "skills": sheet.skill_details(skills) + sheet.window_details(extra),
            "health": health_details(character) + [row["detail"] for row in rows],
            "abilities": ability_details(app, character),
            "background": sheet.background_details(
                frames.text_of(frames.attr(hud, sheet.BACKGROUND_BOX, None), "text")),
            "wanted": sheet.wanted_details(every_wanted),
        }
        # 上限で切った手配度は、箱に収まって見えても窓を出す（切った土地はどこにも出ていない）。
        state["truncated"] = {"wanted": len(every_wanted) > MAX_WANTED_LINES}

    # ------------------------------------------------------------ マウスオーバーの説明
    def detail_widget(hud):
        """説明の窓（1枚を使い回す）。HUD の置き場に無ければ足す。"""
        from kivy.graphics import Color, Rectangle
        from kivy.uix.floatlayout import FloatLayout
        from kivy.uix.label import Label
        from instantale_modloader import panels

        widget = state.get("detail")
        if widget is None:
            widget = FloatLayout(size_hint=(None, None))
            with widget.canvas.before:
                Color(*panels.BG)
                shade = Rectangle()
            widget.bind(pos=lambda w, v: setattr(shade, "pos", v),
                        size=lambda w, v: setattr(shade, "size", v))
            panels.border(widget)
            label = Label(markup=True, halign="left", valign="top", size_hint=(None, None))
            widget.add_widget(label)
            widget.label = label
            setattr(widget, DETAIL_MARK, True)
            state["detail"] = widget
        host = ui.overlay_host(hud)
        for child in list(frames.attr(host, "children", None) or []):
            if child is not widget and getattr(child, DETAIL_MARK, False):
                host.remove_widget(child)       # 注入し直す前の世代の窓
        if widget.parent is not host:
            if widget.parent is not None:
                widget.parent.remove_widget(widget)
            host.add_widget(widget)
        return widget

    def hide_detail():
        """説明の窓を消す。注入し直す前の世代が出したままの窓も一緒に片付ける
        （マウスが動かないと新しい世代の見張りは呼ばれず、古い窓が残る）。"""
        widget = state.get("detail")
        state["hovering"] = None
        if widget is not None and widget.parent is not None:
            widget.parent.remove_widget(widget)
        hud = state.get("hud")
        if hud is None:
            return
        host = ui.overlay_host(hud)
        for child in list(frames.attr(host, "children", None) or []):
            if getattr(child, DETAIL_MARK, False):
                host.remove_widget(child)

    def show_detail(hud, key, pos):
        """`key`（traits / skills）の説明を、マウスの位置 `pos` の近くに出す。"""
        from kivy.core.window import Window
        from instantale_modloader import panels

        entries = (state.get("details") or {}).get(key) or []
        if not entries:
            hide_detail()
            return
        widget = detail_widget(hud)
        label = widget.label
        if state.get("hovering") != key:
            style = frames.attr(hud, sheet.STYLE_SOURCE, None)
            for name in ("font_name", "font_size"):
                value = frames.attr(style, name, None)
                if value is not None and value is not frames.MISSING:
                    setattr(label, name, value)
            # 条件つきの効果は、いまの場面（窓口の見分け）に当てはまらなければ灰色にする。
            active = abilities.situations(ui.find_app(), state.get("character"))
            label.text = panels.markup(sheet.detail_pieces(entries, active),
                                       {"name": panels.TEXT, "effect": DETAIL_EFFECT,
                                        "inactive": DETAIL_INACTIVE, "text": panels.DIM,
                                        "plain": panels.TEXT, "alert": DETAIL_ALERT,
                                        "boon": DETAIL_BOON})
            pad = ui.upx(12)
            width = float(Window.width) * sheet.DETAIL_WIDTH
            if key in sheet.DETAIL_SNUG:
                # 折り返さずに測った幅が上限より狭ければ、そこまで詰める。
                label.text_size = (None, None)
                width = min(width, panels.measure(label)[0] + 2 * pad)
            label.text_size = (width - 2 * pad, None)
            tall = panels.measure(label)[1]
            # 行が多くて画面の高さを超えるときは、収まるまで文字を小さくする
            # （6部位が全部怪我のときの健康状態の説明は30行を超える）。
            for _shrink in range(sheet.DETAIL_SHRINKS):
                if tall + 2 * pad <= float(Window.height):
                    break
                label.font_size = float(label.font_size) * sheet.DETAIL_SHRINK
                tall = panels.measure(label)[1]
            height = panels.draw_now(label)[1] + 2 * pad
            widget.size = (width, height)
            label.size = (width - 2 * pad, height - 2 * pad)
            state["hovering"] = key
        widget.pos = sheet.detail_pos(pos, widget.size, (Window.width, Window.height),
                                      ui.upx(sheet.DETAIL_GAP))
        pad = ui.upx(12)
        label.pos = (widget.x + pad, widget.y + pad)

    def over(box, pos):
        if box is None or box is frames.MISSING or frames.attr(box, "parent", None) is None:
            return False
        try:
            return box.collide_point(*box.to_widget(*pos))
        except Exception:
            return False

    def clipped(box):
        """箱の文が箱の下で切れているか。

        箱と同じ幅・書体・余白で折り返した高さを測り、箱の高さと比べる
        （Kivy の `text_size` と測った高さはどちらも余白込み）。
        マウスが動くたびに呼ばれるので、文と寸法が同じ間は測り直さない。
        測れなければ切れていない扱い（窓を出さないだけで、箱の表示は変わらない）。
        """
        text = frames.text_of(box, "text")
        if not text:
            return False
        try:
            width, height = float(box.width), float(box.height)
            padding = tuple(box.padding)
            key = (text, width, height, box.font_name, float(box.font_size),
                   float(box.line_height), padding, bool(box.markup))
        except Exception:
            return False
        cache = state.setdefault("clipped", {})
        if key not in cache:
            if len(cache) > 32:
                cache.clear()
            cache[key] = False      # 測れなかったときも同じ文で測り直さない
            try:
                from instantale_modloader import panels
                tall = panels.measure_text(text, use_markup=bool(box.markup), font_name=box.font_name,
                                           font_size=box.font_size, line_height=box.line_height,
                                           padding=list(padding), text_size=(width, None))[1]
                cache[key] = tall > height + 1
            except Exception:
                ctx.log_exc("character sheet: could not measure a box")
        return cache[key]

    def on_mouse(_window, pos):
        """マウスが特性・スキル・健康状態・能力値の箱の上に在れば説明を出し、外れたら消す。

        出自と手配度は、文が箱に収まらないときだけ全文を出す（`sheet.DETAIL_WHEN_CLIPPED`）。
        """
        try:
            hud = state.get("hud")
            layout = frames.attr(hud, "character_sheet_layout", None) if hud is not None else None
            if layout is None or layout is frames.MISSING or not is_open(layout):
                if state.get("hovering"):
                    hide_detail()
                return
            boxes = state.get("boxes") or {}
            truncated = state.get("truncated") or {}
            for key, box in (("traits", frames.attr(hud, sheet.TRAITS_BOX, None)),
                             ("skills", boxes.get("skills")),
                             ("health", frames.attr(hud, sheet.HEALTH_BOX, None)),
                             ("abilities", frames.attr(hud, sheet.ABILITIES_BOX, None)),
                             ("background", frames.attr(hud, sheet.BACKGROUND_BOX, None)),
                             ("wanted", boxes.get("wanted"))):
                if not over(box, pos):
                    continue
                if (key in sheet.DETAIL_WHEN_CLIPPED and not truncated.get(key)
                        and not clipped(box)):
                    break
                show_detail(hud, key, pos)
                return
            if state.get("hovering"):
                hide_detail()
        except Exception:
            hide_detail()
            ctx.log_exc("character sheet: hover failed")

    def watch_mouse():
        """マウスの位置を見張る。注入し直したときは前の版の手を外してから結ぶ（`ui.window_watcher` と同じ）。"""
        if state.get("mouse_watching"):
            return
        try:
            from kivy.core.window import Window
        except Exception:
            return
        previous = frames.attr(Window, MOUSE_ATTR, None)
        if previous is not None:
            try:
                Window.unbind(mouse_pos=previous)
            except Exception:
                pass
        Window.bind(mouse_pos=on_mouse)
        setattr(Window, MOUSE_ATTR, on_mouse)
        state["mouse_watching"] = True

    # ------------------------------------------------------------ 入口
    def decorate(hud, repaint=True):
        """開いている人物欄を整える。開いていなければ何もしない。

        `repaint=False` は窓の大きさが変わったとき用（寸法と書体だけ合わせ、
        文字は前のまま）。
        リサイズ中は何度も呼ばれるので、手配度の集計まで毎回やり直さない。
        """
        layout = frames.attr(hud, "character_sheet_layout")
        if layout is frames.MISSING or layout is None:
            return
        state["hud"] = hud      # 窓の大きさが変わったときの当て直し先
        if not widen(layout):
            return          # 閉じたところ。中身は親と一緒に消えるので何もしない

        style = frames.attr(hud, sheet.STYLE_SOURCE)
        if style is frames.MISSING:
            style = None
        boxes = ensure_boxes(layout, style)
        state["boxes"] = boxes      # マウスオーバーの見分け（`on_mouse`）が読む
        reroll = ensure_reroll(layout)

        # ゲーム自身の箱も置き直す。
        # 広げた枠の中で列に並べ替える。
        for name, spec in sheet.BOXES.items():
            if name in boxes:
                continue
            widget = frames.attr(hud, name)
            if widget is not frames.MISSING and widget is not None:
                place(widget, spec)

        # 文字の大きさは窓に合わせてゲームが変える。
        # こちらが中身を書く箱には毎回写し直す。
        # 借りている特性の箱と能力値の箱も同じ扱い（元は中央寄せ・大きな余白なので、
        # そのままでは中央に寄って見え、書体によっては右端が欠ける）。
        for box in (list(boxes.values())
                    + [frames.attr(hud, name) for name in sheet.RESTYLED]):
            if box is not frames.MISSING and box is not None:
                copy_style(box, style)

        # レベル行（basic_info）は素のゲームでは `text_size` を持たず、
        # 文字の塊が箱の中央に置かれる（`halign` は効いていない。212 の実測）。
        # 素の短い行では左に居るように見えるだけで、二つ名を続けて書いて
        # 箱を広げると中央へ寄ってしまう。寸法に束ねて `halign`（ゲーム自身の
        # left）を効かせる。束ねは1度だけ（開くたびに重ねない）。
        # 借りている特性の箱も素のゲームでは `text_size` を持たず、長い行が箱の外で切れる。
        # 同じく寸法に束ねて箱の幅で折り返す。
        for info in (frames.attr(hud, "character_sheet_basic_info"),
                     frames.attr(hud, sheet.TRAITS_BOX)):
            if info is frames.MISSING or info is None:
                continue
            if not getattr(info, MARK + "_wrap", False):
                try:
                    info.bind(size=lambda instance, value: setattr(
                        instance, "text_size", value))
                    setattr(info, MARK + "_wrap", True)
                except Exception:
                    pass
            try:
                info.text_size = info.size
            except Exception:
                pass

        if not repaint:
            # 窓の大きさが変わると、枠の幅と文字の大きさの比が変わる。
            if reroll is not None:
                place_reroll(hud, reroll)
            # 1行に入る数も変わる。バフも状態異常も無い欄は幅で文が変わらないので触らない。
            if state.get("rows") and state.get("character") is not None:
                write_health(hud, state["character"], state["rows"])
            return
        app = ui.find_app()
        if app is not None:
            paint(app, hud, boxes, reroll)

    def on_window_resize(*_args):
        """窓の大きさが変わったら置き直す。

        ゲーム自身も窓の大きさに合わせて人物欄の寸法を入れ直すので、
        こちらが後から当て直さないと、リサイズした瞬間だけ素の寸法に戻る。
        """
        try:
            # 直前に整えた HUD を覚えておく。
            # 人物欄を一度も開いていない間は探しに行く（探せなくても、
            # 次に開いたときに整う）。
            hud = state.get("hud") or ui.find_hud(ui.find_app())
            if hud is not None:
                decorate(hud, repaint=False)
        except Exception:
            ctx.log_exc("character sheet: resize failed")

    # 結ぶのは最初のフックの中（メインスレッド）。
    # apply() は boot のリモートスレッドの上で走り、そこから Window の購読者を書き換えない（TECH.md §6.2）。
    # 人物欄を開くまでは置き直す相手が無いので、開いたときに結べば間に合う。
    watch_window = ui.window_watcher(ctx, on_window_resize, WINDOW_ATTR, "character sheet")

    # 人物欄の開け閉めはローダの窓口 `hud` の SHEET が包み、orig が返った後に呼ばれる
    # （自分で包まない。TECH.md §3.3.21）。前後の処理の例外は窓口が握るので、壊れてもゲームは orig の結果を受け取る。
    def after_toggle(call):
        watch_window()      # 注入ごとに1回だけ結ぶ（2回目からは何もしない）
        watch_mouse()
        hide_detail()       # 開け閉めのたびに説明は消す（閉じた後に残さない）
        decorate(call.obj)

    hud_window.on(ctx.mod_name or "121_ui_character_sheet", ctx, (hud_window.SHEET,),
                  after=after_toggle)

    def forget(_call):
        """前の画面の部品と人物を手放す。持ったままだと、読み直しても前の `InstanTaleHUD` がメモリに残る。"""
        hide_detail()
        state.update(hud=None, character=None, details={}, rows=[], boxes={}, detail=None, truncated={})

    # orig の後に行う（タイトルへ戻る処理の中で人物欄が閉じられると、`decorate` が前の画面を控え直す）
    loads.on(ctx.mod_name or "121_ui_character_sheet", ctx, (loads.LOAD, loads.NEW_GAME, loads.TITLE),
             after=forget, always=True)

    ctx.log("character sheet: panel at ({}, {})-({}, {}) of the window"
            .format(PANEL_LEFT, PANEL_TOP, PANEL_RIGHT, PANEL_BOTTOM))
