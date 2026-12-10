"""Runtime settings supplied by the deployment stack, never embedded credentials."""
from dataclasses import dataclass
import os

@dataclass(frozen=True)
class CloudConfig:
    bucket: str
    table: str
    region: str = "us-east-1"
    mode: str = "aws"
    factor_key: str = "factors/current.csv"
    max_upload_bytes: int = 10485760
    max_rows: int = 10000
    lease_seconds: int = 150
    agent_id: str = ""
    agent_alias_id: str = ""

    @classmethod
    def from_env(cls):
        return cls(bucket=os.environ["DATA_BUCKET"], table=os.environ["RESULTS_TABLE"],
                   region=os.getenv("AWS_REGION", "us-east-1"),
                   factor_key=os.getenv("FACTOR_KEY", "factors/current.csv"),
                   agent_id=os.getenv("BEDROCK_AGENT_ID", ""),
                   agent_alias_id=os.getenv("BEDROCK_AGENT_ALIAS_ID", ""))
