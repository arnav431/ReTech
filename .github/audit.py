"""Run the full pinned dependency audit and report reviewed exceptions."""
import json
from pathlib import Path
import subprocess
import sys


def main():
    result = subprocess.run(
        [sys.executable, "-m", "pip_audit", "-r", "requirements.txt",
         "--no-deps", "--disable-pip", "--strict", "--format", "json"],
        stdout=subprocess.PIPE,
    )
    if result.returncode not in (0, 1):
        return result.returncode
    dependencies = json.loads(result.stdout)["dependencies"]
    if not dependencies or any("skip_reason" in dep for dep in dependencies):
        raise RuntimeError("Incomplete dependency audit")
    findings = [(dep, issue) for dep in dependencies for issue in dep["vulns"]]
    if not findings:
        return result.returncode

    # https://github.com/advisories/GHSA-rr9w-vmjp-9cg9
    # Uploads use Image and ImageOps. No ImageMath evaluation is needed.
    uses_image_math = subprocess.run(
        ["git", "grep", "-qi", "ImageMath", "--", "*.py", ":(exclude).github/audit.py"]
    ).returncode != 1
    failed = False
    for dep, issue in findings:
        label = f'{dep["name"]} {dep["version"]} {issue["id"]}'
        if (dep["name"].lower() == "pillow" and dep["version"] == "13.0.0"
                and issue["id"] == "CVE-2026-137940" and not issue["fix_versions"]
                and not uses_image_math):
            print(f"::warning::{label} affects unused ImageMath operations. No patch listed.")
        else:
            print(f'::error::{label} fix versions {issue["fix_versions"]}')
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
