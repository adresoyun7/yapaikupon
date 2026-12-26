"""Model 4.0 kontrolleri.

    python kontrol4.py

1) Aynı günün sonucu ve kapanış oranı maç öncesi özelliklere sızmıyor mu?
2) Canlı fikstür hesabı arşiv hesabıyla aynı mı?
3) Tarayıcı motoru Python ile aynı sonucu veriyor mu? web/kontrol.html yazılır; tarayıcıda aç.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import motor4 as m4
import web_olustur as web

KOK = Path(__file__).resolve().parent
SAYFA = """<!DOCTYPE html><html lang="tr"><meta charset="utf-8"><title>Motor kontrolü</title>
<body style="font:18px system-ui;padding:32px"><p id="s">Hesaplanıyor…</p><script src="veri.js"></script><script src="motor.js"></script><script>
const T=__VERI__;let h=0,bos=0;
for(const[m,b]of T){const t=Motor.tahmin(VERI,m);if(!t){bos++;continue}
[t.lamH,t.lamA,...t.ms,t.ust,t.kg].forEach((x,i)=>h=Math.max(h,Math.abs(x-b[i])));
const M=Motor.uyumlu(t.lamH,t.lamA,t.ms,t.ust,t.kg,VERI.model.rho),P=Motor.pazarlar(M);h=Math.max(h,Math.abs(P[0].p-b[2]),Math.abs(P.find(x=>x.kod==='ust').p-b[5]),Math.abs(P.find(x=>x.kod==='kgv').p-b[6]))}
// Spor Toto araması, 8 maçlık kuponlarda kaba kuvvetle karşılaştırılır
let kotu=0,tohum=7;const r=()=>(tohum=tohum*16807%2147483647)/2147483647;
for(let n=0;n<12;n++){const p=[...Array(8)].map(()=>{const a=[r()+.3,r()*.6+.2,r()+.1],s=a[0]+a[1]+a[2];return a.map(x=>x/s)}),B=[6,12,24,36][n%4],H=6+n%2;
const deg=I=>{const d=Motor.dagilim(I.map((s,i)=>s.reduce((a,k)=>a+p[i][k],0)));return d.slice(H).reduce((a,b)=>a+b,0)},S=p.map(x=>[0,1,2].sort((a,b)=>x[b]-x[a]));let en=0;
for(let k=0;k<3**8;k++){let q=k,c=1;const I=S.map(s=>{const z=q%3+1;q=q/3|0;c*=z;return s.slice(0,z)});if(c<=B)en=Math.max(en,deg(I))}
if(en-deg(Motor.toto(p,B,H))>1e-9)kotu++}
window.SONUC={fark:h,mac:T.length,bos,totoKotu:kotu};
document.getElementById('s').textContent=(h<1e-3&&!bos&&!kotu?'GEÇTİ':'KALDI')+' · '+T.length+' maçta en büyük fark '+h.toExponential(2)+' · eşleşmeyen '+bos+' · Spor Toto en iyiyi kaçıran '+kotu+'/12';
</script></body></html>"""


def main():
    ham = pd.read_csv(KOK / "yapaikupon_gecmis_cache.csv", low_memory=False)
    d = m4.temizle(ham).iloc[:4500]
    son = d.Date.max()
    a, _ = m4.tablo(d)
    b = d.copy()
    b.loc[b.Date == son, ["FTHG", "FTAG", "HST", "AST", "HS", "HC"]] = [9, 7, 22, 20, 33, 15]
    b[["B365CH", "B365CD", "B365CA"]] = [1.05, 18, 19]
    b, _ = m4.tablo(b)
    kol = [*m4.Durum.KOLON, "mH", "mD", "mA", "mlh", "mla"]
    assert (a.Date == son).any()
    np.testing.assert_allclose(a[kol], b[kol], equal_nan=True)
    _, once = m4.tablo(d[d.Date < son])
    s = a[(a.Date == son) & a.b365]
    c = web.canli_ozellik(once, s[["Date", "league_code", "HomeTeam", "AwayTeam", "oH", "oD", "oA"]])
    np.testing.assert_allclose(s[kol].to_numpy(float), c[kol].to_numpy(float), equal_nan=True)
    print("Sızıntı ve canlı fikstür kontrolleri geçti.")

    veri, durum, model = web.yaz(ham)
    rng = np.random.default_rng(4)
    satir = []
    for kod, l in veri["ligler"].items():
        ad = [x[0] for x in l["t"]]
        for i in range(10):
            e, f = rng.choice(ad, 2, replace=False)
            p = rng.dirichlet([6, 4, 4.5]) * 1.06
            gun = pd.Timestamp(veri["meta"]["son"]) + pd.Timedelta(int(rng.integers(1, 140)), unit="D")
            satir.append([gun, kod, str(e), str(f), *(np.round(1 / p, 2) if i % 3 else [np.nan] * 3)])
    q = pd.DataFrame(satir, columns=["Date", "league_code", "HomeTeam", "AwayTeam", "oH", "oD", "oA"])
    q = web.canli_ozellik(durum, q)
    var = q.oH.notna().to_numpy()
    liste = []
    for sec, oranli in ((var, True), (~var, False)):
        z = q[sec]
        t = m4.tahmin(model, z, oranli)
        for r, lam, ms, u, k in zip(z.itertuples(), t["lam"], t["MS"], t["UST"], t["KG"]):
            liste.append([{"lig": r.league_code, "ev": r.HomeTeam, "dep": r.AwayTeam, "tarih": str(r.Date.date()),
                           "oran": [r.oH, r.oD, r.oA] if oranli else None}, [*map(float, lam), *map(float, ms), float(u), float(k)]])
    (web.WEB / "kontrol.html").write_text(SAYFA.replace("__VERI__", json.dumps(liste, ensure_ascii=False)), encoding="utf-8")
    print(f"{len(liste)} maçlık karşılaştırma yazıldı. web/kontrol.html dosyasını tarayıcıda aç.")


if __name__ == "__main__":
    main()
