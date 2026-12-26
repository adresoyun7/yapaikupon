import itertools,time
from pathlib import Path
from istikrar import event_id
from datetime import timedelta
import pandas as pd
import numpy as np
import streamlit as st
import model3 as engine

def export(df,name):
    clean=df.copy()
    for c in clean.select_dtypes(include=['object','string']):
        clean[c]=clean[c].map(lambda s:"'"+s if isinstance(s,str) and s.lstrip().startswith(('=','+','-','@')) else s)
    st.download_button('CSV indir',clean.to_csv(index=False).encode('utf-8-sig'),name+'.csv','text/csv',key='export_'+name)

def rate(n,h):
    if not n:return '—'
    p=h/n
    c=1.96**2
    mid=(p+c/(2*n))/(1+c/n)
    half=1.96*np.sqrt(p*(1-p)/n+c/(4*n*n))/(1+c/n)
    return f'%{p*100:.1f}  ({100*(mid-half):.1f}–{100*(mid+half):.1f})'

def scorepanel(t,preds,raw,weights,policy,n,test):
    st.caption(f'Eğitim havuzu {n:,} maç · Gösterilen dönem {t.Date.min():%d.%m.%Y} – {t.Date.max():%d.%m.%Y}')
    mode=st.radio('Hedef',['İsabet','Kârlılık','Spor Toto'],horizontal=True,key='hedef3')
    names=t.HomeTeam+' – '+t.AwayTeam
    if mode=='Spor Toto':
        st.caption('15 maçı resmi bülten sırasına göre seç. Çift işaretler tam sistem olarak açılır. Tahmini olasılıklar maçların bağımsız olduğu varsayımına dayanır.')
        opts={i:f'{i+1} · {r.Date:%d.%m} · {names[i]}' for i,r in t.iterrows()}
        ids=st.multiselect('Kolon sırası',list(opts),default=list(opts)[:15],max_selections=15,format_func=opts.get)
        a,b=st.columns(2)
        doubles=a.slider('Çift işaret',0,8,3)
        goal=b.selectbox('En az doğru',[13,14,15])
        if len(ids)!=15:st.info('Tam 15 karşılaşma seç.');return
        picks,dist=engine.toto(preds['MS'][ids],doubles,goal)
        labels='1X2'
        table=pd.DataFrame({'Maç':names.iloc[ids].tolist(),'İşaret':[''.join(labels[k] for k in r) for r in picks]})
        for i,s in enumerate(labels):table[s+' %']=(100*preds['MS'][ids,i]).round(1)
        if test:
            actual=t.iloc[ids].y_1x2.to_numpy(int)
            table['Sonuç']=[labels[k] for k in actual]
            st.metric('En iyi kolon',f'{sum(y in r for y,r in zip(actual,picks))} / 15')
        st.metric('Kolon',2**doubles)
        st.caption(' · '.join(f'{g}+ doğru %{dist[g:].sum()*100:.3f}' for g in [13,14,15]))
        st.dataframe(table,hide_index=True,use_container_width=True)
        cols=pd.DataFrame([[labels[j] for j in row] for row in itertools.product(*picks)],columns=[str(i+1) for i in range(15)])
        export(cols,'toto_kolonlar')
        if test:st.caption('Seçilen maçlar geçmiş veriden oluşturulan bir örnektir. Resmî haftalık kupon sonucu değildir.')
        return
    if mode=='Kârlılık':
        st.caption('MS için her maçta en fazla bir seçim. Geçmiş testte B365 maç öncesi oranı ve sabit 1 birim kullanılır. Sonuçlar gelecekteki kârı garanti etmez.')
        auto=st.toggle('Doğrulama döneminde destek yoksa pas geç',value=True)
        if auto:
            if not policy or policy[0]<=0:
                st.warning('PAS · En az 80 seçim ve pozitif ihtiyatlı getiri ölçütünü sağlayan eşik bulunmadı. Manuel senaryoyu görmek için anahtarı kapat.')
                return
            _,threshold,cap=policy
            st.caption(f'Doğrulamada seçilen minimum EV %{threshold*100:.1f} · En yüksek oran {cap:.2f}')
        else:
            threshold=st.slider('Asgari beklenen getiri (%)',0,25,3)/100
            cap=st.slider('En yüksek oran',1.5,10.,4.,.25)
        p=preds['MS'];odds=t[engine.ODDS].to_numpy()
        pick,mask=engine.choose(p,odds,threshold,cap)
        ix=np.arange(len(p))
        price=odds[ix,pick];q=p[ix,pick]
        df=pd.DataFrame({'Tarih':t.Date.dt.date,'Maç':names,'Seçim':np.array(['1','X','2'])[pick],'Oran':price,'Model %':q*100,'EV %':(q*price-1)*100})
        if test:
            df['Net']=price*(pick==t.y_1x2.to_numpy())-1
            ret=df.loc[mask,'Net']
            if len(ret):
                a,b,c=st.columns(3)
                a.metric('Seçim',len(ret));b.metric('ROI',f'%{100*ret.mean():.2f}');c.metric('Net birim',f'{ret.sum():+.2f}')
                st.line_chart(ret.reset_index(drop=True).cumsum().rename('Birikimli net'))
                st.caption('Manuel eşikleri test sonucuna bakarak seçmek performansı olduğundan iyi gösterebilir.')
        df=df[mask].sort_values('EV %',ascending=False)
    else:
        a,b=st.columns(2)
        market=a.selectbox('Pazar',list(engine.MARKETS))
        minimum=b.slider('En düşük olasılık (%)',0,95,60,5)
        key,labels=engine.MARKETS[market]
        p=preds[market]
        agree=st.checkbox('Yalnızca tüm bileşenlerin aynı seçimi yaptığı maçlar')
        mask=p.max(1)>=minimum/100
        if agree:
            for r in raw[market]:mask&=r.argmax(1)==p.argmax(1)
        df=pd.DataFrame({'Tarih':t.Date.dt.date,'Lig':t.league_code,'Maç':names,'Tahmin':np.array(labels)[p.argmax(1)],'Güven %':100*p.max(1)})
        for j,k in enumerate(labels):df[k+' %']=100*p[:,j]
        df['Elo farkı']=t.eloH-t.eloA
        df['Önceki maç · ev']=t.n_h;df['Önceki maç · dep']=t.n_a
        modelnames=['Piyasa','Model 2.0','CatBoost'] if market=='MS' else ['Dixon-Coles','CatBoost']
        st.caption('Doğrulama ağırlıkları · '+' · '.join(f'{k} %{w*100:.0f}' for k,w in zip(modelnames,weights[market][0])))
        if test:
            y=t[key].to_numpy(int)
            df['Doğru']=p.argmax(1)==y
            st.write('Tüm maçlar ve aynı filtrelenmiş maçlar üzerinde karşılaştırma')
            rows=[]
            for name,r in zip(modelnames+['Model 3.0'],raw[market]+[p]):
                hits=r.argmax(1)==y
                rows.append([name,len(y),round(hits.mean()*100,2),round(engine.loss(y,r),5),int(mask.sum()),rate(mask.sum(),hits[mask].sum())])
            st.dataframe(pd.DataFrame(rows,columns=['Yöntem','Tümü','İsabet %','Log loss ↓','Kalan','İsabet ve %95 aralık']),hide_index=True,use_container_width=True)
            st.caption('Aralıklar yaklaşık Wilson aralığıdır. Lig ve tarih bağımlılıklarını hesaba katmaz.')
            with st.expander('Liglere göre gerçekleşen isabet'):
                g=df[mask].groupby('Lig')['Doğru'].agg(['size','sum','mean'])
                g['mean']=(g['mean']*100).round(2)
                st.dataframe(g.rename(columns={'size':'Maç','sum':'Doğru','mean':'İsabet %'}))
        df=df[mask].sort_values('Güven %',ascending=False)
    st.caption(f'{len(df)} / {len(t)} maç kaldı')
    if df.empty:st.info('Bu koşulları sağlayan seçim yok.');return
    st.dataframe(df.round(2),hide_index=True,use_container_width=True)
    export(df.round(4),'model3')

