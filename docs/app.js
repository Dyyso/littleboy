// LittleBoy – appli mobile (lit data.json produit chaque jour par le moteur)
const $ = (s) => document.querySelector(s);
const view = $("#view");
let DATA = null, VIEW = "today", DAY = null, FILTER = "all";

const CAT = { safe: "Safe", semi: "Semi-safe", hard: "Hard", long: "Long safe", shot: "Gros coups" };
const COL = { safe: "var(--safe)", semi: "var(--semi)", hard: "var(--hard)", long: "var(--long)", shot: "var(--shot)" };
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fmt = (n, d = 2) => (n == null ? "–" : Number(n).toFixed(d).replace(".", ","));
const dayLabel = (iso) => {
  const t = DATA.today, d = new Date(iso + "T12:00:00Z");
  const diff = Math.round((d - new Date(t + "T12:00:00Z")) / 864e5);
  if (diff === 0) return "Aujourd'hui";
  if (diff === 1) return "Demain";
  if (diff === -1) return "Hier";
  return d.toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short" });
};
const time = (iso) => new Date(iso).toLocaleString("fr-FR", { weekday: "short", hour: "2-digit", minute: "2-digit" });

function status(c) {
  if (c.single) return "";
  const m = { won: ["won", "Gagné ✓"], lost: ["lost", "Perdu ✗"], pending: ["pending", "En cours"], void: ["pending", "Annulé"] }[c.status] || ["pending", c.status];
  return `<span class="st ${m[0]}">${m[1]}</span>`;
}
// Sélection personnelle : on peut décocher des matchs d'un coupon (cote et proba recalculées)
const OFF = (() => { try { return JSON.parse(localStorage.getItem("lb-off") || "{}"); } catch (e) { return {}; } })();
const saveOff = () => { try { localStorage.setItem("lb-off", JSON.stringify(OFF)); } catch (e) {} };
const legKey = (c, l) => c.id + "|" + l.event_id;
function toggleLeg(ev, cid, eid) {
  ev.stopPropagation();
  const k = cid + "|" + eid;
  if (OFF[k]) delete OFF[k]; else OFF[k] = 1;
  saveOff(); render();
}
function legHTML(l, c) {
  const r = l.result === true ? `<span class="r ok">✓ ${esc(l.score)}</span>` : l.result === false ? `<span class="r ko">✗ ${esc(l.score)}</span>`
    : l.result === "void" ? `<span class="r v">– ${esc(l.score)}</span>`
    : l.live ? `<span class="r live">● ${esc(l.live)}</span>` : "";
  const sp = l.sport === "tennis" ? "🎾" : "⚽";
  const off = !c.single && OFF[legKey(c, l)];
  const chk = c.single ? "" : `<button class="chk ${off ? "" : "on"}" aria-label="Inclure ce match" onclick="toggleLeg(event,'${c.id}','${l.event_id}')">${off ? "" : "✓"}</button>`;
  return `<div class="leg ${off ? "off" : ""}" onclick="this.classList.toggle('open')">
    <div class="m">${chk}<span class="sport">${sp}</span>${esc(l.competition)} · ${time(l.start)}</div>
    <div class="teams">${esc(l.home)} – ${esc(l.away)}</div>
    <div class="bet">${l.evo === "ajouté" ? '<span class="evo add">+ ajouté</span>' : l.evo === "modifié" ? '<span class="evo mod">↑ modifié</span>' : ""}${esc(l.label)} ${r}</div>
    ${l.prev ? `<div class="m">au lieu de : ${esc(l.prev)}</div>` : ""}
    <div class="odd" style="grid-row:1/${l.prev ? 5 : 4}">${fmt(l.odds)}<small>${Math.round(l.p * 100)} %</small></div>
    <div class="why">${esc(l.why)}</div></div>`;
}
function couponHTML(c) {
  const kept = c.single ? c.legs : c.legs.filter((l) => !OFF[legKey(c, l)]);
  const o = kept.reduce((a, l) => a * l.odds, 1), p = kept.reduce((a, l) => a * l.p, 1);
  const partial = kept.length !== c.legs.length;
  const tot = c.single ? `<div class="tot"><small>${c.legs.length} pari(s) simple(s)</small></div>`
    : `<div class="tot"><b>${fmt(o)}</b><small>proba ${Math.round(p * 100)} % · ${kept.length}${partial ? "/" + c.legs.length : ""} matchs</small></div>`;
  const nOk = kept.filter((l) => l.result === true).length, nKo = kept.filter((l) => l.result === false).length;
  const nLive = kept.filter((l) => l.result == null && l.live).length, nWait = kept.filter((l) => l.result == null && !l.live).length;
  const prog = (nOk || nKo || nLive) ? `<div class="prog"><span class="ok">✓ ${nOk}</span><span class="ko">✗ ${nKo}</span>${nLive ? `<span class="lv">● ${nLive} en direct</span>` : ""}<span>${nWait} à venir</span></div>` : "";
  const evo = c.based_on ? `<div class="m" style="padding:8px 14px 0;color:var(--mut);font-size:12px">Évolution du coupon ${c.cat === "semi" ? "Safe" : "Semi-safe"} : matchs repris, paris modifiés (↑) et ajouts (+)</div>` : "";
  const win = c.window ? `<div class="m" style="padding:8px 14px 0;color:var(--mut);font-size:12px">Du ${dayLabel(c.window[0])} au ${dayLabel(c.window[1])}</div>` : "";
  const hint = !c.single && c.legs.length > 6 ? `<div class="m" style="padding:6px 14px 0;color:var(--mut);font-size:12px">Décoche des matchs (✓) pour composer ton coupon : cote et proba se recalculent.</div>` : "";
  return `<div class="coupon"><div class="ch"><span class="tag t-${c.cat}">${CAT[c.cat]}</span>${status(c)}${tot}</div>${prog}${evo}${win}${hint}
    ${c.legs.map((l) => legHTML(l, c)).join("")}</div>`;
}

