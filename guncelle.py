"""Football-Data arşivini ve yaklaşan maç listesini yeniler, modeli eğitip YapAiKupon.html dosyasını yazar.

    python guncelle.py              # içinde bulunulan sezon
    python guncelle.py 2526 2627    # belirli sezonlar

İndirme başarısız olursa eski arşiv olduğu gibi kalır. Yazmadan önce arşivin
bir önceki hali yapaikupon_gecmis_cache.yedek.csv olarak saklanır.
"""
import filecmp
import io
import json
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

import pandas as pd
import requests

import web_olustur as web

ADRES = os.environ.get("FOOTBALL_DATA_ADRES", "https://www.football-data.co.uk")
ANA = ["T1", "E0", "E1", "E2", "E3", "EC", "SP1", "SP2", "D1", "D2", "I1", "I2", "F1", "F2", "N1", "B1", "P1", "SC0", "SC1", "SC2", "SC3", "G1"]
EK = ["ARG", "AUT", "BRA", "CHN", "DNK", "FIN", "IRL", "JPN", "MEX", "NOR", "POL", "ROU", "RUS", "SWE", "SWZ", "USA"]
ANAHTAR = ["Date", "league_code", "HomeTeam", "AwayTeam"]
ULKE = {"Argentina": "ARG", "Austria": "AUT", "Brazil": "BRA", "China": "CHN", "Denmark": "DNK", "Finland": "FIN", "Ireland": "IRL", "Japan": "JPN", "Mexico": "MEX",
        "Norway": "NOR", "Poland": "POL", "Romania": "ROU", "Russia": "RUS", "Sweden": "SWE", "Switzerland": "SWZ", "USA": "USA"}


def _indir(yol):
    r = requests.get(f"{ADRES}/{yol}", timeout=25, headers={"User-Agent": "Mozilla/5.0"})
    if r.status_code != 200 or b"<html" in r.content[:300].lower():
        raise OSError(f"HTTP {r.status_code}")
    return pd.read_csv(io.BytesIO(r.content), encoding="utf-8-sig", encoding_errors="replace", low_memory=False)


def _referans(d, kaynaklar):
    """REF_ oranları: sırayla ilk geçerli kaynak. Üç oran hep aynı kaynaktan gelir."""
    ref, ad = pd.DataFrame(float("nan"), d.index, list("HDA")), pd.Series(pd.NA, d.index, dtype=object)
    for etiket, kolon in kaynaklar:
        if all(c in d for c in kolon):
            x = d[kolon].apply(pd.to_numeric, errors="coerce").set_axis(list("HDA"), axis=1)
            al = ad.isna() & (x.gt(1) & x.lt(1000)).all(axis=1)
            ref[al], ad[al] = x[al], etiket
    d[["REF_H", "REF_D", "REF_A"]], d["odds_source"] = ref.to_numpy(), ad


def ana_lig(kod, sezon):
    d = _indir(f"mmz4281/{sezon}/{kod}.csv").dropna(subset=["HomeTeam", "AwayTeam"])
    d["league_code"], d["season_code"], d["season_name"] = kod, str(sezon), f"20{str(sezon)[:2]}/{str(sezon)[2:]}"
    d["source_url"] = f"https://www.football-data.co.uk/mmz4281/{sezon}/{kod}.csv"
    _referans(d, [("Bet365 closing", ["B365CH", "B365CD", "B365CA"]), ("Bet365 pre-closing", ["B365H", "B365D", "B365A"])])
    return d


def ek_lig(kod):
    d = _indir(f"new/{kod}.csv").rename(columns={"Home": "HomeTeam", "Away": "AwayTeam", "HG": "FTHG", "AG": "FTAG", "Res": "FTR"})
    d["league_code"], d["season_code"], d["season_name"] = kod, "2021+", "2021+"
    d["source_url"] = f"https://www.football-data.co.uk/new/{kod}.csv"
    _referans(d, [("Bet365 closing", ["B365CH", "B365CD", "B365CA"]), ("Market average closing", ["AvgCH", "AvgCD", "AvgCA"]), ("Pinnacle closing", ["PSCH", "PSCD", "PSCA"])])
    return d


def _oran(r, *kolonlar):
    """Verilen kaynaklardan ilk eksiksiz oran grubu."""
    for grup in kolonlar:
        x = [pd.to_numeric(r.get(k), errors="coerce") for k in grup]
        if all(pd.notna(v) and 1 < v < 1000 for v in x):
            return [float(v) for v in x]
    return None


def fikstur():
    """Yaklaşan maçlar. Site saatleri İngiltere saatidir; Türkiye saatine çevrilir."""
    liste, hata = [], []
    for yol, ev, dep in (("fixtures.csv", "HomeTeam", "AwayTeam"), ("new_league_fixtures.csv", "Home", "Away")):
        try:
            d = _indir(yol).dropna(subset=["Date", ev, dep])
        except Exception as e:
            hata.append(f"{yol}: {e}")
            continue
        for r in d.to_dict("records"):
            lig = r.get("Div") if "Div" in r else ULKE.get(str(r.get("Country")).strip())
            saatli = isinstance(r.get("Time"), str) and ":" in r["Time"]
            t = pd.to_datetime(f"{r['Date']} {r['Time'] if saatli else '12:00'}", dayfirst=True, errors="coerce")
            if not isinstance(lig, str) or pd.isna(t):
                continue
            t = t.tz_localize("Europe/London", ambiguous=True, nonexistent="shift_forward").tz_convert("Europe/Istanbul")
            liste.append({"lig": lig, "ev": str(r[ev]).strip(), "dep": str(r[dep]).strip(), "tarih": f"{t:%Y-%m-%d}", "saat": f"{t:%H:%M}" if saatli else None,
                          "oran": _oran(r, ("B365H", "B365D", "B365A"), ("AvgH", "AvgD", "AvgA")), "ou": _oran(r, ("B365>2.5", "B365<2.5"), ("Avg>2.5", "Avg<2.5")), "kgo": None})
    liste.sort(key=lambda m: (m["tarih"], m["saat"] or "", m["lig"], m["ev"]))
    return liste, hata


