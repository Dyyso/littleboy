// LittleBoy – arrière-plans animés (canvas). LBAnim.mount(canvas, theme, {animated, light, fps})
(function () {
  "use strict";
  const TAU = Math.PI * 2;
  // petit générateur pseudo-aléatoire reproductible (mêmes motifs à chaque ouverture)
  function rng(seed) { let s = seed >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }

  const D = {};

  // ---------- 1. Néon diagonal ----------
  D.diag = {
    init(w, h) { const r = rng(7); return { gems: Array.from({ length: 7 }, () => ({ x: r() * w, y: r() * h, s: 8 + r() * 14, v: 4 + r() * 8, p: r() * TAU })) }; },
    draw(c, w, h, t, st, C) {
      const sp = 38, off = (t * 18) % sp, k = Math.tan(Math.PI / 6);
      c.lineWidth = 1;
      for (let x = -h * k - sp + off; x < w + sp; x += sp) {
        c.strokeStyle = C(0.09); c.beginPath(); c.moveTo(x, h); c.lineTo(x + h * k, 0); c.stroke();
      }
      // traits lumineux qui glissent le long des diagonales
      for (let i = 0; i < 4; i++) {
        const base = ((i * 97 + Math.floor(t / 3 + i * 0.37) * 53) % 11) * sp - h * k + off;
        const u = ((t / 3 + i * 0.37) % 1);
        const x0 = base + u * h * k, y0 = h - u * h;
        const g = c.createLinearGradient(x0, y0, x0 + 40 * k, y0 - 40);
        g.addColorStop(0, C(0)); g.addColorStop(1, C(0.8));
        c.strokeStyle = g; c.lineWidth = 2; c.beginPath(); c.moveTo(x0, y0); c.lineTo(x0 + 40 * k, y0 - 40); c.stroke();
      }
      c.lineWidth = 1.2;
      for (const d of st.gems) {
        const y = ((d.y - t * d.v) % (h + 40) + h + 40) % (h + 40) - 20;
        c.strokeStyle = C(0.25 + 0.25 * Math.sin(t * 1.5 + d.p));
        c.save(); c.translate(d.x, y); c.rotate(Math.PI / 4 + Math.sin(t * 0.3 + d.p) * 0.2); c.strokeRect(-d.s / 2, -d.s / 2, d.s, d.s); c.restore();
      }
    },
  };

  // ---------- 2. Pluie de code ----------
  const GLYPHS = "0123456789,.+-1N2X".split("");
  D.rain = {
    init(w, h) {
      const r = rng(3), cw = 14;
      return { r, cw, cols: Array.from({ length: Math.ceil(w / cw) }, () => ({ y: r() * h, v: 30 + r() * 60, len: 6 + Math.floor(r() * 10), ch: Array.from({ length: 30 }, () => GLYPHS[Math.floor(r() * GLYPHS.length)]) })) };
    },
    draw(c, w, h, t, st, C, dt) {
      c.font = "12px ui-monospace,Menlo,Consolas,monospace"; c.textAlign = "center";
      st.cols.forEach((col, i) => {
        col.y += col.v * dt;
        if (col.y - col.len * 14 > h) { col.y = -st.r() * 60; col.v = 30 + st.r() * 60; }
        if (st.r() < 0.04) col.ch[Math.floor(st.r() * col.ch.length)] = GLYPHS[Math.floor(st.r() * GLYPHS.length)];
        for (let j = 0; j < col.len; j++) {
          const y = col.y - j * 14;
          if (y < -14 || y > h + 14) continue;
          c.fillStyle = j === 0 ? C(0.9) : C(0.45 * (1 - j / col.len));
          c.fillText(col.ch[(Math.floor(col.y / 14) + j) % col.ch.length], i * st.cw + 7, y);
        }
      });
    },
  };

  // ---------- 3. Circuit ----------
  D.circuit = {
    init(w, h) {
      const r = rng(11), paths = [];
      for (let i = 0; i < 9; i++) {
        let x = Math.round(r() * w / 20) * 20, y = Math.round(r() * h / 20) * 20;
        const pts = [[x, y]];
        for (let k = 0; k < 4; k++) {
          if (k % 2 === 0) x += (r() < 0.5 ? -1 : 1) * (40 + Math.round(r() * 6) * 20); else y += (r() < 0.5 ? -1 : 1) * (20 + Math.round(r() * 4) * 20);
          pts.push([x, y]);
        }
        let len = 0; const seg = [];
        for (let k = 1; k < pts.length; k++) { const l = Math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]); seg.push(l); len += l; }
        paths.push({ pts, seg, len, sp: 50 + r() * 50, ph: r() });
      }
      return { paths };
    },
    draw(c, w, h, t, st, C) {
      c.lineWidth = 1.2;
      for (const p of st.paths) {
        c.strokeStyle = C(0.16); c.beginPath(); p.pts.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y))); c.stroke();
        for (const q of [p.pts[0], p.pts[p.pts.length - 1]]) { c.fillStyle = C(0.3); c.beginPath(); c.arc(q[0], q[1], 2.6, 0, TAU); c.fill(); }
        // impulsion qui parcourt la piste
        const d = ((t * p.sp) / p.len + p.ph) % 1 * p.len;
        for (let tail = 0; tail < 6; tail++) {
          let dd = d - tail * 4; if (dd < 0) continue;
          let k = 0; while (k < p.seg.length - 1 && dd > p.seg[k]) { dd -= p.seg[k]; k++; }
          const a = p.pts[k], b = p.pts[k + 1], u = Math.min(1, dd / p.seg[k]);
          c.fillStyle = C(0.9 - tail * 0.14); c.beginPath(); c.arc(a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, tail ? 1.6 : 2.6, 0, TAU); c.fill();
        }
      }
    },
  };

  // ---------- 4. Terrain ----------
  D.pitch = {
    init(w, h) {
      const r = rng(5), pl = Array.from({ length: 8 }, () => [w * (0.08 + r() * 0.84), h * (0.12 + r() * 0.7)]);
      return { r, pl, a: 0, b: 1, u: 0 };
    },
    draw(c, w, h, t, st, C, dt) {
      c.strokeStyle = C(0.16); c.lineWidth = 1.2;
      c.strokeRect(6, 6, w - 12, h - 12);
      c.beginPath(); c.moveTo(w / 2, 6); c.lineTo(w / 2, h - 6); c.stroke();
      c.beginPath(); c.arc(w / 2, h / 2, Math.min(42, h / 4), 0, TAU); c.stroke();
      c.strokeRect(6, h / 2 - h * 0.28, w * 0.13, h * 0.56); c.strokeRect(w - 6 - w * 0.13, h / 2 - h * 0.28, w * 0.13, h * 0.56);
      st.u += dt / 1.3;
      if (st.u >= 1) { st.u = 0; st.a = st.b; do { st.b = Math.floor(st.r() * st.pl.length); } while (st.b === st.a); }
      const A = st.pl[st.a], B = st.pl[st.b], e = st.u < 0.5 ? 2 * st.u * st.u : 1 - Math.pow(-2 * st.u + 2, 2) / 2;
      st.pl.forEach(([x, y], i) => { c.fillStyle = C(i === st.b ? 0.55 : 0.25); c.beginPath(); c.arc(x, y, 3.2, 0, TAU); c.fill(); });
      c.setLineDash([4, 5]); c.strokeStyle = C(0.35); c.beginPath(); c.moveTo(A[0], A[1]); c.lineTo(A[0] + (B[0] - A[0]) * e, A[1] + (B[1] - A[1]) * e); c.stroke(); c.setLineDash([]);
      const bx = A[0] + (B[0] - A[0]) * e, by = A[1] + (B[1] - A[1]) * e - Math.sin(st.u * Math.PI) * 14;
      c.fillStyle = C(0.95); c.beginPath(); c.arc(bx, by, 3.4, 0, TAU); c.fill();
      c.fillStyle = C(0.15); c.beginPath(); c.arc(bx, by, 8, 0, TAU); c.fill();
    },
  };

  // ---------- 5. Hexagones ----------
  D.hex = {
    init(w, h) { return { r: rng(9), sp: [] }; },
    draw(c, w, h, t, st, C, dt) {
      const R = 16, hw = Math.sqrt(3) * R, cx = w * (0.5 + 0.4 * Math.sin(t * 0.25)), cy = h * 0.5;
      if (st.r() < dt * 3) st.sp.push({ i: Math.floor(st.r() * 40), j: Math.floor(st.r() * 12), a: 1 });
      c.lineWidth = 1;
      for (let j = -1; j * R * 1.5 < h + R; j++) for (let i = -1; i * hw < w + hw; i++) {
        const x = i * hw + (j & 1 ? hw / 2 : 0), y = j * R * 1.5;
        const d = Math.hypot(x - cx, y - cy), wave = Math.max(0, Math.sin(d / 28 - t * 2.2)) * Math.max(0, 1 - d / (w * 0.7));
        const s = st.sp.find((q) => q.i === i && q.j === j);
        c.beginPath();
        for (let k = 0; k < 6; k++) { const an = Math.PI / 6 + k * Math.PI / 3; c.lineTo(x + R * 0.92 * Math.cos(an), y + R * 0.92 * Math.sin(an)); }
        c.closePath();
        c.strokeStyle = C(0.12 + 0.25 * wave); c.stroke();
        if (s) { c.fillStyle = C(0.3 * s.a); c.fill(); }
      }
      st.sp.forEach((q) => (q.a -= dt * 0.8)); st.sp = st.sp.filter((q) => q.a > 0);
    },
  };

  // ---------- 6. Courbe des cotes ----------
  D.chart = {
    init(w, h) { const r = rng(21), pts = []; let y = h * 0.6; for (let x = 0; x <= w + 60; x += 30) { y = Math.max(h * 0.2, Math.min(h * 0.85, y + (r() - 0.55) * 40)); pts.push(y); } return { r, pts, off: 0 }; },
    draw(c, w, h, t, st, C, dt) {
      st.off += dt * 22;
      while (st.off >= 30) { st.off -= 30; st.pts.shift(); const l = st.pts[st.pts.length - 1]; st.pts.push(Math.max(h * 0.2, Math.min(h * 0.85, l + (st.r() - 0.55) * 40))); }
      c.strokeStyle = C(0.07); c.lineWidth = 1;
      for (let y = 20; y < h; y += 30) { c.beginPath(); c.moveTo(0, y); c.lineTo(w, y); c.stroke(); }
      for (let x = -st.off; x < w; x += 30) { c.beginPath(); c.moveTo(x, 0); c.lineTo(x, h); c.stroke(); }
      const X = (i) => i * 30 - st.off, n = Math.min(st.pts.length, Math.ceil((w * 0.82 + st.off) / 30) + 1);
      c.beginPath(); for (let i = 0; i < n; i++) i ? c.lineTo(X(i), st.pts[i]) : c.moveTo(X(i), st.pts[i]);
      const hx = X(n - 1), hy = st.pts[n - 1];
      c.strokeStyle = C(0.75); c.lineWidth = 2; c.stroke();
      c.lineTo(hx, h); c.lineTo(X(0), h); c.closePath();
      const g = c.createLinearGradient(0, 0, 0, h); g.addColorStop(0, C(0.16)); g.addColorStop(1, C(0)); c.fillStyle = g; c.fill();
      for (let i = 0; i < n; i++) { c.fillStyle = C(0.55); c.beginPath(); c.arc(X(i), st.pts[i], 2.2, 0, TAU); c.fill(); }
      const pu = (t % 1.6) / 1.6;
      c.strokeStyle = C(0.6 * (1 - pu)); c.beginPath(); c.arc(hx, hy, 4 + pu * 14, 0, TAU); c.stroke();
      c.fillStyle = C(1); c.beginPath(); c.arc(hx, hy, 3.6, 0, TAU); c.fill();
      c.font = "600 11px ui-monospace,Menlo,monospace"; c.fillStyle = C(0.7);
      c.fillText((1 + (h - hy) / h * 2.2).toFixed(2).replace(".", ","), hx + 8, hy - 8);
    },
  };

  // ---------- 7. Radar (nouveau) ----------
  D.radar = {
    init(w, h) { const r = rng(13); return { blips: Array.from({ length: 9 }, () => ({ a: r() * TAU, d: 0.25 + r() * 0.7, l: 0 })) }; },
    draw(c, w, h, t, st, C, dt) {
      const cx = w * 0.78, cy = h * 0.42, R = h * 0.9, sw = (t * 1.1) % TAU;
      c.strokeStyle = C(0.13); c.lineWidth = 1;
      for (let k = 1; k <= 4; k++) { c.beginPath(); c.arc(cx, cy, R * k / 4, 0, TAU); c.stroke(); }
      for (let k = 0; k < 8; k++) { const a = k * TAU / 8; c.beginPath(); c.moveTo(cx, cy); c.lineTo(cx + Math.cos(a) * R, cy + Math.sin(a) * R); c.stroke(); }
      for (let k = 0; k < 30; k++) {
        c.fillStyle = C(0.22 * (1 - k / 30)); c.beginPath(); c.moveTo(cx, cy); c.arc(cx, cy, R, sw - (k + 1) * 0.03, sw - k * 0.03); c.closePath(); c.fill();
      }
      c.strokeStyle = C(0.7); c.lineWidth = 1.5; c.beginPath(); c.moveTo(cx, cy); c.lineTo(cx + Math.cos(sw) * R, cy + Math.sin(sw) * R); c.stroke();
      for (const b of st.blips) {
        const diff = ((sw - b.a) % TAU + TAU) % TAU;
        if (diff < 0.08) b.l = 1;
        b.l = Math.max(0, b.l - dt * 0.45);
        if (b.l > 0) { const x = cx + Math.cos(b.a) * R * b.d, y = cy + Math.sin(b.a) * R * b.d; c.fillStyle = C(b.l); c.beginPath(); c.arc(x, y, 3, 0, TAU); c.fill(); c.fillStyle = C(b.l * 0.2); c.beginPath(); c.arc(x, y, 9, 0, TAU); c.fill(); }
      }
    },
  };

  // ---------- 8. Défilé de cotes (nouveau) ----------
  D.ticker = {
    init(w, h) {
      const r = rng(17), mk = ["1N2", "VN", "BTTS", "+2,5", "-3,5", "DC", "ÉCART", "SET", "BUTEUR", "1", "X", "2"];
      return { rows: Array.from({ length: 6 }, (_, i) => ({ v: (i % 2 ? -1 : 1) * (14 + r() * 22), txt: Array.from({ length: 10 }, () => `${mk[Math.floor(r() * mk.length)]} ${(1.02 + r() * 4).toFixed(2).replace(".", ",")} ${r() < 0.5 ? "▲" : "▼"}`).join("   ·   ") })) };
    },
    draw(c, w, h, t, st, C) {
      c.font = "600 12px ui-monospace,Menlo,Consolas,monospace";
      st.rows.forEach((row, i) => {
        const y = 22 + i * (h - 20) / st.rows.length, tw = c.measureText(row.txt + "   ·   ").width;
        let x = ((t * row.v) % tw + tw) % tw - tw;
        c.fillStyle = C(i % 2 ? 0.16 : 0.26);
        for (; x < w; x += tw) c.fillText(row.txt + "   ·   ", x, y);
      });
    },
  };

  // ---------- 9. Constellation (nouveau) ----------
  D.stars = {
    init(w, h) { const r = rng(23); return { p: Array.from({ length: Math.round(w * h / 2600) }, () => ({ x: r() * w, y: r() * h, vx: (r() - 0.5) * 14, vy: (r() - 0.5) * 10 })) }; },
    draw(c, w, h, t, st, C, dt) {
      const L = 70;
      for (const p of st.p) { p.x += p.vx * dt; p.y += p.vy * dt; if (p.x < 0 || p.x > w) p.vx *= -1; if (p.y < 0 || p.y > h) p.vy *= -1; }
      c.lineWidth = 1;
      for (let i = 0; i < st.p.length; i++) for (let j = i + 1; j < st.p.length; j++) {
        const a = st.p[i], b = st.p[j], d = Math.hypot(a.x - b.x, a.y - b.y);
        if (d < L) { c.strokeStyle = C(0.3 * (1 - d / L)); c.beginPath(); c.moveTo(a.x, a.y); c.lineTo(b.x, b.y); c.stroke(); }
      }
      st.p.forEach((p, i) => { c.fillStyle = C(0.45 + 0.3 * Math.sin(t * 2 + i)); c.beginPath(); c.arc(p.x, p.y, 1.8, 0, TAU); c.fill(); });
    },
  };

  // ---------- 10. Ondes (nouveau) ----------
  D.waves = {
    init() { return {}; },
    draw(c, w, h, t, st, C) {
      for (let k = 0; k < 5; k++) {
        c.strokeStyle = C(0.12 + k * 0.08); c.lineWidth = k === 4 ? 2 : 1.2; c.beginPath();
        for (let x = 0; x <= w; x += 4) {
          const y = h * (0.3 + k * 0.1) + Math.sin(x / (60 + k * 14) + t * (0.8 + k * 0.25)) * (10 + k * 4) + Math.sin(x / 23 - t * 1.7) * 3;
          x ? c.lineTo(x, y) : c.moveTo(x, y);
        }
        c.stroke();
      }
    },
  };

  // ---------- 11. Pulsation (nouveau) ----------
  D.pulse = {
    init() { return {}; },
    draw(c, w, h, t, st, C) {
      const base = h * 0.5, sp = 90, head = (t * sp) % (w + 60);
      const ecg = (x) => { const u = ((x / 150) % 1 + 1) % 1; if (u < 0.40) return 0; if (u < 0.44) return -6; if (u < 0.47) return 10; if (u < 0.51) return -48; if (u < 0.55) return 22; if (u < 0.6) return 0; if (u < 0.7) return -8 * Math.sin((u - 0.6) / 0.1 * Math.PI); return 0; };
      c.strokeStyle = C(0.06); c.lineWidth = 1;
      for (let y = 10; y < h; y += 20) { c.beginPath(); c.moveTo(0, y); c.lineTo(w, y); c.stroke(); }
      for (let x = 0; x < w; x += 20) { c.beginPath(); c.moveTo(x, 0); c.lineTo(x, h); c.stroke(); }
      c.lineWidth = 2;
      for (let x = Math.max(0, head - 260); x < Math.min(w, head); x += 3) {
        c.strokeStyle = C(0.85 * (1 - (head - x) / 260)); c.beginPath(); c.moveTo(x, base + ecg(x)); c.lineTo(x + 3, base + ecg(x + 3)); c.stroke();
      }
      if (head < w) { c.fillStyle = C(1); c.beginPath(); c.arc(head, base + ecg(head), 3.2, 0, TAU); c.fill(); }
    },
  };

  // ---------- 12. Projecteurs (nouveau) ----------
  D.lights = {
    init(w, h) { const r = rng(29); return { dust: Array.from({ length: 40 }, () => ({ x: r() * w, y: r() * h, v: 3 + r() * 8, s: 0.6 + r() * 1.4 })) }; },
    draw(c, w, h, t, st, C, dt) {
      const src = [[-10, -10, 0.55, 0], [w + 10, -10, 2.6, 1.7], [w * 0.35, -20, 1.3, 3.1]];
      for (const [x, y, a0, ph] of src) {
        const a = a0 + Math.sin(t * 0.5 + ph) * 0.35, L = h * 1.6, sp = 0.17;
        const g = c.createRadialGradient(x, y, 0, x, y, L); g.addColorStop(0, C(0.28)); g.addColorStop(1, C(0));
        c.fillStyle = g; c.beginPath(); c.moveTo(x, y); c.lineTo(x + Math.cos(a - sp) * L, y + Math.sin(a - sp) * L); c.lineTo(x + Math.cos(a + sp) * L, y + Math.sin(a + sp) * L); c.closePath(); c.fill();
      }
      for (const d of st.dust) { d.y -= d.v * dt; if (d.y < 0) d.y = h; c.fillStyle = C(0.35); c.beginPath(); c.arc(d.x + Math.sin(t + d.y / 20) * 3, d.y, d.s, 0, TAU); c.fill(); }
    },
  };

  // ---------- moteur ----------
  const RUN = new Set();
  let last = 0;
  function loop(now) {
    requestAnimationFrame(loop);
    if (document.hidden) { last = now; return; }
    for (const m of RUN) {
      if (now - m.prev < 1000 / m.fps) continue;
      const dt = Math.min(0.1, (now - m.prev) / 1000); m.prev = now; m.t += dt;
      m.frame(dt);
    }
    last = now;
  }
  requestAnimationFrame(loop);

  function mount(cv, theme, opt = {}) {
    unmount(cv);
    const d = D[theme]; if (!d) { const c0 = cv.getContext("2d"); c0.clearRect(0, 0, cv.width, cv.height); return; }
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = cv.clientWidth || 300, h = cv.clientHeight || 150;
    cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
    const c = cv.getContext("2d"); c.setTransform(dpr, 0, 0, dpr, 0, 0);
    const rgb = opt.light ? "10,143,42" : "57,255,20";
    const C = (a) => `rgba(${rgb},${Math.max(0, Math.min(1, a)).toFixed(3)})`;
    const st = d.init(w, h);
    const m = { t: opt.t0 || 0, prev: performance.now(), fps: opt.fps || 30, frame(dt) { c.clearRect(0, 0, w, h); d.draw(c, w, h, m.t, st, C, dt); } };
    if (opt.animated === false) {             // version statique : une image figée
      for (let i = 0; i < 60; i++) { m.t += 1 / 15; c.clearRect(0, 0, w, h); d.draw(c, w, h, m.t, st, C, 1 / 15); }
    } else { m.frame(0); RUN.add(m); }
    cv.__lb = m;
  }
  function unmount(cv) { if (cv.__lb) { RUN.delete(cv.__lb); cv.__lb = null; } }

  window.LBAnim = {
    mount, unmount, has: (k) => !!D[k],
    LIST: [["diag", "Néon diagonal"], ["rain", "Pluie de code"], ["circuit", "Circuit"], ["pitch", "Terrain"], ["hex", "Hexagones"], ["chart", "Courbe"],
           ["radar", "Radar", 1], ["ticker", "Défilé de cotes", 1], ["stars", "Constellation", 1], ["waves", "Ondes", 1], ["pulse", "Pulsation", 1], ["lights", "Projecteurs", 1]],
  };
})();
