# Energy balance: how much the body really spends

Optional. It needs a food diary and a scale that measures body fat. Everything it shows is marked **computed**.

## The idea

Over a few weeks, what was eaten minus what the body stored equals what it spent:

    spent per day = eaten per day − change of body stores per day

- **Eaten** — the average of complete diary days ([food-diary.md](food-diary.md)).
- **Change of body stores** — the least-squares trend through every weigh-in of one scale, in kg per day, turned into
  kcal. A kilogram is not all fat: by the Forbes rule the fat share of a change is F / (F + 10.4 kg), where F is the
  scale's own fat mass; fat tissue holds 9440 kcal/kg and lean tissue 1816 kcal/kg (Hall, 2008). With 20 kg of fat
  that is about 6900 kcal per kg of weight.
- **Spent** — the difference, with a 95% range from the trend's uncertainty (Student t).

A steady error of the diary cancels out: if every meal is counted 10% low, "spent" is 10% low too, and eaten − spent
still matches the scale.

## When it turns on

In a 28-day window: at least **7 complete diary days** and **6 days with a weigh-in**, and body fat from the same
scale. Until then the page says which of these is missing. The range narrows with time; under ±150 kcal and with
21 diary days the number is "settled".

## Daily numbers

The formula gives one level per window. A device's daily energy (Oura or Garmin total calories, WHOOP finished
cycles, Apple Watch active + resting) gives the shape between days: inside a window every device day is scaled by the
one factor that makes their average match the formula. The page shows the factor, so the person sees how far their
device is off. A day without a complete diary total has no balance.

## What to tell the person

- It is an estimate for adults with steady habits, not a diagnosis. Big water shifts (salt, creatine, a long flight,
  the menstrual cycle) move the scale without moving fat; more weeks smooth them out.
- It answers "what does my body spend on average", not "what should I eat". Targets are the person's and their
  doctor's decision.

Run `python3 -m mealth energy` to see the same numbers as JSON with every input's source.
