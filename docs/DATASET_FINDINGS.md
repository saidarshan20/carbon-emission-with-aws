# Dataset inspection and processing contract

Inspected the actual supplied DOCX, both Indian CSVs, CEA workbook and Australian CSV before implementation. Run `python scripts/inspect_datasets.py` in the installed environment to regenerate [dataset-inspection.json](dataset-inspection.json) and the [business requirements extract](business-requirements-extract.txt). No source data was modified.

## Operational data

`carbon_ai_synthetic_operational_activity.csv` contains 768 records and 20 columns: four facilities × eight activities × 24 months (2023-04 through 2025-03). All quantities are positive in the provided file, all rows are explicitly synthetic, and `qa_status` is `fictional_test_data_only`. Scope counts are 288 Scope 1, 96 Scope 2 and 384 Scope 3.

| Facility | ID | Type | Capacity |
| --- | --- | --- | --- |
| Solar Rajasthan | IN-SOL-RAJ-001 | Solar | 50 MW |
| Wind Gujarat | IN-WND-GUJ-002 | Wind | 80 MW |
| Solar Karnataka | IN-SOL-KAR-003 | Solar | 35 MW |
| Wind Tamil Nadu | IN-WND-TN-004 | Wind | 60 MW |

Identity fields: `record_id`, `organization_id`, `organization_name`, `facility_id`, `facility_name`, `facility_type`, `state`, `country`, `installed_capacity_mw`.

Period and boundary fields: `reporting_month`, `financial_year`, `scope`, `scope3_category`.

Calculation fields: `activity_code`, `activity_description`, `activity_quantity`, `activity_unit`, `emission_factor_key`.

Provenance fields: `data_origin`, `qa_status`.

All required columns are populated. `scope3_category` is blank in exactly 384 records for scopes 1 and 2; these blanks are intentional. No duplicate record IDs or organization/facility/month/activity aggregates were found. All nine operational factor keys map to the catalog. The engine supports zero quantities as valid; a known zero calculation is distinct from missing emissions.

## Activity-to-factor mappings

These classifications preserve the supplied MVP boundary. Scope 3 ownership and category treatment require confirmation before real reporting.

| Activity code | Scope / category | Exact unit | Factor key |
| --- | --- | --- | --- |
| GENERATOR_DIESEL | 1 | litre | DIESEL_GENERATOR_L |
| OWNED_FLEET_DIESEL | 1 | litre | DIESEL_FLEET_L |
| OWNED_FLEET_PETROL | 1 | litre | PETROL_FLEET_L |
| PURCHASED_GRID_ELECTRICITY | 2 | kWh | GRID_IMPORT_FY_2023_2024 or GRID_IMPORT_FY_2024_2025 |
| OUTSOURCED_MAINTENANCE_TRAVEL | 3 / Category 1 | vehicle_km | OUTSOURCED_MAINTENANCE_KM |
| UPSTREAM_FREIGHT | 3 / Category 4 | tonne_km | UPSTREAM_FREIGHT_TONNE_KM |
| LANDFILL_WASTE | 3 / Category 5 | kg | NONHAZ_WASTE_LANDFILL_KG |
| EMPLOYEE_COMMUTING | 3 / Category 7 | passenger_km | EMPLOYEE_COMMUTE_PKM |

## Factor catalog and CEA workbook

The factor catalog has 12 columns: `emission_factor_key`, `activity_code`, `input_unit`, `factor_unit`, `factor_value`, `gas_basis`, `geography`, `financial_year`, `source`, `source_location`, `factor_status`, `notes`.

Seven of nine entries have blank `factor_value` and `source_location`, with status `MISSING_APPROVED_FACTOR`. Their units are kgCO2e per corresponding input unit, but a unit label alone does not provide a factor. No fuel, transport, commuting or waste factor is inferred from illustrative business-document examples.

The actual CEA workbook contains `Data`, `Results`, `Transfer (1G)`, `Units + Abbrev` and `Assumptions` worksheets. Only the specific grid-rate references below are selected. Workbook values are read from their saved/cached calculation results; the inspection script does not recalculate Excel formulas or follow external links.

| Financial year | Source cell | Original tCO₂/MWh | Catalog kgCO₂/kWh |
| --- | --- | --- | --- |
| 2023-24 | Results!M14 | 0.7288615409681269 | 0.728861541 |
| 2024-25 | Results!N14 | 0.7121402774099946 | 0.712140277 |

`Results!C14` labels the metric **Weighted Average Grid Emission Rate (Incl. RES,Captive)**. The selected section excludes imports; year headers are verified in `M12` and `N12`. Both catalogue values agree with the workbook to nine decimal places. tCO₂/MWh and kgCO₂/kWh are numerically equivalent because both numerator and denominator change by 1,000.

