param([switch]$WhatIf)
if ($WhatIf) { Write-Output "Would remove Task Scheduler task 'AI Job Assistant' for the current user."; exit 0 }
Unregister-ScheduledTask -TaskName "AI Job Assistant" -Confirm:$false -ErrorAction SilentlyContinue
Write-Output "Removed Task Scheduler task 'AI Job Assistant' if it existed."
