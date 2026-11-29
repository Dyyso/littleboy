"""
Traduction des paris Betclic (libellés en français) en conditions vérifiables,
puis évaluation d'une condition sur un score final.

Condition foot  : {"k": "diff", "side": "home"|"away", "min": int|None, "max": int|None}
                  écart = buts(side) - buts(adversaire) ; min/max inclusifs
                  {"k": "total", "over": 2.5} / {"k": "total", "under": 2.5}
                  {"k": "btts", "yes": True|False}
Condition tennis: {"k": "win", "side": ...}
                  {"k": "sets_min", "side": ..., "n": 1}
"""
import math
import re
import unicodedata


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9.+\- ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _side_of(text: str, home: str, away: str):
    t, h, a = norm(text), norm(home), norm(away)
    if h and (h in t or t in h):
        return "home"
    if a and (a in t or t in a):
        return "away"
    # correspondance partielle (premier mot significatif)
    for side, name in (("home", h), ("away", a)):
        for w in name.split():
            if len(w) > 3 and w in t:
                return side
    if re.fullmatch(r"1|domicile", t):
        return "home"
    if re.fullmatch(r"2|exterieur", t):
        return "away"
    return None


def _num(text: str):
    m = re.search(r"([+-]?\d+(?:[.,]\d+)?)", text)
    return float(m.group(1).replace(",", ".")) if m else None


FOOT_MARKETS = ("resultat du match", "1n2", "resultat final", "vainqueur du match", "double chance",
                "les 2 equipes marquent", "les deux equipes marquent", "nombre total de buts",
                "ecart de buts", "handicap")
TENNIS_MARKETS = ("vainqueur du match", "ecart de sets", "les deux joueurs gagnent un set",
                  "les 2 joueurs gagnent un set", "score exact", "resultat en sets", "score en sets",
                  "handicap de sets", "handicap sets", "gagne au moins un set", "nombre de sets")
BAD_WORDS = ("mi-temps", "mi temps", "periode", "minute", "joueur ", "buteur", "corner", "carton", "aces",
             "jeux", "1er set", "2eme set", "3eme set", "set 1", "set 2", "rembourse", "early", "mycombi",
             "remporte le", "tir", "penalty", "qualif")


def market_ok(sport, raw_market, home, away):
    """N'accepte que les marchés « simples » sur le match entier (pas de combinés, pas de stats d'une équipe)."""
    raw = re.sub(r"\(.*?\)", " ", raw_market or "")
    m = norm(raw)
    if "&" in raw or " et " in f" {m} ":
        return False
    if sport == "tennis" and m.startswith("les deux joueurs") and " " in m:
        pass
    elif any(b in m for b in BAD_WORDS):
        return False
    for t in (home, away):           # « Brighton - Nombre total de buts » = buts d'une seule équipe
        k = norm(t)
        if k and k in m:
            return False
    ok = TENNIS_MARKETS if sport == "tennis" else FOOT_MARKETS
    return any(m == x or m.startswith(x + " ") for x in ok)


