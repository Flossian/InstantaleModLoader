# `144_fix_hardcoded_worldview`: Remove the hardcoded world setting from prompts and images

Many of the prompts the game sends to the generating AI start with a sentence that fixes the genre in every world, such as `あなたはダークファンタジーTRPGのゲームマスターである` (you are the game master of a dark fantasy TRPG) or `あなたはダークファンタジーRPGのキャラクター生成AIだ` (you are the character generation AI of a dark fantasy RPG).
The prompts for narration, quest progression, vacation, training and so on contain no information about the world, so the generating AI writes relying on this one sentence alone.
Images also get `medieval, dark fantasy, ... shabby` in front for people and `fantasy setting, medieval` for backgrounds, and `modern, urban` is put in the negative for backgrounds.
Even in a world with no swords or magic, the narration and images lean toward medieval dark fantasy.

This MOD removes the following.

| What it removes | Where | What it does |
| --- | --- | --- |
| The genre in the role sentence | About 30 kinds: narration, quests, NPC generation, vacation, training, backgrounds and so on | Turns `あなたは（いわゆる大人向けの無骨で無慈悲な）ダークファンタジーTRPG / RPG の〜` (you are ... a (so-called rugged, merciless, adult) dark fantasy TRPG / RPG ...) and `あなたは中世ファンタジーRPGの〜` (you are ... a medieval fantasy RPG ...) into `あなたはTRPG / RPG の〜` (you are ... a TRPG / RPG ...) |
| Prompts with no world information | About 20 of the above | Adds the name and overview of the world being played and `描写・人物・品物はこの世界に合わせる` (match descriptions, people and items to this world) |
| The tone of conversation | Conversation (the sentence the bundled rules of `111_` add) | Turns `この世界は救いのないダークファンタジーであり、優等生的・現代的な言い回しや…` (this world is a dark fantasy with no salvation, and model-student or modern phrasing ...) into `優等生的な言い回しや…` (model-student phrasing ...) |
| The reason for permission | Conversation, free action, world review | Turns `ダークファンタジーであるため、窃盗、暴力…は許可する` (because it is dark fantasy, theft, violence ... are permitted) into `ゲームであるため、` (because it is a game,). The permission itself stays |
| The adventurers in `【共通世界観】` (common world setting) | Prompts that make the world, story and towns | Removes `夢のある仕事ではない…元奴隷…` (not a job with dreams ... former slaves ...), leaving only that guilds and adventurers exist and `呼び名や描写は世界に合わせてよい。ただし施設の種類は決められた値を使う` (names and descriptions may be matched to the world; however, facility kinds use the set values). The description of areas is part of the game's mechanism, so it stays |
| The image prefix | People, backgrounds, enemies | Removes `medieval` `dark fantasy` `shabby` `fantasy setting` from the prefix and `modern` `urban` from the negative. Also removes them from the prompt's list of "[medieval, …] are added automatically" |

For prompts with no world information (generating a world with the overview left empty, narration or character creation when the world cannot be read, and so on), it does not do the genre-related rewrites (the role sentence, the conversation tone, the premise of magic, `【共通世界観】`, the "added automatically" list), and sends the game's default (dark fantasy) as it is.
This is because removing only the genre would leave a prompt in which the generating AI knows nothing about the world setting.
Conversation has no world overview, but it has the description of that place (`【土地情報】` (land information)), so it is treated as having world information and fixed.
The reason for permission and the image prefix are fixed whether or not there is a world.

Words for an image's art style, such as `watercolor`, remain.
It does not add the world to the five prompts on the character creation screen (random creation, portrait elements, skill, trait and content review) (`143_fix_random_character` passes the world being created).
The sentence in the trait prompt, `この世界の誰もが魔法、精霊、神、悪魔、自然の力を借りた大いなる術を唱えられるわけでは無し、…` (not everyone in this world can cast great arts that borrow the power of magic, spirits, gods, demons or nature, ...), becomes `誰もが戦いのための明確な力をもつとは限らない。` (not everyone has a clear power for fighting.) together with the role sentence.
`【共通世界観】` takes effect from newly made worlds and towns, and existing worlds and towns do not change.
Images change from the ones redrawn. The character folder's `prompts.json` is also fixed in the same way after drawing.

With the English display, it removes the same hardcoding in the English prompts (the role sentence such as `dark fantasy RPG`, the reason for permission, the premise of magic and the adventurer section), and writes the added world information in English too.

| Setting | Meaning |
| --- | --- |
| Remove the genre from role lines | Default ON. The sentence about the conversation tone is removed with it |
| Add the world overview where a request has none | Default ON. A longer prompt makes a local LLM a little slower. The overview is added in full |
| Give 'because this is a game' as the reason for permissions | Default ON |
| Trim the adventurer lore of the common worldview | Default ON |
| Remove hardcoded words from image prompts | Default ON |
| Log what was done | Default ON. `out\hardcoded_worldview.log` |

| Symptom | What to do |
| --- | --- |
| The narration still leans dark fantasy | Does `[TEXT] … role+world` appear in `out\hardcoded_worldview.log`? If not, that prompt's role sentence is worded differently |
| Images still get medieval | Look at `[IMAGE]` in the same log and `prompts.json` in the folder where it was drawn |
| Nothing appears | Is the hook applied in `hardcoded worldview: armed on` of `out\modloader.log`? |

<!-- ja-source: 0=da39a3ee5e 1=637e25903d -->
