/* world3d.js — WORLD3D: a small three.js world for story beats a camera could not film, lit and exposed to read as
   photography (v5.3).

   A scene builds its place once (ground, objects, lamps). After that every frame is posed from scratch: W.pose(t, fn)
   first puts the world back to the state it was sealed in (every object's place, parent, material and geometry, every
   light, material value, shader uniform, the camera, the fog and the gains: the full list is at W.seal), and only then
   runs the scene's pose function. So a cold __seek(t) and a stepped render draw the same picture, with no reset code in
   the scene. Two things are not put back, the vertices of a geometry and the pixels of a texture: a pose that writes
   them writes them on every frame. The picture is then developed by lib/filmback.js (motion blur, depth of field, bloom,
   glare, grain). The GL canvas itself is not meant to be shown.

     WORLD3D.load(url)                 three, once, by dynamic import of the project's own copy; a remote address is refused
     WORLD3D.create(host, o)           the world W. o: { look: 'dawn' | 'night' | {...}, dpr, aa: true, seed: 31 }
                                       renderer: ACES filmic tone mapping, sRGB output, drawing buffer kept;
                                       exponential fog; a shader sky dome with a low sun and a cloud band; stars;
                                       hemisphere, sun and fill lights; one practical key light (W.key)
     W.points().add(x, y, z, colour, size).build()     additive light points (lamps), size = metres of glow
     W.pools().add(x, z, radius, colour).build()       the soft pools those lamps throw on the ground
     W.glow(colour, size, [x, y, z])                    one additive glow sprite (a beacon, a headlight)
     W.noiseTex / stripeTex / windowTex / canvasTex     seeded procedural textures; no image files
     W.mat(kind, params)                                'standard' | 'lambert' | 'basic', colours given as hex
     W.slab / paint / solid / instanced / water         ground, markings, merged solids, repeats, a water surface
     W.view / aim / shot / project                      camera by target or by direction, one move, world -> stage px
     W.pose(t, fn) / W.draw(t, fn) / W.render()         one frame, from scratch
     W.digest() / WORLD3D.audit(W, fn, times)           proof that the posed world depends on t alone

   Units are metres, y is up. Colours: every hex a scene passes is the colour it wants to see. Lit materials get it in
   linear light (W.mat, W.color), whatever THREE.ColorManagement.enabled says, so a page that also uses lib/title3d.js
   (which switches colour management off) renders the same world. The sky, the lamps and the water are written in display
   values; W.exposure moves the lit surfaces, W.skyGain the sky and the water, W.lightGain the lamps.

   Rules the kit keeps for you
     - a lamp is drawn a little nearer in depth only, so the surface it sits on does not cut it;
     - a glow sprite is lifted until its centre is 0.42 of its size above the ground (W.glow, WORLD3D.clearY): lower, the
       ground cuts a hard edge through it;
     - a shader that fails to compile stops the frame with the compiler's message (W.render throws) instead of drawing black;
     - an object added after the world was sealed stops the frame with a sentence: it would not be reset;
     - a colour that is not a hex or [r, g, b], a look value the kit does not have and a camera with no place are errors
       with a sentence: each of them would otherwise draw a black or a wrongly lit frame without a word.

   Loading (three is ESM-only; from the project's node_modules, never a CDN):
     <script src="lib/world3d.js"></script><script src="lib/filmback.js"></script>
     const ready = WORLD3D.load('../node_modules/three/build/three.module.js').then(build);
     window.__seek = t => ready.then(() => frame(t));       // the renderer awaits the promise
   Every worker page of the renderer that builds a world holds its own GL context. A world built when the page loads is
   built in all of them: render that scene with ONE worker, or build the world on the first frame inside its beat, so
   that only a page whose frames reach the beat holds one (references/real-footage-and-3d.md, section 6).
   A module import from a file: page needs Chrome's --allow-file-access-from-files: render_frames.js and the studio's tap
   pass it; scripts/shot.js does not, so a still of a world is a tap (python tools/studio.py --tap <t>).

   Node (no browser): node lib/world3d.js --selftest [--three <path to three.module.js>] [--scene <scene.html>]
   JSON out; exit 0 ok, 1 findings, 2 usage. Checks that need three are skipped with a note ("skipped" in the JSON) when
   it is not installed and nothing asked for it. A --three that cannot be loaded, and a --scene that cannot be run because
   three is missing, are findings: the run was asked to check something and did not.
   --scene runs a scene's own script with a stub renderer (no pixel is drawn): it must set the render contract, build a
   world, and give the same world for the same t whatever was drawn before. It takes a scene that loads these two libs
   and nothing else (a 3D shot kept in its own scene file, as the demo is). The page it runs in has elements, styles and
   attributes and nothing that measures layout. Without --scene the demo scene beside this lib is run when it is there.
   The scene's script runs in a separate context that is given no require, no process and no file system. That is not
   a sandbox: run your own scenes only. */
