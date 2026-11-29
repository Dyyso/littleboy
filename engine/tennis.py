"""
Modèle tennis : probabilité de victoire à partir du classement, de la forme récente
et des confrontations directes ; conversion en probabilité de gagner au moins un set.
"""
import math

SLAMS = ("australian open", "open d'australie", "roland", "french open", "wimbledon", "us open")


def best_of(tournament: str, tour: str) -> int:
    t = (tournament or "").lower()
    return 5 if tour == "atp" and any(s in t for s in SLAMS) else 3


def p_from_ranks(r1, r2, k=0.85):
    """Probabilité que le joueur classé r1 batte le joueur classé r2."""
    r1, r2 = max(1, r1 or 400), max(1, r2 or 400)
    return 1 / (1 + math.exp(-k * (math.log(r2) - math.log(r1))))


def set_prob_from_match(p, bo=3):
    """Inverse : probabilité de gagner un set (s) donnant la probabilité de match p."""
    def match(s):
        if bo == 3:
            return s * s * (3 - 2 * s)
        return s ** 3 * (1 + 3 * (1 - s) + 6 * (1 - s) ** 2)
    lo, hi = 0.0, 1.0
    for _ in range(50):
        mid = (lo + hi) / 2
        if match(mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def p_at_least_one_set(p_match, bo=3):
    s = set_prob_from_match(p_match, bo)
    return 1 - (1 - s) ** (2 if bo == 3 else 3)


class PlayerInfo:
    def __init__(self, name, rank=None, recent=None):
        self.name, self.rank = name, rank
        # recent : [{"won": bool, "opp_rank": int|None, "straight": bool, "days_ago": int}] le plus récent d'abord
        self.recent = recent or []

    def form(self):
        r = self.recent[:10]
        return sum(1 for x in r if x["won"]) / len(r) if r else None

    def bad_loss(self):
        """Défaite récente (30 j) en 2 sets secs contre un joueur beaucoup moins bien classé."""
        for x in self.recent[:8]:
            if not x["won"] and x.get("straight") and x.get("days_ago", 99) <= 30 and self.rank and x.get("opp_rank"):
                if x["opp_rank"] >= max(self.rank * 2.5, self.rank + 40):
                    return True
        return False


def model_win_prob(a: PlayerInfo, b: PlayerInfo, h2h=None):
    """Probabilité que a batte b (None si classements inconnus)."""
    if not (a.rank and b.rank):
        return None
    p = p_from_ranks(a.rank, b.rank)
    fa, fb = a.form(), b.form()
    if fa is not None and fb is not None:
        p += 0.12 * (fa - fb)
    if a.bad_loss():
        p -= 0.05
    if b.bad_loss():
        p += 0.05
    if h2h:   # h2h : liste de True/False (a a gagné), le plus récent d'abord
        last = h2h[:5]
        p += 0.06 * ((sum(last) / len(last)) - 0.5) * 2
    return min(0.97, max(0.03, p))
