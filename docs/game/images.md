# 画像

MOD から画像を生成する API は TECH.md [§5.11](../tech/images.md#511-画像生成imagegen)。

## 2.30 画像の生成工程

### 要点

- 生成した画像は、縮小と減色でドット絵に変換される。細部はこの工程で失われる
- NPC と敵は同じ加工関数で処理されるので、加工関数の中では区別できない。区別するには、最初に呼ばれる関数をフックする
- 設定画面の「画像の再生成」（`InstantaleApp.regenerate_current_image`）で再生成できるのは、会話の相手・背景・戦闘中の最初の敵

### 立ち絵

`image_generation.sdcppcuda.image_generation_creature` が生成し、`characters\<名前>\` に工程順の5枚を保存する。

| ファイル | 寸法 | 工程 |
| --- | --- | --- |
| `generated_image.png` | 512x1024 | 生成した画像。顔の検出はこの画像に対して実行される |
| `no_bg_image.png` | 512x1024 | 背景を除去した画像（`remove_background`） |
| `pixelated_image_original.png` | 165x330 | `pixel_art_process(画像)` の戻り値 `(入力画像, 縮小した画像)` の2つ目 |
| `reduced_color_image.png` | 330x660 | 2倍に拡大し、`reduce_image_colors` で 64色に減色した画像。会話中に表示される立ち絵 |
| `face_image.png` | 165x165 | 立ち絵から切り出した顔 |

2倍に拡大する処理は、コンパイル済みの関数の内部にあり、フックできない。

### 敵

`generate_enemy_image` が生成し、`monsters\<名前>\` に保存する。
縮小後の1辺は、`size` が `small` / `medium` / `large` のとき 96 / 128 / 200 ピクセル。

| 順 | 工程 | `medium` の寸法 |
| --- | --- | --- |
| 1 | `generate_image_real_lcm` | 生成した画像（512〜1024 の正方形）。背景を除去する前の画像が `base_image.png` として保存される |
| 2 | `remove_background` | 同じ |
| 3 | `pixel_art_process(画像, 128, 128, num_colors='16')` | 128x128 |
| 4 | `add_border_to_image` | 128x128。白い縁を固定のピクセル数で追加する |
| 5 | `apply_dark_fantasy_tone` | 128x128。既定は `color=0.3`・`contrast=1.5`・`brightness=0.8`・`randomize=35`（ノイズ） |
| 6 | `reduce_image_colors(画像, 64)` | 128x128 |
| 7 | 2倍に拡大して保存（フックできない） | 256x256 の `pixelated_image_resized.png`。戦闘画面が読み込む |

- 戻り値は `(base_image.png のパス, pixelated_image_resized.png のパス, プロンプト, ネガティブプロンプト)`
- 工程 7 は、入力画像の実際の寸法を2倍にする。1024x1024 を渡すと 2048x2048 になる
- 依頼の敵は、同じ名前の画像があれば再利用する
- 背景が明るいと、背景除去で敵の本体も消え、輪郭線だけが残る（VERIFICATION.md [§3.65](../verification/3.65.md)）

プロンプトの形式は次のとおり。
ネガティブプロンプトの `human` などは、種族が人間でも含まれる。

```text
プロンプト            masterpiece,high quality,full body,creature,(<種族>:1.1), <外見>,(plain background,black background:1.1), <lora:LCM_LoRA_Weights_SD15:1>
ネガティブプロンプト  nsfw,human,girl,women,people,(worst quality, low quality:1.4), multiple characters, (sketch, comic, anime)
```

闘技場の相手は人間で、種族は `human man` / `human woman`、`size` は `medium`。

### NPC の戦闘用の画像

`generate_enemy_image_from_character(world_name, name, fullbody_path, size)` が、全身の画像から `characters\<名前>\opponent_image.png` を生成してパスを返す。

- `size` は `{"width": …, "height": …}` の辞書
- 縁の追加・色調の変更・減色は実行されない
- `<名前>` のフォルダが無いと `FileNotFoundError` になる

### 背景

`generate_image_real_lcm` → `pixel_art_process(画像, 512, 256)` → `apply_dark_fantasy_tone` → `reduce_image_colors(画像, 16)` の順に処理する。
背景除去は実行されず、`backgrounds\<場所の名前>\` に `image.png` と `prompts.json` を保存する。
宿の犬小屋の部屋は画像を生成せず、ゲームの既定の背景を表示する。

### 工程のフック

| 目的 | 方法 |
| --- | --- |
| 立ち絵と敵を区別する | 最初に呼ばれる `generate_enemy_image(world_name, race, name, appearance, size, positive_prompt=None)` と `generate_enemy_image_from_character` をフックし、実行中のスレッドのフラグを設定する（`131_`） |
| 立ち絵・敵だけ、または背景だけに適用する | 加工関数は `scripts.image_processing` から `from … import` で import されている。`image_generation_creature` か `image_generation_background` にある名前を対象に、`alias_scan=False` でフックする |
| 背景の色調の変更と減色を変える | 背景の処理だけは `scripts.image_processing` のモジュール属性を参照して呼ぶので、そのモジュール属性をフックする |
| ノイズを無くす | `apply_dark_fantasy_tone` の `randomize` を 1 にする。0 にすると `ValueError` が発生し、画像生成のスレッドが終了する |

`highres` などの画質の設定を変えても、立ち絵の加工に渡される寸法（512x1024）は変わらない。

### 背景除去

`scripts.image_processing.request_remove_background:remove_background(image, use_rembg_alpha_matting=True)` が、`bin\rembg_sidecar\rembg.exe` の `POST /remove` を呼ぶ。
ポートは起動ごとに変わり、モデルは u2net に固定されている。
敵の画像では、`generate_enemy_image` と同じスレッドで呼ばれる。

`runtime\models\u2net\` にはほかのモデルもあり、誤って除去されやすい対象が異なる（VERIFICATION.md [§3.43](../verification/3.43.md)）。

| モデル | 残りやすい対象 | 除去されやすい対象 |
| --- | --- | --- |
| `u2net.onnx` | 生き物・機械 | 装飾の多い人型 |
| `isnet-anime.onnx` | 人型・装飾 | 生き物・機械 |
| `u2net_human_seg.onnx` | 人型の一部 | 人型でない敵。人型も大きく欠ける |

`u2netp.onnx` もある。

### 顔

- `detect_face_coordinates(image, cascade_path, padding=0.25, crop_size=256)` は、1辺 256 の矩形 `(左, 上, 右, 下)` を返す。検出できなければ `None`。矩形の左上は顔の中心から 128 を引いた位置で、画像の端を超えない
- キャラクター1体につき2回、`lbpcascade_animeface.xml` → `haarcascade_frontalface_alt.xml` の順に呼ばれる
- `cascade_path` は `runtime/models/face_recognition/<名前>` の形式で渡す。ファイル名だけを渡すとファイルを読み込めず、`None` が返る
- `extract_and_save_face(pixelated_image, coordinates, output_path)` は、矩形を定数 330/512 で縮小し、立ち絵から切り出す。立ち絵の寸法を変えると、切り出す位置が顔からずれる
- 顔を検出できなかったキャラクターでは、32x64 に縮小した全身の画像が `face_image.png` になる。計測した 364体では 16%、世界（画風）によって 2〜35%（VERIFICATION.md [§3.43](../verification/3.43.md)）

### 戦闘画面のウィジェット

敵の画像を表示するウィジェットは、`hud.enemy_images[敵の名前]` にある `scripts.hud.new_hud:NearestNeighborImage`。
`on_texture` が `mag_filter` と `min_filter` を `nearest` に設定する。
画像の実際の寸法を変えても、ウィジェットは 240x240 のまま（`fit_mode` は `contain`）。
ウィンドウの大きさと敵の数による寸法の変化は未確認。

### 設定画面と「画像の再生成」ボタン

「画像の再生成」は、現在の画面に対応する画像を1つ、ワーカースレッドで再生成する。
次の表の対応は関数名からの推定で、関数の内部は未確認。
生成が終わってから同じ名前のファイルを上書きするので、生成中も現在の画像は残っている。
ボタンを押すと、設定画面は閉じる。

| 現在の画面 | 呼ばれる関数 |
| --- | --- |
| 会話 | `_regenerate_conversation_character_image`（`generate_character_image` から再生成する） |
| 戦闘 | `_regenerate_first_enemy_image` |
| ほか | `_regenerate_background_image` |

設定画面のウィジェット:

| ウィジェット | 実装 |
| --- | --- |
| 枠 `setting_window_layout` | FloatLayout。`center_x` 0.5・`center_y` 0.68。開いているときは 500x525、閉じているときは 0x0・不透明度 0。開いているかどうかは大きさで判定する |
| ボタン3つ（`setting_window_shutdown_button` / `_return_to_title_button` / `_regenerate_image_button`） | 標準の `Button`（375x100、MisakiGothic 25）。上からこの順に並び、上下の余白は 62.5、間隔は 50。開くたびに枠へ追加され、閉じると取り除かれる。背景と枠線の描画はローダの `ui.popup_button` と同じ |

- スクリプトから開くには `InstantaleApp.toggle_setting_window` を呼ぶ。内容は次のフレームで構築される。HUD の `toggle_setting_window_visibility` を直接呼ぶと `AttributeError` になる
- 左下の本のアイコンを押しても、この画面が開く
- 主人公のキャラクターシート（立ち絵は `character_image_right`）は `InstantaleApp.toggle_character_sheet_window(0)` で開閉する。右の欄の顔の枠は、押しても反応しない

## 2.31 画像とセーブの保存先

```text
%LOCALAPPDATA%\Darmabeko\Instantale\
├─ saves\<世界名>\savedata.json                       プレイ中の世界のセーブデータ（`app.save_data_dict`）
└─ worlds\<世界名>\
    ├─ world_data.json                                世界のデータ（実行時は `app.world_dict`）
    ├─ characters\<名前>\                             立ち絵
    ├─ monsters\<名前>\                               敵
    ├─ backgrounds\<施設名>\image.png                 背景
    └─ backgrounds\<施設名> - room(<等級>)\image.png  宿の部屋（等級は `luxury_suite` など）
```

ゲームのインストール先には保存されない。

### 背景の切り替え

`change_background_image_to_inn_room(quality)` は、部屋の画像を `game_variables["location_image"]` に設定する。
ロード時には、この値の画像が表示される（[§2.3](ui.md#23-選択肢を変える手順)）。

`change_background_image_from_location_id` を呼ぶと、必ず `AttributeError` が発生する。
関数の中で、`InstantaleApp` に存在しない `self.app` を参照するため。
MOD なしのゲームでこの関数が呼ばれるのは、相手が別の施設にいる交流のときだけ。
MOD が宿泊できる場所を追加するとこの関数が呼ばれるので、フックして `AttributeError` だけを捕捉する。
捕捉すれば、背景画像が変わらないだけで、描写と好感度の変動は実行される。

### 立ち絵のパス（`image_src`）

画像を保存した PC の絶対パスが格納されている。
別の PC で作られた世界では、その PC のユーザーフォルダを指したままで、画像が見つからない。

- ゲームは、そのキャラクターとの会話の開始時に、使用中の PC のパスへ修正して保存する。世界のロード時に一括で修正する処理は無い
- 仲間は会話の中で加わるので、MOD なしなら加わる前に修正されている
- MOD が会話を経ずにキャラクターを `world.characters` や仲間に追加すると、パスが修正されず、パーティー欄の顔が白い枠になる（VERIFICATION_LOG.md [§2.90](../verification/2.90.md)）
- 修正するには、`worlds` 以降の部分を、使用中の PC のデータフォルダのパスに連結する（実装例は `323_`）

### 生成されたデータの集計

実際にプレイした世界のデータを集計した結果（VERIFICATION.md [§3.174](../verification/3.174.md)）。

- エリアの施設は、初めて訪れるまで0件。生成済みのエリア（ダンジョンを除く）には、すべてギルドと宿の両方があった
- NPC の `equipments` はすべて空。`inventory` にアイテムがある NPC は 7.6%
- `face_image.png` の寸法は一定ではない。165x165 が7割、顔を検出できなかった 32x64 が2割

### 世界の一覧画面

タイトル画面の「開始する」（`InstantaleApp.show_world_choice`）は、押すたびに `scripts.hud.hud_world_choice:WorldChoiceScreen` のインスタンスを新しく作る。
`__init__` は次の順に処理する。

1. 同梱の初期世界のうち、`worlds\` に無いものを `presets\worlds\` からコピーする（`ensure_preset_worlds_installed`）
2. `worlds\` のフォルダごとに `world_data.json` を読み込む。このファイルが無いフォルダは対象外
3. `language` が表示言語と異なる世界は、一覧に表示せず、その世界の処理を終える
4. 表示言語と一致する世界は `world_data` の `name` を取得する。`savedata.json` があれば読み込み、`player_data` の `name` を取得する

読み込めないファイルが1つでもあると、ゲームのプロセスが終了する。
読み込みの関数（`scripts.save_codec:read_json_with_obfuscation_fallback`）が `ValueError` を送出し、`__init__` は捕捉しない。
一覧に表示されない言語の世界も手順 2 で読み込まれるので、プレイしていない世界のファイルが原因でも終了する。
`152_` は、読み込めない世界について「どの表示言語とも一致しない `language`」を持つ辞書を返し、手順 3 で対象外にする（VERIFICATION.md [§3.154](../verification/3.154.md)）。

## 2.33 画像生成のバックエンド

### 要点

- 選択されたバックエンドのモジュールだけが import される。バックエンドは `config.json` の `ai_setting.local_model_setting.sd_backend.name` で決まる（[§2.12.1](llm.md#2121-設定欄の起動引数のうち---ctx-size-は反映されない)）
- どの画像も、バックエンドごとに1つある出口の関数（画像生成ライブラリの呼び出し）で生成される
- パイプラインの構築は1プロセスに1回。モデルを変更するにはゲームの再起動が必要

### 上位のレイヤーと出口

| `sd_backend.name` | 上位のレイヤー（画像の種類を判別できる） | 出口（画像生成の実行） |
| --- | --- | --- |
| `sdcpp_cuda` | `image_generation.sdcppcuda.stable_diffusion_manager` | `sdcpp_cuda.stable_diffusion:StableDiffusion.generate_image` |
| `sdcpp_vulkan` | `image_generation.sdcppvulkan.stable_diffusion_manager` | `sdcpp_vulkan.stable_diffusion:StableDiffusion.generate_image` |
| `sdcpp_cpu` | `image_generation.sdcppcpu.stable_diffusion_manager` | `sdcpp_cpu.stable_diffusion:StableDiffusion.generate_image` |
| `diffusers_openvino` | `image_generation.diffusers_openvino.stable_diffusion_manager` | `optimum.intel.openvino.modeling_diffusion:OVStableDiffusionPipeline.__call__` |

モジュール名は、バックエンド名から規則的に導けない。
4つのバックエンドに共通する方法は、構築済みの `txt2img_pipe` の型から出口のクラスを取得すること。

### 出口の引数

| | sdcpp 系 | `diffusers_openvino` |
| --- | --- | --- |
| 寸法 | `width` / `height` | `width` / `height` |
| サンプラー | `sample_method` / `sample_steps` / `cfg_scale` / `scheduler` | `num_inference_steps` / `guidance_scale` |
| シード | `seed`（`-1` が渡される） | 渡されない |
| img2img | `image_to_image_anime` が `init_image` を指定して同じ出口を呼ぶ。`strength` の既定値は 0.75 | 関数が存在しない |
| LoRA | 上位のレイヤーと出口の間で、プロンプトに `<lora:...>` が追加される。LoRA を差し替える処理は、出口をフックしたときだけ有効 | 無い |

- sdcpp 系に渡す `init_image` は、寸法を `width` / `height` と同じにする。異なると `OSError`（access violation）になる（VERIFICATION.md [§3.174](../verification/3.174.md)）
- `diffusers_openvino` のモデルは入力の形状を固定して変換されているので、寸法を変えるとモデルが再構築され、増えた RAM の使用量はゲームを終了するまで減らない。背景を 1536x768 にすると RAM を使い切った（VERIFICATION.md [§3.65](../verification/3.65.md)）

### ゲームが渡す値（`sdcpp_cuda`）

| 種類 | 寸法 | サンプラー / steps / cfg | 上位の関数 |
| --- | --- | --- | --- |
| 背景 | 1024x512 | `lcm` / 5 / 1 | `generate_image_real_lcm` |
| 立ち絵 `highres_upscale` 1段目 | 256x512 | `euler_a` / 20 / 8 | `generate_image_anime` |
| 立ち絵 `highres_upscale` 2段目（img2img） | 512x1024 | `dpmpp2m` / 15 / 7（`karras`） | `image_to_image_anime` |
| 立ち絵 `highres` | 512x1024 | `euler_a` / 20 / 8（`default`） | `generate_image_anime` |
| 立ち絵 `highres_faster` | 512x1024 | `lcm` / 5 / 1 | `generate_image_real_lcm` |
| 敵 | 512x512 | `lcm` / 5 / 1 | `generate_image_real_lcm` |
| 敵 `highres` | 512x512 | `euler_a` / 20 / 8（`default`） | `generate_image_anime` |

画質の設定は、立ち絵が `character_generation_quality`、敵が `monster_generation_quality`。
LCM の関数で生成するときは、プロンプトに `<lora:LCM_LoRA_Weights_SD15:1>` が含まれる。

バックエンドを切り替えても画質の設定は変わらない。
`diffusers_openvino` で画質が `highres_upscale` のままだと、2段目の関数が存在しないので、立ち絵の生成で `UnboundLocalError` が発生する（同梱の初期テンプレートの組み合わせは `lowres_faster`）。

### パイプラインの構築

```text
InstantaleApp.show_world_choice / AIManager.__init__
  → AIManager.set_ai_models       この時点で初めてバックエンドを import する
      → load_sd_pipeline()        txt2img_pipe がすでに存在すれば呼ばれない
```

- プロセスの起動時や import 時ではなく、最初に世界を選択するときに構築される。タイトルへ戻って世界を選択し直しても、再構築されない
- import から構築の開始まで 0.27〜0.62 秒（VERIFICATION_LOG.md [§2.86](../verification/2.86.md)）。構築は sdcpp 系で約1.3秒、`diffusers_openvino` で約7秒
- 構築時の引数には、上位のレイヤーのモジュール変数が渡される。構築の前にモジュール変数を書き換えると、チェックポイント・LoRA のフォルダ・TAESD・VAE を差し替えられる

| モジュール変数 | 構築時の引数 |
| --- | --- |
| `model_path_anime` | `model_path` |
| `lora_dir` | `lora_model_dir` |
| `taesd_path` / `vae_path` | 同じ名前 |

ほかに `wtype='default'` / `rng_type='cuda'` が渡される（CPU のバックエンドでも `cuda`）。

### 進捗コールバックによる access violation

`generate_image` は、関数の中で作成した進捗コールバックを DLL に登録したまま戻る。
次の2つの場合には、すでに解放されたコールバックを DLL が呼び出し、access violation になる。

- 画像を1枚でも生成した後に、同じプロセスで別のパイプラインを構築する（VERIFICATION.md [§3.65](../verification/3.65.md)）
- `generate_image` を `progress_callback` なしで呼ぶ（VERIFICATION.md [§3.132](../verification/3.132.md)）

どちらも、先に `sd_cpp.sd_set_progress_callback(None, None)` で登録を解除すれば正常に動作する（`sd_cpp` は、出口のクラスが定義されたモジュールの属性）。
access violation の後に構築を繰り返すと、ゲーム自身の画像生成もできなくなる。

### 別配布の画質強化 MOD

`stable-diffusion.dll` を差し替える MOD が導入されていると、出口の関数より後の DLL の中で、寸法やサンプラーが再び書き換えられる。
導入されているかどうかは、`stable-diffusion.dll` と `-real.dll` のハッシュが異なるかどうかで判定できる。
`-real.dll` の有無では判定できない。
