import random,sys,json
from collections import Counter
from multiprocessing import Pool
from sim import G,LINES,NB,opp_threat

class GO(G):
    def clone(s):
        c=GO.__new__(GO);c.__dict__.update(s.__dict__)
        c.players=s.players[:];c.sc=s.sc[:];c.kh=s.kh[:];c.b=s.b[:];c.k=s.k[:];c.last=s.last[:]
        return c
    def cands(s):
        e=[i for i in range(16) if s.b[i]<0]
        if e:return e
        return [i for i in range(16) if not s.k[i]]
    def play(s,p,idx,side):
        s.moves+=1
        s.b[idx]=side;s.k[idx]=False
        for j in NB[idx]:
            if s.b[j]>=0:s.b[j]^=1
        gained=s.score_lines(p);before=s.players[:]
        over=s.check_end()
        if not over and s.cfg['full']=='settle' and all(x>=0 for x in s.b):
            s.finalize(s.players,'full');over=True
        if not over:
            st=before.index(p);nx=0
            for kk in range(1,len(before)+1):
                q=before[(st+kk)%len(before)]
                if q in s.players:nx=s.players.index(q);break
            s.turn=nx
        return gained

def threat(g,c):
    d=0
    for j in g.cands():
        for s2 in(0,1):d=max(d,opp_threat(c.b,c.k,j,s2))
    return d

def move_greedy(g,p,rng):
    best=None;bv=-1e9
    for i in g.cands():
        for sd in(0,1):
            c=g.clone();sc0=c.sc[p];kh0=c.kh[p];c.play(p,i,sd)
            if c.over:v=1000 if c.winner==p else(-1000 if c.winner is not None else 0)
            else:
                v=(c.sc[p]-sc0)*10+(c.kh[p]-kh0)*6
                v-=threat(c,c)
            v+=rng.random()*.5
            if v>bv:bv=v;best=(i,sd)
    return best

def run(args):
    n,cfg,seed,N=args;rng=random.Random(seed)
    R=Counter();seat=Counter();rel=Counter();L=[];ow=[];lead=Counter()
    for _ in range(N):
        g=GO(n,cfg,rng);owc=0
        while not g.over and g.moves<cfg['cap']:
            if all(x>=0 for x in g.b):owc+=1
            p=g.cur();i,sd=move_greedy(g,p,rng);g.play(p,i,sd)
        if not g.over:R['nonterm']+=1;continue
        R[g.reason]+=1;L.append(g.moves);ow.append(owc)
        if g.winner is None:R['draw']+=1;continue
        seat[g.winner]+=1;rel[(g.winner-g.setup)%n]+=1
        mx=max(g.sc)
        if g.sc[g.winner]==mx:R['top']+=1
    return R,seat,rel,L,ow

def agg(n,cfg,games,procs=8):
    per=games//procs
    with Pool(procs) as P:res=P.map(run,[(n,cfg,s*7919+n,per) for s in range(procs)])
    R=Counter();seat=Counter();rel=Counter();L=[];ow=[]
    for r,a,b,l,o in res:R+=r;seat+=a;rel+=b;L+=l;ow+=o
    tot=per*procs;dec=sum(seat.values())
    return dict(n=n,games=tot,nonterm=round(R['nonterm']/tot,3),draw=round(R['draw']/tot,3),
      end={k:round(R[k]/tot,3) for k in('instant','diff','full')if R[k]},
      seat=[round(seat[i]/tot,3) for i in range(n)],
      rel=[round(rel[i]/tot,3) for i in range(n)],
      len=round(sum(L)/max(1,len(L)),1),
      full_turn_games=round(sum(1 for x in ow if x>0)/max(1,len(ow)),3),
      full_turns_avg=round(sum(ow)/max(1,len(ow)),2),
      top=round(R['top']/max(1,dec),3))

if __name__=='__main__':
    base=dict(mode='classic',tie='chain_draw',thr=1,kp=0,cap=300)
    C={'A2 現行(全滿結算)':dict(base,full='settle'),
       '覆蓋(非王牌格)':dict(base,full='overwrite')}
    games=int(sys.argv[1]);ns=[int(x) for x in sys.argv[2].split(',')]
    for name,cfg in C.items():
        for n in ns:print(name,json.dumps(agg(n,cfg,games),ensure_ascii=False),flush=True)
