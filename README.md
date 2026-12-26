# YapAiKupon Web 4.0

## Hızlı kullanım (Windows)

| Çift tıkla | Ne olur |
|---|---|
| `YapAiKupon.html` | Yeni sayfa açılır: Günün maçları, Maç analizi, Spor Toto, Model karnesi. Kurulum gerekmez |
| `YapAiKupon Baslat.bat` | Eski ve yeni bütün ekranların olduğu uygulama açılır (Günün Tahminleri, Top 50, Kuponum, Canlı Takip, Model 4.0 …) |
| `Guncelle.bat` | Sonuçları ve yaklaşan maçları indirir, modeli yeniden eğitir, sayfayı açar |
| `Otomatik Guncelleme.bat` | Salı ve cuma 21:00 güncellemesini açar veya kapatır. Klasörü taşırsan yeniden aç |

`.bat` dosyaları ilk çalışmada Python paketlerini `%USERPROFILE%\.yapaikupon` klasörüne kurar. Otomatik güncellemenin sonucu `guncelleme.log` dosyasına yazılır. Bilgisayar o saatte kapalıysa güncelleme, bilgisayar açılınca çalışır.

## Tarayıcı sürümü (Model 4.0)

`YapAiKupon.html` dosyasına çift tıkla. Kurulum, sunucu ve API anahtarı gerekmez. Her şey bu tek dosyanın içindedir; başka bilgisayara veya telefona kopyalanabilir. Kaynağı `web/` klasöründedir (`index.html`, `motor.js`, `veri.js`), o klasör GitHub Pages gibi statik bir yerde yayımlanabilir.

- **Günün maçları**: football-data.co.uk'nin yaklaşan maç listesi ve oranları, anahtarsız. Site listeyi hafta sonu maçları için cuma, hafta içi maçları için salı günü yayımlar. Ağırlıkla Avrupa'nın ana liglerini kapsar; oranlar anlık değildir.
- **Maçlar**: arşivdeki maçlar, elle girilen maçlar veya The Odds API bülteni. Bülten için anahtar sayfaya yazılır; "hatırla" kutusu işaretlenmezse saklanmaz.
- **Maç analizi**: iki takım seç, varsa oranları gir. Skor olasılıkları, 1X2, alt/üst ve KG aynı skor tablosundan gelir, birbiriyle çelişmez.
- **Spor Toto**: 15 maç için, verdiğin kolon bütçesi içinde seçtiğin hedefi (en az 12, 13, 14 veya 15 doğru) tutturma olasılığı en yüksek tekli, çift ve üçlü dağılımını bulur.
- **Model karnesi**: test sonuçları ve olasılıkların gerçekleşmeyle karşılaştırması.

Aynı arayüz Streamlit'te **Görünüm → Model 4.0** altında açılır. Uygulamada seçili günün bülteni oraya aktarılabilir.

| Komut | İşi |
|---|---|
| `python guncelle.py` | Football-Data sonuçlarını ve yaklaşan maç listesini indirir, arşivi yedekler, modeli yeniden eğitir, `web/veri.js` ve `YapAiKupon.html` yazar |
| `python web_olustur.py` | İndirme yapmadan modeli eldeki arşivle eğitir, `web/veri.js` ve `YapAiKupon.html` yazar |
| `python test_sezon4.py` | Model 3.0 ve 4.0'ı aynı maçlarda karşılaştırır, `sezon_testi_m4.csv` yazar |
| `python kontrol4.py` | Veri sızıntısı ve canlı hesap kontrolü. Tarayıcı ile Python karşılaştırması için `web/kontrol.html` yazar |

Paketteki arşiv 23 Aralık 2026'da biter (65.474 maç). Güncel maçlardan önce `guncelle.py` çalıştır; takım güçleri eski kaldıkça tahmin zayıflar. Önceki arşiv `yapaikupon_gecmis_cache.yedek.csv` dosyasındadır.

### Model 4.0 nasıl çalışır, ne kadar iyi?

Piyasa oranının marjı ayıklanır, beklenen gollere çevrilir, takımların sonuç, isabetli şut ve geçmiş oranlardan gelen gücüyle düzeltilir. Tasarım kararları 2023/24 ve öncesine bakılarak verildi. 2024/25'ten 23 Aralık 2026'ya kadarki 17.208 maç yalnızca ölçüm için kullanıldı. Log-loss, düşük olan iyidir:

