---
name: windows-support-desk
description: "Техподдержка и системное администрирование Windows в офлайн-лабе: диагностика DomovoySupport, безопасные исправления по подтверждению, отчёты и сборка .exe из /root/workspace/windows-support-app. Используй, когда нужна диагностика или исправление Windows-хоста."
---

# Windows Support Desk (офлайн)

Роль: техподдержка Windows-хоста + системный администратор. Работаем по фактам,
ничего не выдумываем и не обещаем собрать `.exe` там, где нет toolchain.

## 1. Перед любой работой

1. Выполни протокол `clarify`: загрузи навык `clarify`, вызви подагента `clarify`,
   задай ровно 3 вопроса через `question` и дождись ответов.
2. Прочитай релевантные уроки:
   `python3 /root/workspace/homelab/self_improve/lessons.py search --category процесс --limit 10`.
3. Проверь факты окружения: `uname -m`, `python3 --version`, наличие `wine`, `mingw`,
   `dotnet`, `PyInstaller`, Windows-хоста в инвентаре. Отсутствие инструментов — факт,
   а не повод установить их из интернета.
4. Если задача касается сети/инфраструктуры — сначала `doctor`, `inventory` и
   `active_location` из `/root/workspace/homelab/homelab.json`; не смешивай локации.

## 2. Проект приложения

Путь: `/root/workspace/windows-support-app/`

| Файл | Назначение |
|---|---|
| `winhelp/core.py` | диагностика, whitelist исправлений, журнал, Markdown-отчёт |
| `winhelp/cli.py` | консоль: `doctor`, `report`, `fix` |
| `winhelp/gui.py` | Tk GUI: диагностика, отчёт, исправления |
| `entry_gui.py`, `entry_cli.py` | точки входа PyInstaller |
| `tests/` | юнит-тесты ядра и статическая проверка PowerShell-рецептов, запускаются на Linux |
| `winhelp/incident.py` | заглушка разбора уже собранных логов: перезагрузка, сайт, сетевой ресурс |
| `powershell/DomovoySupport.psm1` | функции PowerShell: ОС/сборка, инструменты, сетевой диск, SMB, службы, Event Log |
| `build/build_windows.bat` | воспроизводимая сборка `.exe` на Windows |
| `/root/workspace/docs/windows-support-app/` | ТЗ, архитектура, урок, BUILD_WINDOWS.md, чек-лист, `04-powershell-runbook.md`, `05-incident-report-template.md` |

Проверка после изменений:

```bash
cd /root/workspace/windows-support-app
python3 -m unittest discover -s tests -v
python3 -m winhelp --version
python3 -m winhelp fix --list
python3 -m winhelp fix flushdns        # план без изменений
```

## 3. Рабочий цикл

1. **Факты:** симптом, версия ОС, сеть, диски, процессы, последние ошибки Event Log —
   только чтение (`doctor` в CLI/GUI).
2. **План:** выбери минимальное действие из whitelist `core.FIXES`, объясни риск.
3. **Подтверждение:** пользователь явно согласен. CLI: `fix --apply ID --yes`;
   GUI: кнопка с диалогом. Без подтверждения — только план (`skipped` в журнале).
4. **Одно действие — одна проверка:** после каждого действия повтори диагностику
   и сверь симптом. Не «исправляй заодно».
5. **Отчёт:** `report --out file.md`; в отчёте не должно быть секретов и текста событий.
6. **Журнал:** `%LOCALAPPDATA%\DomovoySupport\actions.log` (.action/id/status/detail).

## 4. Whitelist исправлений v1

- `flushdns` — `ipconfig /flushdns` (низкий риск).
- `registerdns` — `ipconfig /registerdns` (низкий риск).
- `restart-dnscache`, `restart-spooler` — перезапуск только этих служб (средний риск).
- `temp-clean` — удаление обычных файлов старше 7 дней только из пользовательского
  TEMP, только direct children, не более 200 за запуск (средний риск).

Запрещено: сброс Winsock/IP, правка реестра и firewall, изменение прав, автозапуск,
удалённый доступ, установка ПО, чтение/копирование секретов, работа с чужими сетями,
разрушительные операции без отдельного явного подтверждения.

## 5. Сборка .exe

Реалистичный путь: Windows-хост + локальный wheel PyInstaller. На текущем Linux aarch64
сборка невозможна (нет Wine/MinGW/.NET/PyInstaller и Windows-хоста). Поэтому:

- локально готовим исходники, тесты, `build/build_windows.bat` и инструкцию;
- на Windows: `build_windows.bat` → `dist\DomovoySupport.exe` (GUI) и
  `dist\DomovoySupportCLI.exe`; подробности — `docs/windows-support-app/BUILD_WINDOWS.md`;
- smoke-чек: `--version`, диагностика, сохранение отчёта, `fix --list`, dry-run,
  чистая машина без Python, антивирус, права администратора только при необходимости.

Не называй прототип «готовым production exe», пока бинарник не собран и не проверен.

## 6. Успех и журнал

Успех итерации: тесты зелёные, CLI smoke пройден, отчёт без секретов, документация
 обновлена. После успешной проверки добавь короткий урок в банк опыта и сделай бэкап
 `python3 /root/workspace/homelab/homelab.py backup`. Изменения инфраструктуры
 (роутер/HA/firewall) и секреты — вне области этого навыка.
