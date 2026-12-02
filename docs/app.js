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
// ---- paris ajoutés à la main depuis « Matchs analysés » (selon ta propre estimation) ----
const CUSTOM = (() => { try { return JSON.parse(localStorage.getItem("lb-custom") || "[]"); } catch (e) { return []; } })();
const saveCustom = () => { try { localStorage.setItem("lb-custom", JSON.stringify(CUSTOM)); } catch (e) {} };
function applyCustom() {
  if (!DATA) return;
  for (const x of CUSTOM) {
    const cid = `${x.date}-${x.cat}`;
    let c = DATA.coupons.find((k) => k.id === cid);
    if (!c) { c = { id: cid, cat: x.cat, date: x.date, legs: [], status: "pending", perso: true }; DATA.coupons.unshift(c); }
    const i = c.legs.findIndex((l) => l.event_id === x.leg.event_id);
    if (i >= 0 && c.legs[i].custom && c.legs[i].label === x.leg.label) continue;
    const leg = Object.assign({}, x.leg, { custom: true, result: null, score: "" });
    if (i >= 0) { leg.prev = c.legs[i].label; c.legs[i] = leg; } else c.legs.push(leg);   // un seul pari par match
  }
}
function addCustom(k, pi, cat) {
  const m = (DATA.matches || [])[k], s = m && m.picks[pi], mid = m && m.id;
  if (!s) return;
  const date = m.start.slice(0, 10);
  for (let i = CUSTOM.length - 1; i >= 0; i--) if (CUSTOM[i].cat === cat && CUSTOM[i].leg.event_id === mid) CUSTOM.splice(i, 1);
  CUSTOM.push({ cat, date, leg: { event_id: m.id, sport: m.sport, competition: m.competition, start: m.start, home: m.home, away: m.away,
    lg: m.lg, label: s.label, market: s.market, odds: s.odds, p: s.p, cond: s.cond, kind: s.kind,
    why: `${m.why} · proba ${Math.round(s.p * 100)} % · ajouté selon ton estimation` } });
  saveCustom(); PICK = null; load();
}
function delCustom(ev, cid, eid) {
  ev.stopPropagation();
  const [date, cat] = [cid.slice(0, 10), cid.slice(11)];
  for (let i = CUSTOM.length - 1; i >= 0; i--) if (CUSTOM[i].date === date && CUSTOM[i].cat === cat && CUSTOM[i].leg.event_id === eid) CUSTOM.splice(i, 1);
  saveCustom(); load();
}

