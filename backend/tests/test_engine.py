from dataclasses import replace
from decimal import Decimal
import pytest
from carboniq.csv_io import InputError, read_csv
from carboniq.engine import calculate_csv
from carboniq.factors import load_factors
from carboniq.schema import ACTIVITY_FIELDS
from conftest import ROOT, csv_bytes


def run(row, catalog, **kwargs):
    return calculate_csv(csv_bytes([row]), catalog, **kwargs)


def approved(catalog, row, gas_basis="CO2 only"):
    # TEST-ONLY catalog approval; never changes the provided source files.
    factors = {key: dict(value) for key, value in catalog.factors.items()}
    factor = factors[row["emission_factor_key"]]
    factor["factor_status"] = "APPROVED"
    factor["gas_basis"] = gas_basis
    factor["factor_unit"] = "kgCO2e/kWh" if gas_basis == "CO2e" else "kgCO2/kWh"
    return replace(catalog, factors=factors)


def test_reference_is_not_approved_by_default(grid_row, catalog):
    report = run(grid_row, catalog)
    assert report["results"][0]["status"] == "factor_review_required"
    assert report["results"][0]["emissions_kg"] is None
    assert all(v is None for v in report["summary"]["totals"].values())


def test_exact_reference_multiplication_and_metadata(grid_row, catalog):
    report = run(grid_row, catalog, allow_reference=True)
    row = report["results"][0]
    assert Decimal(row["emissions_kg"]) == Decimal("12588.4") * Decimal("0.728861541")
    assert row["status"] == "calculated_reference"
    assert row["factor"]["source_location"] == "Results!M14"
    assert report["factor_catalog_sha256"] == catalog.sha256
    assert report["summary"]["totals"]["approved_co2_kg"] is None
    assert report["summary"]["inventory_complete"] is False


@pytest.mark.parametrize("gas,key", [("CO2 only", "approved_co2_kg"), ("CO2e", "approved_co2e_kg")])
def test_approved_values_stay_in_their_gas_bucket(grid_row, catalog, gas, key):
    report = run(grid_row, approved(catalog, grid_row, gas))
    assert report["results"][0]["status"] == "calculated"
    assert report["summary"]["totals"][key] is not None
    assert sum(value is not None for value in report["summary"]["totals"].values()) == 1
    assert report["summary"]["uploaded_records_all_approved"] is True
    assert report["summary"]["inventory_complete"] is False


def test_zero_is_valid_but_missing_is_not_zero(grid_row, catalog):
    grid_row["activity_quantity"] = "0"
    report = run(grid_row, catalog, allow_reference=True)
    assert Decimal(report["results"][0]["emissions_kg"]) == 0
    assert report["summary"]["totals"]["reference_co2_kg"] is not None


@pytest.mark.parametrize("value", ["", "-1", "NaN", "Infinity", "-Infinity", "abc", "1e999", "0.0000000001"])
def test_bad_quantities_are_rejected(grid_row, catalog, value):
    grid_row["activity_quantity"] = value
    result = run(grid_row, catalog, allow_reference=True)["results"][0]
    assert result["status"] == "invalid"
    assert result["emissions_kg"] is None


@pytest.mark.parametrize("field,value", [
    ("activity_unit", "MWh"), ("scope", "Scope 1"), ("scope3_category", "Category 7"),
    ("reporting_month", "2023-13"), ("reporting_month", "2023-4"), ("reporting_month", "0000-04"),
    ("financial_year", "2024-25"), ("country", "Australia"), ("emission_factor_key", "unknown"),
    ("emission_factor_key", "GRID_IMPORT_FY_2024_2025"), ("activity_code", "AVOIDED_EMISSIONS"),
    ("facility_id", ""), ("facility_type", "Coal"), ("installed_capacity_mw", "0"), ("data_origin", "unknown"),
])
def test_activity_contract(grid_row, catalog, field, value):
    grid_row[field] = value
    result = run(grid_row, catalog, allow_reference=True)["results"][0]
    assert result["status"] == "invalid"
    assert result["emissions_kg"] is None


def test_missing_factor_preserves_null(grid_row, catalog):
    grid_row.update(activity_code="GENERATOR_DIESEL", activity_quantity="1000", activity_unit="litre", scope="Scope 1", emission_factor_key="DIESEL_GENERATOR_L")
    report = run(grid_row, catalog, allow_reference=True)
    result = report["results"][0]
    assert result["status"] == "factor_missing"
    assert result["emissions_kg"] is None
    assert report["summary"]["calculated_count"] == 0
    assert report["summary"]["totals"]["reference_co2e_kg"] is None


