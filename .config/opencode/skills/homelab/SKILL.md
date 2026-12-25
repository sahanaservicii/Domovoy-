---
name: homelab
description: "Офлайн-инструментарий homelab.py: сеть, Home Assistant, OpenWrt, Android, камеры, бэкапы. Используй для любых задач с домашней инфраструктурой."
---

# Навык: homelab

Единый локальный инструмент: `/root/workspace/homelab/homelab.py`.
Только Python stdlib, SSH и LAN. Интернет не нужен и не используется.

## Перед работой (обязательно: определить локацию/сеть)

Инфраструктура может быть в разных локациях (например, **квартира** и **дача**) с разными подсетями. Не предполагай сеть по умолчанию.

```bash
cd /root/workspace/homelab
python3 homelab.py doctor          # доступность узлов + локальный адрес/маршрут
python3 homelab.py inventory       # известные устройства
cat homelab.json                   # active_location, network, gateway, locations.*
```

- Проверь `homelab.json`: `active_location`, `network`, `gateway`, блоки `locations.apartment` / `locations.dacha`.
- Сверь фактическую сеть подключения (локальный IP, шлюз/DNS, маршрут, SSID по возможности) с `active_location`. При расхождении — не приписывай найденные устройства к неверной локации, уточни у пользователя и/или обнови контекст.
- Устройства из другой локации (например, дачная сеть 192.168.1.0/24 при работе из квартиры 192.168.0.0/24) держи отдельно/помеченными, не смешивай с активным инвентарём.

Инвентарь: `homelab.json` и `INVENTORY.md` (без секретов).
Секреты: `~/.config/opencode/secrets/homelab.env` (`HASS_TOKEN`,
`HOMELAB_SSH_KEY`). Никогда не выводи их содержимое.

## Команды

| Команда | Назначение |
|---|---|
| `--version` | версия инструмента (та же строка пишется в манифест бэкапа) |
| `selftest [--json]` | офлайн-самопроверка: конфиг/ключи/локации, каталоги, `ssh`/`tar`, навыки, права секретов, свежесть scan; `WARN` не роняет exit-код |
| `doctor` | проверка шлюза, SSH роутера, HA, ADB ТВ, моста телефона |
| `scan [--hosts ...] [--ports ...] [--force] [--max-age N] [--json]` | скан подсети/хостов, результат в `state/scan.json`; свежий кэш используется автоматически |
| `inventory [--json]` | известные/незнакомые хосты и порты |
| `ha states\|state\|call\|template\|config\|errors\|services\|raw` | Home Assistant REST |
| `router status\|exec\|uci\|backup` | OpenWrt по SSH |
| `tv\|phone\|adb ...` | Android ADB по TCP |
| `cam <ip>` | HTTP/RTSP-проба камеры/NVR |
| `backup [--with-router] [--with-ha] [--dry-run]` | локальные архивы + манифест sha256 (версия, хост); `--dry-run` показывает состав и размер и ничего не пишет; включает навыки, пропускает файлы, похожие на секреты |
| `report` | Markdown-отчёт в `/root/workspace/reports/` |
| `flow freshness / diff / quick [--live] [--json]` | составные сценарии: свежесть скана, инвентарь-diff, быстрый статус; `quick` — dry-run, `--live` выполняет doctor+report; `--json` — стабильный машинный вывод |
| `notify --message ...` | уведомление на этот телефон (локальный мост) |

## Примеры

```bash
python3 homelab.py --version
python3 homelab.py selftest --json
python3 homelab.py scan --json
python3 homelab.py ha states --domain automation
python3 homelab.py ha call light turn_on --data '{"entity_id":"light.hall"}'
python3 homelab.py ha template "{{ states('sensor.temperature') }}"
python3 homelab.py router exec "ubus call system info"
python3 homelab.py tv key 3
python3 homelab.py tv shell "pm list packages -3"
python3 homelab.py backup --with-router --with-ha
python3 homelab.py flow freshness
python3 homelab.py flow diff
python3 homelab.py flow quick          # dry-run; с --live — doctor + report
```

## Рецепт: лёгкий контур автоматизации (одним проходом)

Для регулярной проверки без тяжёлого скана сети. Локально, только чтение; при строке `ОШИБКА:` — остановиться и прочитать её, не повторять вслепую.

