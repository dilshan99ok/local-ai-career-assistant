param([switch]$WhatIf)
$script = Join-Path $PSScriptRoot "start_app.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""
$trigger = New-ScheduledTaskTrigger -AtLogOn -RandomDelay (New-TimeSpan -Seconds 30)
$settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
if ($WhatIf) { Write-Output "Task: AI Job Assistant`nTrigger: At log on, delay about 30 seconds`nAction: $($action.Execute) $($action.Arguments)`nRun level: current user, no elevation"; exit 0 }
Register-ScheduledTask -TaskName "AI Job Assistant" -Action $action -Trigger $trigger -Settings $settings -Description "Start the local AI Job Assistant" -Force | Out-Null
Write-Output "Installed Task Scheduler task 'AI Job Assistant'."
