import sys,os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import random,sys,json,time
from collections import Counter
import exp
from exp import *
from sim import G,move_greedy,move_random

def timing():
    for name in('ab2','ab3','ab4'):
        f=mkAb(int(name[2]));ts=[]
        for seed in range(8):
            rng=random.Random(seed);g=G(2,CFG,rng)
            for k in range(rng.randrange(0,14)):
                if g.over:break
                p=g.cur();i,s=move_random(g,p,rng);g.play(p,i,s)
            if g.over:continue
            t=time.time();f(g,g.cur(),rng);ts.append(time.time()-t)
        print(name,'avg',round(sum(ts)/len(ts),3),'max',round(max(ts),3),'s',flush=True)

DEPTH='ab3'
def multi(n,games):
    R=Counter()
    for k in range(games):
        rng=random.Random(5000+k);g=G(n,CFG,rng);seat=k%n
        pol=[move_greedy]*n;pol[seat]=exp.POL[DEPTH]
        while not g.over and g.moves<200:
            p=g.cur();i,s=pol[p](g,p,rng);g.play(p,i,s)
        if not g.over:R['nt']+=1
        elif g.winner is None:R['draw']+=1
        elif g.winner==seat:R['npcWin']+=1
        else:R['greedyWin']+=1
    return dict(n=n,games=games,**R)

KP={'random':None,
 'corners_same':lambda r:[(0,0),(15,0)],
 'corners_diff':lambda r:[(0,0),(15,1)],
 'center_same':lambda r:[(5,0),(10,0)],
 'center_diff':lambda r:[(5,0),(10,1)],
 'edge_same':lambda r:[(1,0),(14,0)],
 'edge_diff':lambda r:[(1,0),(14,1)],
 'adjacent_same':lambda r:[(5,0),(6,0)],
 'adjacent_diff':lambda r:[(5,0),(6,1)]}
def kingTest(games):
    out={}
    for name,fn in KP.items():
        R=Counter()
        for k in range(games):
            rng=random.Random(9000+k);g=G(2,CFG,rng)
            if fn:
                g.b=[-1]*16;g.k=[False]*16
                for i,s in fn(rng):g.b[i]=s;g.k[i]=True
            while not g.over and g.moves<120:
                p=g.cur();i,s=move_greedy(g,p,rng);g.play(p,i,s)
            if not g.over:R['nt']+=1
            elif g.winner is None:R['draw']+=1
            elif g.winner==g.setup:R['setupWin']+=1
            else:R['otherWin']+=1
        out[name]=dict(R);print(name,dict(R),flush=True)
if __name__=='__main__':
    which=sys.argv[1]
    if which=='timing':timing()
    if which=='multi':
        DEPTH=sys.argv[4];print(multi(int(sys.argv[2]),int(sys.argv[3])),flush=True)
    if which=='king':kingTest(int(sys.argv[2]))