def show(load,refresh,bulletin,api,codes,day,years,mapping,match,now):
    st.markdown('## Model 3.0')
    st.caption('CatBoost · Elo · rakibe göre form · son 5, 10 ve 20 maç · lig ve pazar kalibrasyonu')
    saved=Path(__file__).with_name('sezon_testi.csv')
    if saved.exists():
        with st.expander('Hazır test raporu · 2023/24 – 2026/27'):
            st.caption('Paketle gelen 7 Eylül 2026 tarihli arşivden. Son sezon henüz tamamlanmadı. Her modelin eşiği kendi tahminlerine uygulanır. Filtreli maç kümeleri farklıdır. Aşağıdaki sezon testi aynı maçlar üzerinde karşılaştırır.')
            report=pd.read_csv(saved)
            col1,col2=st.columns(2)
            m=col1.selectbox('Rapor pazarı',list(engine.MARKETS))
            threshold=col2.selectbox('Rapor eşiği',[0.,.6],format_func=lambda v:f'%{100*v:.0f}')
            st.dataframe(report[(report.Market==m)&(report['Eşik']==threshold)].drop(columns=['Market','Eşik']),hide_index=True,use_container_width=True)
    hist=load()
    if st.button('Football-Data geçmişini yenile',help='Seçili sezonları yeniden indirir. Bülten API kotasını kullanmaz.'):
        with st.spinner('Sezonlar indiriliyor…'):
            hist=refresh(tuple(years),zorla_yenile=True)
            st.session_state.pop('v3_run',None)
            st.session_state.pop('v3_signals',None)
            if hist.attrs.get('kaynak_hata_sayisi'):st.warning('Bazı dosyalar alınamadı. Arşiv kapsamını kontrol et.')
    if hist is None or hist.empty:st.warning('Önce sezon seçip geçmişi yenile.');return
    hist=hist[hist.season_code.astype(str).isin(map(str,years))].copy()
    if hist.empty:st.warning('Seçili sezonlar arşivde yok.');return
    a,b,c=st.columns(3)
    a.metric('Arşiv',f'{len(hist):,}');b.metric('Lig',hist.league_code.nunique());c.metric('Son kayıt',hist.Date.max().strftime('%d.%m.%Y'))
    with st.expander('Veri kapsamı ve yöntem'):
        st.dataframe(hist.reindex(columns=engine.STATS).count().rename('Dolu maç'))
        st.write('MS bileşenleri marjı çıkarılmış B365, Model 2.0 ve CatBoost. Gol ve KG için Dixon-Coles ve CatBoost kullanılır. Son %22 eğitim verisinde ağırlıklar ve kalibrasyon seçilir. Aynı günün skorları ve kapanış oranları girdi değildir. Geçmişte B365 maç öncesi, bültende mevcut şirket oranı kullanılır. Kaynak ve saat farkı performansı değiştirebilir. Her iki takım için en az 8 maç gerekir.')
    mode=st.radio('Kaynak',['Sezon testi','Güncel bülten','Manuel bülten'],horizontal=True)
    year=None;manual=''
    if mode=='Sezon testi':
        ys=sorted(set(hist.Date.dt.year-(hist.Date.dt.month<7).astype(int)))
        if len(ys)<3:st.info('En az üç sezon seç.');return
        year=st.selectbox('Test sezonu',ys[2:][::-1],index=min(1,len(ys)-3),format_func=lambda y:f'{y}/{y+1}')
        st.caption('Temmuz–haziran dönemi. Model önceki sezonlarla eğitilir. Takım bilgileri maç gününden önceki sonuçlarla güncellenir. Test tüm arşiv liglerini kapsar.')
    elif mode=='Manuel bülten':
        manual=st.text_area('Her satırda tarih | lig kodu | ev | deplasman | 1 | X | 2',placeholder='2027-01-15 | T1 | Galatasaray | Besiktas | 1.85 | 3.50 | 4.20')
    else:
        st.caption('Üstte seçili tarih ve ligler kullanılır. İstek yalnızca düğmeye bastığında yapılır.')
    sig=(mode,year,manual,str(day),tuple(codes or []),tuple(years),len(hist),str(hist.Date.max()))
    if st.button('Modeli çalıştır',type='primary'):
        st.session_state.pop('v3_run',None)
        if mode=='Güncel bülten':st.session_state.pop('v3_signals',None)
        try:
            with st.spinner('Geçmiş özellikleri ve modeller hesaplanıyor…'):
                live=None;skipped=[]
                if year is None:
                    events=[];sources={}
                    if mode=='Güncel bülten':
                        if not api or not codes:raise ValueError('API anahtarı gir ve lig seç.')
                        games=bulletin(api,codes,day)
                        if games is None or games.empty:raise ValueError('Bülten boş.')
                        for r in games.to_dict('records'):
                            dt=pd.Timestamp(r['zaman'])
                            if dt.tzinfo:dt=dt.tz_convert('Europe/Istanbul').tz_localize(None)
                            if dt<=pd.Timestamp(now()).tz_localize(None):skipped.append(r['ev']+' · başlamış');continue
                            sources[(dt.normalize(),mapping.get(r['sport_key']),r['ev'],r['dep'])]=event_id(r)
                            events.append([dt.normalize(),mapping.get(r['sport_key']),r['ev'],r['dep'],r['h'],r['b'],r['a']])
                    else:
                        for line in manual.strip().splitlines():
                            vals=[v.strip() for v in line.split('|')]
                            if len(vals)!=7:raise ValueError('Manuel satırda yedi alan olmalı.')
                            events.append([pd.to_datetime(vals[0],format='%Y-%m-%d'),vals[1].upper(),*vals[2:4],*[float(x.replace(',','.')) for x in vals[4:]]])
                    if not events:raise ValueError('Başlamamış, uygun maç bulunamadı.')
                    hist=hist[hist.Date<min(r[0] for r in events)]
                    if hist.empty:raise ValueError('Bülten öncesi geçmiş yok.')
                    if (max(r[0] for r in events)-hist.Date.max()).days>30:st.warning('Arşiv ile fikstür arasında 30 günden fazla fark var. Geçmişi yenile.')
                    rows=[];event_keys={}
                    for dt,lg,h,a,*odds in events:
                        subset=hist[hist.league_code==lg]
                        teams=sorted(set(subset.HomeTeam)|set(subset.AwayTeam))
                        hh,aa=match(h,teams),match(a,teams)
                        if not hh or not aa or hh==aa or not all(np.isfinite(v) and v>1 for v in odds):
                            skipped.append(h+' – '+a);continue
                        event_keys[(dt,lg,hh,aa)]=sources.get((dt,lg,h,a))
                        rows.append([dt,lg,hh,aa,*odds])
                    if not rows:raise ValueError('Lig veya takım eşleşmesi bulunamadı.')
                    live=pd.DataFrame(rows,columns=['Date','league_code','HomeTeam','AwayTeam']+engine.ODDS)
                    if live.duplicated(['Date','HomeTeam','AwayTeam']).any():raise ValueError('Tekrarlanan maç var.')
                t,fields=engine.prepare(hist,live)
                res=engine.estimate(t,fields,year)
                if mode=='Güncel bülten':
                    signals={}
                    for i,r in res[0].iterrows():
                        lookup=event_keys[(r.Date,r.league_code,r.HomeTeam,r.AwayTeam)]
                        signals[lookup]={}
                        for market,names in [('MS',['MS 1','Beraberlik','MS 2']),('2,5 gol',['2.5 Üst','2.5 Alt']),('KG',['KG Var','KG Yok'])]:
                            probs=res[1][market][i]
                            signals[lookup][names[probs.argmax()]]=float(probs.max())
                    st.session_state.v3_signals=(time.time(),signals)
                st.session_state.v3_run=(sig,res,skipped,len(live) if live is not None else 0,hist.Date.max())
        except Exception as e:
            st.error(str(e) if isinstance(e,ValueError) else 'Hesaplama tamamlanamadı · '+type(e).__name__)
    prev=st.session_state.get('v3_run')
    if prev and prev[0]==sig and mode=='Güncel bülten' and time.time()-st.session_state.get('v3_signals',(0,))[0]>3600:
        st.warning('Bülten bir saatten eski. Modeli yeniden çalıştır.')
        return
    if prev and prev[0]==sig:
        if prev[2]:st.warning('Eşleşmeyen veya başlamış maçlar · '+', '.join(prev[2]))
        if year is None:
            st.caption(f'Geçmiş son günü {prev[4]:%d.%m.%Y} · Uygun maç {len(prev[1][0])} / {prev[3]}. Eşleştirilen adları kontrol et.')
            if (prev[1][0].Date.max()-prev[4]).days>30:st.warning('Arşiv eski. Bülteni yorumlamadan önce geçmişi yenile.')
        scorepanel(*prev[1],year is not None)
