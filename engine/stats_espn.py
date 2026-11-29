"""
Source de statistiques : API publique d'ESPN (sans clé).
Classements, résultats d'équipes, confrontations, résultats tennis.
Toutes les réponses sont mises en cache dans data/cache pour limiter les appels.
"""
import datetime as dt
import difflib
import json
import os
import time
import urllib.request

from .football import TeamInfo
from .markets import norm
from .tennis import PlayerInfo

BASE = "https://site.api.espn.com/apis"
UA = {"User-Agent": "Mozilla/5.0 LittleBoy/1.0"}

# Championnat Betclic -> code ESPN
LEAGUES = {
    "eng.1": ["premier league", "angleterre premier league"],
    "eng.2": ["championship", "angleterre championship"],
    "esp.1": ["laliga", "la liga", "liga", "espagne liga"],
    "ita.1": ["serie a", "italie serie a"],
    "ger.1": ["bundesliga", "allemagne bundesliga"],
    "fra.1": ["ligue 1", "france ligue 1"],
    "ned.1": ["eredivisie", "pays-bas eredivisie", "pays bas"],
    "por.1": ["liga portugal", "primeira liga", "portugal"],
    "tur.1": ["super lig", "turquie"],
    "ksa.1": ["saudi", "arabie saoudite", "roshn"],
    "jpn.1": ["j1", "j-league", "j league", "japon"],
    "kor.1": ["k league 1", "k-league 1", "k league", "coree"],
    "chn.1": ["super league chinoise", "chinese super league", "chine", "csl"],
}


def league_code(competition: str):
    c = norm(competition)
    if any(x in c for x in ("2. bundesliga", "bundesliga 2", "serie b", "ligue 2", "laliga 2", "liga 2", "segunda",
                            "feminin", "women", "u19", "u21", "u23", "coupe", "cup", "copa", "league one", "league two",
                            "k league 2", "j2", "1. lig")):
        return None
    for code, names in LEAGUES.items():
        if any(n in c for n in names):
            return code
    return None


def tennis_tour(competition: str):
    c = norm(competition)
    if any(x in c for x in ("challenger", "itf", "utr", "double", "doubles", "exhibition", "exhibition")):
        return None
    if "wta" in c:
        return "wta"
    if "atp" in c or any(s in c for s in ("open d australie", "roland", "wimbledon", "us open", "coupe davis")):
        return "atp"
    return None


STOP = {"fc", "cf", "sc", "ac", "as", "afc", "club", "de", "the", "sv", "ss", "us", "real", "fk", "sk", "cd", "ca"}


def _key(name):
    return " ".join(w for w in norm(name).split() if w not in STOP) or norm(name)


def best_match(name, candidates, cutoff=0.62):
    """candidates : dict nom -> objet. Correspondance approximative des noms Betclic/ESPN."""
    k = _key(name)
    keys = {_key(c): c for c in candidates}
    if k in keys:
        return candidates[keys[k]]
    for kk, c in keys.items():             # inclusion (ex. "Man City" / "Manchester City")
        if k and kk and (k in kk or kk in k):
            return candidates[c]
    hit = difflib.get_close_matches(k, list(keys), n=1, cutoff=cutoff)
    if hit:
        return candidates[keys[hit[0]]]
    # dernier mot (nom de famille au tennis)
    last = k.split()[-1] if k else ""
    if len(last) > 3:
        same = [c for kk, c in keys.items() if kk.split() and kk.split()[-1] == last]
        if len(same) == 1:
            return candidates[same[0]]
    return None


