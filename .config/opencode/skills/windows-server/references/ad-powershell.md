# Active Directory PowerShell, DNS, DHCP, печать, шары, Hyper-V

Все команды — Windows PowerShell 5.1+ с RSAT (`ActiveDirectory`, `GroupPolicy`,
`DnsServer`, `DhcpServer`, `SmbShare`, `PrintManagement`, `Hyper-V`). Запуск
на машине в домене с делегированными правами; изменения — после бэкапа и
подтверждения.

## Пользователи и группы

```powershell
# Создать пользователя с временным паролем
$pwd = Read-Host -AsSecureString 'Временный пароль'
New-ADUser -Name "Иван Иванов" -SamAccountName ivanov -UserPrincipalName ivanov@corp.local `
  -GivenName "Иван" -Surname "Иванов" -DisplayName "Иван Иванов" `
  -Path "OU=Users,DC=corp,DC=local" -AccountPassword $pwd `
  -Enabled $true -ChangePasswordAtLogon $true

# Переместить в другой OU
Move-ADObject -Identity (Get-ADUser ivanov).DistinguishedName -TargetPath "OU=Archive,DC=corp,DC=local"

# Группы пользователя (рекурсивно) и состав группы
Get-ADPrincipalGroupMembership ivanov | Get-ADGroup | Select-Object Name, GroupScope, GroupCategory
Get-ADGroupMember "GG-IT" -Recursive | Select-Object SamAccountName, Name, objectClass

# Добавить/убрать
Add-ADGroupMember -Identity "GG-IT" -Members ivanov
Remove-ADGroupMember -Identity "GG-IT" -Members ivanov -Confirm:$false

# Создать группу
New-ADGroup -Name "GG-Project-Alpha" -SamAccountName "GG-Project-Alpha" `
  -GroupScope Global -GroupCategory Security `
  -Path "OU=Groups,DC=corp,DC=local" -Description "Доступ к проекту"

# Найти неактивных/заблокированных/с истекающим паролем
Search-ADAccount -LockedOut | Select-Object SamAccountName, DisplayName, LastLogonDate
Get-ADUser -Filter { Enabled -eq $true } -Properties LastLogonDate |
  Where-Object { -not $_.LastLogonDate -or $_.LastLogonDate -lt (Get-Date).AddDays(-90) } |
  Select-Object SamAccountName, LastLogonDate
```

Сброс пароля и разблокировка:

```powershell
Unlock-ADAccount -Identity ivanov
Set-ADAccountPassword -Identity ivanov -Reset -NewPassword (Read-Host -AsSecureString 'Новый пароль')
Set-ADUser -Identity ivanov -ChangePasswordAtLogon $true
```

Удаление — только после явного подтверждения и бэкапа/выгрузки:

```powershell
Get-ADUser ivanov -Properties * | Select-Object * | Export-Csv .\ivanov-backup.csv -NoTypeInformation -Encoding UTF8
Remove-ADUser -Identity ivanov -Confirm:$false
```

Восстановление из корзины AD (если включена):

```powershell
Get-ADObject -Filter "isDeleted -eq `$true -and ObjectClass -eq 'user' -and Name -like '*ivanov*'" `
  -IncludeDeletedObjects -Properties LastKnownParent, whenChanged | Select-Object Name, whenChanged, LastKnownParent
Restore-ADObject -Identity "<DistinguishedName>"
```

Массовые операции — только из CSV с предварительным прогоном на 1–2 строках,
логированием и возможностью отката (сохранить исходные значения до изменения).

## Компьютеры

```powershell
Get-ADComputer -Filter "Name -like '*PC*'" -Properties Enabled, OperatingSystem, LastLogonDate |
  Select-Object Name, Enabled, OperatingSystem, LastLogonDate
Get-ADComputer -Filter { Enabled -eq $true } -Properties LastLogonDate |
  Where-Object { -not $_.LastLogonDate -or $_.LastLogonDate -lt (Get-Date).AddDays(-120) } |
  Select-Object Name, LastLogonDate
Disable-ADAccount -Identity "PC-001$"
Enable-ADAccount -Identity "PC-001$"
```

## GPO

```powershell
Import-Module GroupPolicy
Get-GPO -All | Sort-Object DisplayName | Select-Object DisplayName, Id, GpoStatus, ModificationTime
Get-GPOReport -Name "Имя" -ReportType Html -Path .\gpo.html
Get-GPOReport -All -ReportType Xml -Path .\all-gpos.xml
Get-GPInheritance -Target "OU=Workstations,DC=corp,DC=local" | Select-Object -ExpandProperty GpoLinks
Get-GPInheritance -Target "OU=Workstations,DC=corp,DC=local" | Select-Object -ExpandProperty InheritedGpoLinks
Backup-GPO -All -Path "D:\GPO-Backup\$(Get-Date -Format 'yyyy-MM-dd-HHmm')" -Comment "Backup"
Restore-GPO -Name "Имя" -Path "D:\GPO-Backup\..."
New-GPLink -Name "Имя" -Target "OU=Workstations,DC=corp,DC=local" -LinkEnabled Yes
Remove-GPLink -Name "Имя" -Target "OU=Workstations,DC=corp,DC=local" -Confirm:$false
Invoke-GPUpdate -Computer PC-001 -Force -RandomDelayInMinutes 0
```

