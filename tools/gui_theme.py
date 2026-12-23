# -*- coding: utf-8 -*-
"""設定画面（`gui.py`）の配色と書体・チェックの絵・説明の吹き出し。

`gui.py` が読み込んで同じ名前で並べる（`gui.setup_theme` など。MOD の設定画面も `modtool.setup_theme` で借りる）。
`gui.py` は直に起動されるので、こちらからは読まない。
"""
from __future__ import annotations

import math
import tkinter as tk
from tkinter import font as tkfont, ttk


# --------------------------------------------------------------------------
# 配色とフォント
# --------------------------------------------------------------------------
# 色は全部ここに置く。
# 以前は widget を作る場所に "#666" のような文字列が直に書いてあって、
# 1色変えるのに散らばった箇所を追う必要があった。
# 名前は「何色か」ではなく「何に使うか」で付ける ― 後で暗い配色に振るときに、
# 使う側を書き換えずに済むように。
PALETTE = {
    "bg":         "#f4f5f7",   # 窓の地
    "surface":    "#ffffff",   # 一覧・入力欄。地より一段手前にあるもの
    "raised":     "#eceef2",   # 触れているボタン
    "pressed":    "#e0e3e9",   # 押されているボタン
    "border":     "#d4d7dd",   # 仕切り線・一覧の外枠
    # 押せるもの（ボタン・入力欄）の輪郭。
    # 地が #f4f5f7 で中が白だと、その差は 256 段階で 11 しかない ― 面の色では境目が出ないので、
    # 線で示すしかない。
    # 仕切り線と同じ濃さでは足りないため、一段濃い色を別に持つ。
    "control_edge": "#b0b8c4",
    "text":       "#1f2328",   # 本文
    "text_sub":   "#57606a",   # 補足（説明・状態・見出し）
    "text_faint": "#646b76",   # 既定値・無効な行・小見出し
    "accent":     "#2f6feb",   # 主操作（注入して起動）
    "accent_lit": "#4681f2",   # 主操作に触れている
    "accent_dim": "#1f57c3",   # 主操作を押している
    "accent_off": "#a8bfe8",   # 主操作が押せないとき
    "on_accent":  "#ffffff",   # 主操作の上に乗る字
    "on_accent_off": "#f2f6fd",
    "select":     "#dce7fb",   # 一覧の選択行
    "check":      "#2f6feb",   # 入っているチェックの地（主操作と同じ明るい青）
    "check_edge": "#9aa2ad",   # 入っていないチェックの枠
    "danger":     "#b3261e",   # 前回の注入で入らなかった mod
    "warn":       "#9a5b00",   # 警告の行
    # 普段の遊びの一覧に**並ばない**行の地。
    # 文字色は無効=灰・失敗=赤で使い切っているので、こちらは背景で分ける。
    # 伏せる理由ごとに色を変えてある ―
    # デバッグモードを入れると3種類が同時に並ぶので、
    # 1色だと「なぜ出ているのか」が混ざる。
    "dev_bg":     "#fdf3df",   # 計測。選択色（#dce7fb）と離すため暖色に振る
    "wip_bg":     "#e0f2dc",   # 開発中（9xx）。作りかけ＝これから育つ、で緑
    "taken_bg":   "#e7e9ec",   # 取込済。降ろしたものなので色味を抜く
    # `local/` から読んだ行の地（配る予定が無い MOD。TECH.md §2.6.2）。
    # 選択色も薄い青なので、そちらを青寄り・こちらをシアン寄りに離してある
    # （同じ青みだと、選んでいるのか `local/` なのかが読めない）。
    "local_bg":   "#dbf1f6",
}

# 日本語と英語が同じ列に並ぶので、両方が同じ太さで出る書体を選ぶ。
# 上から順に探して、入っていなければ Tk の既定のまま（環境によっては Yu Gothic UI が無い ― その場合に読めない字が出るより、
# 既定の書体で出る方がまだ良い）。
FONT_CANDIDATES = ("Yu Gothic UI", "Meiryo UI", "Segoe UI")
FONT_SIZE = 10


