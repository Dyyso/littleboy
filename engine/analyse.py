"""
Analyse d'un match : probabilité de chaque pari proposé par Betclic.
Applique la logique d'Emmanuel :
  - foot : priorité aux grosses équipes face à une équipe inférieure sur le papier ;
           VN seulement si la grosse équipe est en bonne dynamique ET l'adversaire est
           dans le bas du classement avec une série de défaites ;
           sinon « ne perd pas par plus de N buts » / écarts selon la forme et l'écart moyen.
  - tennis : « gagne au moins un set » du gros joueur (classement, écart, forme, face-à-face,
             défaite récente en 2 sets contre un joueur loin au classement).
"""
import math

from . import football as F
from . import tennis as T
from .markets import parse
from .stats_espn import league_code

LEAGUE_SIZE = {"fra.2": 18, "bel.1": 16, "swe.1": 16, "mar.1": 16, "eng.1": 20, "eng.2": 24, "esp.1": 20, "ita.1": 20, "ger.1": 18, "fra.1": 18, "ned.1": 18,
               "por.1": 18, "tur.1": 19, "ksa.1": 18, "jpn.1": 20, "kor.1": 12, "chn.1": 16}

THRESH = {"safe": 0.86, "semi": 0.65, "hard": 0.55}
MIN_ODDS = {"safe": 1.02, "semi": 1.15, "hard": 1.30}


def fit_lambdas(p1, px, p2, pover=None):
    """Buts attendus qui reproduisent les probabilités du marché 1N2 (+ plus/moins 2,5)."""
    def err(lh, la):
        m = F.score_matrix(lh, la)
        q1 = F.prob({"k": "diff", "side": "home", "min": 1}, m)
        qx = F.prob({"k": "diff", "side": "home", "min": 0, "max": 0}, m)
        e = (q1 - p1) ** 2 + (qx - px) ** 2 + ((1 - q1 - qx) - p2) ** 2
        if pover is not None:
            e += (F.prob({"k": "total", "over": 2.5}, m) - pover) ** 2
        return e
    best = (9, 1.3, 1.1)
    for lh in [x / 10 for x in range(2, 41, 2)]:
        for la in [x / 10 for x in range(2, 41, 2)]:
            e = err(lh, la)
            if e < best[0]:
                best = (e, lh, la)
    _, bh, ba = best
    for lh in [bh + x / 50 for x in range(-10, 11)]:
        for la in [ba + x / 50 for x in range(-10, 11)]:
            if lh > 0.05 and la > 0.05:
                e = err(lh, la)
                if e < best[0]:
                    best = (e, lh, la)
    return best[1], best[2]


def _devig(odds_list):
    s = sum(1 / o for o in odds_list)
    return [(1 / o) / s for o in odds_list]


def canonical(sport, mk, home, away):
    """Certaines listes Betclic nomment le marché principal du nom du match (« Fulham - Bournemouth »)."""
    from .markets import norm
    n = norm(mk.get("name", ""))
    names = [norm(x.get("name", "")) for x in mk.get("selections", [])]
    if norm(home) in n and norm(away) in n:
        if sport == "football" and len(names) == 3 and names[1] in ("nul", "x", "match nul"):
            return "Résultat du match"
        if sport == "tennis" and len(names) == 2:
            return "Vainqueur du match"
    return mk.get("name", "")


def _pair_key(c):
    """Deux issues opposées d'un même pari (Oui/Non, Plus/Moins de X buts)."""
    if c["k"] == "btts":
        return ("btts",)
    if c["k"] == "total":
        return ("total", c.get("over", c.get("under")))
    return None


def _coherent(sels):
    """Écarte les paris dont la cote est incohérente avec l'issue opposée.
    Chez Betclic, 1/cote(Oui) + 1/cote(Non) vaut environ 1,04 à 1,12. Une somme très
    différente signifie qu'une des deux cotes vient d'un autre marché (mi-temps, combiné…)."""
    groups = {}
    for x in sels:
        k = _pair_key(x["cond"])
        if k:
            groups.setdefault(k, []).append(x)
    bad = set()
    for k, xs in groups.items():
        yes = [x for x in xs if (x["cond"].get("yes") is True or "over" in x["cond"])]
        no = [x for x in xs if x not in yes]
        if len(yes) != 1 or len(no) != 1:
            bad.update(id(x) for x in xs)       # plusieurs cotes pour la même issue : on ne sait pas laquelle est la bonne
            continue
        tot = 1 / yes[0]["odds"] + 1 / no[0]["odds"]
        if not (0.99 <= tot <= 1.20):
            bad.update((id(yes[0]), id(no[0])))
    return [x for x in sels if id(x) not in bad]


