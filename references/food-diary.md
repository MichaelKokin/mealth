# Food diary

What a person ate is never measured by a device: it is **reported**. MEALTH keeps it as daily totals with the
diary as the source and marks them that way on the page.

## Paths

| The person keeps food in | Path |
| --- | --- |
| A nutrition app that writes to Apple Health (calories, protein) | Apple Health export: `DietaryEnergyConsumed` → `eaten_kcal`, `DietaryProtein` → `protein_g`, source = the app |
| An AI chat (ChatGPT, Claude), notes, a notebook | the person types or pastes the total into the page's food field, or the agent writes it with `food add` |
| Nothing | skip it; the energy balance then stays off and says why |

## `food add`

```bash
python3 -m mealth food add --day 2026-12-05 --kcal 2100 --protein 120 --fat 70 --fiber 25 \
  --source "ChatGPT · food diary"
```

- `--source` is required: where the total comes from, in the person's words.
- `--reported-at` is the moment the total was stated (default: now). It may not be in the future, and the diary day
  may not be later than that moment.
- A later total for the same day and source replaces the earlier one.
- A day is **final** when its total was stated after the day ended in the person's time zone, or with `--final`.
  Only final days enter the energy balance; a total typed at lunch is shown as "day not over".
- Plausibility limits: up to 15 000 kcal, 1000 g protein or fat, 500 g fiber. Anything else is refused, not clipped.

## When the diary is an AI chat

The agent may read the totals the person shows it (a pasted summary, a screenshot) and write them with `food add`,
one day at a time, after the person confirms the numbers. Do not read chat history the person did not hand over, and
do not estimate meals the person did not log: a missing day stays missing.

## The food field on the page

«Сегодня» has a food field in the day journal card, for a person with no app that writes to Apple Health. It writes
the same rows as `food add`, with the source «Diary on the MEALTH page» («Дневник на странице MEALTH»):

- **A bare number** (`1900`, `1 900 ккал`, `1,900 kcal`) is the calories of the day chosen on the card (yesterday or
  today).
- **Diary lines** name their own day and may come several in one paste, with other text around them:
  `ДНЕВНИК 05.12.2026: съедено 711 ккал, ориентир 1900 ккал, белок 45 г, жиры 20 г, клетчатка 7 г`, or in English
  `DIARY 05.12.2026: eaten 711 kcal, target 1900 kcal, protein 45 g, fat 20 g, fiber 7 g`. `съедено` / `eaten` is
  required, the rest is optional; the date may also be `2026-12-05`. For the same day the later line wins.
- Only today and the 14 days before it, and the same plausibility limits as `food add`. A day already over is
  final at once; today stays «day not over» until a total is stated after midnight.
- The page sends it only to its own address (`POST /api/food`, JSON, at most 8 KB); see the server's checks in
  `scripts/mealth/server.py`.

If an AI chat keeps the diary, the person can ask it to end each answer that changes the day's food with one such
line per day. The agent does not read the chat itself.