def birlestir(eski, yeniler):
    kolon = list(eski.columns)
    yeni = pd.concat(yeniler, ignore_index=True)
    yeni = yeni[[c for c in kolon if c in yeni]].copy()
    yeni["Date"] = pd.to_datetime(yeni["Date"], format="mixed", dayfirst=True, errors="coerce")
    eski = eski.copy()
    eski["Date"] = pd.to_datetime(eski["Date"], format="mixed", dayfirst=True, errors="coerce")
    yeni = yeni[(yeni.Date >= eski.Date.min()) & pd.to_numeric(yeni.FTHG, errors="coerce").notna()]
    for c in ("league_name", "odds_sport_key"):
        if c in eski:
            yeni[c] = yeni.league_code.map(eski.dropna(subset=[c]).drop_duplicates("league_code").set_index("league_code")[c])
    yeni["source"] = "football-data.co.uk"
    # Yeni dosyada boş gelen alanlarda arşivdeki değer korunur.
    onceki = eski.drop_duplicates(ANAHTAR, keep="last").set_index(ANAHTAR).reindex(pd.MultiIndex.from_frame(yeni[ANAHTAR]))
    for c in onceki:
        yeni[c] = yeni[c].where(yeni[c].notna(), onceki[c].to_numpy()) if c in yeni else onceki[c].to_numpy()
    d = pd.concat([eski, yeni], ignore_index=True).drop_duplicates(ANAHTAR, keep="last")
    d = d.sort_values(["Date", "league_code"], kind="stable")
    d["Date"] = d["Date"].dt.strftime("%d/%m/%Y")
    return d


def main(sezonlar=None):
    b = date.today()
    y = b.year if b.month >= 7 else b.year - 1
    sezonlar = sezonlar or [f"{y % 100:02d}{(y + 1) % 100:02d}"]
    isler = [(ana_lig, k, s) for k in ANA for s in sezonlar] + [(ek_lig, k) for k in EK]

    def calis(i):
        try:
            return i[0](*i[1:]), None
        except Exception as e:
            return None, f"{'-'.join(i[1:])}: {e}"
    with ThreadPoolExecutor(8) as havuz:
        yaklasan = havuz.submit(fikstur)
        sonuc = list(havuz.map(calis, isler))
        mac_listesi, liste_hata = yaklasan.result()
    if mac_listesi:
        alindi = f"{pd.Timestamp.now(tz='Europe/Istanbul'):%Y-%m-%d %H:%M}"
        web.FIKSTUR.write_text(json.dumps({"alindi": alindi, "maclar": mac_listesi}, ensure_ascii=False), encoding="utf-8")
    print(f"{len(mac_listesi)} yaklaşan maç alındı." + (" Alınamayanlar: " + ", ".join(liste_hata) if liste_hata else ""))
    hata = [h for _, h in sonuc if h]
    yeniler = [d for d, _ in sonuc if d is not None and len(d)]
    print(f"{len(yeniler)}/{len(isler)} dosya alındı." + (" Alınamayanlar: " + ", ".join(hata) if hata else ""))
    if not yeniler:
        sys.exit("Hiç dosya alınamadı; arşiv değişmedi.")
    eski = pd.read_csv(web.ARSIV, low_memory=False)
    d = birlestir(eski, yeniler)
    if len(d) < len(eski):
        sys.exit("Birleşen arşiv eskisinden küçük; güvenlik için yazılmadı.")
    veri, _, _ = web.yaz(d)      # önce eğit: hata olursa arşiv değişmeden kalır
    gecici = web.ARSIV.with_suffix(".tmp")
    d.to_csv(gecici, index=False, lineterminator="\n")      # Windows ve GitHub aynı dosyayı üretsin
    if filecmp.cmp(gecici, web.ARSIV, shallow=False):
        gecici.unlink()          # yeni sonuç yok: arşiv ve yedeği olduğu gibi kalır
    else:
        shutil.copy2(web.ARSIV, web.ARSIV.with_name("yapaikupon_gecmis_cache.yedek.csv"))
        gecici.replace(web.ARSIV)
    print(f"Arşiv {len(eski):,} → {len(d):,} maç · son gün {veri['meta']['son']} · YapAiKupon.html güncel.")


if __name__ == "__main__":
    # Otomatik çalışmada pencere yoktur; çıktı guncelleme.log dosyasına yazılır.
    if sys.stdout is None or "--log" in sys.argv:
        sys.stdout = sys.stderr = open(web.KOK / "guncelleme.log", "a", encoding="utf-8", buffering=1)
    print(f"--- {datetime.now():%d.%m.%Y %H:%M}")
    main([x for x in sys.argv[1:] if x != "--log"] or None)
