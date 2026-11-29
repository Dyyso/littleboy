"""
Composition des coupons — AUCUNE limite de nombre de matchs :
  Safe      : tous les paris qui passent le seuil de sûreté
  Semi-safe : le Safe, avec certains paris montés d'un cran (↑) + tous les paris semi-safe d'autres matchs (+)
  Hard      : le Semi-safe, avec des paris plus ambitieux (↑) + tous les paris hard d'autres matchs (+)
  Long safe : tous les paris les plus sûrs de la semaine
  Gros coups: les 5 paris à bonne cote ayant le plus de chances de passer
"""
import math

# probabilité minimale d'un pari AJOUTÉ (match absent de la catégorie inférieure)
ADD_MIN_P = {"safe": 0.86, "semi": 0.82, "hard": 0.70}
# probabilité minimale d'un pari MODIFIÉ (match déjà présent, pari plus ambitieux)
UP_MIN_P = {"semi": 0.75, "hard": 0.60}


def combine(legs):
    o = math.prod(l["odds"] for l in legs) if legs else 1.0
    p = math.prod(l["p"] for l in legs) if legs else 1.0
    return round(o, 2), round(p, 4)


def _coupon(cat, legs, **extra):
    if not legs:
        return None
    legs = sorted(legs, key=lambda x: x["start"])
    o, p = combine(legs)
    return {"cat": cat, "legs": legs, "odds": o, "p": p, **extra}


def build(cat, picks):
    """Toutes les sélections retenues pour la catégorie (un pari par match)."""
    return _coupon(cat, [x for x in picks if x["p"] >= ADD_MIN_P[cat]])


def evolve(cat, base, picks):
    if not base or not base.get("legs"):
        return build(cat, picks)
    by_ev = {x["event_id"]: x for x in picks}
    legs = []
    for l in base["legs"]:
        l = {k: v for k, v in l.items() if k != "prev"}
        u = by_ev.get(l["event_id"])
        if u and u["label"] != l["label"] and u["odds"] > l["odds"] + 0.02 and u["p"] >= UP_MIN_P[cat]:
            legs.append(dict(u, evo="modifié", prev=l["label"]))
        else:
            legs.append(dict(l, evo="repris"))
    used = {l["event_id"] for l in legs}
    legs += [dict(x, evo="ajouté") for x in picks if x["event_id"] not in used and x["p"] >= ADD_MIN_P[cat]]
    c = _coupon(cat, legs, based_on=base.get("id"))
    if c and c["odds"] <= base["odds"] + 0.05:
        return None
    return c


def long_safe(picks):
    return _coupon("long", [x for x in picks if x["p"] >= 0.88])


def big_shots(candidates, n=5):
    """Gros coups : cote ≥ 1,80, triés par chance de passer (la valeur départage)."""
    pool = [x for x in candidates if x["odds"] >= 1.80 and x["p"] >= 0.50 and x["p"] * x["odds"] >= 1.0]
    pool.sort(key=lambda x: -(x["p"] + 0.15 * max(0, x["p"] - x.get("p_market", x["p"]))))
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
