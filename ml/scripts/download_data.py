"""Reproducible HTTPS dataset acquisition script for SafeRoute AI Phase 2.

Downloads verified public datasets, computes SHA-256 checksums, writes
ml/data/raw/manifest.json, and exports compact macro Tamil Nadu context
to ml/artifacts/tn_macro_context.json (never used in ML training).
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = REPO_ROOT / "ml" / "data" / "raw"
ARTIFACTS_DIR = REPO_ROOT / "ml" / "artifacts"

DATASETS: list[dict[str, str]] = [
    {
        "id": "nhai_etp4_primary",
        "filename": "etp_4_indian_highways.csv",
        "url": "https://zenodo.org/api/records/16946653/files/ETP_4_New_Data_Accidents.csv/content",
        "doi": "10.5281/zenodo.16946653",
        "license": "CC-BY-4.0",
        "role": "primary_ml_dataset",
        "description": (
            "NHAI concessionaire highway crash records across 4 corridors "
            "(Pune-Solapur NH-9, Barwa-Adda-Panagarh NH-2, Chengapally-Walayar TN, Nagpur MH)."
        ),
    },
    {
        "id": "nhai_ps_bael_codebook",
        "filename": "nhai_ps_bael_combined.csv",
        "url": "https://zenodo.org/api/records/7773156/files/Accdataset_hk_PS_BAEL_Combined.csv/content",
        "doi": "10.5281/zenodo.7773156",
        "license": "CC-BY-4.0",
        "role": "codebook_verification_only",
        "description": (
            "NHAI/IL&FS highway crash subset with explicit casualty columns used strictly "
            "to empirically verify IRC:53-2012 severity code definitions."
        ),
    },
    {
        "id": "tn_district_summary_macro",
        "filename": "tn_district_summary.csv",
        "url": "https://raw.githubusercontent.com/T-Mohamed-Shafeek/Data-Analysis-on-Tamil-Nadu-Road-Accidents/main/updated_dataset.csv",
        "doi": "github:T-Mohamed-Shafeek/Data-Analysis-on-Tamil-Nadu-Road-Accidents",
        "license": "MIT (mirror of TN police district statistics)",
        "role": "macro_context_only_never_ml",
        "description": (
            "Aggregate 2020-2021 Tamil Nadu police district totals (centroids only). "
            "Never used for segment-level ML training."
        ),
    },
]


def download_with_retry(url: str, dest: Path, retries: int = 3, timeout: int = 45) -> bytes:
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "SafeRouteAI-MLPipeline/1.0 (IITM Road Safety Hackathon)"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"HTTP {resp.status} for {url}")
                data = resp.read()
            dest.write_bytes(data)
            return data
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if attempt < retries:
                time.sleep(2 * attempt)
    raise RuntimeError(f"Failed downloading {url} after {retries} attempts: {last_err}")


def count_csv_rows(data: bytes) -> tuple[int, list[str]]:
    text = data.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    columns = list(reader.fieldnames or [])
    row_count = sum(1 for _ in reader)
    return row_count, columns


def export_tn_macro_context(raw_bytes: bytes) -> None:
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    rows = list(csv.DictReader(io.StringIO(text)))

    def to_int(val: Any) -> int:
        try:
            return int(float(str(val).strip()))
        except (ValueError, TypeError):
            return 0

    districts = []
    totals = {
        "fatal_2020": 0,
        "fatal_2021": 0,
        "nonfatal_2020": 0,
        "nonfatal_2021": 0,
        "total_accidents_2020_2021": 0,
        "death_by_twowheelers_2021": 0,
        "death_by_carsjeeps_2021": 0,
        "death_by_buses_2021": 0,
        "death_by_lorries_2021": 0,
        "death_by_threewheelers_2021": 0,
        "death_by_others_2021": 0,
    }
    for r in rows:
        name = (r.get("district") or "").strip()
        if not name:
            continue
        f20 = to_int(r.get("2020_fatal"))
        f21 = to_int(r.get("2021_fatal"))
        nf20 = to_int(r.get("2020_nonfatal"))
        nf21 = to_int(r.get("2021_nonfatal"))
        tot = to_int(r.get("total_accidents"))
        tw21 = to_int(r.get("death_by_twowheelers_2021"))
        car21 = to_int(r.get("death_by_carsjeeps_2021"))
        bus21 = to_int(r.get("death_by_buses2021"))
        lor21 = to_int(r.get("death_by_lorries__2021"))
        thr21 = to_int(r.get("death_by_threewheelers__2021"))
        oth21 = to_int(r.get("death_by_others_2021"))
        lat = float(r["latitude"]) if (r.get("latitude") or "").strip() else None
        lon = float(r["longitude"]) if (r.get("longitude") or "").strip() else None

        districts.append(
            {
                "district": name,
                "latitude": lat,
                "longitude": lon,
                "fatal_2020": f20,
                "fatal_2021": f21,
                "nonfatal_2020": nf20,
                "nonfatal_2021": nf21,
                "total_accidents_2020_2021": tot,
                "deaths_2021_by_vehicle": {
                    "two_wheeler": tw21,
                    "car_jeep": car21,
                    "bus": bus21,
                    "lorry": lor21,
                    "three_wheeler": thr21,
                    "other": oth21,
                },
            }
        )
        totals["fatal_2020"] += f20
        totals["fatal_2021"] += f21
        totals["nonfatal_2020"] += nf20
        totals["nonfatal_2021"] += nf21
        totals["total_accidents_2020_2021"] += tot
        totals["death_by_twowheelers_2021"] += tw21
        totals["death_by_carsjeeps_2021"] += car21
        totals["death_by_buses_2021"] += bus21
        totals["death_by_lorries_2021"] += lor21
        totals["death_by_threewheelers_2021"] += thr21
        totals["death_by_others_2021"] += oth21

    districts_sorted = sorted(
        districts, key=lambda d: d["total_accidents_2020_2021"], reverse=True
    )
    payload = {
        "source": "Tamil Nadu Police District Accident Summary (2020-2021 mirror)",
        "source_url": DATASETS[2]["url"],
        "license": DATASETS[2]["license"],
        "note": (
            "Macro epidemiological context only (district centroids). "
            "NOT used for segment-level ML training or route risk scoring."
        ),
        "district_count": len(districts_sorted),
        "statewide_totals": totals,
        "districts": districts_sorted,
    }
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    out = ARTIFACTS_DIR / "tn_macro_context.json"
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Exported macro context -> {out} ({len(districts_sorted)} districts)")


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    manifest_entries = []
    for ds in DATASETS:
        dest = RAW_DIR / ds["filename"]
        print(f"Downloading {ds['id']} from {ds['url']} ...")
        data = download_with_retry(ds["url"], dest)
        sha256 = hashlib.sha256(data).hexdigest()
        row_count, columns = count_csv_rows(data)
        entry = {
            **ds,
            "local_path": str(dest.relative_to(REPO_ROOT)).replace("\\", "/"),
            "bytes": len(data),
            "sha256": sha256,
            "row_count": row_count,
            "column_count": len(columns),
            "columns": columns,
        }
        manifest_entries.append(entry)
        print(f"  -> {dest.name}: {len(data):,} bytes | {row_count:,} rows | sha256={sha256[:12]}...")

        if ds["id"] == "tn_district_summary_macro":
            export_tn_macro_context(data)

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "datasets": manifest_entries,
    }
    manifest_path = RAW_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote manifest -> {manifest_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
