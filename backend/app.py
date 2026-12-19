import os
import getpass

from flask import Flask, jsonify, send_from_directory
from flask_jwt_extended import JWTManager  # noqa: F401  (re-exported via extensions)
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from config import Config, TestingConfig
from extensions import db, migrate, bcrypt, jwt, cors, mail, limiter

FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))


def create_app(config_object=None):
    app = Flask(__name__)
    app.config.from_object(config_object or Config)

    # --- extensions ---
    db.init_app(app)
    migrate.init_app(app, db)
    bcrypt.init_app(app)
    jwt.init_app(app)
    mail.init_app(app)
    limiter.init_app(app)
    cors.init_app(
        app,
        resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}},
        supports_credentials=True,
    )

    # Import models so SQLAlchemy metadata is registered before create_all/migrate.
    with app.app_context():
        import models  # noqa: F401

        # For local/dev convenience, auto-create tables when they don't exist.
        # This makes first-run setup work even if migrations weren't run yet.
        # Production should still use `flask db upgrade`.
        if not app.config.get("TESTING") and app.config.get("ENV") != "production":
            try:
                db.create_all()
            except Exception:
                app.logger.exception("Could not auto-create database tables at startup")

    register_blueprints(app)
    register_error_handlers(app)
    register_cli(app)

    @app.get("/api/health")
    def health():
        return jsonify({"success": True, "message": "Smart Complaint Management API is running"})

    # Local-disk image serving (skipped entirely when Cloudinary is configured).
    @app.get("/uploads/<path:subpath>")
    def uploaded_file(subpath):
        return send_from_directory(app.config["UPLOAD_FOLDER"], subpath)

    # Convenience for local dev: serve the static frontend from the same origin
    # as the API (http://localhost:5000). This avoids CORS/origin mismatches and
    # makes the "open the app" flow simpler.
    @app.get("/")
    def frontend_index():
        return send_from_directory(FRONTEND_DIR, "index.html")

    @app.get("/<path:page>")
    def frontend_page(page):
        # Don't shadow API or upload routes.
        if page.startswith("api/") or page.startswith("uploads/"):
            return jsonify({"success": False, "message": "Resource not found"}), 404

        # Serve existing static frontend files (html/css/js/images).
        candidate = os.path.join(FRONTEND_DIR, page)
        if os.path.isfile(candidate):
            return send_from_directory(FRONTEND_DIR, page)

        # Friendly fallback for extension-less page requests like /login
        html_candidate = os.path.join(FRONTEND_DIR, f"{page}.html")
        if os.path.isfile(html_candidate):
            return send_from_directory(FRONTEND_DIR, f"{page}.html")

        return jsonify({"success": False, "message": "Resource not found"}), 404

    return app


def register_blueprints(app):
    from routes.auth import auth_bp
    from routes.complaints import complaints_bp
    from routes.citizen import citizen_bp
    from routes.admin import admin_bp
    from routes.department import department_bp
    from routes.ai import ai_bp
    from routes.notifications import notifications_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(complaints_bp)
    app.register_blueprint(citizen_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(department_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(notifications_bp)


def register_error_handlers(app):
    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"success": False, "message": "Resource not found"}), 404

    @app.errorhandler(403)
    def forbidden(e):
        return jsonify({"success": False, "message": "Forbidden"}), 403

    @app.errorhandler(400)
    def bad_request(e):
        return jsonify({"success": False, "message": "Bad request"}), 400

    @app.errorhandler(413)
    def too_large(e):
        return jsonify({"success": False, "message": "Uploaded file is too large"}), 413

    @app.errorhandler(OperationalError)
    def db_unavailable(e):
        app.logger.exception("Database connection/query error")
        db_uri = app.config.get("SQLALCHEMY_DATABASE_URI", "")
        if db_uri.startswith("sqlite"):
            msg = "Database is unavailable. Run the backend setup/migrations and try again."
        else:
            msg = (
                "Database connection failed. Check DATABASE_URL (Neon/Postgres credentials/host) "
                "or remove the placeholder to use local SQLite for development."
            )
        return jsonify({"success": False, "message": msg}), 503

    @app.errorhandler(SQLAlchemyError)
    def db_error(e):
        app.logger.exception("Database error")
        return jsonify({"success": False, "message": "A database error occurred. Please try again."}), 500

    @app.errorhandler(500)
    def server_error(e):
        app.logger.exception("Unhandled server error")
        return jsonify({"success": False, "message": "Internal server error"}), 500

    @jwt.unauthorized_loader
    def unauthorized_callback(reason):
        return jsonify({"success": False, "message": "Authentication required"}), 401

    @jwt.invalid_token_loader
    def invalid_token_callback(reason):
        return jsonify({"success": False, "message": "Invalid or expired token"}), 401

    @jwt.expired_token_loader
    def expired_token_callback(jwt_header, jwt_payload):
        return jsonify({"success": False, "message": "Session expired, please log in again"}), 401


def register_cli(app):
    @app.cli.command("seed-departments")
    def seed_departments():
        """Create the default civic departments if they don't exist yet."""
        from models import Department, DEFAULT_DEPARTMENTS

        created = 0
        for name, description in DEFAULT_DEPARTMENTS:
            if not Department.query.filter_by(department_name=name).first():
                db.session.add(Department(department_name=name, description=description))
                created += 1
        db.session.commit()
        print(f"Seeded {created} new department(s).")

    @app.cli.command("seed-sla")
    def seed_sla():
        """Seed default SLA targets (hours) by priority for every category."""
        from models import SLAConfiguration, CATEGORIES

        created = 0
        for category in CATEGORIES:
            for priority, hours in app.config["DEFAULT_SLA_HOURS"].items():
                if not SLAConfiguration.query.filter_by(category=category, priority=priority).first():
                    db.session.add(
                        SLAConfiguration(category=category, priority=priority, resolution_hours=hours)
                    )
                    created += 1
        db.session.commit()
        print(f"Seeded {created} new SLA configuration row(s).")

    @app.cli.command("create-admin")
    def create_admin():
        """
        Interactive, controlled admin creation -- deliberately NOT an HTTP
        endpoint and NOT a hardcoded password, per the project's security
        requirements. Run this once from a trusted machine/shell:

            flask --app app.py create-admin
        """
        from models import User, ROLE_ADMIN

        email = input("Admin email: ").strip().lower()
        if User.query.filter_by(email=email).first():
            print("A user with this email already exists.")
            return
        full_name = input("Admin full name: ").strip()
        password = getpass.getpass("Admin password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("Passwords do not match. Aborted.")
            return
        if len(password) < 8:
            print("Password must be at least 8 characters. Aborted.")
            return

        admin = User(full_name=full_name, email=email, role=ROLE_ADMIN)
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        print(f"Administrator account created for {email}.")


app = create_app(TestingConfig if os.environ.get("FLASK_TESTING") == "1" else None)

if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"], port=int(os.environ.get("PORT", 5000)))
