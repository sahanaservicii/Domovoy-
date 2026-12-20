# VBScript / ADSI шаблоны для Windows 2000/2003

Запуск: `cscript //nologo script.vbs` из консоли (не двойным кликом).
Кириллицу сохраняй в UTF-16 LE с BOM (или ANSI-кодировке системы). Всегда
делай резервную копию/экспорт перед изменением и запускай сначала на тестовом
OU. Пароли не храни в скрипте и не печатай в лог.

## Общий каркас с логированием и проверкой ошибок

```vbscript
Option Explicit
On Error Resume Next

Dim fso, logFile
Set fso = CreateObject("Scripting.FileSystemObject")

Sub LogLine(msg)
    Dim ts
    Set ts = fso.OpenTextFile("C:\Temp\ad-change.log", 8, True)
    ts.WriteLine Now & " " & msg
    ts.Close
End Sub

Function CheckErr(where)
    If Err.Number <> 0 Then
        WScript.Echo "ERROR [" & where & "]: " & Err.Number & " " & Err.Description
        LogLine "ERROR [" & where & "]: " & Err.Number & " " & Err.Description
        WScript.Quit 1
    End If
End Function
```

## Найти пользователя (ADO/ADsDSOObject)

```vbscript
Option Explicit
On Error Resume Next

Dim conn, cmd, rs, filter, ldapBase
ldapBase = "<LDAP://DC=corp,DC=local>"
filter = "(&(objectCategory=person)(objectClass=user)(sAMAccountName=ivanov))"

Set conn = CreateObject("ADODB.Connection")
conn.Provider = "ADsDSOObject"
conn.Open "Active Directory Provider"
If Err.Number <> 0 Then WScript.Echo "Connect error: " & Err.Description : WScript.Quit 1

Set cmd = CreateObject("ADODB.Command")
Set cmd.ActiveConnection = conn
cmd.CommandText = ldapBase & ";" & filter & ";sAMAccountName,displayName,distinguishedName,userAccountControl;subtree"
Set rs = cmd.Execute

Do Until rs.EOF
    WScript.Echo rs.Fields("sAMAccountName") & " | " & rs.Fields("displayName") & " | " & rs.Fields("distinguishedName")
    rs.MoveNext
Loop
```

Для LDAPS-запроса при необходимости используй `LDAP://dc.corp.local:636/...`
в базе (сертификат DC должен быть доверенным на машине запуска).

## Создать пользователя (ADSI)

```vbscript
Option Explicit
On Error Resume Next

Dim ou, user, dn, tempPwd
dn = "OU=Test-Users,DC=corp,DC=local"
Set ou = GetObject("LDAP://" & dn)
If Err.Number <> 0 Then WScript.Echo "OU error: " & Err.Description : WScript.Quit 1

Set user = ou.Create("user", "CN=Ivan Ivanov")
If Err.Number <> 0 Then WScript.Echo "Create error: " & Err.Description : WScript.Quit 1

user.Put "sAMAccountName", "ivanov"
user.Put "userPrincipalName", "ivanov@corp.local"
user.Put "givenName", "Ivan"
user.Put "sn", "Ivanov"
user.Put "displayName", "Ivan Ivanov"
user.SetInfo
If Err.Number <> 0 Then WScript.Echo "SetInfo error: " & Err.Description : WScript.Quit 1

' Пароль задавать только по LDAPS (636) с валидным сертификатом DC!
' В интерактивном режиме получи пароль безопасно; НЕ хардкодь его в скрипте.
tempPwd = InputBox("Временный пароль для ivanov:")
If tempPwd = "" Then WScript.Echo "Отменено" : WScript.Quit 1

' Для LDAPS открой объект по 636 (нужен сертификат DC):
' Set user = GetObject("LDAP://dc.corp.local:636/" & user.ADsPath без LDAP://...)
' Упрощённый вариант — запускать с DC, где настроен LDAPS, и использовать
' объект, полученный по LDAP://<dc>:636/CN=Ivan Ivanov,OU=Test-Users,...
' Ниже — SetPassword на текущем объекте; без SSL вернёт ошибку.
user.SetPassword tempPwd
If Err.Number <> 0 Then
    WScript.Echo "SetPassword error: " & Err.Description & " (нужен LDAPS/636 и права)"
    WScript.Quit 1
End If
user.Put "pwdLastSet", 0          ' сменить пароль при следующем входе
user.Put "userAccountControl", 512 ' 512 = enabled; 514 = disabled
user.SetInfo
If Err.Number <> 0 Then WScript.Echo "Final SetInfo error: " & Err.Description : WScript.Quit 1

WScript.Echo "OK: " & user.ADsPath
```

