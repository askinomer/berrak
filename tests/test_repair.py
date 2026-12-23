"""Denetim, otomatik düzeltme ve anlam denetimi testleri."""

import pytest

from berrak import pipeline
from berrak.demo import DEMO_CONTENT, DEMO_SOURCES
from berrak.evaluation import build_claim_report, claims, find_evidence
from berrak.llm import Denetim, LLMError
from berrak.repair import problems, repair, split_long_paragraphs, units

SRC = [{"title": "K", "url": "https://a.org",
        "content": "Deprem, yer kabuğunda biriken enerjinin aniden boşalmasıyla oluşur. 1999 yılında "
                   "Gölcük merkezli büyük bir deprem yaşandı."}]
LONG = "Depremler yer kabuğunda uzun süre biriken enerjinin bir anda boşalması sonucunda ortaya çıkar. [1]"


class FakeLLM:
    last_model = "model-a"

    def __init__(self, answers=None, error=None):
        self.answers, self.error, self.items = answers or {}, error, None

    def simplify(self, sources, level, topic=None, baseline=False):
        return content(LONG)

    def repair(self, items, sources, level):
        self.items = items
        if self.error:
            raise self.error
        return self.answers


def content(*paragraphs):
    """Demo içeriğinin ilk paragrafları yerine verilenleri koyar; geri kalanı kurallara uygundur."""
    c = DEMO_CONTENT.model_copy(deep=True)
    c.bolumler[0].paragraflar = list(paragraphs)
    return c


def test_problems_are_found_by_rules():
    assert problems("Kısa bir cümle. [1]", True, 8, 1, set()) == []
    found = problems("Oran 1998 yılında çok fazla ve çok hızlı biçimde hep birlikte arttı. [4]", True, 8, 2, {"1999"})
    assert len(found) == 4
    assert "sınır 8" in found[0] and "[4]" in found[1] and "kaynak numarası yok" == found[2] and "1998" in found[3]


def test_clean_text_needs_no_model_call():
    llm = FakeLLM()
    out, fixes, flagged = repair(DEMO_CONTENT, DEMO_SOURCES, "İlkokul", llm)
    assert (fixes, flagged, llm.items) == ([], 0, None) and out == DEMO_CONTENT


def test_long_sentence_is_repaired():
    llm = FakeLLM({1: "Yer kabuğunda enerji birikir. Enerji bir anda boşalır. Böylece deprem olur. [1]"})
    out, [fix], flagged = repair(content(LONG), SRC, "İlkokul", llm)
    assert flagged == 1 and "sınır 8" in llm.items
    assert out.bolumler[0].paragraflar == [fix.after] and fix.before == LONG


@pytest.mark.parametrize("bad", [
    "Yer kabuğunda uzun süre biriken enerjinin bir anda boşalması depremi oluşturur ve ortaya çıkarır. [1]",  # hâlâ uzun
    "Deprem olur. [1]",  # bilgi atılmış
    "Enerji 1850 yılından beri birikir. Enerji bir anda boşalır. Böylece deprem olur. [1]",  # uydurma sayı
    "Yer kabuğunda **enerji birikir. Enerji bir anda boşalır. Böylece deprem olur. [1]",  # bozuk işaret
    "",
])
def test_bad_repair_is_rejected(bad):
    out, fixes, flagged = repair(content(LONG), SRC, "İlkokul", FakeLLM({1: bad}))
    assert fixes == [] and flagged == 1 and out.bolumler[0].paragraflar == [LONG]


def test_long_paragraph_is_split_without_model():
    c = split_long_paragraphs(content("Bir oldu. [1] İki oldu. Üç oldu. Dört oldu. [1]"))
    assert c.bolumler[0].paragraflar == ["Bir oldu. [1] İki oldu. Üç oldu.", "Dört oldu. [1]"]
    kept = "Bir oldu. İki oldu. **Üç oldu. Dört** oldu. [1]"  # vurgu bölünecekse dokunma
    assert split_long_paragraphs(content(kept)).bolumler[0].paragraflar == [kept]


def test_pipeline_survives_failed_repair():
    r = pipeline.run_sources(SRC, "İlkokul", "", "deprem", llm=FakeLLM(error=LLMError("429")))
    assert r.content.bolumler[0].paragraflar == [LONG] and r.fixes == [] and r.level == "İlkokul"


def test_baseline_is_measured_without_repair():
    llm = FakeLLM({1: "x"})
    r = pipeline.run_sources(SRC, "İlkokul", "", "deprem", llm=llm, baseline=True)
    assert llm.items is None and r.content.bolumler[0].paragraflar == [LONG]


def test_units_cover_every_text():
    texts = [u.text for u in units(DEMO_CONTENT)]
    assert DEMO_CONTENT.akilda_kalsin in texts and len(texts) == len(claims(DEMO_CONTENT)) + 4 + 1


# ---------- Anlam denetimi ----------
def test_evidence_must_exist_in_source():
    assert find_evidence("biriken enerjinin aniden boşalmasıyla oluşur", SRC) == 1
    assert find_evidence("yer kabuğunda biriken “enerjinin” aniden, boşalmasıyla oluşur…", SRC) == 1
    assert find_evidence("Depremler gökyüzündeki bulutların çarpışmasıyla oluşur", SRC) == 0
    assert find_evidence("deprem", SRC) == 0  # tek kelime kanıt sayılmaz


def test_judge_cannot_invent_support():
    items = ["Enerji boşalınca deprem olur. [1]", "Depremi bulutlar yapar. [1]", "Üçüncü bilgi. [1]"]
    rep = build_claim_report(items, [
        Denetim(no=1, karar="Destekli", kanit="biriken enerjinin aniden boşalmasıyla oluşur"),
        Denetim(no=2, karar="destekli", kanit="depremleri bulutlar meydana getirir demiştir"),
    ], SRC, "model-b")
    assert [c.verdict for c in rep.checks] == ["destekli", "kismen", "denetlenmedi"]
    assert rep.checks[0].claim == "Enerji boşalınca deprem olur." and rep.checks[0].source_no == 1
    assert rep.supported_pct == 33.3
