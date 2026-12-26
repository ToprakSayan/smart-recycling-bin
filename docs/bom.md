# Bill of materials

Budget: max ~1000 TL. Keep every receipt, they are needed for the cost analysis.

Prices include VAT. Shop prices were checked on 24 December 2026.

## Bought (robiz.net, arrived 24 December 2026)

| Part | Qty | Paid (TL) |
|---|---|---|
| [HX711 board](https://robiz.net/hx711) | 1 | 55.08 |
| [5 kg load cell](https://robiz.net/5kgloadcell) (bar, 80 x 13 x 13 mm) | 1 | 122.40 |
| [LJ12A3-4-Z/BX inductive metal sensor](https://robiz.net/lj12a34zbx) (NPN) | 1 | 183.60 |
| [MG996R servo](https://robiz.net/mg996r) (tips the tray) | 1 | 312.12 |
| [5 V white LED module, 3 W](https://robiz.net/57305v32mmwhite) | 1 | 36.72 |
| Shipping | | 180.00 |
| **Total** | | **889.92** |

## Second order (robiz.net, ordered 24 December 2026, arrived)

| Part | Qty | Paid (TL) |
|---|---|---|
| [28BYJ-48 stepper + ULN2003 driver](https://robiz.net/28byj485v) (turns the chute) | 1 | 122.40 |
| [Breadboard, 400 holes](https://robiz.net/midbreadboard) | 1 | 48.96 |
| [Jumper wires, female to male, 20 cm](https://robiz.net/20cmdupontfm40) | 40 | 55.08 |
| [Jumper wires, male to male, 10 cm](https://robiz.net/10cmdupontmm40p) | 40 | 55.08 |
| Shipping | | 180.00 |
| **Total** | | **461.52** |

## Still to buy

| Part | Qty | Where | Estimated (TL) | Actual (TL) |
|---|---|---|---|---|
| PC817 optocoupler | 1 | electronics shop or lab | 3 | |
| 470 µF capacitor, 10 V or more | 1 | electronics shop or lab | 3 | |
| Screws and nuts, list in [../mechanical/README.md](../mechanical/README.md) | | hardware shop | 56 | |
| 5 mm foam board, white, 70 x 100 cm (or thick cardboard from old boxes plus white poster board) | 2 | stationery shop | 50 | |
| **Total** | | | **~112** | |

The two orders cost 1351.44 TL. With the rest the project costs about 1463 TL, plus the filament, more than the 1000 TL target. Whatever the lab or a team member can lend lowers it.

## Borrowed or already available

| Part | Qty | Source |
|---|---|---|
| ESP32 dev board | 1 | professor |
| 5 V 2 A phone charger (powers the motors) | 1 | borrowed, goes back after the project |
| 9 V battery and clip (metal sensor) | 1 | borrowed, goes back after the project |
| Resistors, one of 1 kΩ is needed | 1 set | borrowed, goes back after the project |
| USB webcam (A4Tech, gooseneck stand) | 1 | Batuhan |
| Phone or tablet (screen) | 1 | team member |
| Old USB cables to cut (one for the motors, one for the LED) | 2 | team members |
| Hot glue gun | 1 | Praneeth |
| Glue sticks for the gun | a few | Praneeth is looking for them, else a stationery shop |
| Soldering iron and solder (HX711 pins, LED wires) | 1 | team member |
| 3D printing and filament, about 600 g | 11 parts | printed by a friend of the team |

## Optional, not available yet

- IR sensor (FC-51): the bin works without it, the scale notices the item. Only the check for a stuck item is missing. It can be added later on GPIO 27.

## Not needed

- NEMA 17, A4988, 12 V adapter and 5 V buck converter: the bin is small, so the 28BYJ-48 turns the chute.
- SG90: the MG996R tips the tray.
- Thrust bearing: the light chute sits on the motor shaft, the ring of the motor stand keeps it from tilting.
