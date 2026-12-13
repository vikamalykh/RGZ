# Приёмная комиссия вуза — РГЗ, вариант 15

[![CI/CD](https://github.com/vikamalykh/RGZ/actions/workflows/pipeline.yml/badge.svg)](https://github.com/vikamalykh/RGZ/actions/workflows/pipeline.yml)

## Запуск приложения

Задать переменную окружения POSTGRES_PASSWORD.

docker compose up -d --build

## Проверка работоспособности

http://localhost:8000/health

## Остановка приложения

docker compose down

## CI/CD