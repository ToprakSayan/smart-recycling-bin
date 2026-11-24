# Smart Recycling Bin

Engineering Design course project · İstanbul Okan University · Group P02

A low-cost smart bin. A camera and an AI model recognize the waste, a load cell and a metal sensor double check the prediction, and the bin sorts the item into one of four compartments: paper, plastic, glass, metal.

Budget: max ~1000 TL. See [docs/bom.md](docs/bom.md).

## How it works

1. The IR sensor sees an item in the chamber. The ESP32 sends `ITEM` to the laptop.
2. The ESP waits for the scale to settle and sends the weight and the metal reading, for example `W:25,M:0`.
3. The laptop takes a photo with the USB camera on the chamber ceiling.
4. The model predicts the class with a confidence, for example plastic 0.82.
5. The decision logic combines the prediction with the weight and the metal reading (sensor fusion).
6. The laptop sends `SORT:2`. The ESP turns the chute, tips the chamber floor and replies `DONE:2`.
7. The screen at the front of the bin shows the result, and the item is saved to the database.

Message formats and decision rules: [docs/protocol.md](docs/protocol.md)

## Team

| # | Role | Name | Department |
|---|---|---|---|
| 1 | Leader, mechanical design | Maan I. M. Irfaiyah | Automotive |
| 2 | Mechanism and build | Yazan Shaheen | Automotive |
| 3 | System integration | Toprak Burkan Sayan | Computer |
| 4 | Embedded system (ESP) | Praneeth Nishshanka | Software |
| 5 | AI, data (chamber photos) | Whole team, led by Batuhan | |
| 6 | AI, model | Batuhan Arpacı | Software |
| 7 | Main application | Abdelrahman Elkattan | Software |
| 8 | User interface | Helin Ülgay | Computer |
| 9 | Reports and poster | Abdelrhman Hamza | Software |

## Repository layout

| Folder | What's inside | Owner |
|---|---|---|
| [`mechanical/`](mechanical/) | CAD files, STL files for 3D printing, drawings | 1, 2 |
| [`firmware/`](firmware/) | ESP32 code | 4 |
| [`app/`](app/) | Python server, camera loop, ESP bridge, decision logic, database, API | 7, 3 |
| [`ai/`](ai/) | Model training and evaluation | 6 |
| [`ai/data/`](ai/data/) | Dataset notes, chamber photo rules | 6, whole team |
| [`web/`](web/) | User screen, statistics dashboard | 8 |
| [`docs/`](docs/) | Protocol, bill of materials, weekly reports, poster | 9, 3 (protocol) |

Every folder has its own README with details.

## Working together

- Work on your own branch, for example `git checkout -b firmware/servo-test`.
- Open a pull request to `main` and ask the folder owner for a review.
- Don't commit datasets, photos or videos. Put them in the shared Drive folder and add the link to the folder's README.
- Changing a message format? Update `docs/protocol.md` in the same pull request and tell the team.

## Timeline

| Week | Goal |
|---|---|
| 1-2 | Problem definition, research, materials, protocol |
| 3-4 | CAD and circuit, model v1, dashboard with fake data |
| 5-6 | Body and electronics built, model v2 with chamber photos, main app |
| 7 | First end to end run. No new features after this week |
| 8 | Testing with 100+ items |
| 9 | Improvements, performance and cost analysis |
| 10 | Poster, presentation rehearsal |
