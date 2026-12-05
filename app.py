import calendar as calendar_module
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Flask, g, jsonify, render_template, request


DEFAULT_MEMBERS = ("Me", "Wife", "Son")
DEFAULT_AVATAR = "happy"
AVATAR_OPTIONS = (
    "happy",
    "grin",
    "cool",
    "glasses",
    "love",
    "sleepy",
    "surprised",
    "wink",
)
LEGACY_AVATARS = {
    "🙂": "happy",
    "😀": "grin",
    "😎": "cool",
    "🤓": "glasses",
    "🥰": "love",
    "😁": "surprised",
    "😴": "sleepy",
    "🤗": "wink",
}
DEFAULT_TAGS = ("Home", "School", "Chores")
DEFAULT_SCREENSAVER_IDLE_MINUTES = 3
MAX_SCREENSAVER_IDLE_MINUTES = 120
CALENDAR_REMINDER_OPTIONS = (0, 10, 60, 1440)
CALENDAR_RECURRENCE_UNITS = ("day", "week", "month", "year")
MAX_CALENDAR_RECURRENCE_INTERVAL = 365
MAX_CALENDAR_RANGE_DAYS = 62


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        DATABASE=os.environ.get(
            "TASK_PLANNER_DB",
            str(Path(app.instance_path) / "task_planner.sqlite3"),
        ),
        SECRET_KEY=os.environ.get("TASK_PLANNER_SECRET", "local-family-planner"),
    )
    if test_config:
        app.config.update(test_config)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
        return g.db

    @app.teardown_appcontext
    def close_db(_error=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def init_db():
        db = get_db()
        tags_table_existed = (
            db.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'tags'"
            ).fetchone()
            is not None
        )
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                avatar TEXT NOT NULL DEFAULT 'happy',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                assigned_to INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
                due_at TEXT NOT NULL,
                completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1)),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
                recipient_id INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
                content TEXT NOT NULL,
                is_read INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS app_settings (
                name TEXT PRIMARY KEY,
                value INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS calendar_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                location TEXT NOT NULL DEFAULT '',
                created_by INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
                start_at TEXT NOT NULL,
                end_at TEXT NOT NULL,
                all_day INTEGER NOT NULL CHECK (all_day IN (0, 1)),
                reminder_minutes INTEGER CHECK (
                    reminder_minutes IS NULL OR reminder_minutes IN (0, 10, 60, 1440)
                ),
                recurrence_interval INTEGER,
                recurrence_unit TEXT,
                recurrence_until TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                CHECK (
                    (recurrence_interval IS NULL AND recurrence_unit IS NULL)
                    OR (
                        recurrence_interval BETWEEN 1 AND 365
                        AND recurrence_unit IN ('day', 'week', 'month', 'year')
                    )
                )
            );
            CREATE TABLE IF NOT EXISTS calendar_event_members (
                event_id INTEGER NOT NULL REFERENCES calendar_events(id) ON DELETE CASCADE,
                member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
                PRIMARY KEY (event_id, member_id)
            );
            CREATE TABLE IF NOT EXISTS calendar_event_overrides (
                event_id INTEGER NOT NULL REFERENCES calendar_events(id) ON DELETE CASCADE,
                occurrence_start_at TEXT NOT NULL,
                cancelled INTEGER NOT NULL DEFAULT 0 CHECK (cancelled IN (0, 1)),
                title TEXT NOT NULL,
                location TEXT NOT NULL DEFAULT '',
                created_by INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
                start_at TEXT NOT NULL,
                end_at TEXT NOT NULL,
                all_day INTEGER NOT NULL CHECK (all_day IN (0, 1)),
                reminder_minutes INTEGER CHECK (
                    reminder_minutes IS NULL OR reminder_minutes IN (0, 10, 60, 1440)
                ),
                PRIMARY KEY (event_id, occurrence_start_at)
            );
            CREATE TABLE IF NOT EXISTS calendar_override_members (
                event_id INTEGER NOT NULL,
                occurrence_start_at TEXT NOT NULL,
                member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
                PRIMARY KEY (event_id, occurrence_start_at, member_id),
                FOREIGN KEY (event_id, occurrence_start_at)
                    REFERENCES calendar_event_overrides(event_id, occurrence_start_at)
                    ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS calendar_reminder_deliveries (
                event_id INTEGER NOT NULL REFERENCES calendar_events(id) ON DELETE CASCADE,
                occurrence_start_at TEXT NOT NULL,
                reminder_minutes INTEGER NOT NULL,
                delivered_at TEXT NOT NULL,
                PRIMARY KEY (event_id, occurrence_start_at, reminder_minutes)
            );
            CREATE INDEX IF NOT EXISTS idx_tasks_due_at ON tasks(due_at);
            CREATE INDEX IF NOT EXISTS idx_tasks_completed ON tasks(completed);
            CREATE INDEX IF NOT EXISTS idx_messages_recipient
                ON messages(recipient_id, is_read, created_at);
            CREATE INDEX IF NOT EXISTS idx_calendar_events_start
                ON calendar_events(start_at);
            CREATE INDEX IF NOT EXISTS idx_calendar_members_member
                ON calendar_event_members(member_id, event_id);
            """
        )
        db.execute(
            "INSERT OR IGNORE INTO app_settings (name, value) VALUES (?, ?)",
            ("screensaver_idle_minutes", DEFAULT_SCREENSAVER_IDLE_MINUTES),
        )
        if db.execute("SELECT COUNT(*) FROM members").fetchone()[0] == 0:
            now = _utc_now()
            db.executemany(
                "INSERT INTO members (name, avatar, created_at) VALUES (?, ?, ?)",
                [(name, DEFAULT_AVATAR, now) for name in DEFAULT_MEMBERS],
            )
        if not tags_table_existed:
            now = _utc_now()
            db.executemany(
                "INSERT INTO tags (name, created_at) VALUES (?, ?)",
                [(name, now) for name in DEFAULT_TAGS],
            )
        member_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(members)").fetchall()
        }
        if "avatar" not in member_columns:
            db.execute(
                "ALTER TABLE members ADD COLUMN avatar TEXT NOT NULL DEFAULT 'happy'"
            )
        for legacy_avatar, avatar_key in LEGACY_AVATARS.items():
            db.execute(
                "UPDATE members SET avatar = ? WHERE avatar = ?",
                (avatar_key, legacy_avatar),
            )
        db.execute(
            "UPDATE members SET avatar = ? WHERE avatar NOT IN (?, ?, ?, ?, ?, ?, ?, ?)",
            (DEFAULT_AVATAR, *AVATAR_OPTIONS),
        )
        columns = {
            row["name"] for row in db.execute("PRAGMA table_info(tasks)").fetchall()
        }
        if "tag_id" not in columns:
            db.execute(
                "ALTER TABLE tasks ADD COLUMN tag_id INTEGER REFERENCES tags(id) ON DELETE RESTRICT"
            )
        columns = {
            row["name"] for row in db.execute("PRAGMA table_info(tasks)").fetchall()
        }
        if "completed_at" not in columns:
            db.execute("ALTER TABLE tasks ADD COLUMN completed_at TEXT")
            db.execute(
                """
                UPDATE tasks SET completed_at = updated_at
                WHERE completed = 1 AND completed_at IS NULL
                """
            )
        db.execute("CREATE INDEX IF NOT EXISTS idx_tasks_tag_id ON tasks(tag_id)")
        db.commit()
        _cleanup_completed_tasks(db)

    with app.app_context():
        init_db()

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/settings")
    def get_settings():
        setting = get_db().execute(
            "SELECT value FROM app_settings WHERE name = ?",
            ("screensaver_idle_minutes",),
        ).fetchone()
        return jsonify({"screensaver_idle_minutes": setting["value"]})

    @app.patch("/api/settings")
    def update_settings():
        data = _json_body()
        minutes = data.get("screensaver_idle_minutes")
        if (
            isinstance(minutes, bool)
            or not isinstance(minutes, int)
            or not 0 <= minutes <= MAX_SCREENSAVER_IDLE_MINUTES
        ):
            return _error(
                f"Screensaver idle time must be a whole number from 0 to "
                f"{MAX_SCREENSAVER_IDLE_MINUTES} minutes."
            )
        db = get_db()
        db.execute(
            "UPDATE app_settings SET value = ? WHERE name = ?",
            (minutes, "screensaver_idle_minutes"),
        )
        db.commit()
        return jsonify({"screensaver_idle_minutes": minutes})

    @app.get("/api/calendar/events")
    def list_calendar_events():
        start_value = request.args.get("start")
        end_value = request.args.get("end")
        try:
            start_date = datetime.strptime(start_value, "%Y-%m-%d").date()
            end_date = datetime.strptime(end_value, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            return _error("Calendar start and end must be valid YYYY-MM-DD dates.")
        if (
            start_date.isoformat() != start_value
            or end_date.isoformat() != end_value
            or end_date <= start_date
            or (end_date - start_date).days > MAX_CALENDAR_RANGE_DAYS
        ):
            return _error(
                f"Calendar range must be valid and no longer than "
                f"{MAX_CALENDAR_RANGE_DAYS} days."
            )
        return jsonify(_calendar_events_in_range(get_db(), start_date, end_date))

    @app.post("/api/calendar/events")
    def create_calendar_event():
        db = get_db()
        values, error = _calendar_values(_json_body(), db)
        if error:
            return _error(error)
        now = _utc_now()
        cursor = db.execute(
            """
            INSERT INTO calendar_events
                (title, location, created_by, start_at, end_at, all_day,
                 reminder_minutes, recurrence_interval, recurrence_unit,
                 recurrence_until, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                values["title"],
                values["location"],
                values["created_by"],
                values["start_at"],
                values["end_at"],
                values["all_day"],
                values["reminder_minutes"],
                values["recurrence_interval"],
                values["recurrence_unit"],
                values["recurrence_until"],
                now,
                now,
            ),
        )
        event_id = cursor.lastrowid
        db.executemany(
            "INSERT INTO calendar_event_members (event_id, member_id) VALUES (?, ?)",
            [(event_id, member_id) for member_id in values["participant_ids"]],
        )
        db.commit()
        return jsonify({"id": event_id}), 201

    @app.patch("/api/calendar/events/<int:event_id>")
    def update_calendar_event(event_id):
        db = get_db()
        event_row = db.execute(
            "SELECT * FROM calendar_events WHERE id = ?", (event_id,)
        ).fetchone()
        if event_row is None:
            return _error("Calendar event not found.", 404)
        event = dict(event_row)
        data = _json_body()
        values, error = _calendar_values(data, db)
        if error:
            return _error(error)
        scope = data.get("scope", "series")
        if scope not in ("occurrence", "series"):
            return _error("Choose whether to update this occurrence or the series.")

        if scope == "occurrence":
            occurrence_value = data.get("occurrence_start_at")
            try:
                occurrence_start = datetime.strptime(
                    occurrence_value,
                    "%Y-%m-%d" if event["all_day"] else "%Y-%m-%dT%H:%M",
                )
            except (TypeError, ValueError):
                return _error("Choose a valid occurrence to update.")
            if not _calendar_is_occurrence(event, occurrence_start):
                return _error("That date is not an occurrence of this repeating event.")
            _save_calendar_override(db, event_id, occurrence_value, values)
            db.execute(
                """
                DELETE FROM calendar_reminder_deliveries
                WHERE event_id = ? AND occurrence_start_at = ?
                """,
                (event_id, occurrence_value),
            )
        else:
            _remap_calendar_overrides(db, event, values)
            db.execute(
                """
                UPDATE calendar_events
                SET title = ?, location = ?, created_by = ?, start_at = ?, end_at = ?,
                    all_day = ?, reminder_minutes = ?, recurrence_interval = ?,
                    recurrence_unit = ?, recurrence_until = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    values["title"],
                    values["location"],
                    values["created_by"],
                    values["start_at"],
                    values["end_at"],
                    values["all_day"],
                    values["reminder_minutes"],
                    values["recurrence_interval"],
                    values["recurrence_unit"],
                    values["recurrence_until"],
                    _utc_now(),
                    event_id,
                ),
            )
            db.execute(
                "DELETE FROM calendar_event_members WHERE event_id = ?", (event_id,)
            )
            db.executemany(
                "INSERT INTO calendar_event_members (event_id, member_id) VALUES (?, ?)",
                [
                    (event_id, member_id)
                    for member_id in values["participant_ids"]
                ],
            )
            db.execute(
                "DELETE FROM calendar_reminder_deliveries WHERE event_id = ?",
                (event_id,),
            )
        db.commit()
        return jsonify({"id": event_id})

    @app.delete("/api/calendar/events/<int:event_id>")
    def delete_calendar_event(event_id):
        db = get_db()
        event_row = db.execute(
            "SELECT * FROM calendar_events WHERE id = ?", (event_id,)
        ).fetchone()
        if event_row is None:
            return _error("Calendar event not found.", 404)
        event = dict(event_row)
        data = _json_body()
        scope = data.get("scope", "series")
        if scope == "series":
            db.execute("DELETE FROM calendar_events WHERE id = ?", (event_id,))
        elif scope == "occurrence":
            occurrence_value = data.get("occurrence_start_at")
            try:
                occurrence_start = datetime.strptime(
                    occurrence_value,
                    "%Y-%m-%d" if event["all_day"] else "%Y-%m-%dT%H:%M",
                )
            except (TypeError, ValueError):
                return _error("Choose a valid occurrence to delete.")
            if not _calendar_is_occurrence(event, occurrence_start):
                return _error("That date is not an occurrence of this repeating event.")
            base_values = {
                key: event[key]
                for key in (
                    "title",
                    "location",
                    "created_by",
                    "start_at",
                    "end_at",
                    "all_day",
                    "reminder_minutes",
                    "recurrence_interval",
                    "recurrence_unit",
                    "recurrence_until",
                )
            }
            _save_calendar_override(
                db, event_id, occurrence_value, base_values, cancelled=True
            )
            db.execute(
                """
                DELETE FROM calendar_reminder_deliveries
                WHERE event_id = ? AND occurrence_start_at = ?
                """,
                (event_id, occurrence_value),
            )
        else:
            return _error("Choose whether to delete this occurrence or the series.")
        db.commit()
        return "", 204

    @app.post("/api/calendar/reminders/claim")
    def claim_calendar_reminders():
        db = get_db()
        now = datetime.now().replace(second=0, microsecond=0)
        occurrences = _calendar_events_in_range(
            db,
            now.date() - timedelta(days=2),
            now.date() + timedelta(days=3),
        )
        reminders = []
        for occurrence in occurrences:
            minutes = occurrence["reminder_minutes"]
            if minutes is None:
                continue
            start = datetime.strptime(
                occurrence["start_at"],
                "%Y-%m-%d" if occurrence["all_day"] else "%Y-%m-%dT%H:%M",
            )
            due_at = start - timedelta(minutes=minutes)
            if not timedelta(0) <= now - due_at <= timedelta(minutes=5):
                continue
            cursor = db.execute(
                """
                INSERT OR IGNORE INTO calendar_reminder_deliveries
                    (event_id, occurrence_start_at, reminder_minutes, delivered_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    occurrence["id"],
                    occurrence["occurrence_start_at"],
                    minutes,
                    _utc_now(),
                ),
            )
            if cursor.rowcount:
                reminders.append(
                    {
                        "event_id": occurrence["id"],
                        "occurrence_start_at": occurrence["occurrence_start_at"],
                        "title": occurrence["title"],
                        "start_at": occurrence["start_at"],
                        "all_day": occurrence["all_day"],
                        "participants": occurrence["participants"],
                        "location": occurrence["location"],
                    }
                )
        db.commit()
        return jsonify(reminders)

    @app.get("/api/members")
    def list_members():
        members = get_db().execute(
            "SELECT id, name, avatar FROM members ORDER BY id"
        ).fetchall()
        return jsonify([dict(member) for member in members])

    @app.post("/api/members")
    def create_member():
        data = _json_body()
        name, error = _text_value(data, "name", required=True, max_length=40)
        if error:
            return _error(error)
        avatar, error = _avatar_value(data.get("avatar", DEFAULT_AVATAR))
        if error:
            return _error(error)
        try:
            db = get_db()
            cursor = db.execute(
                "INSERT INTO members (name, avatar, created_at) VALUES (?, ?, ?)",
                (name, avatar, _utc_now()),
            )
            db.commit()
        except sqlite3.IntegrityError:
            return _error("That household member already exists.", 409)
        return jsonify({"id": cursor.lastrowid, "name": name, "avatar": avatar}), 201

    @app.patch("/api/members/<int:member_id>")
    def rename_member(member_id):
        data = _json_body()
        updates = []
        values = []
        if "name" in data:
            name, error = _text_value(data, "name", required=True, max_length=40)
            if error:
                return _error(error)
            updates.append("name = ?")
            values.append(name)
        if "avatar" in data:
            avatar, error = _avatar_value(data["avatar"])
            if error:
                return _error(error)
            updates.append("avatar = ?")
            values.append(avatar)
        if not updates:
            return _error("Provide a name or face icon to update.")
        try:
            db = get_db()
            values.append(member_id)
            cursor = db.execute(
                f"UPDATE members SET {', '.join(updates)} WHERE id = ?", values
            )
            if cursor.rowcount == 0:
                return _error("Household member not found.", 404)
            db.commit()
        except sqlite3.IntegrityError:
            return _error("That household member already exists.", 409)
        member = db.execute(
            "SELECT id, name, avatar FROM members WHERE id = ?", (member_id,)
        ).fetchone()
        return jsonify(dict(member))

    @app.delete("/api/members/<int:member_id>")
    def delete_member(member_id):
        db = get_db()
        member = db.execute(
            "SELECT id FROM members WHERE id = ?", (member_id,)
        ).fetchone()
        if member is None:
            return _error("Household member not found.", 404)
        assigned_count = db.execute(
            "SELECT COUNT(*) FROM tasks WHERE assigned_to = ?", (member_id,)
        ).fetchone()[0]
        message_count = db.execute(
            "SELECT COUNT(*) FROM messages WHERE sender_id = ? OR recipient_id = ?",
            (member_id, member_id),
        ).fetchone()[0]
        calendar_count = db.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM calendar_events WHERE created_by = ?)
                + (SELECT COUNT(*) FROM calendar_event_members WHERE member_id = ?)
                + (SELECT COUNT(*) FROM calendar_event_overrides WHERE created_by = ?)
                + (SELECT COUNT(*) FROM calendar_override_members WHERE member_id = ?)
            """,
            (member_id, member_id, member_id, member_id),
        ).fetchone()[0]
        if assigned_count or message_count or calendar_count:
            return _error(
                "Remove this member's tasks, messages, and calendar events before "
                "removing them.",
                409,
            )
        db.execute("DELETE FROM members WHERE id = ?", (member_id,))
        db.commit()
        return "", 204

    @app.get("/api/messages")
    def list_messages():
        recipient_id = request.args.get("recipient_id")
        if not recipient_id or not recipient_id.isdigit() or int(recipient_id) < 1:
            return _error("Choose a valid household member to view messages.")
        db = get_db()
        if not _member_exists(db, int(recipient_id)):
            return _error("Choose a household member that still exists.")
        messages = db.execute(
            """
            SELECT messages.id, messages.sender_id, sender.name AS sender,
                   sender.avatar AS sender_avatar, messages.recipient_id,
                   recipient.name AS recipient, messages.content,
                   messages.is_read, messages.created_at
            FROM messages
            JOIN members AS sender ON sender.id = messages.sender_id
            JOIN members AS recipient ON recipient.id = messages.recipient_id
            WHERE messages.recipient_id = ?
            ORDER BY messages.is_read ASC, messages.created_at DESC, messages.id DESC
            """,
            (int(recipient_id),),
        ).fetchall()
        return jsonify([dict(message) for message in messages])

    @app.post("/api/messages")
    def create_message():
        data = _json_body()
        sender_id = data.get("sender_id")
        if isinstance(sender_id, bool) or not isinstance(sender_id, int) or sender_id < 1:
            return _error("Choose a valid household member as the sender.")
        recipient_id = data.get("recipient_id")
        if (
            isinstance(recipient_id, bool)
            or not isinstance(recipient_id, int)
            or recipient_id < 1
        ):
            return _error("Choose a valid household member as the recipient.")
        content, error = _text_value(data, "content", required=True, max_length=2000)
        if error:
            return _error(error)
        db = get_db()
        if not _member_exists(db, sender_id):
            return _error("Choose a sender that still exists.")
        if not _member_exists(db, recipient_id):
            return _error("Choose a recipient that still exists.")
        cursor = db.execute(
            """
            INSERT INTO messages (sender_id, recipient_id, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (sender_id, recipient_id, content, _utc_now()),
        )
        db.commit()
        return jsonify(dict(_get_message(db, cursor.lastrowid))), 201

    @app.patch("/api/messages/<int:message_id>")
    def update_message(message_id):
        data = _json_body()
        if "is_read" not in data or not isinstance(data["is_read"], bool):
            return _error("Read status must be true or false.")
        db = get_db()
        cursor = db.execute(
            "UPDATE messages SET is_read = ? WHERE id = ?",
            (int(data["is_read"]), message_id),
        )
        if cursor.rowcount == 0:
            return _error("Message not found.", 404)
        db.commit()
        return jsonify(dict(_get_message(db, message_id)))

    @app.delete("/api/messages/<int:message_id>")
    def delete_message(message_id):
        db = get_db()
        cursor = db.execute("DELETE FROM messages WHERE id = ?", (message_id,))
        if cursor.rowcount == 0:
            return _error("Message not found.", 404)
        db.commit()
        return "", 204

    @app.get("/api/tags")
    def list_tags():
        tags = get_db().execute("SELECT id, name FROM tags ORDER BY name").fetchall()
        return jsonify([dict(tag) for tag in tags])

    @app.post("/api/tags")
    def create_tag():
        data = _json_body()
        name, error = _text_value(data, "name", required=True, max_length=40)
        if error:
            return _error(error)
        try:
            db = get_db()
            cursor = db.execute(
                "INSERT INTO tags (name, created_at) VALUES (?, ?)",
                (name, _utc_now()),
            )
            db.commit()
        except sqlite3.IntegrityError:
            return _error("That tag already exists.", 409)
        return jsonify({"id": cursor.lastrowid, "name": name}), 201

    @app.patch("/api/tags/<int:tag_id>")
    def rename_tag(tag_id):
        data = _json_body()
        name, error = _text_value(data, "name", required=True, max_length=40)
        if error:
            return _error(error)
        try:
            db = get_db()
            cursor = db.execute(
                "UPDATE tags SET name = ? WHERE id = ?", (name, tag_id)
            )
            if cursor.rowcount == 0:
                return _error("Tag not found.", 404)
            db.commit()
        except sqlite3.IntegrityError:
            return _error("That tag already exists.", 409)
        return jsonify({"id": tag_id, "name": name})

    @app.delete("/api/tags/<int:tag_id>")
    def delete_tag(tag_id):
        db = get_db()
        tag = db.execute("SELECT id FROM tags WHERE id = ?", (tag_id,)).fetchone()
        if tag is None:
            return _error("Tag not found.", 404)
        task_count = db.execute(
            "SELECT COUNT(*) FROM tasks WHERE tag_id = ?", (tag_id,)
        ).fetchone()[0]
        if task_count:
            return _error(
                "Remove this tag from its tasks before deleting it.", 409
            )
        db.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
        db.commit()
        return "", 204

    @app.get("/api/tasks")
    def list_tasks():
        status = request.args.get("status", "open")
        if status not in ("open", "done", "all"):
            return _error("Status must be open, done, or all.")
        conditions = []
        parameters = []
        if status == "open":
            conditions.append("t.completed = 0")
        elif status == "done":
            conditions.append("t.completed = 1")
        assignee = request.args.get("assigned_to")
        if assignee:
            if not assignee.isdigit() or int(assignee) < 1:
                return _error("Assignee must be a valid household member ID.")
            conditions.append("t.assigned_to = ?")
            parameters.append(int(assignee))
        due_on = request.args.get("due_on")
        if due_on:
            try:
                parsed_date = datetime.strptime(due_on, "%Y-%m-%d").date()
            except ValueError:
                return _error("Due date must use YYYY-MM-DD format.")
            if parsed_date.isoformat() != due_on:
                return _error("Due date must use YYYY-MM-DD format.")
            conditions.append("substr(t.due_at, 1, 10) = ?")
            parameters.append(due_on)
        tag_id = request.args.get("tag_id")
        if tag_id:
            if not tag_id.isdigit() or int(tag_id) < 1:
                return _error("Tag must be a valid tag ID.")
            conditions.append("t.tag_id = ?")
            parameters.append(int(tag_id))
        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        db = get_db()
        _cleanup_completed_tasks(db)
        tasks = get_db().execute(
            f"""
            SELECT t.id, t.title, t.details, t.assigned_to, m.name AS assignee,
                   m.avatar AS assignee_avatar, t.tag_id, tags.name AS tag,
                   t.due_at, t.completed, t.completed_at
            FROM tasks AS t
            JOIN members AS m ON m.id = t.assigned_to
            LEFT JOIN tags ON tags.id = t.tag_id
            {where_clause}
            ORDER BY t.completed ASC, t.due_at ASC, t.id DESC
            """,
            parameters,
        ).fetchall()
        return jsonify([dict(task) for task in tasks])

    @app.post("/api/tasks")
    def create_task():
        data = _json_body()
        values, error = _task_values(data, creating=True)
        if error:
            return _error(error)
        db = get_db()
        if not _member_exists(db, values["assigned_to"]):
            return _error("Choose a household member that still exists.")
        if values["tag_id"] is not None and not _tag_exists(db, values["tag_id"]):
            return _error("Choose a tag that still exists.")
        now = _utc_now()
        cursor = db.execute(
            """
            INSERT INTO tasks
                (title, details, assigned_to, due_at, tag_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                values["title"],
                values["details"],
                values["assigned_to"],
                values["due_at"],
                values["tag_id"],
                now,
                now,
            ),
        )
        db.commit()
        task = _get_task(db, cursor.lastrowid)
        return jsonify(dict(task)), 201

    @app.patch("/api/tasks/<int:task_id>")
    def update_task(task_id):
        data = _json_body()
        db = get_db()
        existing = _get_task(db, task_id)
        if existing is None:
            return _error("Task not found.", 404)
        values, error = _task_values(data, creating=False, existing=existing)
        if error:
            return _error(error)
        if "assigned_to" in data and not _member_exists(db, values["assigned_to"]):
            return _error("Choose a household member that still exists.")
        if (
            values["tag_id"] is not None
            and "tag_id" in data
            and not _tag_exists(db, values["tag_id"])
        ):
            return _error("Choose a tag that still exists.")
        if "completed" in data and not isinstance(data["completed"], bool):
            return _error("Completed must be true or false.")
        completed = int(data.get("completed", existing["completed"]))
        db.execute(
            """
            UPDATE tasks
            SET title = ?, details = ?, assigned_to = ?, due_at = ?, tag_id = ?,
                completed = ?, completed_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                values["title"],
                values["details"],
                values["assigned_to"],
                values["due_at"],
                values["tag_id"],
                completed,
                (
                    existing["completed_at"] or _utc_now()
                    if completed
                    else None
                ),
                _utc_now(),
                task_id,
            ),
        )
        db.commit()
        return jsonify(dict(_get_task(db, task_id)))

    @app.delete("/api/tasks/<int:task_id>")
    def delete_task(task_id):
        db = get_db()
        cursor = db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        if cursor.rowcount == 0:
            return _error("Task not found.", 404)
        db.commit()
        return "", 204

    return app


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _json_body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _text_value(data, key, required=False, max_length=2000):
    value = data.get(key)
    if value is None:
        value = ""
    if not isinstance(value, str):
        return None, f"{key.replace('_', ' ').capitalize()} must be text."
    value = value.strip()
    if required and not value:
        return None, f"{key.replace('_', ' ').capitalize()} is required."
    if len(value) > max_length:
        return None, f"{key.replace('_', ' ').capitalize()} is too long."
    return value, None


