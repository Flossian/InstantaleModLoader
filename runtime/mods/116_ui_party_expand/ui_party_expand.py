# -*- coding: utf-8 -*-
"""追加: パーティ欄を広げて、4人目以降の仲間を画面に出す。

## 何が困っているか

仲間を3人雇うと4人パーティになるが、画面右のパーティ欄には3人までしか出ない。
名簿から漏れているわけではなく（会話も戦闘も4人目を含めて進む）、**枠が3つしか作られていない**。
実測（`instantale.exe` の定数表、main_023）:

    bottom_info_layout        size_hint=(0.2, 0.88) pos_hint={center_x:0.88, y:0.1}
      party_cells             range(0, 3)  ← ここが 3 で固定されている
        ClickableFloatLayout  size_hint=(1, 0.33) / member_id を持つ
          StencilFloatLayout
            Image             立ち絵
    update_party_display      party_members（DictProperty）の変化で呼ばれる

`update_party_display` は `party_members` を見て枠を塗るが、
枠が3つなので 4人目には塗る先が無い。
足りないのは枠であって、データでも塗り方でもない。

そこで `113_ui_text_expand` と同じ形にする。
ボタンを1枚足し、押すと帯が上へ伸びて足りないぶんの枠が現れる。
もう一度押すと元の3枠に戻る。
名簿・セーブ・戦闘には一切触らない。

## 枠を増やす（型を名指ししない）

枠は今そこに在る枠を複製して作る（`panel.clone`）。
`ClickableFloatLayout` も `StencilFloatLayout` も、こちらからは名前しか分からない。
`type(cell)()` ならそのビルドが持っているクラスがそのまま使われるので、
名指しせずに同じ形が作れる。
中身（立ち絵の `Image` など）も同じやり方で降りて写す。

複製した枠は `hud.party_cells` に追記する。
この並びの添字が `on_member_label_press(label_index)` の相手そのものなので（GAME.md
§2.8）、追記しておけば押したときの経路がゲーム自身のものになる。
並べ替えてはいけない。
添字がずれると、押した相手と話す相手が食い違う。

### 埋めるのはまずゲームに任せる

枠を足したら、先に `hud.update_party_display()` を1回呼ぶ。
`party_cells` をなめて塗るビルドなら、
それだけで4人目が出る（こちらは塗り方を知らずに済む）。

塗られなかったときだけ自分で埋める。
そのときも埋め方は発明しない。
既に埋まっている枠と `party_members` のその相手のデータを突き合わせ、
文字列が一致した場所を「そこに入る値」とみなす（`panel.learn_fields`）。
立ち絵のパスがどのキーから来るのかを、こちらが決め打ちしない。

### 枠線と、中身の見え方

枠線はウィジェットの canvas に描かれているので、
複製には付いてこない（足した枠だけ枠線が無い状態になる）。
線を自分で引くのではなく、`scripts.hud.new_hud` の `add_border(widget)` を借りる。
色も太さも寸法追従もゲームのものになる。

中身の大きさも複製では食い違う（立ち絵が枠の左へはみ出す）。
ゲームの枠は絵を縦横比のまま置いて `StencilFloatLayout` で切り取っているが、
複製ではその切り取りが効いていない。
そこで**見本の枠を測って、
同じ相対位置・同じ大きさを複製に入れ直す**（`panel.sync_geometry`）。
中身を入れた後に呼ぶ。
立ち絵を差し替えると絵の大きさが変わるので、入れる前に合わせても意味が無い。

## 伸びる向き（上だけ）と、行を実測の座標で置くこと

帯の下端は動かさない。
Kivy の `y` は下端なので、`y` を据え置いて
`height` だけ増やすと下端が動かず上へ伸びる。
帯の下には画面の縁しか無く、上に在るのは背景画像なので、下端が動かないことは、
そのまま「他をずらさない」になる。

**枠は比率ではなく実測の座標で置く**（`panel.pin`）。
最初は各枠の `size_hint_y` を `1/行数` に割り直していたが、
ゲームが使っているのは `0.33` という丸めた比率で、
こちらの `1/4`（＝0.25）と食い違う。
伸びた帯に当て直すと、その差で **枠が数 px ずれる**。
そこで行の座標を実測から作る。
下の3行は元の3枠が居た位置そのもの、その上は行の送り幅（隣り合う枠の y の差。`panel.row_pitch`）ぶんずつ積む。
帯の高さも同じだけ足す（倍率ではなく足し算。枠線は帯より数 px 大きいので、
倍率で配ると差まで倍になる）。

見せる行数の上限は2通りから選ぶ（`ROWS_LIMIT`）。
「人数で決める」は `MAX_ROWS` と窓に入る行数の小さい方。
「窓の高さで決める」は、帯の上端が窓の高さの `MAX_HEIGHT` を越えない行数。
どちらでも元の行数を下回らない。

## 溢れたらページで送る

上限より仲間が多いときは、枠を仲間全員ぶん作り、見せるのはそのうち1ページぶんにする。
1ページは上限の行数と同じ人数で、ページどうしは重ねない。
最後のページが1ページに満たなければ、帯をその人数ぶんまで縮める（元の3行よりは縮めない）。
帯が縮むと黒い板と隠したボタンも合わせ直す（縮んで重ならなくなった相手は戻す）。

最後のページを後ろへ詰めて空の行を作らない形は実機で外した。
2ページ目に1ページ目の仲間が混ざって見え、送った先に誰が増えたのかが分からない。

中身を差し替えて送るのではなく、**枠の置き場所を入れ替えて送る**。
ゲームは帯の子を足した順に塗り、押下の相手も `party_cells` の添字で決める。
中身を差し替える形だと、塗り直しのたびにゲームと取り合いになり、押した相手も食い違う。
枠の置き場所だけを変えれば、塗るのも押下の行き先を決めるのもゲームのままで済む。

今のページの枠は行に置き、それ以外は窓の外（`OFFSTAGE`）へ出す。
`opacity` / `disabled` では隠さない。
Kivy は無効なウィジェットに触れた時点で触りを止めるので、見えない当たり判定が残る。

どのページも、`party_cells` の添字の順に**上の行から**置く。
広げると元の3人も帯の上の方へ移り、2ページ目以降は窓の外へ出る。
下の3行に元の3人を据え置き、4人目以降をその上へ積む形は実機で外した。
読む順（上から 8,7,6,5,4,1,2,3）とページの順が食い違い、送った先の並びが追えない。

枠の中身は座標で置かれていて親に付いてこないことがあるので、
付いてこなかった子だけを同じ量ずらす（`panel.move_to`）。
畳むときは、先に元の枠を中身ごと元の場所へ連れ戻してから元の寸法へ戻す。

送るボタン（◀ ▶）は切り替えボタンの左に並べ、ページが2つ以上あるときだけ置く。
要らないときは隠さずに入れ物から外す（理由は上と同じ）。
端のページでは、それ以上送れない側を薄くして押せなくする。

枠線・背景は帯とは別のウィジェットが描いていることがあるので、**今その帯と同じ場所に同じ大きさで置かれているもの**を仲間として一緒に伸ばす（`panel.family_of`。
これが無いと `113_` と同じく「中身だけ広がって枠線が残る」）。

## 重なったところの始末（2通り）

帯を上へ伸ばすと、そこに元から在ったものが帯の下に入る。
相手によって手が違う。

### ゲームのもの: 黒い板を1枚敷く（相手には触らない）

足した枠は背景を持たない（絵と枠線だけ）ので、
下にあるゲームの選択肢ボタンが透けて見え、
押せてしまう（下の「会話する」の文字が枠に重なる）。
そこで、新しく覆った矩形に不透明な板を1枚敷く（`panel.make_blocker`）。

* 見た目。
  板が不透明なので、下の文字は見えない
* 当たり判定。
  Kivy は「無効なウィジェットに触れたら `True` を返す」ので、
  `disabled=True` の板で触りが止まり、下へ抜けない
* 戻すとき。
  板を外すだけ。
  **ゲームの状態は1つも書き換えていない**

板を帯の中に入れてはいけない。
ゲームの `update_party_display` は帯の子を 1つずつ「パーティの枠」として塗るので、
枠の形をしていない板が混じると `cell.children[0]` が `IndexError` で落ちる（GAME.md
§2.8）。

> 他人の入れ物に、他人が数えている物と違う物を混ぜない。

板は HUD 直下の入れ物へ、帯のすぐ後ろに入れる（`panel.behind_index`）。
Kivy は `children` を逆順に描くので、ここは「帯より下・ゲームのボタンより上」になる唯一の位置で、
触りの判定でも帯より後になる。
だから枠の押下は今までどおり枠に届き、その外側は板で止まる。

### MOD が足したもの: 隠して無効にする

`113_ui_text_expand` の切り替えボタンは、既定でまさにこの帯の真上に出る。
これは板より上に描かれるので板では隠れない。
広げている間は **見えなくし、かつ押せなくする**（`opacity=0` と `disabled=True` の両方。
片方だけでは「見えないのに押せる」か「押せないのに見える」が残る）。
加えて当たり判定を「どこにも当たらない」に差し替える（ローダの `ui.show_widget`）。
隠す相手は帯より手前に居て、隠れる場所は足した行の枠の上になる。
Kivy は無効なウィジェットの矩形で触りを止めるので、差し替えないとその枠への押下を吸う。

ただし、こうしてよいのは MOD が足したボタンだけ。
見るのは HUD 直下の入れ物の直接の子だけにする（`panel.coverable`）。
木を降りて「`disabled` を持つもの」を全部拾う作りにすると、**ゲームの選択肢ボタンまで掴んで、
戻したあとも押せなくなる**（GAME.md §2.8）。
理由は控えの取り方にある。
ゲームは応答待ちの間だけ選択肢を無効にするので、
その瞬間に控えると「無効」を控えることになり、畳んだときにそれを書き戻して、
ゲームが有効に戻した後でも無効に落とす。

> 他人が管理している状態を控えて書き戻してはいけない。
> 控えた瞬間と書き戻す瞬間の間に、持ち主がその値を変えている。

MOD が足すボタンはその入れ物の直接の子になる（`get_current_screen_root` を壊さないため、
こちらも `113_` もそこへ足す決まり）。
ゲームの選択肢はもっと深い入れ物の中に居るので、この網には入らない。
念のため `hud.buttons` / `right_buttons` / `icon_buttons` /
`party_cells` の中身も避ける（`panel.game_buttons`。
名前で引くのが「触る」ためではなく避けるためなので、
引けなくなっても危ない側へ倒れない）。

こちらのボタンは対象外。
隠すと戻す手段が無くなる。

畳むときは、畳めるかどうかに関わらず必ず先に戻し、板も外す。
加えて注入のたびに1回、隠しっぱなしの相手と置き去りの板が無いか木を掃く（`heal`）。
押せないボタンや見えない板が画面に残るのは遊べなくなることなので、
注入し直せば直る状態にしておく。

## 元に戻せること

戻すために覚えるのは、こちらが触る前の寸法一式（帯と各枠の `size_hint` / `size` / `pos` /
`pos_hint`）。
これを**帯のウィジェット自身に持たせる**（`DESIGN_ATTR`）。
MOD 側の変数に持つと、注入し直したときに「広げた後の寸法」を設計値として控えてしまい、押すたびに帯が育つ（`112_` が
`line_height` で踏んだ罠と同じ）。
広がっている帯からは絶対に控えない。

## 仲間が増えた・減ったとき

その場で当て直す。
画面の側（`party_members`）は `InstantaleApp.update_party_member` が
0.1 秒ごとに入れ直すので、放っておいてもいずれ追いつく。
ただし「雇った瞬間に枠が増える」「別れた瞬間に減る」を確かめられるのは名簿が動いた地点だけなので、
`add_party_member` / `remove_party_member` からも直に当て直す。

名簿が動いた直後はまだ画面の側が古い（入れ直しは次の周期）。
だから次のフレームと、周期をまたいだ後（`REFRESH_DELAY`）の2回に分けて当てる。
`upkeep` は何度呼んでも同じ結果になるので重ならない。

中身は**行数が変わらなくても見直す**。
1人抜けて1人入れば人数は同じままだが顔ぶれは変わるので、
行数の変化だけを合図にすると古い顔が残る。
毎回呼ぶかわりに、入っている id の列が同じなら何もしない。

## 窓の大きさが変わったとき

塗り直し（`update_party_display` /
`update_display_text`）は中身が変わったときにしか来ない。
**窓だけ変えられるとこちらは何も気付けず**、控えている寸法は古い窓の値のまま残る。
そこで `Window.on_resize` を直に拾う（`watch_window`）。
拾った後は「畳む → 控えを捨てる → 1フレーム置いて控え直して当て直す」の順。
間に挟まる1フレームで、ゲームが自分の寸法を入れ直す。

## キャラクターシートを開いている間

帯を元の3枠に戻し、切り替えボタンと ◀ ▶ を外す。
広げたいという意思（`state["expanded"]`）と見ていたページは変えないので、シートを閉じると元の姿に戻る。

## 触らないもの

名簿（`app.party` / `game_variables['party']`）、`party_members` の中身、セーブ、
戦闘。
このMODが変えるのは帯と枠の寸法、複製した枠、自分で足したボタン1枚だけ。
剥がす（`--unload`）とフックは外れるが、
足した枠とボタンはゲームのプロセスに残る（TECH.md §3.10）。
"""

