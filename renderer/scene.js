// Procedural living-room scene: a dense, realistic Christmas tree (left) and a marble
// fireplace with a living fire (right). Static parts are painted once to offscreen
// canvases; only lights, fire, candles and glow are drawn per frame. Everything is
// seeded, so every frame (and every re-render) is identical for a given time t.
(function () {
  const TAU = Math.PI * 2;
  function rng(seed) {
    return function () {
      seed |= 0; seed = (seed + 0x6D2B79F5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const mix = (a, b, k) => a.map((v, i) => Math.round(v + (b[i] - v) * k));
  const rgb = (c, a = 1) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
  const off = (w, h) => { const c = document.createElement("canvas"); c.width = Math.ceil(w); c.height = Math.ceil(h); return c; };

  function layout(W, H) {
    const shorts = H > W;
    const S = shorts ? W / 1250 : H / 1080;
    return {
      S, shorts, floorY: H - (shorts ? 70 : 46) * S,
      tree: { cx: (shorts ? 190 : 265) * S, h: (shorts ? 560 : 640) * S, w: (shorts ? 370 : 430) * S },
      fire: { cx: W - (shorts ? 225 : 285) * S, w: (shorts ? 400 : 440) * S, h: (shorts ? 360 : 380) * S },
    };
  }

  // ------------------------------------------------------------------ tree
  function treeHalfWidth(y, T) {
    // y: 0 (tip) .. 1 (base). Tiered silhouette: 7 scalloped tiers on a cone.
    const tiers = 7, k = y * tiers, f = k - Math.floor(k);
    return T.w * 0.5 * Math.pow(y, 0.92) * (0.80 + 0.22 * Math.pow(f, 0.7));
  }

  function paintTree(L) {
    const T = L.tree, S = L.S, pad = 60 * S;
    const W = T.w + pad * 2, H = T.h + pad * 2;
    const back = off(W, H), front = off(W, H);
    const b = back.getContext("2d"), f = front.getContext("2d");
    const R = rng(1225);
    const cx = W / 2, top = pad + 28 * S, base = top + T.h * 0.86;
    const lights = [], balls = [];

    // trunk
    const tg = b.createLinearGradient(cx - 16 * S, 0, cx + 16 * S, 0);
    tg.addColorStop(0, "#2a170c"); tg.addColorStop(0.5, "#5a3620"); tg.addColorStop(1, "#24140a");
    b.fillStyle = tg; b.fillRect(cx - 15 * S, base - 30 * S, 30 * S, 62 * S);

    const dark = [10, 38, 24], mid = [26, 84, 52], light = [92, 150, 96], frost = [160, 196, 150];
    function tuft(ctx, x, y, z, side) {
      const n = 6 + Math.floor(R() * 4), len = (7 + R() * 9) * S;
      const shade = Math.min(1, Math.max(0, z * 0.85 + side * 0.18 + (R() - 0.5) * 0.25));
      const col = shade < 0.5 ? mix(dark, mid, shade * 2) : mix(mid, light, (shade - 0.5) * 2);
      ctx.strokeStyle = rgb(col, 0.95); ctx.lineWidth = 1.25 * S; ctx.lineCap = "round";
      const dir = Math.atan2(1, side * 1.6) + (R() - 0.5) * 0.5; // outward and drooping
      ctx.beginPath();
      for (let i = 0; i < n; i++) {
        const a = dir + (i / (n - 1) - 0.5) * 1.9, l = len * (0.6 + R() * 0.5);
        ctx.moveTo(x, y); ctx.lineTo(x + Math.cos(a) * l, y + Math.sin(a) * l * 0.8);
      }
      ctx.stroke();
      if (shade > 0.86 && R() < 0.35) { ctx.strokeStyle = rgb(frost, 0.35); ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + Math.cos(dir) * len, y + Math.sin(dir) * len * 0.8); ctx.stroke(); }
    }
    const tufts = [];
    for (let i = 0; i < 9500; i++) {
      const y = Math.sqrt(R()); // denser towards the wider base
      const hw = treeHalfWidth(y, T);
      const u = (R() * 2 - 1), x = u * hw * (0.25 + 0.75 * Math.sqrt(Math.abs(u)) * Math.sign(u) * Math.sign(u));
      const z = 1 - Math.abs(u) * 0.35 - R() * 0.55 + (y > 0.95 ? -0.2 : 0);
      tufts.push({ x: cx + x, y: top + y * T.h * 0.86, z, side: x / (hw + 1e-6) });
    }
    tufts.sort((p, q) => p.z - q.z);
    const cut = Math.floor(tufts.length * 0.78);
    for (let i = 0; i < cut; i++) tuft(b, tufts[i].x, tufts[i].y, tufts[i].z, tufts[i].side);

    // gold ribbon garland spiralling down (drawn between the back and front needles)
    for (let g = 0; g < 4; g++) {
      const y0 = 0.22 + g * 0.19, y1 = y0 + 0.11;
      const pts = [];
      for (let s = 0; s <= 40; s++) {
        const k = s / 40, y = y0 + (y1 - y0) * k;
        const hw = treeHalfWidth(y, T) * 0.92;
        pts.push([cx - hw + 2 * hw * k, top + y * T.h * 0.86 + Math.sin(k * Math.PI) * 18 * S]);
      }
      for (const [w, col] of [[7 * S, "rgba(90,60,15,0.55)"], [5 * S, "#B8892E"], [2.2 * S, "#F3DC97"]]) {
        b.strokeStyle = col; b.lineWidth = w; b.lineCap = "round"; b.beginPath();
        pts.forEach(([x, y], i) => (i ? b.lineTo(x, y) : b.moveTo(x, y))); b.stroke();
      }
    }
    // fairy-light strings: positions along gentle spirals
    for (let g = 0; g < 7; g++) {
      const y0 = 0.12 + g * 0.125;
      for (let s = 0; s < 12 + g * 3; s++) {
        const k = (s + R() * 0.6) / (12 + g * 3), y = y0 + 0.06 * k + (R() - 0.5) * 0.02;
        const hw = treeHalfWidth(y, T) * 0.9;
        lights.push({ x: cx - hw + 2 * hw * k, y: top + y * T.h * 0.86 + Math.sin(k * Math.PI) * 10 * S, p: R() * TAU, s: 0.8 + R() * 1.8, warm: R() });
      }
    }
    for (let i = cut; i < tufts.length; i++) if (R() < 0.55) tuft(f, tufts[i].x, tufts[i].y, tufts[i].z + 0.1, tufts[i].side);

    // glass baubles
    const palette = [[142, 20, 38], [201, 160, 74], [120, 14, 30], [232, 220, 196], [176, 128, 52], [30, 70, 60]];
    for (let i = 0; i < 34; i++) {
      const y = 0.16 + R() * 0.8, hw = treeHalfWidth(y, T) * 0.78;
      const x = cx + (R() * 2 - 1) * hw, yy = top + y * T.h * 0.86, r = (8 + R() * 8 + y * 5) * S;
      if (balls.some((o) => Math.hypot(o.x - x, o.y - yy) < (o.r + r) * 1.15)) continue;
      balls.push({ x, y: yy, r });
      const c = palette[Math.floor(R() * palette.length)];
      f.save();
      f.shadowColor = "rgba(0,0,0,0.45)"; f.shadowBlur = 6 * S; f.shadowOffsetY = 3 * S;
      const g = f.createRadialGradient(x - r * 0.35, yy - r * 0.4, r * 0.1, x, yy, r);
      g.addColorStop(0, rgb(mix(c, [255, 255, 255], 0.55))); g.addColorStop(0.35, rgb(c)); g.addColorStop(1, rgb(mix(c, [0, 0, 0], 0.65)));
      f.fillStyle = g; f.beginPath(); f.arc(x, yy, r, 0, TAU); f.fill();
      f.restore();
      f.fillStyle = "rgba(255,255,255,0.75)"; f.beginPath(); f.ellipse(x - r * 0.38, yy - r * 0.42, r * 0.22, r * 0.12, -0.6, 0, TAU); f.fill();
      f.fillStyle = "rgba(255,190,110,0.25)"; f.beginPath(); f.arc(x + r * 0.45, yy + r * 0.4, r * 0.25, 0, TAU); f.fill();
      const cg = f.createLinearGradient(x - r * 0.25, 0, x + r * 0.25, 0);
      cg.addColorStop(0, "#8a6a2a"); cg.addColorStop(0.5, "#f1d78f"); cg.addColorStop(1, "#7a5a20");
      f.fillStyle = cg; f.fillRect(x - r * 0.24, yy - r - 3 * S, r * 0.48, 4 * S);
    }

    // presents
    const gifts = [
      { dx: -0.36, w: 0.25, h: 0.12, c: [112, 16, 32], rib: "#E9CF86" },
      { dx: 0.18, w: 0.22, h: 0.15, c: [18, 64, 46], rib: "#E9CF86" },
      { dx: -0.06, w: 0.17, h: 0.085, c: [236, 226, 204], rib: "#9E1B2E" },
      { dx: 0.38, w: 0.14, h: 0.08, c: [168, 124, 48], rib: "#7A1222" },
    ];
    const gb = base + 34 * S;
    for (const p of gifts) {
      const w = p.w * T.w, h = p.h * T.w, x = cx + p.dx * T.w - w / 2, y = gb - h;
      f.save(); f.shadowColor = "rgba(0,0,0,0.5)"; f.shadowBlur = 14 * S; f.shadowOffsetY = 4 * S;
      const g = f.createLinearGradient(x, y, x + w, y + h);
      g.addColorStop(0, rgb(mix(p.c, [255, 255, 255], 0.15))); g.addColorStop(1, rgb(mix(p.c, [0, 0, 0], 0.45)));
      f.fillStyle = g; f.fillRect(x, y, w, h); f.restore();
      f.fillStyle = rgb(mix(p.c, [255, 255, 255], 0.25)); f.fillRect(x - 2 * S, y - 6 * S, w + 4 * S, 8 * S); // lid
      f.fillStyle = p.rib; f.fillRect(x + w / 2 - 4 * S, y - 6 * S, 8 * S, h + 6 * S);
      f.fillRect(x - 2 * S, y + h * 0.35, w + 4 * S, 6 * S);
      f.strokeStyle = p.rib; f.lineWidth = 4 * S;
      f.beginPath(); f.ellipse(x + w / 2 - 9 * S, y - 10 * S, 10 * S, 6 * S, 0.5, 0, TAU); f.stroke();
      f.beginPath(); f.ellipse(x + w / 2 + 9 * S, y - 10 * S, 10 * S, 6 * S, -0.5, 0, TAU); f.stroke();
    }
    return { back, front, lights, x: T.cx - W / 2, y: L.floorY - (gb - 0) - 2 * S, starX: cx, starY: top - 4 * S, S };
  }

  // ------------------------------------------------------------- fireplace
  function paintFireplace(L) {
    const F = L.fire, S = L.S, pad = 50 * S;
    const W = F.w + pad * 2, H = F.h + pad * 2 + 120 * S;
    const c = off(W, H), g = c.getContext("2d");
    const R = rng(2512);
    const x0 = pad, y0 = pad + 120 * S, w = F.w, h = F.h; // mantel top-left
    const marble = (x, y, ww, hh) => {
      const lg = g.createLinearGradient(x, y, x + ww * 0.3, y + hh);
      lg.addColorStop(0, "#F4EEE1"); lg.addColorStop(0.5, "#E3D8C3"); lg.addColorStop(1, "#C9BB9F");
      g.fillStyle = lg; g.fillRect(x, y, ww, hh);
      g.save(); g.beginPath(); g.rect(x, y, ww, hh); g.clip();
      for (let i = 0; i < 9; i++) { // veins
        g.strokeStyle = `rgba(120,108,90,${0.10 + R() * 0.12})`; g.lineWidth = (0.6 + R() * 1.4) * S;
        g.beginPath(); let vx = x + R() * ww, vy = y;
        g.moveTo(vx, vy);
        for (let k = 0; k < 6; k++) { vx += (R() - 0.5) * ww * 0.25; vy += hh / 6; g.lineTo(vx, vy); }
        g.stroke();
      }
      g.restore();
    };
    // shadow on the wall
    g.save(); g.shadowColor = "rgba(0,0,0,0.55)"; g.shadowBlur = 30 * S; g.fillStyle = "#000";
    g.fillRect(x0 + 10 * S, y0 + 10 * S, w - 20 * S, h - 10 * S); g.restore();
    // body, pilasters, opening
    marble(x0 + 18 * S, y0 + 30 * S, w - 36 * S, h - 30 * S);
    const ox = x0 + w * 0.22, ow = w * 0.56, oy = y0 + h * 0.32, oh = h - h * 0.32 - 18 * S;
    for (const px of [x0 + 18 * S, x0 + w - 18 * S - w * 0.13]) {
      marble(px, y0 + 30 * S, w * 0.13, h - 30 * S);
      g.strokeStyle = "rgba(255,255,255,0.55)"; g.lineWidth = 1.5 * S; g.strokeRect(px + 8 * S, y0 + 52 * S, w * 0.13 - 16 * S, h - 82 * S);
      g.strokeStyle = "rgba(90,78,60,0.35)"; g.strokeRect(px + 10 * S, y0 + 54 * S, w * 0.13 - 20 * S, h - 86 * S);
    }
    // firebox
    g.save(); g.beginPath();
    g.moveTo(ox, oy + oh); g.lineTo(ox, oy + ow * 0.18); g.quadraticCurveTo(ox, oy, ox + ow * 0.18, oy);
    g.lineTo(ox + ow * 0.82, oy); g.quadraticCurveTo(ox + ow, oy, ox + ow, oy + ow * 0.18); g.lineTo(ox + ow, oy + oh); g.closePath();
    g.fillStyle = "#120806"; g.fill(); g.clip();
    for (let r = 0; r < 12; r++) for (let k = 0; k < 9; k++) { // soot-dark bricks
      const bw = ow / 6, bh = oh / 11, bx = ox + k * bw - (r % 2) * bw / 2, by = oy + r * bh;
      g.fillStyle = `rgba(${70 + R() * 30},${28 + R() * 14},${18 + R() * 8},${0.35 + r * 0.03})`;
      g.fillRect(bx + 1.5 * S, by + 1.5 * S, bw - 3 * S, bh - 3 * S);
    }
    const sg = g.createLinearGradient(0, oy, 0, oy + oh); sg.addColorStop(0, "rgba(0,0,0,0.85)"); sg.addColorStop(1, "rgba(0,0,0,0.15)");
    g.fillStyle = sg; g.fillRect(ox, oy, ow, oh);
    g.restore();
    g.strokeStyle = "#B9AA8A"; g.lineWidth = 4 * S; g.stroke();
    // logs
    const logY = oy + oh - 22 * S;
    for (const [lx, lw, rot] of [[0.18, 0.62, -0.06], [0.30, 0.5, 0.08]]) {
      g.save(); g.translate(ox + ow * (lx + lw / 2), logY - (rot > 0 ? 10 * S : 0)); g.rotate(rot);
      const lg = g.createLinearGradient(0, -12 * S, 0, 12 * S);
      lg.addColorStop(0, "#5a3a22"); lg.addColorStop(0.5, "#3a2414"); lg.addColorStop(1, "#1a0e06");
      g.fillStyle = lg; g.beginPath(); g.roundRect(-ow * lw / 2, -11 * S, ow * lw, 22 * S, 11 * S); g.fill();
      g.fillStyle = "#c08a5a"; g.beginPath(); g.ellipse(ow * lw / 2 - 4 * S, 0, 6 * S, 10.5 * S, 0, 0, TAU); g.fill();
      g.strokeStyle = "#7a5030"; g.lineWidth = 1 * S; g.beginPath(); g.ellipse(ow * lw / 2 - 4 * S, 0, 3.2 * S, 6 * S, 0, 0, TAU); g.stroke();
      g.restore();
    }
    // hearth + mantel shelf with moulding
    marble(x0 - 6 * S, y0 + h - 16 * S, w + 12 * S, 16 * S);
    g.save(); g.shadowColor = "rgba(0,0,0,0.45)"; g.shadowBlur = 12 * S; g.shadowOffsetY = 6 * S;
    marble(x0 - 14 * S, y0, w + 28 * S, 26 * S); g.restore();
    marble(x0 - 14 * S, y0, w + 28 * S, 26 * S);
    g.fillStyle = "rgba(255,255,255,0.55)"; g.fillRect(x0 - 14 * S, y0, w + 28 * S, 2 * S);
    g.fillStyle = "rgba(80,70,55,0.35)"; g.fillRect(x0 - 4 * S, y0 + 26 * S, w + 8 * S, 4 * S);

    // greenery garland along the shelf (needles), then berries
    const lights = [];
    const dark = [12, 44, 28], light = [80, 138, 86];
    for (let i = 0; i < 2600; i++) {
      const k = R(), sag = Math.sin(k * Math.PI * 3) * 0.5 + 0.5;
      const x = x0 - 18 * S + k * (w + 36 * S), y = y0 + 2 * S + sag * 26 * S + (R() - 0.5) * 22 * S;
      const z = R(), col = mix(dark, light, z), len = (6 + R() * 7) * S, a = R() * TAU;
      g.strokeStyle = rgb(col, 0.95); g.lineWidth = 1.2 * S; g.beginPath(); g.moveTo(x, y); g.lineTo(x + Math.cos(a) * len, y + Math.sin(a) * len); g.stroke();
    }
    for (let i = 0; i < 26; i++) {
      const k = i / 25, sag = Math.sin(k * Math.PI * 3) * 0.5 + 0.5;
      const x = x0 - 10 * S + k * (w + 20 * S), y = y0 + 8 * S + sag * 26 * S;
      if (i % 3 === 0) { g.fillStyle = "#8E1426"; g.beginPath(); g.arc(x + 6 * S, y + 4 * S, 4 * S, 0, TAU); g.arc(x + 11 * S, y + 7 * S, 3.4 * S, 0, TAU); g.fill(); }
      lights.push({ x: x + (R() - 0.5) * 8 * S, y: y + (R() - 0.5) * 12 * S, p: R() * TAU, s: 1 + R() * 1.6, warm: 1 });
    }
    // brass candlesticks + candles on the shelf
    const candles = [];
    for (const cxk of [0.07, 0.93]) {
      const cx = x0 + w * cxk, cy = y0 - 2 * S;
      const bg = g.createLinearGradient(cx - 12 * S, 0, cx + 12 * S, 0);
      bg.addColorStop(0, "#6e5320"); bg.addColorStop(0.45, "#f3dc97"); bg.addColorStop(1, "#5c4418");
      g.fillStyle = bg; g.beginPath(); g.ellipse(cx, cy, 16 * S, 5 * S, 0, 0, TAU); g.fill();
      g.fillRect(cx - 4 * S, cy - 46 * S, 8 * S, 46 * S);
      g.beginPath(); g.ellipse(cx, cy - 46 * S, 10 * S, 3.5 * S, 0, 0, TAU); g.fill();
      const cg = g.createLinearGradient(cx - 6 * S, 0, cx + 6 * S, 0);
      cg.addColorStop(0, "#d9d0bc"); cg.addColorStop(0.5, "#fffaf0"); cg.addColorStop(1, "#cfc4ad");
      g.fillStyle = cg; g.fillRect(cx - 6 * S, cy - 104 * S, 12 * S, 58 * S);
      g.strokeStyle = "#222"; g.lineWidth = 1.2 * S; g.beginPath(); g.moveTo(cx, cy - 104 * S); g.lineTo(cx, cy - 109 * S); g.stroke();
      candles.push({ x: cx, y: cy - 110 * S });
    }
    // velvet stockings with fur cuffs
    const cols = [[128, 16, 34], [18, 70, 48], [128, 16, 34]];
    cols.forEach((col, i) => {
      const sx = x0 + w * (0.3 + i * 0.2), sy = y0 + 28 * S, sw = 30 * S, sh = 70 * S;
      g.save(); g.shadowColor = "rgba(0,0,0,0.45)"; g.shadowBlur = 8 * S; g.shadowOffsetY = 4 * S;
      const vg = g.createLinearGradient(sx - sw / 2, 0, sx + sw / 2, 0);
      vg.addColorStop(0, rgb(mix(col, [0, 0, 0], 0.5))); vg.addColorStop(0.45, rgb(mix(col, [255, 255, 255], 0.12))); vg.addColorStop(1, rgb(mix(col, [0, 0, 0], 0.55)));
      g.fillStyle = vg; g.beginPath();
      g.moveTo(sx - sw / 2, sy); g.lineTo(sx + sw / 2, sy); g.lineTo(sx + sw / 2, sy + sh);
      g.quadraticCurveTo(sx + sw / 2, sy + sh + 22 * S, sx + sw / 2 - 26 * S, sy + sh + 22 * S);
      g.quadraticCurveTo(sx - sw / 2 - 30 * S, sy + sh + 22 * S, sx - sw / 2 - 26 * S, sy + sh + 4 * S);
      g.quadraticCurveTo(sx - sw / 2 - 18 * S, sy + sh - 6 * S, sx - sw / 2, sy + sh - 8 * S); g.closePath(); g.fill();
      g.restore();
      for (let k = 0; k < 160; k++) { // fur cuff
        g.fillStyle = `rgba(${235 + R() * 20},${232 + R() * 20},${222 + R() * 20},${0.5 + R() * 0.5})`;
        g.beginPath(); g.arc(sx - sw / 2 - 3 * S + R() * (sw + 6 * S), sy + R() * 16 * S, (1.5 + R() * 2.5) * S, 0, TAU); g.fill();
      }
    });
    return {
      canvas: c, lights, candles, S,
      x: F.cx - W / 2, y: L.floorY - (y0 + h) + 0 * S,
      fire: { x: ox + ow / 2, y: logY - 6 * S, w: ow * 0.62, h: oh * 0.8 },
      box: { x: ox, y: oy, w: ow, h: oh },
    };
  }

  // ------------------------------------------------------------- per frame
  let cache = null;
  function ensure(W, H) {
    if (cache && cache.W === W && cache.H === H) return cache;
    const L = layout(W, H);
    cache = { W, H, L, tree: paintTree(L), fire: paintFireplace(L) };
    return cache;
  }

  function glow(ctx, x, y, r, col, a) {
    const g = ctx.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, rgb(col, a)); g.addColorStop(0.35, rgb(col, a * 0.35)); g.addColorStop(1, rgb(col, 0));
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, r, 0, TAU); ctx.fill();
  }

  function drawLights(ctx, list, ox, oy, S, t) {
    ctx.save(); ctx.globalCompositeOperation = "lighter";
    for (const l of list) {
      const tw = 0.55 + 0.45 * Math.sin(t * l.s + l.p);
      const col = l.warm > 0.85 ? [255, 170, 120] : [255, 226, 160];
      glow(ctx, ox + l.x, oy + l.y, 11 * S, col, 0.55 * tw);
      ctx.fillStyle = `rgba(255,248,225,${0.65 + 0.35 * tw})`; ctx.beginPath(); ctx.arc(ox + l.x, oy + l.y, 1.9 * S, 0, TAU); ctx.fill();
    }
    ctx.restore();
  }

  function flame(ctx, x, y, w, h, t, i) {
    const sway = Math.sin(t * 3.1 + i * 1.7) * w * 0.35 + Math.sin(t * 7.3 + i) * w * 0.12;
    const hh = h * (0.7 + 0.3 * Math.abs(Math.sin(t * 2.3 + i * 2.1)) + 0.12 * Math.sin(t * 11 + i * 3));
    const g = ctx.createLinearGradient(0, y, 0, y - hh);
    g.addColorStop(0, "rgba(255,228,170,0.75)"); g.addColorStop(0.25, "rgba(255,170,64,0.7)");
    g.addColorStop(0.6, "rgba(240,96,24,0.55)"); g.addColorStop(1, "rgba(180,40,10,0)");
    ctx.fillStyle = g; ctx.beginPath();
    ctx.moveTo(x - w / 2, y);
    ctx.bezierCurveTo(x - w * 0.6, y - hh * 0.45, x + sway * 0.4 - w * 0.2, y - hh * 0.7, x + sway, y - hh);
    ctx.bezierCurveTo(x + sway * 0.4 + w * 0.2, y - hh * 0.7, x + w * 0.6, y - hh * 0.45, x + w / 2, y);
    ctx.closePath(); ctx.fill();
  }

  window.drawRoom = function (ctx, W, H, t) {
    const C = ensure(W, H), { L, tree, fire } = C, S = L.S;
    const flick = 0.82 + 0.1 * Math.sin(t * 6.7) + 0.08 * Math.sin(t * 13.3 + 1.3);

    // wooden floor
    const fy = L.floorY;
    const fg = ctx.createLinearGradient(0, fy, 0, H);
    fg.addColorStop(0, "#2a160c"); fg.addColorStop(1, "#120804");
    ctx.fillStyle = fg; ctx.fillRect(0, fy, W, H - fy);
    ctx.fillStyle = "rgba(255,210,150,0.10)"; ctx.fillRect(0, fy, W, 2 * S);
    ctx.strokeStyle = "rgba(0,0,0,0.35)"; ctx.lineWidth = 1 * S;
    for (let i = 1; i < 4; i++) { const y = fy + (H - fy) * (i / 4) ** 1.4; ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }

    // warm room light from the fire (on the wall and floor)
    const fx = fire.x + fire.fire.x, fyy = fire.y + fire.fire.y;
    glow(ctx, fx, fyy, 620 * S, [255, 130, 50], 0.16 * flick);
    glow(ctx, tree.x + tree.back.width / 2, fy - 200 * S, 420 * S, [255, 200, 120], 0.07);

    // tree
    ctx.save(); ctx.fillStyle = "rgba(0,0,0,0.45)"; ctx.beginPath();
    ctx.ellipse(L.tree.cx, fy + 4 * S, L.tree.w * 0.55, 16 * S, 0, 0, TAU); ctx.fill(); ctx.restore();
    ctx.drawImage(tree.back, tree.x, tree.y);
    drawLights(ctx, tree.lights.filter((_, i) => i % 3 !== 0), tree.x, tree.y, S, t);
    ctx.drawImage(tree.front, tree.x, tree.y);
    drawLights(ctx, tree.lights.filter((_, i) => i % 3 === 0), tree.x, tree.y, S, t);
    // star topper
    const sx = tree.x + tree.starX, sy = tree.y + tree.starY;
    ctx.save(); ctx.globalCompositeOperation = "lighter";
    glow(ctx, sx, sy, (60 + 8 * Math.sin(t * 2.2)) * S, [255, 225, 150], 0.5);
    ctx.restore();
    ctx.save(); ctx.translate(sx, sy);
    const sg = ctx.createLinearGradient(-20 * S, -20 * S, 20 * S, 20 * S);
    sg.addColorStop(0, "#fff3c4"); sg.addColorStop(0.5, "#d9b45a"); sg.addColorStop(1, "#8a6420");
    ctx.fillStyle = sg; ctx.beginPath();
    for (let k = 0; k < 10; k++) { const r = (k % 2 ? 9 : 24) * S, a = -Math.PI / 2 + k * Math.PI / 5; ctx.lineTo(Math.cos(a) * r, Math.sin(a) * r); }
    ctx.closePath(); ctx.fill(); ctx.restore();

    // fireplace
    ctx.drawImage(fire.canvas, fire.x, fire.y);
    const b = fire.box;
    ctx.save(); ctx.beginPath(); ctx.rect(fire.x + b.x, fire.y + b.y, b.w, b.h); ctx.clip();
    glow(ctx, fx, fyy, b.w * 0.75, [255, 110, 36], 0.42 * flick);
    ctx.globalCompositeOperation = "lighter";
    const n = 11, fw = fire.fire.w;
    for (let i = 0; i < n; i++) {
      const k = i / (n - 1) - 0.5;
      flame(ctx, fx + k * fw, fyy, fw * 0.22, fire.fire.h * (0.95 - Math.abs(k) * 0.9), t, i);
    }
    for (let i = 0; i < 5; i++) flame(ctx, fx + (i / 4 - 0.5) * fw * 0.5, fyy + 2 * S, fw * 0.16, fire.fire.h * 0.42, t * 1.3, i + 20);
    for (let i = 0; i < 16; i++) { // rising embers
      const ph = (t * (0.35 + (i % 5) * 0.08) + i * 0.137) % 1;
      const ex = fx + Math.sin(i * 12.9) * fw * 0.4 + Math.sin(t * 2 + i) * 6 * S, ey = fyy - ph * b.h * 0.9;
      ctx.fillStyle = `rgba(255,${150 + (i % 4) * 20},60,${(1 - ph) * 0.9})`; ctx.beginPath(); ctx.arc(ex, ey, 1.6 * S, 0, TAU); ctx.fill();
    }
    ctx.restore();
    drawLights(ctx, fire.lights, fire.x, fire.y, S, t);
    // candle flames
    ctx.save(); ctx.globalCompositeOperation = "lighter";
    fire.candles.forEach((c, i) => {
      const x = fire.x + c.x, y = fire.y + c.y, f = 1 + 0.12 * Math.sin(t * 9 + i * 2);
      glow(ctx, x, y, 34 * S, [255, 190, 100], 0.45);
      const g = ctx.createRadialGradient(x, y + 2 * S, 0, x, y, 10 * S * f);
      g.addColorStop(0, "rgba(255,250,230,1)"); g.addColorStop(0.5, "rgba(255,200,90,0.9)"); g.addColorStop(1, "rgba(255,120,30,0)");
      ctx.fillStyle = g; ctx.beginPath(); ctx.ellipse(x + Math.sin(t * 5 + i) * 0.8 * S, y - 3 * S, 4 * S, 10 * S * f, 0, 0, TAU); ctx.fill();
    });
    ctx.restore();
    // floor reflection of the fire
    ctx.save(); ctx.globalCompositeOperation = "lighter";
    glow(ctx, fx, fy + 10 * S, 260 * S, [255, 120, 40], 0.18 * flick);
    ctx.restore();

    // vignette for a cinematic, elegant frame
    const vg = ctx.createRadialGradient(W / 2, H * 0.45, Math.min(W, H) * 0.35, W / 2, H * 0.5, Math.max(W, H) * 0.75);
    vg.addColorStop(0, "rgba(0,0,0,0)"); vg.addColorStop(1, "rgba(0,0,0,0.55)");
    ctx.fillStyle = vg; ctx.fillRect(0, 0, W, H);
  };
})();
