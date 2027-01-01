# `355_trade_overhaul`: Trade overhaul

Pressing "Trade" in a shop opens the "Trade desk" screen instead of the game's trade screen.

| Panel | Content |
| --- | --- |
| Left | A grid of the shop's goods. Below it, the details of the item you selected. With nothing selected, the goods the shopkeeper wants and your regular-customer ★ |
| Center | The shopkeeper, the Buy tray, the Sell tray and the balance |
| Right | A grid of your belongings and the details of the item you selected |

## Trading

Drag the shop's goods onto the "Buy" tray and your belongings onto the "Sell" tray.
Pressing an item twice in a row also puts it on the tray.
Drag an item off the tray, or press it twice in a row, to take it back.

"Balance" is the total of what you buy minus the total of what you sell.
If you pay, the amount is shown in red under "Pay"; if you receive, in green under "Receive".
Press the "Buy" button if you pay, or the "Sell" button if you receive, and everything on the trays changes hands at once.
Money from what you sell can pay for what you buy in the same trade.

You cannot sell items you are wearing or items you stole from this shop.
If you do not have enough money, or the items do not fit in your belongings or on the shop's shelf, the reason is shown in red and you cannot trade.
When the game puts out more goods than the shelf has cells, the ones that do not fit are shown in an extra column to the right of the grid.

## Item details and how the price was made up

Press an item to see how its price was made up, below the description.
It shows by how many percent the local market, the shopkeeper's attitude, town incidents, traits and so on change the base price.
Changes in your favor are green, changes against you are red.
Press the same item again to clear the selection.

Hover over an item to see the same details box as on the game's inventory screen.

If `336_crime_overhaul` is installed, a "Steal" button also appears in the details of the shop's goods.

## Haggling

Press "Haggle" and the area under the trays becomes the haggling panel.
The further right you move the slider, the better the amount is for you.
For each amount it shows the chance that the shopkeeper agrees, and what that chance is made of.
The color of the slider's track is also the chance: the greener, the more likely; the redder, the less likely.

| Factor | Effect |
| --- | --- |
| Charisma | The higher, the better |
| Affinity | High raises the chance, low lowers it |
| Shopkeeper's attitude | A friendly shopkeeper raises it, one who overcharges lowers it (`341_shopkeeper_attitude`) |
| Regular customer | 4% for each ★ |
| Refused | Lowers it by the number of refusals that day |
| Last words | Raised if your last words went down well, lowered if they gave offense. Lasts until you next say something |

If you write something to go with your offer, the LLM decides how well it goes down with this shopkeeper, given their personality and your relationship, and the chance moves by up to 15%.
You can also just name an amount without writing anything.

The shopkeeper answers in one of three ways.

- Agrees: your offer becomes the current amount. You can go on to make another offer
- Counters: your offer is turned down, but the amount comes down to somewhere in between. Counts as a refusal
- Refuses: the amount does not change. Counts as a refusal

Refusals are counted per shop and go back to 0 the next day.
After three refusals in a day, you cannot haggle there any more that day.
How many refusals you have left is shown at the top right of the haggling panel.
Even after being refused, you can always trade at the current amount.
If you change what is on the trays, the agreed amount goes back to the original.

## Wanted goods

A shopkeeper looks for two kinds of goods that are not on the shop's shelf.
The LLM decides the kinds and the reasons from the shopkeeper and the circumstances of the place.
They change every 12 to 24 days.

The shop buys those kinds at the multiplier shown to the right.
If you have any, the frame in the left panel turns gold, and the items in your belongings also get a gold frame.
There is a limit to how many the shop takes; beyond that, the price is the usual one.

## Specials

One of the shop's goods has a "Special" tag and is sold at a discount.
It changes every 10 days.
When the shop's goods are all replaced, a new one is chosen from the new goods.

## Regular customers

You get 1 point for each day you trade, and 1 more for handing over wanted goods, and your ★ go up.

| ★ | Points | Added benefit |
| --- | --- | --- |
| 1 | 3 | Haggling works more often |
| 2 | 8 | Two specials |
| 3 | 16 | The multiplier for wanted goods goes up by 0.2 |

## Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| Open the trade desk from "Trade" | ON | OFF opens the game's trade screen. Wanted goods and specials stop too |
| Most a haggle can move the price | 25 | % of the total of the goods on the trays. 0 turns haggling off |
| Shopkeepers pay more for goods they want | ON | |
| Discount on the special | 30 | 0 turns specials off |

## Known quirks

- Selling stolen goods, passing items to companions, the storage at home and your own shop keep the game's screen
- At the trade desk you cannot haggle through the game's text input
- In a shop you visit for the first time, the wanted goods are decided after the shelf is filled, so they appear a little late the first time you open it
- Points and wanted goods are kept for each pair of world and protagonist

<!-- ja-source: 0=da39a3ee5e 1=4ca3e6269c 2=33f5bd7324 3=fda45fceaf 4=6d25dee7f9 5=79dd5a9e4e 6=e679c2c70f 7=d6f2409f8c 8=f134ad3619 9=d8c5215628 -->