@pytest.mark.parametrize("same_id", [True, False])
def test_all_duplicate_aggregates_are_excluded(grid_row, catalog, same_id):
    other = dict(grid_row)
    if not same_id:
        other["record_id"] = "DIFFERENT-ID"
        other["activity_quantity"] = "77"
    report = calculate_csv(csv_bytes([grid_row, other]), catalog, allow_reference=True)
    assert [r["status"] for r in report["results"]] == ["duplicate", "duplicate"]
    assert report["summary"]["calculated_count"] == 0
    assert report["summary"]["invalid_count"] == 2


def test_same_id_across_months_is_duplicate(grid_row, catalog):
    other = dict(grid_row, reporting_month="2023-05")
    report = calculate_csv(csv_bytes([grid_row, other]), catalog, allow_reference=True)
    assert report["summary"]["status_counts"] == {"duplicate": 2}


@pytest.mark.parametrize("change", [{"factor_unit": "tCO2/MWh"}, {"geography": "Australia"}, {"gas_basis": "CO2e"}, {"activity_code": "GENERATOR_DIESEL"}])
def test_incompatible_factor_is_never_used(grid_row, catalog, change):
    factors = {key: dict(value) for key, value in catalog.factors.items()}
    factors[grid_row["emission_factor_key"]].update(change)
    result = run(grid_row, replace(catalog, factors=factors), allow_reference=True)["results"][0]
    assert result["status"] == "invalid"
    assert result["emissions_kg"] is None


def test_entire_provided_dataset_has_expected_coverage(catalog):
    content = (ROOT / "dataset and other/carbon_ai_synthetic_operational_activity.csv").read_bytes()
    strict = calculate_csv(content, catalog)
    preview = calculate_csv(content, catalog, allow_reference=True)
    assert strict["summary"]["status_counts"] == {"factor_missing": 672, "factor_review_required": 96}
    assert preview["summary"]["status_counts"] == {"factor_missing": 672, "calculated_reference": 96}
    assert preview["summary"]["record_coverage_percent"] == 12.5
    assert preview["synthetic_record_count"] == 768
    assert len(preview["groups"]["facility_id"]) == 4
    assert len(preview["groups"]["reporting_month"]) == 24
    assert preview["summary"]["totals"]["approved_co2e_kg"] is None
    assert strict["input_sha256"] == preview["input_sha256"]


@pytest.mark.parametrize("data", [b"", b"foo,bar\n1,2", b"\xff", b"record_id,record_id\na,b", b"\x00"])
def test_bad_csv_has_clear_file_error(data):
    with pytest.raises(InputError):
        read_csv(data, ACTIVITY_FIELDS)


def test_row_limit_and_ragged_rows(grid_row):
    with pytest.raises(InputError, match="record limit"):
        read_csv(csv_bytes([grid_row, grid_row]), ACTIVITY_FIELDS, max_rows=1)
    with pytest.raises(InputError, match="number of fields"):
        read_csv(csv_bytes([grid_row]) + b"too,few,fields\n", ACTIVITY_FIELDS)


def test_factor_catalog_rejects_duplicate_keys():
    data = (ROOT / "dataset and other/carbon_ai_emission_factor_lookup_template.csv").read_bytes()
    duplicate = data + data.splitlines(keepends=True)[1]
    with pytest.raises(InputError, match="duplicate factor"):
        load_factors(duplicate)


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-1", "1e13", "1e-19"])
def test_catalog_rejects_invalid_factor_values(value):
    data = (ROOT / "dataset and other/carbon_ai_emission_factor_lookup_template.csv").read_bytes()
    with pytest.raises(InputError, match="value must"):
        load_factors(data.replace(b"0.728861541", value.encode()))


def test_reference_opt_in_cannot_use_revoked_factor(grid_row, catalog):
    factors = {key: dict(value) for key, value in catalog.factors.items()}
    factors[grid_row["emission_factor_key"]]["factor_status"] = "REVOKED"
    result = run(grid_row, replace(catalog, factors=factors), allow_reference=True)["results"][0]
    assert result["status"] == "factor_review_required"
    assert result["emissions_kg"] is None


def test_approved_factor_requires_source_location(grid_row, catalog):
    updated = approved(catalog, grid_row)
    updated.factors[grid_row["emission_factor_key"]]["source_location"] = ""
    assert run(grid_row, updated)["results"][0]["status"] == "invalid"


def test_extreme_supported_precision_is_not_rounded(grid_row, catalog):
    updated = approved(catalog, grid_row)
    updated.factors[grid_row["emission_factor_key"]]["factor_value"] = "999999999999.123456789123456789"
    grid_row["activity_quantity"] = "999999999999999.123456789"
    report = run(grid_row, updated)
    assert report["summary"]["totals"]["approved_co2_kg"] == "999999999999122580245912457.557328000641975310750190521"
