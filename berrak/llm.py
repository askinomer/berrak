"""Gemini (ücretsiz katman) ile sadeleştirme.

Çıktı serbest HTML değil, yapılandırılmış JSON'dur. HTML'i biz üretiriz (render.py).
Böylece görünüm her seferinde tutarlı olur ve kullanıcı ayarları sonradan değiştirilebilir.
"""

from __future__ import annotations

import json
import logging
import re
import time

from pydantic import BaseModel, Field, ValidationError

from . import prompts

log = logging.getLogger(__name__)

# Ücretsiz katmanda metin üreten kararlı (stable) modeller, Aralık 2026 itibarıyla.
# Biri kota/erişim hatası verirse ya da bozuk çıktı üretirse sıradakine geçilir.
# Her modelin kotası ayrıdır. gemini-2.5-flash yeni hesaplara kapalı olduğu için en sonda.
# Google bu adları değiştirirse güncel liste API'den alınır (_discover).
DEFAULT_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash",
]
REQUEST_TIMEOUT_MS = 90_000  # yanıt vermeyen model sunumu kilitlemesin

_FLASH_RE = re.compile(r"^(?:models/)?(gemini-(\d+(?:\.\d+)?)-flash(-lite)?)$")

# Geçici sunucu hatalarında aynı model bir kez daha denenir. Zaman aşımında doğrudan sıradakine geçilir.
_TRANSIENT = re.compile(r"\b(500|502|503)\b|UNAVAILABLE|INTERNAL|overloaded", re.I)


class Bolum(BaseModel):
    baslik: str
    ozet: str = Field(description="Bölümü tanıtan tek cümle")
    paragraflar: list[str] = Field(default_factory=list)
    maddeler: list[str] = Field(default_factory=list)


class Terim(BaseModel):
    terim: str
    aciklama: str


class Soru(BaseModel):
    soru: str
    dogru: str = Field(description="Doğru seçeneğin metni")
    yanlislar: list[str] = Field(description="2 yanlış seçenek")


class BerrakIcerik(BaseModel):
    baslik: str
    kisaca: list[str] = Field(description="Konunun 3 maddelik özeti")
    bolumler: list[Bolum]
    sozluk: list[Terim] = Field(default_factory=list)
    akilda_kalsin: str = ""
    sorular: list[Soru] = Field(default_factory=list, description="3 anlama sorusu")
    eksik_bilgi: str = ""

    def plain_text(self) -> str:
        """Okunabilirlik ölçümü için düz metin."""
        parts = [*self.kisaca]
        for b in self.bolumler:
            parts += [b.ozet, *b.paragraflar, *b.maddeler]
        parts.append(self.akilda_kalsin)
        text = "\n".join(p for p in parts if p)
        return re.sub(r"\*\*|\[\d+(?:,\s*\d+)*\]", "", text)


class SorguPlani(BaseModel):
    sorgular: list[str]


class Duzeltme(BaseModel):
    no: int
    metin: str


class DuzeltmeListesi(BaseModel):
    duzeltmeler: list[Duzeltme] = Field(default_factory=list)


class Denetim(BaseModel):
    no: int
    karar: str = Field(description="destekli, kismen ya da desteksiz")
    kanit: str = ""


class DenetimListesi(BaseModel):
    denetimler: list[Denetim] = Field(default_factory=list)


class LLMError(RuntimeError):
    pass