// ---- réglage manuel : pour les championnats dont ESPN ne donne pas le score ----
const MANUAL = (() => { try { return JSON.parse(localStorage.getItem("lb-manual") || "{}"); } catch (e) { return {}; } })();
const saveManual = () => { try { localStorage.setItem("lb-manual", JSON.stringify(MANUAL)); } catch (e) {} };
const manKey = (l) => l.event_id + "|" + l.label;
let MANEDIT = null;
function manualHTML(l) {
  const k = manKey(l), started = Date.parse(l.start) < Date.now() - 100 * 60e3;   // match normalement terminé
  if (l.manual) return `<div class="man" onclick="event.stopPropagation()"><button onclick="manClear('${esc(k)}')">Effacer le score saisi</button></div>`;
  if (l.result != null || l.live || !started) return "";
  if (MANEDIT !== k) return `<div class="man" onclick="event.stopPropagation()"><button onclick="manEdit('${esc(k)}')">✎ Saisir le résultat</button></div>`;
  const kind = l.cond && ["diff", "total", "btts"].includes(l.cond.k);
  return `<div class="man open" onclick="event.stopPropagation()">${kind
    ? `<span>${esc(l.home)}</span><input id="mh" type="number" inputmode="numeric" min="0" max="20" value="0">
       <b>–</b><input id="ma" type="number" inputmode="numeric" min="0" max="20" value="0"><span>${esc(l.away)}</span>
       <button class="ok" onclick="manSave('${esc(k)}')">OK</button>`
    : `<span>Pari joueur :</span><button class="ok" onclick="manSave('${esc(k)}',true)">✓ Gagné</button><button class="ko" onclick="manSave('${esc(k)}',false)">✗ Perdu</button>`}
    <button onclick="manEdit(null)">Annuler</button></div>`;
}
function manEdit(k) { MANEDIT = k; render(); }
function manSave(k, r) {
  if (r === undefined) {
    const h = parseInt($("#mh").value, 10), a = parseInt($("#ma").value, 10);
    if (!(h >= 0 && a >= 0)) return;
    MANUAL[k] = { h, a };
  } else MANUAL[k] = { r };
  MANEDIT = null; saveManual(); applyManual(); render();
}
function manClear(k) {
  delete MANUAL[k]; saveManual();
  for (const c of DATA.coupons) for (const l of c.legs) if (manKey(l) === k && l.manual) { l.result = null; delete l.score; delete l.manual; }
  recomputeStatus(); render();
}
function applyManual() {
  if (!DATA) return;
  for (const c of DATA.coupons) for (const l of c.legs) {
    const m = MANUAL[manKey(l)];
    if (!m || (l.result != null && !l.manual)) continue;       // le moteur a déjà réglé : sa réponse prime
    const r = m.r !== undefined ? m.r : evalCond(l.cond, m.h, m.a);
    if (r == null) continue;
    l.result = r; l.score = m.r !== undefined ? "" : `${m.h}-${m.a}`; l.manual = 1; delete l.live;
  }
  recomputeStatus();
}
function recomputeStatus() {
  for (const c of DATA.coupons) {
    if (c.single) continue;
    const rs = c.legs.map((l) => l.result);
    if (rs.includes(false)) c.status = "lost";
    else if (rs.every((r) => r != null)) c.status = rs.includes(true) ? "won" : "void";
    else c.status = "pending";
  }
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
    <div class="bet">${l.custom ? `<span class="evo perso">★ perso</span><button class="xdel" onclick="delCustom(event,'${c.id}','${l.event_id}')">retirer</button>` : l.evo === "ajouté" ? '<span class="evo add">+ ajouté</span>' : l.evo === "modifié" ? '<span class="evo mod">↑ modifié</span>' : ""}${esc(l.label)} ${r}${l.manual ? '<span class="r v"> (saisi)</span>' : ""}</div>
    ${manualHTML(l)}
    ${l.prev ? `<div class="m">au lieu de : ${esc(l.prev)}</div>` : ""}
    <div class="odd" style="grid-row:1/${l.prev ? 5 : 4}">${fmt(l.odds)}<small>${Math.round(l.p * 100)} %</small></div>
    <div class="why">${esc(l.why)}</div></div>`;
}
const CLOSED = (() => { try { return JSON.parse(localStorage.getItem("lb-closed") || "{}"); } catch (e) { return {}; } })();
function toggleCoupon(id) {
  if (CLOSED[id]) delete CLOSED[id]; else CLOSED[id] = 1;
  try { localStorage.setItem("lb-closed", JSON.stringify(CLOSED)); } catch (e) {}
  render();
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
  const fold = ["safe", "semi", "hard", "long"].includes(c.cat);
  const closed = fold && CLOSED[c.id];
  return `<div class="coupon ${closed ? "closed" : ""}"><div class="ch ${fold ? "fold" : ""}" ${fold ? `onclick="toggleCoupon('${c.id}')"` : ""}><span class="tag t-${c.cat}">${CAT[c.cat]}</span>${status(c)}${tot}${fold ? '<span class="chev">▼</span>' : ""}</div>${prog}${closed ? "" : evo + win + hint}
    ${c.legs.map((l) => legHTML(l, c)).join("")}${fold ? betRowHTML(c, kept) : ""}</div>`;
}

// ---- lien Betclic : l'appli dépose une demande, l'extension sur le PC remplit le panier et renvoie le lien ----
const GH = (() => {
  let g = {}; try { g = JSON.parse(localStorage.getItem("lb-gh") || "{}"); } catch (e) {}
  const host = location.hostname.endsWith(".github.io") ? location.hostname.split(".")[0] : "";
  return { owner: g.owner || host, repo: g.repo || (location.pathname.split("/").filter(Boolean)[0] || "littleboy"), token: g.token || "" };
})();
const PEND = (() => { try { return JSON.parse(localStorage.getItem("lb-pend") || "{}"); } catch (e) { return {}; } })();
const savePend = () => { try { localStorage.setItem("lb-pend", JSON.stringify(PEND)); } catch (e) {} };
function betRowHTML(c, kept) {
  const now = Date.now();
  const legs = kept.filter((l) => l.result == null && !l.live && Date.parse(l.start) > now + 60e3);
  const link = NOTIFS.find((n) => n.kind === "link" && n.coupon === c.id);
  const pend = PEND[c.id];
  const done = pend && NOTIFS.find((n) => n.req === pend.req && (n.kind === "link" || n.kind === "error"));
  if (done || (pend && now - pend.at > 3 * 3600e3)) { delete PEND[c.id]; savePend(); }
  const p = PEND[c.id];
  const lk = link ? `<a class="bclink" href="${esc(link.url)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">Ouvrir dans Betclic</a>` : "";
  const err = !p && done && done.kind === "error" ? `<div class="bcinfo ko">${esc(done.text)}</div>` : "";
  if (!legs.length && !link) return "";
  return `<div class="bcrow" onclick="event.stopPropagation()">${lk}
    ${p ? `<div class="bcwait"><i></i>Préparation… (${p.n} paris)</div>`
        : legs.length ? `<button class="bcbtn" onclick="betLink('${c.id}')">🔗 ${link ? "Recréer le lien" : "Créer le lien Betclic"} · ${legs.length} paris</button>` : ""}${err}</div>`;
}
async function betLink(cid) {
  if (!GH.token || !GH.owner) return ghSheet(cid);
  const c = DATA.coupons.find((x) => x.id === cid); if (!c) return;
  const now = Date.now();
  const legs = c.legs.filter((l) => !OFF[legKey(c, l)] && l.result == null && !l.live && Date.parse(l.start) > now + 60e3)
    .map((l) => ({ event_id: l.event_id, home: l.home, away: l.away, competition: l.competition, start: l.start,
                   market: l.market, sel: l.sel || "", label: l.label, odds: l.odds }));
  if (!legs.length) return;
  const id = now.toString(36) + Math.random().toString(36).slice(2, 6);
  const body = { id, created: new Date().toISOString(), coupon: cid, cat: c.cat, name: `${CAT[c.cat]} du ${new Date(c.date + "T12:00:00Z").toLocaleDateString("fr-FR", { day: "numeric", month: "short" })}`, legs };
  const content = btoa(unescape(encodeURIComponent(JSON.stringify(body, null, 1))));
  try {
    const r = await fetch(`https://api.github.com/repos/${GH.owner}/${GH.repo}/contents/data/requests/${id}.json`, {
      method: "PUT", headers: { Authorization: "Bearer " + GH.token, Accept: "application/vnd.github+json" },
      body: JSON.stringify({ message: `Demande de lien Betclic (${CAT[c.cat]})`, content }) });
    if (r.status === 401 || r.status === 403 || r.status === 404) { alertBox("GitHub a refusé la demande : vérifie le jeton (accès au dépôt, Contents en lecture et écriture)."); return ghSheet(cid); }
    if (!r.ok) return alertBox("Envoi impossible (" + r.status + "). Réessaie dans un instant.");
  } catch (e) { return alertBox("Envoi impossible : pas de connexion ?"); }
  PEND[cid] = { req: id, at: now, n: legs.length }; savePend(); render();
}
function alertBox(t) { const d = document.createElement("div"); d.className = "toast"; d.textContent = t; document.body.appendChild(d); setTimeout(() => d.remove(), 5000); }
function ghSheet(cid) {
  let d = $("#ghs");
  if (!d) { d = document.createElement("div"); d.id = "ghs"; document.body.appendChild(d); d.onclick = (e) => { if (e.target === d) d.classList.remove("on"); }; }
  d.innerHTML = `<div class="nbox"><div class="nhead"><b>Lien Betclic</b><button onclick="$('#ghs').classList.remove('on')">✕</button></div>
    <label class="ghl">Compte GitHub<input id="gho" value="${esc(GH.owner)}" autocapitalize="off" autocorrect="off"></label>
    <label class="ghl">Dépôt<input id="ghr" value="${esc(GH.repo)}" autocapitalize="off" autocorrect="off"></label>
    <label class="ghl">Jeton<input id="ght" type="password" value="${esc(GH.token)}" placeholder="github_pat_…" autocapitalize="off" autocorrect="off"></label>
    <button class="bcbtn" style="width:100%;margin-top:12px" onclick="ghSave('${cid || ""}')">Enregistrer${cid ? " et créer le lien" : ""}</button>
    ${GH.token ? `<button class="ghdel" onclick="ghForget()">Effacer le jeton de ce téléphone</button>` : ""}</div>`;
  d.classList.add("on");
}
function ghSave(cid) {
  GH.owner = $("#gho").value.trim(); GH.repo = $("#ghr").value.trim() || "littleboy"; GH.token = $("#ght").value.trim();
  try { localStorage.setItem("lb-gh", JSON.stringify(GH)); } catch (e) {}
  $("#ghs").classList.remove("on");
  if (cid && GH.token) betLink(cid);
}
function ghForget() { GH.token = ""; try { localStorage.setItem("lb-gh", JSON.stringify({ owner: GH.owner, repo: GH.repo })); } catch (e) {} $("#ghs").classList.remove("on"); }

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

