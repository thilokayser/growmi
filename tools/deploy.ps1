# Copies the add-on to a Home Assistant that runs Growmi as a local add-on, then installs the update over SSH.
# Samba login from the environment (HA_SMB_USER, HA_SMB_PASS), never stored here.
# The SSH step needs the "Advanced SSH & Web Terminal" add-on with your public key; without it the script stops after
# copying and you start the update in the add-on store (Check for updates, then Update).
param(
    [string]$HaHost = "192.168.0.42",
    [int]$SshPort = 22,
    [string]$SshUser = "root"
)
$ErrorActionPreference = "Stop"
$share = "\\$HaHost\addons"
$src = Join-Path $PSScriptRoot "..\growmi" | Resolve-Path
$pw = ConvertTo-SecureString $env:HA_SMB_PASS -AsPlainText -Force
$ok = $false
foreach ($u in @($env:HA_SMB_USER, "WORKGROUP\$($env:HA_SMB_USER)", "homeassistant\$($env:HA_SMB_USER)", "$HaHost\$($env:HA_SMB_USER)")) {
    try {
        New-PSDrive -Name HAADD -PSProvider FileSystem -Root $share -Credential (New-Object System.Management.Automation.PSCredential($u, $pw)) -ErrorAction Stop | Out-Null
        "login ok with variant: " + $u.Replace($env:HA_SMB_USER, "<user>")
        $ok = $true; break
    } catch { "login failed with variant " + $u.Replace($env:HA_SMB_USER, "<user>") + ": " + $_.Exception.Message }
}
if (-not $ok) { exit 2 }
try {
    # the folder of the local add-on is the one whose config.yaml has slug: growmi
    $target = Get-ChildItem HAADD:\ -Directory | Where-Object {
        (Test-Path (Join-Path $_.FullName "config.yaml")) -and (Select-String -Path (Join-Path $_.FullName "config.yaml") -Pattern '^slug:\s*growmi\s*$' -Quiet)
    } | Select-Object -First 1
    if (-not $target) { Get-ChildItem HAADD:\ | Select-Object Name; throw "no add-on folder with slug growmi found" }
    "target: $($target.FullName)"
    "before: " + (Select-String -Path (Join-Path $target.FullName "config.yaml") -Pattern '^version:').Line
    robocopy $src $target.FullName /E /XD __pycache__ .pytest_cache /XF *.pyc /NFL /NDL /NJH /NP | Out-Host
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed: $LASTEXITCODE" }
    "after: " + (Select-String -Path (Join-Path $target.FullName "config.yaml") -Pattern '^version:').Line
} finally {
    Remove-PSDrive HAADD
}

# reload the store so the supervisor sees the new version, then update (rebuilds the local add-on)
if (-not (Test-NetConnection $HaHost -Port $SshPort -InformationLevel Quiet -WarningAction SilentlyContinue)) {
    "ssh: port $SshPort closed - start the update in the add-on store"
    exit 0
}
$info = "(ha apps info local_growmi 2>/dev/null || ha addons info local_growmi)"
$remote = "ha store reload >/dev/null && if $info | grep -q '^update_available: true'; then (ha apps update local_growmi 2>/dev/null || ha addons update local_growmi); else echo 'already up to date'; fi && $info | grep -E '^(version|state):'"
# Windows OpenSSH breaks with "Corrupted MAC on input" on the add-on's default cipher; GCM carries its own MAC
ssh -o Ciphers=aes256-gcm@openssh.com -o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new -p $SshPort "$SshUser@$HaHost" $remote
if ($LASTEXITCODE -ne 0) { "ssh: update failed ($LASTEXITCODE) - start it in the add-on store"; exit 3 }
