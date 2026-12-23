"""Uçtan uca akış (arayüzden bağımsız):

arama → parça seçimi → sadeleştirme → denetim ve düzeltme → ölçüm
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from .evaluation import ClaimReport, build_claim_report, claims
from .llm import BerrakIcerik, GeminiClient, LLMError
from .readability import ReadabilityReport, analyze, prose_only, reading_minutes, turkish_lower
from .repair import Fix, repair, split_long_paragraphs
from .retrieval import select
from .search import search

log = logging.getLogger(__name__)

MAX_PASTED_CHARS = 30_000


@dataclass
class Result:
    content: BerrakIcerik
    sources: list[dict]
    before: ReadabilityReport
    after: ReadabilityReport
    minutes: int
    engine: str = ""
    model: str = ""
    queries: list[str] = field(default_factory=list)
    is_demo: bool = False
    level: str = "Ortaokul"
    selection: dict = field(default_factory=dict)  # retrieval.select istatistikleri
    fixes: list[Fix] = field(default_factory=list)  # kabul edilen otomatik düzeltmeler
    flagged: int = 0  # ilk denetimde takılan parça sayısı
    claims: ClaimReport | None = None  # anlam denetimi yapıldıysa sonucu
    saved_as: str = ""  # geçmişteki dosya adı


def _finish(content, sources, original_text, **kw) -> Result:
    after = analyze(content.plain_text())
    return Result(
        content=content,
        sources=sources,
        before=analyze(prose_only(original_text)),
        after=after,
        minutes=reading_minutes(after.words),
        **kw,
    )


def run_topic(
    topic: str,
    level: str,
    gemini_key: str,
    tavily_key: str | None = None,
    deep: bool = False,
    models: list[str] | None = None,
    llm: GeminiClient | None = None,
    on_step=lambda msg: None,
) -> Result:
    llm = llm or GeminiClient(gemini_key, models)

    queries = [topic]
    if deep:
        on_step("Arama sorguları planlanıyor…")
        planned = llm.plan_queries(topic, n=3)
        # "Fotosentez nedir?" ile "fotosentez nedir" aynı sorgu sayılır; boşuna kredi harcanmaz
        seen, queries = set(), []
        for q in [topic, *planned]:
            key = re.sub(r"[^\w\s]", "", turkish_lower(q)).strip()
            if key and key not in seen:
                seen.add(key)
                queries.append(q)
        queries = queries[:3]

    on_step(f"İnternette aranıyor: {', '.join(queries)}")
    found, engine = search(queries, tavily_key, max_results=5, on_step=on_step)
    sources, stats = select(" ".join(queries), [s.as_dict() for s in found])
    if stats["secilen"]:
        on_step(f"{stats['parca']} paragraftan konuyla en ilgili {stats['secilen']} tanesi seçildi.")

    return run_sources(sources, level, gemini_key, topic, engine=engine, queries=queries, llm=llm,
                       selection=stats, on_step=on_step)


def run_sources(
    sources: list[dict],
    level: str,
    gemini_key: str,
    topic: str,
    engine: str = "",
    queries: list[str] | None = None,
    models: list[str] | None = None,
    llm: GeminiClient | None = None,
    selection: dict | None = None,
    baseline: bool = False,
    on_step=lambda msg: None,
) -> Result:
    """Önceden bulunmuş kaynakları sadeleştirir. Aynı kaynakları farklı seviyelerde ya da
    kurallı/kuralsız istemle karşılaştırmak için de kullanılır (yeni arama yapılmaz)."""
    llm = llm or GeminiClient(gemini_key, models)
    original = "\n".join(s["content"] for s in sources)
    return _write(llm, sources, level, topic, original, on_step, baseline, engine=engine,
                  queries=list(queries or [topic]), selection=selection or {})


def _write(llm, sources, level, topic, original, on_step, baseline=False, **kw) -> Result:
    """Sadeleştir, denetle, gerekiyorsa düzelttir."""
    on_step(f"{len(sources)} kaynak {level} seviyesinde sadeleştiriliyor…" if topic else "Metin sadeleştiriliyor…")
    content = llm.simplify(sources, level, topic=topic, baseline=True) if baseline else \
        llm.simplify(sources, level, topic=topic)
    model, fixes, flagged = llm.last_model or "", [], 0
    if not baseline:  # karşılaştırma deneyinde modelin ham çıktısı ölçülür
        on_step("Kurallar denetleniyor…")
        try:
            content, fixes, flagged = repair(content, sources, level, llm)
        except LLMError as exc:  # düzeltme turu isteğe bağlıdır; olmazsa ilk metin kullanılır
            log.warning("Düzeltme turu yapılamadı: %s", exc)
            content = split_long_paragraphs(content)
        if fixes:
            on_step(f"{len(fixes)} parça otomatik düzeltildi.")
    return _finish(content, sources, original, model=model, level=level, fixes=fixes, flagged=flagged, **kw)


def verify_result(result: Result, gemini_key: str, models: list[str] | None = None,
                  llm: GeminiClient | None = None) -> ClaimReport:
    """Anlam denetimi: metindeki her bilgi kaynaklarda gerçekten var mı?"""
    llm = llm or GeminiClient(gemini_key, models)
    items = claims(result.content)
    numbered = "\n".join(f"{i}. {t}" for i, t in enumerate(items, 1))
    answers = llm.verify(numbered, result.sources, writer=result.model)
    return build_claim_report(items, answers, result.sources, llm.last_model or "")


def run_text(
    text: str,
    level: str,
    gemini_key: str,
    title: str = "Yapıştırılan metin",
    models: list[str] | None = None,
    llm: GeminiClient | None = None,
    on_step=lambda msg: None,
) -> Result:
    llm = llm or GeminiClient(gemini_key, models)
    text = text.strip()[:MAX_PASTED_CHARS]
    sources = [{"title": title, "url": "", "content": text}]
    return _write(llm, sources, level, None, text, on_step, engine="—")
