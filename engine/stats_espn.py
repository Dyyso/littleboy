"""
Source de statistiques : API publique d'ESPN (sans clé).
Classements, résultats d'équipes, confrontations, résultats tennis.
Toutes les réponses sont mises en cache dans data/cache pour limiter les appels.
"""
import datetime as dt
import difflib
import json
import math
import os
import re
import time
import urllib.request

from .football import TeamInfo
from .markets import norm
from .tennis import PlayerInfo

BASE = "https://site.api.espn.com/apis"
UA = {"User-Agent": "Mozilla/5.0 LittleBoy/1.0"}

# Championnat Betclic -> code ESPN.
# Chaque championnat = (pays, mots du championnat). Un mot du championnat ne suffit pas :
# si le nom contient un AUTRE pays (« Brésil Serie A », « Autriche Bundesliga », « Côte d'Ivoire Ligue 1 »),
# ce n'est pas ce championnat. Les mots sont cherchés comme mots entiers (« j1 » ≠ « J16 »).
LEAGUES = {
    "afc.champions": ((), ("afc", "ligue des champions asiatique", "afc champions league elite")),
    "uefa.nations": ((), ("ligue des nations", "ligue des nations uefa")),
    "uefa.champions": ((), ("ligue des champions", "champions league")),
    "uefa.europa.conf": ((), ("ligue conference", "conference league")),
    "uefa.europa": ((), ("ligue europa", "europa league")),
    "ksa.1": (("arabie saoudite", "arabie"), ("saudi pro league", "pro league", "roshn", "pl", "premier league")),
    "eng.fa": (("angleterre", "angl"), ("fa cup",)),
    "eng.league_cup": (("angleterre", "angl"), ("efl cup", "league cup", "carabao cup")),
    "eng.2": (("angleterre", "angl"), ("championship",)),
    "eng.1": (("angleterre", "angl"), ("premier league",)),
    "fra.coupe_de_france": (("france",), ("coupe de france",)),
    "fra.2": (("france",), ("ligue 2",)),
    "fra.1": (("france",), ("ligue 1",)),
    "esp.super_cup": (("espagne",), ("super coupe", "supercoupe")),
    "esp.copa_del_rey": (("espagne",), ("coupe du roi", "copa del rey")),
    "esp.1": (("espagne",), ("laliga", "la liga", "liga ea sports")),
    "esp.2": (("espagne",), ("laliga 2", "la liga 2", "laliga hypermotion", "segunda division")),
    "ita.super_cup": (("italie",), ("super coupe", "supercoupe")),
    "ita.coppa_italia": (("italie",), ("coupe", "coppa italia")),
    "ita.1": (("italie",), ("serie a",)),
    "ger.dfb_pokal": (("allemagne",), ("coupe", "dfb pokal")),
    "ger.1": (("allemagne",), ("bundesliga",)),
    "ned.1": (("pays bas", "hollande"), ("eredivisie",)),
    "por.1": (("portugal",), ("liga portugal", "primeira liga", "liga betclic")),
    "tur.1": (("turquie",), ("super lig",)),
    "jpn.1": (("japon",), ("j1", "j1 league", "j league", "j-league")),
    "kor.1": (("coree du sud", "coree"), ("k league 1", "k league")),
    "chn.1": (("chine",), ("super league", "chinese super league", "csl")),
    "bel.1": (("belgique",), ("pro league", "jupiler", "first division a", "division 1a")),
    "nor.1": (("norvege",), ("eliteserien",)),
    "swe.1": (("suede",), ("allsvenskan",)),
    "mar.1": (("maroc",), ("botola", "botola pro")),
    "alg.1": (("algerie",), ("ligue 1", "ligue professionnelle 1")),
    "tun.1": (("tunisie",), ("ligue 1", "ligue professionnelle 1")),
    "egy.1": (("egypte",), ("premier league",)),
    "rsa.1": (("afrique du sud",), ("premiership", "psl")),
    "den.1": (("danemark",), ("superliga",)),
}
STRICT = {"jpn.1", "chn.1", "alg.1", "tun.1", "egy.1", "rsa.1", "den.1", "kor.1", "swe.1", "ksa.1", "nor.1",
          "ita.coppa_italia", "ger.dfb_pokal", "ita.super_cup", "esp.super_cup", "esp.2"}
