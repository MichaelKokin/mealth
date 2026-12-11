// MEALTH page, part 3 of 6: a figure drawn to the person's proportions — height and tape measurements, nothing else.
// Not a photo and not a 3D scan: a front view in centimetres. A circumference becomes a front width (the torso is
// an ellipse a little deeper than half its width, limbs are round), and every station sits where it sits on most
// adult bodies as a share of height. Missing numbers fall back to an average adult, so the figure is always whole.
"use strict";

const Figure = (() => {
  const DEFAULTS = { height: 175, neck: 38, chest: 100, waist: 86, hips: 100, upper_arm: 32, thigh: 56, calf: 37 };
  const TORSO = 5.3; // circumference → front width of the torso: C / (π · (1 + depth/width) / 2), depth ≈ 0.69 width
  // Where each tape sits, as a share of height from the top of the head.
  const AT = { neck: 0.152, chest: 0.272, waist: 0.392, hips: 0.49, upper_arm: 0.275, thigh: 0.575, calf: 0.795 };
  const STATIONS = ["height", "neck", "chest", "waist", "hips", "upper_arm", "thigh", "calf"];

  // Catmull–Rom through the points, written as cubic Béziers: a soft outline that still passes every station.
  function smooth(points, closed) {
    const p = closed ? [points[points.length - 1], ...points, points[0], points[1]] : [points[0], ...points, points[points.length - 1]];
    let d = `M${p[1][0].toFixed(2)},${p[1][1].toFixed(2)}`;
    for (let i = 1; i < p.length - 2; i++) {
      const [x0, y0] = p[i - 1], [x1, y1] = p[i], [x2, y2] = p[i + 1], [x3, y3] = p[i + 2];
      d += `C${(x1 + (x2 - x0) / 6).toFixed(2)},${(y1 + (y2 - y0) / 6).toFixed(2)} ${(x2 - (x3 - x1) / 6).toFixed(2)},` +
        `${(y2 - (y3 - y1) / 6).toFixed(2)} ${x2.toFixed(2)},${y2.toFixed(2)}`;
    }
    return closed ? d + "Z" : d;
  }

  // The shape in centimetres from the measures (numbers in cm, any may be missing).
  function shape(given) {
    const m = { ...DEFAULTS };
    for (const key of Object.keys(DEFAULTS)) if (Number.isFinite(given[key]) && given[key] > 0) m[key] = given[key];
    const H = m.height, Y = (share) => share * H;
    const neck = m.neck / Math.PI / 2, chest = m.chest / TORSO, waist = m.waist / TORSO, hips = m.hips / TORSO;
    const arm = m.upper_arm / Math.PI, thigh = m.thigh / Math.PI, calf = m.calf / Math.PI;
    const shoulder = Math.max(chest * 1.12 + 1, 0.112 * H);
    const knee = thigh * 0.6, ankle = calf * 0.5;
    const legHip = Math.max(hips - thigh / 2, thigh / 2 + 0.8), legKnee = Math.max(legHip * 0.78, knee / 2 + 1.2), legAnkle = Math.max(legHip * 0.62, ankle / 2 + 1.4);
    const legCalf = legKnee + (legAnkle - legKnee) * 0.35;

    // One half of the trunk and a leg, from the neck down the outside of the leg and back up its inside.
    const half = [
      [neck, Y(0.135)], [neck * 1.05, Y(0.158)], [shoulder * 0.72, Y(0.172)], [shoulder, Y(0.193)], [chest * 1.04, Y(0.232)],
      [chest, Y(AT.chest)], [(chest + waist) / 2 + 0.2, Y(0.33)], [waist, Y(AT.waist)], [(waist + hips) / 2 + 0.4, Y(0.44)],
      [hips, Y(AT.hips)], [legHip + thigh / 2, Y(AT.thigh)], [legKnee + knee / 2 + 0.4, Y(0.7)], [legCalf + calf / 2, Y(AT.calf)],
      [legAnkle + ankle / 2, Y(0.948)], [legAnkle + ankle / 2 + 1.6, Y(0.99)], [legAnkle, Y(1)], [legAnkle - ankle / 2 - 0.4, Y(0.99)],
      [legAnkle - ankle / 2, Y(0.948)], [legCalf - calf / 2 * 0.86, Y(AT.calf)], [legKnee - knee / 2, Y(0.71)],
      [Math.max(legHip - thigh / 2, 0.9), Y(AT.thigh)], [0.7, Y(0.527)],
    ];
    const trunk = [...half, [0, Y(0.532)], ...half.slice().reverse().map(([x, y]) => [-x, y])];

    // The right arm hangs a little away from the body; the left one is its mirror.
    const armAt = (share) => shoulder - arm * 0.2 + (share - 0.2) / 0.29 * (hips * 1.45 - shoulder + arm * 0.2 + 2.4);
    const armOut = [[shoulder - 0.4, Y(0.184)], [shoulder + arm * 0.42, Y(0.212)], [armAt(AT.upper_arm) + arm / 2, Y(AT.upper_arm)],
      [armAt(0.385) + arm * 0.38, Y(0.385)], [armAt(0.43) + arm * 0.42, Y(0.43)], [armAt(0.49) + arm * 0.27, Y(0.49)],
      [armAt(0.525) + arm * 0.38, Y(0.525)], [armAt(0.565), Y(0.567)]];
    const armIn = [[armAt(0.525) - arm * 0.36, Y(0.525)], [armAt(0.49) - arm * 0.25, Y(0.49)], [armAt(0.43) - arm * 0.4, Y(0.43)],
      [armAt(0.385) - arm * 0.36, Y(0.385)], [armAt(AT.upper_arm) - arm / 2, Y(AT.upper_arm)], [chest * 1.02, Y(0.235)]];
    const rightArm = [...armOut, ...armIn];
    const leftArm = rightArm.map(([x, y]) => [-x, y]);

    // Each tape: a shallow curve across the body at its station, and where its pin sits.
    const tape = (x0, x1, y) => ({ d: `M${x0.toFixed(2)},${y.toFixed(2)}Q${((x0 + x1) / 2).toFixed(2)},${(y + 1.4).toFixed(2)} ${x1.toFixed(2)},${y.toFixed(2)}`, y });
    const armX = armAt(AT.upper_arm);
    const tapes = {
      neck: { ...tape(-neck, neck, Y(AT.neck)), pin: [-neck, Y(AT.neck)], left: true },
      chest: { ...tape(-chest, chest, Y(AT.chest)), pin: [-chest, Y(AT.chest)], left: true },
      waist: { ...tape(-waist, waist, Y(AT.waist)), pin: [waist, Y(AT.waist)], left: false },
      hips: { ...tape(-hips, hips, Y(AT.hips)), pin: [-hips, Y(AT.hips)], left: true },
      upper_arm: { ...tape(armX - arm / 2, armX + arm / 2, Y(AT.upper_arm)), pin: [armX + arm / 2, Y(AT.upper_arm)], left: false },
      thigh: { ...tape(-legHip - thigh / 2, -legHip + thigh / 2, Y(AT.thigh)), pin: [-legHip - thigh / 2, Y(AT.thigh)], left: true },
      calf: { ...tape(legCalf - calf / 2 * 0.86, legCalf + calf / 2, Y(AT.calf)), pin: [legCalf + calf / 2, Y(AT.calf)], left: false },
      height: { d: null, y: 0, pin: [0, 0], left: false },
    };
    const reach = Math.max(armAt(0.525) + arm * 0.5, hips + 1) + 3;
    return { H, trunk, rightArm, leftArm, head: { cy: Y(0.066), rx: 0.046 * H, ry: 0.066 * H }, tapes,
      box: { x: -reach, y: -3, width: reach * 2, height: H + 5 } };
  }

  let uid = 0;
  function body(geometry, className) {
    const id = "fig" + (++uid);
    const g = geometry, view = `${g.box.x.toFixed(2)} ${g.box.y} ${g.box.width.toFixed(2)} ${g.box.height}`;
    const art = svg("svg", { viewBox: view, class: className, "aria-hidden": "true" });
    const gradient = svg("linearGradient", { id: id + "f", x1: 0, x2: 0, y1: 0, y2: 1 });
    gradient.append(svg("stop", { offset: "0%", class: "figure-stop-top" }), svg("stop", { offset: "100%", class: "figure-stop-bottom" }));
    const shine = svg("radialGradient", { id: id + "s", cx: "38%", cy: "26%", r: "70%" });
    shine.append(svg("stop", { offset: "0%", class: "figure-shine-in" }), svg("stop", { offset: "100%", class: "figure-shine-out" }));
    art.append(svg("defs", null), svg("g", { class: "figure-shape" }));
    art.firstChild.append(gradient, shine);
    const fill = `url(#${id}f)`, glow = `url(#${id}s)`;
    const parts = [smooth(g.leftArm, true), smooth(g.rightArm, true), smooth(g.trunk, true)];
    for (const d of parts) art.lastChild.append(svg("path", { d, fill, class: "figure-skin" }), svg("path", { d, fill: glow, class: "figure-glow" }));
    art.lastChild.append(svg("ellipse", { cx: 0, cy: g.head.cy.toFixed(2), rx: g.head.rx.toFixed(2), ry: g.head.ry.toFixed(2), fill, class: "figure-skin" }),
      svg("ellipse", { cx: 0, cy: g.head.cy.toFixed(2), rx: g.head.rx.toFixed(2), ry: g.head.ry.toFixed(2), fill: glow, class: "figure-glow" }));
    return art;
  }

  // The About figure. `cards` maps a metric to its latest summary card; only measured stations get a tape and a pin.
  function view(cards, onPin) {
    const values = {};
    for (const key of STATIONS) if (cards[key]) values[key] = cards[key].value;
    const measured = STATIONS.filter((key) => cards[key]);
    const g = shape(values);
    const frame = el("div", "figure-box");
    frame.style.aspectRatio = `${g.box.width.toFixed(2)} / ${g.box.height}`;
    const art = body(g, measured.length ? "figure-art" : "figure-art figure-default");
    const tapes = svg("g", { class: "figure-tapes" });
    for (const key of measured) if (g.tapes[key].d) tapes.append(svg("path", { d: g.tapes[key].d, class: "figure-tape" }));
    art.append(tapes);
    frame.append(art);
    const pins = el("div", "figure-pins");
    for (const key of measured) {
      const card = cards[key], spot = g.tapes[key];
      const pin = el("button", spot.left ? "figure-pin pin-left" : "figure-pin",
        el("span", null, el("b", null, card.label), unitText(card.value, card.unit, card.decimals),
          el("small", null, tr("about.pin", { date: fullDay(card.day), source: card.source }))));
      pin.type = "button";
      pin.dataset.pin = key;
      pin.style.left = `${((spot.pin[0] - g.box.x) / g.box.width * 100).toFixed(2)}%`;
      pin.style.top = `${((spot.pin[1] - g.box.y) / g.box.height * 100).toFixed(2)}%`;
      pin.style.setProperty("--leader", key === "height" ? "44px" : spot.left ? "34px" : "30px");
      pin.setAttribute("aria-label", `${card.label}: ${unitText(card.value, card.unit, card.decimals)}, ${tr("about.pin", { date: fullDay(card.day), source: card.source })}`);
      if (onPin) pin.addEventListener("click", () => onPin(key));
      pins.append(pin);
    }
    frame.append(pins);
    frame.setAttribute("role", "img");
    frame.setAttribute("aria-label", measured.length
      ? tr("about.figureLabel", { list: measured.map((key) => `${cards[key].label} ${unitText(cards[key].value, cards[key].unit, cards[key].decimals)}`).join(", ") })
      : tr("about.figureEmpty"));
    return { frame, measured };
  }

  // A small average figure with one tape, for the measurement cards on the Body page.
  function icon(key) {
    const g = shape({});
    const art = body(g, "tape-figure");
    const spot = g.tapes[key];
    if (spot && spot.d) art.append(svg("path", { d: spot.d, class: "tape-line" }));
    else if (key === "height") art.append(svg("path", { d: `M${(g.box.x + 2).toFixed(2)},0V${g.H.toFixed(2)}`, class: "tape-line" }));
    else art.append(svg("path", { d: g.tapes.waist.d, class: "tape-line faint" }));
    return art;
  }

  return { view, icon, shape, STATIONS, DEFAULTS };
})();
