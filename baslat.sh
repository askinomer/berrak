#!/bin/bash
# Berrak'ı tek komutla başlatır (macOS ve Linux).
#
#     bash baslat.sh         uygulamayı açar
#     bash baslat.sh test    canlı testi çalıştırır (gerçek Gemini ve arama, 10-15 dakika)
#
# İlk çalıştırmada proje klasöründe bir sanal ortam (.venv) kurar ve paketleri yükler.

set -e
cd "$(dirname "$0")"

PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY="$c"
    break
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.10 veya üstü bulunamadı."
  echo "https://www.python.org/downloads/ adresinden kurup bu komutu tekrar çalıştır."
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo "İlk kurulum yapılıyor, 1-2 dakika sürebilir..."
  "$PY" -m venv .venv
fi
# requirements.txt değişmediyse paketler yeniden denetlenmez; böylece internetsiz de açılır
if ! cmp -s requirements.txt .venv/berrak-requirements.txt; then
  echo "Paketler yükleniyor..."
  .venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt
  cp requirements.txt .venv/berrak-requirements.txt
fi

if [ "$1" != "test" ]; then
  echo "Berrak açılıyor. Kapatmak için bu pencerede Ctrl+C'ye bas."
  exec .venv/bin/python -m streamlit run app.py
fi

SECRETS=.streamlit/secrets.toml
if [ -z "$GEMINI_API_KEY" ] && { ! grep -qsE '^GEMINI_API_KEY *= *"[^"]{20,}"' "$SECRETS" || grep -qs '"buraya' "$SECRETS"; }; then
  echo
  echo "Gemini API anahtarı gerekli. Ücretsiz almak için: https://aistudio.google.com/apikey"
  read -r -s -p "Anahtarı yapıştır (ekranda görünmez) ve Enter'a bas: " G
  echo
  if [ -z "$G" ]; then
    echo "Anahtar girilmedi, çıkılıyor."
    exit 1
  fi
  umask 077
  printf 'GEMINI_API_KEY = "%s"\n' "$G" > "$SECRETS"
  echo "Anahtar $SECRETS dosyasına kaydedildi. Bu dosya GitHub'a yüklenmez, uygulama da onu kullanır."
fi

echo
.venv/bin/python canli_test.py
