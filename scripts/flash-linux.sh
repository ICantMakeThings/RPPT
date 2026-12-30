#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
firmware="${1:-"$script_dir/firmware.bin"}"

if [[ ! -f "$firmware" ]]; then
    echo "Firmware image not found: $firmware" >&2
    echo "Pass the merged firmware.bin path as the first argument." >&2
    exit 1
fi

if ! command -v python3 >/dev/null 2>&1 ||
   ! python3 -m esptool version >/dev/null 2>&1; then
    echo "Python 3 and esptool are required. Install esptool with:" >&2
    echo '  python3 -m pip install "esptool<5"' >&2
    exit 1
fi

ports=()
for port in /dev/ttyACM* /dev/ttyUSB*; do
    [[ -e "$port" ]] && ports+=("$port")
done

if (( ${#ports[@]} == 0 )); then
    echo "No serial ports found. Connect the ESP32-C3 and try again." >&2
    exit 1
fi

echo "Available serial ports:"
for index in "${!ports[@]}"; do
    printf '  %d) %s\n' "$((index + 1))" "${ports[$index]}"
done

read -r -p "Select the ESP32-C3 port number: " selection
if [[ ! "$selection" =~ ^[0-9]+$ ]] ||
   (( selection < 1 || selection > ${#ports[@]} )); then
    echo "Invalid port selection." >&2
    exit 1
fi

port="${ports[$((selection - 1))]}"
printf 'About to flash %s to %s.\n' "$firmware" "$port"
read -r -p "Continue? [y/N] " confirmation
if [[ ! "$confirmation" =~ ^[Yy]$ ]]; then
    echo "Flash cancelled."
    exit 0
fi

python3 -m esptool --chip esp32c3 --port "$port" --baud 460800 \
    write_flash -z 0x0 "$firmware"
