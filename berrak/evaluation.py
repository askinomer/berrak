"""Sadeleştirme çıktısının kurallara uyumunu ve kaynaklara bağlılığını ölçen yardımcılar.

Canlı test betiği (canli_test.py) bu ölçümleri her konu için hesaplar.
Hepsi saf fonksiyonlardır; internete çıkmaz.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .llm import BerrakIcerik, Denetim
from .prompts import LEVELS
from .readability import split_sentences, turkish_lower, words

CITE_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
NUM_RE = re.compile(r"\d[\d.,]*\d|\d")


def clean(text: str) -> str:
    """Kaynak numaralarını ve kalın işaretlerini atar."""
    return CITE_RE.sub("", BOLD_RE.sub(r"\1", text or ""))


def _pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def numbers(text: str) -> set[str]:
    """Metindeki 2+ basamaklı sayılar (yıl, yüzde, ölçü). Nokta ve virgül yok sayılır."""
    out = set()
    for n in NUM_RE.findall(text or ""):
        digits = re.sub(r"\D", "", n)
        if len(digits) >= 2:
            out.add(digits)
    return out


def rule_compliance(c: BerrakIcerik, level: str, n_sources: int) -> dict:
    """Sistem prompt'undaki biçim kurallarına uyumu sayar."""
    cfg = LEVELS[level]
    limit = cfg["max_words"]

    sent_lens = [len(words(s)) for s in split_sentences(c.plain_text())]
    over = sum(1 for n in sent_lens if n > limit)
    paras = [p for b in c.bolumler for p in b.paragraflar]
    para_sents = [len(split_sentences(clean(p))) for p in paras]
    para_bold = [len(BOLD_RE.findall(p)) for p in paras]

    # Bilgi taşıyan birimler: Kısaca maddeleri, paragraflar ve madde işaretli satırlar
    units = [u for u in [*c.kisaca, *paras, *[m for b in c.bolumler for m in b.maddeler]] if u.strip()]
    cited = sum(1 for u in units if CITE_RE.search(u))
    invalid = sum(
        1
        for u in units
        for m in CITE_RE.finditer(u)
        for n in re.findall(r"\d+", m.group(1))
        if not 1 <= int(n) <= n_sources
    )

    return {
        "cumle_sayisi": len(sent_lens),
        "cumle_siniri": limit,
        "siniri_asan_cumle": over,
        "siniri_asan_cumle_yuzde": _pct(over, len(sent_lens)),
        "en_uzun_cumle": max(sent_lens, default=0),
        "paragraf_sayisi": len(paras),
        "uc_cumleyi_asan_paragraf": sum(1 for n in para_sents if n > 3),
        "ikiden_fazla_vurgulu_paragraf": sum(1 for n in para_bold if n > 2),
        "bolum_sayisi": len(c.bolumler),
        "bolum_siniri": cfg["max_sections"],
        "bolum_siniri_uygun": len(c.bolumler) <= cfg["max_sections"],
        "kisaca_madde": len(c.kisaca),
        "akilda_kalsin_var": bool(c.akilda_kalsin.strip()),
        "sozluk_terim": len(c.sozluk),
        "kaynakli_birim": cited,
        "toplam_birim": len(units),
        "kaynakli_birim_yuzde": _pct(cited, len(units)),
        "gecersiz_kaynak_no": invalid,
        "eksik_bilgi_notu": bool(c.eksik_bilgi.strip()),
    }


def number_grounding(c: BerrakIcerik, sources: list[dict]) -> dict:
    """Çıktıdaki sayılar kaynak metinlerde geçiyor mu? (uydurma sayı kontrolü)

    Not: "3 şey gerekir" gibi tek basamaklı sayılar sayılmaz. Kaynakta farklı yazılmış
    bir sayı (ör. "yüzde kırk" ↔ "%40") eşleşmeyebilir; bu yüzden eşleşmeyenler elle kontrol edilmelidir.
    """
    out_nums = numbers(c.plain_text())
    src_nums = numbers("\n".join(s.get("content", "") for s in sources))
    return {
        "sayi": len(out_nums),
        "kaynakta_gecen": len(out_nums & src_nums),
        "kaynakta_gecmeyen": sorted(out_nums - src_nums),
    }


# ---------- Anlam denetimi ----------
VERDICTS = ("destekli", "kismen", "desteksiz")


@dataclass
class ClaimCheck:
    claim: str
    verdict: str  # destekli | kismen | desteksiz | denetlenmedi
    evidence: str = ""  # modelin gösterdiği kaynak cümlesi
    evidence_found: bool = False  # bu cümle kaynakta gerçekten var mı? (programla bakılır)
    source_no: int = 0


@dataclass
class ClaimReport:
    checks: list[ClaimCheck] = field(default_factory=list)
    model: str = ""

    def count(self, verdict: str) -> int:
        return sum(1 for c in self.checks if c.verdict == verdict)

    @property
    def supported_pct(self) -> float | None:
        return _pct(self.count("destekli"), len(self.checks))


def claims(c: BerrakIcerik) -> list[str]:
    """Metindeki bilgi birimleri: Kısaca maddeleri, paragraflar ve maddeler."""
    found = [*c.kisaca, *[t for b in c.bolumler for t in [*b.paragraflar, *b.maddeler]]]
    return list(dict.fromkeys(t.strip() for t in found if words(t)))


def _norm_words(text: str) -> list[str]:
    return re.findall(r"\w+", turkish_lower(text))


def find_evidence(quote: str, sources: list[dict], min_ratio: float = 0.85) -> int:
    """Alıntının geçtiği kaynağın numarası; hiçbirinde yoksa 0.

    Model alıntıyı küçük farklarla (tırnak, ek, üç nokta) kopyalayabilir. Bu yüzden aynı uzunluktaki
    bir metin penceresinde kelimelerin en az %85'inin geçmesi yeterli sayılır.
    """
    q = _norm_words(quote)
    if len(q) < 3:
        return 0
    want = set(q)
    for i, s in enumerate(sources, 1):
        text = _norm_words(s.get("content", ""))
        if " ".join(q) in " ".join(text):
            return i
        size = len(q) + 3
        for start in range(0, max(1, len(text) - size + 1)):
            if len(want & set(text[start : start + size])) >= min_ratio * len(want):
                return i
    return 0


def build_claim_report(items: list[str], answers: list[Denetim], sources: list[dict], model: str = "") -> ClaimReport:
    """Modelin kararlarını programla sınar: "destekli" dediği bilginin kanıtı kaynakta yoksa
    karar "kismen"e düşürülür. Böylece denetçi model de uyduramaz."""
    by_no = {a.no: a for a in answers}
    report = ClaimReport(model=model)
    for i, claim in enumerate(items, 1):
        a = by_no.get(i)
        if a is None:
            report.checks.append(ClaimCheck(clean(claim).strip(), "denetlenmedi"))
            continue
        verdict = turkish_lower(a.karar).strip().replace("kısmen", "kismen")
        if verdict not in VERDICTS:
            verdict = "kismen"
        where = find_evidence(a.kanit, sources)
        if verdict == "destekli" and not where:
            verdict = "kismen"
        report.checks.append(ClaimCheck(clean(claim).strip(), verdict, a.kanit.strip(), bool(where), where))
    return report
