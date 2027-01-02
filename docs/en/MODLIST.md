# MOD List

A quick reference of the bundled MODs.
For each MOD's description, settings, and troubleshooting, see [MODS.md](MODS.md);
for how to use the loader and its window, see [README.md](README.md).

**This table is assembled by `tools/list_mods.py` from `mod.json`.**
Edits made here by hand are lost the next time it is generated.
Edit each MOD's `mod.json` or the heading of its `DOC.en.md` instead.
The Japanese original is [MODLIST.md](../MODLIST.md).

180 bundled MODs (Core 2 / Fixes 56 / Features 70 / Probes 52).
20 of them were contributed by outside MOD authors (see "MODs received from other authors" below).
5 more are our own but took in proposals from outside (see "MODs with accepted proposals" below).

They are listed in folder name order.
The order they are applied in is separate, and is held by the `#` column of the MOD list window (`load_order.json`).

"Name in the window" is the text shown in the MOD list window (the name in `mod.json`),
and "What it does" is the heading in MODS.md.
For some MODs the two are the same.

"Settings" is the number of settings you can change from the `Settings` column of the window.
A blank "State" means the MOD simply works once enabled.
`Merged` means the game itself took in the same fix in that version, so the MOD was retired;
it is loaded only in debug mode (TECH.md §3.2.5).

---

## Core (2)

Does not change the game. Captures the original state before other MODs touch it.

