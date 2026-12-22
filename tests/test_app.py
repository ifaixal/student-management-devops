import re

import pytest

from app import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.db"),
                      "SEED_DEMO_DATA": True, "GIT_SHA": "abc1234"})
    return app.test_client()


def post(client, page, data, url=None):
    token = re.search(r'name="csrf" value="(\w+)"', client.get(page).text).group(1)
    return client.post(url or page, data={**data, "csrf": token}, follow_redirects=True)


def test_health_reports_commit(client):
    body = client.get("/health").get_json()
    assert body["status"] == "broken"  # Scenario B: deliberate failure
    assert body["commit"] == "abc1234"


@pytest.mark.parametrize("path", ["/", "/students", "/courses", "/attendance"])
def test_pages_load(client, path):
    assert client.get(path).status_code == 200


def test_add_and_delete_student(client):
    page = post(client, "/students", {"roll_no": "T-1", "name": "Test Person", "course_id": "1"})
    assert "Test Person" in page.text
    page = post(client, "/students", {}, "/students/4/delete")
    assert "Test Person" not in page.text


def test_duplicate_roll_number_is_rejected(client):
    page = post(client, "/students", {"roll_no": "DEMO-01", "name": "Copy", "course_id": "1"})
    assert "already exists" in page.text


def test_add_course_and_validate_hours(client):
    good = {"code": "DB-301", "title": "Databases", "credit_hours": "3"}
    assert "Databases" in post(client, "/courses", good).text
    assert "1 to 6 credit hours" in post(client, "/courses", {**good, "credit_hours": "9"}).text


def test_attendance_is_saved(client):
    data = {"day": "2026-12-22", "status_1": "Present", "status_2": "Absent"}
    page = post(client, "/attendance", data)
    assert "Attendance saved" in page.text
    assert page.text.count(" checked") == 2


def test_post_without_csrf_token_is_refused(client):
    assert client.post("/students", data={"roll_no": "X"}).status_code == 400


@pytest.mark.parametrize("query, found, hidden", [
    ("two", "DEMO-02", "DEMO-01"), ("demo-03", "DEMO-03", "DEMO-02")])
def test_search_students(client, query, found, hidden):
    page = client.get("/students", query_string={"q": query}).text
    assert found in page
    assert hidden not in page


def test_search_treats_wildcards_as_text(client):
    assert "No students match" in client.get("/students", query_string={"q": "%"}).text
