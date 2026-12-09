# Web interface

Owner: Helin Ülgay

The responsive sorting screen is served by `app/server.py`. The phone opens it in its browser; the app's Python dependencies are listed in `app/requirements.txt`.

Batuhan's web demo is the starting point.

## 1. User screen (phone or tablet at the front of the bin)

| State | Screen |
|---|---|
| Waiting | "Put your waste in" |
| Analyzing | "Analyzing..." |
| Result | "Plastic (82%) → bin 2", with the weight, the metal reading and how the decision was made |
| Ask | Low confidence: "Plastic or glass?" with two big buttons. The selected answer is sent back to the sorting cycle |
| Other | "This can't be recycled here, please take it back" |

Our bin sorts by itself, so the screen says where the item is going, not where the user should throw it.

Photos are taken by the USB camera on the laptop side. This page only shows the results.

## 2. Basic live statistics

The current screen shows the item count, class totals, and recent predictions. These
records are held in memory and reset when the server restarts. Persistent history,
photos, fill-level estimates, and CO₂ calculations are not implemented yet.

## Phone setup

1. Turn on the laptop's mobile hotspot and connect the phone to it. Campus Wi-Fi usually blocks devices from seeing each other.
2. On the phone, open `http://192.168.137.1:8000` (the usual Windows hotspot address).
3. Chrome menu → "Add to Home screen" opens the page full screen. Turn off the screen timeout, keep the phone charging, turn on Do Not Disturb.

The laptop's own screen works too if there is no phone or tablet.

## Run with fake ESP

From the repository root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r app\requirements.txt
.\.venv\Scripts\python.exe -m app.server --fake
```

Open `http://127.0.0.1:8000` and upload a photo to run it through the trained model.
For the real USB camera and ESP32, use `.\.venv\Scripts\python.exe -m app.server --port COM5`.
See [the app README](../app/README.md) for setup details.
