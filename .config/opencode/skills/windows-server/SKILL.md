---
name: windows-server
description: "Администрирование Windows Server и Active Directory: PowerShell/RSAT, пользователи и группы, GPO, DNS, DHCP, принтеры, файловые шары, Hyper-V, диагностика и безопасные изменения. Используй, когда нужно настроить или проверить AD, GPO, DNS/DHCP, принт-сервер, файловую шару или Windows Server."
compatibility: "Windows Server 2012+ и Windows 10/11 с RSAT, PowerShell 5.1+; офлайн, без облака и подписок"
metadata:
  author: domovoy
  version: "1.0"
  category: B
---

# Windows Server / Active Directory

Навык для современного домена Windows Server (2012+), PowerShell/RSAT и GPO.
Для Windows Server 2000/2003/XP без PowerShell используй навык
`ad-legacy-support`.

## Правила безопасности (обязательны)

1. **Сначала факты, потом изменения.** Чтение (`Get-*`, отчёты, логи) до любых
   изменений. Не выдумывай имена серверов, зоны, шары, GPO — проверяй.
2. **Сначала тест, потом продакшн.** Изменения AD/GPO/DNS/DHCP/прав — сначала
   на тестовом OU/пилотном ПК или в изолированной лабе. Для массовых операций
   (CSV-импорт) — сначала прогон на 1–2 объектах и проверка результата.
3. **Явное подтверждение опасных операций.** Удаление объектов AD, отключение
   учёток, смена паролей, изменение схемы, линковка/отвязка GPO, правка
   firewall/DNS/DHCP, перезагрузка сервера — только после явного «да» от
   пользователя. Показывай план и риск.
4. **Бэкап и обратимость.** Перед изменениями:
   - GPO: `Backup-GPO -All -Path <папка>` (или `Backup-GPO -Name ...`);
   - AD-объекты: выгрузка в CSV (`Export-Csv`) до массовых операций;
   - DNS: экспорт зон (`dnscmd /zoneexport` или копия файлов зоны);
   - DHCP: `Backup-DhcpServer -ComputerName <DC> -Path <папка>`;
   - Hyper-V: checkpoint/экспорт ВМ; System State/AD backup по регламенту.
   Фиксируй план отката до начала работ.
5. **Один шаг — одна проверка.** Меняй по одному параметру, после каждого —
   проверяй (`Get-ADUser`, `Get-GPOReport`, `Resolve-DnsName`, `gpresult`,
   `Test-AppControlHealth.ps1`). Не «оптимизируй заодно».
6. **Минимальные привилегии.** Работай с делегированной учётной записи на
   нужный OU/группы/GPO, а не Domain Admin, если задача это позволяет. Не
   добавляй пользователей в Domain Admins «на время».
7. **Защищённый LDAP.** Для LDAP-запросов/скриптов используй LDAPS (636) или
   signed/encrypted LDAP; не передавай пароли в открытом виде и в командной
   строке (они видны в процессах/истории). Пароли — только `Read-Host
   -AsSecureString` / `ConvertTo-SecureString`, не логируй и не печатай в чат.
8. **Логирование.** Изменяющие операции логируй: кто, что, когда, результат.
   Не пиши в лог секреты и пароли.

## Что делать в этой среде

- В Linux-контейнере нет Windows/RSAT: готовим и проверяем скрипты/инструкции,
  но **не выдумывай результаты выполнения** на домене. Для запуска нужна
  Windows-машина в домене или сервер с RSAT; если доступа нет — скажи прямо,
  что именно нужно.
- Готовые артефакты в workspace:
  - `/root/workspace/ad-admin/AD-CHEATSHEET.md` — шпаргалка команд;
  - `/root/workspace/ad-admin/AdQuick.ps1` + `Run-AdQuick.cmd` — быстрые действия;
  - `/root/workspace/ad-admin/app-control/README.md` — удаление/блокировка
    лишних программ через GPO, AppLocker/SRP;
  - `/root/workspace/ad-admin/app-control/PRINTERS-SHARES.md` — DNS,
    принт-сервер, файловые шары и их развёртывание через GPO;
  - `/root/workspace/ad-admin/app-control/Test-AppControlHealth.ps1` — проверка
    DNS/домена/принтера/шары/блокировок после GPO;
  - `/root/workspace/tools/Get-AdAccessReport.ps1` — read-only аудит доступов AD.
  Перед использованием читай актуальные файлы: они могли меняться.

## Быстрые команды (современный домен)

### AD: проверка и пользователи

```powershell
Import-Module ActiveDirectory
Get-ADDomain | Select-Object Name, DNSRoot, DomainMode, PDCEmulator
Get-ADDomainController -Filter * | Select-Object Name, Site, IPv4Address, IsGlobalCatalog, OperationMasterRoles
Get-ADUser ivanov -Properties Enabled, LockedOut, LastLogonDate, PasswordLastSet, PasswordExpired, msDS-UserPasswordExpiryTimeComputed
Get-ADUser -Filter "SamAccountName -like '*ivanov*' -or DisplayName -like '*Иванов*'" -Properties Enabled, LockedOut, Department, Title
Search-ADAccount -LockedOut | Select-Object SamAccountName, DisplayName, LastLogonDate
Unlock-ADAccount -Identity ivanov
Set-ADAccountPassword -Identity ivanov -Reset -NewPassword (Read-Host -AsSecureString 'Новый пароль')
Set-ADUser -Identity ivanov -ChangePasswordAtLogon $true
Disable-ADAccount -Identity ivanov
```

