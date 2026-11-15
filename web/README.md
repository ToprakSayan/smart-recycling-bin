# Web interface

Owner: [name]

Two pages, served by the Python app in `app/`. Nothing to install: the phone opens the page in its browser.

Batuhan's web demo is the starting point.

## 1. User screen (phone on top of the bin)

| State | Screen |
|---|---|
| Waiting | "Put your waste in" |
| Analyzing | "Analyzing..." |
| Result | "Plastic (82%) → bin 2", with the weight, the metal reading and how the decision was made |
| Ask | Low confidence: "Plastic or glass?" with two big buttons. The answer is saved as new training data |
| Other | "This can't be recycled here, please take it back" |

Our bin sorts by itself, so the screen says where the item is going, not where the user should throw it.

The same page also takes the photos with the phone's back camera, see the web API in [../docs/protocol.md](../docs/protocol.md).

## 2. Statistics dashboard (laptop or tablet, for the jury)

- Total items and distribution by class (Chart.js is enough)
- Estimated fill level of each bin
- How often users corrected the model (real world accuracy)
- Latest items with their photos
- Estimated CO₂ saved, links to SDG 12

## Phone setup

1. Turn on the laptop's mobile hotspot and connect the phone to it. Campus Wi-Fi usually blocks devices from seeing each other.
2. On the phone, open `http://192.168.137.1:8000` (the usual Windows hotspot address).
3. The camera only works on secure pages. Either run the server with https, or in Chrome open `chrome://flags`, find "Insecure origins treated as secure" and add the laptop address.
4. Chrome menu → "Add to Home screen" opens the page full screen. Turn off the screen timeout, keep the phone charging, turn on Do Not Disturb.

## Start with fake data

Build the pages against the message formats in `docs/protocol.md` before the app is ready.
