# main.py — nurseratio2025.asp Python 版
# 結果頁提供兩顆按鈕切換：內聚係數圖 / 輪廓分數圖

from fastapi import FastAPI, Form, Request, UploadFile, File
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from pathlib import Path
import html as html_lib
from urllib.parse import urlencode, urlparse
from urllib.request import urlopen, Request as UrlRequest
import math
import json
import re
from datetime import date

app = FastAPI()

# 資料檔：請放在 main.py 同一層
DATA_FILE = Path(__file__).resolve().parent / "nurseratio2025.txt"

# ---------- CMC / first-use gate ----------
# Optional files copied beside main.py:
#   IPlist.txt : one allowed IP per line; allowed IPs can run without CMC.
#   ip.txt     : tab-separated log: IP, recent_date, total_count, last_cmc.
IP_ALLOW_FILE = Path(__file__).resolve().parent / "IPlist.txt"
IP_LOG_FILE = Path(__file__).resolve().parent / "ip.txt"
CMC_TRUE_VALUE = "1"
RUN_PASSCODE = "2025" if "RUN_PASSCODE" not in globals() else RUN_PASSCODE


def client_ip(request: Request) -> str:
    """Best-effort client IP for local/GAE/reverse-proxy deployment."""
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        return xff.split(",")[0].strip()
    xreal = request.headers.get("x-real-ip", "")
    if xreal:
        return xreal.strip()
    return request.client.host if request.client else ""


def read_ip_allowlist() -> set[str]:
    if not IP_ALLOW_FILE.exists():
        return set()
    try:
        out = set()
        for line in IP_ALLOW_FILE.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            out.add(s.split()[0])
        return out
    except Exception:
        return set()


def read_ip_log() -> dict[str, dict]:
    if not IP_LOG_FILE.exists():
        return {}
    out = {}
    try:
        for line in IP_LOG_FILE.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            ip = parts[0].strip() if parts else ""
            if not ip:
                continue
            out[ip] = {
                "date": parts[1].strip() if len(parts) > 1 else "",
                "count": int(parts[2]) if len(parts) > 2 and parts[2].strip().isdigit() else 0,
                "last_cmc": parts[3].strip() if len(parts) > 3 else "NA",
            }
    except Exception:
        return out
    return out


def write_ip_log(log: dict[str, dict]) -> None:
    lines = []
    for ip in sorted(log):
        rec = log[ip]
        lines.append(f"{ip}\t{rec.get('date','')}\t{int(rec.get('count',0))}\t{rec.get('last_cmc','NA')}")
    try:
        IP_LOG_FILE.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    except Exception:
        pass


def update_ip_log(ip: str, cmc_value: str = "NA") -> None:
    if not ip:
        return
    log = read_ip_log()
    rec = log.get(ip, {"date": "", "count": 0, "last_cmc": "NA"})
    rec["date"] = date.today().isoformat()
    rec["count"] = int(rec.get("count", 0)) + 1
    if cmc_value:
        rec["last_cmc"] = cmc_value
    log[ip] = rec
    write_ip_log(log)


def validate_cmc(cmc: str, ip: str) -> tuple[bool, str]:
    """
    Gate rule:
    - allowlisted IP passes without CMC;
    - cmc_true=1 in a generated link passes;
    - CMC 'test' is allowed only once per IP;
    - admin passcode 2025 or any 10-digit CMC passes.
    """
    val = (cmc or "").strip()
    if val == CMC_TRUE_VALUE:
        return True, "cmc_true"
    if ip in read_ip_allowlist():
        return True, "ip_allow"
    if not val:
        return False, "missing"
    if val.lower() == "test":
        rec = read_ip_log().get(ip, {})
        if str(rec.get("last_cmc", "")).lower() == "test":
            return False, "test_used"
        update_ip_log(ip, "test")
        return True, "test"
    if val == RUN_PASSCODE or (val.isdigit() and len(val) == 10):
        update_ip_log(ip, "CMC")
        return True, "cmc"
    return False, "invalid"


def has_cmc_access(request: Request, cmc: str = "", cmc_true: str = "", allow_first_free: bool = False) -> tuple[bool, str]:
    ip = client_ip(request)
    if (cmc_true or "").strip() == CMC_TRUE_VALUE:
        return True, "cmc_true"
    ok, reason = validate_cmc(cmc, ip)
    if ok:
        return True, reason
    if allow_first_free and ip:
        log = read_ip_log()
        if ip not in log:
            update_ip_log(ip, "FIRST_FREE")
            return True, "first_free"
    return False, reason


def cmc_message(reason: str, is_en: bool = False) -> str:
    if reason == "test_used":
        return "The test CMC has already been used once for this IP." if is_en else "test CMC 已在此 IP 使用過一次。"
    if reason in ("missing", "invalid"):
        return "Please enter a valid CMC, type test once, or use the Demo button." if is_en else "請輸入有效 CMC、輸入 test 試用一次，或使用 Demo 按鈕。"
    return "CMC validation failed." if is_en else "CMC 驗證失敗。"


def preserve_cmc_param(params: dict, cmc_passed: bool) -> dict:
    """Add cmc_true=1 to generated links after access was validated."""
    if cmc_passed:
        params["cmc_true"] = CMC_TRUE_VALUE
    return params


# ---------- bilingual font mode ----------
# The final column in nurseratio2025.txt is treated as the hospital/name label.
# English-only labels use an English web font; Chinese/Japanese/Korean labels use
# the same Chinese font family used by the web page.
EN_FONT_FAMILY = "Arial, Helvetica, sans-serif"
ZH_FONT_FAMILY = "Microsoft JhengHei, Noto Sans TC, PingFang TC, Heiti TC, sans-serif"


def contains_cjk(text: str) -> bool:
    """Return True when text contains Chinese/Japanese/Korean characters."""
    return any("\u4e00" <= ch <= "\u9fff" or "\u3400" <= ch <= "\u4dbf" for ch in (text or ""))


def is_english_label(text: str) -> bool:
    """Detect whether a label is English/Latin rather than Chinese."""
    text = (text or "").strip()
    if not text:
        return False
    if contains_cjk(text):
        return False
    letters = [ch for ch in text if ch.isalpha()]
    return bool(letters) and all(ord(ch) < 128 for ch in letters)


def label_font_family(text: str) -> str:
    """Choose the Plotly/web font according to the language of the final column."""
    return EN_FONT_FAMILY if is_english_label(text) else ZH_FONT_FAMILY


# ---------- helpers ----------

def smart_split(s: str):
    """
    模擬 ASP SmartSplit：
    優先 tab，其次逗號/分號，最後空白（多空白合併）。
    """
    s = s.strip()
    if "\t" in s:
        sep = "\t"
    elif "," in s:
        sep = ","
    elif ";" in s:
        sep = ";"
    else:
        s = s.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
        while "  " in s:
            s = s.replace("  ", " ")
        sep = " "
    if not s:
        return []
    return s.split(sep)


