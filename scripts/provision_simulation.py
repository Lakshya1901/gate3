"""Create, once, a synthetic AWS tenant in an existing Gate3 deployment."""

import argparse
import json
import re
from datetime import UTC, datetime
from pathlib import Path

from gate3.dynamo import TABLES, DynamoStorage
from gate3.storage import seed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outputs", type=Path, required=True)
    parser.add_argument("--tenant", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,47}", args.tenant):
        parser.error("Use a 2–48 character lowercase tenant identifier")
    config = json.loads(args.outputs.read_text())["Gate3"]
    storage = DynamoStorage(
        None,
        tenant=args.tenant,
        table_names={name: config[f"Table{name}"] for name in TABLES},
    )
    if not storage.put(None, seed(datetime.now(UTC))):
        raise SystemExit("Tenant already exists. Its ledger was preserved.")
    print(f"Created Simulation tenant {args.tenant} on AWS")


if __name__ == "__main__":
    main()