function warnings() {
  const d = DATA.diag || {};
  let w = "";
  if (d.last_odds) {
    const h = (Date.now() - new Date(d.last_odds)) / 36e5;
    if (h > 20) w += `<div class="warn">Dernier envoi de cotes il y a ${Math.round(h)} h : ouvre Betclic dans Edge pour mettre à jour les coupons.</div>`;
  } else {
    w += `<div class="warn">Aucune cote reçue pour l'instant : ouvre Betclic dans Edge avec l'extension LittleBoy.</div>`;
  }
  return w;
}

function renderToday() {
  const byDay = {};
  for (const c of DATA.coupons) if (["safe", "semi", "hard", "shot"].includes(c.cat)) (byDay[c.date] = byDay[c.date] || []).push(c);
  const all = Object.keys(byDay).sort();
  let days = all.filter((d) => d >= DATA.today);
  if (all.includes(DATA.today) || !days.length) days = [...new Set([...all.filter((d) => d < DATA.today).slice(-1), ...days])];
  days = days.slice(0, 4);
  if (!DAY || !byDay[DAY]) DAY = days.includes(DATA.today) ? DATA.today : days[0];
  let h = warnings();
  if (!days.length) return (view.innerHTML = h + `<div class="empty" style="margin-top:14px">Pas encore de coupon.<br>Ils apparaîtront après le premier envoi de cotes depuis Betclic.</div>`);
  h += `<div class="days">${days.map((d) => `<button class="${d === DAY ? "on" : ""}" onclick="DAY='${d}';render()">${dayLabel(d)}</button>`).join("")}</div>`;
  const list = byDay[DAY] || [];
  for (const cat of ["safe", "semi", "hard"]) {
    const c = list.find((x) => x.cat === cat);
    h += `<h2 style="color:${COL[cat]}">${CAT[cat]}</h2>` + (c ? couponHTML(c) : `<div class="empty">Pas de coupon ${CAT[cat]} : pas assez de matchs qui respectent les critères.</div>`);
  }
  const s = list.find((x) => x.cat === "shot");
  if (s) h += `<h2 style="color:${COL.shot}">🔥 Gros coups à tenter</h2>` + couponHTML(s);
  view.innerHTML = h;
}

function renderWeek() {
  const ws = DATA.coupons.filter((c) => c.cat === "long");
  view.innerHTML = `<h2 style="color:${COL.long}">Long safe de la semaine</h2>` +
    (ws.length ? ws.slice(0, 6).map(couponHTML).join("") : `<div class="empty">Le long safe se construit dès que les cotes du week-end sont disponibles.</div>`);
}

function renderHist() {
  const cats = ["all", "safe", "semi", "hard", "long", "shot"];
  const past = DATA.coupons.filter((c) => (c.status !== "pending" || c.single) && (FILTER === "all" || c.cat === FILTER) && (c.date < DATA.today || c.status !== "pending"));
  let h = `<div class="filters">${cats.map((c) => `<button class="${c === FILTER ? "on" : ""}" onclick="FILTER='${c}';render()">${c === "all" ? "Tous" : CAT[c]}</button>`).join("")}</div>`;
  if (!past.length) h += `<div class="empty">Aucun coupon terminé pour l'instant.</div>`;
  let last = "";
  for (const c of past.slice(0, 80)) {
    if (c.date !== last) { h += `<h2>${dayLabel(c.date)}</h2>`; last = c.date; }
    h += couponHTML(c);
  }
  view.innerHTML = h;
}

