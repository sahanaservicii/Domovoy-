---
name: android-local
description: "Android TV и телефон без облака: ADB по TCP, пульт, скриншоты, приложения, настройки, локальный мост устройства (уведомления, буфер, файлы). Используй, когда нужно подключиться к Android TV или телефону по ADB: пульт, скриншот, установка приложения."
---

# Android локально

Офлайн, только LAN/loopback. Перед действиями проверь факты: активную локацию в `homelab/homelab.json`, доступность моста/ADB, наличие устройства в инвентаре. Ничего не выдумывай.

## Быстрый выбор инструмента

| Цель | Инструмент | Когда использовать |
|---|---|---|
| Телефон пользователя (это устройство) | `android-device/android_device.py` | Уведомление, будильник, тост, буфер, открыть URL, файлы, backup |
| Android TV / другой Android по сети | `homelab.py tv|phone|adb --target ...` | ADB по TCP: shell, keyevent, text, screencap, reboot |
| Инвентарь/факт доступности | `homelab.py inventory`, `doctor` | Проверить, где устройство и доступно ли оно сейчас |

## Рецепт 1: телефон через локальный мост (безопасно, по умолчанию)

```bash
A="$OPENCODE_CONFIG_HOME/skills/android-device/android_device.py"
python3 "$A" health
python3 "$A" device-info
python3 "$A" notify --title "Домовой" --message "Готово"
python3 "$A" alarm --delay-seconds 600 --title "Напоминание" --message "Проверить задачу"
python3 "$A" toast --message "Работаю"
python3 "$A" clipboard-set --text "текст"
python3 "$A" clipboard-get
python3 "$A" open-url --url "http://192.168.0.1"
python3 "$A" file-list --path . --recursive
python3 "$A" file-save --path report.md --destination downloads
python3 "$A" file-backup
```

Проверки и ограничения:
- Мост — локальный loopback, интернет не нужен, порты в LAN не открывает.
- Если `notify`/`alarm` дают ошибку разрешения — попросить пользователя выдать разрешение уведомлений приложению; не обходить.
- `file-*` пути относительны текущему проекту OpenCode. Скриншоты/бэкапы могут содержать личные данные — сохранять осознанно.

## Рецепт 2: Android TV / телефон по ADB (только своя LAN)

В этой среде нет бинарника `adb`, но `homelab.py` реализует протокол ADB на Python.

```bash
H=/root/workspace/homelab/homelab.py
python3 $H doctor
python3 $H inventory --json
python3 $H tv devices
python3 $H tv shell "getprop ro.product.model"
python3 $H tv shell "pm list packages -3"
python3 $H tv key 3
python3 $H tv text "hello"
python3 $H tv screencap /tmp/opencode/tv.png
```

Другое устройство: `python3 $H adb --target 192.168.0.12 shell "..."` или имя из `homelab.json`.

## Если устройство недоступно

- `tv`/`phone` отвечают «неизвестное устройство» — проверить `homelab.json`: в активной локации `android` может быть пустым, а устройства числиться в `locations.<name>.android`. Не переносить дачные IP в квартиру без подтверждения.
- ADB закрыт/таймаут — подтвердить, что устройство в текущей LAN, включена отладка по сети, порт верный. Не сканировать чужие сети.
- «Требуется авторизация» — пользователь должен подтвердить RSA-ключ на экране устройства. Обходить авторизацию нельзя.
- Нет физического доступа и порт закрыт — честно сообщить ограничение, не обещать управление.

## Ключи (keyevent)

| Код | Кнопка | Код | Кнопка |
|---|---|---|---|
| 3 | HOME | 4 | BACK |
| 19/20 | UP/DOWN | 21/22 | LEFT/RIGHT |
| 23 | OK/центр | 66 | ENTER |
| 24/25 | VOL+ / VOL- | 26 | POWER |
| 85 | PLAY/PAUSE | 82 | MENU |
| 164 | MUTE | 224 | WAKEUP |

## Полезные read-only shell-команды

```bash
getprop ro.product.model
getprop ro.build.version.release
wm size; wm density
dumpsys power | grep -E 'mWakefulness|Display Power'
dumpsys battery
df -h /data
ip -br a
settings get global wifi_on
cmd media_session volume --show
pm list packages -3
```

Команды с побочным эффектом — только по запросу и с проверкой: `am start ...`, `monkey -p ...`, `pm uninstall ...`, `reboot`, `setprop ...`.

## Безопасность и границы

- После работ выключить сетевой ADB, если включали:
  ```bash
  python3 $H tv shell "setprop persist.adb.tcp.port -1; setprop service.adb.tcp.port -1; setprop ctl.restart adbd"
  ```
- Не пробрасывать 5555 на WAN, не включать ADB в гостевых/чужих сетях.
- Удаление приложений (`pm uninstall`), сброс (`factory`), reboot — только с явным подтверждением.
- APK — только локальные и доверенные; никаких установок из интернета (офлайн).
- Скриншоты могут содержать личные данные: сохранять в рабочую папку, не публиковать.

## Проверка после действий (оффлайн)

```bash
python3 $H tv devices                 # устройство видно/авторизовано
python3 $H tv shell "echo ok"        # shell отвечает
python3 "$A" health                   # мост телефона жив
```

При ошибке — не повторять вслепую: прочитать текст ошибки, проверить локацию/target/порт/авторизацию.