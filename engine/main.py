"""
LittleBoy – programme principal.

  python -m engine.main run        analyse les cotes, compose les coupons, règle les paris terminés,
                                   écrit docs/data.json (lu par l'appli mobile)
"""
import datetime as dt
import glob
import json
import os
import sys

from . import analyse as A
from . import coupons as C
from .markets import PLAYER_KINDS, settle
from .stats_espn import ESPN, followed, league_code, tennis_tour

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
DOCS = os.path.join(ROOT, "docs")
STATE = os.path.join(DATA, "state.json")
CATS = ("safe", "semi", "hard")
CAT_NAMES = {"safe": "Safe", "semi": "Semi-safe", "hard": "Hard", "long": "Long safe", "shot": "Gros coup"}


def now_utc():
    fake = os.environ.get("LITTLEBOY_NOW")
    if fake:
        return dt.datetime.fromisoformat(fake).replace(tzinfo=dt.timezone.utc)
    return dt.datetime.now(dt.timezone.utc)


def ts(iso):
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(dt.timezone.utc)


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


# ----------------------------------------------------------------------------
def load_events(now):
    """Fusionne les envois de l'extension (le plus récent l'emporte pour chaque match)."""
    events = {}
    files = sorted(glob.glob(os.path.join(DATA, "odds", "*.json")))
    for fn in files[-400:]:
        snap = load_json(fn, {})
        for ev in snap.get("events", []):
            if not ev.get("id") or not ev.get("start") or not ev.get("home") or not ev.get("away"):
                continue
            ev = dict(ev)
            ev["captured_at"] = snap.get("captured_at", "")
            prev = events.get(ev["id"])
            if prev:   # garder les marchés déjà vus si le nouvel envoi n'a que le 1N2
                names = {m["name"] for m in ev.get("markets", [])}
                ev["markets"] = ev.get("markets", []) + [m for m in prev.get("markets", []) if m["name"] not in names]
            events[ev["id"]] = ev
    return events


def sport_ok(ev):
    if ev.get("sport") == "football":
        return followed(ev.get("competition", ""))
    if ev.get("sport") == "tennis":
        return tennis_tour(ev.get("competition", "")) is not None
    return False


def weekend_start(d: dt.date) -> dt.date:
    """Vendredi du week-end proche ou en cours."""
    wd = d.weekday()          # lundi = 0
    if wd >= 4:
        return d - dt.timedelta(days=wd - 4)
    return d + dt.timedelta(days=4 - wd)


def leg_from(ev, sel, analysis):
    return {"event_id": ev["id"], "sport": ev["sport"], "competition": ev.get("competition", ""),
            "start": ev["start"], "home": ev["home"], "away": ev["away"], "label": sel["label"],
            "market": sel["market"], "sel": sel.get("sel", ""), "odds": sel["odds"], "p": sel["p"], "p_market": sel.get("p_market"),
            "cond": sel["cond"], "kind": sel["kind"],
            "why": why(ev, sel, analysis["info"]) + (" · " + sel["note"] if sel.get("note") else ""),
            "result": None, "score": ""}


def why(ev, sel, info):
    """Explication courte du choix."""
    bits = []
    if info.get("rank_big") and info.get("rank_small"):
        if ev["sport"] == "football":
            bits.append(f"{info['big']} {info['rank_big']}e vs {info['small']} {info['rank_small']}e")
        else:
            bits.append(f"{info['big']} n°{info['rank_big']} vs n°{info['rank_small']}")
    if info.get("form_big") is not None and ev["sport"] == "football":
        bits.append(f"forme {info['form_big']}/15 vs {info.get('form_small', '?')}/15")
    if info.get("streak_small"):
        bits.append(f"{info['small']} : {info['streak_small']} défaites de suite")
    if info.get("avg_defeat_small"):
        bits.append(f"écart moyen en défaite {info['avg_defeat_small']}")
    if ev["sport"] == "tennis" and info.get("form_big") is not None:
        bits.append(f"forme {round(info['form_big'] * 100)} % de victoires")
    if info.get("bad_loss_big"):
        bits.append("⚠ défaite récente surprise")
    if info.get("h2h"):
        h = info["h2h"]
        if ev["sport"] == "tennis":
            bits.append(f"face-à-face {sum(h)}-{len(h) - sum(h)}")
        else:
            bits.append(f"{len(h)} confrontations")
    bits.append(f"proba {round(sel['p'] * 100)} %")
    if sel.get("p_market") and sel["p"] - sel["p_market"] >= 0.04:
        bits.append(f"cote sous-estimée (Betclic {round(sel['p_market'] * 100)} %)")
    return " · ".join(bits)


def _compact(s):
    return {"label": s["label"], "market": s["market"], "sel": s.get("sel", ""), "odds": s["odds"], "p": s["p"], "cond": s["cond"],
            "kind": s["kind"], "cats": s["cats"]}


