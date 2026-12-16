from functools import wraps
from flask import (
    Flask,
    request,
    jsonify,
    session,
    send_from_directory,
    redirect,
)
from werkzeug.security import generate_password_hash, check_password_hash
from pathlib import Path
from datetime import datetime, timedelta
import lmdb
import json
import os
import re
import uuid
import secrets
import csv
import io

from ml_pipeline import FoodSafetyPipeline


app = Flask(__name__)


# -----------------------------------
# Project paths
# -----------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_DIR = BASE_DIR / "data" / "users.lmdb"
DATABASE_DIR.mkdir(parents=True, exist_ok=True)


# -----------------------------------
# Flask configuration
# -----------------------------------
app.secret_key = os.environ.get("NUTRIGUARD_SECRET_KEY") or secrets.token_hex(32)
if not os.environ.get("NUTRIGUARD_SECRET_KEY"):
    app.logger.warning("NUTRIGUARD_SECRET_KEY is unset; sessions will reset when the process restarts.")
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = False
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=7)


# -----------------------------------
# Initialize LMDB & ML Pipeline
# -----------------------------------
db = lmdb.open(
    str(DATABASE_DIR),
    map_size=100 * 1024 * 1024,
    max_dbs=1,
)

pipeline = FoodSafetyPipeline(BASE_DIR)


# -----------------------------------
# Helper functions
# -----------------------------------
def get_user(email: str):
    if not email:
        return None
    key = ("user:" + email.strip().lower()).encode("utf-8")
    with db.begin() as txn:
        raw = txn.get(key)
    if raw is None:
        return None
    return json.loads(raw.decode("utf-8"))


def save_user(user_obj: dict, old_email: str = None):
    email = user_obj["email"].strip().lower()
    new_key = ("user:" + email).encode("utf-8")
    with db.begin(write=True) as txn:
        if old_email and old_email.strip().lower() != email:
            old_key = ("user:" + old_email.strip().lower()).encode("utf-8")
            txn.delete(old_key)
        txn.put(new_key, json.dumps(user_obj).encode("utf-8"))


def save_prediction_record(user_email: str, record: dict):
    rec_id = record.get("id") or f"PRD-{uuid.uuid4().hex[:8].upper()}"
    record["id"] = rec_id
    record["user_email"] = user_email
    record.setdefault("created_at", datetime.utcnow().isoformat() + "Z")
    key = f"pred:{user_email}:{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}:{rec_id}".encode("utf-8")
    with db.begin(write=True) as txn:
        txn.put(key, json.dumps(record).encode("utf-8"))
    return record


def get_user_predictions(user_email: str):
    prefix = f"pred:{user_email}:".encode("utf-8")
    items = []
    with db.begin() as txn:
        cursor = txn.cursor()
        if cursor.set_range(prefix):
            for k, v in cursor:
                if not k.startswith(prefix):
                    break
                try:
                    items.append(json.loads(v.decode("utf-8")))
                except Exception:
                    pass
    items.reverse()
    return items


def get_all_predictions():
    prefix = b"pred:"
    items = []
    with db.begin() as txn:
        cursor = txn.cursor()
        if cursor.set_range(prefix):
            for k, v in cursor:
                if not k.startswith(prefix):
                    break
                try:
                    items.append(json.loads(v.decode("utf-8")))
                except Exception:
                    pass
    return items


def get_all_users():
    prefix = b"user:"
    users = []
    with db.begin() as txn:
        cursor = txn.cursor()
        if cursor.set_range(prefix):
            for k, v in cursor:
                if not k.startswith(prefix):
                    break
                try:
                    u = json.loads(v.decode("utf-8"))
                    u.pop("password_hash", None)
                    users.append(u)
                except Exception:
                    pass
    return users


# -----------------------------------
# Auth Decorators
# -----------------------------------
def login_required(function):
    @wraps(function)
    def decorated_function(*args, **kwargs):
        current_user = session.get("user")
        if not current_user:
            return jsonify({"success": False, "message": "Please log in first."}), 401
        user = get_user(current_user.get("email", ""))
        if not user:
            session.clear()
            return jsonify({"success": False, "message": "Account not found."}), 401
        if user.get("active") is False:
            session.clear()
            return jsonify({"success": False, "message": "Account is suspended."}), 403
        return function(*args, **kwargs)
    return decorated_function


def admin_required(function):
    @wraps(function)
    def decorated_function(*args, **kwargs):
        current_user = session.get("user")
        if not current_user:
            return jsonify({"success": False, "message": "Please log in first."}), 401
        email = current_user.get("email", "")
        user = get_user(email)
        if not user or user.get("role") != "admin":
            return jsonify({"success": False, "message": "Admin access required."}), 403
        return function(*args, **kwargs)
    return decorated_function


