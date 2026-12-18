import sys,os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import random,sys,time
from collections import Counter
from exp import *
from sim import G,move_greedy

def vec(g):
    return [10*g.sc[q]+6*g.kh[q] for q in range(g.n)]

def termVec(g):
    return [1000 if q==g.winner else (0 if g.winner is None else -1000) for q in range(g.n)]

def maxn(g,depth):
    if g.over:return termVec(g),None
    if depth==0:
        v=vec(g);return [v[q]-max(v[r] for r in range(g.n) if r!=q) for q in range(g.n)],None
    cur=g.cur();best=None;bv=None
    for i,s in moves(g):
        c=g.clone();c.play(cur,i,s)
        v,_=maxn(c,depth-1)
        if bv is None or v[cur]>bv[cur]:bv=v;best=(i,s)
    return bv,best

def mkMaxn(d):
    def f(g,p,rng):
        ms=moves(g);rng.shuffle(ms);bv=-1e9;bm=None
        for i,s in ms:
            c=g.clone();c.play(p,i,s);v,_=maxn(c,d-1);x=v[p]+rng.random()*.1
            if x>bv:bv=x;bm=(i,s)
        return bm
    return f

def multi(n,games,pol,cap=120):
    R=Counter()
    for k in range(games):
        rng=random.Random(5000+k);g=G(n,CFG,rng);seat=k%n
        pols=[move_greedy]*n;pols[seat]=pol
        while not g.over and g.moves<cap:
            p=g.cur();i,s=pols[p](g,p,rng);g.play(p,i,s)
        if not g.over:R['nt']+=1
        elif g.winner is None:R['draw']+=1
        elif g.winner==seat:R['npcWin']+=1
        else:R['greedyWin']+=1
    return dict(n=n,games=games,**R)
if __name__=='__main__':
    n=int(sys.argv[1]);d=int(sys.argv[2]);games=int(sys.argv[3])
    t=time.time();print('maxn',d,multi(n,games,mkMaxn(d)),round(time.time()-t,1),'s',flush=True)