def analyse_football(ev, stats):
    home, away = ev["home"], ev["away"]
    sels = []
    for mk in ev.get("markets", []):
        for s in mk.get("selections", []):
            try:
                odds = float(s["odds"])
            except (TypeError, ValueError, KeyError):
                continue
            if odds <= 1.0:
                continue
            cond, label = parse("football", canonical("football", mk, home, away), s["name"], home, away)
            if cond:
                sels.append({"cond": cond, "label": label, "odds": odds, "market": mk["name"], "sel": s["name"]})
    sels = _coherent(sels)
    if not sels:
        return None

    # marché 1N2 -> score attendu implicite
    def find(c):
        return next((x["odds"] for x in sels if x["cond"] == c), None)
    o1 = find({"k": "diff", "side": "home", "min": 1, "max": None})
    ox = find({"k": "diff", "side": "home", "min": 0, "max": 0})
    o2 = find({"k": "diff", "side": "away", "min": 1, "max": None})
    oo = find({"k": "total", "over": 2.5}); ou = find({"k": "total", "under": 2.5})
    if not (o1 and ox and o2):
        return None
    p1, px, p2 = _devig([o1, ox, o2])
    pover = _devig([oo, ou])[0] if oo and ou else None
    mlh, mla = fit_lambdas(p1, px, p2, pover)
    market_m = F.score_matrix(mlh, mla)

    # modèle statistique
    th = ta = None; h2h = None; status = "cotes seules"
    if stats:
        try:
            th, ta, h2h, status = stats.football_context(ev.get("competition", ""), home, away)
        except Exception as e:     # une source en panne ne bloque pas l'analyse
            status = f"stats indisponibles ({e})"
    # classement et forme affichés par Betclic : utilisés si la source de stats ne répond pas
    bi = ev.get("info") or {}
    if not (th and ta) and bi.get("home_rank") and bi.get("away_rank"):
        n = LEAGUE_SIZE.get(league_code(ev.get("competition", "")) or "", 20)
        conv = lambda f: [tuple(x) for x in reversed(f or [])]      # Betclic : du plus ancien au plus récent
        th = F.TeamInfo(home, bi["home_rank"], n, recent=conv(bi.get("home_form")))
        ta = F.TeamInfo(away, bi["away_rank"], n, recent=conv(bi.get("away_form")))
        th.real_scores = ta.real_scores = False
        status = "classement Betclic + cotes"
    xg = F.expected_goals(th, ta, h2h=h2h) if th and ta else None
    if xg:
        w = 0.45 if (len(th.recent) >= 5 and len(ta.recent) >= 5) else 0.30
        model_m = F.score_matrix(*xg)
        mat = [[w * model_m[i][j] + (1 - w) * market_m[i][j] for j in range(F.MAXG + 1)] for i in range(F.MAXG + 1)]
        status = "stats + cotes"
    else:
        w = 0.0
        mat = market_m

    pw = {"home": F.prob({"k": "diff", "side": "home", "min": 1}, mat),
          "away": F.prob({"k": "diff", "side": "away", "min": 1}, mat)}
    big = "home" if pw["home"] >= pw["away"] else "away"
    small = "away" if big == "home" else "home"
    tb, ts = (th, ta) if big == "home" else (ta, th)

    # --- critères « grosse équipe » -------------------------------------------------
    info = {"big": ev[big], "small": ev[small], "status": status, "weight_stats": w,
            "xg": [round(mlh, 2), round(mla, 2)] if not xg else [round(x, 2) for x in xg]}
    big_ok, vn_ok = pw[big] >= 0.55, False
    if tb and ts and tb.relative_rank is not None and ts.relative_rank is not None:
        big_ok = big_ok and tb.relative_rank <= 0.35 and (ts.rank - tb.rank) >= 5
        good_form = F.form_points(tb.recent[:5]) >= 10
        opp_low = ts.relative_rank >= 0.6
        opp_bad = F.losing_streak(ts.recent) >= 2 or sum(1 for gf, ga in ts.recent[:4] if gf < ga) >= 3
        vn_ok = big_ok and good_form and opp_low and opp_bad
        info.update({"rank_big": tb.rank, "rank_small": ts.rank, "teams": tb.n_teams,
                     "form_big": F.form_points(tb.recent[:5]), "form_small": F.form_points(ts.recent[:5]),
                     "streak_small": F.losing_streak(ts.recent),
                     "avg_defeat_small": round(F.avg_defeat_margin(ts.recent), 2) if ts.real_scores else None,
                     "h2h": h2h[:6] if h2h else []})
    else:
        vn_ok = big_ok and pw[big] >= 0.68     # pas de classement : on se fie au marché
    info.update({"big_ok": big_ok, "vn_ok": vn_ok})

    team = {"home": th, "away": ta}

    def empirical(c):
        """Ce que disent les derniers résultats des deux équipes (écarts réels), vu du côté du pari."""
        if c["k"] != "diff":
            return None, 0, ""
        ok_n = tot = 0
        notes = []
        for side_t, flip in ((c["side"], 1), ("away" if c["side"] == "home" else "home", -1)):
            t = team.get(side_t)
            if not t or not t.real_scores or len(t.recent) < 6:
                continue
            ds = [flip * (gf - ga) for gf, ga in t.recent[:15]]
            k = sum(1 for d in ds if (c.get("min") is None or d >= c["min"]) and (c.get("max") is None or d <= c["max"]))
            ok_n += k; tot += len(ds)
            notes.append(f"{t.name} {k}/{len(ds)}")
        if not tot:
            return None, 0, ""
        return ok_n / tot, tot, "historique compatible : " + ", ".join(notes)

    out = []
    xgv = (info["xg"][0], info["xg"][1])
    avgv = (th.gf / th.played if th and th.played else None, ta.gf / ta.played if ta and ta.played else None)
    for s in sels:
        c = s["cond"]
        if c["k"] in ("player", "players_any", "players_all", "players_sum", "scorer_assist"):
            # pari joueur(s) : prix Betclic (marge retirée) ajusté par la forme des joueurs
            p_mk = min(0.97, (1 / s["odds"]) / 1.08)
            names = c.get("players") or [c["player"]]
            models = []
            if stats and hasattr(stats, "player_model"):
                for nm in names:
                    try:
                        models.append(stats.player_model(ev.get("competition", ""), home, away, nm, c["stat"], c["min"], xgv, avgv))
                    except Exception:
                        models.append(None)
            r = None
            if c["k"] == "scorer_assist":
                models = []                       # pas de modèle fiable : prix Betclic seul
            if models and all(models):
                ps = [x["p"] for x in models]
                if c["k"] == "players_any":
                    pm = 1 - math.prod(1 - x for x in ps)
                elif c["k"] == "players_all":
                    pm = math.prod(ps)
                elif c["k"] == "players_sum":
                    lam = sum(x["lam"] for x in models)
                    pm = 1 - sum(math.exp(-lam) * lam ** j / math.factorial(j) for j in range(c["min"]))
                else:
                    pm = ps[0]
                    if c.get("sub"):          # le remplaçant peut aussi marquer
                        pm = 1 - (1 - pm) * (1 - 0.25 * pm)
                r = {"p": pm, "n": min(x["n"] for x in models), "note": " · ".join(x["note"] for x in models)}
            w = 0.0 if not r else (0.40 if r["n"] >= 6 else 0.25)
            p = w * (r["p"] if r else 0) + (1 - w) * p_mk
            if p - 1 / s["odds"] > 0.30:
                continue
            cats = (["semi"] if p >= 0.80 else []) + ["hard"]
            out.append({**s, "p": round(p, 4), "kind": "player", "cats": cats,
                        "note": r["note"] if r else "", "p_market": round(p_mk, 4)})
            continue
        p = F.prob(c, mat)
        pe, n_e, note = empirical(c)
        if pe is not None:            # mélange modèle / historique (plus de matchs = plus de poids)
            p = (15 * p + n_e * pe) / (15 + n_e)
        # garde-fou : une « affaire » énorme signifie presque toujours un pari mal lu
        if p - 1 / s["odds"] > 0.15:
            continue
        kind = "other"
        if c["k"] == "diff":
            if c["side"] == big and c.get("min") == 0 and c.get("max") is None:
                kind = "vn"
            elif c["side"] == big and c.get("min") is not None and c["min"] < 0 and c.get("max") is None:
                kind = "big_not_lose_by"
            elif c["side"] == small and c.get("max") is not None and c["max"] <= -1:
                kind = "small_margin"          # « la petite équipe perd par X buts »
            elif c["side"] == small and c.get("min") is not None and c["min"] <= -1 and c.get("max") is None:
                kind = "small_cap"             # « la petite équipe ne perd pas ou perd de N buts ou moins »
            elif c["side"] == small:
                kind = "small_bet"             # victoire / nul / VN de la petite équipe
            elif c["side"] == big and c.get("min", 0) >= 1:
                kind = "big_win"
        cats = []
        # Safe : écarts plafonnés (quel que soit l'écart au classement, si l'historique suit),
        # VN de la grosse équipe seulement dans les bonnes conditions
        if kind in ("big_not_lose_by", "small_cap") and (pe is None or pe >= 0.85):
            cats.append("safe")
        elif big_ok and (kind == "small_margin" or (kind == "vn" and vn_ok)):
            cats.append("safe")
        if kind != "other" or c["k"] in ("total", "btts"):
            cats += ["semi", "hard"]
        out.append({**s, "p": round(p, 4), "kind": kind, "cats": cats, "note": note,
                    "p_market": round(F.prob(c, market_m), 4)})
    return {"selections": out, "info": info}


