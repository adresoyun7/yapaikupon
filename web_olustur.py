"""Arşivi eğitir ve tarayıcı uygulamasının verisini (web/veri.js) üretir.

    python web_olustur.py

Sonra web/index.html dosyasına çift tıklamak yeterlidir; sunucu gerekmez.
"""
import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd

import motor4 as m4

KOK = Path(__file__).resolve().parent
ARSIV = KOK / "yapaikupon_gecmis_cache.csv"
WEB = KOK / "web"
TEK = KOK / "YapAiKupon.html"
FIKSTUR = KOK / "gunun_maclari.json"
# Streamlit içinde gömülü sayfa, uygulamanın lacivert paletini kullanır.
LACIVERT = """:root{--bg:light-dark(#f6f8fc,#07111f);--panel:light-dark(#eef3fb,#0f1b31);--ust:light-dark(#fff,#13223d);--ink:light-dark(#0f172a,#f8fafc);--soluk:light-dark(#475569,#9db2d1);
--cizgi:light-dark(#d6e0ef,#223c63);--saha:light-dark(#0a1830,#0a1830);--dugme:light-dark(#1d4ed8,#2f6fd6);--isi:light-dark(#1d4ed8,#3b82f6);--kart:#facc15}"""


def _y(x, n=4):
    return round(float(x), n)


def canli_ozellik(durum, maclar):
    """maclar: Date, league_code, HomeTeam, AwayTeam, oH, oD, oA (oran yoksa NaN). Durum değişmez."""
    q = maclar.reset_index(drop=True).copy()
    d, z = copy.copy(durum), []
    d.l = copy.deepcopy(durum.l)
    for r in q.itertuples():
        # Sezon arası düzeltmesi durumu değiştirir; her maç takımın temiz kopyasıyla hesaplanır.
        d.t = {ad: copy.deepcopy(durum.t[ad]) for ad in (r.HomeTeam, r.AwayTeam) if ad in durum.t}
        z.append(d.ozellik(r.HomeTeam, r.AwayTeam, r.league_code, r.Date.to_pydatetime()))
    q = pd.concat([q, pd.DataFrame(z, columns=d.KOLON)], axis=1)
    q[["mH", "mD", "mA"]] = m4.marjsiz(q[["oH", "oD", "oA"]].to_numpy(float))
    q[["mlh", "mla"]] = m4.lambda_coz(q[["mH", "mD", "mA"]].to_numpy(float))
    return q


def _karne(testler):
    """Sezon dışı tahminlerden kalibrasyon, lig ve oran karşılaştırması."""
    q = pd.concat(testler, ignore_index=True)
    kal = {}
    for ad, p, y in (("MS", q[["p1", "px", "p2"]].to_numpy().max(1), q[["p1", "px", "p2"]].to_numpy().argmax(1) == q.y),
                     ("UST", np.maximum(q.pu, 1 - q.pu), (q.pu >= .5) == (q.y_ust == 0)),
                     ("KG", np.maximum(q.pk, 1 - q.pk), (q.pk >= .5) == (q.y_kg == 0))):
        z = pd.DataFrame({"p": np.asarray(p, float), "d": np.asarray(y, float)})
        z["b"] = (z.p * 20).astype(int)
        g = z.groupby("b").agg(n=("p", "size"), p=("p", "mean"), d=("d", "mean"))
        kal[ad] = [[_y(r.p), _y(r.d), int(r.n)] for r in g.itertuples() if r.n >= 60]
    lig = []
    for kod, g in q.groupby("league_code"):
        lig.append([kod, len(g), _y((g[["p1", "px", "p2"]].to_numpy().argmax(1) == g.y).mean()),
                    _y(((g.pu >= .5) == (g.y_ust == 0)).mean()), _y(((g.pk >= .5) == (g.y_kg == 0)).mean()),
                    _y(((g.FTHG + g.FTAG)).mean(), 2)])
    b = q[q.b365]
    ev = (b[["p1", "px", "p2"]].to_numpy() * b[["oH", "oD", "oA"]].to_numpy() - 1).max(1)
    return {"kalibrasyon": kal, "ligler": lig, "deger": {"mac": int(len(b)), "arti": int((ev >= 0).sum()), "arti2": int((ev >= .02).sum())}}


def fikstur_oku():
    """(bugünden sonraki maçlar, listenin alındığı an). İkisi de Türkiye saatine göre; bilgisayarın saat dilimine bağlı değil."""
    if not FIKSTUR.exists():
        return [], ""
    d = json.loads(FIKSTUR.read_text(encoding="utf-8"))
    bugun = f"{pd.Timestamp.now(tz='Europe/Istanbul'):%Y-%m-%d}"
    return [m for m in d["maclar"] if m["tarih"] >= bugun], d["alindi"]


