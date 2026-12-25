# 2.8 Party

## Key points

- Do not assume which variable holds the party list (such as `app.party`) or what type it has. Get it with `ui.party_stores` / `pick_store`
- To remove a companion from the party, and to place them in a facility afterward, use the game's functions
- The party panel on screen is fixed at 3 slots. The 4th member onward is only not shown on screen and still takes part in conversation and battle

## The party list

| Stored in | Type |
| --- | --- |
| `game_variables['party']` in the save | A list of ids, `['player', '63', ...]` |
| `app.party` / `app.escaped_member_in_battle` | A dictionary, `{id: Character}` |
| `app.original_party` / `app.surrendered_characters` | A list |

The party list cannot always be obtained from the runtime `app.party`.
The loader's two functions search as follows.

| Function | Returns |
| --- | --- |
| `ui.party_stores(app)` | Every container that is a candidate for the party list, as a list of `(source, container)`. It checks `party` in `app` / `game_variables` / `world_dict` / `world` / `player`, and at attributes with `party` in the name |
| `ui.pick_store(app)` | The candidate judged to be the actual party list, as `(source, list of ids)`. It chooses the container that includes `'player'` |

- A container may be a `list` or a `dict`, and an element may be an id string or a `Character`
- When writing, update every container that holds the same id. Updating only some of them makes the screen and the save disagree
- `original_party` is a backup for a temporary replacement and cannot be used to check whether a replacement is in progress (VERIFICATION.md [§3.3](../../verification/3.3.md))

Related `game_variables`: `quest_party_accompany_backgrounds` / `is_party_member_talk_enabled`.

### Loading

- After `World.__init__`, the companions in `app.party` are built from the ids in `game_variables['party']`. The order is that of `world.characters`, not of the list
- When a save made during a conversation is loaded, the id in `in_conversation` is looked up in `world.characters`. If there is no such character, a `KeyError` in `update_character_image` crashes the game
- For that reason, the loader does not write the state of an unfinished conversation with a MOD's NPC to the save (TECH.md [§5.7](../tech/modnpc.md), VERIFICATION.md [§3.162](../../verification/3.162.md))
- Starting a conversation copies the choices to `buttons_backup`. Ending it restores `buttons` from `buttons_backup` and the free input setting from `input_backup`
- From the offer of a hire until it is settled, `pending_employment` holds `{"npc_id", "price"}`
- The behavior when a party id has no NPC in `npcs` is not confirmed

## The party panel on screen

```text
bottom_info_layout
  party_cells               range(0, 3)  <- fixed at 3 here
    ClickableFloatLayout    size_hint=(1, 0.33) / has the member_id attribute
      StencilFloatLayout → Image (portrait)
InstanTaleHUD.update_party_display(*args)          called when party_members (DictProperty) changes
InstantaleApp.on_member_label_press(label_index)   -> party_cells[i].member_id
                                                   -> process_party_member_choice(id)
```

`116_` is an example of a MOD that adds or rearranges slots.

- The conversation partner on a press is decided by the index into `party_cells`. If you reorder `party_cells`, the companion shown in the pressed slot and the conversation partner no longer match
- `update_party_display` draws every child widget of `bottom_info_layout` as a slot. Adding any other widget raises `IndexError`
- Duplicating a slot widget does not copy its border. Call `add_border(widget)` / `add_border_before(widget)` of `scripts.hud.new_hud`
- A slot's `size_hint_y` is `0.33`, not 1/3. Recomputing by ratio shifts it by a few px, so place it by measured coordinates
- To determine which slot belongs to which companion, compare the slots in use with `party_members`
- Do not save the value of the choice buttons' `disabled` and write it back later. If the value was saved while waiting for a response, the buttons stay disabled after the wait ends

## Whether an adventurer accepts an invitation

Whether they agree when you say `雇いたい` is decided in the conversation's reply (`conversation_facilitator`). No separate request is sent.

```json
"action": {"type": "recruitment_response", "accepted": true, "statement": "…"}
```

- The prompt instructs them to agree unless they really dislike it, so a refusal is rare
- If `accepted` is `false`, the choices to hire are not shown
- The family's `パーティに入れる` (`FamilyPartyJoinManager`) sends no request to the LLM, and they always join

## Removing a companion from the party

```text
InstantaleApp.remove_party_member(member_id)
InstantaleApp.get_party_leave_facility(character_instance)      -> (facility, node)
InstantaleApp.move_npc_to_facility(character_id, character_instance,
                                   target_facility, target_node=None, register_facility=True)
```

- `remove_party_member` rewrites the party list. A MOD that controls whether someone leaves only has to hook this function and decide whether to call `orig`
- `remove_party_member` does not place the NPC in a facility. The caller places them after the removal
- When a companion says in a conversation's reply that they are leaving (`action.type` is `leave_party_response` and `accepted` is `true`), the game removes them from the party on the spot and refunds part of the hiring fee. The conversation continues
- Decide the destination facility before removing. In an area where no destination can be obtained, such as a dungeon, the NPC ends up not placed in any facility
- `get_party_leave_facility` returns a tuple. If you pass the tuple to `move_npc_to_facility` without unpacking it, the NPC leaves the party but the placement in a facility fails with an exception

The game has no processing that returns a moved NPC to the original facility.
A MOD that moves NPCs saves the `location` and `current_node` from before the move and returns them to the original facility when the move is no longer needed.
If they are not saved, the NPC stays at the destination even if the MOD is deleted.

### Dissolving the party on quest clear

```text
add_text('パーティは帰還した...') → rewards, talent
remove_party_member('71')  from QuestEndManager.method_1
                           <- QuestEndManager.execute <- run (another thread)
add_text('…はパーティから離脱した。')
```

- The return is processed first, so at the time of the dissolution `player.current_area` is already the town
- The game places the NPC in `initial_location` (where they were hired)
- A quest is abandoned when the referee (the LLM call that judges the progress of a quest) chooses retire for free input during the quest. `QuestRetireManager` handles it. After `パーティは撤退した...` (The party retreated...) is shown, it dissolves the party and moves the protagonist to the area's entrance

To determine whether a call came from the dissolution, get the caller's class with `frames.owner_of`.

- Do not decide by stack depth. The frame of a `@ctx.wrap` wrapper adds one level
- Do not decide by function name. Many managers define `method_1` / `execute`
- `move_npc_to_facility` is also called for an NPC's daily moves. Do not read the stack; check whether the id is in a dictionary that records the NPCs removed by the dissolution

<!-- ja-source: 0=da39a3ee5e 1:2.8=43548a5bb1 2=298b6722c1 3=35e902cac9 4=5466f677e1 5=e886f3fa62 6=563a1bb771 7=b4a391771f 8=b3e24ecf13 -->