```bash
cd /root/workspace/homelab

# 1. Контекст: active_location/network/gateway из homelab.json сверяй с выводом doctor.
python3 homelab.py doctor; echo "doctor rc=$?"   # rc=1 при недоступных узлах — норма, читай вывод
python3 homelab.py inventory --json

# 2. Возраст последнего скана: переиспользуй данные, если они свежие.
python3 - <<'PY'
from pathlib import Path
from datetime import datetime
from time import time
p = Path('/root/workspace/homelab/state/scan.json')
print('scan mtime:', datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec='seconds'))
print('scan age, h:', round((time() - p.stat().st_mtime) / 3600, 1))
PY
```

- `state/scan.json` свежий (например, <24 ч) → полный скан подсети не повторяй: `homelab.py scan` сам вернёт кэш (или `flow freshness`), `--force` пересканирует, `--max-age N` меняет порог. Если прошлый скан был узким (`network: custom`), в выводе есть предупреждение о неполном охвате. Внутри файла есть поле `timestamp` (время сканирования), `mtime` — время записи файла.
- Нужен скан → сначала узкий по своим хостам активной локации: `python3 homelab.py scan --hosts 192.168.0.1 --ports 22,53,80,443 --json`; весь диапазон — только после явного подтверждения границ.
- `python3 homelab.py report` создаёт Markdown-отчёт в `/root/workspace/reports/`.
- `notify --message` — только по реальной проблеме/изменению, не на каждый шаг.
- `home_assistant.enabled=false` или узел из другой локации → пропустить в автоматизации, не пытаться «починить» без подтверждения.
- Контур выше — только чтение, бэкап не нужен. Перед изменением конфигурации: `python3 homelab.py backup --with-router --with-ha`, после — повторная проверка.

## Железные правила

- Сканируй и изменяй **только свои сети/устройства подтверждённой локации**. Перед сканированием проверь диапазон (`--hosts`/`network`) и не трогай чужие подсети.
- При нескольких локациях (квартира/дача): явно фиксируй локацию каждого устройства; не переносить «дачные» записи в квартирный инвентарь без подтверждения (и наоборот).
- Разрушительное (reboot, sysupgrade, firewall, удаление) — с подтверждением.
- Перед изменениями — бэкап; после — проверка.
- Не выводить секреты в чат/файлы/отчёты.
- Не выдумывать IP/сущности: проверять `inventory`, `scan`, `ha states`, фактический маршрут.
- Если инструмент вернул `ОШИБКА:` — прочитай её, не повторяй вслепую.
- Интернета нет: не предлагай `apt install`, `pip install`, `opkg update`,
  облачные API. Используй stdlib и уже установленное.


- Интернета нет: не предлагай `apt install`, `pip install`, `opkg update`, облачные API. Использую stdlib и уже установленное.

- **Управление задачами для LLM-агентов** (ориентировано на работу с дешевыми моделями, примеры из Хабр‑статьи 1122452):
  - Каждая задача оформляется как отдельная **issue (карточка)** в git-репозитории, а не хранится в едином STATE.md.
  - В каждой issue (карточке) должны быть поля: *Цель*, *Контекст* (ссылки на файлы/разделы, откуда берутся данные), *Что сделать* (конкретные изменения, имена функций/параметров), *Критерии приёмки* (измеримые, без vague: «работает», «оптимизировать»), *Ограничения*, *Решения и допущения*, *Зависит от*.
  - Пути, имена и значения берет только из прочитанных файлов. Если источника нет — записывает как допущение или спрашивает пользователя до создания issue.
  - Агент работает **по одной задаче в сессии**: открывает issue, выполняет шаги, проверяет критерии приёмки, закрывает issue. Новая сессия — новая issue, история не раздувает общий файл.
  - Человек становится «лидером команды», агент — «членом команды»: задачи отдаются целиком, вопросы задает агент, а не додумывает сам.
  - Можно прерывать проект и возвращаться к нему позже — Problems с наглядностью нет, смотрятся issue на доске (в git/GitHub/GitLab/SourceCraft).
  - MCP‑границы (через навык `homelab` или настройку интеграций) можно использовать для ограничения доступа агента к git-репозиторию и файлам, чтобы он не «ковырялся» по проекту вне current task.
  - Без измеримых метрик issue не создается: «корректно», «улучшить», «настроить» — без параметров и значений.

## Ограничения среды
## Ограничения среды

Home Assistant, роутер и ADB могут относиться к другой локации и быть недоступны из текущей сети — это не всегда поломка. Смотри `active_location` и строку «Локальный адрес для ...» в `doctor`: `10.x` — мобильная сеть/туннель, `192.168.0.x`/`192.168.1.x` — соответствующие LAN. Если `home_assistant.enabled=false` или доступ отсутствует — не настраивай без подтверждения и нужного контекста.