# coupes d'Europe : jamais pour une compétition d'un autre continent
NOT_UEFA = ("asiatique", "afc", "africaine", "afrique", "caf", "concacaf", "conmebol", "amerique")
# Pays qu'on peut trouver en tête d'un nom de championnat Betclic
COUNTRIES = (
    "afrique du sud", "albanie", "algerie", "allemagne", "angl", "angleterre", "angola", "arabie", "arabie saoudite",
    "argentine", "armenie", "australie", "autriche", "azerbaidjan", "bahrein", "belgique", "benin", "bielorussie",
    "bolivie", "bosnie", "bresil", "bulgarie", "burkina", "cameroun", "canada", "chili", "chine", "chypre", "colombie",
    "congo", "coree", "coree du sud", "costa rica", "cote d ivoire", "croatie", "danemark", "ecosse", "egypte",
    "emirats", "equateur", "espagne", "estonie", "etats unis", "usa", "ethiopie", "finlande", "france", "gabon",
    "georgie", "ghana", "grece", "guatemala", "guinee", "honduras", "hongrie", "inde", "indonesie", "irak", "iran",
    "irlande", "irlande du nord", "islande", "israel", "italie", "jamaique", "japon", "jordanie", "kazakhstan",
    "kenya", "kosovo", "koweit", "lettonie", "libye", "lituanie", "luxembourg", "macedoine", "malaisie", "mali",
    "malte", "maroc", "mexique", "moldavie", "montenegro", "mozambique", "nigeria", "norvege", "nouvelle zelande",
    "oman", "ouganda", "panama", "paraguay", "pays bas", "pays de galles", "hollande", "perou", "pologne", "portugal",
    "qatar", "rd congo", "republique tcheque", "tchequie", "roumanie", "russie", "rwanda", "salvador", "senegal",
    "serbie", "singapour", "slovaquie", "slovenie", "soudan", "suede", "suisse", "tanzanie", "thailande", "togo",
    "tunisie", "turquie", "ukraine", "uruguay", "venezuela", "vietnam", "zambie", "zimbabwe")
# Compétitions analysées sans être un championnat ESPN suivi (coupes, sélections)
CUPS = ("coupe de france", "coupe de la ligue", "trophee des champions", "coupe d italie", "super coupe",
        "supercoupe", "coupe d asie", "coupe du monde", "championnat du monde", "euro", "ligue des nations",
        "finalissima", "intercontinental", "coupe intercontinentale", "jeux olympiques")
EXCLUDED = ("feminin", "feminine", "women", "u17", "u19", "u20", "u21", "u23", "reserve", "2. bundesliga",
            "bundesliga 2", "serie b", "league one", "league two", "k league 2", "j2",
            "1. lig", "national", "caf", "concacaf", "conmebol")


def _has(c, w):
    return re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", c) is not None


def _excluded(c):
    return any(_has(c, x) for x in EXCLUDED)


def league_code(competition: str):
    """Code ESPN (statistiques) – None si ESPN ne couvre pas la compétition."""
    c = norm(competition).replace("-", " ")
    c = re.sub(r"\s+j\d+$", "", c).strip()                 # retire la journée finale « J13 »
    if _excluded(c):
        return None
    present = {k for k in COUNTRIES if _has(c, k)}
    for code, (countries, keys) in LEAGUES.items():
        if not any(_has(c, k.replace("-", " ")) for k in keys):
            continue
        if any(_has(c, k + " 2") or _has(c, k + " ii") for k in keys):   # deuxième division
            continue
        own = set(countries)
        if present - own and not (present & own):
            continue                                     # championnat d'un autre pays
        if code.startswith("uefa.") and any(_has(c, w) for w in NOT_UEFA):
            continue
        if not countries and present:
            continue                                     # coupe d'Europe/Asie : pas de nom de pays
        if code in STRICT and not (present & own):
            continue                                     # nom trop générique : le pays doit être écrit
        return code
    return None


def followed(competition: str) -> bool:
    c = norm(competition)
    if _excluded(c):
        return False
    return league_code(competition) is not None or any(_has(c, x) for x in CUPS)


