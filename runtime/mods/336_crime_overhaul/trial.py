# -*- coding: utf-8 -*-
"""裁判への介入（弁護人・司法取引・判事の買収・情状）の決まり。ゲームに触らない部品。

裁判の流れは GAME.md §2.20「逮捕・裁判・服役」。
判決の画面のボタンは、懲役なら `ImprisonmentStartManager(app, 年数, 罪状, 出来事)`、
死刑なら `ExecutionPhaseManager(app)`。介入の効き目はこのボタンを直して確かにする
（判事の頼みにも書き足すが、LLM が守るとは限らない）。
"""
import math
import re

from instantale_modloader import frames, i18n, llm

from . import rules

t = i18n.translator(__file__)

#: 裁判の画面・判決の画面の目印（ボタンが呼ぶクラス）。
TRIAL_SPEC = "TrialPhaseManager"
PRISON_SPEC = "ImprisonmentStartManager"
DEATH_SPEC = "ExecutionPhaseManager"
#: 懲役の判決のボタンの文言（ゲームのまま。置くときにゲームの訳の表で引く。`court`）。
PRISON_TEXTS = ("はい", "嫌だ...")

LAWYER_LABEL = i18n.mark("弁護人を雇う（{cost}G）")
PLEA_LABEL = i18n.mark("司法取引（裏の事務所を売る）")
BRIBE_LABEL = i18n.mark("袖の下を渡す（{cost}G・成功率 {chance}%）")
#: 画面に残った自前ボタンの残骸を見分ける頭（前方一致。前の版がセーブに焼いたのは原文だけ）。
LABEL_HEADS = ("弁護人を雇う", "司法取引（", "袖の下を渡す")

LAWYER_TEXT = i18n.mark("{cost}ゴールドで弁護人を雇った。弁護人が被告の側に立ち、情状を訴えはじめた。")
PLEA_TEXT = i18n.mark("検察に裏の事務所の内情を売った。\n見返りに刑は軽くなるが、裏の世界にはしばらく顔を出せない。")
BRIBE_OK_TEXT = i18n.mark("判事の袖に{cost}ゴールドを滑り込ませた。\n判事は素知らぬ顔で受け取った。")
BRIBE_CAUGHT_TEXT = i18n.mark("{cost}ゴールドの袖の下は突き返された。\n「贈賄の罪も裁きに加える」")
VERDICT_TEXT = i18n.mark("（{reasons}、判決は{before}から{after}に改められた）")
CAUGHT_TEXT = i18n.mark("（贈賄の罪が加わり、刑は{before}から{after}に延びた）")
BOTH_TEXT = i18n.mark("（{reasons}、判決は{before}から{middle}に改められた。\nだが贈賄の罪が加わり、刑は{after}に延びた）")
#: 理由を並べる区切り（画面の文だけ）。
REASON_SEP = i18n.mark("、")

#: 理由。`adjust` が並びに入れ、`verdict_line` が画面に出すときに訳す（並びの値は原文）。
REASON_LAWYER = i18n.mark("弁護人の異議が通り")
REASON_PLEA = i18n.mark("司法取引が酌まれ")
REASON_BRIBE = i18n.mark("判事が手心を加え")
REASON_CAUGHT = i18n.mark("贈賄の罪が加わり")
#: 刑の言い方（画面の文。ログは `sentence_text` の原文）。
DEATH_SENTENCE = i18n.mark("死刑")
PRISON_SENTENCE = i18n.mark("懲役{years}年")

#: 判事の頼み（`sentence_generator`）と検察の頼み（`get_sentence_sought`）の目印。
JUDGE_MARK = "の釈明は'"
PROSECUTOR_MARK = "検察官の求刑内容を設定してください"
#: 判事・検察の頼みの「人生ログの全体象」に、文ではなく人物の実体の表記が入るゲームの不具合（GAME.md §2.20）。
LIFE_LOG_RE = re.compile(r"(人生ログの全体象: )<[^<>\n]*Character object at 0x[0-9A-Fa-f]+>")