Внимание: `Get-GPOReport -All -ReportType Xml` может быть тяжёлым на большом
домене; выполняй в окно обслуживания или используй отчёты по одной GPO.

## DNS

```powershell
Import-Module DnsServer
Get-DnsServerZone
Get-DnsServerResourceRecord -ZoneName "corp.local" -RRType A
Get-DnsServerResourceRecord -ZoneName "corp.local" -Name "print01"
Get-DnsServerForwarder
Resolve-DnsName "corp.local"
Resolve-DnsName "_ldap._tcp.dc._msdcs.corp.local" -Type SRV
# Бэкап/экспорт зоны (пример для 2003+ / 2012+):
dnscmd . /zoneexport corp.local C:\Backup\corp.local.txt
# Импорт/восстановление — только по инструкции, после проверки зоны на тесте
```

Правка записей (`Add-DnsServerResourceRecordA`, `Remove-DnsServerResourceRecord`,
`Set-DnsServerForwarder`) — с подтверждением, бэкапом зоны и проверкой
`Resolve-DnsName`/`nslookup` с клиента. Не отключай `Dnscache` на клиентах и
службу `DNS` на контроллерах.

## DHCP

```powershell
Import-Module DhcpServer
Get-DhcpServerv4Scope
Get-DhcpServerv4OptionValue -ScopeId 192.168.1.0
Get-DhcpServerv4Reservation -ScopeId 192.168.1.0
Get-DhcpServerv4Lease -ScopeId 192.168.1.0
Backup-DhcpServer -ComputerName dhcp01 -Path C:\Backup\DHCP-$(Get-Date -Format 'yyyyMMdd-HHmm')
Restore-DhcpServer -ComputerName dhcp01 -Path C:\Backup\DHCP-...
```

Перед правкой scope/options/reservations — `Backup-DhcpServer`; после —
проверить выдачу lease на тестовом клиенте и EVENT LOG DHCP. Не поднимай
конфликтующие scope.

## Файловые шары

```powershell
Get-SmbShare
Get-SmbShareAccess -Name "Share"
Get-SmbMapping
Get-SmbOpenFile
Grant-SmbShareAccess -Name "Share" -AccountName "CORP\GG-FS-Share-RW" -AccessRight Change -Force
Revoke-SmbShareAccess -Name "Share" -AccountName "CORP\GG-FS-Share-RW" -Force
Get-Acl "D:\Shares\Share" | Format-List
```

Права: NTFS + share, через доменные группы; изменения ACL — только после
выгрузки текущего ACL (`Get-Acl ... | Export-Clixml`) и подтверждения.
GPO Preferences Drive Maps — для маппинга, не для выдачи прав. Никогда не
сохраняй credentials в GPO Preferences (`cpassword`).

## Принт-сервер

```powershell
Get-Service Spooler
Get-Printer | Format-Table Name, DriverName, PortName, Shared, Published -AutoSize
Get-PrinterDriver
Get-PrintConfiguration -PrinterName "Printer1"
Get-PrinterPort
Restart-Service Spooler    # только при необходимости и с подтверждением
```

Развёртывание клиентам: GPO Deployed Printers (Computer Configuration) или
GPP Printers (User/Computer Preferences, Item-level targeting). При
ограничениях Point and Print — разрешить конкретные approved print-серверы
(FQDN). Диагностика: TCP 445/135 до принт-сервера, журнал
`Microsoft-Windows-PrintService/Admin`, `Get-Printer` на клиенте.

## Hyper-V

```powershell
Get-VM
Get-VMSnapshot -VMName "VM1"
Checkpoint-VM -Name "VM1" -SnapshotName "before-change-$(Get-Date -Format 'yyyyMMdd-HHmm')"
Get-VMNetworkAdapter -VMName "VM1"
Get-VHD -VMId (Get-VM "VM1").Id
```

Checkpoint — не замена бэкапу; перед изменением конфигурации/дисков — экспорт
или резервная копия ВМ. Не удаляй checkpoint без подтверждения (merge дисков
необратим без бэкапа). Изменения сети/коммутаторов — на тестовой ВМ.

## Экспорт/бэкап перед изменениями

| Что | Команда |
|---|---|
| GPO | `Backup-GPO -All -Path $dir` |
| Пользователи/группы | `Get-ADUser/Get-ADGroup ... | Export-Csv` |
| DNS | `dnscmd . /zoneexport <zone> <file>` (или копия файлов зоны) |
| DHCP | `Backup-DhcpServer -ComputerName <srv> -Path <dir>` |
| Share ACL | `Get-Acl <path> | Export-Clixml <file>` + `Get-SmbShareAccess` |
| Hyper-V | `Checkpoint-VM` + экспорт ВМ / бэкап |
