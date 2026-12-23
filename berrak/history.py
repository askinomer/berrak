"""Üretilen sayfaları kullanıcının kendi bilgisayarında saklar.

Kaydedilen sayfa internet ve API anahtarı olmadan yeniden açılabilir. Yalnızca uygulama
kullanıcının kendi bilgisayarında (localhost) çalışırken kullanılır; internette yayımlanan
sürümde kapalıdır, yoksa ziyaretçiler birbirinin sayfalarını görürdü.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from .evaluation import ClaimCheck, ClaimReport
from .llm import BerrakIcerik
from .pipeline import Result, _finish
from .readability import turkish_lower
from .repair import Fix

log = logging.getLogger(__name__)

DIR = Path(__file__).resolve().parent.parent / "gecmis"
KEEP = 30


@dataclass
class Entry:
    path: Path
    title: str
    level: str
    date: datetime

    @property
    def label(self) -> str:
        return f"{self.title} ({self.level}, {self.date:%d.%m %H:%M})"


def slugify(text: str) -> str:
    text = turkish_lower(text).translate(str.maketrans("çğıöşüâîû", "cgiosuaiu"))
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:40] or "sayfa"


def save(r: Result, directory: Path | None = None) -> Path:
    directory = directory or DIR
    directory.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    r.saved_as = r.saved_as or f"{now:%Y%m%d-%H%M%S}-{slugify(r.content.baslik)}.json"
    path = directory / r.saved_as
    data = {
        "surum": 1, "tarih": now.isoformat(timespec="seconds"), "seviye": r.level, "motor": r.engine,
        "model": r.model, "sorgular": r.queries, "secim": r.selection, "ilk_sorun": r.flagged,
        "duzeltmeler": [asdict(f) for f in r.fixes], "kaynaklar": r.sources, "icerik": r.content.model_dump(),
        "denetim": asdict(r.claims) if r.claims else None,
    }
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    for old in sorted(directory.glob("*.json"), reverse=True)[KEEP:]:
        old.unlink(missing_ok=True)
    return path


def load(path: Path) -> Result:
    d = json.loads(path.read_text(encoding="utf-8"))
    original = "\n".join(s.get("content", "") for s in d["kaynaklar"])
    claims = d.get("denetim")
    if claims:
        claims = ClaimReport([ClaimCheck(**c) for c in claims["checks"]], claims["model"])
    return _finish(BerrakIcerik.model_validate(d["icerik"]), d["kaynaklar"], original,
                   engine=d.get("motor", ""), model=d.get("model", ""), queries=d.get("sorgular", []),
                   level=d.get("seviye", "Ortaokul"), selection=d.get("secim", {}),
                   fixes=[Fix(**f) for f in d.get("duzeltmeler", [])], flagged=d.get("ilk_sorun", 0),
                   claims=claims or None, saved_as=path.name)


def entries(directory: Path | None = None) -> list[Entry]:
    out = []
    for p in sorted((directory or DIR).glob("*.json"), reverse=True):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            out.append(Entry(p, d["icerik"]["baslik"], d["seviye"], datetime.fromisoformat(d["tarih"])))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.warning("Kayıt okunamadı: %s (%s)", p.name, exc)
    return out


def clear(directory: Path | None = None) -> None:
    for p in (directory or DIR).glob("*.json"):
        p.unlink(missing_ok=True)