NOTE_LAWYER = ("【弁護人】被告には弁護人が付き、情状を訴えている。"
               "死刑は選ばず、懲役で裁くこと。検察の求刑より軽くすること。")
NOTE_PLEA = ("【司法取引】被告は裏社会の内情を検察に提供した。"
             "協力を酌んで死刑は選ばず、求刑の半分程度の懲役にすること。")
NOTE_BRIBE = ("【判事の事情】判事は被告から賄賂を受け取っている。"
              "表向きは厳しく装いながら、死刑は選ばず、ごく軽い懲役にすること。")
#: 贈賄の刑の加算は判決のボタンの直しで行う（`adjust` の `penalty_years`）。判事にも重くさせると二重になり、
#: 求刑25年が判事の50年＋5年＝55年になった（実機）。判事には事実だけ伝え、求刑を大きく超えないよう頼む。
NOTE_CAUGHT = ("【贈賄】被告は役人に賄賂を渡そうとして露見した。判決で台詞に触れてよいが、"
               "贈賄の分の刑は別に加えるので、求刑を大きく超えて重くしないこと。")


#: 無罪。ゲームの判決の型は懲役と死刑だけ（GAME.md §2.20）なので、判事が懲役0年を返したら無罪として扱う。
#: 道を開くのは、入力欄で書いた釈明があり、死刑の求刑でも贈賄の露見でもない回だけ（甘くなりすぎないように）。
#: 弁護人・司法取引・袖の下は刑を軽くするだけで、無罪の根拠にはしない。
ACQUIT_LABEL = i18n.mark("無罪放免")
ACQUIT_TEXT = i18n.mark("判決は無罪。被告は放免された。\n"
                        "{area}でのこの罪が再び問われることはない。（手配度 {before} → {after}）")
NOTE_ACQUIT = ("【無罪の判断】被告の釈明が、罪そのものを覆す確かな根拠（濡れ衣であることの具体的な証明・正当防衛・"
               "やむを得ない事情の裏付けなど）を示し、裁判官として疑いの余地なく得心した場合に限り、"
               "懲役0年とすること。懲役0年は無罪を意味する。"
               "反省・同情・謝罪・根拠の無い否認・言い逃れでは無罪にしないこと。"
               "弁護人・司法取引・賄賂は無罪の根拠にならない。")
#: 素の裁判の画面のボタン（押した文言も釈明として判事に渡る）。これだけでは無罪の道を開かない。
PLEA_BUTTON_TEXTS = ("わかりました", "濡れ衣だ")
#: 判事の頼みの中の釈明（`'〈主人公〉'の釈明は'〈文〉'です`。GAME.md §2.20）。
PLEA_RE = re.compile(r"の釈明は'(.*?)'です", re.S)
#: 無罪で戻す手配度（ゲームの平常の値。釈放のときもここへ戻る。GAME.md §2.20）。
NORMAL_LAWFULNESS = 10