def _task_values(data, creating, existing=None):
    existing = existing or {}
    values = {}
    for key, required, max_length in (
        ("title", True, 120),
        ("details", False, 2000),
    ):
        if key in data or creating:
            value, error = _text_value(data, key, required, max_length)
            if error:
                return None, error
            values[key] = value
        else:
            values[key] = existing[key]

    if "assigned_to" in data or creating:
        assigned_to = data.get("assigned_to")
        if isinstance(assigned_to, bool) or not isinstance(assigned_to, int):
            return None, "Assign the task to a household member."
        values["assigned_to"] = assigned_to
    else:
        values["assigned_to"] = existing["assigned_to"]

    if "due_at" in data or creating:
        due_at = data.get("due_at")
        if not isinstance(due_at, str):
            return None, "A due date and time are required."
        try:
            parsed = datetime.fromisoformat(due_at)
        except ValueError:
            return None, "Enter a valid due date and time."
        if parsed.tzinfo is not None:
            return None, "Due date and time must use the household's local time."
        values["due_at"] = parsed.strftime("%Y-%m-%dT%H:%M")
    else:
        values["due_at"] = existing["due_at"]
    if "tag_id" in data or creating:
        tag_id = data.get("tag_id")
        if tag_id is not None and (
            isinstance(tag_id, bool) or not isinstance(tag_id, int) or tag_id < 1
        ):
            return None, "Choose a valid tag or leave the task untagged."
        values["tag_id"] = tag_id
    else:
        values["tag_id"] = existing["tag_id"]
    return values, None