class ESPN:
    def __init__(self, cache_dir, log=None):
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self.log = log if log is not None else []
        self.calls = 0
        self.errors = 0

    # --- HTTP + cache -------------------------------------------------------------
    def get(self, path, ttl_hours=6):
        fn = os.path.join(self.cache_dir, path.replace("/", "_").replace("?", "_").replace("&", "_") + ".json")
        if os.path.exists(fn) and time.time() - os.path.getmtime(fn) < ttl_hours * 3600:
            with open(fn, encoding="utf-8") as f:
                return json.load(f)
        try:
            self.calls += 1
            req = urllib.request.Request(BASE + path, headers=UA)
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read().decode("utf-8"))
            with open(fn, "w", encoding="utf-8") as f:
                json.dump(data, f)
            time.sleep(0.15)
            return data
        except Exception as e:
            self.errors += 1
            self.log.append(f"ESPN {path} : {e}")
            if os.path.exists(fn):
                with open(fn, encoding="utf-8") as f:
                    return json.load(f)
            return None

    @staticmethod
    def _score(c):
        s = c.get("score")
        if isinstance(s, dict):
            s = s.get("value", s.get("displayValue"))
        try:
            return int(float(s))
        except (TypeError, ValueError):
            return None

    # --- FOOT ---------------------------------------------------------------------
    def standings(self, lg):
        d = self.get(f"/v2/sports/soccer/{lg}/standings", ttl_hours=8)
        teams = {}
        if not d:
            return teams
        groups = d.get("children") or [d]
        for g in groups:
            entries = (g.get("standings") or {}).get("entries") or []
            n = len(entries)
            for e in entries:
                st = {s.get("name") or s.get("type"): s.get("value") for s in e.get("stats", [])}
                t = e.get("team", {})
                info = {
                    "id": t.get("id"), "name": t.get("displayName") or t.get("name"),
                    "rank": int(st.get("rank") or 0) or None, "n": n,
                    "played": int(st.get("gamesPlayed") or 0), "gf": int(st.get("pointsFor") or 0),
                    "ga": int(st.get("pointsAgainst") or 0), "points": int(st.get("points") or 0),
                }
                for nm in {t.get("displayName"), t.get("shortDisplayName"), t.get("name"), t.get("abbreviation")}:
                    if nm:
                        teams[nm] = info
        return teams

    def team_matches(self, lg, team_id, seasons=2):
        """Matchs terminés de l'équipe : [{date, opp_id, opp, gf, ga, home}] du plus récent au plus ancien."""
        out = []
        year = dt.date.today().year
        for s in range(seasons):
            q = f"/site/v2/sports/soccer/{lg}/teams/{team_id}/schedule" + (f"?season={year - s - 1}" if s else "")
            d = self.get(q, ttl_hours=8 if s == 0 else 24 * 7)
            for ev in (d or {}).get("events", []):
                comp = (ev.get("competitions") or [{}])[0]
                if not ((comp.get("status") or ev.get("status") or {}).get("type") or {}).get("completed"):
                    continue
                cs = comp.get("competitors") or []
                me = next((c for c in cs if str(c.get("team", {}).get("id")) == str(team_id)), None)
                op = next((c for c in cs if c is not me), None)
                if not me or not op:
                    continue
                gf, ga = self._score(me), self._score(op)
                if gf is None or ga is None:
                    continue
                out.append({"date": ev.get("date", ""), "opp_id": str(op.get("team", {}).get("id")),
                            "opp": op.get("team", {}).get("displayName"), "gf": gf, "ga": ga,
                            "home": me.get("homeAway") == "home"})
        seen, uniq = set(), []
        for m in sorted(out, key=lambda m: m["date"], reverse=True):
            k = (m["date"][:10], m["opp_id"])
            if k not in seen:
                seen.add(k); uniq.append(m)
        return uniq

    def football_context(self, competition, home, away):
        """Retourne (TeamInfo home, TeamInfo away, h2h [écarts côté domicile], statut texte)."""
        lg = league_code(competition)
        if not lg:
            return None, None, None, "championnat non suivi"
        table = self.standings(lg)
        th, ta = best_match(home, table), best_match(away, table)
        if not th or not ta:
            return None, None, None, f"équipe introuvable dans {lg}"
        res = {}
        for side, t in (("home", th), ("away", ta)):
            ms = self.team_matches(lg, t["id"]) if t.get("id") else []
            res[side] = ms
        h2h = [m["gf"] - m["ga"] for m in res["home"] if m["opp_id"] == str(ta["id"])]
        mk = lambda t, ms: TeamInfo(t["name"], t["rank"], t["n"], t["played"], t["gf"], t["ga"], t["points"],
                                    [(m["gf"], m["ga"]) for m in ms[:20]])
        return mk(th, res["home"]), mk(ta, res["away"]), h2h, lg

    def football_result(self, competition, home, away, date_iso):
        lg = league_code(competition)
        if not lg:
            return None
        day = dt.datetime.fromisoformat(date_iso.replace("Z", "+00:00"))
        for delta in (0, 1, -1):
            d = (day + dt.timedelta(days=delta)).strftime("%Y%m%d")
            data = self.get(f"/site/v2/sports/soccer/{lg}/scoreboard?dates={d}", ttl_hours=0.1)
            for ev in (data or {}).get("events", []):
                comp = (ev.get("competitions") or [{}])[0]
                st = ((comp.get("status") or ev.get("status") or {}).get("type") or {})
                cs = comp.get("competitors") or []
                names = {c.get("team", {}).get("displayName"): c for c in cs}
                ch, ca = best_match(home, names), best_match(away, names)
                if ch and ca and ch is not ca:
                    if not st.get("completed"):
                        live = st.get("state") == "in"
                        return {"pending": True, "live": live,
                                "score": f"{self._score(ch) or 0}-{self._score(ca) or 0}" if live else "",
                                "clock": (st.get("shortDetail") or st.get("detail") or "") if live else ""}
                    return {"home": self._score(ch), "away": self._score(ca)}
        return None

    # --- TENNIS -------------------------------------------------------------------
    def tennis_day(self, tour, day: dt.date, ttl=3):
        d = self.get(f"/site/v2/sports/tennis/{tour}/scoreboard?dates={day.strftime('%Y%m%d')}", ttl_hours=ttl)
        matches = []
        for ev in (d or {}).get("events", []):
            tname = ev.get("name") or ev.get("shortName") or ""
            comps = []
            for g in ev.get("groupings", []) or []:
                comps += g.get("competitions", []) or []
            comps += ev.get("competitions", []) or []
            for c in comps:
                cs = c.get("competitors") or []
                if len(cs) != 2:
                    continue
                st = ((c.get("status") or {}).get("type") or {})
                ps = []
                for x in cs:
                    a = x.get("athlete") or x.get("team") or {}
                    rk = (x.get("curatedRank") or {}).get("current") or x.get("rank") or x.get("seed")
                    ps.append({"name": a.get("displayName") or a.get("fullName") or "", "winner": x.get("winner"),
                               "sets": [int(float(l.get("value", 0))) for l in x.get("linescores", []) or []],
                               "rank": int(rk) if str(rk or "").isdigit() and int(rk) < 2000 else None})
                matches.append({"tournament": tname, "completed": bool(st.get("completed")),
                                 "retired": "retir" in (st.get("description", "") + st.get("detail", "")).lower(),
                                 "date": c.get("date") or ev.get("date"), "p": ps})
        return matches

    def tennis_rankings(self, tour):
        d = self.get(f"/site/v2/sports/tennis/{tour}/rankings", ttl_hours=24)
        out = {}
        for r in (d or {}).get("rankings", []) or []:
            for x in r.get("ranks", []) or []:
                a = x.get("athlete") or {}
                if a.get("displayName") and x.get("current"):
                    out[a["displayName"]] = int(x["current"])
        return out

    def tennis_context(self, competition, p1, p2, today: dt.date, days=28):
        tour = tennis_tour(competition)
        if not tour:
            return None, None, None, "tournoi non suivi"
        ranks = self.tennis_rankings(tour)
        hist = []
        for i in range(1, days + 1):
            hist += [(i, m) for m in self.tennis_day(tour, today - dt.timedelta(days=i), ttl=24 * 30) if m["completed"]]
        for _, m in hist:
            for p in m["p"]:
                if p["rank"] and p["name"] not in ranks:
                    ranks[p["name"]] = p["rank"]

        def player(name):
            real = best_match(name, {n: n for n in ranks}) or name
            recent = []
            for days_ago, m in hist:
                names = {m["p"][0]["name"]: 0, m["p"][1]["name"]: 1}
                hit = best_match(real, names, cutoff=0.85)
                if hit is None:
                    continue
                me, op = m["p"][hit], m["p"][1 - hit]
                if m["retired"] or me["winner"] is None:
                    continue
                straight = len(me["sets"]) == 2 or (len(me["sets"]) == 3 and len(op["sets"]) == 3 and
                                                   all((a > b) == bool(me["winner"]) for a, b in zip(me["sets"], op["sets"])))
                recent.append({"won": bool(me["winner"]), "opp": op["name"], "opp_rank": op["rank"] or ranks.get(op["name"]),
                               "straight": straight, "days_ago": days_ago})
            return PlayerInfo(real, ranks.get(real), recent)

        a, b = player(p1), player(p2)
        h2h = [x["won"] for x in a.recent if best_match(b.name, {x["opp"]: 1}, cutoff=0.85)]
        return a, b, h2h, tour

    def tennis_result(self, competition, p1, p2, date_iso):
        tour = tennis_tour(competition)
        if not tour:
            return None
        day = dt.datetime.fromisoformat(date_iso.replace("Z", "+00:00")).date()
        for delta in (0, 1, -1, 2):
            for m in self.tennis_day(tour, day + dt.timedelta(days=delta), ttl=0.1):
                names = {m["p"][0]["name"]: 0, m["p"][1]["name"]: 1}
                i1, i2 = best_match(p1, names, 0.8), best_match(p2, names, 0.8)
                if i1 is None or i2 is None or i1 == i2:
                    continue
                a, b = m["p"][i1], m["p"][i2]
                if not m["completed"]:
                    sets = " ".join(f"{x}-{y}" for x, y in zip(a["sets"], b["sets"]))
                    return {"pending": True, "live": bool(sets), "score": sets, "clock": "en cours" if sets else ""}
                sets = [[x, y] for x, y in zip(a["sets"], b["sets"])]
                return {"sets": sets, "winner": "home" if a["winner"] else "away" if b["winner"] else None,
                        "retired": m["retired"]}
        return None
