"""Reproduce findings from the supplied files; benchmarks never enter the engine."""
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import zipfile
import xml.etree.ElementTree as ET
import pandas as pd
from openpyxl import load_workbook
from carboniq.engine import calculate_csv
from carboniq.factors import load_factors

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "dataset and other"
DOCS = ROOT / "docs"


def inspect():
    activity_path = DATA / "carbon_ai_synthetic_operational_activity.csv"
    factor_path = DATA / "carbon_ai_emission_factor_lookup_template.csv"
    activities = pd.read_csv(activity_path, dtype=str, keep_default_na=False)
    factors = pd.read_csv(factor_path, dtype=str, keep_default_na=False)
    au_path = next(DATA.glob("greenhouse*.csv"))
    au = pd.read_csv(au_path, encoding="cp1252", dtype=str, keep_default_na=False)
    facility = au[au["Type"] == "F"]
    numeric_columns = [c for c in au.columns if any(t in c for t in ("(GJ)", "(MWh)", "(t CO2-e)"))]
    numeric_checks = {}
    for column in numeric_columns:
        cleaned = facility[column].str.replace(",", "", regex=False)
        numeric_checks[column] = {"non_numeric_facility_values": int(pd.to_numeric(cleaned, errors="coerce").isna().sum())}
    workbook = load_workbook(next(DATA.glob("*.xlsx")), read_only=True, data_only=True)
    results = workbook["Results"]
    factor_comparison = []
    for _, row in factors[factors["source_location"] != ""].iterrows():
        cell = row["source_location"].split("!")[1]
        actual = results[cell].value
        factor_comparison.append({"cell": cell, "workbook_value_tCO2_per_MWh": actual,
                                  "lookup_value_kgCO2_per_kWh": row["factor_value"],
                                  "matches_to_9_decimal_places": abs(Decimal(str(actual)) - Decimal(row["factor_value"])) <= Decimal("0.0000000005")})
    catalog = load_factors(factor_path.read_bytes())
    strict = calculate_csv(activity_path.read_bytes(), catalog)
    preview = calculate_csv(activity_path.read_bytes(), catalog, allow_reference=True)
    report = {
        "operational": {"records": len(activities), "columns": list(activities.columns),
                        "missing_by_column": {column: int((activities[column] == "").sum()) for column in activities},
                        "facilities": activities[["facility_id", "facility_name", "installed_capacity_mw"]].drop_duplicates().to_dict("records"),
                        "reporting_months": sorted(activities.reporting_month.unique().tolist()),
                        "scope_counts": dict(Counter(activities.scope)), "units": sorted(activities.activity_unit.unique().tolist()),
                        "duplicate_record_ids": int(activities.record_id.duplicated(keep=False).sum()),
                        "duplicate_monthly_aggregates": int(activities.duplicated(["organization_id", "facility_id", "reporting_month", "activity_code"], keep=False).sum()),
                        "unmapped_factor_keys": sorted(set(activities.emission_factor_key) - set(factors.emission_factor_key)),
                        "synthetic_records": int((activities.data_origin == "synthetic").sum())},
        "factors": {"records": len(factors), "missing_values": int((factors.factor_value == "").sum()),
                    "status_counts": dict(Counter(factors.factor_status)), "workbook_comparison": factor_comparison},
        "cea": {"sheets": [{"name": sheet.title, "rows": sheet.max_row, "columns": sheet.max_column} for sheet in workbook],
                "selected_metric": results["C14"].value, "original_unit": "tCO2/MWh", "boundary": "excluding imports; includes renewables and captive generation",
                "financial_year_headers": {"M12": results["M12"].value, "N12": results["N12"].value}},
        "australian_benchmark": {"records": len(au), "encoding": "cp1252", "columns": list(au.columns),
                                 "row_types": dict(Counter(au.Type)), "facility_primary_fuels": dict(Counter(facility["Primary fuel"])),
                                 "missing_or_dash_by_column": {column: int(au[column].isin(["", "-"]).sum()) for column in au},
                                 "facility_numeric_checks": numeric_checks,
                                 "solar_wind_facility_count": int(facility["Primary fuel"].isin(["Solar", "Wind"]).sum()),
                                 "notes": au.loc[~au["Important notes"].isin(["", "-"]), "Important notes"].tolist(),
                                 "use": "Separate benchmarking only. Exclude corporate totals to avoid double counting. No Indian factor joins."},
        "strict_sample_summary": strict["summary"], "reference_sample_summary": preview["summary"],
        "reference_facility_summaries": preview["groups"]["facility_id"],
    }
    workbook.close()
    DOCS.mkdir(exist_ok=True)
    (DOCS / "dataset-inspection.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    with zipfile.ZipFile(DATA / "Carbon_AI_Business_Overview_and_Objectives.docx") as archive:
        document = ET.fromstring(archive.read("word/document.xml"))
        paragraphs = document.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p")
        text = "\n".join("".join(p.itertext()) for p in paragraphs)
        (DOCS / "business-requirements-extract.txt").write_text(text, encoding="utf-8")
    print(json.dumps({"operational_rows": len(activities), "strict": strict["summary"], "reference_preview": preview["summary"], "au_rows": len(au), "factor_comparison": factor_comparison}, indent=2))


if __name__ == "__main__":
    inspect()