#: 日本語でない裁判のプロンプトの目印と、書き足す文（`llm.for_language` で引く。表に無い言語は上の原文）。
#: ゲームは言語ごとに別のプロンプトのモジュールを使う（GAME.md §2.12.3）ので、目印はその言語の求刑
#: （`get_sentence_sought`）と判決（`sentence_generator`）のプロンプトの字。見出しはゲームの英語のプロンプトの【…】の形。
#: 英語の判事のプロンプトでは釈明は `'〈主人公〉's explanation is '〈文〉'.` の1行で、行末で閉じる。
TEXTS_BY_LANGUAGE = {"en": {
    "judge_mark": "'s explanation is '",
    "prosecutor_mark": "decide the content of the prosecutor's sentencing request",
    "plea_re": re.compile(r"'s explanation is '(.*?)'\.(?=\n|$)", re.S),
    "life_log_re": re.compile(r"(Overview of life log: )<[^<>\n]*Character object at 0x[0-9A-Fa-f]+>"),
    "lawyer": ("【Defense counsel】The defendant has a lawyer who is pleading for leniency. "
               "Do not choose the death penalty; sentence the defendant to prison. "
               "Make the sentence lighter than the prosecutor's request."),
    "plea": ("【Plea deal】The defendant has given the prosecution inside information about the criminal underworld. "
             "In recognition of this cooperation, do not choose the death penalty; sentence the defendant to "
             "roughly half of the prison term the prosecutor requested."),
    "bribe": ("【The judge's situation】The judge has accepted a bribe from the defendant. "
              "Keep up a stern appearance, but do not choose the death penalty; give a very light prison sentence."),
    "caught": ("【Bribery】The defendant was caught trying to bribe an official. The judge's line may mention it, "
               "but the penalty for bribery is added separately, so do not make the sentence much heavier "
               "than the prosecutor's request."),
    "acquit": ("【Acquittal】Sentence 0 years in prison only if the defendant's explanation presents solid grounds "
               "that overturn the charge itself (such as specific proof of a false accusation, self-defense, "
               "or evidence of unavoidable circumstances) and you, as the judge, are convinced beyond any doubt. "
               "0 years in prison means acquittal. "
               "Do not acquit for remorse, sympathy, an apology, a denial without grounds, or excuses. "
               "A lawyer, a plea deal, or a bribe is not grounds for acquittal."),
    "circumstances": "【Circumstances】",
    "wanted": "- Wanted severity: {here} in this area, {total} across all areas combined "
              "(the higher it is, the graver the crime)",
    "achievements": "- Accomplishments in this area: ",
}}
#: 無罪の道を開く釈明の字数（設定 `TRIAL_ACQUITTAL_MIN_CHARS`。日本語の字で決めた値）を、その言語の字数にする掛け目。
#: 英語は日本語の1字がおよそ3字に当たる見込み（既定の10字は英語で30字、6語ほど）。表に無い言語は設定の値のまま。
PLEA_LENGTH_FACTORS = {"ja": 1, "en": 3}


def _words(lang=None):
    """言語 `lang`（省けばプロンプトの言語）の目印と文の表。日本語と表に無い言語は None（原文を使う）。"""
    return llm.for_language(TEXTS_BY_LANGUAGE, lang)


def judge_mark(lang=None):
    """判事の頼み（`sentence_generator`）の目印。"""
    return (_words(lang) or {}).get("judge_mark") or JUDGE_MARK


def prosecutor_mark(lang=None):
    """検察の頼み（`get_sentence_sought`）の目印。"""
    return (_words(lang) or {}).get("prosecutor_mark") or PROSECUTOR_MARK


def request_text(message):
    """頼みの messages の本文を改行でつないだ文（目印を探す用）。

    `str(message)` の表記で探すと、本文に `'` と `"` が両方入ったときに `'` が `\\'` に替わって目印が外れる
    （英語の判決の頼みは、検察の台詞のアポストロフィでほぼ毎回そうなる）ので、本文そのものをつなぐ。
    """
    if not isinstance(message, list):
        return ""
    parts = []
    for turn in message:
        content = turn.get("content") if isinstance(turn, dict) else None
        if isinstance(content, str):
            parts.append(content)
        elif content is not None:
            parts.append(str(content))
    return "\n".join(parts)


def plea_of(text, lang=None):
    """判事の頼みから釈明の文を取り出す。無ければ None。`lang` はプロンプトの言語（省けば今の言語）。"""
    if not isinstance(text, str):
        return None
    pattern = (_words(lang) or {}).get("plea_re") or PLEA_RE
    found = pattern.findall(text)
    return found[-1].strip() if found else None


def is_button_plea(plea):
    """釈明が素の裁判の画面のボタンの文言か（原文とゲームの訳のどれか。ローダの `i18n.game_forms`）。"""
    if not isinstance(plea, str):
        return False
    return any(plea in i18n.game_forms(text) for text in PLEA_BUTTON_TEXTS)


def plea_min_chars(min_chars, lang=None):
    """設定の字数（日本語の字）を、言語 `lang`（省けばプロンプトの言語）の釈明の字数にする（`PLEA_LENGTH_FACTORS`）。"""
    factor = llm.for_language(PLEA_LENGTH_FACTORS, lang) or 1
    return max(0, int(min_chars)) * factor


