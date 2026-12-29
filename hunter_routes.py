# ============================================================
# CYBER SHATS — SHATS HUNTER (desktop dastur) hisob ulash API'si
# ============================================================
# Bu yerda FAQAT: token bilan kirish, profil/sertifikat/obuna holatini
# ko'rsatish va tashqi sertifikat arizasini qabul qilish bor. Hech qanday
# yangi huquq yoki hujum vositasi ochilmaydi — bu faqat ma'lumot almashish.
import secrets

from flask import Blueprint, jsonify, request
from werkzeug.security import check_password_hash

import certificates as cert_mod
from db import execute, log_action, query_all, query_one
from security import check_brute_force, clear_failed_logins, record_failed_login

hunter_bp = Blueprint("hunter_bp", __name__, url_prefix="/api/hunter")

_MAX_TEXT = 300


def _client_ip() -> str:
    return request.headers.get("X-Forwarded-For", request.remote_addr or "0.0.0.0").split(",")[0].strip()


def _err(message, code=400):
    return jsonify({"error": message}), code


def _auth_user():
    token = request.headers.get("X-Cyber-Token", "").strip()
    if not token or len(token) > 300:
        return None
    row = query_one(
        "SELECT u.* FROM hunter_tokens t JOIN users u ON u.id = t.user_id WHERE t.token=?",
        (token,),
    )
    if row:
        execute("UPDATE hunter_tokens SET last_used_at=datetime('now') WHERE token=?", (token,))
    return row


@hunter_bp.route("/login", methods=["POST"])
def hunter_login():
    body = request.get_json(silent=True) or {}
    email = str(body.get("username") or body.get("email") or "").strip().lower()[:_MAX_TEXT]
    password = str(body.get("password") or "")
    ip = _client_ip()

    if not email or not password:
        return _err("Email va parol kerak.")
    blocked, msg = check_brute_force(email, ip)
    if blocked:
        return _err(msg, 429)

    user = query_one("SELECT * FROM users WHERE email=?", (email,))
    if not user or not check_password_hash(user["password_hash"], password):
        record_failed_login(email, ip)
        return _err("Email yoki parol noto'g'ri.", 401)
    if user["is_blocked"]:
        return _err("Hisob administrator tomonidan bloklangan.", 403)

    clear_failed_logins(user["id"])
    token = secrets.token_urlsafe(32)
    execute("INSERT INTO hunter_tokens (user_id, token) VALUES (?,?)", (user["id"], token))
    log_action(user["id"], "hunter_login", ip=ip)
    return jsonify({"token": token, "user": {"username": user["ism"], "email": user["email"]}})


@hunter_bp.route("/logout", methods=["POST"])
def hunter_logout():
    token = request.headers.get("X-Cyber-Token", "").strip()
    if token:
        execute("DELETE FROM hunter_tokens WHERE token=?", (token,))
    return jsonify({"ok": True})


@hunter_bp.route("/me")
def hunter_me():
    user = _auth_user()
    if not user:
        return _err("Avtorizatsiya talab qilinadi.", 401)

    certs = query_all(
        "SELECT c.cert_code, c.issued_at, co.title AS course_title "
        "FROM certificates c JOIN courses co ON co.id = c.course_id "
        "WHERE c.user_id=? ORDER BY c.id DESC",
        (user["id"],),
    )
    applications = cert_mod.get_user_applications(user["id"])
    external = query_all(
        "SELECT issuer, cert_number, status, created_at FROM hunter_external_certs "
        "WHERE user_id=? ORDER BY id DESC",
        (user["id"],),
    )
    sub = query_one(
        "SELECT status, valid_until FROM hunter_subscriptions WHERE user_id=?", (user["id"],)
    ) or {"status": "none", "valid_until": None}

    return jsonify({
        "username": user["ism"],
        "email": user["email"],
        "custom_id": user.get("custom_id"),
        "certificates": certs,
        "applications": applications,
        "external_certificates": external,
        "subscription": sub,
    })


@hunter_bp.route("/certificate/external", methods=["POST"])
def hunter_external_cert():
    user = _auth_user()
    if not user:
        return _err("Avtorizatsiya talab qilinadi.", 401)

    body = request.get_json(silent=True) or {}
    issuer = str(body.get("issuer") or "").strip()[:_MAX_TEXT]
    cert_number = str(body.get("cert_number") or "").strip()[:_MAX_TEXT]
    note = str(body.get("note") or "").strip()[:_MAX_TEXT * 2]
    if not issuer or not cert_number:
        return _err("Sertifikat beruvchi tashkilot va raqamini kiriting.")

    pending = query_one(
        "SELECT id FROM hunter_external_certs WHERE user_id=? AND issuer=? AND cert_number=? AND status='pending'",
        (user["id"], issuer, cert_number),
    )
    if pending:
        return _err("Bu sertifikat uchun ariza allaqachon ko'rib chiqilmoqda.")

    execute(
        "INSERT INTO hunter_external_certs (user_id, issuer, cert_number, note) VALUES (?,?,?,?)",
        (user["id"], issuer, cert_number, note),
    )
    log_action(user["id"], "hunter_external_cert_requested", details=f"{issuer}:{cert_number}")
    return jsonify({"ok": True, "message": "Ariza yuborildi. Admin ko'rib chiqqandan so'ng profilingizda ko'rinadi."})
