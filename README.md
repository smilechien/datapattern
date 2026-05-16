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
2.3 Silhouette Score as an Additional Variable
The silhouette score[12-14], also translated as the cohesion–separation score, emphasizes two core concepts used to evaluate clustering quality[12]:
	Cohesion: the average distance between a data point and all other points within the same cluster. Smaller values indicate stronger within-group compactness, as shown in Equation (1). 
	Separation: the average distance between the data point and the nearest neighboring cluster. Larger values indicate greater separation from other clusters, as shown in Equation (2). 
The formulas are defined as follows:
a(i)=\frac{1}{\mid C_I\mid-1}\sum_{j\in C_I,j\neq i}{d(i,j)}\mathrm{(1)}

b(i)={\min\funcapply}_{J\neq I}\left\{\frac{1}{\mid C_J\mid}\sum_{j\in C_J} d(i,j)\right\} \mathrm{(2)}

s\left(i\right)=\frac{b(i)-a(i)}{\max\funcapply{a(i),b(i)}}\mathrm{(3),\ for\ }\mid C_I\mid>1

If a cluster contains only one member:
s(i)=0

The mean silhouette score of a cluster is:
s=1∣CI∣i∈CIs(i) (4)

Therefore, the silhouette score ranges from −1 to 1:
-1\le s(i)\le1\ \mathrm{(5)}

Here, C_{I\ }and C_{J\ }denote the clusters associated with a(i)\ and b(i), respectively; \mid C_I\midand \mid C_J\mid\ represent the corresponding cluster sizes; and d(i,j)\ denotes the distance between data points iand j.
Interpretation of the silhouette score is as follows:
	s(i)\ close to 1: the data point is highly cohesive within its own cluster and well separated from neighboring clusters, indicating good clustering quality. 
	s(i)\ close to 0: the clustering boundary is ambiguous, making cluster assignment uncertain. 
	s(i)<0: the data point may have been assigned to an inappropriate cluster. 
2.4 Cohesion Coefficient
The cohesion term a(i)\ in Equation (1) represents the Euclidean distance within the same cluster without considering the separation effect in Equation (2). Its value ranges from 0 to infinity, where larger values indicate greater distance from the cluster center.
To normalize cohesion into a bounded metric, the cohesion coefficient is defined as:
c(i)=\frac{1}{1+a(i)}\mathrm{\ (6)}
The cohesion coefficient ranges from 0 to 1, where larger values indicate stronger cohesion within the cluster.
2.5 Different scales in columns
  App4DataPattern supports multivariate datasets in which value columns may use different scales, such as percentages, counts, scores, or rates (e.g., top 2% scholars 2025). In such cases, mean_row should not be calculated from raw values because large-scale variables may dominate the average and obscure smaller-scale indicators.
To address this issue, the application applies column-wise z-normalization before computing the overall mean and distance-based metrics. Each value is standardized as:
z = (x - column mean) / column standard deviation, (7)
The standardized mean_row is then computed as the average of z-values across selected numeric columns. Thus, mean_row becomes a standardized overall performance index rather than a raw arithmetic mean.
For mixed-scale datasets, App4DataPattern uses normalized values to compute mean_row, a_star, and sil_width, ensuring that each variable contributes comparably to cohesion and silhouette analysis.
2.6 URL-link rule
  App4DataPattern [19] supports URL-driven analysis so that users can open a specific entity’s visualization directly from a shared hyperlink [20-23]. In main.py [24], the first column is treated as the entity ID, and the last column is treated as the entity name. The IDcode2 parameter identifies the target entity to be highlighted, while hospital specifies the selected cluster or group.
A typical URL contains:
?hospital=1&IDcode2=CA&plot_type=silhouette&title=USsurvey&data_url=...&lang=en
where data_url loads an external TXT file, plot_type selects either cohesion or silhouette, title customizes the page title, and lang=en switches the interface to English. When the target ID is found, the app retrieves its numeric values, recomputes mean_row, a_star, sil_width, and neighbor if needed, and displays the entity as a red star against peer cases in the same group.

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

