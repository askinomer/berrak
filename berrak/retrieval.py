"""Kaynak metninden konuya en uygun parçaları seçer (bilgi getirme).

Bir web sayfasının ilk 4.000 karakteri çoğu zaman menü, çerez uyarısı ve giriş
yazısıdır. Bu modül sayfayı paragraflara böler, her paragrafı BM25 ile konuya göre
puanlar ve modele yalnızca en ilgili olanları gönderir.

BM25: Robertson ve Zaragoza (2009). Türkçede ekler yüzünden "deprem", "depremin" ve
"depremler" farklı kelime gibi görünür. Bu yüzden kelimelerin ilk 5 harfi kök yerine
kullanılır; Can ve ark. (2006, 2008) bu basit yöntemin Türkçe aramada etkili olduğunu gösterdi.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from .readability import sentence_pieces, turkish_lower, words

STEM_LEN = 5
K1, B = 1.5, 0.75
MAX_PASSAGE_CHARS = 700
MIN_WORDS = 8

STOPWORDS = {
    "ve", "ile", "veya", "ya", "da", "de", "ki", "mi", "mı", "mu", "mü", "bir", "bu", "şu", "o",
    "ne", "nedir", "neden", "niçin", "niye", "nasıl", "kim", "kimdir", "hangi", "kaç", "için",
    "gibi", "olan", "olur", "oluşur", "olarak", "çok", "daha", "en", "her", "hakkında", "nelerdir",
    "demek", "anlamı", "ama", "fakat", "ise", "göre", "kadar", "sonra", "önce",
}
_BOILERPLATE = re.compile(r"çerez|kvkk|gizlilik politika|tüm hakları|abone ol|üye ol|giriş yap|"
                          r"javascript|reklam engel|yorum yap|paylaş:", re.I)


def stem(word: str) -> str:
    """Türkçe için sabit uzunluklu kök: küçük harf, kesme işaretinden öncesi, ilk 5 harf."""
    return re.split(r"['’]", turkish_lower(word))[0][:STEM_LEN]


def terms(text: str) -> list[str]:
    return [stem(w) for w in words(text) if turkish_lower(w) not in STOPWORDS]


def passages(text: str) -> list[str]:
    """Metni düzyazı parçalara böler; menü, başlık ve çerez satırlarını atar."""
    out = []
    for line in text.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if len(words(line)) < MIN_WORDS or not re.search(r"[.!?…:]", line) or _BOILERPLATE.search(line):
            continue
        if len(line) <= MAX_PASSAGE_CHARS:
            out.append(line)
            continue
        buf = ""
        for piece in sentence_pieces(line):
            if buf and len(buf) + len(piece) > MAX_PASSAGE_CHARS:
                out.append(buf)
                buf = ""
            buf = f"{buf} {piece}".strip()
        if buf:
            out.append(buf)
    return out


def bm25(query_terms: list[str], docs: list[list[str]]) -> list[float]:
    """Her belge (burada: paragraf) için BM25 puanı."""
    if not docs:
        return []
    n, avg_len = len(docs), sum(map(len, docs)) / len(docs) or 1
    df = Counter(t for d in docs for t in set(d))
    scores = []
    for d in docs:
        tf, score = Counter(d), 0.0
        for t in set(query_terms):
            if tf[t]:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                score += idf * tf[t] * (K1 + 1) / (tf[t] + K1 * (1 - B + B * len(d) / avg_len))
        scores.append(score)
    return scores


def _cut(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " …"


def select(query: str, sources: list[dict], per_source: int = 4000) -> tuple[list[dict], dict]:
    """Her kaynağın metnini konuya en uygun parçalara indirger.

    Dönüş: (kaynaklar, istatistik). Parçalar sayfadaki sırasını korur. Konuyla hiç
    ilgisi olmayan kaynaklar, geriye en az 2 kaynak kalıyorsa atılır.
    """
    q = list(dict.fromkeys(terms(query)))
    seen: set[str] = set()
    items = []  # (kaynak no, sıra, metin)
    for i, s in enumerate(sources):
        for j, p in enumerate(passages(s.get("content", ""))):
            key = turkish_lower(p)[:90]
            if key not in seen:  # aynı paragrafı kopyalayan siteler bir kez sayılır
                seen.add(key)
                items.append((i, j, p))
    scores = bm25(q, [terms(p) for _, _, p in items])

    chosen, picked_total = [], 0
    for i, s in enumerate(sources):
        mine = [(sc, j, p) for (k, j, p), sc in zip(items, scores) if k == i]
        best = max((sc for sc, _, _ in mine), default=0.0)
        if best > 0:
            used, keep = 0, []
            for sc, j, p in sorted(mine, key=lambda x: (-x[0], x[1])):
                if sc <= 0:
                    break
                if keep and used + len(p) > per_source:
                    continue
                keep.append((j, p))
                used += len(p)
            body = "\n".join(p for _, p in sorted(keep))
            picked_total += len(keep)
        else:  # kısa özet ya da eşleşme yok: metnin başını kullan
            body = "\n".join(p for _, _, p in mine) or s.get("content", "")
        chosen.append((best, {**s, "content": _cut(body, per_source)}))

    relevant = [s for best, s in chosen if best > 0]
    result = relevant if len(relevant) >= 2 else [s for _, s in chosen if s["content"]]
    return result, {
        "parca": len(items),
        "secilen": picked_total,
        "okunan_karakter": sum(len(s.get("content", "")) for s in sources),
        "secilen_karakter": sum(len(s["content"]) for s in result),
    }
