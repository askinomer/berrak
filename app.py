"""Berrak — Streamlit arayüzü.

Çalıştırmak için:  streamlit run app.py
"""

from __future__ import annotations

import html
import logging
import os
import re
from pathlib import Path
from urllib.parse import urlparse

import streamlit as st

from berrak import history
from berrak.demo import demo_result
from berrak.evaluation import ClaimCheck, number_grounding, rule_compliance
from berrak.files import FileError, read_upload, unwrap
from berrak.llm import DEFAULT_MODELS, LLMError
from berrak.pipeline import MAX_PASTED_CHARS, Result, run_text, run_topic, verify_result
from berrak.prompts import LEVELS
from berrak.readability import analyze, prose_only
from berrak.render import FONTS, SYLLABLE_STYLES, THEMES, DisplaySettings, render_html
from berrak.search import SearchError

log = logging.getLogger("berrak")

st.set_page_config(page_title="Berrak", page_icon=":material/water_drop:", layout="wide",
                   initial_sidebar_state="auto")

EXAMPLES = ["Fotosentez nedir?", "Deprem neden olur?", "İklim değişikliği nedir?", "Kurtuluş Savaşı"]
TEAM = "Ömer Faruk Aşkın, Ali Akpınar, Ali Fuat Akbaş, Emir Muhammet Aran, Atacan Pınar"

# Ateşman bantları: (alt, üst, ad, renk). Zordan kolaya bulanık sudan berrak suya.
BANDS = [
    (0, 30, "Çok zor", "#E6DFD1"),
    (30, 50, "Zor", "#E3E4DA"),
    (50, 70, "Orta", "#DAE9EC"),
    (70, 90, "Kolay", "#C6E3F3"),
    (90, 100, "Çok kolay", "#ACD7F0"),
]

