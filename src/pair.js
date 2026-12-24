/* Two copies separate at the corners. The pointer follows the rows of the top sheet. */
const { Cam, facing, fit, proj, rings, prism, solid, put, mk, seg, unproj, clamp,
        spring, stepS, pointer, register, disposer } = HL;

function mount({ stage, svg, read }, value) {
  const bag = disposer();
  const C = Cam(45, 0.5, 1.83);
  fit(C, [[0, 0, 62], [109, 132, 0], [0, 132, 0], [109, 0, 0]], 200, 164);
  const P = proj(C), front = facing(C);
  const gap = spring(23);
  let reach = value, active = -1, previous = -1;
  function sheet(x, y) {
    const [ring, inset] = rings(x, y, x + 97, y + 119, 6, 1.1);
    const plate = solid(svg);
    const heading = mk("path", { class: "nf" }, svg);
    const lines = Array.from({ length: 5 }, () => mk("path", { class: "nf lo" }, svg));
    function draw(z) {
      put(plate, prism(P, front, ring, inset, z - 3, z));
      const rule = (a, b, v) => seg(P(x + a, y + v, z), P(x + b, y + v, z));
      heading.setAttribute("d", rule(12, 41, 14) + rule(12, 32, 20) + rule(67, 85, 14) +
          rule(12, 85, 29) + rule(12, 85, 93) + rule(66, 85, 102));
      lines.forEach((line, i) => {
        const v = 40 + i * 11;
        line.setAttribute("d", rule(12, [45, 56, 39, 51, 42][i], v) + rule(70, 85, v));
      });
    }
    return { draw, lines };
  }
  const bottom = sheet(0, 13);
  bottom.draw(5);
  const top = sheet(12, 0);
  const loop = register(stage, dt => {
    const moving = stepS(gap, dt);
    if (previous !== gap.x) top.draw(5 + gap.x);
    previous = gap.x;
    return moving;
  });
  function select(index) {
    active = index;
    top.lines.forEach((line, i) => line.classList.toggle("hi", i === (index < 0 ? 1 : index)));
    gap.t = index < 0 ? 23 : 23 + reach * (1 - index / 7);
    read.textContent = index < 0 ? "rest" : "line " + (index + 1);
    loop.wake();
  }
  bag.add(pointer(stage, {
    move([sx, sy]) {
      const [x, y] = unproj(C, sx, sy, 28);
      const next = x < 9 || x > 112 || y < -3 || y > 122 ? -1 : clamp(Math.round((y - 40) / 11), 0, 4);
      if (next !== active) select(next);
    },
    leave() { select(-1); }
  }));
  top.draw(28);
  select(-1);
  bag.add(loop.unregister);
  bag.add(() => svg.replaceChildren());
  return { set(v) { reach = v; select(active); }, destroy: bag.dispose };
}

hairline({
  name: "pair",
  means: "Trace a row on the invoice to lift it from the purchase order.",
  rules: [1, 3, 4, 5, 7, 9, 10],
  range: [8, 22, 34],
  tour: [[231, 142], [200, 158], [174, 171], null],
  mount
});