def _avatar_value(value):
    if not isinstance(value, str) or value not in AVATAR_OPTIONS:
        return None, "Choose one of the available face icons."
    return value, None


def _member_exists(db, member_id):
    return (
        db.execute("SELECT 1 FROM members WHERE id = ?", (member_id,)).fetchone()
        is not None
    )


def _tag_exists(db, tag_id):
    return db.execute("SELECT 1 FROM tags WHERE id = ?", (tag_id,)).fetchone() is not None


def _get_task(db, task_id):
    return db.execute(
        """
        SELECT t.id, t.title, t.details, t.assigned_to, m.name AS assignee,
               m.avatar AS assignee_avatar, t.tag_id, tags.name AS tag,
               t.due_at, t.completed, t.completed_at
        FROM tasks AS t
        JOIN members AS m ON m.id = t.assigned_to
        LEFT JOIN tags ON tags.id = t.tag_id
        WHERE t.id = ?
        """,
        (task_id,),
    ).fetchone()


def _get_message(db, message_id):
    return db.execute(
        """
        SELECT messages.id, messages.sender_id, sender.name AS sender,
               sender.avatar AS sender_avatar, messages.recipient_id,
               recipient.name AS recipient, messages.content,
               messages.is_read, messages.created_at
        FROM messages
        JOIN members AS sender ON sender.id = messages.sender_id
        JOIN members AS recipient ON recipient.id = messages.recipient_id
        WHERE messages.id = ?
        """,
        (message_id,),
    ).fetchone()


