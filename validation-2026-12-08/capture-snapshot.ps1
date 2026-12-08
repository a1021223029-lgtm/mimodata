[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^[A-Za-z0-9_.-]+@[A-Za-z0-9.-]+$')]
    [string]$SshHost,

    [Parameter(Mandatory)]
    [ValidatePattern('^/[A-Za-z0-9._/-]+$')]
    [string]$RemoteLogDir,

    [Parameter(Mandatory)]
    [DateTimeOffset]$BatchStartUtc,

    [DateTimeOffset]$CutoffUtc = [DateTimeOffset]::UtcNow,

    [Parameter(Mandatory)]
    [ValidatePattern('^[A-Za-z0-9_-]+$')]
    [string]$Label,

    [ValidatePattern('^[A-Za-z0-9_-]+$')]
    [string]$Agent = 'claude-code',

    [ValidateRange(1, 1000000)]
    [int]$Expected = 1000
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$start = $BatchStartUtc.UtcDateTime.ToString('yyyy-MM-ddTHH:mm:ssZ')
$cutoff = $CutoffUtc.UtcDateTime.ToString('yyyy-MM-ddTHH:mm:ssZ')
$command = 'tr -d "\r" | python3 - {0} --agent {1} --since {2} --until {3} --expected {4}' -f (
    $RemoteLogDir, $Agent, $start, $cutoff, $Expected
)
$source = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'collect_results.py')
$lines = $source | ssh -o BatchMode=yes -o ConnectTimeout=10 -o LogLevel=ERROR $SshHost $command
if ($LASTEXITCODE -ne 0) {
    throw "SSH collector exited with code $LASTEXITCODE"
}
$reportJson = $lines -join [Environment]::NewLine
$report = $reportJson | ConvertFrom-Json
if ($report.summary.recorded_completed -ne $report.trials.Count) {
    throw 'The reported and actual number of completed trials differ.'
}

$directory = Join-Path $PSScriptRoot 'snapshots'
New-Item -ItemType Directory -Path $directory -Force | Out-Null
$summaryPath = Join-Path $directory "summary-$Label.json"
$archivePath = Join-Path $directory "results-$Label.zip"
$scratch = Join-Path ([IO.Path]::GetTempPath()) "mimodata-snapshot-$([Guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $scratch | Out-Null
$details = Join-Path $scratch 'results.json'
$archive = Join-Path $scratch 'results.zip'
$utf8 = [Text.UTF8Encoding]::new($false)
try {
    [IO.File]::WriteAllText($details, $reportJson + [Environment]::NewLine, $utf8)
    Compress-Archive -LiteralPath $details -DestinationPath $archive
    Move-Item -LiteralPath $archive -Destination $archivePath -Force
    $report.summary.started_at_utc = ([DateTimeOffset]$report.summary.started_at_utc).ToUniversalTime().ToString("o")
    $report.summary.cutoff_utc = ([DateTimeOffset]$report.summary.cutoff_utc).ToUniversalTime().ToString("o")
    $summaryJson = $report.summary | ConvertTo-Json -Depth 8
    [IO.File]::WriteAllText($summaryPath, $summaryJson + [Environment]::NewLine, $utf8)
    $summaryJson
} finally {
    if (Test-Path -LiteralPath $details) {
        Remove-Item -LiteralPath $details
    }
    if (Test-Path -LiteralPath $archive) {
        Remove-Item -LiteralPath $archive
    }
    Remove-Item -LiteralPath $scratch
}
