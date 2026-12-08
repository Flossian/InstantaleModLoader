# -*- coding: utf-8 -*-
r"""画像生成の設定の画面。元 `InstantaleStableDiffusionMod` の GUI を写した形。

    python runtime/mods/343_stable_diffusion/tool.py           窓を開く
    python runtime/mods/343_stable_diffusion/tool.py --dump    窓を開かず、状態を標準出力に出す

TECH.md §3.12 の契約で動く（`131_sharp_portrait` の道具と同じ）。
ローダの設定画面（`tools/gui.py`）が `mod.json` の `"tool"` を見てこのファイルを
サブプロセスで起動し、場所は環境変数で渡す。直接起動したときは自分で探す。

##### なぜ専用の画面か

設定は 55 項目あり、ローダの設定画面はそれを宣言順に1列で並べる。
対になる値（短辺と長辺、方法と steps と cfg）が離れ、
入れた数字が**実際に何ピクセルになるのか**も分からない。
規則（LoRA の付け替えや条件つき追加）は表なので、そもそも宣言できない。

##### 元 GUI との対応

タブの並びと名前、GroupBox の切り方、「有効」のチェックで内容を残したまま
無効にできる作りまで、元 GUI に合わせてある。

| 元 GUI | ここ | 違い |
|---|---|---|
| 導入 / 管理 | 状態 / モデル | 導入・原状復帰は無い（DLL を差し替えないため）。状態とモデルの差し替えを置く。版26 でカスタムプリセット（`presets.py` の後半）を足した |
| 解像度 | 解像度 | 種類が縦長 / 横長 / 正方形ではなく 立ち絵 / 敵 / 背景（呼び手で分かるため） |
| LoRA 付替 | LoRA 付替 | 同じ |
| プロンプト追加 | プロンプト追加 | 同じ |
| 条件付き追加 | 条件付き追加 | 対象（プロンプト / ネガティブ）も選べる |
| タグ除去 | タグ除去 | 同じ |
| 完全置き換え | 完全置き換え | 同じ |
| サンプラー | サンプラー | 種類ではなく段（1段目 / 2段目 / LCM の段）で持つ |
| （無し） | モデル別 | 版26。`model` の付いた行と、モデルの系統に合わせたプロンプトの雛形（`profiles.py`） |
| （無し） | 高度設定 | 今の絵を下絵にした描き直し（img2img）と、2つのモデルで続けて描く（txt2img→img2img）。部品は `img2img.py`。版29 で立ち絵の顔だけの描き直し（`faces.py`）、版30 で表情差分の描き直しの強さ（SD1.5・SDXL・その他・モデルごとに変える）とタグ（`variants.py`）と、顔を描くモデルの決まり方の表示（`outlook.expression_models`）を足した |
| （無し） | 次に描く絵（タブの上の帯） | 種類ごとのモデル・寸法・サンプラーと、効いていない設定。計算は `outlook.py`（VERIFICATION.md §3.65） |

一覧の行は「選択行を削除」ではなく行ごとの `×` で消す（Tk の表に合わせた）。

##### 触るもの

書くのは `settings/mod_settings.json` の自分の項と
`state/stable_diffusion/prompt_rules.json` だけ。
ゲームのファイルは触らない。
MOD 本体（`stable_diffusion.py`）は import しない。共通部品は `sizes.py` と `rules.py`。
"""
import io
import json
import os
import sys
import threading

MOD_DIR = os.path.dirname(os.path.abspath(__file__))
if MOD_DIR not in sys.path:
    sys.path.insert(0, MOD_DIR)
# 共有の土台（`tools/modtool.py`）。ほかの設定画面と同じく `IML_ROOT` を先に見る
# （検証用の仮フォルダや local\ に置いた MOD でも、起動側の木の modtool を使う）。無ければ3つ上。
_IML_ROOT = os.environ.get("IML_ROOT") or ""
for _tools in ([os.path.join(_IML_ROOT, "tools")] if _IML_ROOT else []) + [
        os.path.normpath(os.path.join(MOD_DIR, os.pardir, os.pardir, os.pardir, "tools"))]:
    if os.path.isfile(os.path.join(_tools, "modtool.py")):
        if _tools not in sys.path:
            sys.path.insert(0, _tools)
        break

import assets     # noqa: E402  自分の隣（モデルの置き場とダウンロード）
import faces      # noqa: E402  自分の隣（顔だけ描き直すの設定名）
import img2img    # noqa: E402  自分の隣（描き直しと続けて描くの設定名）
import iniimport  # noqa: E402  自分の隣（元 MOD の ini の取り込み）
import modtool  # noqa: E402
import outlook   # noqa: E402  自分の隣（次に描く絵の見通し）
import presets   # noqa: E402  自分の隣（SD1.5 / SDXL のプリセット）
import profiles  # noqa: E402  自分の隣（モデルの系統に合わせたプロンプトの雛形）
import rules as rulebook  # noqa: E402  自分の隣（本体と共通の規則）
import variants  # noqa: E402  自分の隣（表情差分の設定名）
import sizes    # noqa: E402  自分の隣（本体と共通の計算）
import tagbook  # noqa: E402  自分の隣（Danbooru のタグ一覧）

modtool.add_loader_path(modtool.locate(MOD_DIR)[0], MOD_DIR)   # ローダを sys.path に載せる（言語は main() で決める）
from instantale_modloader import i18n  # noqa: E402

t = i18n.translator(__file__)

MOD_NAME = modtool.mod_name(MOD_DIR)

#: 画面に出す種類（元 GUI の portrait / landscape / square に当たる）。
KIND_LABELS = (("portrait", i18n.mark("立ち絵 (キャラ):")),
               ("enemy", i18n.mark("敵・モンスター:")),
               ("background", i18n.mark("背景:")))

#: 「拡大しない条件」は全体の行も持つ（元 GUI の skip_if と skip_if_<種類>）。
SKIP_LABELS = (("any", i18n.mark("全種類に効く条件:")),) + KIND_LABELS

#: 追加・除去・置き換えの固定行も全体の行を持つ。規則は `any` の行を全種類に当て、
#: ini の取り込みも `any = …` をこの行に写す。欄が無いと画面に出ないまま
#: `gather_rules` が組み直すときに落ち、保存で消える。
RULE_LABELS = (("any", i18n.mark("全種類:")),) + KIND_LABELS

#: 解像度のタブの GroupBox。
SIZE_GROUPS = ((i18n.mark("立ち絵 (キャラクタ)"), ("PORTRAIT_SHORT", "PORTRAIT_MAX_LONG")),
               (i18n.mark("敵・モンスター"), ("ENEMY_SHORT", "ENEMY_MAX_LONG")),
               (i18n.mark("背景"), ("BACKGROUND_SHORT", "BACKGROUND_MAX_LONG")))

#: サンプラーのタブの GroupBox（元 GUI の portrait / landscape / square に当たる段）。
SAMPLER_GROUPS = (
    (i18n.mark("1段目 (立ち絵と敵)"), ("STAGE1_METHOD", "STAGE1_STEPS",
                                       "STAGE1_CFG", "STAGE1_SCHEDULER")),
    (i18n.mark("2段目 (立ち絵と敵の描き直し)"), ("STAGE2_METHOD", "STAGE2_STEPS",
                                                 "STAGE2_CFG", "STAGE2_SCHEDULER")),
    (i18n.mark("LCM の段 (背景・敵。画質を下げると立ち絵も)"), ("LCM_METHOD", "LCM_STEPS",
                                                                "LCM_CFG", "LCM_SCHEDULER")),
)

#: 状態 / モデルのタブの GroupBox。
MODEL_GROUPS = (
    (i18n.mark("モデルの差し替え (空 = ゲームのまま)"), ("CHECKPOINT_PATH", "TAESD_PATH",
                                                         "VAE_PATH", "LORA_DIR")),
    (i18n.mark("安全弁"), ("MODEL_SAFETY", "STRIP_LORA")),
    (i18n.mark("実験用"), ("DISABLE_TAESD", "DISABLE_VAE", "DIFFUSERS_RESIZE")),
)

#: 「参照」を出す項目と、選ばせる物。
PICKERS = {"CHECKPOINT_PATH": (i18n.mark("チェックポイント"), (("safetensors", "*.safetensors"),)),
           "TAESD_PATH": (i18n.mark("TAESD デコーダ"), (("safetensors", "*.safetensors"),)),
           "VAE_PATH": ("VAE", (("safetensors", "*.safetensors"),)),
           "LORA_DIR": (i18n.mark("LoRA の置き場"), None)}

