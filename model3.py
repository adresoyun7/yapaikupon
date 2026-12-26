"""Zaman sıralı, maç öncesi futbol modelleri."""
import itertools
import numpy as np
import pandas as pd
import tahmin_motoru as m2
from collections import defaultdict
from catboost import CatBoostClassifier

STATS=['HS','AS','HST','AST','HC','AC','HF','AF','HY','AY','HR','AR']
ODDS=['B365H','B365D','B365A']
MARKETS={'MS':('y_1x2',['1','X','2']),'2,5 gol':('y_o25',['Üst','Alt']),'KG':('y_kg',['Var','Yok'])}
MKT=['mkt_H','mkt_D','mkt_A']
DC=['dc_H','dc_D','dc_A']

def prepare(history,live=None):
    d=history.copy()
    d['Date']=pd.to_datetime(d.Date).dt.normalize()
    d=d.dropna(subset=['HomeTeam','AwayTeam','league_code','Date','FTHG','FTAG'])
    d=d.drop_duplicates(['Date','league_code','HomeTeam','AwayTeam']).sort_values('Date',kind='stable').reset_index(drop=True)
    if len(d)<1200:raise ValueError('En az 1.200 geçmiş maç gerekiyor. Daha fazla sezon seç.')
    for c in STATS+ODDS:
        d[c]=pd.to_numeric(d[c],errors='coerce') if c in d else np.nan
    d['future']=False
    d,gm=m2.gol_modelini_isle(d)
    if live is not None and len(live):
        future=live.copy().reset_index(drop=True)
        if future.Date.min()<=d.Date.max():raise ValueError('Bülten tarihinden önceki sonuçları kullan.')
        for i,r in future.iterrows():
            dt=r.Date.to_pydatetime()
            h,a=r.HomeTeam,r.AwayTeam
            future.loc[i,['lam_h','lam_a']]=gm.lambdalar(h,a,r.league_code,dt,kalici=False)
            for side,team in zip('ha',[h,a]):
                future.loc[i,'n_'+side]=gm.mac_sayisi(team)
                future.loc[i,'dinlenme_'+side]=gm.dinlenme(team,dt)
        future['future']=True
        d=pd.concat([d,future],ignore_index=True)
    # Same opening bookmaker for training, evaluation and payout. No closing inputs.
    inputs=d[['Date','HomeTeam','AwayTeam','league_code','FTHG','FTAG','lam_h','lam_a','n_h','n_a','dinlenme_h','dinlenme_a']+ODDS].copy()
    t,_=m2.egitim_tablosu(inputs,referans='acilis',hazir=(inputs,gm))
    t['future']=d.future
    t[ODDS]=d[ODDS]
    t['season']=t.Date.dt.year-(t.Date.dt.month<7).astype(int)
    # Elo updates are delayed until the entire date has been predicted.
    ratings=defaultdict(lambda:1500.)
    elo=[]
    for dt,group in d.groupby('Date',sort=False):
        delta=defaultdict(float)
        for h,a,x,y,f in group[['HomeTeam','AwayTeam','FTHG','FTAG','future']].itertuples(index=False,name=None):
            e=1/(1+10**((ratings[a]-ratings[h]-55)/400))
            res=(1 if x>y else .5 if x==y else 0)-e if not f else np.nan
            elo.append((ratings[h],ratings[a],e,res))
            if not f:delta[h]+=20*res;delta[a]-=20*res
        for team,v in delta.items():ratings[team]+=v
    t[['eloH','eloA','eloP','res']]=np.array(elo)
    sides=[]
    for i,side in enumerate(['HomeTeam','AwayTeam']):
        z=pd.DataFrame({'team':d[side],'date':d.Date,'index':d.index,'side':i,
                        'form':t.res*(1-2*i),'gf':d[['FTHG','FTAG'][i]],'ga':d[['FTAG','FTHG'][i]]})
        for j,key in enumerate(['shots','target','corner','foul','yellow','red']):
            z[key]=d[STATS[2*j+i]]
        sides.append(z)
    z=pd.concat(sides,ignore_index=True).sort_values(['team','date'])
    past=z[~d.future.to_numpy()[z['index']]].copy()
    if past.duplicated(['team','date']).any():
        raise ValueError('Aynı takım aynı günde birden fazla geçmiş maçta görünüyor. Kayıtları kontrol et.')
    base=['eloH','eloA','eloP','dinlenme_h','dinlenme_a','lam_h','lam_a']+MKT+DC
    fields=['form','gf','ga','shots','target','corner','foul','yellow','red']
    g=past.groupby('team',sort=False)
    for n in [5,10,20]:
        roll=g[fields].rolling(n,min_periods=3).mean().reset_index(level=0,drop=True)
        for field in fields:past[field+str(n)]=roll[field]
    cols=[f+str(n) for n in (5,10,20) for f in fields]
    past['prev3']=g.date.shift(2)
    # Strict backward join prevents same-day leakage and synthetic future results.
    prev=pd.merge_asof(z[['team','date','index','side']].sort_values('date'),
        past[['team','date','prev3']+cols].sort_values('date'),by='team',on='date',allow_exact_matches=False)
    prev['load']=(prev.date-prev.prev3).dt.days
    for i in [0,1]:
        block=prev[prev.side==i].set_index('index')[cols+['load']].add_suffix('_'+str(i))
        t=t.join(block);base+=list(block)
    t=t[m2._isinmis(t)&t[MKT].notna().all(axis=1)&(t[ODDS]>1).all(axis=1)].reset_index(drop=True)
    return t,base

