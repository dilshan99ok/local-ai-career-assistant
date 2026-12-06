$desktop = [Environment]::GetFolderPath("Desktop")
$shortcut = Join-Path $desktop "AI Job Assistant.lnk"
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($shortcut)
$link.TargetPath = "http://127.0.0.1:8765/"
$link.WorkingDirectory = $desktop
$link.Description = "Open AI Job Assistant"
$link.Save()
Write-Output "Created $shortcut"
