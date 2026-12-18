import argparse
import json

from .api import runtime
from .main import app

parser = argparse.ArgumentParser(description="Gate 3 local simulation tools")
parser.add_argument("command", choices=["openapi", "reset-demo"])
args = parser.parse_args()
if args.command == "openapi":
    print(json.dumps(app.openapi(), indent=2, sort_keys=True))
else:
    service = runtime()
    service.reset()
    print(f"Reset Simulation · Local · {service.storage.label}")
