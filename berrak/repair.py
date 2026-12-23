"""Modelin yazdığı metni programla denetler ve sorunlu parçaları düzelttirir.

Akış:  yaz → denetle → düzelt → yeniden denetle
Denetimi yapay zekâ değil, sayılabilen kurallar yapar: cümle uzunluğu, kaynak numarası, sayılar.
Model yalnızca sorunlu parçaları yeniden yazar. Yeni parça gerçekten daha iyiyse kabul edilir,
değilse eskisi kalır; yani düzeltme turu sonucu hiçbir zaman kötüleştiremez.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .evaluation import CITE_RE, clean, numbers
from .llm import BerrakIcerik
from .prompts import LEVELS
from .readability import sentence_pieces, split_sentences, words

MAX_PARAGRAPH_SENTENCES = 3
MAX_ITEMS = 20  # tek istekte düzeltilecek en fazla parça


@dataclass
class Unit:
    """İçerikteki tek bir metin parçası ve yeri."""

    path: tuple
    text: str
    needs_citation: bool


@dataclass
class Fix:
    """Kabul edilen bir düzeltme (arayüzde gösterilir)."""

    before: str
    after: str
    reasons: list[str] = field(default_factory=list)


def units(c: BerrakIcerik) -> list[Unit]:
    out = [Unit(("kisaca", i), t, True) for i, t in enumerate(c.kisaca)]
    for i, b in enumerate(c.bolumler):
        out.append(Unit(("bolumler", i, "ozet"), b.ozet, False))
        out += [Unit(("bolumler", i, "paragraflar", j), t, True) for j, t in enumerate(b.paragraflar)]
        out += [Unit(("bolumler", i, "maddeler", j), t, True) for j, t in enumerate(b.maddeler)]
    out.append(Unit(("akilda_kalsin",), c.akilda_kalsin, False))
    return [u for u in out if u.text.strip()]


def _set(data: dict, path: tuple, value: str) -> None:
    for key in path[:-1]:
        data = data[key]
    data[path[-1]] = value


def problems(text: str, needs_citation: bool, max_words: int, n_sources: int, source_numbers: set[str]) -> list[str]:
    """Bir metin parçasındaki sorunlar, insanın okuyabileceği cümlelerle."""
    out = []
    for s in split_sentences(clean(text)):
        n = len(words(s))
        if n > max_words:
            out.append(f"{n} kelimelik cümle var, sınır {max_words}")
    cited = [int(n) for m in CITE_RE.finditer(text) for n in re.findall(r"\d+", m.group(1))]
    invalid = sorted({n for n in cited if not 1 <= n <= n_sources})
    if invalid:
        out.append("var olmayan kaynak numarası: " + ", ".join(f"[{n}]" for n in invalid))
    if needs_citation and not any(1 <= n <= n_sources for n in cited):
        out.append("kaynak numarası yok")
    unknown = sorted(numbers(clean(text)) - source_numbers)
    if unknown:
        out.append("kaynaklarda geçmeyen sayı: " + ", ".join(unknown))
    return out


def split_long_paragraphs(c: BerrakIcerik) -> BerrakIcerik:
    """3 cümleden uzun paragrafları böler. Bunun için modele sormaya gerek yok."""
    data = c.model_dump()
    for b in data["bolumler"]:
        paras = []
        for p in b["paragraflar"]:
            pieces = sentence_pieces(p.strip())
            chunks = [pieces[i : i + MAX_PARAGRAPH_SENTENCES] for i in range(0, len(pieces), MAX_PARAGRAPH_SENTENCES)]
            joined = [" ".join(ch) for ch in chunks]
            # Kalın vurgu iki cümleye yayılıyorsa bölmek ** işaretini bozar; öyleyse olduğu gibi bırak
            paras += joined if all(x.count("**") % 2 == 0 for x in joined) else [p]
        b["paragraflar"] = paras
    return BerrakIcerik.model_validate(data)


def _acceptable(old: str, new: str, old_problems: list[str], new_problems: list[str], source_numbers: set[str]) -> bool:
    n_old, n_new = len(words(clean(old))), len(words(clean(new)))
    return (
        len(new_problems) < len(old_problems)
        and 0.5 * n_old <= n_new <= 2 * n_old + 5  # bilgi atılmasın, metin şişmesin
        and new.count("**") % 2 == 0
        and numbers(clean(new)) <= numbers(clean(old)) | source_numbers
    )


def repair(c: BerrakIcerik, sources: list[dict], level: str, llm) -> tuple[BerrakIcerik, list[Fix], int]:
    """Dönüş: (içerik, kabul edilen düzeltmeler, başta bulunan sorunlu parça sayısı)"""
    limit = LEVELS[level]["max_words"]
    src_numbers = numbers("\n".join(s.get("content", "") for s in sources))

    def check(u: Unit, text: str) -> list[str]:
        return problems(text, u.needs_citation, limit, len(sources), src_numbers)

    flagged = [(u, ps) for u in units(c) if (ps := check(u, u.text))]
    if not flagged:
        return split_long_paragraphs(c), [], 0

    batch = flagged[:MAX_ITEMS]
    items = "\n".join(f"{i}. SORUN: {'; '.join(ps)}\n   METİN: {u.text}" for i, (u, ps) in enumerate(batch, 1))
    answers = llm.repair(items, sources, level)

    data, fixes = c.model_dump(), []
    for i, (u, ps) in enumerate(batch, 1):
        new = re.sub(r"\s*\n+\s*", " ", answers.get(i, "")).strip()
        if new and _acceptable(u.text, new, ps, check(u, new), src_numbers):
            _set(data, u.path, new)
            fixes.append(Fix(u.text, new, ps))
    return split_long_paragraphs(BerrakIcerik.model_validate(data)), fixes, len(flagged)
