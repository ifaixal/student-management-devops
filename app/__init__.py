"""Student Management System: students, courses and attendance."""
import hmac
import logging
import os
import secrets
import sqlite3
import tempfile
from datetime import date

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)

SCHEMA = """
CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    credit_hours INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY,
    roll_no TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    course_id INTEGER NOT NULL REFERENCES courses(id)
);
CREATE TABLE IF NOT EXISTS attendance (
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Present', 'Absent')),
    PRIMARY KEY (student_id, day)
);
"""


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        DATABASE=os.environ.get(
            "DATABASE_PATH", os.path.join(tempfile.gettempdir(), "students.db")),
        SEED_DEMO_DATA=os.environ.get("SEED_DEMO_DATA", "true").lower() == "true",
        APP_VERSION=os.environ.get("APP_VERSION", "1.1.0"),
        GIT_SHA=os.environ.get("GIT_SHA", "local"),
        BUILT_BY=os.environ.get("BUILT_BY", "local"),
        SESSION_COOKIE_SAMESITE="Lax",
    )
    app.config.update(config or {})
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))

    def connect():
        conn = sqlite3.connect(app.config["DATABASE"], timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def db():
        if "db" not in g:
            g.db = connect()
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    setup = connect()
    setup.executescript(SCHEMA)
    if app.config["SEED_DEMO_DATA"] and not setup.execute(
            "SELECT 1 FROM courses").fetchone():
        setup.executemany(
            "INSERT INTO courses (code, title, credit_hours) VALUES (?, ?, ?)",
            [("CC-401", "Cloud Computing", 3), ("SE-402", "Software Re-Engineering", 3)])
        setup.executemany(
            "INSERT INTO students (roll_no, name, course_id) VALUES (?, ?, ?)",
            [("DEMO-01", "Demo Student One", 1), ("DEMO-02", "Demo Student Two", 1),
             ("DEMO-03", "Demo Student Three", 2)])
    setup.commit()
    setup.close()

    def csrf_token():
        return session.setdefault("csrf", secrets.token_hex(16))

    @app.context_processor
    def shared_values():
        return {"csrf_token": csrf_token, "app_version": app.config["APP_VERSION"],
                "git_sha": app.config["GIT_SHA"][:7],
                "built_by": app.config["BUILT_BY"]}

    @app.before_request
    def check_csrf():
        if request.method == "POST":
            sent = request.form.get("csrf", "")
            if not hmac.compare_digest(sent.encode(), session.get("csrf", "").encode()) or not sent:
                abort(400, "The form expired. Go back, reload the page and try again.")

    def field(name, limit=80):
        return request.form.get(name, "").strip()[:limit]

    # ---------------------------------------------------------------- dashboard
    @app.get("/")
    def dashboard():
        row = db().execute(
            """SELECT (SELECT COUNT(*) FROM students) AS students,
                      (SELECT COUNT(*) FROM courses) AS courses,
                      (SELECT COUNT(*) FROM attendance WHERE day = ?) AS marked,
                      (SELECT COUNT(*) FROM attendance
                        WHERE day = ? AND status = 'Present') AS present""",
            (date.today().isoformat(),) * 2).fetchone()
        return render_template("dashboard.html", totals=row)

    # ----------------------------------------------------------------- students
    @app.get("/students")
    def students():
        query = request.args.get("q", "").strip()[:80]
        rows = db().execute(
            """SELECT s.*, c.code AS course FROM students s
               JOIN courses c ON c.id = s.course_id
               WHERE instr(lower(s.name), lower(?)) OR instr(lower(s.roll_no), lower(?))
               ORDER BY s.roll_no""", (query, query)).fetchall()
        courses = db().execute("SELECT * FROM courses ORDER BY code").fetchall()
        return render_template("students.html", students=rows, courses=courses, query=query)

    @app.post("/students")
    def add_student():
        roll_no, name, course_id = field("roll_no", 20), field("name"), field("course_id")
        if not (roll_no and name and course_id):
            flash("Roll number, name and course are all required.", "error")
        else:
            try:
                db().execute(
                    "INSERT INTO students (roll_no, name, course_id) VALUES (?, ?, ?)",
                    (roll_no, name, course_id))
                db().commit()
                app.logger.info("student added")
                flash("Student added.", "ok")
            except sqlite3.IntegrityError:
                flash("That roll number already exists, or the course does not.", "error")
        return redirect(url_for("students"))

    @app.post("/students/<int:student_id>/delete")
    def delete_student(student_id):
        db().execute("DELETE FROM students WHERE id = ?", (student_id,))
        db().commit()
        flash("Student deleted.", "ok")
        return redirect(url_for("students"))

    # ------------------------------------------------------------------ courses
    @app.get("/courses")
    def courses():
        rows = db().execute(
            """SELECT c.*, COUNT(s.id) AS enrolled FROM courses c
               LEFT JOIN students s ON s.course_id = c.id
               GROUP BY c.id ORDER BY c.code""").fetchall()
        return render_template("courses.html", courses=rows)

    @app.post("/courses")
    def add_course():
        code, title, hours = field("code", 20), field("title"), field("credit_hours", 2)
        if not (code and title and hours.isdecimal() and 1 <= int(hours) <= 6):
            flash("Enter a code, a title and 1 to 6 credit hours.", "error")
        else:
            try:
                db().execute(
                    "INSERT INTO courses (code, title, credit_hours) VALUES (?, ?, ?)",
                    (code, title, int(hours)))
                db().commit()
                flash("Course added.", "ok")
            except sqlite3.IntegrityError:
                flash("That course code already exists.", "error")
        return redirect(url_for("courses"))

    # --------------------------------------------------------------- attendance
    @app.get("/attendance")
    def attendance():
        try:
            day = date.fromisoformat(request.args.get("day", "")).isoformat()
        except ValueError:
            day = date.today().isoformat()
        rows = db().execute(
            """SELECT s.id, s.roll_no, s.name, a.status FROM students s
               LEFT JOIN attendance a ON a.student_id = s.id AND a.day = ?
               ORDER BY s.roll_no""", (day,)).fetchall()
        return render_template("attendance.html", day=day, students=rows)

    @app.post("/attendance")
    def mark_attendance():
        try:
            day = date.fromisoformat(field("day", 10)).isoformat()
        except ValueError:
            abort(400, "Invalid date.")
        for row in db().execute("SELECT id FROM students").fetchall():
            status = request.form.get(f"status_{row['id']}")
            if status in ("Present", "Absent"):
                db().execute("INSERT OR REPLACE INTO attendance VALUES (?, ?, ?)",
                             (row["id"], day, status))
        db().commit()
        flash("Attendance saved.", "ok")
        return redirect(url_for("attendance", day=day))

    # --------------------------------------------- used by the CI/CD pipelines
    @app.get("/health")
    def health():
        db().execute("SELECT 1 FROM students LIMIT 1")
        return jsonify(status="healthy", version=app.config["APP_VERSION"],
                       commit=app.config["GIT_SHA"], built_by=app.config["BUILT_BY"])

    return app
