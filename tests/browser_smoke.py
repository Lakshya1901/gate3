"""Run a synthetic handoff and rejection against a fresh local Gate 3 demo."""

import os
import re
from pathlib import Path
from time import monotonic

from playwright.sync_api import expect, sync_playwright

BASE_URL = os.getenv("GATE3_BASE_URL", "http://127.0.0.1:3000")
CHROMIUM = os.getenv("GATE3_CHROMIUM_PATH")
CAPTURE = os.getenv("GATE3_SCREENSHOT_DIR")


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=CHROMIUM, headless=True)
        volunteer_context = browser.new_context(
            viewport={"width": 390, "height": 844},
            permissions=["clipboard-read", "clipboard-write"],
        )
        caretaker_context = browser.new_context(viewport={"width": 1440, "height": 960})
        errors = []
        expected_failures = []
        failure_probes = set()

        def record_console(message):
            if message.type != "error":
                return
            url = message.location["url"]
            probe = next(
                (
                    probe
                    for probe in failure_probes
                    if url == probe[0] and probe[1] in message.text
                ),
                None,
            )
            if probe:
                failure_probes.remove(probe)
                expected_failures.append(message.text)
            else:
                errors.append(f"{url} {message.text}")

        def watch(page):
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", record_console)

        for context in (volunteer_context, caretaker_context):
            context.on("page", watch)
        volunteer, caretaker = (
            volunteer_context.new_page(),
            caretaker_context.new_page(),
        )
        stage = caretaker_context.new_page()
        stage.goto(f"{BASE_URL}/demo")
        expect(
            stage.get_by_role("heading", name="Live two-role handoff")
        ).to_be_visible()
        expect(
            stage.frame_locator('iframe[title="Volunteer phone demo"]').get_by_role(
                "button", name="Find shelters"
            )
        ).to_be_visible()
        expect(
            stage.frame_locator('iframe[title="Caretaker shelter demo"]').get_by_label(
                "Check-in code"
            )
        ).to_be_visible()
        stage.close()

        volunteer.goto(f"{BASE_URL}/")
        expect(
            volunteer.get_by_role("heading", name="Find shelter for the whole group.")
        ).to_be_visible()
        if CAPTURE:
            Path(CAPTURE).mkdir(exist_ok=True, parents=True)
            volunteer.screenshot(path=f"{CAPTURE}/home-phone.png", full_page=True)
        volunteer.get_by_role("link", name="Volunteer view").click()
        caretaker.goto(f"{BASE_URL}/shelter")
        expect(caretaker.get_by_text("No holds awaiting a decision.")).to_be_visible()
        caretaker.get_by_text("Manage inventory", exact=True).click()
        capacity = caretaker.get_by_label("Capacity", exact=True)
        original_capacity = capacity.input_value()
        capacity.fill(str(int(original_capacity) + 1))
        if CAPTURE:
            volunteer.screenshot(path=f"{CAPTURE}/volunteer.png", full_page=True)

        group_size = volunteer.get_by_role("spinbutton", name="Group size", exact=True)
        group_size.fill("26")
        group_size.press("Tab")
        expect(group_size).to_have_value("26")
        expect(
            volunteer.get_by_text("Enter a group size from 1 to 25.")
        ).to_be_visible()
        expect(volunteer.get_by_role("button", name="Find shelters")).to_be_disabled()
        group_size.fill("3")

        start = monotonic()
        volunteer.get_by_role("button", name="Find shelters").click()
        expect(volunteer.get_by_role("heading", name="Shelter options")).to_be_focused()
        lotus = volunteer.locator("article").filter(has_text="Lotus Night Shelter")
        expect(volunteer.get_by_label("Nearby landmark")).to_have_count(0)
        expect(lotus.get_by_role("button", name="Request hold")).to_be_in_viewport()
        if CAPTURE:
            volunteer.screenshot(
                path=f"{CAPTURE}/volunteer-matches.png", full_page=True
            )
        hold_keys = []
        blocked_holds = []

        def lose_first_hold_response(route):
            hold_keys.append(route.request.headers["idempotency-key"])
            if len(hold_keys) == 1:
                assert route.fetch().status == 201
                # The transaction went through. Keep the browser waiting to
                # exercise the deadline and its retry with the original key.
                blocked_holds.append(route)
            else:
                route.continue_()

        volunteer.route("**/api/holds", lose_first_hold_response)
        lotus.get_by_role("button", name="Request hold").click()
        retry_hold = volunteer.get_by_role("button", name="Retry hold")
        expect(retry_hold).to_be_enabled(timeout=12_000)
        failure_probes.add((f"{BASE_URL}/api/holds", "net::ERR_FAILED"))
        blocked_holds.pop().abort()
        retry_hold.click()
        expect(volunteer.get_by_text("Hold requested", exact=True)).to_be_visible()
        walking = volunteer.get_by_role("link", name="Open walking route")
        expect(walking).to_have_count(0)
        assert len(hold_keys) == 2 and hold_keys[0] == hold_keys[1]
        volunteer.unroute("**/api/holds", lose_first_hold_response)
        expect(
            volunteer.get_by_role("link", name="Open caretaker demo")
        ).to_have_attribute("href", "/shelter?site=lotus")
        print(f"Scripted volunteer request: {monotonic() - start:.2f} s")

        latest_counts = caretaker.get_by_role("button", name="Load latest counts")
        expect(latest_counts).to_be_visible()
        expect(capacity).to_have_value(str(int(original_capacity) + 1))
        expect(caretaker.get_by_role("button", name="Verify counts")).to_be_disabled()
        latest_counts.click()
        expect(capacity).to_have_value(original_capacity)
        caretaker.get_by_role("button", name="Confirm hold").click()
        expect(volunteer.get_by_text("Shelter confirmed", exact=True)).to_be_visible()
        code = volunteer.locator(".check-in-code strong").inner_text()
        assert re.fullmatch(r"[A-HJ-NP-Z2-9]{6}", code)
        walking_url = "https://www.google.com/maps/dir/?api=1&destination=28.5659,77.2085&travelmode=walking"
        expect(walking).to_have_attribute("href", walking_url)
        volunteer.get_by_role("button", name="हिंदी", exact=True).click()
        expect(volunteer.get_by_role("link", name="पैदल रास्ता खोलें")).to_have_attribute(
            "href", walking_url
        )
        volunteer.get_by_role("button", name="English", exact=True).click()
        volunteer.get_by_role("button", name="Copy code").click()
        expect(volunteer.get_by_text("Code copied.")).to_be_visible()
        assert volunteer.evaluate("navigator.clipboard.readText()") == code
        volunteer_context.set_offline(True)
        expect(volunteer.get_by_text("Last known · Shelter confirmed")).to_be_visible()
        expect(volunteer.get_by_role("button", name="Copy code")).to_have_count(0)
        expect(walking).to_have_count(0)
        volunteer_context.set_offline(False)
        expect(volunteer.get_by_role("button", name="Copy code")).to_be_visible()
        expect(walking).to_be_visible()
        caretaker.get_by_label("Check-in code").fill(f"{code[:3]}-{code[3:]}")
        expect(caretaker.get_by_label("Check-in code")).to_have_value(code)
        caretaker.get_by_role("button", name="Verify and check in").click()
        expect(volunteer.get_by_text("Group checked in", exact=True)).to_be_visible()
        expect(
            caretaker.get_by_text("3 checked in together.", exact=True)
        ).to_be_visible()
        expect(volunteer.get_by_text("Check-in code", exact=True)).to_have_count(0)
        if CAPTURE:
            caretaker.screenshot(path=f"{CAPTURE}/caretaker.png", full_page=True)

        caretaker.get_by_role("button", name="Check out").click()
        expect(volunteer.get_by_text("Group checked out", exact=True)).to_be_visible()
        volunteer.get_by_role("button", name="Find another shelter").click()
        lotus.get_by_role("button", name="Request hold").click()
        caretaker.get_by_role("button", name="Decline", exact=True).click()
        caretaker.get_by_role("button", name="Decline hold").click()
        expect(volunteer.get_by_text("Shelter declined", exact=True)).to_be_visible()
        volunteer.get_by_role("button", name="Find another shelter").click()
        cedar = volunteer.locator("article").filter(has_text="Cedar Family Shelter")
        cedar.get_by_role("button", name="Request hold").click()
        expect(
            volunteer.get_by_role("heading", name="Cedar Family Shelter")
        ).to_be_visible()
        expect(caretaker.get_by_text("No holds awaiting a decision.")).to_be_visible()
        caretaker.get_by_label("Demo shelter").select_option("cedar")
        expect(caretaker.get_by_role("button", name="Confirm hold")).to_be_visible()

        phone_desk = volunteer_context.new_page()
        phone_desk.goto(f"{BASE_URL}/shelter")
        expect(phone_desk.get_by_label("Check-in code")).to_be_in_viewport()
        phone_desk.get_by_label("Check-in code").fill("XYZ987")
        failure_probes.add(
            (f"{BASE_URL}/api/shelters/lotus/check-in", "404 (Not Found)")
        )
        phone_desk.get_by_role("button", name="Verify and check in").click()
        expect(phone_desk.locator("#code-error")).to_be_in_viewport()
        if CAPTURE:
            phone_desk.screenshot(path=f"{CAPTURE}/caretaker-phone.png", full_page=True)

        caretaker.get_by_role("button", name="Confirm hold").click()
        expect(volunteer.get_by_text("Shelter confirmed", exact=True)).to_be_visible()
        caretaker.get_by_label("Check-in code").fill(
            volunteer.locator(".check-in-code strong").inner_text()
        )
        caretaker.get_by_role("button", name="Verify and check in").click()
        volunteer.get_by_role("button", name="Start another group").click()
        expect(volunteer.get_by_label("Nearby landmark")).to_be_focused()
        expect(caretaker.get_by_role("button", name="Check out")).to_be_visible()

        replay = caretaker_context.new_page()
        replay.goto(f"{BASE_URL}/replay")
        expect(replay.get_by_role("heading", name="Gate 3 joint plan")).to_be_visible()
        replay.get_by_role("slider", name="Replay position").press("End")
        outcomes = replay.get_by_role("table", name="People at this step")
        count_row = outcomes.get_by_role("row", name="Checked in 4 6")
        expect(count_row).to_be_visible()
        if CAPTURE:
            replay.screenshot(path=f"{CAPTURE}/replay.png", full_page=True)
        phone_replay = volunteer_context.new_page()
        phone_replay.goto(f"{BASE_URL}/replay")
        phone_replay.get_by_role("slider", name="Replay position").press("End")
        expect(
            phone_replay.get_by_role("row", name="Checked in 4 6")
        ).to_be_in_viewport()
        if CAPTURE:
            phone_replay.screenshot(path=f"{CAPTURE}/replay-phone.png", full_page=True)
        for scenario, expected_text in (
            ("race", "3 holds · 17 capacity conflicts."),
            ("retry", "original result was replayed"),
            ("expiry", "released its place"),
        ):
            replay.get_by_label("Scenario").select_option(scenario)
            replay.get_by_role("button", name="Run live test").click()
            expect(replay.get_by_text(expected_text, exact=False)).to_be_visible(
                timeout=25_000
            )
            if scenario == "race":
                expect(replay.get_by_text("0 free · 3 held", exact=True)).to_be_visible()

        operations = caretaker_context.new_page()
        operations.goto(f"{BASE_URL}/operations")
        shelter_map = operations.get_by_label("Map of synthetic shelter coordinates")
        expect(shelter_map).to_be_visible()
        expect(shelter_map.locator("canvas")).to_be_visible()
        expect(
            shelter_map.get_by_role("button", name="Lotus Night Shelter", exact=False)
        ).to_be_visible()
        shelter_list = operations.locator(".inventory-list")
        verified_free = operations.get_by_role("group", name="Cluster summary").get_by_text(
            "Verified free", exact=True
        )
        expect(verified_free.locator("..").locator("b")).to_have_text("9")
        expect(
            shelter_list.get_by_role(
                "button", name=re.compile(r"Birch Night Shelter.*Verification overdue")
            )
        ).to_be_visible()
        shelter_list.get_by_role(
            "button", name="Lotus Night Shelter", exact=False
        ).click()
        expect(
            operations.get_by_role("link", name="Open caretaker desk")
        ).to_have_attribute("href", "/shelter?site=lotus")
        operations.get_by_role("button", name="Hide map").click()
        expect(operations.get_by_role("button", name="Show map")).to_be_visible()
        phone_operations = volunteer_context.new_page()
        phone_operations.goto(f"{BASE_URL}/operations")
        phone_operations.locator(".inventory-list").get_by_role(
            "button", name="Cedar Family Shelter", exact=False
        ).click()
        expect(
            phone_operations.get_by_role("heading", name="Cedar Family Shelter")
        ).to_be_focused()

        for page in (volunteer, caretaker, phone_replay, phone_operations):
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth")

        hindi_context = browser.new_context(viewport={"width": 320, "height": 760})
        hindi_context.on("page", watch)
        hindi = hindi_context.new_page()
        hindi.goto(f"{BASE_URL}/volunteer")
        hindi.get_by_role("button", name="हिंदी", exact=True).click()
        expect(hindi.locator(".volunteer-workspace")).to_have_attribute("lang", "hi")
        expect(hindi.get_by_role("button", name="English", exact=True)).to_be_visible()
        hindi.reload()
        expect(hindi.locator(".volunteer-workspace")).to_have_attribute("lang", "hi")
        hindi.get_by_role("button", name="आश्रय खोजें", exact=True).click()
        expect(hindi.get_by_role("heading", name="Lotus Night Shelter")).to_be_visible()
        assert hindi.evaluate(
            """async () => {
                await document.fonts.ready;
                return [...document.fonts].some(font =>
                    font.family.includes('Noto Sans Devanagari') && font.status === 'loaded'
                );
            }"""
        )
        assert hindi.evaluate("document.documentElement.scrollWidth === innerWidth")
        if CAPTURE:
            hindi.screenshot(path=f"{CAPTURE}/volunteer-hindi.png", full_page=True)
        hindi.get_by_role("button", name="English", exact=True).click()
        expect(hindi.get_by_role("heading", name="Shelter options")).to_be_visible()

        expired = None

        def expire_volunteer_session(route):
            nonlocal expired
            authorization = route.request.headers["authorization"]
            if expired is None:
                expired = authorization
            if authorization == expired:
                route.fulfill(
                    status=401,
                    json={"code": "session_invalid", "message": "Session expired."},
                )
            else:
                route.continue_()

        with volunteer.expect_response(
            lambda response: response.url.endswith("/api/demo/session") and response.ok
        ):
            failure_probes.add((f"{BASE_URL}/api/shelters", "401 (Unauthorized)"))
            volunteer.route("**/api/shelters", expire_volunteer_session)
        expect(volunteer.get_by_role("button", name="Find shelters")).to_be_enabled()
        volunteer.unroute("**/api/shelters", expire_volunteer_session)

        caretaker.get_by_role("button", name="Check out", exact=False).click()
        expect(
            caretaker.get_by_text("Group checked out. Places released.")
        ).to_be_visible()
        caretaker.get_by_label("Demo shelter").select_option("lotus")
        pause_intake = caretaker.get_by_role("button", name="Pause intake")
        manage_inventory = caretaker.get_by_text("Manage inventory", exact=True)
        expect(manage_inventory).to_be_visible()
        if not pause_intake.is_visible():
            manage_inventory.click()
        volunteer.get_by_role("button", name="Wheelchair access").click()
        volunteer.get_by_role("button", name="Find shelters").click()
        request_lotus = lotus.get_by_role("button", name="Request hold")
        expect(request_lotus).to_be_enabled()

        pause_intake.click()
        expect(
            volunteer.get_by_text("Shelter availability changed.", exact=False)
        ).to_be_visible()
        expect(request_lotus).to_be_disabled()
        volunteer.get_by_role("button", name="Refresh availability").click()
        expect(lotus).to_have_count(0)
        expect(cedar.get_by_role("button", name="Request hold")).to_be_enabled()
        expect(volunteer.get_by_role("heading", name="Family · 3 people")).to_be_visible()
        expect(volunteer.locator(".group-summary")).to_contain_text("Wheelchair access")
        caretaker.get_by_role("button", name="Resume intake").click()
        expect(pause_intake).to_be_enabled()

        assert not errors, errors
        print(
            "Browser smoke passed: demo, bilingual handoff, walking directions, decline, "
            "session recovery, CP-SAT replay, live race/retry/expiry, and Operations. "
            f"Zero unexpected console errors ({len(expected_failures)} deliberate request failures)."
        )
        browser.close()


if __name__ == "__main__":
    main()