// Taux de réussite calculés dans l'appli, à partir des résultats affichés
function statsOf(coupons) {
  const out = {};
  for (const cat of ["safe", "semi", "hard", "long", "shot"]) {
    const cs = coupons.filter((c) => c.cat === cat);
    const legs = cs.flatMap((c) => c.legs).filter((l) => l.result === true || l.result === false);
    const lw = legs.filter((l) => l.result === true).length;
    if (cat === "shot") {
      out[cat] = { played: legs.length, won: lw, rate: legs.length ? Math.round(lw / legs.length * 100) : null };
      continue;
    }
    const done = cs.filter((c) => c.status === "won" || c.status === "lost");
    const won = done.filter((c) => c.status === "won").length;
    const odds = (c) => c.legs.filter((l) => l.result !== "void").reduce((a, l) => a * l.odds, 1);
    const gain = done.reduce((g, c) => g + (c.status === "won" ? odds(c) - 1 : -1), 0);
    out[cat] = { played: done.length, won, rate: done.length ? Math.round(won / done.length * 100) : null,
      legs: legs.length, legs_won: lw, legs_rate: legs.length ? Math.round(lw / legs.length * 100) : null,
      roi: done.length ? Math.round(gain / done.length * 100) : null };
  }
  return out;
}

const PERIODS = [["all", "Depuis le début", 0], ["3d", "3 jours", 3], ["1w", "1 semaine", 7], ["1m", "1 mois", 30],
                 ["2m", "2 mois", 61], ["3m", "3 mois", 92], ["6m", "6 mois", 183]];
