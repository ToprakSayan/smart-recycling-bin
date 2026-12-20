# Istanbul Okan University - Smart Recycling Bin (P02)
## Image Processing & AI Classification Performance Report

### 1. Key Performance Indicators (KPIs)
| Metric | Target | Achieved | Status |
| :--- | :--- | :--- | :--- |
| Classification Accuracy | >= 90.0% | **96.41%** | [PASS] |
| Sorting Response Time | <= 2000 ms | **50.58 ms** | [PASS] |
| Waste Separation Rate | >= 80.0% | **96.66%** | [PASS] |

### 2. Per-Class Classification Breakdown
| Compartment | Turkish Label | Support | Precision | Recall | F1-Score |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **PAPER** | Kağıt | 431 | 96.33% | 97.45% | 96.89% |
| **PLASTIC** | Plastik | 266 | 91.37% | 95.49% | 93.38% |
| **GLASS** | Cam | 359 | 97.77% | 97.49% | 97.63% |
| **METAL** | Metal | 231 | 92.83% | 95.24% | 94.02% |
| **OTHER** | Diğer | 804 | 98.72% | 96.02% | 97.35% |

### 3. Confusion Matrix
| True \ Pred | PAPER | PLASTIC | GLASS | METAL | OTHER |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **PAPER** | 420 | 3 | 0 | 1 | 7 |
| **PLASTIC** | 3 | 254 | 4 | 4 | 1 |
| **GLASS** | 0 | 3 | 350 | 5 | 1 |
| **METAL** | 1 | 8 | 1 | 220 | 1 |
| **OTHER** | 12 | 10 | 3 | 7 | 772 |

### Per-source test accuracy
| Source | Support | Accuracy |
| :--- | :---: | :---: |
| garbage12 | 1006 | 97.42% |
| realwaste | 710 | 96.2% |
| trashnet | 375 | 94.13% |


Model: convnext_tiny @ 224px, best epoch 12 (val 97.23%). Train 9741 / val 2091 / test 2091 images.
