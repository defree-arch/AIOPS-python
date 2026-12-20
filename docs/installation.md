# Установка и запуск

## Требования
- Python 3.13 или новее (проверено на 3.15.2).
- Git.
- Docker (необязательно): нужен, только чтобы мониторить контейнеры. Без него коллектор возвращает пустой список и пишет предупреждение.

## Установка

Windows (PowerShell):

```powershell
git clone <адрес репозитория>
cd AIOPS-python
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
```

Linux и macOS:

```bash
git clone <адрес репозитория>
cd AIOPS-python
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

Команда `pip install -e .` ставит проект как пакет `monitoring` (editable), без неё импорты вида `from monitoring.core.models import Metric` не работают. Если у вас несколько версий Python, создавайте окружение нужной: `py -3.15 -m venv venv` (Windows).

## Запуск

```powershell
python -m monitoring.main
```

Остановка: `Ctrl+C`. При первом запуске создаётся `data/monitor.db`. В логе каждый проход выглядит так:

```
Cycle 1: metrics=42 events created=0 updated=0 closed=0
```

## Настройка

Настройки берутся из переменных окружения (файл `.env` программа не читает, он нужен как пример).

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `MONITOR_INTERVAL_SECONDS` | `10` | Пауза между проходами |
| `MONITOR_DB_PATH` | `data/monitor.db` | Путь к файлу базы |
| `MONITOR_SERVICES` | пусто | Сервисы для проверки: `web=http://localhost:8080,db=tcp://localhost:5432` |

Пример для PowerShell:

```powershell
$env:MONITOR_SERVICES = "web=http://localhost:8080"
$env:MONITOR_INTERVAL_SECONDS = "5"
python -m monitoring.main
```

## Проверка работы

1. Запустите программу на несколько минут и создайте нагрузку на CPU или остановите контейнер (`docker stop <имя>`).
2. Откройте базу `data/monitor.db` (расширение SQLite для VS Code или `sqlite3 data/monitor.db`).
3. Посмотрите события: `SELECT * FROM events ORDER BY started_at DESC;`.
4. После возврата в норму у события появляется `finished_at`.

## Тесты

```powershell
pip install pytest
python -m pytest
```

## Частые проблемы

| Симптом | Причина и решение |
| --- | --- |
| `ModuleNotFoundError: No module named 'monitoring'` | Не выполнен `pip install -e .` или не активно окружение. Проверьте `(venv)` в начале строки и `pip list` |
| `ModuleNotFoundError: docker` | Не установлены зависимости: `pip install -r requirements.txt` |
| `cannot be loaded because running scripts is disabled` (Windows) | Выполните `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| В логе «Docker is unavailable» | Docker не запущен. Это не ошибка, остальные метрики собираются |
| `database is locked` | Базу долго держит другой процесс. Закройте программы, читающие файл, и перезапустите |
| Старая база мешает после обновления схемы | Остановите программу и удалите `data/monitor.db*` (метрики и события будут потеряны) |
| Метрика не появляется | Источник мог не прочитаться: причина записана в логе (`WARNING`) |