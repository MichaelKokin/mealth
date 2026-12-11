# Labs: lab reports read on the Mac

The person puts lab reports into `records/labs` (PDF from the lab, a scan, a photo of the paper: PDF, JPG, PNG, HEIC,
TIFF, WebP). MEALTH reads them on the Mac. Nothing is uploaded, nothing is installed besides the Command Line Tools
(the same ones `app build` needs).

## How a file is read

| File | How | Code |
| --- | --- | --- |
| PDF with a text layer | PDFKit gives each letter and its place; words on one line are joined, a wide gap between columns becomes four spaces | `scripts/mealth/lab_read.swift` |
| Scanned PDF page, photo | Vision's text recognition (macOS), English, Russian and Spanish; the accurate model first, the fast one if the accurate one cannot run on this Mac | same tool |
| The text | rows of test name, value, unit and the lab's range; the report's date | `scripts/mealth/labs_parse.py` |

The Swift tool is compiled once into `data/.tools/` with `swiftc` (a new build when its source changes). Without the
Command Line Tools a file stays «needs the Command Line Tools»; the page and `labs scan` say so, and the agent can
read the file itself and add what it read for the person to confirm (below).

## The parser

- A row is a test name with letters, then a value (`5.4`, `5,4`, `<0.5`, `>90`), then a unit and a range in any
  order: `70-99`, `3,9 - 6,1`, `[70 - 110]`, `<5.2`, `> 60`, `up to 5.2`, `до 5,2`, `hasta 130`. A flag after the value
  (`H`, `L`, `*`, `↑`) is kept as printed.
- Decimal comma or point is decided per report (which is more common); `250,000` in a point report and `250.000` in a
  comma report are thousands.
- The date: the sample date first (collection date, fecha de toma/extracción, дата взятия), then the report or
  received date, then a plain «Date:». Birth dates are skipped. `03/04/2026` in an English report could be either
  order: the date is left empty and the person types it.
- Names are matched to about a hundred tests in English, Russian and Spanish (`scripts/mealth/lab_names.py`), in
  sixteen systems: cholesterol and fats, liver and pancreas, blood count (with absolute counts: «Neutrophils» in
  10⁹/L is the absolute count, in % the share), vitamins and iron, sugar, kidneys and minerals, thyroid, hormones, men's
  and women's health, inflammation and proteins, clotting, immunity and infections, urine, stool, other. Under a
  heading such as «Urinalysis», «Анализ мочи» or «Orina», a plain «Glucose» or «Protein» is the urine test, and a blood
  test's name does not count there.
- Results in words (Negative, Positive, Trace, «++», «не обнаружено», «no detectado»…) are kept as text with the lab's
  own reference word. They are marked when the lab marked them (`*`, `H`, `A`, «abnormal») or when the word differs
  from the lab's reference (Positive against Negative); nothing else is read into them.
- A value is converted to the test's main unit only where the factor is fixed: mmol/L↔mg/dL for glucose (18.016),
  cholesterol and LDL/HDL (38.67), triglycerides (88.57); µmol/L for creatinine, uric acid, bilirubin, iron; g/L↔g/dL
  for haemoglobin; nmol/L↔ng/mL for vitamin D; pmol/L for B12 and free T4; HbA1c mmol/mol↔% by the NGSP/IFCC
  equation; counts per µL, per mm³ or per litre for blood cells; and the others listed in the table. A unit outside
  the table is not converted (insulin in pmol/L, for one).

A row is **sure** when its name is in the table, its unit is one the test can be read in, the range (if any) reads,
nothing else is left on the line, the report has one clear date, and the page was not read by text recognition.
Sure rows become results, marked «read by the parser». Every other row goes to the review queue with its reasons:
`name`, `unit`, `range`, `value`, `leftover`, `twice` (the same test twice in one report in disagreeing units), `ocr`,
`date`, or `model` (added by the agent).

## The review queue

```
python3 -m mealth labs queue                       # what waits, with the printed line and what the parser saw
python3 -m mealth labs propose ID --name "Omega-3 Index" --value 5.1 --unit % --low 4 --high 8 --date 2026-11-16
python3 -m mealth labs add photo.heic --page 1 --name Ferritin --value 41 --unit ng/mL --low 30 --high 400 --date 2026-11-16
```

The agent proposes only what it reads in the file, with the lab's own range. A proposal stays in the queue. On
«Labs» the person confirms, changes or skips each row; only then is it a result. A result keeps its file and page,
who read it (parser or agent), and whether the person confirmed it or changed it.

## What the page says

- **What changed in the labs**, for any date of a test: how many tests, how many outside the lab's range, and for
  how many there is a comparable earlier result. Comparable means the same lab, a number with a range, and the same
  range as before; otherwise the page names why not (another lab, another range, first result…). Three columns:
  further from the lab's range, closer to it, other results outside it; the rest of the date folded.
- **What to discuss with the doctor**: tests of one system form one topic (the lipid profile, the liver enzymes). The
  two most important topics first (moved out of the range or further from it, then outside it with nothing to compare,
  then closer, then back in), the rest folded. Each topic says what the numbers are, a short neutral note on how such
  tests are read, one question for the doctor, and its results with a MedlinePlus link where there is one. No causes,
  no diagnosis, no treatment: the questions come only from numbers and ranges.
- Outside the lab's range in the last year; changed by a fifth or more since the previous test; every test by
  system with a chip per system that jumps to it. A tile opens the test's trend: the lab's range as a band, results
  of other units converted for the line, and the file and page of each value.
- Flags compare a value with the lab's own range on that report: «above / below the lab's range», never a judgement.

## Kept where

`data/labs.json` (mode 0600), `data/demo-labs.json` for the demo. The demo writes five made-up reports, as PDF files
marked DEMO, into `data/demo-records/labs`.
