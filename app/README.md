# Main application (Python)

Owners: Abdelrahman Elkattan (server, camera, database, API) · Toprak (ESP bridge, decision logic, sorting cycle, test tools)

Runs on the laptop and ties everything together: talks to the ESP over USB serial, takes photos with the USB camera, calls the model, decides the bin, and serves the web pages and the API.

Batuhan's web demo is the starting point for the server and the classifier.

## Modules

| File | What it does | Owner |
|---|---|---|
| `server.py` | Web server, API and WebSocket, serves the `web/` pages | Abdelrahman Elkattan |
| `camera.py` | Takes a photo with the USB camera (OpenCV) | Abdelrahman Elkattan |
| `classifier.py` | Loads the model from `ai/`, returns class and confidence | Abdelrahman Elkattan, Batuhan |
| `db.py` | SQLite history (`app/recycling.db`, ignored by git) and summary statistics | Abdelrahman Elkattan |
| `esp_bridge.py` | Serial connection to the ESP, reads and sends protocol messages | Toprak |
| `decision.py` | Sensor fusion rules: model + weight + metal → bin | Toprak |
| `fake_esp.py` | Pretends to be the ESP, so the app runs without hardware | Toprak |
| `cycle.py` | One sorting cycle: waits for an item, photo, AI, decision, sort, screen event, step timings, failures | Toprak |
| `esp_console.py` | Talk to the ESP32 by hand: shows its messages, sends commands | Toprak |
| `kpi_log.py` | Test log for Week 8 and the KPI report (accuracy, time) | Toprak |
| `demo_cycle.py` | Runs sample items through the whole cycle without hardware | Toprak |

The sorting cycle, server, camera adapter, classifier integration, SQLite history, and photo saving (`app/captures/`, served at `/photos/<filename>`) are implemented and covered by tests.

`app.server` now wires these modules together. It creates one `Cycle`, forwards cycle events over WebSocket, serves the screen and answer/stats APIs, and runs the cycle in a background thread.

Message formats and decision rules: [../docs/protocol.md](../docs/protocol.md)

## Run the application and demo without hardware

From the repository root, install dependencies and start the integrated fake-ESP application:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r app\requirements.txt
.\.venv\Scripts\python.exe -m app.server --fake
```

Open `http://127.0.0.1:8000`, upload a waste photo, and enter its weight. The actual trained model classifies the uploaded image, while the fake ESP runs the same decision and sorting cycle as the hardware.

The sample-only demo and test suite are also available from the repository root:

```
python -m app.demo_cycle
python -m unittest discover -s tests -t .
```

The first command sends six sample items through the fake ESP32 and prints where each one goes. The second runs the tests.

## Run with the camera and ESP32

Connect the ESP32 and USB camera, then run from the repository root:

```powershell
.\.venv\Scripts\python.exe -m app.server --port COM5
```

Replace `COM5` with the ESP32's serial port. Camera index `0` is used by default; pass `--camera 1` if needed. The phone can open the same page using the laptop's hotspot address and port 8000.

For ESP serial diagnostics without starting the whole app, run `python -m app.esp_console --port COM5`.

## Week 8 tests

Create a `KpiLog("docs/tests/week8.csv")`, and after each test item call `log.record(result, true_class)` with what `cycle.run_once()` returned and the item's correct class. Then:

```
python -m app.kpi_log report docs/tests/week8.csv
```

It prints the sorting accuracy, the AI's accuracy on its own, the average and maximum time, the share under 2 seconds, and a per-class table. Try it with sample data: `python -m app.demo_cycle --log docs/tests/demo.csv`.
