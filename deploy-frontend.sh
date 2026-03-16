#!/bin/bash
# Запуск фронтенда на сервере (устранение 502). Запускайте на сервере из корня репозитория.

set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
FRONT_DIR="$ROOT/maf_speaker_client"
SERVICE_NAME="maf-speaker-frontend.service"
UNIT_FILE="$ROOT/maf_speaker_client/maf-speaker-frontend.service"

echo "=== 1. Зависимости ==="
cd "$FRONT_DIR"
test -d node_modules || npm ci

echo "=== 2. Сборка (обязательно для next start) ==="
npm run build

echo "=== 3. Установка systemd-сервиса ==="
sudo cp "$UNIT_FILE" /etc/systemd/system/
sudo systemctl daemon-reload

echo "=== 4. Запуск и автозапуск ==="
sudo systemctl enable "$SERVICE_NAME"
sudo systemctl restart "$SERVICE_NAME"
sudo systemctl status "$SERVICE_NAME" --no-pager

echo ""
echo "Проверка порта 3000:"
sleep 2
curl -s -o /dev/null -w "HTTP %{http_code}\n" http://127.0.0.1:3000/ || true
echo "Если выше HTTP 200 — сайт должен открываться. Иначе: journalctl -u $SERVICE_NAME -n 50"