Примечания:
- На Windows 2000/2003 `SetPassword` по незащищённому LDAP обычно
  отклоняется. Установи сертификат на DC и используй `LDAP://<dc>:636/...`
  либо меняй пароль штатным `net user ivanov * /domain` (проверь
  поддерживаемость в конкретной среде), затем выставляй `pwdLastSet=0`.
- Не запускай массово без теста; проверь логин/атрибуты в ADUC или
  VBScript-запросом.

## Добавить пользователя в группу

```vbscript
Option Explicit
On Error Resume Next

Dim grp, userDn
userDn = "CN=Ivan Ivanov,OU=Users,DC=corp,DC=local"
Set grp = GetObject("LDAP://CN=GG-IT,OU=Groups,DC=corp,DC=local")
If Err.Number <> 0 Then WScript.Echo "Group error: " & Err.Description : WScript.Quit 1

grp.Add "LDAP://" & userDn
If Err.Number <> 0 Then WScript.Echo "Add error: " & Err.Description : WScript.Quit 1
WScript.Echo "OK: added"
```

Удаление из группы: `grp.Remove "LDAP://" & userDn` — только после явного
подтверждения и фиксации состава группы до изменения.

## Создать группу

```vbscript
Option Explicit
On Error Resume Next
Dim ou, grp
Set ou = GetObject("LDAP://OU=Groups,DC=corp,DC=local")
Set grp = ou.Create("group", "CN=GG-Project-Alpha")
grp.Put "sAMAccountName", "GG-Project-Alpha"
grp.Put "groupType", 2147483650  ' 0x80000002: global security (проверь тип!)
grp.Put "description", "Доступ к проекту Alpha"
grp.SetInfo
If Err.Number <> 0 Then WScript.Echo "Error: " & Err.Description : WScript.Quit 1
WScript.Echo "OK: " & grp.ADsPath
```

`groupType`:
- глобальная безопасность: `-2147483646` (0x80000002 как signed) или
  `2147483650` (unsigned);
- доменная локальная безопасность: `-2147483644` / `2147483652`;
- универсальная безопасность: `-2147483640` / `2147483656`.
Лучше создавать группу в ADUC/на 2003 и проверять `groupType`, чтобы не
ошибиться со знаком/типом.

## Сменить пароль и разблокировать (ADSI)

```vbscript
' Требует LDAPS/636 и прав. Не логируй пароль!
Dim u
Set u = GetObject("LDAP://dc.corp.local:636/CN=Ivan Ivanov,OU=Users,DC=corp,DC=local")
u.SetPassword newPwd
If Err.Number = 0 Then
    u.Put "pwdLastSet", 0
    u.SetInfo
    ' Разблокировка: lockoutTime = 0
    u.Put "lockoutTime", 0
    u.SetInfo
End If
```

## WMI на Windows 2000 (без wmic)

```vbscript
Option Explicit
On Error Resume Next
Dim svc, col, os
Set svc = GetObject("winmgmts:{impersonationLevel=impersonate}!\\localhost\root\cimv2")
Set col = svc.ExecQuery("SELECT Caption, Version, BuildNumber FROM Win32_OperatingSystem")
For Each os In col
    WScript.Echo "OS: " & os.Caption & " " & os.Version & " build " & os.BuildNumber
Next

Dim cs, col2
Set col2 = svc.ExecQuery("SELECT Name, Domain, PartOfDomain FROM Win32_ComputerSystem")
For Each cs In col2
    WScript.Echo "Computer: " & cs.Name & " domain: " & cs.Domain
Next
```

На 2003 можно использовать `wmic os get Caption,Version,BuildNumber` и
`wmic computersystem get Name,Domain`; `wmic product get` не используй
(запускает перепроверку MSI).

## Удаление объекта (только после подтверждения и бэкапа)

```vbscript
' ОПАСНО: без корзины AD восстановление невозможно.
' Сначала сохрани объект (csvde/ldifde или атрибуты в лог).
Dim parent, nameToDelete
Set parent = GetObject("LDAP://OU=Test-Users,DC=corp,DC=local")
parent.Delete "user", "CN=Ivan Ivanov"
If Err.Number <> 0 Then WScript.Echo "Delete error: " & Err.Description
```
