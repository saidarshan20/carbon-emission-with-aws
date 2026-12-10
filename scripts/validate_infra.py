"""Run CloudFormation schema/relationship checks locally without contacting AWS."""
from pathlib import Path
import sys
from cfnlint.api import lint

if __name__ == "__main__":
    template = str(Path(__file__).resolve().parents[1] / "infra/template.yaml")
    findings = lint(Path(template).read_text(encoding="utf-8"), regions=["us-east-1"])
    for finding in findings:
        print(f"{finding.rule.id}: {finding.message} ({finding.filename}:{finding.linenumber})")
    errors = [finding for finding in findings if finding.rule.id.startswith("E")]
    print(f"CloudFormation validation: {len(errors)} errors, {len(findings)-len(errors)} warnings")
    sys.exit(1 if errors else 0)
