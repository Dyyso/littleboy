"""Simulation complète avec des données inventées (aucun accès réseau)."""
import datetime as dt, json, os, random, shutil, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from engine import main as M
from engine.football import TeamInfo
from engine.tennis import PlayerInfo

random.seed(4)
LEAGUES = {"Premier League": ["Arsenal","Manchester City","Liverpool","Chelsea","Aston Villa","Tottenham","Newcastle","Brighton","Fulham","Brentford","Everton","Wolverhampton","Burnley","Leeds","Sunderland","Nottingham Forest"],
           "Ligue 1": ["Paris SG","Marseille","Monaco","Lille","Lyon","Nice","Lens","Rennes","Nantes","Le Havre","Angers","Metz"],
           "J1 League": ["Kashima Antlers","Kashiwa Reysol","Vissel Kobe","Sanfrecce Hiroshima","Urawa Reds","Yokohama FC","Shonan Bellmare","Albirex Niigata"]}
PLAYERS = {"ATP Paris": [("Jannik Sinner",1),("Carlos Alcaraz",2),("Alexander Zverev",3),("Taylor Fritz",5),("Tommy Paul",14),("Alex Michelsen",38),("Mariano Navone",71),("Arthur Rinderknech",58),("Luca Nardi",96),("Jacob Fearnley",80)]}

class FakeStats:
    calls = 0; errors = 0
    def __init__(self): 
        self.tables = {}
        for lg, teams in LEAGUES.items():
            n=len(teams); self.tables[lg]={}
            for i,t in enumerate(teams):
                pl=14; strength=1-i/(n-1)
                gf=int(pl*(1.0+0.9*strength)); ga=int(pl*(1.6-0.8*strength)); pts=int(pl*(0.8+1.4*strength))
                recent=[(random.choice([2,3,1,2]) if strength>0.6 else random.choice([0,1,0,1]), random.choice([0,1,0]) if strength>0.6 else random.choice([1,2,3,2])) for _ in range(10)]
                self.tables[lg][t]=TeamInfo(t,i+1,n,pl,gf,ga,pts,recent)
    def football_context(self, comp, home, away):
        tb=self.tables[comp]; return tb[home], tb[away], [1,2,0], "fake"
    def tennis_context(self, comp, a, b, today):
        rk=dict(PLAYERS[comp])
        mk=lambda n: PlayerInfo(n, rk[n], [{"won": random.random() < (0.85 if rk[n]<10 else 0.5), "opp_rank": 100, "straight": True, "days_ago": 5} for _ in range(8)])
        return mk(a), mk(b), [True], "atp"
    def football_result(self, comp, home, away, start):
        tb=self.tables[comp]; sh=1-(tb[home].rank-1)/len(tb); sa=1-(tb[away].rank-1)/len(tb)
        import math
        def poi(l):
            L=math.exp(-l);k=0;p=1
            while True:
                p*=random.random()
                if p<L: return k
                k+=1
        return {"home": poi(0.6+1.6*sh), "away": poi(0.5+1.2*sa)}
    def tennis_result(self, comp, a, b, start):
        rk=dict(PLAYERS[comp]); import math
        p=1/(1+math.exp(-0.85*(math.log(rk[b])-math.log(rk[a]))))
        s=[]; w=[0,0]
        while max(w)<2:
            if random.random()<p**0.6: s.append([6,random.randint(2,4)]); w[0]+=1
            else: s.append([random.randint(2,4),6]); w[1]+=1
        return {"sets": s, "winner": "home" if w[0]==2 else "away"}

def odds_from_p(p, margin=1.06):
    return max(1.01, round(1/(p*margin), 2))