function renderStats() {
  const S = DATA.stats || {};
  let h = `<h2>Taux de réussite depuis le début</h2><div class="grid">`;
  for (const cat of ["safe", "semi", "hard", "long"]) {
    const s = S[cat] || {};
    h += `<div class="stat"><div class="lab" style="color:${COL[cat]};font-weight:700">${CAT[cat]}</div>
      <div class="big">${s.rate == null ? "–" : s.rate + " %"}</div>
      <div class="bar"><i style="width:${s.rate || 0}%;background:${COL[cat]}"></i></div>
      <div class="lab">${s.won || 0} gagnés / ${s.played || 0} coupons</div>
      <div class="lab">Matchs : ${s.legs_rate == null ? "–" : s.legs_rate + " %"} (${s.legs_won || 0}/${s.legs || 0})</div>
      <div class="lab">Rentabilité : ${s.roi == null ? "–" : (s.roi > 0 ? "+" : "") + s.roi + " %"}</div></div>`;
  }
  const g = S.shot || {};
  h += `<div class="stat" style="grid-column:1/3"><div class="lab" style="color:${COL.shot};font-weight:700">Gros coups</div>
    <div class="big">${g.rate == null ? "–" : g.rate + " %"}</div><div class="bar"><i style="width:${g.rate || 0}%;background:${COL.shot}"></i></div>
    <div class="lab">${g.won || 0} réussis / ${g.played || 0} tentés</div></div></div>`;
  const d = DATA.diag || {};
  h += `<h2>État du moteur</h2><div class="diag">Mise à jour : ${new Date(DATA.generated).toLocaleString("fr-FR")}<br>
    Dernières cotes Betclic : ${d.last_odds ? new Date(d.last_odds).toLocaleString("fr-FR") : "aucune"}<br>
    Matchs reçus : ${d.events_received ?? 0} · à venir suivis : ${d.events_upcoming ?? 0} · analysés : ${d.analysed ?? 0} (avec stats : ${d.with_stats ?? 0})<br>
    Paris réglés lors de la dernière mise à jour : ${d.settled ?? 0}${d.stats_errors ? `<br>⚠ ${d.stats_errors} erreur(s) de la source de stats` : ""}
    ${(DATA.log || []).filter((x) => /introuvable/.test(x)).slice(0, 8).map((x) => `<br>⚠ ${esc(x)}`).join("")}</div>
    ${themePicker()}
    <div class="resp">La rentabilité est calculée pour une mise de 1 par coupon. Aucun pronostic n'est garanti : ne mise que ce que tu peux te permettre de perdre.</div>`;
  view.innerHTML = h;
}

const THEMES = [["diag", "Néon diagonal"], ["rain", "Pluie de code"], ["circuit", "Circuit"], ["pitch", "Terrain"], ["hex", "Hexagones"], ["chart", "Courbe"], ["none", "Sobre"]];
function setTheme(t) {
  document.body.className = "th-" + t;
  try { localStorage.setItem("lb-theme", t); } catch (e) {}
  if (VIEW === "stats") render();
}
try { const t = localStorage.getItem("lb-theme"); if (t) document.body.className = "th-" + t; } catch (e) {}
function themePicker() {
  const cur = document.body.className.replace("th-", "");
  return `<h2>Arrière-plan</h2><div class="themes">${THEMES.map(([k, n]) =>
    `<button class="${k === cur ? "on" : ""} th-prev-${k}" onclick="setTheme('${k}')">${n}</button>`).join("")}</div>`;
}

function render() {
  document.querySelectorAll("nav button").forEach((b) => b.classList.toggle("on", b.dataset.v === VIEW));
  ({ today: renderToday, week: renderWeek, hist: renderHist, stats: renderStats })[VIEW]();
}
document.querySelectorAll("nav button").forEach((b) => b.onclick = () => { VIEW = b.dataset.v; render(); scrollTo(0, 0); });

// ---- scores en direct lus directement chez ESPN (plus rapide que le moteur) ----
function evalCond(c, h, a) {
  if (!c) return null;
  if (c.k === "diff") {
    const d = c.side === "home" ? h - a : a - h;
    return (c.min == null || d >= c.min) && (c.max == null || d <= c.max);
  }
  if (c.k === "total") return c.over != null ? h + a > c.over : h + a < c.under;
  if (c.k === "btts") return (h > 0 && a > 0) === c.yes;
  return null;                                  // paris joueurs : réglés par le moteur
}
const STOP = new Set(["fc", "sk", "fk", "bb", "cf", "sc", "ac", "as", "afc", "club", "de", "the", "sv", "ss", "us", "cd", "ca", "real", "1."]);
const tkey = (n) => (n || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9 ]/g, " ")
  .split(/\s+/).filter((w) => w && !STOP.has(w)).join(" ");
