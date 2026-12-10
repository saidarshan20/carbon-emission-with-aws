CARBON AI MVP — SYNTHETIC OPERATIONAL ACTIVITY PACKAGE
===================================================
Created: 2026-11-20

FILES
1. carbon_ai_synthetic_operational_activity.csv — 768 rows of entirely synthetic, fictional monthly operating activities, for CSV upload to Amazon S3 and deterministic emissions calculation with AWS Lambda.
2. carbon_ai_emission_factor_lookup_template.csv — 9 factor keys matching every activity. Two actual CO2 grid-rate reference values are transcribed from the user-supplied CEA baseline workbook; seven source-specific factors remain unpopulated pending authoritative sourcing/approval.

COVERAGE
- Organization: GreenPower Energy (synthetic; NOT a real operator)
- Facilities: Rajasthan Solar (50 MW); Gujarat Wind (80 MW); Karnataka Solar (35 MW); Tamil Nadu Wind (60 MW). Names and operating values are fictional.
- Reporting months: April 2023 through March 2025 (24 months).
- Monthly records: four facilities x eight activity types x 24 months = 768 records.
- Counts: {'Scope 1': 288, 'Scope 2': 96, 'Scope 3': 384}.
- Activities: generator diesel, company vehicle diesel, company vehicle petrol, purchased grid electricity, outsourced maintenance travel, incoming third-party freight, landfill waste, employee commuting.
- Every activity_quantity is positive and the unit is encoded per row.
- `data_origin=synthetic` and `qa_status=fictional_test_data_only` intentionally distinguish simulations from measured activity records.

IMPORTANT FACTOR NOTES
- The uploaded Indian CEA CO2 Baseline Database version 22.0 includes grid factors but does NOT contain approved kgCO2e per litre for diesel/petrol, third-party travel/freight, employee commuting or waste disposal. Those keys are deliberately left blank.
- From worksheet 'Results', row 14, 'Weighted Average Grid Emission Rate (Incl. RES,Captive)', excluding imports:
  FY 2023-24 (cell M14): 0.7288615409681269 tCO2/MWh = 0.7288615409681269 kgCO2/kWh.
  FY 2024-25 (cell N14): 0.7121402774099946 tCO2/MWh = 0.7121402774099946 kgCO2/kWh.
- These values are CO2-only and are NOT by themselves full CO2e coefficients. Validate the suitability, geographical boundary, and accounting method before using the rates for Scope 2 reporting. Never describe these as verified Scope 2 CO2e.
- Synthetic records are not the Australian Clean Energy Regulator dataset. Do not join Indian CEA factor values to Australian facilities. Use the Australian dataset as a separate reporting/benchmark reference only.

HOW TO USE
1. Streamlit: upload carbon_ai_synthetic_operational_activity.csv.
2. S3: retain the uploaded file and versioned emission-factor lookup.
3. Lambda: validate facility_id, reporting_month, scope, activity_code, quantity>=0, and exact expected units; join emission_factor_key to the factor table.
4. Calculate ONLY when a suitable vetted factor has been populated; otherwise mark row emissions as 'factor_missing' (do not silently treat missing factors as zero).
5. For the two existing grid keys, experimental calculation of CO2 kg = activity_quantity in kWh x factor_value in kgCO2/kWh, only with the caveats above. For end-to-end CO2e calculations of all scopes, additional suitably documented factors are needed.
6. DynamoDB: store both activity records and calculated results with factor key, factor source, period, units and calculation status.
7. Streamlit: show totals clearly labeled CO2-only or CO2e, and disclose coverage/missing factors; Bedrock Agent must call retrieval tools rather than invent figures.

DATA DICTIONARY
record_id: unique synthetic record identifier
organization_id, organization_name: fictional organization
facility_id, facility_name: fictional facility identifier and name
facility_type: Solar or Wind
state, country: Indian state and country
installed_capacity_mw: illustrative nameplate capacity
reporting_month: YYYY-MM monthly reporting period
financial_year: Indian fiscal-year label (Apr-Mar)
scope: Scope 1, Scope 2, or Scope 3
scope3_category: illustrative GHG Protocol Scope 3 category, empty for other scopes; confirm boundary/classification with accounting owner
activity_code, activity_description: normalized operational activity
activity_quantity: non-negative synthetic recorded quantity
activity_unit: litre, kWh, vehicle_km, tonne_km, kg, passenger_km
emission_factor_key: join key to the lookup
 data_origin: synthetic
qa_status: fictional_test_data_only

LIMITATION
Do NOT use fictional operating activity data for any real facility inventory, regulatory filing, ESG disclosure, or claim about actual carbon savings. The simulation is solely for architecture and analytics testing.
