import json
import logging
import os
from datetime import timedelta
from functools import lru_cache
from time import perf_counter, time

import boto3
from mangum import Mangum

from .api import create_app, utc_now
from .cognito import CognitoVerifier
from .dynamo import TABLES, DynamoStorage
from .service import Handoff

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def base_store():
    return DynamoStorage(
        None, table_names={name: os.environ[f"GATE3_{name.upper()}"] for name in TABLES}
    )


@lru_cache(maxsize=1)
def signing_secret():
    response = boto3.client("secretsmanager").get_secret_value(
        SecretId=os.environ["GATE3_SECRET_ARN"]
    )
    return response["SecretString"].encode()


@lru_cache(maxsize=64)
def tenant_service(tenant: str):
    return Handoff(
        base_store().isolated(tenant),
        utc_now,
        signing_secret(),
        timedelta(minutes=20),
        initialize=False,
    )


@lru_cache(maxsize=1)
def gateway():
    verify = CognitoVerifier(os.environ["GATE3_ISSUER"], os.environ["GATE3_CLIENT_ID"])
    return Mangum(
        create_app(None, verify_identity=verify, tenant_service=tenant_service),
        lifespan="off",
    )


def handler(event, context):
    start = perf_counter()
    response = gateway()(event, context)
    print(
        json.dumps(
            {
                "_aws": {
                    "Timestamp": int(time() * 1000),
                    "CloudWatchMetrics": [
                        {
                            "Namespace": "Gate3/Handoff",
                            "Dimensions": [["Environment"]],
                            "Metrics": [
                                {"Name": "RequestLatency", "Unit": "Milliseconds"},
                                {"Name": "ServerErrors", "Unit": "Count"},
                            ],
                        }
                    ],
                },
                "Environment": "AWS",
                "RequestLatency": round((perf_counter() - start) * 1000, 2),
                "ServerErrors": int(response["statusCode"] >= 500),
            }
        )
    )
    return response


def sweep(event, context):
    count = 0
    for tenant in base_store().tenants():
        tenant_service(tenant).run(lambda _state, _now: None)
        count += 1
    log.warning(json.dumps({"event": "expiry_sweep", "tenants_reconciled": count}))


def audit_stream(event, context):
    inserts = [
        record
        for record in event.get("Records", [])
        if record.get("eventName") == "INSERT"
    ]
    # Polling reads the ledger. Streams publish redacted delivery health without beneficiary payloads.
    log.warning(
        json.dumps({"event": "audit_stream_delivery", "insert_records": len(inserts)})
    )