function sameTeam(a, b) {
  const x = tkey(a), y = tkey(b);
  if (!x || !y) return false;
  if (x === y || (x.length >= 4 && y.includes(x)) || (y.length >= 4 && x.includes(y))) return true;
  const lx = x.split(" ").pop(), ly = y.split(" ").pop();
  return lx.length > 3 && lx === ly;
}
function findEvent(l, events) {
  for (const ev of Object.values(events)) {
    const cs = ((ev.competitions || [{}])[0].competitors) || [];
    if (cs.length !== 2) continue;
    const names = (c) => { const t = c.team || {}; return [t.displayName, t.shortDisplayName, t.name, t.location].filter(Boolean); };
    const i = cs.findIndex((c) => names(c).some((n) => sameTeam(l.home, n)));
    const j = cs.findIndex((c) => names(c).some((n) => sameTeam(l.away, n)));
    const h = i >= 0 ? cs[i] : j >= 0 ? cs[1 - j] : null;
    if (h) return { id: String(ev.id), swap: h.homeAway === "away" };
  }
  return null;
}
async function liveScores() {
  if (!DATA) return;
  const now = Date.now(), legs = [];
  for (const c of DATA.coupons) for (const l of c.legs)
    if ((l.espn || l.lg) && l.result == null && Date.parse(l.start) <= now + 5 * 60e3 && Date.parse(l.start) > now - 12 * 3600e3) legs.push([c, l]);
  if (!legs.length) return;
  const boards = {};
  const ymd = (t) => new Date(t).toISOString().slice(0, 10).replace(/-/g, "");
  for (const [, l] of legs) {
    if (l.espn) boards[l.espn.lg + "|" + l.espn.day] = 1;
    else { boards[l.lg + "|" + ymd(l.start)] = 1; boards[l.lg + "|" + ymd(Date.parse(l.start) - 864e5)] = 1; }
  }
  const events = {};
  await Promise.all(Object.keys(boards).map(async (k) => {
    const [lg, day] = k.split("|");
    try {
      const r = await fetch(`https://site.api.espn.com/apis/site/v2/sports/soccer/${lg}/scoreboard?dates=${day}`, { cache: "no-store" });
      for (const ev of (await r.json()).events || []) { ev._lg = lg; events[String(ev.id)] = ev; }
    } catch (e) {}
  }));
  let changed = false;
  for (const [c, l] of legs) {
    if (!l.espn) {
      const sub = Object.fromEntries(Object.entries(events).filter(([, e]) => e._lg === l.lg));
      const f = findEvent(l, sub);
      if (!f) continue;
      l.espn = { lg: l.lg, id: f.id, swap: f.swap, day: ymd(l.start) };
    }
    const ev = events[l.espn.id];
    if (!ev) continue;
    const comp = (ev.competitions || [{}])[0], st = ((comp.status || ev.status || {}).type) || {};
    const cs = comp.competitors || [];
    const hc = cs.find((x) => x.homeAway === "home"), ac = cs.find((x) => x.homeAway === "away");
    if (!hc || !ac || st.state === "pre") continue;
    let h = +hc.score || 0, a = +ac.score || 0;
    if (l.espn.swap) [h, a] = [a, h];
    if (st.completed) {
      const r = evalCond(l.cond, h, a);
      if (r === null) { l.live = `${h}-${a} · terminé`; }
      else { l.result = r; l.score = `${h}-${a}`; delete l.live; }
    } else {
      l.live = `${h}-${a} · ${st.shortDetail || st.detail || "en cours"}`;
    }
    changed = true;
  }
  if (!changed) return;
  for (const c of DATA.coupons) {
    if (c.single) continue;
    const rs = c.legs.map((l) => l.result);
    if (rs.includes(false)) c.status = "lost";
    else if (rs.every((r) => r != null)) c.status = rs.includes(true) ? "won" : "void";
  }
  $("#upd").innerHTML = "Mise à jour<br>" + new Date().toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  render();
}
setInterval(() => { if (!document.hidden) liveScores(); }, 60000);

async function load() {
  try {
    const r = await fetch("data.json?t=" + Date.now(), { cache: "no-store" });
    DATA = await r.json();
    $("#upd").innerHTML = "Mise à jour<br>" + new Date(DATA.generated).toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    render();
    liveScores();
  } catch (e) {
    view.innerHTML = `<div class="empty" style="margin-top:20px">Impossible de charger les coupons (connexion ?).</div>`;
  }
}
load();
document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
setInterval(() => { if (!document.hidden) load(); }, 120000);   // rafraîchit toutes les 2 min
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