#: 各タブの上に出す説明（元 GUI の灰色の一文に当たる）。鍵はタブの名前の原文。
BLURBS = {
    "解像度": i18n.mark("アスペクト比は保たれる。倍率 = min(短辺の目標 ÷ 元の短辺, 長辺の上限 ÷ 元の長辺) で、"
                        "1.0 未満にはならない。その後、両辺が 64 の倍数に丸められる。"
                        "ゲームの値のままなら何も書き込まない。"),
    "LoRA 付替": i18n.mark("ゲームが要求する LoRA の付け替え / 無効化。実ファイル名に拡張子 .safetensors は要らない。"
                           "「:強度」で強さを指定できる（例: LCM_LoRA_SDXL:1.0）。「off」と書くとその LoRA を適用しない。"
                           "SDXL のモデルを使う間は SD1.5 用 LoRA を必ず off にすること（クラッシュ防止）。"
                           "「有効」のチェックを外した行は、内容を残したまま無効になる。"),
    "プロンプト追加": i18n.mark("画像の種類ごとに (ネガティブ) プロンプトの末尾へ追加する。"
                                "<lora:ファイル名:強度> の LoRA タグも、普通のタグも書ける。空欄 = 追加しない。"
                                "「有効」のチェックを外した行は、内容を残したまま無効になる。"),
    "条件付き追加": i18n.mark("ゲーム本来のプロンプトに特定の語を含む場合だけ末尾へ追記する（男女で LoRA 切替など）。"
                              "種類は any / 立ち絵 / 敵 / 背景。条件は「/」区切りで、どれか 1 つ含まれれば成立する。"
                              "!語 は「含まれない」ことが条件。例: 1boy/male/man → <lora:maleStyle:0.8>。"
                              "判定は単語境界つき・大文字小文字を問わない。"),
    "タグ除去": i18n.mark("ゲームの (ネガティブ) プロンプトから、カンマ区切りで指定したタグを取り除く"
                          "（ゲームが固定で埋め込む画風タグ外しに）。1区画単位・大文字小文字を問わない完全一致で、"
                          "watercolor と書いても watercolor painting は消えない。"
                          "重みの括弧の中でも当たる（(nsfw, worst quality:1.4) から nsfw と書けば nsfw だけ消える）。"),
    "完全置き換え": i18n.mark("記入した種類は (ネガティブ) プロンプトが丸ごとここの内容になる。"
                              "{prompt} と書いた位置にゲーム本来のプロンプトが埋め込まれる。"
                              "{prompt} 無しだと、その種類の画像は毎回ほぼ同じ絵になる。"),
    "モデル別": i18n.mark("モデルを指定した規則。ここの行は「モデル」に当たるチェックポイントで描くときだけ効く。"
                          "sd15 / sdxl は中身から見分けた系統、ほかの語はチェックポイントのファイル名の一部（例: novaAnimeXL）。"
                          "「/」でどれか 1 つ、!語 で除く。Illustrious と Pony はどちらも sdxl なのでファイル名で分ける。"
                          "雛形のボタンは、いまのチェックポイントのファイル名を「モデル」にした行を入れる"
                          "（同じ雛形を入れ直すと前の行を置き換える）。ほかのタブの行はどのモデルでも効く。"
                          "下の2つの表は、ゲームの本文の語を Danbooru のタグへ寄せる。"
                          "語の置き換えは読み違えられる言い方を直す（plate mail が皿と読まれた）。"
                          "タグとの照合（alias）は別名を正しいタグへ直すが、試した範囲では絵の良し悪しの差は見えていない。"),
    "サンプラー": i18n.mark("段ごとにサンプラーを上書きする。ゲームの値のままなら書き込まない。"
                            "lcm は LCM LoRA 専用（4〜8 steps・cfg 1〜2）で、LoRA を外したまま使うと破綻する。"),
    "高度設定": i18n.mark("描き方を足す設定。既定は切（ゲームのまま）で、sdcpp 系のときだけ効く。\n"
                          "プリセットは「状態 / モデル」で保存したカスタムプリセットから選ぶ。\n"
                          "「（ゲーム既定のモデル）」は、ゲームで選んだモデルで描く（寸法・サンプラーはほかのタブの値）。"),
}

#: 高度設定のプリセットのプルダウンで、空の設定（ゲームで選んだモデルで描く）の見せ方。
SAME_LABEL = i18n.mark("（ゲーム既定のモデル）")

#: txt2img→img2img を入にするときに確かめる文（道具画面の通知なので丁寧語）。
CHAIN_CONFIRM = i18n.mark("絵を2つのモデルで続けて描くため、ゲームのモデルとは別にモデルを読み込みます。\n\n"
                          "VRAM が足りないと、絵の生成がとても遅くなったり、ゲームが落ちたりします。\n"
                          "1枚にかかる時間も、およそ2倍になります。\n\n"
                          "使いますか？")

#: 顔の描き直しのプリセットのプルダウンで、空の設定（立ち絵を描いたプリセットで描く）の見せ方。
FACE_SAME_LABEL = i18n.mark("（立ち絵を描いたプリセット）")

#: 種類ごとのプリセットのプルダウンで、空の設定（プリセットを使わずに描く）の見せ方。
KIND_SAME_LABEL = i18n.mark("（プリセットを使わない）")

#: 高度設定のタブの種類の並び。
ADVANCED_KINDS = (("portrait", i18n.mark("立ち絵")), ("enemy", i18n.mark("敵・モンスター")),
                  ("background", i18n.mark("背景")))

#: 本体のログ（`stable_diffusion.py` の `LOG_BASENAME`）。帯の「前に描いた絵」はここから読む。
LOG_BASENAME = "stable_diffusion.log"

#: ゲームが選んでいるバックエンド（GAME.md §2.12.1）。
CONFIG_TAIL = os.path.join("Darmabeko", "Instantale", "config.json")