(function (root) {
  'use strict';
  const IS_NODE = typeof window === 'undefined';
  const STAGE_W = 1280, STAGE_H = 720, GROUND_CLEAR = 0.42, MAX_WATER_LAMPS = 8;
  const W3 = { W: STAGE_W, H: STAGE_H, GROUND_CLEAR, MAX_WATER_LAMPS };
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x)), lerp = (a, b, u) => a + (b - a) * u;
  const sst = (a, b, x) => { const u = clamp((x - a) / (b - a), 0, 1); return u * u * (3 - 2 * u); };
  /* seeded generator (multiplicative congruential): the same seed builds the same world on every machine */
  const rng = seed => { let s = ((Math.floor(seed) % 2147483646) + 2147483646) % 2147483646 + 1; return () => { s = (s * 16807) % 2147483647; return (s - 1) / 2147483646; }; };
  W3.clamp = clamp; W3.lerp = lerp; W3.sst = sst; W3.rng = rng;

  /* ---------- colour: a hex (or [r, g, b] in display values 0..1) -> display values, or the same colour in linear light.
     Any other form is an error: a colour name or a three-digit hex would otherwise be read as black or as another colour. ---------- */
  const badColour = c => { throw new Error('world3d.js: a colour is a hex number (0xffa868), a "#rrggbb" string or [r, g, b] in display values 0 to 1 (got ' + JSON.stringify(c) + ')'); };
  const hexOf = c => (typeof c === 'number' && c >= 0 && c <= 0xffffff && c === Math.floor(c)) ? c : (typeof c === 'string' && /^#?[0-9a-f]{6}$/i.test(c)) ? parseInt(c.replace('#', ''), 16) : badColour(c);
  const s2l = c => c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  W3.rgb = c => { if (Array.isArray(c)) { if (c.length !== 3 || !c.every(v => typeof v === 'number' && isFinite(v))) badColour(c); return [c[0], c[1], c[2]]; }
    const h = hexOf(c); return [((h >> 16) & 255) / 255, ((h >> 8) & 255) / 255, (h & 255) / 255]; };
  W3.lin = c => W3.rgb(c).map(s2l);
  /* lamp colours in display values (the shader adds them to the picture) */
  W3.LAMP = { white: [1, 0.92, 0.78], flood: [1, 0.9, 0.7], sodium: [1, 0.62, 0.22], amber: [1, 0.6, 0.16], red: [1, 0.16, 0.12], green: [0.2, 1, 0.42], blue: [0.22, 0.42, 1], cool: [0.78, 0.88, 1] };

  /* ---------- looks: every number that decides how the place is lit. Sky colours are display values. ---------- */
  W3.LOOKS = {
    dawn: { zenith: [0.006, 0.014, 0.030], mid: [0.012, 0.050, 0.078], horizon: [0.050, 0.130, 0.165], below: [0.012, 0.028, 0.036],
      glow: [0.96, 0.50, 0.30], band: [0.92, 0.46, 0.34], core: [1.0, 0.80, 0.52], cloudDark: [0.010, 0.030, 0.045], cloudLit: [0.95, 0.44, 0.30], clouds: 1,
      sunAz: -10, sunEl: 4.7, sun: 2.3, sunColor: 0xffa868, hemi: 1.05, hemiSky: 0x6d8fa6, hemiGround: 0x0c1114, fill: 0.32, fillColor: 0x5c8fb4,
      fog: 0x050c11, fogDensity: 0.00026, exposure: 1.05, lightGain: 2.1, skyGain: 1, starGain: 0.9 },
    night: { zenith: [0.004, 0.008, 0.018], mid: [0.006, 0.016, 0.030], horizon: [0.014, 0.030, 0.046], below: [0.006, 0.012, 0.018],
      glow: [0.10, 0.13, 0.17], band: [0.08, 0.10, 0.13], core: [0, 0, 0], cloudDark: [0.006, 0.012, 0.020], cloudLit: [0.07, 0.09, 0.12], clouds: 0.7,
      sunAz: -10, sunEl: 18, sun: 0.22, sunColor: 0x9db4d6, hemi: 0.42, hemiSky: 0x4a607a, hemiGround: 0x07090b, fill: 0.10, fillColor: 0x40587a,
      fog: 0x03070a, fogDensity: 0.00030, exposure: 1.10, lightGain: 2.4, skyGain: 1, starGain: 1.5 }
  };
  /* a checked look. L: a name, or an object of look values laid over `base` (dawn when none is given). A value a look
     does not have, a sky colour that is not [r, g, b] and a number that is not a number are errors: a mistyped `sunAZ`
     or a hex where the sky wants display values would otherwise light the whole place wrongly without a word. */
  const LOOK_SKY = ['zenith', 'mid', 'horizon', 'below', 'glow', 'band', 'core', 'cloudDark', 'cloudLit'], LOOK_HEX = ['sunColor', 'hemiSky', 'hemiGround', 'fillColor', 'fog'];
  W3.lookOf = (L, base) => {
    const names = Object.keys(W3.LOOKS).join(', '), known = Object.keys(W3.LOOKS.dawn);
    if (typeof L === 'string') { if (!Object.prototype.hasOwnProperty.call(W3.LOOKS, L)) throw new Error('world3d.js: unknown look "' + L + '" (have: ' + names + ')'); }
    else if (!L || typeof L !== 'object' || Array.isArray(L)) throw new Error('world3d.js: a look is a name (' + names + ') or an object of look values (got ' + JSON.stringify(L) + ')');
    else Object.keys(L).forEach(k => { if (known.indexOf(k) < 0) throw new Error('world3d.js: unknown look value "' + k + '" (a look has: ' + known.join(', ') + ')'); });
    const q = typeof L === 'string' ? Object.assign({}, W3.LOOKS.dawn, W3.LOOKS[L]) : Object.assign({}, base || W3.LOOKS.dawn, L);
    known.forEach(k => { const v = q[k];
      if (LOOK_SKY.indexOf(k) >= 0) { if (!Array.isArray(v) || v.length !== 3 || !v.every(x => typeof x === 'number' && isFinite(x))) throw new Error('world3d.js: look.' + k + ' is a sky colour, [r, g, b] in display values 0 to 1 (got ' + JSON.stringify(v) + ')'); }
      else if (LOOK_HEX.indexOf(k) >= 0) { try { W3.rgb(v); } catch (e) { throw new Error('world3d.js: look.' + k + ': ' + String(e.message).replace('world3d.js: ', '')); } }
      else if (typeof v !== 'number' || !isFinite(v)) throw new Error('world3d.js: look.' + k + ' is a number (got ' + JSON.stringify(v) + ')'); });
    return q;
  };

  /* ---------- three: resolved once through a dynamic import of the project's copy ---------- */
  let T = null, loadP = null;
  const need = () => { if (!T) throw new Error("world3d.js: three is not loaded yet: await WORLD3D.load('../node_modules/three/build/three.module.js') before building a world"); return T; };
  W3.use = three => { T = three; return W3; };                                  // a page that already holds three (a classic bundle), or a test
  /* the absolute address three will be imported from; anything but a local file or this machine is refused */
  W3.resolve = (url, base) => {
    let u = String(url), abs; if (/^[a-z]:[\\/]/i.test(u)) u = 'file:///' + u.replace(/\\/g, '/');        // a Windows path with a drive letter is a file on this machine
    try { abs = new URL(u, base).href; } catch (e) { throw new Error('world3d.js: cannot resolve the path to three (' + u.slice(0, 80) + ') against ' + (base ? 'the page ' + String(base).slice(0, 80) : 'a page that has no address')); }
    if (!/^file:\/\/\//i.test(abs) && !/^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(:\d+)?\//i.test(abs))
      throw new Error('world3d.js: three is loaded from the project (a path under node_modules), never from another host: ' + abs.slice(0, 80));
    return abs;
  };
  W3.load = url => {
    if (T) return Promise.resolve(T);
    if (root.THREE && root.THREE.WebGLRenderer) { T = root.THREE; return Promise.resolve(T); }
    if (!url) return Promise.reject(new Error("world3d.js: WORLD3D.load needs the path to three, for example WORLD3D.load('../node_modules/three/build/three.module.js')"));
    if (!loadP) {
      let abs;
      try { abs = W3.resolve(url, (root.document && root.document.baseURI) || (root.location && root.location.href)); } catch (e) { return Promise.reject(e); }
      loadP = import(abs).then(m => { T = m; if (!root.THREE) root.THREE = m; return m; });   // ColorManagement is left as the page has it
    }
    return loadP;
  };

  /* ---------- pure helpers a scene may use ---------- */
  W3.mixDir = (a, b, u) => { const v = [lerp(a[0], b[0], u), lerp(a[1], b[1], u), lerp(a[2], b[2], u)], l = Math.hypot(v[0], v[1], v[2]) || 1; return [v[0] / l, v[1] / l, v[2] / l]; };
  W3.clearY = (size, y, ground) => Math.max(y, (ground || 0) + GROUND_CLEAR * size);
  W3.sunDir = (az, el) => { const a = az * Math.PI / 180, e = el * Math.PI / 180; return [Math.cos(e) * Math.cos(a), Math.sin(e), Math.cos(e) * Math.sin(a)]; };
  /* seeded grey noise with rare specks (asphalt, concrete, cast iron): RGBA bytes */
  W3.noiseBytes = (size, base, amp, seed, speck) => { const r = rng(seed), d = new Uint8ClampedArray(size * size * 4);
    for (let i = 0; i < size * size; i++) { const n = (r() - 0.5) * amp + (r() < (speck || 0) ? (r() - 0.35) * amp * 3 : 0); d[i * 4] = base[0] + n; d[i * 4 + 1] = base[1] + n; d[i * 4 + 2] = base[2] + n; d[i * 4 + 3] = 255; }
    return d; };
  /* seeded smooth noise that tiles (clouds, ripples): a sum of 42 waves in three bands, each with a whole number of
     cycles across the tile in x and in y, so the tile repeats exactly and no lattice shows (noise interpolated on a grid
     shows its grid as lines when it is seen at a grazing angle). Mean 0.5, deviation 0.2: RGBA bytes */
  W3.smoothBytes = (size, seed) => { const r = rng(seed), acc = new Float32Array(size * size), d = new Uint8ClampedArray(size * size * 4), waves = [];
    [[2, 5, 1.0], [6, 12, 0.55], [13, 26, 0.3]].forEach(b => { for (let k = 0; k < 14; k++) { const ang = r() * Math.PI, m = b[0] + r() * (b[1] - b[0]), kx = Math.round(Math.cos(ang) * m), ky = Math.round(Math.sin(ang) * m);
      waves.push([kx === 0 && ky === 0 ? 1 : kx, ky, r() * 6.283185307, b[2] * (0.6 + 0.8 * r())]); } });
    const step = 6.283185307 / size; let sum2 = 0;
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) { let v = 0; for (let k = 0; k < waves.length; k++) { const w = waves[k]; v += w[3] * Math.cos(step * (w[0] * x + w[1] * y) + w[2]); } acc[y * size + x] = v; sum2 += v * v; }
    const sd = Math.sqrt(sum2 / (size * size)) || 1;
    for (let i = 0; i < size * size; i++) { const v = clamp(0.5 + acc[i] / sd * 0.2, 0, 1) * 255; d[i * 4] = d[i * 4 + 1] = d[i * 4 + 2] = v; d[i * 4 + 3] = 255; }
    return d; };
  /* three such fields in the red, green and blue channels: one texture read gives a ripple's two tilts and its sparkle */
  W3.rippleBytes = (size, seed) => { const a = W3.smoothBytes(size, seed), b = W3.smoothBytes(size, seed + 1), c = W3.smoothBytes(size, seed + 2);
    for (let i = 0; i < size * size; i++) { a[i * 4 + 1] = b[i * 4]; a[i * 4 + 2] = c[i * 4]; } return a; };
  W3.M4 = (x, y, z, rx, ry, rz, sx, sy, sz) => { need(); return new T.Matrix4().compose(new T.Vector3(x || 0, y || 0, z || 0), new T.Quaternion().setFromEuler(new T.Euler(rx || 0, ry || 0, rz || 0)), new T.Vector3(sx == null ? 1 : sx, sy == null ? 1 : sy, sz == null ? 1 : sz)); };
  /* coloured parts [{ g: geometry, m: Matrix4, c: hex }] -> one geometry with position, normal and a linear vertex colour */
  W3.merged = parts => { need(); const P = [], N = [], C = [];
    parts.forEach(pt => { const g = pt.g.index ? pt.g.toNonIndexed() : pt.g.clone(); if (pt.m) g.applyMatrix4(pt.m);
      const p = g.attributes.position.array, n = g.attributes.normal.array, c = W3.lin(pt.c == null ? 0x808080 : pt.c);
      for (let i = 0; i < p.length; i++) { P.push(p[i]); N.push(n[i]); } for (let i = 0; i < p.length / 3; i++) C.push(c[0], c[1], c[2]); });
    const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); g.setAttribute('color', new T.Float32BufferAttribute(C, 3)); return g; };
  /* rings of points (each ring closed, all the same length) -> a skinned surface: a hull, a fuselage, a tank */
  W3.loft = (rings, uvFn) => { need(); const n = rings.length, m = rings[0].length, P = [], U = [], I = [];
    for (let i = 0; i < n; i++) for (let j = 0; j <= m; j++) { const p = rings[i][j % m]; P.push(p[0], p[1], p[2]); const uv = uvFn ? uvFn(i, j, n, m) : [i / (n - 1), j / m]; U.push(uv[0], uv[1]); }
    for (let i = 0; i < n - 1; i++) for (let j = 0; j < m; j++) { const a = i * (m + 1) + j, b = a + 1, c = a + m + 1, e = c + 1; I.push(a, c, b, b, c, e); }
    const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('uv', new T.Float32BufferAttribute(U, 2)); g.setIndex(I); g.computeVertexNormals(); return g; };

  /* ---------- shaders. Written so that no value can leave its domain: powers are products, every division has a floor,
     every arcsine a clamp, every smoothstep rising edges. Integer literals appear only as array sizes and loop bounds. ---------- */
  /* the sky as a function of a direction: zenith, mid and horizon colours, a glow round the sun's bearing, a thin band on
     the horizon, the sun's own core. The water reflects the same function, so its mirror always agrees with the dome. */
  const SKY_FN = [
    'uniform vec3 uSun, uZenith, uMid, uHorizon, uGlow, uBand, uCore;',
    'vec3 w3Sky(vec3 d, out float glow, out float band){',
    '  float h = clamp(asin(clamp(d.y, -1.0, 1.0)) / 1.5708, 0.0, 1.0);',
    '  vec3 c = mix(uHorizon, uMid, smoothstep(0.0, 0.15, h));',
    '  c = mix(c, uZenith, smoothstep(0.10, 0.60, h));',
    '  vec2 dh = d.xz / max(length(d.xz), 0.0001), sh = uSun.xz / max(length(uSun.xz), 0.0001);',
    '  float az = max(dot(dh, sh), 0.0);',
    '  float az3 = az * az * az, az9 = az3 * az3 * az3, az36 = az9 * az9 * az9 * az9;',
    '  glow = az9 * exp(-h * 11.0);',
    '  band = az3 * exp(-h * 38.0);',
    '  c = mix(c, uGlow, clamp(glow * 1.05, 0.0, 1.0));',
    '  c = mix(c, uBand, band * 0.6);',
    '  c += uCore * az36 * exp(-h * 20.0) * 0.85;',
    '  return c; }'].join('\n');
  const SKY_VS = 'varying vec3 vDir;\nvoid main(){ vDir = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }';
  const SKY_FS = [
    'varying vec3 vDir;',
    'uniform sampler2D uNoise; uniform vec3 uBelow, uCloudDark, uCloudLit; uniform float uGain, uCloud;',
    SKY_FN,
    'void main(){',
    '  vec3 d = vDir / max(length(vDir), 0.0001);',
    '  float glow; float band;',
    '  vec3 c = w3Sky(d, glow, band);',
    '  float h = clamp(asin(clamp(d.y, -1.0, 1.0)) / 1.5708, 0.0, 1.0);',
    '  vec2 dh = d.xz / max(length(d.xz), 0.0001), sh = uSun.xz / max(length(uSun.xz), 0.0001);',
    '  float a = atan(dh.x * sh.y - dh.y * sh.x, dot(dh, sh) + 0.00001) / 6.2832;',      // bearing from the sun: the wrap is behind the viewer of a sunrise
    '  vec2 uv = vec2(a * 4.0, h * 7.0);',
    '  float n = texture2D(uNoise, uv).r * 0.62 + texture2D(uNoise, uv * vec2(3.0, 2.6) + 0.37).r * 0.38;',
    '  float cl = smoothstep(0.56, 0.74, n) * smoothstep(0.012, 0.05, h) * (1.0 - smoothstep(0.20, 0.40, h)) * uCloud;',
    '  vec3 lit = mix(uCloudDark, uCloudLit, clamp(glow * 1.7 + band, 0.0, 1.0) * 0.9);',
    '  c = mix(c, lit, cl * 0.82);',
    '  c = mix(c, uBelow, 1.0 - smoothstep(-0.015, 0.0, d.y));',
    '  gl_FragColor = vec4(c * uGain, 1.0); }'].join('\n');
  /* a lamp: a point sprite whose size falls with distance but never below a few pixels, the way a far lamp still reads in a
     photograph; brightness falls with haze; depth is pulled toward the lens so the ground does not cut the lamp */
  const PT_VS = [
    'attribute vec3 aColor; attribute float aSize;',
    'uniform float uScale, uGain, uMin, uHaze, uLift;',
    'varying vec3 vColor; varying float vGain; varying float vSoft;',
    'void main(){',
    '  vec4 mv = modelViewMatrix * vec4(position, 1.0);',
    '  gl_Position = projectionMatrix * mv;',
    '  float d = max(-mv.z, 1.0);',
    '  vec4 nearer = mv; nearer.xyz *= max(d - (uLift + 0.012 * d), 0.5) / d;',
    '  vec4 cn = projectionMatrix * nearer;',
    '  gl_Position.z = cn.z / max(cn.w, 0.000001) * gl_Position.w;',
    '  float px = aSize * uScale / d;',
    '  gl_PointSize = clamp(px, uMin, uMin * 22.0);',
    '  vSoft = clamp((px - uMin) / max(uMin * 2.0, 0.000001), 0.0, 1.0);',
    '  vGain = uGain * exp(-d * uHaze) * mix(0.62, 1.0, vSoft);',
    '  vColor = aColor; }'].join('\n');
  const PT_FS = [
    'varying vec3 vColor; varying float vGain; varying float vSoft;',
    'void main(){',
    '  float r = length(gl_PointCoord - 0.5) * 2.0;',
    '  float wide = exp(-r * r * 36.0) + 0.3 * exp(-r * r * 5.0);',                         // a small hot core and a long soft halo: a flat white disc reads as drawn
    '  float tight = 1.0 - smoothstep(0.25, 1.0, r);',
    '  float a = mix(tight, wide, vSoft) * (1.0 - smoothstep(0.7, 1.0, r));',
    '  gl_FragColor = vec4(vColor * a * vGain, 1.0); }'].join('\n');
  /* water: a mirror of the sky function with Fresnel, ripples of three sizes that bend the mirror (each fades out by the
     size of a pixel on the water, not by mip level), and the two things a rippled surface does to a light: a column under
     the sun and a streak under each lamp. Both come from one slope figure (uRough): a ripple can send a light to the lens
     only where the tilt it needs is within that slope. The water does not mirror objects. */
  const WATER_VS = 'varying vec3 vWorld;\nvoid main(){ vec4 w = modelMatrix * vec4(position, 1.0); vWorld = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }';
  const WATER_FS = [
    'varying vec3 vWorld;',
    'uniform sampler2D uRippleMap; uniform float uTime, uRipple, uRough, uGlitter, uGain, uLampGain; uniform vec3 uDeep;',
    'uniform vec3 uLampPos[' + MAX_WATER_LAMPS + ']; uniform vec3 uLampCol[' + MAX_WATER_LAMPS + '];',
    SKY_FN,
    'void main(){',
    '  vec3 toCam = cameraPosition - vWorld; float dist = max(length(toCam), 0.001); vec3 V = toCam / dist;',
    '  vec2 p = vWorld.xz;',
    '  float foot = max(length(dFdx(p)), length(dFdy(p)));',                                                      // metres of water under one pixel, along the line of sight
    '  float w1 = clamp(1.0 - foot * 0.5525, 0.0, 1.0), w2 = clamp(1.0 - foot * 2.405, 0.0, 1.0), w3 = clamp(1.0 - foot * 0.1235, 0.0, 1.0);',   // a ripple is gone once a pixel covers 0.15 of its length: far water is a smooth mirror (later, it would show as stripes along the line of sight)
    '  vec3 n1 = texture2D(uRippleMap, p * 0.085 + uTime * vec2(0.021, 0.013)).rgb - 0.5;',                       // wavelets about 12 m long
    '  vec3 n2 = texture2D(uRippleMap, p * 0.37 + vec2(0.37, 0.61) - uTime * vec2(0.05, 0.07)).rgb - 0.5;',       // ripples under 3 m
    '  vec3 n3 = texture2D(uRippleMap, p * 0.019 - uTime * vec2(0.006, 0.004)).rgb - 0.5;',                       // a slow swell
    '  vec2 tilt = (n1.rg * 0.6 * w1 + n2.rg * 0.6 * w2 + n3.rg * 0.3 * w3) * uRipple;',
    '  vec3 N = vec3(tilt.x, 1.0, tilt.y); N = N / max(length(N), 0.0001);',
    '  vec3 R = reflect(-V, N); R.y = abs(R.y) + 0.002; R = R / max(length(R), 0.0001);',
    '  float glow; float band;',
    '  vec3 sky = w3Sky(R, glow, band);',
    '  float f = clamp(1.0 - dot(N, V), 0.0, 1.0); float f2 = f * f;',
    '  vec3 c = mix(uDeep, sky, 0.02 + 0.98 * f2 * f2 * f);',
    '  vec2 toP = p - cameraPosition.xz; float dP = max(length(toP), 0.001); vec2 hp = toP / dP;',
    '  float hc = max(cameraPosition.y - vWorld.y, 0.05);',
    '  float el = atan(hc, dP);',
    '  float sparkle = 1.0 + 1.1 * n2.b * w2 + 0.7 * n1.b * w1;',
    '  float s2 = 2.0 * uRough * uRough + 0.000001;',
    '  float wAz = 2.0 * uRough * sin(el) + 0.003;',
    '  vec2 hs = uSun.xz / max(length(uSun.xz), 0.0001);',
    '  float es = asin(clamp(uSun.y, 0.0, 1.0));',
    '  float dazS = hp.x * hs.y - hp.y * hs.x;',
    '  float tauS = 0.5 * (el - es);',
    '  c += uCore * uGlitter * sparkle * step(0.0, dot(hp, hs)) * exp(-dazS * dazS / (wAz * wAz)) * exp(-tauS * tauS / s2);',
    '  for (int i = 0; i < ' + MAX_WATER_LAMPS + '; i++) {',
    '    vec2 toL = uLampPos[i].xz - cameraPosition.xz; float dL = max(length(toL), 0.001); vec2 hl = toL / dL;',
    '    float hL = max(uLampPos[i].y - vWorld.y, 0.05);',
    '    float daz = hp.x * hl.y - hp.y * hl.x;',
    '    float tau = 0.5 * (el - atan(hL, max(dL - dP, 0.05)));',
    '    c += uLampCol[i] * uLampGain * sparkle * step(0.0, dot(hp, hl)) * step(dP, dL) * exp(-daz * daz / (wAz * wAz)) * exp(-tau * tau / s2);',
    '  }',
    '  gl_FragColor = vec4(c * uGain, 1.0); }'].join('\n');
  W3.SHADERS = { sky: { vs: SKY_VS, fs: SKY_FS }, points: { vs: PT_VS, fs: PT_FS }, water: { vs: WATER_VS, fs: WATER_FS } };

  /* ========================================================================================================
     WORLD3D.create(host, o) -> W
     host: the element the GL canvas is appended to (lib/filmback.js hides it and shows the developed frame), or null.
     o: { look: 'dawn' | 'night' | { ...WORLD3D.LOOKS.dawn, sun: 1.8 }, dpr (default devicePixelRatio), aa: true, seed: 31,
          canvas, renderer, document (tests) }
     ======================================================================================================== */
  W3.create = (host, o) => {
    o = o || {}; need();
    const doc = o.document || root.document;
    const mk = (w, h) => { const c = doc.createElement('canvas'); c.width = w; c.height = h; return c; };
    const look0 = W3.lookOf(o.look == null ? 'dawn' : o.look);
    const col = c => (c && c.isColor) ? c : (l => new T.Color().setRGB(l[0], l[1], l[2]))(W3.lin(c));      // linear, and not through ColorManagement
    const v3 = a => new T.Vector3(a[0], a[1], a[2]);
    const W = { T, t: 0, exposure: look0.exposure, lightGain: look0.lightGain, skyGain: look0.skyGain, starGain: look0.starGain, errors: [] };

    /* renderer */
    const canvas = o.canvas || mk(STAGE_W, STAGE_H);
    if (!o.canvas) { canvas.className = 'w3d'; canvas.setAttribute('data-diegetic', '');
      canvas.style.cssText = 'position:absolute;left:0;top:0;width:' + STAGE_W + 'px;height:' + STAGE_H + 'px;display:block;pointer-events:none';
      if (host && host.appendChild) host.appendChild(canvas); }
    const renderer = o.renderer || new T.WebGLRenderer({ canvas, antialias: o.aa !== false, alpha: false, preserveDrawingBuffer: true, stencil: false });
    renderer.setPixelRatio(o.dpr || root.devicePixelRatio || 1); renderer.setSize(STAGE_W, STAGE_H, false);
    renderer.outputColorSpace = T.SRGBColorSpace; renderer.toneMapping = T.ACESFilmicToneMapping; renderer.toneMappingExposure = look0.exposure;
    if (renderer.debug) renderer.debug.onShaderError = (gl, program, vs, fs) => {
      W.errors.push([gl.getProgramInfoLog(program), gl.getShaderInfoLog(vs), gl.getShaderInfoLog(fs)].filter(Boolean).join(' | ').replace(/\s+/g, ' ').slice(0, 900)); };
    const scene = new T.Scene(), cam = new T.PerspectiveCamera(40, STAGE_W / STAGE_H, 1, 60000);
    scene.fog = new T.FogExp2(col(look0.fog), look0.fogDensity);
    Object.assign(W, { scene, cam, renderer, canvas });

    /* textures */
    const tex = (c, rep, data) => { const t = new T.CanvasTexture(c); if (rep) { t.wrapS = t.wrapT = T.RepeatWrapping; t.repeat.set(rep[0], rep[1]); } if (!data) t.colorSpace = T.SRGBColorSpace; t.anisotropy = 8; return t; };
    const dataTex = (bytes, size, rep, srgb, mips, aniso) => { const t = new T.DataTexture(new Uint8Array(bytes.buffer), size, size, T.RGBAFormat); t.wrapS = t.wrapT = T.RepeatWrapping; if (rep) t.repeat.set(rep[0], rep[1]);
      t.magFilter = T.LinearFilter; t.minFilter = mips ? T.LinearMipmapLinearFilter : T.LinearFilter; t.generateMipmaps = !!mips; if (srgb) t.colorSpace = T.SRGBColorSpace; t.anisotropy = aniso || 1; t.needsUpdate = true; return t; };
    /* q: { size: 256, base: [r, g, b] 0..255, amp: 40, seed: 1, speck: 0, repeat: [u, v] } */
    W.noiseTex = q => { q = q || {}; const size = q.size || 256; return dataTex(W3.noiseBytes(size, q.base || [128, 128, 128], q.amp == null ? 40 : q.amp, q.seed == null ? 1 : q.seed, q.speck), size, q.repeat, true, true, 8); };
    W.canvasTex = (w, h, draw, rep) => { const c = mk(w, h); draw(c.getContext('2d'), w, h); return tex(c, rep); };
    /* corrugated sheet (a container side, a shed wall): n ribs across the face, light on one flank and dark on the other */
    W.stripeTex = q => { q = q || {}; const n = q.n || 32, lo = q.lo == null ? 176 : q.lo, hi = q.hi == null ? 255 : q.hi;
      return W.canvasTex(256, 4, (g, w, h) => { for (let x = 0; x < w; x++) { const v = Math.round(lerp(lo, hi, 0.5 + 0.5 * Math.cos(x / w * n * 6.2832))); g.fillStyle = 'rgb(' + v + ',' + v + ',' + v + ')'; g.fillRect(x, 0, 1, h); } }, q.repeat || [1, 1]); };
    /* lit windows for an emissive map: q { cols: 32, rows: 3, seed: 3, lit: 0.45 } */
    W.windowTex = q => { q = q || {}; const cols = q.cols || 32, rows = q.rows || 3, r = rng(q.seed == null ? 3 : q.seed), lit = q.lit == null ? 0.45 : q.lit;
      return W.canvasTex(cols * 8, rows * 20 + 4, (g, w, h) => { g.fillStyle = '#000'; g.fillRect(0, 0, w, h);
        for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) { if (r() > lit) continue; g.fillStyle = r() < 0.8 ? '#ffd9a0' : '#bfe0ff'; g.globalAlpha = 0.55 + 0.45 * r(); g.fillRect(x * 8 + 1.5, 6 + y * 20, 5, 10); }
        g.globalAlpha = 1; }, q.repeat || [1, 1]); };
    const GLOW = W.canvasTex(128, 128, (g, w) => { const gr = g.createRadialGradient(w / 2, w / 2, 0, w / 2, w / 2, w / 2);
      [[0, 1], [0.12, 0.85], [0.35, 0.28], [0.7, 0.06], [1, 0]].forEach(s => gr.addColorStop(s[0], 'rgba(255,255,255,' + s[1] + ')')); g.fillStyle = gr; g.fillRect(0, 0, w, w); });
    W.GLOW = GLOW;

    /* sky, stars */
    const SUN = new T.Vector3();
    const U = { uSun: { value: SUN }, uNoise: { value: dataTex(W3.smoothBytes(256, 91), 256, null, false, false) }, uGain: { value: 1 }, uCloud: { value: 1 } };
    const LOOK_COLOURS = LOOK_SKY, uName = k => 'u' + k[0].toUpperCase() + k.slice(1);
    LOOK_COLOURS.forEach(k => { U[uName(k)] = { value: v3(look0[k]) }; });
    const sky = new T.Mesh(new T.SphereGeometry(1, 48, 24), new T.ShaderMaterial({ uniforms: U, vertexShader: SKY_VS, fragmentShader: SKY_FS, side: T.BackSide, depthWrite: false, fog: false }));
    sky.renderOrder = -10; sky.frustumCulled = false; sky.name = 'sky'; scene.add(sky);
    const POINTS = [], WATERS = [], DYN = [];
    /* opt: { haze: 0.00007 per metre, lift: 1.2 m toward the lens (depth only), gain: 1, order: 20, depthTest: true, name } */
    W.points = opt => { opt = opt || {}; const P = [], C = [], S = [];
      return { count: () => S.length,
        add(x, y, z, colour, size) { const c = W3.rgb(colour == null ? W3.LAMP.white : colour); P.push(x, y, z); C.push(c[0], c[1], c[2]); S.push(size == null ? 3 : size); return this; },
        build(parent) { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('aColor', new T.Float32BufferAttribute(C, 3)); g.setAttribute('aSize', new T.Float32BufferAttribute(S, 1));
          const m = new T.ShaderMaterial({ uniforms: { uScale: { value: 1000 }, uGain: { value: 1 }, uMin: { value: 3 }, uHaze: { value: opt.haze == null ? 0.00007 : opt.haze }, uLift: { value: opt.lift == null ? 1.2 : opt.lift } },
            vertexShader: PT_VS, fragmentShader: PT_FS, transparent: true, depthWrite: false, depthTest: opt.depthTest !== false, blending: T.AdditiveBlending });
          const p = new T.Points(g, m); p.frustumCulled = false; p.renderOrder = opt.order == null ? 20 : opt.order; p.gain = opt.gain == null ? 1 : opt.gain; p.name = opt.name || 'lamps';
          (parent || scene).add(p); POINTS.push(p); return p; } }; };
    const stars = (() => { const sp = W.points({ haze: 0, lift: 0, order: -9, name: 'stars' }), r = rng(o.seed == null ? 31 : o.seed), s0 = W3.sunDir(look0.sunAz, look0.sunEl);
      for (let i = 0; i < 700; i++) { const az = r() * 6.2832, el = 0.12 + r() * 1.35, c = Math.cos(el), dx = Math.cos(az) * c, dz = Math.sin(az) * c, away = 1 - Math.max(0, dx * s0[0] + dz * s0[2]) * 0.8, b = (0.25 + 0.75 * r()) * Math.min(1, (el - 0.1) * 2.2) * away;
        sp.add(dx, Math.sin(el), dz, [b, b * 0.97, b * 0.9], 5.5 + 7.5 * r()); }
      return sp.build(); })();

    /* lights: the sky as a hemisphere, the low sun, a weak cool fill from behind the camera's usual side, one practical key */
    const hemi = new T.HemisphereLight(col(look0.hemiSky), col(look0.hemiGround), look0.hemi); scene.add(hemi);
    const sun = new T.DirectionalLight(col(look0.sunColor), look0.sun); scene.add(sun); scene.add(sun.target);
    const fill = new T.DirectionalLight(col(look0.fillColor), look0.fill); fill.position.set(-600, 400, 500); scene.add(fill); scene.add(fill.target);
    const keyL = new T.PointLight(col(0xffd6a2), 0, 12, 2); keyL.name = 'key'; scene.add(keyL);
    W.lights = { hemi, sun, fill, key: keyL };
    /* k: { at: [x, y, z], power: 6 (candela), reach: 12 (m), color: 0xffd6a2 }; W.key(null) switches it off. A pose leaves it off unless it sets it. */
    W.key = k => { if (!k) { keyL.intensity = 0; return keyL; }
      if (!Array.isArray(k.at) || k.at.length !== 3 || !k.at.every(v => typeof v === 'number' && isFinite(v))) throw new Error('world3d.js: W.key needs where the light is: W.key({ at: [x, y, z], power: 6, reach: 12 })');
      keyL.position.set(k.at[0], k.at[1], k.at[2]); keyL.intensity = k.power == null ? 6 : k.power; keyL.distance = k.reach || 12; keyL.color.copy(col(k.color == null ? 0xffd6a2 : k.color)); return keyL; };
    /* the sun by bearing and height in degrees: bearing 0 is +x, positive toward +z */
    W.sun = (az, el) => { const d = W3.sunDir(az, el); SUN.set(d[0], d[1], d[2]); sun.position.copy(SUN).multiplyScalar(1000); return W; };
    const applyLook = L => { LOOK_COLOURS.forEach(k => U[uName(k)].value.fromArray(L[k])); U.uCloud.value = L.clouds;
      hemi.color.copy(col(L.hemiSky)); hemi.groundColor.copy(col(L.hemiGround)); hemi.intensity = L.hemi; sun.color.copy(col(L.sunColor)); sun.intensity = L.sun; fill.color.copy(col(L.fillColor)); fill.intensity = L.fill;
      scene.fog.color.copy(col(L.fog)); scene.fog.density = L.fogDensity; W.exposure = L.exposure; W.lightGain = L.lightGain; W.skyGain = L.skyGain; W.starGain = L.starGain; W.sun(L.sunAz, L.sunEl); };
    /* change the look: before the first pose, or inside a pose (the next pose starts from the sealed look again). A name
       switches the whole look; an object changes the values it names and keeps the rest of the look the world was built with */
    W.look = L => { applyLook(W3.lookOf(L, look0)); return W; };
    applyLook(look0);
    Object.assign(W, { sky, stars, SUN });

    /* materials and builders */
    W.color = col;
    W.mat = (kind, p) => { p = Object.assign({}, p || {}); ['color', 'emissive'].forEach(k => { if (p[k] != null) p[k] = col(p[k]); });
      const M = { standard: T.MeshStandardMaterial, lambert: T.MeshLambertMaterial, basic: T.MeshBasicMaterial }[kind];
      if (!M) throw new Error('world3d.js: W.mat takes standard, lambert or basic (got "' + kind + '")'); return new M(p); };
    W.box = (w, h, d) => new T.BoxGeometry(w, h, d);
    W.cyl = (r0, r1, h, n) => new T.CylinderGeometry(r0, r1, h, n || 16);
    W.add = (ob, name) => { if (name) ob.name = name; scene.add(ob); return ob; };
    /* a flat rectangle at height y (pavement, a yard, a deck); the texture's repeat sets the grain */
    W.slab = (x0, z0, x1, z1, y, mat) => { const m = new T.Mesh(new T.PlaneGeometry(Math.abs(x1 - x0), Math.abs(z1 - z0)), mat); m.rotation.x = -Math.PI / 2; m.position.set((x0 + x1) / 2, y || 0, (z0 + z1) / 2); m.name = 'slab'; scene.add(m); return m; };
    /* painted markings: rects [[x0, z0, x1, z1], ...] just above the surface. Lit like the surface, so paint is dark where the
       ground is, and worn: a seeded wear map every 2 m, because a clean flat strip of colour reads as drawn. p: extra material values */
    let wear = null;
    W.paint = (rects, colour, y, p) => { const P = [], Uv = [], I = [], yy = y == null ? 0.03 : y;
      rects.forEach(q => { const n = P.length / 3, x0 = Math.min(q[0], q[2]), x1 = Math.max(q[0], q[2]), z0 = Math.min(q[1], q[3]), z1 = Math.max(q[1], q[3]); P.push(x0, yy, z0, x1, yy, z0, x1, yy, z1, x0, yy, z1);
        Uv.push(x0 / 2, z0 / 2, x1 / 2, z0 / 2, x1 / 2, z1 / 2, x0 / 2, z1 / 2); I.push(n, n + 2, n + 1, n, n + 3, n + 2); });
      const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('uv', new T.Float32BufferAttribute(Uv, 2)); g.setIndex(I); g.computeVertexNormals();
      if (!wear) wear = W.noiseTex({ base: [176, 176, 176], amp: 120, seed: 77, speck: 0.14, repeat: [1, 1] });
      const m = new T.Mesh(g, W.mat('lambert', Object.assign({ color: colour == null ? 0xb4b4ac : colour, map: wear, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }, p || {}))); m.name = 'paint'; scene.add(m); return m; };
    /* coloured parts -> one mesh with one standard material (WORLD3D.merged) */
    W.solid = (parts, p) => { const m = new T.Mesh(W3.merged(parts), W.mat('standard', Object.assign({ vertexColors: true, roughness: 0.6, metalness: 0.1 }, p || {}))); scene.add(m); return m; };
    /* list: [Matrix4 | [Matrix4, hex], ...]. opt.dynamic: the pose rewrites the instance matrices, so the reset restores them too */
    W.instanced = (geo, mat, list, opt) => { const im = new T.InstancedMesh(geo, mat, list.length);
      list.forEach((e, i) => { const pair = Array.isArray(e); im.setMatrixAt(i, pair ? e[0] : e); if (pair && e[1] != null) im.setColorAt(i, col(e[1])); });
      im.instanceMatrix.needsUpdate = true; if (im.instanceColor) im.instanceColor.needsUpdate = true; im.frustumCulled = false; im.name = 'instances'; scene.add(im); if (opt && opt.dynamic) DYN.push(im); return im; };
    W.pools = opt => { opt = opt || {}; const P = [], Uv = [], C = [], I = [];
      return { add(x, z, r, colour, y) { const c = W3.lin(colour == null ? W3.LAMP.white : colour), n = P.length / 3, yy = y == null ? 0.07 : y; P.push(x - r, yy, z - r, x + r, yy, z - r, x + r, yy, z + r, x - r, yy, z + r); Uv.push(0, 0, 1, 0, 1, 1, 0, 1);
          for (let k = 0; k < 4; k++) C.push(c[0], c[1], c[2]); I.push(n, n + 2, n + 1, n, n + 3, n + 2); return this; },
        build(parent) { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('uv', new T.Float32BufferAttribute(Uv, 2)); g.setAttribute('color', new T.Float32BufferAttribute(C, 3)); g.setIndex(I);
          const m = new T.Mesh(g, new T.MeshBasicMaterial({ map: GLOW, vertexColors: true, transparent: true, opacity: opt.opacity == null ? 0.5 : opt.opacity, depthWrite: false, blending: T.AdditiveBlending, fog: false, toneMapped: false,
            polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 }));
          m.frustumCulled = false; m.renderOrder = 5; m.name = opt.name || 'pools'; (parent || scene).add(m); return m; } }; };
    /* at: [x, y, z] in the frame of the object the sprite is added to; ground: the ground's height in that frame (0) */
    W.glow = (colour, size, at, ground) => { const s = new T.Sprite(new T.SpriteMaterial({ map: GLOW, color: col(colour == null ? 0xfff2d8 : colour), transparent: true, depthWrite: false, blending: T.AdditiveBlending, fog: false, toneMapped: false }));
      s.scale.set(size, size, 1); s.renderOrder = 30; s.name = 'glow'; if (at) s.position.set(at[0], W3.clearY(size, at[1], ground), at[2]); scene.add(s); return s; };
    /* q: { x0, z0, x1, z1, y, deep: [r, g, b], ripple: 0.35 (how far the ripples bend the mirror), rough: 0.025 (the slope
            of the smallest ripples: longer and wider streaks as it grows), glitter: 0.6 (the column under the sun),
            lampGain: 0.4, lamps: [[x, y, z, colour], ...] at most 8: the lamps nearest the camera, each gets a streak } */
    W.water = q => { q = q || {}; const lamps = q.lamps || [];
      ['x0', 'z0', 'x1', 'z1'].forEach(k => { if (typeof q[k] !== 'number' || !isFinite(q[k])) throw new Error('world3d.js: W.water needs its rectangle in metres: W.water({ x0, z0, x1, z1, y }) (got ' + k + ': ' + JSON.stringify(q[k]) + ')'); });
      if (lamps.length > MAX_WATER_LAMPS) throw new Error('world3d.js: W.water draws a streak for at most ' + MAX_WATER_LAMPS + ' lamps (got ' + lamps.length + '): pass the ones nearest the camera');
      const pos = [], lc = []; for (let i = 0; i < MAX_WATER_LAMPS; i++) { const l = lamps[i]; pos.push(l ? new T.Vector3(l[0], l[1], l[2]) : new T.Vector3(0, 1000, 0)); lc.push(l ? v3(W3.rgb(l[3] == null ? W3.LAMP.white : l[3])) : new T.Vector3(0, 0, 0)); }
      /* the ripple map is read without anisotropic filtering: with it, far ripples smear along the line of sight and the water shows rays */
      const u = { uRippleMap: { value: dataTex(W3.rippleBytes(256, q.seed == null ? 57 : q.seed), 256, null, false, true, 1) }, uTime: { value: 0 }, uRipple: { value: q.ripple == null ? 0.35 : q.ripple }, uRough: { value: q.rough == null ? 0.025 : q.rough },
        uGlitter: { value: q.glitter == null ? 0.6 : q.glitter }, uGain: { value: 1 }, uLampGain: { value: q.lampGain == null ? 0.4 : q.lampGain }, uDeep: { value: v3(W3.rgb(q.deep == null ? [0.006, 0.014, 0.020] : q.deep)) }, uLampPos: { value: pos }, uLampCol: { value: lc } };
      ['uSun', 'uZenith', 'uMid', 'uHorizon', 'uGlow', 'uBand', 'uCore'].forEach(k => { u[k] = U[k]; });               // the same holders as the dome: the mirror follows the look
      const m = W.slab(q.x0, q.z0, q.x1, q.z1, q.y || 0, new T.ShaderMaterial({ uniforms: u, vertexShader: WATER_VS, fragmentShader: WATER_FS, fog: false })); m.name = 'water'; WATERS.push(m); return m; };

    /* camera */
    const tmp = new T.Vector3();
    /* a camera with no place draws a black frame, so a position or a target that is not three numbers is an error */
    const xyz = (a, what) => { if (!a || !isFinite(a[0] + a[1] + a[2])) throw new Error('world3d.js: ' + what + ' is [x, y, z] in metres (got ' + JSON.stringify(a) + ')'); return a; };
    W.view = (pos, look, fov, roll, near, far) => { xyz(pos, 'the camera position'); xyz(look, 'the camera target');
      cam.fov = fov || 40; cam.near = near || 1; cam.far = far || 60000; cam.up.set(0, 1, 0); cam.position.set(pos[0], pos[1], pos[2]); cam.lookAt(look[0], look[1], look[2]);
      if (roll) cam.rotateZ(roll); cam.updateProjectionMatrix(); cam.updateMatrixWorld(); return W; };
    /* by direction: blend two directions (WORLD3D.mixDir) to turn the gaze; a look-at target that comes close whips the camera */
    W.aim = (pos, dir, fov, roll, near, far) => { xyz(pos, 'the camera position'); xyz(dir, 'the camera direction'); return W.view(pos, [pos[0] + dir[0], pos[1] + dir[1], pos[2] + dir[2]], fov, roll, near, far); };
    /* one move from a to b, u 0..1. a, b: { p: [x, y, z], l: [x, y, z] target or d: [x, y, z] direction, f: fov, near, far } */
    W.shot = (a, b, u) => { if (!a || !a.p || !(a.l || a.d)) throw new Error('world3d.js: W.shot(a, b, u) takes camera poses { p: [x, y, z], l: [x, y, z] (a target) or d: [x, y, z] (a direction), f: fov }');
      b = b || a; const m = (k, i) => lerp(a[k][i], (b[k] || a[k])[i], u), p = [m('p', 0), m('p', 1), m('p', 2)], f = lerp(a.f || 40, b.f == null ? (a.f || 40) : b.f, u);
      return a.d ? W.aim(p, W3.mixDir(a.d, b.d || a.d, u), f, 0, a.near, a.far) : W.view(p, [m('l', 0), m('l', 1), m('l', 2)], f, 0, a.near, a.far); };
    /* world point -> [x, y, inFront] in stage pixels (1280 x 720), for a label or a leader line */
    W.project = (x, y, z) => { tmp.set(x, y, z).project(cam); return [(tmp.x * 0.5 + 0.5) * STAGE_W, (-tmp.y * 0.5 + 0.5) * STAGE_H, tmp.z > -1 && tmp.z < 1]; };

    /* ---------- one frame from scratch ----------
       seal() lists what a pose may change and keeps the values; reset() writes them back before every pose:
         an object     position, rotation, scale, visibility, render order; its parent, its material and its geometry
         a light       intensity, colours, distance, decay, cone
         a material    opacity, roughness, metalness, emissive strength and the like; its colours; the flags that decide how
                       it is drawn (transparent, depth test and write, side, blending, wireframe, alpha test); which textures
                       it uses and how each is placed (offset, repeat, rotation)
         a shader      every uniform that is a number, a flag, a vector, a colour, a matrix, a list of those, or a texture
         instances     the matrices and colours of an instanced mesh built with { dynamic: true }
         the rest      the camera and its lens, the fog, the exposure and the gains, the tone mapping, the scene's
                       background and environment
       Not put back: the vertices of a geometry, the pixels of a texture, the instances of a mesh that is not dynamic,
       and the values of a material or a texture that nothing in the world used when it was sealed. A pose that writes
       one of those writes it on EVERY pose, or the frame depends on the frame before it (FILMBACK's pixel audit shows
       that; the value audit below cannot). */
    const MAT_NUM = ['opacity', 'emissiveIntensity', 'roughness', 'metalness', 'rotation', 'size', 'envMapIntensity', 'bumpScale', 'polygonOffsetFactor', 'polygonOffsetUnits'];
    const MAT_FLAG = ['transparent', 'depthTest', 'depthWrite', 'colorWrite', 'side', 'blending', 'wireframe', 'polygonOffset', 'alphaTest'];
    let slots = null, rest = null, sealed = null;
    const members = () => { const a = []; scene.traverse(ob => { a.push(ob); }); if (!cam.parent) a.push(cam); return a; };
    /* a slot: a name, get() -> numbers, set(numbers). part: the slot says WHICH parent, material, geometry or texture is
       used (1 = the sealed one); a new seal keeps those as they are now, since that is what it was called for */
    const listSlots = () => { const S = [], seenM = new Set(), seenU = new Set(), seenT = new Set(), add = (name, get, set, part) => S.push({ name, get, set, part: !!part }); let n = 0;
      add('world', () => [W.exposure, W.lightGain, W.skyGain, W.starGain, W.t], a => { W.exposure = a[0]; W.lightGain = a[1]; W.skyGain = a[2]; W.starGain = a[3]; W.t = a[4]; });
      add('fog', () => [scene.fog.density, scene.fog.color.r, scene.fog.color.g, scene.fog.color.b], a => { scene.fog.density = a[0]; scene.fog.color.setRGB(a[1], a[2], a[3]); });
      add('tone mapping', () => [renderer.toneMapping], a => { renderer.toneMapping = a[0]; });
      { const bg0 = scene.background, env0 = scene.environment;
        add('scene background, environment', () => [scene.background === bg0 ? 1 : 0, scene.environment === env0 ? 1 : 0], () => { scene.background = bg0; scene.environment = env0; }, true); }
      add('camera lens', () => [cam.fov, cam.near, cam.far, cam.zoom, cam.aspect, cam.up.x, cam.up.y, cam.up.z], a => { cam.fov = a[0]; cam.near = a[1]; cam.far = a[2]; cam.zoom = a[3]; cam.aspect = a[4]; cam.up.set(a[5], a[6], a[7]); cam.updateProjectionMatrix(); });
      const each = ob => { n++; const id = (ob.name || ob.type) + ' #' + n, p = ob.position, q = ob.quaternion, s = ob.scale, par0 = ob.parent, mat0 = ob.material, geo0 = ob.geometry;
        add(id, () => [p.x, p.y, p.z, q.x, q.y, q.z, q.w, s.x, s.y, s.z, ob.visible ? 1 : 0, ob.renderOrder, ob.gain == null ? 1 : ob.gain],
          a => { p.set(a[0], a[1], a[2]); q.set(a[3], a[4], a[5], a[6]); s.set(a[7], a[8], a[9]); ob.visible = a[10] === 1; ob.renderOrder = a[11]; if (ob.gain != null) ob.gain = a[12]; });
        add(id + ' parent, material, geometry', () => [ob.parent === par0 ? 1 : 0, ob.material === mat0 ? 1 : 0, ob.geometry === geo0 ? 1 : 0],
          () => { if (ob.parent !== par0) { if (par0) par0.add(ob); else if (ob.parent) ob.parent.remove(ob); } if (ob.material !== mat0) ob.material = mat0; if (ob.geometry !== geo0) ob.geometry = geo0; }, true);
        if (ob.isLight) add(id + ' light', () => [ob.intensity, ob.color.r, ob.color.g, ob.color.b, ob.distance || 0, ob.decay || 0, ob.angle || 0, ob.penumbra || 0].concat(ob.groundColor ? [ob.groundColor.r, ob.groundColor.g, ob.groundColor.b] : []),
          a => { ob.intensity = a[0]; ob.color.setRGB(a[1], a[2], a[3]); if (ob.distance != null) ob.distance = a[4]; if (ob.decay != null) ob.decay = a[5]; if (ob.angle != null) ob.angle = a[6]; if (ob.penumbra != null) ob.penumbra = a[7];
            if (ob.groundColor) ob.groundColor.setRGB(a[8], a[9], a[10]); });
        if (ob.isInstancedMesh && DYN.indexOf(ob) >= 0) { add(id + ' instances', () => Array.from(ob.instanceMatrix.array), a => { ob.instanceMatrix.array.set(a); ob.instanceMatrix.needsUpdate = true; });
          if (ob.instanceColor) add(id + ' instance colours', () => Array.from(ob.instanceColor.array), a => { ob.instanceColor.array.set(a); ob.instanceColor.needsUpdate = true; }); }
        (Array.isArray(ob.material) ? ob.material : ob.material ? [ob.material] : []).forEach(m => { if (seenM.has(m)) return; seenM.add(m);
          const nums = MAT_NUM.filter(k => typeof m[k] === 'number'), flags = MAT_FLAG.filter(k => typeof m[k] === 'number' || typeof m[k] === 'boolean'), bool = flags.map(k => typeof m[k] === 'boolean'),
            cols = ['color', 'emissive'].filter(k => m[k] && m[k].isColor), c0 = nums.length + flags.length;
          add(id + ' material', () => nums.map(k => m[k]).concat(flags.map(k => +m[k]), cols.reduce((acc, k) => acc.concat([m[k].r, m[k].g, m[k].b]), []), [m.visible ? 1 : 0]),
            a => { nums.forEach((k, i) => { m[k] = a[i]; });
              flags.forEach((k, i) => { const v = bool[i] ? a[nums.length + i] === 1 : a[nums.length + i]; if (m[k] !== v) { m[k] = v; m.needsUpdate = true; } });      // a flag that changed may have changed the shader: let three look again
              cols.forEach((k, i) => m[k].setRGB(a[c0 + i * 3], a[c0 + i * 3 + 1], a[c0 + i * 3 + 2])); m.visible = a[a.length - 1] === 1; });
          const maps = Object.keys(m).filter(k => /^map$|Map$/.test(k) && (m[k] === null || (m[k] && m[k].isTexture))), map0 = maps.map(k => m[k]);
          if (maps.length) add(id + ' textures', () => maps.map((k, i) => m[k] === map0[i] ? 1 : 0), () => { maps.forEach((k, i) => { if (m[k] !== map0[i]) { m[k] = map0[i]; m.needsUpdate = true; } }); }, true);
          map0.forEach((x, i) => { if (!x || !x.offset || !x.repeat || !x.center || seenT.has(x)) return; seenT.add(x);
            add(id + ' ' + maps[i], () => [x.offset.x, x.offset.y, x.repeat.x, x.repeat.y, x.rotation, x.center.x, x.center.y], a => { x.offset.set(a[0], a[1]); x.repeat.set(a[2], a[3]); x.rotation = a[4]; x.center.set(a[5], a[6]); }); });
          Object.keys(m.uniforms || {}).forEach(k => { const u = m.uniforms[k], v = u.value; if (seenU.has(u)) return; seenU.add(u);
            if (typeof v === 'number') add(id + ' ' + k, () => [u.value], a => { u.value = a[0]; });
            else if (typeof v === 'boolean') add(id + ' ' + k, () => [u.value ? 1 : 0], a => { u.value = a[0] === 1; });
            else if (v && v.isTexture) add(id + ' ' + k, () => [u.value === v ? 1 : 0], () => { u.value = v; }, true);
            else if (v && typeof v.toArray === 'function') add(id + ' ' + k, () => u.value.toArray(), a => { u.value = v; v.fromArray(a); });
            else if (Array.isArray(v) && v.length && typeof v[0] === 'number') add(id + ' ' + k, () => u.value.slice(), a => { u.value = v; v.length = a.length; for (let i = 0; i < a.length; i++) v[i] = a[i]; });
            else if (Array.isArray(v) && v.length && v[0] && typeof v[0].toArray === 'function') add(id + ' ' + k, () => u.value.reduce((acc, x) => acc.concat(x.toArray()), []),
              a => { u.value = v; let at = 0; v.forEach(x => { x.fromArray(a, at); at += x.toArray().length; }); }); }); }); };
      const list = members(); list.forEach(each); sealed = new Set(list); return S; };
    const restore = keepParts => { for (let i = 0; i < slots.length; i++) if (!(keepParts && slots[i].part)) slots[i].set(rest[i]); };
    /* call once after the last object is built (the first pose does it for you); call again after adding or removing an
       object, or after giving one another parent, material, geometry or texture: the world as it is then becomes the
       state every pose starts from. The values a pose wrote are put back first, so a seal never keeps a posed frame. */
    W.seal = () => { if (rest) restore(true); slots = listSlots(); rest = slots.map(s => s.get()); return W; };
    W.reset = () => { if (!rest) return W.seal();
      restore();
      const now = members(), extra = now.filter(ob => !sealed.has(ob));
      if (extra.length || now.length !== sealed.size) throw new Error('world3d.js: the world changed after it was sealed (' + sealed.size + ' objects then, ' + now.length + ' now' + (extra.length ? '; not in the seal: ' + extra.slice(0, 3).map(ob => ob.name || ob.type).join(', ') : '') +
        '): build everything before the first pose, or call W.seal() after adding or removing an object');
      return W; };
    /* after a pose the camera's matrices are current, so W.project is right before the frame is drawn, also when the pose
       moved the camera itself (w.cam.position, w.cam.fov) instead of calling W.view */
    W.pose = (t, fn) => { if (typeof t !== 'number' || !isFinite(t)) throw new Error('world3d.js: W.pose(t, fn) takes a film time in seconds (got ' + JSON.stringify(t) + ')');
      W.reset(); W.t = t; if (fn) fn(t, W); cam.updateProjectionMatrix(); cam.updateWorldMatrix(true, false); return W; };
    W.state = () => { if (!slots) W.seal(); return slots.map(s => [s.name, s.get()]); };
    W.digest = () => { const f = new Float64Array(W.state().reduce((acc, s) => acc.concat(s[1]), [])), b = new Uint8Array(f.buffer); let h = 2166136261;
      for (let i = 0; i < b.length; i++) { h ^= b[i]; h = Math.imul(h, 16777619); } return (h >>> 0).toString(16).padStart(8, '0'); };

    /* draw the posed world into the GL canvas */
    W.render = () => { sky.position.copy(cam.position); sky.scale.setScalar(cam.far * 0.9); stars.position.copy(cam.position); stars.scale.setScalar(cam.far * 0.85); U.uGain.value = W.skyGain;
      const hpx = canvas.height || STAGE_H, sc = hpx / (2 * Math.tan(cam.fov * Math.PI / 360)), mn = 3.2 * hpx / 1080;
      POINTS.forEach(p => { const u = p.material.uniforms; u.uScale.value = sc; u.uMin.value = mn; u.uGain.value = (p === stars ? W.starGain : W.lightGain) * p.gain; });
      WATERS.forEach(w => { const u = w.material.uniforms; u.uTime.value = W.t; u.uGain.value = W.skyGain; });
      renderer.toneMappingExposure = W.exposure; renderer.render(scene, cam);
      if (W.errors.length) throw new Error('world3d.js: a shader did not compile, the frame would be wrong: ' + W.errors[0]);
      return W; };
    W.draw = (t, fn) => { W.pose(t, fn); return W.render(); };
    W.info = () => { const gl = renderer.getContext ? renderer.getContext() : null; if (!gl) return { renderer: 'none', drawingBuffer: [canvas.width, canvas.height], samples: 0, software: false };
      const ext = gl.getExtension('WEBGL_debug_renderer_info'), name = String(ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER));
      return { renderer: name, drawingBuffer: [gl.drawingBufferWidth, gl.drawingBufferHeight], samples: gl.getParameter(gl.SAMPLES), software: /swiftshader|llvmpipe|software|subzero/i.test(name) }; };
    W.dispose = () => { scene.traverse(ob => { if (ob.geometry) ob.geometry.dispose();
        (Array.isArray(ob.material) ? ob.material : ob.material ? [ob.material] : []).forEach(m => { Object.keys(m).forEach(k => { if (m[k] && m[k].isTexture) m[k].dispose(); });
          Object.keys(m.uniforms || {}).forEach(k => { const v = m.uniforms[k].value; if (v && v.isTexture) v.dispose(); }); m.dispose(); }); });
      renderer.dispose(); if (typeof renderer.forceContextLoss === 'function') renderer.forceContextLoss();      // give the GL context back now: a page may hold only a few, and a disposed one is otherwise kept until it is collected
      if (canvas.parentNode) canvas.parentNode.removeChild(canvas); const i = W3.worlds.indexOf(W); if (i >= 0) W3.worlds.splice(i, 1); };
    W3.worlds.push(W);
    return W;
  };
  W3.worlds = [];                                                               // the worlds a page holds (each one is a GL context: dispose what a scene no longer shows)

  /* ---------- WORLD3D.audit(W, fn, times): pose every time in order, in reverse order and twice in a row; the listed
     values must agree. A leak is a value that depends on what was posed before: a counter in the scene's own code, an
     object the scene moved outside a pose. Only the listed values are compared (see seal): the vertices of a geometry and
     the pixels of a texture are not, so a leak there is found by FILMBACK's pixel audit alone. ---------- */
  W3.audit = (W, fn, times) => {
    if (!Array.isArray(times) || !times.length) throw new Error('world3d.js: WORLD3D.audit(W, fn, times) needs at least one film time: an audit of nothing would pass');
    const take = t => { W.pose(t, fn); return W.state(); }, same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
    const first = times.map(take), back = times.slice().reverse().map(take).reverse(), twice = times.map(t => { take(t); return take(t); }), leaks = [];
    times.forEach((t, i) => { [['reversed', back[i]], ['twice', twice[i]]].forEach(o => { for (let j = 0; j < first[i].length; j++) if (!same(first[i][j][1], o[1][j][1])) { leaks.push({ t, order: o[0], value: first[i][j][0] }); break; } }); });
    return { ok: leaks.length === 0, times: times.length, poses: times.length * 4, leaks };
  };

  /* ---------- selftest (node): pure parts always; the world itself when three can be found ---------- */
  /* notes on a shader string: the faults that draw black specks or differ between GL implementations */
  function glslNotes(src) {
    const notes = [], code = src.replace(/\/\/[^\n]*/g, ''), arg = at => { let d = 1, i = at; while (i < code.length && d > 0) { const ch = code[i]; if (ch === '(') d++; else if (ch === ')') d--; i++; } return code.slice(at, i - 1); };
    const top = s => { const out = []; let d = 0, cur = ''; for (const ch of s) { if (ch === '(') d++; if (ch === ')') d--; if (ch === ',' && d === 0) { out.push(cur); cur = ''; } else cur += ch; } out.push(cur); return out.map(x => x.trim()); };
    const guarded = s => /^(clamp|max|abs|exp|length)\s*\(/.test(s.trim());
    let m; const re = /\b(pow|sqrt|inversesqrt|log|asin|acos|normalize|smoothstep|mod)\s*\(/g;
    while ((m = re.exec(code))) { const a = top(arg(m.index + m[0].length)), fn = m[1];
      if (fn === 'pow' && /[-]/.test(a[0].replace(/\([^()]*\)/g, '')) && !guarded(a[0])) notes.push('pow of a difference that can go negative: pow(' + a[0].slice(0, 30) + ', ...)');
      if ((fn === 'sqrt' || fn === 'inversesqrt' || fn === 'log') && !guarded(a[0])) notes.push(fn + ' of a value with no floor: ' + a[0].slice(0, 30));
      if ((fn === 'asin' || fn === 'acos') && !/^clamp\s*\(/.test(a[0])) notes.push(fn + ' without a clamp: ' + a[0].slice(0, 30));
      if (fn === 'normalize') notes.push('normalize of a vector that can be zero: divide by max(length(v), eps): ' + a[0].slice(0, 30));
      if (fn === 'smoothstep' && /^-?[\d.]+$/.test(a[0]) && /^-?[\d.]+$/.test(a[1]) && parseFloat(a[0]) >= parseFloat(a[1])) notes.push('smoothstep with edges that do not rise: ' + a[0] + ', ' + a[1]);
      if (fn === 'mod' && /^0(\.0*)?$/.test(a[1] || '')) notes.push('mod by zero'); }
    if (/\/\s*(length|dot)\s*\(/.test(code)) notes.push('division by a length or a dot product with no floor');
    const bare = code.replace(/for\s*\(\s*int[^)]*\)/g, ' ').replace(/\[[^\]]*\]/g, ' ').replace(/\d+\.\d*(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?|\d+[eE][-+]?\d+/g, ' ').match(/(^|[^\w.])\d+(?![\w.])/g);
    if (bare) notes.push('integer literal in float arithmetic: ' + bare.slice(0, 3).map(s => s.trim()).join(' '));
    ['()', '{}'].forEach(p => { if (code.split(p[0]).length !== code.split(p[1]).length) notes.push('unbalanced ' + p); });
    return notes;
  }
  const declared = (src, kind) => { const out = [], re = new RegExp('\\b' + kind + '\\s+\\w+\\s+([^;]+);', 'g'); let m; while ((m = re.exec(src))) m[1].split(',').forEach(n => out.push(n.trim().replace(/\[.*$/, ''))); return out; };
  /* a 2D canvas that records what was called and keeps the last pixels written: enough to build a world without a browser */
  function fakeDocument() {
    const ctx2d = cv => { const grad = { addColorStop() {} }, base = { canvas: cv, calls: [],
        createImageData: (w, h) => ({ width: w, height: h, data: new Uint8ClampedArray(w * h * 4) }), getImageData: (x, y, w, h) => ({ width: w, height: h, data: new Uint8ClampedArray(w * h * 4) }),
        putImageData(id) { cv.pixels = id.data; }, createRadialGradient: () => grad, createLinearGradient: () => grad, measureText: s => ({ width: String(s).length * 7 }) };
      return new Proxy(base, { get(obj, k) { if (k in obj) return obj[k]; return function () { obj.calls.push(k); }; }, set(obj, k, v) { obj[k] = v; return true; } }); };
    const el = tag => { const kids = [], attrs = {}, e = { tagName: String(tag).toUpperCase(), style: {}, children: kids, attrs, className: '', textContent: '', innerHTML: '', width: 300, height: 150, parentNode: null,
        classList: { add() {}, remove() {}, toggle() {}, contains: () => false }, appendChild(c) { kids.push(c); c.parentNode = e; return c; }, removeChild(c) { const i = kids.indexOf(c); if (i >= 0) kids.splice(i, 1); c.parentNode = null; return c; },
        setAttribute(k, v) { attrs[k] = String(v); }, getAttribute: k => (k in attrs ? attrs[k] : null), closest: () => null, querySelector: () => null,
        getContext(kind) { return kind === '2d' ? (e.ctx || (e.ctx = ctx2d(e))) : null; } }; return e; };
    const ids = {}, find = sel => { const id = String(sel).replace(/^#/, ''); return ids[id] || (ids[id] = el('div')); };
    return { createElement: el, createElementNS: (ns, tag) => el(tag), body: el('body'), baseURI: 'file:///C:/acme-freight/scenes/world3d_demo.html', fonts: { ready: Promise.resolve() }, querySelector: find, getElementById: find, ids };
  }
  const stubRenderer = canvas => ({ domElement: canvas, calls: 0, debug: {}, setPixelRatio(r) { this.ratio = r; }, setSize(w, h) { canvas.width = Math.round(w * (this.ratio || 1)); canvas.height = Math.round(h * (this.ratio || 1)); },
    render() { this.calls++; }, getContext: () => null, dispose() { this.disposed = true; }, forceContextLoss() { this.lost = this.disposed === true; } });
  /* three for the test: --three <path> and nothing else when it is given; otherwise WORLD3D_THREE, NODE_PATH, or
     node_modules beside the project. When three.module.js cannot be required (a Node before 20.19 cannot require an ES
     module), build/three.cjs beside it is tried: older releases of three ship a full CommonJS build there. From r186 on
     that file only passes the module on, so such a Node cannot run the world checks at all.
     asked: --three was given, so a miss is a finding and not a skip. */
  function findThree(argv) {
    const path = require('path'), fs = require('fs'), tried = [], rel = path.join('three', 'build', 'three.module.js');
    const i = (argv || []).indexOf('--three'), asked = i >= 0, cands = [];
    if (asked) { if (argv[i + 1]) cands.push(argv[i + 1]); }
    else { if (process.env.WORLD3D_THREE) cands.push(process.env.WORLD3D_THREE);
      (process.env.NODE_PATH || '').split(path.delimiter).filter(Boolean).forEach(d => cands.push(path.join(d, rel)));
      [path.join(__dirname, '..', '..', 'node_modules'), path.join(__dirname, '..', 'node_modules'), path.join(process.cwd(), 'node_modules')].forEach(d => cands.push(path.join(d, rel))); }
    for (const c of cands) { tried.push(c); if (!fs.existsSync(c)) { if (asked) tried.push('  (no such file)'); continue; }
      for (const f of [c, c.replace(/three\.module\.js$/, 'three.cjs')].filter((x, k, a) => a.indexOf(x) === k && fs.existsSync(x))) {
        try { const m = require(path.resolve(f)); if (m && m.WebGLRenderer) return { three: m, from: f, asked }; tried.push('  (' + path.basename(f) + ' is not three: it has no WebGLRenderer)'); }
        catch (e) { tried.push('  (' + path.basename(f) + ': ' + String(e.message).split('\n')[0].slice(0, 80) + ')'); } } }
    if (!asked) { try { const m = require('three'); if (m && m.WebGLRenderer) return { three: m, from: 'three', asked }; } catch (e) { /* not installed */ } }
    return { three: null, tried, asked };
  }
  /* a check that throws must not hide the findings made before it: the run then ends with what it had and says where it stopped */
  async function selftest(argv) {
    const R = { ok: false, checks: 0, fails: [], skipped: [], three: null };
    try { await selftestRun(argv || [], R); }
    catch (e) { R.fails.push('the selftest stopped at an error after ' + R.checks + ' checks: ' + String(e && e.stack || e).split('\n').slice(0, 3).join(' / ')); }
    R.ok = R.fails.length === 0; return R;
  }
  async function selftestRun(argv, R) {
    const fails = R.fails, skipped = R.skipped;
    const ok = (c, m) => { R.checks++; if (!c) fails.push(m); }, near = (a, b, e) => Math.abs(a - b) <= (e || 1e-9);
    const throws = fn => { try { fn(); } catch (e) { return String(e.message); } return ''; };
    const fs = require('fs'), path = require('path'), vm = require('vm');

    /* 1. backward compatibility: loading the file defines WORLD3D and touches nothing else on the page */
    { const touched = [], page = { }; page.window = page; page.document = new Proxy({}, { get(o, k) { touched.push(String(k)); return undefined; } });
      const before = Object.keys(page).sort().join(',');
      vm.runInNewContext(fs.readFileSync(__filename, 'utf8'), page, { filename: 'world3d.js' });
      const added = Object.keys(page).filter(k => before.split(',').indexOf(k) < 0);
      ok(added.length === 1 && added[0] === 'WORLD3D', 'loading the lib must define WORLD3D and nothing else (added: ' + added.join(', ') + ')');
      ok(touched.length === 0, 'loading the lib must not read or write the document (touched: ' + touched.slice(0, 4).join(', ') + ')');
      const t3 = { ColorManagement: { enabled: false }, WebGLRenderer: function () {} }, page2 = { THREE: t3 }; page2.window = page2;
      vm.runInNewContext(fs.readFileSync(__filename, 'utf8'), page2, { filename: 'world3d.js' });
      const got = await page2.WORLD3D.load('../node_modules/three/build/three.module.js');
      ok(got === t3 && page2.THREE === t3 && t3.ColorManagement.enabled === false, 'a page that already holds three (lib/title3d.js loaded it, colour management off) keeps it untouched'); }

    /* 2. seeded generators */
    { const a = rng(7), b = rng(7), c = rng(8), xs = [a(), a(), a()], ys = [b(), b(), b()], zs = [c(), c(), c()];
      ok(xs.join() === ys.join() && xs.join() !== zs.join() && xs.every(v => v >= 0 && v < 1), 'rng: same seed same numbers, another seed other numbers, all in [0, 1)');
      const n1 = W3.noiseBytes(64, [150, 152, 154], 62, 11, 0.09), n2 = W3.noiseBytes(64, [150, 152, 154], 62, 11, 0.09), n3 = W3.noiseBytes(64, [150, 152, 154], 62, 12, 0.09);
      ok(Buffer.from(n1.buffer).equals(Buffer.from(n2.buffer)) && !Buffer.from(n1.buffer).equals(Buffer.from(n3.buffer)) && n1[3] === 255, 'noise bytes are a function of the seed');
      const s = W3.smoothBytes(128, 91); let mean = 0, seam = 0, step = 0; for (let i = 0; i < 128 * 128; i++) mean += s[i * 4] / 255; mean /= 128 * 128;
      for (let y = 0; y < 128; y++) { seam += Math.abs(s[(y * 128) * 4] - s[(y * 128 + 127) * 4]); step += Math.abs(s[(y * 128 + 60) * 4] - s[(y * 128 + 61) * 4]); }
      ok(mean > 0.42 && mean < 0.58, 'smooth noise has a mean near 0.5 (' + mean.toFixed(3) + ')');
      ok(seam < step * 3 + 128 * 4, 'smooth noise tiles: the step across the wrap (' + (seam / 128).toFixed(1) + ') is like a step inside (' + (step / 128).toFixed(1) + ')'); }

    /* 3. colour */
    ok(near(W3.lin(0x808080)[0], 0.2158605, 1e-6) && W3.rgb(0xff8000).map(v => v.toFixed(3)).join() === '1.000,0.502,0.000' && W3.rgb([0.2, 0.4, 0.6]).join() === '0.2,0.4,0.6', 'hex -> display values and linear light');
    ok(W3.rgb('#ff8000').join() === W3.rgb(0xff8000).join() && W3.rgb('FF8000').join() === W3.rgb(0xff8000).join() && W3.rgb(0).join() === '0,0,0' && W3.rgb([1.4, 0, 0])[0] === 1.4, 'a colour may be a hex number, a six-digit hex string or a triple (a lamp may be brighter than 1)');
    ['red', '#f80', undefined, null, NaN, -1, 0x1000000, 0.5, [1, 2], [1, 2, NaN], ['1', '2', '3'], {}, true].forEach(c =>
      ok(/a colour is a hex number/.test(throws(() => W3.rgb(c))), 'a colour in another form must be refused, not read as black: ' + JSON.stringify(c) + ' -> ' + (throws(() => W3.rgb(c)) || JSON.stringify(W3.rgb(c)))));

    /* 4. where three may come from: must refuse / must accept */
    { const base = 'file:///C:/acme-freight/scenes/film.html', studio = 'http://127.0.0.1:8765/p/scenes/film.html';
      ['https://cdn.example.com/three.module.js', '//cdn.example.com/three.module.js', 'http://192.168.1.5/three.module.js'].forEach(u => ok(/never from another host/.test(throws(() => W3.resolve(u, base))), 'a remote address must be refused: ' + u));
      ok(/never from another host/.test(throws(() => W3.resolve('//cdn.example.com/three.module.js', studio))), 'a remote address must be refused from the studio page too');
      ok(W3.resolve('../node_modules/three/build/three.module.js', base) === 'file:///C:/acme-freight/node_modules/three/build/three.module.js', 'a relative path resolves against the scene');
      ok(W3.resolve('../node_modules/three/build/three.module.js', studio) === 'http://127.0.0.1:8765/p/node_modules/three/build/three.module.js', 'the studio (this machine) is local');
      ok(W3.resolve('http://localhost:8765/p/node_modules/three/build/three.module.js', base).indexOf('http://localhost:8765/') === 0, 'localhost is local');
      { const at = u => { try { return W3.resolve(u, base); } catch (e) { return String(e.message); } }, win = at('C:\\Acme Freight\\node_modules\\three\\build\\three.module.js');
        ok(win === 'file:///C:/Acme%20Freight/node_modules/three/build/three.module.js' && at('d:/films/three.module.js') === 'file:///d:/films/three.module.js', 'a Windows path with a drive letter is a file on this machine (' + win + ')'); }
      ['\\\\fileserver\\share\\three.module.js', 'file://fileserver/share/three.module.js', 'data:text/javascript,export default 1', 'http://localhost.example.com/three.module.js', 'http://localhost' + '@example.com/three.module.js']
        .forEach(u => ok(/never from another host/.test(throws(() => W3.resolve(u, base))), 'an address that is not this machine must be refused: ' + u));
      ok(/cannot resolve the path to three .* a page that has no address/.test(throws(() => W3.resolve('../node_modules/three/build/three.module.js', undefined))), 'a relative path with no page to resolve it against says so');
      { const miss = findThree(['--three', path.join(__dirname, 'no-such-folder', 'three.module.js')]);
        ok(miss.three === null && miss.asked === true && /no such file/.test(miss.tried.join(' ')), 'a --three path that does not exist is not replaced by another copy of three'); }
      const had = Object.prototype.hasOwnProperty.call(root, 'THREE'), prev = root.THREE; delete root.THREE;
      let msg = ''; try { await W3.load(); } catch (e) { msg = String(e.message); }
      ok(/needs the path to three/.test(msg), 'load with no path says what it needs');
      msg = ''; try { await W3.load('https://cdn.example.com/three.module.js'); } catch (e) { msg = String(e.message); }
      ok(/never from another host/.test(msg), 'load refuses a remote address');
      if (had) root.THREE = prev; }

    /* 5. small rules */
    { const d = W3.mixDir([1, 0, 0], [0, 0, 1], 0.5);
      ok(near(Math.hypot(d[0], d[1], d[2]), 1) && near(d[0], d[2]) && W3.mixDir([1, 0, 0], [0, 0, 1], 0).join() === '1,0,0' && W3.mixDir([1, 0, 0], [0, 0, 1], 1).join() === '0,0,1', 'mixDir blends two directions and stays a unit vector');
      ok(near(W3.clearY(3, 0.2), 1.26) && near(W3.clearY(3, 0.2, -1), 0.26) && W3.clearY(3, 5) === 5, 'a low sprite is lifted to 0.42 of its size above the ground; a high one stays');
      const s = W3.sunDir(0, 0), up = W3.sunDir(90, 30);
      ok(near(s[0], 1) && near(s[1], 0) && near(up[1], 0.5) && up[2] > 0.86, 'sun bearing 0 is +x, positive toward +z, height in degrees'); }

    /* 6. shader hygiene: fixtures that must be noted, fixtures that must not, then the lib's own shaders */
    { const bad = { 'pow of a difference': 'float f = pow(1.0 - x, 5.0);', 'no floor': 'float s = sqrt(x - y);', 'without a clamp': 'float a = asin(d.y);', 'normalize': 'vec3 n = normalize(v);',
        'do not rise': 'float e = smoothstep(1.0, 0.25, r);', 'division by a length': 'vec3 v = d / length(d);', 'integer literal': 'float k = x * 2;', 'unbalanced': 'void main(){ float a = (1.0; }', 'mod by zero': 'float m = mod(x, 0.0);' };
      Object.keys(bad).forEach(k => ok(glslNotes(bad[k]).some(s => s.indexOf(k) >= 0), 'a shader fault must be noted (' + k + '): ' + bad[k]));
      const good = 'uniform vec3 uLamp[8];\nvoid main(){ float f = pow(clamp(1.0 - x, 0.0, 1.0), 5.0); float s = sqrt(max(x - y, 0.0)); float a = asin(clamp(d.y, -1.0, 1.0)); vec3 v = d / max(length(d), 0.0001);\n' +
        ' float e = 1.0 - smoothstep(0.25, 1.0, r); float g = exp(-h * 11.0) * 1e-4; for (int i = 0; i < 8; i++) { c += uLamp[i]; } // integer 3 in a comment\n}';
      ok(glslNotes(good).length === 0, 'an honest shader must get no note (got: ' + glslNotes(good).join('; ') + ')');
      Object.keys(W3.SHADERS).forEach(k => { const sh = W3.SHADERS[k], notes = glslNotes(sh.vs).concat(glslNotes(sh.fs));
        ok(notes.length === 0, 'shader ' + k + ': ' + notes.join('; '));
        ok(declared(sh.vs, 'varying').sort().join() === declared(sh.fs, 'varying').sort().join(), 'shader ' + k + ': the varyings of the two stages differ'); }); }

    /* ---- from here on the world itself: needs three ---- */
    const found = findThree(argv), sceneAt = argv.indexOf('--scene');
    if (!found.three) {
      if (found.asked) ok(false, '--three ' + (argv[argv.indexOf('--three') + 1] || '') + ': three could not be loaded from there ' + found.tried.slice(1).join(' ').trim() + ': the world checks were not run');
      if (sceneAt >= 0) ok(false, '--scene ' + (argv[sceneAt + 1] || '') + ' was not run: it needs three (pass --three <path to three.module.js>, or run it in a project that has three in node_modules)');
      skipped.push('three not found (looked in ' + (found.asked ? '--three' : 'WORLD3D_THREE, NODE_PATH and node_modules beside the project') + '): the world, camera, reset and demo-scene checks were not run');
      return; }
    const THREE = found.three; W3.use(THREE); R.three = 'r' + THREE.REVISION + ' (' + found.from + ')';
    const world = (opt) => { const doc = fakeDocument(), cv = doc.createElement('canvas'); return W3.create(null, Object.assign({ document: doc, canvas: cv, renderer: stubRenderer(cv), dpr: 1.5 }, opt || {})); };

    /* 7. what create builds */
    { const W = world(), kinds = {}; W.scene.traverse(ob => { kinds[ob.name || ob.type] = (kinds[ob.name || ob.type] || 0) + 1; });
      ok(kinds.sky === 1 && kinds.stars === 1 && kinds.key === 1 && kinds.HemisphereLight === 1 && kinds.DirectionalLight === 2, 'a world has a sky, stars, a hemisphere, a sun, a fill and a key light');
      ok(W.scene.fog && W.scene.fog.isFogExp2 && near(W.scene.fog.density, 0.00026), 'exponential fog');
      ok(W.renderer.toneMapping === THREE.ACESFilmicToneMapping && W.renderer.outputColorSpace === THREE.SRGBColorSpace && near(W.renderer.toneMappingExposure, 1.05), 'filmic tone mapping, sRGB output, the look\'s exposure');
      ok(W.canvas.width === 1920 && W.canvas.height === 1080, 'the drawing buffer is the stage times the pixel ratio');
      ok(W.lights.key.intensity === 0 && near(W.lights.sun.intensity, 2.3) && W.SUN.y > 0.05 && W.SUN.y < 0.12, 'the key light is off, the sun is low (4.7 degrees)');
      ok(/unknown look/.test(throws(() => world({ look: 'noon' }))) && /unknown look/.test(throws(() => W.look('noon'))), 'an unknown look is an error');
      const N = world({ look: 'night' }); ok(near(N.lights.sun.intensity, 0.22) && near(N.starGain, 1.5) && N.sky.material.uniforms.uCore.value.x === 0, 'the night look: a weak cool moon, more stars, no sun core');
      const C = world({ look: Object.assign({}, W3.LOOKS.dawn, { sun: 1.8, sunEl: 3 }) }); ok(near(C.lights.sun.intensity, 1.8) && near(C.SUN.y, Math.sin(3 * Math.PI / 180), 1e-9), 'a custom look starts from dawn and changes what it names');
      ok(near(world({ look: { sun: 1.8 } }).lights.hemi.intensity, 1.05) && near(world({}).lights.sun.intensity, 2.3), 'a look that names one value keeps the rest of dawn; no look is dawn');
      [[{ sunAZ: 33 }, /unknown look value "sunAZ"/], [{ zenith: 0x112233 }, /look\.zenith is a sky colour/], [{ horizon: [0.1, 0.2] }, /look\.horizon is a sky colour/], [{ exposure: 'bright' }, /look\.exposure is a number/],
        [{ sunEl: NaN }, /look\.sunEl is a number/], [{ fog: 'grey' }, /look\.fog: a colour is a hex number/], [{ sunColor: [1, 0.6] }, /look\.sunColor: a colour is a hex number/], [7, /a look is a name/], [['dawn'], /a look is a name/], [true, /a look is a name/]]
        .forEach(c => ok(c[1].test(throws(() => world({ look: c[0] }))), 'a look that must be refused: ' + JSON.stringify(c[0]) + ' -> ' + (throws(() => world({ look: c[0] })) || 'accepted').slice(0, 70)));
      [{ sunAz: 3, skyGain: 0.85 }, { fog: '#050c11', sunColor: [1, 0.66, 0.41] }, Object.assign({}, W3.LOOKS.night, { sun: 0.4 }), 'night', 'dawn']
        .forEach(c => ok(!throws(() => world({ look: c })), 'a look that must pass: ' + JSON.stringify(c).slice(0, 60) + ' -> ' + throws(() => world({ look: c }))));
      ok(/a look is a name/.test(throws(() => N.look())) && /unknown look value "sunn"/.test(throws(() => N.look({ sunn: 2 }))), 'W.look refuses no look and a mistyped value');
      N.look({ sun: 0.5 }); ok(near(N.lights.sun.intensity, 0.5) && near(N.lights.hemi.intensity, 0.42) && near(N.starGain, 1.5), 'W.look with one value changes it and keeps the rest of the look the world was built with (night stays night)');
      N.look('dawn'); ok(near(N.lights.hemi.intensity, 1.05) && near(N.starGain, 0.9), 'W.look with a name switches the whole look'); }

    /* 8. colours do not depend on ColorManagement.enabled (a page with lib/title3d.js switches it off) */
    { const CM = THREE.ColorManagement, was = CM.enabled, read = () => { const W = world(), m = W.mat('standard', { color: 0x9aa2a8, emissive: 0x102030 });
        return [m.color.r, m.color.g, m.color.b, m.emissive.b, W.lights.sun.color.g, W.scene.fog.color.b, W.lights.hemi.groundColor.r].map(v => v.toFixed(6)).join(); };
      CM.enabled = true; const on = read(); CM.enabled = false; const off = read(), still = CM.enabled; CM.enabled = was;
      ok(on === off, 'material, light and fog colours are the same with colour management on and off');
      ok(still === false, 'building a world does not switch colour management');
      ok(near(new THREE.Color().copy(world().color(0x808080)).r, 0.2158605, 1e-6), 'W.color gives linear light'); }

    /* 9. camera and projection */
    { const W = world(); W.view([0, 10, 0], [100, 10, 0], 40);
      const c = W.project(50, 10, 0), behind = W.project(-50, 10, 0), right = W.project(50, 10, 20), upw = W.project(50, 30, 0);
      ok(near(c[0], 640, 1e-6) && near(c[1], 360, 1e-6) && c[2] === true, 'a point on the axis lands on the stage centre');
      ok(behind[2] === false, 'a point behind the camera is not in front');
      ok(right[0] > 640 && upw[1] < 360, '+z is to the right when looking along +x; up is up');
      const edge = W.project(100, 10 + 100 * Math.tan(20 * Math.PI / 180), 0); ok(near(edge[1], 0, 1e-6), 'the field of view is vertical: half of it reaches the top edge');
      W.aim([0, 10, 0], [1, 0, 0], 40); const c2 = W.project(50, 10, 0); ok(near(c2[0], 640, 1e-6) && near(c2[1], 360, 1e-6), 'aim by direction looks the same way');
      W.shot({ p: [0, 10, 0], l: [100, 10, 0], f: 30 }, { p: [10, 10, 0], l: [100, 10, 0], f: 50 }, 0.5); ok(near(W.cam.position.x, 5) && near(W.cam.fov, 40), 'one move: position and field of view half way');
      W.shot({ p: [0, 10, 0], d: [1, 0, 0], f: 30 }, { p: [0, 10, 0], d: [0, 0, 1] }, 1); ok(W.project(0, 10, 50)[0] > 639.99 && W.project(0, 10, 50)[0] < 640.01, 'one move by direction ends looking along the second direction');
      ok(/camera position is \[x, y, z\]/.test(throws(() => W.view([NaN, 0, 0], [1, 0, 0]))) && /camera target is \[x, y, z\]/.test(throws(() => W.view([0, 0, 0]))) && /camera direction is \[x, y, z\]/.test(throws(() => W.aim([0, 0, 0], [1, 0]))),
        'a camera with no place, no target or no direction is refused (it would draw a black frame)');
      ok(/W\.shot\(a, b, u\) takes camera poses/.test(throws(() => W.shot({ p: [0, 0, 0] }, null, 0))) && /camera position is/.test(throws(() => W.shot({ p: [0, 10, 0], l: [100, 10, 0] }, { p: [10, 10, 0] }))), 'a move with no target, or with no u, is refused with a sentence');
      /* a pose that moves the camera itself, without W.view: the projection is right as soon as the pose returns */
      const D = world(); D.view([0, 10, 0], [100, 10, 0], 40);                     // the camera the world is sealed with
      D.pose(1, (t, w) => { w.cam.position.z = 30; }); const moved = D.project(50, 10, 0);
      D.pose(2, (t, w) => { w.cam.fov = 20; }); const tele = D.project(100, 10 + 100 * Math.tan(10 * Math.PI / 180), 0);
      ok(moved[0] < 300 && near(tele[1], 0, 1e-6), 'after a pose that wrote the camera position or its field of view directly, W.project already uses them (x ' + moved[0].toFixed(1) + ', y ' + tele[1].toFixed(4) + ')'); }

    /* 10. lamps, pools, glow, water */
    { const W = world(), lp = W.points().add(0, 12, 0, W3.LAMP.white, 3.4).add(40, 12, 0, 0xff0000, 2), P = lp.build(), pl = W.pools().add(0, 6, 15).add(40, 6, 15, W3.LAMP.sodium).build();
      ok(lp.count() === 2 && P.geometry.attributes.aSize.count === 2 && P.geometry.attributes.aColor.array[3] === 1 && P.geometry.attributes.aColor.array[4] === 0, 'light points: one position, colour and size each');
      ok(P.material.blending === THREE.AdditiveBlending && P.material.depthWrite === false && P.renderOrder === 20, 'lamps add light and write no depth');
      ok(pl.geometry.attributes.position.count === 8 && pl.geometry.index.count === 12 && pl.material.toneMapped === false && near(pl.geometry.attributes.color.array[0], 1), 'pools: one quad a lamp, added to the picture');
      const low = W.glow(0xffa020, 5, [0, 0.4, 0]), high = W.glow(0xffa020, 5, [0, 9, 0]);
      ok(near(low.position.y, 2.1) && high.position.y === 9, 'a glow sprite too near the ground is lifted (0.42 of its size); a high one is left alone');
      const lamps = []; for (let i = 0; i < 8; i++) lamps.push([i * 45, 12, 1, W3.LAMP.white]);
      const wt = W.water({ x0: -100, z0: -500, x1: 500, z1: 0, y: -2.6, lamps });
      ok(wt.material.uniforms.uLampPos.value.length === 8 && wt.material.uniforms.uSun === W.sky.material.uniforms.uSun && near(wt.position.y, -2.6), 'water: eight lamp streaks, the same sun as the dome');
      ok(/at most 8 lamps/.test(throws(() => W.water({ x0: 0, z0: -10, x1: 10, z1: 0, lamps: lamps.concat([[400, 12, 1]]) }))), 'a ninth lamp on the water is an error');
      ok(!throws(() => W.water({ x0: 0, z0: -10, x1: 10, z1: 0 })), 'water with no lamps is fine');
      ok(/needs its rectangle in metres/.test(throws(() => W.water())) && /got z1: "0"/.test(throws(() => W.water({ x0: 0, z0: -10, x1: 10, z1: '0' }))), 'water with no rectangle, or with one that is not numbers, is an error');
      /* every shader material: declared uniforms = supplied uniforms, declared attributes exist */
      W.scene.traverse(ob => { const m = ob.material; if (!m || !m.isShaderMaterial) return; const dec = declared(m.vertexShader, 'uniform').concat(declared(m.fragmentShader, 'uniform')).filter((x, i, a) => a.indexOf(x) === i).sort(), sup = Object.keys(m.uniforms).sort();
        ok(dec.join() === sup.join(), (ob.name || ob.type) + ': uniforms declared and supplied differ: declared only [' + dec.filter(x => sup.indexOf(x) < 0).join(', ') + '], supplied only [' + sup.filter(x => dec.indexOf(x) < 0).join(', ') + ']');
        declared(m.vertexShader, 'attribute').forEach(a => ok(!!ob.geometry.attributes[a], (ob.name || ob.type) + ': the geometry has no attribute ' + a)); });
      ok(/standard, lambert or basic/.test(throws(() => W.mat('phong', {}))), 'an unknown material kind is an error'); }

    /* 11. one frame from scratch */
    { const W = world(), box = W.solid([{ g: W.box(2, 2, 2), c: 0x884422 }]); box.name = 'crate'; const lp = W.points().add(0, 5, 0).build();
      const pose = (t, w) => { w.view([-20, 4, 0], [0, 1, 0], 36); if (t > 5) { box.position.set(t, 0, 0); box.material.opacity = 0.5; w.key({ at: [0, 3, 0], power: 9 }); w.exposure = 2; lp.gain = 0.3; w.lights.sun.intensity = 0.5; } };
      W.pose(8, pose); const moved = box.position.x === 8 && W.lights.key.intensity === 9 && W.exposure === 2;
      W.pose(1, pose);
      ok(moved && box.position.x === 0 && box.material.opacity === 1 && W.lights.key.intensity === 0 && near(W.exposure, 1.05) && lp.gain === 1 && near(W.lights.sun.intensity, 2.3), 'what a pose changed at 8 s is back at rest in the pose at 1 s, with no reset code in the scene');
      const cold = world(); const b2 = cold.solid([{ g: cold.box(2, 2, 2), c: 0x884422 }]); b2.name = 'crate'; const lp2 = cold.points().add(0, 5, 0).build();
      const pose2 = (t, w) => { w.view([-20, 4, 0], [0, 1, 0], 36); if (t > 5) { b2.position.set(t, 0, 0); b2.material.opacity = 0.5; w.key({ at: [0, 3, 0], power: 9 }); w.exposure = 2; lp2.gain = 0.3; w.lights.sun.intensity = 0.5; } };
      cold.pose(1, pose2); ok(cold.digest() === W.digest(), 'the world posed at 1 s after 8 s equals a new world posed at 1 s');
      W.pose(8, pose); const d8 = W.digest(); W.pose(1, pose); ok(d8 !== W.digest(), 'two different times give two different digests');
      const a = W3.audit(W, pose, [0, 3, 6, 9]); ok(a.ok && a.poses === 16, 'an honest pose passes the audit (' + JSON.stringify(a.leaks) + ')');
      ok(/needs at least one film time/.test(throws(() => W3.audit(W, pose, []))) && /needs at least one film time/.test(throws(() => W3.audit(W, pose))), 'an audit of no film times is refused: it would pass without posing anything');
      let calls = 0; const leaky = (t, w) => { calls++; w.view([-20, 4, 0], [0, 1, 0], 36); box.position.x = calls; };
      const b = W3.audit(W, leaky, [0, 3, 6]); ok(!b.ok && b.leaks.length > 0 && /crate/.test(b.leaks[0].value), 'a pose that counts its own calls is reported, and the object is named (' + JSON.stringify(b.leaks[0]) + ')');
      const dyn = world(), im = dyn.instanced(dyn.box(1, 1, 1), dyn.mat('standard', {}), [W3.M4(0, 0, 0), W3.M4(2, 0, 0)], { dynamic: true });
      dyn.pose(0, () => { im.setMatrixAt(0, W3.M4(9, 9, 9)); }); dyn.pose(1); ok(im.instanceMatrix.array[12] === 0 && im.instanceMatrix.array[13] === 0, 'instances a pose rewrites are restored when the mesh is marked dynamic'); }

    /* 11b. everything on the seal's list is put back: one pose changes each kind of value after 5 s, then an earlier time is posed */
    { const W = world(), box = W.solid([{ g: W.box(2, 2, 2), c: 0x884422 }]), arm = W.add(new THREE.Group(), 'arm'); box.name = 'crate';
      const house = W.add(new THREE.Mesh(W.box(1, 1, 1), W.mat('standard', { color: 0x999999, emissive: 0xffffff, map: W.noiseTex({ size: 8 }), emissiveMap: W.windowTex({}) })), 'house');
      const wt = W.water({ x0: 0, z0: -10, x1: 10, z1: 0 }), spare = W.mat('standard', { color: 0x00ff00 }), geo2 = W.box(1, 1, 1), tex2 = W.noiseTex({ size: 8, seed: 2 });
      const im = W.instanced(W.box(1, 1, 1), W.mat('standard', {}), [[W3.M4(0, 0, 0), 0xff0000], [W3.M4(2, 0, 0), 0x00ff00]], { dynamic: true });
      const mat0 = box.material, geo0 = box.geometry, map0 = house.material.map, noise0 = W.sky.material.uniforms.uNoise.value, U = wt.material.uniforms;
      const pose = (t, w) => { w.view([-20, 4, 0], [0, 1, 0], 36); if (t <= 5) return;
        w.look({ sunAz: 80, clouds: 0.2 });                                                           // first: a look writes the lights and the fog itself
        arm.add(box); box.material = spare; box.geometry = geo2; w.scene.remove(house);
        mat0.transparent = true; mat0.depthWrite = false; mat0.side = THREE.DoubleSide; mat0.envMapIntensity = 3; house.material.alphaTest = 0.5;
        house.material.map = tex2; house.material.emissiveMap.offset.set(0.3, 0.1); house.material.emissiveMap.rotation = 1; map0.repeat.set(4, 4);
        w.lights.key.decay = 1; w.lights.hemi.groundColor.setRGB(1, 0, 0); w.cam.aspect = 2; w.cam.zoom = 2; w.scene.fog.density = 0.01; w.scene.fog.color.setRGB(1, 1, 1);
        U.uRipple.value = 9; U.uDeep.value.set(1, 1, 1); U.uLampPos.value[3].set(7, 7, 7); w.sky.material.uniforms.uNoise.value = tex2;
        im.setColorAt(0, new THREE.Color(0, 0, 1)); im.setMatrixAt(1, W3.M4(5, 5, 5)); w.renderer.toneMapping = THREE.NoToneMapping; w.scene.background = new THREE.Color(1, 0, 0); };
      W.pose(8, pose); const changed = box.parent === arm && box.material === spare && house.parent === null && mat0.transparent === true && U.uRipple.value === 9 && W.sky.material.uniforms.uCloud.value === 0.2, v8 = mat0.version;
      const stopped = throws(() => W.pose(1, pose));
      ok(changed && !stopped && box.parent === W.scene && box.material === mat0 && box.geometry === geo0 && house.parent === W.scene, 'an object a pose gave another parent, material or geometry, or took out of the scene, is back as it was sealed' + (stopped ? ' (' + stopped.slice(0, 90) + ')' : ''));
      ok(mat0.transparent === false && mat0.depthWrite === true && mat0.side === THREE.FrontSide && mat0.envMapIntensity === 1 && house.material.alphaTest === 0 && mat0.version > v8, 'the flags that decide how a material is drawn are put back, and three is told to look at the material again');
      ok(house.material.map === map0 && house.material.emissiveMap.offset.x === 0 && house.material.emissiveMap.rotation === 0 && map0.repeat.x === 1, 'which texture a material uses, and where each of its textures sits, are put back (not only the colour map)');
      ok(W.lights.key.decay === 2 && near(W.lights.hemi.groundColor.r, W3.lin(0x0c1114)[0]) && near(W.cam.aspect, 1280 / 720) && W.cam.zoom === 1 && near(W.scene.fog.density, 0.00026) && W.scene.fog.color.r < 0.01, 'the decay of a light, the ground colour of the sky light, the lens and the fog are put back');
      ok(U.uRipple.value === 0.35 && U.uDeep.value.x < 0.01 && U.uLampPos.value[3].y === 1000 && W.sky.material.uniforms.uNoise.value === noise0 && near(W.SUN.y, Math.sin(4.7 * Math.PI / 180), 1e-9) && W.sky.material.uniforms.uCloud.value === 1,
        'shader uniforms are put back: a number, a vector, a list of vectors, a texture, and the look a pose switched');
      ok(im.instanceColor.array[2] === 0 && im.instanceColor.array[0] > 0.99 && im.instanceMatrix.array[28] === 2, 'the colours and the matrices of a dynamic instanced mesh are put back');
      ok(W.renderer.toneMapping === THREE.ACESFilmicToneMapping && W.scene.background === null, 'the tone mapping and the scene background are put back');
      const a = W3.audit(W, pose, [1, 8, 3, 9]); ok(a.ok, 'a pose that changes all of that after 5 s passes the audit: nothing reaches the earlier frames (' + JSON.stringify(a.leaks) + ')');
      let n = 0; const b = W3.audit(W, (t, w) => { pose(t, w); if (++n > 3) house.material.emissiveMap.offset.x = n; }, [1, 3]);
      ok(!b.ok && /house.*emissiveMap/.test(b.leaks[0].value), 'a value that depends on how often the scene was posed is reported with the object and the value (' + JSON.stringify(b.leaks[0]) + ')'); }

    /* 12. the seal guard, render, errors */
    { const W = world(); W.pose(0, (t, w) => w.view([0, 2, 0], [10, 2, 0], 40)); W.solid([{ g: W.box(1, 1, 1), c: 0x444444 }]);
      ok(/changed after it was sealed/.test(throws(() => W.pose(1))), 'an object added after the seal stops the next pose');
      W.seal(); ok(!throws(() => W.pose(1)), 'sealing again accepts it');
      ok(/takes a film time/.test(throws(() => W.pose(NaN))) && /takes a film time/.test(throws(() => W.pose(undefined, () => {}))) && !throws(() => W.pose(0)), 'a pose with no film time is refused; a pose at 0 s passes');
      ok(/needs where the light is/.test(throws(() => W.key({ power: 9 }))) && /needs where the light is/.test(throws(() => W.key({ at: [0, NaN, 0] }))) && !throws(() => W.key({ at: [0, 3, 0] })) && W.lights.key.intensity === 6 && !throws(() => W.key(null)) && W.lights.key.intensity === 0,
        'a key light with no place is refused; one with a place gets the default power; null switches it off');
      const lp = W.points().add(0, 5, 0).build(); W.seal(); W.lightGain = 3; lp.gain = 0.5; W.t = 4; W.exposure = 1.4; W.render();
      ok(W.renderer.calls === 1 && near(lp.material.uniforms.uGain.value, 1.5) && near(W.renderer.toneMappingExposure, 1.4) && near(lp.material.uniforms.uMin.value, 3.2) && near(W.sky.scale.x, W.cam.far * 0.9), 'render writes the gains, the exposure and the point scale, and keeps the dome inside the far plane');
      W.renderer.debug.onShaderError({ getProgramInfoLog: () => 'link failed', getShaderInfoLog: () => 'ERROR: 0:12: undeclared identifier' }, {}, {}, {});
      ok(/a shader did not compile.*undeclared identifier/.test(throws(() => W.render())), 'a shader that failed to compile stops the frame with the compiler\'s message');
      const clean = world(); ok(!throws(() => clean.draw(0, (t, w) => w.view([0, 2, 0], [10, 2, 0], 40))) && clean.renderer.calls === 1, 'a world with no shader error draws');
      const held = W3.worlds.length; clean.dispose();
      ok(clean.renderer.disposed === true && clean.renderer.lost === true && W3.worlds.length === held - 1 && W3.worlds.indexOf(clean) < 0, 'dispose releases the renderer, gives the GL context back and takes the world off the list');
      /* one object swapped for another after the seal: the count is the same, the world is not */
      const S = world(), old = S.solid([{ g: S.box(1, 1, 1), c: 0x444444 }]); old.name = 'old'; S.pose(0);
      S.scene.remove(old); const fresh = S.solid([{ g: S.box(1, 1, 1), c: 0x444444 }]); fresh.name = 'fresh';
      ok(/changed after it was sealed.*not in the seal: fresh/.test(throws(() => S.pose(1))), 'an object swapped for another after the seal stops the next pose and is named');
      S.scene.remove(old); S.seal();
      ok(!throws(() => S.pose(2, () => { fresh.position.x = 5; })) && old.parent === null && !throws(() => S.pose(3)) && fresh.position.x === 0, 'a new seal keeps what was removed out of the scene, and the object that was added is reset from then on');
      S.pose(4, (t, w) => { w.exposure = 3; fresh.position.x = 9; }); S.seal(); ok(near(S.exposure, 1.05) && fresh.position.x === 0, 'a new seal after a pose does not keep what that pose wrote'); }

    /* 13. a scene, run the way a page loads it but without a browser: --scene <file>, else the demo scene when it sits
       beside this lib (the skill folder has it; a scaffolded project may not). The scene must set the render contract,
       draw, and give the same world for the same t whatever was drawn before. */
    { const si = argv.indexOf('--scene'), named = si >= 0 && argv[si + 1] ? path.resolve(argv[si + 1]) : null, demo = path.join(__dirname, '..', 'scenes_world3d_demo.html');
      const file = named || (fs.existsSync(demo) ? demo : null), label = file ? path.basename(file) : '';
      if (!file) skipped.push('no --scene given and scenes_world3d_demo.html is not beside this lib: no scene was run');
      else if (!fs.existsSync(file) || !fs.existsSync(path.join(__dirname, 'filmback.js'))) ok(false, 'cannot run the scene: ' + (fs.existsSync(file) ? 'lib/filmback.js is missing' : file + ' does not exist'));
      else try {
        const page = loadScene(file, THREE), contract = typeof page.__seek === 'function' && typeof page.__step === 'function' && page.__total > 0;
        ok(contract, label + ' sets the render contract (__seek, __step, __total)');
        const total = page.__total, at = i => total * i / 8 - (i === 8 ? 1 / 30 : 0);
        if (contract) await page.__seek(0);
        const W = contract ? (page.WORLD3D.worlds || [])[0] : null;
        if (contract) ok(!!W && page.stub && page.stub.calls >= 1, label + ' builds a world and draws a frame at 0 s');
        if (W) { const cold = []; for (let i = 0; i <= 8; i++) { await page.__seek(at(i)); cold.push(W.digest()); }
          const back = []; for (let i = 8; i >= 0; i--) { await page.__seek(at(i)); back[i] = W.digest(); }
          const twice = []; for (let i = 0; i <= 8; i++) { await page.__seek(at(i)); await page.__step(at(i)); twice.push(W.digest()); }
          const bad = cold.map((d, i) => (d === back[i] && d === twice[i]) ? -1 : i).filter(i => i >= 0);
          ok(bad.length === 0, label + ': the world at t depends on what was drawn before, at ' + bad.map(i => at(i).toFixed(2) + ' s').join(', '));
          ok(cold.filter((d, i, a) => a.indexOf(d) === i).length >= 7, label + ' moves: nine times give at least seven different worlds');
          let count = 0, lamps = 0; W.scene.traverse(ob => { count++; if (ob.isPoints && ob !== W.stars) lamps += ob.geometry.attributes.position.count; });
          ok(count > 12 && lamps > 0, label + ' has a place: ' + count + ' objects, ' + lamps + ' lamps'); }
        ok(page.rafCalls === 0, label + ' schedules nothing in render mode');
      } catch (e) { ok(false, label + ' failed without a browser: ' + String(e && e.stack || e).split('\n').slice(0, 4).join(' / ')); } }

  }
  /* load a scene the way a page does, without a browser: this lib and lib/filmback.js, then the scene's own inline script,
     in a separate context that has a document and is given no require, no process and no file system (not a sandbox). The renderer is
     a stub, so nothing is drawn: this checks that the scene builds, runs and is a function of t, not what it looks like. */
  function loadScene(file, THREE, search) {
    const fs = require('fs'), path = require('path'), vm = require('vm');
    /* the scene's own code: the last script block that has no src and is JavaScript (a shader kept in a script tag is not) */
    const html = fs.readFileSync(file, 'utf8').replace(/<!--[\s\S]*?-->/g, ''), open = /^<script\b([^>]*)>/i;
    const blocks = (html.match(/<script\b[^>]*>[\s\S]*?<\/script>/gi) || []).filter(b => { const at = open.exec(b)[1], type = (/\btype\s*=\s*["']?([^"'\s>]+)/i.exec(at) || [])[1];
      return !/\bsrc\s*=/i.test(at) && (!type || /^(module|(text|application)\/(java|ecma)script)$/i.test(type)) && b.replace(open, '').replace(/<\/script>$/i, '').trim(); });
    if (!blocks.length) throw new Error('no inline <script> block in ' + path.basename(file));
    if (/\btype\s*=\s*["']?module/i.test(open.exec(blocks[blocks.length - 1])[1])) throw new Error('the inline script of ' + path.basename(file) + ' is a module: it cannot be run without a browser');
    const others = (html.match(/<script[^>]*\bsrc\s*=\s*["'][^"']+["']/gi) || []).map(s => s.replace(/^.*src\s*=\s*["']/i, '').replace(/["']$/, '')).filter(s => !/(^|\/)(world3d|filmback)\.js$/.test(s));
    if (others.length) throw new Error('a scene is run without a browser only when it loads lib/world3d.js and lib/filmback.js and nothing else; this one also loads ' + others.join(', '));
    const doc = fakeDocument(), page = { document: doc, location: { search: search || '?render', href: doc.baseURI }, devicePixelRatio: 1.5, console, URLSearchParams, rafCalls: 0, stub: null };
    page.window = page; page.requestAnimationFrame = () => { page.rafCalls++; };
    const ctx = vm.createContext(page);
    ['world3d.js', 'filmback.js'].forEach(f => vm.runInContext(fs.readFileSync(path.join(__dirname, f), 'utf8'), ctx, { filename: f }));
    page.WORLD3D.use(Object.assign({}, THREE, { WebGLRenderer: function (p) { page.stub = stubRenderer(p.canvas); return page.stub; } }));
    vm.runInContext(blocks[blocks.length - 1].replace(open, '').replace(/<\/script>$/i, ''), ctx, { filename: path.basename(file) });
    return page;
  }
  function cli(argv) {
    const novalue = ['--three', '--scene'].filter(f => { const i = argv.indexOf(f); return i >= 0 && (!argv[i + 1] || /^--/.test(argv[i + 1])); });
    if (novalue.length) { process.stdout.write('world3d.js: ' + novalue[0] + ' needs a path\n  node lib/world3d.js --selftest [--three <path to three.module.js>] [--scene <scene.html>]\n'); process.exit(2); }
    if (argv.indexOf('--selftest') >= 0) { selftest(argv).then(r => { process.stdout.write(JSON.stringify(r, null, 2) + '\n'); process.exit(r.ok ? 0 : 1); }, e => { process.stdout.write(JSON.stringify({ ok: false, fails: [String(e && e.stack || e)] }, null, 2) + '\n'); process.exit(1); }); return; }
    process.stdout.write('world3d.js: WORLD3D, a small three.js world posed from scratch for every frame\n  node lib/world3d.js --selftest [--three <path to three.module.js>] [--scene <scene.html>]\n');
    process.exit(argv.indexOf('--help') >= 0 || argv.indexOf('-h') >= 0 ? 0 : 2);
  }
  W3.selftest = selftest;
  if (IS_NODE) { W3.loadScene = loadScene; W3.findThree = findThree; }           // node only: run a scene without a browser (what --scene does)
  root.WORLD3D = W3;
  if (IS_NODE && typeof module !== 'undefined' && module.exports) { module.exports = W3; if (require.main === module) cli(process.argv.slice(2)); }
})(typeof window !== 'undefined' ? window : globalThis);
