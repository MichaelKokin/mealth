# Food diary

What a person ate is never measured by a device: it is **reported**. MEALTH keeps it as daily totals with the
diary as the source and marks them that way on the page.

## Paths

| The person keeps food in | Path |
| --- | --- |
| A nutrition app that writes to Apple Health (calories, protein) | Apple Health export: `DietaryEnergyConsumed` → `eaten_kcal`, `DietaryProtein` → `protein_g`, source = the app |
| An AI chat (ChatGPT, Claude), notes, a notebook | the person or the agent states the day's total with `food add` |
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