def to_num(x):
    """模擬 ASP ToNum：轉 float，失敗則 0。"""
    try:
        return float(x)
    except Exception:
        return 0.0




def is_number_text(x: str) -> bool:
    try:
        float((x or "").strip())
        return True
    except Exception:
        return False


def first_data_rows(lines, max_rows: int = 30):
    rows = []
    for line in lines[1:]:
        line = line.strip()
        if not line:
            continue
        rows.append(line.split("\t"))
        if len(rows) >= max_rows:
            break
    return rows


def detect_data_structure(lines):
    """
    Detect flexible time columns and metric columns.
    Time columns are the consecutive numeric/date-like columns starting from
    the 2nd column (index 1), stopping before mean_row or before the first
    non-time/metric column. This allows A01-A12, M1-M24, 202401-202412, etc.
    """
    if not lines or not lines[0].strip():
        raise ValueError("Data file has no header row.")

    headers = lines[0].rstrip("\n").split("\t")
    hmap = {h.strip().lower(): i for i, h in enumerate(headers)}

    mean_idx = hmap.get("mean_row")
    ai_idx = hmap.get("a_i")
    sil_idx = hmap.get("sil_width")
    cluster_idx = hmap.get("cluster")
    neighbor_idx = hmap.get("neighbor")
    label_idx = len(headers) - 1

    metric_names = {"mean_row", "a_i", "sil_width", "cluster", "neighbor"}
    rows = first_data_rows(lines)

    time_indices = []
    for i in range(1, len(headers)):
        h = headers[i].strip()
        hl = h.lower()
        if mean_idx is not None and i >= mean_idx:
            break
        if hl in metric_names:
            break
        # Prefer sequential column names containing digits (A01, A02, M1, 202501...)
        # but verify that the data values are numeric.
        has_digit = bool(re.search(r"\d", h))
        numeric_values = [is_number_text(r[i]) for r in rows if len(r) > i]
        mostly_numeric = bool(numeric_values) and (sum(numeric_values) / len(numeric_values) >= 0.8)
        if has_digit and mostly_numeric:
            time_indices.append(i)
        elif time_indices:
            break

    # Fallback: when mean_row exists, treat every column between ID and mean_row as time.
    if not time_indices and mean_idx is not None and mean_idx > 1:
        time_indices = list(range(1, mean_idx))

    if not time_indices:
        raise ValueError("Cannot detect time columns. Time columns should start from the 2nd column and contain digits in their headers, such as A01, A02, ...")

    # Infer metric positions when the headers are absent but the original order is used.
    end_time = time_indices[-1] + 1
    if mean_idx is None and len(headers) > end_time:
        mean_idx = end_time
    if ai_idx is None and len(headers) > end_time + 1:
        ai_idx = end_time + 1
    if sil_idx is None and len(headers) > end_time + 2:
        sil_idx = end_time + 2
    if cluster_idx is None and len(headers) > end_time + 3:
        cluster_idx = end_time + 3
    if neighbor_idx is None and len(headers) > end_time + 4:
        neighbor_idx = end_time + 4

    required = {"mean_row": mean_idx, "a_i": ai_idx, "sil_width": sil_idx, "cluster": cluster_idx}
    missing = [k for k, v in required.items() if v is None]
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))

    return {
        "headers": headers,
        "time_indices": time_indices,
        "mean_idx": mean_idx,
        "ai_idx": ai_idx,
        "sil_idx": sil_idx,
        "cluster_idx": cluster_idx,
        "neighbor_idx": neighbor_idx,
        "label_idx": label_idx,
        "time_headers": [headers[i] for i in time_indices],
    }


def row_values(cols, indices):
    return [to_num(cols[i]) if len(cols) > i else 0.0 for i in indices]


