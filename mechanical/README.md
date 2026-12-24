# Mechanical design

Owners: Maan I. M. Irfaiyah (body, CAD) · Yazan Shaheen (mechanism, build)

The box is cardboard, the mechanism inside is 3D printed. All sizes are in mm. The parts were checked on the computer (closed solids, no collisions while the chute and the tray move), but nothing was test printed yet.

![Assembly](drawings/1_assembly.png)

## How it works

1. The item lies on the **tray** (01). The tray hangs on its frame (08, 09) on the load cell, so the scale weighs it. The metal sensor sits in the tray, its face level with the tray floor.
2. The laptop decides which bin.
3. The 28BYJ-48 motor turns the **chute** (03) to that bin.
4. The MG996R servo tips the tray 45° to the back. The item falls through the **funnel** (02) and the chute into the bin.

Limits:
- The tray must not tip more than 45°, or the metal sensor hits the load cell.
- Cans and small bottles up to about 65 x 160 pass. A 0.5 L bottle gets stuck, crush it first.

## Box

| | Size |
|---|---|
| Outside | 270 x 270 x 335, with the tray on top 430 |
| Inside | 260 x 260 |
| Middle plate | 10 thick, its top 323 above the floor, hole Ø178 for the funnel |
| 4 bins | folded cardboard, outside at most 115 x 115 x 80 |

- Cutting plan: [drawings/4_cardboard_cutting_plan.png](drawings/4_cardboard_cutting_plan.png). Building steps: [drawings/5_build_the_box.png](drawings/5_build_the_box.png).
- The ledge on the front wall stays open in the middle, the screws of part 06 need the space.
- The middle plate only lies on its ledges. Do not glue it, so the mechanism can be lifted out.
- The tray stands open on top of the box. Light it evenly with the LED module, so the photos look like the training photos. The LED must not shine into the camera.
- The IR sensor holder (11) is on the tab of the left wall, just above the tray.
- The webcam stands on its own stand next to the box and looks straight down at the tray. Fix it firmly: if it moves, the photos change and the accuracy drops.

## Printed parts

STL files are in [stl/](stl/), already lying the right way for printing. STEP files for changes are in [cad/](cad/), the whole machine is `00_whole_assembly.step`.

| No | Part | Weight (g, PLA) |
|---|---|---|
| 01 | Tray | 99 |
| 02 | Funnel | 123 |
| 03 | Chute | 155 |
| 04 | Motor hub, joins the motor shaft and the chute | 10 |
| 05 | Motor stand | 107 |
| 06 | Load cell base | 14 |
| 07 | Load cell spacer | 1 |
| 08 | Tray frame | 58 |
| 09 | Tray side support | 23 |
| 10 | Servo coupler, joins the servo horn and the tray | 6 |
| 11 | IR sensor holder | 5 |

Print settings: PLA, layer 0.2, 3 walls, infill 20 % (08: 40 %, 04 and 10: 100 %). Support only for 01, under its two side blocks. The bed must be at least 220 x 220 and the height at least 155. On a 300 x 300 bed three plates are enough: 01 03 06 07 09 10 11, then 02 08, then 04 05.

## Bought parts the drawing was made for

Measure the real ones before building. If a size is different, change the drawing, do not drill or cut.

| Part | Size |
|---|---|
| 5 kg load cell | 80 x 12.8 x 12.8, holes 4 to 21 from each end, M4 or M5 |
| MG996R servo | body hole 41.7 x 20.6, screw holes 10 apart across and 48.4 to 52.8 along, shaft 10 from the end of the body |
| Round servo horn | screw holes 6.5 to 8.5 from the centre |
| 28BYJ-48 motor | body 28 x 19, screw holes 35 apart, shaft 5 with flats 3 apart |
| LJ12A3-4 metal sensor | M12, at most 61 long without the cable |

## Screws

| Screw | Where |
|---|---|
| M3 x 12, 16 pieces | 4 for 04 to 03, 2 for the motor, 2 for 09 to 08, 4 for the servo, 1 in 04 on the motor shaft, 3 for 11 |
| M3 x 20, 8 pieces | 4 for 06 to the middle plate, 4 for 05 to the floor |
| M3 nuts, 18, and large washers, 10 | for the screws above, washers wherever a nut or head sits on cardboard |
| M5 x 30 with nut, 1 piece | the pin on the left side of the tray |
| M2 x 8 with nuts, 4 pieces | 10 to the servo horn, not longer than 8 |
| M4 x 16 or M5 x 16, 4 pieces, check the thread | load cell: 2 from below, 2 from above. Low heads (at most 4), not longer than 16 |

## Assembly

1. Motor into 05 with 2 screws. Its cable goes down the column and out at the left wall. 05 to the floor with screws from below and nuts on top. Glue cardboard feet under the corners, so the box does not stand on the screw heads.
2. Screw 04 under 03 first, its side screw pointing to the closed back of the chute, away from the outlet. Then push both onto the flat motor shaft and tighten the side screw through the gap in the ring of 05. The chute must turn freely by hand.
3. Funnel 02 into the hole of the middle plate, glued to the plate. It must not touch 03.
4. 06 on the middle plate, the load cell on it, then 07 and 08. The arrow end of the load cell is the free end, under 08. It must be able to move a little, so do not glue it.
5. Load the newest firmware first, so the servo stands at 0°. Servo into 08 from outside. 10 on the round servo horn, then the horn onto the servo from inside with 10 straight, its screw goes through the hole in 10. Then the tray 01 into 10, and 09 with the M5 pin on the other side.
6. Metal sensor into the tray hole. Leave the cables on the tray loose, or they disturb the scale.

Wiring and the first test on the bench: [../firmware/README.md](../firmware/README.md).