def parse(sport: str, market: str, sel: str, home: str, away: str):
    """Retourne (condition, libellé lisible) ou (None, None) si le pari n'est pas géré."""
    # Betclic ajoute souvent « (t. rég) » / « (prolongations incluses) » au nom du pari
    market = re.sub(r"\(.*?\)", " ", market or "")
    sel = re.sub(r"(\d),(\d)", r"\1.\2", sel or "")          # 2,5 -> 2.5
    sel = re.sub(r"^\s*\+\s*de\b", "Plus de", sel)              # « + de 1,5 »
    sel = re.sub(r"^\s*-\s*de\b", "Moins de", sel)               # « - de 2,5 »
    if not market_ok(sport, market, home, away):
        return None, None
    m, s = norm(market), norm(sel)
    other = {"home": "away", "away": "home"}
    name = {"home": home, "away": away}

    if sport == "tennis":
        side = _side_of(sel, home, away)
        if "deux joueurs gagnent un set" in m or "2 joueurs gagnent un set" in m:
            if "&" in market or " et " in m:
                return None, None
            if s.startswith("oui"):
                return {"k": "both_sets", "yes": True}, "Les deux joueurs gagnent un set"
            if s.startswith("non"):
                return {"k": "both_sets", "yes": False}, "Un des joueurs ne gagne aucun set"
            return None, None
        if "handicap" in m and "set" in m and side:
            h = _num(re.search(r"\(([^)]*)\)", sel).group(1)) if re.search(r"\(([^)]*)\)", sel) else None
            if h is None or h == int(h):
                return None, None
            if h > 0:
                return {"k": "sets_hcp", "side": side, "h": h}, f"{name[side]} gagne au moins un set (handicap {h:+g})"
            return {"k": "sets_hcp", "side": side, "h": h}, f"{name[side]} gagne sans perdre de set (handicap {h:+g})"
        if "ecart de sets" in m and side:
            # « X gagne de 2 ou + » / « X ne perd pas ou perd de 1 exactement »
            n_ = re.search(r"de (\d+)", s)
            k_ = int(n_.group(1)) if n_ else 1
            if "ne perd pas" in s:
                return {"k": "sets_hcp", "side": side, "h": k_ + 0.5}, \
                       f"{name[side]} gagne au moins un set" if k_ == 1 else f"{name[side]} ne perd pas de plus de {k_} sets"
            if "gagne de" in s:
                return {"k": "sets_hcp", "side": side, "h": -(k_ - 0.5)}, f"{name[side]} gagne avec {k_} sets d'écart ou +"
            return None, None
        sc = re.fullmatch(r"(\d)\s*-\s*(\d)", s)
        if sc and ("score" in m or "exact" in m or "set" in m or "resultat" in m):
            a, b = int(sc.group(1)), int(sc.group(2))   # score vu du joueur 1
            return {"k": "sets_exact", "side": "home", "won": a, "lost": b}, f"{home} – {away} : {a}-{b} en sets"
        if ("score exact" in m or "resultat en sets" in m or "score en sets" in m) and side:
            sc = re.search(r"(\d)\s*-\s*(\d)", s)
            if sc:
                a, b = int(sc.group(1)), int(sc.group(2))
                return {"k": "sets_exact", "side": side, "won": a, "lost": b}, f"{name[side]} {a}-{b} en sets"
            return None, None
        if ("au moins un set" in m or "au moins 1 set" in m or "gagne un set" in m) and side:
            if s.endswith("non") or s == "non":
                return None, None
            return {"k": "sets_min", "side": side, "n": 1}, f"{name[side]} gagne au moins un set"
        if ("au moins un set" in s or "au moins 1 set" in s) and side:
            return {"k": "sets_min", "side": side, "n": 1}, f"{name[side]} gagne au moins un set"
        if (("vainqueur" in m and "set" not in m) or m in ("match", "resultat du match", "face a face")) and side:
            return {"k": "win", "side": side}, f"{name[side]} gagne le match"
        return None, None

    # ---------------- football ----------------
    if m in ("resultat du match", "1n2", "resultat", "vainqueur du match", "resultat final") or "1n2" in m:
        if s in ("nul", "match nul", "x", "n"):
            return {"k": "diff", "side": "home", "min": 0, "max": 0}, "Match nul"
        side = _side_of(sel, home, away)
        if side:
            return {"k": "diff", "side": side, "min": 1, "max": None}, f"Victoire {name[side]}"
        return None, None

    if "double chance" in m:
        if "nul" in s:
            side = _side_of(s.replace("ou nul", "").replace("nul ou", ""), home, away)
            if side:
                return {"k": "diff", "side": side, "min": 0, "max": None}, f"{name[side]} ou nul (VN)"
        else:   # "Arsenal ou Everton" = pas de match nul
            return None, None
        return None, None

    if "deux equipes marquent" in m or "les 2 equipes marquent" in m:
        if s.startswith("oui"):
            return {"k": "btts", "yes": True}, "Les deux équipes marquent"
        if s.startswith("non"):
            return {"k": "btts", "yes": False}, "Les deux équipes ne marquent pas toutes les deux"
        return None, None

    if ("nombre total de buts" in m or m.startswith("total de buts") or "plus moins" in m or "plus/moins" in market.lower()) \
            and "equipe" not in m and "mi-temps" not in m and "mi temps" not in m:
        v = _num(s)
        if v is None or v != int(v) + 0.5:
            return None, None
        if s.startswith("plus"):
            return {"k": "total", "over": v}, f"Plus de {v:g} buts"
        if s.startswith("moins"):
            return {"k": "total", "under": v}, f"Moins de {v:g} buts"
        return None, None

    if "handicap" in m and "mi" not in m:
        side = _side_of(re.sub(r"\(.*?\)", "", sel), home, away)
        h = _num(re.search(r"\(([^)]*)\)", sel).group(1)) if re.search(r"\(([^)]*)\)", sel) else _num(s)
        if s.startswith("nul") or s.startswith("x"):
            # nul avec handicap appliqué à l'équipe à domicile : écart + h == 0
            if h is None or h != int(h):
                return None, None
            return {"k": "diff", "side": "home", "min": int(-h), "max": int(-h)}, f"Nul (handicap {h:+g})"
        if side is None or h is None:
            return None, None
        # gagne avec handicap h : écart + h > 0
        if h == int(h):
            lo = int(-h) + 1
        else:
            lo = math.floor(-h) + 1
        if lo <= 0:
            txt = f"{name[side]} ne perd pas par plus de {-lo} but{'s' if -lo > 1 else ''}" if lo < 0 else f"{name[side]} ou nul (VN)"
        else:
            txt = f"{name[side]} gagne par {lo} but{'s' if lo > 1 else ''} ou plus"
        return {"k": "diff", "side": side, "min": lo, "max": None}, txt

    if m.startswith("ecart de buts"):
        # Libellés Betclic : « X gagne de 2 buts ou + », « X gagne de 2 buts exactement »,
        # « X ne perd pas ou perd de 3 buts ou - », « X ne perd pas ou perd de 1 but exactement »
        side = _side_of(re.split(r" gagne| ne perd", sel)[0], home, away)
        nm = re.search(r"de (\d+) but", s)
        if side and nm:
            n = int(nm.group(1))
            if "ne perd pas" in s:
                if "exactement" in s and n != 1:
                    return None, None
                return ({"k": "diff", "side": side, "min": -n, "max": None},
                        f"{name[side]} ne perd pas ou perd de {n} but{'s' if n > 1 else ''} ou moins")
            if "gagne de" in s:
                if "exactement" in s:
                    return {"k": "diff", "side": side, "min": n, "max": n}, f"{name[side]} gagne de {n} but{'s' if n > 1 else ''} exactement"
                if "ou +" in sel or "ou plus" in s:
                    return {"k": "diff", "side": side, "min": n, "max": None}, f"{name[side]} gagne de {n} buts ou +"
        if "nul" in s and not side:
            return {"k": "diff", "side": "home", "min": 0, "max": 0}, "Match nul"

    if "ecart" in m:   # autres formulations
        side = _side_of(sel, home, away)
        if side is None:
            if "nul" in s:
                return {"k": "diff", "side": "home", "min": 0, "max": 0}, "Match nul"
            return None, None
        nums = [int(x) for x in re.findall(r"\d+", s)]
        if not nums:
            return None, None
        losing = "perd" in s or "defaite" in s
        if "ou plus" in s or "+" in s or "et plus" in s:
            lo, hi = nums[0], None
        elif "ou moins" in s or "maximum" in s or "max" in s or "au plus" in s:
            lo, hi = 1, nums[0]
        elif len(nums) >= 2:
            lo, hi = nums[0], nums[1]
        else:
            lo, hi = nums[0], nums[0]
        if losing:   # « X perd par 1 à 2 buts » -> écart de X entre -hi et -lo
            cond = {"k": "diff", "side": side, "min": -hi if hi is not None else None, "max": -lo}
            txt = f"{name[side]} perd par {lo}" + (f" à {hi}" if hi and hi != lo else ("+" if hi is None else "")) + " but(s)"
        else:
            cond = {"k": "diff", "side": side, "min": lo, "max": hi}
            txt = f"{name[side]} gagne par {lo}" + (f" à {hi}" if hi and hi != lo else ("+" if hi is None else "")) + " but(s)"
        return cond, txt

    return None, None


