import logging
import os
import secrets
import string
import time
from urllib.parse import urlparse

from flask import Flask, Response, g, jsonify, redirect, request
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from src.logging_config import configure_logging
from src.metrics import REDIRECT_COUNT, REQUEST_COUNT, REQUEST_LATENCY
from src.models import ShortURL, db

logger = logging.getLogger(__name__)

CODE_ALPHABET = string.ascii_letters + string.digits
DEFAULT_CODE_LENGTH = 7


def _generate_short_code(length: int = DEFAULT_CODE_LENGTH) -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(length))


def _is_valid_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def create_app(test_config: dict | None = None) -> Flask:
    """Application factory for the URL shortener service."""
    app = Flask(__name__)

    configure_logging(os.environ.get("LOG_LEVEL", "INFO"))

    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
        "DATABASE_URL", "sqlite:///local.db"
    )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    with app.app_context():
        try:
            db.create_all()
        except IntegrityError:
            # Two Gunicorn workers may race on first boot to create tables.
            db.session.rollback()

    @app.before_request
    def start_timer() -> None:
        g.start_time = time.perf_counter()

    @app.after_request
    def record_metrics_and_log(response: Response) -> Response:
        duration = time.perf_counter() - getattr(g, "start_time", time.perf_counter())
        # Use the Flask route template (not raw path params) to keep Prometheus cardinality bounded.
        endpoint = request.url_rule.rule if request.url_rule else "unmatched"
        status = str(response.status_code)

        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=endpoint,
            status=status,
        ).inc()
        REQUEST_LATENCY.labels(
            method=request.method,
            endpoint=endpoint,
            status=status,
        ).observe(duration)

        logger.info(
            "request completed",
            extra={
                "method": request.method,
                "endpoint": endpoint,
                "status": response.status_code,
                "duration_ms": round(duration * 1000, 2),
            },
        )
        return response

    @app.route("/health", methods=["GET"])
    def health():
        try:
            db.session.execute(text("SELECT 1"))
            return jsonify({"status": "ok", "database": "up"}), 200
        except Exception:
            logger.exception("healthcheck database query failed")
            return jsonify({"status": "unhealthy", "database": "down"}), 503

    @app.route("/metrics", methods=["GET"])
    def metrics():
        return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

    @app.route("/api/v1/urls", methods=["POST"])
    def create_short_url():
        payload = request.get_json(silent=True) or {}
        original_url = (payload.get("url") or "").strip()

        if not _is_valid_url(original_url):
            return jsonify({"error": "Invalid or missing 'url' (must be http/https)"}), 400

        custom_code = (payload.get("custom_code") or "").strip()
        if custom_code:
            if not custom_code.isalnum() or len(custom_code) > 16:
                return jsonify({"error": "custom_code must be alphanumeric (max 16 chars)"}), 400
            if ShortURL.query.filter_by(short_code=custom_code).first():
                return jsonify({"error": "custom_code already exists"}), 409
            short_code = custom_code
        else:
            short_code = _generate_short_code()
            while ShortURL.query.filter_by(short_code=short_code).first():
                short_code = _generate_short_code()

        entry = ShortURL(short_code=short_code, original_url=original_url)
        db.session.add(entry)
        db.session.commit()

        data = entry.to_dict()
        data["short_url"] = f"{request.host_url.rstrip('/')}/{short_code}"
        return jsonify(data), 201

    @app.route("/api/v1/urls/<short_code>", methods=["GET"])
    def get_short_url_stats(short_code: str):
        entry = ShortURL.query.filter_by(short_code=short_code).first()
        if not entry:
            return jsonify({"error": "Short URL not found"}), 404
        return jsonify(entry.to_dict()), 200

    @app.route("/<short_code>", methods=["GET"])
    def redirect_short_url(short_code: str):
        entry = ShortURL.query.filter_by(short_code=short_code).first()
        if not entry:
            return jsonify({"error": "Short URL not found"}), 404

        entry.clicks += 1
        db.session.commit()
        REDIRECT_COUNT.inc()
        # Each visit must reach the app to update the link's click count.
        response = redirect(entry.original_url, code=302)
        response.cache_control.no_store = True
        return response

    return app


if __name__ == "__main__":
    application = create_app()
    host = os.environ.get("APP_HOST", "127.0.0.1")
    port = int(os.environ.get("APP_PORT", "5000"))
    application.run(host=host, port=port)