def match_entry(ev, a):
    """Résumé d'un match analysé pour la page « Matchs analysés » de l'appli."""
    sels = sorted([s for s in a["selections"]], key=lambda s: -s["p"])
    safe_ok = [s for s in sels if "safe" in s["cats"] and s["odds"] >= A.MIN_ODDS["safe"]]
    best = A.best_pick(a, "safe") or (max(safe_ok, key=lambda s: (s["p"], s["odds"])) if safe_ok else None)
    if best and best["p"] >= A.THRESH["safe"]:
        reason = "Retenu pour le Safe"
    elif best:
        reason = f"Sous le seuil du Safe ({round(best['p'] * 100)} % < 86 %)"
    elif any(s["kind"] in ("big_not_lose_by", "small_cap") and s["odds"] >= A.MIN_ODDS["safe"] for s in sels):
        reason = "Écart plafonné possible, mais l'historique réel des deux équipes n'est pas assez sûr (< 85 %)"
    elif any("safe" in s["cats"] for s in sels):
        reason = "Pari Safe possible, mais cote trop basse (< 1,02)"
    else:
        reason = "Aucun pari du type Safe (écart plafonné, VN, au moins un set…) dans les marchés collectés"
    top = [s for s in sels if s["odds"] >= 1.02 and s["p"] >= 0.30][:8]
    if best and best not in top:
        top.insert(0, best)
    lg = league_code(ev.get("competition", "")) if ev["sport"] == "football" else None
    base = why(ev, best or (top[0] if top else {"p": 0}), a["info"]).rsplit(" · proba", 1)[0]
    return {"id": ev["id"], "sport": ev["sport"], "competition": ev.get("competition", ""), "start": ev["start"],
            "home": ev["home"], "away": ev["away"], "lg": lg, "why": base, "n_markets": len(ev.get("markets", [])),
            "safe": dict(_compact(best), ok=best["p"] >= A.THRESH["safe"]) if best else None, "reason": reason,
            "picks": [_compact(s) for s in top]}


def coupon_started(c, now):
    return any(ts(l["start"]) <= now for l in c["legs"])