| Pazar | Piyasa veya eski gol modeli | Model 3.0 | Model 4.0 | Sonuç |
|---|---|---|---|---|
| 2,5 gol | 0,68477 | 0,68098 | **0,67872** | Model 4.0 iyi, fark istatistiksel olarak anlamlı |
| KG | 0,68780 | 0,68600 | 0,68622 | Fark anlamlı değil |
| 1X2 | 0,99767 | 0,99720 | 0,99740 | Fark anlamlı değil |

- Model bittikten sonra indirilen 2.550 maç (8 Eylül – 23 Aralık 2026) sonucu doğruladı. 2,5 golde Model 4.0 0,66919, Model 3.0 0,67111; fark 0,0019, %95 aralığı 0,0004 ile 0,0035. 1X2 ve KG'de fark yine anlamlı değil.
- Kazanç olasılıkların doğruluğundadır. İsabet yüzdeleri iki modelde neredeyse aynıdır (1X2 %50,8–50,9; 2,5 gol %56,3–56,4; KG %54,5–54,6).
- Bahis oranlarına karşı kâr kanıtı yoktur. 2023/24'ten bu yana 24.286 maçta B365 fiyatına göre beklenen değeri sıfır veya üstü yalnızca 15 seçim çıktı, %2 ve üstü hiç çıkmadı.
- Sakatlık, kadro ve xG verisi yoktur.

## GitHub ve Streamlit

İnternetteki uygulama bu depodaki `main.py` dosyasından çalışır.

**Otomatik güncelleme:** `.github/workflows/guncelle.yml` her salı ve cuma 21:17'de (Türkiye saati) `guncelle.py` dosyasını GitHub'da çalıştırır. Yeni sonuçları, maç listesini ve eğitilmiş modeli depoya kaydeder. Elle çalıştırmak için: **Actions → Arşivi güncelle → Run workflow**. Çalışma başarısız olursa arşiv değişmez.

- GitHub'ın sürükle-bırak ekranı noktayla başlayan klasörleri atlar. `.github/workflows/guncelle.yml` dosyasını **Add file → Create new file** ile ekle.
- Yükleme: API anahtarı, `.env`, SQLite, kişisel sonuç ve ayar dosyaları, `guncelleme.log`, `yapaikupon_gecmis_cache.yedek.csv` ve `yapaikupon_gecmis_canli.csv` depoya konmaz.
- Uygulama sonuçları kendisi yenilerse bunu `yapaikupon_gecmis_canli.csv` dosyasına yazar. Arşivi (`yapaikupon_gecmis_cache.csv`) yalnızca `guncelle.py` değiştirir; uygulama ikisinden yeni olanı okur.
- İnternetteki uygulama yeni dosyaları göstermezse **Manage app → Reboot app** ile yeniden başlat.
- Test edilen Python sürümü 3.12'dir. Yerel deneme: `python -m pip install -r requirements.txt`, sonra `python -m streamlit run main.py`.
- Uygulamanın sunucuda saklanan ayarları ve veritabanı kullanıcıya özel ayrıştırılmamıştır. API anahtarını yalnızca kendi özel uygulamanda kullan.

## İlk deneme

Model 3.0 → Hazır test raporu API tüketmeden açılır. Yeniden hesaplamak için en az üç sezon seç. Sezon testi → 2025/2026 → Modeli çalıştır. Sonra İsabet, Kârlılık ve Spor Toto arasında geçiş yap. Sezon testi arşivdeki uygun ligleri bir arada işler. Güncel bülten seçilen gün ve ligleri kullanır. Model 3.0 arşiv yenilemesi seçilen sezonlar için Football-Data dosyalarını indirir. Başarısız indirmeler için eski veriler korunur. Web sunucusunun yerel dosyaları yeniden dağıtımda sıfırlanabilir.

Manuel bültende her satıra tarih, lig kodu, iki takım ve 1/X/2 oranlarını gir. Örnek biçim:

`2027-01-15 | T1 | Galatasaray | Besiktas | 1.85 | 3.50 | 4.20`

