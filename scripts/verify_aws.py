"""Check Gate3 Hosting, Gateway and an optional disposable Cognito handoff."""

import argparse
import json
import re
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4


class CheckFailed(RuntimeError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def expect(condition, check):
    if not condition:
        raise CheckFailed(check)


def request(url, expected, *, method="GET", token=None, body=None, headers=None):
    headers = dict(headers or {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    try:
        response = build_opener(NoRedirect()).open(
            Request(url, data, headers, method=method), timeout=25
        )
    except HTTPError as exc:
        response = exc
    with response:
        path = urlsplit(url).path
        expect(
            response.status == expected,
            f"{method} {path} returned {response.status}, expected {expected}.",
        )
        content = response.read()
        return response.headers, content


def verify_public(web, api):
    for path in (
        "/",
        "/demo",
        "/volunteer",
        "/shelter",
        "/replay",
        "/operations",
        "/auth/callback",
    ):
        headers, body = request(f"{web}{path}", 200)
        expect(
            "text/html" in headers.get("Content-Type", "")
            and b"\x3cscript" in body.lower(),
            f"{path} did not serve a Next.js document.",
        )
    headers, _ = request(
        f"{api}/api/holds",
        204,
        method="OPTIONS",
        headers={
            "Origin": web,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type,idempotency-key",
        },
    )
    expect(
        headers.get("Access-Control-Allow-Origin") == web,
        "API CORS origin did not match Amplify.",
    )
    request(f"{api}/api/shelters", 401)
    print(
        "Amplify deep links, Cognito callback, CORS preflight and Gateway JWT enforcement passed."
    )


def verify_handoff(api, volunteer_token, caretaker_token):
    def call(
        path, expected=200, *, token=volunteer_token, method="GET", body=None, key=None
    ):
        headers = {"Idempotency-Key": key or str(uuid4())} if method == "POST" else None
        metadata, content = request(
            f"{api}/api/{path}",
            expected,
            method=method,
            token=token,
            body=body,
            headers=headers,
        )
        return metadata, json.loads(content)

    def inventory(token):
        _, stock = call("shelters", token=token)
        expect(
            (stock["dataset"], stock["environment"], stock["adapter"])
            == ("Simulation", "AWS", "DynamoDB"),
            "This smoke check requires a synthetic AWS DynamoDB tenant.",
        )
        return stock["shelters"]

    assigned = inventory(caretaker_token)
    expect(len(assigned) == 1, "The caretaker should only see the assigned shelter.")
    shelter = assigned[0]["id"]
    volunteer_stock = inventory(volunteer_token)
    other = next((row["id"] for row in volunteer_stock if row["id"] != shelter), None)
    expect(other is not None, "No other shelter is available for the scope test.")
    call(f"shelters/{other}/queue", 403, token=caretaker_token)
    call("operations", 403)
    call("demo/session", 404, method="POST", body={"role": "volunteer"})

    case = {
        "landmark": "gate3",
        "size": 3,
        "stay_together": True,
        "profile": "family",
        "access": ["wheelchair"],
    }
    _, matches = call("recommendations", method="POST", body=case)
    expect(
        shelter in {option["shelter"]["id"] for option in matches["options"]},
        "Use a fresh synthetic tenant with an eligible Lotus caretaker.",
    )
    hold_input = {**case, "rescue_id": matches["rescue_id"], "shelter_id": shelter}
    key = str(uuid4())
    _, held = call("holds", 201, method="POST", body=hold_input, key=key)
    reservation = held["reservation"]["id"]
    ticket = f"reservations/{reservation}"
    try:
        expect(held["reservation"]["status"] == "held", "Reservation was not held.")
        metadata, repeated = call("holds", 201, method="POST", body=hold_input, key=key)
        expect(
            metadata.get("X-Idempotent-Replay") == "true"
            and repeated["reservation"]["id"] == reservation,
            "Hold retry allocated a second result.",
        )
        _, confirmed = call(f"{ticket}/confirm", token=caretaker_token, method="POST")
        expect(
            confirmed["reservation"]["status"] == "confirmed",
            "Caretaker did not confirm the hold.",
        )
        expect(
            confirmed.get("code") is None,
            "A caretaker received the volunteer-only code.",
        )
        _, live = call(ticket)
        code = live.get("code")
        expect(bool(code), "The volunteer did not receive a check-in code.")
        _, checked_in = call(
            f"shelters/{shelter}/check-in",
            token=caretaker_token,
            method="POST",
            body={"code": code},
        )
        expect(
            checked_in["reservation"]["status"] == "checked_in",
            "Check-in did not succeed.",
        )
    finally:
        _, live = call(ticket)
        state = live["reservation"]["status"]
        if state == "checked_in":
            call(f"{ticket}/checkout", token=caretaker_token, method="POST")
        elif state in {"held", "confirmed"}:
            call(f"{ticket}/cancel", method="POST")
    _, ended = call(ticket)
    expect(ended["reservation"]["status"] == "checked_out", "Checkout did not succeed.")
    actual = inventory(caretaker_token)[0]
    expect(
        all(
            assigned[0][field] == actual[field]
            for field in ("available", "held", "occupied")
        ),
        "Inventory totals changed after the handoff and checkout.",
    )
    print(
        "Cognito role and shelter scope, real DynamoDB handoff, safe retry and checkout passed."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outputs", type=Path, required=True)
    parser.add_argument(
        "--volunteer-token",
        type=Path,
        help="File containing a synthetic volunteer access token.",
    )
    parser.add_argument(
        "--caretaker-token",
        type=Path,
        help="File containing a synthetic caretaker access token.",
    )
    args = parser.parse_args()
    if bool(args.volunteer_token) != bool(args.caretaker_token):
        parser.error("Supply both token files for the authenticated synthetic check.")
    outputs = json.loads(args.outputs.read_text())["Gate3"]
    web = outputs["WebOrigin"]
    api = outputs["ApiOrigin"]
    expect(
        re.fullmatch(r"https://demo\.[a-z0-9]+\.amplifyapp\.com", web),
        "Expected the Gate3 Amplify origin.",
    )
    expect(
        re.fullmatch(
            r"https://[a-z0-9]+\.execute-api\.[a-z0-9-]+\.amazonaws\.com", api
        ),
        "Expected the Gate3 API Gateway origin.",
    )
    verify_public(web, api)
    if args.volunteer_token:
        verify_handoff(
            api,
            args.volunteer_token.read_text().strip(),
            args.caretaker_token.read_text().strip(),
        )


if __name__ == "__main__":
    try:
        main()
    except CheckFailed as exc:
        raise SystemExit(str(exc)) from None
    except (URLError, TimeoutError) as exc:
        raise SystemExit(
            f"Connection could not complete ({type(exc).__name__})."
        ) from None