let PERIOD = (() => { try { return localStorage.getItem("lb-period") || "all"; } catch (e) { return "all"; } })();
if (!PERIODS.some((x) => x[0] === PERIOD)) PERIOD = "all";

// ---------- calculateur de cotes ----------
const CALC = (() => { try { return JSON.parse(localStorage.getItem("lb-calc")) || null; } catch (e) { return null; } })()
  || { cur: "XOF", type: "simple", stake: "1000", odds: ["2"] };
const saveCalc = () => { try { localStorage.setItem("lb-calc", JSON.stringify(CALC)); } catch (e) {} };
const money = (n) => CALC.cur === "XOF" ? Math.round(n).toLocaleString("fr-FR") + " F" : n.toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " €";
const numv = (x) => parseFloat(String(x).replace(/\s/g, "").replace(",", ".")) || 0;
function calcHTML() {
  const chips = CALC.cur === "XOF" ? [500, 1000, 2000, 5000, 10000] : [10, 20, 50, 100, 200];
  const odds = CALC.type === "simple" ? CALC.odds.slice(0, 1) : CALC.odds;
  return `<h2>Calculateur de cote</h2><div class="calc">
    <label>Devise</label><div class="seg">
      <button class="${CALC.cur === "XOF" ? "on" : ""}" onclick="calcSet('cur','XOF')">FCFA</button>
      <button class="${CALC.cur === "EUR" ? "on" : ""}" onclick="calcSet('cur','EUR')">Euro</button></div>
    <label>Type de pari</label><select onchange="calcSet('type',this.value)">
      <option value="simple" ${CALC.type === "simple" ? "selected" : ""}>Simple</option>
      <option value="combi" ${CALC.type === "combi" ? "selected" : ""}>Combiné</option></select>
    <label>Mise (${CALC.cur === "XOF" ? "FCFA" : "€"})</label>
    <input inputmode="decimal" value="${esc(CALC.stake)}" oninput="CALC.stake=this.value;saveCalc();calcRes()">
    <div class="chips">${chips.map((v) => `<button onclick="calcSet('stake','${v}')">${CALC.cur === "XOF" ? v.toLocaleString("fr-FR") + " F" : v + " €"}</button>`).join("")}</div>
    <label>Cote${CALC.type === "combi" ? "s des matchs" : " du match"}</label>
    ${odds.map((o, i) => `<div class="orow"><span>Match ${i + 1}</span><input inputmode="decimal" value="${esc(o)}" oninput="CALC.odds[${i}]=this.value;saveCalc();calcRes()">
      ${CALC.type === "combi" && odds.length > 1 ? `<button onclick="calcDel(${i})">×</button>` : ""}</div>`).join("")}
    ${CALC.type === "combi" ? `<button class="addodd" onclick="CALC.odds.push('');saveCalc();render()">+ Ajouter une cote</button>` : ""}
    <div class="cres" id="cres"></div></div>`;
}
function calcSet(k, v) {
  CALC[k] = v;
  if (k === "cur") CALC.stake = v === "XOF" ? "1000" : "10";
  if (k === "type" && v === "combi" && CALC.odds.length < 2) CALC.odds.push("");
  saveCalc(); render();
}
function calcDel(i) { CALC.odds.splice(i, 1); saveCalc(); render(); }
function calcRes() {
  const el = document.getElementById("cres"); if (!el) return;
  const odds = (CALC.type === "simple" ? CALC.odds.slice(0, 1) : CALC.odds).map(numv).filter((x) => x > 1);
  const tot = odds.length ? odds.reduce((a, b) => a * b, 1) : 0, st = numv(CALC.stake);
  el.innerHTML = `<div><small>Cote totale</small><b>${tot ? fmt(tot) : "–"}</b></div>
    <div><small>Gains potentiels</small><b>${tot ? money(st * tot) : "–"}</b></div>
    <div><small>Bénéfice</small><b>${tot ? money(st * tot - st) : "–"}</b></div>`;
}

