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

Message formats and decision rules: [../docs/protocol.md](../docs/protocol.md)

## Setup

Will be added when the first code is merged.