def make_events(day):
    import math
    from engine.football import score_matrix, prob
    evs=[]; st=FakeStats()
    for lg, teams in LEAGUES.items():
        ts=teams[:]; random.shuffle(ts)
        for k in range(0, len(ts)-1, 2):
            h,a=ts[k],ts[k+1]; th,ta=st.tables[lg][h],st.tables[lg][a]
            lh=1.35*(th.gf/14)/1.35*(ta.ga/14)/1.35*1.1; la=1.35*(ta.gf/14)/1.35*(th.ga/14)/1.35*0.9
            m=score_matrix(lh,la); P=lambda c: prob(c,m)
            sel=lambda name,c: {"name":name,"odds":odds_from_p(P(c))}
            mk=[{"name":"Résultat du match","selections":[sel(h,{"k":"diff","side":"home","min":1}),sel("Nul",{"k":"diff","side":"home","min":0,"max":0}),sel(a,{"k":"diff","side":"away","min":1})]},
                {"name":"Double chance","selections":[sel(f"{h} ou Nul",{"k":"diff","side":"home","min":0}),sel(f"Nul ou {a}",{"k":"diff","side":"away","min":0})]},
                {"name":"Handicap","selections":[sel(f"{h} (+1)",{"k":"diff","side":"home","min":0}),sel(f"{h} (+2)",{"k":"diff","side":"home","min":-1}),sel(f"{a} (+1)",{"k":"diff","side":"away","min":0}),sel(f"{a} (+2)",{"k":"diff","side":"away","min":-1}),sel(f"{a} (+3)",{"k":"diff","side":"away","min":-2}),sel(f"{h} (+3)",{"k":"diff","side":"home","min":-2}),sel(f"{h} (-1)",{"k":"diff","side":"home","min":2})]},
                {"name":"Nombre total de buts","selections":[sel("Plus de 2.5",{"k":"total","over":2.5}),sel("Moins de 2.5",{"k":"total","under":2.5}),sel("Plus de 1.5",{"k":"total","over":1.5})]},
                {"name":"Les deux équipes marquent","selections":[sel("Oui",{"k":"btts","yes":True}),sel("Non",{"k":"btts","yes":False})]}]
            hour=random.choice([12,14,16,19])
            evs.append({"id":f"bc-{lg}-{h}-{a}-{day}","sport":"football","competition":lg,"start":f"{day}T{hour}:00:00Z","home":h,"away":a,"markets":mk})
    ps=PLAYERS["ATP Paris"][:]; random.shuffle(ps)
    for k in range(0,len(ps)-1,2):
        (a,ra),(b,rb)=ps[k],ps[k+1]
        p=1/(1+math.exp(-0.85*(math.log(rb)-math.log(ra))))
        from engine.tennis import p_at_least_one_set
        evs.append({"id":f"bc-t-{a}-{b}-{day}","sport":"tennis","competition":"ATP Paris","start":f"{day}T13:00:00Z","home":a,"away":b,
           "markets":[{"name":"Vainqueur du match","selections":[{"name":a,"odds":odds_from_p(p)},{"name":b,"odds":odds_from_p(1-p)}]},
                      {"name":"Gagne au moins un set","selections":[{"name":a,"odds":odds_from_p(p_at_least_one_set(p))},{"name":b,"odds":odds_from_p(p_at_least_one_set(1-p))}]}]})
    return evs

if __name__ == "__main__":
    for d in ("data/odds","data/state.json","docs/data.json","data/cache"):
        p=os.path.join(ROOT,d)
        if os.path.isdir(p): shutil.rmtree(p)
        elif os.path.exists(p): os.remove(p)
    os.makedirs(os.path.join(ROOT,"data/odds"))
    stats=FakeStats()
    start=dt.date(2026,11,27)   # vendredi
    for i in range(10):
        d=start+dt.timedelta(days=i)
        # l'extension envoie les cotes du jour et du lendemain le matin
        evs=make_events(d.isoformat())+make_events((d+dt.timedelta(days=1)).isoformat())
        json.dump({"captured_at":f"{d}T07:00:00Z","events":evs},open(os.path.join(ROOT,f"data/odds/{d}-0700.json"),"w"))
        os.environ["LITTLEBOY_NOW"]=f"{d}T08:00:00"
        M.run(stats=stats)
    os.environ["LITTLEBOY_NOW"]=f"{start+dt.timedelta(days=11)}T08:00:00"
    st=M.run(stats=stats)
    data=json.load(open(os.path.join(ROOT,"docs/data.json")))
    for cat,s in data["stats"].items(): print(cat, s)
    for c in data["coupons"][:6]:
        print(c["id"], c["name"], c.get("odds"), c.get("p"), c["status"])
        for l in c["legs"]: print("   ", l["home"],"-",l["away"],"|",l["label"],l["odds"],l["p"],l["result"],l["score"],"|",l["why"])