CSS = """
<style>
.block-container { max-width: 1160px; padding-top: 2.4rem; padding-bottom: 3rem; }
[data-testid="stDecoration"] { display: none; }
header[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { border-right: 1px solid #D6E6F0; }
[data-testid="stSidebar"] h3 { font-size: 1.05rem; margin-top: .4rem; }

.brk-head { display: flex; justify-content: space-between; align-items: center; gap: 2rem;
  background: #E4F1FA; border: 1px solid #D2E6F3; border-radius: 14px; padding: 1.5rem 1.8rem;
  margin-bottom: 1.8rem; }
.brk-brand { display: flex; align-items: center; gap: 1.1rem; }
.brk-brand svg { flex: none; }
.brk-word { font-family: Lexend, sans-serif; font-weight: 600; font-size: 2.4rem; line-height: 1;
  color: #16324A; letter-spacing: -.01em; }
.brk-tag { margin: .45rem 0 0; color: #3F5B73; font-size: 1.04rem; max-width: 40rem; line-height: 1.45; }
.brk-course { margin: 0; text-align: right; white-space: nowrap; color: #3F5B73; font-size: .92rem; line-height: 1.5; }
.brk-course b { color: #16324A; font-weight: 700; }

.brk-steps { display: grid; grid-template-columns: repeat(4, 1fr); gap: 1.8rem; margin: 2.2rem 0 1.4rem;
  border-top: 1px solid #D6E6F0; padding-top: 1.4rem; }
.brk-steps .n { font-family: Lexend, sans-serif; font-weight: 600; color: #1A6FA3; font-size: 1.05rem; }
.brk-steps h4 { font-family: Lexend, sans-serif; font-size: 1.05rem; font-weight: 600; margin: .35rem 0 .3rem;
  color: #16324A; padding: 0; }
.brk-steps p { margin: 0; color: #4E687E; font-size: .95rem; line-height: 1.5; }

.brk-title { font-family: Lexend, sans-serif; font-weight: 600; font-size: 1.9rem; color: #16324A;
  margin: .4rem 0 .2rem; line-height: 1.2; }
.brk-meta { color: #4E687E; margin: 0 0 1.4rem; font-size: .95rem; }

.brk-meter { margin: .2rem 0 1.6rem; }
.brk-meter .top { display: flex; align-items: baseline; gap: 1.2rem; flex-wrap: wrap; margin-bottom: .9rem; }
.brk-meter .nums { font-family: Lexend, sans-serif; font-weight: 600; font-size: 2.3rem; line-height: 1;
  color: #16324A; white-space: nowrap; }
.brk-meter .nums .was { color: #8FA5B7; font-weight: 500; }
.brk-meter .nums .arrow { color: #8FA5B7; font-weight: 400; padding: 0 .35rem; }
.brk-meter .say { color: #34506A; font-size: 1rem; }
.brk-meter .say b { color: #16324A; }
.brk-scale { position: relative; height: 100px; }
.brk-scale:not(:has(.lbl.low)) { height: 78px; }
.brk-scale .bar { position: absolute; left: 0; right: 0; top: 26px; height: 22px; border-radius: 6px;
  overflow: hidden; }
.brk-scale .band { position: absolute; top: 0; bottom: 0; border-right: 2px solid #FFFFFF; }
.brk-scale .bname { position: absolute; top: 54px; transform: translateX(-50%); font-size: .8rem;
  color: #647D92; white-space: nowrap; }
.brk-scale .gain { position: absolute; top: 35px; height: 4px; background: #1A6FA3; border-radius: 2px; }
.brk-scale .mk { position: absolute; top: 28px; width: 18px; height: 18px; margin-left: -9px;
  border-radius: 50%; box-sizing: border-box; }
.brk-scale .mk.was { background: #FFFFFF; border: 3px solid #8FA5B7; }
.brk-scale .mk.now { background: #1A6FA3; border: 3px solid #FFFFFF; box-shadow: 0 0 0 2px #1A6FA3; }
.brk-scale .lbl { position: absolute; font-size: .84rem; white-space: nowrap; top: 2px; }
.brk-scale .lbl.low { top: 78px; }
.brk-scale .lbl.was { color: #4E687E; }
.brk-scale .lbl.now { color: #1A6FA3; font-weight: 700; }

[data-testid="stMetricValue"] { font-family: Lexend, sans-serif; font-size: 1.55rem; }
[data-testid="stMetricValue"] > div { white-space: normal; overflow: visible; line-height: 1.25; }
[data-testid="stMetricLabel"] p { color: #4E687E; white-space: normal; overflow: visible; }

.brk-box { border: 1px solid #D6E6F0; border-radius: 10px; padding: 1.1rem 1.3rem; background: #FFFFFF;
  line-height: 1.7; color: #16324A; }
.brk-box.src { background: #F3F5F4; color: #34506A; font-size: .95rem; line-height: 1.6; }
.brk-box .h { font-family: Lexend, sans-serif; font-size: 1.02rem; font-weight: 600; margin: .9rem 0 .3rem; }
.brk-box .h:first-child { margin-top: 0; }
.brk-box ul { margin: .2rem 0 .4rem 1.1rem; padding: 0; }
.brk-box strong { background: linear-gradient(transparent 62%, #FFEFAD 62%); }
.brk-colhead { font-family: Lexend, sans-serif; font-weight: 600; font-size: 1.05rem; margin: 0; }
.brk-colsub { color: #4E687E; font-size: .9rem; margin: .1rem 0 .7rem; }

.brk-checks { width: 100%; border-collapse: collapse; font-size: .97rem; }
.brk-checks td { padding: .6rem .5rem; border-bottom: 1px solid #E1EDF4; vertical-align: top; }
.brk-checks td:nth-child(2) { white-space: nowrap; font-family: Lexend, sans-serif; font-weight: 500;
  color: #16324A; }
.brk-checks td:nth-child(3) { white-space: nowrap; text-align: right; }
.brk-ok { color: #1A6FA3; }
.brk-warn { color: #B0502A; }

.brk-sub { font-family: Lexend, sans-serif; font-weight: 600; font-size: 1.2rem; color: #16324A; margin: 1.4rem 0 0; }
.brk-fix { border-left: 3px solid #7DBBE0; padding: .1rem 0 .1rem .9rem; margin: 0 0 1rem; line-height: 1.6; }
.brk-fix .old { color: #647D92; text-decoration: line-through; text-decoration-color: #B9CBD8; }
.brk-fix .why { color: #647D92; font-size: .86rem; }
.brk-claim { padding: .65rem 0; border-bottom: 1px solid #E1EDF4; line-height: 1.55; display: grid;
  grid-template-columns: 9.5rem 1fr; gap: 1rem; }
.brk-claim .ev { color: #647D92; font-size: .88rem; }
.brk-claim .v { font-weight: 700; }

.brk-sources { margin: 0; padding-left: 1.4rem; }
.brk-sources li { margin: 0 0 .8rem; }
.brk-sources .dom { color: #647D92; font-size: .88rem; }

/* Streamlit'in İngilizce dosya seçme yazıları */
[data-testid="stFileUploaderDropzone"] button p { font-size: 0; }
[data-testid="stFileUploaderDropzone"] button p::after { content: "Dosya seç"; font-size: .95rem; }
[data-testid="stFileUploaderDropzoneInstructions"] { font-size: 0; }
[data-testid="stFileUploaderDropzoneInstructions"] * { font-size: 0 !important; }
[data-testid="stFileUploaderDropzoneInstructions"]::after { content: "PDF ya da metin dosyası, en fazla 20 MB";
  font-size: .9rem; color: #4E687E; }

.brk-foot { margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #D6E6F0; color: #647D92;
  font-size: .88rem; line-height: 1.6; }

@media (max-width: 760px) {
  .brk-head { flex-direction: column; align-items: flex-start; }
  .brk-course { text-align: left; }
  .brk-steps { grid-template-columns: 1fr; gap: 1rem; }
  .brk-claim { grid-template-columns: 1fr; gap: .2rem; }
}
</style>
"""