# -----------------------------------
# Serve Pages & Protect Routes
# -----------------------------------
@app.route("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/<path:filename>")
def frontend_files(filename):
    current_user = session.get("user")

    if filename.startswith("user/"):
        if not current_user:
            return redirect("/authentication/login.html")
        user = get_user(current_user.get("email", ""))
        if not user:
            session.clear()
            return redirect("/authentication/login.html")

    if filename.startswith("admin/"):
        if not current_user:
            return redirect("/authentication/login.html")
        user = get_user(current_user.get("email", ""))
        if not user:
            session.clear()
            return redirect("/authentication/login.html")
        if user.get("role") != "admin":
            return redirect("/user/dashboard.html")

    return send_from_directory(BASE_DIR, filename)


# -----------------------------------
# Authentication & Profile APIs
# -----------------------------------
@app.route("/api/auth/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    fullname = str(data.get("fullname", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = data.get("password", "")

    if not fullname or len(fullname) < 2:
        return jsonify({"success": False, "message": "Enter a valid full name."}), 400
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return jsonify({"success": False, "message": "Enter a valid email address."}), 400
    if not isinstance(password, str) or len(password) < 8:
        return jsonify({"success": False, "message": "Password must contain at least 8 characters."}), 400

    user = {
        "fullname": fullname,
        "email": email,
        "password_hash": generate_password_hash(password),
        "role": "user",
        "designation": "QA Analyst",
        "phone": "",
        "organization": "",
        "department": "",
        "bio": "",
        "active": True,
        "preferences": {"highRiskAlert": True, "autoSaveLmdb": True},
    }

    key = ("user:" + email).encode("utf-8")
    with db.begin(write=True) as txn:
        if txn.get(key) is not None:
            return jsonify({"success": False, "message": "An account with this email already exists."}), 409
        txn.put(key, json.dumps(user).encode("utf-8"))

    return jsonify({"success": True, "message": "Account created successfully. You can now sign in."}), 201


@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = data.get("password", "")
    login_mode = data.get("login_mode", "user")

    if login_mode not in ("user", "admin"):
        return jsonify({"success": False, "message": "Invalid login type."}), 400
    if not email or not isinstance(password, str) or not password:
        return jsonify({"success": False, "message": "Enter your email and password."}), 400

    user = get_user(email)
    if user is None or not check_password_hash(user["password_hash"], password):
        return jsonify({"success": False, "message": "Invalid email or password."}), 401
    if user.get("active") is False:
        return jsonify({"success": False, "message": "This account is suspended. Contact administrator."}), 403
    if user.get("role") != login_mode:
        return jsonify({"success": False, "message": "Invalid login! Please use the correct login option."}), 403

    session.clear()
    session.permanent = True
    session["user"] = {
        "fullname": user["fullname"],
        "email": user["email"],
        "role": user["role"],
    }

    return jsonify({"success": True, "message": "Login successful.", "user": session["user"]})


@app.route("/api/auth/me", methods=["GET"])
def current_user():
    sess_user = session.get("user")
    if not sess_user:
        return jsonify({"success": False, "message": "Not logged in."}), 401

    db_user = get_user(sess_user.get("email", ""))
    if not db_user:
        session.clear()
        return jsonify({"success": False, "message": "Account not found."}), 401

    safe_user = {k: v for k, v in db_user.items() if k != "password_hash"}
    return jsonify({"success": True, "user": safe_user})


@app.route("/api/auth/profile", methods=["PUT"])
@login_required
def update_profile():
    data = request.get_json(silent=True) or {}
    old_email = session["user"]["email"].strip().lower()
    user_rec = get_user(old_email)
    if not user_rec:
        return jsonify({"success": False, "message": "User not found."}), 404

    fullname = str(data.get("fullname", user_rec.get("fullname", ""))).strip()
    new_email = str(data.get("email", old_email)).strip().lower()
    phone = str(data.get("phone", user_rec.get("phone", ""))).strip()
    designation = str(data.get("role", user_rec.get("designation", "QA Analyst"))).strip()
    organization = str(data.get("organization", user_rec.get("organization", ""))).strip()
    department = str(data.get("department", user_rec.get("department", ""))).strip()
    bio = str(data.get("bio", user_rec.get("bio", ""))).strip()

    if not fullname or len(fullname) < 2:
        return jsonify({"success": False, "message": "Enter a valid full name."}), 400
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", new_email):
        return jsonify({"success": False, "message": "Enter a valid email address."}), 400

    if new_email != old_email and get_user(new_email) is not None:
        return jsonify({"success": False, "message": "Another account already uses this email."}), 409

    user_rec.update({
        "fullname": fullname,
        "email": new_email,
        "phone": phone,
        "designation": designation,
        "organization": organization,
        "department": department,
        "bio": bio,
    })
    save_user(user_rec, old_email=old_email)

    session["user"] = {
        "fullname": user_rec["fullname"],
        "email": user_rec["email"],
        "role": user_rec["role"],
    }

    safe_user = {k: v for k, v in user_rec.items() if k != "password_hash"}
    return jsonify({"success": True, "message": "Profile updated successfully.", "user": safe_user})


@app.route("/api/auth/change-password", methods=["POST"])
@login_required
def change_password():
    data = request.get_json(silent=True) or {}
    email = session["user"]["email"].strip().lower()
    user_rec = get_user(email)
    if not user_rec:
        return jsonify({"success": False, "message": "User not found."}), 404

    current_pw = data.get("currentPassword", "")
    new_pw = data.get("newPassword", "")
    preferences = data.get("preferences")

    if current_pw or new_pw:
        if not check_password_hash(user_rec["password_hash"], current_pw):
            return jsonify({"success": False, "message": "Current password is incorrect."}), 401
        if not isinstance(new_pw, str) or len(new_pw) < 8:
            return jsonify({"success": False, "message": "New password must be at least 8 characters."}), 400
        user_rec["password_hash"] = generate_password_hash(new_pw)

    if isinstance(preferences, dict):
        user_rec["preferences"] = preferences

    save_user(user_rec)
    return jsonify({"success": True, "message": "Account settings updated successfully."})


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"success": True, "message": "Logged out successfully."})