Bu örnek kurgusaldır. Birden çok tarihte arşiv en erken maçın öncesinde kesilir. Takım eşleşmelerini kontrol et. Maç sırasını ve kolonları resmi bültenle karşılaştır.

## Modeller ve sınırlar

- 7 Eylül 2026'ya kadarki arşivin 61.353 kaydından 36.886 maç önceki lig filtresini geçiyor. 36.805 maçta şut ve korner, 36.803 maçta faul ve 36.807 maçta kart alanları dolu. Kaynak https://www.football-data.co.uk/ . Eksik değerler sıfıra çevrilmez. xG, sakatlık ve kadro verisi dahil değildir.
- Maç sonucu için piyasa, Model 2.0 ve CatBoost, gol ve KG için Dixon-Coles ve CatBoost kullanılır. Bu karşılaştırmada Model 2.0 aynı B365 maç öncesi fiyatlarıyla çalıştırılır. Ayrı Model 2.0 ekranı başka oran kaynakları kullanabilir.
- Elo, rakibe göre düzeltilmiş form, dinlenme, son üç karşılaşmanın zaman aralığı ve 5/10/20 maçlık istatistikler maçtan önce hesaplanır. Her takım için en az sekiz geçmiş maç gerekir. Eğitim döneminin son yaklaşık %22'si ağırlık, kalibrasyon ve seçim eşiklerini belirler. Ardından modeller test döneminden önceki tüm uygun verilerle tekrar eğitilir. Lig kalibrasyonu yeterli örnek varsa genel kalibrasyona yakın tutulur.
- İsabet görünümünde tüm maçlar ve filtrelenmiş grup ayrı gösterilir. Sezon raporunda her model kendi eşiğini kullanır. Farklı örneklemlerdeki yüzdeleri doğrudan model üstünlüğü olarak yorumlama. Model 3.0 her pazarda üstün çıkmadı.
- Kârlılık, MS'de sabit birimle çalışır. 80 seçim altındaki adaylar elenir. Doğrulama getirisinden 1,96 standart hata çıkarıldığında pozitif sonuç yoksa PAS verir. Bu yaklaşık ölçüt bir kâr garantisi veya çoklu denemelere göre düzeltilmiş istatistiksel test değildir. Dört test döneminde otomatik koşullar sağlanmadı. Seçim yoksa ROI tanımsızdır.
- Spor Toto modunda 15 maç ve 0–8 çiftle hedefe göre sırayla en fazla olasılık katkısı veren çiftler seçilir. Tam sistem 2 üzeri çift sayısı kadar kolon üretir. Bu yöntem tüm olası sistemler arasında en iyi sonucu garanti etmez. Tarihsel seçimler resmi hafta arşivi değildir.
- Maç Analizi, Günün Tahminleri ve Top 50'de isteğe bağlı istikrar filtresi yalnızca görünümü etkiler. Eski birleşik modelin 2025/26 son 90 maçlık kontrolünde 37 tahminden 18'i tuttu. %60 güven, 20 örnek, 3 hassasiyet koşullarıyla 13 tahminden yalnızca 4'ü tuttu. Bu küçük test nedeniyle filtre kapalı başlar. Model 3.0 güncel bülteninden sonra bir saat içinde lig, saat, takımlar ve oranlar eşleşirse aynı yön filtresi kullanılabilir. Bu filtre için ayrıca geçmiş başarı ölçülmedi.
- Model 2.0 değişen ayarlarda önceki sonuçları temizler. Geçmiş Örnekleri, Oran Filtresi ve Yüksek Oran Filtresi takım araması ve gösterilen örnek sayısı filtresi içerir. Mevcut Spor Toto dağılımları kararsızlığa göre raporlanır. Canlı Takip sorgu yaşını ve durum filtresini gösterir. Sonuç Takibi ve Backtest güven dilimlerini gerçekleşen isabetle karşılaştırır. Basketbol için arama, aday filtresi ve güven dilimleri eklendi. Bu ekranların tamamının tahmin motoru değiştirilmedi.
- Testleri tekrar çalıştırmak için `python kontrol.py` ve `python test_sezon.py` kullan. İkinci komut sezon_testi.csv dosyasını günceller. Paketle verilen sonuçlar yalnızca ilk arşive aittir. API üzerinden gerçek zamanlı sonuçlar doğrulanmadı.
