import math
import pandas as pd
import streamlit as st

def compare(bt,hit,confidence):
    if bt.empty or not {hit,confidence}<=set(bt):return
    data=bt.dropna(subset=[hit,confidence]).copy()
    if data.empty:return
    with st.expander('Güven aralığına göre gerçekleşen isabet'):
        data['Bant']=pd.cut(pd.to_numeric(data[confidence],errors='coerce'),[-1,49.999,59.999,69.999,79.999,100],labels=['<50','50–59','60–69','70–79','80–100'])
        results=[]
        for k,g in data.groupby('Bant',observed=True):
            n=len(g);h=int(g[hit].astype(bool).sum());q=g[confidence].astype(float).mean()
            results.append([str(k),n,h,round(q,1),round(100*h/n,1),round(100*h/n-q,1)])
        st.dataframe(pd.DataFrame(results,columns=['Güven','Adet','Doğru','Ort. güven','İsabet %','Fark (puan)']),hide_index=True,use_container_width=True)
        st.caption('Negatif fark, gösterilen güvenin gerçekleşen isabetten yüksek olduğunu belirtir. Küçük gruplar oynaktır.')

def settings():
    with st.expander('İstikrar filtresi'):
        enabled=st.toggle('Az örnekli veya kararsız seçimleri gizle',key='stable_on')
        a,b,c=st.columns(3)
        conf=a.slider('En düşük güven',0,95,60,5,key='stable_conf')
        n=b.number_input('En az örnek',1,10000,20,key='stable_n')
        votes=c.slider('Aynı tahmini veren tarama',0,11,3,key='stable_votes')
        st.caption('Tarama sayısı bağımsız oy değildir. 0 ile bu koşulu kapatabilirsin. Filtre sadece görünümü değiştirir. Alternatif veya komboya çevrilen kartların ana tahmin desteği kullanılmaz.')
    return enabled,conf,n,votes

def screen(items):
    if not items:return items
    items=agreement(items)
    enabled,conf,n,votes=settings()
    if not enabled:return items
    def fits(pair):
        t=pair[1].get('t',{})
        return (not t.get('filtre_secim_tipi') and not t.get('_tek_lig_tum_fikstur_placeholder')
                and (t.get('ana_p') or 0)>=conf and (t.get('ornek') or 0)>=n and (t.get('stability_count') or 0)>=votes)
    kept=[x for x in items if fits(x)]
    st.caption(f'{len(kept)} / {len(items)} kart kaldı · {len(items)-len(kept)} elendi')
    return kept

def test(bt):
    compare(bt,'Tuttu','Güven')
    enabled,conf,n,votes=settings()
    if enabled:
        selected=bt[(bt['Güven']>=conf)&(bt['Örnek']>=n)&(bt['Ana Kararlılık']>=votes)]
        st.write(f'Filtre öncesi {len(bt)} maç · %{100*bt.Tuttu.mean():.1f} isabet · Elenen {len(bt)-len(selected)}')
        return selected
    return bt

def samples(items):
    if not items:return items
    def count(x):return len(x['ornekler']) if x.get('ornekler') is not None else 0
    a,b=st.columns(2)
    minimum=a.number_input('En az gösterilen geçmiş örneği',0,10000,0,key='min_ac_'+st.session_state.sayfa_modu)
    query=b.text_input('Takım ara',key='find_ac_'+st.session_state.sayfa_modu).casefold().strip()
    result=[x for x in items if count(x)>=minimum and query in (str(x['m'].get('ev',''))+' '+str(x['m'].get('dep',''))).casefold()]
    st.caption(f'{len(result)} / {len(items)} maç · {sum(count(x)<20 for x in result)} maçta gösterilen örnek sayısı 20 altında. Küçük gruplarda yüzdeler hızlı değişebilir.')
    return result

def toto_review(rows):
    with st.expander('Spor Toto · en belirsiz eşleşmeler'):
        report=[]
        for r in rows:
            values=sorted([float(r['spor_toto_dagilim'][x]) for x in ['1','X','2']],reverse=True)
            if sum(values)<=0:continue
            report.append([r.get('no'),str(r.get('ev'))+' – '+str(r.get('dep')),r.get('secim'),round(100*(values[0]-values[1])/sum(values),1)])
        st.caption('İlk iki seçeneğin farkı küçüldükçe dağılım daha dengeli. 13–15 hedefi için Model 3.0 içindeki Spor Toto modunu kullanabilirsin.')
        st.dataframe(pd.DataFrame(sorted(report,key=lambda x:x[3]),columns=['Sıra','Maç','Seçim','Fark (puan)']),hide_index=True,use_container_width=True)

def event_id(m):
    dt=pd.Timestamp(m.get('zaman'))
    if dt.tzinfo:dt=dt.tz_convert('Europe/Istanbul').tz_localize(None)
    return (str(m.get('sport_key')),dt.strftime('%Y%m%d%H%M'),str(m.get('ev')),str(m.get('dep')),*(round(float(m[k]),4) for k in ('h','b','a')))

def agreement(items):
    if not items:return items
    import time
    stamp,signals=st.session_state.get('v3_signals',(0,{}))
    if not signals or time.time()-stamp>3600:
        st.caption('Model 3.0 uyumu için önce aynı günün Güncel bülten analizini çalıştır. Sonuçlar bir saat geçerlidir.')
        return items
    found=[]
    for pair in items:
        m=pair[1]['m'];t=pair[1]['t']
        try:pred=signals.get(event_id(m))
        except (ValueError,TypeError,KeyError):continue
        if pred is not None:found.append((pair,pred.get(t.get('top10_market_label') or t.get('ana_label'))))
    if not found:
        st.caption('Son Model 3.0 bülteninde aynı maç ve oranlarla eşleşme yok.')
        return items
    if not st.toggle(f'Model 3.0 ile aynı yön · {len(found)} maç eşleşti',key='same3'):return items
    cut=st.slider('Model 3.0 en düşük olasılık (%)',0,95,55,5)
    kept=[x for x,v in found if v is not None and v>=cut/100]
    st.caption(f'{len(kept)} / {len(items)} kart · Yalnızca eşleşen MS, 2,5 gol ve KG tahminleri. Ortak verileri kullanan modeller bağımsız değildir.')
    return kept
