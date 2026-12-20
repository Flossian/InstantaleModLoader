# -*- coding: utf-8 -*-
"""戦闘 BGM の選曲画面。`state/musics/battle/playlist.json` と `worlds/<世界>.json` を編集する。

    python runtime/mods/322_battle_bgm/tool.py           窓を開く
    python runtime/mods/322_battle_bgm/tool.py --dump    窓を開かず、いま読める一覧を標準出力に出す

TECH.md §3.12 の契約で動く。
ローダの設定画面（`tools/gui.py`）が `mod.json` の `"tool"` を見てこのファイルを
サブプロセスで起動し、場所は環境変数で渡す。直接起動したときは自分で探す（`locate()`）。

| 変数 | 中身 |
|---|---|
| `IML_ROOT` | 配布フォルダの根 |
| `IML_STATE_DIR` | `state/` の場所 |
| `IML_GAME_DIR` | ゲーム本体のフォルダ |
| `IML_INSTANTALE_DATA` | セーブの置き場（無ければ `%LOCALAPPDATA%\\Darmabeko\\Instantale`） |

上の「設定対象」で、全ワールド共通（`playlist.json`）か、セーブのある世界の1つ（`worlds/<世界>.json`）を選ぶ。
世界の一覧はセーブを読んで作る（`saves.world_names`）。同じ名前の世界は同じファイルを指す。
世界の側は、その種類で使う曲が1つも無ければ共通の設定で鳴る（決めるのは戦闘の種類ごと）。

画面は3つのタブ（通常戦闘 / ボス戦闘 / 闘技場戦闘）。
どのタブも左右2段で、左が置いてある曲の全部（曲名・置き場）、右がその戦闘で使う曲（曲名・置き場・重み・確率）。
左をダブルクリック（または「使う >>」）で右へ入り、右をダブルクリック（または「<< 外す」）で外れる。
右で選んだ曲の重みは下の欄で変える。
選んだ曲は「▶ 試聴」（または一覧で Space）で鳴らせる（`modtool.preview_bar`）。
一覧の上の欄で列ごとに絞り込める（曲名は部分一致、置き場は選択、重みは下限）。
絞り込みは表示だけを変え、値は変えない（「全て使う / 全て外す」は表示中の曲だけに効く）。

保存は `playlist.json` と、変えた世界の `worlds/<世界>.json` への書き込み。
書き方はローダの `write_json`（隣に書いてから差し替える。TECH.md §3.11.1）。
ファイルにあって曲が無い行（曲を一時的に外しているとき）は消さずに残す。
世界のファイルには使う曲（重みが正の種類がある曲）の行だけを書く。
MOD 本体（`battle_bgm.py`）は毎戦闘このファイルを読むので、ゲームを起動したまま保存しても次の戦闘から効く。

`mod.json` の `settings`（新しい曲に付ける重み・同じ曲の連続回避）もこの画面が引き受ける。
ローダの設定画面の「設定…」はこの MOD ではこの画面を開くので、宣言の設定ダイアログは出ない。
値の置き場は他の MOD と同じ `settings/mod_settings.json`（`instantale_modloader.config` 経由。既定と同じ値は書かない）。

MOD 本体は import しない。
ここはゲームの外で走る別プロセスで、本体はゲームの中で走る。
共有したい定数（フォルダ名・拡張子・種類）はこのファイルに写してある。

場所の決め方・設定の読み書き・窓の記憶・壊れない書き込み・配色は
どの道具も同じなので `tools/modtool.py` に在る（TECH.md §3.12）。
"""

import os
import sys
import time

MOD_DIR = os.path.dirname(os.path.abspath(__file__))

# 共有の土台（`tools/modtool.py`）を import できるようにする。
# `IML_ROOT` が指す先に `tools/` が無いこと（オフラインの検査）と、
# 環境変数の無い直接起動の両方があるので、3つ上も候補に入れる。
_IML_ROOT = os.environ.get("IML_ROOT") or ""
for _tools in ([os.path.join(_IML_ROOT, "tools")] if _IML_ROOT else []) + [
        os.path.normpath(os.path.join(MOD_DIR, os.pardir, os.pardir, os.pardir, "tools"))]:
    # 見つかった最初の候補で止める（両方を先頭へ足すと、後の3つ上が IML_ROOT より先になる）
    if os.path.isfile(os.path.join(_tools, "modtool.py")):
        if _tools not in sys.path:
            sys.path.insert(0, _tools)
        break

import modtool  # noqa: E402

# 画面の文は MOD の表（`lang/<言語>.json`）で引く。言語は `main()` が決める（TECH.md §5.17）。
modtool.add_loader_path(_IML_ROOT, MOD_DIR)
from instantale_modloader import i18n  # noqa: E402

