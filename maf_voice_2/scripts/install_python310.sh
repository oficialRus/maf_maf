#!/usr/bin/env bash
# Устанавливает Python 3.10, если он ещё не установлен (для backend: Python 3.10+).
# Поддерживается: Arch Linux / CachyOS (pacman).

set -e

REQUIRED_VERSION="3.10"
PYTHON_CMD="python3.10"

if command -v "$PYTHON_CMD" &>/dev/null; then
  echo "Python $REQUIRED_VERSION уже установлен: $($PYTHON_CMD --version)"
  exit 0
fi

echo "Python $REQUIRED_VERSION не найден. Установка..."

if command -v pacman &>/dev/null; then
  sudo pacman -S --noconfirm python310
  echo "Готово. Проверка: $(python3.10 --version)"
else
  echo "Ошибка: поддерживается только pacman (Arch / CachyOS). Установите python310 вручную."
  exit 1
fi
