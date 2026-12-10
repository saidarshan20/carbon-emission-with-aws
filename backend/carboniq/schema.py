"""Monthly activity contract, based on the supplied synthetic dataset.

Scope/category mappings describe this MVP's boundary, not universal accounting rules.
Changes to that boundary require an explicit mapping review.
"""

ACTIVITY_FIELDS = (
    "record_id", "organization_id", "organization_name", "facility_id", "facility_name",
    "facility_type", "state", "country", "installed_capacity_mw", "reporting_month",
    "financial_year", "scope", "scope3_category", "activity_code", "activity_description",
    "activity_quantity", "activity_unit", "emission_factor_key", "data_origin", "qa_status",
)

FACTOR_FIELDS = (
    "emission_factor_key", "activity_code", "input_unit", "factor_unit", "factor_value",
    "gas_basis", "geography", "financial_year", "source", "source_location", "factor_status", "notes",
)

# activity_code -> (unit, scope, scope 3 category)
ACTIVITIES = {
    "GENERATOR_DIESEL": ("litre", "Scope 1", ""),
    "OWNED_FLEET_DIESEL": ("litre", "Scope 1", ""),
    "OWNED_FLEET_PETROL": ("litre", "Scope 1", ""),
    "PURCHASED_GRID_ELECTRICITY": ("kWh", "Scope 2", ""),
    "OUTSOURCED_MAINTENANCE_TRAVEL": ("vehicle_km", "Scope 3", "Category 1 - Purchased goods and services"),
    "UPSTREAM_FREIGHT": ("tonne_km", "Scope 3", "Category 4 - Upstream transportation and distribution"),
    "LANDFILL_WASTE": ("kg", "Scope 3", "Category 5 - Waste generated in operations"),
    "EMPLOYEE_COMMUTING": ("passenger_km", "Scope 3", "Category 7 - Employee commuting"),
}
