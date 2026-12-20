# GPO, AppLocker/SRP и удаление лишних приложений

## Где искать настройки в GPMC

- Computer Configuration → Policies → Administrative Templates → Windows
  Components → Store / Cloud Content.
- Computer Configuration → Policies → Windows Settings → Security Settings →
  Application Control Policies → AppLocker.
- Computer Configuration → Policies → Windows Settings → Security Settings →
  Software Restriction Policies.
- Computer Configuration/User Configuration → Policies → Windows Settings →
  Scripts (Startup/Shutdown, Logon/Logoff).
- User Configuration → Policies → Administrative Templates → System →
  Don't run specified Windows applications.
- User Configuration → Preferences → Control Panel Settings → Printers;
  Windows Settings → Drive Maps.

## Безопасные политики против bloatware

| Настройка | Registry | Риск |
|---|---|---|
| Turn off Microsoft consumer experiences | `HKLM\SOFTWARE\Policies\Microsoft\Windows\CloudContent\DisableWindowsConsumerFeatures` = 1 | низкий: не ставит рекомендованные приложения |
| Do not show Windows tips | `HKLM\SOFTWARE\Policies\Microsoft\Windows\CloudContent\DisableSoftLanding` = 1 | низкий |
| Turn off the Store application | `HKLM\SOFTWARE\Policies\Microsoft\WindowsStore\RemoveWindowsStore` = 1 | средний: Store недоступен; уже установленные приложения работают |
| Disable all apps from Microsoft Store | `DisableStoreApps` = 1 | **не использовать** без крайней необходимости: блокирует все Store-приложения |

Для GPO с этими значениями и удаления Appx используй готовые скрипты
`/root/workspace/ad-admin/app-control/` (сначала `-Audit`, затем пилот):

- `New-AppControlGpo.ps1 -DisableStore -LinkTo "OU=Pilot,DC=..."` — GPO;
- `Remove-Bloatware.ps1 -Audit -CsvPath ...` — аудит без изменений;
- `Remove-Bloatware.ps1 -Apply` — Startup script (от SYSTEM) удаляет
  provisioned и all-users пакеты; системные зависимости защищены списком;
- `Test-AppControlHealth.ps1` — проверка DNS/домена/принтера/шары/блокировок.

## AppLocker vs SRP

- **AppLocker** — Windows Enterprise/Education/Server. Коллекции правил:
  Executable, Installer, Script, DLL (DLL лучше не включать без необходимости).
  Базовые allow-правила: `%WINDIR%\*`, `%PROGRAMFILES%\*`,
  `%PROGRAMFILES(X86)%\*`. Всё из `Downloads`/`AppData`/`Temp` без явного
  allow не запускается. Сначала включай **Audit only**, смотри журнал
  `Microsoft-Windows-AppLocker/EXE and DLL`, затем Enforce.
- **SRP** — Windows Pro (где AppLocker недоступен); устаревшая, но рабочая.
  Либо default Disallowed + allow path-правила для Windows/Program Files и
  одобренных папок; либо default Unrestricted + Disallow-правила для
  конкретных приложений. Помни: по умолчанию может не применяться к локальным
  администраторам (проверь Enforcement), не управляет Store/UWP.

**Никогда не блокируй по имени:** `svchost.exe`, `lsass.exe`, `explorer.exe`,
`winlogon.exe`, `services.exe`, `csrss.exe`, `spoolsv.exe`, `rundll32.exe`,
`msiexec.exe`, `cmd.exe`, `powershell.exe` — это ломает Windows/печать/домен.

Одобренные программы с сетевой шары: точечное allow path-правило на
`\\fileserver\Apps\*` (не `\\*\*`, не всю шару с пользовательскими файлами).

## Домен, принтеры, файловые шары

- DNS/AD: системные службы в `%SystemRoot%\System32`; не блокируй их.
- Принтеры: `spoolsv.exe`, `printui`, драйверы под `%WINDIR%`; GPP/Deployed
  Printers; Point and Print Restrictions — только approved print-серверы.
- Шары: SMB/`explorer.exe` не блокируются; права — через группы/ACL; маппинг —
  Drive Maps с Item-level targeting; без паролей в Preferences.
- Проверка после применения — `Test-AppControlHealth.ps1` (DNS, DC,
  Print Spooler, принт-сервер, шара, SMB, события AppLocker).

## Откат

1. Отключить ссылку GPO на OU / удалить GPO, `gpupdate /force`.
2. Восстановить GPO из `Backup-GPO` при необходимости.
3. Вернуть Store-приложение: убрать `RemoveWindowsStore`/добавить пакет из
   Store или установочного носителя.
4. Для AppLocker/SRP — вернуть предыдущую политику (сохрани XML/экспорт до
   изменений) или перевести в Audit/отключить правило, затем `gpupdate /force`.