| Folder | Name in the window | What it does | Settings | State |
|---|---|---|---|---|
| [`000_recon`](MODS.md#000_recon-dump-the-games-internal-structure) | Module recon | Dump the game's internal structure | 1 |  |
| [`001_crash_recorder`](MODS.md#001_crash_recorder-keep-the-full-text-of-crashes) | Crash recorder | Keep the full text of crashes | - |  |

---

## Fixes (56)

Fixes the game's bugs and inconveniences.

| Folder | Name in the window | What it does | Settings | State |
|---|---|---|---|---|
| [`100_fix_kivy_shutdown`](MODS.md#100_fix_kivy_shutdown-prevent-the-crash-on-exit) | Shutdown crash fix | Prevent the crash on exit | - |  |
| [`101_fix_npc_employ_price`](MODS.md#101_fix_npc_employ_price-fix-the-crash-when-hiring-an-npc) | NPC hire price fix | Fix the crash when hiring an NPC | - | Merged in main_024 |
| [`102_fix_prompt_dedup`](MODS.md#102_fix_prompt_dedup-fold-duplicates-in-the-text-sent-to-the-llm) | Prompt dedup | Fold duplicates in the text sent to the LLM | - | Merged in main_023 |
| [`103_fix_eventlog_trim`](MODS.md#103_fix_eventlog_trim-trim-the-event-log-sent-to-the-llm) | Event log trim | Trim the event log sent to the LLM | - | Merged in main_024 |
| [`104_balance_area_bgm`](MODS.md#104_balance_area_bgm-even-out-the-bgm-of-new-areas) | Area BGM balance | Even out the BGM of new areas | 1 |  |
| [`105_fix_schema_compact`](MODS.md#105_fix_schema_compact-compress-the-schema-descriptions-sent-to-the-llm) | Schema compaction | Compress the schema descriptions sent to the LLM | - | Merged in 127_llm_response_speed |
| [`106_fix_battle_bgm_restore`](MODS.md#106_fix_battle_bgm_restore-fix-the-music-not-returning-after-battle) | Battle BGM restore | Fix the music not returning after battle | 1 | Merged in main_024 |
| [`107_fix_battle_flag_stuck`](MODS.md#107_fix_battle_flag_stuck-clear-the-in-progress-flags-left-after-battles-and-trades) | Battle and shop flag fix | Clear the "in progress" flags left after battles and trades | - |  |
| [`108_fix_shop_inventory_overflow`](MODS.md#108_fix_shop_inventory_overflow-fix-the-crash-when-opening-the-trade-screen) | Shop crash fix | Fix the crash when opening the trade screen | - | Merged in main_024 |
| [`109_fix_item_detail_autosize`](MODS.md#109_fix_item_detail_autosize-fix-item-descriptions-being-cut-off) | Item detail autosize | Fix item descriptions being cut off | 1 |  |
| [`110_fix_character_name_path`](MODS.md#110_fix_character_name_path-fix-npc-images-not-being-made-because-of-the-name) | Character name sanitize | Fix NPC images not being made because of the name | - | Merged in main_024 |
| [`111_llm_prompt_replace`](MODS.md#111_llm_prompt_replace-rewrite-the-instructions-sent-to-the-llm-with-replacement-rules) | Prompt replacement rules | Rewrite the instructions sent to the LLM with replacement rules | 3 |  |
| [`112_ui_text_spacing`](MODS.md#112_ui_text_spacing-tighten-text-spacing-that-is-too-wide) | Tighter text spacing | Tighten text spacing that is too wide | 2 |  |
| [`113_ui_text_expand`](MODS.md#113_ui_text_expand-expand-the-text-area-with-a-button) | Expandable text area | Expand the text area with a button | 10 |  |
| [`114_ui_input_focus`](MODS.md#114_ui_input_focus-return-focus-to-the-input-box-after-free-input) | Keep the input box focused | Return focus to the input box after free input | 3 |  |
| [`115_ui_item_list_fit`](MODS.md#115_ui_item_list_fit-fit-an-overflowing-item-list-inside-the-screen) | Fit the item list | Fit an overflowing item list inside the screen | 3 |  |
| [`116_ui_party_expand`](MODS.md#116_ui_party_expand-show-the-4th-and-later-party-members) | Show 4th party member | Show the 4th and later party members | 14 |  |
| [`117_message_text_integrity`](MODS.md#117_message_text_integrity-long-message-blank-fix) | Long message blank fix | Long message blank fix | 1 |  |
| [`118_batch_message_render`](MODS.md#118_batch_message_render-choose-how-text-appears-gradual--all-at-once-and-the-color-of-read-text) | Batch message rendering | Choose how text appears (gradual / all at once) and the color of read text | 4 |  |
| [`119_fix_crime_attribution`](MODS.md#119_fix_crime_attribution-fix-other-peoples-crimes-being-attributed-to-the-protagonist) | Crime attribution fix | Fix other people's crimes being attributed to the protagonist | - |  |
| [`120_fix_npc_name_collision`](MODS.md#120_fix_npc_name_collision-fix-duplicate-npc-names) | NPC name dedup | Fix duplicate NPC names | 5 |  |
| [`121_ui_character_sheet`](MODS.md#121_ui_character_sheet-wider-character-sheet) | Wider character sheet | Wider character sheet | 5 |  |
| [`122_ui_conversation_log`](MODS.md#122_ui_conversation_log-read-back-text-that-has-already-scrolled-by) | Conversation log viewer | Read back text that has already scrolled by | 11 |  |
| [`123_fix_new_character_level`](MODS.md#123_fix_new_character_level-new-character-level-fix) | New character level fix | New character level fix | 1 | Merged in main_025 |
| [`124_ui_craft_window_fit`](MODS.md#124_ui_craft_window_fit-fix-overlapping-frames-on-the-crafting-screen) | Unstack the craft window | Fix overlapping frames on the crafting screen | 3 |  |
| [`125_balance_charisma_impression`](MODS.md#125_balance_charisma_impression-first-impression-balance) | First impression balance | First impression balance | 3 |  |
| [`127_llm_response_speed`](MODS.md#127_llm_response_speed-local-llm-speedup) | Local LLM speedup | Local LLM speedup | 6 |  |
| [`128_item_image_variety`](MODS.md#128_item_image_variety-spread-item-image-choices-across-similar-candidates-add-pictures-for-weapons-armor-clothing-and-consumables-the-stock-art-lacks-and-show-stock-pictures-as-redrawn-versions) | Item image expansion | Spread item image choices across similar candidates, add pictures for weapons, armor, clothing and consumables the stock art lacks, and show stock pictures as redrawn versions | 77 |  |
| [`129_balance_item_price`](MODS.md#129_balance_item_price-reprice-items) | Item price rebalance | Reprice items | 19 |  |
| [`130_currency_unit`](MODS.md#130_currency_unit-change-the-currency-name-and-the-way-money-is-displayed) | Change the currency format | Change the currency name and the way money is displayed | 4 |  |
| [`131_sharp_portrait`](MODS.md#131_sharp_portrait-sharper-generated-images) | Sharper generated images | Sharper generated images | 10 |  |
| [`132_npc_variety`](MODS.md#132_npc_variety-npc-variety) | NPC variety | NPC variety | 17 |  |
| [`133_ui_area_difficulty`](MODS.md#133_ui_area_difficulty-show-the-recommended-level-band-on-destinations) | Show the level band of each destination | Show the recommended level band on destinations | 9 |  |
| [`134_balance_item_effects`](MODS.md#134_balance_item_effects-rebuild-item-effects-per-category-and-use-items-on-companions) | Item effect rebalance, usable on companions | Rebuild item effects per category, and use items on companions | 21 |  |
| [`135_fix_inn_button_order`](MODS.md#135_fix_inn_button_order-inn-choice-order) | Inn choice order | Inn choice order | - |  |
| [`136_cloud_model_override`](MODS.md#136_cloud_model_override-override-the-cloud-model) | Cloud model override | Override the cloud model | 14 |  |
| [`137_fix_npc_skill_uses`](MODS.md#137_fix_npc_skill_uses-npc-skill-uses-fix) | NPC skill uses fix | NPC skill uses fix | - |  |
| [`138_fix_character_image_refresh`](MODS.md#138_fix_character_image_refresh-instant-portrait-refresh) | Instant portrait refresh | Instant portrait refresh | - |  |
| [`139_fix_quest_generation_runaway`](MODS.md#139_fix_quest_generation_runaway-quest-generation-runaway-fix) | Quest generation runaway fix | Quest generation runaway fix | 1 |  |
| [`140_fix_busy_dots_speed`](MODS.md#140_fix_busy_dots_speed-waiting-dots-speed-fix) | Waiting dots speed fix | Waiting dots speed fix | - | Merged in 152_fix_small_bugs |
| [`141_ui_free_input_echo`](MODS.md#141_ui_free_input_echo-free-input-echo) | Free input echo | Free input echo | - |  |
| [`142_balance_quest_stamina`](MODS.md#142_balance_quest_stamina-quest-stamina-balance) | Quest stamina balance | Quest stamina balance | 7 |  |
| [`143_fix_random_character`](MODS.md#143_fix_random_character-world-aware-random-characters) | World-aware random characters | World-aware random characters | 6 |  |
| [`144_fix_hardcoded_worldview`](MODS.md#144_fix_hardcoded_worldview-hardcoded-worldview-removal) | Hardcoded worldview removal | Hardcoded worldview removal | 6 |  |
| [`145_fix_world_overview`](MODS.md#145_fix_world_overview-keep-your-world-overview) | Keep your world overview | Keep your world overview | 1 |  |
| [`146_fix_save_only_entities`](MODS.md#146_fix_save_only_entities-save-only-entity-fix) | Save-only entity fix | Save-only entity fix | 1 |  |
| [`147_fix_party_flee`](MODS.md#147_fix_party_flee-party-flee) | Party flee | Party flee | - |  |
| [`148_fix_enemy_panel_crash`](MODS.md#148_fix_enemy_panel_crash-enemy-panel-crash-fix) | Enemy panel crash fix | Enemy panel crash fix | - | Merged in 152_fix_small_bugs |
| [`149_fix_injury_after_load`](MODS.md#149_fix_injury_after_load-injury-after-load-fix) | Injury after load fix | Injury after load fix | - | Merged in 152_fix_small_bugs |
| [`150_fix_companion_relationship`](MODS.md#150_fix_companion_relationship-companion-join-fix) | Companion join fix | Companion join fix | - |  |
| [`151_fix_language_gaps`](MODS.md#151_fix_language_gaps-fixes-for-errors-and-missing-text-in-translated-displays) | Fixes for errors and missing text in translated displays | Fixes for errors and missing text in translated displays | - |  |
| [`152_fix_small_bugs`](MODS.md#152_fix_small_bugs-small-bug-fixes) | Small bug fixes | Small bug fixes | - |  |
| [`153_fix_prompt_errors`](MODS.md#153_fix_prompt_errors-prompt-error-fixes) | Prompt error fixes | Prompt error fixes | - |  |
| [`406_user_role_fix`](MODS.md#406_user_role_fix-prevent-requests-with-no-user-role-from-going-unanswered-or-being-refused-with-gemini-and-claude-on-cloud-apis) | User Role Fix (Gemini / Claude) | Prevent requests with no user role from going unanswered or being refused with Gemini and Claude on cloud APIs | - | Merged in 136_cloud_model_override |
| [`409_fix_crafted_item_type`](MODS.md#409_fix_crafted_item_type-make-food-drink-and-medicine-that-lack-consume-on-right-click-usable) | Food and medicine that lack Consume become usable | Make food, drink and medicine that lack "Consume" on right-click usable | 1 |  |
| [`412_miniboss_before_boss`](MODS.md#412_miniboss_before_boss-remaining-minibosses-are-fought-before-the-quests-final-boss) | Remaining minibosses are fought before the quest's final boss | Remaining minibosses are fought before the quest's final boss | - |  |

---

## Features (70)

Adds gameplay the game did not have.

| Folder | Name in the window | What it does | Settings | State |
|---|---|---|---|---|
| [`300_event_facility_arrival`](MODS.md#300_event_facility_arrival-npcs-start-conversations-at-facilities) | NPC greets on arrival | NPCs start conversations at facilities | 13 |  |
| [`301_quest_from_conversation`](MODS.md#301_quest_from_conversation-take-quests-from-a-conversation) | Quests from conversation | Take quests from a conversation | 11 |  |
| [`302_leave_party_in_conversation`](MODS.md#302_leave_party_in_conversation-part-ways-with-party-members-in-conversation) | Part ways in conversation | Part ways with party members in conversation | 1 | Merged in 348_party_departure |
| [`303_quest_end_party_to_guild`](MODS.md#303_quest_end_party_to_guild-leave-disbanded-party-members-at-the-towns-guild) | Disband at local guild | Leave disbanded party members at the town's guild | 2 | Merged in 348_party_departure |
| [`304_quest_end_keep_party`](MODS.md#304_quest_end_keep_party-do-not-disband-the-party-when-a-quest-is-cleared) | Keep party after quest | Do not disband the party when a quest is cleared | 2 | Merged in 348_party_departure |
| [`306_party_train_exp`](MODS.md#306_party_train_exp-party-members-grow-from-inn-training-too) | Party trains too | Party members grow from inn training too | 6 |  |
| [`307_area_move_dungeon`](MODS.md#307_area_move_dungeon-add-a-third-way-to-travel-take-the-dangerous-road) | Travel the dangerous road | Add a third way to travel, "Take the dangerous road" | 8 |  |
| [`308_battle_damage_display`](MODS.md#308_battle_damage_display-battle-damage-display) | Battle damage numbers | Battle damage display | 8 |  |
| [`309_office_pardon`](MODS.md#309_office_pardon-pay-a-fine-at-the-town-office-to-clear-your-bounty) | Pay off your bounty | Pay a fine at the town office to clear your bounty | 4 | Merged in 336_crime_overhaul |
| [`311_npc_profile_memory`](MODS.md#311_npc_profile_memory-npcs-remember-the-content-of-conversations) | NPC conversation memory | NPCs remember the content of conversations | 5 |  |
| [`312_shop_restock`](MODS.md#312_shop_restock-update-shop-stock-as-days-pass) | Shop restock | Update shop stock as days pass | 4 |  |
| [`313_event_ability_check`](MODS.md#313_event_ability_check-make-ability-scores-count-in-action-success-checks) | Ability scores in action rolls | Make ability scores count in action success checks | 9 |  |
| [`314_area_move_custom`](MODS.md#314_area_move_custom-change-the-days-fare-and-wording-of-area-travel) | Customize area travel | Change the days, fare, and wording of area travel | 16 |  |
| [`315_vacation_custom`](MODS.md#315_vacation_custom-change-the-length-of-inn-stays-the-rooms-and-the-room-prices) | Customize inn stays | Change the length of inn stays, the rooms, and the room prices | 14 |  |
| [`316_bounty_hunter`](MODS.md#316_bounty_hunter-bounty-hunters-come-when-you-are-wanted) | Bounty hunters | Bounty hunters come when you are wanted | 17 | Merged in 336_crime_overhaul |
| [`317_reputation`](MODS.md#317_reputation-reputation-and-epithets) | Reputation and epithets | Reputation and epithets | 11 |  |
| [`318_area_difficulty_growth`](MODS.md#318_area_difficulty_growth-set-a-quest-difficulty-range-per-town-and-raise-it-with-each-clear) | Quest difficulty per town, growing with clears | Set a quest difficulty range per town and raise it with each clear | 8 |  |
| [`319_battle_tactics`](MODS.md#319_battle_tactics-turn-battle-into-a-multi-turn-contest) | Battle rebalance | Turn battle into a multi-turn contest | 18 |  |
| [`320_guild_adventurer_recruit`](MODS.md#320_guild_adventurer_recruit-replenish-adventurers-at-the-guild) | Guild adventurer recruiting | Replenish adventurers at the guild | 2 |  |
| [`321_area_chronicle`](MODS.md#321_area_chronicle-update-the-areas-situation-the-guide-text-changes-when-a-quest-is-cleared) | Area chronicle | Update the area's situation (the guide text changes when a quest is cleared) | 3 |  |
| [`322_battle_bgm`](MODS.md#322_battle_bgm-choose-and-play-battle-bgm-from-tracks-you-place) | Battle BGM playlist | Choose and play battle BGM from tracks you place | 2 |  |
| [`323_npc_carryover`](MODS.md#323_npc_carryover-bring-npcs-from-another-world) | NPC carryover between worlds | Bring NPCs from another world | 4 |  |
| [`324_place_bgm`](MODS.md#324_place_bgm-choose-and-play-facility-and-land-bgm-from-tracks-you-place) | Place BGM playlist | Choose and play facility and land BGM from tracks you place | 4 |  |
| [`325_road_opening`](MODS.md#325_road_opening-open-new-roads-connecting-towns) | Open new roads between towns | Open new roads connecting towns | 18 |  |
| [`326_npc_travel`](MODS.md#326_npc_travel-npcs-travel-between-towns) | NPC travel | NPCs travel between towns | 15 |  |
| [`327_inn_quality`](MODS.md#327_inn_quality-room-class-and-the-effects-of-being-an-inn-regular) | Perks for pricier inn rooms | Room class and the effects of being an inn regular | 13 |  |
| [`328_quest_from_world`](MODS.md#328_quest_from_world-generate-quests-from-the-world-overview) | World-based quests generator | Generate quests from the world overview | 2 |  |
| [`329_area_move_with_party`](MODS.md#329_area_move_with_party-hired-companions-no-longer-refuse-to-travel-between-areas) | Hired companions no longer refuse to travel between areas | Hired companions no longer refuse to travel between areas | - |  |
| [`330_real_estate`](MODS.md#330_real_estate-rent-or-buy-a-house) | Rent or buy a house | Rent or buy a house | 11 |  |
| [`331_facility_investment`](MODS.md#331_facility_investment-build-a-facility-in-town-you-fund-it) | Build a facility in town (you fund it) | Build a facility in town (you fund it) | 23 |  |
| [`332_training_custom`](MODS.md#332_training_custom-change-the-training-halls-fee-the-amount-of-training-the-length-of-one-step-and-whether-you-can-retrain) | Customize the training hall | Change the training hall's fee, the amount of training, the length of one step, and whether you can retrain | 13 |  |
| [`333_equipment_slots`](MODS.md#333_equipment_slots-add-equipment-slots-to-the-inventory) | Add equipment slots to the inventory | Add equipment slots to the inventory | 4 |  |
| [`334_colosseum_custom`](MODS.md#334_colosseum_custom-set-the-arena-opponents-strength-and-the-prize-money) | Customize the colosseum | Set the arena opponents' strength and the prize money | 13 |  |
| [`335_player_portrait_regenerate`](MODS.md#335_player_portrait_regenerate-redraw-the-protagonists-portrait-from-the-character-sheet) | Redraw the player's portrait from the character sheet | Redraw the protagonist's portrait from the character sheet | - |  |
| [`336_crime_overhaul`](MODS.md#336_crime_overhaul-crime-overhaul) | Crime overhaul | Crime overhaul | 119 |  |
| [`337_conversation_affinity`](MODS.md#337_conversation_affinity-affinity-changes-through-conversation) | Affinity from conversation | Affinity changes through conversation | 5 |  |
| [`338_town_incidents`](MODS.md#338_town_incidents-troubles-such-as-bandits-and-plagues-and-good-events-such-as-festivals-and-bountiful-harvests-occur-in-towns-and-change-day-by-day) | Town incidents | Troubles such as bandits and plagues, and good events such as festivals and bountiful harvests, occur in towns and change day by day | 20 |  |
| [`339_town_factions`](MODS.md#339_town_factions-how-the-protagonist-is-regarded-changes-per-faction-and-shows-in-that-factions-npcs-attitudes) | Town factions | How the protagonist is regarded changes per faction, and shows in that faction's NPCs' attitudes | 28 |  |
| [`340_shop_lineup`](MODS.md#340_shop_lineup-trade-at-inns-and-blacksmiths-and-give-each-shop-type-its-own-lineup) | Trade at inns and blacksmiths, and give each shop type its own lineup | Trade at inns and blacksmiths, and give each shop type its own lineup | 1 |  |
| [`341_shopkeeper_attitude`](MODS.md#341_shopkeeper_attitude-shopkeepers-price-by-personality-and-how-they-feel-about-you) | Shopkeepers price by personality and how they feel about you | Shopkeepers price by personality and how they feel about you | 6 |  |
| [`342_attack_animations`](MODS.md#342_attack_animations-attack-animations-match-the-weapon-and-element) | Attack animations match the weapon and element | Attack animations match the weapon and element | 1 |  |
| [`343_stable_diffusion`](MODS.md#343_stable_diffusion-override-stable-diffusion-resolution-sampler-model-and-prompts) | Override Stable Diffusion resolution, sampler, model and prompts | Override Stable Diffusion resolution, sampler, model and prompts | 63 |  |
| [`344_quest_return_days`](MODS.md#344_quest_return_days-days-pass-when-you-return-from-a-quest) | Days pass when you return from a quest | Days pass when you return from a quest | 2 |  |
| [`345_date_display`](MODS.md#345_date_display-show-the-date-under-your-location) | Show the date under your location | Show the date under your location | 3 |  |
| [`346_player_trait_effects`](MODS.md#346_player_trait_effects-make-the-players-traits-work-on-ability-scores-battle-and-shop-prices) | Make the player's traits work on ability scores, battle and shop prices | Make the player's traits work on ability scores, battle and shop prices | 8 |  |
| [`347_conversation_expressions`](MODS.md#347_conversation_expressions-the-conversation-partners-expression-changes-with-what-they-say) | The conversation partner's expression changes with what they say | The conversation partner's expression changes with what they say | - |  |
| [`348_party_departure`](MODS.md#348_party_departure-party-stays-after-quests-part-ways-in-conversation) | Party stays after quests; part ways in conversation | Party stays after quests; part ways in conversation | 6 |  |
| [`349_labor_overhaul`](MODS.md#349_labor_overhaul-jobs-incidents-and-tenure-for-labor) | Jobs, incidents and seniority for labour | Jobs, incidents and tenure for labor | 66 |  |
| [`350_body_augmentation`](MODS.md#350_body_augmentation-body-augmentation-build-materials-into-your-body) | Body augmentation: build materials into your body | Body augmentation: build materials into your body | 16 |  |
| [`351_blacksmith_overhaul`](MODS.md#351_blacksmith_overhaul-blacksmith-overhaul) | Blacksmith overhaul | Blacksmith overhaul | 10 |  |
| [`352_craft_overhaul`](MODS.md#352_craft_overhaul-craft-overhaul) | Craft overhaul | Craft overhaul | 4 |  |
| [`353_unarmed_combat`](MODS.md#353_unarmed_combat-unarmed-combat-expansion) | Unarmed combat expansion | Unarmed combat expansion | 2 |  |
| [`354_rival_adventurer`](MODS.md#354_rival_adventurer-rival-adventurer) | Rival adventurer | Rival adventurer | 59 |  |
| [`355_trade_overhaul`](MODS.md#355_trade_overhaul-trade-overhaul) | Trade overhaul | Trade overhaul | 4 |  |
| [`356_quest_board`](MODS.md#356_quest_board-quest-board-overhaul) | Quest board overhaul | Quest board overhaul | 2 |  |
| [`357_world_map`](MODS.md#357_world_map-world-map) | World map | World map | - |  |
| [`358_personal_requests`](MODS.md#358_personal_requests-people-you-know-ask-you-for-personal-help) | People you know ask you for personal help | People you know ask you for personal help | 1 |  |
| [`359_side_stories`](MODS.md#359_side_stories-play-side-stories-told-over-five-chapters) | Play side stories told over five chapters | Play side stories told over five chapters | - |  |
| [`401_battle_character_context`](MODS.md#401_battle_character_context-show-the-battle-referee-your-companions-characters-and-equipment) | Battle character context | Show the battle referee your companions' characters and equipment | - |  |
| [`402_party_inventory_transfer`](MODS.md#402_party_inventory_transfer-transfer-items-with-your-companions) | Party Member Item Transfer | Transfer items with your companions | - |  |
| [`403_npc_social_memory`](MODS.md#403_npc_social_memory-npcs-recognize-each-other-and-remember-their-relationships) | NPC social memory | NPCs recognize each other and remember their relationships | 5 |  |
| [`404_party_talk`](MODS.md#404_party_talk-talk-with-the-whole-party) | Party Talk | Talk with the whole party | 7 |  |
| [`405_regional_economy`](MODS.md#405_regional_economy-supply-and-demand-markers-and-specialties-for-each-town) | Regional economy profile | Supply and demand, markers and specialties for each town | 11 |  |
| [`407_npc_starting_equipment`](MODS.md#407_npc_starting_equipment-give-an-npc-who-joins-the-party-starting-equipment-just-once) | NPC starting equipment | Give an NPC who joins the party starting equipment, just once | - |  |
| [`408_visual_changes_based_on_equipment`](MODS.md#408_visual_changes_based_on_equipment-redrawing-a-portrait-adds-the-look-of-the-equipment) | Portrait changes from equipment | Redrawing a portrait adds the look of the equipment | 1 |  |
| [`410_weapon_skill_chance`](MODS.md#410_weapon_skill_chance-weapons-sometimes-carry-a-skill) | Weapons sometimes carry a skill | Weapons sometimes carry a skill | 13 |  |
| [`411_equipment_bonuses`](MODS.md#411_equipment_bonuses-high-quality-gear-grants-ability-bonuses-and-weapon-and-armor-effects) | High-quality gear grants ability bonuses and weapon and armor effects | High-quality gear grants ability bonuses and weapon and armor effects | 48 |  |
| [`413_quest_outfit_portraits`](MODS.md#413_quest_outfit_portraits-characters-wear-the-battle-outfit-pictures-you-prepared-during-quests-and-battles) | Characters wear the battle outfit pictures you prepared during quests and battles | Characters wear the battle outfit pictures you prepared during quests and battles | - |  |
| [`414_quest_dungeon_route`](MODS.md#414_quest_dungeon_route-quest-locations-are-visited-in-order-and-the-final-boss-waits-at-the-last-one) | Quest locations are visited in order and the final boss waits at the last one | Quest locations are visited in order and the final boss waits at the last one | 1 |  |
| [`415_party_status_outfits`](MODS.md#415_party_status_outfits-adds-a-companion-status-screen-lets-you-watch-companions-unnoticed-and-change-your-partys-outfits) | Adds a companion status screen, lets you watch companions unnoticed and change your party's outfits | Adds a companion status screen, lets you watch companions unnoticed and change your party's outfits | 6 |  |

---

## Probes (52)

Does not change the game. Only leaves logs in `out\`. Loaded only in debug mode.

| Folder | What it measures |
|---|---|
| `200_probe_bug_sites` | Measures unresolved crash sites every time, not only on failure |
| `201_probe_missing_attr` | Identifies the places that read the missing attribute of `FreeInputStart` |
| `202_probe_summarizers` | Measures the arguments of summarizers and facilitators to trace the source of the empty `Literal[]` |
| `203_probe_create_model` | Detects an empty `Literal[]` at the moment a pydantic model is created, and records it back to the caller |
| `204_probe_prompt_bloat` | Measures three prompt-bloat behaviors (EVENTLOG / DEDUP / sidecar launch), and for each local LLM request the prompt and output token counts and context length overflow |
| `205_probe_player_events` | Identifies where to insert events triggered by the player's actions |
| `206_probe_quest_flow` | Identifies the path by which quests are accepted and how choice buttons are registered |
| `207_probe_battle_bgm` | Monitors the calls that play and stop BGM and the number of playing mixers (of which, the number of music tracks), to watch whether the battle BGM fix has regressed |
| `208_probe_item_detail` | Monitors the opacity going up and down on the item description box and measures why it remains after closing (dimensions are recorded only for the first few items) |
| `209_probe_free_facility` | Records the inside of the scene description engine (steps, the scope of flags, where programs come from) and measures whether MODs can use it |
| `210_probe_character_state` | Identifies the flag for an NPC's death, counts who refers to that NPC, and measures whether the NPC can be safely removed with the flag alone |
| `211_probe_text_speed` | Measures the per-character interval of the story text, `app.text_speed`, the frame rate, and the cost of rebuilding the label's texture |
| `212_probe_character_sheet` | Records the actual size and assembly of the player's character sheet and confirms where the values that can be placed on it (lawfulness, skills, traits) are |
| `213_probe_npc_memory` | Measures what the game itself remembers for each NPC (`memory`, `life_log`, `relationship`, `knowledge`), how that is put into the conversation prompt, and the amount of duplication inside the prompt (including the part injected by `311_`) |
| `214_probe_new_character` | Investigates the path by which a newly created character starts at level 60 with 0 experience |
| `215_probe_event_roll` | Records the success judgments of mini-events during quests |
| `216_probe_llm_overlap` | Counts multiple sending of LLM requests inside the process (how much the queue waiting caused by `--parallel 1` of `127_` happens in real play) |
| `217_probe_area_move` | Records the unmeasured parts of area travel: the wording during carriage travel, the number of days by carriage (the actual value against 90 on foot), the timing of collecting the carriage fare (whether money moves during the travel), and the behavior when you hold less than the fare |
| `218_probe_vacation` | Records the unmeasured parts of inn stays: the timing of collecting the inn fee (whether money moves before and after `VacationStartManager.execute`), the actual value of a room's `quality`, and how `period_months` (the number of months in `宿泊する(3ヵ月)`) is decided |
| `219_probe_crash_log` | Monitors for regressions that break the game's own crash record |
| `220_probe_bounty_hunter` | Groundwork for writing a MOD (`316_`) that sends pursuers according to the lawfulness |
| `221_probe_item_level` | Records who decides the level of an item |
| `222_probe_battle_mechanics` | Records how the numbers in battle are made |
| `223_probe_party_equipment` | Observes the game's item popup and the entry points of `ItemEquipManager` / `ItemUnequipManager`, and measures whose `equipments` the game without MODs actually rewrites |
| `224_probe_npc_carryover` | Measures from which point of loading NPCs can be put into the world |
| `225_probe_area_quest_difficulty` | Records who decides quest difficulty and how, when a town is visited for the first time |
| `226_probe_item_consume` | Records what affects whom and by how much when a healing item is used |
| `227_probe_shop_stock` | Records where an item you bought returns to the shop shelf |
| `228_probe_area_move_reject` | Records what about a party member the area-move refusal (`area_move_rejector`) reads to decide |
| `229_probe_mod_npc` | Runs the loader's `modnpc` (NPCs held only by a MOD, and overlays on regular NPCs) through the real game |
| `230_probe_image_generation` | Records the backend and the exit of image generation |
| `231_probe_training` | Records the calendar of training at facilities |
| `232_probe_facility_choices` | Measures why `Leave` (`出る`) comes first only at inns |
| `233_probe_colosseum` | Records colosseum matches |
| `234_probe_busy_display` | Records the waiting display (the "…" in the choice frame) |
| `235_probe_sound_effects` | Records sound effects |
| `236_probe_enemy_stats` | Records where the strength of enemies and allies comes from |
| `237_probe_affinity` | Records when and by how much an NPC's affinity toward the player (`relationship.player.affinity`) changes |
| `238_probe_prison` | Records the flow of arrest, trial, imprisonment, and release |
| `239_probe_game_flags` | Records the game's seven "in the middle of ..." flags (`in_battle` / `in_boss_battle` / `in_colosseum_battle` / `in_conversation` / `in_free_input` / `in_action_in_conversation` / `in_shopping`) |
| `240_probe_stamina` | Every time the stamina (`physical_integrity` / `max_physical_integrity`) or the fatigue flag (`exhausted`) of the protagonist or a party member changes, it records the caller chain and whether a quest or battle is in progress |
| `241_probe_world_bulk` | During bulk world generation (main_026, World -> Bulk generation), records the number of remaining jobs per job type and the time of each job, split into time spent drawing images (GPU), CPU, and waiting (mainly the LLM) |
| `242_probe_world_reads` | Records the places where the game pulled the raw world data during play (`app.world_dict`, the contents of `world_data.json`), by calling function and line, call chain, the scene and thread where it was first seen, and the count afterwards |
| `243_probe_value_curves` | Records how the game's functions that build numbers from difficulty and item value behave above 76 |
| `244_probe_ability_reads` | Records where the game reads ability scores and when it rebuilds the values derived from them (attack, magic power, defense, max HP) |
| `245_probe_shop_negotiation` | Records where the agreed price is written on an item and how long it stays when the player haggles on the shop trade screen |
| `246_probe_charamake_traits` | Records where the character creation screen keeps traits and what the trait window is made of |
| `247_probe_labor` | Records the flow of labor at the town office and illegal labor at the underground office |
| `248_probe_medical` | Records what happens when treatment is received at a medical facility |
| `249_probe_reinforcement` | Records what happens when equipment is reinforced at a blacksmith |
| `250_probe_craft` | Records what happens when crafting |
| `251_probe_language` | Records what language of text reaches MOD hooks |

---

## MODs received from other authors

The 20 MODs bundled here that were contributed by outside MOD authors.

They cannot be counted by number band.
Contributions now go into the band for their origin (`4xx`),
but those taken in before that band existed sit in the band for their kind,
and renumbering them would lose players' `state\` data and settings, so they have not been moved.
What is counted is `author` in `mod.json`, and this table is built from it too.

Who holds the rights is in [NOTICE](../../NOTICE).
If a contributor is listed here but not in NOTICE, `tools/check_mods.py` stops.

| Folder | Contributed by | How it was taken in |
|---|---|---|
| [`117_message_text_integrity`](MODS.md#117_message_text_integrity-long-message-blank-fix) | yoshinari/tomotomo-y | Taken in as is |
| [`118_batch_message_render`](MODS.md#118_batch_message_render-choose-how-text-appears-gradual--all-at-once-and-the-color-of-read-text) | yoshinari/tomotomo-y | Finished jointly with the contributor |
| [`119_fix_crime_attribution`](MODS.md#119_fix_crime_attribution-fix-other-peoples-crimes-being-attributed-to-the-protagonist) | yoshinari/tomotomo-y | Taken in as is |
| `223_probe_party_equipment` | MoririnJP | Taken in as is |
| [`311_npc_profile_memory`](MODS.md#311_npc_profile_memory-npcs-remember-the-content-of-conversations) | yoshinari/tomotomo-y | Finished jointly with the contributor |
| [`401_battle_character_context`](MODS.md#401_battle_character_context-show-the-battle-referee-your-companions-characters-and-equipment) | MoririnJP | Taken in as is |
| [`402_party_inventory_transfer`](MODS.md#402_party_inventory_transfer-transfer-items-with-your-companions) | MoririnJP | Taken in as is |
| [`403_npc_social_memory`](MODS.md#403_npc_social_memory-npcs-recognize-each-other-and-remember-their-relationships) | MoririnJP | Taken in as is |
| [`404_party_talk`](MODS.md#404_party_talk-talk-with-the-whole-party) | MoririnJP | Finished jointly with the contributor |
| [`405_regional_economy`](MODS.md#405_regional_economy-supply-and-demand-markers-and-specialties-for-each-town) | MoririnJP | Finished jointly with the contributor |
| [`406_user_role_fix`](MODS.md#406_user_role_fix-prevent-requests-with-no-user-role-from-going-unanswered-or-being-refused-with-gemini-and-claude-on-cloud-apis) | MoririnJP | Finished jointly with the contributor |
| [`407_npc_starting_equipment`](MODS.md#407_npc_starting_equipment-give-an-npc-who-joins-the-party-starting-equipment-just-once) | MoririnJP | Taken in as is |
| [`408_visual_changes_based_on_equipment`](MODS.md#408_visual_changes_based_on_equipment-redrawing-a-portrait-adds-the-look-of-the-equipment) | MoririnJP | Taken in as is |
| [`409_fix_crafted_item_type`](MODS.md#409_fix_crafted_item_type-make-food-drink-and-medicine-that-lack-consume-on-right-click-usable) | わさの | Finished jointly with the contributor |
| [`410_weapon_skill_chance`](MODS.md#410_weapon_skill_chance-weapons-sometimes-carry-a-skill) | わさの | Finished jointly with the contributor |
| [`411_equipment_bonuses`](MODS.md#411_equipment_bonuses-high-quality-gear-grants-ability-bonuses-and-weapon-and-armor-effects) | わさの | Finished jointly with the contributor |
| [`412_miniboss_before_boss`](MODS.md#412_miniboss_before_boss-remaining-minibosses-are-fought-before-the-quests-final-boss) | ANDO SUMMER | Finished jointly with the contributor |
| [`413_quest_outfit_portraits`](MODS.md#413_quest_outfit_portraits-characters-wear-the-battle-outfit-pictures-you-prepared-during-quests-and-battles) | ANDO SUMMER | Finished jointly with the contributor |
| [`414_quest_dungeon_route`](MODS.md#414_quest_dungeon_route-quest-locations-are-visited-in-order-and-the-final-boss-waits-at-the-last-one) | ANDO SUMMER | Finished jointly with the contributor |
| [`415_party_status_outfits`](MODS.md#415_party_status_outfits-adds-a-companion-status-screen-lets-you-watch-companions-unnoticed-and-change-your-partys-outfits) | サ行 | Finished jointly with the contributor |

---

## MODs with accepted proposals

The 5 MODs that are our own work but took in part of their features from an outside proposal (PR).
They are kept apart from "MODs received from other authors" above (their origin differs).

Who holds the rights is in [NOTICE](../../NOTICE).

| Folder | Proposed by |
|---|---|
| [`130_currency_unit`](MODS.md#130_currency_unit-change-the-currency-name-and-the-way-money-is-displayed) | MoririnJP |
| [`136_cloud_model_override`](MODS.md#136_cloud_model_override-override-the-cloud-model) | MoririnJP |
| [`314_area_move_custom`](MODS.md#314_area_move_custom-change-the-days-fare-and-wording-of-area-travel) | MoririnJP |
| [`322_battle_bgm`](MODS.md#322_battle_bgm-choose-and-play-battle-bgm-from-tracks-you-place) | ANDO SUMMER |
| [`335_player_portrait_regenerate`](MODS.md#335_player_portrait_regenerate-redraw-the-protagonists-portrait-from-the-character-sheet) | MoririnJP |
