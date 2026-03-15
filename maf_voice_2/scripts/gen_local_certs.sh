#!/usr/bin/env bash
# Генерирует доверенные локальные TLS-сертификаты для backend (localhost, 127.0.0.1, ::1)
# при помощи mkcert. Браузер не будет показывать предупреждение при wss://localhost.
#
# Требования: mkcert (https://github.com/FiloSottile/mkcert)
#   - Arch: pacman -S mkcert
#   - macOS: brew install mkcert && mkcert -install
#   - один раз: mkcert -install (устанавливает локальный CA в систему)

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
OUT_DIR="$REPO_ROOT/backend/certificates"
CERT_FILE="$OUT_DIR/localhost.pem"
KEY_FILE="$OUT_DIR/localhost-key.pem"

if ! command -v mkcert &>/dev/null; then
  echo "Ошибка: mkcert не найден. Установите его:"
  echo "  Arch:   pacman -S mkcert"
  echo "  macOS:  brew install mkcert"
  echo "  Затем:  mkcert -install"
  exit 1
fi

mkdir -p "$OUT_DIR"
mkcert -cert-file "$CERT_FILE" -key-file "$KEY_FILE" localhost 127.0.0.1 "::1"
echo "Сертификаты записаны: $CERT_FILE, $KEY_FILE"
echo "В backend/.env укажите (относительно backend/):"
echo "  SSL_CERT_FILE=certificates/localhost.pem"
echo "  SSL_KEY_FILE=certificates/localhost-key.pem"