# ----------------------------------------------------------------------------
def settle(cond: dict, result: dict):
    """result foot : {"home": int, "away": int}
       result tennis : {"sets": [[6,4],[3,6],...]}  (jeux home, away par set), "winner": "home"/"away"
       Retourne True / False / None (non déterminable)."""
    k = cond["k"]
    if k in ("diff", "total", "btts"):
        if result.get("home") is None or result.get("away") is None:
            return None
        h, a = result["home"], result["away"]
        if k == "diff":
            d = (h - a) if cond["side"] == "home" else (a - h)
            if cond.get("min") is not None and d < cond["min"]:
                return False
            if cond.get("max") is not None and d > cond["max"]:
                return False
            return True
        if k == "total":
            t = h + a
            return t > cond["over"] if "over" in cond else t < cond["under"]
        if k == "btts":
            return (h > 0 and a > 0) == cond["yes"]
    if k in ("both_sets", "sets_hcp", "sets_exact"):
        sets = result.get("sets")
        if result.get("retired") or not sets:
            return None
        wh = sum(1 for a, b in sets if a > b); wa = len(sets) - wh
        if k == "both_sets":
            return (wh >= 1 and wa >= 1) == cond["yes"]
        me, op = (wh, wa) if cond["side"] == "home" else (wa, wh)
        if k == "sets_hcp":
            return me + cond["h"] > op
        return me == cond["won"] and op == cond["lost"]
    if k in ("win", "sets_min"):
        if result.get("retired"):
            return None
        if k == "win":
            return result.get("winner") == cond["side"] if result.get("winner") else None
        sets = result.get("sets")
        if not sets:
            return None
        i = 0 if cond["side"] == "home" else 1
        won = sum(1 for st in sets if st[i] > st[1 - i])
        return won >= cond["n"]
    return None