def euclidean(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def mean_or_zero(values):
    return sum(values) / len(values) if values else 0.0


def cluster_sort_key(x):
    """Stable sort for numeric or text cluster IDs."""
    try:
        return (0, float(str(x)))
    except Exception:
        return (1, str(x))


def normalize_cluster_id(x) -> str:
    x = (str(x) if x is not None else "").strip()
    try:
        fv = float(x)
        return str(int(fv)) if fv.is_integer() else str(fv)
    except Exception:
        return x


def detect_cluster_values(lines):
    """Return sorted cluster/category IDs found in the TXT data."""
    try:
        st = detect_data_structure(lines)
        cluster_idx = st["cluster_idx"]
    except Exception:
        return ["1", "2", "3"]
    vals = []
    for line in lines[1:]:
        if not line or not line.strip():
            continue
        cols = line.split("\t")
        if len(cols) > cluster_idx:
            v = normalize_cluster_id(cols[cluster_idx])
            if v and v not in vals:
                vals.append(v)
    vals = sorted(vals, key=cluster_sort_key)
    return vals or ["1", "2", "3"]


def group_display_name(cluster_id: str, is_en: bool) -> str:
    cluster_id = str(cluster_id)
    return f"Group {cluster_id}" if is_en else f"群組 {cluster_id}"


def render_group_radios(cluster_values, selected="1", is_en=False):
    """Build radio buttons based on distinct cluster/category values in the TXT."""
    if not cluster_values:
        cluster_values = ["1", "2", "3"]
    selected = normalize_cluster_id(selected or cluster_values[0])
    str_vals = [normalize_cluster_id(x) for x in cluster_values]
    parts = []
    for i, cl in enumerate(str_vals):
        checked = " checked" if cl == selected or (i == 0 and selected not in str_vals) else ""
        rid = "group_" + re.sub(r"[^A-Za-z0-9_-]+", "_", cl)
        label = group_display_name(cl, is_en)
        parts.append(
            f'<input type="radio" id="{rid}" name="hospital" value="{html_lib.escape(cl)}"{checked} '
            f'style="transform:scale(1.5); margin-right:6px;">\n'
            f'        <label for="{rid}">{html_lib.escape(label)}</label>&nbsp;&nbsp;'
        )
    return "\n        ".join(parts)


def recalculate_metrics_text(lines):
    """
    Return a downloadable TXT with flexible mean_row, a_i, sil_width, and neighbor recomputed.

    Definitions intentionally follow the current main.py monthly-distance rule:
      - mean_row: mean of detected time columns.
      - a_i: cohesion = 1 / (1 + mean within-cluster Euclidean distance).
      - sil_width: (b_i - a_raw) / max(a_raw, b_i).
      - neighbor: the nearest other cluster, i.e., the cluster with the smallest
        mean Euclidean distance b_i from the current row.
    """
    st = detect_data_structure(lines)
    headers = st["headers"]
    time_indices = st["time_indices"]
    cluster_idx = st["cluster_idx"]
    label_idx = st["label_idx"]
    neighbor_idx = st["neighbor_idx"]
    label_header = headers[label_idx] if label_idx is not None and label_idx < len(headers) else "label"

    records = []
    for line in lines[1:]:
        line = line.strip()
        if not line:
            continue
        cols = line.split("\t")
        if len(cols) <= max(time_indices + [cluster_idx]):
            continue
        vec = row_values(cols, time_indices)
        cluster = str(int(to_num(cols[cluster_idx]))) if cols[cluster_idx].strip() else ""
        records.append({
            "id": cols[0].strip() if cols else "",
            "vec": vec,
            "cluster": cluster,
            "label": cols[label_idx].strip() if len(cols) > label_idx else "",
        })

    if not records:
        raise ValueError("No valid data rows to recalculate.")

    # Pairwise distance matrix; simple and stable for this small hospital dataset.
    n = len(records)
    dist = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d = euclidean(records[i]["vec"], records[j]["vec"])
            dist[i][j] = dist[j][i] = d

    out_header = [headers[0]] + [headers[i] for i in time_indices] + ["mean_row", "a_i", "sil_width", "cluster", "neighbor", label_header]
    out_lines = ["\t".join(out_header)]

    clusters = sorted({r["cluster"] for r in records if r["cluster"]})
    for i, r in enumerate(records):
        same = [j for j, rr in enumerate(records) if j != i and rr["cluster"] == r["cluster"]]
        a = mean_or_zero([dist[i][j] for j in same])
        best_b = None
        best_cluster = ""
        # neighbor = nearest other cluster used as b_i in the silhouette formula.
        # Tie-break: smaller numeric cluster id first when possible, otherwise lexical order.
        def _cluster_sort_key(x):
            try:
                return (0, float(x))
            except Exception:
                return (1, str(x))
        for cl in sorted(clusters, key=_cluster_sort_key):
            if cl == r["cluster"]:
                continue
            idxs = [j for j, rr in enumerate(records) if rr["cluster"] == cl]
            if not idxs:
                continue
            b = mean_or_zero([dist[i][j] for j in idxs])
            if best_b is None or b < best_b:
                best_b = b
                best_cluster = cl
        if best_b is None:
            sil = 0.0
        else:
            denom = max(a, best_b)
            sil = (best_b - a) / denom if denom > 0 else 0.0
        cohesion = 1.0 / (1.0 + a) if a >= 0 else 0.0
        mean_row = mean_or_zero(r["vec"])
        vals = [r["id"]] + [f"{v:g}" for v in r["vec"]] + [
            f"{mean_row:.2f}",
            f"{cohesion:.2f}",
            f"{sil:.2f}",
            r["cluster"],
            best_cluster,
            r["label"],
        ]
        out_lines.append("\t".join(vals))
    return "\n".join(out_lines) + "\n"


RUN_PASSCODE = "2025"


def is_english_ui(lang: str = "") -> bool:
    """Force English UI with ?lang=en or hidden form field lang=en."""
    return (lang or "").strip().lower().startswith("en")


def ui_strings(is_en: bool, page_title: str = "") -> dict:
    """All visible UI labels that must switch between Chinese and English."""
    t = clean_title(page_title or ("USsurvey" if is_en else "護病比"))
    if is_en:
        return {
            "html_lang": "en",
            "assessment": f"{t} Assessment",
            "level_label": "Group:",
            "group1": "Group 1",
            "group2": "Group 2",
            "group3": "Group 3",
            "period_label": f"{t} time series:",
            "cohesion_btn": "Cohesion Plot",
            "silhouette_btn": "Silhouette Plot",
            "lookup_btn": f"Search {t}",
            "id_label": "ID code:",
            "recalc_title": "Recalculate mean_row / a_i / sil_width / neighbor",
            "recalc_desc": "Detect sequential numeric time columns from the second column, recalculate mean_row, a_i/a*, sil_width, and neighbor, then download a TXT file that can be uploaded or used as data_url later.",
            "upload_txt": "Upload TXT:",
            "compute_download": "Compute sil / a* / neighbor and download TXT",
            "demo_download": "Download demo TXT",
            "language_line": "Language: English",
            "summary": "Summary",
            "level_line": f"{t} group",
            "series_line": f"{t} series",
            "switch_mode": "Switch mode:",
            "percentile": "Percentile",
            "percentile_sub": "Percentile within the same group",
            "cohesion_metric": "Cohesion fit",
            "cohesion_sub": "Abnormal < 0.2",
            "sil_metric": "Silhouette fit",
            "sil_sub": "Abnormal < -0.2",
            "sample_size": "Norm sample size",
            "sample_sub": "Sample size in the same group",
            "back": "🔙 Back",
            "target": "Target",
            "custom_target": f"Custom {t}",
            "ref_name": "Reference cases",
            "id_hover": "ID",
            "label_hover": "Label",
            "mean": "Mean",
            "cohesion": "Cohesion",
            "silhouette": "Silhouette",
            "plot_suffix": "higher x = better fit",
        }
    return {
        "html_lang": "zh-Hant",
        "assessment": f"{t}的評估",
        "level_label": "醫院層級:",
        "group1": "醫學中心",
        "group2": "區域醫院",
        "group3": "地區醫院",
        "period_label": f"12個月{t}:",
        "cohesion_btn": "畫內聚係數圖",
        "silhouette_btn": "畫輪廓分數圖",
        "lookup_btn": f"查醫院{t}",
        "id_label": "醫院健保碼:",
        "recalc_title": "重新計算 mean_row / a_i / sil_width / neighbor",
        "recalc_desc": "偵測第2欄起連續含數字的時間欄位，依 cluster 重新計算 mean_row、a_i/a*、sil_width、neighbor，並下載可再上傳使用的 TXT。",
        "upload_txt": "上傳TXT:",
        "compute_download": "計算 sil / a* / neighbor 並下載TXT",
        "demo_download": "下載 demo TXT",
        "language_line": "語言：中文",
        "summary": "摘要表",
        "level_line": f"{t}層級",
        "series_line": f"{t}序列",
        "switch_mode": "切換模式:",
        "percentile": "百分位",
        "percentile_sub": "位於同層級醫院中的百分位",
        "cohesion_metric": "聚內係數契合度 (Cohesion)",
        "cohesion_sub": "異常 < 0.2",
        "sil_metric": "輪廓分數契合度 (Silhouette)",
        "sil_sub": "異常 < -0.2",
        "sample_size": "常模樣本數",
        "sample_sub": "同層級醫院樣本數",
        "back": "🔙 返回重新輸入",
        "target": "目標點",
        "custom_target": f"自填{t}",
        "ref_name": "常模醫院",
        "id_hover": "健保碼",
        "label_hover": "標籤",
        "mean": "均值",
        "cohesion": "內聚係數",
        "silhouette": "輪廓分數",
        "plot_suffix": "縱座標類盒形圖;橫座標愈右=愈符常模",
    }


def read_data_file(data_url: str = "", data_file: str = ""):
    """
    Read the tab-delimited data.
    Priority:
      1) data_url= https/http link to a TXT file
      2) data_file= local TXT filename in the app folder
      3) default ./nurseratio2025.txt
    """
    text = None
    data_url = (data_url or "").strip()
    data_file = (data_file or "").strip()

    if data_url:
        try:
            parsed = urlparse(data_url)
            if parsed.scheme not in ("http", "https"):
                return None
            req = UrlRequest(data_url, headers={"User-Agent": "nurseratio2025-app/1.0"})
            with urlopen(req, timeout=12) as resp:
                raw = resp.read(5 * 1024 * 1024)
            text = raw.decode("utf-8-sig", errors="replace")
        except Exception:
            return None
    else:
        try:
            if data_file:
                safe_name = Path(data_file).name
                data_path = Path(__file__).resolve().parent / safe_name
            else:
                data_path = DATA_FILE
            text = data_path.read_text(encoding="utf-8-sig")
        except Exception:
            return None

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.split("\n")


async def read_uploaded_txt(upload_file: UploadFile | None):
    """Read an uploaded TXT file from the recalculation form."""
    if upload_file is None or not getattr(upload_file, "filename", ""):
        return None
    name = Path(upload_file.filename).name
    if not name.lower().endswith(".txt"):
        raise ValueError("Only .txt upload is allowed.")
    raw = await upload_file.read()
    if len(raw) > 5 * 1024 * 1024:
        raise ValueError("Uploaded TXT is larger than 5 MB.")
    text = raw.decode("utf-8-sig", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.split("\n")


def clean_title(title: str) -> str:
    title = (title or "護病比").strip()
    return title[:40] if title else "護病比"


def title_replace(text: str, title: str) -> str:
    return text.replace("護病比", clean_title(title))


def render_error(message: str) -> HTMLResponse:
    """單純錯誤頁面"""
    html = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head><meta charset="UTF-8"><title>錯誤</title></head>
<body style="font-family:Arial,sans-serif;background:#eee;padding:40px;font-size:20px;">
  <p>{html_lib.escape(message)}</p>
  <p><a href="/">🔙 返回</a></p>
</body>
</html>"""
    return HTMLResponse(content=html)


# ---------- 首頁表單（原 ASP isSubmitted = False） ----------

FORM_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-Hant" xmlns="http://www.w3.org/1999/xhtml">
<head>
  <meta charset="UTF-8" />
  <title>iHELP system – Scatter Plot with Highlight</title>
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />

  <style>
    body { background:#eee; }
    .summary-text { font-size:24px; line-height:1.8; margin-bottom:10px; }
    .summary-section { margin:20px 0 10px; }
    fieldset { padding:20px; border:2px solid #ccc; border-radius:10px; }
    .controls { display:flex; align-items:center; gap:12px; margin-top:18px; flex-wrap:wrap; }
    .btn {
      font-size:1.1em; padding:10px 20px;
      color:#fff; border:0; border-radius:5px;
      cursor:pointer; text-decoration:none; display:inline-block;
    }
    .btn-blue { background:#2196F3; }
    .btn-orange { background:#FF9800; }
    .btn-green { background:#008000; }
    .btn-purple { background:#6f42c1; }
    .cmc-panel { margin-top:12px; padding:12px; background:#e6f4ff; border:2px solid #7bb6ff; border-radius:8px; }
    #cmc { background:#e6f4ff; border:2px solid #7bb6ff; }
  </style>
</head>
<body>
  <form action="/" method="post" style="max-width:860px; margin:30px auto; font-size:1.2em; font-family:Arial,sans-serif;">
    <fieldset>
      <legend style="font-size:1.4em; font-weight:bold;">護病比的評估</legend>

      <div style="text-align:center; font-size:24px;">
        <label>醫院層級:</label>
        {group_radios_html}
      </div><br>

      <label>12個月護病比:</label>
      <textarea id="nurseratio" name="nurseratio"
        style="width:100%; height:120px; padding:10px; font-size:26px; background:#d4ffb2; color:#000;">6.4\t7\t7.1\t7.4\t7.3\t7.3\t7.3\t7.1\t7.2\t7.2\t7.3\t7.3</textarea>

      <div class="controls">
        <button type="submit" name="plot_type" value="cohesion"   class="btn btn-blue">畫內聚係數圖</button>
        <button type="submit" name="plot_type" value="silhouette" class="btn btn-orange">畫輪廓分數圖</button>
        <button type="submit" name="plot_type" value="IDcode"     class="btn btn-green">查醫院護病比</button>

        <label for="IDcode2">醫院健保碼:</label>
        <input type="text" id="IDcode2" name="IDcode2" value="0401180014" size="12"
               style="height: 60px; padding:10px; font-size:28px; background:#d4ffb2; color:#000;">
      </div>

      <div class="cmc-panel">
        <label for="cmc">CMC / test:</label>
        <input type="password" id="cmc" name="cmc" value="" size="16"
               placeholder="type test once or enter CMC"
               style="height:38px; padding:6px; font-size:18px; color:#000;">
        <span style="font-size:14px; color:#555;">Use <b>test</b> once, or enter CMC. Demo does not require CMC.</span>
        <button type="submit" name="plot_type" value="demo" class="btn btn-purple">Demo</button>
      </div>

      <input type="hidden" id="switch" name="switch" value="1">
      <input type="hidden" id="cmc_true" name="cmc_true" value="{cmc_true_html}">
      <input type="hidden" id="title" name="title" value="{title_html}">
      <input type="hidden" id="data_url" name="data_url" value="{data_url_html}">
      <input type="hidden" id="data_file" name="data_file" value="{data_file_html}">
    </fieldset>
  </form>


  <form action="/recalculate" method="post" enctype="multipart/form-data" style="max-width:860px; margin:10px auto 30px; font-size:1.1em; font-family:Arial,sans-serif;">
    <fieldset>
      <legend style="font-size:1.2em; font-weight:bold;">重新計算 mean_row / a_i / sil_width / neighbor</legend>
      <div class="summary-text" style="font-size:18px;">
        偵測第2欄起連續含數字的時間欄位，依 cluster 重新計算 mean_row、a_i/a*、sil_width、neighbor，並下載可再上傳使用的 TXT。
      </div>
      <label for="upload_file">上傳TXT:</label>
      <input type="file" id="upload_file" name="upload_file" accept=".txt,text/plain"
             style="font-size:16px; background:#fff; padding:6px; border:1px solid #ccc; border-radius:5px;">
      <br><br>
      <label for="passcode">Passcode:</label>
      <input type="password" id="passcode" name="passcode" value="" size="12"
             style="height:36px; padding:6px; font-size:18px; background:#fff3cd; color:#000;">
      <button type="submit" class="btn btn-green">計算 sil / a* / neighbor 並下載TXT</button>
      <button type="submit" formaction="/download_demo" formmethod="post" class="btn btn-blue">下載 demo TXT</button>
      <input type="hidden" name="title" value="{title_html}">
      <input type="hidden" name="data_url" value="{data_url_html}">
      <input type="hidden" name="data_file" value="{data_file_html}">
    </fieldset>
  </form>
</body>
</html>
"""


def render_form(title: str = "護病比", data_url: str = "", data_file: str = "", lang: str = "", selected_hospital: str = "1", cmc_true: str = "") -> str:
    t = clean_title(title)
    is_en = is_english_ui(lang)
    ui = ui_strings(is_en, t)
    form_lines = read_data_file(data_url=data_url, data_file=data_file)
    cluster_values = detect_cluster_values(form_lines) if form_lines else ["1", "2", "3"]
    group_radios_html = render_group_radios(cluster_values, selected_hospital, is_en)
    html = title_replace(FORM_HTML_TEMPLATE, t).replace("{group_radios_html}", group_radios_html)
    # Switch homepage UI text when ?lang=en.
    if is_en:
        repl = {
            'lang="zh-Hant"': 'lang="en"',
            '護病比的評估': ui['assessment'],
            f'{t}的評估': ui['assessment'],
            '醫院層級:': ui['level_label'],
            '醫學中心': ui['group1'],
            '區域醫院': ui['group2'],
            '地區醫院': ui['group3'],
            f'12個月{t}:': ui['period_label'],
            '畫內聚係數圖': ui['cohesion_btn'],
            '畫輪廓分數圖': ui['silhouette_btn'],
            f'查醫院{t}': ui['lookup_btn'],
            '醫院健保碼:': ui['id_label'],
            '重新計算 mean_row / a_i / sil_width / neighbor': ui['recalc_title'],
            '偵測第2欄起連續含數字的時間欄位，依 cluster 重新計算 mean_row、a_i/a*、sil_width、neighbor，並下載可再上傳使用的 TXT。': ui['recalc_desc'],
            '上傳TXT:': ui['upload_txt'],
            '計算 sil / a* / neighbor 並下載TXT': ui['compute_download'],
            '下載 demo TXT': ui['demo_download'],
            'Use <b>test</b> once, or enter CMC. Demo does not require CMC.': 'Use <b>test</b> once, or enter CMC. Demo does not require CMC.',
            'Demo': 'Demo',
        }
        for a, b in repl.items():
            html = html.replace(a, b)
    html = html.replace("{title_html}", html_lib.escape(t)).replace("{data_url_html}", html_lib.escape(data_url or "")).replace("{data_file_html}", html_lib.escape(data_file or "")).replace("{cmc_true_html}", html_lib.escape(cmc_true or ""))
    # Preserve lang through both POST forms.
    hidden_get = f'<input type="hidden" id="lang" name="lang" value="{html_lib.escape(lang or "")}">'
    hidden_post = f'<input type="hidden" name="lang" value="{html_lib.escape(lang or "")}">'
    html = html.replace('<input type="hidden" id="switch" name="switch" value="1">', '<input type="hidden" id="switch" name="switch" value="1">\n      ' + hidden_get)
    data_file_hidden = '<input type="hidden" name="data_file" value="' + html_lib.escape(data_file or "") + '">'
    html = html.replace(data_file_hidden, data_file_hidden + '\n      ' + hidden_post)
    return html



@app.get("/data/{filename}", response_class=PlainTextResponse)
async def get_data_file(filename: str):
    """Expose bundled TXT files so they can also be used as data_url links."""
    safe_name = Path(filename).name
    if not safe_name.lower().endswith(".txt"):
        return PlainTextResponse("Only .txt files are allowed.", status_code=400)
    data_path = Path(__file__).resolve().parent / safe_name
    if not data_path.exists():
        return PlainTextResponse("Data file not found.", status_code=404)
    return PlainTextResponse(data_path.read_text(encoding="utf-8-sig"), media_type="text/plain; charset=utf-8")


@app.post("/download_demo")
async def download_demo_txt(
    passcode: str = Form(""),
    title: str = Form("護病比"),
    lang: str = Form(""),
    cmc: str = Form(""),
    cmc_true: str = Form(""),
):
    """Administrator-only demo TXT download for bundled nurseratio2025.txt."""
    if (passcode or "").strip() != RUN_PASSCODE:
        return render_error("❌ Passcode is incorrect.")
    data_path = DATA_FILE
    if not data_path.exists():
        return render_error("❌ Demo file nurseratio2025.txt was not found beside main.py.")
    try:
        text = data_path.read_text(encoding="utf-8-sig")
    except Exception as e:
        return render_error(f"❌ Cannot read demo TXT: {e}")
    filename = "nurseratio2025_demo.txt"
    headers = {"Content-Disposition": f"attachment; filename={filename}"}
    return Response(content=text, media_type="text/plain; charset=utf-8", headers=headers)


@app.post("/recalculate")
async def recalculate_txt(
    passcode: str = Form(""),
    title: str = Form("護病比"),
    data_url: str = Form(""),
    data_file: str = Form(""),
    lang: str = Form(""),
    upload_file: UploadFile | None = File(None),
):
    if (passcode or "").strip() != RUN_PASSCODE:
        return render_error("❌ Passcode is incorrect." if not is_english_ui(lang) else "❌ Passcode is incorrect.")

    try:
        uploaded_lines = await read_uploaded_txt(upload_file)
    except Exception as e:
        return render_error(f"❌ Cannot read uploaded TXT: {e}")

    # Priority: uploaded TXT > data_url/data_file > default nurseratio2025.txt
    lines = uploaded_lines if uploaded_lines is not None else read_data_file(data_url=data_url, data_file=data_file)
    if lines is None:
        return render_error("❌ Cannot open data file. Upload a TXT file, or check data_url / data_file.")
    try:
        text = recalculate_metrics_text(lines)
    except Exception as e:
        return render_error(f"❌ Cannot recalculate metrics: {e}")
    filename = f"{clean_title(title)}_with_metrics.txt"
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{urlencode({'x': filename})[2:]}"}
    return Response(content=text, media_type="text/plain; charset=utf-8", headers=headers)


@app.get("/", response_class=HTMLResponse)
async def show_form(request: Request):
    """
    GET：
      - 沒 query string → 顯示表單
      - 有 ?plot_type=... → 直接跑結果頁（支援 cohesion / silhouette / IDcode）
    """
    q = request.query_params
    plot_type = (q.get("plot_type") or "").lower()
    page_title = clean_title(q.get("title", "護病比"))
    data_url = q.get("data_url", q.get("data", ""))
    data_file = q.get("data_file", "")
    lang = q.get("lang", "")
    cmc_true = q.get("cmc_true", "")

    if not plot_type:
        return HTMLResponse(content=render_form(page_title, data_url, data_file, lang, q.get("hospital", "1"), cmc_true))

    return await process(
        request=request,
        hospital=q.get("hospital", "1"),
        nurseratio=q.get("nurseratio", ""),
        plot_type=plot_type,
        IDcode2=q.get("IDcode2", ""),
        switch=q.get("switch", ""),
        title=page_title,
        data_url=data_url,
        data_file=data_file,
        lang=lang,
        cmc=q.get("cmc", ""),
        cmc_true=cmc_true,
    )


# ---------- 表單送出處理（原 ASP isSubmitted = True） ----------

@app.post("/", response_class=HTMLResponse)
async def process(
    request: Request,
    hospital: str = Form("1"),
    nurseratio: str = Form(""),
    plot_type: str = Form("cohesion"),
    IDcode2: str = Form(""),
    switch: str = Form(""),
    title: str = Form("護病比"),
    data_url: str = Form(""),
    data_file: str = Form(""),
    lang: str = Form(""),
    cmc: str = Form(""),
    cmc_true: str = Form(""),
):
    page_title = clean_title(title)
    is_en = is_english_ui(lang)
    ui = ui_strings(is_en, page_title)
    original_plot_type = (plot_type or "").lower()

    # Demo button: run the default ID without requiring CMC.
    if original_plot_type == "demo":
        plot_type = "silhouette"
        original_plot_type = "silhouette"
        IDcode2 = IDcode2 or "0401180014"
        switch = "Y"
        cmc_true = CMC_TRUE_VALUE

    # CMC gate: normal links/forms need CMC, allowlisted IP, cmc_true, or first free read.
    cmc_ok, cmc_reason = has_cmc_access(
        request,
        cmc=cmc,
        cmc_true=cmc_true,
        allow_first_free=True
    )
    if not cmc_ok:
        return render_error(cmc_message(cmc_reason, is_en))


    metric_type = original_plot_type
    if metric_type not in ("cohesion", "silhouette"):
        metric_type = "cohesion"

    content = (nurseratio or "").strip()

    if not content and not IDcode2:
        return render_error("❌ No content provided.")

    content_list = smart_split(content) if content else []

    lines = read_data_file(data_url=data_url, data_file=data_file)
    if lines is None:
        return render_error("❌ Cannot open data file. Check data_url or data_file.")

    try:
        st = detect_data_structure(lines)
    except Exception as e:
        return render_error(f"❌ Cannot detect data structure: {e}")

    time_indices = st["time_indices"]
    mean_idx = st["mean_idx"]
    ai_idx = st["ai_idx"]
    sil_idx = st["sil_idx"]
    cluster_idx = st["cluster_idx"]
    label_idx = st["label_idx"]
    nnn = len(time_indices)

    # ---------- 依 IDcode 取彈性月份/時間欄位數值 ----------
    kname = ""
    target_id = (IDcode2 or "").strip()

    if target_id:
        found_id = False
        for idx in range(1, len(lines)):  # 假設第 0 行是標頭
            line = lines[idx].strip()
            if not line:
                continue
            cols = line.split("\t")
            if len(cols) > max(time_indices + [label_idx]) and cols[0].strip().lower() == target_id.lower():
                kname = cols[label_idx].strip()
                content_list = [cols[j].strip() for j in time_indices]
                content = "\t".join(content_list)
                found_id = True
                break
        if not found_id and not content_list:
            return render_error("IDcode does not exist in data")

    if not content_list:
        return render_error("❌ No content provided after ID lookup.")

    if len(content_list) != nnn:
        return render_error(f"❌ Not {nnn} detected time points. Got {len(content_list)}")

    target_arr = [to_num(x) for x in content_list]

    # ---------- 全體樣本依 cluster/category 動態計算距離 ----------
    cluster_sum = {}
    cluster_n = {}

    for idx in range(1, len(lines)):
        line = lines[idx].strip()
        if not line:
            continue
        cols = line.split("	")
        if len(cols) > max(time_indices + [cluster_idx]):
            sdist = 0.0
            for pos, col_idx in enumerate(time_indices):
                val = to_num(cols[col_idx]) if len(cols) > col_idx else 0.0
                diff = val - target_arr[pos]
                sdist += diff * diff
            if sdist > 0:
                d = math.sqrt(sdist)
                cluster = normalize_cluster_id(cols[cluster_idx])
                if cluster:
                    cluster_sum[cluster] = cluster_sum.get(cluster, 0.0) + d
                    cluster_n[cluster] = cluster_n.get(cluster, 0) + 1

    cluster_ai = {cl: round(cluster_sum.get(cl, 0.0) / cluster_n.get(cl, 1), 4) for cl in cluster_sum}

    # ---------- 選擇動態 group/category ----------
    hospital = normalize_cluster_id(hospital or "1")
    sd_nurse = 0
    a_i = cluster_ai.get(hospital, 0.0)
    other_ai = {cl: val for cl, val in cluster_ai.items() if cl != hospital}
    if other_ai:
        neighbor, b_i = min(other_ai.items(), key=lambda kv: kv[1])
    else:
        neighbor, b_i = "", 0.0
    samplesize = cluster_n.get(hospital, 0)
    hospitaltype = group_display_name(hospital, is_en)

    max_value = max(a_i, b_i)
    if max_value == 0:
        sil_i = 0.0
    else:
        sil_i = (b_i - a_i) / max_value

    a_i = round(1.0 / (1.0 + a_i), 2) if a_i >= 0 else 0.0
    sil_i = round(sil_i, 2)
    targetmean = round(sum(target_arr) / len(target_arr), 2) if target_arr else 0.0

    # ---------- 抽出同層級醫院點 ----------
    norm_x = []
    norm_y = []
    norm_custom = []
    percentile = 0
    mnum = 0

    for idx in range(1, len(lines)):
        line = lines[idx].strip()
        if not line:
            continue
        cols = line.split("\t")
        if len(cols) > max(mean_idx, ai_idx, sil_idx, cluster_idx, label_idx) and normalize_cluster_id(cols[cluster_idx]) == hospital:
            hosp_id = cols[0].strip()
            hosp_name = cols[label_idx].strip()

            mmean2 = to_num(cols[mean_idx])
            mai2 = to_num(cols[ai_idx])
            msil2 = to_num(cols[sil_idx])

            if mmean2 <= targetmean:
                percentile += 1
            mnum += 1

            if metric_type == "cohesion":
                norm_x.append(mai2)
            else:
                norm_x.append(msil2)
            norm_y.append(mmean2)
            norm_custom.append([hosp_name, hosp_id, mai2, msil2, mmean2])

    total = mnum
    percentile_h = round((percentile / total) * 100, 2) if total > 0 else 0.0

    # ---------- 兩種模式的網址 → 給按鈕用 ----------
    base_url = f"{request.url.scheme}://{request.url.netloc}{request.url.path}"

    params_common = preserve_cmc_param({"hospital": hospital, "title": page_title}, cmc_ok)
    if lang:
        params_common["lang"] = lang
    if data_url:
        params_common["data_url"] = data_url
    if data_file:
        params_common["data_file"] = data_file
    if target_id:
        params_common["IDcode2"] = target_id
        params_common["switch"] = "Y"
    else:
        params_common["nurseratio"] = content

    params_coh = dict(params_common)
    params_coh["plot_type"] = "cohesion"

    params_sil = dict(params_common)
    params_sil["plot_type"] = "silhouette"

    weblink_coh = base_url + "?" + urlencode(params_coh, encoding="utf-8")
    weblink_sil = base_url + "?" + urlencode(params_sil, encoding="utf-8")
    home_params = preserve_cmc_param({"title": page_title}, cmc_ok)
    if lang:
        home_params["lang"] = lang
    if data_url:
        home_params["data_url"] = data_url
    if data_file:
        home_params["data_file"] = data_file
    home_url = base_url + ("?" + urlencode(home_params, encoding="utf-8") if home_params else "")

    # ---------- 圖標題 ----------
    if metric_type == "cohesion":
        mtitle = f"{page_title}: Mean vs Cohesion ({ui['plot_suffix']})" if is_en else f"{page_title}：均值 vs 內聚係數(縱座標類盒形圖;橫座標愈右=愈符常模)"
        xtitle = ui["cohesion"]
        ytitle = ui["mean"]
        CC = a_i
    else:
        mtitle = f"{page_title}: Mean vs Silhouette ({ui['plot_suffix']})" if is_en else f"{page_title}：均值 vs 輪廓分數(縱座標類盒形圖;橫座標愈右=愈符常模)"
        xtitle = ui["silhouette"]
        ytitle = ui["mean"]
        CC = sil_i

    # ---------- Hover / 標籤 ----------
    if target_id:
        target_label = f"{kname} ({target_id})" if kname else target_id
        target_hover_label = ui["target"]
        target_font_family = label_font_family(kname)
    else:
        target_label = f"Custom {nnn}-period {page_title}" if is_en else f"自填 {nnn} 期{page_title}"
        target_hover_label = ui["custom_target"]
        target_font_family = EN_FONT_FAMILY if is_en else ZH_FONT_FAMILY

    # ---------- 轉 JS ----------
    norm_x_js = json.dumps(norm_x)
    norm_y_js = json.dumps(norm_y)
    norm_custom_js = json.dumps(norm_custom, ensure_ascii=False)
    target_x_js = json.dumps(CC)
    target_y_js = json.dumps(targetmean)
    target_label_js = json.dumps(target_label, ensure_ascii=False)
    target_hover_label_js = json.dumps(target_hover_label, ensure_ascii=False)
    target_font_family_js = json.dumps(target_font_family, ensure_ascii=False)
    hospital_level_js = json.dumps(hospitaltype, ensure_ascii=False)
    sd_nurse_js = json.dumps(sd_nurse)

    kname_html = html_lib.escape(kname)
    content_html = html_lib.escape(content)
    hospitaltype_html = html_lib.escape(hospitaltype)
    weblink_coh_html = html_lib.escape(weblink_coh)
    weblink_sil_html = html_lib.escape(weblink_sil)
    home_url_html = html_lib.escape(home_url)
    xaxis_title = f"{xtitle} (Fit Index)" if is_en else f"{xtitle}(Fit指標)"
    language_line_html = f"<div class='summary-text' style='color:#2563eb;font-weight:bold;'>{ui['language_line']}</div>" if is_en else ""

    # ---------- 結果頁 HTML ----------
    html = f"""<!DOCTYPE html>
<html lang="{ui['html_lang']}" xmlns="http://www.w3.org/1999/xhtml">
<head>
  <meta charset="UTF-8" />
  <title>{html_lib.escape(page_title)} Dashboard</title>
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />

  <style>
    body {{
      background:#f3f4f6;
      font-family: Arial, "Microsoft JhengHei", "Noto Sans TC", sans-serif;
      margin:0;
      padding:20px 0;
    }}
    .dashboard {{
      max-width:1200px;
      margin:0 auto;
      padding:10px 16px 40px;
      background:#ffffff;
      border-radius:12px;
      box-shadow:0 4px 12px rgba(0,0,0,0.08);
    }}
    .summary-section {{
      margin:10px 0 10px;
    }}
    .summary-section span {{
      font-size:32px;
    }}
    .metrics-grid {{
      display:flex;
      flex-wrap:wrap;
      gap:12px;
      margin:10px 0 20px;
    }}
    .metric-card {{
      flex:1 1 220px;
      background:#f9fafb;
      border-radius:10px;
      padding:10px 14px;
      box-shadow:0 1px 3px rgba(0,0,0,0.05);
    }}
    .metric-title {{
      font-size:14px;
      color:#6b7280;
      margin-bottom:4px;
    }}
    .metric-value {{
      font-size:24px;
      font-weight:bold;
      color:#111827;
    }}
    .metric-sub {{
      font-size:12px;
      color:#9ca3af;
    }}
    .summary-text {{
      font-size:18px;
      line-height:1.6;
      margin-bottom:4px;
    }}
    #plot {{
      width:100%;
      height:600px;
    }}
    .back-link {{
      display:inline-block;
      margin-top:10px;
      font-size:18px;
      text-decoration:none;
    }}
    .btn {{
      font-size:1.0em; padding:8px 16px;
      color:#fff; border-radius:5px;
      text-decoration:none; display:inline-block;
      margin-left:8px;
    }}
    .btn-blue {{ background:#2196F3; }}
    .btn-orange {{ background:#FF9800; }}
  </style>
</head>
<body>
  <div class="dashboard">
    <div class='summary-section'><strong><span>{ui['summary']}</span></strong></div>
    {language_line_html}
    <div class='summary-text'>{ui['level_line']}: {hospitaltype_html}</div>
    <div class='summary-text'>{ui['series_line']}:
      <span style='color:red; font-weight:bold;'>{content_html}</span>
      {kname_html}
    </div>

    <div class='summary-text'>
      {ui['switch_mode']}
      <a href="{weblink_coh_html}" class="btn btn-blue">{ui['cohesion_btn']}</a>
      <a href="{weblink_sil_html}" class="btn btn-orange">{ui['silhouette_btn']}</a>
    </div>

    <div class="metrics-grid">
      <div class="metric-card">
        <div class="metric-title">{ui['percentile']}</div>
        <div class="metric-value">{percentile_h}</div>
        <div class="metric-sub">{ui['percentile_sub']}</div>
      </div>
      <div class="metric-card">
        <div class="metric-title">{ui['cohesion_metric']}</div>
        <div class="metric-value">{a_i}</div>
        <div class="metric-sub">{ui['cohesion_sub']}</div>
      </div>
      <div class="metric-card">
        <div class="metric-title">{ui['sil_metric']}</div>
        <div class="metric-value">{sil_i}</div>
        <div class="metric-sub">{ui['sil_sub']}</div>
      </div>
      <div class="metric-card">
        <div class="metric-title">{ui['sample_size']}</div>
        <div class="metric-value">{samplesize}</div>
        <div class="metric-sub">{ui['sample_sub']}</div>
      </div>
    </div>

    <a href="{home_url_html}" class="back-link">{ui['back']}</a>

    <div id="plot"></div>
  </div>

  <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
  <script>
    var normX = {norm_x_js};
    var normY = {norm_y_js};
    var normCustom = {norm_custom_js};
    var targetX = {target_x_js};
    var targetY = {target_y_js};
    var targetLabel = {target_label_js};
    var targetHoverLabel = {target_hover_label_js};
    var targetFontFamily = {target_font_family_js};
    var hospitalLevel = {hospital_level_js};
    var sd_nurse = {sd_nurse_js};
    var is_en = {str(is_en).lower()};

    var targetCohesion = {a_i};
    var targetSilhouette = {sil_i};

    var allX = normX.slice();
    var allY = normY.slice();
    allX.push(targetX);
    allY.push(targetY);

    var nAll = allY.length;
    var meanX = allX.reduce(function(s, d) {{ return s + d; }}, 0) / Math.max(1, nAll);
    var meanY = allY.reduce(function(s, d) {{ return s + d; }}, 0) / Math.max(1, nAll);

    var varY = allY.reduce(function(sum, y) {{ return sum + Math.pow(y - meanY, 2); }}, 0) /
               Math.max(1, (nAll - 1));
    var sdY = Math.sqrt(varY);
    var ci95 = 1.96 * sdY / Math.sqrt(Math.max(1, nAll));
    var upperCI = meanY + ci95;
    var lowerCI = meanY - ci95;

    // Dynamic y-axis range: fit to the actual displayed mean values
    // (normal bubbles + target), instead of allowing reference lines or
    // browser autoscale to compress points into a narrow band.
    var yFinite = allY.filter(function(v) {{ return Number.isFinite(v); }});
    var yMinData = Math.min.apply(null, yFinite);
    var yMaxData = Math.max.apply(null, yFinite);
    var ySpan = Math.max(0.01, yMaxData - yMinData);
    var yPad = Math.max(0.20, ySpan * 0.10);
    var yAxisMin = yMinData - yPad;
    var yAxisMax = yMaxData + yPad;

    var traceNorm = {{
      x: normX,
      y: normY,
      mode: 'markers',
      type: 'scatter',
      name: '{ui['ref_name']}',
      marker: {{
        size: 10,
        opacity: 0.8
      }},
      customdata: normCustom,
      hovertemplate:
        (is_en ? 'Label: %{{customdata[0]}}<br>' : '醫院：%{{customdata[0]}}<br>') +
        (is_en ? 'ID: %{{customdata[1]}}<br>' : '健保碼：%{{customdata[1]}}<br>') +
        (is_en ? 'Group: ' : '層級：') + hospitalLevel + '<br>' +
        (is_en ? 'Mean: %{{customdata[4]:.2f}}<br>' : '均值：%{{customdata[4]:.2f}}<br>') +
        (is_en ? 'Cohesion: %{{customdata[2]:.2f}}<br>' : '內聚係數：%{{customdata[2]:.2f}}<br>') +
        (is_en ? 'Silhouette: %{{customdata[3]:.2f}}<extra></extra>' : '輪廓分數：%{{customdata[3]:.2f}}<extra></extra>')
    }};

    var traceTarget = {{
      x: [targetX],
      y: [targetY],
      mode: 'markers+text',
      type: 'scatter',
      name: '{ui['target']}',
      marker: {{
        size: 14,
        color: 'red',
        symbol: 'star'
      }},
      text: [targetLabel],
      textposition: 'top center',
      textfont: {{
        family: targetFontFamily,
        size: 16,
        color: 'black'
      }},
      hoverlabel: {{
        font: {{ family: targetFontFamily }}
      }},
      hovertemplate:
        targetHoverLabel + '<br>' +
        (is_en ? 'Label: ' : '標籤：') + targetLabel + '<br>' +
        (is_en ? 'Mean: %{{y:.2f}}<br>' : '均值：%{{y:.2f}}<br>') +
        (is_en ? 'Cohesion fit: ' : '聚內係數契合度：') + targetCohesion.toFixed(2) + '<br>' +
        (is_en ? 'Silhouette fit: ' : '輪廓分數契合度：') + targetSilhouette.toFixed(2) + '<extra></extra>'
    }};

    var shapes = [
      {{
        type: 'line',
        x0: meanX,
        x1: meanX,
        y0: 0,
        y1: 1,
        xref: 'x',
        yref: 'paper',
        line: {{
          color: 'red',
          width: 1.5,
          dash: 'dash'
        }}
      }},
      {{
        type: 'line',
        x0: 0,
        x1: 1,
        y0: meanY,
        y1: meanY,
        xref: 'paper',
        yref: 'y',
        line: {{
          color: 'red',
          width: 1.5,
          dash: 'dash'
        }}
      }},
      {{
        type: 'line',
        x0: 0,
        x1: 1,
        y0: upperCI,
        y1: upperCI,
        xref: 'paper',
        yref: 'y',
        line: {{
          color: 'red',
          width: 1.2,
          dash: 'dot'
        }}
      }},
      {{
        type: 'line',
        x0: 0,
        x1: 1,
        y0: lowerCI,
        y1: lowerCI,
        xref: 'paper',
        yref: 'y',
        line: {{
          color: 'red',
          width: 1.2,
          dash: 'dot'
        }}
      }},
      {{
        type: 'line',
        x0: 0,
        x1: 1,
        y0: sd_nurse,
        y1: sd_nurse,
        xref: 'paper',
        yref: 'y',
        line: {{
          color: 'rgba(0, 0, 0, 0.6)',
          width: 1.5,
          dash: 'dash'
        }}
      }}
    ];

    var layout = {{
      title: {{
        text: '{mtitle}',
        font: {{ size: 20 }}
      }},
      xaxis: {{
        title: '{xaxis_title}',
        zeroline: false
      }},
      yaxis: {{
        title: '{ytitle}',
        zeroline: false,
        autorange: false,
        range: [yAxisMin, yAxisMax]
      }},
      hovermode: 'closest',
      margin: {{ l: 70, r: 20, t: 60, b: 70 }},
      shapes: shapes,
      legend: {{
        orientation: 'h',
        x: 0,
        y: 1.12
      }}
    }};

    Plotly.newPlot('plot', [traceNorm, traceTarget], layout);
  </script>
</body>
</html>
"""

    return HTMLResponse(content=html)
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)