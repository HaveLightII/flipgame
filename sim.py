import random,sys,json
from collections import Counter
from multiprocessing import Pool
LINES=[[r*4+c for c in range(4)] for r in range(4)]+[[r*4+c for r in range(4)] for c in range(4)]+[[0,5,10,15],[3,6,9,12]]
NB=[[j for j in (i-4 if i>3 else -1,i+4 if i<12 else -1,i-1 if i%4 else -1,i+1 if i%4<3 else -1) if j>=0] for i in range(16)]

class G:
    def __init__(s,n,cfg,rng):
        s.cfg=cfg;s.n=n;s.players=list(range(n));s.all=list(range(n))
        s.sc=[0]*n;s.kh=[0]*n;s.kt=0;s.b=[-1]*16;s.k=[False]*16
        s.over=False;s.winner=None;s.reason=None;s.last=[-1]*n;s.moves=0;s.tie=False
        s.setup=rng.randrange(n);s.turn=(s.setup+1)%n
        a,b=rng.sample(range(16),2)
        for i in(a,b):s.b[i]=rng.randrange(2);s.k[i]=True
    def clone(s):
        c=G.__new__(G);c.__dict__.update(s.__dict__)
        c.players=s.players[:];c.sc=s.sc[:];c.kh=s.kh[:];c.b=s.b[:];c.k=s.k[:];c.last=s.last[:]
        return c
    def cur(s):return s.players[s.turn%len(s.players)]
    def finalize(s,act,reason):
        s.over=True;s.reason=reason
        if not act:s.winner=None;return
        key=lambda p:(-s.sc[p],)
        if s.cfg['tie']=='chain_draw':key=lambda p:(-s.sc[p],-s.kh[p],-s.last[p])
        if s.cfg['tie']=='kings_draw':key=lambda p:(-s.sc[p],-s.kh[p])
        if s.cfg['tie']=='kings_last':key=lambda p:(-s.sc[p],-s.kh[p],-s.last[p])
        order=sorted(act,key=key)
        if s.cfg['tie'] in('kings_draw','chain_draw') and len(order)>1 and key(order[0])==key(order[1]):s.tie=True;s.winner=None;return
        if len(order)>1 and key(order[0])[:1]==key(order[1])[:1] and s.cfg['tie']=='list':s.tie=True
        if len(order)>1 and s.cfg['tie']!='list' and key(order[0])==key(order[1]):s.tie=True
        s.winner=order[0]
    def score_lines(s,p):
        m=set()
        for l in LINES:
            v=[s.b[i] for i in l]
            if v[0]>=0 and all(x==v[0] for x in v):m.update(l)
        if not m:return 0
        kk=0
        for i in m:
            if s.k[i]:kk+=1
            s.b[i]=-1;s.k[i]=False
        s.sc[p]+=1;s.last[p]=s.moves
        if kk:
            s.kh[p]+=kk;s.kt+=kk
            if s.cfg['mode']=='kingpts':s.sc[p]+=s.cfg['kp']*kk
        return 1
    def check_end(s):
        if s.kt<2:return False
        if s.cfg['mode']=='kingpts':
            s.finalize(list(s.players),'kings');return True
        a=[p for p in s.players if s.kh[p]>0]
        if len(a)<=1:s.finalize(a,'instant');return True
        if len(a)==2:
            thr=s.cfg['thr'] if s.cfg['thr'] else s.n/2+1
            if abs(s.sc[a[0]]-s.sc[a[1]])>thr:s.finalize(a,'diff');return True
            if len(s.players)!=len(a):s.players=a
        return False
    def play(s,p,idx,side):
        s.moves+=1
        s.b[idx]=side;s.k[idx]=False
        for j in NB[idx]:
            if s.b[j]>=0:s.b[j]^=1
        gained=s.score_lines(p);before=s.players[:]
        over=s.check_end()
        if not over and all(x>=0 for x in s.b):
            s.finalize(s.players,'full');over=True
        if not over:
            st=before.index(p);nx=0
            for kk in range(1,len(before)+1):
                q=before[(st+kk)%len(before)]
                if q in s.players:nx=s.players.index(q);break
            s.turn=nx
        return gained

def opp_threat(b,k,idx,side):
    b=b[:];b[idx]=side
    for j in NB[idx]:
        if b[j]>=0:b[j]^=1
    m=set()
    for l in LINES:
        v=[b[i] for i in l]
        if v[0]>=0 and all(x==v[0] for x in v):m.update(l)
    if not m:return 0
    return 8+6*sum(1 for i in m if k[i])

def move_random(g,p,rng):
    e=[i for i in range(16) if g.b[i]<0];return rng.choice(e),rng.randrange(2)
