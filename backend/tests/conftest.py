import csv
import io
from pathlib import Path
import pytest
from carboniq.factors import load_factors
from carboniq.schema import ACTIVITY_FIELDS

ROOT = Path(__file__).resolve().parents[2]

@pytest.fixture
def catalog():
    return load_factors((ROOT / "dataset and other/carbon_ai_emission_factor_lookup_template.csv").read_bytes())

@pytest.fixture
def grid_row():
    with (ROOT / "dataset and other/carbon_ai_synthetic_operational_activity.csv").open(encoding="utf-8-sig", newline="") as f:
        return dict(next(row for row in csv.DictReader(f) if row["activity_code"] == "PURCHASED_GRID_ELECTRICITY"))

def csv_bytes(rows):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=ACTIVITY_FIELDS)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")
