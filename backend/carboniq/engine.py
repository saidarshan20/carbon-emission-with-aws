"""Pure Python engine suitable for reuse by a future Lambda adapter.

No network, filesystem, API, pandas or LLM dependency. Decimal arithmetic is retained
as strings in the JSON contract; consumers can format values without rounding the ledger.
"""

from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext
from hashlib import sha256
import re
from uuid import uuid4

from . import __version__
from .csv_io import read_csv
from .factors import FactorCatalog
from .schema import ACTIVITIES, ACTIVITY_FIELDS

CALCULATED = {"calculated", "calculated_reference"}
NATURAL_KEY = ("organization_id", "facility_id", "reporting_month", "activity_code")


def _number(value: str, *, positive: bool = False) -> Decimal:
    try:
        number = Decimal(value)
        if not number.is_finite() or number < 0 or number > Decimal("1e15"):
            raise InvalidOperation
        if positive and number == 0:
            raise InvalidOperation
        if number.as_tuple().exponent < -9:
            raise InvalidOperation
        return number
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("must be finite, non-negative, <= 1e15 and have at most 9 decimal places"
                         + (" (and greater than zero)" if positive else "")) from exc


def _validate(row: dict) -> list[str]:
    errors = [f"{field}: required" for field in ACTIVITY_FIELDS
              if field != "scope3_category" and not row.get(field)]
    for field in ("activity_quantity", "installed_capacity_mw"):
        if row.get(field):
            try:
                _number(row[field], positive=field == "installed_capacity_mw")
            except ValueError as exc:
                errors.append(f"{field}: {exc}")
    month = row.get("reporting_month", "")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        errors.append("reporting_month: expected YYYY-MM")
    else:
        year, month_number = map(int, month.split("-"))
        try:
            date(year, month_number, 1)
            start = year if month_number >= 4 else year - 1
            if row.get("financial_year") != f"{start:04d}-{(start + 1) % 100:02d}":
                errors.append("financial_year: does not match the April-March reporting period")
        except ValueError:
            errors.append("reporting_month: year is outside the supported calendar")
    activity = ACTIVITIES.get(row.get("activity_code"))
    if activity is None:
        errors.append("activity_code: unsupported activity")
    else:
        for field, expected in zip(("activity_unit", "scope", "scope3_category"), activity):
            if row.get(field, "") != expected:
                errors.append(f"{field}: expected {expected!r}")
    if row.get("facility_type") not in {"Solar", "Wind"}:
        errors.append("facility_type: expected Solar or Wind")
    if row.get("country") != "India":
        errors.append("country: this activity contract supports India only; benchmarks are separate")
    if row.get("data_origin") not in {"synthetic", "measured", "estimated"}:
        errors.append("data_origin: expected synthetic, measured or estimated")
    return errors


def _calculate(row: dict, catalog: FactorCatalog, allow_reference: bool) -> dict:
    result = {"activity": row, "status": "invalid", "messages": [], "factor": None,
              "emissions_kg": None, "gas_basis": None, "approval_basis": None}
    result["messages"] = _validate(row)
    if result["messages"]:
        return result
    factor = catalog.factors.get(row["emission_factor_key"])
    if factor is None:
        result["messages"] = ["emission_factor_key: not found in the factor catalog"]
        return result
    result["factor"] = dict(factor)
    mismatches = []
    for activity_field, factor_field in (("activity_code", "activity_code"), ("activity_unit", "input_unit"),
                                         ("country", "geography")):
        if row[activity_field] != factor[factor_field]:
            mismatches.append(f"Factor {factor_field} does not match activity {activity_field}")
    if factor["financial_year"] not in {"All", row["financial_year"]}:
        mismatches.append("Factor financial_year does not match activity financial_year")
    numerator = {"CO2 only": "kgCO2", "CO2e": "kgCO2e"}.get(factor["gas_basis"])
    if not numerator or factor["factor_unit"] != f"{numerator}/{factor['input_unit']}":
        mismatches.append("Factor units and gas_basis are inconsistent or unsupported")
    if mismatches:
        result["messages"] = mismatches
        return result
    result["gas_basis"] = factor["gas_basis"]
    if not factor["factor_value"]:
        result.update(status="factor_missing", messages=["No documented factor value; emissions remain null."])
        return result
    status = factor["factor_status"]
    if status == "APPROVED":
        if not factor.get("source_location"):
            result["messages"] = ["An approved factor must retain a source_location."]
            return result
        result.update(status="calculated", approval_basis="approved")
    elif status == "REFERENCE_REVIEW_REQUIRED" and allow_reference:
        result.update(status="calculated_reference", approval_basis="reference_preview",
                      messages=["Experimental CO2 reference calculation. Applicability is not approved for reporting."])
    else:
        result.update(status="factor_review_required", messages=["Factor has not been approved for this calculation."])
        return result
    with localcontext() as context:
        context.prec = 80
        result["emissions_kg"] = format(Decimal(row["activity_quantity"]) * Decimal(factor["factor_value"]), "f")
    return result


