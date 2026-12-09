# AI model

Owner: Batuhan Arpacı

## Classes

| Bin | Class | Includes |
|---|---|---|
| 1 | paper | paper, cardboard |
| 2 | plastic | bottles, containers |
| 3 | glass | bottles, jars |
| 4 | metal | cans |
| none | other | anything else, stays in the chamber |

## Datasets

About 8000 images for model v1:

- [TrashNet](https://github.com/garythung/trashnet): single items on a white background, closest to our chamber
- [RealWaste](https://github.com/sam-single/realwaste): real, crushed and dirty waste from a landfill. License CC BY-NC-SA 4.0, cite the RealWaste paper in the report
- [TACO](https://github.com/pedropro/TACO): litter in the wild, made for object detection

Model v2 is fine-tuned with photos taken inside our chamber, see [data/](data/).

Datasets are not committed. Shared Drive link: [add link]

## Output (contract with the app)

`app/classifier.py` returns:

```json
{"class": "plastic", "confidence": 0.82, "scores": {"paper": 0.04, "plastic": 0.82, "glass": 0.12, "metal": 0.02, "other": 0.00}}
```

The trained runtime adapter is [app/classifier.py](../app/classifier.py). It loads
`ai/models/smart_bin_classifier.pth` by default.

## Results for the report

- Per class accuracy and confusion matrix on a held out test set
- Real world test: 10 real items per class, inside the chamber
- Inference time on the laptop

Note: the confidence on one photo (for example 99.7%) is not the accuracy. Accuracy comes from the test set.
