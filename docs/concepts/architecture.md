# System architecture: options and choice

Week 4 (concept development) · Owner: Toprak

## Where the AI runs

| Option | Cost | Difficulty | Notes |
|---|---|---|---|
| **A. Laptop runs the AI, ESP32 reads the sensors and drives the motors (USB)** | 0 TL (own laptop) | Low | Recommended by the professor, enough power for the model |
| B. Raspberry Pi runs everything | about 5,000 TL | Medium | Over the budget, the professor can't give one to every group |
| C. ESP32-CAM runs a small model on the board | Low | High | Too little memory, lower accuracy |
| D. Phone app runs the AI and talks to the ESP32 over Bluetooth | 0 TL | High | Model conversion and Bluetooth work, browser Bluetooth doesn't work on iPhone |

**Chosen: A.**

## Link between the laptop and the ESP32

| Option | Pros | Cons |
|---|---|---|
| **USB serial** | Simple, reliable, no network needed, the cable also powers the ESP32 | A cable to the laptop |
| Wi-Fi (HTTP or MQTT) | No cable | Campus Wi-Fi often blocks devices from seeing each other, harder to debug |
| Bluetooth | No cable | Pairing problems, slower to develop |

**Chosen: USB serial.** Wi-Fi can be added later if needed.

The protocol only tells the ESP32 which bin to use, so it works the same whether the item is moved by a conveyor or a rotating chute. See [../protocol.md](../protocol.md).
