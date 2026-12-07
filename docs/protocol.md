# Protocol

Status: draft v0.1 · Owner: Toprak · Change it with a pull request and tell the team.

This file is the contract between the parts. As long as everyone follows it, each part can be built and tested on its own: the firmware with the Serial Monitor, the app with a fake ESP, the web pages with fake data.

## 1. ESP32 ↔ laptop (USB serial)

- 115200 baud, 8N1
- Plain text, one message per line, every line ends with `\n`
- Command in upper case, arguments after `:`, separated by `,`

### ESP → laptop

| Message | Meaning |
|---|---|
| `READY` | ESP started and the sensors are OK |
| `ITEM` | The IR sensor saw an item in the chamber |
| `W:<grams>,M:<0 or 1>` | Weight in whole grams after the scale settles, and the metal sensor reading. Sent right after `ITEM` |
| `DONE:<bin>` | The item reached the bin and the mechanism is ready for the next one |
| `ERR:<code>` | Something went wrong, for example `ERR:SCALE`, `ERR:TIMEOUT` |
| `PONG` | Answer to `PING` |

### Laptop → ESP

| Message | Meaning |
|---|---|
| `SORT:<bin>` | Move the item to bin 1 to 4 |
| `HOLD` | Don't drop, keep the item in the chamber (class "other", or waiting for the user's answer) |
| `TARE` | Zero the scale, only when the chamber is empty |
| `PING` | Health check |

### Bins

| Bin | Class |
|---|---|
| 1 | paper (cardboard included) |
| 2 | plastic |
| 3 | glass |
| 4 | metal |

How each bin is reached (conveyor, chute, ...) is up to the mechanical design and the firmware. The laptop only says which bin.

### Example

```text
ESP → READY
PC  → TARE
ESP → ITEM
ESP → W:25,M:0
        (laptop takes a photo, the model says plastic 0.82, decision: bin 2)
PC  → SORT:2
ESP → DONE:2
```

### Timing

- The ESP sends `W:` within 1 second after `ITEM`.
- If the ESP gets neither `SORT` nor `HOLD` within 10 seconds, it keeps the item and sends `ERR:TIMEOUT`.
- Target for the whole cycle, from `ITEM` to `DONE`: under 2 seconds.

## 2. Decision logic (sensor fusion)

Implemented in `app/decision.py`. The first matching rule wins.

| # | Condition | Decision |
|---|---|---|
| 1 | Metal sensor = 1 | metal, bin 4 |
| 2 | Model says glass, weight under 30 g | plastic, bin 2 (a glass bottle is over 150 g) |
| 3 | Model says plastic, weight over 150 g | ask the user: plastic or glass |
| 4 | Confidence under 0.60 | ask the user: the top 2 bin classes (hold if the model gave no bin class) |
| 5 | Model says other | `HOLD`, ask the user to take it back |
| 6 | Otherwise | the model's class |

The thresholds are first guesses. Tune them with the week 8 tests.

## 3. App ↔ web page

### WebSocket `/ws`, server → page (JSON)

```text
{"type": "status", "state": "waiting"}           state: waiting | analyzing
{"type": "detected", "id": 42, "class": "plastic", "conf": 0.82, "weight": 25, "metal": false, "bin": 2, "reason": "model"}
{"type": "ask", "id": 43, "options": ["plastic", "glass"]}
{"type": "hold", "id": 44}
{"type": "error", "id": 45, "step": "sorting", "message": "no DONE: from the ESP32 in 3.0 s"}
```

`error` means a part failed (`step`: `camera`, `model`, `sorting` or `esp`). The item is kept in the chamber; the screen can show "Something went wrong, please wait or call for help".

`reason` says which rule decided: `model`, `metal_sensor`, `weight` or `user`.

### HTTP, page → server

```text
POST /api/answer           {"id": 43, "class": "glass"}
GET  /api/stats            {"total": 120, "by_class": {"paper": 35, "plastic": 48, "glass": 15, "metal": 22}, "other": 3}
GET  /api/items?limit=20   latest items with their photo URLs
```