def analyse_tennis(ev, stats, today):
    home, away = ev["home"], ev["away"]
    sels = []
    for mk in ev.get("markets", []):
        for s in mk.get("selections", []):
            try:
                odds = float(s["odds"])
            except (TypeError, ValueError, KeyError):
                continue
            cond, label = parse("tennis", canonical("tennis", mk, home, away), s["name"], home, away)
            if cond and odds > 1.0:
                sels.append({"cond": cond, "label": label, "odds": odds, "market": mk["name"], "sel": s["name"]})
    wh = next((x["odds"] for x in sels if x["cond"] == {"k": "win", "side": "home"}), None)
    wa = next((x["odds"] for x in sels if x["cond"] == {"k": "win", "side": "away"}), None)
    if not (wh and wa):
        return None
    pm = _devig([wh, wa])[0]
    a = b = h2h = None; status = "cotes seules"
    if stats:
        try:
            a, b, h2h, status = stats.tennis_context(ev.get("competition", ""), home, away, today)
        except Exception as e:
            status = f"stats indisponibles ({e})"
    bi = ev.get("info") or {}
    if not (a and b and a.rank and b.rank) and bi.get("home_rank") and bi.get("away_rank"):
        fm = lambda f: [{"won": x[0] > x[1], "opp_rank": None, "straight": False, "days_ago": 15} for x in reversed(f or [])]
        a = T.PlayerInfo(home, bi["home_rank"], fm(bi.get("home_form")))
        b = T.PlayerInfo(away, bi["away_rank"], fm(bi.get("away_form")))
        status = "classement Betclic + cotes"
    pmod = T.model_win_prob(a, b, h2h) if a and b else None
    # le marché connaît le niveau réel (titres, surface…) mieux qu'un simple écart de classement :
    # le modèle ne fait qu'ajuster (forme récente, face-à-face, défaite surprise)
    w = 0.25 if pmod is not None else 0.0
    p_home = w * (pmod or 0) + (1 - w) * pm
    tour = "atp" if "atp" in (ev.get("competition", "").lower()) else "wta"
    bo = T.best_of(ev.get("competition", ""), tour)
    pwin = {"home": p_home, "away": 1 - p_home}
    big = "home" if p_home >= 0.5 else "away"
    pb, ps = (a, b) if big == "home" else (b, a)
    info = {"big": ev[big], "small": ev["away" if big == "home" else "home"], "status": status if pmod is None else "stats + cotes",
            "best_of": bo, "weight_stats": w}
    big_ok = pwin[big] >= 0.62
    if pb and ps and pb.rank and ps.rank:
        info.update({"rank_big": pb.rank, "rank_small": ps.rank,
                     "form_big": pb.form(), "form_small": ps.form(), "bad_loss_big": pb.bad_loss(),
                     "h2h": h2h[:5] if h2h else []})
        big_ok = big_ok and (ps.rank >= pb.rank * 1.8 or ps.rank - pb.rank >= 25 or pwin[big] >= 0.85) \
            and not pb.bad_loss()
    info["big_ok"] = big_ok
    out = []
    for s in sels:
        c = s["cond"]
        pmk = T.prob_cond(c, pm, bo)
        # mélange : modèle en sets + prix Betclic de CE pari (marge retirée)
        p = 0.5 * T.prob_cond(c, p_home, bo) + 0.5 * min(0.99, (1 / s["odds"]) / 1.05)
        if p - 1 / s["odds"] > 0.30:
            continue
        side = c.get("side")
        at_least_one = c["k"] == "sets_min" or (c["k"] == "sets_hcp" and c["h"] > 0)
        kind = "set" if at_least_one else c["k"]
        cats = []
        if side == big and big_ok and at_least_one:
            cats.append("safe")                       # « le gros joueur gagne au moins un set »
        elif side == big and big_ok and c["k"] == "win" and p >= 0.88:
            cats.append("safe")                       # victoire quasi certaine (ex. Alcaraz à 1,03)
        if side == big or c["k"] == "both_sets":
            cats += ["semi", "hard"]
        else:
            cats += ["hard"]
        out.append({**s, "p": round(p, 4), "kind": kind, "cats": cats, "p_market": round(pmk, 4)})
    return {"selections": out, "info": info}


def best_pick(analysis, cat):
    """Pari le plus éloigné de 1,01 qui reste au-dessus du seuil de sûreté de la catégorie."""
    ok = [s for s in analysis["selections"]
          if cat in s["cats"] and s["p"] >= THRESH[cat] and s["odds"] >= MIN_ODDS[cat]]
    if not ok:
        return None
    if cat == "safe":
        return max(ok, key=lambda s: (s["odds"], s["p"]))
    if cat == "semi":
        return max(ok, key=lambda s: s["odds"] * s["p"] ** 2)
    return max(ok, key=lambda s: s["odds"] * s["p"])
