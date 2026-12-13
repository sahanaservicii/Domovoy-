---
name: openwrt-admin
description: "Безопасное администрирование OpenWrt по SSH: uci, ubus, fw4/nft, dnsmasq, Wi-Fi, VLAN, WireGuard, диагностика и восстановление. Используй, когда нужно настроить или продиагностировать OpenWrt по SSH."
---

# OpenWrt без интернета

Работай только по локальному SSH через `homelab.py router`. Среда офлайн: `opkg update/install` недоступны — используй то, что уже стоит (`ubus`, `uci`, `fw4`/`nft`, `iwinfo`, `logread`, `dnsmasq`, `wg`).

## Перед любым действием

```bash
H=/root/workspace/homelab/homelab.py
python3 $H doctor
python3 $H inventory --json
cat /root/workspace/homelab/homelab.json   # active_location, router.host
```

- Подтверди активную локацию и что `router.host` относится к ней. Не применять дачные команды к квартирному роутеру и наоборот.
- Если SSH недоступен: не повторять вслепую. Зафиксировать факт из `doctor`, проверить локальный адрес хоста (10.x = вне LAN), питание/кабель/Wi-Fi, правильный IP/ключ. При полной потере — только failsafe по явной инструкции пользователю.

## Рецепт 1: read-only диагностика (безопасный старт)

```bash
python3 $H router status
python3 $H router exec "ubus call system board"
python3 $H router exec "ubus call system info"
python3 $H router exec "ubus call network.interface.wan status"
python3 $H router exec "ip -br a; ip r"
python3 $H router exec "cat /tmp/dhcp.leases"
python3 $H router exec "logread | tail -50"
python3 $H router exec "df -h / /tmp; free -m"
python3 $H router exec "fw4 print | head -80"
```

Если команда вернула `ОШИБКА:`/timeout — остановись, сообщи фактическую ошибку и не делай изменения.

## Рецепт 2: безопасное изменение через UCI

```bash
python3 $H router backup   # перед изменением
python3 $H router exec "uci show <config>"
python3 $H router exec "cp /etc/config/<config> /root/<config>.bak-$(date +%s)"
python3 $H router exec "uci set <config>.<section>.<opt>='value'"
python3 $H router exec "uci changes <config>"
python3 $H router exec "uci commit <config>"   # точечный коммит
python3 $H router exec "/etc/init.d/<service> reload"
python3 $H router exec "uci show <config> | grep <opt>"
python3 $H router exec "logread | tail -30"
```

Правила:
- Один конфиг/один сервис за шаг; после каждого шага проверка.
- Не делать `reboot`, `sysupgrade`, `fw4 restart` без явного подтверждения пользователя и плана отката.
- Перед сетью/firewall/VLAN/Wi-Fi — всегда бэкап и понимание, как откатить.

## Типовые задачи

- **DHCP static lease**
  ```bash
  uci show dhcp
  uci add dhcp host
  uci set dhcp.@host[-1].name='device'
  uci set dhcp.@host[-1].ip='192.168.0.50'
  uci set dhcp.@host[-1].mac='AA:BB:CC:DD:EE:FF'
  uci commit dhcp && /etc/init.d/dnsmasq restart
  ```
- **DNS/dnsmasq**: `uci show dhcp | grep -E 'address|server|domain'`; проверка `nslookup host 192.168.0.1`, `logread -e dnsmasq | tail`.
- **Wi-Fi**: `iwinfo`; `uci show wireless`; менять канал/мощность/SSID только по запросу, после бэкапа; `wifi reload`.
- **Firewall**: `fw4 print`, `uci show firewall`; не открывать WAN, не включать UPnP/DMZ. Пробросы — только с подтверждением.
- **WireGuard**: `uci show network | grep -i wg`, `wg show`; не печатать приватные ключи/PSK.
- **VLAN/мосты**: `bridge vlan show`; ошибка легко отрезает доступ — менять по шагу, иметь план восстановления.

## Откат и восстановление

- Точечный откат: `cp /root/<config>.bak-... /etc/config/<config> && uci commit <config> && /etc/init.d/<service> reload`.
- Если потерялся SSH после изменения сети — не угадывать; использовать консоль/failsafe только с подтверждённой инструкцией.
- После восстановления — `router status`, проверка WAN/LAN/DHCP/DNS.

## Границы безопасности

- Никаких `opkg update/install` из интернета (офлайн).
- Не выводить/сохранять в отчёты PSK, пароли, ключи WireGuard, токены.
- Не открывать порты наружу, не включать UPnP/DMZ.
- Разрушительное (`reboot`, `sysupgrade`, сброс, удаление правил) — только с явным подтверждением.