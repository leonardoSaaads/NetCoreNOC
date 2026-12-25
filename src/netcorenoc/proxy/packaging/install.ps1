<#
  NetCoreNOC proxy - Windows installer (ADR #512).

  In PowerShell, as Administrator - the broker's page gives these lines with everything filled in:
    $env:NETCORENOC_PROXY_TOKEN = 'ncp_...'
    Invoke-WebRequest https://noc.example.com/proxy/install.ps1 -OutFile install-proxy.ps1 -UseBasicParsing
    powershell -ExecutionPolicy Bypass -File .\install-proxy.ps1 -Server https://noc.example.com

  Installs the proxy alone - one file, netcorenoc-proxy.pyz - as the scheduled task
  "NetCoreNOC Proxy", started at boot as SYSTEM and restarted if it stops. The broker's token comes
  from NETCORENOC_PROXY_TOKEN, else it is asked for (not shown, never a parameter). Opens UDP 162
  in Windows Firewall for it, then tests every step to the server.

  Needs: Windows 10 / Server 2016 or newer, Python 3.10 or newer from python.org (for all users).
#>
[CmdletBinding()]
param(
  [string]$Server = "",
  [string]$Listen = "0.0.0.0:162",
  [string]$Sha256 = "",
  [switch]$Uninstall,
  [switch]$Purge
)
$ErrorActionPreference = "Stop"
$Task = "NetCoreNOC Proxy"
$Program = Join-Path $env:ProgramFiles "NetCoreNOC Proxy"
$Data = Join-Path $env:ProgramData "NetCoreNOC Proxy"
$Pyz = Join-Path $Program "netcorenoc-proxy.pyz"
$Conf = Join-Path $Data "proxy.conf"
$Token = Join-Path $Data "proxy.token"

function Say($text) { Write-Host "==> $text" -ForegroundColor Cyan }
function Die($text) { Write-Host "error: $text" -ForegroundColor Red; exit 1 }

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
  ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { Die "run PowerShell as Administrator" }

if ($Uninstall) {
  Say "Stopping and removing the task"
  Stop-ScheduledTask -TaskName $Task -ErrorAction SilentlyContinue
  Unregister-ScheduledTask -TaskName $Task -Confirm:$false -ErrorAction SilentlyContinue
  Remove-NetFirewallRule -DisplayName "NetCoreNOC Proxy (SNMP traps)" -ErrorAction SilentlyContinue
  Remove-Item -Recurse -Force $Program -ErrorAction SilentlyContinue
  if ($Purge) { Remove-Item -Recurse -Force $Data -ErrorAction SilentlyContinue }
  else { Write-Host "Kept $Data (configuration, token, buffer). Remove it with -Purge." }
  exit 0
}

# The token given with the command, checked before anything is downloaded; then gone from here.
$Given = "$env:NETCORENOC_PROXY_TOKEN".Trim()
Remove-Item Env:NETCORENOC_PROXY_TOKEN -ErrorAction SilentlyContinue
function Test-Given {
  if ($Given -notmatch '^ncp_[A-Za-z0-9_-]{16,}$') {
    Die "that is not a broker's token: it starts with ncp_ and is about 47 characters (the broker's page -> New token)"
  }
}
if ($Given) { Test-Given }

$Python = $null
foreach ($candidate in @("py", "python")) {
  $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
  if (-not $cmd) { continue }
  $pyArgs = @(); if ($candidate -eq "py") { $pyArgs = @("-3") }
  $exe = & $cmd.Source @pyArgs -c "import sys; print(sys.executable if sys.version_info >= (3, 10) else '')" 2>$null
  if ($exe) { $Python = $exe.Trim(); break }
}
if (-not $Python) { Die "Python 3.10 or newer is needed: install it from python.org, for all users" }

if (-not $Server -and (Test-Path $Conf)) {
  $Server = (Select-String -Path $Conf -Pattern '^server *= *(.+)$').Matches[0].Groups[1].Value
}
if (-not $Server) { Die "name the appliance: -Server https://noc.example.com" }
# A bare name or address means https://; a bare IPv6 address is bracketed (2001:db8::10).
if ($Server -notmatch '://') {
  if ($Server -notmatch '^\[' -and ($Server.Split(':').Count -gt 2)) { $Server = "https://[$Server]" }
  else { $Server = "https://$Server" }
}
$Server = $Server.TrimEnd("/")
if ($Server -notmatch '^https?://([A-Za-z0-9.-]+|\[[0-9A-Fa-f:.]+\])(:[0-9]{1,5})?(/[A-Za-z0-9._~/-]*)?$') {
  Die "-Server $Server is not a URL of the form https://name[:port] or https://[IPv6]:port"
}
if ($Server -notmatch '^https://' -and $Server -notmatch '^http://(127\.0\.0\.1|localhost|\[::1\])(:[0-9]+)?(/|$)') {
  Die "-Server must be https:// - the token travels with every batch (http:// only for this host)"
}

New-Item -ItemType Directory -Force -Path $Program, $Data, (Join-Path $Data "logs") | Out-Null
$work = Join-Path $env:TEMP ("ncp-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $work | Out-Null
try {
  Say "Downloading the proxy from $Server"
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 -bor [Net.SecurityProtocolType]::Tls13
  Invoke-WebRequest "$Server/proxy/netcorenoc-proxy.pyz" -OutFile "$work\netcorenoc-proxy.pyz" -UseBasicParsing
  Invoke-WebRequest "$Server/proxy/SHA256SUMS" -OutFile "$work\SHA256SUMS" -UseBasicParsing
  $got = (Get-FileHash "$work\netcorenoc-proxy.pyz" -Algorithm SHA256).Hash.ToLower()
  $want = ((Get-Content "$work\SHA256SUMS") -match 'netcorenoc-proxy.pyz$' -split ' ')[0]
  if ($got -ne $want) { Die "the download is damaged (SHA-256 $got, expected $want)" }
  if ($Sha256 -and $got -ne $Sha256.ToLower()) { Die "SHA-256 is $got, not the $Sha256 you gave: do not install it" }
  if ($Sha256) { Say "Verified: SHA-256 $got - the one the broker's page shows" }
  else { Say "Checked: SHA-256 $got" }
  Copy-Item -Force "$work\netcorenoc-proxy.pyz" $Pyz

  if (-not (Test-Path $Conf)) {
    Invoke-WebRequest "$Server/proxy/proxy.conf" -OutFile "$work\proxy.conf" -UseBasicParsing
    (Get-Content "$work\proxy.conf") `
      -replace '^server = .*', "server = $Server" `
      -replace '^listen = .*', "listen = $Listen" `
      -replace '^token_file = .*', "token_file = $Token" `
      -replace '^spool_dir = .*', "spool_dir = $Data\spool" `
      -replace '^log_file = .*', "log_file = $Data\logs\proxy.log" `
      -replace '^status_file = .*', "status_file = $Data\status.json" |
      Set-Content -Encoding UTF8 $Conf
    Say "Wrote $Conf"
  } else { Say "Kept the existing $Conf" }
} finally { Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue }

if (-not $Given -and (-not (Test-Path $Token) -or (Get-Item $Token).Length -eq 0)) {
  Write-Host ""
  Write-Host "Paste the broker's token (NetCoreNOC -> the broker -> Administer -> New token)."
  $secure = Read-Host "It starts with ncp_ and is not shown" -AsSecureString
  $Given = [Runtime.InteropServices.Marshal]::PtrToStringBSTR(
    [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
  Test-Given
}
if ($Given) {
  if (Test-Path $Token) { icacls $Token /grant "*S-1-5-32-544:(F)" | Out-Null }  # a new one replaces it
  Set-Content -NoNewline -Encoding ASCII -Path $Token -Value $Given
  $Given = $null
}
# Only SYSTEM (the task) and Administrators may read the token - by their SIDs, because a Windows
# in another language names them otherwise ("Administradores") and icacls would refuse.
icacls $Token /inheritance:r /grant:r "*S-1-5-18:(R)" "*S-1-5-32-544:(F)" | Out-Null
if ($LASTEXITCODE -ne 0) { Remove-Item -Force $Token; Die "the token could not be protected (icacls failed)" }

if (Get-Service SNMPTRAP -ErrorAction SilentlyContinue | Where-Object Status -eq Running) {
  Write-Host "note: the Windows SNMP Trap service holds UDP 162: Stop-Service SNMPTRAP; Set-Service SNMPTRAP -StartupType Disabled"
}

Say "Registering the task '$Task'"
# -I: isolated - no PYTHONPATH, no user site-packages, nothing from the current directory.
$action = New-ScheduledTaskAction -Execute $Python -Argument "-I `"$Pyz`" --config `"$Conf`" run"
$trigger = New-ScheduledTaskTrigger -AtStartup
$settings = New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
  -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName $Task -Action $action -Trigger $trigger -Settings $settings `
  -User "SYSTEM" -RunLevel Highest -Force | Out-Null
$port = $Listen.Split(":")[-1]
if (-not (Get-NetFirewallRule -DisplayName "NetCoreNOC Proxy (SNMP traps)" -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -DisplayName "NetCoreNOC Proxy (SNMP traps)" -Direction Inbound -Protocol UDP `
    -LocalPort $port -Program $Python -Action Allow | Out-Null
}
Stop-ScheduledTask -TaskName $Task -ErrorAction SilentlyContinue
Start-ScheduledTask -TaskName $Task
Start-Sleep -Seconds 4

Say "Testing every step to the server"
& $Python -I $Pyz --config $Conf test

Write-Host ""
Write-Host "Installed. What next:"
Write-Host "  * NetCoreNOC -> the broker's page: it shows the proxy connected, and the test above."
Write-Host "  * Point the devices' SNMP traps at this host, UDP $port."
Write-Host "  * Status:  & '$Python' -I '$Pyz' --config '$Conf' status"
Write-Host "  * New token:  & '$Python' -I '$Pyz' --config '$Conf' token"
Write-Host "  * Report for the NOC (never contains the token):  & '$Python' -I '$Pyz' --config '$Conf' report > proxy-report.txt"
Write-Host "  * Log:     $Data\logs\proxy.log"
