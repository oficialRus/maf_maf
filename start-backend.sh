#!/bin/bash
# Запуск backend (WebSocket voice gateway)
# Запускайте из корня репозитория: ./start-backend.sh

set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$ROOT/maf_voice_2"
VENV="$BACKEND_DIR/backend/.venv"

if [[ ! -d "$VENV" ]]; then
  echo "Виртуальное окружение не найдено. Сначала выполните:"
  echo "  cd $BACKEND_DIR/backend"
  echo "  python3 -m venv .venv"
  echo "  source .venv/bin/activate"
  echo "  pip install -r requirements.txt"
  exit 1
fi

cd "$BACKEND_DIR"
export BACKEND_PORT="${BACKEND_PORT:-8082}"
echo "Запуск backend на порту $BACKEND_PORT (ws://0.0.0.0:$BACKEND_PORT/ws/voice)"
exec "$VENV/bin/python" -m backend.main
