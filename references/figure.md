# The figure on «About me»

## From measurements (always)

`mealth/figure3d.py` builds a 3D body from the person's latest numbers. No scan, photo or third-party mesh is used:
every vertex comes from arithmetic in that file, and the page draws it on a plain canvas (`web/body3d.js`, no library).

- **Base**: neutral, male or female (`python3 -m mealth figure base male`). It only sets what a missing number falls
  back to (average adult proportions) and the shoulder to chest ratio.
- **Height** sets the scale; sections sit at the share of height most adults have them at.
- **Girths** (neck, chest, waist, hips, upper arm, thigh, calf) become elliptical sections with that circumference.
- **Weight** widens or narrows the girths that were not measured; **body fat** rounds the belly.
- **Foot length, sleeve, inseam** set the foot, the arm and where the legs start.
- Points and rings sit where each measurement is taken; hover or tap one for its value, date and source.

It is a shape to hang the numbers on, not a likeness. The figure updates when a new measurement arrives.

«Inside» shows a plain schematic of eight organs (ellipsoids placed by the body's proportions) with their names. It is
for orientation only, not anatomy. A detailed anatomical model (for example BodyParts3D, CC BY 4.0) would need a large
download and attribution; it is not bundled.

«Download 3D model» saves the figure as GLB (`/api/figure/model`, or `python3 -m mealth figure export out.glb`), in
metres, y up. When the model from photos is shown, it saves that model's USDZ instead.

## From photos (optional)

Apple's Object Capture (RealityKit `PhotogrammetrySession`) turns 20–300 photos into a 3D model on the Mac itself.

Needs: Apple silicon, macOS 12 or later, the Command Line Tools (`swiftc`). Otherwise the page and the command say why,
and the figure from measurements stays.

How to take the photos:
1. Fitted clothes, good even light, plain background. Stand still, arms a little away from the body.
2. Someone else walks around you twice, once at chest height and once lower, taking a photo every few steps:
   about 40–80 photos, each overlapping the next. No zoom, no flash.
3. Put them in one folder.

```
python3 -m mealth figure photos ~/Pictures/body      # checks, builds the tool once, runs in the background
python3 -m mealth figure status                       # running (with progress), done, failed or unsupported
python3 -m mealth figure show measurements            # back to the figure from measurements; `photos` to return
```

The result stays in `data/figure/` (`model.usdz`, `model.obj`, `capture.log`, `status.json`). Nothing is uploaded.
The page draws the OBJ (thinned to 30 000 triangles if larger). Delete the folder to remove the model.

## Where the numbers come from, and Share

`mealth/about.py` lists every number on «About me» with its source, date and kind: measured by a device, a device's
estimate (body fat, calories, sleep scores), written down by the person or a clinic, or calculated here (BMI from
height and weight; heartbeats, breaths and blood pumped today from the resting pulse or breathing rate and the minutes
since midnight, at about 70 ml a beat). A calculated number is shown only when what it is counted from exists.

«Share» draws a picture in the page from the numbers the person ticks. By default it shows the name, age, height,
today's activity and sleep; weight, body composition, measurements and anything medical start off. The picture is
saved to a file or handed to the macOS share sheet; nothing is uploaded.