def move_greedy(g,p,rng):
    best=None;bv=-1e9
    for i in range(16):
        if g.b[i]>=0:continue
        for sd in(0,1):
            c=g.clone();sc0=c.sc[p];kh0=c.kh[p];c.play(p,i,sd)
            if c.over:v=1000 if c.winner==p else(-1000 if c.winner is not None else 0)
            else:
                v=(c.sc[p]-sc0)*10+(c.kh[p]-kh0)*6
                q=c.cur();d=0
                for j in range(16):
                    if c.b[j]<0:
                        for s2 in(0,1):d=max(d,opp_threat(c.b,c.k,j,s2))
                v-=d
            v+=rng.random()*.5
            if v>bv:bv=v;best=(i,sd)
    return best

def run(args):
    n,cfg,pol,seed,N=args;rng=random.Random(seed);mv=move_greedy if pol=='greedy' else move_random
    R=Counter();rel=Counter();seat=Counter();L=[];tieseat=Counter();lead=[0,0]
    for _ in range(N):
        g=G(n,cfg,rng)
        while not g.over and g.moves<300:
            p=g.cur();i,sd=mv(g,p,rng);g.play(p,i,sd)
        if not g.over:R['nonterm']+=1;continue
        R[g.reason]+=1;L.append(g.moves)
        if g.winner is None:R['nowinner']+=1;R['tie']+=1;continue
        seat[g.winner]+=1;rel[(g.winner-g.setup)%n]+=1
        if g.tie:R['tie']+=1;tieseat[g.winner]+=1
        mx=max(g.sc)
        if g.sc[g.winner]==mx:R['winner_top']+=1
        if g.sc[g.winner]==0:R['winner_zero']+=1
        if g.sc.count(mx)==1 and g.sc[g.winner]<mx:R['winner_not_unique_top']+=1
    return R,rel,seat,L,tieseat

def agg(n,cfg,pol,games,procs=8):
    per=games//procs
    with Pool(procs) as P:res=P.map(run,[(n,cfg,pol,s*7919+n,per) for s in range(procs)])
    R=Counter();rel=Counter();seat=Counter();L=[];ts=Counter()
    for r,a,b,l,t in res:R+=r;rel+=a;seat+=b;L+=l;ts+=t
    dec=sum(seat.values());tot=dec+R['nowinner']
    return dict(n=n,pol=pol,games=tot,
      end={k:round(R[k]/tot,3) for k in('instant','diff','full','kings')if R[k]},
      nonterm=R['nonterm'],tie=round(R['tie']/(tot+R['nowinner']),3),draw=round(R['nowinner']/(tot+R['nowinner']),3),
      seat=[round(seat[i]/tot,3) for i in range(n)],
      rel=[round(rel[i]/tot,3) for i in range(n)],
      tieseat=[ts[i] for i in range(n)],
      len=round(sum(L)/len(L),1),
      winner_zero=round(R['winner_zero']/tot,3),winner_notTop=round(R['winner_not_unique_top']/tot,3))
if __name__=='__main__':
    C={
     'V0 現行':dict(mode='classic',tie='list',thr=None,kp=0),
     'V1 平手修正':dict(mode='classic',tie='kings_last',thr=None,kp=0),
     'V2 門檻固定3':dict(mode='classic',tie='kings_last',thr=3,kp=0),
     'V3 王牌計2分':dict(mode='kingpts',tie='kings_last',thr=None,kp=2),
     'R1 順位鏈':dict(mode='classic',tie='chain_draw',thr=None,kp=0),
     'R2 王牌2分+順位鏈':dict(mode='kingpts',tie='chain_draw',thr=None,kp=2),
     'A2 順位鏈+分差>=2':dict(mode='classic',tie='chain_draw',thr=1,kp=0),
     'A3 順位鏈+分差>=3':dict(mode='classic',tie='chain_draw',thr=2,kp=0),
     'D1 平手和局':dict(mode='classic',tie='kings_draw',thr=None,kp=0),
     'D2 和局+門檻3':dict(mode='classic',tie='kings_draw',thr=3,kp=0),
     'D3 王牌2分+和局':dict(mode='kingpts',tie='kings_draw',thr=None,kp=2),
     'D4 王牌1分+和局':dict(mode='kingpts',tie='kings_draw',thr=None,kp=1),
    }
    pol=sys.argv[1];games=int(sys.argv[2]);ns=[int(x) for x in sys.argv[3].split(',')];keys=sys.argv[4].split(',') if len(sys.argv)>4 else list(C)
    for name in keys:
        for n in ns:
            print(name,json.dumps(agg(n,C[name],pol,games),ensure_ascii=False),flush=True)
