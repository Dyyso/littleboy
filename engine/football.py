"""
Modèle foot : buts attendus (Poisson) à partir des stats de la saison,
ajustés par la forme récente et les confrontations directes,
puis mélangés avec la probabilité implicite des cotes Betclic.
"""
import math

MAXG = 10


def pois(l, k):
    return math.exp(-l) * l ** k / math.factorial(k)


def score_matrix(lh, la):
    ph = [pois(lh, i) for i in range(MAXG + 1)]
    pa = [pois(la, j) for j in range(MAXG + 1)]
    m = [[ph[i] * pa[j] for j in range(MAXG + 1)] for i in range(MAXG + 1)]
    # léger ajustement des petits scores (Dixon-Coles simplifié, rho = -0.08)
    rho = -0.08
    m[0][0] *= 1 - lh * la * rho
    m[0][1] *= 1 + lh * rho
    m[1][0] *= 1 + la * rho
    m[1][1] *= 1 - rho
    s = sum(map(sum, m))
    return [[x / s for x in row] for row in m]


def prob(cond, mat):
    p = 0.0
    for i in range(MAXG + 1):
        for j in range(MAXG + 1):
            k = cond["k"]
            if k == "diff":
                d = i - j if cond["side"] == "home" else j - i
                ok = (cond.get("min") is None or d >= cond["min"]) and (cond.get("max") is None or d <= cond["max"])
            elif k == "total":
                ok = (i + j > cond["over"]) if "over" in cond else (i + j < cond["under"])
            elif k == "btts":
                ok = (i > 0 and j > 0) == cond["yes"]
            else:
                ok = False
            if ok:
                p += mat[i][j]
    return p


# ----------------------------------------------------------------------------
def form_points(results):
    """results : liste [(buts_pour, buts_contre)] du plus récent au plus ancien."""
    return sum(3 if gf > ga else 1 if gf == ga else 0 for gf, ga in results)


def losing_streak(results):
    n = 0
    for gf, ga in results:
        if gf < ga:
            n += 1
        else:
            break
    return n


def avg_defeat_margin(results):
    m = [ga - gf for gf, ga in results if ga > gf]
    return sum(m) / len(m) if m else 0.0


class TeamInfo:
    def __init__(self, name, rank=None, n_teams=None, played=0, gf=0, ga=0, points=0, recent=None):
        self.name, self.rank, self.n_teams = name, rank, n_teams
        self.played, self.gf, self.ga, self.points = played, gf, ga, points
        self.recent = recent or []          # [(gf, ga)] récents, le plus récent d'abord
        self.real_scores = True             # False si seuls V/N/D sont connus (forme Betclic)

    @property
    def known(self):
        return self.played >= 3

    @property
    def ppg(self):
        return self.points / self.played if self.played else 1.3

    @property
    def relative_rank(self):            # 0 = 1er, 1 = dernier
        if not self.rank or not self.n_teams:
            return None
        return (self.rank - 1) / max(1, self.n_teams - 1)


def expected_goals(home: TeamInfo, away: TeamInfo, league_avg=1.35, h2h=None):
    if not (home.known and away.known):
        return None
    att_h = (home.gf / home.played) / league_avg
    def_h = (home.ga / home.played) / league_avg
    att_a = (away.gf / away.played) / league_avg
    def_a = (away.ga / away.played) / league_avg
    # régression vers la moyenne (petits échantillons)
    w = min(1.0, (home.played + away.played) / 30)
    att_h, def_h, att_a, def_a = [1 + (x - 1) * (0.6 + 0.4 * w) for x in (att_h, def_h, att_a, def_a)]
    lh = league_avg * att_h * def_a * 1.12
    la = league_avg * att_a * def_h * 0.90
    # forme sur les 5 derniers matchs comparée à la moyenne de la saison
    for side in ("h", "a"):
        t = home if side == "h" else away
        if len(t.recent) >= 3:
            fppg = form_points(t.recent[:5]) / min(5, len(t.recent))
            f = 1 + 0.10 * (fppg - t.ppg)
            if side == "h":
                lh *= f; la /= f ** 0.5
            else:
                la *= f; lh /= f ** 0.5
    # confrontations directes : écart moyen (du point de vue de l'équipe à domicile)
    if h2h:
        d = sum(x for x in h2h[:6]) / len(h2h[:6])
        adj = max(-0.25, min(0.25, 0.08 * d))
        lh += adj; la -= adj
    return max(0.15, lh), max(0.15, la)


def market_probs(conds_odds):
    """Probabilités implicites normalisées par groupe de paris exclusifs (marge retirée)."""
    s = sum(1 / o for _, o in conds_odds)
    return [(1 / o) / s for _, o in conds_odds] if s else []