# ----------------------------------------------------------------------------
def run(stats=None, offline=False):
    now = now_utc()
    today = now.date()
    state = load_json(STATE, {"coupons": {}, "log": []})
    log = []
    if stats is None and not offline and os.environ.get("LITTLEBOY_OFFLINE") != "1":
        stats = ESPN(os.path.join(DATA, "cache"), log)

    # 1) analyse des matchs à venir ------------------------------------------------
    events = load_events(now)
    upcoming = [e for e in events.values()
                if sport_ok(e) and now < ts(e["start"]) <= now + dt.timedelta(days=10)]
    analysed = {}
    for ev in upcoming:
        try:
            a = A.analyse_football(ev, stats) if ev["sport"] == "football" else A.analyse_tennis(ev, stats, today)
        except Exception as e:
            log.append(f"analyse {ev['home']}-{ev['away']} : {e}")
            a = None
        if a:
            analysed[ev["id"]] = (ev, a)

    # instantané des analyses (gardé jusqu'au lendemain du match pour la page « Matchs analysés »)
    snap = state.setdefault("analysed", {})
    for eid, (ev, a) in analysed.items():
        try:
            snap[eid] = match_entry(ev, a)
        except Exception as e:
            log.append(f"résumé {ev['home']}-{ev['away']} : {e}")
    for eid in list(snap):
        if ts(snap[eid]["start"]) < now - dt.timedelta(hours=30):
            del snap[eid]
    skipped = {}
    for e in events.values():
        if not sport_ok(e) and now - dt.timedelta(hours=3) < ts(e["start"]) <= now + dt.timedelta(days=2):
            k = e.get("competition", "").split(" • ")[0] or "?"
            skipped[k] = skipped.get(k, 0) + 1

    def picks(cat, days):
        out = []
        for ev, a in analysed.values():
            if ts(ev["start"]).date() in days:
                s = A.best_pick(a, cat)
                if s:
                    out.append(leg_from(ev, s, a))
        return out

    coupons = state["coupons"]
    # 2) coupons quotidiens (aujourd'hui et demain) ----------------------------------
    for d in (today, today + dt.timedelta(days=1)):
        prev = None
        for cat in CATS:
            cid = f"{d.isoformat()}-{cat}"
            old = coupons.get(cid)
            if old and coupon_started(old, now):
                prev = old
                continue          # coupon figé : un match a commencé
            c = C.build(cat, picks(cat, {d})) if cat == "safe" else C.evolve(cat, prev, picks(cat, {d}))
            prev = c or prev
            if c:
                c.update({"id": cid, "date": d.isoformat(), "status": "pending", "created": now.isoformat()})
                coupons[cid] = c
            elif old and not coupon_started(old, now):
                coupons.pop(cid, None)
        # gros coups : samedi, dimanche ou journée chargée
        n_day = sum(1 for ev, _ in analysed.values() if ts(ev["start"]).date() == d)
        cid = f"{d.isoformat()}-shots"
        if d.weekday() >= 5 or n_day >= 25:
            if not (coupons.get(cid) and any(ts(l["start"]) <= now for l in coupons[cid]["legs"])):
                cands = []
                for ev, a in analysed.values():
                    if ts(ev["start"]).date() == d:
                        cands += [leg_from(ev, s, a) for s in a["selections"] if "hard" in s["cats"] or "semi" in s["cats"]]
                shots = C.big_shots(cands)
                if shots:
                    coupons[cid] = {"id": cid, "cat": "shot", "date": d.isoformat(), "legs": shots,
                                    "status": "pending", "created": now.isoformat(), "single": True}

    # 3) long safe hebdomadaire --------------------------------------------------------
    ws = weekend_start(today)
    lid = f"week-{ws.isoformat()}"
    old = coupons.get(lid)
    if not (old and coupon_started(old, now)):
        window = {ws + dt.timedelta(days=i) for i in range(10)} | {today}
        c = C.long_safe(picks("safe", window))
        if c:
            c.update({"id": lid, "date": ws.isoformat(), "window": [ws.isoformat(), (ws + dt.timedelta(days=9)).isoformat()],
                      "status": "pending", "created": now.isoformat()})
            coupons[lid] = c

    # 4) règlement des paris terminés ----------------------------------------------------
    settled_now = 0
    for c in coupons.values():
        # on continue de régler chaque match même si le coupon est déjà perdu
        if all(l["result"] is not None for l in c["legs"]):
            continue
        for l in c["legs"]:
            if l["result"] is not None:
                continue
            if ts(l["start"]) > now:          # pas encore commencé
                continue
            res = None
            if stats:
                try:
                    kk = l["cond"]["k"]
                    if kk in PLAYER_KINDS:
                        who = l["cond"].get("players") or l["cond"]["player"]
                        res = stats.player_result(l["competition"], l["home"], l["away"], l["start"], who) \
                            if hasattr(stats, "player_result") else None
                    else:
                        res = None
                    res = res if kk in PLAYER_KINDS else (stats.football_result(l["competition"], l["home"], l["away"], l["start"])
                           if l["sport"] == "football" else
                           stats.tennis_result(l["competition"], l["home"], l["away"], l["start"]))
                except Exception as e:
                    log.append(f"résultat {l['home']}-{l['away']} : {e}")
            if res and res.get("void"):
                l["result"] = "void"; l["score"] = res.get("why", "annulé"); l.pop("live", None)
                continue
            if res and res.get("pending"):
                if res.get("live"):
                    l["live"] = (res.get("score", "") + (" · " + res["clock"] if res.get("clock") else "")).strip()
                continue
            l.pop("live", None)
            if res and not res.get("pending"):
                r = settle(l["cond"], res)
                if r == "void":
                    l["result"] = "void"; l["score"] = "joueur absent (remboursé)"
                    continue
                if r is not None:
                    l["result"] = r; settled_now += 1
                    pls = res.get("players")
                    fmtp = lambda pl: (f"{pl['goals']} but(s), {pl['assists']} passe(s)" + (f", {pl['shots']} tirs ({pl['sot']} cadrés)" if pl.get('shots') is not None else "")) if pl else "absent"
                    l["score"] = (" | ".join(fmtp(x) for x in pls)
                                  if pls is not None else f"{res['home']}-{res['away']}" if "home" in res else
                                  " ".join(f"{a}-{b}" for a, b in res.get("sets", [])))
                elif res.get("retired"):
                    l["result"] = "void"; l["score"] = "abandon"
            elif res is None and l["sport"] == "football" and ts(l["start"]) + dt.timedelta(hours=3) < now \
                    and not l.get("warned"):
                l["warned"] = True
                seen = []
                try:
                    seen = stats.names_on(league_code(l["competition"]), l["start"]) if league_code(l["competition"]) else []
                except Exception:
                    pass
                log.append(f"Résultat introuvable chez ESPN : {l['home']} – {l['away']} ({l['competition']})"
                           + (f" · matchs ESPN ce jour : {'; '.join(seen[:8])}" if seen else " · aucun match ESPN ce jour"))
            if l["result"] is None and ts(l["start"]) + dt.timedelta(days=4) < now:
                l["result"] = "void"; l["score"] = "résultat introuvable"
        rs = [l["result"] for l in c["legs"]]
        if c.get("single"):
            if all(r is not None for r in rs):
                c["status"] = "done"
        elif c["status"] in ("lost",) or False in rs:
            c["status"] = "lost"
        elif all(r is not None for r in rs):
            c["status"] = "won" if any(r is True for r in rs) else "void"

    # identifiants ESPN des matchs de foot : l'appli lit les scores en direct sans attendre le moteur
    if stats and hasattr(stats, "_find_event"):
        memo = {}
        for c in coupons.values():
            for l in c["legs"]:
                if l["sport"] == "football" and l["result"] is None:
                    lg0 = league_code(l["competition"])
                    if l.get("espn") and l["espn"].get("lg") != lg0:
                        l.pop("espn", None)          # ancien rattachement au mauvais championnat
                    l["lg"] = lg0
                if l.get("espn") or l["sport"] != "football" or l["result"] is not None:
                    continue
                if ts(l["start"]) - now > dt.timedelta(hours=36):
                    continue
                lg = league_code(l["competition"])
                if not lg:
                    continue
                key = (lg, l["home"], l["away"], l["start"][:10])
                if key not in memo:
                    try:
                        ev, _ = stats._find_event(lg, l["home"], l["away"], l["start"])
                        memo[key] = None
                        if ev:
                            comp = (ev.get("competitions") or [{}])[0]
                            ch, _ = stats.pair(l["home"], l["away"], comp.get("competitors") or [])
                            memo[key] = {"lg": lg, "id": str(ev.get("id")), "swap": bool(ch and ch.get("homeAway") == "away"),
                                         "day": (ev.get("date") or l["start"])[:10].replace("-", "")}
                    except Exception:
                        memo[key] = None
                if memo[key]:
                    l["espn"] = memo[key]

    state["coupons"] = coupons
    state["last_run"] = now.isoformat()
    state["log"] = (log + state.get("log", []))[:60]
    save_json(STATE, state)
    build_site(state, now, {
        "events_received": len(events), "events_upcoming": len(upcoming), "analysed": len(analysed),
        "with_stats": sum(1 for _, a in analysed.values() if a["info"].get("weight_stats")),
        "stats_calls": getattr(stats, "calls", 0), "stats_errors": getattr(stats, "errors", 0),
        "settled": settled_now, "last_odds": max((e.get("captured_at", "") for e in events.values()), default=""),
        "skipped": sorted(skipped.items(), key=lambda x: -x[1])[:30],
    })
    return state


