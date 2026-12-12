$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (!(Test-Path 'config.json')) { throw 'Configure config.json primero.' }
py -3 -m venv .venv
if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear entorno Python.' }
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'No se instalaron dependencias.' }
$script = Join-Path $PSScriptRoot 'agent.py'
$action = New-ScheduledTaskAction -Execute $python -Argument ('"' + $script + '"') -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Days 3650)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 6) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'Juridica 360' -Action $action -Trigger $trigger -Settings $settings -Description 'Vigilancia Excel y Rama Judicial' -Force | Out-Null
Start-ScheduledTask -TaskName 'Juridica 360'
