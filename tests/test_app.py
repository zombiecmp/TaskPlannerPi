import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app import create_app


class TaskPlannerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database = str(Path(self.temp_dir.name) / "test.sqlite3")
        self.app = create_app({"TESTING": True, "DATABASE": database})
        self.client = self.app.test_client()
        self.member_id = self.client.get("/api/members").get_json()[0]["id"]

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_task(self, **overrides):
        task = {
            "title": "Feed the cat",
            "details": "Use the blue scoop",
            "assigned_to": self.member_id,
            "due_at": "2030-05-01T08:30",
        }
        task.update(overrides)
        return self.client.post("/api/tasks", json=task)

    def create_calendar_event(self, **overrides):
        members = self.client.get("/api/members").get_json()
        event = {
            "title": "Family outing",
            "location": "City park",
            "created_by": self.member_id,
            "participant_ids": [self.member_id, members[1]["id"]],
            "start_at": "2030-01-01T10:00",
            "end_at": "2030-01-01T11:00",
            "all_day": False,
            "reminder_minutes": 10,
            "recurrence_interval": None,
            "recurrence_unit": None,
            "recurrence_until": None,
        }
        event.update(overrides)
        return self.client.post("/api/calendar/events", json=event)

    def test_calendar_event_creation_and_month_range(self):
        created = self.create_calendar_event()
        self.assertEqual(created.status_code, 201)
        events = self.client.get(
            "/api/calendar/events?start=2030-01-01&end=2030-02-01"
        ).get_json()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["title"], "Family outing")
        self.assertEqual(events[0]["participants"], ["Me", "Wife"])
        self.assertEqual(events[0]["created_by_name"], "Me")
        self.assertEqual(events[0]["reminder_minutes"], 10)

        invalid_range = self.client.get(
            "/api/calendar/events?start=2030-01-01&end=2030-04-01"
        )
        self.assertEqual(invalid_range.status_code, 400)

    def test_calendar_event_validation(self):
        self.assertEqual(
            self.create_calendar_event(title="").status_code,
            400,
        )
        self.assertEqual(
            self.create_calendar_event(participant_ids=[]).status_code,
            400,
        )
        self.assertEqual(
            self.create_calendar_event(participant_ids=[9999]).status_code,
            400,
        )
        self.assertEqual(
            self.create_calendar_event(
                start_at="2030-01-01T11:00",
                end_at="2030-01-01T10:00",
            ).status_code,
            400,
        )
        self.assertEqual(
            self.create_calendar_event(
                reminder_minutes=15,
            ).status_code,
            400,
        )
        self.assertEqual(
            self.create_calendar_event(
                recurrence_unit="month",
                recurrence_interval=0,
            ).status_code,
            400,
        )

    def test_recurring_calendar_occurrences_can_be_edited_and_deleted(self):
        created = self.create_calendar_event(
            recurrence_unit="week",
            recurrence_interval=2,
            recurrence_until="2030-02-01",
        )
        self.assertEqual(created.status_code, 201)
        event_id = created.get_json()["id"]
        occurrences = self.client.get(
            "/api/calendar/events?start=2030-01-01&end=2030-02-01"
        ).get_json()
        self.assertEqual(
            [event["occurrence_start_at"] for event in occurrences],
            [
                "2030-01-01T10:00",
                "2030-01-15T10:00",
                "2030-01-29T10:00",
            ],
        )

        members = self.client.get("/api/members").get_json()
        edited = self.client.patch(
            f"/api/calendar/events/{event_id}",
            json={
                "title": "Birthday lunch",
                "location": "Cafe",
                "created_by": members[1]["id"],
                "participant_ids": [members[1]["id"]],
                "start_at": "2030-01-15T12:00",
                "end_at": "2030-01-15T13:00",
                "all_day": False,
                "reminder_minutes": 60,
                "recurrence_interval": 2,
                "recurrence_unit": "week",
                "recurrence_until": "2030-02-01",
                "scope": "occurrence",
                "occurrence_start_at": "2030-01-15T10:00",
            },
        )
        self.assertEqual(edited.status_code, 200)
        occurrences = self.client.get(
            "/api/calendar/events?start=2030-01-01&end=2030-02-01"
        ).get_json()
        edited_occurrence = next(
            event for event in occurrences if event["occurrence_start_at"] == "2030-01-15T10:00"
        )
        self.assertEqual(edited_occurrence["title"], "Birthday lunch")
        self.assertEqual(edited_occurrence["start_at"], "2030-01-15T12:00")
        self.assertEqual(edited_occurrence["participants"], ["Wife"])

        deleted = self.client.delete(
            f"/api/calendar/events/{event_id}",
            json={
                "scope": "occurrence",
                "occurrence_start_at": "2030-01-29T10:00",
            },
        )
        self.assertEqual(deleted.status_code, 204)
        occurrences = self.client.get(
            "/api/calendar/events?start=2030-01-01&end=2030-02-01"
        ).get_json()
        self.assertEqual(
            [event["occurrence_start_at"] for event in occurrences],
            ["2030-01-01T10:00", "2030-01-15T10:00"],
        )

    def test_all_day_calendar_events_and_series_updates(self):
        created = self.create_calendar_event(
            title="School holiday",
            start_at="2032-02-29",
            end_at="2032-03-01",
            all_day=True,
            reminder_minutes=None,
            recurrence_unit="year",
            recurrence_interval=1,
        )
        self.assertEqual(created.status_code, 201)
        event_id = created.get_json()["id"]
        occurrences = self.client.get(
            "/api/calendar/events?start=2032-02-01&end=2032-04-01"
        ).get_json()
        next_year = self.client.get(
            "/api/calendar/events?start=2033-02-01&end=2033-04-01"
        ).get_json()
        self.assertEqual(
            [event["start_at"] for event in occurrences + next_year],
            ["2032-02-29", "2033-02-28"],
        )

        edited = self.client.patch(
            f"/api/calendar/events/{event_id}",
            json={
                "title": "Family trip",
                "location": "",
                "created_by": self.member_id,
                "participant_ids": [self.member_id],
                "start_at": "2032-03-01",
                "end_at": "2032-03-02",
                "all_day": True,
                "reminder_minutes": None,
                "recurrence_unit": "year",
                "recurrence_interval": 1,
                "recurrence_until": None,
                "scope": "series",
            },
        )
        self.assertEqual(edited.status_code, 200)
        occurrences = self.client.get(
            "/api/calendar/events?start=2033-02-01&end=2033-04-01"
        ).get_json()
        self.assertEqual(occurrences[0]["start_at"], "2033-03-01")
        self.assertEqual(occurrences[0]["title"], "Family trip")

    def test_calendar_reminders_are_claimed_once(self):
        now = datetime.now().replace(second=0, microsecond=0)
        start = now.strftime("%Y-%m-%dT%H:%M")
        end = (now + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")
        created = self.create_calendar_event(
            start_at=start,
            end_at=end,
            reminder_minutes=0,
        )
        self.assertEqual(created.status_code, 201)
        first_claim = self.client.post(
            "/api/calendar/reminders/claim", json={}
        ).get_json()
        self.assertEqual(len(first_claim), 1)
        self.assertEqual(first_claim[0]["title"], "Family outing")
        self.assertEqual(
            self.client.post("/api/calendar/reminders/claim", json={}).get_json(),
            [],
        )

    def test_calendar_events_prevent_removing_participants(self):
        self.create_calendar_event()
        self.assertEqual(
            self.client.delete(f"/api/members/{self.member_id}").status_code,
            409,
        )

    def test_screensaver_idle_setting_defaults_and_persists(self):
        self.assertEqual(
            self.client.get("/api/settings").get_json(),
            {"screensaver_idle_minutes": 3},
        )
        updated = self.client.patch(
            "/api/settings", json={"screensaver_idle_minutes": 12}
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.get_json(), {"screensaver_idle_minutes": 12})

        self.app = create_app(
            {"TESTING": True, "DATABASE": self.app.config["DATABASE"]}
        )
        self.client = self.app.test_client()
        self.assertEqual(
            self.client.get("/api/settings").get_json(),
            {"screensaver_idle_minutes": 12},
        )

    def test_screensaver_idle_setting_rejects_invalid_values(self):
        for value in (-1, 121, 1.5, True, "3", None):
            with self.subTest(value=value):
                response = self.client.patch(
                    "/api/settings",
                    json={"screensaver_idle_minutes": value},
                )
                self.assertEqual(response.status_code, 400)

    def test_bundled_screensaver_images_are_served(self):
        for filename in (
            "lion.jpg",
            "swan.jpg",
            "allium.jpg",
            "forest-road.jpg",
            "himalayas.jpg",
            "eiffel-tower.jpg",
        ):
            with self.subTest(filename=filename):
                response = self.client.get(f"/static/screensaver/{filename}")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, "image/jpeg")
                response.close()

    def test_create_list_complete_and_filter_task(self):
        created = self.create_task()
        self.assertEqual(created.status_code, 201)
        task_id = created.get_json()["id"]

        self.assertEqual(len(self.client.get("/api/tasks").get_json()), 1)
        completed = self.client.patch(
            f"/api/tasks/{task_id}", json={"completed": True}
        )
        self.assertEqual(completed.get_json()["completed"], 1)
        self.assertEqual(self.client.get("/api/tasks").get_json(), [])
        self.assertEqual(len(self.client.get("/api/tasks?status=done").get_json()), 1)

    def test_task_validation_and_missing_member(self):
        self.assertEqual(self.client.post("/api/tasks", json={}).status_code, 400)
        response = self.create_task(assigned_to=9999)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.get("/api/tasks?status=unknown").status_code, 400)

    def test_update_and_delete_task(self):
        task_id = self.create_task().get_json()["id"]
        updated = self.client.patch(
            f"/api/tasks/{task_id}", json={"title": "Give the cat breakfast"}
        )
        self.assertEqual(updated.get_json()["title"], "Give the cat breakfast")
        self.assertEqual(self.client.delete(f"/api/tasks/{task_id}").status_code, 204)
        self.assertEqual(self.client.delete(f"/api/tasks/{task_id}").status_code, 404)

    def test_members_can_be_renamed_and_not_removed_with_tasks(self):
        renamed = self.client.patch(
            f"/api/members/{self.member_id}",
            json={"name": "Alex", "avatar": "cool"},
        )
        self.assertEqual(renamed.get_json()["name"], "Alex")
        self.assertEqual(renamed.get_json()["avatar"], "cool")
        self.create_task()
        self.assertEqual(
            self.client.delete(f"/api/members/{self.member_id}").status_code, 409
        )

    def test_member_face_icon_validation(self):
        created = self.client.post(
            "/api/members", json={"name": "Sam", "avatar": "wink"}
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.get_json()["avatar"], "wink")
        invalid = self.client.post(
            "/api/members", json={"name": "Invalid", "avatar": "not-an-icon"}
        )
        self.assertEqual(invalid.status_code, 400)
        invalid_update = self.client.patch(
            f"/api/members/{self.member_id}", json={"avatar": "not-an-icon"}
        )
        self.assertEqual(invalid_update.status_code, 400)

    def test_messages_can_be_left_read_and_dismissed(self):
        members = self.client.get("/api/members").get_json()
        recipient = next(member for member in members if member["name"] == "Son")
        created = self.client.post(
            "/api/messages",
            json={
                "sender_id": self.member_id,
                "recipient_id": recipient["id"],
                "content": "I love you.",
            },
        )
        self.assertEqual(created.status_code, 201)
        message = created.get_json()
        self.assertEqual(message["sender"], "Me")
        self.assertEqual(message["recipient"], "Son")
        self.assertEqual(message["content"], "I love you.")
        self.assertEqual(message["is_read"], 0)
        self.assertEqual(
            self.client.get(
                f"/api/messages?recipient_id={recipient['id']}"
            ).get_json()[0]["id"],
            message["id"],
        )
        self.assertEqual(
            self.client.get(f"/api/messages?recipient_id={self.member_id}").get_json(),
            [],
        )

        marked_read = self.client.patch(
            f"/api/messages/{message['id']}", json={"is_read": True}
        )
        self.assertEqual(marked_read.status_code, 200)
        self.assertEqual(marked_read.get_json()["is_read"], 1)
        self.assertEqual(
            self.client.delete(f"/api/messages/{message['id']}").status_code, 204
        )
        self.assertEqual(
            self.client.delete(f"/api/messages/{message['id']}").status_code, 404
        )

    def test_message_validation_and_member_retention(self):
        members = self.client.get("/api/members").get_json()
        recipient = next(member for member in members if member["name"] == "Son")
        invalid = self.client.post(
            "/api/messages",
            json={
                "sender_id": True,
                "recipient_id": recipient["id"],
                "content": "Hello",
            },
        )
        self.assertEqual(invalid.status_code, 400)
        invalid = self.client.post(
            "/api/messages",
            json={
                "sender_id": self.member_id,
                "recipient_id": recipient["id"],
                "content": " ",
            },
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(self.client.get("/api/messages").status_code, 400)
        self.assertEqual(
            self.client.get("/api/messages?recipient_id=9999").status_code, 400
        )

        message = self.client.post(
            "/api/messages",
            json={
                "sender_id": self.member_id,
                "recipient_id": recipient["id"],
                "content": "Remember me",
            },
        ).get_json()
        self.assertEqual(
            self.client.delete(f"/api/members/{recipient['id']}").status_code, 409
        )
        self.assertEqual(
            self.client.patch(
                f"/api/messages/{message['id']}", json={"is_read": "yes"}
            ).status_code,
            400,
        )

    def test_task_tags_can_be_managed_and_assigned(self):
        tag = self.client.post("/api/tags", json={"name": "Errands"})
        self.assertEqual(tag.status_code, 201)
        tag_id = tag.get_json()["id"]
        created = self.create_task(title="Pick up groceries", tag_id=tag_id)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.get_json()["tag"], "Errands")
        self.assertEqual(
            len(self.client.get(f"/api/tasks?tag_id={tag_id}").get_json()), 1
        )
        self.assertEqual(self.client.delete(f"/api/tags/{tag_id}").status_code, 409)

        renamed = self.client.patch(
            f"/api/tags/{tag_id}", json={"name": "Shopping"}
        )
        self.assertEqual(renamed.get_json()["name"], "Shopping")
        self.assertEqual(
            self.client.get(f"/api/tasks?tag_id={tag_id}").get_json()[0]["tag"],
            "Shopping",
        )

        task_id = created.get_json()["id"]
        updated = self.client.patch(f"/api/tasks/{task_id}", json={"tag_id": None})
        self.assertIsNone(updated.get_json()["tag"])
        self.assertEqual(self.client.delete(f"/api/tags/{tag_id}").status_code, 204)
        self.assertEqual(self.client.delete(f"/api/tags/{tag_id}").status_code, 404)

    def test_task_rejects_unknown_tag(self):
        response = self.create_task(tag_id=9999)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.get("/api/tasks?tag_id=invalid").status_code, 400)

    def test_deleted_all_tags_are_not_reseeded_on_restart(self):
        tags = self.client.get("/api/tags").get_json()
        for tag in tags:
            response = self.client.delete(f"/api/tags/{tag['id']}")
            self.assertEqual(response.status_code, 204)

        restarted_app = create_app(
            {"TESTING": True, "DATABASE": self.app.config["DATABASE"]}
        )
        self.assertEqual(restarted_app.test_client().get("/api/tags").get_json(), [])

    def test_existing_database_migrates_members_and_tasks(self):
        database = str(Path(self.temp_dir.name) / "legacy.sqlite3")
        with sqlite3.connect(database) as db:
            db.executescript(
                """
                CREATE TABLE members (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT '',
                    assigned_to INTEGER NOT NULL REFERENCES members(id),
                    due_at TEXT NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT
                );
                INSERT INTO members (id, name, created_at)
                VALUES (1, 'Alex', '2026-01-01T00:00:00+00:00');
                INSERT INTO tasks
                    (id, title, details, assigned_to, due_at, created_at, updated_at)
                VALUES
                    (1, 'Old task', '', 1, '2030-05-01T08:30',
                     '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00');
                """
            )

        migrated_app = create_app({"TESTING": True, "DATABASE": database})
        migrated_client = migrated_app.test_client()
        member = migrated_client.get("/api/members").get_json()[0]
        task = migrated_client.get("/api/tasks?status=all").get_json()[0]
        self.assertEqual(member["name"], "Alex")
        self.assertEqual(member["avatar"], "happy")
        self.assertEqual(task["title"], "Old task")
        self.assertIsNone(task["tag_id"])
        self.assertIsNone(task["tag"])

    def test_existing_emoji_avatars_are_migrated_to_svg_keys(self):
        database = str(Path(self.temp_dir.name) / "emoji.sqlite3")
        with sqlite3.connect(database) as db:
            db.executescript(
                """
                CREATE TABLE members (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    avatar TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                INSERT INTO members (id, name, avatar, created_at)
                VALUES (1, 'Alex', '😎', '2026-01-01T00:00:00+00:00');
                """
            )

        migrated_app = create_app({"TESTING": True, "DATABASE": database})
        member = migrated_app.test_client().get("/api/members").get_json()[0]
        self.assertEqual(member["avatar"], "cool")

    def test_local_avatar_assets_are_served_as_svg(self):
        for avatar in (
            "happy",
            "grin",
            "cool",
            "glasses",
            "love",
            "sleepy",
            "surprised",
            "wink",
        ):
            with self.subTest(avatar=avatar):
                response = self.client.get(f"/static/avatars/{avatar}.svg")
                self.assertEqual(response.status_code, 200)
                self.assertIn("image/svg+xml", response.content_type)
                response.close()

    def test_filter_tasks_by_due_date_and_assignee(self):
        other_member = self.client.post(
            "/api/members", json={"name": "Sam"}
        ).get_json()["id"]
        self.create_task(title="Morning chore", due_at="2030-05-01T08:30")
        self.create_task(
            title="Evening chore",
            due_at="2030-05-02T18:00",
            assigned_to=other_member,
        )

        by_date = self.client.get("/api/tasks?due_on=2030-05-01").get_json()
        self.assertEqual([task["title"] for task in by_date], ["Morning chore"])
        by_assignee = self.client.get(
            f"/api/tasks?assigned_to={other_member}"
        ).get_json()
        self.assertEqual([task["title"] for task in by_assignee], ["Evening chore"])
        combined = self.client.get(
            f"/api/tasks?due_on=2030-05-02&assigned_to={other_member}"
        ).get_json()
        self.assertEqual(len(combined), 1)
        self.assertEqual(
            self.client.get("/api/tasks?due_on=2030-02-30").status_code, 400
        )
        self.assertEqual(
            self.client.get("/api/tasks?assigned_to=invalid").status_code, 400
        )

    def test_completed_tasks_expire_seven_days_after_completion(self):
        task_id = self.create_task().get_json()["id"]
        completed = self.client.patch(
            f"/api/tasks/{task_id}", json={"completed": True}
        ).get_json()
        self.assertIsNotNone(completed["completed_at"])

        expired_at = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat(
            timespec="seconds"
        )
        with sqlite3.connect(self.app.config["DATABASE"]) as db:
            db.execute(
                "UPDATE tasks SET completed_at = ? WHERE id = ?",
                (expired_at, task_id),
            )
        self.assertEqual(self.client.get("/api/tasks?status=done").get_json(), [])

    def test_reopening_task_clears_completion_timestamp(self):
        task_id = self.create_task().get_json()["id"]
        self.client.patch(f"/api/tasks/{task_id}", json={"completed": True})
        reopened = self.client.patch(
            f"/api/tasks/{task_id}", json={"completed": False}
        ).get_json()
        self.assertEqual(reopened["completed"], 0)
        self.assertIsNone(reopened["completed_at"])


if __name__ == "__main__":
    unittest.main()