import weakref

from instantale_modloader import frames, i18n, ui
# `hud` は MOD の中で HUD の部品を指す名前に使っているので、窓口は hud_window の名で引く。
from instantale_modloader import hud as hud_window

from . import button as toggle_button
from . import panel as party_panel

t = i18n.translator(__file__)

LOG_BASENAME = "party_expand.log"

# 広げる行数の決め方。
# 「人数で決める」は MAX_ROWS まで（窓に入る行数でも頭打ち）。
# 「窓の高さで決める」は、帯の上端が窓の高さの MAX_HEIGHT を越えない行数まで。
BY_COUNT = "人数で決める"
BY_WINDOW = "窓の高さで決める"
ROWS_LIMIT = BY_COUNT

# 広げたときに何行まで増やすか（「人数で決める」のとき）。
# 窓に入る行数と、この値の小さい方で頭打ち。
MAX_ROWS = 8

# 帯の上端をどこまで上げてよいか（「窓の高さで決める」のとき）。
# 窓の高さに対する割合で、窓の下端から測る。
MAX_HEIGHT = 0.6

# 広げている間、帯に重なるボタンを隠して押せなくするか。
HIDE_COVERED = True

# ボタンの置き場所。
# 既定はパーティ欄（画面右の帯）のすぐ上・右寄せ。
# `113_ui_text_expand` のボタンは同じ帯の上の左寄せなので、ぶつからない。
BUTTON_CORNER = "帯の上"

# ボタンの絵柄。
# 線で描くので画像ファイルは要らない（背景なし・白）。
# 「文字」を選ぶと LABEL_EXPAND / LABEL_RESTORE の文字ボタンになる。
ICON = "二重山形"

# 線の太さ（px）と濃さ（0〜1）。
# 背景に溶けるなら濃さを上げる。
ICON_WIDTH = 2.0
ICON_ALPHA = 0.85

# ボタンの高さ（px）。
# アイコンなら正方形、文字ならこの 2 倍の幅。
BUTTON_SIZE = 32

# ボタンの文字（絵柄に「文字」を選んだときだけ使う）。
# 押すと入れ替わる。
LABEL_EXPAND = "仲間"
LABEL_RESTORE = "戻す"
# 上の2つの既定の原文。設定が既定のままのときだけ今の言語の訳で出す（手で書いた文字は書いたまま）。
DEFAULT_LABEL_EXPAND_TEXT = i18n.mark("仲間")
DEFAULT_LABEL_RESTORE_TEXT = i18n.mark("戻す")

# 仲間が枠に収まっているときもボタンを出すか。
# 既定は出さない（押しても何も起きないボタンを常設しない）。
ALWAYS_SHOW_BUTTON = False

# 起動した直後から広げておくか。
START_EXPANDED = False

# 広げた帯が窓に占めてよい割合。
# 窓の縁まで詰めない。
MAX_FILL = 0.98

# 隠す相手の大きさの上限（窓の面積に対する割合）。
# これより大きいものはボタンではなく入れ物なので触らない。
MAX_HIDE_AREA = 0.2

