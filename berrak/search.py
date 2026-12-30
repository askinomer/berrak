"""İnternette Türkçe kaynak arama.

Öncelik: Tavily (ücretsiz plan, ayda 1.000 kredi; basic arama = 1 kredi). Sayfa metnini de verir.
Tavily anahtarı yoksa: DuckDuckGo (anahtar gerektirmez). DuckDuckGo yalnızca kısa özet döndürdüğü
için bulunan sayfalar ayrıca açılır ve asıl yazı metinleri okunur (read_page).
"""

from __future__ import annotations

import logging
import re, time  # noqa: E401
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from urllib.parse import quote, urlparse

log = logging.getLogger(__name__)

MAX_PAGE_CHARS = 60_000  # tek sayfadan okunacak en fazla metin; modele giden kısmı retrieval.py seçer
PAGE_TIMEOUT = 8  # saniye
SKIP_HOSTS = ("youtube.com", "youtu.be", "facebook.com", "instagram.com", "x.com", "twitter.com", "tiktok.com")
_NOISE_TAGS = ("script", "style", "noscript", "nav", "header", "footer", "aside", "form", "button",
               "svg", "figure", "iframe", "template")


@dataclass
class Source:
    title: str
    url: str
    content: str
    full: bool = True  # False: sayfa açılamadı, yalnızca arama motorunun kısa özeti var

    def as_dict(self) -> dict:
        return {"title": self.title, "url": self.url, "content": self.content, "full": self.full}


class SearchError(RuntimeError):
    pass


def tavily_search(query: str, api_key: str, max_results: int = 5) -> list[Source]:
    from tavily import TavilyClient

    client = TavilyClient(api_key=api_key)
    params = dict(
        query=query,
        search_depth="basic",  # 1 kredi; "advanced" 2 kredi harcar
        topic="general",
        max_results=max_results,
        country="turkey",
        language="tr",
        include_raw_content="text",
    )
    try:
        data = client.search(**params, filter_by_language=True)
    except Exception as exc:  # dil filtresi desteklenmezse veya hata verirse
        log.warning("Tavily dil filtresiyle başarısız (%s), filtresiz deneniyor.", exc)
        data = None
    if not data or not data.get("results"):
        # Dil filtresi hiç sonuç bırakmadıysa (nadir konular) filtresiz tekrar dene
        try:
            data = client.search(**params)
        except Exception as exc2:
            raise SearchError(f"Tavily araması başarısız: {exc2}") from exc2

    sources = []
    for r in data.get("results", []):
        raw = r.get("raw_content") or ""
        body = raw or r.get("content") or ""
        if len(body) < 80:
            continue
        sources.append(Source(r.get("title") or r.get("url", ""), r.get("url", ""),
                              body[:MAX_PAGE_CHARS], full=bool(raw)))
    return sources


def html_to_text(page: str) -> str:
    """HTML sayfasındaki paragrafları ve liste maddelerini satır satır verir."""
    from lxml import html as lxml_html

    try:
        root = lxml_html.fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", page))
    except Exception:  # boş ya da bozuk sayfa
        return ""
    for el in root.xpath("|".join(f"//{t}" for t in _NOISE_TAGS)):
        if el.getparent() is not None:
            el.drop_tree()
    body = root.xpath("//article") or root.xpath("//main") or [root]
    # Asıl yazı <article> içinde değilse (kısa kalıyorsa) sayfanın tamamına bak
    for scope in (body, [root]):
        lines = []
        for part in scope:
            for el in part.xpath(".//p|.//li[not(.//p) and not(.//li)]|.//blockquote[not(.//p)]"):
                line = re.sub(r"\s+", " ", el.text_content()).strip()
                line = re.sub(r"\[(?:\d+|kaynak belirtilmeli)\]", "", line)  # Vikipedi dipnotları
                if line:
                    lines.append(line)
        text = "\n".join(lines)
        if len(text) >= 400:
            return text[:MAX_PAGE_CHARS]
    return text


def read_page(url: str) -> str:
    """Sayfayı açar ve yazı metnini döndürür. Açılamazsa boş metin döner."""
    from ddgs import DDGS

    host = urlparse(url).netloc.lower().removeprefix("www.")
    skip = any(host == h or host.endswith("." + h) for h in SKIP_HOSTS)
    if skip or not url.startswith(("http://", "https://")) or url.lower().endswith(".pdf"):
        return ""
    try:
        page = DDGS(timeout=PAGE_TIMEOUT).extract(url, "text")["content"]
    except Exception as exc:
        log.info("Sayfa okunamadı: %s (%s)", url, exc)
        return ""
    return html_to_text(page if isinstance(page, str) else page.decode("utf-8", "replace"))


