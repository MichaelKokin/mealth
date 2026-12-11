# The figure on «About me»

## From measurements (always)

The page builds a smooth 3D body from the person's numbers (`web/body3d.js`, own code, no library). No scan, photo or
third-party mesh is used. `mealth/figure3d.py` only hands the page the measured numbers and the person's settings.

- **Shape**: lofted cross-sections with monotone curves between them (trunk, head, arms with hands, legs, feet), about
  31,000 vertices with smooth normals, lit with WebGL (a plain canvas when WebGL is missing). Briefs (and a top on the
  female base) are a vertex colour: stylised, underwear-level, never explicit.
- **Base**: neutral, male or female (`python3 -m mealth figure base male`). It sets the averages a missing number falls
  back to and the bust and hip depth.
- **Height** sets the scale; landmarks sit at the share of height most adults have them at; the inseam sets the crotch.
- **Girths** (neck, chest, waist, hips, upper arm, thigh, calf) become sections whose perimeter is that girth.
- **Missing numbers are estimated**: from the base's averages scaled by height, by weight against the expected weight for
  that height, and by body fat (most at the waist). Girths the person did give pull the unknown ones part of the way.
- **Shoulder width** (across the back) is a measurement like the others (`body add --shoulder-width 44`).
- **Guides**: girths are rings that hug the surface at their height; sleeve, inseam and foot length are lines along the
  outer arm, the inner leg and the sole. Hover or tap a point for the value, date and source.

### Tune the figure

The panel next to the figure lists every number with its state: **measured** (date and source), **set by hand**, or
**estimated**. Dragging a slider changes the drawing at once.

- «Save as measurement» writes the changed height and tape numbers as rows for today, through the same path as
  `body add`, with the source «set by hand on the figure». Weight and body fat are never saved from here.
- «Save the look» keeps base, build and hand-set numbers as a figure preference in `mealth.json` (`figure`); it changes
  only the drawing and never becomes a measurement (`POST /api/figure/settings`).
- «Back to measurements» clears the hand-set numbers.

It is a shape to hang the numbers on, not a likeness. The figure updates when a new measurement arrives.

«Inside» shows a plain schematic of eight organs (ellipsoids placed by the body's proportions) with their names. It is
for orientation only, not anatomy. A detailed anatomical model (for example BodyParts3D, CC BY 4.0) would need a large
download and attribution; it is not bundled.

«Download 3D model» saves the shape on screen, tuned or not, as GLB (built in the page: metres, y up, vertex colours).
When the model from photos is shown, it saves that model's USDZ (`/api/figure/model`) instead.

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
