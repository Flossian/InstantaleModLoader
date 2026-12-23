# `120_fix_npc_name_collision`: Fix duplicate NPC names

When the name of a generated NPC reads the same as someone already in the world,
this MOD renames the NPC by picking an unused name from the bundled roster.
Besides exact matches, names that look like the same person when read are treated as duplicates too.

| Form | Example |
| --- | --- |
| Spelling variants | `ビクトル` / `ヴィクトル` (`ヴァ` and `バ`, `ティ` and `チ`, presence of a long vowel mark, voiced marks) |
| With a modifier | `ビクトル` / `「隻眼の」ビクトル` (the one-eyed Victor) |
| Only one of given name and surname matches | `ビクトル` / `ビクトル・ローウェン` |

Smaller LLMs (the Gemma family) repeat the same words more, so the effect is larger.

The replacement name is chosen from the roster.
If a program assembled names or an LLM wrote them, they would be hit or miss as reading material,
so only the prepared names are used.
Male and female names are chosen by the save's `category` (`young man` / `teenage girl` and so on).

```text
ヴィクトル（middle-aged man）  ->  ランスロット
「隻眼の」ビクトル（old man）  ->  エドワード
ビクトル・ローウェン（young man）->  孤独なアルマン
びくとる（young woman）        ->  アドリアナ
```

An epithet is added at 10% (changeable in the settings).
Forms such as `「死神」` (the Reaper), `沈黙の` (the silent) and `死を運ぶ` (bringer of death) are put before the name.
An epithet the original name had is not carried over (because the new name belongs to a different person).

The roster is `runtime\mods\120_fix_npc_name_collision\npc.default.json` (600 names each and 300 epithets).
To replace it, copy it to `npc.json` in the same folder and edit that (it takes priority and is not lost when the MOD is updated to a new version. If you edited the default file, an update through the GUI renames it to `npc.json` and keeps it).
The format is `{"male": [...], "female": [...], "epithets": [...]}`.
Only these three keys are read,
and any other keys are ignored (a roster made with another tool can be used too).

When the game language is English, names are chosen from the English roster `npc.default.en.json` (about 300 names each and about 150 epithets).
English epithets go after the name (`Arthur the Silent`).
To replace it, copy it to `npc.en.json` in the same folder and edit that (it takes priority).
Other languages (such as Traditional Chinese) also use the English roster.

Which name is used is drawn at that moment, so if you regenerate the world the cast changes too.
Once a name has been given, however, it does not change (the rename is also written to the save,
so from then on that NPC is no longer a duplicate).
When the roster cannot be read, or when the names in the roster have all been used up,
no new name is made; it only records this and leaves the original name.

With a setting, this MOD can name every new NPC even when there is no duplicate (`Name every new NPC from the roster` (`新しい NPC の名前を必ず MOD が付ける`).
Default OFF).
Names written by the LLM are discarded and drawn from the roster, so the roster decides the tendency of names that appear in the world.
NPCs already in the world do not change even when it is ON (only newly born NPCs are affected).

When an NPC is renamed, the old name written in the descriptions and personalities of residents of the same town is changed to the new one too (version 12).
If another resident of that town has the same name, the text is left as it is, because it cannot be decided who is meant.

Residents created before you play with the world's bulk generation are also matched against the residents of the same world and fixed when they are created.

Enemies and monsters are excluded (three `ゴブリン` (goblins) in the same battle are not duplicates).
The player is not renamed either.
Renames are recorded in `out\npc_name.log`.

| Setting | Meaning |
| --- | --- |
| Name every new NPC from the roster | Default OFF (rename only on a duplicate). If ON, all names of NPCs born from now on are taken from the roster |
| Chance of adding an epithet (%) | Default 10. 0 adds none. With "Name every new NPC from the roster" ON, 10% of the world gets an epithet |
| How close counts as a duplicate | `strict` only when the readings match exactly / `normal` (default) up to a one-character difference / `loose` also catches short names and two-character differences |
| Treat voiced and unvoiced kana as the same sound | Default ON. Makes `ビクトル` and `ピクトル` duplicates. It applies only when they match exactly once the voiced marks are removed, and is not added to "How close counts as a duplicate" above |
| Also rename duplicates already in the world | Default OFF (record only). Images of existing NPCs are in a folder named after the name, so after a rename only the images made next go to the new name |

## When something goes wrong

| Symptom | What to do |
| --- | --- |
| NPCs with similar names line up | Inject again. It takes effect from NPCs generated afterward. To fix existing duplicates too, turn "Also rename duplicates already in the world" ON |
| An NPC who should be a different person was renamed | Set "How close counts as a duplicate" to `strict`. `out\npc_name.log` records which one it collided with |
| A name that does not fit the world setting is given | Put in `npc.json` to replace the roster (above). Names already given do not change |
| You see the same name many times | Names are drawn from the roster, so a small roster repeats. Add names to `npc.json` |
| You do not like the names the LLM gives in the first place | Turn "Name every new NPC from the roster" ON. All NPCs born afterward are named from the roster |
| A duplicate is not renamed | If `no roster` appears in `out\modloader.log`, the roster cannot be read (check the format of `npc.json`). If `no free name in the roster` appears, the roster is used up |

<!-- ja-source: 0=da39a3ee5e 1=6175aed250 2=4dde0abf06 -->
