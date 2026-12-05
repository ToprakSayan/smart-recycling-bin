# Mechanical design

Owners: Maan I. M. Irfaiyah (body, CAD) · Yazan Shaheen (mechanism, build)

> **Update (Week 4):** Maan chose a **conveyor** to move items to the bins. The layout below still shows the earlier rotating chute and will be updated with CAD v2. The camera, the closed chamber, the screen and the sizes stay the same, and the software only needs to know which bin, so nothing changes on that side.

## Layout (side view)

```text
   [ USB CAMERA ]  on the chamber ceiling, looking down
        |  ~20-30 cm, adjustable
   +-----------------------------+
   |  CLOSED SENSING CHAMBER     |  front: waste flap and
   |  floor on the load cell,    |  inclined screen holder
   |  tipped by a servo          |  inside: LED strip, IR, metal
   +-----------------------------+
        \  rotating chute  /       stepper at the center
   +--------------+--------------+
   |    bin 1     |    bin 2     |  bins 3 and 4 behind
   |              |              |
   +--------------+--------------+
        electronics box at the back
```

## Camera

- A USB webcam at the center of the chamber ceiling, looking straight down at the floor.
- Height adjustable between about 20 and 30 cm above the floor. It depends on the webcam's field of view: about 20 cm for 75-80°, about 30 cm for 55°. Set it with the real camera until the whole floor is in the picture.
- Webcam: Batuhan's A4Tech webcam with a gooseneck stand. Exact model: [check the label underneath].
- Either keep the stand, fix its base on top of the chamber and let the head look down through a hole in the ceiling, or take the head off the stand and clip it into a 3D printed holder. Measure the head first.
- Fix it firmly. If the camera moves, the photos change and the accuracy drops, so don't rely on the gooseneck alone.
- The cable goes out the back to the laptop next to the bin.

## Closed sensing chamber

The model works best when every item is shown on the same clean background with the same light, like the training photos. So the chamber is a closed, light-tight box with its own light.

- Walls, ceiling and floor matte white inside. No outside light gets in.
- LED strip around the ceiling edges, covered with a diffuser (white paper or baking paper) so the light is soft and even. It must not shine into the camera lens.
- Front opening of about 22 x 10 cm with a flap that closes by itself after the item goes in, so outside light stays out.
- Floor at least 24 x 14 cm (a 0.5 L bottle is about 21 cm long). It sits on the load cell and is tipped by the servo to drop the item. The servo sits on the load cell too, so its weight is zeroed at start.
- Floor surface easy to wipe or replace (white foam board or laminated paper), it has to stay clean.
- Metal sensor: its face flush with the floor in the middle, covered with a thin white sticker. It only senses within a few mm (even less for aluminium cans), so keep the floor thin there and slightly sloped toward it.
- IR sensor on a side wall.

## Screen

- A phone or tablet on an inclined holder at the front, above the waste flap, facing the user.
- Design it for a typical phone, about 165 x 77 x 9 mm, with access for the charging cable. Keep the sizes as Fusion parameters (Modify → Change Parameters) so they are easy to change.

## Parts

| Part | Material |
|---|---|
| Body and 2x2 compartments | cardboard or foam board |
| Chamber walls and ceiling | white foam board |
| Waste flap | foam board, hinged at the top |
| Tipping floor | 3D print, white surface on top |
| Rotating chute (stepper at the center of the cross divider) | 3D print |
| Camera holder (adjustable height) | 3D print |
| Screen holder | 3D print |
| Sensor and motor holders | 3D print |
| Electronics box | cardboard or 3D print |
| Door or removable boxes to empty the bins | cardboard |

## Part sizes

Approximate, measure the real parts when they arrive.

| Part | Size |
|---|---|
| 1 kg load cell (bar) | 80 x 12.7 x 12.7 mm |
| SG90 servo | body about 23 x 12 x 29 mm, 32 mm across the mounting tabs |
| 28BYJ-48 stepper | 28 mm diameter, mounting holes 35 mm apart, 5 mm shaft |
| ULN2003 driver board | about 35 x 32 mm |
| ESP32 dev board | about 55 x 28 mm |
| HX711 board | about 30 x 20 mm |
| LJ12A3-4 metal sensor | M12 thread, about 60 mm long |
| IR sensor module | about 32 x 14 mm |
| Breadboard (830 holes) | 165 x 55 mm |
| A4Tech webcam head | measure it |

## Rough sizes

- Compartments: about 15x15 cm, so the body is about 32x32 cm
- Compartment height: 25 to 30 cm
- Total height with the chute and the chamber: about 70 cm

Most 3D printer beds are about 22x22 cm, so only small parts go to the printer. Check the lab printer's size.

## Files

- `cad/`: Fusion 360 files (.f3d)
- `stl/`: parts for the 3D printer
- `drawings/`: PDF drawings for the reports and the poster
