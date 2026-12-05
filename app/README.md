# Main application (Python)

Owners: Abdelrahman Elkattan (server, camera, database, API) · Toprak (ESP bridge, decision logic)

Runs on the laptop and ties everything together: talks to the ESP over USB serial, takes photos with the USB camera, calls the model, decides the bin, and serves the web pages and the API.

Batuhan's web demo is the starting point for the server and the classifier.

## Planned modules

| File | What it does | Owner |
|---|---|---|
| `server.py` | Web server, API and WebSocket, serves the `web/` pages | Abdelrahman Elkattan |
| `camera.py` | Takes a photo with the USB camera (OpenCV) | Abdelrahman Elkattan |
| `classifier.py` | Loads the model from `ai/`, returns class and confidence | Abdelrahman Elkattan, Batuhan |
| `db.py` | SQLite: every item with its photo, prediction, sensor values and final decision | Abdelrahman Elkattan |
| `esp_bridge.py` | Serial connection to the ESP, reads and sends protocol messages | Toprak |
| `decision.py` | Sensor fusion rules: model + weight + metal → bin | Toprak |
| `fake_esp.py` | Pretends to be the ESP, so the app runs without hardware | Toprak |
| `cycle.py` | One sorting cycle: waits for an item, photo, AI, decision, sort, screen event, step timings | Toprak |
| `demo_cycle.py` | Runs sample items through the whole cycle without hardware | Toprak |

Written so far: `esp_bridge.py`, `decision.py`, `fake_esp.py`, `cycle.py`, `demo_cycle.py`, with tests in `tests/`.

For the main application: create one `Cycle(bridge, camera, classifier, on_event)` and call `run_once()` in a loop. `on_event` gets the screen messages from `docs/protocol.md` (section 3), so the server can forward them to the WebSocket. When the user answers on the screen, call `cycle.answer("glass")`.

Message formats and decision rules: [../docs/protocol.md](../docs/protocol.md)

## Run without hardware

Python 3.10 or newer, no extra packages. From the repository root:

```
python -m app.demo_cycle
python -m unittest discover -s tests -t .
```

The first command sends six sample items through the fake ESP32 and prints where each one goes. The second runs the tests for the decision rules and the bridge.

## With the real ESP32

```
pip install -r app/requirements.txt
```

Then use `EspBridge(SerialTransport("COM5"))` instead of `EspBridge(FakeEsp())`, with the port the ESP32 shows up on.