// ---------- thème clair / sombre ----------
function setMode(m) {
  document.documentElement.classList.toggle("light", m === "light");
  try { localStorage.setItem("lb-mode", m); } catch (e) {}
  const tc = document.querySelector('meta[name="theme-color"]'); if (tc) tc.content = m === "light" ? "#f4f6f9" : "#05070a";
  render();
}
try { if (localStorage.getItem("lb-mode") === "light") document.documentElement.classList.add("light"); } catch (e) {}
function modePicker() {
  const light = document.documentElement.classList.contains("light");
  return `<div class="modes"><button class="${light ? "" : "on"}" style="background:#05070a;color:#e6edf3" onclick="setMode('dark')">🌙 Sombre</button>
    <button class="${light ? "on" : ""}" style="background:#ffffff;color:#0f172a" onclick="setMode('light')">☀️ Clair</button></div>`;
}

function renderStats() {
  const days = PERIODS.find((x) => x[0] === PERIOD)[2];
  const from = days ? new Date(Date.parse(DATA.today + "T00:00:00Z") - (days - 1) * 864e5).toISOString().slice(0, 10) : "";
  const S = statsOf(DATA.coupons.filter((c) => !from || c.date >= from));   // résultats affichés (direct compris)
  let h = `<h2>Taux de réussite</h2><div class="periods">${PERIODS.map(([k, n]) =>
    `<button class="${k === PERIOD ? "on" : ""}" onclick="PERIOD='${k}';try{localStorage.setItem('lb-period',PERIOD)}catch(e){};render()">${n}</button>`).join("")}</div><div class="grid">`;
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
  h += calcHTML();
  h += `<div class="m" style="margin:16px 2px 0;color:var(--mut);font-size:12px">Arrière-plan et thème clair/sombre : touche « LittleBoy » en haut à gauche.</div>
    <h2>État du moteur</h2><div class="diag">Mise à jour : ${new Date(DATA.generated).toLocaleString("fr-FR")}<br>
    Dernières cotes Betclic : ${d.last_odds ? new Date(d.last_odds).toLocaleString("fr-FR") : "aucune"}<br>
    Matchs reçus : ${d.events_received ?? 0} · à venir suivis : ${d.events_upcoming ?? 0} · analysés : ${d.analysed ?? 0} (avec stats : ${d.with_stats ?? 0})<br>
    Paris réglés lors de la dernière mise à jour : ${d.settled ?? 0}${d.stats_errors ? `<br>⚠ ${d.stats_errors} erreur(s) de la source de stats` : ""}
    ${(DATA.log || []).filter((x) => /introuvable/.test(x)).slice(0, 8).map((x) => `<br>⚠ ${esc(x)}`).join("")}</div>
    <div class="resp">La rentabilité est calculée pour une mise de 1 par coupon. Aucun pronostic n'est garanti : ne mise que ce que tu peux te permettre de perdre.</div>`;
  view.innerHTML = h;
  calcRes();
}