def tennis_tour(competition: str):
    c = norm(competition)
    if any(x in c for x in ("challenger", "itf", "utr", "double", "doubles", "exhibition", "exhibition")):
        return None
    if "wta" in c:
        return "wta"
    if "atp" in c or any(s in c for s in ("open d australie", "roland", "wimbledon", "us open", "coupe davis")):
        return "atp"
    return None


STOP = {"bb", "fc", "cf", "sc", "ac", "as", "afc", "club", "de", "the", "sv", "ss", "us", "real", "fk", "sk", "cd", "ca"}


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
        self.budget = 250          # nouvelles fiches de match (joueurs) téléchargées au maximum par passage
        self.last_ids = {}         # (domicile, extérieur) -> (code ligue, id dom., id ext.)
        self._games = {}

    # --- HTTP + cache -------------------------------------------------------------
    def get(self, path, ttl_hours=6, store=True):
        """Cache horodaté DANS le fichier : sur GitHub, chaque passage recrée les fichiers
        (date de modification = maintenant), on ne peut donc pas se fier à leur date."""
        fn = os.path.join(self.cache_dir, path.replace("/", "_").replace("?", "_").replace("&", "_") + ".json")
        cached = None
        if os.path.exists(fn):
            try:
                with open(fn, encoding="utf-8") as f:
                    cached = json.load(f)
            except (OSError, ValueError):
                cached = None
        if isinstance(cached, dict) and "_t" in cached and time.time() - cached["_t"] < ttl_hours * 3600:
            return cached["data"]
        try:
            self.calls += 1
            req = urllib.request.Request(BASE + path, headers=UA)
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read().decode("utf-8"))
            if store:
                with open(fn, "w", encoding="utf-8") as f:
                    json.dump({"_t": time.time(), "data": data}, f)
            time.sleep(0.15)
            return data
        except Exception as e:
            self.errors += 1
            self.log.append(f"ESPN {path} : {e}")
            if isinstance(cached, dict):
                return cached.get("data", cached) if "_t" in cached else cached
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
                out.append({"id": str(ev.get("id", "")), "date": ev.get("date", ""), "opp_id": str(op.get("team", {}).get("id")),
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
        self.last_ids[(home, away)] = (lg, str(th["id"]), str(ta["id"]))
        mk = lambda t, ms: TeamInfo(t["name"], t["rank"], t["n"], t["played"], t["gf"], t["ga"], t["points"],
                                    [(m["gf"], m["ga"]) for m in ms[:20]])
        return mk(th, res["home"]), mk(ta, res["away"]), h2h, lg

    @staticmethod
    def pair(home, away, cs):
        """(compétiteur domicile, compétiteur extérieur) d'un match ESPN, ou (None, None)."""
        if len(cs) != 2:
            return None, None
        names = {c.get("team", {}).get("displayName") or c.get("team", {}).get("name"): c for c in cs}
        for c in cs:     # noms courts / abréviations aussi
            t = c.get("team", {})
            for k in ("shortDisplayName", "name", "location", "abbreviation"):
                if t.get(k):
                    names.setdefault(t[k], c)
        ch, ca = best_match(home, names), best_match(away, names)
        if ch and ca and ch is not ca:
            return ch, ca
        if ch and not ca and best_match(home, names, cutoff=0.8):
            return ch, next(c for c in cs if c is not ch)
        if ca and not ch and best_match(away, names, cutoff=0.8):
            return next(c for c in cs if c is not ca), ca
        return None, None

    def names_on(self, lg, date_iso):
        day = dt.datetime.fromisoformat(date_iso.replace("Z", "+00:00")).strftime("%Y%m%d")
        data = self.get(f"/site/v2/sports/soccer/{lg}/scoreboard?dates={day}", ttl_hours=0.1) or {}
        out = []
        for ev in data.get("events", []):
            cs = ((ev.get("competitions") or [{}])[0]).get("competitors") or []
            out.append(" – ".join((c.get("team") or {}).get("displayName", "?") for c in cs))
        return out

    def _find_event(self, lg, home, away, date_iso):
        day = dt.datetime.fromisoformat(date_iso.replace("Z", "+00:00"))
        for delta in (0, 1, -1):
            d = (day + dt.timedelta(days=delta)).strftime("%Y%m%d")
            data = self.get(f"/site/v2/sports/soccer/{lg}/scoreboard?dates={d}", ttl_hours=0.1)
            for ev in (data or {}).get("events", []):
                comp = (ev.get("competitions") or [{}])[0]
                st = ((comp.get("status") or ev.get("status") or {}).get("type") or {})
                cs = comp.get("competitors") or []
                ch, ca = self.pair(home, away, cs)
                if ch:
                    return ev, st
        return None, None

    # --- JOUEURS ------------------------------------------------------------------
    def match_players(self, lg, event_id):
        """Stats des joueurs d'un match terminé (buts, passes, tirs, tirs cadrés), en cache compact."""
        if not event_id:
            return None
        pdir = os.path.join(self.cache_dir, "players")
        os.makedirs(pdir, exist_ok=True)
        fn = os.path.join(pdir, f"{lg}_{event_id}.json")
        if os.path.exists(fn):
            with open(fn, encoding="utf-8") as f:
                return json.load(f)
        if self.budget <= 0:
            return None
        self.budget -= 1
        d = self.get(f"/site/v2/sports/soccer/{lg}/summary?event={event_id}", ttl_hours=0, store=False)
        if not d:
            return None
        comp = ((d.get("header") or {}).get("competitions") or [{}])[0]
        completed = bool(((comp.get("status") or {}).get("type") or {}).get("completed"))
        players, has_stats = {}, False
        num = lambda v: None if v is None else int(float(v))
        for r in d.get("rosters", []) or []:
            tid = str((r.get("team") or {}).get("id"))
            for e in r.get("roster", []) or []:
                a = e.get("athlete") or {}
                name = a.get("displayName") or a.get("fullName")
                if not name:
                    continue
                st = {x.get("name"): x.get("value") for x in e.get("stats", []) or []}
                has_stats = has_stats or bool(st)
                sub = e.get("subbedIn")
                sub = sub.get("didSub") if isinstance(sub, dict) else bool(sub)
                played = bool(e.get("starter")) or bool(sub) or (num(st.get("appearances")) or 0) > 0
                out_for = e.get("subbedOutFor") or {}
                rep_name = ((out_for.get("athlete") or {}).get("displayName")) if isinstance(out_for, dict) else None
                so = e.get("subbedOut")
                so = so.get("didSub") if isinstance(so, dict) else bool(so)
                players[name] = {"team": tid, "played": played, "subbed_out": bool(so or rep_name), "replaced_by": rep_name, "goals": num(st.get("totalGoals")) or 0,
                                 "assists": num(st.get("goalAssists")) or 0,
                                 "shots": num(st.get("totalShots")), "sot": num(st.get("shotsOnTarget"))}
        if not has_stats:       # repli : buteurs et passeurs depuis les faits de match
            for ke in d.get("keyEvents", []) or []:
                if not ke.get("scoringPlay"):
                    continue
                parts = ke.get("participants") or []
                for i, key in ((0, "goals"), (1, "assists")):
                    if len(parts) > i:
                        nm = (parts[i].get("athlete") or {}).get("displayName")
                        if nm:
                            pl = players.setdefault(nm, {"team": "", "played": True, "goals": 0, "assists": 0, "shots": None, "sot": None})
                            pl[key] += 1
        pairs = []                # buts avec leur passeur décisif (faits de match)
        for ke in d.get("keyEvents", []) or []:
            if ke.get("scoringPlay") and "own" not in str((ke.get("type") or {}).get("text", "")).lower():
                pp = [(x.get("athlete") or {}).get("displayName") for x in ke.get("participants") or []]
                if pp and pp[0]:
                    pairs.append([pp[0], pp[1] if len(pp) > 1 else None])
        out = {"completed": completed, "players": players, "pairs": pairs}
        if completed and players:
            with open(fn, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False)
        return out

    def team_games(self, lg, team_id, opp_id, n=10):
        """Derniers matchs de l'équipe (+ jusqu'à 3 anciennes confrontations) avec les stats joueurs."""
        key = (lg, team_id, opp_id)
        if key in self._games:
            return self._games[key]
        ms = self.team_matches(lg, team_id)
        pick = ms[:n] + [m for m in ms[n:] if m["opp_id"] == str(opp_id)][:3]
        games = []
        for i, m in enumerate(pick):
            pl = self.match_players(lg, m.get("id"))
            if pl and pl.get("completed"):
                games.append({"recent": i < n, "opp": m["opp_id"], "players": pl["players"]})
        self._games[key] = games
        return games

    def player_model(self, competition, home, away, player, stat, kmin, xg=None, avg=None):
        """Probabilité qu'un joueur atteigne kmin (buts / buts+passes / tirs / tirs cadrés), selon sa forme."""
        ids = self.last_ids.get((home, away))
        if not ids:
            return None
        lg, hid, aid = ids
        for side, tid, oid in (("home", hid, aid), ("away", aid, hid)):
            games = self.team_games(lg, tid, oid)
            names = {nm: nm for g in games for nm, pl in g["players"].items() if not pl["team"] or pl["team"] == tid}
            hit = best_match(player, names, cutoff=0.8)
            if hit:
                break
        else:
            return None
        def val(pl):
            if stat == "goals": return pl["goals"]
            if stat == "ga": return pl["goals"] + pl["assists"]
            return pl.get(stat)
        rec = [val(g["players"][hit]) for g in games if g["recent"] and hit in g["players"] and g["players"][hit]["played"]]
        rec = [v for v in rec if v is not None]
        if len(rec) < 3:
            return None
        r5 = rec[:5]
        rate = 0.6 * sum(r5) / len(r5) + 0.4 * sum(rec) / len(rec)
        h = [val(g["players"][hit]) for g in games if g["opp"] == oid and hit in g["players"] and g["players"][hit]["played"]]
        h = [v for v in h if v is not None]
        if len(h) >= 2:
            rate = 0.8 * rate + 0.2 * sum(h) / len(h)
        if xg and avg:          # le match du jour est-il plus ou moins offensif que d'habitude pour son équipe ?
            i = 0 if side == "home" else 1
            if avg[i]:
                rate *= max(0.6, min(1.6, xg[i] / avg[i]))
        lam = max(0.01, rate)
        p = 1 - sum(math.exp(-lam) * lam ** j / math.factorial(j) for j in range(kmin))
        unit = {"goals": "but(s)", "ga": "but(s)/passe(s) déc.", "shots": "tirs", "sot": "tirs cadrés"}[stat]
        note = f"{hit} : {sum(rec)} {unit} sur {len(rec)} matchs joués (5 derniers : {sum(r5)})"
        if len(h) >= 2:
            note += f" · contre cet adversaire : {sum(h)} en {len(h)}"
        return {"p": p, "lam": lam, "n": len(rec), "note": note, "side": side, "name": hit}

    def player_result(self, competition, home, away, date_iso, players):
        """Stats des joueurs demandés (None s'il n'a pas joué / introuvable) + leurs remplaçants."""
        lg = league_code(competition)
        if not lg:
            return None
        ev, st = self._find_event(lg, home, away, date_iso)
        if not ev:
            return None
        if not st.get("completed"):
            return {"pending": True}
        pl = self.match_players(lg, str(ev.get("id")))
        if not pl:
            return None
        allp = pl["players"]
        names = {n: n for n in allp}
        out, reps, hits = [], [], []
        for want in ([players] if isinstance(players, str) else players):
            hit = best_match(want, names, cutoff=0.8)
            hits.append(hit)
            p = allp[hit] if hit and allp[hit]["played"] else None
            out.append(p)
            r = p and p.get("replaced_by") and best_match(p["replaced_by"], names, cutoff=0.8)
            reps.append(allp[r] if r else None)
        pair_hit = False
        if len(hits) == 2 and all(hits):
            for sc, asst in pl.get("pairs", []):
                if sc and asst and best_match(sc, {hits[0]: 1}, cutoff=0.8) and best_match(asst, {hits[1]: 1}, cutoff=0.8):
                    pair_hit = True
        return {"players": out, "replacements": reps, "pair_hit": pair_hit}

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
                ch, ca = self.pair(home, away, cs)
                if ch:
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
