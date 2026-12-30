"""Sayfa okuma, parça seçimi, dosya okuma ve geçmiş testleri."""

import io

import pytest

from berrak import history, search as search_mod
from berrak.demo import DEMO_ORIGINAL, demo_result
from berrak.evaluation import ClaimCheck, ClaimReport
from berrak.files import FileError, read_upload, unwrap
from berrak.repair import Fix
from berrak.retrieval import bm25, passages, select, stem, terms

DEPREM = "Deprem, yer kabuğundaki kırılmalar yüzünden ortaya çıkan titreşimlerin dalgalar hâlinde yayılmasıdır."
FAY = "Türkiye'de depremlerin büyük bölümü Kuzey Anadolu Fay Hattı üzerinde meydana gelir."
HAVA = "Hava durumu bugün yurt genelinde parçalı bulutlu geçecek, sıcaklıklar biraz daha artacak."
CEREZ = "Bu site deprem haberleri için çerez kullanır, devam ederek çerez politikamızı kabul edersiniz."


def test_stem_joins_turkish_suffixes():
    assert {stem(w) for w in ("deprem", "Depremin", "DEPREMLER", "depremde")} == {"depre"}
    assert stem("Iğdır'da") == "ığdır" and stem("İklimi") == "iklim"
    assert terms("Deprem neden olur?") == ["depre"]


def test_bm25_ranks_relevant_passage_first():
    docs = [terms(HAVA), terms(DEPREM), terms(FAY)]
    scores = bm25(terms("deprem fay hattı"), docs)
    assert scores[0] == 0 and scores[2] > scores[1] > 0


def test_select_finds_article_behind_long_menu():
    """Eski yöntem ilk 4.000 karakteri alıyordu; menüsü uzun sayfada asıl yazı hiç okunmuyordu."""
    page = "Ana sayfa\nGiriş yap\nKategoriler\n" * 300 + "\n".join([CEREZ, HAVA, DEPREM, FAY])
    assert DEPREM not in page[:4000]
    found, stats = select("Deprem neden olur?", [{"title": "A", "url": "a", "content": page}])
    assert found[0]["content"] == f"{DEPREM}\n{FAY}"  # sıra korunur; menü, çerez, hava durumu yok
    assert stats["parca"] == 3 and stats["secilen"] == 2


def test_select_respects_limit_and_drops_copies_and_unrelated_sources():
    long_page = "\n".join(f"{DEPREM} Örnek cümle numarası {i} burada yer alıyor." for i in range(100))
    found, _ = select("deprem", [
        {"title": "A", "url": "a", "content": long_page},
        {"title": "B", "url": "b", "content": FAY},
        {"title": "Kopya", "url": "c", "content": FAY},
        {"title": "İlgisiz", "url": "d", "content": HAVA},
    ])
    assert [s["title"] for s in found] == ["A", "B"]
    assert len(found[0]["content"]) <= 4000


def test_select_keeps_short_snippets():
    src = [{"title": "A", "url": "a", "content": "Kısa özet."}]
    assert select("deprem", src)[0][0]["content"] == "Kısa özet."


def test_passages_split_long_paragraphs_at_sentences():
    parts = passages(" ".join([DEPREM, FAY] * 10))
    assert len(parts) > 1 and all(len(p) <= 700 and p.endswith(".") for p in parts)


# ---------- Sayfa okuma ----------
PAGE = f"""<?xml version="1.0" encoding="utf-8"?><html><head><style>p{{}}</style></head><body>
<nav><ul><li>Ana sayfa</li></ul></nav><header><p>Site adı</p></header>
<article><h1>Deprem</h1><p>{DEPREM}[1]</p><ul><li>{FAY}</li></ul><p>{HAVA * 4}</p></article>
<footer><p>Tüm hakları saklıdır.</p></footer><script>var a = "<p>kod</p>";</script></body></html>"""


def test_html_to_text_keeps_article_only():
    text = search_mod.html_to_text(PAGE)
    assert text.splitlines()[:2] == [DEPREM, FAY]
    assert "Ana sayfa" not in text and "Site adı" not in text and "hakları" not in text and "kod" not in text
    assert search_mod.html_to_text("") == ""


def test_pages_are_read_and_failures_keep_snippet():
    def reader(url):
        if "bozuk" in url:
            raise RuntimeError("bağlantı koptu")
        return DEPREM * 10

    a = search_mod.Source("A", "https://iyi.org", "kısa özet", full=False)
    b = search_mod.Source("B", "https://bozuk.org", "kısa özet", full=False)
    search_mod.read_pages([a, b], reader)
    assert a.full and a.content.startswith("Deprem,")
    assert not b.full and b.content == "kısa özet"


