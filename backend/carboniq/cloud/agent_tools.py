"""Read-only Bedrock action group. Tenant/run scope comes from trusted session attributes."""
from collections import defaultdict
from decimal import Decimal
import json
import logging
from ..engine import summarize
from .errors import ApiError
from .service import SAFE_ORG, get_service, validate_id

logger = logging.getLogger(__name__)


def insights(report):
    activities = defaultdict(list)
    for row in report["results"]:
        activities[row["activity"]["activity_code"]].append(row)
    grouped = [{"activity_code": code, **summarize(rows)} for code, rows in activities.items()]
    hotspots = {}
    for metric in report["summary"]["totals"]:
        available = [item for item in grouped if item["totals"][metric] is not None]
        available.sort(key=lambda item: Decimal(item["totals"][metric]), reverse=True)
        hotspots[metric] = [{"activity_code": item["activity_code"], "subtotal_kg": item["totals"][metric]} for item in available[:3]]
    source_fields = ("emission_factor_key", "factor_value", "factor_unit", "gas_basis", "geography", "financial_year", "source", "source_location", "factor_status")
    sources = {}
    for row in report["results"]:
        if row["factor"] and row["emissions_kg"] is not None:
            factor = row["factor"]
            sources[factor["emission_factor_key"]] = {key: factor[key] for key in source_fields}
    facts = {"run_id": report["run_id"], "input_sha256": report["input_sha256"],
        "factor_catalog_sha256": report["factor_catalog_sha256"], "summary": report["summary"],
        "synthetic_record_count": report["synthetic_record_count"], "warnings": report["warnings"],
        "facility_summaries": report["groups"]["facility_id"][:12],
        "scope_summaries": report["groups"]["scope"][:4],
        "monthly_summaries": report["groups"]["reporting_month"][-12:],
        "hotspots_by_separate_metric": hotspots, "factor_sources": list(sources.values())[:12],
        "limits": {"facilities_returned": min(12, len(report["groups"]["facility_id"])),
                   "facilities_total": len(report["groups"]["facility_id"]), "months_returned": min(12, len(report["groups"]["reporting_month"]))}}
    # Keep action responses bounded even for hostile/oversized uploaded labels.
    if len(json.dumps(facts).encode()) > 23000:
        facts.pop("monthly_summaries")
        facts["facility_summaries"] = facts["facility_summaries"][:4]
        facts["limits"]["facilities_returned"] = len(facts["facility_summaries"])
        facts["limits"]["months_returned"] = 0
        facts["factor_sources"] = facts["factor_sources"][:4]
    if len(json.dumps(facts).encode()) > 23000:
        facts = {"run_id": report["run_id"], "summary": report["summary"], "warnings": report["warnings"],
                 "notice": "Detailed labels exceed the action response limit; consult the dashboard and exported report."}
    return facts


def handler(event, context):
    failure = False
    try:
        if event.get("function") != "get_run_insights":
            raise ApiError(400, "Unknown action.")
        attrs = event.get("sessionAttributes", {})
        org = attrs.get("organization_id", "")
        run_id = validate_id(attrs.get("run_id"))
        if not SAFE_ORG.fullmatch(org) or not attrs.get("user_id"):
            raise ApiError(403, "A trusted signed-in session and selected run are required.")
        payload = insights(get_service().read_report(org, run_id))
    except ApiError as exc:
        failure, payload = True, {"error": str(exc)}
    except Exception:
        logger.exception("Agent retrieval failed")
        failure, payload = True, {"error": "Stored results could not be retrieved. Do not infer missing results."}
    function_response = {"responseBody": {"TEXT": {"body": json.dumps(payload)}}}
    if failure:
        function_response["responseState"] = "REPROMPT"
    return {"messageVersion": "1.0", "response": {"actionGroup": event.get("actionGroup", "CarbonResults"),
            "function": event.get("function", "get_run_insights"), "functionResponse": function_response}}
