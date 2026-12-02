"""Berrak — Streamlit arayüzü.

Çalıştırmak için:  streamlit run app.py
"""

from __future__ import annotations

import html
import os
import re
from urllib.parse import urlparse

import streamlit as st

from berrak.demo import demo_result
from berrak.evaluation import number_grounding, rule_compliance
from berrak.llm import DEFAULT_MODELS, LLMError
from berrak.pipeline import Result, run_text, run_topic
from berrak.prompts import LEVELS
from berrak.readability import analyze, prose_only
from berrak.render import FONTS, THEMES, DisplaySettings, render_html
from berrak.search import SearchError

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

.brk-steps { display: grid; grid-template-columns: repeat(3, 1fr); gap: 2rem; margin: 2.2rem 0 1.4rem;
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
[data-testid="stMetricLabel"] p { color: #4E687E; }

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

.brk-sources { margin: 0; padding-left: 1.4rem; }
.brk-sources li { margin: 0 0 .8rem; }
.brk-sources .dom { color: #647D92; font-size: .88rem; }

.brk-foot { margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #D6E6F0; color: #647D92;
  font-size: .88rem; line-height: 1.6; }

@media (max-width: 760px) {
  .brk-head { flex-direction: column; align-items: flex-start; }
  .brk-course { text-align: left; }
  .brk-steps { grid-template-columns: 1fr; gap: 1rem; }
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
        row("Kaynakta geçen sayılar", f"{n['kaynakta_gecen']} / {n['sayi']}", n["kaynakta_gecen"] == n["sayi"],
            "2 ve daha fazla basamaklı sayılar"
            + (f"; eşleşmeyen: {', '.join(n['kaynakta_gecmeyen'])}" if n["kaynakta_gecmeyen"] else "")),
        row("3 cümleden uzun paragraf", str(k["uc_cumleyi_asan_paragraf"]), k["uc_cumleyi_asan_paragraf"] == 0),
        row("Bölüm sayısı", f"{k['bolum_sayisi']} (en fazla {k['bolum_siniri']})", k["bolum_siniri_uygun"]),
    ]
    return '<table class="brk-checks">' + "".join(rows) + "</table>"


# ---------- Kenar çubuğu ----------
with st.sidebar:
    st.subheader("Sayfa görünümü")
    st.caption("Bu ayarlar sadeleştirilmiş sayfayı anında değiştirir; yeniden arama yapılmaz.")
    font = st.selectbox("Yazı tipi", list(FONTS), index=0)
    theme = st.selectbox("Renk teması", list(THEMES), index=0)
    font_size = st.slider("Yazı boyutu", 15, 28, 19)
    line_height = st.slider("Satır aralığı", 1.4, 2.4, 1.8, 0.1)
    letter_spacing = st.slider("Harf aralığı", 0.0, 0.12, 0.03, 0.01)
    syllables = st.toggle("Hecelere ayır", help="Uzun kelimelerin hecelerini iki renkle gösterir.")
    syllable_min = st.slider("En az kaç heceli kelimeler", 2, 5, 3, disabled=not syllables)
    focus_mode = st.toggle("Odak modu", help="Bölümleri tek tek gösterir.")
    reading_ruler = st.toggle("Okuma cetveli", help="Fareyi izleyen bir şerit, okunan satırı belirginleştirir.")

    st.divider()
    # Kayıtlı anahtarlar (secrets.toml / ortam değişkeni) sunucuda kalır, tarayıcıya hiç gönderilmez.
    server_gemini, server_tavily = secret("GEMINI_API_KEY"), secret("TAVILY_API_KEY")
    with st.expander("Bağlantı ayarları", expanded=not server_gemini):
        if server_gemini:
            st.caption("Kayıtlı anahtarlar kullanılıyor. İstersen başka bir anahtar yazabilirsin.")
        gemini_input = st.text_input("Gemini API anahtarı", type="password",
                                     placeholder="Kayıtlı anahtar kullanılıyor" if server_gemini else "AIza…",
                                     help="Ücretsiz: https://aistudio.google.com/apikey")
        tavily_input = st.text_input("Tavily API anahtarı (isteğe bağlı)", type="password",
                                     placeholder="Kayıtlı anahtar kullanılıyor" if server_tavily else "tvly-…",
                                     help="Boş bırakılırsa arama DuckDuckGo ile yapılır.")
        model_text = st.text_input("Model sırası", value=", ".join(DEFAULT_MODELS),
                                   help="İlk model kota hatası verirse sıradakine geçilir.")
    gemini_key = gemini_input.strip() or server_gemini
    tavily_key = tavily_input.strip() or server_tavily
    models = tuple(m.strip() for m in model_text.split(",") if m.strip()) or tuple(DEFAULT_MODELS)

settings = DisplaySettings(
    font=font, font_size=font_size, line_height=line_height, letter_spacing=letter_spacing,
    theme=theme, syllables=syllables, syllable_min=syllable_min,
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
def run(kind: str, payload: str, level: str, deep: bool) -> None:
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
                st.error(f"Arama yapılamadı. İnternet bağlantısını ve Tavily anahtarını kontrol et.\n\n{exc}")
                return
            except LLMError as exc:
                status.update(label="Metin sadeleştirilemedi", state="error")
                msg = str(exc)
                if re.search(r"429|quota|RESOURCE_EXHAUSTED", msg, re.I):
                    st.error("Gemini ücretsiz kotası doldu. Bir dakika bekleyip tekrar dene.")
                elif re.search(r"API key|401|403|PERMISSION", msg, re.I):
                    st.error("Gemini API anahtarı geçersiz görünüyor. Bağlantı ayarlarından kontrol et.")
                else:
                    st.error(f"Gemini yanıt vermedi.\n\n{msg}")
                return
            status.update(label="Hazır", state="complete", expanded=False)
        cache[key] = r
    st.session_state.result = cache[key]
    st.session_state.result_level = level


mode = st.segmented_control("Ne sadeleştirilsin?", ["Bir konu", "Kendi metnim"], default="Bir konu",
                            label_visibility="collapsed") or "Bir konu"

if mode == "Bir konu":
    pick = st.pills("Örnek konular", EXAMPLES, label_visibility="collapsed")
    with st.form("topic_form", border=False):
        c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
        topic = c1.text_input("Ne öğrenmek istiyorsun?", value=pick or "",
                              placeholder="Örneğin: Deprem neden olur?")
        go = c2.form_submit_button("Sadeleştir", type="primary", disabled=not gemini_key,
                                   use_container_width=True)
        l1, l2 = st.columns([3, 2], vertical_alignment="bottom")
        level = l1.segmented_control("Okuma seviyesi", list(LEVELS), default="Ortaokul") or "Ortaokul"
        deep = l2.toggle("Kapsamlı arama", help="Konuyu 3 ayrı sorguyla arar; daha fazla kaynak bulur.")
    if go and topic.strip():
        run("konu", topic.strip(), level, deep)
else:
    with st.form("text_form", border=False):
        pasted = st.text_area("Sadeleştirmek istediğin metni yapıştır", height=200,
                              placeholder="Ders kitabından, haberden ya da bir web sayfasından bir metin…")
        l1, l2 = st.columns([3, 1], vertical_alignment="bottom")
        level = l1.segmented_control("Okuma seviyesi", list(LEVELS), default="Ortaokul") or "Ortaokul"
        go_text = l2.form_submit_button("Sadeleştir", type="primary", disabled=not gemini_key,
                                        use_container_width=True)
    if go_text and pasted.strip():
        run("metin", pasted.strip(), level, False)

result: Result | None = st.session_state.get("result")

if not gemini_key:
    st.info("Canlı arama için kenar çubuğundaki Bağlantı ayarlarına bir Gemini API anahtarı gir. "
            "Anahtar olmadan da hazır örneği açabilirsin.", icon=":material/key:")

# ---------- Boş durum ----------
if not result:
    st.markdown(
        """
<div class="brk-steps">
  <div><span class="n">1</span><h4>Kaynakları bulur</h4>
    <p>Konuyu internette arar ve Türkçe kaynakların metinlerini toplar.</p></div>
  <div><span class="n">2</span><h4>Sade bir dille yeniden yazar</h4>
    <p>Disleksi ve DEHB yazım kurallarına göre kısa cümleler, kısa bölümler ve bir özet hazırlar.</p></div>
  <div><span class="n">3</span><h4>Okunabilirliği ölçer</h4>
    <p>Ateşman formülüyle önceki ve sonraki zorluğu karşılaştırır, kuralları denetler.</p></div>
</div>
""",
        unsafe_allow_html=True,
    )
    if st.button("Hazır örneği aç", help="İnternete bağlanmadan, önceden hazırlanmış bir sonucu gösterir."):
        st.session_state.result = demo_result()
        st.session_state.result_level = "İlkokul"
        st.rerun()

# ---------- Sonuç ----------
if result:
    b, a = result.before, result.after
    level_used = st.session_state.get("result_level", "Ortaokul")
    if result.is_demo:
        meta = "Hazır örnek: canlı arama yapılmadı."
    elif result.engine == "—":
        meta = f"Yapıştırılan metin, {level_used} seviyesi."
    else:
        meta = f"{len(result.sources)} kaynak, {result.engine} araması, {level_used} seviyesi."

    t1, t2 = st.columns([5, 1], vertical_alignment="bottom")
    t1.markdown(f'<div class="brk-title">{html.escape(result.content.baslik)}</div>'
                f'<div class="brk-meta">{html.escape(meta)}</div>', unsafe_allow_html=True)
    if t2.button("Temizle", use_container_width=True):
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
        ascii_title = (result.content.baslik.lower().replace("̇", "")
                       .translate(str.maketrans("çğıöşüâîû", "cgiosuaiu")))
        slug = re.sub(r"[^a-z0-9]+", "-", ascii_title).strip("-") or "berrak"
        st.download_button("Sayfayı indir (HTML)", page, file_name=f"berrak-{slug}.html", mime="text/html")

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
        st.markdown(checks_html(result, level_used), unsafe_allow_html=True)
        limit = LEVELS[level_used]["max_words"]
        long_ones = analyze(result.content.plain_text(), long_sentence_limit=limit).long_sentences
        if long_ones:
            st.markdown(f"**{limit} kelimeden uzun cümleler**")
            for s in long_ones:
                st.markdown(f"- {s}")
        details = [f"Arama motoru: {result.engine}", f"Model: {result.model or '—'}"]
        if result.queries and not result.is_demo:
            details.append("Arama sorguları: " + ", ".join(result.queries))
        st.caption("  \n".join(details))

    with tab_src:
        items = []
        for i, s in enumerate(result.sources, 1):
            title = html.escape(s.get("title") or s.get("url") or f"Kaynak {i}")
            url = s.get("url") or ""
            if url.startswith(("http://", "https://")):
                dom = html.escape(urlparse(url).netloc.removeprefix("www."))
                items.append(f'<li><a href="{html.escape(url)}" target="_blank" rel="noopener">{title}</a>'
                             f'<br><span class="dom">{dom}</span></li>')
            else:
                items.append(f"<li>{title}</li>")
        st.markdown(f'<ol class="brk-sources">{"".join(items)}</ol>', unsafe_allow_html=True)
        with st.expander("Kaynak metinleri göster"):
            for i, s in enumerate(result.sources, 1):
                st.markdown(f"**[{i}] {s.get('title', '')}**")
                st.caption(s["content"][:1200] + ("…" if len(s["content"]) > 1200 else ""))

st.markdown(
    f"""<div class="brk-foot">Berrak tanı koymaz, yalnızca okumayı kolaylaştırır. Metinler bir dil modeliyle
sadeleştirildiği için hata içerebilir; önemli bilgileri kaynaklardan kontrol et.<br>
Proje ekibi: {TEAM}.</div>""",
    unsafe_allow_html=True,
)