def test_social_media_and_pdf_links_are_not_opened(monkeypatch):
    import ddgs

    class Boom:
        def __init__(self, *a, **k):
            raise AssertionError("sayfa açılmamalı")

    monkeypatch.setattr(ddgs, "DDGS", Boom)
    for url in ("https://www.youtube.com/watch?v=1", "https://a.org/x.pdf", "file:///etc/passwd"):
        assert search_mod.read_page(url) == ""


def test_falls_back_to_duckduckgo_when_tavily_fails(monkeypatch):
    def broken(*a):
        raise search_mod.SearchError("kota bitti")

    monkeypatch.setattr(search_mod, "tavily_search", broken)
    monkeypatch.setattr(search_mod, "duckduckgo_search",
                        lambda q, n: [search_mod.Source("A", "https://a.org", "özet", full=False)])
    monkeypatch.setattr(search_mod, "read_page", lambda url: "")
    found, engine = search_mod.search(["deprem"], "tvly-x")
    assert engine == "DuckDuckGo" and found[0].title == "A"

    # DuckDuckGo da sonuç vermezse Türkçe Vikipedi'nin API'si kullanılır
    import httpx

    asked = {}

    def fake_get(url, params, **kw):
        asked.update(params)
        hits = [{"title": "Tektonik deprem", "snippet": '<span class="x">Deprem</span> &quot;sarsıntı&quot;'}]
        return httpx.Response(200, json={"query": {"search": hits}}, request=httpx.Request("GET", url))

    monkeypatch.setattr(search_mod, "duckduckgo_search", broken)
    monkeypatch.setattr(httpx, "get", fake_get)
    found, engine = search_mod.search(["Deprem neden olur?"], None)
    assert engine == "Vikipedi" and asked["srsearch"] == "Deprem"
    assert found[0].url == "https://tr.wikipedia.org/wiki/Tektonik_deprem"
    assert found[0].content == 'Deprem "sarsıntı"'


# ---------- Dosya okuma ----------
def test_unwrap_joins_broken_lines():
    text = "Deprem, yer kabuğunda biriken enerjinin aniden boşalması sonucu olu-\nşan sarsıntıdır.\nBaşlık\n1. Çök\n2. Kapan"
    assert unwrap(text).splitlines() == [
        "Deprem, yer kabuğunda biriken enerjinin aniden boşalması sonucu oluşan sarsıntıdır.",
        "Başlık", "1. Çök", "2. Kapan"]


def test_reads_text_files_in_old_turkish_encoding():
    assert read_upload("not.txt", "Işık ve gölge çok şaşırtıcı.".encode("cp1254")) == "Işık ve gölge çok şaşırtıcı."


def test_empty_or_broken_pdf_gives_clear_message():
    from pypdf import PdfWriter

    w, buf = PdfWriter(), io.BytesIO()
    w.add_blank_page(200, 200)
    w.write(buf)
    with pytest.raises(FileError, match="Taranmış"):
        read_upload("bos.pdf", buf.getvalue())
    with pytest.raises(FileError):
        read_upload("bozuk.pdf", b"bu bir pdf degil")


# ---------- Geçmiş ----------
def test_history_round_trip(tmp_path):
    r = demo_result()
    r.fixes, r.flagged = [Fix("eski", "yeni", ["uzun"])], 2
    r.claims = ClaimReport([ClaimCheck("bilgi", "destekli", "kanıt", True, 1)], "model-b")
    path = history.save(r, tmp_path)
    assert history.save(r, tmp_path) == path  # aynı sonuç ikinci kez yeni dosya açmaz
    [entry] = history.entries(tmp_path)
    assert entry.title == "Fotosentez nedir?" and "İlkokul" in entry.label
    back = history.load(entry.path)
    assert back.content == r.content and back.fixes == r.fixes and back.claims == r.claims
    assert back.after == r.after and back.level == "İlkokul"
    (tmp_path / "bozuk.json").write_text("{", encoding="utf-8")
    assert len(history.entries(tmp_path)) == 1  # bozuk kayıt uygulamayı durdurmaz
    history.clear(tmp_path)
    assert history.entries(tmp_path) == []


def test_history_keeps_only_recent_pages(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "KEEP", 3)
    for i in range(5):
        r = demo_result()
        r.saved_as = f"2026010{i}-000000-x.json"
        history.save(r, tmp_path)
    assert sorted(p.name[:8] for p in tmp_path.glob("*.json")) == ["20260102", "20260103", "20260104"]


def test_demo_source_is_labelled_honestly():
    [s] = demo_result().sources
    assert s["url"] == "" and "proje ekibi yazdı" in s["title"] and s["content"] == DEMO_ORIGINAL