# -----------------------------------
# User Support Ticket APIs
# -----------------------------------
@app.route("/api/support/contact", methods=["POST"])
@login_required
def submit_support():
    data = request.get_json(silent=True) or {}
    user_email = session["user"]["email"].strip().lower()

    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    category = str(data.get("category", "")).strip()
    priority = str(data.get("priority", "normal")).strip()
    subject = str(data.get("subject", "")).strip()
    message = str(data.get("message", "")).strip()

    if not name or not email or not category or not subject or not message:
        return jsonify({"success": False, "message": "Please fill in all required fields."}), 400

    ticket_id = f"TKT-{uuid.uuid4().hex[:6].upper()}"
    ticket = {
        "id": ticket_id,
        "user_email": user_email,
        "name": name,
        "contact_email": email,
        "category": category,
        "priority": priority,
        "subject": subject,
        "message": message,
        "status": "Pending",
        "created_at": datetime.now().strftime("%d %b %Y"),
    }

    key = f"ticket:{user_email}:{ticket_id}".encode("utf-8")
    with db.begin(write=True) as txn:
        txn.put(key, json.dumps(ticket).encode("utf-8"))

    return jsonify({"success": True, "message": "Inquiry submitted to administrator.", "ticket": ticket}), 201


@app.route("/api/support/tickets", methods=["GET"])
@login_required
def list_support_tickets():
    user_email = session["user"]["email"].strip().lower()
    prefix = f"ticket:{user_email}:".encode("utf-8")
    tickets = []
    with db.begin() as txn:
        cursor = txn.cursor()
        if cursor.set_range(prefix):
            for k, v in cursor:
                if not k.startswith(prefix):
                    break
                tickets.append(json.loads(v.decode("utf-8")))
    tickets.reverse()
    return jsonify({"success": True, "tickets": tickets})


# -----------------------------------
# User Prediction, History & Analytics APIs
# -----------------------------------
@app.route("/api/predictions/single", methods=["POST"])
@login_required
def predict_single_api():
    data = request.get_json(silent=True) or {}
    ingredients = str(data.get("ingredients", "")).strip()
    product_name = str(data.get("product_name", "")).strip()

    if not ingredients:
        return jsonify({"success": False, "message": "Please enter an ingredient description."}), 400

    pred = pipeline.predict_single(ingredients, product_name)
    record = {
        "product_name": pred["product_name"],
        "text": ingredients,
        "ingredients": ingredients,
        "quality": pred["quality"],
        "confidence": pred["confidence"],
        "model": pred["model"],
        "type": "single",
    }
    saved = save_prediction_record(session["user"]["email"].strip().lower(), record)

    return jsonify({
        "success": True,
        "result": {
            "id": saved["id"],
            "product_name": saved["product_name"],
            "quality": saved["quality"],
            "confidence": saved["confidence"],
            "model": saved["model"],
            "message": pred["message"],
            "explanation": pred.get("explanation", {}),
            "probabilities": pred.get("probabilities", {}),
            "grade_code": pred.get("grade_code"),
            "compliance_status": pred.get("compliance_status"),
            "action": pred.get("action"),
            "created_at": saved["created_at"],
        },
    })