const OLDTH = ["diag", "rain", "circuit", "pitch", "hex", "chart"];   // modèles qui ont une image fixe (themes.css)
let TH = { k: "chart", g: "static" };
try { TH = { k: localStorage.getItem("lb-theme") || "chart", g: localStorage.getItem("lb-group") || "static" }; } catch (e) {}
function applyHero() {
  const cv = document.getElementById("heroCv"), light = document.documentElement.classList.contains("light");
  const svg = TH.g === "static" && OLDTH.includes(TH.k);
  document.body.className = svg ? "th-" + TH.k : "th-anim";
  if (!window.LBAnim || !cv) return;
  if (svg || TH.k === "none") { LBAnim.unmount(cv); cv.getContext("2d").clearRect(0, 0, cv.width, cv.height); }
  else LBAnim.mount(cv, TH.k, { animated: TH.g === "anim", light });
}
function setTheme(k) { TH.k = k; try { localStorage.setItem("lb-theme", k); } catch (e) {} applyHero(); render(); }
function setGroup(g) { TH.g = g; try { localStorage.setItem("lb-group", g); } catch (e) {} applyHero(); render(); }
function themePicker() {
  const list = (window.LBAnim ? LBAnim.LIST : OLDTH.map((k) => [k, k])).concat([["none", "Sobre"]]);
  return `<h2>Arrière-plan</h2>
  <div class="thseg"><button class="${TH.g === "static" ? "on" : ""}" onclick="setGroup('static')">Statique</button><button class="${TH.g === "anim" ? "on" : ""}" onclick="setGroup('anim')">Animé</button></div>
  <div class="themes">${list.map(([k, n]) => {
    const svg = TH.g === "static" && OLDTH.includes(k);
    return `<button data-th="${k}" class="${k === TH.k ? "on" : ""} ${svg ? "th-prev-" + k : ""}" onclick="setTheme('${k}')">${!svg && k !== "none" ? "<canvas></canvas>" : ""}<span>${n}</span></button>`;
  }).join("")}</div>`;
}
function mountPreviews() {
  if (!window.LBAnim) return;
  const light = document.documentElement.classList.contains("light");
  document.querySelectorAll(".themes canvas").forEach((cv) => LBAnim.mount(cv, cv.parentNode.dataset.th, { animated: TH.g === "anim", light, fps: 20 }));
}

