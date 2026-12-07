param(
  [Parameter(Mandatory=$true)][string]$DatabasePath,
  [Parameter(Mandatory=$true)][string]$BackupDirectory,
  [int]$Keep = 10,
  [int]$SkipHours = 12
)
$ErrorActionPreference = "Stop"
$database = [IO.Path]::GetFullPath($DatabasePath)
$folder = [IO.Path]::GetFullPath($BackupDirectory)
$parent = [IO.Path]::GetDirectoryName($folder)
if ([string]::IsNullOrWhiteSpace($parent) -or $folder -eq [IO.Path]::GetPathRoot($folder)) { throw "Unsafe backup folder path: $folder" }
if (-not (Test-Path -LiteralPath $database -PathType Leaf)) { throw "Database file does not exist: $database" }
New-Item -ItemType Directory -Force -Path $folder | Out-Null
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
    if ($resolved -notlike "$folder\*") { Write-Warning "Skipped unsafe backup path: $resolved"; continue }
    Remove-Item -LiteralPath $resolved -Force
    foreach ($suffix in @('-wal', '-shm')) {
      $sidecar = "$resolved$suffix"
      if (Test-Path -LiteralPath $sidecar -PathType Leaf) { Remove-Item -LiteralPath $sidecar -Force }
    }
  }
}
Write-Output "Backup created: $target"