# ---------- Yardımcılar ----------
def secret(name: str) -> str:
    try:
        value = st.secrets.get(name, "")
    except Exception:  # secrets.toml yoksa
        value = ""
    return value or os.environ.get(name, "")


def is_local() -> bool:
    """Uygulama kullanıcının kendi bilgisayarında mı açık?

    Anahtarı diske yazmak ve geçmişi göstermek yalnızca bu durumda güvenlidir. Adres başlığı tek başına
    taklit edilebileceği için istemcinin IP adresine de bakılır (Streamlit yerel erişimde None döndürür).
    """
    try:
        host = urlparse(st.context.url or "").hostname
        return host in ("localhost", "127.0.0.1", "::1") and st.context.ip_address is None
    except Exception:
        return False


def remember_key(name: str, value: str) -> None:
    """Anahtarı .streamlit/secrets.toml dosyasına yazar (.gitignore içinde, GitHub'a gitmez)."""
    path = Path(__file__).parent / ".streamlit" / "secrets.toml"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [ln for ln in lines if not re.match(rf"\s*{name}\s*=", ln)]
    lines.append(f'{name} = "{value}"')
    path.touch(mode=0o600, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def error_text(exc: Exception) -> str:
    """Hata ayrıntısı; içinde anahtar varsa gizlenir."""
    return re.sub(r"(AIza|tvly-)[\w-]+", r"\1***", str(exc))[:600]


def num(x: float, digits: int = 1) -> str:
    """Türkçe ondalık: 6.5 → 6,5"""
    return f"{x:.{digits}f}".replace(".", ",")


def rich(text: str) -> str:
    """Model metnini güvenli HTML'e çevirir: **kalın** korunur, [1] kaynak numaraları atılır."""
    text = re.sub(r"\s?\[\d+(?:\s*,\s*\d+)*\]", "", text or "")
    text = html.escape(text)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)


def band_name(score: float) -> str:
    for lo, hi, name, _ in BANDS:
        if score < hi:
            return name
    return BANDS[-1][2]


def _anchor(x: float) -> str:
    """Etiketi ölçeğin kenarlarında taşmayacak şekilde hizalar."""
    if x < 8:
        return f"left:calc({x}% - 9px)"
    if x > 92:
        return f"right:calc({100 - x}% - 9px)"
    return f"left:{x}%;transform:translateX(-50%)"


def meter_html(before: float, after: float) -> str:
    b, a = (round(max(0.0, min(100.0, v))) for v in (before, after))
    bands = "".join(
        f'<div class="band" style="left:{lo}%;width:{hi - lo}%;background:{color}"></div>'
        for lo, hi, _, color in BANDS
    )
    names = "".join(f'<div class="bname" style="left:{(lo + hi) / 2}%">{name}</div>' for lo, hi, name, _ in BANDS)
    lo, hi = sorted((b, a))
    if a - b >= 1:
        say = (f"Kaynak metin <b>{band_name(b).lower()}</b> düzeydeydi, "
               f"sadeleştirilmiş sayfa <b>{band_name(a).lower()}</b> düzeyde: {a - b} puan daha kolay.")
    else:
        say = f"Okunabilirlik <b>{band_name(a).lower()}</b> düzeyde."
    was_row = " low" if abs(a - b) < 22 else ""
    return f"""
<div class="brk-meter" role="img" aria-label="Okunabilirlik {b} puandan {a} puana">
  <div class="top">
    <div class="nums"><span class="was">{b}</span><span class="arrow">→</span>{a}</div>
    <div class="say">{say}<br>Ateşman okunabilirlik puanı: 0 en zor, 100 en kolay.</div>
  </div>
  <div class="brk-scale">
    <div class="bar">{bands}</div>
    {names}
    <div class="gain" style="left:{lo}%;width:{hi - lo}%"></div>
    <div class="mk was" style="left:{b}%"></div>
    <div class="mk now" style="left:{a}%"></div>
    <div class="lbl was{was_row}" style="{_anchor(b)}">Kaynak metin {b}</div>
    <div class="lbl now" style="{_anchor(a)}">Sadeleştirilmiş {a}</div>
  </div>
</div>"""


