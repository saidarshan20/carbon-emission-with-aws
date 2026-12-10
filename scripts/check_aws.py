"""Read-only AWS identity check. Never prints credentials or creates resources."""
import json
from pathlib import Path
import sys
import boto3
from botocore.config import Config
from dotenv import load_dotenv


def main():
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    try:
        session = boto3.Session()
        response = session.client("sts", config=Config(connect_timeout=5, read_timeout=5, retries={"max_attempts": 0})).get_caller_identity()
        print(json.dumps({"status": "ready", "profile": session.profile_name, "region": session.region_name,
                          "account_id": response["Account"], "identity_arn": response["Arn"],
                          "note": "Identity verified only; deployment permissions and Bedrock model access are not verified."}, indent=2))
    except Exception as exc:
        code = getattr(exc, "response", {}).get("Error", {}).get("Code", type(exc).__name__)
        print(json.dumps({"status": "not_ready", "error_code": code,
                          "next_step": "Check the local AWS profile/session, network access and region. Do not paste credentials into chat."}, indent=2))
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
