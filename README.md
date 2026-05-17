# App4DataPattern

App4DataPattern is a bilingual FastAPI-based web application for interactive cohesion–silhouette analytics and multivariate data-pattern exploration. The application supports URL-linked TXT datasets, automatic metric recalculation, and browser-based visualization for cluster-oriented interpretation across healthcare, sports, educational, and scholarly-performance datasets.

---

## Features

- Interactive cohesion and silhouette plots
- URL-driven reproducible visualization workflow
- Automatic detection of sequential numeric variables
- Recalculation of:
  - `mean_row`
  - `a_i` (cohesion coefficient)
  - `sil_width`
  - nearest-neighbor cluster
- Mixed-scale normalization using z-scores
- Dynamic cluster/group detection
- Bilingual interface (Chinese/English)
- Downloadable recalculated TXT datasets
- Plotly-based interactive visualization
- Lightweight FastAPI deployment

---

## Example Applications

- U.S. HCAHPS healthcare survey analysis
- Taiwan nurse-ratio monitoring
- Paris 2024 decathlon performance comparison
- Top 2% scholars in Software Engineering

---

## URL-Link Example

```text
https://your-app-url/?hospital=2&IDcode2=CA&plot_type=silhouette&title=USsurvey&data_url=https://www.raschonline.com/excelvba/USsurvey.txt&lang=en&cmc=5730687835
```

---

## Input TXT Structure

The system automatically detects:

- First column → entity ID
- Sequential numeric columns → multivariate variables
- Last column → entity label/name
- Optional metadata columns:
  - cluster
  - mean_row
  - a_i
  - sil_width
  - neighbor
  - trend

Example:

```text
ID	M1	M2	M3	cluster	name
A01	5.2	6.1	7.0	1	Hospital A
A02	4.8	5.9	6.5	1	Hospital B
```

---

## Main Metrics

### Silhouette Score

The silhouette score measures both cohesion and separation:

- close to 1 → strong cluster conformity
- near 0 → ambiguous cluster boundary
- below 0 → possible misclassification

### Cohesion Coefficient

The cohesion coefficient is defined as:

```text
c(i)=1/(1+a(i))
```

Higher values indicate stronger within-group cohesion.

---

## Installation

### Requirements

- Python 3.10+
- FastAPI
- Uvicorn
- Plotly
- python-multipart

Install dependencies:

```bash
pip install fastapi uvicorn plotly python-multipart
```

---

## Run Locally

```bash
uvicorn main:app --reload
```

Open:

```text
http://127.0.0.1:8000
```

---

## Deployment

The application can be deployed on:

- Google App Engine (GAE)
- Render
- Railway
- Docker
- Linux VPS
- Windows Server

Example deployment:

```bash
gcloud app deploy
```

---

## Project Files

```text
main.py                 FastAPI application
nurseratio2025.txt     Demo dataset
IPlist.txt             Optional IP allowlist
ip.txt                 Optional usage log
```

---

## Demonstration Datasets

The application includes examples for:

- Healthcare survey interpretation
- Nurse staffing ratio analysis
- Sports-performance clustering
- Scholarly-performance analytics

---

## Software Architecture

The workflow consists of four major modules:

1. Data input
2. Metric computation
3. Visualization
4. Export

The application automatically detects numeric columns, computes cohesion and silhouette metrics, and generates interactive Plotly-based visualizations.

---

## Citation

If you use App4DataPattern in academic work, please cite the corresponding SoftwareX article.

---

## License

MIT License

---

## GitHub Repository

https://github.com/smilechien/datapattern

---

## Author

Smile Chien and collaborators

