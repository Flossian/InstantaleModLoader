# `341_shopkeeper_attitude`: Shopkeepers price by personality and how they feel about you

In the game without MODs, a shop buys and sells at the same prices no matter who comes in.
With this MOD installed, the LLM decides how the shopkeeper responds from the shopkeeper's personality, their relationship with the protagonist, and the record so far, and prices move.

```text
<shopkeeper's name> rewrote the numbers in the ledger, saying "You've been good to us." (Buy price -10%, sell price +10%)
```

## Rules

| Situation | Response | Prices |
| --- | --- | --- |
| Normal times | Gives a discount | The buy price drops and the sell price rises |
| Normal times | As usual | As usual (nothing appears) |
| Normal times | Overcharges | The buy price rises and the sell price drops |
| While wanted | Cowers | The buy price drops and the sell price rises |
| While wanted | Unfazed | As usual |
| While wanted | Takes advantage | The buy price rises and the sell price drops |

- The material for the judgment is the shopkeeper's personality, profile, speech style, their relationship and emotion toward the protagonist, affinity, the number of conversations, and the life log. While wanted, the lawfulness too
- If there is no basis in personality or relationship, it is "as usual" in normal times and "cowers" while wanted
- The while-wanted situation applies only when `336_crime_overhaul` is installed. The rate follows 336's "Shops cower and lower prices" setting (weight of the bounty × 0.5%, up to 30%), and 336 itself no longer moves prices
- The judgment is requested in the background when you arrive at a shop. If it is not finished when you press `Trade` (`売買する`), it waits with the waiting indicator showing
- The same shopkeeper's response does not change for 30 days. If affinity or the lawfulness changes, it is decided again
- When it is decided for the first time, one sentence of the shopkeeper's reaction appears. From the second time on, the decided sentence and the movement of prices appear
- When the LLM did not answer, it is "as usual" in normal times, and while wanted it is "unfazed" at affinity 20 or higher and "cowers" below that
- Facilities whose owner is a MOD's person (the caretaker of `330_` and the keeper of `331_`) are not judged, and respond in a fixed way
- Prices move only on the spot and are not written to the save

| Setting | Default | Meaning |
| --- | --- | --- |
| Prices move even in lands where you are not wanted | ON | If OFF, it works only in lands where you are wanted |
| Rate (%) for giving a discount or overcharging in normal times | 10 | The rate while wanted is 336's setting |
| Also move the sell price | ON | If OFF, only the buy price |
| Notify when you press Trade | ON | "As usual" in normal times is not shown |
| Days until the response is decided again | 30 | If affinity or the lawfulness changes, it is decided again even before the days are up |
| Affinity at which they are unfazed even while wanted when there is no judgment | 20 | 20 is `Doesn't dislike` (`嫌いではない`) (the same as the affinity at which they do not cower in `336_crime_overhaul`) |

## Overlap with other MODs

| MOD | What happens |
| --- | --- |
| `336_crime_overhaul` | The prices at a shop while you are wanted are moved by this MOD according to the shopkeeper's response (336's cowering line and price drop no longer appear) |
| `337_conversation_affinity` | When affinity moves through conversation, the response is decided again the next time you enter the shop |
| `340_shop_lineup` | Works the same way for `Trade` at inns and blacksmiths |
| `405_regional_economy` | The raising and lowering of prices overlap by multiplication |

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| Prices do not move | `shop [usual] … usual` or `fallback` in `out\shopkeeper_attitude.log`. Either the judgment is "as usual", or the LLM did not answer |
| You are made to wait when you press Trade | You pressed it right after arriving at the shop. The `[waited]` line. It is waiting for the background judgment to finish |
| No judgment appears | The `no usable answer` line. The LLM's answer could not be read |

<!-- ja-source: 0=da39a3ee5e 1=262956f517 2=df62a0a3cd 3=47c0ac5587 4=d002b6690c -->