# 足した枠の立ち絵の入れ方。
# ゲームの枠は絵の縦横比のまま枠からはみ出させ、
# `StencilFloatLayout` で切り取っているが、
# 複製ではその切り取りが効かない（そのままだと絵が枠の左へはみ出す）。
# どちらに寄せるかを選べるようにする。
FIT_INSIDE = "枠に収める"      # 縦横比のまま枠の中へ収める（はみ出さない）
FIT_FILL = "枠いっぱい"        # 縦横比を無視して枠を埋める（切り取りに近い）
PORTRAIT_FIT = FIT_INSIDE

# 隅ではない置き場所（こちらが座標を入れるもの）と、その余白（px）。
ON_PANEL = "帯の上"
IN_PANEL = "帯の右上"
PLACEMENTS = (ON_PANEL, IN_PANEL)
PANEL_GAP = 4.0
PANEL_INSET = 8.0

# 窓の大きさが変わってから、もう一度当て直すまでの秒数。
RESETTLE_DELAY = 0.3

# 今のページに入らない枠を置く座標（窓の外）。
# 隠すのに `opacity` / `disabled` を使わない。
# Kivy は無効なウィジェットに触れると触りを止めるので、見えない当たり判定が残る。
# 窓の外なら触りが届かない。
OFFSTAGE = -100000.0

# 仲間が増減してから、もう一度当て直すまでの秒数。
# 名簿が動いた直後はまだ画面の側（`party_members`）が古く、
# `InstantaleApp.update_party_member` が 0.1 秒ごとに入れ直している。
# その周期をまたぐだけの間を置く。
REFRESH_DELAY = 0.2

# ウィジェット自身に持たせる控え。
# 注入し直しても残るので、
# 広げた後の寸法を設計値として控え直してしまう事故が起きない。
DESIGN_ATTR = "_instantale_party_design"
EXPANDED_ATTR = "_instantale_party_rows"
EXTRA_ATTR = "_instantale_party_extras"
COVERED_ATTR = "_instantale_party_covered"
BLOCKER_ATTR = "_instantale_party_blocker"
HIDDEN_ATTR = "_instantale_party_was"
MINE_ATTR = "_instantale_party_mine"
BUTTON_ATTR = "_instantale_party_button"
CALLBACK_ATTR = "_instantale_party_callback"
WINDOW_ATTR = "_instantale_party_on_resize"
LAYOUT_ATTR = "_instantale_party_layout"
PAGER_ATTR = "_instantale_party_pagers"
STEP_ATTR = "_instantale_party_page_step"
PAGE_ICON_ATTR = "_instantale_party_page_icon"


def has_own_hit_test(widget):
    """インスタンス自身が `collide_point` を持っているか（持ち主が隠している最中など）。

    持っているなら、それは持ち主の差し替えなので、こちらは足しも外しもしない。
    """
    try:
        return "collide_point" in vars(widget)
    except TypeError:
        return True       # 属性を足せない相手。差し替えられないので外す物も無い


def conceal(widget):
    """重なった相手を隠す。見えなく・押せなくし、**触りは下へ通す**。

    `opacity=0` と `disabled=True` だけでは、Kivy は無効なウィジェットの矩形で触りを止める。
    隠す相手は帯より手前に居て、隠れる場所は足した行の枠の上なので、
    その枠への押下を吸ってしまう。
    当たり判定の差し替えはローダの `ui.show_widget` に任せる。
    控えの3つ目は「差し替えたのがこちらか」で、戻すときに外してよいかを決める。
    """
    was = (frames.attr(widget, "opacity", 1.0), frames.attr(widget, "disabled", False),
           not has_own_hit_test(widget))
    setattr(widget, HIDDEN_ATTR, was)
    ui.show_widget(widget, False)


def reveal(widget, was):
    """控え（`conceal` の3つ組。注入をまたいだ古い2つ組も受ける）から戻す。"""
    if len(was) > 2 and was[2]:
        ui.show_widget(widget, True)      # こちらが差し替えた当たり判定を外す
    widget.opacity, widget.disabled = was[:2]


