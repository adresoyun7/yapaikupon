"""Streamlit içinde Model 4.0: web/index.html aynı arayüzle gömülür, bülten uygulamadan aktarılır."""
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import web_olustur as web


def _aktar(oyunlar, esleme):
    cikti = []
    sayi = lambda v: float(v) if pd.notna(v) and float(v) > 1 else None
    for r in oyunlar.to_dict("records"):
        t = pd.Timestamp(r["zaman"])
        if t.tzinfo:
            t = t.tz_convert("Europe/Istanbul").tz_localize(None)
        oran = [sayi(r.get(k)) for k in ("h", "b", "a")]
        ou = [sayi(r.get(k)) for k in ("o25_over", "o25_under")]
        kg = [sayi(r.get(k)) for k in ("btts_yes", "btts_no")]
        cikti.append({"lig": esleme.get(r.get("sport_key")), "ev": str(r["ev"]), "dep": str(r["dep"]), "tarih": t.strftime("%Y-%m-%d"), "saat": t.strftime("%H:%M"),
                      "oran": oran if all(oran) else None, "ou": ou if all(ou) else None, "kgo": kg if all(kg) else None})
    return cikti


def show(yukle, bulten, api, kodlar, gun, esleme):
    a, b = st.columns(2)
    if a.button("Seçili günün bültenini aktar", type="primary", use_container_width=True, disabled=not (api and kodlar),
                help="Üstte seçili tarih ve liglerin oranlarını kayıtlı API anahtarınla alır."):
        with st.spinner("Bülten alınıyor…"):
            oyun = bulten(api, kodlar, gun)
            st.session_state.v4_bulten = _aktar(oyun, esleme) if oyun is not None and not oyun.empty else []
        if not st.session_state.v4_bulten:
            st.warning("Bu gün ve ligler için maç bulunamadı.")
    if b.button("Modeli arşivle yeniden eğit", use_container_width=True, help="Arşivi yeniledikten sonra çalıştır. Yaklaşık yarım dakika sürer."):
        with st.spinner("Model eğitiliyor…"):
            ham = pd.read_csv(web.ARSIV, low_memory=False)
            veri, _, _ = web.yaz(ham)
        st.success(f"Hazır. Arşivin son günü {pd.Timestamp(veri['meta']['son']):%d.%m.%Y}.")
    if not (api and kodlar):
        st.caption("Bülten aktarmak için API anahtarını kaydet ve üstten lig seç. Diğer bölümler anahtarsız çalışır.")
    if not (web.WEB / "veri.js").exists():
        with st.spinner("İlk kullanım için model eğitiliyor…"):
            web.yaz(pd.read_csv(web.ARSIV, low_memory=False))
    tema = "dark" if st.session_state.get("koyu_mod", True) else "light"
    components.html(web.tek_dosya(st.session_state.get("v4_bulten"), tema), height=1500, scrolling=True)