@app.route("/api/predictions/batch", methods=["POST"])
@login_required
def predict_batch_api():
    data = request.get_json(silent=True) or {}
    records = data.get("records") or []
    uploaded = request.files.get("file")
    if uploaded is not None:
        if not uploaded.filename.lower().endswith(".csv"):
            return jsonify({"success": False, "message": "Only CSV files are accepted."}), 400
        try:
            import pandas as pd
            frame = pd.read_csv(uploaded)
            lower_cols = {str(c).strip().lower(): c for c in frame.columns}
            ingredient_col = lower_cols.get("ingredients") or lower_cols.get("description")
            product_col = lower_cols.get("product_name") or lower_cols.get("product")
            if ingredient_col is None:
                return jsonify({"success": False, "message": "CSV needs an ingredients or description column."}), 400
            records = []
            for idx, row in frame.iterrows():
                records.append({
                    "row_number": int(idx) + 2,
                    "product_name": str(row.get(product_col, "")) if product_col is not None else "",
                    "ingredients": "" if pd.isna(row.get(ingredient_col)) else str(row.get(ingredient_col))
                })
        except Exception as exc:
            return jsonify({"success": False, "message": f"Could not read CSV: {exc}"}), 400
    if not isinstance(records, list) or not records:
        return jsonify({"success": False, "message": "No records provided for batch prediction."}), 400
    if len(records) > 5000:
        return jsonify({"success": False, "message": "A batch may contain at most 5,000 rows."}), 400

    try:
        batch_out = pipeline.predict_batch(records)
    except Exception as exc:
        app.logger.exception("Batch prediction failed")
        return jsonify({"success": False, "message": str(exc)}), 503
    user_email = session["user"]["email"].strip().lower()

    for r in batch_out:
        if r.get("status") != "Failed":
            save_prediction_record(user_email, {
                "product_name": r["product_name"],
                "text": r["ingredients"],
                "ingredients": r["ingredients"],
                "quality": r["quality"],
                "confidence": r["confidence"],
                "model": r.get("model", "SpanBERT + Contextual Rule Learning Classifier"),
                "type": "batch",
            })

    return jsonify({"success": True, "results": batch_out})


@app.route("/api/predictions/history", methods=["GET"])
@app.route("/api/predictions", methods=["GET"])
@login_required
def predictions_history_api():
    user_email = session["user"]["email"].strip().lower()
    records = get_user_predictions(user_email)
    return jsonify({"success": True, "records": records, "predictions": records})


@app.route("/api/predictions/analytics", methods=["GET"])
@login_required
def predictions_analytics_api():
    user_email = session["user"]["email"].strip().lower()
    days_param = request.args.get("days", "30")
    records = get_user_predictions(user_email)

    if days_param != "all":
        try:
            cutoff = datetime.utcnow().timestamp() - int(days_param) * 86400
            filtered = []
            for r in records:
                try:
                    dt = datetime.fromisoformat(str(r.get("created_at", "")).replace("Z", "+00:00"))
                    if dt.timestamp() >= cutoff:
                        filtered.append(r)
                except Exception:
                    filtered.append(r)
            records = filtered
        except ValueError:
            pass

    total = len(records)
    single_cnt = sum(1 for r in records if str(r.get("type")).lower() == "single")
    batch_cnt = sum(1 for r in records if str(r.get("type")).lower() == "batch")

    safe_cnt = 0
    unsafe_cnt = 0
    review_cnt = 0
    by_day = {}

    for r in records:
        q = str(r.get("quality", "")).lower()
        if "high" in q or ("safe" in q and "unsafe" not in q):
            safe_cnt += 1
        elif "low" in q or "unsafe" in q:
            unsafe_cnt += 1
        else:
            review_cnt += 1

        day_key = str(r.get("created_at", ""))[:10] or "Today"
        by_day[day_key] = by_day.get(day_key, 0) + 1

    activity = [{"label": k, "count": v} for k, v in sorted(by_day.items())]

    return jsonify({
        "success": True,
        "summary": {
            "total": total,
            "single": single_cnt,
            "batch": batch_cnt,
            "safe": safe_cnt,
        },
        "distribution": {
            "safe": safe_cnt,
            "unsafe": unsafe_cnt,
            "review": review_cnt,
        },
        "activity": activity,
    })