def acquittal_open(plea, sought, effects, min_chars, lang=None):
    """無罪の道を開くか。`(開くか, 理由)`。

    入力欄で書いた釈明が `min_chars` 字以上あり（素のボタンの文言だけでは開かない）、
    死刑の求刑でも、贈賄の露見でもないこと。
    `min_chars` は日本語の字数で、`lang`（省けばプロンプトの言語）の字数に直して比べる（`plea_min_chars`）。
    """
    if not plea or is_button_plea(plea):
        return False, "no written plea"
    needed = plea_min_chars(min_chars, lang)
    if len(plea) < needed:
        return False, "plea shorter than {}".format(needed)
    if demanded_death(sought):
        return False, "death was demanded"
    if (effects or {}).get("bribe") == "caught":
        return False, "bribery was caught"
    return True, "open"


def acquitted(kind, years):
    """判事の判決が無罪（懲役0年）か。"""
    return kind == "imprisonment" and years == 0


def verdict_of(buttons, spec_name, spec_args):
    """判決の画面なら `("death", None)` か `("imprisonment", 年数)`。違えば None。"""
    for entry in buttons or []:
        name = spec_name(entry)
        if name == DEATH_SPEC:
            return "death", None
        if name == PRISON_SPEC:
            args = spec_args(entry) or []
            years = args[0] if args else None
            if frames.is_number(years):
                return "imprisonment", int(years)
    return None


#: 求刑の型（ゲームの `get_sentence_sought` のスキーマの `DeathPenalty.type` の const）。
DEATH_PENALTY_TYPE = "death_penalty"


def requested_years(sought):
    """検察の求刑の年数。死刑の求刑・読めなければ None。"""
    request = (sought or {}).get("sentencing_request") if isinstance(sought, dict) else None
    years = request.get("years") if isinstance(request, dict) else None
    if frames.is_number(years) and years > 0:
        return int(years)
    return None


def demanded_death(sought):
    """検察が死刑を求めたか。ゲームの型では `{"type": "death_penalty"}`（年数は無い）。"""
    request = (sought or {}).get("sentencing_request") if isinstance(sought, dict) else None
    return isinstance(request, dict) and request.get("type") == DEATH_PENALTY_TYPE


def adjust(kind, years, requested, effects, cuts, death_years, penalty_years):
    """介入を当てた判決。`(種類, 年数, 理由の並び)`。変わらなければ理由は空。

    `effects` は `{"lawyer": bool, "plea": bool, "bribe": None|"ok"|"caught"}`、
    `cuts` は `{"lawyer": %, "plea": %, "bribe": %}`（求刑から減らす割合）。
    死刑を外す介入（弁護人・司法取引・買収の成功）があれば死刑は懲役に改め、
    年数は「求刑（死刑の求刑なら `death_years`）× 減らす割合を掛け合わせたもの」を上限にする。
    判事が既にそれより軽くしていれば、判事の年数のまま（二重に減らさない）。
    買収が露見したら `penalty_years` を足す。
    """
    reasons = []
    multiplier = 1.0
    for key, reason in (("lawyer", REASON_LAWYER), ("plea", REASON_PLEA)):
        if effects.get(key):
            multiplier *= max(0.0, 1.0 - max(0, cuts.get(key, 0)) / 100.0)
            reasons.append(reason)
    if effects.get("bribe") == "ok":
        multiplier *= max(0.0, 1.0 - max(0, cuts.get("bribe", 0)) / 100.0)
        reasons.append(REASON_BRIBE)
    spared = bool(reasons)
    base = requested or (years if kind == "imprisonment" else None) or death_years
    ceiling = max(1, int(math.ceil(base * multiplier))) if spared else None
    new_kind, new_years = kind, years
    if kind == "death" and spared:
        new_kind, new_years = "imprisonment", ceiling
    elif kind == "imprisonment" and spared and years is not None and years > ceiling:
        new_years = ceiling
    if (new_kind, new_years) == (kind, years):
        # 判事が既に上限より軽くしていて、減らす介入は効いていない。知らせる文に「改められた」と書かない
        reasons = []
    if effects.get("bribe") == "caught" and new_kind == "imprisonment" and penalty_years > 0:
        new_years = (new_years or 0) + int(penalty_years)
        reasons.append(REASON_CAUGHT)
    if (new_kind, new_years) == (kind, years):
        return kind, years, []
    return new_kind, new_years, reasons


