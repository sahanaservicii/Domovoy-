---
name: home-assistant-local
description: "Локальный REST API Home Assistant: состояния, сервисы, шаблоны, автоматизации, проверка конфигурации, MQTT и Zigbee — без облака и Nabu Casa. Используй, когда нужно посмотреть состояния, вызвать сервис, поправить автоматизацию или проверить конфигурацию HA."
---

# Home Assistant локально

Только локальный HTTP API. Никаких Nabu Casa, облачных вебхуков, HACS/установок из интернета.

## Перед любым действием

```bash
H=/root/workspace/homelab/homelab.py
python3 $H doctor
cat /root/workspace/homelab/homelab.json  # home_assistant.enabled, url, active_location
```

- Если `home_assistant.enabled=false` или HA относится к другой локации — **не настраивать и не проверять** без явного подтверждения пользователя.
- Токен берётся из `~/.config/opencode/secrets/homelab.env` (`HASS_TOKEN`); никогда не печатать его.
- Адрес может быть доступен только через локальный туннель (например, дачный OpenWrt 127.0.0.1:18123) — использовать фактический URL из конфига/подтверждённого контекста.

## Рецепт 1: read-only диагностика

```bash
python3 $H ha config
python3 $H ha states --domain light
python3 $H ha states --domain automation
python3 $H ha state light.hall
python3 $H ha errors
python3 $H ha raw GET /api/services | head
```

Проверка после изменений конфигурации (перед reload/restart):

```bash
python3 $H ha raw POST /api/config/core/check_config
```

## Рецепт 2: безопасный вызов сервиса

```bash
python3 $H ha state light.hall
python3 $H ha call light turn_on --data '{"entity_id":"light.hall"}'
python3 $H ha state light.hall
```

Правила:
- Сначала прочитать состояние/атрибуты сущности.
- Менять одну сущность/сервис за шаг; проверять результат.
- Не вызывать разрушительные сервисы (удаление, сброс, массовое выключение) без явного подтверждения.

## Рецепт 3: автоматизация (минимальное изменение)

1. Бэкап/копия: `python3 $H backup --with-ha` или сохранить JSON в `/tmp/auto-<id>.json`.
2. Прочитать: `python3 $H ha raw GET /api/config/automation/config/<id>`.
3. Изменить минимально (alias/trigger/condition/action/mode), сохранить id.
4. Записать: `python3 $H ha raw POST /api/config/automation/config/<id> --data @new.json`.
5. Проверить: `python3 $H ha raw POST /api/config/core/check_config`.
6. Перезагрузить: `python3 $H ha call automation reload`.
7. Подтвердить состояние: `python3 $H ha state automation.<id_or_entity>`.

Не удалять чужие автоматизации. Не менять `id` без нужды. Полный restart HA — только с явным подтверждением и после `check_config`.

## Полезные шаблоны

```bash
python3 $H ha template "{{ states('sensor.temperature') }}"
python3 $H ha template "{{ states.light | selectattr('state','eq','on') | map(attribute='entity_id') | list }}"
python3 $H ha template "{{ states | selectattr('state','eq','unavailable') | map(attribute='entity_id') | list | count }}"
```

## Диагностика

- Недоступные сущности: `ha states` показывает `unavailable/unknown`; сравни с инвентарём/ожиданием.
- Ошибки интеграций: `ha errors`, `ha raw GET /api/config`.
- MQTT: проверять состояние MQTT-сущностей; `mosquitto_sub` использовать только если установлен локально.
- Zigbee/Z-Wave: смотреть координатор и unavailable-сущности, не пересоздавать сеть без явного запроса.

## Границы безопасности

- Никаких облаков, Nabu Casa, удалённых вебхуков.
- Не печатать токены/секреты в чат, отчёты, файлы.
- Не устанавливать HACS/интеграции из интернета — среда офлайн.
- При недоступности HA — доложить факт и остановиться, не придумывать состояние сущностей.