// ---- page « Matchs analysés » ----
let MDAY = null, MFILT = "all", PICK = null;
function renderMatches() {
  const ms = DATA.matches || [];
  const allD = [...new Set(ms.map((m) => m.start.slice(0, 10)))].sort();
  let days = allD.filter((d) => d >= DATA.today).slice(0, 3);
  if (!days.length) days = allD.slice(-3);
  if (!MDAY || !days.includes(MDAY)) MDAY = days.includes(DATA.today) ? DATA.today : days[0];
  let h = `<h2>Matchs analysés</h2>`;
  if (!ms.length) return (view.innerHTML = h + `<div class="empty">Aucun match analysé pour l'instant (la mise à jour du moteur est peut-être en attente).</div>`);
  h += `<div class="days">${days.map((d) => `<button class="${d === MDAY ? "on" : ""}" onclick="MDAY='${d}';render()">${dayLabel(d)}</button>`).join("")}</div>`;
  const day = ms.filter((m) => m.start.slice(0, 10) === MDAY);
  const ok = day.filter((m) => m.safe && m.safe.ok).length, low = day.filter((m) => m.safe && !m.safe.ok).length, none = day.filter((m) => !m.safe).length;
  h += `<div class="msum"><b>${day.length}</b> matchs · <span class="ok">${ok} ≥ 86 %</span> · <span class="lowc">${low} sous 86 %</span> · <span>${none} sans pari Safe</span></div>`;
  const F = [["all", "Tous"], ["low", "Sous 86 %"], ["none", "Sans pari Safe"], ["in", "Dans un coupon"]];
  h += `<div class="filters">${F.map(([k, n]) => `<button class="${k === MFILT ? "on" : ""}" onclick="MFILT='${k}';render()">${n}</button>`).join("")}</div>`;
  const list = day.filter((m) => MFILT === "all" || (MFILT === "low" && m.safe && !m.safe.ok) || (MFILT === "none" && !m.safe)
    || (MFILT === "in" && (m.in.some((x) => x.date === MDAY) || CUSTOM.some((x) => x.leg.event_id === m.id))));
  h += list.map(matchHTML).join("") || `<div class="empty">Aucun match dans ce filtre.</div>`;
  const sk = (DATA.diag || {}).skipped || [];
  if (sk.length) h += `<div class="diag" style="margin-top:14px">Matchs reçus mais non suivis (championnat non reconnu) :<br>${sk.map(([c, n]) => `${esc(c)} (${n})`).join(" · ")}</div>`;
  view.innerHTML = h;
}
function matchHTML(m) {
  const sp = m.sport === "tennis" ? "🎾" : "⚽";
  const tags = [...new Set([...m.in.filter((x) => x.date === m.start.slice(0, 10)).map((x) => x.cat),
    ...CUSTOM.filter((x) => x.leg.event_id === m.id).map((x) => x.cat + "*")])]
    .map((c) => `<span class="tag t-${c.replace("*", "")}">${CAT[c.replace("*", "")]}${c.endsWith("*") ? " ★" : ""}</span>`).join("");
  const s = m.safe;
  const best = s ? `<div class="mbest"><span class="pc ${s.ok ? "ok" : "lowc"}">${Math.round(s.p * 100)} %</span>${esc(s.label)} <b>${fmt(s.odds)}</b></div>` : "";
  const k = DATA.matches.indexOf(m), open = PICK && PICK.m === k;
  const picks = open ? `<div class="mpicks">${m.picks.map((p, i) => {
    const chooser = PICK.i === i ? `<div class="mchoose">Ajouter au coupon : ${["safe", "semi", "hard"].map((c) =>
      `<button class="t-${c}" onclick="event.stopPropagation();addCustom(${k},${i},'${c}')">${CAT[c]}</button>`).join("")}</div>` : "";
    return `<div class="mp"><span class="pc ${p.p >= .86 ? "ok" : p.p >= .65 ? "mid" : "lowc"}">${Math.round(p.p * 100)} %</span><span class="ml">${esc(p.label)}</span><b>${fmt(p.odds)}</b>
      <button class="madd" onclick="event.stopPropagation();PICK={m:${k},i:${PICK.i === i ? -1 : i}};render()">+</button></div>${chooser}`;
  }).join("")}<div class="m" style="margin-top:6px">Touche + pour ajouter un pari à un coupon, même s'il ne respecte pas le minimum.</div></div>` : "";
  return `<div class="match ${open ? "open" : ""}" onclick="PICK=${open ? "null" : `{m:${k},i:-1}`};render()">
    <div class="m"><span class="sport">${sp}</span>${esc(m.competition)} · ${time(m.start)} ${tags}</div>
    <div class="teams">${esc(m.home)} – ${esc(m.away)}</div>${best}
    <div class="mreason ${s && s.ok ? "ok" : ""}">${esc(m.reason)}</div>${picks}</div>`;
}

// ---- fenêtre « Apparence » (touche LittleBoy en haut à gauche) ----
function openLook() {
  let d = $("#look");
  if (!d) { d = document.createElement("div"); d.id = "look"; document.body.appendChild(d); d.onclick = (e) => { if (e.target === d) closeLook(); }; }
  d.innerHTML = `<div class="lookbox"><div class="lookhead"><b>Apparence</b><button onclick="closeLook()">✕</button></div>${themePicker()}${modePicker()}</div>`;
  d.classList.add("on");
  if (window.LBAnim) d.querySelectorAll(".themes canvas").forEach((cv) => LBAnim.mount(cv, cv.parentNode.dataset.th, { animated: TH.g === "anim", light: document.documentElement.classList.contains("light"), fps: 20 }));
}
function closeLook() { const d = $("#look"); if (!d) return; if (window.LBAnim) d.querySelectorAll(".themes canvas").forEach(LBAnim.unmount); d.classList.remove("on"); d.innerHTML = ""; }
$("header h1").onclick = openLook;

