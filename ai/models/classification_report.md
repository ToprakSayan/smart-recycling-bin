# Istanbul Okan University - Smart Recycling Bin (P02)
## Image Processing & AI Classification Performance Report

### 1. Key Performance Indicators (KPIs)
| Metric | Target | Achieved | Status |
| :--- | :--- | :--- | :--- |
| Classification Accuracy | >= 90.0% | **74.22%** | [IN PROGRESS] |
| Sorting Response Time | <= 2000 ms | **12.84 ms** | [PASS] |
| Waste Separation Rate | >= 80.0% | **72.07%** | [IN PROGRESS] |

### 2. Per-Class Classification Breakdown
| Compartment | Turkish Label | Support | Precision | Recall | F1-Score |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **PAPER** | Kağıt | 371 | 84.27% | 76.55% | 80.23% |
| **PLASTIC** | Plastik | 579 | 74.44% | 62.87% | 68.16% |
| **GLASS** | Cam | 162 | 76.3% | 81.48% | 78.81% |
| **METAL** | Metal | 252 | 62.65% | 80.56% | 70.49% |
| **OTHER** | Diğer | 440 | 74.01% | 80.91% | 77.31% |

### 3. Confusion Matrix
| True \ Pred | PAPER | PLASTIC | GLASS | METAL | OTHER |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **PAPER** | 284 | 42 | 3 | 21 | 21 |
| **PLASTIC** | 38 | 364 | 28 | 65 | 84 |
| **GLASS** | 3 | 16 | 132 | 7 | 4 |
| **METAL** | 3 | 26 | 4 | 203 | 16 |
| **OTHER** | 9 | 41 | 6 | 28 | 356 |