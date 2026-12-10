---
license: cc-by-4.0
pretty_name: "US Healthcare M&A Public DNS, DMARC & Mail-Gateway Posture Benchmarks"
language:
  - en
task_categories:
  - tabular-classification
  - other
tags:
  - healthcare
  - m-and-a
  - cms-chow
  - dns
  - dmarc
  - microsoft-365
  - cybersecurity
  - benchmarks
size_categories:
  - n<1K
---

# US Healthcare M&A Public DNS, DMARC & Mail-Gateway Posture Benchmarks

**Published by [Mobtronic LLC](https://mobtronic.org)** | Canonical Web Page: [mobtronic.org/benchmarks](https://mobtronic.org/benchmarks)

A sanitized, `k >= 3` k-anonymous aggregate dataset (`benchmarks.json` and `benchmarks.csv`) summarizing observed public DNS mail platform, external email gateway, and DMARC enforcement posture across healthcare provider organizations profiled during Mobtronic LLC M&A deal research, paired with aggregate healthcare provider M&A deal composition.

---

## Methodology & Sampling Disclosure

- **Sampling Frame (Non-Random Convenience Sample):** The DNS posture distributions reflect a **non-random convenience sample of `N=49` healthcare provider organizations** with verified MX records profiled during Mobtronic LLC deal research between **`2026-11-10` and `2026-12-08 UTC`**. This is **not** a random or statistically representative sample of all US clinics or health systems.
- **Tracked Deal Composition:** Deal-type and vertical distributions cover **`N=180` unique announced/closed US healthcare provider M&A deals** (out of `405` researched deals and `506` tracked healthcare M&A signals) collected between **`2026-11-08` and `2026-12-08 UTC`** (`2026-10-28` to `2026-12-08 UTC` for signals). The schema also supports federal CMS Change-of-Ownership (CHOW) filings (`cms_chow_filings_in_snapshot: 0` in this snapshot).
- **Platform vs. Gateway Separation:** Public `MX` and `TXT` records were queried read-only. Rows with `email_platform = NULL` are explicitly labeled **`Unclassified`** (never inferred as custom MX or gateway-fronted). External Secure Email Gateway (SEG) posture is reported separately.
- **Privacy & K-Anonymity:** Every published category enforces **`k >= 3`** k-anonymity (sub-threshold categories are merged into `k >= 3` roll-ups or suppressed). Zero organization names, domains, hostnames, IP addresses, or personal data appear anywhere in `benchmarks.json` or `benchmarks.csv`.

---

## Snapshot Summary (`2026-11-10` to `2026-12-08 UTC`, `N=49` Profiled Provider Organizations)

### 1. Observed Email Platform Distribution (`N=49`, `2026-11-10` to `2026-12-08 UTC`)

| Email Platform | Count (`n`) | Sample (`N`) | Share (`%`) |
| :--- | ---: | ---: | ---: |
| Microsoft 365 | 24 | 49 | 49.0% |
| Unclassified (`email_platform = NULL`) | 11 | 49 | 22.4% |
| Google Workspace | 10 | 49 | 20.4% |
| Other / Self-Hosted | 4 | 49 | 8.2% |

### 2. Observed DMARC Enforcement Posture (`N=49`, `2026-11-10` to `2026-12-08 UTC`)

| DMARC Enforcement Bucket | Count (`n`) | Sample (`N`) | Share (`%`) |
| :--- | ---: | ---: | ---: |
| Enforced: `reject` | 20 | 49 | 40.8% |
| Unenforced (`p=none` or not published) | 18 | 49 | 36.7% |
| Enforced: `quarantine` | 11 | 49 | 22.4% |

### 3. External Email Security Gateway Posture (`N=49`, `2026-11-10` to `2026-12-08 UTC`)

| External Email Gateway | Count (`n`) | Sample (`N`) | Share (`%`) |
| :--- | ---: | ---: | ---: |
| No external email gateway detected | 32 | 49 | 65.3% |
| Proofpoint | 8 | 49 | 16.3% |
| Mimecast | 6 | 49 | 12.2% |
| Cisco Secure Email | 3 | 49 | 6.1% |
| **Combined: Any External Gateway Detected** | **17** | **49** | **34.7%** |

### 4. Tracked Healthcare Provider Deal Verticals (`N=180` Unique Provider Deals, `2026-11-08` to `2026-12-08 UTC`)

Top categories (`k >= 3`): Physician Group (`30/180`, `16.7%`), Senior Living (`20/180`, `11.1%`), Clinic (`18/180`, `10.0%`), Behavioral Health (`13/180`, `7.2%`), Urgent Care (`13/180`, `7.2%`), Dental (`12/180`, `6.7%`), Hospital (`12/180`, `6.7%`), Ambulatory Surgery (`10/180`, `5.6%`), Health System (`10/180`, `5.6%`), Home Health (`8/180`, `4.4%`), Medical Group (`6/180`, `3.3%`), Physical Therapy (`6/180`, `3.3%`), Dermatology (`3/180`, `1.7%`), Health IT (`3/180`, `1.7%`), Hospice (`3/180`, `1.7%`), Other provider verticals `<3` each (`13/180`, `7.2%`).

---

## Reproducing & Testing the Exporter

```bash
# Run deterministic unit tests (verifies k>=3, Unclassified handling, zero domain leaks)
python3 -m unittest test_export_benchmarks.py -v

# Re-export read-only from a compatible SQLite database
python3 export_benchmarks.py --db /path/to/growth.db --out-dir .
```

## Zenodo & Academic Citation

This repository includes `.zenodo.json` and `CITATION.cff` for archival DOI minting on Zenodo and Hugging Face Datasets ingestion.

- **Canonical Benchmarks Page:** [https://mobtronic.org/benchmarks](https://mobtronic.org/benchmarks)
- **Pre-Close Diagnostic CLI:** [github.com/mobtronic-llc/m365-healthcare-ma-readiness](https://github.com/mobtronic-llc/m365-healthcare-ma-readiness)
- **License:** Creative Commons Attribution 4.0 International (`CC-BY-4.0`). Copyright (c) 2026 Mobtronic LLC.
