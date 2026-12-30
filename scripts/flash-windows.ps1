param(
    [string]$FirmwarePath = (Join-Path $PSScriptRoot "firmware.bin")
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $FirmwarePath -PathType Leaf)) {
    Write-Error "Firmware image not found: $FirmwarePath`nPass the merged firmware.bin path as the first argument."
    exit 1
}
$FirmwarePath = (Resolve-Path -LiteralPath $FirmwarePath).Path

$pythonCommand = Get-Command py -ErrorAction SilentlyContinue
$pythonArgs = @("-3")
if (-not $pythonCommand) {
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    $pythonArgs = @()
}
if (-not $pythonCommand) {
    Write-Error 'Python 3 is required. Install Python from python.org, then install esptool with: python -m pip install "esptool<5"'
    exit 1
}
& $pythonCommand.Source @pythonArgs -m esptool version *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Error 'esptool is required. Install it with: python -m pip install "esptool<5"'
    exit 1
}

$ports = @(
    Get-CimInstance -ClassName Win32_PnPEntity |
        Where-Object { $_.Name -match '\((COM\d+)\)' } |
        ForEach-Object {
            if ($_.Name -match '\((COM\d+)\)') {
                $matches[1]
            }
        } |
        Sort-Object -Unique
)
if ($ports.Count -eq 0) {
    Write-Error "No serial ports found. Connect the ESP32-C3 and try again."
    exit 1
}

Write-Host "Available serial ports:"
for ($index = 0; $index -lt $ports.Count; $index++) {
    Write-Host ("  {0}) {1}" -f ($index + 1), $ports[$index])
}

$selection = Read-Host "Select the ESP32-C3 port number"
$portIndex = 0
if (-not [int]::TryParse($selection, [ref]$portIndex) -or
    $portIndex -lt 1 -or $portIndex -gt $ports.Count) {
    Write-Error "Invalid port selection."
    exit 1
}

$port = $ports[$portIndex - 1]
Write-Host "About to flash $FirmwarePath to $port."
if ((Read-Host "Continue? [y/N]") -notmatch '^[Yy]$') {
    Write-Host "Flash cancelled."
    exit 0
}

& $pythonCommand.Source @pythonArgs -m esptool --chip esp32c3 `
    --port $port --baud 460800 write_flash -z 0x0 $FirmwarePath
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