t = i18n.translator(__file__)

#: ディスクのセーブの読み方（世界の一覧を作る。`324_` の画面と同じ入口）。
saves = modtool.saves_module(_IML_ROOT, MOD_DIR)

#: 窓の題（画面の見出しとメッセージボックスの題も同じ文）。
TITLE = i18n.mark("戦闘BGMの選曲")
#: 設定対象の欄の、共通の設定の表示名。
GLOBAL_SCOPE = i18n.mark("全ワールド共通")

# battle_bgm.py と同じ値。
STATE_SUBDIR = ("musics", "battle")
ASSET_SUBDIR = ("Assets", "sounds", "musics", "battle")
EXTENSIONS = (".mp3", ".ogg", ".wav")
PLAYLIST_NAME = "playlist.json"
WORLDS_SUBDIR = "worlds"
PLAYLIST_HELP = [
    "戦闘 BGM の重み。曲名 → {normal: 通常戦闘, boss: ボス戦, colosseum: 闘技場}",
    "重みは比率。同じ種類の合計に対する割合が確率になる（合計 100 なら数字がそのままパーセント）",
    "0 はその種類では鳴らない。3種類とも 0 なら素の曲が鳴る",
    "曲は Assets/sounds/musics/battle と state/musics/battle の .mp3 / .ogg / .wav。同名なら state 側",
    "見つけた曲は 0 で書き足される。設定画面で「使う」に入れるまで鳴らない。書いた数字は消えない",
    "ワールド別の設定は worlds/<世界>.json。その種類で使う曲が無いワールドは、このファイルの重みで鳴る",
]
#: 世界のファイルの説明（`playlist.json` とは行の持ち方が違う）。
WORLD_HELP = [
    "この世界だけの戦闘 BGM の重み。形は playlist.json と同じ",
    "その種類で使う曲（重みが正の曲）が1つでもあれば、その種類はこのファイルの重みで選ぶ",
    "1つも無い種類は playlist.json の重みで選ぶ",
]

# タブの並び。鍵は playlist.json の項目名。
CATEGORIES = (
    ("normal", i18n.mark("通常戦闘"), i18n.mark("依頼中の遭遇・会話からの戦闘・衛兵")),
    ("boss", i18n.mark("ボス戦闘"), i18n.mark("依頼のラスボス戦")),
    ("colosseum", i18n.mark("闘技場戦闘"), i18n.mark("闘技場の試合")),
)
#: 置き場の表示名と、絞り込みの「全て」。値は原文のまま持ち、画面に出す所で `t()` を通す。
WHERE_LABEL = {"assets": i18n.mark("ゲーム (Assets)"), "state": "state"}
WHERE_ANY = i18n.mark("全て")

#: 設定の名前と既定値は `mod.json` の "settings" が唯一の出所（写しを持たない）。
MOD_NAME = modtool.mod_name(MOD_DIR)
SETTING_DEFAULTS = modtool.defaults(MOD_DIR)
#: 宣言が読めなかったときの最後の受け（`battle_bgm.py` と同じ値）。
DEFAULT_WEIGHT = SETTING_DEFAULTS.get("DEFAULT_WEIGHT", 100)


# ----------------------------------------------------------------- 場所
def locate():
    """(root, state_dir, game_dir)。環境変数が無ければ自分で探す。"""
    return modtool.locate(MOD_DIR)


def list_tracks(folder):
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    return sorted(n for n in names
                  if n.lower().endswith(EXTENSIONS)
                  and os.path.isfile(os.path.join(folder, n)))


def scan(asset_dir, state_dir):
    """[(曲名, 置き場)]。同名なら state 側。"""
    found = {}
    for folder, where in ((asset_dir, "assets"), (state_dir, "state")):
        if folder:
            for name in list_tracks(folder):
                found[name] = where
    return sorted(found.items())


#: ファイル全体。無い・読めないときは空の辞書（`modtool` の語彙。`324_` と共有）。
load_playlist = modtool.read_json


def weight_of(entry, category):
    # 手で書いた行が辞書でなければ 0（ゲーム側の `weight_of` と同じ）。
    value = entry.get(category, 0) if isinstance(entry, dict) else 0
    # 本体（`sounds.coerce_weight`）と同じく、小数と `true`（=100）も受ける。
    # 整数に切り捨てていたころは、保存で 0.5 を 0（＝使わない）に、`true` を 1 に書き換えた
    if isinstance(value, bool):
        return 100 if value else 0
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 0
    if not value > 0:
        return 0
    return int(value) if value.is_integer() else value


