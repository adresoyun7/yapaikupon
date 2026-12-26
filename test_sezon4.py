"""Model 3.0 ve 4.0'ı aynı maçlarda, sezonları paralel çalıştırarak karşılaştırır.

    python test_sezon4.py            -> sezon_testi_m4.csv
CatBoost yoksa yalnızca piyasa ve Model 4.0 yazılır.
"""
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import motor4 as m4

KOK = Path(__file__).resolve().parent
ANAHTAR = ["Date", "league_code", "HomeTeam", "AwayTeam"]
iki = lambda p: np.column_stack([p, 1 - p])


def sezon(yil):
    warnings.filterwarnings("ignore")
    ham = pd.read_csv(KOK / "yapaikupon_gecmis_cache.csv", low_memory=False)
    t, _ = m4.tablo(ham)
    test, p, s, _ = m4.sezon_testi(t[t.sezon <= yil], yil)
    test = test.reset_index(drop=True)
    model = {"MS": {"Piyasa": test[["mH", "mD", "mA"]].to_numpy(), "Model 4.0": p["MS"], "Model 4.0 (oransız)": s["MS"]},
             "2,5 gol": {"Model 4.0": iki(p["UST"]), "Model 4.0 (oransız)": iki(s["UST"])},
             "KG": {"Model 4.0": iki(p["KG"]), "Model 4.0 (oransız)": iki(s["KG"])}}
    sec = test.b365.to_numpy()
    try:
        import model3 as m3
        d = ham[ham.season_code.astype(str).str.isdigit()].copy()
        d["Date"] = pd.to_datetime(d.Date, format="mixed", dayfirst=True)
        a, b, c, *_ = m3.estimate(*m3.prepare(d), yil)
        konum = test[ANAHTAR].reset_index().merge(a[ANAHTAR].reset_index(), on=ANAHTAR, suffixes=("", "_3"))
        i, j = konum["index"].to_numpy(), konum["index_3"].to_numpy()
        for k in model:
            for ad, q in (("Model 3.0", b[k]), *((("Eski gol modeli", c[k][0]),) if k != "MS" else ())):
                z = np.full((len(test), q.shape[1]), np.nan)
                z[i] = q[j]
                model[k][ad] = z
        sec = np.isin(np.arange(len(test)), i)
    except ImportError:
        pass
    satir = []
    for k, kol in (("MS", "y"), ("2,5 gol", "y_ust"), ("KG", "y_kg")):
        y = test[kol].to_numpy()[sec]
        for ad, q in model[k].items():
            q = q[sec]
            satir.append([yil, k, ad, len(y), round((q.argmax(1) == y).mean() * 100, 2), round(m4.logloss(q, y), 6)])
    return satir


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as havuz:
        sonuc = [r for blok in havuz.map(sezon, (2023, 2024, 2025, 2026)) for r in blok]
    df = pd.DataFrame(sonuc, columns=["Sezon", "Pazar", "Model", "Maç", "İsabet %", "Log loss"])
    df.to_csv(KOK / "sezon_testi_m4.csv", index=False, encoding="utf-8-sig")
    print(df.to_string(index=False))
