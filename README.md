# AIOPS-python (OpsPilot AI)

Система мониторинга компьютера с аналитикой событий и AI-аналитиком. Собирает метрики системы, процессов, логов, Docker-контейнеров и сервисов, сохраняет их в SQLite, по правилам превращает нарушения в события (с дедупликацией, эскалацией и закрытием). LLM (Ollama) объясняет события, Telegram-бот показывает состояние и присылает уведомления.

Система только читает показатели: она ничего не перезапускает, не удаляет и не исправляет.

## Возможности

- Сбор метрик: CPU, RAM, диск, процессы, счётчики ошибок и предупреждений в логах, контейнеры Docker, доступность сервисов (HTTP, TCP).
- Хранение метрик и событий в SQLite (WAL), очистка метрик старше 7 дней.
- События: порог плюс длительность нарушения, одно событие на одну проблему, повышение уровня WARNING до CRITICAL, закрытие при возврате в норму, восстановление открытых событий после перезапуска.
- Telegram-бот и AI-аналитик: см. раздел участника №2 ниже.

## Как это работает

```
коллекторы (psutil, Docker SDK, сокеты)
        │  list[Metric]
        ▼
  main.py: цикл ──► database/repository.py ──► SQLite (metrics)
        │
        ▼
 analytics/engine.py + rules.py
        │  list[Event]
        ▼
  database/repository.py ──► SQLite (events) ──► бот и AI-аналитик (читают базу)
```

Подробные форматы данных и функции: [docs/api_contracts.md](docs/api_contracts.md).

## Установка

Нужен Python 3.13 или новее (проверено на 3.15.2).

```powershell
git clone <адрес репозитория>
cd AIOPS-python
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
```

На Linux вместо активации: `source venv/bin/activate`.

## Запуск

```powershell
python -m monitoring.main
```

Остановка: `Ctrl+C`. База создаётся в `data/monitor.db`.

## Настройка

Настройки задаются переменными окружения (файл `.env` сам не читается, пример в `.env.example`).

| Переменная | Значение по умолчанию | Назначение |
| --- | --- | --- |
| `MONITOR_INTERVAL_SECONDS` | `10` | Пауза между проходами цикла |
| `MONITOR_DB_PATH` | `data/monitor.db` | Путь к файлу базы |
| `MONITOR_SERVICES` | пусто | Сервисы для проверки: `web=http://localhost:8080,db=tcp://localhost:5432` |

PowerShell: `$env:MONITOR_SERVICES = "web=http://localhost:8080"`. Linux: `export MONITOR_SERVICES=...`.

## Тесты

```powershell
pip install pytest
python -m pytest
```

## Структура проекта

```
src/monitoring/
├── core/          общие модели данных (Metric, Event, Severity)
├── collectors/    сбор метрик (system, process, log, docker, service)
├── analytics/     правила и движок событий
├── database/      SQLite: схема, подключение, репозиторий
├── ai/, bot/, reports/, notifications/, scheduler/   участник №2
└── main.py        главный цикл
tests/             тесты
docs/              контракты и документация
data/              файл базы (в Git не попадает)
```

## Известные ограничения

- Запуск на Linux не проверялся.
- Внутри Docker диск и метрики описывают контейнер, а не хост.
- Нет гистерезиса: значение около порога может давать несколько коротких событий.
- Остальные упрощения перечислены в разделе 5 [docs/api_contracts.md](docs/api_contracts.md).

## Планы развития

- Dockerfile и docker-compose для запуска всей системы.
- Скользящее среднее и гистерезис в правилах.
- Метрики нескольких машин (агент на наблюдаемом компьютере).
- Проверка и запуск на Linux.

## Telegram-бот и AI-аналитик (участник №2)

_Заполняет участник №2: команды бота, настройка токена и Ollama, пример диалога._

## Команда

- Участник №1: сбор метрик, аналитика, база данных.
- Участник №2: AI-аналитик, Telegram-бот, отчёты, уведомления.