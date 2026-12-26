from model3 import *
from pathlib import Path
root=Path(__file__).resolve().parent
d=pd.read_csv(root/'yapaikupon_gecmis_cache.csv',low_memory=False)
d=d[d.season_code.astype(str).str.isdigit()].copy()
d.Date=pd.to_datetime(d.Date,format='mixed',dayfirst=True)
t,fields=prepare(d)
rows=[]
for year in [2023,2024,2025,2026]:
 a,b,c,w,policy,n=estimate(t,fields,year)
 print(year,len(a),n,policy,flush=True)
 for k,(key,_) in MARKETS.items():
  y=a[key].to_numpy(int)
  names=['Piyasa','Model 2.0','CatBoost'] if k=='MS' else ['Dixon-Coles','CatBoost']
  for label,p in zip(names+['Model 3.0'],c[k]+[b[k]]):
   assert np.allclose(p.sum(axis=1),1) and np.isfinite(p).all()
   for cut in [0,.6]:
    mask=p.max(1)>=cut
    if not mask.any():continue
    hit=(p.argmax(1)==y)[mask]
    rows.append([year,k,label,cut,len(hit),hit.sum(),round(hit.mean()*100,2),round(loss(y[mask],p[mask]),6)])
 pd.DataFrame(rows,columns=['Sezon','Market','Model','Eşik','Maç','Doğru','İsabet %','Log loss']).to_csv(root/'sezon_testi.csv',index=False,encoding='utf-8-sig')
live=d[d.Date==d.Date.max()][['Date','league_code','HomeTeam','AwayTeam']+ODDS]
t,f=prepare(d[d.Date<d.Date.max()],live)
assert t.future.any()
print('Bülten testi',t.future.sum())
