# Legacy-утилиты и команды (Windows 2000/2003/XP)

Перед использованием проверь наличие утилиты в конкретной системе:
`dir %SystemRoot%\System32\<tool>` и `<tool> /?`. Набор утилит отличается
между Windows 2000 (Support Tools/Resource Kit) и Windows Server 2003
(Admin Pack/Support Tools). Не обещай наличие того, что не проверено.

## ds* утилиты (Windows Server 2003 Admin Pack; на 2000 — проверь Support Tools)

```bat
:: Поиск
dsquery user -name "Ivanov*"
dsquery user -samid ivanov
dsquery group -name "GG-*"
dsquery computer -name "PC*"
dsquery ou -name "Users"

:: Создать пользователя (параметры проверь через dsadd user /?)
dsadd user "CN=Ivan Ivanov,OU=Test-Users,DC=corp,DC=local" ^
  -samid ivanov -upn ivanov@corp.local -fn Ivan -ln Ivanov ^
  -display "Ivan Ivanov" -pwd * -mustchpwd yes -disabled no

:: Изменить пользователя
dsmod user "CN=Ivan Ivanov,OU=Test-Users,DC=corp,DC=local" -pwd * -mustchpwd yes
dsmod user "CN=Ivan Ivanov,OU=Test-Users,DC=corp,DC=local" -disabled no
dsmod user "CN=Ivan Ivanov,OU=Test-Users,DC=corp,DC=local" -desc "Служебная запись"

:: Группы
dsmod group "CN=GG-IT,OU=Groups,DC=corp,DC=local" -addmbr "CN=Ivan Ivanov,OU=Test-Users,DC=corp,DC=local"
dsmod group "CN=GG-IT,OU=Groups,DC=corp,DC=local" -rmmbr "CN=Ivan Ivanov,OU=Test-Users,DC=corp,DC=local"

:: Переместить/удалить (удаление — только после подтверждения и бэкапа!)
dsmove "CN=Ivan Ivanov,OU=Test-Users,DC=corp,DC=local" -newparent "OU=Archive,DC=corp,DC=local"
dsrm "CN=Ivan Ivanov,OU=Archive,DC=corp,DC=local" -noprompt
```

Проверяй результат через `dsquery user -samid ivanov` или VBScript/ADUC.
Для `-pwd` не подставляй пароль в командную строку (виден в процессах);
используй интерактивный ввод `*`, если утилита его поддерживает, иначе
меняй пароль через ADSI/LDAPS или штатное средство.

## csvde / ldifde (2003+, на 2000 проверь наличие)

```bat
:: Экспорт пользователей в CSV (для бэкапа/аудита)
csvde -f users.csv -r "(objectClass=user)" -l "sAMAccountName,displayName,distinguishedName,userAccountControl"

:: Экспорт в LDIF
ldifde -f users.ldf -r "(objectClass=user)" -l "sAMAccountName,displayName,distinguishedName"

:: Импорт изменений из LDIF (ТОЛЬКО после теста и бэкапа!)
ldifde -i -f changes.ldf -v -j C:\Temp\ldifde.log
```

`csvde` не импортирует пароли; для импорта пользователей предпочтительнее
VBScript/ADSI или LDIF с последующей сменой пароля. Перед импортом проверь
файл на тестовом OU; после — сверь количество и атрибуты.

## netdom (Support Tools)

```bat
netdom query dc
netdom query fsmo        :: если поддерживается версией; иначе проверь netdom /?
netdom resetpwd /s:dc01 /ud:CORP\admin /pd:*   :: запускать на членском сервере/ПК
```

`/pd:*` запрашивает пароль интерактивно (не пиши пароль в команду).
Сброс пароля компьютера — после подтверждения; проверь вход в домен.

## GPO и диагностика

```bat
dcdiag /q
repadmin /replsummary
gpotool                 :: Windows 2000/2003 Support Tools: проверка целостности GPO
gpresult /r             :: проверить наличие (на 2000 может быть в Support Tools)
secedit /analyze /db C:\Temp\sec.sdb
net start spooler
net share
```

- **Windows 2000**: GPMC нет; SYSVOL репликуется через FRS. Не правь файлы
  GPO/SYSVOL вручную без копии; проверяй `gpotool` (если есть) и события FRS.
- **Windows Server 2003+**: GPMC есть (с 2003 SP1/2003 R2 или отдельной
  установкой); выгрузи отчёт (`Get-GPOReport` недоступен без PowerShell —
  используй GPMC «Save Report»), делай бэкап GPO и тестируй на OU.
- `secedit` — только с экспортом текущей политики и проверкой на тесте.

## Бэкап перед изменениями

```bat
:: Windows 2000/2003: System State (AD, SYSVOL, реестр) через ntbackup
ntbackup backup systemstate /j "Before AD change" /f "D:\Backup\sysstate-2026-12-18.bkf"

:: Экспорт объектов и списков
csvde -f users-before.csv -r "(objectClass=user)" -l "sAMAccountName,displayName,distinguishedName"
ldifde -f users-before.ldf -r "(objectClass=user)" -l "sAMAccountName,displayName,distinguishedName"

:: SYSVOL / DNS / DHCP — копия файлов на надёжный носитель
xcopy "C:\Windows\SYSVOL" "D:\Backup\SYSVOL" /E /I /H /K /Y
xcopy "C:\Windows\System32\Dns" "D:\Backup\Dns" /E /I /H /K /Y
xcopy "C:\Windows\System32\dhcp" "D:\Backup\dhcp" /E /I /H /K /Y
```

Остановка DHCP/DNS перед копированием файлов — только в окно обслуживания и
с подтверждения; проверяй, что бэкап восстанавливается в лабе. `ntbackup`
есть на 2000/2003; синтаксис проверь через меню/справку своего билда.

## Файловые шары и права

```bat
net share
net share ShareName=D:\Shares\ShareName /grant:CORP\GG-SHARE-RW,Change /grant:CORP\GG-SHARE-RO,Read
net share ShareName /delete           :: только с подтверждением

cacls D:\Shares\ShareName             :: Windows 2000/2003: просмотр ACL
cacls D:\Shares\ShareName /E /G CORP\GG-SHARE-RW:C   :: изменение — после бэкапа ACL!
```

На 2003/XP может быть `icacls` (если установлен); на 2000 — `cacls`.
Перед изменением ACL сохрани вывод `cacls`/`icacls` в файл. Права — через
доменные группы, не персонально.

## Принтеры

```bat
net start spooler
net stop spooler            :: только с подтверждением и в окно обслуживания
net view \\print01
rundll32 printui.dll,PrintUIEntry /?   :: проверить наличие printui
```

Проверка печати: тестовая страница из MMC «Принтеры и факсы», журнал
System/PrintService; порты SMB/RPC 445/135. Не блокируй `spoolsv.exe`.

## DNS на Windows 2000

```bat
nslookup corp.local
nslookup -type=SRV _ldap._tcp.dc._msdcs.corp.local
dnscmd . /zoneexport corp.local C:\Backup\corp.local.txt   :: если dnscmd доступен
```

Файлы зон лежат в `%SystemRoot%\System32\Dns`; перед правкой — копия файлов
зоны/резервная копия системы. Не меняй зоны на единственном DC без теста.