def compare_texts(result: Result) -> tuple[str, str]:
    """Önce/sonra görünümü için kaynak metinden bir parça ve sadeleştirilmiş metnin başı."""
    original = prose_only("\n".join(s.get("content", "") for s in result.sources))
    paras = [p.strip() for p in original.splitlines() if p.strip()]
    left, size = [], 0
    for p in paras:
        left.append(p)
        size += len(p)
        if size > 900:
            break
    left_html = "".join(f"<p>{html.escape(p)}</p>" for p in left) or "<p>Kaynak metin yok.</p>"

    c = result.content
    right = ["<div class=\"h\">Kısaca</div><ul>" + "".join(f"<li>{rich(k)}</li>" for k in c.kisaca) + "</ul>"]
    for b in c.bolumler[:2]:
        right.append(f'<div class="h">{rich(b.baslik)}</div><p><b>{rich(b.ozet)}</b></p>')
        right += [f"<p>{rich(p)}</p>" for p in b.paragraflar]
        if b.maddeler:
            right.append("<ul>" + "".join(f"<li>{rich(m)}</li>" for m in b.maddeler) + "</ul>")
    return left_html, "".join(right)


def checks_html(result: Result, level: str) -> str:
    k = rule_compliance(result.content, level, len(result.sources))
    n = number_grounding(result.content, result.sources)

    def row(name, value, ok, note=""):
        state = '<span class="brk-ok">Uygun</span>' if ok else '<span class="brk-warn">Kontrol et</span>'
        note = f'<br><span style="color:#647D92;font-size:.88rem">{note}</span>' if note else ""
        return f"<tr><td>{name}{note}</td><td>{value}</td><td>{state}</td></tr>"

    rows = [
        row(f"{k['cumle_siniri']} kelimeyi aşan cümle", f"{k['siniri_asan_cumle']} / {k['cumle_sayisi']}",
            k["siniri_asan_cumle"] == 0, f"{level} seviyesinin cümle sınırı"),
        row("Kaynak numarası taşıyan bilgi", f"%{num(k['kaynakli_birim_yuzde'] or 0, 0)}",
            (k["kaynakli_birim_yuzde"] or 0) >= 90, "Kısaca maddeleri, paragraflar ve maddeler"),
        row("Var olmayan kaynağa verilen numara", str(k["gecersiz_kaynak_no"]), k["gecersiz_kaynak_no"] == 0),
        row("Kaynakta geçen sayılar", f"{n['kaynakta_gecen']} / {n['sayi']}" if n["sayi"] else "Metinde sayı yok", n["kaynakta_gecen"] == n["sayi"],
            "2 ve daha fazla basamaklı sayılar"
            + (f"; eşleşmeyen: {', '.join(n['kaynakta_gecmeyen'])}" if n["kaynakta_gecmeyen"] else "")),
        row("3 cümleden uzun paragraf", str(k["uc_cumleyi_asan_paragraf"]), k["uc_cumleyi_asan_paragraf"] == 0),
        row("Bölüm sayısı", f"{k['bolum_sayisi']} (en fazla {k['bolum_siniri']})", k["bolum_siniri_uygun"]),
    ]
    return '<table class="brk-checks">' + "".join(rows) + "</table>"


def fixes_html(result: Result) -> str:
    out = []
    for f in result.fixes:
        out.append(f'<div class="brk-fix"><span class="old">{rich(f.before)}</span><br>{rich(f.after)}'
                   f'<br><span class="why">Sorun: {html.escape("; ".join(f.reasons))}</span></div>')
    return "".join(out)


def claims_html(checks: list[ClaimCheck]) -> str:
    names = {"destekli": ("Kaynakta var", "brk-ok"), "kismen": ("Kontrol et", "brk-warn"),
             "desteksiz": ("Kaynakta yok", "brk-warn"), "denetlenmedi": ("Denetlenmedi", "brk-warn")}
    rows = []
    for c in checks:
        label, cls = names[c.verdict]
        if c.evidence_found:
            ev = f"[{c.source_no}] numaralı kaynak: “{html.escape(c.evidence)}”"
        elif c.evidence:
            ev = "Modelin gösterdiği kanıt kaynak metinde bulunamadı."
        else:
            ev = "Kaynakta karşılığı gösterilemedi."
        rows.append(f'<div class="brk-claim"><span class="v {cls}">{label}</span>'
                    f'<span>{html.escape(c.claim)}<br><span class="ev">{ev}</span></span></div>')
    return "".join(rows)


