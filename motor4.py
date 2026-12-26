"""YapAiKupon · Tahmin Motoru 4.0

Model 3.0'dan farkları
----------------------
1. Piyasa oranından gol beklentisi çıkarılır: marjsız 1/X/2 olasılıkları
   Dixon-Coles skor matrisine tersten oturtulup maça özel λ_ev ve λ_dep bulunur.
2. Takım gücü iki ayrı kaynaktan izlenir: sahadaki sonuç (gol + isabetli şut)
   ve geçmiş maçların oranları. İkincisi çok daha az gürültülüdür; oran
   girilmeyen maçta da anlamlı tahmin üretir.
3. Maç sonucu katmanı eğitilirken geçmiş maçların KAPANIŞ oranı yumuşak hedef
   olarak kullanılır. Kapanış oranı hiçbir zaman girdi değildir.
4. Bütün pazarlar tek bir skor matrisinden çıkar, çelişen tahmin oluşmaz.
5. Model düz JSON'a aktarılır; aynı hesap tarayıcıda JavaScript ile çalışır.

Streamlit'e bağlı değildir. Yalnızca numpy + pandas gerekir.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd

SURUM = "m4-2026.12.26"
RHO = -0.06
G = 10
_LG = np.array([math.lgamma(k + 1) for k in range(G + 1)])
_I = np.arange(G + 1)[:, None]
_J = np.arange(G + 1)[None, :]
M_EV, M_X, M_DEP = (_I > _J), (_I == _J), (_I < _J)
M_UST, M_KG = (_I + _J >= 3), ((_I > 0) & (_J > 0))

# Takım başına üstel ağırlıklı ortalaması tutulan istatistikler (atılan, yenilen).
ISTATISTIK = [("gol", "FTHG", "FTAG"), ("isabet", "HST", "AST"), ("sut", "HS", "AS"), ("korner", "HC", "AC")]


@dataclass
class Ayar:
    ogrenme: float = 0.03         # sahadaki sonuçtan güç güncelleme hızı
    ogrenme_p: float = 0.19       # geçmiş oranlardan güç güncelleme hızı
    gol_agirligi: float = 0.40    # hedef = w·gol + (1-w)·isabetli şut × dönüşüm
    lig_ogrenme: float = 0.002
    ara_gun: int = 50
    ara_kucultme: float = 0.80
    ara_kucultme_p: float = 0.92
    kademe: float = 0.22
    yari_omur: float = 10.0       # EWMA yarı ömrü (maç)
    kucultme: float = 6.0         # az maçlı takımları lig ortalamasına çekme
    elo_k: float = 20.0
    elo_ev: float = 55.0


# --------------------------------------------------------------------------- olasılık araçları

def marjsiz(oranlar, iterasyon=30):
    """Power yöntemi: Σ (1/o)^k = 1. Geçersiz satırlar NaN döner."""
    o = np.atleast_2d(np.asarray(oranlar, float))
    ok = np.isfinite(o).all(1) & (np.nan_to_num(o) > 1).all(1)
    lq = np.log(1 / np.where(ok[:, None], o, 2.0 if o.shape[1] == 2 else 3.0))
    k = np.ones(len(o))
    for _ in range(iterasyon):
        q = np.exp(k[:, None] * lq)
        k = np.clip(k - (q.sum(1) - 1) / (q * lq).sum(1), 0.2, 5)
    p = np.exp(k[:, None] * lq)
    p /= p.sum(1, keepdims=True)
    p[~ok] = np.nan
    return p


def matris(lh, la, rho=RHO):
    lh, la = np.atleast_1d(np.asarray(lh, float)), np.atleast_1d(np.asarray(la, float))
    g = np.arange(G + 1)
    ph = np.exp(g * np.log(lh)[:, None] - lh[:, None] - _LG)
    pa = np.exp(g * np.log(la)[:, None] - la[:, None] - _LG)
    m = ph[:, :, None] * pa[:, None, :]
    m[:, 0, 0] *= np.maximum(1 - lh * la * rho, 1e-6)
    m[:, 0, 1] *= np.maximum(1 + lh * rho, 1e-6)
    m[:, 1, 0] *= np.maximum(1 + la * rho, 1e-6)
    m[:, 1, 1] *= max(1 - rho, 1e-6)
    return m / m.sum((1, 2), keepdims=True)


def ozet(m):
    f = lambda k: (m * k).sum((1, 2))
    return np.column_stack([f(M_EV), f(M_X), f(M_DEP), f(M_UST), f(M_KG)])


def lambda_coz(p, rho=RHO, iterasyon=14):
    """Marjsız 1/X/2 olasılığını veren (λ_ev, λ_dep). Sönümlü Newton."""
    p = np.asarray(p, float)
    cikti = np.full((len(p), 2), np.nan)
    ok = np.isfinite(p).all(1)
    q = p[ok]
    if not len(q):
        return cikti
    x = np.column_stack([np.log(1.35) + 0.9 * (q[:, 0] - q[:, 2]), np.log(1.35) - 0.9 * (q[:, 0] - q[:, 2])])
    hedef = q[:, [0, 2]]
    e = 1e-4
    def F(z):
        s = ozet(matris(np.exp(z[:, 0]), np.exp(z[:, 1]), rho))
        return s[:, [0, 2]]
    for _ in range(iterasyon):
        f0 = F(x)
        r = f0 - hedef
        if np.abs(r).max() < 1e-7:
            break
        a = (F(x + [e, 0]) - f0) / e
        b = (F(x + [0, e]) - f0) / e
        det = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
        det = np.where(np.abs(det) < 1e-6, 1e-6, det)
        dx = np.column_stack([(b[:, 1] * r[:, 0] - b[:, 0] * r[:, 1]) / det, (a[:, 0] * r[:, 1] - a[:, 1] * r[:, 0]) / det])
        x = np.clip(x - np.clip(dx, -0.4, 0.4), math.log(0.08), math.log(6))
    cikti[ok] = np.exp(x)
    return cikti


def logloss(p, y):
    return float(-np.log(np.clip(p[np.arange(len(y)), y], 1e-9, 1)).mean())


def lojit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


# --------------------------------------------------------------------------- veri

def temizle(gecmis):
    d = gecmis.copy()
    if not pd.api.types.is_datetime64_any_dtype(d["Date"]):
        d["Date"] = pd.to_datetime(d["Date"], format="mixed", dayfirst=True, errors="coerce")
    d["Date"] = d["Date"].dt.normalize()
    sayisal = {"FTHG", "FTAG"} | {c for s in ISTATISTIK for c in s[1:]}
    sayisal |= {f"{k}{s}" for k in ("B365", "Avg", "PS", "REF_", "B365C", "AvgC", "PSC") for s in "HDA"}
    for c in sayisal:
        d[c] = pd.to_numeric(d[c], errors="coerce") if c in d else np.nan
    d = d.dropna(subset=["Date", "HomeTeam", "AwayTeam", "league_code", "FTHG", "FTAG"])
    d = d.drop_duplicates(["Date", "league_code", "HomeTeam", "AwayTeam"], keep="last")
    d = d.sort_values(["Date", "league_code", "HomeTeam"], kind="stable").reset_index(drop=True)
    d["sezon"] = d.Date.dt.year - (d.Date.dt.month < 7).astype(int)
    return d


def _ilk_gecerli(d, onekler):
    p = np.full((len(d), 3), np.nan)
    for k in onekler:
        eksik = np.isnan(p).any(1)
        if not eksik.any():
            break
        q = marjsiz(d[[k + s for s in "HDA"]].to_numpy())
        p[eksik] = q[eksik]
    return p


def piyasa(d):
    """(maç öncesi olasılık, kapanış olasılığı). Eski arşivde maç öncesi yoksa REF kullanılır."""
    acilis = _ilk_gecerli(d, ["B365", "Avg", "PS", "REF_"])
    kapanis = _ilk_gecerli(d, ["PSC", "AvgC", "B365C"])
    return acilis, kapanis


# --------------------------------------------------------------------------- takım durumu

class Durum:
    """Maçları tarih sırasıyla işler. Aynı günün maçları önce tahmin edilir, sonra öğrenilir."""

    def __init__(self, ayar=None):
        self.a = ayar or Ayar()
        self.t = {}      # takım -> durum sözlüğü
        self.l = {}      # lig -> durum sözlüğü
        self.w = 1 - 0.5 ** (1 / self.a.yari_omur)

    def lig(self, k):
        if k not in self.l:
            self.l[k] = {"mu": math.log(1.30), "ev": 0.26, "donusum": 0.30, "mu_p": math.log(1.33), "ev_p": 0.24,
                         "ort": [1.33, 4.4, 12.5, 5.0], "n": 0}
        return self.l[k]

    def takim(self, ad, kod, tarih):
        """Durumun kopyası değil kendisi; sezon arası ve lig değişimi burada uygulanır."""
        a, t = self.a, self.t.get(ad)
        if t is None:
            t = self.t[ad] = {"lig": kod, "son": None, "onceki": [], "n": 0, "h": -0.10, "s": -0.10, "hp": -0.10, "sp": -0.10,
                              "elo": 1500.0, "form": 0.0, "ew": [0.0] * 8, "nw": [0.0] * 4}
            return t
        if t["lig"] != kod:
            e, y = _kademe(t["lig"]), _kademe(kod)
            if e[0] == y[0]:
                k = a.kademe * (e[1] - y[1])
                for f in ("h", "s", "hp", "sp"):
                    t[f] -= k
            t["lig"] = kod
        if t["son"] is not None and (tarih - t["son"]).days > a.ara_gun and t.get("ara") != t["son"]:
            t["h"] *= a.ara_kucultme; t["s"] *= a.ara_kucultme
            t["hp"] *= a.ara_kucultme_p; t["sp"] *= a.ara_kucultme_p
            t["form"] *= 0.5
            t["ara"] = t["son"]
        return t

    def ozellik(self, ev, dep, kod, tarih):
        te, td, l = self.takim(ev, kod, tarih), self.takim(dep, kod, tarih), self.lig(kod)
        lh = math.exp(l["mu"] + l["ev"] / 2 + te["h"] - td["s"]); la = math.exp(l["mu"] - l["ev"] / 2 + td["h"] - te["s"])
        ph = math.exp(l["mu_p"] + l["ev_p"] / 2 + te["hp"] - td["sp"]); pa = math.exp(l["mu_p"] - l["ev_p"] / 2 + td["hp"] - te["sp"])
        kir = lambda x: min(max(x, 0.08), 6.0)
        def dinlenme(t):
            return 14 if t["son"] is None else min(max((tarih - t["son"]).days, 0), 14)
        def yuk(t):
            return 60 if len(t["onceki"]) < 3 else min((tarih - t["onceki"][0]).days, 60)
        def ew(t):
            c = []
            for i in range(4):
                b = t["nw"][i] / (t["nw"][i] + self.a.kucultme)
                c += [t["ew"][2 * i] * b, t["ew"][2 * i + 1] * b]
            return c
        return [kir(lh), kir(la), kir(ph), kir(pa), te["elo"] - td["elo"], te["form"], td["form"], dinlenme(te), dinlenme(td),
                yuk(te), yuk(td), te["n"], td["n"], l["mu"], l["ev"], *ew(te), *ew(td)]

    KOLON = (["lh", "la", "ph", "pa", "elo", "form_h", "form_a", "din_h", "din_a", "yuk_h", "yuk_a", "n_h", "n_a", "mu", "evav"]
             + [f"{s}{y}_{t}" for t in "ha" for s in ("gol", "isabet", "sut", "korner") for y in ("A", "Y")])

    def ogren(self, ev, dep, kod, tarih, gh, ga, ist, mkt):
        """ist: [(ev, dep)] ISTATISTIK sırasıyla; mkt: piyasa (λ_ev, λ_dep) veya NaN."""
        a = self.a
        te, td, l = self.takim(ev, kod, tarih), self.takim(dep, kod, tarih), self.lig(kod)
        oz = self.ozellik(ev, dep, kod, tarih)
        hst, ast = ist[1]
        if hst == hst and ast == ast:
            yh = a.gol_agirligi * gh + (1 - a.gol_agirligi) * l["donusum"] * hst
            ya = a.gol_agirligi * ga + (1 - a.gol_agirligi) * l["donusum"] * ast
            if hst + ast > 0:
                l["donusum"] = 0.995 * l["donusum"] + 0.005 * (gh + ga) / (hst + ast)
        else:
            yh, ya = gh, ga
        eh, ea = yh - oz[0], ya - oz[1]
        te["h"] += a.ogrenme * eh; td["s"] -= a.ogrenme * eh
        td["h"] += a.ogrenme * ea; te["s"] -= a.ogrenme * ea
        l["mu"] += a.lig_ogrenme * (eh + ea) / 2; l["ev"] += a.lig_ogrenme * (eh - ea) / 2
        if mkt[0] == mkt[0]:
            rh, ra = math.log(mkt[0] / oz[2]), math.log(mkt[1] / oz[3])
            te["hp"] += a.ogrenme_p * rh; td["sp"] -= a.ogrenme_p * rh
            td["hp"] += a.ogrenme_p * ra; te["sp"] -= a.ogrenme_p * ra
            l["mu_p"] += 0.004 * (rh + ra) / 2; l["ev_p"] += 0.004 * (rh - ra) / 2
        bek = 1 / (1 + 10 ** (-(te["elo"] - td["elo"] + a.elo_ev) / 400))
        r = (1.0 if gh > ga else 0.5 if gh == ga else 0.0) - bek
        te["elo"] += a.elo_k * r; td["elo"] -= a.elo_k * r
        te["form"] += self.w * (r - te["form"]); td["form"] += self.w * (-r - td["form"])
        for i, (x, y) in enumerate(ist):
            if x == x and y == y:
                o = l["ort"][i]
                for t, f, g in ((te, x, y), (td, y, x)):
                    t["ew"][2 * i] += self.w * (f / o - 1 - t["ew"][2 * i])
                    t["ew"][2 * i + 1] += self.w * (g / o - 1 - t["ew"][2 * i + 1])
                    t["nw"][i] += 1
                l["ort"][i] += 0.004 * ((x + y) / 2 - o)
        for t in (te, td):
            t["son"] = tarih; t["n"] += 1
            t["onceki"] = (t["onceki"] + [tarih])[-3:]
        l["n"] += 1

    def isle(self, d, lam_mkt):
        z = np.full((len(d), len(self.KOLON)), np.nan)
        ist = np.stack([d[[h, a]].to_numpy(float) for _, h, a in ISTATISTIK], 1).tolist()
        kol = list(zip(d.HomeTeam, d.AwayTeam, d.league_code, [x.to_pydatetime() for x in d.Date],
                       d.FTHG.astype(float), d.FTAG.astype(float)))
        lam = lam_mkt.tolist()
        i, n = 0, len(d)
        while i < n:
            j = i
            while j < n and kol[j][3] == kol[i][3]:
                z[j] = self.ozellik(*kol[j][:4])
                j += 1
            for k in range(i, j):
                self.ogren(*kol[k], ist[k], lam[k])
            i = j
        return pd.DataFrame(z, columns=self.KOLON, index=d.index)


def _kademe(kod):
    r = "".join(c for c in str(kod) if c.isdigit())
    return "".join(c for c in str(kod) if not c.isdigit()), int(r) if r else 0


def tablo(gecmis, ayar=None):
    """Maç öncesi özellikler + hedefler. (tablo, durum) döner."""
    d = temizle(gecmis)
    acilis, kapanis = piyasa(d)
    lam = lambda_coz(acilis)
    durum = Durum(ayar)
    z = durum.isle(d, lam)
    t = pd.concat([d[["Date", "sezon", "league_code", "HomeTeam", "AwayTeam", "FTHG", "FTAG"]], z], axis=1)
    t[["mH", "mD", "mA"]] = acilis
    t[["kH", "kD", "kA"]] = kapanis
    t[["mlh", "mla"]] = lam
    t[["HST", "AST"]] = d[["HST", "AST"]]
    t["b365"] = (d[["B365H", "B365D", "B365A"]] > 1).all(axis=1)
    t[["oH", "oD", "oA"]] = d[["B365H", "B365D", "B365A"]].to_numpy()
    t["y"] = np.select([t.FTHG > t.FTAG, t.FTHG == t.FTAG], [0, 1], 2)
    t["y_ust"] = np.where(t.FTHG + t.FTAG >= 3, 0, 1)
    t["y_kg"] = np.where((t.FTHG > 0) & (t.FTAG > 0), 0, 1)
    return t, durum


# --------------------------------------------------------------------------- model

LAM_AD = ["sabit", "ev", "mkt_kendi", "mkt_rakip", "guc_kendi", "guc_rakip", "saha_kendi", "saha_rakip",
          "isabetA_kendi", "isabetY_rakip", "golA_kendi", "golY_rakip", "mevsim_cos", "mevsim_sin"]
ORANLI = list(range(14))
ORANSIZ = [i for i in ORANLI if i not in (2, 3)]
_ln = lambda p: np.log(np.clip(p, 1e-6, None))


def lam_ozellik(q):
    """Önce ev, sonra deplasman golü için satırlar: (2n, 14)."""
    gun = q.Date.dt.dayofyear.to_numpy() / 365.25 * 2 * np.pi
    blok = []
    for i, (a, b) in enumerate((("h", "a"), ("a", "h"))):
        x = [np.ones(len(q)), np.full(len(q), 1.0 - i)]
        for h, k in (("mlh", "mla"), ("ph", "pa"), ("lh", "la")):
            iki = (np.log(q[h].to_numpy(float)), np.log(q[k].to_numpy(float)))
            x += [iki[i], iki[1 - i]]
        x += [q["isabetA_" + a], q["isabetY_" + b], q["golA_" + a], q["golY_" + b], np.cos(gun), np.sin(gun)]
        blok.append(np.column_stack(x))
    return np.vstack(blok).astype(float)


def _poisson(X, y, ceza):
    o, s = X.mean(0), X.std(0)
    s[s < 1e-9] = 1; o[0] = 0; s[0] = 1
    Z = (X - o) / s
    b = np.zeros(Z.shape[1]); b[0] = math.log(y.mean())
    P = np.eye(len(b)) * ceza; P[0, 0] = 0
    for _ in range(15):
        m = np.exp(Z @ b)
        d = np.linalg.solve((Z * m[:, None]).T @ Z + P, Z.T @ (y - m) - P @ b)
        b += d
        if np.abs(d).max() < 1e-9:
            break
    ham = b / s
    ham[0] = b[0] - (b[1:] * o[1:] / s[1:]).sum()
    return ham


def _yumusak(u):
    u = u - u.max(1, keepdims=True)
    p = np.exp(u)
    return p / p.sum(1, keepdims=True)


def _lojit_egit(X, ofs, Y, ceza, merkez=None):
    """Ofsetli koşullu lojit; Y olasılık (yumuşak hedef) olabilir. (β, kovaryans)"""
    n, K, F = X.shape
    c = np.zeros(F) if merkez is None else np.asarray(merkez, float)
    b = c.copy()
    for tur in range(40):
        p = _yumusak(ofs + X @ b)
        xb = np.einsum("nk,nkf->nf", p, X)
        H = np.einsum("nk,nkf,nkg->fg", p, X, X, optimize=True) - xb.T @ xb + ceza * np.eye(F)
        d = np.linalg.solve(H, np.einsum("nk,nkf->f", Y - p, X) - ceza * (b - c))
        b = b + d
        if np.abs(d).max() < 1e-9:
            break
    return b, np.linalg.inv(H)


def _ms_ozellik(m, s, g):
    """m: piyasa, s: gol katmanı, g: güç katmanı (n,3)."""
    X = np.zeros((len(m), 3, 5))
    X[:, :, 0] = _ln(s) - _ln(m)
    X[:, :, 1] = _ln(g) - _ln(m)
    X[:, 1, 2] = 1
    X[:, 0, 3] = 1
    X[:, :, 4] = _ln(m)
    return X


def _iki(p):
    """İkili pazar için (n,2,2) özellik: lojit ve sabit."""
    X = np.zeros((len(p), 2, 2))
    X[:, 0, 0] = lojit(p)
    X[:, 0, 1] = 1
    return X


def _uygun(t):
    return t[(t.n_h >= 8) & (t.n_a >= 8) & t.mlh.notna()]


def egit(t, ceza=2000.0, ceza_ms=50.0, alfa=0.5, ceza_iki=2000.0):
    """t içindeki bütün uygun maçlarla eğitir. JSON'a yazılabilen sözlük döner."""
    q = _uygun(t)
    if len(q) < 1600:
        raise ValueError("Eğitim için en az 1.600 uygun maç gerekli. Daha fazla sezon ekle.")
    X = lam_ozellik(q)
    gol = np.concatenate([q.FTHG, q.FTAG]).astype(float)
    model = {"surum": SURUM, "rho": RHO, "n": int(len(q)), "son": str(q.Date.max().date())}
    for ad, kol in (("oranli", ORANLI), ("oransiz", ORANSIZ)):
        b = np.zeros(len(LAM_AD))
        b[kol] = _poisson(X[:, kol], gol, ceza)
        lam = np.clip(np.exp(X @ b), 0.08, 6).reshape(2, -1)
        o = ozet(matris(lam[0], lam[1]))
        alt = {"lam": b.tolist()}
        if ad == "oranli":
            # Kapanış oranı yalnızca hedefte: Y = α·kapanış + (1-α)·sonuç
            sec = np.isfinite(q[["mH", "mD", "mA"]].to_numpy()).all(1) & q.b365.to_numpy()
            if sec.sum() < 1600:
                sec = np.isfinite(q[["mH", "mD", "mA"]].to_numpy()).all(1)
            m = q.loc[sec, ["mH", "mD", "mA"]].to_numpy()
            g = ozet(matris(q.ph[sec], q.pa[sec]))[:, :3]
            y = np.eye(3)[q.y.to_numpy()[sec]]
            kap = q.loc[sec, ["kH", "kD", "kA"]].to_numpy()
            var = np.isfinite(kap).all(1)[:, None]
            Y = np.where(var, alfa * np.nan_to_num(kap) + (1 - alfa) * y, y)
            b_ms, kov = _lojit_egit(_ms_ozellik(m, o[sec, :3], g), _ln(m), Y, ceza_ms)
        else:
            X3 = np.zeros((len(q), 3, 3))
            X3[:, :, 0] = _ln(o[:, :3]); X3[:, 1, 1] = 1; X3[:, 0, 2] = 1
            b_ms, kov = _lojit_egit(X3, np.zeros((len(q), 3)), np.eye(3)[q.y.to_numpy()], ceza_ms, [1, 0, 0])
        alt["ms"], alt["ms_kov"] = b_ms.tolist(), kov.tolist()
        for pazar, k, hedef in (("ust", 3, "y_ust"), ("kg", 4, "y_kg")):
            b2, kv = _lojit_egit(_iki(o[:, k]), np.zeros((len(q), 2)), np.eye(2)[q[hedef].to_numpy()], ceza_iki, [1, 0])
            alt[pazar], alt[pazar + "_kov"] = b2.tolist(), kv.tolist()
        model[ad] = alt
    return model


