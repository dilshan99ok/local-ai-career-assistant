param(
  [Parameter(Mandatory=$true)][string]$DatabasePath,
  [Parameter(Mandatory=$true)][string]$BackupDirectory,
  [int]$Keep = 10,
  [int]$SkipHours = 12
)
$ErrorActionPreference = "Stop"
$rawBackupDirectory = $BackupDirectory
if ([string]::IsNullOrWhiteSpace($rawBackupDirectory) -or $rawBackupDirectory -match '(^|[\\/])\.\.([\\/]|$)') { throw "Rejected backup folder: it must be the direct backups folder beside the database." }
$database = [IO.Path]::GetFullPath($DatabasePath)
$folder = [IO.Path]::GetFullPath($BackupDirectory)
if (-not (Test-Path -LiteralPath $database -PathType Leaf)) { throw "Database file does not exist: $database" }
$databaseDirectory = [IO.Path]::GetDirectoryName($database)
$expectedFolder = [IO.Path]::Combine($databaseDirectory, "backups")
if (-not [StringComparer]::OrdinalIgnoreCase.Equals($folder, $expectedFolder)) { throw "Rejected backup folder: use the backups folder directly beside the database." }
if (Test-Path -LiteralPath $folder) {
  $folderItem = Get-Item -LiteralPath $folder -Force
  if (-not $folderItem.PSIsContainer -or (($folderItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0)) { throw "Rejected backup folder: it must be a real local backups directory." }
} else {
  New-Item -ItemType Directory -Path $folder | Out-Null
}
$folderPrefix = $folder.TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
$pattern = '^development_\d{8}_\d{4}\.db$'
$existing = @(Get-ChildItem -LiteralPath $folder -File | Where-Object { $_.Name -match $pattern } | Sort-Object LastWriteTime -Descending)
if ($existing.Count -gt 0 -and ((Get-Date) - $existing[0].LastWriteTime).TotalHours -lt $SkipHours) { Write-Output "Skipped backup: newest matching backup is under $SkipHours hours old."; exit 0 }
$stamp = Get-Date -Format "yyyyMMdd_HHmm"
$target = Join-Path $folder "development_$stamp.db"
Copy-Item -LiteralPath $database -Destination $target -Force
foreach ($suffix in @('-wal', '-shm')) {
  $sidecar = "$database$suffix"
  if (Test-Path -LiteralPath $sidecar -PathType Leaf) { Copy-Item -LiteralPath $sidecar -Destination "$target$suffix" -Force }
}
$backups = @(Get-ChildItem -LiteralPath $folder -File | Where-Object { $_.Name -match $pattern } | Sort-Object LastWriteTime -Descending)
if ($backups.Count -gt $Keep) {
  foreach ($old in $backups | Select-Object -Skip $Keep) {
    $resolved = [IO.Path]::GetFullPath($old.FullName)
    if ($resolved -notlike "$folderPrefix*" -or (($old.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0)) { Write-Warning "Skipped unsafe backup path: $resolved"; continue }
    Remove-Item -LiteralPath $resolved -Force
    foreach ($suffix in @('-wal', '-shm')) {
      $sidecar = "$resolved$suffix"
      if (Test-Path -LiteralPath $sidecar -PathType Leaf) {
        $sidecarItem = Get-Item -LiteralPath $sidecar -Force
        $sidecarResolved = [IO.Path]::GetFullPath($sidecarItem.FullName)
        if (($sidecarResolved -like "$folderPrefix*") -and (($sidecarItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -eq 0)) { Remove-Item -LiteralPath $sidecarResolved -Force } else { Write-Warning "Skipped unsafe sidecar path: $sidecarResolved" }
      }
    }
  }
}
Write-Output "Backup created: $target"