These are **CO₂-only reference values** and carry `REFERENCE_REVIEW_REQUIRED`. Scope 2 location-based suitability, geography, financial year and methodology must be reviewed before approval. They are neither all-gas CO₂e factors nor approved by the software. The engine uses the exact supplied CSV values and retains the workbook cell references rather than silently switching precision or selecting another workbook metric.

## Validation rules

- File: UTF-8 with optional BOM, well-formed comma-separated CSV, unique header names, all required columns, matching field counts, non-empty data, at most 10,000 records. Upload endpoint accepts `.csv` files up to 10 MiB. Extra columns are retained as metadata.
- Required row fields: every operational field except category, which is conditional on the activity mapping. Whitespace is normalized.
- Quantities: finite, non-negative, at most 1e15 and at most nine decimal places. Capacity must additionally be greater than zero. Reject NaN, infinity, negative and non-numeric values.
- Periods: strict calendar-valid `YYYY-MM`, and matching Indian April–March fiscal year in `YYYY-YY` form.
- Boundary: supported activity code, exact unit, scope and full Scope 3 category string. Facility type must be Solar/Wind; country must be India for this contract. Origins supported: synthetic, measured, estimated. Origin and QA markers are retained in every result.
- Duplicates: all occurrences of duplicate `record_id` or `(organization_id, facility_id, reporting_month, activity_code)` are excluded, even when values differ. Duplicate detection is within an upload; cross-upload idempotency is deferred until persistent ingestion.
- Factor catalog: unique non-empty keys, required metadata, finite non-negative populated values at most 1e12 with at most 18 decimal places. No automatic filling of blanks. A factor's source is required; approved calculations also require a source location.
- Compatibility: key must resolve; activity, input unit, India geography and fiscal year (or explicit `All`) must match. Supported numerator units are kgCO2 and kgCO2e, consistent with `CO2 only` or `CO2e`. No automatic conversions or unreviewed fallback factors.
- Approval: strict mode accepts only `APPROVED`; explicit reference mode additionally permits `REFERENCE_REVIEW_REQUIRED`. Other statuses remain unresolved. Approval is a catalog assertion, not external verification.

Row errors do not abort valid rows. File-schema errors reject the file with HTTP 422; catalog-loading errors produce HTTP 503. Missing/inapplicable rows have null emissions, accompanied by explanations. The engine does not assert that facility metadata is a verified asset registry or that every real emission source has been uploaded.

## Sample outcome

| Mode | Calculated | Unresolved | Coverage |
| --- | --- | --- | --- |
| Approved factors only (default) | 0 | 672 missing + 96 review required | 0% of records |
| Explicit reference preview | 96 CO₂-only electricity records | 672 missing | 12.5% of records |

The full reference subtotal is **1,192,070.7338662571 kg CO₂** across the synthetic two-year activity dataset. It is unapproved and incomplete. CO₂e subtotals remain null. Record coverage says nothing about the share of emissions represented by excluded records. Facility, scope and monthly subtotals retain these same limitations.

## Australian benchmark: inspected separately

`greenhouse-and-energy-information-designated-generation-facility-2024-25-0.csv` requires **CP1252** decoding (a UTF-8 read fails). It contains **809 records × 14 columns**, not the Indian activity schema. Record types are **670 `F` facility rows** and **139 `C` corporate totals**. There are 133 Solar and 110 Wind facility rows.

Actual headers include `Reporting entity`, `Facility name`, `Type`, `State`, `Electricity production (GJ)`, `Electricity production (MWh)`, scope 1/2/total emissions in **t CO2-e**, emissions intensity in **t CO2-e/MWh**, `Grid connected`, `Grid`, `Primary fuel`, and `Important notes`. Several emissions headers contain embedded newlines. The JSON inspection retains exact header strings.

Numeric strings contain thousands separators. After removing commas, all facility values in the generation and emissions columns parse numerically. `-` is a missing/not-applicable marker, especially for the 139 corporate records' state, intensity, grid and primary fuel fields. `Important notes` has 807 dash markers and two populated notes about the same Callide C generation facility being reported under two entities. Future aggregation must address this documented double reporting in addition to excluding corporate totals.

This dataset represents Australian reported facility emissions/generation, not activity-specific Indian emission factors. There is no operational generation output in the Indian activity CSV, so a defensible Indian tCO₂e/MWh intensity comparison is unavailable. Installed MW capacity is not generated MWh. No cross-country merging, factor inference or intensity claim is performed in Phase 1.
