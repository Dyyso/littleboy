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
    full = raw_market or ""
    # « (t. rég) » = temps réglementaire : seule parenthèse acceptée. Les autres (« (1ère MT) »…)
    # désignent une variante du marché et sont vérifiées avec le reste du titre.
    raw = re.sub(r"\(\s*t\.?\s*r[ée]g\.?\s*\)", " ", full, flags=re.I)
    if "(" in raw and sport == "football":
        return False
    raw = re.sub(r"\(.*?\)", " ", raw)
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
    if sport == "tennis":
        return any(m == x or m.startswith(x + " ") for x in TENNIS_MARKETS)
    # foot : titre exact (« Les 2 équipes marquent ou + de 2,5 buts » n'est PAS « Les 2 équipes marquent »)
    if m in FOOT_MARKETS:
        return True
    return any(m.startswith(x + " ") for x in ("ecart de buts", "handicap")) and " ou " not in f" {m} "


PLAYER_KINDS = ("player", "players_any", "players_all", "players_sum", "scorer_assist")


def _players(sel):
    sel = re.sub(r"\((?:b|p|buteur|passeur)\)", "", sel or "", flags=re.I)
    return [x.strip() for x in re.split(r"\s*(?:/|&|\bet\b|,)\s*", sel) if x.strip()]


def _okname(x):
    return x and len(x) >= 3 and not re.search(r"\d", x) and norm(x) not in ("oui", "non", "aucun", "pas de buteur", "nul")


def parse_player(market, sel):
    """Paris joueurs : buteur, buteur ou son remplaçant, double chance buteur / décisif,
    duos et trios de buteurs, joueur décisif, tirs et tirs cadrés du joueur."""
    raw = market or ""
    m = norm(re.sub(r"\(.*?\)", " ", raw))
    if any(x in m for x in ("premier", "dernier", "interieur", "exterieur", "tete", "mi-temps", "mi temps",
                            "coup franc", "penalty", "hors de la surface")):
        return None, None
    combo = any(x in m for x in ("double chance", "triple chance", "duo", "trio", "multichance",
                                 "deux joueurs", "2 joueurs", "trois joueurs", "3 joueurs", "son passeur"))
    if not combo and ("&" in raw or " et " in f" {m} "):
        return None, None           # combinés « vainqueur & buteur », etc.
    parts = re.split(r"\s+[–—]\s+", sel or "")
    who, rest = parts[0].strip(), norm(" ".join(parts[1:]))
    decisive = "decisif" in m or "passeur" in m

    if combo:                         # plusieurs joueurs dans la sélection
        names = _players(who)
        if len(names) < 2 or not all(_okname(x) for x in names):
            return None, None
        stat = "ga" if decisive else "goals"
        verb = "buteur ou passeur décisif" if decisive else "marque"
        if "son passeur" in m:            # « Buteur et son passeur décisif » : X marque sur une passe de Y
            if len(names) != 2:
                return None, None
            return {"k": "scorer_assist", "stat": "goals", "players": names, "min": 1}, \
                   f"{names[0]} marque sur une passe décisive de {names[1]}"
        x = re.search(r"\+\s*de\s*(\d+(?:[.,]\d)?)", raw)
        if x and ("duo" in m or "trio" in m) and "marque" in m:       # « Le duo marque + de 1,5 buts »
            k = int(float(x.group(1).replace(",", "."))) + 1
            return {"k": "players_sum", "stat": "goals", "players": names, "min": k}, \
                   f"{' et '.join(names)} marquent {k} buts ou + à eux {'deux' if len(names) == 2 else 'trois'}"
        if any(w in m for w in ("double chance", "triple chance", "multichance")):
            return {"k": "players_any", "stat": stat, "players": names, "min": 1}, \
                   f"{' ou '.join(names)} {verb} (au moins un)"
        return {"k": "players_all", "stat": stat, "players": names, "min": 1}, \
               f"{' et '.join(names)} {'sont tous décisifs' if decisive else 'marquent tous'}"

    if not _okname(who) or "/" in who:
        return None, None
    n = int(re.search(r"(\d+)", rest).group(1)) if re.search(r"(\d+)", rest) else 1
    if m.startswith("buteur"):
        sub = "remplacant" in m
        return {"k": "player", "stat": "goals", "player": who, "min": n, "sub": sub}, \
               f"{who} marque" + (f" {n} buts ou +" if n > 1 else "") + (" (ou son remplaçant)" if sub else "")
    if "joueur decisif" in m:
        return {"k": "player", "stat": "ga", "player": who, "min": n}, \
               f"{who} buteur ou passeur décisif" + (f" ({n} fois ou +)" if n > 1 else "")
    if "tirs" in m and "joueur" in m:
        x = re.search(r"(\d+(?:\.\d)?)", rest.replace(",", "."))
        if not x or not ("plus" in rest or "+ de" in " ".join(parts[1:]) or rest.startswith("+")):
            return None, None
        k = int(float(x.group(1))) + 1
        stat = "sot" if "cadre" in m else "shots"
        return {"k": "player", "stat": stat, "player": who, "min": k}, \
               f"{who} : {k} tir{'s' if k > 1 else ''}{' cadré' + ('s' if k > 1 else '') if stat == 'sot' else ''} ou +"
    return None, None


