/* The globe: one WebGL canvas that listens to the voice on Speak and to the microphone on My voice. */
const micBins = new Float32Array(1024);
const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);
const orb = { level: 0, work: 0, time: 0, kick: 0, look: [0, 0], aim: [0, 0], tint: TINTS.natural.map(rgb), last: 0, wish: null,
  at: [0, 0], spot: [0, 0], hover: 0, over: 0, pull: [0, 0], turn: [0, 0], roll: [0, 0], held: false, tap: [0, 0, 9] };
const VERT = "attribute vec2 p; varying vec2 v; void main(){ v = p; gl_Position = vec4(p, 0., 1.); }";
const FRAG = `precision highp float; varying vec2 v;
uniform float time, level, work, px, dark, hover; uniform vec2 look, at, pull, turn; uniform vec3 tap; uniform vec3 c0, c1, c2, c3;
float hash(vec3 p){ p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float noise(vec3 x){ vec3 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x), mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x), mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z); }
float fbm(vec3 p){ return noise(p) * .56 + noise(p * 2.03 + 7.) * .29 + noise(p * 4.1 + 3.) * .15; }
mat2 rot(float a){ float s = sin(a), c = cos(a); return mat2(c, -s, s, c); }
void main(){
  float a = atan(v.y, v.x), r = length(v);
  vec3 ring = vec3(cos(a), sin(a), time * .5);
  float R = .74 + level * .07 + (noise(ring * 1.6) - .5) * (.015 + level * .13 + work * .04);
  float far = length(at);                                          // the edge reaches for the pointer
  R += hover * .07 * exp(-3.2 * (1. - dot(v / max(r, 1e-4), at / max(far, 1e-4)))) * smoothstep(.2, .9, far);
  float q = r / R, inside = smoothstep(px, -px, r - R);
  float z = sqrt(max(0., 1. - q * q));
  vec3 n = vec3(v / R, z);
  // Under the pointer the colours are stirred and dragged; a click sends a ring across.
  vec2 d = v / R - at; float near = hover * exp(-dot(d, d) * 5.);
  vec2 m = at + rot(near * 1.3) * d * (1. - near * .2) - pull * near;
  vec2 t = v - tap.xy; float td = length(t), front = tap.z * 1.5;
  float wave = sin((td - front) * 24.) * exp(-pow((td - front) * 5., 2.)) * exp(-tap.z * 1.9);
  m += t / max(td, 1e-3) * wave * .09;
  vec3 o = vec3(m, sqrt(max(0., 1. - min(1., dot(m, m)))));
  o.yz = rot(turn.y) * o.yz; o.xz = rot(turn.x) * o.xz;
  float s = sin(time * .22), c = cos(time * .22);
  vec3 p = vec3(c * o.x + s * o.z, o.y, c * o.z - s * o.x) * 1.15 + vec3(look * .4, 0.);
  vec3 w = vec3(fbm(p + time * .16), fbm(p + 4.7 - time * .13), fbm(p + 9.2 + time * .1));
  float f = fbm(p * 1.1 + (w - .5) * (2.6 + level * 1.8) + vec3(0., -time * .12, 0.));
  float band = smoothstep(.28, .74, f + (n.y * .16));
  vec3 col = mix(c0, c1, smoothstep(0., .42, band));
  col = mix(col, c2, smoothstep(.36, .74, band));
  col = mix(col, c3, smoothstep(.7, 1., band + w.x * .22 - .06));
  float lit = dot(n, normalize(vec3(vec2(-.45, .6) + look * .7, .68)));
  col *= .8 + .28 * lit + level * .12;
  col += c3 * (pow(max(0., lit), 14.) * .22 + max(0., wave) * .25);
  col = mix(col, mix(c3, c2, .35), pow(1. - z, 3.2) * mix(.42, .3, dark));
  float halo = exp(-max(0., r - R) * 9.) * smoothstep(1., .8, r) * (mix(.10, .16, dark) + level * .3) * (1. - inside);
  gl_FragColor = vec4(col * inside + mix(c1, c2, .5) * halo, inside + halo * mix(.9, .5, dark));
}`;
const press = () => view() === "voice" ? record() : current && toggle();
// The Globe icon is a small window into the real globe. The canvas sits still; only the colours move.
function paintLogos(canvas) {
  if (root.dataset.mark !== "globe" && !["settings", "about"].includes(view())) return;
  for (const c of document.querySelectorAll(".logo > canvas")) {
    const size = Math.round(c.clientWidth * Math.min(2, devicePixelRatio || 1)); if (!size) continue;      // only those on screen
    if (c.width !== size) c.width = c.height = size;
    const n = canvas.width * .5, from = (canvas.width - n) / 2, g = c.getContext("2d"); g.drawImage(canvas, from, from, n, n, 0, 0, size, size);
    g.globalCompositeOperation = "multiply"; g.fillStyle = "#a89c96"; g.fillRect(0, 0, size, size); g.globalCompositeOperation = "source-over";      // keeps the head readable on bright colours
  }
}
function startOrb() {
  const box = $("orb"), canvas = box.firstElementChild, gl = canvas.getContext("webgl", { premultipliedAlpha: true, antialias: false });
  if (!gl) { box.classList.add("flat"); return box.onclick = press; }
  let u = null;
  const setup = () => {
    const prog = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, FRAG]]) {
      const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); gl.attachShader(prog, s);
    }
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return box.classList.add("flat");
    gl.useProgram(prog); gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const slot = gl.getAttribLocation(prog, "p"); gl.enableVertexAttribArray(slot); gl.vertexAttribPointer(slot, 2, gl.FLOAT, false, 0, 0);
    u = Object.fromEntries(["time", "level", "work", "px", "dark", "look", "hover", "at", "pull", "turn", "tap", "c0", "c1", "c2", "c3"].map(k => [k, gl.getUniformLocation(prog, k)]));
    canvas.width = 0; box.classList.remove("flat");
  };
  setup();
  // The browser can drop the graphics context (sleep, driver reset): show a still globe, then pick up again.
  canvas.addEventListener("webglcontextlost", e => { e.preventDefault(); u = null; box.classList.add("flat"); });
  canvas.addEventListener("webglcontextrestored", setup);

  // Hover to stir it, drag to spin it, click to ring it (and play or pause).
  const spot = e => { const b = canvas.getBoundingClientRect(); return [(e.clientX - b.left) / b.width * 2 - 1, 1 - (e.clientY - b.top) / b.height * 2]; };
  let moved = 0, from = [0, 0];
  addEventListener("pointermove", e => {
    const p = spot(e), b = canvas.getBoundingClientRect(), f = v => Math.max(-1, Math.min(1, v));
    orb.aim = [f((e.clientX - b.left - b.width / 2) / innerWidth * 1.6), f(-(e.clientY - b.top - b.height / 2) / innerHeight * 1.6)];
    orb.over = orb.held || Math.hypot(...p) < 1 ? 1 : 0;
    if (orb.over) { if (orb.hover < .05) orb.at = p; orb.spot = p; }
    if (orb.held) {
      const dx = p[0] - from[0], dy = p[1] - from[1]; from = p; moved += Math.hypot(dx, dy);
      orb.roll = [dx * 50, dy * 50]; orb.turn = [orb.turn[0] + dx * 1.3, orb.turn[1] + dy * 1.3];
    }
  });
  root.addEventListener("pointerleave", () => orb.over = 0);
  box.onpointerdown = e => { from = orb.spot = spot(e); moved = 0; orb.held = true; box.setPointerCapture(e.pointerId); };
  box.onpointerup = box.onpointercancel = e => { orb.held = false; if (e.pointerType === "touch") orb.over = 0; };
  box.onclick = e => {
    if (moved > .06) return moved = 0;                    // that was a drag
    orb.tap = [...(e.detail ? spot(e) : [0, 0]), 0];
    press();
  };
  (function frame(now) {
    requestAnimationFrame(frame);
    const dt = Math.min(.05, (now - orb.last) / 1000 || 0); orb.last = now;
    let loud = 0;
    if (meter && !audio.paused) { meter.getFloatTimeDomainData(bins); let s = 0; for (const x of bins) s += x * x; loud = Math.min(1, Math.sqrt(s / bins.length) * 4.2); drawWave(); tick(); }
    if (mic.meter && mic.chunks) { mic.meter.getFloatTimeDomainData(micBins); let s = 0; for (const x of micBins) s += x * x; loud = Math.min(1, Math.sqrt(s / micBins.length) * 7); }
    orb.kick *= Math.exp(-dt * 5); loud = Math.max(loud, orb.kick);
    orb.look = orb.look.map((v, i) => v + ((calm.matches ? 0 : orb.aim[i]) - v) * (1 - Math.exp(-dt * 4)));
    const soft = k => 1 - Math.exp(-dt * k), gap = orb.spot.map((a, i) => a - orb.at[i]);      // the stir trails behind the pointer
    orb.hover += ((calm.matches ? 0 : orb.over) - orb.hover) * soft(orb.over ? 7 : 3);
    orb.at = orb.at.map((a, i) => a + gap[i] * soft(10)); orb.pull = orb.pull.map((a, i) => a + (gap[i] * 1.2 - a) * soft(8));
    if (!orb.held) orb.turn = orb.turn.map((a, i) => a + orb.roll[i] * dt);
    orb.roll = orb.roll.map(a => a * Math.exp(-dt * (orb.held ? 12 : 2.2))); orb.tap[2] = Math.min(9, orb.tap[2] + dt);
    orb.level += (loud - orb.level) * (1 - Math.exp(-dt * (loud > orb.level ? 18 : 6)));       // quick to rise, slow to settle
    orb.work += ((busy ? 1 : 0) - orb.work) * (1 - Math.exp(-dt * 3));
    orb.time += dt * (calm.matches ? .12 : .55 + orb.work * 1.9 + orb.level * 2.4);
    const want = TINTS[preview || orb.wish || (busy || !current || audio.paused ? delivery() : current.style)];
    want.map(rgb).forEach((c, i) => c.forEach((x, j) => orb.tint[i][j] += (x - orb.tint[i][j]) * (1 - Math.exp(-dt * 3.5))));
    if (!u) return;
    const size = Math.round(canvas.clientWidth * Math.min(2, devicePixelRatio || 1)) || 240;      // still drawn for the icon when the globe is off screen
    if (canvas.width !== size) { canvas.width = canvas.height = size; gl.viewport(0, 0, size, size); }
    gl.uniform1f(u.time, orb.time); gl.uniform1f(u.level, calm.matches ? orb.level * .4 : orb.level); gl.uniform1f(u.work, orb.work);
    gl.uniform1f(u.px, 2.5 / size); gl.uniform1f(u.dark, document.documentElement.dataset.theme === "dark" ? 1 : 0);
    gl.uniform2fv(u.look, orb.look); gl.uniform1f(u.hover, orb.hover); gl.uniform2fv(u.at, orb.at); gl.uniform2fv(u.pull, orb.pull); gl.uniform2fv(u.turn, orb.turn); gl.uniform3fv(u.tap, orb.tap);
    orb.tint.forEach((c, i) => gl.uniform3fv(u["c" + i], c));
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.drawArrays(gl.TRIANGLES, 0, 3); paintLogos(canvas);
  })(0);
}
