param(
    [Parameter(Mandatory = $true)][string]$Url,
    [int]$Rounds = 100,
    [int]$DelayMs = 200
)
# Generates mixed traffic against the demo app. Example:
#   .\traffic.ps1 -Url https://demo-app-xxxx.run.app
$paths = "/healthy", "/healthy", "/fault/errors", "/fault/errors", "/fault/crash", "/config"
for ($i = 0; $i -lt $Rounds; $i++) {
    $p = $paths | Get-Random
    try {
        $r = Invoke-WebRequest -Uri "$Url$p" -UseBasicParsing -TimeoutSec 15
        Write-Host "$($r.StatusCode) $p"
    } catch {
        $code = if ($_.Exception.Response) { [int]$_.Exception.Response.StatusCode } else { "ERR" }
        Write-Host "$code $p"
    }
    Start-Sleep -Milliseconds $DelayMs
}
