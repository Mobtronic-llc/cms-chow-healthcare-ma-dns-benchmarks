#!/usr/bin/env python3
"""
Mobtronic LLC — Read-Only K-Anonymous Healthcare M&A DNS & Deal Benchmark Exporter.

Opens a Mobtronic growth SQLite database strictly in read-only URI mode (`?mode=ro`)
and exports sanitized, k-anonymous (k >= 3) aggregate JSON and CSV benchmarks with:
  - Zero organization names, domain names, hostnames, emails, or PII
  - Explicit N and collection date window attached to every distribution
  - Explicit non-random convenience-sample methodology disclosure
  - Exact platform/gateway separation (NULL email_platform labeled "Unclassified")

Canonical reference: https://mobtronic.org/benchmarks
License: CC-BY-4.0 (Copyright (c) 2026 Mobtronic LLC)
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import sqlite3
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

K_ANONYMITY_MIN = 3
DEFAULT_OUT_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = Path(
    os.environ.get(
        "MOBTRONIC_GROWTH_DB",
        str(DEFAULT_OUT_DIR.parent.parent / "mobtronic-growth" / "growth.db"),
    )
)

DOMAIN_LEAK_RX = re.compile(
    r"\b(?:[a-z0-9-]+\.)+(?:com|org|net|health|io|co\.uk|gov|edu)\b", re.IGNORECASE
)
ALLOWED_DOMAINS = {"mobtronic.org", "creativecommons.org", "github.com", "zenodo.org", "huggingface.co"}


def _pct(count: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round((count * 100.0) / total, 1)


def _date_only(ts: Any) -> str:
    if not ts:
        return ""
    return str(ts).strip()[:10]


def _open_readonly(db_path: Path) -> sqlite3.Connection:
    resolved = db_path.resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"Database not found: {resolved}")
    uri = f"file:{urllib.parse.quote(str(resolved))}?mode=ro"
    return sqlite3.connect(uri, uri=True)


def _normalize_email_platform(raw: Any) -> str:
    if raw is None or not str(raw).strip():
        return "Unclassified"
    s = str(raw).strip()
    if s == "Microsoft 365":
        return "Microsoft 365"
    if s == "Google Workspace":
        return "Google Workspace"
    # Strip any embedded MX hostnames from "Other or self-hosted (<host>)"
    return "Other / Self-Hosted"


def _normalize_dmarc_bucket(raw: Any) -> str:
    s = (str(raw).strip().lower() if raw is not None else "")
    if s == "reject":
        return "Enforced: reject"
    if s == "quarantine":
        return "Enforced: quarantine"
    # Group p=none and not-published together to enforce k >= 3 without losing accuracy
    return "Unenforced (p=none or not published)"


def _normalize_gateway(raw: Any) -> str:
    if raw is None or not str(raw).strip():
        return "No external email gateway detected"
    s = str(raw).strip()
    if s in ("Proofpoint", "Mimecast", "Cisco Secure Email", "Barracuda"):
        return s
    return "Other external email gateway"


def _enforce_k_anonymity(
    counts: Dict[str, int],
    total: int,
    k_min: int = K_ANONYMITY_MIN,
    other_label: str = "Other categories (<3 each)",
) -> List[Dict[str, Any]]:
    kept: List[Tuple[str, int]] = []
    other_sum = 0
    for label, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        if count <= 0:
            continue
        if count < k_min:
            other_sum += count
        else:
            kept.append((label, count))
    if other_sum >= k_min:
        kept.append((other_label, other_sum))
    elif other_sum > 0 and kept:
        # Suppress sub-threshold tail only if it cannot form a k>=3 rollup; document note
        pass
    return [
        {
            "category": label,
            "count": count,
            "sample_n": total,
            "percent": _pct(count, total),
        }
        for label, count in kept
    ]


def extract_benchmarks(db_path: Path) -> Dict[str, Any]:
    con = _open_readonly(db_path)
    try:
        cur = con.cursor()

        # Signals window & counts
        sig_total, sig_min, sig_max = cur.execute(
            "SELECT COUNT(*), MIN(found_at), MAX(found_at) FROM signals"
        ).fetchone()
        chow_signals = cur.execute(
            "SELECT COUNT(*) FROM signals WHERE query = 'cms_chow' OR url LIKE '%data.cms.gov/chow%'"
        ).fetchone()[0]

        # Deals window & unique healthcare provider deals
        deals_total, deals_valid, deals_min, deals_max = cur.execute(
            "SELECT COUNT(*), SUM(CASE WHEN is_deal=1 THEN 1 ELSE 0 END), MIN(researched_at), MAX(researched_at) FROM deals"
        ).fetchone()
        provider_deals_n = cur.execute(
            "SELECT COUNT(*) FROM deals WHERE is_deal=1 AND provider_deal=1 AND duplicate_of IS NULL"
        ).fetchone()[0]

        deal_type_rows = cur.execute(
            """
            SELECT COALESCE(NULLIF(TRIM(deal_type), ''), 'unspecified'), COUNT(*)
            FROM deals
            WHERE is_deal=1 AND provider_deal=1 AND duplicate_of IS NULL
            GROUP BY 1
            """
        ).fetchall()
        deal_type_counts = {str(k): int(v) for k, v in deal_type_rows}

        target_type_rows = cur.execute(
            """
            SELECT COALESCE(NULLIF(TRIM(target_type), ''), 'unspecified'), COUNT(*)
            FROM deals
            WHERE is_deal=1 AND provider_deal=1 AND duplicate_of IS NULL
            GROUP BY 1
            """
        ).fetchall()
        target_type_counts = {str(k): int(v) for k, v in target_type_rows}

        # Profiled healthcare organizations (mx_ok = 1)
        org_rows = cur.execute(
            """
            SELECT email_platform, dmarc, email_gateway, checked_at
            FROM org_profiles
            WHERE mx_ok = 1
            """
        ).fetchall()
        org_n = len(org_rows)
        org_dates = [_date_only(r[3]) for r in org_rows if _date_only(r[3])]
        org_min = min(org_dates) if org_dates else ""
        org_max = max(org_dates) if org_dates else ""

        platform_counts: Dict[str, int] = {}
        dmarc_counts: Dict[str, int] = {}
        gateway_counts: Dict[str, int] = {}
        any_gateway_count = 0
        no_gateway_count = 0
        unenforced_dmarc_count = 0

        for plat, dmarc, gw, _checked in org_rows:
            p_label = _normalize_email_platform(plat)
            platform_counts[p_label] = platform_counts.get(p_label, 0) + 1

            d_label = _normalize_dmarc_bucket(dmarc)
            dmarc_counts[d_label] = dmarc_counts.get(d_label, 0) + 1
            if d_label.startswith("Unenforced"):
                unenforced_dmarc_count += 1

            g_label = _normalize_gateway(gw)
            gateway_counts[g_label] = gateway_counts.get(g_label, 0) + 1
            if g_label == "No external email gateway detected":
                no_gateway_count += 1
            else:
                any_gateway_count += 1

    finally:
        con.close()

    org_window = f"{org_min} to {org_max} UTC" if org_min and org_max else "unspecified"
    deal_window = f"{_date_only(deals_min)} to {_date_only(deals_max)} UTC"
    sig_window = f"{_date_only(sig_min)} to {_date_only(sig_max)} UTC"

    email_platform_dist = _enforce_k_anonymity(platform_counts, org_n, K_ANONYMITY_MIN)
    dmarc_dist = _enforce_k_anonymity(dmarc_counts, org_n, K_ANONYMITY_MIN)
    gateway_dist = _enforce_k_anonymity(gateway_counts, org_n, K_ANONYMITY_MIN)
    gateway_summary = [
        {
            "category": "External email gateway detected (Proofpoint, Mimecast, or Cisco Secure Email)",
            "count": any_gateway_count,
            "sample_n": org_n,
            "percent": _pct(any_gateway_count, org_n),
        },
        {
            "category": "No external email gateway detected",
            "count": no_gateway_count,
            "sample_n": org_n,
            "percent": _pct(no_gateway_count, org_n),
        },
    ]

    m365_n = platform_counts.get("Microsoft 365", 0)
    gws_n = platform_counts.get("Google Workspace", 0)
    unclass_n = platform_counts.get("Unclassified", 0)
    other_plat_n = platform_counts.get("Other / Self-Hosted", 0)

    dataset = {
        "dataset_id": "mobtronic-healthcare-ma-dns-benchmarks-v1",
        "title": "US Healthcare M&A Public DNS, DMARC & Mail-Gateway Posture Benchmarks",
        "publisher": "Mobtronic LLC",
        "publisher_url": "https://mobtronic.org",
        "canonical_url": "https://mobtronic.org/benchmarks",
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "k_anonymity_min": K_ANONYMITY_MIN,
        "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "collection_windows": {
            "dns_profiled_orgs": org_window,
            "researched_deals": deal_window,
            "tracked_signals": sig_window,
        },
        "methodology": (
            f"Non-random convenience sample of N={org_n} healthcare provider organizations with verified MX records "
            f"profiled during Mobtronic LLC M&A deal research ({org_window}), paired with N={provider_deals_n} unique "
            f"announced/closed US healthcare provider M&A deals tracked ({deal_window}). This is not a random or "
            "statistically representative sample of all US clinics or health systems. Public DNS (MX, SPF, DMARC) "
            "records were queried read-only; rows with email_platform=NULL are explicitly labeled 'Unclassified' "
            "(never inferred as custom MX or gateway-fronted), and external Secure Email Gateway posture is reported "
            "separately. All published category buckets enforce k >= 3 k-anonymity with zero organization names, "
            "domains, hostnames, or personal identifiers. Schema also tracks federal CMS Change-of-Ownership (CHOW) "
            f"filings (current CHOW rows in this snapshot: {chow_signals})."
        ),
        "sample_counts": {
            "tracked_healthcare_signals": int(sig_total or 0),
            "tracked_healthcare_deals": int(deals_valid or 0),
            "provider_ma_and_chow_filings": int(provider_deals_n or 0),
            "cms_chow_filings_in_snapshot": int(chow_signals or 0),
            "dns_profiled_provider_orgs": int(org_n),
        },
        "distributions": {
            "email_platform": email_platform_dist,
            "dmarc_enforcement": dmarc_dist,
            "email_gateway_posture": gateway_dist,
            "email_gateway_binary_summary": gateway_summary,
            "provider_deal_types": _enforce_k_anonymity(
                deal_type_counts, provider_deals_n, K_ANONYMITY_MIN, "Other deal types (<3 each)"
            ),
            "provider_target_verticals": _enforce_k_anonymity(
                target_type_counts, provider_deals_n, K_ANONYMITY_MIN, "Other provider verticals (<3 each)"
            ),
        },
        "key_findings": [
            (
                f"Microsoft 365 accounts for {m365_n}/{org_n} ({_pct(m365_n, org_n)}%) of profiled provider "
                f"organizations, Google Workspace {gws_n}/{org_n} ({_pct(gws_n, org_n)}%), Unclassified "
                f"{unclass_n}/{org_n} ({_pct(unclass_n, org_n)}%), and Other / Self-Hosted {other_plat_n}/{org_n} "
                f"({_pct(other_plat_n, org_n)}%) in Mobtronic LLC's convenience sample (N={org_n}, {org_window})."
            ),
            (
                f"DMARC enforcement is absent or monitor-only (p=none or not published) at "
                f"{unenforced_dmarc_count}/{org_n} ({_pct(unenforced_dmarc_count, org_n)}%) of profiled provider "
                f"organizations (N={org_n}, {org_window})."
            ),
            (
                f"External email security gateways (Proofpoint, Mimecast, or Cisco Secure Email) front "
                f"{any_gateway_count}/{org_n} ({_pct(any_gateway_count, org_n)}%) of profiled provider domains, "
                f"while {no_gateway_count}/{org_n} ({_pct(no_gateway_count, org_n)}%) have no external gateway "
                f"detected (N={org_n}, {org_window})."
            ),
        ],
    }

    assert_no_leaks(dataset)
    return dataset


def assert_no_leaks(dataset: Dict[str, Any]) -> None:
    """Verify strict k >= 3 k-anonymity and zero third-party domain leakage."""
    for dist_name, rows in dataset.get("distributions", {}).items():
        for row in rows:
            if row["count"] < K_ANONYMITY_MIN:
                raise AssertionError(
                    f"k-anonymity violation in {dist_name}: {row['category']} has count={row['count']}"
                )
    serialized = json.dumps(dataset)
    for match in DOMAIN_LEAK_RX.findall(serialized):
        dom = match.lower()
        if dom not in ALLOWED_DOMAINS:
            raise AssertionError(f"Unexpected domain token in sanitized export: {dom}")


def write_exports(dataset: Dict[str, Any], out_dir: Path) -> Tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "benchmarks.json"
    csv_path = out_dir / "benchmarks.csv"

    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(dataset, fh, indent=2)
        fh.write("\n")

    org_win = dataset["collection_windows"]["dns_profiled_orgs"]
    deal_win = dataset["collection_windows"]["researched_deals"]

    with open(csv_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["metric_group", "category", "count", "sample_n", "percent", "collection_window", "sampling_note"])
        note = "Non-random convenience sample from Mobtronic LLC deal research; k>=3 enforced"
        for group_key, rows in dataset["distributions"].items():
            window = deal_win if group_key.startswith("provider_") else org_win
            for row in rows:
                writer.writerow([
                    group_key,
                    row["category"],
                    row["count"],
                    row["sample_n"],
                    row["percent"],
                    window,
                    note,
                ])

    return json_path, csv_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Export k-anonymous healthcare M&A DNS benchmarks (read-only).")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="Path to growth.db (opened read-only)")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="Output directory for JSON and CSV")
    args = parser.parse_args()

    dataset = extract_benchmarks(args.db)
    jpath, cpath = write_exports(dataset, args.out_dir)
    print(f"Exported {jpath} and {cpath} (N={dataset['sample_counts']['dns_profiled_provider_orgs']} profiled orgs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