def game_local_setting():
    """ゲームの `config.json` のローカルのモデルの欄。読めなければ空の辞書。"""
    base = os.environ.get("LOCALAPPDATA") or ""
    try:
        with io.open(os.path.join(base, CONFIG_TAIL), encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return {}
    return ((data.get("ai_setting") or {}).get("local_model_setting") or {}) if isinstance(data, dict) else {}


def game_config():
    """ゲームの `config.json` の画像生成の欄。読めなければ空の辞書。"""
    return game_local_setting().get("sd_backend") or {}


def game_model():
    """ゲームで選んでいる画像のモデルの名前（`sotemix_v30` など）。読めなければ空。"""
    return str(game_local_setting().get("model_name") or "")


def describe_family(values, game_dir=""):
    """選んだチェックポイントの系統を1行で。読めなければその旨。"""
    path = str(values.get("CHECKPOINT_PATH") or "").strip()
    if not path:
        return t("チェックポイント: 差し替えなし（系統はゲーム内で選んだモデルで決まる）")
    full = path if os.path.isabs(path) else os.path.join(game_dir, path)
    family = sizes.family_of(full)
    if family is None:
        return t("チェックポイント: {name}（系統が読めません。パスを確かめてください）",
                 name=os.path.basename(path))
    return t("チェックポイント: {name}（中身から見て {family}）",
             name=os.path.basename(path), family="SDXL" if family == "sdxl" else "SD1.5")


def preview_lines(values):
    """入れた値で実際に何ピクセルになるかを、種類ごとに1行で。"""
    bases = {"portrait": ((256, 512), (512, 1024)),
             "enemy": ((512, 512),),
             "background": ((1024, 512),)}
    prefixes = {"portrait": "PORTRAIT", "enemy": "ENEMY", "background": "BACKGROUND"}
    lines = []
    for kind, label in KIND_LABELS:
        try:
            short = int(values.get(prefixes[kind] + "_SHORT"))
            long_ = int(values.get(prefixes[kind] + "_MAX_LONG"))
        except (TypeError, ValueError):
            lines.append(t("{label} 数字を入れてください", label=t(label)))
            continue
        scale = sizes.size_scale(kind, short, long_)
        parts = []
        for width, height in bases[kind]:
            new = sizes.scaled(width, height, scale)
            if new is None:
                parts.append(t("{width}x{height} のまま", width=width, height=height))
            else:
                parts.append(t("{width}x{height} → {new_width}x{new_height} (画素 x{ratio})",
                               width=width, height=height, new_width=new[0], new_height=new[1],
                               ratio="{:.2f}".format(new[0] * new[1] / float(width * height))))
        lines.append("{} {}".format(t(label), t("、").join(parts)))
    return lines


def by_model(row):
    """「モデル別」のタブが持つ行か（`model` か雛形の印が付いている）。"""
    return bool(str(row.get("model") or "").strip() or row.get("profile"))


#: 「モデル別」の規則の一覧が持つ節（語の置き換えとタグの照合は別の表）。
MODEL_TAB_SECTIONS = ("remove", "replace", "add", "skip_upscale")


def model_rows(rules_in):
    """「モデル別」のタブに出す行。節の名前を `section` に入れて1列に並べる。"""
    out = []
    for section in MODEL_TAB_SECTIONS:
        for row in rules_in.get(section) or []:
            if by_model(row):
                got = dict(row)
                got["section"] = section
                out.append(got)
    return out


def split_model_rows(rows):
    """`model_rows` の逆。節ごとの辞書へ戻す（`section` は落とす）。"""
    got = dict((section, []) for section in MODEL_TAB_SECTIONS)
    for row in rows:
        row = dict(row)
        section = row.pop("section", None) or "add"
        if section in got:
            got[section].append(row)
    return got


def find_row(rows, section, kind, target):
    """固定行に出す1件。条件つきの行（`when` 在り）とモデル別の行は一覧のタブが持つので外す。"""
    for row in rows:
        if by_model(row):
            continue
        if str(row.get("kind") or "any") != kind:
            continue
        if section == "skip_upscale":
            return row
        if str(row.get("target") or "prompt") != target:
            continue
        if section in ("add", "replace") and str(row.get("when") or "").strip():
            continue
        return row
    return None


def unshown_rows(rules_in, fixed_keys):
    """画面のどの欄にも出ない行 `{節: [行]}`。保存は画面の中身から組み直すので、これを書き戻して消さない。

    `fixed_keys` は固定行の `(節, 種類, 対象)` の並び。固定行は1種類に1行しか出せず、
    条件つきの一覧は追加の行だけを持つので、同じ種類の2行目以降と、モデルの無い条件つきの置換は
    手で書いたときだけ在り、画面に出ない。
    """
    shown = set()
    for section, kind, target in fixed_keys:
        row = find_row(rules_in.get(section) or [], section, kind, target)
        if row is not None:
            shown.add(id(row))
    out = {}
    for section in MODEL_TAB_SECTIONS:
        rows = [row for row in rules_in.get(section) or []
                if id(row) not in shown and not by_model(row)
                and not (section == "add" and str(row.get("when") or "").strip())]
        if rows:
            out[section] = rows
    return out


def _button_width(text, source_width):
    """ボタンの幅（平均の字幅の数）。日本語の画面では `source_width` のまま、ほかの言語では字の幅に合わせて広げる。

    日本語に合わせた幅のままだと、英語の「Add expression」が切れた（`tools/gui.py` の `_button_width` と同じ形）。
    """
    if modtool.label_lang() == modtool.SOURCE_LANG:
        return source_width
    from tkinter import font as tkfont
    font = tkfont.nametofont("TkDefaultFont")
    unit = font.measure("0") or 1
    return max(source_width, -(-font.measure(text) // unit) + 2)


class _FixedRows(object):
    """種類ごとに1行ずつの欄（元 GUI の GroupBox の中身と同じ形）。

    行は「種類のラベル / 入力欄 / 有効のチェック」。空欄はその種類を触らない。
    """

    def __init__(self, parent, labels, section, target, rows, width=64):
        import tkinter as tk
        from tkinter import ttk

        self.section = section
        self.target = target
        self.vars = {}
        field = "when" if section == "skip_upscale" else "text"
        for index, (kind, label) in enumerate(labels):
            found = find_row(rows, section, kind, target) or {}
            ttk.Label(parent, text=t(label)).grid(row=index, column=0, sticky="w",
                                                  padx=(0, 8), pady=2)
            text = tk.StringVar(value=str(found.get(field) or ""))
            ttk.Entry(parent, textvariable=text, width=width).grid(
                row=index, column=1, sticky="ew", pady=2)
            enabled = tk.BooleanVar(value=bool(found.get("enabled", True)))
            ttk.Checkbutton(parent, text=t("有効"), variable=enabled).grid(
                row=index, column=2, sticky="w", padx=(8, 0), pady=2)
            self.vars[kind] = (text, enabled)
        parent.columnconfigure(1, weight=1)

    def get(self):
        """書ける形の行。空欄の種類は落とす。"""
        out = []
        field = "when" if self.section == "skip_upscale" else "text"
        for kind, (text, enabled) in self.vars.items():
            value = text.get().strip()
            if not value:
                continue
            row = {"enabled": bool(enabled.get()), "kind": kind, field: value}
            if self.section != "skip_upscale":
                row["target"] = self.target
            out.append(row)
        return out


class _ListTable(object):
    """行を足したり消したりできる表（元 GUI の DataGrid に当たる）。"""

    def __init__(self, parent, columns, rows):
        import tkinter as tk
        from tkinter import ttk

        self.columns = columns
        self.keys = set(key for key, _label, _width in columns)
        self.rows = []
        self._tk, self._ttk = tk, ttk
        head = ttk.Frame(parent)
        head.pack(fill="x", pady=(4, 0))
        ttk.Label(head, text=t("有効"), width=5).pack(side="left")
        for _key, label, width in columns:
            ttk.Label(head, text=t(label), width=width).pack(side="left", padx=(4, 0))
        self.body = ttk.Frame(parent)
        self.body.pack(fill="x")
        ttk.Button(parent, text=t("行を追加"), width=_button_width(t("行を追加"), 12),
                   command=lambda: self.add({})).pack(anchor="w", pady=(6, 0))
        for row in rows:
            self.add(row)

    def add(self, row):
        tk, ttk = self._tk, self._ttk
        line = ttk.Frame(self.body)
        line.pack(fill="x", pady=1)
        # 欄の無い項目（雛形の印 `profile` など）は持ったまま保存へ戻す。
        state = {"vars": {}, "extra": dict((key, value) for key, value in row.items()
                                           if key not in self.keys and key != "enabled")}
        enabled = tk.BooleanVar(value=bool(row.get("enabled", True)))
        ttk.Checkbutton(line, variable=enabled, width=3).pack(side="left")
        state["enabled"] = enabled
        for key, _label, width in self.columns:
            value = str(row.get(key) or "")
            if key == "kind":
                var = tk.StringVar(value=value or "any")
                ttk.Combobox(line, textvariable=var, values=list(rulebook.KINDS),
                             state="readonly", width=width).pack(side="left", padx=(4, 0))
            elif key == "target":
                var = tk.StringVar(value=value or "prompt")
                ttk.Combobox(line, textvariable=var, values=list(rulebook.TARGETS),
                             state="readonly", width=width).pack(side="left", padx=(4, 0))
            elif key == "section":
                var = tk.StringVar(value=value or "add")
                ttk.Combobox(line, textvariable=var, values=list(MODEL_TAB_SECTIONS),
                             state="readonly", width=width).pack(side="left", padx=(4, 0))
            elif key == "mode":
                var = tk.StringVar(value=value or "alias")
                ttk.Combobox(line, textvariable=var, values=list(rulebook.TAG_MODES),
                             state="readonly", width=width).pack(side="left", padx=(4, 0))
            else:
                var = tk.StringVar(value=value)
                ttk.Entry(line, textvariable=var, width=width).pack(side="left", padx=(4, 0))
            state["vars"][key] = var

        def drop():
            line.destroy()
            self.rows.remove(state)

        ttk.Button(line, text="×", width=3, command=drop).pack(side="left", padx=(6, 0))
        state["line"] = line
        self.rows.append(state)

    def replace_rows(self, rows):
        """行を全部入れ替える（雛形を入れたとき）。"""
        for state in list(self.rows):
            state["line"].destroy()
        self.rows = []
        for row in rows:
            self.add(row)

    def get(self):
        """書ける形の行。選択欄しか入っていない行は落とす。"""
        out = []
        for state in self.rows:
            row = dict((key, state["vars"][key].get().strip()) for key in state["vars"])
            if not any(value for key, value in row.items()
                       if key not in ("kind", "target", "section", "mode")):
                continue
            got = dict(state["extra"])
            got.update(row)
            got["enabled"] = bool(state["enabled"].get())
            out.append(got)
        return out


class _ExpressionTable(object):
    """追加の表情の表（名前・意味・タグ）。行の id は画面に出さず、保存へ持ち回る（名前を変えても同じ表情と分かる）。"""

    COLUMNS = (("name", i18n.mark("名前"), 16), ("meaning", i18n.mark("意味（LLM に渡す説明）"), 30),
               ("tags", i18n.mark("タグ"), 40))

    def __init__(self, parent, rows):
        import tkinter as tk
        from tkinter import ttk

        self._tk, self._ttk = tk, ttk
        self.rows = []
        #: 行や欄が変わったときに呼ぶ関数（表情の数の目安を書き直す）。
        self.listeners = []
        frame = ttk.Frame(parent)
        frame.pack(anchor="w", padx=(14, 0), pady=(4, 0))
        head = ttk.Frame(frame)
        head.pack(fill="x")
        for _key, label, width in self.COLUMNS:
            ttk.Label(head, text=t(label), width=width).pack(side="left", padx=(0, 4))
        self.body = ttk.Frame(frame)
        self.body.pack(fill="x")
        ttk.Button(frame, text=t("表情を追加"), width=_button_width(t("表情を追加"), 12), command=lambda: self.add({})).pack(anchor="w", pady=(6, 0))
        for row in rows:
            self.add(row, notify=False)

    def _changed(self, *_args):
        for listener in list(self.listeners):
            listener()

    def add(self, row, notify=True):
        tk, ttk = self._tk, self._ttk
        line = ttk.Frame(self.body)
        line.pack(fill="x", pady=1)
        state = {"id": str(row.get("id") or ""), "vars": {}}
        for key, _label, width in self.COLUMNS:
            var = tk.StringVar(value=str(row.get(key) or ""))
            ttk.Entry(line, textvariable=var, width=width).pack(side="left", padx=(0, 4))
            var.trace_add("write", self._changed)
            state["vars"][key] = var

        def drop():
            line.destroy()
            self.rows.remove(state)
            self._changed()

        ttk.Button(line, text="×", width=3, command=drop).pack(side="left", padx=(2, 0))
        self.rows.append(state)
        if notify:
            self._changed()

    def get(self):
        """書ける形の行（`variants.normalize_added`）。名前・意味・タグが全部空の行は落とす。

        id の無い行（足したばかり）には、ここで付けて覚える（保存の前後で同じ id を返す）。
        """
        rows = []
        for state in self.rows:
            row = dict((key, variants.clean_text(var.get())) for key, var in state["vars"].items())
            if not any(row.values()):
                continue
            row["id"] = state["id"]
            rows.append((state, row))
        got = variants.normalize_added([row for _state, row in rows])
        for (state, _row), normalized in zip(rows, got):
            state["id"] = normalized["id"]
        return got


def _reopen(rules_in, settings, note):
    """取り込んだ内容で窓を開き直す（規則の欄は組み直しが要るため）。"""
    window = build_window(rules_in, settings, note)
    window.mainloop()


def build_window(rules_in=None, settings_in=None, note=""):
    """窓を組んで返す（`mainloop()` は呼ばない）。

    `rules_in` と `settings_in` が在れば、保存済みの値ではなくそちらを出す
    （ini を取り込んだ直後。押すまで保存はしない）。
    """
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from tkinter import font as tkfont

    root_dir, state_dir, game_dir = modtool.locate(MOD_DIR)
    decls = modtool.decls(MOD_DIR, root_dir)
    # v1.18.0 の置き場（state\models\）から移し、古い置き場を指したパスは読み替えて欄に出す。
    assets.migrate(state_dir)
    values = assets.relocate_values(modtool.load_settings(root_dir, MOD_DIR), state_dir)
    if settings_in:
        values = dict(values)
        values.update(settings_in)
    rules_now = rules_in if rules_in is not None else rulebook.load(state_dir)

    window = tk.Tk()
    window.title(t("Stable Diffusionの各種差し替え（ModLoader 版）"))
    theme = modtool.setup_theme(window, root_dir)
    # 表情差分の枠で、いま使っているモデルの行と強さの欄を青太字にする（青は設定画面の主操作の色）
    ttk.Style().configure("InUse.TLabel", foreground=(getattr(theme, "PALETTE", None) or {}).get("accent", "#2f6feb"))
    modtool.restore_window(root_dir, MOD_DIR, window, fallback="940x780")

    # タブの上の帯。どのタブで値を変えても、保存の前に次に描く絵の中身が変わる（`outlook.py`）。
    band = ttk.LabelFrame(window, text=t("次に描く絵"), padding=(10, 4))
    band.pack(fill="x", padx=12, pady=(10, 0))
    band_cells = []
    # 寸法とサンプラーは txt2img（ふだんの生成）のもの。img2img と txt2img→img2img は再生成のボタンで描くモデル。
    headings = ("", "txt2img", t("寸法"), t("サンプラー"), "img2img", "txt2img→img2img")
    for column, text in enumerate(headings):
        ttk.Label(band, text=text, style="Faint.TLabel").grid(row=0, column=column, sticky="w", padx=(0, 14))
    for row_index in range(len(outlook.KINDS)):
        # 最後の2列（img2img・txt2img→img2img）は長くなるので折り返す。
        band_cells.append([ttk.Label(band, text="", wraplength=230 if column >= 4 else 0, justify="left")
                           for column, _heading in enumerate(headings)])
        for column, cell in enumerate(band_cells[-1]):
            cell.grid(row=row_index + 1, column=column, sticky="nw", padx=(0, 14))
    band_game = ttk.Label(band, text="", style="Faint.TLabel")
    band_game.grid(row=len(outlook.KINDS) + 1, column=0, columnspan=len(headings), sticky="w", pady=(4, 0))
    band_last = ttk.Label(band, text="", style="Faint.TLabel", wraplength=880, justify="left")
    band_last.grid(row=len(outlook.KINDS) + 2, column=0, columnspan=len(headings), sticky="w")
    band_notes = ttk.Label(band, text="", style="Faint.TLabel", wraplength=880, justify="left")
    band_notes.grid(row=len(outlook.KINDS) + 3, column=0, columnspan=len(headings), sticky="w")
    log_path = os.path.join(root_dir, "out", LOG_BASENAME)
    band_log = {"stamp": None, "value": {"last": {}, "built": None}}

    def band_refresh(raw, custom, model):
        """帯を組み直す。ログは変わったときだけ読み直す。`custom`・`model` は refresh で読んだもの。"""
        try:
            stamp = (os.path.getmtime(log_path), os.path.getsize(log_path))
        except OSError:
            stamp = None
        if stamp != band_log["stamp"]:
            band_log["stamp"], band_log["value"] = stamp, outlook.read_log(log_path)
        merged = dict(values)
        merged.update(raw)
        got = outlook.build(merged, custom, game_config(), model, band_log["value"], game_dir, say=t)
        for cells, row in zip(band_cells, got["rows"]):
            for cell, text in zip(cells, row):
                cell.configure(text=text)
        band_game.configure(text=t("ゲーム既定 = ゲームで選んだモデル（{model}）{human}",
                                   model=got["game"] or t("読めない"),
                                   human=t("／人間の敵（闘技場の相手など）は立ち絵の行のモデルで描く")
                                   if got["human"] else ""))
        band_last.configure(text=t("前に描いた絵（ログ）: ") + t("／").join(
            "{} {}".format(label, text) for label, text in got["last"]))
        band_notes.configure(text=t("効いていない設定: ") + t("／").join(got["notes"]) if got["notes"] else "")

    book = ttk.Notebook(window)
    book.pack(fill="both", expand=True, padx=12, pady=(10, 0))
    entries = {}
    fixed = []
    tables = {}
    widgets = {}

    def page(title):
        """タブを足す。`title` はタブの名前の原文（`BLURBS` の鍵。画面には訳を出す）。"""
        frame = ttk.Frame(book)
        book.add(frame, text=" {} ".format(t(title)))
        inner = modtool.scrollable(frame)
        blurb = BLURBS.get(title)
        if blurb:
            ttk.Label(inner, text=t(blurb), style="Faint.TLabel", wraplength=790,
                      justify="left").pack(anchor="w", pady=(10, 6))
        return inner

    def group(parent, heading):
        box = ttk.LabelFrame(parent, text=t(heading), padding=8)
        box.pack(fill="x", pady=(0, 10))
        return box

    def setting_row(parent, key, row):
        decl = decls.get(key)
        if decl is None:
            return row
        ttk.Label(parent, text=decl["label"][modtool.label_lang()]).grid(
            row=row, column=0, sticky="nw", padx=(0, 10), pady=(4, 0))
        if decl["type"] == "bool":
            var = tk.BooleanVar(value=bool(values.get(key)))
            ttk.Checkbutton(parent, variable=var).grid(row=row, column=1,
                                                       sticky="w", pady=(4, 0))
        elif decl["type"] == "choice":
            var = tk.StringVar(value=str(values.get(key)))
            ttk.Combobox(parent, textvariable=var, values=decl["values"],
                         state="readonly", width=16).grid(row=row, column=1,
                                                          sticky="w", pady=(4, 0))
        else:
            var = tk.StringVar(value=str(values.get(key)))
            ttk.Entry(parent, textvariable=var).grid(row=row, column=1, sticky="ew",
                                                     pady=(4, 0))
        entries[key] = var
        if key in PICKERS:
            label, patterns = PICKERS[key]

            def pick(_key=key, _label=label, _patterns=patterns):
                if _patterns is None:
                    got = filedialog.askdirectory(title=t("{what}を選ぶ", what=t(_label)))
                else:
                    got = filedialog.askopenfilename(
                        title=t("{what}を選ぶ", what=t(_label)),
                        filetypes=list(_patterns) + [(t("すべて"), "*.*")])
                if got:
                    entries[_key].set(os.path.normpath(got))

            ttk.Button(parent, text=t("参照"), width=6, command=pick).grid(
                row=row, column=2, sticky="w", padx=(8, 0), pady=(4, 0))
        note = decl["note"][modtool.label_lang()]
        if note:
            ttk.Label(parent, text=note, style="Faint.TLabel", wraplength=660,
                      justify="left").grid(row=row + 1, column=1, columnspan=2,
                                           sticky="w")
        parent.columnconfigure(1, weight=1)
        return row + 2

    # ------------------------------------------------------- 状態 / モデル
    tab = page(i18n.mark("状態 / モデル"))
    widgets["status"] = ttk.Label(tab, text="", justify="left")
    widgets["status"].pack(anchor="w", pady=(10, 8))

    box = group(tab, i18n.mark("モデルの置き場（ゲームのフォルダは触らない）"))
    ttk.Label(box, style="Faint.TLabel", wraplength=740, justify="left",
              text=t("外に置いたモデルはここで指す。系統（SD1.5・SDXL）ごとにフォルダを分ける"
                     r"（state\stable_diffusion\models\<系統>\checkpoints / taesd / vae / lora）。"
                     "\n系統を混ぜるとゲームが落ちる。")
              ).pack(anchor="w")
    assets_note = ttk.Label(box, text="", justify="left")
    assets_note.pack(anchor="w", pady=(6, 0))
    widgets["assets_note"] = assets_note

    def refresh_assets():
        lines = [t("置き場: ") + assets.root_dir(state_dir)]
        lines.extend("  " + line for line in assets.describe(state_dir, say=t))
        widgets["assets_note"].configure(text=chr(10).join(lines))

    def open_dir():
        assets.ensure_dirs(state_dir)
        path = assets.root_dir(state_dir)
        try:
            os.startfile(path)                       # noqa: S606  Windows のみ
        except Exception:
            messagebox.showinfo(t("置き場"), t("エクスプローラで開けませんでした。\n") + path)
        refresh_assets()

    # ダウンロード（約10MB、待ちは最大120秒）は別スレッドで回す。Tk のメインスレッドで
    # 待つと、その間は画面が応答しない。Tk は他のスレッドから触れないので、
    # 終わったかは画面の側が `after` で見に行き、結果の表示はメインスレッドで出す。
    fetch_buttons = []

    def fetch(family, kind):
        if any(button.instate(["disabled"]) for button in fetch_buttons):
            return
        entry = assets.DOWNLOADS[(family, kind)]
        dest_dir = assets.dir_of(state_dir, family, kind)
        dest = os.path.join(dest_dir, entry["name"])
        if not messagebox.askokcancel(
                t(entry["label"]),
                t("{about}\n\n{url}\n\n{folder} へダウンロードします。続けますか？",
                  about=t(entry["about"]), url=entry["url"], folder=dest_dir)):
            return
        assets.ensure_dirs(state_dir)
        result = {}

        def work():
            try:
                result["done"] = assets.download(entry["url"], dest, say=t)
            except Exception as exc:              # スレッドで投げると誰も拾わない
                result["done"] = (False, t("ダウンロードできませんでした: {error}", error=exc))

        def finish():
            if "done" not in result:
                assets_note.after(200, finish)
                return
            for button in fetch_buttons:
                button.state(["!disabled"])
            ok, message = result["done"]
            refresh_assets()
            if not ok:
                messagebox.showerror(
                    t(entry["label"]),
                    message + chr(10) * 2 + t("手で入れる場合は次の手順です。") + chr(10)
                    + assets.manual_steps(entry, dest_dir, say=t))
                return
            if kind == "taesd" and "TAESD_PATH" in entries:
                entries["TAESD_PATH"].set(dest)          # 指す先も埋めておく
            messagebox.showinfo(t(entry["label"]), message)

        for button in fetch_buttons:
            button.state(["disabled"])
        assets_note.configure(text=t("{name} をダウンロードしています…", name=t(entry["label"])))
        threading.Thread(target=work, name="343 download", daemon=True).start()
        assets_note.after(200, finish)

    row = ttk.Frame(box)
    row.pack(anchor="w", pady=(8, 0))
    ttk.Button(row, text=t("置き場を開く"), command=open_dir).pack(side="left")
    for family, kind in (("sdxl", "taesd"), ("sd15", "taesd")):
        entry = assets.DOWNLOADS[(family, kind)]
        button = ttk.Button(row, text=t("{name} をダウンロード", name=t(entry["label"])),
                            command=lambda f=family, k=kind: fetch(f, k))
        button.pack(side="left", padx=(8, 0))
        fetch_buttons.append(button)

    # カスタムプリセット（版26。`presets.py` の後半）。組み込みのプリセットと同じく、
    # 読み込むのは欄までで、反映するのは下の「保存」。
    box = group(tab, i18n.mark("カスタムプリセット"))
    ttk.Label(box, style="Faint.TLabel", wraplength=740, justify="left",
              text=t("今の設定に名前を付けて保存し、あとで読み込める。\n"
                     "読み込んだ後に下の「保存」を押すと反映される。\n"
                     "プロンプトの規則は含まない。")).pack(anchor="w")
    custom_name = tk.StringVar()
    custom_new = tk.StringVar()
    line = ttk.Frame(box)
    line.pack(anchor="w", pady=(8, 0))
    ttk.Label(line, text=t("プリセット")).pack(side="left")
    custom_box = ttk.Combobox(line, textvariable=custom_name, state="readonly", width=34)
    custom_box.pack(side="left", padx=(8, 8))
    custom_detail = ttk.Label(box, text="", justify="left")
    custom_note = ttk.Label(box, text="", justify="left")

    def show_custom(*_args):
        entry = presets.find_custom(state_dir, custom_name.get())
        if entry is None:
            custom_detail.configure(text=t("保存したプリセットはまだない"))
            return
        got = entry["values"]
        custom_detail.configure(text=chr(10).join([
            describe_family(got, game_dir),
            t("TAESD デコーダ: {name}",
              name=os.path.basename(str(got.get("TAESD_PATH") or "")) or t("差し替えなし")),
            t("立ち絵 {portrait_short}/{portrait_long}・敵 {enemy_short}/{enemy_long}・"
              "背景 {background_short}/{background_long}",
              portrait_short=got.get("PORTRAIT_SHORT"), portrait_long=got.get("PORTRAIT_MAX_LONG"),
              enemy_short=got.get("ENEMY_SHORT"), enemy_long=got.get("ENEMY_MAX_LONG"),
              background_short=got.get("BACKGROUND_SHORT"), background_long=got.get("BACKGROUND_MAX_LONG")),
            t("LCM の段 {method} / {steps} / {cfg} / {scheduler}",
              method=got.get("LCM_METHOD"), steps=got.get("LCM_STEPS"), cfg=got.get("LCM_CFG"),
              scheduler=got.get("LCM_SCHEDULER")),
            t("保存日時: {when}", when=str(entry.get("saved") or t("不明")).replace("T", " "))]))

    def list_custom(select=None):
        names = [row["name"] for row in presets.load_custom(state_dir)]
        custom_box.configure(values=names)
        if select in names:
            custom_name.set(select)
        elif custom_name.get() not in names:
            custom_name.set(names[0] if names else "")
        show_custom()
        for listener in preset_listeners:
            listener(names)

    #: カスタムプリセットの一覧が変わったときに知らせる先（種類ごとのプリセットのプルダウン）。
    preset_listeners = []

    def use_custom():
        entry = presets.find_custom(state_dir, custom_name.get())
        if entry is None:
            return
        got, notes = presets.custom_values(entry, list(entries), say=t)
        for name, value in got.items():
            var = entries[name]
            var.set(bool(value) if isinstance(var, tk.BooleanVar) else value)
        custom_note.configure(text=chr(10).join(
            [t("「{name}」を読み込みました。内容を確認して「保存」を押してください。", name=entry["name"]),
             t("チェックポイント・TAESD・VAE・LoRA の置き場の変更は、ゲームを再起動すると反映されます。")]
            + ["※ " + note for note in notes]))

    def keep_custom():
        name = custom_new.get().strip() or custom_name.get().strip()
        if not name:
            messagebox.showerror(t("プリセット名がありません"), t("プリセット名を入力してください。"))
            return
        got, bad = modtool.coerce_all(MOD_DIR, current(), root_dir)
        if bad:
            messagebox.showerror(t("設定を確かめてください"), bad)
            return
        if presets.find_custom(state_dir, name) is not None and not messagebox.askyesno(
                t("上書きの確認"), t("「{name}」は既にあります。現在の設定で上書きしますか？", name=name)):
            return
        if not presets.save_custom(state_dir, name, got):
            messagebox.showerror(t("保存できませんでした"),
                                 t("{path} に書き込めませんでした。", path=presets.custom_path(state_dir)))
            return
        custom_new.set("")
        list_custom(select=name)
        custom_note.configure(text=t("現在の設定を「{name}」として保存しました。", name=name))

    def drop_custom():
        name = custom_name.get().strip()
        if not name or not messagebox.askyesno(t("削除の確認"), t("「{name}」を削除しますか？", name=name)):
            return
        presets.delete_custom(state_dir, name)
        list_custom()
        custom_note.configure(text=t("「{name}」を削除しました。", name=name))

    ttk.Button(line, text=t("読み込む"), command=use_custom).pack(side="left", padx=(0, 8))
    ttk.Button(line, text=t("削除"), command=drop_custom).pack(side="left")
    line = ttk.Frame(box)
    line.pack(anchor="w", pady=(6, 0))
    ttk.Label(line, text=t("プリセット名")).pack(side="left")
    ttk.Entry(line, textvariable=custom_new, width=36).pack(side="left", padx=(8, 8))
    ttk.Button(line, text=t("プリセットとして保存"), command=keep_custom).pack(side="left")
    ttk.Label(box, style="Faint.TLabel", wraplength=740, justify="left",
              text=t("名前が空なら、選択中のプリセットを上書きする")).pack(anchor="w", pady=(2, 0))
    custom_detail.pack(anchor="w", pady=(6, 0))
    custom_note.pack(anchor="w", pady=(6, 0))
    custom_name.trace_add("write", show_custom)
    list_custom()

    box = group(tab, i18n.mark("プリセット（元 MOD のモード切替）"))
    ttk.Label(box, style="Faint.TLabel", wraplength=740, justify="left",
              text=t("モードを移るときに、寸法・サンプラー・LoRA タグの除去・チェックポイント・TAESD を"
                     "まとめて入れ替える。\n入れ替えた後に下の「保存」を押すと反映される。")
              ).pack(anchor="w")
    preset_note = ttk.Label(box, text="", justify="left")

    def use_preset(key):
        values, notes = presets.resolve(key, state_dir, say=t)
        for name, value in values.items():
            if name in entries:
                entries[name].set(value)
        preset_note.configure(text=chr(10).join(
            [t("{name} を読み込みました。「保存」を押すと反映されます。",
               name=t(presets.by_key(key)["label"]))] + ["※ " + note for note in notes]))

    row = ttk.Frame(box)
    row.pack(anchor="w", pady=(8, 0))
    for preset in presets.PRESETS:
        ttk.Button(row, text=t(preset["label"]),
                   command=lambda k=preset["key"]: use_preset(k)).pack(side="left",
                                                                       padx=(0, 8))
    for preset in presets.PRESETS:
        ttk.Label(box, style="Faint.TLabel", wraplength=740, justify="left",
                  text="{}: {}".format(t(preset["label"]), t(preset["about"]))).pack(
            anchor="w", pady=(4, 0))
    preset_note.pack(anchor="w", pady=(6, 0))

    # 種類ごとのプリセット（版26。上級者向け）。既定は畳んで隠し、使うときは注意を確かめてから。
    kind_rows = (("PORTRAIT_PRESET", i18n.mark("立ち絵")), ("ENEMY_PRESET", i18n.mark("敵・モンスター")),
                 ("BACKGROUND_PRESET", i18n.mark("背景")))
    kind_same = t(KIND_SAME_LABEL)
    entries["KIND_PRESETS"] = tk.BooleanVar(value=bool(values.get("KIND_PRESETS")))
    for key, _label in kind_rows:
        entries[key] = tk.StringVar(value=str(values.get(key) or ""))
    kind_outer = ttk.Frame(tab)
    kind_outer.pack(fill="x", pady=(0, 10))
    kind_head = ttk.Button(kind_outer)
    kind_head.pack(anchor="w")
    kind_body = ttk.LabelFrame(kind_outer, padding=8)
    kind_open = {"value": False}
    # 画面の説明は常体、確かめのダイアログは丁寧語（道具画面の通知の決まり）。
    ttk.Label(kind_body, wraplength=740, justify="left",
              text=t("立ち絵・敵・背景を、それぞれ別のカスタムプリセットで描き分ける。")).pack(anchor="w")
    ttk.Label(kind_body, wraplength=740, justify="left", text="\n".join([
        t("注意"),
        t("・モデルをもう1つ読み込むので VRAM を多く使う。足りないと生成がとても遅くなるか、ゲームが落ちる。"),
        t("・プリセットのチェックポイントと TAESD は同じ系統（SD1.5 同士・SDXL 同士）にする。違うと絵が崩れる。"),
    ])).pack(anchor="w", pady=(6, 0))
    kind_confirm = "\n".join([
        t("モデルをもう1つ読み込むので VRAM を多く使います。"),
        t("足りないと、絵の生成がとても遅くなるか、ゲームが落ちます。"),
        "",
        t("使いますか？"),
    ])
    kind_check = ttk.Checkbutton(kind_body, text=t("種類ごとのプリセットを使う"),
                                 variable=entries["KIND_PRESETS"])
    kind_check.pack(anchor="w", pady=(8, 4))
    kind_grid = ttk.Frame(kind_body)
    kind_grid.pack(anchor="w", fill="x")
    kind_note = ttk.Label(kind_body, text="", justify="left")
    kind_note.pack(anchor="w", pady=(6, 0))
    kind_boxes = {}

    def kind_title():
        state = t("使用中") if entries["KIND_PRESETS"].get() else t("未使用")
        kind_head.configure(text=t("{arrow} 種類ごとのプリセット（上級者向け・{state}）",
                                   arrow="▼" if kind_open["value"] else "▶", state=state))

    def toggle_kind():
        kind_open["value"] = not kind_open["value"]
        if kind_open["value"]:
            kind_body.pack(fill="x", pady=(6, 0))
        else:
            kind_body.pack_forget()
        kind_title()

    kind_head.configure(command=toggle_kind)

    def kind_lists(names=None):
        """プルダウンの中身を組み直す。割り当てた名前が一覧に無ければ知らせる。"""
        if names is None:
            names = [row["name"] for row in presets.load_custom(state_dir)]
        missing = []
        for key, (box, shown) in kind_boxes.items():
            now = entries[key].get()
            choices = [kind_same] + list(names)
            if now and now not in names:
                choices.append(now)
                missing.append(now)
            box.configure(values=choices)
            shown.set(now or kind_same)
        kind_note.configure(text="".join(
            t("※ 割り当てたプリセット「{name}」が見つかりません。プリセットを使わずに描きます。", name=name) + "\n"
            for name in sorted(set(missing))).rstrip())

    def kind_states(*_args):
        state = "readonly" if entries["KIND_PRESETS"].get() else "disabled"
        for box, _shown in kind_boxes.values():
            box.configure(state=state)
        kind_title()

    def confirm_kind():
        """使うに切り替えるときは、注意を見せて確かめる。"""
        if entries["KIND_PRESETS"].get() and not messagebox.askokcancel(
                t("種類ごとのプリセットを使いますか？"), kind_confirm):
            entries["KIND_PRESETS"].set(False)
        kind_states()

    kind_check.configure(command=confirm_kind)
    for row_index, (key, label) in enumerate(kind_rows):
        ttk.Label(kind_grid, text=t(label)).grid(row=row_index, column=0, sticky="w",
                                                 padx=(0, 10), pady=2)
        shown = tk.StringVar()
        box = ttk.Combobox(kind_grid, textvariable=shown, state="readonly", width=34)
        box.grid(row=row_index, column=1, sticky="w", pady=2)
        kind_boxes[key] = (box, shown)

        def picked(*_args, _key=key, _shown=shown):
            want = "" if _shown.get() == kind_same else _shown.get()
            if entries[_key].get() != want:
                entries[_key].set(want)

        def followed(*_args, _key=key, _shown=shown):
            want = entries[_key].get() or kind_same
            if _shown.get() != want:
                _shown.set(want)

        shown.trace_add("write", picked)
        entries[key].trace_add("write", followed)
    entries["KIND_PRESETS"].trace_add("write", kind_states)
    preset_listeners.append(kind_lists)
    kind_lists()
    kind_states()
    if entries["KIND_PRESETS"].get():
        toggle_kind()                    # 使っている間は畳まずに見せる

    box = group(tab, i18n.mark("元 MOD（DLL 版）の設定を取り込む"))
    ttk.Label(box, style="Faint.TLabel", wraplength=740, justify="left",
              text=t("DLL 版の sd_upscale.ini から、解像度・サンプラー・規則をこの画面へ読み込む。\n"
                     "読み込んだ後に下の「保存」を押すと反映される。")
              ).pack(anchor="w")
    import_note = ttk.Label(box, text="", justify="left")
    import_note.pack(anchor="w", pady=(6, 0))

    def import_ini():
        path = filedialog.askopenfilename(
            title=t("sd_upscale.ini を選ぶ"),
            filetypes=[("ini", "*.ini"), (t("すべて"), "*.*")])
        if not path:
            return
        settings, rules_in, notes = iniimport.read(path, say=t)
        # 開き直した窓にも、まだ保存していない欄の値を持ち越す（取り込んだ値が上に乗る）。
        carried = dict(current(), **settings)
        window.destroy()
        _reopen(rules_in, carried, iniimport.summarize(settings, rules_in, notes, say=t))

    ttk.Button(box, text=t("sd_upscale.ini を読み込む"), command=import_ini).pack(
        anchor="w", pady=(8, 0))
    widgets["import_note"] = import_note
    for heading, keys in MODEL_GROUPS:
        box = group(tab, heading)
        row = 0
        for key in keys:
            row = setting_row(box, key, row)

    # ------------------------------------------------------------- 解像度
    tab = page(i18n.mark("解像度"))
    for heading, keys in SIZE_GROUPS:
        box = group(tab, heading)
        row = 0
        for key in keys:
            row = setting_row(box, key, row)
    box = group(tab, i18n.mark("特定プロンプトのスキップ (一致した生成は拡大しない)"))
    fixed.append(_FixedRows(box, SKIP_LABELS, "skip_upscale", None,
                            rules_now.get("skip_upscale") or []))
    box = group(tab, i18n.mark("実際の出力"))
    widgets["preview"] = ttk.Label(box, text="", justify="left")
    widgets["preview"].pack(anchor="w")

    # ----------------------------------------------------------- LoRA 付替
    tab = page(i18n.mark("LoRA 付替"))
    tables["lora_map"] = _ListTable(
        tab, (("from", i18n.mark("ゲーム内の名前"), 28), ("to", i18n.mark("実ファイル名[:強度] / off"), 30),
              ("model", i18n.mark("モデル (空 = 全部)"), 16)),
        rules_now.get("lora_map") or [])

    # ----------------------------------------------------- プロンプト追加
    tab = page(i18n.mark("プロンプト追加"))
    box = group(tab, i18n.mark("プロンプトへ追加"))
    fixed.append(_FixedRows(box, RULE_LABELS, "add", "prompt",
                            rules_now.get("add") or []))
    box = group(tab, i18n.mark("ネガティブプロンプトへ追加"))
    fixed.append(_FixedRows(box, RULE_LABELS, "add", "negative",
                            rules_now.get("add") or []))

    # ------------------------------------------------------- 条件付き追加
    tab = page(i18n.mark("条件付き追加"))
    tables["add_if"] = _ListTable(
        tab, (("name", i18n.mark("ルール名 (任意)"), 14), ("kind", i18n.mark("種類"), 11),
              ("target", i18n.mark("対象"), 9), ("when", i18n.mark("条件 (語1/語2/!語3)"), 24),
              ("text", i18n.mark("追加内容"), 28)),
        [row for row in (rules_now.get("add") or [])
         if str(row.get("when") or "").strip() and not by_model(row)])

    # ----------------------------------------------------------- タグ除去
    tab = page(i18n.mark("タグ除去"))
    box = group(tab, i18n.mark("プロンプトから除去"))
    fixed.append(_FixedRows(box, RULE_LABELS, "remove", "prompt",
                            rules_now.get("remove") or []))
    box = group(tab, i18n.mark("ネガティブプロンプトから除去"))
    fixed.append(_FixedRows(box, RULE_LABELS, "remove", "negative",
                            rules_now.get("remove") or []))

    # ------------------------------------------------------- 完全置き換え
    tab = page(i18n.mark("完全置き換え"))
    box = group(tab, i18n.mark("プロンプトの置き換え"))
    fixed.append(_FixedRows(box, RULE_LABELS, "replace", "prompt",
                            rules_now.get("replace") or []))
    box = group(tab, i18n.mark("ネガティブプロンプトの置き換え"))
    fixed.append(_FixedRows(box, RULE_LABELS, "replace", "negative",
                            rules_now.get("replace") or []))

    # ----------------------------------------------------------- モデル別
    tab = page(i18n.mark("モデル別"))
    box = group(tab, i18n.mark("プロンプトの雛形（モデルの学習の書き方に合わせる）"))
    profile_note = ttk.Label(box, text="", justify="left")

    def use_profile(key):
        model = profiles.model_condition(entries["CHECKPOINT_PATH"].get())
        now = split_model_rows(tables["by_model"].get())
        now["words"] = tables["words"].get()
        now["tags"] = tables["tags"].get()
        got = profiles.put(now, key, model)
        tables["by_model"].replace_rows(model_rows(got))
        tables["words"].replace_rows(got["words"])
        tables["tags"].replace_rows(got["tags"])
        profile_note.configure(text=t(
            "{name} の行を「モデル = {model}」で追加しました。内容を確認して「保存」を押してください。",
            name=t(profiles.by_key(key)["label"]), model=model))

    row = ttk.Frame(box)
    row.pack(anchor="w", pady=(4, 0))
    for profile in profiles.PROFILES:
        ttk.Button(row, text=t(profile["label"]),
                   command=lambda k=profile["key"]: use_profile(k)).pack(side="left",
                                                                         padx=(0, 8))
    for profile in profiles.PROFILES:
        ttk.Label(box, style="Faint.TLabel", wraplength=740, justify="left",
                  text="{}: {}".format(t(profile["label"]), t(profile["about"]))).pack(
            anchor="w", pady=(4, 0))
    profile_note.pack(anchor="w", pady=(6, 0))
    box = group(tab, i18n.mark("モデル別の規則"))
    tables["by_model"] = _ListTable(
        box, (("section", i18n.mark("節"), 11), ("model", i18n.mark("モデル"), 16), ("kind", i18n.mark("種類"), 10),
              ("target", i18n.mark("対象"), 8), ("when", i18n.mark("条件"), 14), ("text", i18n.mark("内容"), 30)),
        model_rows(rules_now))
    box = group(tab, i18n.mark("語の置き換え（ゲームの本文の語句。置換先が空なら消す。モデル空 = 全部）"))
    tables["words"] = _ListTable(
        box, (("from", i18n.mark("語句"), 22), ("to", i18n.mark("置換先"), 22), ("model", i18n.mark("モデル"), 16),
              ("kind", i18n.mark("種類"), 10), ("target", i18n.mark("対象"), 8)),
        rules_now.get("words") or [])
    box = group(tab, i18n.mark("Danbooru のタグとの照合（alias = 別名を正しいタグへ直す）"))
    tables["tags"] = _ListTable(
        box, (("mode", i18n.mark("方法"), 8), ("model", i18n.mark("モデル"), 16), ("kind", i18n.mark("種類"), 10),
              ("target", i18n.mark("対象"), 8)),
        rules_now.get("tags") or [])
    tag_note = ttk.Label(box, text="", justify="left")
    tag_note.pack(anchor="w", pady=(6, 0))

    def refresh_tags():
        book = tagbook.load(state_dir)
        tag_note.configure(text=(
            t("タグ一覧: {path}（一般とメタのタグ {tags} 件・別名 {aliases} 件）",
              path=tagbook.path_of(state_dir), tags=len(book.tags), aliases=len(book.alias))
            if book is not None else
            t("タグ一覧がまだ無い（{path}）。照合の行は一覧が無いあいだ何もしない",
              path=tagbook.path_of(state_dir))))

    def fetch_tags():
        tag_note.configure(text=t("ダウンロードしています…"))

        def work():
            done, message = assets.download(tagbook.URL, tagbook.path_of(state_dir), say=t)
            window.after(0, lambda: (refresh_tags(), messagebox.showinfo(
                t("タグ一覧"), message) if not done else None))
        threading.Thread(target=work, daemon=True).start()

    ttk.Button(box, text=t("Danbooru のタグ一覧を取る（{license}）", license=t(tagbook.LICENSE)),
               command=fetch_tags).pack(anchor="w", pady=(6, 0))
    refresh_tags()

    # --------------------------------------------------------- サンプラー
    tab = page(i18n.mark("サンプラー"))
    for heading, keys in SAMPLER_GROUPS:
        box = group(tab, heading)
        row = 0
        for key in keys:
            row = setting_row(box, key, row)

    # ---------------------------------------------------------- 高度設定
    # 描き方ごとに同じ形の枠を2つ並べる。枠の見出しが「使う」のチェックで、切のあいだは中を畳む。
    tab = page(i18n.mark("高度設定"))
    #: プリセットのプルダウン（設定の名前, 表示の変数, 部品, 空の設定の見せ方）。
    advanced_boxes = []

    def var_for(key):
        """設定の値を持つ変数を作って `entries` に置く（真偽はチェック、ほかは文字）。"""
        if decls[key]["type"] == "bool":
            entries[key] = tk.BooleanVar(value=bool(values.get(key)))
        else:
            entries[key] = tk.StringVar(value=str(values.get(key)))
        return entries[key]

    def preset_box(parent, key, row, column, empty=SAME_LABEL):
        """カスタムプリセットを選ぶプルダウン。空の設定は `empty`（原文。画面には訳）で見せる。"""
        empty = t(empty)
        shown = tk.StringVar()
        box = ttk.Combobox(parent, textvariable=shown, state="readonly", width=24)
        box.grid(row=row, column=column, sticky="w", padx=(0, 8), pady=2)
        advanced_boxes.append((key, shown, box, empty))

        def picked(*_args):
            want = "" if shown.get() == empty else shown.get()
            if entries[key].get() != want:
                entries[key].set(want)

        def followed(*_args):
            want = entries[key].get() or empty
            if shown.get() != want:
                shown.set(want)

        shown.trace_add("write", picked)
        entries[key].trace_add("write", followed)

    def advanced_lists(names=None):
        """プルダウンの中身を組み直す。選んだ名前が一覧に無ければ知らせる。"""
        if names is None:
            names = [row["name"] for row in presets.load_custom(state_dir)]
        missing = []
        for key, shown, box, empty in advanced_boxes:
            now = entries[key].get()
            choices = [empty] + list(names)
            if now and now not in names:
                choices.append(now)
                missing.append(now)
            box.configure(values=choices)
            shown.set(now or empty)
        advanced_note.configure(text="".join(
            t("※ 選んだプリセット「{name}」が見つかりません。ゲーム既定のモデルで描きます。", name=name) + "\n"
            for name in sorted(set(missing))).rstrip())

    def method_frame(switch, title, lines, headings, confirm=None):
        """描き方の枠。見出しのチェックが入のあいだだけ、説明と種類ごとの表を見せる。表の枠を返す。"""
        title = t(title)
        check = ttk.Checkbutton(tab, text=title, variable=var_for(switch))
        frame = ttk.LabelFrame(tab, labelwidget=check, padding=8)
        frame.pack(fill="x", pady=(0, 12))
        body = ttk.Frame(frame)
        ttk.Label(body, wraplength=740, justify="left", text="\n".join(t(line) for line in lines)).pack(anchor="w")
        grid = ttk.Frame(body)
        grid.pack(anchor="w", pady=(8, 0))
        for column, text in enumerate(headings):
            ttk.Label(grid, text=t(text), style="Faint.TLabel").grid(row=0, column=column, sticky="w",
                                                                     padx=(0, 8))
        closed = ttk.Label(frame, text=t("（切。ゲームのまま描く）"), style="Faint.TLabel")

        def shown(*_args):
            if entries[switch].get():
                closed.pack_forget()
                body.pack(fill="x")
            else:
                body.pack_forget()
                closed.pack(anchor="w")

        def toggled():
            # 画面の説明は常体、確かめのダイアログは丁寧語（道具画面の通知の決まり）。
            if confirm and entries[switch].get() and not messagebox.askokcancel(title, t(confirm)):
                entries[switch].set(False)

        check.configure(command=toggled)
        entries[switch].trace_add("write", shown)
        shown()
        return grid

    grid = method_frame(
        img2img.IMG2IMG_SWITCH, i18n.mark("img2img を使う（今の絵を下絵にして描き直す）"),
        [i18n.mark("入にすると、再生成のボタンに (img2img) が出る。"),
         i18n.mark("強さは、小さいほど今の絵が残る（既定 0.5）。")],
        (i18n.mark("種類"), i18n.mark("プリセット"), i18n.mark("強さ")))
    for index, (kind, label) in enumerate(ADVANCED_KINDS, 1):
        preset, strength = img2img.redraw_names(kind)
        ttk.Label(grid, text=t(label)).grid(row=index, column=0, sticky="w", padx=(0, 10), pady=2)
        var_for(preset)
        preset_box(grid, preset, index, 1)
        ttk.Entry(grid, textvariable=var_for(strength), width=8).grid(row=index, column=2, sticky="w")

    grid = method_frame(
        img2img.CHAIN_SWITCH, i18n.mark("txt2img→img2img を使う（2つのモデルで続けて描く。上級者向け）"),
        [i18n.mark("入にすると、再生成のボタンに (txt2img→img2img) が出る。"),
         i18n.mark("1つ目のプリセットで描いた絵を、2つ目のプリセットで描き直す。"),
         i18n.mark("「通常の生成でも使う」は、新しい NPC・場所・敵にも使う。"),
         i18n.mark("モデルを2つ読み込むので VRAM を多く使い、時間もおよそ2倍になる。")],
        (i18n.mark("種類"), i18n.mark("1つ目（txt2img）"), i18n.mark("2つ目（img2img）"), i18n.mark("強さ"),
         i18n.mark("通常の生成でも使う")),
        confirm=CHAIN_CONFIRM)
    for index, (kind, label) in enumerate(ADVANCED_KINDS, 1):
        first, second, strength = img2img.chain_names(kind)
        ttk.Label(grid, text=t(label)).grid(row=index, column=0, sticky="w", padx=(0, 10), pady=2)
        var_for(first)
        preset_box(grid, first, index, 1)
        var_for(second)
        preset_box(grid, second, index, 2)
        ttk.Entry(grid, textvariable=var_for(strength), width=8).grid(row=index, column=3, sticky="w",
                                                                      padx=(0, 8))
        ttk.Checkbutton(grid, variable=var_for(img2img.chain_auto_name(kind))).grid(
            row=index, column=4, sticky="w")
    grid = method_frame(
        faces.SWITCH, i18n.mark("立ち絵の顔だけ描き直す"),
        [i18n.mark("入にすると、描き終えた立ち絵の顔を探し、顔の周りを切り出して大きく描き直し、元の絵へ貼り戻す。"),
         i18n.mark("左右の目の色や形がずれた顔が直る。顔の外は変わらない。"),
         i18n.mark("立ち絵だけに効く。1枚あたり、顔の周りを1回描くぶん時間が延びる（SDXL で約7秒）。"),
         i18n.mark("強さは、小さいほど元の顔が残る（既定 0.4）。"),
         i18n.mark("下の欄を入にすると、一括生成の最後に、既に在る立ち絵（主人公を除く）にもかける。済んだ人物には二度かけない。")],
        (i18n.mark("プリセット"), i18n.mark("強さ")))
    var_for(faces.PRESET)
    preset_box(grid, faces.PRESET, 1, 0, FACE_SAME_LABEL)
    ttk.Entry(grid, textvariable=var_for(faces.STRENGTH), width=8).grid(row=1, column=1, sticky="w")
    ttk.Checkbutton(grid, text=t("既存の立ち絵にもかける（一括生成の最後に）"), variable=var_for(faces.EXISTING)).grid(
        row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
    # 表情差分は入切の設定を持たない（描くかは、表情を見せる MOD が入っているかで決まる）
    expression_frame = ttk.LabelFrame(tab, text=t("立ち絵の表情差分（会話の表情を見せる MOD があるときに描く）"),
                                      padding=8)
    expression_frame.pack(fill="x", pady=(0, 12))
    ttk.Label(expression_frame, wraplength=900, justify="left", text="\n".join([
        t("会話の表情を見せる MOD（347 など）が入っているときだけ、立ち絵の顔の周りを描き直して表情差分を作る。ここでは入切しない。")])).pack(
        anchor="w")
    bold = tkfont.nametofont("TkDefaultFont").copy()
    bold.configure(weight="bold")
    # 顔を描くモデルの決まり方（上から順に、最初に当てはまるもの）と、いま当てはまる行（`outlook.expression_models`）
    model_head = ttk.Frame(expression_frame)
    model_head.pack(anchor="w", fill="x", pady=(10, 2))
    ttk.Label(model_head, text=t("顔を描くモデル（上から順に、最初に当てはまるもの）"), font=bold).pack(side="left")
    ttk.Label(model_head, text=t("青太字は使用中"), font=bold, style="InUse.TLabel").pack(side="left", padx=(16, 0))
    model_grid = ttk.Frame(expression_frame)
    model_grid.pack(anchor="w", padx=(14, 0))
    expression_cells = []
    for index, (_key, label) in enumerate(outlook.EXPRESSION_STEPS):
        cells = (ttk.Label(model_grid, text="{}.".format(index + 1)), ttk.Label(model_grid, text=t(label)),
                 ttk.Label(model_grid, text=""))
        for column, cell in enumerate(cells):
            cell.grid(row=index, column=column, sticky="w", padx=(0, 12), pady=1)
        expression_cells.append(cells)
    ttk.Label(expression_frame, style="Faint.TLabel", wraplength=900, justify="left",
              text=t("再生成のボタンの img2img・txt2img→img2img で描いた立ち絵は、1 が無ければそのボタンの描き方のモデルで描く。")).pack(
        anchor="w", padx=(14, 0), pady=(2, 0))
    # 描き直しの強さ（モデルごとに変える行 → 系統の欄の順。variants.strength_for）
    ttk.Label(expression_frame, text=t("描き直しの強さ（小さいほど元の顔が残り、大きいほど表情がはっきりする）"),
              font=bold).pack(anchor="w", pady=(10, 2))
    strength_grid = ttk.Frame(expression_frame)
    strength_grid.pack(anchor="w", padx=(14, 0))
    strength_labels = {}                         # 欄の名前 → 名前の部品（いま効いている行を太字にする）
    # 注記の変数は note にしない（build_window の引数 note は取り込んだ内容の文で、後で「取り込みました」に出す）
    for index, (key, label, width, hint) in enumerate((
            (variants.STRENGTH_SD15, variants.LABEL_SD15, 8, t("既定 {value}", value=variants.DEFAULT_SD15)),
            (variants.STRENGTH, variants.LABEL_OTHER, 8, t("既定 {value}", value=variants.DEFAULT_STRENGTH)),
            (variants.BY_MODEL, variants.LABEL_BY_NAME, 40,
             t("チェックポイントのファイル名の一部=強さ（; で区切る。例: anime=0.3; real=0.45）。上の2つより優先")))):
        strength_labels[label] = ttk.Label(strength_grid, text=t(label))
        strength_labels[label].grid(row=index, column=0, sticky="w", padx=(0, 10), pady=2)
        cell = ttk.Frame(strength_grid)          # 注記は欄のすぐ右（長い欄に列の幅を引っ張られない）
        cell.grid(row=index, column=1, sticky="w")
        ttk.Entry(cell, textvariable=var_for(key), width=width).pack(side="left")
        if key == variants.BY_MODEL:
            # 長い注記は欄の下へ（右に並べると既定の窓の幅で切れる）
            ttk.Label(strength_grid, text=hint, style="Faint.TLabel").grid(row=index + 1, column=1, sticky="w")
        else:
            ttk.Label(cell, text=hint, style="Faint.TLabel").pack(side="left", padx=(10, 0))
    ttk.Label(expression_frame, text=t("基本表情のタグ（画像生成の英語のタグ。空にした表情は描かず、会話でも選ばせない）"),
              font=bold).pack(anchor="w", pady=(10, 2))
    tag_grid = ttk.Frame(expression_frame)
    tag_grid.pack(anchor="w", padx=(14, 0))
    for index, ((_expression, key), label) in enumerate(zip(variants.TAGS, (
            i18n.mark("笑う"), i18n.mark("怒る"), i18n.mark("悲しむ"), i18n.mark("驚く")))):
        ttk.Label(tag_grid, text=t(label)).grid(row=index, column=0, sticky="w", padx=(0, 10), pady=2)
        ttk.Entry(tag_grid, textvariable=var_for(key), width=40).grid(row=index, column=1, sticky="w")
    ttk.Label(expression_frame, text=t("追加の表情"), font=bold).pack(anchor="w", pady=(10, 2))
    ttk.Label(expression_frame, wraplength=900, justify="left", text="\n".join([
        t("名前は英小文字で始まる英小文字・数字・_（会話の LLM が返す値になる）。"),
        t("意味は会話の LLM に渡す説明（例: 照れる・恥ずかしがる）。タグを空にした行は描かず、会話でも選ばせない。")])).pack(
        anchor="w", padx=(14, 0))
    added_table = _ExpressionTable(expression_frame, variants.load_added(variants.added_path(state_dir)))
    expression_cost = ttk.Label(expression_frame, text="", style="Faint.TLabel", wraplength=900, justify="left")
    expression_cost.pack(anchor="w", padx=(14, 0), pady=(6, 0))

    def expression_cost_refresh(*_args):
        """表情の数と1人あたりの時間の目安を書き直す。"""
        # 欄の変数は `entries` から読む（`var_for` は呼ぶたびに変数を作り直す）
        count = sum(1 for _expression, key in variants.TAGS if str(entries[key].get() or "").strip())
        count += sum(1 for row in added_table.get() if row["tags"])
        expression_cost.configure(text="\n".join([
            t("表情 {count} 個 → 新しい立ち絵1人あたり約 {seconds} 秒（SDXL で1表情約 {each} 秒）",
              count=count, seconds=count * variants.SECONDS_PER_EXPRESSION, each=variants.SECONDS_PER_EXPRESSION),
            t("タグを変えた表情は、立ち絵の在る人物には次の一括生成で描き直す。名前と意味の変更では描き直さない。")]))

    added_table.listeners.append(expression_cost_refresh)
    for _expression, key in variants.TAGS:
        entries[key].trace_add("write", expression_cost_refresh)
    expression_cost_refresh()

    def expression_refresh(raw, custom, model):
        """顔を描くモデルの決まり方の各行を書き直し、いま当てはまるモデルの行と強さの欄を太字にする（`band_refresh` の後に呼ぶ）。"""
        merged = dict(values)
        merged.update(raw)
        rows = outlook.expression_models(merged, custom, outlook.game_of(model, band_log["value"]), game_dir,
                                         say=t)
        conf = variants.derive(merged)
        in_use = None                            # 強さを決めた欄の名前
        for cells, row in zip(expression_cells, rows):
            used = row["model"] is not None and row["used"]
            for cell in cells[:2]:
                cell.configure(font=bold if used else "", style="InUse.TLabel" if used else "TLabel")
            if row["model"] is None:
                cells[2].configure(text=t("（使っていない）"), style="Faint.TLabel", font="")
                continue
            family = {"sd15": "SD1.5", "sdxl": "SDXL"}.get(row["family"]) or t("系統を読めない")
            cells[2].configure(text=t("{model}（{family}）", model=row["model"], family=family),
                               style="InUse.TLabel" if used else "Faint.TLabel", font=bold if used else "")
            if used:
                _strength, how = variants.strength_for(conf, (row["family"], row["path"]))
                in_use = variants.LABEL_BY_NAME if how.startswith(variants.LABEL_BY_NAME) else how
        for label, widget in strength_labels.items():
            widget.configure(font=bold if label == in_use else "",
                             style="InUse.TLabel" if label == in_use else "TLabel")

    human_check = ttk.Checkbutton(tab, text=t("人間の敵（闘技場の相手など）を立ち絵の描き方で描く"),
                                  variable=var_for("HUMAN_ENEMY_AS_PORTRAIT"))
    human_frame = ttk.LabelFrame(tab, labelwidget=human_check, padding=8)
    human_frame.pack(fill="x", pady=(0, 12))
    ttk.Label(human_frame, wraplength=740, justify="left", text="\n".join([
        t("入にすると、種族が人間の敵だけ、立ち絵の行（種類ごとのプリセット・img2img・txt2img→img2img）で描く。"),
        t("正方形でなく同じ高さの縦長で描き、左右を埋めて正方形に戻すので、頭や足が切れにくい。"),
        t("異形向けのモデルで敵を描いていると、人間の相手まで骸骨や仮面の顔になるのを避けられる。"),
        t("規則と寸法の目標は敵のまま。")])).pack(anchor="w")
    advanced_note = ttk.Label(tab, text="", justify="left")
    advanced_note.pack(anchor="w")
    preset_listeners.append(advanced_lists)
    advanced_lists()

    # --------------------------------------------------------------- 下の帯
    def current():
        return dict((key, var.get()) for key, var in entries.items())

    def refresh(*_args):
        raw = current()
        backend = game_config()
        widgets["status"].configure(text="\n".join([
            t("バックエンド: {name}（画質 {quality}）",
              name=backend.get("name") or t("不明"),
              quality=backend.get("character_generation_quality") or t("不明")),
            describe_family(raw, game_dir),
            t(r"書き換えた値は out\stable_diffusion.log に出る"),
        ]))
        widgets["preview"].configure(text="\n".join(preview_lines(raw)))
        custom, model = presets.load_custom(state_dir), game_model()
        band_refresh(raw, custom, model)
        expression_refresh(raw, custom, model)

    for var in entries.values():
        var.trace_add("write", refresh)
    preset_listeners.append(lambda _names: refresh())   # プリセットを保存・削除したとき
    refresh()
    refresh_assets()
    if note:
        widgets["import_note"].configure(
            text=t("取り込みました:") + chr(10) + note)

    def gather_rules():
        """画面の中身を規則の形へ戻す。固定行と一覧を節ごとに束ねる。"""
        got = rulebook.empty()
        for rows in fixed:
            got[rows.section].extend(rows.get())
        got["lora_map"] = tables["lora_map"].get()
        got["add"].extend(tables["add_if"].get())
        for section, rows in split_model_rows(tables["by_model"].get()).items():
            got[section].extend(rows)
        got["words"] = tables["words"].get()
        got["tags"] = tables["tags"].get()
        for section, rows in unshown.items():
            got[section].extend(dict(row) for row in rows)
        return got

    unshown = unshown_rows(rules_now, [(rows.section, kind, rows.target)
                                       for rows in fixed for kind in rows.vars])

    # 規則は設定とは別の保存物。開いた時点の中身を覚えて、未保存の変更があるかを見る。
    # 取り込んだ直後（`rules_in` / `settings_in` が在る）は、保存するまで未保存の変更として扱う。
    pending = {"rules": gather_rules(), "imported": rules_in is not None or bool(settings_in),
               "added": added_table.get()}

    def save_rules(_values):
        errors = variants.check_added(added_table.get(), say=t)
        if errors:
            messagebox.showerror(t("追加の表情を直してください"), "\n".join(errors), parent=window)
            return False
        if not rulebook.save(state_dir, gather_rules()):
            messagebox.showerror(t("規則を保存できませんでした"),
                                 t("{path} に書けませんでした。", path=rulebook.rules_path(state_dir)), parent=window)
            return False
        if added_table.get() != pending["added"] \
                and not variants.save_added(variants.added_path(state_dir), added_table.get()):
            messagebox.showerror(t("追加の表情を保存できませんでした"),
                                 t("{path} に書けませんでした。", path=variants.added_path(state_dir)), parent=window)
            return False
        return True

    def saved(_values):
        pending["rules"] = gather_rules()
        pending["imported"] = False
        pending["added"] = added_table.get()
        messagebox.showinfo(
            t("保存しました"),
            t("次に生成される絵から効きます。\n"
              "モデルの差し替え（チェックポイント・TAESD・VAE・LoRA の置き場）だけは、"
              "ゲームを起動し直すと効きます。"), parent=window)

    def set_values(values):
        for key, var in entries.items():
            if key in values:
                var.set(values[key])
        refresh()

    bar = ttk.Frame(window)
    bar.pack(fill="x", padx=12, pady=10)
    # 欄は組み終えているので入れ直さない（`fill=False`）。並びと色はほかの設定画面と同じ。
    modtool.SettingsFooter(
        window, bar, MOD_DIR, root_dir, decls, values, current, set_values, fill=False,
        note=t("次に生成される絵から効く。モデルの差し替えだけはゲームを起動し直すと効く"),
        reset_label=t("設定を既定に戻す"), before_save=save_rules, after_save=saved,
        extra_dirty=lambda: (pending["imported"] or gather_rules() != pending["rules"]
                             or added_table.get() != pending["added"]))
    return window


def main(argv):
    modtool.use_game_language(MOD_DIR)      # 画面の言語はここで決める（組むだけの build_window では決めない）
    if "--dump" in argv:
        root_dir, state_dir, game_dir = modtool.locate(MOD_DIR)
        values = assets.relocate_values(modtool.load_settings(root_dir, MOD_DIR), state_dir)
        print(describe_family(values, game_dir))
        for line in preview_lines(values):
            print(line)
        rules_now = rulebook.load(state_dir)
        print(t("規則: ") + (", ".join("{} {}".format(name, len(rows))
                                       for name, rows in sorted(rules_now.items()) if rows)
                             or t("（無し）")))
        return 0
    build_window().mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
