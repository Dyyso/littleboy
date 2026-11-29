"""
Composition des coupons : safe / semi-safe / hard (quotidiens), long safe (hebdomadaire),
gros coups (week-end et jours chargés).
"""
import math

TARGET = {   # cote totale visée, nombre max de matchs, probabilité combinée minimale
    "safe": {"odds": (1.5, 2.8), "max_legs": 6, "min_p": 0.45},
    "semi": {"odds": (3.5, 7.0), "max_legs": 6, "min_p": 0.25},
    "hard": {"odds": (9.0, 30.0), "max_legs": 8, "min_p": 0.06},
}


def combine(legs):
    o = math.prod(l["odds"] for l in legs) if legs else 1.0
    p = math.prod(l["p"] for l in legs) if legs else 1.0
    return round(o, 2), round(p, 4)


def build(cat, picks):
    """picks : meilleurs paris de la catégorie, un par match."""
    t = TARGET[cat]
    if cat == "safe":
        order = sorted(picks, key=lambda x: (-x["p"], -x["odds"]))
    elif cat == "semi":
        order = sorted(picks, key=lambda x: -(x["p"] ** 2 * x["odds"]))
    else:
        order = sorted(picks, key=lambda x: -(x["p"] * x["odds"]))
    legs = []
    # au moins un match de tennis si possible (coupon mixte)
    tennis = [x for x in order if x["sport"] == "tennis"]
    foot = [x for x in order if x["sport"] == "football"]
    if tennis and foot:
        order = [tennis[0]] + [x for x in order if x is not tennis[0]]
    for x in order:
        if len(legs) >= t["max_legs"]:
            break
        o, p = combine(legs + [x])
        if p < t["min_p"] or o > t["odds"][1] * 1.15:
            continue
        legs.append(x)
        if o >= t["odds"][0] and (cat != "safe" or len(legs) >= 2):
            break
    o, p = combine(legs)
    if not legs or o < t["odds"][0] * (0.9 if cat == "safe" else 0.7):
        return None
    legs.sort(key=lambda x: x["start"])
    return {"cat": cat, "legs": legs, "odds": o, "p": p}


def long_safe(picks, max_legs=10):
    """Long safe de la semaine : les paris safe les plus sûrs de la fenêtre."""
    best = sorted([x for x in picks if x["p"] >= 0.86], key=lambda x: (-x["p"], -x["odds"]))[:max_legs]
    if len(best) < 3:
        return None
    best.sort(key=lambda x: x["start"])
    o, p = combine(best)
    return {"cat": "long", "legs": best, "odds": o, "p": p}


def big_shots(candidates, n=3):
    """Gros coups : bonne cote, forte chance, idéalement une cote « gonflée » par le bookmaker."""
    pool = [x for x in candidates if x["odds"] >= 1.85 and x["p"] >= 0.50 and x["p"] * x["odds"] >= 1.05]
    pool.sort(key=lambda x: -(x["p"] * x["odds"] + 0.5 * max(0, x["p"] - x.get("p_market", x["p"]))))
    out, seen = [], set()
    for x in pool:
        if x["event_id"] in seen:
            continue
        seen.add(x["event_id"])
        x = dict(x)
        x["surprise"] = x["p"] - x.get("p_market", x["p"]) >= 0.05
        out.append(x)
        if len(out) >= n:
            break
    return out
