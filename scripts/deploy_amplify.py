"""Publish an existing Next.js static export to the Gate3 Amplify branch."""

import argparse
import json
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zipfile import ZIP_DEFLATED, ZipFile

import boto3
from botocore.exceptions import BotoCoreError, ClientError

PAGES = (
    "index.html",
    "demo.html",
    "volunteer.html",
    "shelter.html",
    "replay.html",
    "operations.html",
    "auth/callback.html",
)


def package(source: Path, archive: Path):
    for name in PAGES:
        if not (source / name).is_file():
            raise SystemExit(
                f"Static export is missing {name}. Build with GATE3_AMPLIFY_EXPORT=1."
            )
    if not (source / "_next" / "static").is_dir():
        raise SystemExit("Static export is missing its Next.js client assets.")
    if archive.resolve().is_relative_to(source.resolve()):
        raise SystemExit("Write the zip archive outside the export directory.")
    archive.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=4) as output:
        for filename in sorted(source.rglob("*")):
            if filename.is_file():
                output.write(filename, filename.relative_to(source))


def deploy(archive: Path, outputs: dict):
    amplify = boto3.client("amplify", region_name=outputs["AwsRegion"])
    branch = {
        "appId": outputs["AmplifyAppId"],
        "branchName": outputs["AmplifyBranch"],
    }
    deployment = amplify.create_deployment(**branch)
    upload = deployment["zipUploadUrl"]
    headers = {"Content-Length": str(archive.stat().st_size)}
    with archive.open("rb") as body:
        try:
            with urlopen(Request(upload, body, headers, method="PUT"), timeout=90):
                pass
        except HTTPError as exc:
            raise SystemExit(
                f"Amplify archive upload returned HTTP {exc.code}."
            ) from None
        except (URLError, TimeoutError):
            raise SystemExit("Amplify archive upload could not complete.") from None
    job = deployment["jobId"]
    amplify.start_deployment(**branch, jobId=job)
    print(f"Started Amplify deployment job {job}.", flush=True)
    deadline = monotonic() + 480
    while monotonic() < deadline:
        status = amplify.get_job(**branch, jobId=job)["job"]["summary"]["status"]
        if status == "SUCCEED":
            print(f"Published {outputs['WebOrigin']}")
            return
        if status in {"FAILED", "CANCELLED"}:
            raise SystemExit(f"Amplify job {job} ended with status {status}.")
        sleep(5)
    raise SystemExit(
        f"Timed out waiting for Amplify job {job}. Check its status before retrying."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="frontend/out", type=Path)
    parser.add_argument("--archive", default=".state/gate3-amplify.zip", type=Path)
    parser.add_argument(
        "--outputs", type=Path, help="CDK outputs file. Omit to package only."
    )
    args = parser.parse_args()
    package(args.source, args.archive)
    print(f"Packaged static export in {args.archive}.")
    if args.outputs:
        outputs = json.loads(args.outputs.read_text()).get("Gate3", {})
        required = {"AwsRegion", "AmplifyAppId", "AmplifyBranch", "WebOrigin"}
        if not required <= outputs.keys():
            parser.error("The outputs file is missing Gate3 Amplify deployment fields.")
        try:
            deploy(args.archive, outputs)
        except ClientError as exc:
            raise SystemExit(
                f"Amplify returned {exc.response['Error']['Code']}."
            ) from None
        except BotoCoreError as exc:
            raise SystemExit(
                f"Amplify request failed with {type(exc).__name__}."
            ) from None


if __name__ == "__main__":
    main()
