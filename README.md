# RPPT CB Radio Channel Switcher (I forgot why i named it RPPT ngl)

Remote channel selector for most CB radios controlled via a pc app for Windows or Linux.

```
Windows/Linux app >>> CB channel selection
```


## Wiring

| ESP32-C3        | Relay board   | Notes                              |
|-----------------|---------------|------------------------------------|
| GPIO 4          | IN1           | Channel DOWN                       |
| GPIO 5          | IN2           | Channel UP                         |
| 5V / VIN        | VCC           | (use 5 V pin; GPIOs are fine for optos) |
| GND             | GND           | Common ground              |


## Desktop app

**Linux:**

If you get *permission denied* on `/dev/ttyACM0`:

```bash
sudo usermod -aG dialout $USER # then log out and back in
```

## Serial protocol

| PC → ESP  | ESP → PC      | Meaning                              |
|-----------|---------------|--------------------------------------|
| `DOWN\n`  | `OK DOWN`     | Relay 1 (GPIO4) clicked |
| `UP\n`    | `OK UP`       | Relay 2 (GPIO5) clicked |
| `PING\n`  | `PONG RPPT`   | ID check                       |
| (on boot) | `RPPT READY`  | Banner                               |

## Settings storage

- Linux: `~/.config/RPPT/settings.json`
- Windows: `%APPDATA%\RPPT\settings.json`

## Flash a prebuilt image


You only need to Install Python 3 and esptool.


```bash
python3 -m pip install "esptool<5"
./scripts/flash-linux.sh /path/to/firmware.bin
```

On Windows, install esptool with `python -m pip install "esptool<5"`, then run
PowerShell from the project folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\flash-windows.ps1 .\firmware.bin
```


+ hold BOOT while connecting to USB.
