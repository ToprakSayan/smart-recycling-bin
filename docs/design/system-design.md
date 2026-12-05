# Preliminary system design

Week 5 (system design and task distribution) · Owner: Toprak

## Block diagram

![System architecture](architecture.png)

Source of the picture: [architecture.html](architecture.html). Open it in a browser, change the text, take a screenshot.

## Subsystems

| Subsystem | Main parts | Owner |
|---|---|---|
| Mechanical | Body, 4 color-coded bins, intake, closed sensing chamber, conveyor for sorting | Maan, Yazan |
| Embedded | ESP32, IR sensor, load cell + HX711, metal sensor (through PC817), servo, stepper | Praneeth |
| Vision and AI | USB webcam, waste classification model on the laptop | Batuhan |
| Application | Python app: ESP bridge, decision rules, sorting cycle, database, web server | Toprak, Elkattan |
| User interface | Screen on a phone or tablet, statistics dashboard | Helin |
| Documentation | Weekly reports, poster, cost analysis | Hamza |

## One sorting cycle and its time budget

Target: under 2 seconds from "item detected" to "item in the bin".

| Step | Where | Budget |
|---|---|---|
| Item detected, scale settles | ESP32 | 0.5 s |
| Photo | Laptop | 0.1 s |
| AI prediction | Laptop | 0.3 s (Batuhan's demo: 0.28 s) |
| Decision | Laptop | below 0.01 s |
| Item moved to the bin | ESP32 + conveyor | 1.0 s |
| **Total** | | **about 1.9 s** |

These are first estimates. `app/cycle.py` measures the laptop steps on every item, so the real numbers can be checked once the parts are connected.

## Interfaces

| Between | How | Defined in |
|---|---|---|
| ESP32 and laptop | USB serial, plain text messages | [../protocol.md](../protocol.md), section 1 |
| Laptop app and AI model | `predict(image)` returns class, confidence and scores | [../../ai/README.md](../../ai/README.md) |
| Laptop app and screen | WebSocket and HTTP with JSON | [../protocol.md](../protocol.md), section 3 |
| Webcam and laptop | USB, read with OpenCV | [../../app/README.md](../../app/README.md) |

## What already runs

`python -m app.demo_cycle` runs six sample items through the whole cycle with a fake ESP32, a sample camera and sample predictions. The real webcam, the trained model and the ESP32 plug into the same places.

## Component list

See [../bom.md](../bom.md).

## Open points

- Conveyor details (motor, diverter, how each bin is reached) from the mechanical team; after that the firmware pin map.
- Exact webcam height once the chamber is built.
- Thresholds of the decision rules after the first tests.
