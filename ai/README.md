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

Model v1 (MobileNetV3-Small, about 8000 images, 74.2% test accuracy) used TrashNet, RealWaste and TACO crops.

Model v2 (current, ConvNeXt-Tiny) uses 13,923 unique images:

- [TrashNet](https://github.com/garythung/trashnet): single items on a white background, closest to our chamber
- [RealWaste](https://github.com/sam-single/realwaste): real, crushed and dirty waste from a landfill. License CC BY-NC-SA 4.0, cite the RealWaste paper in the report
- [Garbage Classification, 12 classes](https://www.kaggle.com/datasets/mostafaabla/garbage-classification) (Kaggle, Mostafa Abla), downloaded from its [Hugging Face mirror](https://huggingface.co/datasets/UdaraChamidu/Garbage-Classification-with-12-classes). Check the Kaggle page for its license before sharing the model

TACO is not used in v2: its crops are small pictures of litter in the wild, unlike the single items our chamber camera sees.

Class mapping: cardboard and paper go to paper. Brown, green and white glass go to glass. Battery, biological, clothes, shoes, trash, food, textile and vegetation go to other. Clothes are capped at 600 images and shoes at 400, so other does not swamp the rest.

Near-duplicate images are found with a perceptual hash (Hamming distance 4 or less) and only one copy is kept. That removed 2,517 copies, mostly TrashNet photos that Garbage-12 also contains. The test set therefore has no copies of training images. The split is 70 / 15 / 15 per class and source, with seed 42.

The next step is to fine-tune with photos taken inside our chamber, see [data/](data/).

Datasets are not committed. Shared Drive link: [add link]

### Rebuild and retrain (needs a CUDA GPU, about 20 minutes on an RTX 3050 Ti)

```powershell
python ai/src/build_dataset_v2.py --garbage12-dir <garbage12 folder> --trashnet-zip <dataset-resized.zip> --realwaste-dir <RealWaste folder>
python ai/src/train_v2.py --epochs 15        # writes ai/models/smart_bin_classifier.pth (float32, ~110 MB)
python ai/src/export_v2.py                   # float16 copy for the app (~56 MB) + CPU check
```

Copy `ai/models/deploy/smart_bin_classifier.pth` over `ai/models/smart_bin_classifier.pth`. The float32 file is larger than GitHub's 100 MB limit, so commit only the float16 copy.

## Output (contract with the app)

`app/classifier.py` returns:

```json
{"class": "plastic", "confidence": 0.82, "scores": {"paper": 0.04, "plastic": 0.82, "glass": 0.12, "metal": 0.02, "other": 0.00}}
```

The trained runtime adapter is [app/classifier.py](../app/classifier.py). It loads
`ai/models/smart_bin_classifier.pth` by default.

## Results for the report

Model v2 on the held out test set (2,091 images, never used for training or for picking the checkpoint). Full numbers are in [models/classification_report.md](models/classification_report.md) and [models/metrics.json](models/metrics.json).

| Metric | Target | v1 | v2 |
|---|---|---|---|
| Classification accuracy | ≥ 90% | 74.2% | **96.4%** |
| Waste separation rate (4 bins) | ≥ 80% | 72.1% | **96.7%** |
| Inference time, laptop CPU, one image | ≤ 2 s | 13 ms | 54 ms |

| Class | Precision | Recall |
|---|---|---|
| paper | 96.3% | 97.4% |
| plastic | 91.4% | 95.5% |
| glass | 97.8% | 97.5% |
| metal | 92.8% | 95.2% |
| other | 98.7% | 96.0% |

Test accuracy by source: Garbage-12 97.4%, RealWaste 96.2%, TrashNet 94.1%. The float16 weights the app loads give the same 96.41% through `app/classifier.py` ([models/deploy_check.json](models/deploy_check.json)).

With the 0.60 confidence limit in `app/decision.py`, the app asks the user about 1.6% of the test images. The images it sorts on its own are 97.2% correct.

These numbers come from dataset photos. They are not yet a measurement inside our chamber, so the real world test below is still needed.

Still to do:

- Real world test: 10 real items per class, inside the chamber
- Inference time on the Raspberry Pi or the final computer, if it is not the laptop

Note: the confidence on one photo (for example 99.7%) is not the accuracy. Accuracy comes from the test set.
