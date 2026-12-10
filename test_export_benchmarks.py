#!/usr/bin/env python3
"""Unit tests for export_benchmarks.py (k-anonymity, read-only URI, Unclassified handling)."""

from __future__ import annotations

import csv
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

import export_benchmarks as mod


class TestExportBenchmarks(unittest.TestCase):
    def _create_fixture_db(self, db_path: Path) -> None:
        con = sqlite3.connect(db_path)
        con.executescript(
            """
            CREATE TABLE signals (
                id INTEGER PRIMARY KEY,
                found_at TEXT,
                url TEXT,
                query TEXT
            );
            CREATE TABLE deals (
                id INTEGER PRIMARY KEY,
                signal_id INTEGER,
                researched_at TEXT,
                is_deal INTEGER,
                provider_deal INTEGER,
                duplicate_of INTEGER,
                deal_type TEXT,
                target_type TEXT
            );
            CREATE TABLE org_profiles (
                org_key TEXT PRIMARY KEY,
                org TEXT,
                mx_ok INTEGER,
                email_platform TEXT,
                email_gateway TEXT,
                dmarc TEXT,
                checked_at TEXT
            );
            """
        )
        # Insert 10 signals & 6 provider deals (including 1 sub-k vertical to test rollup)
        for i in range(1, 11):
            con.execute(
                "INSERT INTO signals VALUES (?, ?, ?, ?)",
                (i, f"2026-11-{10 + i:02d} 12:00:00", f"https://example.org/deal/{i}", "ma_news"),
            )
        deal_rows = [
            (1, 1, "2026-11-12 10:00:00", 1, 1, None, "acquisition", "dental"),
            (2, 2, "2026-11-13 10:00:00", 1, 1, None, "acquisition", "dental"),
            (3, 3, "2026-11-14 10:00:00", 1, 1, None, "acquisition", "dental"),
            (4, 4, "2026-11-15 10:00:00", 1, 1, None, "acquisition", "rare-specialty-a"),
            (5, 5, "2026-11-16 10:00:00", 1, 1, None, "acquisition", "rare-specialty-b"),
            (6, 6, "2026-11-17 10:00:00", 1, 1, None, "acquisition", "rare-specialty-c"),
        ]
        con.executemany("INSERT INTO deals VALUES (?,?,?,?,?,?,?,?)", deal_rows)

        # Insert 12 profiled orgs with mx_ok=1, including secret org names/hostnames that MUST NOT leak
        org_rows = [
            ("secretclinic1", "Secret Clinic One LLC", 1, "Microsoft 365", "Proofpoint", "reject", "2026-11-10 01:00:00"),
            ("secretclinic2", "Secret Clinic Two LLC", 1, "Microsoft 365", "Proofpoint", "reject", "2026-11-11 01:00:00"),
            ("secretclinic3", "Secret Clinic Three LLC", 1, "Microsoft 365", "Proofpoint", "reject", "2026-11-12 01:00:00"),
            ("secretclinic4", "Secret Clinic Four LLC", 1, "Google Workspace", None, "quarantine", "2026-11-13 01:00:00"),
            ("secretclinic5", "Secret Clinic Five LLC", 1, "Google Workspace", None, "quarantine", "2026-11-14 01:00:00"),
            ("secretclinic6", "Secret Clinic Six LLC", 1, "Google Workspace", None, "quarantine", "2026-11-15 01:00:00"),
            ("secretclinic7", "Secret Clinic Seven LLC", 1, None, None, "none", "2026-11-16 01:00:00"),
            ("secretclinic8", "Secret Clinic Eight LLC", 1, None, None, "none", "2026-11-17 01:00:00"),
            ("secretclinic9", "Secret Clinic Nine LLC", 1, None, None, "not published", "2026-11-18 01:00:00"),
            ("secretclinic10", "Secret Clinic Ten LLC", 1, "Other or self-hosted (mail.leaked-domain.com)", None, "reject", "2026-11-19 01:00:00"),
            ("secretclinic11", "Secret Clinic Eleven LLC", 1, "Other or self-hosted (mx.another-leak.org)", None, "reject", "2026-11-20 01:00:00"),
            ("secretclinic12", "Secret Clinic Twelve LLC", 1, "Other or self-hosted (smtp.third-leak.net)", None, "reject", "2026-11-21 01:00:00"),
        ]
        con.executemany("INSERT INTO org_profiles VALUES (?,?,?,?,?,?,?)", org_rows)
        con.commit()
        con.close()

    def test_export_enforces_k_anonymity_unclassified_and_zero_leaks(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            db_path = tmp_dir / "fixture.db"
            self._create_fixture_db(db_path)

            dataset = mod.extract_benchmarks(db_path)
            jpath, cpath = mod.write_exports(dataset, tmp_dir / "out")

            raw_json = jpath.read_text(encoding="utf-8")
            raw_csv = cpath.read_text(encoding="utf-8")

            # Zero org names or MX hostnames may leak
            for forbidden in ("Secret Clinic", "leaked-domain.com", "another-leak.org", "third-leak.net"):
                self.assertNotIn(forbidden, raw_json)
                self.assertNotIn(forbidden, raw_csv)

            # NULL email_platform labeled Unclassified
            plat_map = {r["category"]: r["count"] for r in dataset["distributions"]["email_platform"]}
            self.assertEqual(plat_map["Unclassified"], 3)
            self.assertEqual(plat_map["Other / Self-Hosted"], 3)
            self.assertEqual(plat_map["Microsoft 365"], 3)
            self.assertEqual(plat_map["Google Workspace"], 3)

            # Sub-k verticals rolled up into k>=3 bucket
            vert_map = {r["category"]: r["count"] for r in dataset["distributions"]["provider_target_verticals"]}
            self.assertEqual(vert_map["dental"], 3)
            self.assertEqual(vert_map["Other provider verticals (<3 each)"], 3)

            # Methodology includes non-random convenience sample notice
            self.assertIn("Non-random convenience sample", dataset["methodology"])
            self.assertNotIn("primary statistical authority", raw_json.lower())

            # CSV rows all satisfy k >= 3
            with open(cpath, "r", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertGreater(len(rows), 5)
            for row in rows:
                self.assertGreaterEqual(int(row["count"]), mod.K_ANONYMITY_MIN)


if __name__ == "__main__":
    unittest.main()
