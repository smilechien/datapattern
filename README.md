# datapattern
# NurseRatio Web App

A lightweight bilingual FastAPI application for visualizing nurse staffing ratio time-series data using cohesion and silhouette analysis.

The application supports:
- English and Chinese interfaces
- Flexible monthly time columns
- TXT upload and recalculation
- Silhouette and cohesion plots
- Dynamic cluster grouping
- Demo mode and administrator CMC control
- Downloadable recalculated TXT files

---

# Features

## 1. Flexible Time-Series Columns

The app automatically detects sequential monthly/time columns between:

Column 2 → column before mean_row

Therefore datasets are not restricted to 12 months.

Examples supported:

- A01–A06
- A01–A12
- M1–M24
- 2024Q1–2025Q4

---

# 2. Automatic Computation

The system computes:

| Column | Meaning |
|---|---|
| mean_row | Mean time-series value |
| a_i | Cohesion index (1/(1+a)) |
| sil_width | Silhouette score |
| neighbor | Nearest neighboring cluster |

---

# 3. Bilingual Interface

Use:

`&lang=en`

for English mode.

Otherwise Traditional Chinese is used.

Example:

`http://127.0.0.1:8000/?lang=en`

---

# 4. TXT Upload

Users can upload TXT files directly from the homepage.

Required columns:

- IDcode2
- cluster
- time-series columns

Optional precomputed columns:

- mean_row
- a_i
- sil_width
- neighbor

If missing, the system recalculates them automatically.

---

# 5. Dynamic Group Detection

Cluster buttons are generated automatically from the uploaded dataset.

Example:

- Group 1
- Group 2
- Group 3
- Group 4

No fixed cluster number is required.

---

# 6. Administrator CMC Control

A light-blue CMC control panel is included.

Features:
- One-time CMC validation
- Demo mode without CMC
- IP whitelist support
- Persistent `cmc_true=1`

Default passcode:

`2025`

---

# 7. Demo Dataset Download

Administrators can download:

`nurseratio2025.txt`

as a reusable example dataset.

---

# Example URL

## English

`http://127.0.0.1:8000/?hospital=1&IDcode2=CA&switch=Y&plot_type=silhouette&title=USsurvey&data_url=https://www.raschonline.com/excelvba/USsurvey.txt&lang=en`

## Chinese

`http://127.0.0.1:8000/?hospital=1&IDcode2=0401180014&switch=Y&plot_type=silhouette&title=護病比`

---

# Installation

## Create virtual environment

```bash
python -m venv venv
```

## Activate

### Windows

```bash
venv\Scripts\activate
```

### Linux/macOS

```bash
source venv/bin/activate
```

---

# Install Dependencies

```bash
pip install fastapi uvicorn pandas numpy plotly python-multipart requests
```

---

# Run App

```bash
python main.py
```

Open browser:

`http://127.0.0.1:8000`

---

# File Structure

```text
project/
│
├── main.py
├── nurseratio2025.txt
├── IPlist.txt
├── ip.txt
└── README.md
```

---

# Data Format Example

```text
IDcode2	A01	A02	A03	A04	cluster
CA	7.1	7.2	7.3	7.4	1
TX	6.8	6.9	7.0	7.2	2
NY	7.5	7.4	7.6	7.7	1
```

---

# Notes

- `0.0.0.0` is a bind address, not a browser URL.
- Use `http://127.0.0.1:8000` instead.
- `lang=en` forces English UI labels.
- The app supports both local TXT files and remote TXT URLs.

---

# Technologies

- FastAPI
- Plotly
- Pandas
- NumPy
- HTML/CSS
- JavaScript

---

# License

MIT License

---

# Author

Developed for nurse staffing ratio visualization and silhouette-based cluster exploration using flexible bilingual web interfaces.

