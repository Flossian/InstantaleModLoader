# Battle events and defeat

Use `battles` (§3.3.33) to run code before and after the start, a single action, and the end of a battle, and `defeat` (§3.3.11) to implement a battle that does not become a game over even if the protagonist's HP reaches 0.
Equipment values and enemy multipliers are handled by `combat` ([§3.3.5](combat.md#335-equipment-values-and-enemy-multipliers-combat)), and effects such as critical by `battle_effects` ([§3.3.28](combat.md#3328-battle-effects-battle_effects)).

## 3.3.33 Hooks on battle events (`battles`)

```python
from instantale_modloader import battles

battles.on(owner, ctx, (battles.END,), after=fn)                    # after the three kinds of end processing
battles.on(owner, ctx, (battles.END_NORMAL,), before=fn, after=fn, always=True)
battles.on(owner, ctx, (battles.START,), before=fn, after=fn)       # before and after the enemy list is built
battles.off(owner, kinds=battles.KINDS)
```

Register inside `apply()`.
`before` / `after` / `always` / `enter` / `leave` and the common attributes of `call` are in [§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving).

| Kind | Event (hooked function) | Attributes added to `call` |
|---|---|---|
| `BUILD` | Building the battle (`BattleStartManager.__init__`) | `enemy_type` / `enemy_content` |
| `START` | Start of the battle (`BattleStartManager.start_battle`) | |
| `ACTION` | Processing of a single action (`BattlePhaseManager.handle_battle_situation`) | `character_key` / `character_side` / `battle_action` |
| `EFFECT` | Applying the effect of a single action (`BattlePhaseManager.resolve_battle_effect`) | The three attributes of `ACTION` and `effect_to_enemies` |
| `END_NORMAL` | End of a normal battle (`BattleEndManager.end_phase`) | `end_type` (`'won'` / `'escaped'`) |
| `END_FREE` | End of a free-action battle (`BattleEndInFreeAction.end_phase`) | `end_type` (normally `None`) |
| `END_COLOSSEUM` | End of a colosseum battle (`BattleEndInColosseum.end_phase`) | `end_type` |

- `END` specifies the three kinds of end processing together (`battles.ENDS`). Use `call.kind` to determine which one it was
- `call.app` is the `app` argument for `BUILD`, and the manager's `app` otherwise
- At the time of `before` of `BUILD`, the manager has not been fully built. Get the arguments from the attributes of `call`
- `call.end_type` is the value obtained again after `orig`
- `call.label` is the name of the hooked function (for logs)
- There is one registration per registering MOD (`owner`). To register two functions for the same event, use separate owner names, as in `"<folder name>:hunter"`

Processing that skips `orig`, calls it again, or rewrites arguments cannot be implemented with `battles`, so the MOD hooks the function itself (such as `342_`).

| Design | Reason |
|---|---|
| The wrapper is installed when the first MOD that registered is applied, not outermost | When a MOD rewrites an argument in a wrapper further outside, `before` receives the rewritten value |
| The loader's own battle wrappers (`guards` / `battle_effects` / `abilities`) are installed separately from `battles` | Their purposes differ |

The test is `test_window_c1.py`.

## 3.3.11 Battles where defeat is not a game over (`defeat`)

When the protagonist's HP becomes 0 or less, the game creates a `GameOverManager` inside `BattlePhaseManager.check_battle_end` and deletes the save.
A MOD that adds battles where the game continues after a defeat, as in the colosseum, registers a function that takes over the defeat processing of the battle.
The loader ends the battle with the same end processing as an escape.

```python
from instantale_modloader import defeat

defeat.install(ctx)                      # call inside apply(). Hooks only once, no matter how many MODs call it
defeat.declare(owner, ctx, decide)

def decide(app):                         # returns None if it is not this MOD's battle
    return {"text": "One line for the story text", "hp": 1, "then": after_defeat}    # hp is the HP after the defeat, and then(app) is called after the battle ends
```

- `decide` is called only when the protagonist's HP is 0 or less. The registrations are called in registration order, and the first dict obtained is used
- The MOD determines whether the battle was started by itself, with a flag for example
- There is one registration per registering MOD (`owner`). An exception in `decide` / `then` is treated as returning nothing
- `defeat.surrendering()` returns `True` only while the loader is running this end processing. It is used in hooks on the `end_phase` that runs inside it
- Companions whose HP reached 0 are not processed. Whether to put them back in the party is up to the MOD
- Since the end processing of an escape is used, the game lowers the lawfulness of that area by 10. Whether to restore it is up to the MOD

The loader ends the battle in this order.

1. Sets the protagonist's HP to the value of `hp` and shows `text` in the story text
2. Empties the enemy list and moves the protagonist to the list of members who escaped (`escaped_member_in_battle`). This is the same state as the game's own escape
3. Runs `BattleEndManager(app, 'escaped')`
4. Only when the game did not put the protagonist back in the party, restores the protagonist with the recorded value (GAME.md [§2.10](../game/battle.md))
5. Calls `then(app)`

Even after the battle ends, the game tries to process the remaining actions.
The loader skips `handle_battle_situation` and `reduce_status_turns_and_log`, and catches the `ZeroDivisionError` raised when the enemy panel is updated.
If they were not skipped, a nonexistent enemy would be referenced and the worker thread would stop with a `KeyError`.

The test is `test_colosseum_custom.py`.

<!-- ja-source: 0=da39a3ee5e 1=133316cba5 2:3.3.33=496d60413d 3:3.3.11=515871a68f -->
