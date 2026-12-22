# 2.21 自由生成施設（`scripts.free_facility`）

JSON で書かれたステップの配列を解釈し、施設でのシーンを実行するエンジン。
プログラムはセーブに保存されていて、MOD からも実行できる。

```python
world_dict["free_facility_programs"]     # {program_id: プログラム（dict）}
world_dict["free_facility_enabled"]      # 世界生成時のオプション
```

## 2.21.1 施設との結び付き

ゲームがエンジンを起動するのは、`facility_type == 'free'` の施設だけ。
エンジン自体は施設の種類を検査しないので、MOD は宿屋やギルドでもエンジンを実行できる（VERIFICATION_LOG.md [§2.30](../verification/2.30.md)）。

```python
facility.facility_type = 'free'
facility.choices       = {'利用する': …, '出る': …}   # dict（挿入順）
facility.config = {"level_of_detail": 0, "concept": "…",
                   "program_id": "free_10",              # = "free_" + facility.id
                   "free_flags": {"visited_fire": 1}}    # フラグの保存先
```

プログラムを実行するのは `FreeFacilityManager(app, program_id, resume=None, vars=None)`。
MOD はこのインスタンスを生成して `process_choice` に渡す。

- インスタンスは選択肢が押されるたびに生成し直され、再開位置とそれまでの会話の履歴は引数で渡される
- クラスは `scripts.free_facility` にある。`getattr(__main__, ...)` では取得できない

## 2.21.2 ステップと効果

ステップは18種（`STEP_TYPES`）。
`lint_program(program)` は指摘の `list` を返すので、ゲームで実行する前にプログラムを検査できる。
空のリストなら合格。

| 分類 | ステップ |
| --- | --- |
| 制御 | `label` / `goto` / `if` / `end` / `random` / `calc` / `var_set` |
| 表示と入力 | `text` / `choice` / `input` |
| 状態 | `flag_set` / `flag_get` / `memory` / `history_clear` |
| 外部 | `llm` / `effect` / `elapse` / `call_phase` |

| ステップ | 指定できる値・動作 |
| --- | --- |
| `effect`（9種） | `gold_add` / `item_add` / `exp_add` / `status_add` / `heal` / `wait` / `show_character_image` / `play_sound` / `remove_character_image` |
| `call_phase`（5つ。`__main__` のクラス） | `BattleStartManager` / `DisplayQuestChoice` / `DisplayTrainingChoice` / `DisplayVacationChoice` / `ShoppingStartManagerRemake` |
| `llm` の `output.mode` | `"text"` は LLM が描写の文を生成する。`"choice"` は LLM が状況を判断して選択肢を1つ選び、プログラムはその選択肢に対応するラベルへ分岐する |
| `memory` | 訪問の要約を、プレイヤーの人生ログと、目撃者の記憶に追加する |

`llm` の `"choice"` は、NPC や世界の側の判断に使う。
同意・購入・値段の受け入れのようなプレイヤーの判断には、`choice` ステップを使う（ゲームがプログラムを生成する LLM に渡す仕様書 `_DSL_SPEC` の規則）。

## 2.21.3 フラグは施設ごと

条件（`{"type":"if","cond":{"source":"var"|"flag"|"player", ...}}`）が参照できる値は次の3つだけ。

| source | 参照できる範囲 |
| --- | --- |
| `flag` | その施設のフラグだけ（`facility.config['free_flags']`）。次回以降の訪問でも値が残る |
| `var` | その訪問の間だけ有効な変数 |
| `player` | `gold` と `age` のみ |

複数の施設にまたがるシナリオは、エンジンの機能だけでは記述できない。
MOD が状態を保持し、その状態に合わせたプログラムを実行のたびに生成して渡す。

| 渡し方 | セーブへの影響 |
| --- | --- |
| `world_dict['free_facility_programs']` に追加する | プログラムがセーブに保存される。MOD を外しても id が残る |
| `_lookup_program` をフックして MOD のプログラムを返す | 何も保存されない。この方法を使う |

```python
@ctx.wrap("scripts.free_facility:FreeFacilityManager._lookup_program")
def lookup_program(orig, self, *args, **kwargs):
    if getattr(self, "program_id", None) == MY_ID:    # 完全一致のみ
        return build_program_for_now()               # その時点の状態からプログラムを生成する
    return orig(self, *args, **kwargs)               # free_* では元の関数を呼ぶ
```

この方法では、分岐の条件になる状態をプログラムの生成時に反映できるので、`flag_set` は不要。
`flag_set` を1つでも実行すると、施設の `config` に `free_flags` が追加され、セーブに残る。

## 2.21.4 上限と禁止事項

| 項目 | 規則 |
| --- | --- |
| `MAX_STEPS_PER_EXECUTE` | 300 |
| LLM の呼び出し回数の上限 | 既定は 20、ゲームが生成したプログラムでは 12。`llm` ステップの数は、1つのプログラムあたり 2〜6 が目安 |
| プログラムの大きさ | 15〜45 ステップ |
| `SESSION_MAX_CHARS` / `_ENTRIES` | 4000 / 40 |
| `elapse` | 訓練か長期滞在をテーマにした施設だけで使う。1つの経路につき1回まで、`units` は 1〜2 |
| `item_add` / `status_add` | どちらも、1回の訪問につき2つまで（`status_add` の上限は `STATUS_MAX_PER_VISIT`） |
| 金額 | 数値を直接書かず、`prices` / `payouts` に名前を付けて宣言し、`{price.X}` / `{payout.X}` で参照する。実際の金額は、実行時にエリアの相場から計算される |
| 禁止 | 賭博をテーマにした施設、性的な内容 |

代金を取って文を表示するだけの活動は、`lint_program` が不合格と判定する。