def _cleanup_completed_tasks(db):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat(
        timespec="seconds"
    )
    db.execute(
        """
        DELETE FROM tasks
        WHERE completed = 1 AND completed_at IS NOT NULL AND completed_at <= ?
        """,
        (cutoff,),
    )
    db.commit()


def _error(message, status=400):
    return jsonify({"error": message}), status


def _calendar_parse_value(value, all_day, key):
    if not isinstance(value, str):
        return None, f"{key.replace('_', ' ').capitalize()} is required."
    try:
        if all_day:
            parsed_date = datetime.strptime(value, "%Y-%m-%d").date()
            return parsed_date.isoformat(), None
        parsed_datetime = datetime.fromisoformat(value)
    except ValueError:
        return None, f"Enter a valid {key.replace('_', ' ')}."
    if parsed_datetime.tzinfo is not None or "T" not in value:
        return None, "Timed calendar events must use the household's local time."
    return parsed_datetime.strftime("%Y-%m-%dT%H:%M"), None


def _calendar_values(data, db):
    title, error = _text_value(data, "title", required=True, max_length=120)
    if error:
        return None, error
    location, error = _text_value(data, "location", max_length=200)
    if error:
        return None, error
    created_by = data.get("created_by")
    if isinstance(created_by, bool) or not isinstance(created_by, int) or created_by < 1:
        return None, "Choose a household member who added the event."
    if not _member_exists(db, created_by):
        return None, "Choose a household member that still exists."
    participant_ids = data.get("participant_ids")
    if (
        not isinstance(participant_ids, list)
        or not participant_ids
        or any(
            isinstance(member_id, bool)
            or not isinstance(member_id, int)
            or member_id < 1
            for member_id in participant_ids
        )
    ):
        return None, "Choose at least one household member for this event."
    participant_ids = list(dict.fromkeys(participant_ids))
    for member_id in participant_ids:
        if not _member_exists(db, member_id):
            return None, "Choose household members that still exist."

    all_day = data.get("all_day")
    if not isinstance(all_day, bool):
        return None, "Choose whether the event lasts all day."
    start_at, error = _calendar_parse_value(data.get("start_at"), all_day, "start_at")
    if error:
        return None, error
    end_at, error = _calendar_parse_value(data.get("end_at"), all_day, "end_at")
    if error:
        return None, error
    if all_day:
        valid_range = end_at >= start_at
    else:
        valid_range = end_at > start_at
    if not valid_range:
        return None, "The event end must be after its start."

    reminder_minutes = data.get("reminder_minutes")
    if (
        reminder_minutes is not None
        and (
            isinstance(reminder_minutes, bool)
            or not isinstance(reminder_minutes, int)
            or reminder_minutes not in CALENDAR_REMINDER_OPTIONS
        )
    ):
        return None, "Choose a valid event reminder."

    recurrence_unit = data.get("recurrence_unit")
    recurrence_interval = data.get("recurrence_interval")
    recurrence_until = data.get("recurrence_until") or None
    if recurrence_unit is None:
        if recurrence_interval is not None:
            return None, "A repeat interval requires a repeat frequency."
        recurrence_interval = None
    else:
        if recurrence_unit not in CALENDAR_RECURRENCE_UNITS:
            return None, "Choose a valid repeat frequency."
        if (
            isinstance(recurrence_interval, bool)
            or not isinstance(recurrence_interval, int)
            or not 1 <= recurrence_interval <= MAX_CALENDAR_RECURRENCE_INTERVAL
        ):
            return None, "Repeat interval must be from 1 to 365."
    if recurrence_until is not None:
        if not isinstance(recurrence_until, str):
            return None, "Repeat-until must be a valid date."
        try:
            recurrence_until_date = datetime.strptime(
                recurrence_until, "%Y-%m-%d"
            ).date()
        except ValueError:
            return None, "Repeat-until must be a valid date."
        if recurrence_until_date.isoformat() != recurrence_until:
            return None, "Repeat-until must be a valid date."
        if recurrence_unit is None:
            return None, "A repeat-until date requires a repeating event."
        if recurrence_until < start_at[:10]:
            return None, "Repeat-until cannot be before the event starts."

    return {
        "title": title,
        "location": location or "",
        "created_by": created_by,
        "participant_ids": participant_ids,
        "start_at": start_at,
        "end_at": end_at,
        "all_day": int(all_day),
        "reminder_minutes": reminder_minutes,
        "recurrence_interval": recurrence_interval,
        "recurrence_unit": recurrence_unit,
        "recurrence_until": recurrence_until,
    }, None


