param([string]$Python, [string]$Argomenti, [string]$Plugin)
$ErrorActionPreference = 'Stop'
$Argomenti = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($Argomenti))
$azione = New-ScheduledTaskAction -Execute $Python -Argument $Argomenti -WorkingDirectory $Plugin
$quando = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 6am
$opzioni = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew
$utente = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive
Register-ScheduledTask -TaskName 'AgenteImmobiliare-GiroTavolare' -Action $azione -Trigger $quando -Settings $opzioni -Principal $utente
