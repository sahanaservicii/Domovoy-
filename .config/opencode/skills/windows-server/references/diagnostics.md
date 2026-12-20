# Диагностика Windows Server / AD

## Домен и контроллеры

```powershell
Get-ADDomain | Select-Object Name, DNSRoot, DomainMode, PDCEmulator, RIDMaster, InfrastructureMaster
Get-ADForest | Select-Object Name, ForestMode, SchemaMaster, DomainNamingMaster, GlobalCatalogs
Get-ADDomainController -Filter * | Select-Object Name, Site, IPv4Address, IsGlobalCatalog, IsReadOnly, OperatingSystem
Get-ADDefaultDomainPasswordPolicy
Get-ADFineGrainedPasswordPolicy -Filter *
Get-ADTrust -Filter *
```

## Репликация и DNS

```powershell
dcdiag /q
repadmin /replsummary
repadmin /showrepl
repadmin /syncall /AdeP        # только осознанно, меняет репликацию
w32tm /monitor
w32tm /query /status
Resolve-DnsName "corp.local"
Resolve-DnsName "_ldap._tcp.dc._msdcs.corp.local" -Type SRV
nltest /dsgetdc:corp.local
nltest /sc_query:corp.local
```

Типовые причины: неверный DNS на клиенте/DC (DNS должен указывать на DC),
рассинхрон времени (>5 мин ломает Kerberos), недоступность 389/636/88/445/135,
остановленная служба, переполнение журналов/диска.

## Журналы

```powershell
Get-WinEvent -LogName System -MaxEvents 100 | Where-Object LevelDisplayName -in 'Error','Warning' |
  Select-Object TimeCreated, ProviderName, Id, LevelDisplayName, Message
Get-WinEvent -LogName 'Directory Service' -MaxEvents 50 | Select-Object TimeCreated, Id, Message
Get-WinEvent -LogName 'Microsoft-Windows-AppLocker/EXE and DLL' -MaxEvents 50 -ErrorAction SilentlyContinue
Get-WinEvent -LogName 'Microsoft-Windows-PrintService/Admin' -MaxEvents 50 -ErrorAction SilentlyContinue
```

Ищите события: Kerberos (4768/4771/4776 в Security), Netlogon (5719), DNS
Client (1014), GroupPolicy (1058/1030), AppLocker (8002/8004/8006/8007 или
события Audit), PrintService (ошибки драйверов/портов).

## Быстрые проверки сервисов

```powershell
Get-Service Spooler, Dnscache, LanmanServer, LanmanWorkstation, Netlogon, W32Time, ADWS
Test-NetConnection dc01.corp.local -Port 389
Test-NetConnection dc01.corp.local -Port 636
Test-NetConnection print01.corp.local -Port 445
Test-Path "\\files01\Share"
```

## AppControl / GPO

```powershell
gpresult /r
gpresult /h "$env:TEMP\gpresult.html" /f
reg query "HKLM\SOFTWARE\Policies\Microsoft\Windows\CloudContent"
reg query "HKLM\SOFTWARE\Policies\Microsoft\WindowsStore"
Get-Content C:\ProgramData\AppControl\Remove-Bloatware.log -Tail 50
```

## Принципы разбора

1. Собери факты (события, службы, порты, DNS, время) — не угадывай.
2. Сравни с эталоном/рабочим контроллером; сузь слой (DNS → Kerberos → AD →
   GPO → приложение).
3. Одно безопасное действие — одна проверка; изменения на DC/сети — после
   подтверждения и бэкапа.
