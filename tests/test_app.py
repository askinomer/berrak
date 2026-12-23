import json

from streamlit.testing.v1 import AppTest

from berrak.demo import demo_result
from berrak.evaluation import ClaimCheck, ClaimReport


def _app():
    return AppTest.from_file("../app.py", default_timeout=60)


def _index(at, label):
    return next(i for i, t in enumerate(at.text_input) if t.label == label)


def _click(at, label):
    next(b for b in at.button if b.label == label).click().run()


def test_server_key_never_reaches_browser():
    at = _app()
    at.secrets["GEMINI_API_KEY"] = "AIza-gizli-sunucu-anahtari"
    at.run()
    assert not at.exception
    # Anahtar sunucuda olduğu için sorulmaz, ekrana da hiç gönderilmez
    assert not any(t.label == "Gemini API anahtarı" for t in at.text_input)
    assert "AIza-gizli-sunucu-anahtari" not in str(at._tree)


def test_missing_key_explains_what_to_do():
    at = _app()
    at.run()
    at.text_input[_index(at, "Ne öğrenmek istiyorsun?")].set_value("Deprem")
    _click(at, "Sadeleştir")
    assert any("Gemini API anahtarını gir" in w.value for w in at.warning)


def test_key_form_accepts_key_and_rejects_garbage():
    at = _app()
    at.run()
    at.text_input[_index(at, "Gemini API anahtarı")].set_value("kısa")
    _click(at, "Kaydet")
    assert any("benzemiyor" in e.value for e in at.error)
    at.text_input[_index(at, "Gemini API anahtarı")].set_value("AIza" + "x" * 35)
    _click(at, "Kaydet")
    assert not any(t.label == "Gemini API anahtarı" for t in at.text_input)


def test_search_result_and_claim_check(monkeypatch):
    """Konu → sonuç → anlam denetimi akışı; arama ve Gemini sahte."""
    from berrak import pipeline
    from berrak.demo import DEMO_CONTENT, DEMO_ORIGINAL
    from berrak.llm import Denetim
    from berrak.search import Source

    class FakeClient:
        last_model = "model-a"

        def __init__(self, *a, **k): ...

        def simplify(self, sources, level, topic=None):
            return DEMO_CONTENT.model_copy(deep=True)

        def verify(self, items, sources, writer=None):
            return [Denetim(no=1, karar="destekli", kanit="Fotosentez, klorofil pigmentine sahip olan bitkiler"),
                    Denetim(no=2, karar="destekli", kanit="Bu cümle kaynakta hiçbir biçimde yer almıyor")]

    monkeypatch.setattr(pipeline, "GeminiClient", FakeClient)
    monkeypatch.setattr(pipeline, "search",
                        lambda q, key, max_results, on_step: ([Source("K", "https://a.org", DEMO_ORIGINAL)], "Sahte"))
    at = _app()
    at.secrets["GEMINI_API_KEY"] = "AIza-gizli-sunucu-anahtari"
    at.run()
    at.text_input[_index(at, "Ne öğrenmek istiyorsun?")].set_value("Fotosentez nedir?")
    at.segmented_control[1].set_value("İlkokul")
    _click(at, "Sadeleştir")
    assert not at.exception and len(at.metric) == 4
    _click(at, "Anlamı denetle")
    shown = " ".join(m.value for m in at.markdown)
    assert not at.exception
    assert "Kaynakta var" in shown and "bulunamadı" in shown


def test_demo_flow_without_keys():
    at = _app()
    at.run()
    assert any(t.label == "Gemini API anahtarı" for t in at.text_input)
    next(b for b in at.button if b.label == "Hazır örneği aç").click().run()
    assert not at.exception
    assert [m.label for m in at.metric] == ["Ortalama cümle", "Uzun kelime oranı", "Okuma süresi", "Kaynak"]
    assert any("brk-meter" in m.value for m in at.markdown)
    assert len(at.tabs) == 4


def test_canli_test_script(monkeypatch, tmp_path):
    import canli_test

    monkeypatch.setattr(canli_test, "OUT", tmp_path)
    monkeypatch.setattr(canli_test, "BEKLEME_SN", 0)
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-gizli")
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)

    def fake_topic(topic, level, key, tavily_key, deep=False):
        if topic == "Kurtuluş Savaşı":
            raise RuntimeError("429 RESOURCE_EXHAUSTED key=AIza-gizli")
        return demo_result()

    level_calls, baseline_calls = [], []

    def fake_sources(sources, level, key, topic, baseline=False, **kw):
        (baseline_calls if baseline else level_calls).append((level, len(sources)))
        return demo_result()

    def fake_verify(result, key):
        return ClaimReport([ClaimCheck("a", "destekli"), ClaimCheck("b", "kismen")], "model-b")

    monkeypatch.setattr(canli_test, "run_topic", fake_topic)
    monkeypatch.setattr(canli_test, "run_text", lambda text, level, key, title="": demo_result())
    monkeypatch.setattr(canli_test, "run_sources", fake_sources)
    monkeypatch.setattr(canli_test, "verify_result", fake_verify)
    canli_test.main()

    out = next(tmp_path.glob("*-sonuclar.json"))
    raw = out.read_text(encoding="utf-8")
    data = json.loads(raw)
    # 5 konu + 1 metin + seviye deneyi (2) + düz istem deneyi (2)
    assert data["toplam"] == 10 and data["basarili"] == 9
    assert [x["konu"] for x in data["duz_istem_deneyi"]] == ["Fotosentez nedir?", "İklim değişikliği nedir?"]
    assert len(baseline_calls) == 2
    assert data["toplamlar"]["denetlenen_bilgi"] == 8 and data["toplamlar"]["destekli_bilgi"] == 4
    assert sorted(lv for lv, _ in level_calls) == ["Lise / Yetişkin", "Ortaokul"]
    assert "AIza-gizli" not in raw
    assert len(list(tmp_path.glob("*.html"))) == 9
    assert data["ortalama"]["atesman_sonra"] > data["ortalama"]["atesman_once"]
    assert data["toplamlar"]["gecersiz_kaynak_no"] == 0
    assert "kurallar" in data["calismalar"][0] and "sayilar" in data["calismalar"][0]
    assert next(tmp_path.glob("*-sonuclar.zip")).stat().st_size > 0
