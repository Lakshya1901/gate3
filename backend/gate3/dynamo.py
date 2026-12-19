"""Versioned tenant reads and atomic per-record DynamoDB transactions."""

from datetime import UTC, datetime, timedelta
from typing import Literal

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from .models import AuditEvent, Shelter
from .storage import DynamoRevision, IdempotentResult, Ledger, StoredReservation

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
            shelters = self.records("Shelters", part)
            for row in shelters.values():
                shelter = Shelter.model_validate_json(row["data"]["S"])
                ledger.shelters[shelter.id] = shelter
                if "discrepancy" in row:
                    if row["discrepancy"]["BOOL"]:
                        ledger.discrepancies.add(shelter.id)
                    else:
                        ledger.discrepancies.discard(shelter.id)
                if "failed_attempts" in row:
                    attempts = row["failed_attempts"]["L"]
                    ledger.failed_code_attempts.pop(shelter.id, None)
                    if attempts:
                        ledger.failed_code_attempts[shelter.id] = [
                            datetime.fromisoformat(entry["S"]) for entry in attempts
                        ]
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
                        key=lambda item: (
                            item["sk"]["S"].split("#", 1)[0],
                            int(item["sequence"]["N"]),
                            int(item.get("ordinal", {"N": "0"})["N"]),
                            item["sk"]["S"],
                        ),
                    )
                ]
            # A transaction can change subsequent query results even when HEAD
            # stays fixed. Bracket those queries with the shelter revisions.
            if shelters == self.records("Shelters", part) and before == self.head():
                return DynamoRevision(
                    version,
                    {
                        key: int(row["revision"]["N"]) if "revision" in row else None
                        for key, row in shelters.items()
                    },
                ), ledger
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
                "discrepancy": {"BOOL": key in state.discrepancies},
                "failed_attempts": {
                    "L": [
                        value(at.isoformat())
                        for at in state.failed_code_attempts.get(key, [])
                    ]
                },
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

    def put(
        self,
        expected: DynamoRevision | None,
        ledger: Ledger,
        previous: Ledger | None = None,
    ):
        transaction = []
        if previous is None or previous.run_id != ledger.run_id:
            head = {
                "TableName": self.tables["Shelters"],
                "Item": {
                    **head_key(self.tenant),
                    "revision": number(0 if expected is None else expected.head + 1),
                    "data": value(
                        ledger.model_dump_json(include={"run_id", "dataset"})
                    ),
                },
                "ConditionExpression": "attribute_not_exists(pk)",
            }
            if expected is not None:
                head.update(
                    ConditionExpression="revision = :expected",
                    ExpressionAttributeValues={":expected": number(expected.head)},
                )
            if previous is not None:
                old_part = f"{self.tenant}#{previous.run_id}"
                for key in previous.shelters:
                    transaction.append(
                        {
                            "Update": {
                                "TableName": self.tables["Shelters"],
                                "Key": {"pk": value(old_part), "sk": value(key)},
                                "UpdateExpression": "SET retired = :retired",
                                "ExpressionAttributeValues": {
                                    ":retired": {"BOOL": True}
                                },
                            }
                        }
                    )
            transaction.append({"Put": head})
            previous = None
        old, new = self.project(previous), self.project(ledger)
        events = {
            f"{event.at.isoformat()}#{event.id}": (ordinal, event)
            for ordinal, event in enumerate(ledger.audit)
            if f"{event.at.isoformat()}#{event.id}" not in old["AuditEvents"]
        }
        touched = {event.shelter_id for _, event in events.values()}
        touched.update(
            row.reservation.shelter_id
            for key, row in ledger.reservations.items()
            if previous is None or row != previous.reservations.get(key)
        )
        touched.update(
            key
            for key, row in new["Shelters"].items()
            if row != old["Shelters"].get(key)
        )
        if previous is not None and not touched:
            raise ValueError("DynamoDB mutations require a shelter revision")
        revisions = {
            key: expected.shelters.get(key) if expected and previous else None
            for key in touched
        }
        part = f"{self.tenant}#{ledger.run_id}"
        for table in TABLES:
            for key, row in new[table].items():
                prior = old[table].get(key)
                if prior == row and not (table == "Shelters" and key in touched):
                    continue
                item = {"pk": value(part), "sk": value(key), **row}
                put = {"TableName": self.tables[table], "Item": item}
                if table == "AuditEvents":
                    ordinal, event = events[key]
                    item["ordinal"] = number(ordinal)
                    item["sequence"] = number(
                        (expected.head if expected else 0)
                        + (revisions[event.shelter_id] or 0)
                        + 1
                    )
                if table == "Shelters":
                    revision = revisions[key]
                    item["revision"] = number(1 if revision is None else revision + 1)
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
                    put["ExpressionAttributeNames"] = {"#revision": "revision"}
                    if revision is None:
                        condition = (
                            "attribute_exists(pk) AND attribute_not_exists(#revision)"
                        )
                    else:
                        condition = "#revision = :revision"
                        put["ExpressionAttributeValues"] = {
                            ":revision": number(revision)
                        }
                    put["ConditionExpression"] = (
                        f"{condition} AND attribute_not_exists(retired)"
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
