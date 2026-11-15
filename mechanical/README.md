# Mechanical design

Owners: Maan Iyad (body, CAD) · Shaheen (mechanism, build)

## Layout (side view)

```text
   [ PHONE ]  screen up, back camera down
        |  ~22-25 cm
   +-----------------------------+
   |  SENSING CHAMBER            |  front opening for the waste,
   |  floor on the load cell,    |  white floor, LED strip,
   |  tipped by a servo          |  IR and metal sensor
   +-----------------------------+
        \  rotating chute  /       stepper at the center
   +--------------+--------------+
   |    bin 1     |    bin 2     |  bins 3 and 4 behind
   |              |              |
   +--------------+--------------+
        electronics box at the back
```

## Phone (screen and camera)

One smartphone is both the user screen and the camera. There is no separate screen or camera.

- It lies flat on top of the chamber in landscape, screen up, back camera looking straight down at the floor.
- Camera lens about 22 to 25 cm above the chamber floor. Fine-tune it with the real phone: raise it until the whole floor is in the picture.
- Holder: a camera hole of about 4x4 cm, the phone always sits in exactly the same spot, access for the charging cable, easy to take the phone out.
- Until the phone model is fixed, design for about 165 x 77 x 9 mm with the camera on the top left of the back. Keep these as Fusion parameters (Modify → Change Parameters) so they are easy to change.
- Phone model: [to be decided]

## Sensing chamber

- Floor at least 24 x 14 cm, matte white, sits on the load cell and is tipped by the servo to drop the item. The servo sits on the load cell too, so its weight is zeroed at start.
- The phone covers the top, so the waste goes in through a front opening of about 22 x 10 cm.
- Metal sensor: its face flush with the floor, in the middle. It only senses within a few mm (even less for aluminium cans), so keep the floor thin there and slightly sloped toward it.
- IR sensor on a side wall. LED strip around the top inside, not pointing at the camera.

## Parts

| Part | Material |
|---|---|
| Body and 2x2 compartments | cardboard or foam board |
| Sensing chamber walls | foam board |
| Tipping floor | 3D print |
| Rotating chute (stepper at the center of the cross divider) | 3D print |
| Phone holder | 3D print |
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

## Rough sizes

- Compartments: about 15x15 cm, so the body is about 32x32 cm
- Compartment height: 25 to 30 cm
- Total height with the chute and the chamber: about 65 cm

Most 3D printer beds are about 22x22 cm, so only small parts go to the printer. Check the lab printer's size.

## Files

- `cad/`: Fusion 360 files (.f3d)
- `stl/`: parts for the 3D printer
- `drawings/`: PDF drawings for the reports and the poster