def where_text(where):
    """置き場の画面の表示名。日本語の表示名（`WHERE_LABEL` の印の付いた値）だけ表で引く。"""
    label = WHERE_LABEL.get(where, where)
    return t(label) if label != where else label


def matches(name, where, weight, name_filter, where_filter, min_weight):
    """絞り込み。曲名は部分一致（大文字小文字を見ない）、置き場は一致、重みは下限。

    置き場の欄の字は画面の言語の表示名なので、原文と訳のどちらでも受ける。
    """
    if name_filter and name_filter.lower() not in name.lower():
        return False
    if where_filter and where_filter not in (WHERE_ANY, t(WHERE_ANY)) \
            and where_filter not in (WHERE_LABEL.get(where, where), where_text(where)):
        return False
    if min_weight and weight < min_weight:
        return False
    return True


class Model(object):
    """一覧の中身。{曲名: {"where": 置き場, 種類: 重み}}。

    `rows` は設定対象の一覧（共通なら `global_rows`、世界なら `world_rows[世界の鍵]`）。
    画面は `rows` だけを読み書きし、対象の切り替えは `set_scope`。
    """

    def __init__(self, root=None, state_root=None, game_dir=None, data_root=None):
        found = locate()
        self.root = root or found[0]
        self.state_root = state_root or found[1]
        self.game_dir = found[2] if game_dir is None else game_dir
        self.state_dir = os.path.join(self.state_root, *STATE_SUBDIR)
        self.asset_dir = os.path.join(self.game_dir, *ASSET_SUBDIR) if self.game_dir else ""
        self.playlist_path = os.path.join(self.state_dir, PLAYLIST_NAME)
        self.worlds_dir = os.path.join(self.state_dir, WORLDS_SUBDIR)
        self.data_root = saves.data_dir(data_root or "")
        self.scope_key = None       # None は全ワールド共通。ほかは世界の鍵
        self.worlds = []            # セーブのある世界の鍵（世界名の順。同じ名前は1つ）
        self.global_rows = {}
        self.world_rows = {}        # 世界の鍵 -> rows
        self.world_saved = {}       # 世界の鍵 -> 読んだとき・保存したときの使う曲
        self.rows = self.global_rows
        self.file = {}
        self.saved = {}
        self.settings = dict(SETTING_DEFAULTS)
        self.saved_settings = dict(SETTING_DEFAULTS)
        self.reload()

    @property
    def default_weight(self):
        return self.settings.get("DEFAULT_WEIGHT", DEFAULT_WEIGHT)

    def reload(self):
        selected = self.scope_key
        self.settings = modtool.load_settings(self.root, MOD_DIR)
        self.saved_settings = dict(self.settings)
        self.file = load_playlist(self.playlist_path)
        self.sources = scan(self.asset_dir, self.state_dir)
        self.global_rows = self.build_rows(self.file)
        self.saved = self.to_tracks(self.global_rows)
        self.worlds = []
        self.world_rows = {}
        self.world_saved = {}
        for key, _folder in saves.world_names(self.data_root):
            if key in self.world_rows:
                continue                # 同じ名前の世界は同じファイル
            self.worlds.append(key)
            self.world_rows[key] = self.build_rows(load_playlist(self.world_path(key)))
            self.world_saved[key] = self.used_tracks(self.world_rows[key])
        self.set_scope(selected)

    def build_rows(self, data):
        """ファイルの中身から一覧を組む。曲は置いてあるもの全部。"""
        tracks = data.get("tracks") if isinstance(data, dict) else None
        if not isinstance(tracks, dict):
            tracks = {}
        rows = {}
        for name, where in self.sources:
            entry = tracks.get(name)
            row = {"where": where}
            for key, _label, _note in CATEGORIES:
                # 見つけただけの曲は 0（左の一覧に出るだけ）。「使う」で初めて重みが付く。
                row[key] = weight_of(entry, key) if entry is not None else 0
            rows[name] = row
        return rows

    def world_path(self, key):
        return os.path.join(self.worlds_dir, modtool.world_filename(self.root, key, MOD_DIR))

    def set_scope(self, key):
        """設定対象を替える。知らない世界なら共通。"""
        self.scope_key = key if key in self.world_rows else None
        self.rows = self.global_rows if self.scope_key is None else self.world_rows[self.scope_key]

    def active_path(self):
        """設定対象のファイル。"""
        return self.playlist_path if self.scope_key is None else self.world_path(self.scope_key)

    def to_tracks(self, rows=None):
        rows = self.rows if rows is None else rows
        tracks = {}
        for name in sorted(rows):
            row = rows[name]
            tracks[name] = dict((key, row[key]) for key, _l, _n in CATEGORIES)
        return tracks

    def used_tracks(self, rows):
        """使う曲（重みが正の種類がある曲）の行だけ。世界のファイルに書く分。"""
        return dict((name, entry) for name, entry in self.to_tracks(rows).items()
                    if any(value > 0 for value in entry.values()))

    def changed_worlds(self):
        return [key for key in self.worlds
                if self.used_tracks(self.world_rows[key]) != self.world_saved[key]]

    def dirty(self):
        return (self.to_tracks(self.global_rows) != self.saved
                or self.settings != self.saved_settings
                or bool(self.changed_worlds()))

    def to_json(self):
        """書き出す全体。ファイルにあって曲が無い行は残す。"""
        tracks = self.file.get("tracks")
        merged = dict(tracks) if isinstance(tracks, dict) else {}
        merged.update(self.to_tracks(self.global_rows))
        # `_help` は毎回いまの文に置き換える（古い版の説明が残ると意味がずれる）。
        return {"_help": list(PLAYLIST_HELP), "tracks": dict(sorted(merged.items()))}

    def to_world_json(self, key):
        """世界のファイルに書き出す全体。置いてある曲は使う行だけ、曲が無い行は残す。"""
        data = load_playlist(self.world_path(key))
        tracks = data.get("tracks") if isinstance(data, dict) else None
        merged = dict(tracks) if isinstance(tracks, dict) else {}
        for name in self.world_rows[key]:
            merged.pop(name, None)
        merged.update(self.used_tracks(self.world_rows[key]))
        return {"_help": list(WORLD_HELP), "tracks": dict(sorted(merged.items()))}

    def save(self):
        """playlist.json・変えた世界のファイル・mod_settings.json。どれかが書けなければ False。

        在るのに読めないファイルには書かない（開いたときに空として読んだ一覧で、
        ファイルに在った重みを 0 に上書きしないため。`modtool.json_unreadable`）。
        """
        changed = self.changed_worlds()
        if modtool.json_unreadable(self.playlist_path) or any(
                modtool.json_unreadable(self.world_path(key)) for key in changed):
            return False
        data = self.to_json()
        if not modtool.write_json(self.root, self.playlist_path, data):
            return False
        self.file = data
        self.saved = self.to_tracks(self.global_rows)
        for key in changed:
            if not modtool.write_json(self.root, self.world_path(key), self.to_world_json(key)):
                return False
            self.world_saved[key] = self.used_tracks(self.world_rows[key])
        if self.settings != self.saved_settings:
            if not modtool.save_settings(self.root, MOD_DIR, self.settings):
                return False
            self.saved_settings = dict(self.settings)
        return True

    def track_path(self, name):
        """曲の絶対パス。置き場は一覧のもの（同名なら state 側）。"""
        folder = self.state_dir if self.rows[name]["where"] == "state" else self.asset_dir
        return os.path.join(folder, name)

    def shares(self, category):
        """{曲名: 確率(%)}。重みの合計に対する割合。"""
        total = sum(row[category] for row in self.rows.values())
        if total <= 0:
            return dict((name, 0.0) for name in self.rows)
        return dict((name, 100.0 * row[category] / total) for name, row in self.rows.items())