function render() {
  if (window.LBAnim) document.querySelectorAll(".themes canvas").forEach(LBAnim.unmount);
  document.querySelectorAll("nav button").forEach((b) => b.classList.toggle("on", b.dataset.v === VIEW));
  ({ today: renderToday, week: renderWeek, matches: renderMatches, hist: renderHist, stats: renderStats })[VIEW]();
  if ($("#look.on")) openLook();
  mountPreviews();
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
  applyManual();
  $("#upd").innerHTML = "Mise à jour<br>" + new Date().toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  render();
}
setInterval(() => { if (!document.hidden) liveScores(); }, 60000);

async function load() {
  try {
    const r = await fetch("data.json?t=" + Date.now(), { cache: "no-store" });
    DATA = await r.json();
    applyCustom();
    applyManual();
    $("#upd").innerHTML = "Mise à jour<br>" + new Date(DATA.generated).toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    render();
    liveScores();
  } catch (e) {
    view.innerHTML = `<div class="empty" style="margin-top:20px">Impossible de charger les coupons (connexion ?).</div>`;
  }
}

// ---- cloche : messages de collecte envoyés par l'extension (docs/notifs.json) ----
let NOTIFS = [];
const seenId = () => { try { return +localStorage.getItem("lb-notif-seen") || 0; } catch (e) { return 0; } };
async function loadNotifs() {
  try {
    const r = await fetch("notifs.json?t=" + Date.now(), { cache: "no-store" });
    if (r.ok) NOTIFS = ((await r.json()).notifs || []).sort((x, y) => y.id - x.id);
  } catch (e) {}
  paintBell();
  if ($("#notif.on")) openNotifs(true);
  if (DATA && (VIEW === "today" || VIEW === "week")) render();
}
function paintBell() {
  const b = $("#bell"); if (!b) return;
  b.classList.toggle("unread", !!NOTIFS.length && NOTIFS[0].id > seenId());
  b.classList.toggle("run", !!NOTIFS.length && NOTIFS[0].kind === "start");
}
function openNotifs(keep) {
  let d = $("#notif");
  if (!d) { d = document.createElement("div"); d.id = "notif"; document.body.appendChild(d); d.onclick = (e) => { if (e.target === d) closeNotifs(); }; }
  const seen = keep ? +(d.dataset.seen || 0) : seenId();
  d.dataset.seen = seen;
  const ico = { start: "▶", end: "✓", stop: "■", error: "!", prep: "⏳", link: "🔗" };
  const when = (t) => new Date(t).toLocaleString("fr-FR", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const run = NOTIFS.length && NOTIFS[0].kind === "start";
  d.innerHTML = `<div class="nbox"><div class="nhead"><b>Notifications</b><button onclick="closeNotifs()">✕</button></div>
    ${run ? `<div class="nnow"><i></i>Collecte en cours depuis ${new Date(NOTIFS[0].at).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}</div>` : ""}
    ${NOTIFS.length ? NOTIFS.slice(0, 30).map((n) => `<div class="nitem ${n.id > seen ? "new" : ""}"><div class="nico ${esc(n.kind)}">${ico[n.kind] || "•"}</div>
      <div><div class="ntxt">${esc(n.text)}</div>${n.kind === "link" && n.url ? `<a class="bclink" style="margin-top:8px" href="${esc(n.url)}" target="_blank" rel="noopener">Ouvrir dans Betclic</a>` : ""}<div class="ntime">${when(n.at)}</div></div></div>`).join("")
      : `<div class="empty">Aucune notification pour l'instant. Tu seras prévenu ici quand une collecte démarre et quand elle se termine.</div>`}</div>`;
  d.classList.add("on");
  if (NOTIFS.length) { try { localStorage.setItem("lb-notif-seen", NOTIFS[0].id); } catch (e) {} }
  paintBell();
}
function closeNotifs() { const d = $("#notif"); if (d) d.classList.remove("on"); }
$("#bell").onclick = () => openNotifs(false);
load();
loadNotifs();
document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
setInterval(() => { if (!document.hidden) load(); }, 120000);   // rafraîchit toutes les 2 min
setInterval(() => { if (!document.hidden) loadNotifs(); }, 60000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) loadNotifs(); });
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