Подробнее — `references/ad-powershell.md` (пользователи, группы, OU,
компьютеры, FSMO, репликация).

### GPO

```powershell
Import-Module GroupPolicy
Get-GPO -All | Select-Object DisplayName, Id, GpoStatus, ModificationTime
Get-GPOReport -Name "Имя GPO" -ReportType Html -Path .\gpo-report.html
Get-GPInheritance -Target "OU=Workstations,DC=corp,DC=local" | Select-Object -ExpandProperty GpoLinks
$backup = "D:\GPO-Backup\$(Get-Date -Format 'yyyy-MM-dd-HHmm')"
New-Item -ItemType Directory -Force -Path $backup | Out-Null
Backup-GPO -All -Path $backup -Comment "Перед изменениями"
Restore-GPO -Name "Имя GPO" -Path $backup
gpupdate /force
gpresult /h "$env:TEMP\gpresult.html" /f
```

Политики GPO, AppLocker/SRP и анти-блоатвар — `references/gpo-and-appcontrol.md`
и `app-control/README.md` из workspace. Не включай `DisableStoreApps`, если
одобренные приложения из Store нужны; не блокируй системные процессы
(`svchost.exe`, `lsass.exe`, `spoolsv.exe`, `explorer.exe`, `rundll32.exe`).

### DNS

```powershell
Import-Module DnsServer
Get-DnsServerZone
Get-DnsServerResourceRecord -ZoneName "corp.local" -Name "print01"
Resolve-DnsName "corp.local"
Resolve-DnsName "_ldap._tcp.dc._msdcs.corp.local" -Type SRV
nltest /dsgetdc:corp.local
# Перед правкой зоны — выгрузка (или резервная копия файлов зоны):
dnscmd . /zoneexport corp.local C:\Backup\corp.local.zone.txt
```

Осторожно: изменение/удаление зон и записей — с подтверждением и бэкапом;
не отключай службы `Dnscache`/`DNS`.

### DHCP

```powershell
Import-Module DhcpServer
Get-DhcpServerv4Scope
Get-DhcpServerv4Lease -ScopeId 192.168.1.0
Get-DhcpServerv4Reservation -ScopeId 192.168.1.0
Backup-DhcpServer -ComputerName dhcp01 -Path C:\Backup\DHCP
Restore-DhcpServer -ComputerName dhcp01 -Path C:\Backup\DHCP
```

Перед изменением scope/options/reservations — бэкап; после — проверка выдачи
lease на тестовом клиенте. Не перезапускай DHCP-службу без необходимости.

### Принт-сервер и файловые шары

```powershell
Get-Service Spooler
Get-Printer | Select-Object Name, DriverName, PortName, Shared, Published
Get-PrinterDriver
Get-SmbShare
Get-SmbShareAccess -Name "Share"
Get-SmbMapping
Get-SmbOpenFile
Test-Path "\\files01\Share"
```

Права на шару — через доменные группы + share/NTFS ACL, не через GPO.
Маппинг дисков и принтеры — через GPO Preferences с Item-level targeting; не
храни пароли в Preferences (cpassword из SYSVOL читается). Принтеры — через
Deployed Printers или GPP Printers; при ограничениях Point and Print разреши
только конкретные approved-серверы. Не блокируй `spoolsv.exe`, `printui.dll`,
`rundll32.exe`.

### Диагностика

```powershell
dcdiag /q
repadmin /replsummary
repadmin /showrepl
Get-ADDefaultDomainPasswordPolicy
w32tm /monitor
Get-WinEvent -LogName System -MaxEvents 50 | Where-Object LevelDisplayName -in 'Error','Warning'
```

- Для AppControl-проверки используй
  `Test-AppControlHealth.ps1` из `/root/workspace/ad-admin/app-control/`.
- Репликация/FSMO/службы — `references/diagnostics.md`.

## Чек-лист после изменений

- [ ] План отката и бэкап сделаны до изменения.
- [ ] Изменение применено на пилоте/тестовом OU и проверено.
- [ ] `gpresult`/`Get-GPOReport`/`Get-ADUser`/`nslookup`/`Test-AppControlHealth.ps1`
      подтверждают ожидаемое состояние.
- [ ] Одобренные программы, домен, принтеры и шары работают.
- [ ] В Event Viewer нет новых ошибок, связанных с изменением.
- [ ] Секреты не попали в логи, скрипты и чат.

## Ресурсы

- `references/ad-powershell.md` — команды AD, GPO, DNS, DHCP, шары, принтеры, Hyper-V.
- `references/gpo-and-appcontrol.md` — GPO-политики, AppLocker/SRP, удаление bloatware.
- `references/diagnostics.md` — репликация, FSMO, журналы, типовые сбои.
