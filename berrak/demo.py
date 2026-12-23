"""API anahtarı olmadan arayüzü gösterebilmek için hazır örnek içerik.

Sunumda internet veya kota sorunu çıkarsa yedek olarak da kullanılabilir. Kaynak metin de
sade metin de elle yazıldı; modelin çıktısı değildir ve arayüzde böyle belirtilir.
"""

from .llm import BerrakIcerik
from .pipeline import Result, _finish

DEMO_TOPIC = "Fotosentez nedir?"

# Ateşman karşılaştırması için ansiklopedik üslupta yazılmış örnek "kaynak" metni
DEMO_PARAGRAPH = (  # canlı testte "yapıştırılan metin" olarak da kullanılır
    "Fotosentez, klorofil pigmentine sahip olan bitkiler, algler ve bazı bakteriler tarafından "
    "güneş ışığından elde edilen enerjinin kullanılmasıyla, atmosferden alınan karbondioksit ile "
    "kökler vasıtasıyla topraktan emilen suyun, kloroplast organellerinde gerçekleşen bir dizi "
    "biyokimyasal tepkime neticesinde glikoz gibi organik bileşiklere dönüştürülmesi sürecidir. "
    "Işığa bağımlı tepkimeler tilakoit zarlarında meydana gelirken, ışıktan bağımsız tepkimeler "
    "olarak da adlandırılan Calvin döngüsü stromada gerçekleştirilmektedir. Bu süreç sonucunda "
    "yan ürün olarak açığa çıkan oksijenin atmosfere verilmesi, aerobik solunum yapan canlıların "
    "yaşamlarını sürdürebilmeleri açısından vazgeçilmez bir öneme sahip bulunmaktadır."
)

DEMO_ORIGINAL = DEMO_PARAGRAPH + "\n" + (
    "Yunanca kökenli olup ışık anlamına gelen \"foto\" ile birleştirme anlamına gelen \"sentez\" "
    "sözcüklerinin bir araya getirilmesiyle oluşturulan bu terim, ışık aracılığıyla gerçekleştirilen "
    "birleştirme işlemini ifade etmektedir. Klorofil pigmenti, ışığı soğurma görevini yerine "
    "getirmesinin yanı sıra bitkilere karakteristik yeşil rengini kazandırmaktadır. Bitkiler tarafından "
    "üretilen organik bileşikler, otçul canlılar tarafından tüketilmeleri yoluyla besin zincirinin "
    "sonraki basamaklarına aktarılmakta olduğundan fotosentez, besin zincirinin başlangıç noktasını "
    "oluşturmaktadır."
)

DEMO_SOURCES = [
    {"title": "Örnek ansiklopedi metni (proje ekibi yazdı)", "url": "", "content": DEMO_ORIGINAL, "full": True},
]

DEMO_CONTENT = BerrakIcerik.model_validate({
    "baslik": "Fotosentez nedir?",
    "kisaca": [
        "Fotosentez, bitkilerin kendi besinini üretmesidir. [1]",
        "Bunun için **güneş ışığı**, su ve karbondioksit kullanırlar. [1]",
        "Sonunda şeker ve **oksijen** oluşur. [1]",
    ],
    "bolumler": [
        {
            "baslik": "Fotosentez ne demek?",
            "ozet": "Fotosentez, ışık yardımıyla besin yapmak demektir.",
            "paragraflar": [
                "Kelime iki parçadan oluşur. \"Foto\" ışık demektir. \"Sentez\" ise birleştirmek demektir. [1]",
                "Bitkiler besinlerini **kendileri üretir**. Bazı bakteriler de bunu yapar. [1]",
            ],
            "maddeler": [],
        },
        {
            "baslik": "Bitkinin nelere ihtiyacı var?",
            "ozet": "Fotosentez için 4 şey gerekir.",
            "paragraflar": [],
            "maddeler": [
                "**Güneş ışığı** enerjiyi verir. [1]",
                "**Su**, topraktan kökler yoluyla gelir. [1]",
                "**Karbondioksit** havadan gelir. [1]",
                "**Klorofil** ışığı yakalar. Bitkiye yeşil rengini de verir. [1]",
            ],
        },
        {
            "baslik": "Fotosentez nasıl olur?",
            "ozet": "Fotosentez adım adım olur.",
            "paragraflar": [
                "Bitkinin içinde çok küçük yapılar var. Bunlara **kloroplast** denir. Fotosentez burada olur. [1]",
            ],
            "maddeler": [
                "Klorofil güneş ışığını yakalar. [1]",
                "Bitki bu ışığın enerjisini kullanır. [1]",
                "Su ve karbondioksit birleşir. [1]",
                "Glikoz adlı şeker ve oksijen oluşur. [1]",
            ],
        },
        {
            "baslik": "Neden önemli?",
            "ozet": "Canlıların yaşamı fotosenteze bağlıdır.",
            "paragraflar": [
                "Bitkiler oksijeni havaya bırakır. Biz bu oksijenle **nefes alırız**. [1]",
                "Hayvanlar bitkileri yer. Böylece besin onlara geçer. Yani besin zinciri fotosentezle başlar. [1]",
            ],
            "maddeler": [],
        },
    ],
    "sozluk": [
        {"terim": "Klorofil", "aciklama": "Bitkiye yeşil rengini veren madde. Işığı yakalar."},
        {"terim": "Kloroplast", "aciklama": "Fotosentezin yapıldığı küçük yapı."},
        {"terim": "Karbondioksit", "aciklama": "Havada bulunan bir gaz."},
        {"terim": "Glikoz", "aciklama": "Bitkinin ürettiği bir tür şeker."},
    ],
    "akilda_kalsin": "Bitkiler ışıkla kendi besinini ve oksijeni üretir.",
    "sorular": [
        {"soru": "Bitkide ışığı hangi madde yakalar?", "dogru": "Klorofil", "yanlislar": ["Oksijen", "Glikoz"]},
        {"soru": "Karbondioksit bitkiye nereden gelir?", "dogru": "Havadan", "yanlislar": ["Topraktan", "Güneşten"]},
        {"soru": "Fotosentezin sonunda ne oluşur?", "dogru": "Şeker ve oksijen",
         "yanlislar": ["Su ve ışık", "Klorofil ve su"]},
    ],
    "eksik_bilgi": "",
})


def demo_result() -> Result:
    return _finish(DEMO_CONTENT, DEMO_SOURCES, DEMO_ORIGINAL, engine="Demo", model="—",
                   queries=[DEMO_TOPIC], is_demo=True, level="İlkokul")
