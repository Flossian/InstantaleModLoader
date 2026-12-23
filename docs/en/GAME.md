# GAME: Instantale internals reference

Specifications of Instantale's screens, data structures, formulas and internal functions, as needed to implement a MOD.

For using the loader and writing MODs, see [TECH.md](TECH.md). For installation and usage, see [README.md](README.md).

- It contains only what was confirmed in the running game. The game's source cannot be read (Nuitka standalone)
- What has not been confirmed is marked "unconfirmed" or listed among the open items of [VERIFICATION.md](../VERIFICATION.md) (Japanese only)
- It can go out of date when the game is updated. Differences between versions are in [§1.5](game/versions.md#15-game-update-history)

## Look up by question

| What you want to know | Where to read |
| --- | --- |
| How to find the name of the function to hook | [§1.1](game/recon.md#11-the-recon-lists-outrecon), [§1.3](game/recon.md#13-what-the-lists-do-not-show), [§3](game/recon.md#3-investigation-methods) |
| What changed in a game update | [§1.5](game/versions.md#15-game-update-history), [§1.6](game/versions.md#16-overlap-between-official-fixes-and-mods) |
| Which work runs on which thread | [§2.1](game/ui.md#21-threads) |
| How choice buttons work, and how to replace them | [§2.2](game/ui.md#22-choice-buttons), [§2.3](game/ui.md#23-steps-for-changing-choices) |
| The "…" waiting indicator, and when it is safe to interrupt | [§2.4](game/ui.md#24-the-waiting-display-the--animation), [§2.6](game/ui.md#26-timing-of-interruptions) |
| The flow of a conversation, its memory, the affinity text | [§2.5](game/conversation.md#25-conversation), [§2.24](game/conversation.md#224-giving-an-npc-in-a-conversation-knowledge), [§2.25](game/conversation.md#225-conversation-memory-current_log--relationship--life_log) |
| How free input outside quests is judged | [§2.26](game/conversation.md#226-rolls-outside-quests-the-master-ais-roll_the_dice) |
| World and town data, what stays in the save | [§2.7](game/world-save.md#27-data-structure-of-the-world), [§2.16](game/world-save.md#216-saves), [§2.28](game/world-save.md#228-there-are-two-raw-data-dictionaries-and-some-data-added-during-play-is-stored-in-only-one-of-them) |
| Party members | [§2.8](game/party.md) |
| The flow of a quest, and its referee | [§2.9](game/quest.md) |
| The flow of a battle, damage formulas, the referee's vocabulary | [§2.10](game/battle.md) |
| Music and sound effects | [§2.11](game/bgm.md), [§2.10.5](game/battle.md#2105-attack-effects-and-sound-effects) |
| Sending to the LLM, prompts, response types | [§2.12](game/llm.md) |
| Inventory, prices, equipment, the blacksmith, crafting | [§2.13](game/items.md#213-inventory-grid), [§2.14](game/items.md#214-item-detail-box) |
| Shop stock and haggling | [§2.13.1](game/shops.md) |
| Experience, levels, training, stamina, injuries | [§2.17](game/growth.md#217-experience-level-and-training), [§2.19](game/growth.md#219-stamina) |
| Travel between areas | [§2.18](game/travel.md) |
| Wanted level, guards, arrest, work at the town hall | [§2.20](game/crime.md) |
| Free-form facilities | [§2.21](game/facility.md) |
| Creating NPCs and removing them | [§2.22](game/npc.md#222-an-npc-leaves-through-configis_dead), [§2.23](game/npc.md#223-creating-an-npc) |
| World generation, random character creation | [§2.27](game/world-generation.md#227-world-generation), [§2.35](game/world-generation.md#235-character-creation-and-the-image-prompt-prefix), [§2.36](game/world-generation.md#236-the-world-setting-hard-coded-in-prompts) |
| The protagonist's death and the next protagonist | [§2.32](game/world-save.md#232-after-the-protagonist-dies-you-can-create-a-new-one-in-the-same-world) |
| The language of on-screen text | [§2.29](game/language.md) |
| How images are made and where they are stored | [§2.30](game/images.md#230-the-image-generation-process), [§2.31](game/images.md#231-where-images-and-saves-are-stored), [§2.33](game/images.md#233-image-generation-backends) |
| The icons at the bottom left of the screen | [§2.34](game/ui.md#234-the-row-of-icons-at-the-lower-left-icon_button_layout) |

## Look up by section number

### 1. Investigation and versions

<!-- section-index: 1 -->
- [1.1 The recon lists (`out/recon/`)](game/recon.md#11-the-recon-lists-outrecon)
- [1.2 The game's own modules](game/recon.md#12-the-games-own-modules)
- [1.3 What the lists do not show](game/recon.md#13-what-the-lists-do-not-show)
- [1.4 Basic values of the environment](game/recon.md#14-basic-values-of-the-environment)
- [1.5 Game update history](game/versions.md#15-game-update-history)
- [1.6 Overlap between official fixes and MODs](game/versions.md#16-overlap-between-official-fixes-and-mods)
- [1.7 How application progresses when injecting right after launch](game/versions.md#17-how-application-progresses-when-injecting-right-after-launch)
- [1.8 Hooks that are not applied with a cloud LLM](game/versions.md#18-hooks-that-are-not-applied-with-a-cloud-llm)
<!-- section-index: end -->

### 2. Inside the game

<!-- section-index: 2 -->
- [2.1 Threads](game/ui.md#21-threads)
- [2.2 Choice buttons](game/ui.md#22-choice-buttons)
- [2.3 Steps for changing choices](game/ui.md#23-steps-for-changing-choices)
- [2.4 The waiting display (the "…" animation)](game/ui.md#24-the-waiting-display-the--animation)
- [2.5 Conversation](game/conversation.md#25-conversation)
- [2.6 Timing of interruptions](game/ui.md#26-timing-of-interruptions)
- [2.7 Data structure of the world](game/world-save.md#27-data-structure-of-the-world)
- [2.8 Party](game/party.md)
- [2.9 Quests](game/quest.md)
  - [2.9.1 Where the data is](game/quest.md#291-where-the-data-is)
- [2.10 Battle](game/battle.md)
  - [2.10.1 The referee's vocabulary](game/battle.md#2101-the-referees-vocabulary)
  - [2.10.2 From vocabulary to numbers](game/battle.md#2102-from-vocabulary-to-numbers)
  - [2.10.3 What the referee actually produced](game/battle.md#2103-what-the-referee-actually-produced)
  - [2.10.4 Formulas for battle values](game/battle.md#2104-formulas-for-battle-values)
  - [2.10.5 Attack effects and sound effects](game/battle.md#2105-attack-effects-and-sound-effects)
- [2.11 BGM and sound effects](game/bgm.md)
- [2.12 LLM path and prompts](game/llm.md)
  - [2.12.1 `--ctx-size` in the settings field is not reflected in the launch arguments](game/llm.md#2121---ctx-size-in-the-settings-field-is-not-reflected-in-the-launch-arguments)
  - [2.12.2 `--parallel` changes how the KV cache is allocated](game/llm.md#2122---parallel-changes-how-the-kv-cache-is-allocated)
  - [2.12.3 Prompt modules are separate per language](game/llm.md#2123-prompt-modules-are-separate-per-language)
- [2.13 Inventory grid](game/items.md#213-inventory-grid)
  - [2.13.1 Shop lineup (`ShoppingStartManagerRemake`)](game/shops.md)
  - [2.13.2 Item pricing](game/items.md#2132-item-pricing)
  - [2.13.3 Equipment and equipment slots](game/items.md#2133-equipment-and-equipment-slots)
  - [2.13.4 Equipment upgrades (the blacksmith)](game/items.md#2134-equipment-upgrades-the-blacksmith)
- [2.14 Item detail box](game/items.md#214-item-detail-box)
  - [2.14.1 The item list for free input (`ToolListPopup`)](game/items.md#2141-the-item-list-for-free-input-toollistpopup)
  - [2.14.2 The crafting screen (`craft_inventory_*`)](game/items.md#2142-the-crafting-screen-craft_inventory_)
- [2.15 A character name is used unchanged in a file path](game/world-save.md#215-a-character-name-is-used-unchanged-in-a-file-path)
- [2.16 Saves](game/world-save.md#216-saves)
- [2.17 Experience, level and training](game/growth.md#217-experience-level-and-training)
- [2.18 Area travel](game/travel.md)
- [2.19 Stamina](game/growth.md#219-stamina)
  - [2.19.1 Injuries (`body_parts`)](game/growth.md#2191-injuries-body_parts)
- [2.20 Lawfulness](game/crime.md)
- [2.21 Freely generated facilities (`scripts.free_facility`)](game/facility.md)
  - [2.21.1 Ties to facilities](game/facility.md#2211-ties-to-facilities)
  - [2.21.2 Steps and effects](game/facility.md#2212-steps-and-effects)
  - [2.21.3 Flags are local to a facility](game/facility.md#2213-flags-are-local-to-a-facility)
  - [2.21.4 Limits and prohibitions](game/facility.md#2214-limits-and-prohibitions)
- [2.22 An NPC leaves through `config['is_dead']`](game/npc.md#222-an-npc-leaves-through-configis_dead)
- [2.23 Creating an NPC](game/npc.md#223-creating-an-npc)
- [2.24 Giving an NPC in a conversation knowledge](game/conversation.md#224-giving-an-npc-in-a-conversation-knowledge)
- [2.25 Conversation memory (`current_log` / `relationship` / `life_log`)](game/conversation.md#225-conversation-memory-current_log--relationship--life_log)
  - [2.25.1 Feelings toward the player (`affinity_text`) and affinity](game/conversation.md#2251-feelings-toward-the-player-affinity_text-and-affinity)
  - [2.25.2 Relationship labels (`relationship["player"]["relationship"]`)](game/conversation.md#2252-relationship-labels-relationshipplayerrelationship)
- [2.26 Rolls outside quests (the master AI's `roll_the_dice`)](game/conversation.md#226-rolls-outside-quests-the-master-ais-roll_the_dice)
- [2.27 World generation](game/world-generation.md#227-world-generation)
- [2.28 There are two raw-data dictionaries, and some data added during play is stored in only one of them](game/world-save.md#228-there-are-two-raw-data-dictionaries-and-some-data-added-during-play-is-stored-in-only-one-of-them)
- [2.29 Text and language](game/language.md)
  - [2.29.1 Missing English translations](game/language.md#2291-missing-english-translations)
- [2.30 The image generation process](game/images.md#230-the-image-generation-process)
- [2.31 Where images and saves are stored](game/images.md#231-where-images-and-saves-are-stored)
- [2.32 After the protagonist dies, you can create a new one in the same world](game/world-save.md#232-after-the-protagonist-dies-you-can-create-a-new-one-in-the-same-world)
- [2.33 Image generation backends](game/images.md#233-image-generation-backends)
- [2.34 The row of icons at the lower left (`icon_button_layout`)](game/ui.md#234-the-row-of-icons-at-the-lower-left-icon_button_layout)
- [2.35 Character creation, and the image prompt prefix](game/world-generation.md#235-character-creation-and-the-image-prompt-prefix)
- [2.36 The world setting hard-coded in prompts](game/world-generation.md#236-the-world-setting-hard-coded-in-prompts)
- [2.37 Adding and removing the play screen (`hud`)](game/ui.md#237-adding-and-removing-the-play-screen-hud)
<!-- section-index: end -->

### Investigation techniques

Techniques for extracting facts from the running game are in [§3](game/recon.md#3-investigation-methods).

<!-- ja-source: 0=da39a3ee5e 1=1a0c063941 2=c3125be4a5 3=c3b973ea09 4:1=22bc8ea580 5:2=6599a3ca12 6=a48b7213e9 -->
