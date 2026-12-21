# `413_quest_outfit_portraits`: 依頼中と戦闘中は、用意した戦闘服の絵に替える

依頼に出ている間と戦闘の間だけ、人物の絵を、自分で用意した戦闘服の絵に替える。
街へ戻ればふだんの絵に戻る。
絵は自分で用意する。
この MOD は絵を描かない。

## 絵の置き方

人物のフォルダ（`worlds\<世界>\characters\<名前>\`）の下に `battlecostume` フォルダを作り、絵を置く。

```text
worlds\<世界>\characters\<名前>\
  battlecostume\
    reduced_color_image.png     立ち絵
    face_image.png              顔の絵
    expressions\
      smile.png                 表情
      angry.png
      sad.png
      surprised.png
```

| ファイル | 出る場所 | 無いとき |
| --- | --- | --- |
| `reduced_color_image.png` | 仲間との会話の立ち絵、キャラクターシートの立ち絵 | 立ち絵も表情もふだんの絵のまま |
| `face_image.png` | 右下の仲間欄の顔 | 顔はふだんの絵のまま |
| `expressions\<表情>.png` | 会話中の表情（`347_conversation_expressions`・`404_party_talk` を入れているとき） | その表情のときは戦闘服の立ち絵を見せる |

- 置いた人物だけ替わる。
  `battlecostume` フォルダの無い人物はふだんの絵のまま
- 絵の大きさは、ゲームが作った同じ名前のファイル（人物のフォルダの直下）に合わせる
- 表情のファイル名は、`347_conversation_expressions` の表情の名前と同じにする（小文字）。
  `343_stable_diffusion` で表情を足しているなら、その名前でも置ける。
  `343_` に描かせた表情の絵を移して置いてもよい
- 戦闘服の表情が無いときに、ふだんの服の表情を混ぜることはしない
- `343_stable_diffusion` は戦闘服の絵を描かない。
  ふだんの立ち絵を描き直しても、`battlecostume` の絵は変わらない
- ゲームの設定画面でその人物の画像を削除すると、`battlecostume` フォルダも一緒に消える。
  絵の元のファイルは別の場所に残しておく

## いつ替わるか

- 依頼を受けて出発したときから、依頼を終える・放棄するまで
- 依頼の外でも、戦闘が始まってから終わるまで
- 絵を置いた・差し替えた直後は、次にその絵が出し直されるとき（会話を始める・キャラクターシートを開く・依頼や戦闘が始まる）に反映される

設定は無い。

## 困ったとき

- 替わらない: フォルダ名が `battlecostume`、ファイル名が上の表のとおりかを確かめる。
  `out\quest_outfit_portraits.log` に `<名前>: outfit battlecostume` の行が出ていれば、その人物の絵を替えている
- 表情が変わらない: `347_conversation_expressions` が有効か、`battlecostume\expressions\` に同じ名前の png が在るかを確かめる
- 街でも戦闘服のまま: 同じログに `<名前>: usual clothes` の行が出るかを見る。
  出ないときは、会話を始め直すかキャラクターシートを開き直す
- 置いたはずの表情が出ない: この MOD の元になった `quest_costume_portraits` を一緒に入れていると、表情の絵の選び方がそちらの決まりに戻る。
  同じログに `WARN` の行が出る。`quest_costume_portraits` のフォルダを外す