def parse(sport: str, market: str, sel: str, home: str, away: str):
    """Retourne (condition, libellé lisible) ou (None, None) si le pari n'est pas géré."""
    # Betclic ajoute souvent « (t. rég) » / « (prolongations incluses) » au nom du pari
    market = re.sub(r"\(.*?\)", " ", market or "")
    sel = re.sub(r"(\d),(\d)", r"\1.\2", sel or "")          # 2,5 -> 2.5
    sel = re.sub(r"^\s*\+\s*de\b", "Plus de", sel)              # « + de 1,5 »
    sel = re.sub(r"^\s*-\s*de\b", "Moins de", sel)               # « - de 2,5 »
    if sport == "football":
        c, l = parse_player(market, sel)
        if c:
            return c, l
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
    # « Oui – 1ère mi-temps », « Naples ou Nul – 2ème MT (seule) » : pari sur une mi-temps, pas sur le match
    if re.search(r"mi[- ]?temps|\b(1ere|2eme|1re|2e)\s*(mt|periode)\b|\bmt\b|\(seule\)|periode", norm(sel) + " " + (sel or "").lower()):
        return None, None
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
    if k in PLAYER_KINDS:
        # result : {"players": [stats ou None si n'a pas joué], "replacements": [stats ou None]}
        pls = result.get("players")
        if pls is None:
            return None
        def val(pl):
            return {"goals": pl["goals"], "ga": pl["goals"] + pl["assists"]}.get(cond["stat"], pl.get(cond["stat"]))
        def ok(pl):
            v = val(pl)
            return None if v is None else v >= cond["min"]
        if k == "player":
            pl = pls[0]
            if pl is None:
                return "void"
            r = ok(pl)
            if r or not cond.get("sub"):
                return r
            if not pl.get("subbed_out"):
                return False                       # a joué tout le match sans marquer
            rep = (result.get("replacements") or [None])[0]
            return None if rep is None else (rep["goals"] >= 1)
        played = [pl for pl in pls if pl is not None]
        if k in ("players_sum", "scorer_assist"):
            if len(played) < len(pls):
                return "void"
            if k == "scorer_assist":
                return bool(result.get("pair_hit"))
            vs = [val(pl) for pl in played]
            return None if None in vs else sum(vs) >= cond["min"]
        if k == "players_all":
            if len(played) < len(pls):
                return "void"                      # un des joueurs n'a pas joué
            rs = [ok(pl) for pl in played]
            return None if None in rs else all(rs)
        if not played:
            return "void"
        rs = [ok(pl) for pl in played]
        return True if True in rs else (None if None in rs else False)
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