def parse_json(text: str) -> dict:
    """Model bazen JSON'u ```json bloğu içinde döndürür; onu da kabul eder."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise LLMError("Model geçerli bir JSON döndürmedi.")
    return json.loads(text[start : end + 1])


class GeminiClient:
    def __init__(self, api_key: str, models: list[str] | None = None):
        from google import genai
        from google.genai import types

        self.client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS))
        self.models = list(models or DEFAULT_MODELS)
        self.last_model: str | None = None

    def _discover(self, tried: list[str]) -> list[str]:
        """Bilinen modellerin hiçbiri çalışmazsa hesabın erişebildiği Flash modellerini API'den alır."""
        try:
            names = [m.name or "" for m in self.client.models.list()]
        except Exception as exc:
            log.warning("Model listesi alınamadı: %s", exc)
            return []
        found = [m for m in map(_FLASH_RE.match, names) if m and m.group(1) not in tried]
        # Yeni sürüm önce; aynı sürümde tam model, "lite" olandan önce
        found.sort(key=lambda m: (-float(m.group(2)), bool(m.group(3))))
        return list(dict.fromkeys(m.group(1) for m in found))[:3]

    def _generate(self, system: str, user: str, schema: type[BaseModel], temperature: float,
                  avoid: str | None = None) -> BaseModel:
        """Modelleri sırayla dener. `avoid`: mümkünse kullanılmayacak model (en sona alınır)."""
        from google.genai import types

        def config(model: str) -> types.GenerateContentConfig:
            return types.GenerateContentConfig(
                system_instruction=system,
                # Google, Gemini 3 ve sonrasında sıcaklık ayarının gönderilmemesini istiyor
                temperature=temperature if model.startswith("gemini-2") else None,
                response_mime_type="application/json",
                response_schema=schema,
            )

        errors: list[str] = []
        order = sorted(self.models, key=lambda m: m == avoid)
        for model in order:
            result = self._try_model(model, user, config(model), schema, errors)
            if result is not None:
                return result
        for model in self._discover(order):
            result = self._try_model(model, user, config(model), schema, errors)
            if result is not None:
                self.models.insert(0, model)  # sonraki çağrılar doğrudan çalışan modelle başlasın
                return result
        raise LLMError("Hiçbir model yanıt vermedi.\n" + "\n".join(errors))

    def _try_model(self, model, user, config, schema, errors) -> BaseModel | None:
        for attempt in range(2):
            try:
                resp = self.client.models.generate_content(model=model, contents=user, config=config)
                result = schema.model_validate(parse_json(resp.text or ""))
                self.last_model = model
                return result
            except (LLMError, ValidationError, ValueError) as exc:
                # Bozuk ya da eksik JSON: başka bir model daha iyi sonuç verebilir.
                log.warning("%s geçersiz çıktı verdi: %s", model, exc)
                errors.append(f"{model}: geçersiz çıktı ({str(exc)[:200]})")
                return None
            except Exception as exc:  # kota (429), model yok (404), sunucu hatası vb.
                if attempt == 0 and _TRANSIENT.search(str(exc)):
                    log.warning("%s geçici hata verdi, tekrar deneniyor: %s", model, exc)
                    time.sleep(2)
                    continue
                log.warning("%s başarısız: %s", model, exc)
                errors.append(f"{model}: {exc}")
                return None
        return None

    def plan_queries(self, topic: str, n: int = 3) -> list[str]:
        plan = self._generate(
            "Sen bir arama asistanısın. Sadece JSON döndür.",
            prompts.QUERY_PLANNER_PROMPT.format(topic=topic, n=n),
            SorguPlani,
            temperature=0.3,
        )
        queries = [q.strip() for q in plan.sorgular if q.strip()]
        return queries[:n] or [topic]

    def simplify(self, sources: list[dict], level: str, topic: str | None = None,
                 baseline: bool = False) -> BerrakIcerik:
        """baseline=True: karşılaştırma deneyi için Berrak kuralları olmadan düz istem."""
        system = prompts.BASELINE_SYSTEM_PROMPT if baseline else prompts.build_system_prompt(level)
        src = prompts.format_sources(sources)
        user = (
            prompts.USER_PROMPT_TOPIC.format(topic=topic, sources=src)
            if topic
            else prompts.USER_PROMPT_TEXT.format(sources=src)
        )
        content = self._generate(system, user, BerrakIcerik, temperature=0.4)
        if not content.bolumler or not content.kisaca:
            raise LLMError("Model boş bir sonuç döndürdü. Başka bir konu ya da seviye deneyin.")
        return content

    def repair(self, items: str, sources: list[dict], level: str) -> dict[int, str]:
        """Denetimde takılan parçaları yeniden yazdırır. Dönüş: {parça no: yeni metin}"""
        user = prompts.REPAIR_PROMPT.format(
            items=items, sources=prompts.format_sources(sources),
            max_words=prompts.LEVELS[level]["max_words"],
        )
        out = self._generate(prompts.build_system_prompt(level), user, DuzeltmeListesi, temperature=0.2)
        return {d.no: d.metin.strip() for d in out.duzeltmeler if d.metin.strip()}

    def verify(self, items: str, sources: list[dict], writer: str | None = None) -> list[Denetim]:
        """Bilgileri kaynaklarla karşılaştırır. Metni yazan model mümkünse kendi yazısını denetlemez."""
        user = prompts.VERIFY_PROMPT.format(items=items, sources=prompts.format_sources(sources))
        out = self._generate("Sen titiz bir bilgi denetçisisin. Sadece JSON döndür.", user,
                             DenetimListesi, temperature=0.0, avoid=writer)
        return out.denetimler
