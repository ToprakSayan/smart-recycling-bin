# Main application (Python)

Owners: [name] (server, camera, database, API) · Toprak (ESP bridge, decision logic)

Runs on the laptop and ties everything together: talks to the ESP over USB serial, gets photos from the phone, calls the model, decides the bin, and serves the web pages and the API.

Batuhan's web demo is the starting point for the server and the classifier.

## Planned modules

| File | What it does | Owner |
|---|---|---|
| `server.py` | Web server, API and WebSocket, serves the `web/` pages | [name] |
| `camera.py` | Gets a photo: from the phone page in the demo, from the laptop webcam while developing | [name] |
| `classifier.py` | Loads the model from `ai/`, returns class and confidence | [name], Batuhan |
| `db.py` | SQLite: every item with its photo, prediction, sensor values and final decision | [name] |
| `esp_bridge.py` | Serial connection to the ESP, reads and sends protocol messages | Toprak |
| `decision.py` | Sensor fusion rules: model + weight + metal → bin | Toprak |
| `fake_esp.py` | Pretends to be the ESP, so the app runs without hardware | Toprak |

Message formats and decision rules: [../docs/protocol.md](../docs/protocol.md)

## Setup

Will be added when the first code is merged.
