"""Yerel kontroller. Çalıştırmak için python kontrol.py"""
from pathlib import Path
import numpy as np
import pandas as pd
import model3 as m

def main():
    d=pd.read_csv(Path(__file__).with_name('yapaikupon_gecmis_cache.csv'),low_memory=False)
    d=d[d.season_code.astype(str).str.isdigit()].copy()
    d.Date=pd.to_datetime(d.Date,format='mixed',dayfirst=True)
    d=d.sort_values('Date').iloc[:2600].copy()
    last=d.Date.max()
    a,f=m.prepare(d)
    changed=d.copy()
    changed.loc[changed.Date==last,['FTHG','FTAG','HST','AST','HS']]=[9,7,22,20,33]
    changed[['B365CH','B365CA','B365CD']]=[1.05,18,19]
    b,_=m.prepare(changed)
    assert (a.Date==last).any()
    np.testing.assert_allclose(a[f],b[f],equal_nan=True)
    live=d.loc[d.Date==last,['Date','league_code','HomeTeam','AwayTeam']+m.ODDS]
    q,_=m.prepare(d[d.Date<last],live)
    np.testing.assert_allclose(q.loc[q.future,f],a.loc[a.Date==last,f],equal_nan=True)
    for goal in [13,14,15]:
        probs=np.tile([.5,.3,.2],(15,1))
        picks,dist=m.toto(probs,4,goal)
        assert sum(len(x)==2 for x in picks)==4 and np.isclose(dist.sum(),1)
        assert np.isclose(dist[15],.8**4*.5**11)
    assert not m.choose(np.array([[.4,.3,.3]]),np.array([[2,3,3]]),.02,5)[1][0]
    print('Gün içi veri, kapanış oranı, bülten, Spor Toto ve PAS kontrolleri geçti.')
if __name__=='__main__':main()
