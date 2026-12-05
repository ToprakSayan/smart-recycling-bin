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
| `db.py` | SQLite: every item with its photo, prediction, sensor values and final decision | Abdelrahman Elkattan |
| `esp_bridge.py` | Serial connection to the ESP, reads and sends protocol messages | Toprak |
| `decision.py` | Sensor fusion rules: model + weight + metal → bin | Toprak |
| `fake_esp.py` | Pretends to be the ESP, so the app runs without hardware | Toprak |
| `cycle.py` | One sorting cycle: waits for an item, photo, AI, decision, sort, screen event, step timings, failures | Toprak |
| `esp_console.py` | Talk to the ESP32 by hand: shows its messages, sends commands | Toprak |
| `kpi_log.py` | Test log for Week 8 and the KPI report (accuracy, time) | Toprak |
| `demo_cycle.py` | Runs sample items through the whole cycle without hardware | Toprak |

Written so far: everything owned by Toprak, with tests in `tests/`.

For the main application: create one `Cycle(bridge, camera, classifier, on_event)` and call `run_once()` in a loop. `on_event` gets the screen messages from `docs/protocol.md` (section 3), so the server can forward them to the WebSocket. When the user answers on the screen, call `cycle.answer("glass")`. If the camera, the model or the ESP32 fails, the item is held and `on_event` gets an `error` message, so the loop can simply go on.

Message formats and decision rules: [../docs/protocol.md](../docs/protocol.md)

## Run without hardware

Python 3.10 or newer. From the repository root:

```
python -m app.demo_cycle
python -m unittest discover -s tests -t .
```

The first command sends six sample items through the fake ESP32 and prints where each one goes. The second runs the tests.

## When the ESP32 arrives

```
pip install -r app/requirements.txt
python -m app.esp_console
```

The console finds the ESP32's port by itself (or use `--port COM5`), prints every message the board sends and lets you type commands such as `PING`, `TARE` or `SORT:2`. Use it to check the firmware before connecting the whole app. `python -m app.esp_console --fake` shows how it works without a board.

In the app, use `EspBridge(SerialTransport("COM5"))` instead of `EspBridge(FakeEsp())`.

## Week 8 tests

Create a `KpiLog("docs/tests/week8.csv")`, and after each test item call `log.record(result, true_class)` with what `cycle.run_once()` returned and the item's correct class. Then:

```
python -m app.kpi_log report docs/tests/week8.csv
```

It prints the sorting accuracy, the AI's accuracy on its own, the average and maximum time, the share under 2 seconds, and a per-class table. Try it with sample data: `python -m app.demo_cycle --log docs/tests/demo.csv`.