def apply(ctx):
    # 設定の意思（広げたいか）。
    # 画面を作り直されても引き継ぐので、帯ではなくこちらに持つ。
    # 帯側にあるのは「今その帯が何行か」。
    state = {"expanded": bool(START_EXPANDED), "synced": False,
            "ask_game": True, "busy": False, "stale": False, 
             "healed": False, "game_paints": False,
             "hud": None, "fields": None, "anchor": None,
             "page": 0, "paging": None}

    note = ctx.logger(LOG_BASENAME)
    warn_once = ctx.warner("party expand")

    def guarded(fn):
        """ボタンから呼ばれる処理。ここで投げるとゲームを巻き込む。"""
        try:
            return fn()
        except Exception:
            ctx.log_exc("party expand: toggle failed")
            return None

    schedule = ui.scheduler(ctx, "party expand")

    def rows_now(box):
        """今その帯が何行に広がっているか。触っていない帯では None。

        既定値を必ず渡す。
        `frames.attr` の既定は文字列（`"<missing>"`）なので、
        そのまま真偽で見ると「属性を持たない帯」が全部「広がっている」側に倒れる（`113_` が立ち絵探しで踏んだのと同じ罠。
        VERIFICATION_LOG.md §2.26）。
        """
        value = frames.attr(box, EXPANDED_ATTR, None)
        return value if isinstance(value, int) else None

    # -- 画面のどこを触るか ---------------------------------------------------
    def base_cells(hud):
        """ゲームが作った枠だけ（こちらが足した複製を数えない）。"""
        cells = party_panel.cells_of(hud)
        return [cell for cell in cells if frames.attr(cell, MINE_ATTR) is not True]

    def design_of(hud, box, cells):
        """この帯の元の寸法。最初に見たとき（＝まだ広げていないとき）の値。"""
        saved = frames.attr(box, DESIGN_ATTR)
        if isinstance(saved, dict) and saved.get("family"):
            return saved
        if rows_now(box) is not None:
            # 広がっている帯からは控えない。
            # 今の寸法はこちらが入れた値なので、
            # それを設計値にすると二度と元に戻せない（押すたびに育つ）。
            warn_once("orphan", "the party panel is expanded but its original size "
                                "is gone; leaving it as it is")
            return None
        fresh = party_panel.capture(hud, box, cells)
        if fresh is None:
            return None
        try:
            setattr(box, DESIGN_ATTR, fresh)
        except Exception:
            pass          # 属性を足せない相手でも、この場の1回は動く
        note("design: " + party_panel.describe(fresh))
        return fresh

    def row_limit(design):
        """見せてよい行数の上限。元の行数を下回らない。

        「人数で決める」は MAX_ROWS と窓に入る行数（`MAX_FILL`）の小さい方。
        「窓の高さで決める」は帯の上端が窓の `MAX_HEIGHT` を越えない行数。
        帯の下端は動かないので、使えるのは下端から上の残り。
        """
        base = design["rows"]
        by_window = ROWS_LIMIT == BY_WINDOW
        rows = None if by_window else max(int(MAX_ROWS), base)
        pitch = party_panel.row_pitch(design)
        _width, height = toggle_button.window_size()
        if height and pitch > 0:
            bottom = float(design["pos"][1]) if design["pos"] else 0.0
            share = float(MAX_HEIGHT) if by_window else MAX_FILL
            room = height * share - bottom - float(design["size"][1])
            fit = base + max(int(room // pitch), 0)
            rows = fit if rows is None else min(rows, fit)
        if rows is None:
            rows = base       # 窓が測れないときは伸ばさない（ページ送りだけにする）
        return max(rows, base)

    def plan_for(hud, design):
        """（見せる行数, 枠の総数）。枠は仲間全員ぶん作り、見せるのはそのうちの1ページ。"""
        base = design["rows"]
        total = max(len(party_panel.member_ids(hud)), base)
        return min(total, row_limit(design)), total

    # -- 枠を足す -------------------------------------------------------------
    def press_member(hud, cell):
        """複製した枠が押されたとき。ゲーム自身の経路に流す。

        `on_member_label_press(label_index)` は
        `hud.party_cells[index].member_id` から相手を決める（GAME.md §2.8）。
        複製をその並びに追記してあるので、添字を渡すだけで、
        相手の決め方も効果音も会話の入り方もゲームのままになる。
        """
        app = ui.find_app()
        roster = party_panel.roster_of(hud)
        if app is not None and isinstance(roster, list) and cell in roster:
            press = frames.attr(app, "on_member_label_press")
            if callable(press):
                note("pressed member cell #{}".format(roster.index(cell)))
                return press(roster.index(cell))
        member_id = frames.attr(cell, "member_id", None)
        choose = frames.attr(app, "process_party_member_choice") if app else None
        if callable(choose) and member_id not in (None, frames.MISSING):
            note("pressed member {} (direct)".format(member_id))
            return choose(member_id)
        warn_once("press", "cannot route a press on the added party cells; "
                           "they are display-only in this build")
        return None

    def bind_cell(hud, cell, template):
        """複製した枠に押下先を付ける。入れ先は見本の枠から知る。"""
        def pressed(*_args, **_kwargs):
            return guarded(lambda: press_member(hud, cell))

        names = party_panel.callback_names(template)
        for name in names:
            try:
                setattr(cell, name, pressed)
            except Exception:
                pass
        binder = frames.attr(cell, "bind")
        if callable(binder):
            try:
                cell.bind(on_release=pressed)
            except Exception:
                pass      # 押下のイベントを持たない入れ物（既定はこちら）
        if not names:
            note("no callback slot on the party cell; copies may be display-only")

    def drop_extra(hud, box, cell):
        roster = party_panel.roster_of(hud)
        if isinstance(roster, list) and cell in roster:
            try:
                roster.remove(cell)
            except ValueError:
                pass
        try:
            box.remove_widget(cell)
        except Exception:
            ctx.log_exc("party expand: could not remove an added party cell")

    def extras_of(box):
        kept = frames.attr(box, EXTRA_ATTR)
        if not isinstance(kept, list):
            return []
        return [cell for cell in kept
                if frames.attr(cell, "parent") not in (None, frames.MISSING)]

    def ensure_extras(hud, box, design, count):
        """足りない枠を複製して用意する（多すぎれば減らす）。"""
        extras = extras_of(box)
        template = design["cells"][design["order"][0]]["widget"]
        while len(extras) > count:
            drop_extra(hud, box, extras.pop())
        while len(extras) < count:
            fresh = party_panel.clone(template, ctx.log_exc)
            if fresh is None:
                warn_once("clone", "cannot copy a party cell in this build; "
                                   "the panel is left as the game built it")
                break
            try:
                setattr(fresh, MINE_ATTR, True)
                setattr(fresh, "member_id", None)
            except Exception:
                pass
            try:
                box.add_widget(fresh)
            except Exception:
                ctx.log_exc("party expand: could not add a party cell")
                break
            roster = party_panel.roster_of(hud)
            if isinstance(roster, list):
                roster.append(fresh)
            bind_cell(hud, fresh, template)
            # 枠線は canvas に描かれていて複製には付いてこない。
            # ゲーム自身の描き方を借りて引き直す（実機で「足した枠だけ枠線が無い」）。
            drawn = party_panel.add_border(fresh, ctx.log_exc)
            extras.append(fresh)
            note("added party cell #{} ({}, border by {})".format(
                len(extras), type(fresh).__name__, drawn or "nothing"))
        try:
            setattr(box, EXTRA_ATTR, list(extras))
        except Exception:
            pass
        return extras

    def learn(hud, cells):
        """「枠のどこに何が入るか」を、埋まっている枠から知る。"""
        if state["fields"]:
            return state["fields"]
        for cell in cells:
            member_id = frames.attr(cell, "member_id", None)
            if member_id in (None, frames.MISSING):
                continue
            data = party_panel.member_data(hud, member_id)
            if data is None:
                continue
            fields = party_panel.learn_fields(cell, data)
            if fields:
                state["fields"] = fields
                note("cell fields: {}".format(
                    ", ".join("{}.{} <- {}".format(path, name, key)
                              for path, name, key in fields)))
                return fields
        return []

    def ask_game(hud, extras):
        """先にゲーム自身に塗らせる。塗られたなら、こちらは埋め方を知らずに済む。"""
        if not state["ask_game"]:
            return False
        painter = frames.attr(hud, "update_party_display")
        if not callable(painter):
            state["ask_game"] = False
            return False
        # 前にこちらが入れた id を消してから塗らせる。
        # 残したままだと、注入し直した後に「ゲームが塗った」と取り違え、
        # 次に足した枠が空のまま残る。
        for cell in extras:
            try:
                setattr(cell, "member_id", None)
            except Exception:
                pass
        state["busy"] = True          # 自分のフックへ戻ってこないように
        try:
            painter()
        except Exception:
            ctx.log_exc("party expand: the game's own painter failed")
        finally:
            state["busy"] = False
        painted = all(frames.attr(cell, "member_id", None)
                      not in (None, frames.MISSING) for cell in extras)
        if painted:
            state["game_paints"] = True
            note("the game paints the added cells itself")
            return True
        state["ask_game"] = False
        note("the game leaves the added cells empty; filling them here")
        return False

    def fill_extras(hud, cells, extras):
        """足した枠に、元の枠に入り切らない相手を入れる。塗り直しのたびに呼ぶ。

        人数が同じままでも中身は入れ替わる（1人抜けて1人入る、隊列が変わる）。
        行数の変化だけを合図にすると、そのとき古い顔が残る。
        毎回呼ぶかわりに、**変わっていなければ何もしない**（比べるのは
        id の列だけ）。
        """
        if not extras:
            return
        empty = [cell for cell in extras
                 if frames.attr(cell, "member_id", None) in (None, frames.MISSING)]
        if state["game_paints"]:
            # 塗るのはゲーム自身。
            # こちらが割り込むと取り合いになる。
            # ただし **枠を増やした直後は空のまま**なので、
            # そのときだけ塗り直しを頼む（ゲームは
            # `party_members` が動いたときしか塗らない。
            # 雇い直しで枠が1つ増えた場面がこれ）。
            if not empty or ask_game(hud, extras):
                return
            state["game_paints"] = False  # 塗られなかった。ここからはこちらが埋める
        elif ask_game(hud, extras):
            return
        shown = party_panel.shown_ids(cells)
        remaining = [member_id for member_id in party_panel.member_ids(hud)
                     if member_id not in shown]
        wanted = remaining[:len(extras)]
        if party_panel.shown_ids(extras) == wanted and len(wanted) == len(extras):
            return            # 同じ顔ぶれが同じ順で入っている
        fields = learn(hud, cells)
        for cell, member_id in zip(extras, remaining):
            data = party_panel.member_data(hud, member_id)
            try:
                setattr(cell, "member_id", member_id)
            except Exception:
                pass
            if data is not None and fields:
                party_panel.fill(cell, data, fields, ctx.log_exc)
        note("filled {} added cell(s) with {}".format(len(extras), wanted))

    # -- 重なるボタンを隠す ---------------------------------------------------
    def gained_rect(box, design):
        """帯が新しく覆った矩形（広げる前の上端から、伸びた先まで）。"""
        rect = party_panel.rect_of(box)
        if rect is None or not design["size"]:
            return None
        top = rect[1] + float(design["size"][1])       # 広げる前の上端
        gained = (rect[0], top, rect[2], max(rect[1] + rect[3] - top, 0.0))
        return gained if gained[3] > 0 else None

    def cover_gap(hud, box, design):
        """新しく覆った場所に黒い板を敷く（ゲームのボタンには触らない）。

        足した枠は背景を持たないので、下にあるゲームの選択肢が透けて見え、
        押せてしまう。
        ゲームのボタンを無効にするのは禁じ手（応答待ちの値を控えて書き戻すと選択肢が死ぬ。
        GAME.md §2.8）なので、こちらが1枚敷く。

        板は帯の中に入れてはいけない。
        ゲームの `update_party_display` は帯の子を1つずつ「パーティの枠」として塗るので、枠の形をしていない板が混じると
        `cell.children[0]` が `IndexError` で落ちる（GAME.md §2.8）。
        板は HUD 直下の入れ物へ、帯のすぐ後ろに入れる。
        描画は帯より下、触りの判定は帯より後になるので、
        枠の押下は今までどおり枠に届き、その外側は板で止まる。
        """
        if not HIDE_COVERED:
            return
        gained = gained_rect(box, design)
        if gained is None:
            # 最後のページで帯が元の高さまで縮んだ。
            # 板を残すと、もう帯の外になった場所で触りを止め続ける。
            uncover_gap(box)
            return
        blocker = frames.attr(box, BLOCKER_ATTR, None)
        if blocker is None or frames.attr(blocker, "parent") in (None, frames.MISSING):
            blocker = party_panel.make_blocker(ctx.log_exc)
            if blocker is None:
                return        # 板が作れない環境では敷かない（何も壊さない）
            host = ui.overlay_host(hud)
            index = party_panel.behind_index(host, box)
            if index is None:
                return        # 帯がその入れ物の中に居ない画面では敷かない
            try:
                host.add_widget(blocker, index=index)
            except Exception:
                ctx.log_exc("party expand: could not add the blocker")
                return
            try:
                setattr(box, BLOCKER_ATTR, blocker)
            except Exception:
                pass
            note("covered the new area with a blocker at {} (behind the panel)"
                 .format(tuple(round(value) for value in gained)))
        party_panel.place_blocker(blocker, gained, ctx.log_exc)

    def uncover_gap(box):
        blocker = frames.attr(box, BLOCKER_ATTR, None)
        if blocker is None:
            return
        parent = frames.attr(blocker, "parent")
        if parent not in (None, frames.MISSING):
            try:
                parent.remove_widget(blocker)
            except Exception:
                ctx.log_exc("party expand: could not remove the blocker")
        try:
            setattr(box, BLOCKER_ATTR, None)
        except Exception:
            pass

    def hide_covered(hud, box, design, cells, extras):
        if not HIDE_COVERED:
            return
        gained = gained_rect(box, design)
        if gained is None:
            return
        keep = set(id(shot["widget"]) for shot in design["family"])
        keep.update(id(cell) for cell in list(cells) + list(extras))
        keep.update(party_panel.game_buttons(hud))   # ゲームの選択肢は触らない
        own = frames.attr(hud, BUTTON_ATTR)
        if own not in (None, frames.MISSING):
            keep.add(id(own))         # こちらのボタンを隠すと戻す手段が消える
        keep.update(id(widget) for widget in pagers_of(hud))
        covered = []
        for widget in party_panel.coverable(ui.overlay_host(hud), gained, keep,
                                            toggle_button.window_size(), MAX_HIDE_AREA):
            if frames.attr(widget, HIDDEN_ATTR) is not frames.MISSING:
                covered.append(widget)
                continue              # もう隠してある（控えを上書きしない）
            try:
                conceal(widget)
            except Exception:
                ctx.log_exc("party expand: could not hide a covered widget")
                continue
            covered.append(widget)
            note("hid {} at {} (covered by the panel)".format(
                type(widget).__name__, party_panel.rect_of(widget)))
        try:
            setattr(box, COVERED_ATTR, covered)
        except Exception:
            pass

    def unhide(box):
        covered = frames.attr(box, COVERED_ATTR)
        for widget in covered if isinstance(covered, list) else []:
            was = frames.attr(widget, HIDDEN_ATTR)
            if not isinstance(was, tuple):
                continue
            try:
                reveal(widget, was)
            except Exception:
                ctx.log_exc("party expand: could not show a covered widget again")
            try:
                delattr(widget, HIDDEN_ATTR)
            except Exception:
                # 消せない相手には番人（`frames.MISSING`）を書き戻す。
                # 次に広げたときの「もう隠してある」判定はこれを見て控え直す側に倒れるので、
                # 戻した後の値がそのまま次の控えになる。
                try:
                    setattr(widget, HIDDEN_ATTR, frames.MISSING)
                except Exception:
                    pass
        try:
            setattr(box, COVERED_ATTR, [])
        except Exception:
            pass

    # -- 広げる / 戻す --------------------------------------------------------
    def row_at(design, row, pitch):
        """下から数えて `row` 行目（0 が一番下）の座標。

        下の元の行数ぶんは元の枠の実測どおり。
        その上は一番上の元の枠の上へ、行の送り幅ぶんずつ積む。
        比率で割り直さないので、下の行は元の枠と同じ位置に 1 px も違わず並ぶ。
        """
        base = design["rows"]
        order = design["order"]       # 見た目の上から
        if row < base:
            return design["cells"][order[base - 1 - row]]["pos"]
        top = design["cells"][order[0]]["pos"]
        return (top[0], float(top[1]) + (row - base + 1) * pitch)

    def arrange(design, extras, start, count, visible):
        """枠を並べ直す。今のページの枠を上から順に行へ置き、残りは窓の外へ出す。

        `start` から `count` 人を、`visible` 行の帯の一番上の行から順に置く。
        並べ替えはしない。
        ゲームは帯の子を足した順に塗り、押下の相手も `party_cells` の添字で決めるので、
        並びを変えると塗る相手と押した相手が食い違う。
        変えるのは各枠の座標だけ。

        座標は比率ではなく実測で入れる（`pin`）。
        比率（`size_hint` / `pos_hint`）で置き直すと、
        ゲームが使っている 0.33 のような丸めた比率と、
        こちらが割り直した 1/4・1/5 が食い違って枠が数 px ずれる。
        """
        pitch = party_panel.row_pitch(design)
        base = design["rows"]
        top = design["cells"][design["order"][0]]
        widgets = [shot["widget"] for shot in design["cells"]] + list(extras)
        for index, widget in enumerate(widgets):
            shot = design["cells"][index] if index < base else top
            slot = index - start          # ページの中で上から何番目か
            if 0 <= slot < count:
                x, y = row_at(design, visible - 1 - slot, pitch)
            else:
                x, y = OFFSTAGE, OFFSTAGE
            party_panel.pin(shot, widget, x, y)
        return pitch

    def align(design, extras):
        """足した枠の中身を、見本の枠と同じ見え方に合わせる。

        中身を入れた後に呼ぶ。
        立ち絵を差し替えると絵の大きさが変わるので、
        入れる前に合わせても意味が無い（実機で立ち絵が枠の左へはみ出した）。
        """
        top = design["cells"][design["order"][0]]["widget"]
        for cell in extras:
            party_panel.sync_geometry(top, cell, PORTRAIT_FIT == FIT_FILL,
                                      ctx.log_exc)

    def layout_key(box, design, extras):
        """`align` と `cover_gap` が読む寸法をまとめた値（見本と足した枠の中身・帯・板）。"""
        top = design["cells"][design["order"][0]]["widget"]
        blocker = frames.attr(box, BLOCKER_ATTR, None)
        parent = frames.attr(blocker, "parent", None) if blocker is not None else None
        return (party_panel.geometry_key(top),
                tuple(party_panel.geometry_key(cell) for cell in extras),
                party_panel.rect_of(box), tuple(design["size"] or ()),
                id(blocker), id(parent),
                party_panel.rect_of(blocker) if blocker is not None else None)

    def expand(hud, box, cells, design):
        base = design["rows"]
        rows, total = plan_for(hud, design)
        if total <= base:
            return collapse(hud, box)      # 全員が元の枠に収まっている
        # 1ページ＝`rows` 人。ページどうしは重ねない。
        # 最後のページが1ページに満たなければ、帯をその人数ぶんまで縮める
        # （元の行数よりは縮めない。足りない行は空のまま）。
        pages = -(-total // rows)
        page = min(max(int(state["page"]), 0), pages - 1)
        state["page"] = page
        state["paging"] = (page, pages) if pages > 1 else None
        start = page * rows
        count = min(rows, total - start)
        visible = max(count, base)
        layout = (page, start, count, visible)
        pitch = party_panel.row_pitch(design)
        delta = pitch * (visible - base)
        height = float(design["size"][1]) + delta
        extras = extras_of(box)
        if (rows_now(box) == visible and len(extras) == total - base
                and frames.attr(box, LAYOUT_ATTR, None) == layout
                and ui.close_enough(frames.attr(box, "height"), height)):
            # もう広がっている。
            # 寸法には触らないが、中身は毎回見直す。
            # 人数が同じままでも顔ぶれは入れ替わる（1人抜けて1人入る）し、
            # ゲームが枠を塗り替えると絵の大きさが変わる。
            fill_extras(hud, cells, extras)
            # 見え方と板の寸法は、見本・足した枠・帯・板のどれかが動いたときだけ合わせ直す
            # （塗り直しは本文の1文字ごとに来る。動いていなければ合わせ直しても同じ形になる）。
            if layout_key(box, design, extras) != state.get("geometry"):
                align(design, extras)
                cover_gap(hud, box, design)
                state["geometry"] = layout_key(box, design, extras)
            if state.get("rehide"):
                # `heal` が隠していたものを戻した（広げたまま注入し直した）。帯に重なるものを隠し直す
                state["rehide"] = False
                hide_covered(hud, box, design, cells, extras)
            return False
        for shot in design["family"]:
            party_panel.grow(shot, delta)
        extras = ensure_extras(hud, box, design, total - base)
        if not extras:
            for shot in design["family"]:
                party_panel.restore(shot, move=False)
            state["paging"] = None
            return False          # 枠を足せないビルドでは帯も伸ばさない
        arrange(design, extras, start, count, visible)
        fill_extras(hud, cells, extras)
        align(design, extras)         # 中身を入れた後に見え方を合わせる
        cover_gap(hud, box, design)   # 新しく覆った場所を黒い板で塞ぐ
        # 帯はページごとに伸び縮みする。
        # 前に隠したものを一度戻してから、今の帯に重なるものだけ隠し直す。
        # 戻さずに控えを上書きすると、縮んで重ならなくなった相手が隠れたまま残る。
        unhide(box)
        hide_covered(hud, box, design, cells, extras)
        try:
            setattr(box, EXPANDED_ATTR, visible)
            setattr(box, LAYOUT_ATTR, layout)
        except Exception:
            pass
        schedule(lambda: clamp_all(design))
        note("expanded to {} row(s) showing #{}-#{} of {} (page {}/{}), "
             "height {:.0f} (design {:.0f}, pitch {:.0f})"
             .format(visible, start + 1, start + count, total, page + 1, pages,
                     height, design["size"][1], pitch))
        return True

    def collapse(hud, box):
        # 畳めるかどうかに関わらず、隠したものは必ず先に戻す。
        # 途中で降りる道のどれかが unhide を飛ばすと、
        # 隠したボタンが押せないまま残る。
        unhide(box)
        uncover_gap(box)
        state["paging"] = None
        design = frames.attr(box, DESIGN_ATTR)
        if not isinstance(design, dict) or rows_now(box) is None:
            return False          # 触っていない帯は戻す必要もない
        # 広げている間、元の枠は別の行か窓の外に居る。
        # 中身ごと元の場所へ連れ戻してから寸法を戻す。
        # `pos_hint` を戻すだけでは入れ物が寄せ直すのは枠だけで、
        # 座標で置かれた中身が取り残される。
        for shot in design["cells"]:
            if shot["pos"]:
                party_panel.move_to(shot["widget"], *shot["pos"])
        for cell in extras_of(box):
            drop_extra(hud, box, cell)
        try:
            setattr(box, EXTRA_ATTR, [])
        except Exception:
            pass
        try:
            for shot in design["cells"]:
                party_panel.restore(shot, move=True)
            for shot in design["family"]:
                party_panel.restore(shot, move=True)
        except Exception:
            ctx.log_exc("party expand: could not restore the panel")
            return False
        try:
            setattr(box, EXPANDED_ATTR, None)
            setattr(box, LAYOUT_ATTR, None)
        except Exception:
            pass
        note("restored to {} row(s)".format(design["rows"]))
        return True

    def clamp_all(design):
        """伸びた帯を窓の内側へ。仲間は同じ量だけ動かす。

        位置を決めているのは `pos_hint` を持たない相手なので、
        その最初の1つを基準にする。
        `pos_hint` を持つ相手は親の中で寄せ直されるので触らない。
        """
        movable = [shot for shot in design["family"] if not shot["pos_hint"]]
        if not movable:
            return
        box = movable[0]["widget"]
        before = party_panel.numbers(frames.attr(box, "pos"), 2)
        toggle_button.clamp(box)
        after = party_panel.numbers(frames.attr(box, "pos"), 2)
        if not before or not after:
            return
        shift_x, shift_y = after[0] - before[0], after[1] - before[1]
        if not shift_x and not shift_y:
            return
        for shot in movable[1:]:
            widget = shot["widget"]
            try:
                widget.x, widget.y = widget.x + shift_x, widget.y + shift_y
            except Exception:
                ctx.log_exc("party expand: could not move a panel widget")

    def heal(hud):
        """注入のたびに1回だけ、**隠しっぱなしのものを全部戻す**。

        画面を作り直された・注入をまたいだ・こちらが途中で落ちた。
        どの道でも、隠したまま行方不明になった相手が残りうる。
        押せないボタンが画面に居座るのは遊べなくなることなので、
        控え（`HIDDEN_ATTR`）を持つ相手を木から拾い直して戻す。
        注入し直せば直る状態にしておく。
        """
        restored = 0

        def descend(widget, depth):
            if frames.attr(widget, party_panel.BLOCK_RECT_ATTR, None) is not None:
                # 置き去りになった黒い板。
                # そこの触りを止め続けるので必ず外す。
                parent = frames.attr(widget, "parent")
                if parent not in (None, frames.MISSING):
                    try:
                        parent.remove_widget(widget)
                    except Exception:
                        ctx.log_exc("party expand: could not remove a stray blocker")
                return 1
            was = frames.attr(widget, HIDDEN_ATTR)
            if isinstance(was, tuple):
                try:
                    reveal(widget, was)
                except Exception:
                    ctx.log_exc("party expand: could not restore a stranded widget")
                try:
                    delattr(widget, HIDDEN_ATTR)
                except Exception:
                    pass
                return 1
            found = 0
            if depth < party_panel.MAX_DEPTH:
                for child in party_panel.children_of(widget):
                    found += descend(child, depth + 1)
            return found

        try:
            restored = descend(hud, 0)
        except Exception:
            ctx.log_exc("party expand: could not sweep for stranded widgets")
        if restored:
            note("restored {} widget(s) that were left hidden".format(restored))
            # 広げたまま注入し直した帯は、次の `expand` が近道に入って隠し直さない。印を立てて隠し直させる
            state["rehide"] = True

    def adopt(box):
        """注入し直したときに、画面の今の姿を意思として引き継ぐ。

        `apply()` は何度でも呼ばれる（TECH.md §3.6）。
        MOD 側の変数は作り直されるので、ここで読み直さないと「広げて遊んでいたのに、
        注入し直した拍子に戻る」。
        """
        if state["synced"]:
            return
        state["synced"] = True
        raw = frames.attr(box, EXPANDED_ATTR)
        if raw is frames.MISSING:
            return        # まだ触ったことのない帯。設定（START_EXPANDED）に従う
        state["expanded"] = isinstance(raw, int)
        layout = frames.attr(box, LAYOUT_ATTR, None)
        if isinstance(layout, tuple):
            state["page"] = layout[0]     # 見ていたページも引き継ぐ

    def apply_state(hud):
        """今の意思（広げたいか）を、今の帯に当てる。

        キャラクターシートが開いている間は畳んでおく。意思は変えないので、閉じれば元の広さに戻る。
        """
        if state["stale"] or state["busy"]:
            return            # 窓の組み直しの最中／ゲームの塗り直しの最中
        cells = base_cells(hud)
        if not cells:
            warn_once("cells", "no party cells on this screen; "
                               "leaving the panel as the game built it")
            return
        box = party_panel.panel_of(cells)
        if box is None:
            warn_once("panel", "the party cells have no container to grow")
            return
        adopt(box)
        design = design_of(hud, box, cells)
        if design is None:
            return
        if state["expanded"] and not hud_window.sheet_open(hud):
            expand(hud, box, cells, design)
        else:
            collapse(hud, box)

    def overflowing(hud):
        """枠に収まらない仲間が居るか（ボタンを出すかどうかの判断）。"""
        cells = base_cells(hud)
        return bool(cells) and len(party_panel.member_ids(hud)) > len(cells)

    # -- 窓の大きさが変わったとき --------------------------------------------
    def rebuild(hud):
        """窓が変わった後に、控えを取り直して当て直す。

        1. 先に元の寸法へ戻す（広げていたなら畳む）。
           ここで戻さずに控えだけ捨てると、次に控えるのは「広げた後の寸法」になる
        2. 畳めたときだけ控えを捨てる
        3. さらに次のフレームで当て直す。
           畳んだ直後はまだ古い寸法が入っているので、
           その場で控え直すと古い窓の値を新しい設計値にしてしまう
        """
        cells = base_cells(hud)
        box = party_panel.panel_of(cells) if cells else None
        if box is not None:
            collapse(hud, box)
            if rows_now(box) is None:
                try:
                    setattr(box, DESIGN_ATTR, None)
                except Exception:
                    pass      # 捨てられなくても、次の当て直しで寸法は合う

        def resettled():
            state["stale"] = False
            upkeep(hud)

        schedule(resettled)

    def on_window_resize(*_args):
        reference = state.get("hud")
        hud = reference() if reference is not None else None
        if hud is None:
            return
        # 組み直しが済むまで寸法は測らない。
        # ここを止めておかないと、
        # 途中の（古い窓のままの）寸法を新しい設計値として控えてしまう。
        state["stale"] = True
        schedule(lambda: rebuild(hud))
        schedule(lambda: upkeep(hud), RESETTLE_DELAY)

    #: 窓の大きさが変わったら塗り直す。結ぶのは1本だけ（ローダの語彙）。
    watch_window = ui.window_watcher(ctx, on_window_resize, WINDOW_ATTR, "party expand")

    # -- ボタン --------------------------------------------------------------
    def button_text():
        if ICON != toggle_button.AS_TEXT:
            return ""         # アイコンで示すので文字は出さない
        if state["expanded"]:
            return t(DEFAULT_LABEL_RESTORE_TEXT) if LABEL_RESTORE == DEFAULT_LABEL_RESTORE_TEXT else LABEL_RESTORE
        return t(DEFAULT_LABEL_EXPAND_TEXT) if LABEL_EXPAND == DEFAULT_LABEL_EXPAND_TEXT else LABEL_EXPAND

    def toggle(hud):
        state["expanded"] = not state["expanded"]
        if not state["expanded"]:
            state["page"] = 0     # 次に広げたときは1ページ目から
        note("pressed: {}".format("expand" if state["expanded"] else "restore"))
        apply_state(hud)
        widget = frames.attr(hud, BUTTON_ATTR)
        if widget not in (None, frames.MISSING):
            try:
                widget.text = button_text()
            except Exception:
                ctx.log_exc("party expand: could not relabel the button")
            place_button(hud, widget)     # 帯が動いたぶんを追い、向きも描き直す
        ensure_pagers(hud)

    def place_button(hud, widget):
        """置き直す。塗り直しのたびに呼ぶ（帯は伸び縮みする）。"""
        if BUTTON_CORNER not in PLACEMENTS:
            toggle_button.paint(widget, ICON, state["expanded"],
                                ICON_WIDTH, ICON_ALPHA, ctx.log_exc)
            return
        cells = base_cells(hud)
        box = party_panel.panel_of(cells) if cells else None
        rect = party_panel.rect_of(box) if box is not None else None
        if rect is not None:
            try:
                widget.pos_hint = {}          # 位置はこちらが入れる
                if BUTTON_CORNER == IN_PANEL:
                    inset = toggle_button.upx(PANEL_INSET)
                    widget.x = rect[0] + rect[2] - widget.width - inset
                    widget.y = rect[1] + rect[3] - widget.height - inset
                else:
                    # 帯のすぐ上・右寄せ。
                    # `113_` のボタン（左寄せ）と並ばない。
                    widget.x = rect[0] + rect[2] - widget.width
                    widget.y = rect[1] + rect[3] + toggle_button.upx(PANEL_GAP)
            except Exception:
                ctx.log_exc("party expand: could not place the button")
                return
            toggle_button.clamp(widget)
            toggle_button.paint(widget, ICON, state["expanded"],
                                ICON_WIDTH, ICON_ALPHA, ctx.log_exc)
            remember(rect)
            return
        # 帯が見つからない画面（会話前・戦闘中など）では隅に落とす。
        if not widget.pos_hint:
            widget.pos_hint = dict(toggle_button.CORNERS["右上"])
        toggle_button.paint(widget, ICON, state["expanded"],
                            ICON_WIDTH, ICON_ALPHA, ctx.log_exc)

    def remember(rect):
        """置き場所が変わったときだけ記録する（毎フレームは書かない）。"""
        where = tuple(round(value) for value in rect)
        if state.get("anchor") != where:
            state["anchor"] = where
            note("button placed by the panel at {}".format(where))

    def font_of(hud):
        """ボタンの文字に使うフォント。本文のラベルから写す（豆腐にしない）。

        `frames.text_of` で受けるのは、`hud.text_display` が None のとき
        `frames.attr(None, "font_name")` が文字列の番人（`"<missing>"`）を返し、
        `isinstance(str)` を素通りして**フォント名として代入されてしまう**ため（TECH.md
        §5.2）。
        取れなければ Kivy の既定に任せる。
        """
        name = frames.text_of(frames.attr(hud, "text_display", None), "font_name")
        return name or None

    def mark_bound(callback, hud):
        """押下先に「この注入がこの HUD 用に結んだ」印を付けて返す（`bound_here` が見る）。"""
        callback.expand_state = state
        callback.expand_hud = hud
        return callback

    def bound_here(previous, hud):
        """前に結んだ押下先が、この注入（`state`）がこの HUD 用に結んだものか。

        `114_` の `still_held` と同じ考え方。前の注入の手や別の HUD の手なら偽（結び直す）。
        """
        return (getattr(previous, "expand_state", None) is state
                and getattr(previous, "expand_hud", None) is hud)

    def ensure_button(hud):
        """ボタンを1枚だけ足す。既にあれば押下先だけ今の注入へ付け替える。

        キャラクターシートが開いている間は外す（見えなくするだけだと、下にあるものへの押下を止める）。
        """
        widget = frames.attr(hud, BUTTON_ATTR)
        if hud_window.sheet_open(hud):
            detach(widget)
            return
        if widget in (None, frames.MISSING):
            if not base_cells(hud):
                return    # パーティ欄が無い画面（会話前・戦闘中）には足さない
            widget = toggle_button.make(font_of(hud), button_text(), BUTTON_SIZE, ICON,
                                        {} if BUTTON_CORNER in PLACEMENTS
                                        else toggle_button.CORNERS.get(
                                            BUTTON_CORNER,
                                            toggle_button.CORNERS["右上"]))
            if widget is None:
                warn_once("button", "kivy Button unavailable; no toggle will be shown")
                return
            setattr(hud, BUTTON_ATTR, widget)
        host = ui.overlay_host(hud)
        parent = frames.attr(widget, "parent")
        if parent is not host:
            if parent not in (None, frames.MISSING):
                try:
                    parent.remove_widget(widget)
                except Exception:
                    ctx.log_exc("party expand: could not detach the toggle button")
            try:
                host.add_widget(widget)     # 既定は先頭挿入＝一番上に描かれる
            except Exception:
                ctx.log_exc("party expand: could not add the toggle button")
                return
            note("button added to {} at {}".format(type(host).__name__, BUTTON_CORNER))

        # 押下先の付け替え。
        # 注入し直したとき、古い注入の切り替えを呼び続けないため。
        # 塗り直しは本文の1文字ごとに来るので、この注入がこの HUD 用に結んだ手なら結び直さない（`bound_here`）。
        previous = frames.attr(widget, CALLBACK_ATTR)
        if not bound_here(previous, hud):
            if previous not in (None, frames.MISSING):
                try:
                    widget.unbind(on_release=previous)
                except Exception:
                    pass

            def callback(_instance=None, _hud=hud):
                return guarded(lambda: toggle(_hud))

            try:
                widget.bind(on_release=mark_bound(callback, hud))
                setattr(widget, CALLBACK_ATTR, callback)
            except Exception:
                ctx.log_exc("party expand: could not bind the toggle button")
                return
        try:
            widget.text = button_text()
        except Exception:
            pass
        # 収まっているときは出さない（押しても何も起きないボタンを常設しない）。
        toggle_button.show(widget, bool(ALWAYS_SHOW_BUTTON) or overflowing(hud)
                           or state["expanded"])
        place_button(hud, widget)

    # -- ページ送り ------------------------------------------------------------
    def pagers_of(hud):
        pagers = frames.attr(hud, PAGER_ATTR, None)
        return list(pagers) if isinstance(pagers, tuple) else []

    def detach(widget):
        parent = frames.attr(widget, "parent")
        if parent in (None, frames.MISSING):
            return
        try:
            parent.remove_widget(widget)
        except Exception:
            ctx.log_exc("party expand: could not detach a page button")

    def turn_page(hud, step):
        paging = state["paging"]
        if not state["expanded"] or paging is None:
            return
        page = min(max(paging[0] + step, 0), paging[1] - 1)
        if page == paging[0]:
            return
        state["page"] = page
        note("page {} -> {}".format(paging[0] + 1, page + 1))
        apply_state(hud)
        # 最後のページでは帯が縮むので、切り替えボタン（と、その横の ◀ ▶）を帯に付いて動かす。
        widget = frames.attr(hud, BUTTON_ATTR)
        if widget not in (None, frames.MISSING):
            place_button(hud, widget)
        ensure_pagers(hud)

    def ensure_pagers(hud):
        """◀ ▶ を、ページが2つ以上あるときだけ置く。

        要らないときは隠すのではなく入れ物から外す。
        `opacity=0` と `disabled=True` で隠すと、Kivy は無効なウィジェットに触れた時点で触りを止めるので、
        見えないボタンがその下の選択肢への押下を吸う。
        """
        pagers = pagers_of(hud)
        if not state["expanded"] or state["paging"] is None:
            for widget in pagers:
                detach(widget)
            return
        if len(pagers) != 2:
            pagers = []
            for step in (-1, 1):
                widget = toggle_button.make(None, "", BUTTON_SIZE, "山形", {})
                if widget is None:
                    return
                setattr(widget, STEP_ATTR, step)   # MOD が足したものの印を兼ねる
                pagers.append(widget)
            setattr(hud, PAGER_ATTR, tuple(pagers))
        host = ui.overlay_host(hud)
        for widget in pagers:
            if frames.attr(widget, "parent") is host:
                continue
            detach(widget)
            try:
                host.add_widget(widget)
            except Exception:
                ctx.log_exc("party expand: could not add a page button")
                return
        for widget in pagers:
            # 押下先の付け替え（注入し直したとき、古い注入の送りを呼び続けないため）。
            previous = frames.attr(widget, CALLBACK_ATTR)
            if bound_here(previous, hud):
                continue
            if previous not in (None, frames.MISSING):
                try:
                    widget.unbind(on_release=previous)
                except Exception:
                    pass

            def callback(_instance=None, _hud=hud, _step=frames.attr(widget, STEP_ATTR)):
                return guarded(lambda: turn_page(_hud, _step))

            try:
                widget.bind(on_release=mark_bound(callback, hud))
                setattr(widget, CALLBACK_ATTR, callback)
            except Exception:
                ctx.log_exc("party expand: could not bind a page button")
        place_pagers(hud, pagers)

    def place_pagers(hud, pagers):
        """切り替えボタンの左に ◀ ▶ の順で並べる。左に入らなければ右に並べる。

        端のページでは、それ以上送れない側を薄くして押せなくする。
        """
        own = frames.attr(hud, BUTTON_ATTR, None)
        anchor = party_panel.rect_of(own) if own not in (None, frames.MISSING) else None
        if anchor is None:
            return
        page, pages = state["paging"]
        gap = toggle_button.upx(PANEL_GAP)
        width = float(pagers[0].width)
        left = anchor[0] - 2 * (width + gap)
        if left < 0:
            left = anchor[0] + anchor[2] + gap
        for index, widget in enumerate(pagers):
            step = frames.attr(widget, STEP_ATTR)
            usable = 0 <= page + step < pages
            try:
                widget.pos_hint = {}
                widget.x = left + index * (width + gap)
                widget.y = anchor[1]
                widget.opacity = 1.0
                widget.disabled = not usable
            except Exception:
                ctx.log_exc("party expand: could not place a page button")
                continue
            toggle_button.clamp(widget)
            ui.paint_icon(widget, toggle_button.page_strokes(step > 0),
                          attr=PAGE_ICON_ATTR, key=("page", step),
                          width=ICON_WIDTH,
                          alpha=ICON_ALPHA if usable else ICON_ALPHA * 0.3,
                          log_exc=lambda msg: ctx.log_exc("party expand: " + msg))

    def upkeep(hud):
        """塗り直しのたびに、ボタンが在ることと、広げたままであることを保つ。"""
        if state["busy"]:
            return            # ゲームの塗り直しをこちらから呼んでいる最中
        if not state["healed"]:
            state["healed"] = True
            heal(hud)         # 隠しっぱなしのものを、注入のたびに1回だけ戻す
        state["hud"] = weakref.ref(hud)
        watch_window()
        apply_state(hud)
        ensure_button(hud)
        ensure_pagers(hud)

    # -- フック --------------------------------------------------------------
    # パーティが変わったとき（雇用・離脱・HP）と、画面が塗り直されたとき。
    # どれもゲームに先に仕事をさせてから、こちらの後始末をする。
    @ctx.wrap("scripts.hud.new_hud:InstanTaleHUD.update_party_display", safe=True)
    def update_party_display(orig, self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        upkeep(self)
        return result

    # 本文と選択肢の塗り直しは、ローダの窓口 `hud` の1枚が包む（TECH.md §3.3.21）。
    # 後始末が投げても窓口が握り、ゲームの結果はそのまま返る。
    hud_window.on(ctx.mod_name or "116_ui_party_expand", ctx, (hud_window.TEXT, hud_window.BUTTONS),
                  after=lambda call: upkeep(call.obj), write=note)

    def sheet_toggled(call):
        """シートを開け閉めした後。

        閉じたときは、ほかの MOD が次のフレームで戻すボタン（`122_`）もあるので、その後でもう一度隠し直す。
        """
        hud = call.obj
        upkeep(hud)

        def hide_again():
            state["rehide"] = True
            upkeep(hud)
        if state["expanded"] and not hud_window.sheet_open(hud):
            schedule(lambda: schedule(hide_again))

    hud_window.on(ctx.mod_name or "116_ui_party_expand", ctx, (hud_window.SHEET,), after=sheet_toggled, write=note)

    # 仲間が増えた・減ったその場で当て直す。
    # 塗り直しを待たない。
    # 画面の側（`party_members`）は `InstantaleApp.update_party_member` が
    # 0.1 秒ごとに入れ直しているので、放っておいてもその周期で追いつく。
    # だが「雇った瞬間に枠が増える」「別れた瞬間に減る」を確かめられるのはここだけなので、
    # 名簿が動いた地点から直に当て直す。
    # 名簿が動いた直後はまだ画面の側が古い（入れ直しは次の周期）。
    # だから次のフレームと、周期をまたいだ後の2回に分けて当て直す。
    # `upkeep` は何度呼んでも同じ結果になる（変わっていなければ何もしない）ので重ならない。
    def party_changed(app, what):
        hud = frames.attr(app, "hud", None)
        if hud in (None, frames.MISSING):
            reference = state.get("hud")
            hud = reference() if reference is not None else None
        if hud is None:
            return
        note("party {}: refreshing the panel".format(what))
        schedule(lambda: upkeep(hud))
        schedule(lambda: upkeep(hud), REFRESH_DELAY)

    @ctx.wrap("__main__:InstantaleApp.add_party_member", safe=True, required=False)
    def add_party_member(orig, self, character_id, *args, **kwargs):
        result = orig(self, character_id, *args, **kwargs)
        party_changed(self, "joined")
        return result

    @ctx.wrap("__main__:InstantaleApp.remove_party_member", safe=True, required=False)
    def remove_party_member(orig, self, member_id, *args, **kwargs):
        result = orig(self, member_id, *args, **kwargs)
        party_changed(self, "left")
        return result

    ctx.log("party expand: a button grows the party panel ({}) so the 4th member "
            "onwards is shown, paging when they do not fit ({} corner); "
            "details go to out/{}"
            .format("up to {} row(s)".format(MAX_ROWS) if ROWS_LIMIT != BY_WINDOW
                    else "up to {:.0%} of the window".format(float(MAX_HEIGHT)),
                    BUTTON_CORNER, LOG_BASENAME))