# ----------------------------------------------------------------------------
def stats_of(coupons):
    out = {}
    for cat in ("safe", "semi", "hard", "long", "shot"):
        cs = [c for c in coupons if c["cat"] == cat]
        if cat == "shot":
            legs = [l for c in cs for l in c["legs"] if l["result"] in (True, False)]
            won = sum(1 for l in legs if l["result"] is True)
            out[cat] = {"played": len(legs), "won": won, "rate": round(won / len(legs) * 100) if legs else None,
                        "pending": sum(1 for c in cs for l in c["legs"] if l["result"] is None)}
            continue
        done = [c for c in cs if c["status"] in ("won", "lost")]
        won = sum(1 for c in done if c["status"] == "won")
        legs = [l for c in cs for l in c["legs"] if l["result"] in (True, False)]
        lw = sum(1 for l in legs if l["result"] is True)
        gain = sum((c["odds"] - 1) if c["status"] == "won" else -1 for c in done)
        out[cat] = {"played": len(done), "won": won, "rate": round(won / len(done) * 100) if done else None,
                    "legs": len(legs), "legs_won": lw, "legs_rate": round(lw / len(legs) * 100) if legs else None,
                    "roi": round(gain / len(done) * 100) if done else None,
                    "pending": sum(1 for c in cs if c["status"] == "pending")}
    return out


def build_site(state, now, diag):
    cs = sorted(state["coupons"].values(), key=lambda c: (c["date"], c["id"]), reverse=True)
    public = []
    for c in cs[:400]:
        c2 = {k: v for k, v in c.items()}
        c2["legs"] = [dict(l) for l in c["legs"]]
        c2["name"] = CAT_NAMES.get(c["cat"], c["cat"])
        public.append(c2)
    inc = {}
    for c in state["coupons"].values():
        for l in c["legs"]:
            inc.setdefault(l["event_id"], []).append({"cat": c["cat"], "date": c["date"], "label": l["label"]})
    matches = []
    for m in state.get("analysed", {}).values():
        m2 = dict(m); m2["in"] = inc.get(m["id"], [])
        matches.append(m2)
    matches.sort(key=lambda m: m["start"])
    data = {"generated": now.isoformat(), "today": now.date().isoformat(), "coupons": public, "matches": matches,
            "stats": stats_of(list(state["coupons"].values())), "diag": diag, "log": state.get("log", [])[:15]}
    save_json(os.path.join(DOCS, "data.json"), data)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "run":
        s = run()
        print(f"OK – {len(s['coupons'])} coupons en mémoire")