def prob(p,temp):
    a=np.clip(p,1e-8,1)**(1/temp)
    return a/a.sum(axis=1,keepdims=True)

def loss(y,p):
    return float(-np.log(np.clip(p[np.arange(len(y)),y],1e-9,1)).mean())

def fit(train,target,fields):
    if len(train)<600 or target.empty:raise ValueError('Eğitim veya tahmin için yeterli maç yok.')
    mm=m2.modelleri_egit(train)
    pm=target[MKT].to_numpy()
    x,ofs=m2.ozellik_1x2(pm,target[DC].to_numpy(),target[['hrk_H','hrk_D','hrk_A']].to_numpy(),
        target.dinlenme_h.to_numpy(),target.dinlenme_a.to_numpy())
    v2=mm.m1x2.predict(x,ofs)
    out={}
    for name,(key,labels) in MARKETS.items():
        model=CatBoostClassifier(depth=4,iterations=110,learning_rate=.07,l2_leaf_reg=8,random_seed=42,
            thread_count=2,allow_writing_files=False,verbose=False)
        model.fit(train[fields],train[key].astype(int))
        cb=model.predict_proba(target[fields],thread_count=2)
        if name=='MS':out[name]=[pm,v2,cb]
        else:
            a=target['dc_O25' if name=='2,5 gol' else 'dc_BTTS'].to_numpy()
            out[name]=[np.column_stack([a,1-a]),cb]
    return out

def blend(arr,w,temp):
    return prob(sum(a*b for a,b in zip(arr,w)),temp)

def tune(arr,y):
    options=[]
    for weights in itertools.product(range(11),repeat=len(arr)):
        if sum(weights)!=10:continue
        w=np.array(weights)/10
        for temp in (.94,.97,1.,1.03,1.06):
            options.append((loss(y,blend(arr,w,temp)),w,temp))
    return min(options,key=lambda x:x[0])[1:]

def choose(p,odds,threshold,cap):
    edge=np.where((odds>1)&(odds<=cap),p*odds-1,-np.inf)
    picks=edge.argmax(1)
    return picks,edge.max(1)>=threshold

def estimate(t,fields,year=None):
    past=t[~t.future].copy()
    test=t[t.future].copy() if year is None else past[past.season==year].copy()
    if test.empty:raise ValueError('Bu dönemde uygun karşılaşma yok. Takım geçmişi ve oranları kontrol et.')
    train=past[past.Date<test.Date.min()]
    if len(train)<1600:raise ValueError('Daha fazla sezon ekle. En az 1.600 kullanılabilir eğitim maçı gerekli.')
    cut=train.Date.iloc[int(.78*len(train))]
    va=train[train.Date>=cut]
    raw=fit(train[train.Date<cut],va,fields)
    preds=fit(train,test,fields)
    result={};weights={}
    for name,(key,_) in MARKETS.items():
        w,temp=tune(raw[name],va[key].to_numpy(int))
        weights[name]=[w.tolist(),temp]
        result[name]=blend(preds[name],w,temp)
        # Shrink each league temperature towards the global validation optimum.
        for league in test.league_code.unique():
            mask=(va.league_code==league).to_numpy()
            if mask.sum()<150:continue
            local=[v[mask] for v in raw[name]]
            y=va.loc[mask,key].to_numpy(int)
            lt=min([.94,.97,1.,1.03,1.06],key=lambda u:loss(y,blend(local,w,u)))
            shrink=temp+(lt-temp)*mask.sum()/(mask.sum()+800)
            idx=(test.league_code==league).to_numpy()
            result[name][idx]=blend([v[idx] for v in preds[name]],w,shrink)
    # Policy chosen only on chronological validation sample, with conservative penalty.
    q=blend(raw['MS'],*weights['MS'])
    odds=va[ODDS].to_numpy()
    policies=[]
    for e,cap in itertools.product([.02,.04,.06,.08,.10],[2.5,3.5,5.]):
        pick,keep=choose(q,odds,e,cap)
        returns=((pick==va.y_1x2.to_numpy())*odds[np.arange(len(q)),pick]-1)[keep]
        if len(returns)>=80:
            policies.append((returns.mean()-1.96*returns.std()/np.sqrt(len(returns)),e,cap))
    policy=max(policies) if policies else None
    return test.reset_index(drop=True),result,preds,weights,policy,len(train)

def toto(p,doubles,goal):
    # Greedy selection of full-system doubles by gain at the chosen hit target.
    if len(p)!=15:raise ValueError('15 maç seçilmeli.')
    rank=np.argsort(-p,axis=1)
    row=np.arange(15)
    cover=p[row,rank[:,0]].copy()
    chosen=[]
    def dist(a):
        d=np.array([1.])
        for x in a:d=np.convolve(d,[1-x,x])
        return d
    for _ in range(doubles):
        def gain(i):
            x=cover.copy();x[i]+=p[i,rank[i,1]]
            return dist(x)[goal:].sum()
        k=max((i for i in row if i not in chosen),key=gain)
        cover[k]+=p[k,rank[k,1]];chosen.append(k)
    picks=[list(rank[i,:2 if i in chosen else 1]) for i in row]
    return picks,dist(cover)