# ----------------------------------------------------------------- 画面
def build_window(model):
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    root.title(t(TITLE))
    # 大きさと位置は前回のものを使う（`settings/gui.json` の `tool_window`。
    # ローダの設定画面が自分の窓を覚えるのと同じ場所）。無ければ既定。
    root.minsize(900, 620)
    remembered = modtool.load_window(model.root, MOD_DIR)
    root.geometry(remembered.get("geometry") or "1280x820")
    if remembered.get("maximized"):
        try:
            root.state("zoomed")
        except Exception:
            pass

    # 配色と書体は設定画面のものを借りる。無ければ素の Tk。
    modtool.setup_theme(root, model.root)

    outer = ttk.Frame(root, padding=12)
    outer.pack(fill="both", expand=True)

    # --- 見出しと置き場
    ttk.Label(outer, text=t(TITLE), style="Title.TLabel").pack(anchor="w")
    ttk.Label(outer, style="Sub.TLabel",
              text=t("戦闘の種類ごとに、鳴らす曲と重みを決める。重みが大きい曲ほどよく鳴る")
              ).pack(anchor="w", pady=(0, 8))

    places = ttk.Frame(outer)
    places.pack(fill="x")

    def place_row(label, path, ok):
        # 「開く」はボタンではなくリンク風のラベル（行の高さを文字1行分に抑える）。
        # パスより先に詰める。後に詰めるとパスの長さに押し出されて、窓が狭いとき見えなくなる。
        row = ttk.Frame(places)
        row.pack(fill="x", pady=0)
        ttk.Label(row, text=label, width=14, style="Group.TLabel").pack(side="left")
        link = ttk.Label(row, text=t("開く"), style="Sub.TLabel", cursor="hand2")
        link.pack(side="right", padx=(8, 0))
        ttk.Label(row, text=path or t("（未設定）"),
                  style="TLabel" if ok else "Warn.TLabel").pack(side="left", fill="x", expand=True)

        def open_folder(_event=None):
            target = path if os.path.isdir(path) else os.path.dirname(path)
            if target and os.path.isdir(target):
                os.startfile(target)
        link.bind("<Button-1>", open_folder)

    place_row(t("ゲームの曲"), model.asset_dir, os.path.isdir(model.asset_dir))
    place_row(t("足した曲"), model.state_dir, os.path.isdir(model.state_dir))
    place_row(t("設定ファイル"), model.playlist_path, os.path.isfile(model.playlist_path))

    # --- 設定対象（全ワールド共通か、セーブのある世界の1つ）。
    # 欄の字は表示名なので、世界の鍵は `scope_keys` で引く。
    scope_bar = ttk.Frame(outer)
    scope_bar.pack(fill="x", pady=(6, 0))
    ttk.Label(scope_bar, text=t("設定対象"), width=14, style="Group.TLabel").pack(side="left")
    scope_var = tk.StringVar()
    scope_combo = ttk.Combobox(scope_bar, textvariable=scope_var, state="readonly", width=40)
    scope_combo.pack(side="left")
    ttk.Label(scope_bar, style="Faint.TLabel",
              text=t("ワールドで使う曲が無い種類の戦闘は、全ワールド共通の曲が鳴る")
              ).pack(side="left", padx=(8, 0))
    scope_keys = {}

    def fill_scopes():
        scope_keys.clear()
        scope_keys[t(GLOBAL_SCOPE)] = None
        for key in model.worlds:
            # 世界名が共通の表示名と同じ字のときは、共通の行を潰さないように世界の側を括る
            scope_keys[key if key not in scope_keys else "[{}]".format(key)] = key
        scope_combo.configure(values=list(scope_keys))
        scope_var.set(next(label for label, key in scope_keys.items() if key == model.scope_key))

    fill_scopes()

    # --- MOD の設定（mod.json の "settings"）。
    # ローダの設定画面の「設定…」はこの MOD ではこの窓を開くので、ここで引き受ける。
    ttk.Separator(outer).pack(fill="x", pady=8)
    opts = ttk.Frame(outer)
    opts.pack(fill="x")
    ttk.Label(opts, text=t("「使う」に入れたときの重み"), style="Group.TLabel").pack(side="left")
    default_var = tk.StringVar(value=str(model.default_weight))
    ttk.Spinbox(opts, from_=0, to=1000, width=6, textvariable=default_var).pack(
        side="left", padx=(6, 4))
    ttk.Label(opts, text=t("右へ入れた曲だけ鳴る"),
              style="Faint.TLabel").pack(side="left", padx=(0, 18))
    avoid_var = tk.BooleanVar(value=bool(model.settings.get("AVOID_REPEAT", True)))
    ttk.Checkbutton(opts, text=t("前回と同じ曲を続けて選ばない"), variable=avoid_var).pack(side="left")

    def on_default(*_a):
        try:
            model.settings["DEFAULT_WEIGHT"] = max(0, int(float(default_var.get() or 0)))
        except ValueError:
            return
        update_title()

    def on_avoid(*_a):
        model.settings["AVOID_REPEAT"] = bool(avoid_var.get())
        update_title()

    default_var.trace_add("write", on_default)
    avoid_var.trace_add("write", on_avoid)

    ttk.Separator(outer).pack(fill="x", pady=8)

    # --- 下段のボタン。
    # タブより先に詰める（窓が低いときにタブに押し出されないように）。
    footer = ttk.Frame(outer)
    footer.pack(side="bottom", fill="x")
    ttk.Separator(outer).pack(side="bottom", fill="x", pady=8)

    # --- 試聴。タブごとに置かず1つにする（鳴る曲を1つに保つ）。
    # 鳴らすのは開いているタブで最後に選んだ一覧の曲。
    last_tree = {}

    def preview_pick():
        category = CATEGORIES[notebook.index(notebook.select())][0]
        tree = last_tree.get(category)
        name = tree.focus() if tree is not None else ""
        if not name or name not in model.rows:
            return None
        return model.track_path(name), name

    preview, toggle_preview = modtool.preview_bar(outer, preview_pick)
    preview.pack(side="bottom", fill="x", pady=(8, 0))

    # --- タブ
    notebook = ttk.Notebook(outer)
    notebook.pack(fill="both", expand=True)

    tabs = {}
    where_choices = [t(WHERE_ANY)] + [where_text(k) for k in ("assets", "state")]

    def update_title():
        root.title(t(TITLE) + (t("（未保存）") if model.dirty() else ""))

    def make_tab(category, label, note):
        frame = ttk.Frame(notebook, padding=(8, 8))
        notebook.add(frame, text="  {}  ".format(t(label)))
        ttk.Label(frame, text=t(note), style="Sub.TLabel").pack(anchor="w", pady=(0, 6))

        # 下段: 選んだ曲の重み・入り切り・まとめて入り切り。
        # 一覧より先に詰めておく（後だと窓が低いときに一覧に押し出される）。
        bottom = ttk.Frame(frame)
        bottom.pack(side="bottom", fill="x", pady=(8, 0))

        # 左が置いてある曲の全部、右がこの戦闘で使う曲。
        panes = ttk.PanedWindow(frame, orient="horizontal")
        panes.pack(fill="both", expand=True)

        def make_list(parent, columns, headings, widths, with_weight):
            box = ttk.Frame(parent)
            # 絞り込みの欄。列ごとに1つ。2行に分けるのは、1行に並べると窓が狭いとき
            # 右の欄（置き場・重み）が切れるため。
            bar = ttk.Frame(box)
            bar.pack(fill="x", pady=(0, 2))
            ttk.Label(bar, text=t("曲名"), style="Group.TLabel").pack(side="left")
            name_var = tk.StringVar()
            ttk.Entry(bar, textvariable=name_var, width=18).pack(side="left", padx=(4, 0))
            bar2 = ttk.Frame(box)
            bar2.pack(fill="x", pady=(0, 4))
            ttk.Label(bar2, text=t("置き場"), style="Group.TLabel").pack(side="left")
            where_var = tk.StringVar(value=t(WHERE_ANY))
            ttk.Combobox(bar2, textvariable=where_var, values=where_choices,
                         state="readonly", width=13).pack(side="left", padx=(4, 10))
            min_var = tk.StringVar()
            if with_weight:
                ttk.Label(bar2, text=t("重み ≧"), style="Group.TLabel").pack(side="left")
                ttk.Spinbox(bar2, from_=0, to=1000, width=5, textvariable=min_var).pack(
                    side="left", padx=(4, 10))
            shown = ttk.Label(bar2, style="Faint.TLabel")
            shown.pack(side="right")

            tree = ttk.Treeview(box, columns=columns, show="headings", selectmode="browse")
            for col, head, (width, anchor, stretch) in zip(columns, headings, widths):
                tree.heading(col, text=head)
                tree.column(col, width=width, anchor=anchor, stretch=stretch)
            scroll = ttk.Scrollbar(box, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scroll.set, height=8)
            scroll.pack(side="right", fill="y")
            tree.pack(side="left", fill="both", expand=True)
            for var in (name_var, where_var, min_var):
                var.trace_add("write", lambda *_a: refresh(category))
            return box, {"tree": tree, "name": name_var, "where": where_var,
                         "min": min_var, "shown": shown}

        pool_box, pool = make_list(
            panes, ("name", "where"), (t("曲名"), t("置き場")),
            ((240, "w", True), (130, "w", False)), False)
        used_box, used = make_list(
            panes, ("name", "where", "weight", "share"), (t("曲名"), t("置き場"), t("重み"), t("確率")),
            ((220, "w", True), (130, "w", False), (64, "e", False), (64, "e", False)), True)
        panes.add(pool_box, weight=1)
        panes.add(used_box, weight=1)

        # 左の一覧の操作は左に、右の一覧の操作は右に寄せる。
        ttk.Button(bottom, text=t("全て使う"),
                   command=lambda: set_all(category, None)).pack(side="left")
        ttk.Button(bottom, text=t("使う >>"), width=8,
                   command=lambda: move(category, pool["tree"].focus(), True)).pack(
                       side="left", padx=(6, 12))
        ttk.Button(bottom, text=t("全て外す"), command=lambda: set_all(category, 0)).pack(side="right")
        ttk.Button(bottom, text=t("<< 外す"), width=8,
                   command=lambda: move(category, used["tree"].focus(), False)).pack(
                       side="right", padx=(6, 6))
        weight_var = tk.StringVar()
        spin = ttk.Spinbox(bottom, from_=0, to=1000, width=6, textvariable=weight_var)
        spin.pack(side="right", padx=(6, 12))
        ttk.Label(bottom, text=t("選んだ曲の重み")).pack(side="right")
        summary = ttk.Label(bottom, style="Faint.TLabel")
        summary.pack(side="left", fill="x", expand=True)

        tabs[category] = {"pool": pool, "used": used, "weight_var": weight_var,
                          "spin": spin, "summary": summary, "remember": {},
                          "quiet": False}

        def on_select(_event):
            item = used["tree"].focus()
            if item and item in model.rows:
                tab = tabs[category]
                tab["quiet"] = True
                weight_var.set(str(model.rows[item][category]))
                tab["quiet"] = False

        def on_weight(*_args):
            if tabs[category]["quiet"]:
                return
            item = used["tree"].focus()
            if not item or item not in model.rows:
                return
            try:
                value = max(0, int(float(weight_var.get() or 0)))
            except ValueError:
                return
            if model.rows[item][category] != value:
                model.rows[item][category] = value
                refresh(category, keep=item)

        for side in (pool, used):
            side["tree"].bind("<<TreeviewSelect>>",
                              lambda _e, tree=side["tree"]: last_tree.update({category: tree}), add="+")
            side["tree"].bind("<space>", lambda _e, tree=side["tree"]: (
                last_tree.update({category: tree}), toggle_preview(), "break")[-1])
        pool["tree"].bind("<Double-1>",
                          lambda e: move(category, pool["tree"].identify_row(e.y), True))
        used["tree"].bind("<Double-1>",
                          lambda e: move(category, used["tree"].identify_row(e.y), False))
        # add="+" が無いと、上で足した last_tree の更新が置き換わって試聴が右の選択を追わない。
        used["tree"].bind("<<TreeviewSelect>>", on_select, add="+")
        weight_var.trace_add("write", on_weight)
        spin.bind("<Return>", on_weight)

    def move(category, name, use):
        """右へ入れる（use=True）／右から外す。外した重みは覚えておき、戻すと元に戻る。"""
        if not name or name not in model.rows:
            return
        tab = tabs[category]
        row = model.rows[name]
        if use:
            if row[category] <= 0:
                row[category] = tab["remember"].get(name) or model.default_weight or DEFAULT_WEIGHT
        elif row[category] > 0:
            tab["remember"][name] = row[category]
            row[category] = 0
        refresh(category, keep=name if use else None)

    def filter_of(side):
        try:
            min_weight = int(float(side["min"].get() or 0))
        except ValueError:
            min_weight = 0
        return side["name"].get().strip(), side["where"].get(), min_weight

    def visible(category, side):
        """その一覧の絞り込みに掛かる曲名。"""
        name_f, where_f, min_w = filter_of(side)
        return [name for name in sorted(model.rows)
                if matches(name, model.rows[name]["where"], model.rows[name][category],
                           name_f, where_f, min_w)]

    def set_all(category, value):
        """表示中の曲だけに効く（絞り込んでから押せば、その範囲だけ入り切りできる）。"""
        tab = tabs[category]
        names = visible(category, tab["pool"] if value is None else tab["used"])
        for name in names:
            row = model.rows[name]
            if value == 0:
                if row[category] > 0:
                    tab["remember"][name] = row[category]
                row[category] = 0
            elif row[category] <= 0:
                row[category] = tab["remember"].get(name) or model.default_weight or DEFAULT_WEIGHT
        refresh(category)

    def refresh(category, keep=None):
        tab = tabs[category]
        pool, used = tab["pool"], tab["used"]
        shares = model.shares(category)
        pool["tree"].delete(*pool["tree"].get_children())
        used["tree"].delete(*used["tree"].get_children())
        pool_names = visible(category, pool)
        used_all = [n for n in sorted(model.rows) if model.rows[n][category] > 0]
        used_names = [n for n in visible(category, used) if model.rows[n][category] > 0]
        for name in pool_names:
            row = model.rows[name]
            pool["tree"].insert("", "end", iid=name,
                                values=(name, where_text(row["where"])),
                                tags=("on" if row[category] > 0 else "off",))
        for name in used_names:
            row = model.rows[name]
            used["tree"].insert("", "end", iid=name, values=(
                name, where_text(row["where"]),
                row[category], "{:.0f}%".format(shares[name])))
        # 右に入っている曲は左では薄く出す（同じ曲が2度見えても迷わないように）。
        pool["tree"].tag_configure("on", foreground="#646b76")
        pool["shown"].configure(text=t("{shown} / {total} 曲", shown=len(pool_names), total=len(model.rows)))
        used["shown"].configure(text=t("{shown} / {total} 曲", shown=len(used_names), total=len(used_all)))
        total = sum(r[category] for r in model.rows.values())
        if not model.rows:
            text = t("曲が見つかりません。上の2つのフォルダに .mp3 / .ogg / .wav を置いてください")
        elif not used_all and model.scope_key is not None:
            text = t("使う曲がありません。この種類の戦闘では全ワールド共通の曲が鳴ります")
        elif not used_all:
            text = t("使う曲がありません。この種類の戦闘では素の曲が鳴ります")
        else:
            text = t("{all} 曲中 {used} 曲を使います。重みの合計 {total}",
                     all=len(model.rows), used=len(used_all), total=total)
        tab["summary"].configure(text=text)
        if keep and used["tree"].exists(keep):
            used["tree"].selection_set(keep)
            used["tree"].focus(keep)
        else:
            tab["quiet"] = True
            tab["weight_var"].set("")
            tab["quiet"] = False
        update_title()

    for key, label, note in CATEGORIES:
        make_tab(key, label, note)
        refresh(key)

    status = ttk.Label(footer, style="Faint.TLabel",
                       text=t("保存すると次の戦闘から効く"))
    status.pack(side="left")

    def on_scope(_event=None):
        """設定対象を替える。編集中の値は対象ごとに持ったままで、保存はまとめて書く。"""
        model.set_scope(scope_keys.get(scope_var.get()))
        for key, _l, _n in CATEGORIES:
            # 外した重みの控えは曲名で引くので、前の対象のものを次の対象へ持ち込まない
            tabs[key]["remember"].clear()
            refresh(key)

    scope_combo.bind("<<ComboboxSelected>>", on_scope)

    def rescan():
        if model.dirty() and not messagebox.askyesno(
                t("読み直す"), t("未保存の変更があります。破棄して読み直しますか？"), parent=root):
            return
        model.reload()
        fill_scopes()
        default_var.set(str(model.default_weight))
        avoid_var.set(bool(model.settings.get("AVOID_REPEAT", True)))
        for key, _l, _n in CATEGORIES:
            refresh(key)
        status.configure(text=t("読み直しました（{count} 曲）", count=len(model.rows)))

    def save():
        if model.save():
            for key, _l, _n in CATEGORIES:
                refresh(key)
            status.configure(text=t("保存しました {time}  {path}",
                                    time=time.strftime("%H:%M:%S"), path=model.active_path()))
        else:
            # 共通と世界のファイルをまとめて書くので、どれが書けなかったかは置き場で示す
            messagebox.showerror(t("保存に失敗しました"),
                                 t("{path} に書けませんでした。\n"
                                   "ファイルが読めない間は上書きしません。", path=model.state_dir),
                                 parent=root)

    def close():
        modtool.close_window(root, model.root, MOD_DIR, model.dirty, model.save)

    ttk.Button(footer, text=t("閉じる"), command=close).pack(side="right")
    ttk.Button(footer, text=t("保存"), style="Accent.TButton",
               command=save).pack(side="right", padx=(0, 6))
    ttk.Button(footer, text=t("読み直す"), command=rescan).pack(side="right", padx=(0, 6))
    root.protocol("WM_DELETE_WINDOW", close)

    if not model.rows:
        messagebox.showinfo(t(TITLE),
                            t("曲が1つも見つかりません。\n\n{assets}\n{state}\n\nに .mp3 / .ogg / .wav を置いて「読み直す」",
                              assets=model.asset_dir or t("（ゲームの場所が未設定）"), state=model.state_dir),
                            parent=root)
    return root


