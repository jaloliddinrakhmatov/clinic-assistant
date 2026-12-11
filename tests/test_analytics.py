from app.analytics import build_funnel


def test_funnel_counts_only_users_who_passed_every_earlier_step():
    users = {
        1: {"bot_start", "webapp_open", "service_selected", "slot_selected", "booking_created"},
        2: {"bot_start", "webapp_open", "service_selected"},
        3: {"bot_start", "webapp_open"},
        4: {"bot_start"},
        5: {"webapp_open", "booking_created"},  # skipped /start: not counted after step 1
    }
    funnel = build_funnel(users)
    assert [step.users for step in funnel] == [4, 3, 2, 1, 1]
    assert funnel[0].from_previous is None
    assert funnel[1].from_previous == 0.75
    assert funnel[-1].from_start == 0.25


def test_empty_funnel_has_no_division_errors():
    funnel = build_funnel({})
    assert all(step.users == 0 and step.from_start is None for step in funnel)


def test_dashboard_shows_funnel_and_requires_login(client):
    assert client.get("/admin").status_code == 401
    assert client.get("/admin", auth=("admin", "wrong")).status_code == 401
    page = client.get("/admin", auth=("admin", "test-pass"))
    assert page.status_code == 200
    assert "Voronka" in page.text