def _calendar_add_months(value, months):
    month_index = value.year * 12 + value.month - 1 + months
    year, month = divmod(month_index, 12)
    month += 1
    day = min(value.day, calendar_module.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def _calendar_occurrence_at(start, interval, unit, index):
    offset = interval * index
    if unit == "day":
        return start + timedelta(days=offset)
    if unit == "week":
        return start + timedelta(weeks=offset)
    if unit == "month":
        return _calendar_add_months(start, offset)
    return start.replace(
        year=start.year + offset,
        day=min(
            start.day,
            calendar_module.monthrange(start.year + offset, start.month)[1],
        ),
    )


def _calendar_occurrence_index(start, interval, unit, occurrence):
    if unit == "day":
        difference = (occurrence - start).days
        index = difference // interval if difference >= 0 else -1
    elif unit == "week":
        difference = (occurrence - start).days
        index = difference // (7 * interval) if difference >= 0 else -1
    elif unit == "month":
        difference = (occurrence.year - start.year) * 12 + occurrence.month - start.month
        index = difference // interval if difference >= 0 else -1
    else:
        difference = occurrence.year - start.year
        index = difference // interval if difference >= 0 else -1
    if index < 0 or _calendar_occurrence_at(start, interval, unit, index) != occurrence:
        return None
    return index


def _calendar_occurrences_in_range(event, start_date, end_date):
    all_day = bool(event["all_day"])
    parse = (
        lambda value: datetime.combine(
            datetime.strptime(value, "%Y-%m-%d").date(), datetime.min.time()
        )
        if all_day
        else datetime.strptime(value, "%Y-%m-%dT%H:%M")
    )
    base_start = parse(event["start_at"])
    base_end = parse(event["end_at"])
    range_start = datetime.combine(start_date, datetime.min.time())
    range_end = datetime.combine(end_date, datetime.min.time())
    interval = event["recurrence_interval"]
    unit = event["recurrence_unit"]
    if interval is None or unit is None:
        if base_start < range_end and base_end >= range_start:
            yield base_start
        return

    lower_bound = range_start - (base_end - base_start)
    if unit == "day":
        difference = max(0, (lower_bound.date() - base_start.date()).days)
        index = max(0, difference // interval - 1)
    elif unit == "week":
        difference = max(0, (lower_bound.date() - base_start.date()).days)
        index = max(0, difference // (7 * interval) - 1)
    elif unit == "month":
        difference = max(
            0,
            (lower_bound.year - base_start.year) * 12
            + lower_bound.month
            - base_start.month,
        )
        index = max(0, difference // interval - 1)
    else:
        difference = max(0, lower_bound.year - base_start.year)
        index = max(0, difference // interval - 1)

    until = (
        datetime.strptime(event["recurrence_until"], "%Y-%m-%d").date()
        if event["recurrence_until"]
        else None
    )
    while True:
        occurrence = _calendar_occurrence_at(base_start, interval, unit, index)
        if occurrence >= range_end:
            return
        if until is not None and occurrence.date() > until:
            return
        if occurrence + (base_end - base_start) >= range_start:
            yield occurrence
        index += 1


def _calendar_is_occurrence(event, occurrence_start):
    if event["recurrence_unit"] is None:
        scheduled_start = datetime.strptime(
            event["start_at"],
            "%Y-%m-%d" if event["all_day"] else "%Y-%m-%dT%H:%M",
        )
        return occurrence_start == scheduled_start
    base_start = datetime.strptime(
        event["start_at"],
        "%Y-%m-%d" if event["all_day"] else "%Y-%m-%dT%H:%M",
    )
    index = _calendar_occurrence_index(
        base_start,
        event["recurrence_interval"],
        event["recurrence_unit"],
        occurrence_start,
    )
    if index is None:
        return False
    if event["recurrence_until"]:
        until = datetime.strptime(event["recurrence_until"], "%Y-%m-%d").date()
        return occurrence_start.date() <= until
    return True


def _save_calendar_override(
    db, event_id, occurrence_start_at, values, cancelled=False
):
    db.execute(
        """
        INSERT INTO calendar_event_overrides
            (event_id, occurrence_start_at, cancelled, title, location, created_by,
             start_at, end_at, all_day, reminder_minutes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(event_id, occurrence_start_at) DO UPDATE SET
            cancelled = excluded.cancelled,
            title = excluded.title,
            location = excluded.location,
            created_by = excluded.created_by,
            start_at = excluded.start_at,
            end_at = excluded.end_at,
            all_day = excluded.all_day,
            reminder_minutes = excluded.reminder_minutes
        """,
        (
            event_id,
            occurrence_start_at,
            int(cancelled),
            values["title"],
            values["location"],
            values["created_by"],
            values["start_at"],
            values["end_at"],
            values["all_day"],
            values["reminder_minutes"],
        ),
    )
    db.execute(
        """
        DELETE FROM calendar_override_members
        WHERE event_id = ? AND occurrence_start_at = ?
        """,
        (event_id, occurrence_start_at),
    )
    member_ids = values.get("participant_ids")
    if member_ids is None:
        member_ids = _calendar_member_ids(db, event_id)
    db.executemany(
        """
        INSERT INTO calendar_override_members
            (event_id, occurrence_start_at, member_id)
        VALUES (?, ?, ?)
        """,
        [
            (event_id, occurrence_start_at, member_id)
            for member_id in member_ids
        ],
    )


def _remap_calendar_overrides(db, event, values):
    overrides = db.execute(
        "SELECT * FROM calendar_event_overrides WHERE event_id = ?",
        (event["id"],),
    ).fetchall()
    if not overrides:
        return
    old_all_day = bool(event["all_day"])
    new_all_day = bool(values["all_day"])
    old_start = datetime.strptime(
        event["start_at"], "%Y-%m-%d" if old_all_day else "%Y-%m-%dT%H:%M"
    )
    new_start = datetime.strptime(
        values["start_at"], "%Y-%m-%d" if new_all_day else "%Y-%m-%dT%H:%M"
    )
    old_interval = event["recurrence_interval"]
    old_unit = event["recurrence_unit"]
    new_interval = values["recurrence_interval"]
    new_unit = values["recurrence_unit"]
    remapped = []
    for row in overrides:
        override = dict(row)
        old_occurrence = datetime.strptime(
            override["occurrence_start_at"],
            "%Y-%m-%d" if old_all_day else "%Y-%m-%dT%H:%M",
        )
        if old_unit is None:
            index = 0 if old_occurrence == old_start else None
        else:
            index = _calendar_occurrence_index(
                old_start, old_interval, old_unit, old_occurrence
            )
        if index is None or (new_unit is None and index > 0):
            continue
        if new_unit is None:
            new_occurrence = new_start
        else:
            new_occurrence = _calendar_occurrence_at(
                new_start, new_interval, new_unit, index
            )
            if (
                values["recurrence_until"]
                and new_occurrence.date().isoformat() > values["recurrence_until"]
            ):
                continue
        delta = new_occurrence - old_occurrence
        old_override_all_day = bool(override["all_day"])
        override_start = datetime.strptime(
            override["start_at"],
            "%Y-%m-%d" if old_override_all_day else "%Y-%m-%dT%H:%M",
        ) + delta
        override_end = datetime.strptime(
            override["end_at"],
            "%Y-%m-%d" if old_override_all_day else "%Y-%m-%dT%H:%M",
        ) + delta
        member_ids = _calendar_member_ids(
            db, event["id"], override["occurrence_start_at"]
        )
        override.update(
            {
                "occurrence_start_at": _calendar_value_text(
                    new_occurrence, new_all_day
                ),
                "start_at": _calendar_value_text(override_start, new_all_day),
                "end_at": _calendar_value_text(override_end, new_all_day),
                "all_day": int(new_all_day),
                "participant_ids": member_ids,
            }
        )
        remapped.append(override)
    db.execute(
        "DELETE FROM calendar_event_overrides WHERE event_id = ?",
        (event["id"],),
    )
    for override in remapped:
        _save_calendar_override(
            db,
            event["id"],
            override["occurrence_start_at"],
            override,
            cancelled=bool(override["cancelled"]),
        )


def _calendar_value_text(value, all_day):
    return value.strftime("%Y-%m-%d" if all_day else "%Y-%m-%dT%H:%M")


def _calendar_member_ids(db, event_id, occurrence_start_at=None):
    if occurrence_start_at is None:
        rows = db.execute(
            "SELECT member_id FROM calendar_event_members WHERE event_id = ?",
            (event_id,),
        ).fetchall()
    else:
        rows = db.execute(
            """
            SELECT member_id FROM calendar_override_members
            WHERE event_id = ? AND occurrence_start_at = ?
            """,
            (event_id, occurrence_start_at),
        ).fetchall()
    return [row["member_id"] for row in rows]


def _calendar_events_in_range(db, start_date, end_date):
    rows = db.execute(
        """
        SELECT e.*, creator.name AS created_by_name
        FROM calendar_events AS e
        JOIN members AS creator ON creator.id = e.created_by
        ORDER BY e.start_at, e.id
        """
    ).fetchall()
    members = {
        row["id"]: row["name"]
        for row in db.execute("SELECT id, name FROM members").fetchall()
    }
    results = []
    for row in rows:
        event = dict(row)
        event_id = event["id"]
        base_members = _calendar_member_ids(db, event_id)
        overrides = {
            override["occurrence_start_at"]: dict(override)
            for override in db.execute(
                """
                SELECT * FROM calendar_event_overrides
                WHERE event_id = ?
                """,
                (event_id,),
            ).fetchall()
        }
        added_overrides = set()

        def append_occurrence(scheduled_start, override=None):
            key = _calendar_value_text(scheduled_start, bool(event["all_day"]))
            added_overrides.add(key)
            if override is not None and override["cancelled"]:
                return
            occurrence = event.copy()
            if override is not None:
                occurrence.update(override)
                occurrence["is_override"] = True
                occurrence_members = _calendar_member_ids(db, event_id, key)
            else:
                occurrence["is_override"] = False
                occurrence_members = base_members
                offset = scheduled_start - base_start
                value_format = (
                    "%Y-%m-%d"
                    if event["all_day"]
                    else "%Y-%m-%dT%H:%M"
                )
                occurrence["start_at"] = _calendar_value_text(
                    datetime.strptime(event["start_at"], value_format) + offset,
                    bool(event["all_day"]),
                )
                occurrence["end_at"] = _calendar_value_text(
                    datetime.strptime(event["end_at"], value_format) + offset,
                    bool(event["all_day"]),
                )
            occurrence["occurrence_start_at"] = key
            occurrence["participant_ids"] = occurrence_members
            occurrence["participants"] = [
                members[member_id]
                for member_id in occurrence_members
                if member_id in members
            ]
            occurrence["created_by_name"] = members.get(
                occurrence["created_by"], ""
            )
            effective_start = datetime.strptime(
                occurrence["start_at"],
                "%Y-%m-%d" if occurrence["all_day"] else "%Y-%m-%dT%H:%M",
            )
            effective_end = datetime.strptime(
                occurrence["end_at"],
                "%Y-%m-%d" if occurrence["all_day"] else "%Y-%m-%dT%H:%M",
            )
            if effective_start < datetime.combine(
                end_date, datetime.min.time()
            ) and effective_end >= datetime.combine(
                start_date, datetime.min.time()
            ):
                results.append(occurrence)

        base_start = datetime.strptime(
            event["start_at"],
            "%Y-%m-%d" if event["all_day"] else "%Y-%m-%dT%H:%M",
        )
        for scheduled_start in _calendar_occurrences_in_range(
            event, start_date, end_date
        ):
            key = _calendar_value_text(scheduled_start, bool(event["all_day"]))
            append_occurrence(scheduled_start, overrides.get(key))

        if event["recurrence_unit"]:
            for key, override in overrides.items():
                if key in added_overrides or override["cancelled"]:
                    continue
                scheduled_start = datetime.strptime(
                    key,
                    "%Y-%m-%d" if event["all_day"] else "%Y-%m-%dT%H:%M",
                )
                if _calendar_occurrence_index(
                    base_start,
                    event["recurrence_interval"],
                    event["recurrence_unit"],
                    scheduled_start,
                ) is not None:
                    append_occurrence(scheduled_start, override)

    results.sort(key=lambda occurrence: (occurrence["start_at"], occurrence["id"]))
    return results


app = create_app()


if __name__ == "__main__":
    app.run(
        host=os.environ.get("TASK_PLANNER_HOST", "127.0.0.1"),
        port=int(os.environ.get("TASK_PLANNER_PORT", "5000")),
        debug=False,
    )