# ---------- Kenar çubuğu ----------
with st.sidebar:
    st.subheader("Sayfa görünümü")
    st.caption("Bu ayarlar sadeleştirilmiş sayfayı anında değiştirir; yeniden arama yapılmaz.")
    font = st.selectbox("Yazı tipi", list(FONTS), index=0)
    theme = st.selectbox("Renk teması", list(THEMES), index=0)
    font_size = st.slider("Yazı boyutu", 15, 28, 19)
    line_height = st.slider("Satır aralığı", 1.4, 2.4, 1.8, 0.1)
    letter_spacing = st.slider("Harf aralığı", 0.0, 0.20, 0.03, 0.01,
                               help="Araştırmada denenen geniş aralık 0,18 düzeyindedir (Zorzi ve ark., 2012).")
    syllables = st.toggle("Hecelere ayır", help="Uzun kelimeleri hecelerine ayırarak gösterir.")
    syllable_style = st.selectbox("Hece gösterimi", SYLLABLE_STYLES, disabled=not syllables,
                                  help="Renkleri ayırt etmekte zorlanan okurlar için: Nokta")
    syllable_min = st.slider("En az kaç heceli kelimeler", 2, 5, 3, disabled=not syllables)
    focus_mode = st.toggle("Odak modu", help="Bölümleri tek tek gösterir.")
    reading_ruler = st.toggle("Okuma cetveli", help="Fareyi izleyen bir şerit, okunan satırı belirginleştirir.")

    st.divider()
    local = is_local()
    if local and (saved := history.entries()):
        with st.expander("Son sayfalar", expanded=False):
            st.caption("Bu bilgisayarda kayıtlı. İnternetsiz de açılır.")
            for e in saved[:10]:
                if st.button(e.label, key=f"h-{e.path.name}", type="tertiary"):
                    st.session_state.result = history.load(e.path)
                    st.rerun()
            if st.button("Kayıtları sil"):
                history.clear()
                st.rerun()

    # Kayıtlı anahtarlar (secrets.toml / ortam değişkeni) sunucuda kalır, tarayıcıya hiç gönderilmez.
    gemini_key = st.session_state.get("gemini_key") or secret("GEMINI_API_KEY")
    with st.expander("Bağlantı ayarları"):
        if gemini_key:
            st.caption("Gemini anahtarı hazır.")
            if st.button("Başka anahtar kullan"):
                st.session_state.change_key = True
        else:
            st.caption("Gemini anahtarı henüz girilmedi.")
        server_tavily = secret("TAVILY_API_KEY")
        tavily_input = st.text_input("Tavily API anahtarı (isteğe bağlı)", type="password",
                                     placeholder="Kayıtlı anahtar kullanılıyor" if server_tavily else "tvly-…",
                                     help="Boş bırakılırsa arama DuckDuckGo ile yapılır.")
        model_text = st.text_input("Model sırası", value=", ".join(DEFAULT_MODELS),
                                   help="Bir model kota hatası verirse sıradakine geçilir.")
    tavily_key = tavily_input.strip() or server_tavily
    models = tuple(m.strip() for m in model_text.split(",") if m.strip()) or tuple(DEFAULT_MODELS)

settings = DisplaySettings(
    font=font, font_size=font_size, line_height=line_height, letter_spacing=letter_spacing,
    theme=theme, syllables=syllables, syllable_min=syllable_min, syllable_style=syllable_style,
    focus_mode=focus_mode, reading_ruler=reading_ruler,
)

# ---------- Başlık ----------
st.markdown(CSS, unsafe_allow_html=True)
st.markdown(
    """
<div class="brk-head">
  <div class="brk-brand">
    <svg width="44" height="54" viewBox="0 0 44 54" aria-hidden="true">
      <path d="M22 2 C22 2 4 23 4 35 a18 18 0 0 0 36 0 C40 23 22 2 22 2Z" fill="#FFFFFF" stroke="#1A6FA3" stroke-width="3"/>
      <path d="M12 37 q5 -4 10 0 t10 0" fill="none" stroke="#1A6FA3" stroke-width="2.6" stroke-linecap="round"/>
      <path d="M14 44 q4 -3 8 0 t8 0" fill="none" stroke="#7DBBE0" stroke-width="2.4" stroke-linecap="round"/>
    </svg>
    <div>
      <div class="brk-word">Berrak</div>
      <div class="brk-tag">Bir konuyu araştırır, disleksi ya da DEHB olan okurların rahat okuyacağı
      sade Türkçeyle yeniden yazar.</div>
    </div>
  </div>
  <div class="brk-course"><b>BMT 436 Yapay Zekâya Giriş</b><br>Dönem projesi, 2026</div>
</div>
""",
    unsafe_allow_html=True,
)


