---
name: ad-legacy-support
description: "Поддержка Active Directory и Windows Server 2000/2003/XP без PowerShell: VBScript/ADSI, WMI, dsquery/dsmod/dsadd, netdom, csvde/ldifde, GPO-диагностика и безопасные изменения. Используй, когда нужно управлять старым доменом или сервером Windows 2000/2003/XP, где нет командлетов ActiveDirectory PowerShell."
compatibility: "Windows Server 2000/2003, Windows XP; cscript.exe, Support Tools/Admin Pack; без PowerShell и облака"
metadata:
  author: domovoy
  version: "1.0"
  category: B
---

# AD и Windows Server 2000/2003/XP (legacy)

Навык для старых доменов, где **нет PowerShell/модуля ActiveDirectory**.
Для современных Windows Server 2012+ используй навык `windows-server`.

Ключевое ограничение: на Windows 2000 нет PowerShell и командлетов
`Get-ADUser`/`New-ADUser`/`Get-GPO` и т.п. **Не предлагай их** для таких
хостов. Управление — через VBScript/ADSI (`cscript.exe`), WMI, утилиты
Support Tools (`netdom`, `dcdiag`, `repadmin` — проверить наличие), а на
2003+ — `dsquery`/`dsadd`/`dsmod`/`dsrm`, `csvde`/`ldifde`, `ldp.exe`.
Наличие каждой утилиты проверяй (`dir %SystemRoot%\System32\<tool>` или
`<tool> /?`), не обещай то, чего в системе нет.

## Правила безопасности (обязательны)

1. **Сначала факты, читаем.** Сбор версии ОС, домена, ролей, репликации,
   событий — до изменений. Учитывай, что старые DC часто единственные
   (без резервного) и без корзины AD: удаление объекта — почти необратимо.
2. **Сначала тест, потом продакшн.** Любое изменение (создание/удаление
   пользователей/групп, GPO, DNS/DHCP) — сначала в тестовом OU или на
   изолированной лабе/снапшоте ВМ; на продакшн — только после проверки и
   явного подтверждения пользователя.
3. **Явное подтверждение.** Удаление (`dsrm`, `.Delete`, `ldifde` delete),
   отключение учёток, смена паролей, правка GPO/DNS/DHCP/схемы, перезапуск
   служб/DC — только после явного «да». Показывай точный объект и откат.
4. **Бэкап и экспорт до изменений.** Windows 2000/2003: `ntbackup` System
   State (AD, SYSVOL, реестр) + выгрузка объектов (`csvde -f`,
   `ldifde -f`), копия SYSVOL, файлов DNS (`%SystemRoot%\System32\Dns`) и
   DHCP (`%SystemRoot%\System32\dhcp`, остановив службу или штатной
   консолью — проверь версию), экспорт ACL. Без бэкапа — не менять.
5. **Логирование и откат.** Каждое действие пиши в лог (время, кто, объект,
   действие, результат); пароли в лог не пиши. До массовых операций сохраняй
   исходные значения/список объектов для отката.
6. **Минимальные привилегии.** Используй делегированную учётку на OU/группы,
   а не Administrator/Domain Admin, если задача позволяет. Не выполняй
   массовые операции под Domain Admin без необходимости.
7. **Безопасный LDAP.** Для изменения пароля (`IADsUser.SetPassword`) и
   чувствительных операций нужен LDAPS (порт 636, сертификат на DC) или
   защищённый канал; plain `LDAP://` без шифрования пароль не сменит и
   небезопасен. Не передавай пароли аргументами командной строки/в скрипт —
   они видны в списке процессов и файлах; вводи интерактивно/через
   защищённый ввод и не сохраняй. Для проверки LDAP используй `ldp.exe`
   с SSL/636 или signed.
8. **Старые ОС — риск.** Windows 2000/2003/XP без обновлений: изолируй,
   ограничивай сетевой доступ (SMB1, старые TLS/Kerberos), не выставляй в
   интернет, планируй миграцию на поддерживаемые версии. Не устанавливай
   сторонний софт «для удобства» с интернета.

## С чего начать (только чтение)

```bat
:: Версия ОС и сервиспак (2003+; на 2000 WMIC может отсутствовать — см. VBScript/WMI)
wmic os get Caption,Version,BuildNumber
wmic computersystem get Name,Domain,PartOfDomain

:: Домен и контроллеры
nltest /dsgetdc:<domain>        :: если nltest установлен (Support Tools/Resource Kit)
netdom query dc                 :: проверить синтаксис через netdom /? (зависит от версии)
net share
net start

:: Репликация/диагностика (если есть в Support Tools)
dcdiag /q
repadmin /replsummary

:: Учётные записи/группы (2003+ Admin Pack)
dsquery user -name "Ivanov*"
dsquery group -name "GG-*"
dsquery computer -name "PC*"
```