def read_pages(sources: list[Source], reader=None) -> list[Source]:
    """Sayfaları aynı anda okur. Okunamayan sayfada arama özeti kalır."""
    reader = reader or read_page
    pool = ThreadPoolExecutor(max_workers=8)
    jobs = {pool.submit(reader, s.url): s for s in sources}
    done, _ = wait(jobs, timeout=PAGE_TIMEOUT + 4)
    pool.shutdown(wait=False, cancel_futures=True)
    for job in done:
        s = jobs[job]
        text = "" if job.exception() else job.result()
        if len(text) > max(400, len(s.content)):
            s.content, s.full = text, True
    return sources


WIKI_AGENT = "Berrak/2.0 (https://github.com/askinomer/berrak; ogrenci projesi)"


def duckduckgo_search(query: str, max_results: int = 6) -> list[Source]:
    try:
        from ddgs import DDGS
    except ImportError as exc:
        raise SearchError("DuckDuckGo için 'ddgs' paketi kurulu değil.") from exc
    # ddgs her denemede arama motorlarını farklı sırayla dener; biri engellerse ikincisi çoğu zaman bulur
    for attempt in range(2):
        try:
            results = DDGS(timeout=10).text(query, region="tr-tr", safesearch="moderate", max_results=max_results)
            break
        except Exception as exc:
            if attempt:
                raise SearchError(f"DuckDuckGo araması başarısız: {exc}") from exc
            log.info("DuckDuckGo sonuç vermedi (%s), tekrar deneniyor.", exc)
            time.sleep(1)
    return [
        Source(r.get("title", ""), r.get("href", ""), r.get("body", "").strip(), full=False)
        for r in results
        if r.get("body")
    ]


def wikipedia_search(query: str, max_results: int = 4) -> list[Source]:
    """Son yedek: Türkçe Vikipedi'nin resmi API'si. Anahtar istemez."""
    from html import unescape

    import httpx

    from .readability import words
    from .retrieval import STOPWORDS, turkish_lower

    # "deprem neden olur" -> "deprem"; soru kelimeleri Vikipedi aramasını yanıltıyor
    terms = " ".join(w for w in words(query) if turkish_lower(w) not in STOPWORDS) or query
    try:
        resp = httpx.get("https://tr.wikipedia.org/w/api.php", timeout=10, headers={"User-Agent": WIKI_AGENT},
                         params={"action": "query", "list": "search", "srsearch": terms,
                                 "srlimit": max_results, "format": "json"})
        resp.raise_for_status()
        hits = resp.json()["query"]["search"]
    except Exception as exc:
        raise SearchError(f"Vikipedi araması başarısız: {exc}") from exc
    return [
        Source(f"{h['title']} - Vikipedi", "https://tr.wikipedia.org/wiki/" + quote(h["title"].replace(" ", "_")),
               unescape(re.sub(r"<[^>]+>", "", h.get("snippet", ""))).strip(), full=False)
        for h in hits
    ]


def search(queries: list[str], tavily_key: str | None, max_results: int = 5,
           on_step=lambda msg: None) -> tuple[list[Source], str]:
    """Bir veya birden fazla sorguyu arar, aynı URL'leri tekilleştirir.

    Tavily hata verirse (kota bitti, anahtar geçersiz) DuckDuckGo ile devam edilir.
    Dönüş: (kaynaklar, kullanılan_motor)
    """
    def run(engine_search) -> tuple[list[Source], list[str]]:
        seen, merged, errors = set(), [], []
        for q in queries:
            try:
                batch = engine_search(q)
            except SearchError as exc:
                errors.append(str(exc))
                continue
            for s in batch:
                if s.url and s.url not in seen:
                    seen.add(s.url)
                    merged.append(s)
        return merged[: max_results + 3], errors

    errors: list[str] = []
    if tavily_key:
        found, errors = run(lambda q: tavily_search(q, tavily_key, max_results))
        if found:
            return found, "Tavily"
        on_step("Tavily sonuç vermedi, DuckDuckGo deneniyor…")

    found, more = run(lambda q: duckduckgo_search(q, max_results))
    engine = "DuckDuckGo"
    if not found:
        on_step("DuckDuckGo sonuç vermedi, Vikipedi deneniyor…")
        found, last = run(lambda q: wikipedia_search(q, 4))
        engine, more = "Vikipedi", more + last
    if not found:
        raise SearchError("; ".join(errors + more) or "Sonuç bulunamadı.")
    on_step(f"{len(found)} sayfa okunuyor…")
    return read_pages(found), engine
