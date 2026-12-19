import json
from unittest.mock import MagicMock

from gate3 import aws


def test_audit_stream_emits_emf_and_publishes_redacted_sns_alerts(monkeypatch, capsys):
    fake_sns = MagicMock()
    monkeypatch.setenv("GATE3_ALERTS_TOPIC_ARN", "arn:aws:sns:ap-south-1:123456789012:Gate3Alerts")
    monkeypatch.setattr(aws, "sns_client", lambda: fake_sns)

    event = {
        "Records": [
            {
                "eventName": "INSERT",
                "dynamodb": {
                    "NewImage": {
                        "data": {
                            "S": json.dumps(
                                {
                                    "action": "checked_in",
                                    "shelter_id": "lotus",
                                    "at": "2026-12-19T18:00:00+00:00",
                                    "correlation_id": "corr-1",
                                }
                            )
                        }
                    }
                },
            },
            {
                "eventName": "INSERT",
                "dynamodb": {
                    "NewImage": {
                        "data": {
                            "S": json.dumps(
                                {
                                    "action": "capacity_discrepancy",
                                    "shelter_id": "cedar",
                                    "at": "2026-12-19T18:05:00+00:00",
                                    "correlation_id": "corr-2",
                                }
                            )
                        }
                    }
                },
            },
        ]
    }

    aws.audit_stream(event, None)

    fake_sns.publish.assert_called_once()
    kwargs = fake_sns.publish.call_args.kwargs
    assert kwargs["TopicArn"] == "arn:aws:sns:ap-south-1:123456789012:Gate3Alerts"
    body = json.loads(kwargs["Message"])
    assert body["alerts"] == [
        {
            "action": "capacity_discrepancy",
            "shelter_id": "cedar",
            "at": "2026-12-19T18:05:00+00:00",
            "correlation_id": "corr-2",
        }
    ]

    emf = json.loads(capsys.readouterr().out.strip())
    assert emf["AuditRecordsProcessed"] == 2
    assert emf["HandoffsCompleted"] == 1
    assert emf["CapacityDiscrepancies"] == 1
    assert emf["AlertsPublished"] == 1