# ---------- Giriş ----------
def run(kind: str, payload: str, level: str, deep: bool = False) -> None:
    key = (kind, payload, level, deep, models, bool(tavily_key))
    cache = st.session_state.setdefault("cache", {})
    if key not in cache:
        with st.status("Sadeleştiriliyor…", expanded=True) as status:
            try:
                if kind == "konu":
                    r = run_topic(payload, level, gemini_key, tavily_key or None, deep, list(models),
                                  on_step=status.write)
                else:
                    r = run_text(payload, level, gemini_key, models=list(models), on_step=status.write)
            except SearchError as exc:
                status.update(label="Arama yapılamadı", state="error")
                st.error(f"Arama yapılamadı. İnternet bağlantını kontrol edip tekrar dene.\n\n{error_text(exc)}")
                return
            except LLMError as exc:
                status.update(label="Metin sadeleştirilemedi", state="error")
                show_llm_error(exc)
                return
            except Exception as exc:  # beklenmeyen hata: uygulama çökmesin
                log.exception("Beklenmeyen hata")
                status.update(label="Bir sorun çıktı", state="error")
                st.error(f"Beklenmeyen bir hata oluştu. Tekrar dene.\n\n{error_text(exc)}")
                return
            status.update(label="Hazır", state="complete", expanded=False)
        cache[key] = r
        if local:
            try:
                history.save(r)
            except OSError as exc:
                log.warning("Geçmişe kaydedilemedi: %s", exc)
    st.session_state.result = cache[key]


def show_llm_error(exc: LLMError) -> None:
    msg = str(exc)
    if re.search(r"API.?key|API_KEY|\b401\b|\b403\b|PERMISSION", msg, re.I):
        st.error("Gemini anahtarı kabul edilmedi. Kenar çubuğundaki Bağlantı ayarlarından başka bir anahtar gir.")
    elif re.search(r"429|quota|RESOURCE_EXHAUSTED", msg, re.I):
        st.error("Gemini'nin ücretsiz kotası doldu. Bir dakika bekleyip tekrar dene; günlük kota dolduysa yarın yenilenir.")
    else:
        st.error(f"Gemini yanıt vermedi. İnternet bağlantını kontrol edip tekrar dene.\n\n{error_text(exc)}")


if not gemini_key or st.session_state.get("change_key"):
    with st.form("key_form", clear_on_submit=True):
        st.markdown("**Canlı arama için Gemini API anahtarı gir**  \n"
                    "Anahtar ücretsizdir ve kredi kartı istemez: "
                    "[aistudio.google.com/apikey](https://aistudio.google.com/apikey)")
        k1, k2 = st.columns([5, 1], vertical_alignment="bottom")
        new_key = k1.text_input("Gemini API anahtarı", type="password", placeholder="AIza…")
        keep = st.checkbox("Bu bilgisayarda hatırla", value=True) if local else False
        if k2.form_submit_button("Kaydet", width="stretch"):
            new_key = new_key.strip()
            if re.fullmatch(r"[\w.\-]{20,200}", new_key):
                st.session_state.gemini_key = new_key
                st.session_state.change_key = False
                if keep:
                    remember_key("GEMINI_API_KEY", new_key)
                st.rerun()
            st.error("Bu bir Gemini anahtarına benzemiyor. Anahtarın tamamını kopyaladığından emin ol.")

mode = st.segmented_control("Ne sadeleştirilsin?", ["Bir konu", "Kendi metnim"], default="Bir konu",
                            label_visibility="collapsed") or "Bir konu"
# İlerleme ve uyarılar hep bu kutuda gösterilir. Kutu her çalışmada yerinde durduğu için aşağıdaki
# sekmeler yeniden kurulmaz; kullanıcı ayar değiştirince açık sekme ve kaydırma konumu korunur.
NO_KEY = "Önce yukarıya Gemini API anahtarını gir ya da aşağıdaki hazır örneği aç."

if mode == "Bir konu":
    pick = st.pills("Örnek konular", EXAMPLES, label_visibility="collapsed")
    with st.form("topic_form", border=False):
        c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
        topic = c1.text_input("Ne öğrenmek istiyorsun?", value=pick or "", max_chars=200,
                              placeholder="Örneğin: Deprem neden olur?")
        go = c2.form_submit_button("Sadeleştir", type="primary", width="stretch")
        l1, l2 = st.columns([3, 2], vertical_alignment="bottom")
        level = l1.segmented_control("Okuma seviyesi", list(LEVELS), default="Ortaokul") or "Ortaokul"
        deep = l2.toggle("Kapsamlı arama", help="Konuyu 3 ayrı sorguyla arar; daha fazla kaynak bulur.")
    with st.container():
        if go and not topic.strip():
            st.warning("Bir konu yaz ya da yukarıdaki örneklerden birini seç.")
        elif go and not gemini_key:
            st.warning(NO_KEY)
        elif go:
            run("konu", topic.strip(), level, deep)