# -----------------------------------
# Admin Pipeline & User Management APIs
# -----------------------------------
@app.route("/api/admin/check-access", methods=["GET"])
@admin_required
def admin_check_access():
    return jsonify({"success": True, "message": "Admin access verified."})


@app.route("/api/admin/dataset/overview", methods=["GET"])
@admin_required
def admin_dataset_overview():
    return jsonify({"success": True, "data": pipeline.get_dataset_overview()})


@app.route("/api/admin/dataset/upload", methods=["POST"])
@admin_required
def admin_dataset_upload():
    file = request.files.get("file")
    if not file:
        return jsonify({"success": False, "message": "No CSV file uploaded."}), 400
    try:
        overview = pipeline.save_uploaded_dataset(file)
        return jsonify({"success": True, "data": overview})
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 400


@app.route("/api/admin/preprocess", methods=["POST"])
@admin_required
def admin_preprocess():
    try:
        stats = pipeline.run_preprocessing()
        return jsonify({"success": True, "data": stats})
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500


@app.route("/api/admin/features/preview", methods=["POST"])
@admin_required
def admin_features_preview():
    data = request.get_json(silent=True) or {}
    text = str(data.get("text", "")).strip()
    model_name = data.get("model_name")
    if not text:
        return jsonify({"success": False, "message": "Provide ingredient text to extract spans."}), 400
    return jsonify({"success": True, "data": pipeline.extract_features_preview(text, model_name)})


@app.route("/api/admin/features/extract", methods=["POST"])
@admin_required
def admin_features_extract():
    data = request.get_json(silent=True) or {}
    model_name = data.get("model_name")
    try:
        res = pipeline.extract_dataset_features(model_name)
        return jsonify({"success": True, "data": res})
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500


@app.route("/api/admin/train", methods=["POST"])
@admin_required
def admin_train():
    data = request.get_json(silent=True) or {}
    split_val = str(data.get("split", "70/30"))
    try:
        train_p, test_p = [float(x) for x in split_val.split("/", 1)]
        if train_p <= 0 or test_p <= 0 or abs((train_p + test_p) - 100) > 0.001:
            raise ValueError()
        test_size = test_p / (train_p + test_p)
    except Exception:
        return jsonify({"success": False, "message": "Choose a valid train/test split."}), 400
    models = data.get("models", ["DT", "KNN", "GNB", "CRLC"])
    if not isinstance(models, list):
        return jsonify({"success": False, "message": "Models must be a list."}), 400
    try:
        res = pipeline.train_models(test_size=test_size, models=models)
        return jsonify({"success": True, "data": res})
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500


@app.route("/api/admin/evaluate", methods=["GET"])
@admin_required
def admin_evaluate():
    try:
        res = pipeline.get_evaluation()
        return jsonify({"success": True, "data": res})
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500


@app.route("/api/admin/users", methods=["GET"])
@admin_required
def admin_list_users():
    users = get_all_users()
    all_preds = get_all_predictions()
    counts_by_email = {}
    for p in all_preds:
        em = str(p.get("user_email", "")).lower()
        counts_by_email[em] = counts_by_email.get(em, 0) + 1

    for u in users:
        u["analyses"] = counts_by_email.get(u.get("email", "").lower(), 0)
        u.setdefault("designation", "QA Analyst" if u.get("role") == "user" else "System Administrator")
        u.setdefault("active", True)

    return jsonify({"success": True, "users": users})


@app.route("/api/admin/support/tickets", methods=["GET"])
@admin_required
def admin_list_support_tickets():
    tickets = []
    prefix = b"ticket:"
    with db.begin() as txn:
        cursor = txn.cursor()
        if cursor.set_range(prefix):
            for key, value in cursor:
                if not key.startswith(prefix):
                    break
                try:
                    ticket = json.loads(value.decode("utf-8"))
                    tickets.append(ticket)
                except Exception:
                    continue
    tickets.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return jsonify({"success": True, "tickets": tickets})


@app.route("/api/admin/users/<path:email>", methods=["PUT"])
@admin_required
def admin_update_user(email):
    data = request.get_json(silent=True) or {}
    target_email = email.strip().lower()
    user_rec = get_user(target_email)
    if not user_rec:
        return jsonify({"success": False, "message": "User account not found."}), 404

    if "role" in data and data["role"] in ("user", "admin"):
        user_rec["role"] = data["role"]
    if "active" in data and isinstance(data["active"], bool):
        user_rec["active"] = data["active"]

    save_user(user_rec)
    safe = {k: v for k, v in user_rec.items() if k != "password_hash"}
    return jsonify({"success": True, "user": safe})


# -----------------------------------
# Run Flask Server
# -----------------------------------
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=os.environ.get("FLASK_DEBUG") == "1")