def tahmin(model, q, oranli=True):
    """{'lam','MS','UST','KG'} — UST ve KG 'evet' olasılığıdır."""
    a = model["oranli" if oranli else "oransiz"]
    X = lam_ozellik(q)
    b = np.array(a["lam"])
    if not oranli:
        X[:, 2:4] = 0
    lam = np.clip(np.exp(X @ b), 0.08, 6).reshape(2, -1)
    o = ozet(matris(lam[0], lam[1], model["rho"]))
    if oranli:
        m = q[["mH", "mD", "mA"]].to_numpy(float)
        g = ozet(matris(q.ph, q.pa, model["rho"]))[:, :3]
        ms = _yumusak(_ln(m) + _ms_ozellik(m, o[:, :3], g) @ np.array(a["ms"]))
    else:
        X3 = np.zeros((len(q), 3, 3))
        X3[:, :, 0] = _ln(o[:, :3]); X3[:, 1, 1] = 1; X3[:, 0, 2] = 1
        ms = _yumusak(X3 @ np.array(a["ms"]))
    iki = lambda p, b: 1 / (1 + np.exp(-(lojit(p) * b[0] + b[1])))
    return {"lam": lam.T, "MS": ms, "UST": iki(o[:, 3], a["ust"]), "KG": iki(o[:, 4], a["kg"])}


def uyumlu_matris(lh, la, ms, ust, kg, rho=RHO, tur=40):
    """Skor matrisini üç pazarın son olasılıklarına oturtur (iteratif oranlama).

    Sonuçta skor, gol çizgileri, çifte şans ve kombinler birbiriyle çelişmez.
    """
    m = matris([lh], [la], rho)[0]
    for _ in range(tur):
        for maske, p in ((M_EV, ms[0]), (M_X, ms[1]), (M_DEP, ms[2])):
            m[maske] *= p / m[maske].sum()
        for maske, p in ((M_UST, ust), (M_KG, kg)):
            m[maske] *= p / m[maske].sum()
            m[~maske] *= (1 - p) / m[~maske].sum()
    return m / m.sum()


def sezon_testi(t, yil):
    """Modeli yalnızca yil öncesiyle eğitip o sezonu tahmin eder."""
    s = _uygun(t)
    test = s[(s.sezon == yil)]
    egitim = s[s.Date < test.Date.min()]
    model = egit(egitim)
    return test, tahmin(model, test, True), tahmin(model, test, False), model