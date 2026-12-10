"""Build and verify a self-contained Lambda ZIP locally. Never uploads or deploys it."""
from hashlib import sha256
import importlib.metadata
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MODULES = {"boto3":"boto3", "botocore":"botocore", "s3transfer":"s3transfer", "jmespath":"jmespath", "dateutil":"python-dateutil", "six":"six", "urllib3":"urllib3"}


def build():
    from packaging.specifiers import SpecifierSet
    paths = {}
    for name in ("__init__.py", "engine.py", "csv_io.py", "factors.py", "schema.py"):
        paths[f"carboniq/{name}"] = ROOT / "backend/carboniq" / name
    for path in (ROOT / "backend/carboniq/cloud").glob("*.py"):
        if path.name != "demo.py":
            paths[f"carboniq/cloud/{path.name}"] = path
    paths["carboniq/assets/sample.csv"] = ROOT / "dataset and other/carbon_ai_synthetic_operational_activity.csv"
    versions = {}
    for module, distribution in MODULES.items():
        info = importlib.metadata.metadata(distribution)
        if "3.12" not in SpecifierSet(info.get("Requires-Python", "")):
            raise RuntimeError(f"{distribution} does not support the target Python 3.12 runtime.")
        versions[distribution] = importlib.metadata.version(distribution)
        spec = importlib.util.find_spec(module)
        if not spec or not spec.origin:
            raise RuntimeError(f"Install the aws extra first: missing {module}.")
        source = Path(spec.origin)
        if spec.submodule_search_locations:
            parent = source.parent
            for path in parent.rglob("*"):
                if path.is_file() and "__pycache__" not in path.parts and path.suffix not in {".pyc", ".pyo"}:
                    paths[f"{module}/{path.relative_to(parent).as_posix()}"] = path
        else:
            paths[source.name] = source
    output = ROOT / ".aws-sam/build/carboniq.zip"
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest = {"runtime":"python3.12", "region":"us-east-1", "sdk_dependencies":versions,
                "files":{name:sha256(path.read_bytes()).hexdigest() for name,path in sorted(paths.items())},
                "note":"Local build only. No credentials, .env, FastAPI, Moto or frontend files included."}
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name,path in sorted(paths.items()):
            info = zipfile.ZipInfo(name, date_time=(2020,1,1,0,0,0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, path.read_bytes())
        archive.writestr("carboniq-build.json", json.dumps(manifest, indent=2))
    print(json.dumps({"artifact":str(output),"size_bytes":output.stat().st_size,"sha256":sha256(output.read_bytes()).hexdigest(),"sdk_dependencies":versions},indent=2))
    check = subprocess.run([sys.executable,"-I","-S","-c",
        "import sys; sys.path.insert(0,sys.argv[1]); import carboniq.engine, carboniq.cloud.api, carboniq.cloud.worker, carboniq.cloud.failure, carboniq.cloud.agent_tools; print('Isolated Lambda artifact imports passed; no AWS clients were created.')",
        str(output)],check=True,capture_output=True,text=True)
    print(check.stdout.strip())
    return output


if __name__ == "__main__":
    build()
