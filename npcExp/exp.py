import sys,os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import random,sys,json,time,math
from collections import Counter
from multiprocessing import Pool
from sim import G,move_random,move_greedy,LINES,NB
CFG=dict(mode='classic',tie='chain_draw',thr=1,kp=0)
CAP=120

def terminalValue(g,p):
    if g.winner==p:return 1000
    if g.winner is None:return 0
    return -1000

def heur(g,p):
    opp=[q for q in g.all if q!=p]
    ob=max(opp,key=lambda q:(g.sc[q],g.kh[q]))
    return 10*(g.sc[p]-g.sc[ob])+6*(g.kh[p]-g.kh[ob])

def moves(g):
    return [(i,s) for i in range(16) if g.b[i]<0 for s in (0,1)]

def ab(g,root,depth,alpha,beta):
    if g.over:return terminalValue(g,root),None
    if depth==0:return heur(g,root),None
    cur=g.cur();mx=(cur==root);best=None
    val=-1e9 if mx else 1e9
    for i,s in moves(g):
        c=g.clone();c.play(cur,i,s)
        v,_=ab(c,root,depth-1,alpha,beta)
        if mx:
            if v>val:val=v;best=(i,s)
            alpha=max(alpha,val)
        else:
            if v<val:val=v;best=(i,s)
            beta=min(beta,val)
        if alpha>=beta:break
    return val,best

def mkAb(d):
    def f(g,p,rng):
        ms=moves(g);rng.shuffle(ms)
        bv=-1e9;bm=None;alpha=-1e9
        for i,s in ms:
            c=g.clone();c.play(p,i,s)
            v,_=ab(c,p,d-1,alpha,1e9)
            v+=rng.random()*.1
            if v>bv:bv=v;bm=(i,s)
            alpha=max(alpha,bv-0.2)
        return bm
    return f

def mkMcts(K,rollout='random'):
    def f(g,p,rng):
        ms=moves(g)
        N={m:0 for m in ms};W={m:0.0 for m in ms}
        tot=0
        for it in range(K):
            if it<len(ms):m=ms[it]
            else:
                m=max(ms,key=lambda m:W[m]/N[m]+1.4*math.sqrt(math.log(tot)/N[m]))
            c=g.clone();c.play(p,*m);steps=0
            while not c.over and steps<60:
                q=c.cur();i,s=move_random(c,q,rng);c.play(q,i,s);steps+=1
            r=0.0
            if c.over:r=1.0 if c.winner==p else (0.0 if c.winner is not None else 0.5)
            else:r=0.5+max(-.4,min(.4,heur(c,p)/100))
            N[m]+=1;W[m]+=r;tot+=1
        return max(ms,key=lambda m:N[m])
    return f

POL={'rand':move_random,'greedy':move_greedy,'ab2':mkAb(2),'ab3':mkAb(3),'ab4':mkAb(4),'ab5':mkAb(5),'mcts200':mkMcts(200),'mcts800':mkMcts(800)}

def play(a,b,seed,swap):
    rng=random.Random(seed);g=G(2,CFG,rng)
    pol=[POL[a],POL[b]] if not swap else [POL[b],POL[a]]
    while not g.over and g.moves<CAP:
        p=g.cur();i,s=pol[p](g,p,rng);g.play(p,i,s)
    if not g.over:return 'nt',g.moves
    w=g.winner
    if w is None:return 'draw',g.moves
    return ('A' if (w==0)!=swap else 'B'),g.moves

def job(args):
    a,b,seed0,n=args;R=Counter();L=[]
    for k in range(n):
        r,m=play(a,b,seed0+k,k%2==1);R[r]+=1;L.append(m)
    return R,L,0

def match(a,b,games,procs):
    per=games//procs
    with Pool(procs) as P:res=P.map(job,[(a,b,1000*s+7,per) for s in range(procs)])
    R=Counter();L=[]
    for r,l,_ in res:R+=r;L+=l
    return dict(a=a,b=b,games=per*procs,aWin=R['A'],bWin=R['B'],draw=R['draw'],nt=R['nt'],avgMoves=round(sum(L)/len(L),1))

if __name__=='__main__':
    a,b,games,procs=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4])
    t=time.time();print(json.dumps(match(a,b,games,procs)),round(time.time()-t,1),'s',flush=True)