На Windows 2000 вместо `wmic`/`ds*` используй VBScript/ADSI и WMI через
`GetObject("winmgmts:...")` — шаблоны в `references/vbscript-templates.md`.
Проверь, что нужная утилита реально есть: `dir %SystemRoot%\System32\netdom.exe`
и т.д.

## Типовые задачи и инструменты

| Задача | 2000 | 2003+ |
|---|---|---|
| Создать/изменить пользователя | VBScript/ADSI (`Create("user", ...)`, `SetPassword` через LDAPS) | `dsadd user`/`dsmod user` или VBScript |
| Добавить в группу | VBScript/ADSI (`group.Add`) | `dsmod group ... -addmbr` или VBScript |
| Найти пользователя | VBScript/ADO (`ADsDSOObject`) | `dsquery user ...` / VBScript |
| Удалить/переместить | VBScript/ADSI (только с подтверждением) | `dsrm`/`dsmove` (осторожно) |
| Массовый экспорт/импорт | `csvde`/`ldifde`, если доступны; иначе VBScript | `csvde`/`ldifde` |
| Сбросить пароль ПК в домене | `netdom resetpwd` (Support Tools) | `netdom resetpwd` / VBScript |
| GPO | GPMC нет; `gpotool`/`secedit`, копия GPO/SYSVOL | GPMC (2003+), `gpotool`, `gpresult` (проверить наличие) |
| WMI-информация | VBScript WMI (`Win32_OperatingSystem`, `Win32_ComputerSystem`) | `wmic` / VBScript WMI |
| Файловые шары и права | `net share`, `cacls` | `net share`, `cacls`/`icacls` (если есть) |
| Принтеры | `net start spooler`, `printui.dll` (проверить), MMC | `printui.dll`, `net print`, MMC/GPMC |

Подробные команды и шаблоны — `references/legacy-tools.md` и
`references/vbscript-templates.md`.

## Важные ловушки legacy

- **SetPassword в VBScript** требует шифрованного канала (LDAPS 636 с
  валидным сертификатом DC) и прав; иначе «Access denied». Не пытайся обойти
  это plain-LDAP. Не логируй пароль.
- **`wmic product get`** (на 2003) запускает перепроверку MSI и может
  подвесить/перезапустить установщики — не использовать в продакшене.
- **`ntbackup`** и копии SYSVOL/DNS/DHCP — проверяй, что бэкап реально
  читается/восстанавливается в лабе; бэкап без проверки — не бэкап.
- **GPO на 2000** — без GPMC; не правь GPT.ini/файлы GPO вручную без копии и
  понимания; изменения проверяй на тестовом OU/ПК и `gpotool` (если есть).
- **Кодировка VBScript**: для кириллицы сохраняй `.vbs` в UTF-16 LE с BOM
  (cscript поймёт) или используй ANSI-кодовую страницу системы; проверяй
  результат в AD до массового запуска.
- **Домен/лес старые**: проверяй функциональный уровень (`netdom`/`dsquery
  * -limit 0`/свойства домена), не применяй современные схемы и cmdlet'ы.
- **Пароли и учётки**: не храни в скриптах, не печатай в консоль/лог;
  используй интерактивный ввод/защищённый ввод и удаляй временные файлы.

## Чек-лист перед изменением

- [ ] Версия ОС/домена/функциональный уровень и наличие нужных утилит проверены.
- [ ] Сделан и проверен бэкап (System State + экспорт объектов/SYSVOL/DNS/DHCP).
- [ ] Изменение испытано на тестовом OU/лабе; понятен откат.
- [ ] Пользователь явно подтвердил опасную операцию.
- [ ] Логирование включено; пароли не попадают в лог/историю.
- [ ] После изменения — проверка (VBScript-запрос/`dsquery`/MMC/события) и запись
      результата в лог.

## Ресурсы

- `references/vbscript-templates.md` — шаблоны ADSI: создание пользователя,
  группы, смена пароля (LDAPS), добавление в группу, запрос через ADO,
  WMI-информация, логирование.
- `references/legacy-tools.md` — `dsquery`/`dsmod`/`dsadd`, `netdom`, `ntbackup`,
  `gpotool`, `csvde`/`ldifde`, GPO/DNS/DHCP/share-команды и ограничения.
