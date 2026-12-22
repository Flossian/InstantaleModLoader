# Implementation examples

First check the way of writing that `check_mods.py` requires ([§3.1](mod-basics.md)) and the loader's shared modules ([§3.2.3](shared-code.md)), then look here for what those cannot do.
The numbers are the leading part of the folder names under `runtime\mods\`.

## 7.1 How to fix (how to apply a patch)

Where to fix:

| Technique | MOD to read |
|---|---|
| Fix it just by calling the game's own function. In a route that lacks processing the normal route runs, run the same processing | `101_` / `107_` / `108_` |
| Fix one entry function so that all later processing that uses its value agrees | `110_` (corrects the name in `Character.__init__`) |
| Fix the raw data before the object is built from it. Use this when fixing only the object is undone by saving | `120_` (fixes `character_value` of `generate_character` before `orig`, and rewrites every dict that has the id as a key) |
| Take the value the game decided as the minimum, and widen only by what is lacking | `109_` (the height and width of the item detail box) |
| Before ignoring an exception, log the values and types of the arguments | `100_` (logs them, then returns `None`. It does not re-raise) |

What to fix, and on what condition:

| Technique | MOD to read |
|---|---|
| Decide what may be fixed by the list in the raw data | `120_` (only characters whose id is in `npcs`. Enemies, monsters, and the player are excluded) |
| Use a condition under which the fix is no longer applied once the game itself is fixed | `123_` (the condition is "only the level contradicts the other values", not "it is a new start") |
| Change the game's stages without writing the game's wording in the MOD | `125_` (at the first call it passes every input to the original function, and obtains and caches the order of the stages. After that it works by rank, so it does not depend on the display language) |
| Get a character that is not in the arguments by hooking the manager of that process | `125_` (see the notes below) |

Quality and variation of generated results:

| Technique | MOD to read |
|---|---|
| Stop generating with the LLM and choose from a prepared table. The table decides the quality | `120_` (NPC names) |
| Convert variations in LLM output to a normalized key before comparing | `120_` (compares by the reading, with spelling variations and modifiers removed) |

Notes on getting a character that is not in the arguments:

- Walking back through frames to find the character does not work. The `f_locals` of a running frame is empty ([§6.3](../TECH.md#63-measuring-and-observing)).
- Hook both of the paired processes, such as the start and the end of a conversation, to get the character, and hold it per thread only while that process is running. If only one of them is hooked, the difference you applied is overwritten by the other's recalculation.
- Use only ids that can be found in the world's list of characters (`world.characters`). If you use something like a conversation's serial number as the key, the value changes with every conversation.

## 7.2 Prompts and the LLM

Rewriting prompts:

| Technique | MOD to read |
|---|---|
| Rewrite the arguments of the function that builds the prompt. Do not change the format of the output | `103_` |
| Add background information to quest generation (`quest_generation`. [§3.3.30](quests.md#3330-adding-instructions-to-quest-generation-and-replacing-the-difficulty-quest_generation)) | `301_` (passes the transcript of the conversation) |
| Evaluate the condition on all messages joined together, and rewrite message by message | `111_` (matches even a prompt whose anchors are split between system and user) |
| Provide a file of rules edited by hand, and check it for changes and reload it at every request | `111_` (detects changes by modification time and size. While it cannot be loaded, the previous rules are used) |

Calling the LLM and using the response:

| Technique | MOD to read |
|---|---|
| Call the LLM under the MOD's own manager name. The records go to a separate folder under `output_data/` ([§5.3](llm.md#53-the-shared-llm-module-llm)) | `313_` |
| Change the result by changing the input value, without analyzing the game's formula | `313_` (changes `credibility` before the judgment. The probability increases monotonically with `credibility`) |
| Read back after assigning to confirm that the value took effect | `313_` (if a fractional value does not take effect, rounds to an integer and assigns again) |

Reducing time-consuming generation:

| Technique | MOD to read |
|---|---|
| Generate on another thread only when the hash of the input data changes, and only add the already generated string in the hook | `317_` |
| Do not include a value that changes with time in the hash. With the days of stay in it, it regenerates every day | `317_` |
| Distinguish "the response could not be read" from "read, but the content is empty". For the former, do not save the hash and regenerate at the next opportunity; for the latter, save the hash and do not regenerate | `317_` |
| In two-stage generation, pass only the first stage's output to the second | `317_` (generates one epithet for the world from the reputation text of each area) |

Adjusting generated text:

| Technique | MOD to read |
|---|---|
| Write in the prompt that the same response as before should be returned if there is no information that gives a reason to change it. This covers cases missed by the condition for regenerating | `317_` |
| When a prohibition makes another field come back empty too, write one line of exception and also check in code | `317_` (VERIFICATION_LOG.md [§2.63](../../verification/2.63.md)) |
| Vary the length each time. Choose the target number of characters at random and write "about N characters", and write the upper limit separately | `317_` |
| Write wording used in any world with only relationships between people, events, and differences in standing | `132_` (the source text for backstories) |

In wording used in any world, do not write creatures, terrain, weather, kinds of buildings, job titles, institutions, or technology.
After writing it, send it to the LLM in a world set in space and in a post-apocalyptic world to check.
Adventurers, guilds, and mercenaries may be used on the premise that every world has them.

## 7.3 UI, choices and conversation

Choices and conversation:

| Technique | MOD to read |
|---|---|
| Add a button to the choices and run the MOD's processing when it is pressed (`choices`. [§3.3.14](choices.md)) | `301_` |
| Start the game's own screen or conversation from a MOD | `300_` (`ConversationStartManager`) / `301_` (`DisplayQuestChoice`) |
| Copy the `args` of the game's button to call the same processing, without guessing the possible values of the argument | `307_` (the `mode` of `AreaMoveManager`) |
| End the conversation with the game's own end processing before moving on (`ui.Screen.end_conversation`) | `301_` / `348_` (`farewell.py`) |
| Keep the waiting indicator until the next screen is shown, so that intermediate screens are not visible (`busy_off(app, restore=False)`) | `307_` |
| Wait until the game's processing finishes, then run (`ui.Screen.when_idle`) | `300_` / `348_` |

Adding widgets:

| Technique | MOD to read |
|---|---|
| Add the MOD's widget to the HUD. Copy the font from the story text's label (Kivy's default font has no Japanese) | `113_` |
| Add to the title screen (`ui.on_title_screen`). It is also added to a screen already open at injection | `136_` |
| Line up next to a widget added by another MOD. Bind to its `pos` / `size` | `122_` |
| Show long text without changing the state of the game's screen (`ModalView` and `ScrollView`) | `122_` |
| Split long text across several Labels | `122_` (when one Label exceeds the texture limit, nothing is drawn and no exception is raised. VERIFICATION.md [§3.21](../../verification/3.21.md)) |
| Append information that scrolls off the screen to a file, one entry per line (JSON Lines) | `122_` (even if the game crashes while writing, only the last line is broken) |

Changing dimensions:

| Technique | MOD to read |
|---|---|
| Save the dimensions from before the change somewhere that is not lost by re-injection | `113_` (the widget itself) / `109_` (a dict of weak references saved on `sys`) |
| Fit a list that overflows its frame without changing the size of its elements | `115_` (increases `cols` of the `GridLayout`. Widgets are not moved) |
| Decide what may be changed by whether it has the required attributes, not by type name | `115_` (only containers that have `cols` and `minimum_height`) |
| Do not save dimensions from before layout has run as the original values | `115_` (`(0, 0)` would be saved as the original value) |

If the dimensions from before the change are held in a MOD variable, re-injection makes the MOD save the changed dimensions as the original values.

## 7.4 State and cleanup

Passing data between MODs:

| Technique | MOD to read |
|---|---|
| Load another MOD's saved data from its file. If the file does not exist, add nothing | `301_` (data of `311_`) / `121_` (data of `317_`) |
| The loading side builds the path with `os.path.join(ctx.state_dir, …)`. `ctx.state_path()` creates the parent folder ([§3.11](files.md)) | `121_` |
| Notify that a button was pressed with a single file. Only the existence of the file is checked, and its contents are not loaded | `121_` creates it, and `317_` deletes it |

Changing the game's processing:

| Technique | MOD to read |
|---|---|
| Do not stop the game's processing; change only where the result is applied | `348_` (the return value of `get_party_leave_facility` and the arguments of `move_npc_to_facility`) |
| Keep the game's processing itself from running | `348_` (does not call the `orig` of `remove_party_member` when the party disbands at the end of a quest) |
| Get a value the game calculated, and apply the same amount to another target | `306_` (adds the points passed to `gain_exp` to companions too) |
| Determine whether a specific process is running with a flag set in your own wrapper. This is lighter than using `MethodWatch` on a function you hook yourself ([§6.3](../TECH.md#63-measuring-and-observing)) | `306_` |
| Identify data whose storage location is unknown by its contents (`ui.party_stores`. To narrow down to one, `ui.pick_store`) | `348_` |

Changing values:

| Technique | MOD to read |
|---|---|
| Change only one value that the calculation is based on, and let the game calculate the values derived from it | `318_` (raising a quest's difficulty also changes enemies, rewards, shop stock, and material prices) |
| Save the original value, and write "original value + current increase" each time. Adding differences accumulates errors from missed and double application | `318_` |
| For a value the game rebuilds, apply the change again every time it is rebuilt | `318_` (new quests are generated in the original difficulty range. VERIFICATION_LOG.md [§2.66](../../verification/2.66.md)) |
| Write only to the list of the data being played | `318_` (writes to `app.world.quests`. Writing to `app.world_dict['quests']` saves it in the world file and applies it to other protagonists too. GAME.md [§2.9.1](../game/quest.md#291-where-the-data-is)) |
| Derive a number the game does not show from the difference in state before and after the processing | `308_` (compares everyone's HP before and after one action) |
| Do not show the same difference twice even if you add more places that show it | `308_` (holds the previous value in one place, and makes "compare, show, update the previous value" a single operation) |

Carrying over state and cleaning up:

| Technique | MOD to read |
|---|---|
| Save state that spans several screens. Advance it stage by stage, and discard it if the preconditions no longer hold | `307_` (a reserved trip) |
| Restore information lost when the game rewrites it from the records | `311_` (adds the recorded `facts` to the extraction prompt) |
| Fix invalid values left in the save after loading (`loads`. [§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving)) | `107_` (`in_battle`) |
| Query the runtime for the current state and clean up | `106_` (the channels pygame is playing) |

## 7.5 Measurement and investigation

| Technique | MOD to read |
|---|---|
| Identify an execution route with read-only hooks. Make their wrappers outer to those of the MODs that make fixes | `205_` / `206_` |
| Detect where a nonexistent attribute is read with `__getattr__` | `201_` |
| Monitor the state of the screen with `Clock`, and record only when it changes. Do not access Kivy from another thread | `234_` |
| Make the startup record once per process. Save a flag on `sys` | `205_` |
| Narrow down the possible causes with the remaining records before checking in the real game | `215_` (matches the LLM records in `output_data/` against save backups) |
| Exclude the MOD's own trial calls from that MOD's record | `214_` (`state["probing"]`) |

<!-- ja-source: 0=da39a3ee5e 1=2888e771e4 2:7.1=5be5702fd9 3:7.2=71afeee4f5 4:7.3=36d079a98c 5:7.4=5afdfac6fa 6:7.5=6a3801bcc2 -->