else:
    with st.form("text_form", border=False):
        pasted = st.text_area("Sadeleştirmek istediğin metni yapıştır", height=180,
                              placeholder="Ders kitabından, haberden ya da bir web sayfasından bir metin…")
        upload = st.file_uploader("Ya da bir dosya seç", type=["pdf", "txt", "md"])
        l1, l2 = st.columns([5, 1], vertical_alignment="bottom")
        level = l1.segmented_control("Okuma seviyesi", list(LEVELS), default="Ortaokul") or "Ortaokul"
        go_text = l2.form_submit_button("Sadeleştir", type="primary", width="stretch")
    with st.container():
        if go_text:
            try:
                text = read_upload(upload.name, upload.getvalue()) if upload else unwrap(pasted)
            except FileError as exc:
                st.error(str(exc))
                text = None
            if text is None:
                pass
            elif len(text.split()) < 10:
                st.warning("Metin çok kısa. En az birkaç cümle yapıştır ya da bir dosya seç.")
            elif not gemini_key:
                st.warning(NO_KEY)
            else:
                if len(text) > MAX_PASTED_CHARS:
                    st.info(f"Metin uzun olduğu için ilk {MAX_PASTED_CHARS // 1000} bin karakteri sadeleştirildi. "
                            "Kalanını ayrı bir parça olarak yükleyebilirsin.")
                run("metin", text, level)

result: Result | None = st.session_state.get("result")

# ---------- Boş durum ----------
if not result:
    st.markdown(
        """
<div class="brk-steps">
  <div><span class="n">1</span><h4>Kaynakları okur</h4>
    <p>Konuyu Türkçe sayfalarda arar ve yazıların metnini alır.</p></div>
  <div><span class="n">2</span><h4>İlgili yerleri seçer</h4>
    <p>Menüleri ve reklamları atar, konuyu en iyi anlatan paragrafları ayırır.</p></div>
  <div><span class="n">3</span><h4>Sade dille yazar</h4>
    <p>Kısa cümleler, kısa bölümler, bir özet ve anlama soruları hazırlar.</p></div>
  <div><span class="n">4</span><h4>Denetler ve ölçer</h4>
    <p>Kurala uymayan yerleri düzeltir, okunabilirliği önce ve sonra ölçer.</p></div>
</div>
""",
        unsafe_allow_html=True,
    )
    if st.button("Hazır örneği aç", help="İnternete bağlanmadan, önceden hazırlanmış bir sonucu gösterir."):
        st.session_state.result = demo_result()
        st.rerun()

