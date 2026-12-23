"""Yüklenen PDF ve metin dosyalarından düzyazı çıkarır."""

from __future__ import annotations

import io
import re

MAX_PDF_PAGES = 40


class FileError(ValueError):
    pass


def unwrap(text: str) -> str:
    """Satır ortasından kırılmış metni (PDF, e-posta) paragraflara geri toplar.

    Satır cümle sonu noktalamasıyla bitmiyorsa ve sonraki satır küçük harfle ya da
    aynı cümlenin devamı gibi başlıyorsa iki satır birleştirilir. Satır sonundaki tire kaldırılır.
    """
    out: list[str] = []
    for raw in text.replace("\r", "\n").split("\n"):
        line = re.sub(r"[ \t]+", " ", raw).strip()
        if not line:
            out.append("")
            continue
        prev = out[-1] if out else ""
        if prev and not re.match(r"[•\-–*]\s|\d{1,2}[.)]\s", line):
            if re.search(r"[a-zçğıöşü]-$", prev) and line[:1].islower():
                out[-1] = prev[:-1] + line
                continue
            if line[:1].islower() or (len(prev) > 60 and not re.search(r"[.!?…:][\"'”’)]*$", prev)):
                out[-1] = f"{prev} {line}"
                continue
        out.append(line)
    return re.sub(r"\n{2,}", "\n", "\n".join(out)).strip()


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise FileError("PDF parola korumalı. Parolasını kaldırıp tekrar yükle.")
        return "\n".join(page.extract_text() or "" for page in reader.pages[:MAX_PDF_PAGES])
    except FileError:
        raise
    except (PyPdfError, ValueError, KeyError, OSError) as exc:
        raise FileError("PDF okunamadı. Dosya bozuk olabilir.") from exc


def read_upload(name: str, data: bytes) -> str:
    """Dosyanın metnini döndürür; okunamazsa kullanıcıya gösterilecek bir FileError verir."""
    if name.lower().endswith(".pdf"):
        text = _pdf_text(data)
        if len(re.sub(r"\s", "", text)) < 40:
            raise FileError("PDF'te seçilebilir metin yok. Taranmış bir sayfa olabilir.")
    else:
        for encoding in ("utf-8-sig", "cp1254"):  # cp1254: eski Türkçe Windows dosyaları
            try:
                text = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise FileError("Metin dosyası okunamadı.")
    return unwrap(text)
