#!/bin/bash
# Запуск frontend (maf_speaker_client)
# Запускайте из корня репозитория: ./start-frontend.sh

set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
FRONT_DIR="$ROOT/maf_speaker_client"

if [[ ! -f "$FRONT_DIR/package.json" ]]; then
  echo "Не найден package.json в $FRONT_DIR"
  exit 1
fi

if [[ ! -d "$FRONT_DIR/node_modules" ]]; then
  echo "Зависимости не установлены. Выполните: cd $FRONT_DIR && npm i"
  exit 1
fi

cd "$FRONT_DIR"
if [[ -z "$NEXT_PUBLIC_WS_URL" ]] && [[ -f .env.local ]]; then
  export $(grep -v '^#' .env.local | xargs)
fi
if [[ -z "$NEXT_PUBLIC_WS_URL" ]]; then
  echo "Предупреждение: NEXT_PUBLIC_WS_URL не задан. Скопируйте .env.local.example в .env.local и укажите URL бэкенда."
fi
echo "Запуск frontend на http://localhost:3000"
exec npm run dev