# ---------- Sonuç ----------
if result:
    b, a = result.before, result.after
    if result.is_demo:
        meta = "Hazır örnek: elle yazıldı, canlı arama yapılmadı."
    elif result.engine == "—":
        meta = f"Kendi metnin, {result.level} seviyesi."
    else:
        meta = f"{len(result.sources)} kaynak, {result.engine} araması, {result.level} seviyesi."

    t1, t2 = st.columns([5, 1], vertical_alignment="bottom")
    t1.markdown(f'<div class="brk-title">{html.escape(result.content.baslik)}</div>'
                f'<div class="brk-meta">{html.escape(meta)}</div>', unsafe_allow_html=True)
    if t2.button("Kapat", width="stretch"):
        st.session_state.pop("result", None)
        st.rerun()

    st.markdown(meter_html(b.atesman, a.atesman), unsafe_allow_html=True)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Ortalama cümle", f"{num(a.avg_sentence_words)} kelime",
              delta=f"önce {num(b.avg_sentence_words)}", delta_color="off", delta_arrow="off")
    m2.metric("Uzun kelime oranı", f"%{num(a.long_word_ratio * 100, 0)}",
              delta=f"önce %{num(b.long_word_ratio * 100, 0)}", delta_color="off", delta_arrow="off",
              help="4 ve daha fazla heceli kelimelerin oranı")
    m3.metric("Okuma süresi", f"{result.minutes} dk", help="Dakikada 120 kelime varsayılarak")
    m4.metric("Kaynak", str(len(result.sources)))

    page = render_html(result.content, result.sources, settings, a, result.minutes, result.is_demo)
    tab_page, tab_cmp, tab_check, tab_src = st.tabs(
        ["Sadeleştirilmiş sayfa", "Önce ve sonra", "Kalite kontrolü", "Kaynaklar"])

    with tab_page:
        st.iframe(page, height=900)
        st.download_button("Sayfayı indir (HTML)", page, mime="text/html",
                           file_name=f"berrak-{history.slugify(result.content.baslik)}.html")

    with tab_cmp:
        left, right = compare_texts(result)
        c1, c2 = st.columns(2, gap="large")
        c1.markdown(f'<div class="brk-colhead">Kaynak metin</div><div class="brk-colsub">Ateşman {num(b.atesman, 0)}, '
                    f'ortalama {num(b.avg_sentence_words)} kelimelik cümleler</div>'
                    f'<div class="brk-box src">{left}</div>', unsafe_allow_html=True)
        c2.markdown(f'<div class="brk-colhead">Sadeleştirilmiş</div><div class="brk-colsub">Ateşman {num(a.atesman, 0)}, '
                    f'ortalama {num(a.avg_sentence_words)} kelimelik cümleler</div>'
                    f'<div class="brk-box">{right}</div>', unsafe_allow_html=True)

    with tab_check:
        st.markdown(checks_html(result, result.level), unsafe_allow_html=True)
        limit = LEVELS[result.level]["max_words"]
        long_ones = analyze(result.content.plain_text(), long_sentence_limit=limit).long_sentences
        if long_ones:
            st.markdown(f"**{limit} kelimeden uzun cümleler**")
            for s in long_ones:
                st.markdown(f"- {s}")

        if not result.is_demo:
            st.markdown('<div class="brk-sub">Otomatik düzeltme</div>', unsafe_allow_html=True)
            if result.flagged:
                st.caption(f"İlk denetimde {result.flagged} parça kurala uymadı, {len(result.fixes)} tanesi düzeltildi.")
                if result.fixes:
                    with st.expander("Düzeltilen cümleleri göster"):
                        st.markdown(fixes_html(result), unsafe_allow_html=True)
            else:
                st.caption("Modelin ilk yazdığı metin bütün kurallara uydu, düzeltme gerekmedi.")

            st.markdown('<div class="brk-sub">Anlam denetimi</div>', unsafe_allow_html=True)
            report = result.claims
            if report is None:
                st.caption("Metindeki her bilginin kaynakta karşılığı var mı? İkinci bir model karşılaştırır, "
                           "gösterdiği kanıtın kaynakta gerçekten geçip geçmediğine program bakar.")
                if st.button("Anlamı denetle", disabled=not gemini_key):
                    with st.spinner("Bilgiler kaynaklarla karşılaştırılıyor…"):
                        try:
                            result.claims = verify_result(result, gemini_key, list(models))
                        except LLMError as exc:
                            show_llm_error(exc)
                        else:
                            if local and result.saved_as:
                                history.save(result)
                            st.rerun()
            else:
                st.caption(f"{len(report.checks)} bilgiden {report.count('destekli')} tanesinin karşılığı kaynakta "
                           f"bulundu. Denetleyen model: {report.model}")
                doubtful = [c for c in report.checks if c.verdict != "destekli"]
                if doubtful:
                    st.markdown(claims_html(doubtful), unsafe_allow_html=True)
                with st.expander("Kaynakta bulunan bilgileri ve kanıtlarını göster"):
                    st.markdown(claims_html([c for c in report.checks if c.verdict == "destekli"]),
                                unsafe_allow_html=True)

            details = [f"Arama motoru: {result.engine}", f"Yazan model: {result.model or '—'}"]
            if result.queries:
                details.append("Arama sorguları: " + ", ".join(result.queries))
            st.caption("  \n".join(details))

    with tab_src:
        sel = result.selection
        if sel.get("secilen"):
            st.caption(f"Sayfalardaki {sel['parca']} paragraftan konuyla en ilgili {sel['secilen']} tanesi seçildi "
                       "ve modele yalnızca bunlar gönderildi.")
        items = []
        for i, s in enumerate(result.sources, 1):
            title = html.escape(s.get("title") or s.get("url") or f"Kaynak {i}")
            url = s.get("url") or ""
            if url.startswith(("http://", "https://")):
                dom = html.escape(urlparse(url).netloc.removeprefix("www."))
                kind = "" if s.get("full", True) else ", yalnızca kısa özet okunabildi"
                items.append(f'<li><a href="{html.escape(url)}" target="_blank" rel="noopener">{title}</a>'
                             f'<br><span class="dom">{dom}{kind}</span></li>')
            else:
                items.append(f"<li>{title}</li>")
        st.markdown(f'<ol class="brk-sources">{"".join(items)}</ol>', unsafe_allow_html=True)
        with st.expander("Modele gönderilen metinleri göster"):
            for i, s in enumerate(result.sources, 1):
                st.markdown(f"**[{i}] {s.get('title', '')}**")
                st.text(s["content"])

st.markdown(
    f"""<div class="brk-foot">Berrak tanı koymaz, yalnızca okumayı kolaylaştırır. Metinler bir dil modeliyle
sadeleştirildiği için hata içerebilir; önemli bilgileri kaynaklardan kontrol et.<br>
Proje ekibi: {TEAM}.</div>""",
    unsafe_allow_html=True,
)
