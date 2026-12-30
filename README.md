# Berrak

**Disleksi ve DEHB için Türkçe okuma asistanı.**

Kullanıcı bir konu yazar. Berrak internette Türkçe kaynakları arar, bilgiyi yapay zekâ ile
sadeleştirir ve okunması kolay bir sayfa olarak sunar. Kendi metnini yapıştırıp sadeleştirmek de mümkün.

Proje, LangFlow hackathon'undaki [ReadAid](https://lablab.ai/ai-hackathons/langflow-hackathon/alpha/readaid-ai-dyslexia-and-adhd-readability-content)
fikrinden ilham alır ve onu Türkçe için yeniden tasarlar. Tamamen **ücretsiz** servislerle çalışır.

---

## Hızlı başlangıç

```bash
git clone https://github.com/askinomer/berrak
cd berrak
bash baslat.sh
```

Betik ilk çalıştırmada kurulumu da yapar ve uygulamayı tarayıcıda açar (macOS ve Linux, Python 3.10+).
Anahtar olmadan **Hazır örneği aç** düğmesiyle arayüz denenebilir.

## Özellikler

| Özellik | Açıklama |
|---|---|
| Türkçe arama | Tavily (ücretsiz plan) ya da anahtar gerektirmeyen DuckDuckGo; ikisi de sonuç vermezse Türkçe Vikipedi. Bulunan sayfalar açılıp asıl yazı okunur |
| Parça seçimi | Sayfalar paragraflara bölünür, konuyla en ilgili olanlar **BM25** ile seçilir |
| Sadeleştirme | Gemini ücretsiz katmanı, disleksi/DEHB kurallarına göre yazılmış Türkçe sistem istemi |
| 3 okuma seviyesi | İlkokul (≤8 kelime/cümle), Ortaokul (≤12), Lise/Yetişkin (≤15) |
| Otomatik düzeltme | Çıktı programla denetlenir; kurala uymayan parçalar modele yeniden yazdırılır, yalnızca iyileşen kabul edilir |
| Anlam denetimi | İkinci bir model her bilgiyi kaynakla karşılaştırır; gösterdiği kanıtın kaynakta geçtiğine program bakar |
| Okunabilirlik ölçümü | Türkçe için geliştirilmiş **Ateşman formülü**, önce ve sonra karşılaştırması |
| Kendi metnin | Yapıştırılan metin ya da PDF/TXT dosyası |
| Heceleme modu | Uzun kelimeler hecelerine ayrılır: iki renk, nokta (renge dayanmaz) ya da ikisi birden |
| Görünüm ayarları | 4 yazı tipi, 7 renk teması, yazı boyutu, satır aralığı, harf aralığı (0,20 em'e kadar) |
| DEHB desteği | "Kısaca" özeti, odak modu, ilerleme çubuğu, "Okudum" işaretleri, okuma cetveli, 3 anlama sorusu |
| Sesli okuma | Tarayıcının Türkçe sesiyle; okunan paragraf vurgulanır |
| Son sayfalar | Üretilen sayfalar kullanıcının kendi bilgisayarında saklanır, internetsiz yeniden açılır |
| İndirme | Sonuç tek bir HTML dosyası olarak indirilir, internetsiz açılır |

## Nasıl çalışır?

```
Konu  (ya da kendi metnin / PDF)
  │
  ▼
1. Arama           Tavily ya da DuckDuckGo; sayfaların asıl yazı metni okunur
  ▼
2. Parça seçimi    BM25: konuyla en ilgili paragraflar            (retrieval.py)
  ▼
3. Sadeleştirme    Gemini, kurallar ve JSON şeması                (llm.py, prompts.py)
  ▼
4. Denetim         Sayılabilen kurallar programla denetlenir      (repair.py)
   └─ sorun varsa  Gemini yalnızca sorunlu parçaları düzeltir, yeniden denetlenir
  ▼
5. Ölçüm ve sayfa  Ateşman puanı, erişilebilir HTML               (readability.py, render.py)
```

Yapay zekâ modeli yalnızca 3. adımda, 4. adımdaki düzeltmede ve isteğe bağlı iki yerde çalışır:
"Kapsamlı arama" için sorgu planlama ve "Anlamı denetle" düğmesi. Geri kalan her şey sıradan Python kodudur.

Model HTML değil **JSON** üretir, sayfayı program oluşturur. Böylece görünüm her seferinde tutarlı olur,
ayarlar yeni bir yapay zekâ çağrısı olmadan değişir ve zararlı HTML sayfaya giremez.

## Elle kurulum

`baslat.sh` kullanmak istemezsen ya da Windows'taysan:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Tarayıcıda `http://localhost:8501` açılır.

### Ücretsiz API anahtarları

1. **Gemini (zorunlu):** <https://aistudio.google.com/apikey> adresinden Google hesabıyla anahtar al. Kredi kartı gerekmez.
2. **Tavily (isteğe bağlı):** <https://app.tavily.com> adresinden kayıt ol. Ayda 1.000 ücretsiz arama verir.
   Boş bırakırsan DuckDuckGo kullanılır (anahtar gerekmez ama sonuçlar daha kısa olur).

Gemini anahtarı uygulamanın ana ekranında sorulur. "Bu bilgisayarda hatırla" işaretliyse `.streamlit/secrets.toml`
dosyasına kaydedilir; bu dosya GitHub'a gönderilmez.

### Kota ve modeller
- Aynı konu ve seviye, sekme açık kaldığı sürece yeniden sorulmaz. Eski sayfalar **Son sayfalar**dan açılır.
- Bir konu genellikle 1 Gemini isteği harcar; düzeltme gerekirse 2, "Kapsamlı arama" ve anlam denetimi birer istek daha ekler.
- Bir model kota hatası verirse, zaman aşımına uğrarsa ya da bozuk JSON döndürürse sıradakine geçilir. Geçici sunucu
  hatasında aynı model bir kez daha denenir.
- Varsayılan sıra (Aralık 2026): `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`,
  `gemini-2.5-flash`. Hiçbiri çalışmazsa hesabın erişebildiği güncel Flash modelleri API'den bulunur.

## Arayüz

- **Giriş:** "Bir konu" ya da "Kendi metnim" seçilir, okuma seviyesi belirlenir ve **Sadeleştir**'e basılır.
- **Okunabilirlik ölçeği:** Kaynak metnin ve sadeleştirilmiş sayfanın Ateşman puanı beş zorluk bandı üzerinde
  birlikte gösterilir. Bantlar bulanık tondan berrak maviye doğru açılır.
- **Sekmeler:** Sadeleştirilmiş sayfa, önce ve sonra karşılaştırması, kalite kontrolü (kural denetimi, otomatik
  düzeltmeler, anlam denetimi) ve kaynaklar (modele gönderilen metinlerle birlikte).
- **Sayfa görünümü:** Kenar çubuğundaki ayarlar yeniden arama yapmadan anında uygulanır.

Arayüz yazı tipleri (Lexend, Atkinson Hyperlegible Next) `static/fonts` klasöründen yüklenir,
bu yüzden uygulama internet olmadan da aynı görünür.

## Canlı test

Gerçek Gemini ve arama servisleriyle:

```bash
bash baslat.sh test
```

10 deneme yapılır (10–15 dakika):

- **5 konu ve 1 yapıştırılmış metin.** Konularda anlam denetimi de çalışır.
- **Seviye deneyi:** aynı kaynaklar üç okuma seviyesinde sadeleştirilir; fark yalnızca seviyeden gelir.
- **Düz istem deneyi:** aynı kaynaklar Berrak kuralları olmadan, yalnızca "sade anlat" denerek yazdırılır; fark
  kuralların ve düzeltme turunun katkısını gösterir.

Sonuçlar `canli_test_sonuclari/` klasörüne yazılır: ölçümler (JSON), üretilen sayfalar (HTML) ve hepsini içeren bir zip.
Ölçülenler: Ateşman puanı ve cümle uzunluğu (önce/sonra), sınırı aşan cümleler, kaynak numarası taşıyan bilgi oranı,
çıktıdaki sayıların kaynakta geçip geçmediği, otomatik düzeltilen parçalar ve kaynakta karşılığı bulunan bilgi sayısı.
Anahtarlar sonuç dosyalarına yazılmaz.

## İnternette yayınlama (Streamlit Community Cloud, ücretsiz)

1. Projeyi GitHub'da bir repoya yükle. `secrets.toml` dosyası `.gitignore` sayesinde yüklenmez.
2. <https://share.streamlit.io> adresine GitHub hesabınla gir, **Create app** de, repoyu ve `app.py` dosyasını seç.
3. **Advanced settings → Secrets** alanına anahtarları yaz:
   ```toml
   GEMINI_API_KEY = "…"
   TAVILY_API_KEY = "…"
   ```
4. **Deploy** de. Birkaç dakika sonra `https://….streamlit.app` adresinde açılır.

Kayıtlı anahtarlar sunucuda kalır; ziyaretçilerin tarayıcısına gönderilmez. Yine de bağlantıyı herkese açık
paylaşırsan ziyaretçiler senin ücretsiz kotanı kullanır. Bu yüzden bağlantıyı sadece hocanla ve sınıfla paylaş.
"Son sayfalar" ve "Bu bilgisayarda hatırla" özellikleri yayımlanan sürümde kapalıdır.

## Proje yapısı

```
app.py                  Streamlit arayüzü
baslat.sh               Tek komutla kurulum ve başlatma
canli_test.py           Gerçek servislerle uçtan uca deneme betiği
berrak/
  search.py             Tavily, DuckDuckGo, Vikipedi araması, sayfa okuma
  retrieval.py          BM25 ile konuya uygun parça seçimi
  prompts.py            Türkçe sadeleştirme kuralları ve seviye ayarları
  llm.py                Gemini istemcisi, JSON şeması, model yedekleme
  repair.py             Kural denetimi ve otomatik düzeltme
  evaluation.py         Kural uyumu, sayı kontrolü, anlam denetimi
  readability.py        Heceleme, cümle bölme, Ateşman formülü
  render.py             Erişilebilir HTML sayfası, temalar, anlama soruları
  pipeline.py           Bütün adımları birleştiren akış
  files.py              PDF ve metin dosyası okuma
  history.py            Son sayfalar (yalnızca kullanıcının kendi bilgisayarında)
  demo.py               Anahtarsız hazır örnek
tests/                  81 otomatik test
```

Testleri çalıştırmak için: `pip install pytest && python -m pytest`

Testler internete çıkmaz. Gemini ve Tavily isteklerinin doğru biçimde oluşturulduğu, gerçek kütüphaneler
kullanılarak ama HTTP katmanı sahte bir sunucuyla değiştirilerek denenir.

## Sadeleştirme kuralları (özet)

Tam liste `berrak/prompts.py` dosyasında. Kaynaklar: British Dyslexia Association *Dyslexia Style Guide*,
W3C *Making Content Usable for People with Cognitive and Learning Disabilities*, sade dil ilkeleri.

- Bir cümlede tek fikir, seviyeye göre en fazla 8 / 12 / 15 kelime
- Etken çatı ("yapılmaktadır" yerine "yapılır")
- **Türkçeye özgü:** uzun ek zincirlerini ve "-dığı için", "-masına rağmen" gibi iç içe yan cümleleri kırmak
- Ağır ve eski kelimeleri sadeleştirmek, yabancı terimleri açıklamak
- Kalın vurgu (italik, altı çizili, büyük harf yok)
- Önemli bilgi en başta, kısa bölümler, en fazla 3 cümlelik paragraflar
- Sadece kaynaktaki bilgiyi kullanmak, sayı ve tarihleri korumak

## Okunabilirlik ölçümü

Ateşman (1997) formülü: `198,825 − 40,175 × (hece/kelime) − 2,610 × (kelime/cümle)`

| Puan | Zorluk |
|---|---|
| 90–100 | Çok kolay |
| 70–89 | Kolay |
| 50–69 | Orta güçlükte |
| 30–49 | Zor |
| 0–29 | Çok zor |

Türkçede hece sayısı ünlü sayısına eşit olduğu için formül otomatik ve güvenilir şekilde hesaplanabilir.

## Sınırlamalar

- Yapay zekâ hata yapabilir. Kaynak numaraları, sayı kontrolü ve anlam denetimi riski azaltır, sıfırlamaz.
- Anlam denetimini de bir dil modeli yapar. Kanıtın kaynakta geçtiği programla doğrulanır, ama kararın kendisi yanılabilir.
- BM25 kelime eşleşmesine bakar; konuyu bambaşka kelimelerle anlatan bir paragrafı kaçırabilir.
- Heceleme kuralı bazı yabancı kökenli kelimeleri TDK yazımından farklı bölebilir.
- Sesli okuma kalitesi tarayıcıya bağlıdır.
- Gerçek disleksili ve DEHB'li kullanıcılarla henüz test edilmedi.
- **Berrak tanı koymaz.** Yalnızca okumayı kolaylaştırır.

## Geliştirme fikirleri

- Gerçek kullanıcılarla okuma süresi ve anlama testi
- Tarayıcı eklentisi: açık sayfayı tek tıkla sadeleştirme
- Anlam benzerliğine dayalı (gömme vektörleriyle) parça seçimi

## Lisans

Kod: MIT. Yazı tipleri: SIL Open Font License (lisans dosyaları `berrak/assets/fonts/` içinde).
