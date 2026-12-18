"""Versioned tenant reads and atomic per-record DynamoDB transactions."""

from datetime import UTC, datetime, timedelta
from typing import Literal

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from .models import AuditEvent, Shelter
from .storage import IdempotentResult, Ledger, StoredReservation

TABLES = ("Shelters", "Reservations", "IdempotencyKeys", "AuditEvents", "CodeLookups")
ACTIVE = {"held", "confirmed", "checked_in"}


class SnapshotBusy(BotoCoreError):
    fmt = "The ledger changed during a consistent read."


def value(string):
    return {"S": str(string)}


def number(integer):
    return {"N": str(integer)}


def head_key(tenant):
    return {"pk": value(tenant), "sk": value("HEAD")}


class DynamoStorage:
    def __init__(
        self,
        endpoint: str | None,
        prefix: str = "gate3-simulation",
        tenant: str = "local",
        *,
        table_names: dict[str, str] | None = None,
        client=None,
        include_audit: bool = False,
    ):
        self.client = client or boto3.client(
            "dynamodb",
            endpoint_url=endpoint,
            region_name="ap-south-1" if endpoint else None,
            config=Config(
                connect_timeout=2,
                read_timeout=4,
                retries={"total_max_attempts": 1},
                max_pool_connections=40,
            ),
            **(
                {"aws_access_key_id": "local", "aws_secret_access_key": "local"}
                if endpoint
                else {}
            ),
        )
        self.label: Literal["DynamoDB", "DynamoDB Local"] = (
            "DynamoDB Local" if endpoint else "DynamoDB"
        )
        self.tables = table_names or {name: f"{prefix}-{name}" for name in TABLES}
        self.tenant = tenant
        self.include_audit = include_audit
        if endpoint and client is None:
            self.ensure_tables()

    def ensure_tables(self):
        for name, table in self.tables.items():
            try:
                self.client.describe_table(TableName=table)
            except self.client.exceptions.ResourceNotFoundException:
                attributes = [
                    {"AttributeName": field, "AttributeType": "S"}
                    for field in ("pk", "sk")
                ]
                options = {}
                if name == "Reservations":
                    attributes.extend(
                        {"AttributeName": field, "AttributeType": "S"}
                        for field in ("gpk", "gsk")
                    )
                    options["GlobalSecondaryIndexes"] = [
                        {
                            "IndexName": "ByShelterTime",
                            "KeySchema": [
                                {"AttributeName": "gpk", "KeyType": "HASH"},
                                {"AttributeName": "gsk", "KeyType": "RANGE"},
                            ],
                            "Projection": {"ProjectionType": "KEYS_ONLY"},
                        }
                    ]
                try:
                    self.client.create_table(
                        TableName=table,
                        BillingMode="PAY_PER_REQUEST",
                        AttributeDefinitions=attributes,
                        KeySchema=[
                            {"AttributeName": "pk", "KeyType": "HASH"},
                            {"AttributeName": "sk", "KeyType": "RANGE"},
                        ],
                        **options,
                    )
                except self.client.exceptions.ResourceInUseException:
                    pass

    def isolated(self, tenant: str):
        endpoint = (
            self.client.meta.endpoint_url if self.label == "DynamoDB Local" else None
        )
        return DynamoStorage(
            endpoint, tenant=tenant, table_names=self.tables, client=self.client
        )

    def head(self):
        return self.client.get_item(
            TableName=self.tables["Shelters"],
            Key=head_key(self.tenant),
            ConsistentRead=True,
        ).get("Item")

    def records(self, table, partition):
        pages = self.client.get_paginator("query").paginate(
            TableName=self.tables[table],
            ConsistentRead=True,
            KeyConditionExpression="pk = :pk",
            ExpressionAttributeValues={":pk": value(partition)},
        )
        return {item["sk"]["S"]: item for page in pages for item in page["Items"]}

    def read(self):
        for _ in range(5):
            before = self.head()
            if before is None:
                return None
            version = int(before["revision"]["N"])
            ledger = Ledger.model_validate_json(before["data"]["S"])
            part = f"{self.tenant}#{ledger.run_id}"
            for row in self.records("Shelters", part).values():
                shelter = Shelter.model_validate_json(row["data"]["S"])
                ledger.shelters[shelter.id] = shelter
            for key, row in self.records("Reservations", part).items():
                if key.startswith("reservation#"):
                    ledger.reservations[key.removeprefix("reservation#")] = (
                        StoredReservation.model_validate_json(row["data"]["S"])
                    )
            for key, row in self.records("IdempotencyKeys", part).items():
                ledger.idempotency[key] = IdempotentResult.model_validate_json(
                    row["data"]["S"]
                )
            for key, row in self.records("CodeLookups", part).items():
                ledger.codes[key] = row["reservation"]["S"]
            if self.include_audit:
                ledger.audit = [
                    AuditEvent.model_validate_json(row["data"]["S"])
                    for row in sorted(
                        self.records("AuditEvents", part).values(),
                        key=lambda item: int(item["sequence"]["N"]),
                    )
                ]
            if before == self.head():
                return version, ledger
        raise SnapshotBusy()

    def project(self, state):
        records = {name: {} for name in TABLES}
        if state is None:
            return records
        partition = f"{self.tenant}#{state.run_id}"
        for key, shelter in state.shelters.items():
            records["Shelters"][key] = {
                "data": value(shelter.model_dump_json(exclude_computed_fields=True)),
                "version": number(shelter.version),
            }
        for key, row in state.reservations.items():
            reservation = row.reservation
            records["Reservations"][f"reservation#{key}"] = {
                "data": value(row.model_dump_json()),
                "gpk": value(f"{partition}#{reservation.shelter_id}"),
                "gsk": value(f"{reservation.created_at.isoformat()}#{key}"),
            }
            if reservation.status in ACTIVE:
                records["Reservations"][f"active#{reservation.rescue_id}"] = {
                    "reservation": value(key)
                }
        for key, row in state.idempotency.items():
            records["IdempotencyKeys"][key] = {"data": value(row.model_dump_json())}
        for key, reservation_id in state.codes.items():
            records["CodeLookups"][key] = {"reservation": value(reservation_id)}
        for event in state.audit:
            records["AuditEvents"][f"{event.at.isoformat()}#{event.id}"] = {
                "data": value(event.model_dump_json())
            }
        return records

    def put(self, expected: int | None, ledger: Ledger, previous: Ledger | None = None):
        metadata = ledger.model_dump_json(
            include={"run_id", "dataset", "discrepancies", "failed_code_attempts"}
        )
        head = {
            "TableName": self.tables["Shelters"],
            "Item": {
                **head_key(self.tenant),
                "revision": number(0 if expected is None else expected + 1),
                "data": value(metadata),
            },
        }
        if expected is None:
            head["ConditionExpression"] = "attribute_not_exists(pk)"
        else:
            head.update(
                ConditionExpression="revision = :expected",
                ExpressionAttributeValues={":expected": number(expected)},
            )
        transaction = [{"Put": head}]
        if previous and previous.run_id != ledger.run_id:
            previous = None
        old, new = self.project(previous), self.project(ledger)
        part = f"{self.tenant}#{ledger.run_id}"
        for table in TABLES:
            for key, row in new[table].items():
                prior = old[table].get(key)
                if prior == row:
                    continue
                item = {"pk": value(part), "sk": value(key), **row}
                put = {"TableName": self.tables[table], "Item": item}
                if table == "AuditEvents":
                    item["sequence"] = number(0 if expected is None else expected + 1)
                if table == "CodeLookups":
                    reservation = ledger.reservations[
                        row["reservation"]["S"]
                    ].reservation
                    item["expires"] = number(
                        int((reservation.expires_at + timedelta(days=1)).timestamp())
                    )
                if table == "IdempotencyKeys":
                    item["expires"] = number(
                        int((datetime.now(UTC) + timedelta(days=2)).timestamp())
                    )
                if prior is None:
                    put["ConditionExpression"] = "attribute_not_exists(pk)"
                elif table == "Shelters":
                    put.update(
                        ConditionExpression="#version = :version",
                        ExpressionAttributeNames={"#version": "version"},
                        ExpressionAttributeValues={":version": prior["version"]},
                    )
                transaction.append({"Put": put})
            for key in old[table].keys() - new[table].keys():
                transaction.append(
                    {
                        "Delete": {
                            "TableName": self.tables[table],
                            "Key": {"pk": value(part), "sk": value(key)},
                        }
                    }
                )
        try:
            self.client.transact_write_items(TransactItems=transaction)
            return True
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "TransactionCanceledException":
                reasons = {
                    item.get("Code")
                    for item in exc.response.get("CancellationReasons", [])
                }
                if reasons and reasons <= {
                    None,
                    "None",
                    "ConditionalCheckFailed",
                    "TransactionConflict",
                }:
                    return False
            if exc.response["Error"]["Code"] == "TransactionConflictException":
                return False
            raise

    def tenants(self):
        pages = self.client.get_paginator("scan").paginate(
            TableName=self.tables["Shelters"],
            FilterExpression="sk = :head",
            ExpressionAttributeValues={":head": value("HEAD")},
            ProjectionExpression="pk",
        )
        return [item["pk"]["S"] for page in pages for item in page["Items"]]

    def dispose(self, run_id: str):
        partition = f"{self.tenant}#{run_id}"
        for table in TABLES:
            keys = list(self.records(table, partition))
            for index in range(0, len(keys), 25):
                batch = {
                    self.tables[table]: [
                        {
                            "DeleteRequest": {
                                "Key": {"pk": value(partition), "sk": value(key)}
                            }
                        }
                        for key in keys[index : index + 25]
                    ]
                }
                for _ in range(4):
                    batch = self.client.batch_write_item(RequestItems=batch).get(
                        "UnprocessedItems", {}
                    )
                    if not batch:
                        break
                if batch:
                    raise SnapshotBusy()
        self.client.delete_item(
            TableName=self.tables["Shelters"], Key=head_key(self.tenant)
        )