def setup_theme(root: tk.Tk) -> ttk.Style:
    """配色と書体を決める。窓を作った直後・中身を組む前に1回だけ呼ぶ。

    土台に **clam** を敷く。
    Windows の既定は `vista` で、これはボタンや入力欄を OS に描かせるため
    `style.configure` の色がほとんど効かない（配色を1か所にまとめても反映されないので、
    まとめる意味が無くなる）。
    clam は全部 Tk 側で描くので指定が通る。

    戻り値の `Style` は使わなくても良いが、
    後から名前付きの style を足したいときのために返しておく。
    """
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass            # clam が無い Tk。既定のテーマのまま先へ進む

    p = PALETTE

    # -- 書体。名前付きフォントを差し替えると、個別に font= を書いていない
    #    widget（一覧・ボタン・ラベル）が揃って追随する。
    families = set(tkfont.families(root))
    family = next((f for f in FONT_CANDIDATES if f in families), None)
    for name in ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont"):
        try:
            font = tkfont.nametofont(name, root)
        except tk.TclError:
            continue
        if family:
            font.configure(family=family)
        font.configure(size=FONT_SIZE)

    root.configure(background=p["bg"])
    # コンボボックスの一覧は ttk ではなく素の Listbox なので、
    # style ではなく option データベース越しにしか色を渡せない。
    root.option_add("*TCombobox*Listbox.background", p["surface"])
    root.option_add("*TCombobox*Listbox.foreground", p["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", p["select"])
    root.option_add("*TCombobox*Listbox.selectForeground", p["text"])

    style.configure(".",
                    background=p["bg"], foreground=p["text"],
                    fieldbackground=p["surface"], bordercolor=p["border"],
                    lightcolor=p["border"], darkcolor=p["border"],
                    troughcolor=p["bg"], focuscolor=p["accent"],
                    selectbackground=p["select"], selectforeground=p["text"])
    style.configure("TFrame", background=p["bg"])
    style.configure("TLabel", background=p["bg"], foreground=p["text"])
    style.configure("TSeparator", background=p["border"])

    # -- ラベルの役割。
    # 呼ぶ側は色ではなく「何のラベルか」を指定する。
    style.configure("Title.TLabel",
                    font=(family or "", FONT_SIZE + 5, "bold"))
    style.configure("Sub.TLabel", foreground=p["text_sub"])
    style.configure("Faint.TLabel", foreground=p["text_faint"])
    style.configure("Warn.TLabel", foreground=p["warn"])
    # ボタンの群に付ける小さな見出し。
    # 区切り線だけだと「なぜここで切れているか」が伝わらないので、群の名前を出す。
    style.configure("Group.TLabel", foreground=p["text_faint"],
                    font=(family or "", FONT_SIZE - 1, "bold"))
    # 右のパネルの見出し（選んでいる mod の名前）。一覧の字より一段大きくして、
    # 視線を一覧に戻さなくても「いまどれを見ているか」が分かるようにする。
    style.configure("InfoName.TLabel", foreground=p["text"],
                    font=(family or "", FONT_SIZE + 2, "bold"))

    # -- ボタン。既定は地に沈む見た目にして、主操作だけ色を持たせる
    #    （どれも同じ濃さで並ぶと、押すべきものを毎回探すことになる）。
    # relief は "solid"。clam は "flat" だと枠を描かないので、地と地色が近い
    # このボタンは輪郭ごと消えて、押せる物に見えなくなる。
    # lightcolor/darkcolor も枠と同じ色にする（片方でも地色のままだと、その辺
    # だけ線が切れる）。押下・ホバーで**動かすのは中の色だけ**にして、輪郭は
    # 常に残す ― ここを一緒に動かすと、触った瞬間に枠が消える。
    style.configure("TButton",
                    background=p["surface"], foreground=p["text"],
                    bordercolor=p["control_edge"], lightcolor=p["control_edge"],
                    darkcolor=p["control_edge"],
                    relief="solid", borderwidth=1, padding=(10, 5))
    style.map("TButton",
              background=[("pressed", p["pressed"]), ("active", p["raised"]),
                          ("disabled", p["bg"])],
              foreground=[("disabled", p["text_faint"])],
              bordercolor=[("focus", p["accent"]), ("disabled", p["border"])],
              lightcolor=[("focus", p["accent"]), ("disabled", p["border"])],
              darkcolor=[("focus", p["accent"]), ("disabled", p["border"])])

    style.configure("Accent.TButton",
                    background=p["accent"], foreground=p["on_accent"],
                    bordercolor=p["accent"], lightcolor=p["accent"],
                    darkcolor=p["accent"], padding=(14, 6))
    style.map("Accent.TButton",
              background=[("pressed", p["accent_dim"]),
                          ("active", p["accent_lit"]),
                          ("disabled", p["accent_off"])],
              foreground=[("disabled", p["on_accent_off"])],
              lightcolor=[("pressed", p["accent_dim"]),
                          ("active", p["accent_lit"]),
                          ("disabled", p["accent_off"])],
              darkcolor=[("pressed", p["accent_dim"]),
                         ("active", p["accent_lit"]),
                         ("disabled", p["accent_off"])],
              bordercolor=[("pressed", p["accent_dim"]),
                           ("active", p["accent_lit"]),
                           ("disabled", p["accent_off"])])

    # -- 一覧。
    # 行の高さは既定だと日本語が窮屈なので広げる。
    style.configure("Treeview",
                    background=p["surface"], fieldbackground=p["surface"],
                    foreground=p["text"], bordercolor=p["border"],
                    relief="flat", rowheight=26)
    style.map("Treeview",
              background=[("selected", p["select"])],
              foreground=[("selected", p["text"])])
    style.configure("Treeview.Heading",
                    background=p["bg"], foreground=p["text_sub"],
                    relief="flat", padding=(6, 7),
                    font=(family or "", FONT_SIZE - 1, "bold"))
    style.map("Treeview.Heading",
              background=[("active", p["raised"])],
              relief=[("active", "flat"), ("pressed", "flat")])

    # -- 入力まわり。
    # 触れている欄が分かるように、焦点だけ枠を色で示す。
    # 入力欄もボタンと同じ理由で輪郭を濃くする（白い中身が地に沈む）。
    style.configure("TEntry", fieldbackground=p["surface"],
                    bordercolor=p["control_edge"],
                    lightcolor=p["control_edge"], darkcolor=p["control_edge"],
                    insertcolor=p["text"], padding=4)
    style.map("TEntry",
              bordercolor=[("focus", p["accent"])],
              lightcolor=[("focus", p["accent"])],
              darkcolor=[("focus", p["accent"])])
    style.configure("TCombobox", fieldbackground=p["surface"],
                    background=p["surface"], bordercolor=p["control_edge"],
                    lightcolor=p["control_edge"], darkcolor=p["control_edge"],
                    arrowcolor=p["text_sub"], padding=3)
    # 字の色も決める。clam は読み取り専用の欄にフォーカスがある間の字を白にするので、
    # 地だけ白へ上書きすると、選ばずに一覧を閉じたときに白い欄に白い字で描かれて値が消えて見えた。
    style.map("TCombobox",
              fieldbackground=[("readonly", p["surface"])],
              foreground=[("disabled", p["text_faint"]), ("readonly", p["text"])],
              bordercolor=[("focus", p["accent"])],
              lightcolor=[("focus", p["accent"])],
              darkcolor=[("focus", p["accent"])])
    # チェックボタンの印は clam に描かせない。
    # clam の既定の印は、この大きさだと「入」が × に見える ― 有効にしているのに否定の記号が出るので、
    # 意味が逆に伝わる。
    # 一覧の行と**同じ絵**に差し替えて、塗りつぶしの有無で示す。
    style.configure("TCheckbutton", background=p["bg"], foreground=p["text"],
                    focuscolor=p["bg"], padding=2)
    on, off = check_images(root)
    try:
        style.element_create("Check.indicator", "image", off,
                             ("selected", on), border=0, sticky="")
    except tk.TclError:
        pass        # 既に作ってある（同じ過程を2度通った）
    try:
        style.layout("TCheckbutton", [
            ("Checkbutton.padding", {"sticky": "nswe", "children": [
                ("Check.indicator", {"side": "left", "sticky": ""}),
                ("Checkbutton.focus", {"side": "left", "sticky": "w",
                                       "children": [
                                           ("Checkbutton.label",
                                            {"sticky": "nswe"}),
                                       ]}),
            ]}),
        ])
    except tk.TclError:
        pass        # 差し替えられず。clam の既定の印のまま出る（形は悪いが動く）

    # 作業中の帯。
    # 溝を地に近い色にして、動く部分だけが目に入るようにする。
    # （clam では thickness を下げても高さは変わらないので指定しない）
    style.configure("Thin.Horizontal.TProgressbar",
                    troughcolor=p["raised"], background=p["accent"],
                    bordercolor=p["raised"], lightcolor=p["accent"],
                    darkcolor=p["accent"], borderwidth=0)

    # タブ（同梱の設定画面が使う）。clam の既定は茶色がかった灰色で、他の部品の色から浮く。
    # 選んでいるタブは中身の地と同じ色にして、つながって見えるようにする。
    style.configure("TNotebook", background=p["bg"], bordercolor=p["border"],
                    lightcolor=p["border"], darkcolor=p["border"],
                    tabmargins=(2, 4, 2, 0))
    style.configure("TNotebook.Tab", background=p["pressed"], foreground=p["text_sub"],
                    bordercolor=p["border"], lightcolor=p["pressed"],
                    darkcolor=p["pressed"], padding=(12, 5))
    style.map("TNotebook.Tab",
              background=[("selected", p["bg"]), ("active", p["raised"])],
              foreground=[("selected", p["text"])],
              lightcolor=[("selected", p["bg"]), ("active", p["raised"])],
              darkcolor=[("selected", p["bg"]), ("active", p["raised"])],
              bordercolor=[("selected", p["control_edge"])])

    style.configure("Vertical.TScrollbar",
                    background=p["border"], troughcolor=p["bg"],
                    bordercolor=p["bg"], arrowcolor=p["text_sub"],
                    relief="flat")
    style.map("Vertical.TScrollbar",
              background=[("pressed", p["text_faint"]),
                          ("active", p["text_faint"])])
    return style


# --------------------------------------------------------------------------
# 一覧のチェックボックス
# --------------------------------------------------------------------------
# 以前は「☑」「☐」の**文字**を一覧に流し込んでいた。
# この2つは字形が似ていて、小さい字だと ☑ の中のチェックが × に潰れる ― 有効なのに「禁止」に見えるので、
# 意味が逆に伝わる。
# 字ではなく絵にして、入/切を塗りつぶしの有無で分ける。
# 描き方は素の tk だけで済ませる（PIL を要求すると、配布物に依存が増える）。
# 背景は透明のままにする。
# 行の色で塗ると、選択された行の上で四角が浮く。


def _stroke(img: tk.PhotoImage, color: str,
            x0: float, y0: float, x1: float, y1: float, weight: int) -> None:
    """2点を結ぶ線を置く。PhotoImage には線を引く手段が無いので点で埋める。

    太さは通る点を**中心**に広げる。
    左上を起点にすると、太くするほど線全体が右下へずれる
    ― 四角の中でチェックが右下に寄って見えるのはこれが原因だった。

    刻みは長さより細かく取る。
    点を等間隔に置くだけなので、粗いと斜めの線が切れて破線に見える。
    """
    half = weight / 2.0
    span = max(abs(x1 - x0), abs(y1 - y0))
    steps = max(1, int(math.ceil(span * 3)))
    for i in range(steps + 1):
        x = math.floor(x0 + (x1 - x0) * i / steps - half + 0.5)
        y = math.floor(y0 + (y1 - y0) * i / steps - half + 0.5)
        img.put(color, to=(x, y, x + weight, y + weight))


def _rounded(img: tk.PhotoImage, color: str,
             x0: float, y0: float, x1: float, y1: float, radius: float) -> None:
    """角を丸めた四角を塗る。行ごとに横線を置いて、両端を円弧の分だけ縮める。"""
    for y in range(int(y0), int(y1)):
        dy = 0.0
        if y < y0 + radius:
            dy = (y0 + radius) - y - 0.5
        elif y >= y1 - radius:
            dy = y - (y1 - radius) + 0.5
        inset = radius - math.sqrt(max(0.0, radius * radius - dy * dy)) if dy else 0.0
        xa, xb = int(round(x0 + inset)), int(round(x1 - inset))
        if xb > xa:
            img.put(color, to=(xa, y, xb, y + 1))


def make_check_image(master: tk.Misc, size: int, on: bool) -> tk.PhotoImage:
    """入/切のチェックボックスを1枚描く。`size` は辺の画素数。

    角を丸めるのは Windows 11 の見た目に寄せるため。
    直角のままだと、同じ画面に並ぶ OS 側の部品から浮く。
    """
    p = PALETTE
    img = tk.PhotoImage(master=master, width=size, height=size)
    radius = max(2, int(round(size * 0.22)))
    if not on:
        # 枠だけ。
        # 外周を枠色で塗ってから、1px 内側を地の色で抜く。
        _rounded(img, p["check_edge"], 0, 0, size, size, radius)
        _rounded(img, p["surface"], 1, 1, size - 1, size - 1, max(1, radius - 1))
        return img
    _rounded(img, p["check"], 0, 0, size, size, radius)
    # チェックは細めに、四角の中で余白を残す形で置く。
    # 太くすると中が詰まって、印ではなく「塗り」に見える
    # ― 入っているかどうかが形から読めなくなる。
    # 16px を基準にした比率。
    # 太さは点を中心に広がる（`_stroke`）ので、
    # この3点が描く形の外接がそのまま四角の中央に来る。
    # 左右・上下とも画素 4〜11 に収まり、
    # 中心が四角の中心（0〜15 の真ん中）と一致する。
    k = size / 16.0
    weight = max(2, int(round(size / 8)))
    _stroke(img, p["on_accent"], 4.5 * k, 8.0 * k, 6.8 * k, 10.5 * k, weight)
    _stroke(img, p["on_accent"], 6.8 * k, 10.5 * k, 11.0 * k, 5.0 * k, weight)
    return img


# 作った絵はここで抱えたままにする。
# PhotoImage は Python 側の参照が切れると中身ごと消える（Tk が握るのは名前だけ）ので、
# 貼った先から絵が消える。
_CHECKS: dict[bool, tk.PhotoImage] = {}


def _image_alive(img: tk.PhotoImage, master: tk.Misc) -> bool:
    """`img` が `master` の Tk にまだ在るか。

    PhotoImage は作られた Tk インタプリタに属する。
    窓を閉じて作り直すと、Python 側の参照は残るのに中身は消えていて、
    貼ろうとした所で落ちる。
    """
    try:
        master.tk.call("image", "type", str(img))
        return True
    except tk.TclError:
        return False


def check_images(master: tk.Misc) -> tuple[tk.PhotoImage, tk.PhotoImage]:
    """（入, 切）を返す。1度作って使い回す。

    一覧の行と、mod ごとの設定ウィンドウの両方がこれを使う。
    同じ「入」が場所によって違う形で出ると、どちらかが別の意味に見える。
    """
    if _CHECKS and not _image_alive(_CHECKS[True], master):
        _CHECKS.clear()          # 別の Tk になっている。作り直す
    if not _CHECKS:
        # 画面の拡大率に合わせる。
        # 字だけ大きくなって絵が取り残されると目立つ。
        try:
            scaling = float(master.tk.call("tk", "scaling"))
        except Exception:
            scaling = 1.0
        size = max(14, int(round(12 * scaling)))
        _CHECKS[True] = make_check_image(master, size, True)
        _CHECKS[False] = make_check_image(master, size, False)
    return _CHECKS[True], _CHECKS[False]

# --------------------------------------------------------------------------
# 説明の吹き出し
# --------------------------------------------------------------------------
class Tooltip:
    """widget に説明を出す。

    一覧の「有効」「設定」の列は記号しか出ていない（チェック、● と ○）。
    何を表しているかも、押せることも、触ってみるまで判らない。
    列の意味を見出しに全部書くと幅が要るので、指した所だけ出す。

    `text` には文字列のほか、event を受けて文字列を返す関数を渡せる。
    列ごとに中身を変えるため ― 出す物が変わったら出し直し、空を返したらしまう。
    """

    DELAY = 550          # ms。動かしている最中に次々出さないための間

    def __init__(self, widget: tk.Misc, text) -> None:
        self.widget = widget
        self.text = text
        self.tip: tk.Toplevel | None = None
        self.pending: str | None = None
        self.showing = ""
        # add="+" で足す。
        # この widget には既に別の用途の割り当てがある（一覧のドラッグなど）ので、
        # 置き換えると壊れる。
        widget.bind("<Motion>", self._on_motion, add="+")
        widget.bind("<Leave>", lambda _e: self._hide(), add="+")
        widget.bind("<Button-1>", lambda _e: self._hide(), add="+")
        widget.bind("<Button-3>", lambda _e: self._hide(), add="+")

    def _resolve(self, event: tk.Event) -> str:
        if callable(self.text):
            try:
                return self.text(event) or ""
            except Exception:
                return ""       # 説明が出ないことと、一覧が使えないことは別の話
        return str(self.text)

    def _on_motion(self, event: tk.Event) -> None:
        text = self._resolve(event)
        if text == self.showing:
            return              # 同じ物の上を動いているだけ。出し直さない
        self._hide()
        if not text:
            return
        x, y = event.x_root + 16, event.y_root + 22
        self.pending = self.widget.after(
            self.DELAY, lambda: self._show(text, x, y))

    def _show(self, text: str, x: int, y: int) -> None:
        self.pending = None
        tip = tk.Toplevel(self.widget)
        tip.wm_overrideredirect(True)            # 枠もタイトルも出さない
        tip.configure(background=PALETTE["border"])
        tk.Label(tip, text=text, justify="left", bd=0, padx=8, pady=5,
                 background=PALETTE["surface"],
                 foreground=PALETTE["text"]).pack(padx=1, pady=1)
        tip.wm_geometry("+{}+{}".format(x, y))
        self.tip = tip
        self.showing = text

    def _hide(self) -> None:
        if self.pending is not None:
            self.widget.after_cancel(self.pending)
            self.pending = None
        if self.tip is not None:
            self.tip.destroy()
            self.tip = None
        self.showing = ""
