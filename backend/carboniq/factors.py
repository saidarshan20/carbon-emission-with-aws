"""Load a versioned factor snapshot without filling absent values."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from hashlib import sha256

from .csv_io import InputError, read_csv
from .schema import FACTOR_FIELDS


@dataclass(frozen=True)
class FactorCatalog:
    factors: dict[str, dict[str, str]]
    sha256: str


def load_factors(data: bytes) -> FactorCatalog:
    rows = read_csv(data, FACTOR_FIELDS)
    factors = {}
    for row in rows:
        key = row["emission_factor_key"]
        if not key or key in factors:
            raise InputError(f"Missing or duplicate factor key: {key!r}.")
        for field in ("activity_code", "input_unit", "factor_unit", "gas_basis", "geography",
                      "financial_year", "source", "factor_status"):
            if not row[field]:
                raise InputError(f"Factor {key}: missing {field}.")
        if row["factor_value"]:
            try:
                value = Decimal(row["factor_value"])
                if not value.is_finite() or not 0 <= value <= Decimal("1e12") or value.as_tuple().exponent < -18:
                    raise InvalidOperation
            except InvalidOperation as exc:
                raise InputError(f"Factor {key}: value must be finite, non-negative, <= 1e12 with at most 18 decimal places.") from exc
        factors[key] = row
    return FactorCatalog(factors, sha256(data).hexdigest())