def summarize(results: list[dict]) -> dict:
    counts = Counter(r["status"] for r in results)
    buckets = {"approved_co2_kg": [], "approved_co2e_kg": [], "reference_co2_kg": [], "reference_co2e_kg": []}
    for result in results:
        if result["status"] in CALCULATED:
            prefix = "approved" if result["status"] == "calculated" else "reference"
            gas = "co2" if result["gas_basis"] == "CO2 only" else "co2e"
            buckets[f"{prefix}_{gas}_kg"].append(Decimal(result["emissions_kg"]))
    with localcontext() as context:
        context.prec = 80
        totals = {key: format(sum(values, Decimal(0)), "f") if values else None
                  for key, values in buckets.items()}
    calculated = sum(counts[s] for s in CALCULATED)
    return {"record_count": len(results), "calculated_count": calculated,
            "approved_count": counts["calculated"], "reference_count": counts["calculated_reference"],
            "uncalculated_count": len(results) - calculated,
            "invalid_count": counts["invalid"] + counts["duplicate"],
            "status_counts": dict(counts), "totals": totals,
            "record_coverage_percent": round(100 * calculated / len(results), 2) if results else 0,
            "uploaded_records_all_approved": bool(results) and counts["calculated"] == len(results),
            "inventory_complete": False}


def calculate_csv(data: bytes, catalog: FactorCatalog, *, allow_reference: bool = False,
                  max_rows: int = 10000) -> dict:
    rows = read_csv(data, ACTIVITY_FIELDS, max_rows=max_rows)
    ids = Counter(row["record_id"] for row in rows if row["record_id"])
    keys = Counter(tuple(row[field] for field in NATURAL_KEY) for row in rows)
    # Reject every member of a duplicate set: selecting a winner would be arbitrary.
    results = []
    for index, row in enumerate(rows, start=2):
        result = _calculate(row, catalog, allow_reference)
        result["csv_record_number"] = index
        if ids[row["record_id"]] > 1 or keys[tuple(row[field] for field in NATURAL_KEY)] > 1:
            result.update(status="duplicate", emissions_kg=None, approval_basis=None,
                          messages=result["messages"] + ["Duplicate record ID or monthly facility/activity aggregate; all occurrences excluded."])
        results.append(result)
    groups = {}
    for dimension in ("facility_id", "scope", "reporting_month"):
        grouped = defaultdict(list)
        for result in results:
            grouped[result["activity"].get(dimension) or "(missing)"].append(result)
        groups[dimension] = [{"key": key,
                              "label": group[0]["activity"].get("facility_name", key) if dimension == "facility_id" else key,
                              **summarize(group)} for key, group in sorted(grouped.items())]
    return {"run_id": str(uuid4()), "created_at": datetime.now(timezone.utc).isoformat(),
            "engine_version": __version__, "input_sha256": sha256(data).hexdigest(),
            "factor_catalog_sha256": catalog.sha256, "reference_preview_enabled": allow_reference,
            "synthetic_record_count": sum(r["data_origin"] == "synthetic" for r in rows),
            "warnings": ["Partial activity inventory: missing and invalid rows are excluded, never treated as zero.",
                         "CO2-only, CO2e, approved and reference subtotals are separate; do not add them into a footprint.",
                         "Record coverage is not emissions coverage. Organizational boundary completeness has not been assessed.",
                         "Avoided generation emissions are not calculated or deducted."],
            "summary": summarize(results), "groups": groups, "results": results}