def dump(model):
    print("assets  : {}".format(model.asset_dir))
    print("state   : {}".format(model.state_dir))
    print("playlist: {} ({})".format(model.playlist_path,
                                      "exists" if os.path.isfile(model.playlist_path) else "missing"))
    print()
    head = "{:<44} {:<8}".format("track", "where") + "".join(
        " {:>10}".format(label) for _k, label, _n in CATEGORIES)
    print(head)
    for name in sorted(model.rows):
        row = model.rows[name]
        print("{:<44} {:<8}".format(name[:44], row["where"]) + "".join(
            " {:>10}".format(row[key]) for key, _l, _n in CATEGORIES))
    for key, label, _n in CATEGORIES:
        shares = model.shares(key)
        print("{}: {}".format(label, ", ".join(
            "{} {:.0f}%".format(n, s) for n, s in sorted(shares.items()) if s > 0) or "(素の曲)"))
    for world in model.worlds:
        used = model.used_tracks(model.world_rows[world])
        print("world {}: {}".format(world, ", ".join(
            "{} {}".format(name, "/".join(str(used[name][key]) for key, _l, _n in CATEGORIES))
            for name in sorted(used)) or "(共通の設定)"))


def main(argv):
    model = Model()
    if "--dump" in argv:
        dump(model)
        return 0
    modtool.use_game_language(MOD_DIR)
    build_window(model).mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