def paket(ham):
    t, durum = m4.tablo(ham)
    model = m4.egit(t)
    son = t.Date.max()
    adlar = ham.dropna(subset=["league_name"]).drop_duplicates("league_code").set_index("league_code").league_name.to_dict() if "league_name" in ham else {}

    maclar = {}
    for r in t[t.Date > son - pd.Timedelta(500, unit="D")].itertuples():
        g = str(r.Date.date())
        maclar.setdefault(r.HomeTeam, []).append([g, 1, r.AwayTeam, int(r.FTHG), int(r.FTAG)])
        maclar.setdefault(r.AwayTeam, []).append([g, 0, r.HomeTeam, int(r.FTAG), int(r.FTHG)])
    ligler = {}
    for ad, s in durum.t.items():
        if s["son"] is None or (son - s["son"]).days > 400:
            continue
        l = durum.l[s["lig"]]
        kayit = ligler.setdefault(s["lig"], {"ad": adlar.get(s["lig"], s["lig"]), "l": [_y(l[k], 6) for k in ("mu", "ev", "mu_p", "ev_p")], "t": []})
        kayit["t"].append([ad, str(s["son"].date()), s["n"], *[_y(s[k], 6) for k in ("h", "s", "hp", "sp")], _y(s["elo"], 1), _y(s["form"], 4),
                           [_y(v, 5) for v in s["ew"]], s["nw"], maclar.get(ad, [])[-8:]])
    for v in ligler.values():
        v["t"].sort(key=lambda x: x[0])

    testler, ornek = [], []
    sezonlar = sorted(s for s in t.sezon.unique() if s >= t.sezon.min() + 2)
    for yil in sezonlar:
        test, p, _, _ = m4.sezon_testi(t[t.sezon <= yil], yil)
        z = test.reset_index(drop=True)
        z[["p1", "px", "p2"]], z["pu"], z["pk"], z[["L1", "L2"]] = p["MS"], p["UST"], p["KG"], p["lam"]
        testler.append(z)
    # Arşiv görünümü: son sezonun, o sezon hiç görülmeden üretilmiş tahminleri.
    for r in testler[-1].tail(1200).itertuples():
        ornek.append([str(r.Date.date()), r.league_code, r.HomeTeam, r.AwayTeam, int(r.FTHG), int(r.FTAG), _y(r.L1), _y(r.L2),
                      _y(r.p1), _y(r.px), _y(r.p2), _y(r.pu), _y(r.pk), _y(r.mH), _y(r.mD), _y(r.mA)])
    kiyas = []
    dosya = KOK / "sezon_testi_m4.csv"
    if dosya.exists():
        kiyas = pd.read_csv(dosya).values.tolist()
    fikstur, alindi = fikstur_oku()
    return {"fikstur": fikstur, "meta": {"liste": alindi, "surum": m4.SURUM, "son": str(son.date()), "mac": int(len(t)), "ilk": str(t.Date.min().date()), "egitim": model["n"]},
            "model": {k: ({a: b for a, b in v.items() if not a.endswith("_kov")} if isinstance(v, dict) else v) for k, v in model.items()},
            "ayar": {"ara": durum.a.ara_gun, "k": durum.a.ara_kucultme, "kp": durum.a.ara_kucultme_p, "kuc": durum.a.kucultme},
            "ligler": ligler, "ornek": ornek, "karne": _karne(testler), "kiyas": kiyas}, durum, model


def yaz(ham, hedef=WEB / "veri.js"):
    veri, durum, model = paket(ham)
    hedef.parent.mkdir(exist_ok=True)
    metin = json.dumps(veri, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    gecici = hedef.with_suffix(".tmp")
    gecici.write_text("window.VERI=" + metin + ";\n", encoding="utf-8")
    gecici.replace(hedef)
    if hedef == WEB / "veri.js" and (WEB / "index.html").exists():
        TEK.write_text(tek_dosya(), encoding="utf-8")
    return veri, durum, model


def tek_dosya(bulten=None, tema=None):
    """index.html + motor.js + veri.js birleşik HTML metni (YapAiKupon.html ve Streamlit gömmesi için)."""
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for ad in ("veri.js", "motor.js"):
        html = html.replace(f'<script src="{ad}"></script>', "<script>" + (WEB / ad).read_text(encoding="utf-8") + "</script>")
    if tema in ("light", "dark"):
        html = html.replace('<html lang="tr">', f'<html lang="tr" data-theme="{tema}">', 1)
        html = html.replace("</style>", LACIVERT + "</style>", 1)
    ek = json.dumps(bulten or [], ensure_ascii=False).replace("</", "<\\/")
    return html.replace("<!--DIS_BULTEN-->", f"<script>window.DIS_BULTEN={ek};window.GOMULU=true</script>")


if __name__ == "__main__":
    v, _, _ = yaz(pd.read_csv(ARSIV, low_memory=False))
    print(f"web/veri.js hazır · {v['meta']['mac']:,} maç · son gün {v['meta']['son']} · {sum(len(l['t']) for l in v['ligler'].values())} takım · {(WEB / 'veri.js').stat().st_size / 1024:.0f} KB")