def sentence_text(kind, years, shown=False):
    """刑の言い方。`shown` なら画面に出す文として今の言語で引く（既定はログ用の原文）。"""
    if not shown:
        return "死刑" if kind == "death" else "懲役{}年".format(years)
    return t(DEATH_SENTENCE) if kind == "death" else t(PRISON_SENTENCE, years=years)


def verdict_line(kind, years, new_kind, new_years, reasons, penalty_years):
    """改めた判決を知らせる一文（画面に出す文）。減らした分と、贈賄で足した分を分けて書く。"""
    before, after = sentence_text(kind, years, shown=True), sentence_text(new_kind, new_years, shown=True)
    spared = [reason for reason in reasons if reason != REASON_CAUGHT]
    spared_text = t(REASON_SEP).join(t(reason) for reason in spared)
    if REASON_CAUGHT not in reasons:
        return t(VERDICT_TEXT, reasons=spared_text, before=before, after=after)
    if not spared:
        return t(CAUGHT_TEXT, before=before, after=after)
    middle = sentence_text(new_kind, new_years - int(penalty_years), shown=True)
    return t(BOTH_TEXT, reasons=spared_text, before=before, middle=middle, after=after)


def judge_notes(effects, lang=None):
    """判事の頼みに書き足す介入の一文。無ければ空。`lang` はプロンプトの言語（省けば今の言語）。"""
    words = _words(lang) or {}
    notes = []
    if effects.get("lawyer"):
        notes.append(words.get("lawyer") or NOTE_LAWYER)
    if effects.get("plea"):
        notes.append(words.get("plea") or NOTE_PLEA)
    if effects.get("bribe") == "ok":
        notes.append(words.get("bribe") or NOTE_BRIBE)
    elif effects.get("bribe") == "caught":
        notes.append(words.get("caught") or NOTE_CAUGHT)
    return "\n".join(notes)


def acquit_note(lang=None):
    """判事の頼みに書き足す無罪の判断の一文（`NOTE_ACQUIT` の言語版）。"""
    return (_words(lang) or {}).get("acquit") or NOTE_ACQUIT


def circumstances(here, total, achievements, limit=3, lang=None):
    """情状の段。手配の重さとこの土地での活躍。`lang` はプロンプトの言語（省けば今の言語）。"""
    words = _words(lang)
    done = [str(a) for a in (achievements or []) if a][-limit:]
    if words is not None:
        lines = [words["circumstances"], words["wanted"].format(here=here, total=total)]
        if done:
            lines.append(words["achievements"] + " / ".join(done))
        return "\n".join(lines)
    lines = ["【情状】",
             "- 手配の重さ: この土地 {}・全ての土地の合計 {}（重いほど罪が重い）".format(here, total)]
    if done:
        lines.append("- この土地での活躍: " + " / ".join(done))
    return "\n".join(lines)


def fix_life_log(text, replacement, lang=None):
    """「人生ログの全体象」の壊れた表記を置き換える。置き換えたら `(文, True)`。`lang` はプロンプトの言語。"""
    if not isinstance(text, str) or not replacement:
        return text, False
    pattern = (_words(lang) or {}).get("life_log_re") or LIFE_LOG_RE
    fixed, count = pattern.subn(lambda m: m.group(1) + replacement, text)
    return fixed, bool(count)


def bribe_chance(score, base_pct, per_point_pct):
    """判事が袖の下を受け取る確率（%）。魅力 15 で `base_pct`。"""
    return rules.ability_chance(score, base_pct, per_point_pct)


def fee(quest_reward, pct):
    """弁護人・袖の下の額。その土地の依頼1件の報酬 × 割合。"""
    return rules.guide_amount(quest_reward, pct)
