
import os
import csv
import json
import hmac
import base64
import hashlib
import secrets
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
from typing import Optional
import io
from html import escape
from fastapi.responses import Response

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle
)

from fastapi import FastAPI, HTTPException, Header, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import joblib
import pandas as pd


# ============================================================
# CONFIGURATION
# ============================================================

APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parents[1]
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = APP_DIR / "prism.db"
SECRET_KEY = os.getenv("PRISM_SECRET_KEY")
# ============================================================
# LIVE ML MODEL LOADER
# ============================================================

MODEL_BUNDLE_PATH = (
    PROJECT_ROOT / "FULL_CODE" / "models" / "prism_live_models.joblib"
)

LIVE_MODEL_BUNDLE = None

try:
    if MODEL_BUNDLE_PATH.exists():
        LIVE_MODEL_BUNDLE = joblib.load(MODEL_BUNDLE_PATH)
        print("PRISM LIVE ML MODELS LOADED SUCCESSFULLY")
    else:
        print(f"LIVE MODEL FILE NOT FOUND: {MODEL_BUNDLE_PATH}")
except Exception as exc:
    print("LIVE MODEL LOADING FAILED:", type(exc).__name__)

if not SECRET_KEY:
    raise RuntimeError(
        "PRISM_SECRET_KEY is not configured. "
        "Set the environment variable before starting PRISM."
    )

TOKEN_HOURS = 12

app = FastAPI(
    title="PRISM R5 API",
    description="Voice-of-Store Retail Intelligence Backend",
    version="5.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"]
)


# ============================================================
# DATABASE
# ============================================================

@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize_database():
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS organizations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                organization_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (organization_id)
                    REFERENCES organizations(id)
            );

            CREATE TABLE IF NOT EXISTS stores (
                store_id TEXT PRIMARY KEY,
                store_name TEXT,
                city TEXT,
                state TEXT,
                region TEXT,
                format TEXT,
                size_sqft TEXT,
                avg_weekly_footfall TEXT,
                opened_date TEXT
            );

            CREATE TABLE IF NOT EXISTS taxonomy (
                issue_type_id TEXT PRIMARY KEY,
                issue_type TEXT,
                description TEXT,
                owner_function TEXT,
                policy_severity_floor TEXT,
                policy_reason TEXT,
                is_actionable_category TEXT,
                examples TEXT
            );

            CREATE TABLE IF NOT EXISTS feedback (
                feedback_id TEXT PRIMARY KEY,
                channel TEXT,
                created_at TEXT,
                store_id TEXT,
                rating TEXT,
                text TEXT,
                issue_type_id TEXT,
                severity TEXT,
                actionable TEXT,
                FOREIGN KEY (store_id)
                    REFERENCES stores(store_id)
            );

            CREATE INDEX IF NOT EXISTS idx_feedback_created
                ON feedback(created_at);

            CREATE INDEX IF NOT EXISTS idx_feedback_store
                ON feedback(store_id);

            CREATE INDEX IF NOT EXISTS idx_feedback_severity
                ON feedback(severity);
        """)


# ============================================================
# CSV IMPORT
# ============================================================

def read_csv_rows(filename):
    path = DATA_DIR / filename

    if not path.exists():
        print(f"[PRISM] CSV not found: {path}")
        return []

    with open(path, "r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def import_dataset():
    with get_db() as conn:
        existing = conn.execute(
            "SELECT COUNT(*) FROM feedback"
        ).fetchone()[0]

        if existing > 0:
            print(f"[PRISM] Existing database found: {existing} feedback records.")
            return

        print("[PRISM] Importing challenge dataset...")

        store_rows = read_csv_rows("store_master.csv")

        for row in store_rows:
            conn.execute("""
                INSERT OR REPLACE INTO stores (
                    store_id, store_name, city, state, region,
                    format, size_sqft, avg_weekly_footfall, opened_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                row.get("store_id"),
                row.get("store_name"),
                row.get("city"),
                row.get("state"),
                row.get("region"),
                row.get("format"),
                row.get("size_sqft"),
                row.get("avg_weekly_footfall"),
                row.get("opened_date")
            ))

        taxonomy_rows = read_csv_rows("issue_taxonomy.csv")

        for row in taxonomy_rows:
            conn.execute("""
                INSERT OR REPLACE INTO taxonomy (
                    issue_type_id, issue_type, description,
                    owner_function, policy_severity_floor,
                    policy_reason, is_actionable_category, examples
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                row.get("issue_type_id"),
                row.get("issue_type"),
                row.get("description"),
                row.get("owner_function"),
                row.get("policy_severity_floor"),
                row.get("policy_reason"),
                row.get("is_actionable_category"),
                row.get("examples")
            ))

        label_rows = read_csv_rows("feedback_labels_train.csv")
        labels = {}

        for row in label_rows:
            feedback_id = row.get("feedback_id")
            if feedback_id:
                labels[feedback_id] = row

        feedback_rows = read_csv_rows("feedback.csv")

        imported = 0

        for row in feedback_rows:
            feedback_id = row.get("feedback_id")

            if not feedback_id:
                continue

            label = labels.get(feedback_id, {})

            conn.execute("""
                INSERT OR IGNORE INTO feedback (
                    feedback_id, channel, created_at, store_id,
                    rating, text, issue_type_id, severity, actionable
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                feedback_id,
                row.get("channel"),
                row.get("created_at"),
                row.get("store_id") or None,
                row.get("rating"),
                row.get("text"),
                label.get("issue_type_id"),
                label.get("severity"),
                label.get("actionable")
            ))

            imported += 1

        print(f"[PRISM] Stores imported: {len(store_rows)}")
        print(f"[PRISM] Taxonomy categories imported: {len(taxonomy_rows)}")
        print(f"[PRISM] Label records loaded: {len(labels)}")
        print(f"[PRISM] Feedback records processed: {imported}")


initialize_database()
import_dataset()


# ============================================================
# PASSWORD SECURITY
# ============================================================

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        200000
    ).hex()

    return f"{salt}${hashed}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, original_hash = stored_hash.split("$", 1)

        check_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            200000
        ).hex()

        return hmac.compare_digest(check_hash, original_hash)
    except Exception:
        return False


# ============================================================
# TOKEN AUTHENTICATION
# ============================================================

def create_token(user_id: int):
    payload = {
        "user_id": user_id,
        "expires": int(
            (datetime.now(timezone.utc) +
             timedelta(hours=TOKEN_HOURS)).timestamp()
        )
    }

    encoded = base64.urlsafe_b64encode(
        json.dumps(payload).encode()
    ).decode().rstrip("=")

    signature = hmac.new(
        SECRET_KEY.encode(),
        encoded.encode(),
        hashlib.sha256
    ).hexdigest()

    return f"{encoded}.{signature}"


def decode_token(token: str):
    try:
        encoded, signature = token.split(".", 1)

        expected = hmac.new(
            SECRET_KEY.encode(),
            encoded.encode(),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(signature, expected):
            return None

        padded = encoded + "=" * (-len(encoded) % 4)
        payload = json.loads(
            base64.urlsafe_b64decode(padded.encode())
        )

        if payload["expires"] < int(
            datetime.now(timezone.utc).timestamp()
        ):
            return None

        return payload

    except Exception:
        return None


def get_current_user(
    authorization: Optional[str] = Header(default=None)
):
    
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Authentication required."
        )

    token = authorization.replace("Bearer ", "", 1).strip()
    payload = decode_token(token)

    if not payload:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session. Please log in again."
        )

    with get_db() as conn:
        user = conn.execute("""
            SELECT
                u.id,
                u.organization_id,
                u.name,
                u.email,
                GROUP_CONCAT(r.name) AS role_names
            FROM users u
            LEFT JOIN user_roles ur ON ur.user_id = u.id
            LEFT JOIN roles r ON r.id = ur.role_id
            WHERE u.id = ?
            GROUP BY u.id
        """, (payload["user_id"],)).fetchone()

    if not user:
        raise HTTPException(
            status_code=401,
            detail="User not found."
        )

    result = dict(user)
    result["roles"] = (
        result["role_names"].split(",")
        if result["role_names"] else []
    )
    result["role"] = (
        result["roles"][0] if result["roles"] else None
    )
    result.pop("role_names", None)

    return result


# ============================================================
# REQUEST MODELS
# ============================================================

class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    organization: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=5, max_length=200)
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str


class LivePredictionRequest(BaseModel):
    text: str = Field(min_length=3, max_length=2000)
    channel: str = Field(default="unknown", max_length=50)
    rating: Optional[float] = Field(default=None, ge=1, le=5)
# ============================================================
# LIVE INTELLIGENCE LAB — ML PREDICTION
# ============================================================

import re



@app.post("/api/predict-feedback")
def predict_feedback(data: LivePredictionRequest):
    if LIVE_MODEL_BUNDLE is None:
        raise HTTPException(
            status_code=503,
            detail="Live ML models are unavailable. Please check the model bundle."
        )

    feedback_text = data.text.strip()
    second_hand_patterns = [
        r"\bi heard that\b",
        r"\bheard from someone\b",
        r"\bsomeone told me\b",
        r"\bpeople are saying\b",
        r"\bapparently\b",
        r"\bit is rumoured\b",
        r"\bit is rumored\b",
        r"\bmy friend said\b",
        r"\bno personal experience\b",
        r"\bnot personally experienced\b",
        r"\bi have no personal experience\b",
        r"\bi don't have personal experience\b",
        r"\bi do not have personal experience\b"
                # Hinglish / Romanized Hindi
        r"\bmaine suna hai\b",
        r"\bsuna hai ki\b",
        r"\bkisi ne bataya\b",
        r"\blog keh rahe hain\b",
        r"\bmaine khud nahi dekha\b",
        r"\bmaine khud nahi dekhi\b",
        r"\bmaine khud experience nahi kiya\b",
        r"\bmaine personally nahi dekha\b",
        r"\bkhud nahi dekha\b",
        r"\bdusri branch mein\b.*\bsuna hai\b",
    ]

    requires_verification = any(
        re.search(
            pattern,
            feedback_text,
            flags=re.IGNORECASE
        )
        for pattern in second_hand_patterns
    )
    if len(feedback_text) < 3:
        raise HTTPException(
            status_code=400,
            detail="Please enter meaningful feedback."
        )

    valid_channels = {
        "online_review",
        "in_app",
        "staff_shift_note",
        "call_centre_ticket"
    }

    channel = (
        data.channel.strip().lower()
        if data.channel and data.channel.strip().lower() in valid_channels
        else "unknown"
    )

    input_df = pd.DataFrame([{
        "text": feedback_text,
        "channel": channel,
        "rating": data.rating
    }])

    models = LIVE_MODEL_BUNDLE["models"]

    try:
        issue_model = models["issue_type_id"]

        predicted_issue = str(
            issue_model.predict(input_df)[0]
        )

                # Get LinearSVC decision score.
        decision_scores = issue_model.decision_function(input_df)

        if decision_scores.ndim == 1:
            decision_margin = float(2 * abs(decision_scores[0]))
        else:
            sorted_scores = sorted(
                decision_scores[0],
                reverse=True
            )

            decision_margin = float(
                sorted_scores[0] - sorted_scores[1]
            )

        # Compare against saved training reference vectors.
        rejection = LIVE_MODEL_BUNDLE.get(
            "issue_rejection", {}
        )

        feature_transformer = issue_model.named_steps["features"]

        input_vector = feature_transformer.transform(input_df)

        reference_vectors = rejection.get(
            "reference_vectors"
        )

        max_similarity = 1.0

        if reference_vectors is not None:
            from sklearn.metrics.pairwise import cosine_similarity

            max_similarity = float(
                cosine_similarity(
                    input_vector,
                    reference_vectors
                ).max()
            )
        margin_threshold = float(
            rejection.get("decision_margin_threshold", 0)
        )

        similarity_threshold = float(
            rejection.get("similarity_threshold", 0)
        )

        print("DEBUG REJECTION:")
        print("Decision margin:", decision_margin)
        print("Margin threshold:", margin_threshold)
        print("Maximum similarity:", max_similarity)
        print("Similarity threshold:", similarity_threshold)

        out_of_scope = (
            decision_margin < margin_threshold
            and max_similarity < similarity_threshold
        )
        # Reject only when BOTH signals are below
        # their calibrated in-domain thresholds.
        out_of_scope = (
           decision_margin < margin_threshold
            and max_similarity < similarity_threshold
        )

        predicted_severity = str(
            models["severity"].predict(input_df)[0]
        ).lower()

        predicted_actionable = int(
            models["actionable"].predict(input_df)[0]
        )
        print("DEBUG ACTIONABILITY:", predicted_actionable)

    except Exception as exc:
        print("LIVE PREDICTION ERROR:", type(exc).__name__)
        raise HTTPException(
            status_code=500,
            detail="Prediction failed. Please try again."
        )

    taxonomy = LIVE_MODEL_BUNDLE["taxonomy"]

    if out_of_scope:
        non_incident = taxonomy.get("NI03", {})

        return {
            "prediction": {
                "issue_type_id": "NI03",
                "issue_type": non_incident.get(
                    "issue_type",
                    "Spam / irrelevant"
                ),
                "description": (
                    "This feedback does not appear sufficiently "
                    "related to the retail feedback categories "
                    "recognized by PRISM."
                ),
                "department": "None (not actionable)",
                "severity": "low",
                "actionable": False
            },
            "model": {
                "name": "PRISM LinearSVC Ensemble",
                "training_records": LIVE_MODEL_BUNDLE.get(
                    "training_records", 0
                ),
                "feature_version": LIVE_MODEL_BUNDLE.get(
                    "feature_version", "unknown"
                )
            },
            "stored": False,
            "message": (
                "Feedback was rejected as potentially out of scope. "
                "No feedback or action was created."
            ),
            "rejection": {
                "out_of_scope": True,
                "decision_margin": round(decision_margin, 6),
                "maximum_similarity": round(max_similarity, 6)
            }
        }

    category = taxonomy.get(predicted_issue)

    if not category:
        raise HTTPException(
            status_code=500,
            detail="Predicted category is missing from taxonomy."
        )

    severity_order = LIVE_MODEL_BUNDLE["severity_order"]

    severity_rank = {
        level: index
        for index, level in enumerate(severity_order)
    }

    policy_floor = str(
        category.get("policy_severity_floor", "low")
    ).lower()

    if severity_rank.get(predicted_severity, 0) < severity_rank.get(
        policy_floor, 0
    ):
        predicted_severity = policy_floor
    if (
        predicted_issue.startswith("NI")
        or not category.get("is_actionable_category", True)
        or requires_verification
    ):
        predicted_actionable = 0
    critical_patterns = LIVE_MODEL_BUNDLE.get(
        "critical_patterns", []
    )

    for pattern in critical_patterns:
        if re.search(
            pattern,
            feedback_text,
            flags=re.IGNORECASE
        ):
            predicted_severity = "critical"
            break

    return {
        "prediction": {
            "issue_type_id": predicted_issue,
            "issue_type": category.get(
                "issue_type",
                predicted_issue
            ),
            "description": category.get("description", ""),
            "department": category.get(
                "owner_function",
                "Unassigned"
            ),
            "severity": predicted_severity,
            "actionable": bool(predicted_actionable)
        },
        "model": {
            "name": "PRISM LinearSVC Ensemble",
            "training_records": LIVE_MODEL_BUNDLE.get(
                "training_records", 0
            ),
            "feature_version": LIVE_MODEL_BUNDLE.get(
                "feature_version", "unknown"
            )
        },
        "stored": False,
        "message": (
            "Live prediction completed. "
            "No feedback or action was created."
        ),
        "rejection": {
            "out_of_scope": False,
            "decision_margin": round(decision_margin, 6),
            "maximum_similarity": round(max_similarity, 6)
        },
        "verification": {
            "required": requires_verification,
            "status": (
                "Unverified - Human Review Required"
                if requires_verification
                else "No Additional Verification Required"
            )
        }
    }
# ============================================================
# BASIC ROUTES
# ============================================================

@app.get("/")
def root():
    return {
        "message": "PRISM R5 API is running.",
        "version": "5.0.0",
        "documentation": "/docs"
    }


@app.get("/health")
def health():
    with get_db() as conn:
        conn.execute("SELECT 1").fetchone()

    return {
        "status": "healthy",
        "database": "connected",
        "version": "5.0.0"
    }



# REGISTRATION
# ============================================================

@app.post("/auth/register")
def register(data: RegisterRequest):
    email = data.email.strip().lower()

    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(
            status_code=400,
            detail="Enter a valid email address."
        )

    try:
        with get_db() as conn:
            existing = conn.execute(
                "SELECT id FROM users WHERE email = ?",
                (email,)
            ).fetchone()

            if existing:
                raise HTTPException(
                    status_code=409,
                    detail="An account with this email already exists."
                )

            now = datetime.now(timezone.utc).isoformat()

            cursor = conn.execute("""
                INSERT INTO organizations (name, created_at)
                VALUES (?, ?)
            """, (data.organization.strip(), now))

            organization_id = cursor.lastrowid

            cursor = conn.execute("""
                INSERT INTO users (
                    organization_id, name, email, password_hash, created_at
                ) VALUES (?, ?, ?, ?, ?)
            """, (
                organization_id,
                data.name.strip(),
                email,
                hash_password(data.password),
                now
            ))

            user_id = cursor.lastrowid

            admin_role = conn.execute(
                "SELECT id FROM roles WHERE name = 'Admin'"
            ).fetchone()

            if not admin_role:
                raise HTTPException(
                    status_code=500,
                    detail="Admin role is not configured."
                )

            conn.execute("""
                INSERT INTO user_roles (user_id, role_id)
                VALUES (?, ?)
            """, (user_id, admin_role["id"]))

    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists."
        )

    return {
        "message": "Account created successfully.",
        "token": create_token(user_id),
        "user": {
            "id": user_id,
            "name": data.name.strip(),
            "email": email,
            "organization": data.organization.strip(),
            "organization_id": organization_id,
            "role": "Admin"
        }
    }



# ============================================================
# LOGIN
# ============================================================


@app.post("/auth/login")
def login(data: LoginRequest):
    email = data.email.strip().lower()

    with get_db() as conn:
        user = conn.execute("""
            SELECT id, organization_id, name, email, password_hash
            FROM users
            WHERE email = ?
        """, (email,)).fetchone()

        if not user or not verify_password(
            data.password, user["password_hash"]
        ):
            raise HTTPException(
                status_code=401,
                detail="Incorrect email or password."
            )

        roles = conn.execute("""
            SELECT r.name
            FROM roles r
            JOIN user_roles ur ON r.id = ur.role_id
            WHERE ur.user_id = ?
        """, (user["id"],)).fetchall()

        role_names = [row["name"] for row in roles]

    return {
        "message": "Login successful.",
        "token": create_token(user["id"]),
        "user": {
            "id": user["id"],
            "name": user["name"],
            "email": user["email"],
            "organization_id": user["organization_id"],
            "roles": role_names,
            "role": role_names[0] if role_names else None
        }
    }


# ============================================================
# CURRENT USER
# ============================================================

@app.get("/auth/me")
def me(user=Depends(get_current_user)):
    return {"user": user}


# ============================================================
# DASHBOARD
# ============================================================

@app.get("/api/dashboard")
def dashboard(user=Depends(get_current_user)):
    organization_id = user["organization_id"]

    with get_db() as conn:
        total = conn.execute("""
            SELECT COUNT(*) FROM feedback
            WHERE organization_id = ?
        """, (organization_id,)).fetchone()[0]

        classified = conn.execute("""
            SELECT COUNT(*) FROM feedback
            WHERE organization_id = ?
              AND severity IS NOT NULL
              AND severity != ''
        """, (organization_id,)).fetchone()[0]

        severity_rows = conn.execute("""
            SELECT severity, COUNT(*) AS count
            FROM feedback
            WHERE organization_id = ?
              AND severity IS NOT NULL
              AND severity != ''
            GROUP BY severity
        """, (organization_id,)).fetchall()

        issue_rows = conn.execute("""
            SELECT
                COALESCE(t.issue_type, f.issue_type_id, 'Unclassified')
                    AS issue_type,
                COUNT(*) AS count
            FROM feedback f
            LEFT JOIN taxonomy t
                ON f.issue_type_id = t.issue_type_id
            WHERE f.organization_id = ?
              AND f.issue_type_id IS NOT NULL
              AND f.issue_type_id != ''
            GROUP BY f.issue_type_id, t.issue_type
            ORDER BY count DESC
        """, (organization_id,)).fetchall()

        channel_rows = conn.execute("""
            SELECT channel, COUNT(*) AS count
            FROM feedback
            WHERE organization_id = ?
            GROUP BY channel
            ORDER BY count DESC
        """, (organization_id,)).fetchall()

        store_count = conn.execute("""
            SELECT COUNT(*) FROM stores
            WHERE organization_id = ?
        """, (organization_id,)).fetchone()[0]

    return {
        "dataset_scope": "organization",
        "organization_id": organization_id,
        "total_feedback": total,
        "classified_feedback": classified,
        "unclassified_feedback": total - classified,
        "total_stores": store_count,
        "severity_breakdown": [
            {"severity": row["severity"], "count": row["count"]}
            for row in severity_rows
        ],
        "issue_breakdown": [
            {"issue_type": row["issue_type"], "count": row["count"]}
            for row in issue_rows
        ],
        "channel_breakdown": [
            {"channel": row["channel"], "count": row["count"]}
            for row in channel_rows
        ]
    }


# ============================================================
# FEEDBACK LIST
# ============================================================

@app.get("/api/feedback")
def get_feedback(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: Optional[str] = None,
    severity: Optional[str] = None,
    issue_type: Optional[str] = None,
    store_id: Optional[str] = None,
    channel: Optional[str] = None,
    user=Depends(get_current_user)
):
    conditions = ["f.organization_id = ?"]
    params = [user["organization_id"]]

    # Store Managers can only access explicitly assigned stores.
    if "Admin" not in user["roles"] and "Department Manager" not in user["roles"]:
        conditions.append("""
            f.store_id IN (
                SELECT store_id
                FROM user_store_access
                WHERE user_id = ?
            )
        """)
        params.append(user["id"])

    if search:
        conditions.append(
            "(LOWER(f.text) LIKE ? OR LOWER(f.feedback_id) LIKE ?)"
        )
        term = f"%{search.lower()}%"
        params.extend([term, term])

    if severity:
        conditions.append("LOWER(f.severity) = ?")
        params.append(severity.lower())

    if issue_type:
        conditions.append("""
            (LOWER(t.issue_type) LIKE ? OR LOWER(f.issue_type_id) = ?)
        """)
        params.extend([f"%{issue_type.lower()}%", issue_type.lower()])

    if store_id:
        conditions.append("f.store_id = ?")
        params.append(store_id)

    if channel:
        conditions.append("LOWER(f.channel) = ?")
        params.append(channel.lower())

    where_clause = "WHERE " + " AND ".join(conditions)
    offset = (page - 1) * page_size

    with get_db() as conn:
        total = conn.execute(f"""
            SELECT COUNT(*)
            FROM feedback f
            LEFT JOIN taxonomy t
                ON f.issue_type_id = t.issue_type_id
            {where_clause}
        """, params).fetchone()[0]

        rows = conn.execute(f"""
            SELECT
                f.feedback_id,
                f.channel,
                f.created_at,
                f.store_id,
                s.store_name,
                s.city,
                f.rating,
                f.text,
                f.issue_type_id,
                COALESCE(t.issue_type, f.issue_type_id) AS issue_type,
                t.owner_function AS department,
                f.severity,
                f.actionable
            FROM feedback f
            LEFT JOIN stores s
                ON f.store_id = s.store_id
               AND s.organization_id = f.organization_id
            LEFT JOIN taxonomy t
                ON f.issue_type_id = t.issue_type_id
            {where_clause}
            ORDER BY f.created_at DESC
            LIMIT ? OFFSET ?
        """, params + [page_size, offset]).fetchall()

    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": (total + page_size - 1) // page_size,
        "feedback": [dict(row) for row in rows]
    }


# ============================================================
# STORES
# ============================================================

@app.get("/api/stores")
def get_stores(user=Depends(get_current_user)):
    with get_db() as conn:
        if "Admin" in user["roles"] or "Department Manager" in user["roles"]:
            rows = conn.execute("""
                SELECT
                    store_id, store_name, city, state, region,
                    format, size_sqft, avg_weekly_footfall, opened_date
                FROM stores
                WHERE organization_id = ?
                ORDER BY store_name
            """, (user["organization_id"],)).fetchall()
        else:
            rows = conn.execute("""
                SELECT
                    s.store_id, s.store_name, s.city, s.state, s.region,
                    s.format, s.size_sqft, s.avg_weekly_footfall, s.opened_date
                FROM stores s
                INNER JOIN user_store_access usa
                    ON usa.store_id = s.store_id
                WHERE s.organization_id = ?
                  AND usa.user_id = ?
                ORDER BY s.store_name
            """, (user["organization_id"], user["id"])).fetchall()

    return {
        "total": len(rows),
        "stores": [dict(row) for row in rows]
    }


# ============================================================
# ISSUE TAXONOMY
# ============================================================

@app.get("/api/taxonomy")
def get_taxonomy(user=Depends(get_current_user)):
    with get_db() as conn:
        rows = conn.execute("""
            SELECT
                issue_type_id, issue_type, description,
                owner_function, policy_severity_floor,
                policy_reason, is_actionable_category
            FROM taxonomy
            ORDER BY issue_type
        """).fetchall()

    return {
        "total": len(rows),
        "categories": [dict(row) for row in rows]
    }


# ============================================================
# EMERGING ISSUES
# ============================================================

@app.get("/api/emerging-issues")
def emerging_issues(user=Depends(get_current_user)):
    organization_id = user["organization_id"]

    with get_db() as conn:
        latest = conn.execute("""
            SELECT date(MAX(datetime(created_at)))
            FROM feedback
            WHERE organization_id = ?
              AND created_at IS NOT NULL
              AND datetime(created_at) IS NOT NULL
        """, (organization_id,)).fetchone()[0]

        results = []
        week_start = None
        previous_start = None

        if latest:
            latest_date = datetime.strptime(latest, "%Y-%m-%d").date()
            week_start = latest_date - timedelta(days=latest_date.weekday())
            previous_start = week_start - timedelta(days=7)
            next_week = week_start + timedelta(days=7)

            rows = conn.execute("""
                SELECT
                    COALESCE(t.issue_type, f.issue_type_id) AS issue_type,
                    f.issue_type_id,
                    SUM(
                        CASE
                            WHEN date(f.created_at) >= ?
                             AND date(f.created_at) < ?
                            THEN 1 ELSE 0
                        END
                    ) AS recent_count,
                    SUM(
                        CASE
                            WHEN date(f.created_at) >= ?
                             AND date(f.created_at) < ?
                            THEN 1 ELSE 0
                        END
                    ) AS previous_count
                FROM feedback f
                LEFT JOIN taxonomy t
                    ON f.issue_type_id = t.issue_type_id
                WHERE f.organization_id = ?
                  AND f.issue_type_id IS NOT NULL
                  AND f.issue_type_id != ''
                  AND date(f.created_at) >= ?
                  AND date(f.created_at) < ?
                GROUP BY f.issue_type_id, t.issue_type
                HAVING recent_count > 0
                ORDER BY recent_count DESC
            """, (
                week_start.isoformat(),
                next_week.isoformat(),
                previous_start.isoformat(),
                week_start.isoformat(),
                organization_id,
                previous_start.isoformat(),
                next_week.isoformat()
            )).fetchall()

            for row in rows:
                recent = row["recent_count"] or 0
                previous = row["previous_count"] or 0

                results.append({
                    "issue_type": row["issue_type"],
                    "issue_type_id": row["issue_type_id"],
                    "recent_count": recent,
                    "previous_count": previous,
                    "change_percent": (
                        round(((recent - previous) / previous) * 100, 1)
                        if previous > 0 else None
                    )
                })

        detector_flags = []

        # The official historical challenge flags belong to Saffron's
        # demonstration dataset only (organisation ID 8).
        if organization_id == 8:
            flags_path = PROJECT_ROOT / "submission" / "R5_emerging_flags.csv"

            if flags_path.exists():
                with flags_path.open(
                    "r", encoding="utf-8-sig", newline=""
                ) as file:
                    reader = csv.DictReader(file)

                    for flag in reader:
                        flag_store_id = flag["store_id"].strip()

                        # Restrict store managers to their assigned stores.
                        if (
                            "Admin" not in user["roles"]
                            and "Department Manager" not in user["roles"]
                        ):
                            allowed = conn.execute("""
                                SELECT 1
                                FROM user_store_access
                                WHERE user_id = ? AND store_id = ?
                            """, (user["id"], flag_store_id)).fetchone()

                            if not allowed:
                                continue

                        store = conn.execute("""
                            SELECT store_id, store_name, city, region
                            FROM stores
                            WHERE store_id = ?
                              AND organization_id = ?
                        """, (flag_store_id, organization_id)).fetchone()

                        if not store:
                            continue

                        issue = conn.execute("""
                            SELECT issue_type
                            FROM taxonomy
                            WHERE issue_type_id = ?
                        """, (flag["issue_type_id"],)).fetchone()

                        evidence_ids = [
                            item.strip()
                            for item in flag["evidence_feedback_ids"].split(";")
                            if item.strip()
                        ]

                        evidence = []

                        if evidence_ids:
                            placeholders = ",".join(
                                "?" for _ in evidence_ids
                            )

                            evidence_rows = conn.execute(f"""
                                SELECT
                                    feedback_id,
                                    channel,
                                    created_at,
                                    store_id,
                                    rating,
                                    text,
                                    issue_type_id,
                                    severity,
                                    actionable
                                FROM feedback
                                WHERE organization_id = ?
                                  AND feedback_id IN ({placeholders})
                            """, [organization_id] + evidence_ids).fetchall()

                            evidence_map = {
                                row["feedback_id"]: dict(row)
                                for row in evidence_rows
                            }

                            # Preserve the order of IDs in the official CSV.
                            evidence = [
                                evidence_map[item]
                                for item in evidence_ids
                                if item in evidence_map
                            ]

                        # Calculate evidence-based alert priority.
                        severity_counts = {
                            "critical": 0,
                            "high": 0,
                            "medium": 0,
                            "low": 0
                        }

                        actionable_count = 0

                        for record in evidence:
                            severity = str(
                                record.get("severity") or ""
                            ).strip().lower()

                            if severity in severity_counts:
                                severity_counts[severity] += 1

                            if record.get("actionable") in (1, True, "1"):
                                actionable_count += 1

                        if severity_counts["critical"] > 0:
                            priority = "CRITICAL"
                        elif severity_counts["high"] > 0:
                            priority = "HIGH"
                        elif severity_counts["medium"] > 0:
                            priority = "MEDIUM"
                        else:
                            priority = "MONITOR"

                        highest_severity = (
                            "Critical" if severity_counts["critical"] else
                            "High" if severity_counts["high"] else
                            "Medium" if severity_counts["medium"] else
                            "Low" if severity_counts["low"] else
                            "Unavailable"
                        )

                        detector_flags.append({
                            "as_of_week_start": flag["as_of_week_start"],
                            "store_id": flag_store_id,
                            "store_name": store["store_name"],
                            "city": store["city"],
                            "region": store["region"],
                            "issue_type_id": flag["issue_type_id"],
                            "issue_type": (
                                issue["issue_type"] if issue else flag["issue_type_id"]
                            ),
                            "confidence": float(flag["confidence"]),
                            "evidence_count": len(evidence),
                            "evidence_feedback_ids": evidence_ids,
                            "evidence": evidence,
                            "priority": priority,
                            "highest_severity": highest_severity,
                            "severity_counts": severity_counts,
                            "actionable_count": actionable_count
                        })


    return {
        "organization_id": organization_id,
        "as_of_week_start": (
            week_start.isoformat() if week_start else None
        ),
        "previous_week_start": (
            previous_start.isoformat() if previous_start else None
        ),
        "issues": results,
        "detector_flags": detector_flags,
        "detector_flag_count": len(detector_flags)
    }

# ============================================================
# WEEKLY PDF REPORT HELPERS
# ============================================================

def add_report_heading(story, title, styles):
    story.append(Paragraph(escape(title), styles["Heading1"]))
    story.append(Spacer(1, 10))


def add_report_table(story, headers, rows, styles):
    data = [[Paragraph(escape(str(h)), styles["BodyText"]) for h in headers]]

    for row in rows:
        data.append([
            Paragraph(escape(str(value)), styles["BodyText"])
            for value in row
        ])

    table = Table(data, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#29204D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D8D5E5")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            colors.white,
            colors.HexColor("#F4F2FA")
        ]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(table)
    story.append(Spacer(1, 14))
    # ============================================================
# WEEKLY PDF REPORT API
# ============================================================

@app.get("/api/reports/weekly/available-weeks")
def available_report_weeks(user=Depends(get_current_user)):
    organization_id = user["organization_id"]

    with get_db() as conn:
        rows = conn.execute("""
            SELECT DISTINCT
                date(
                    created_at,
                    '-' || (
                        (CAST(strftime('%w', created_at) AS INTEGER) + 6) % 7
                    ) || ' days'
                ) AS week_start
            FROM feedback
            WHERE organization_id = ?
              AND created_at IS NOT NULL
              AND datetime(created_at) IS NOT NULL
            ORDER BY week_start DESC
        """, (organization_id,)).fetchall()

    weeks = []

    for row in rows:
        if not row["week_start"]:
            continue

        start = datetime.strptime(row["week_start"], "%Y-%m-%d").date()
        end = start + timedelta(days=6)

        weeks.append({
            "week_start": start.isoformat(),
            "week_end": end.isoformat(),
            "label": f"{start.strftime('%d %b %Y')} - {end.strftime('%d %b %Y')}"
        })

    return {"weeks": weeks}

@app.get("/api/reports/weekly")
def weekly_pdf_report(
    week_start: Optional[str] = Query(default=None),
    user=Depends(get_current_user)
):
    organization_id = user["organization_id"]
    roles = set(user["roles"] or [])

    # Restrict users without Admin or Department Manager access.
    restricted = not bool(
        {"Admin", "Department Manager"} & roles
    )

    buffer = io.BytesIO()

    with get_db() as conn:

        organization = conn.execute(
            "SELECT name FROM organizations WHERE id = ?",
            (organization_id,)
        ).fetchone()

        organization_name = (
            organization["name"] if organization else "PRISM Organisation"
        )

        # Determine accessible stores.
        store_scope = ""
        store_params = []

        if restricted:
            allowed = conn.execute("""
                SELECT store_id
                FROM user_store_access
                WHERE user_id = ?
            """, (user["id"],)).fetchall()

            allowed_ids = [row["store_id"] for row in allowed]

            if not allowed_ids:
                raise HTTPException(
                    status_code=403,
                    detail="No stores are assigned to your account."
                )

            placeholders = ",".join("?" for _ in allowed_ids)
            store_scope = f" AND store_id IN ({placeholders})"
            store_params = allowed_ids

        # Find latest accessible feedback date.
        latest_query = """
            SELECT MAX(date(created_at))
            FROM feedback
            WHERE organization_id = ?
        """ + store_scope

        latest = conn.execute(
            latest_query,
            [organization_id] + store_params
        ).fetchone()[0]

        if week_start:
            try:
                start_date = datetime.strptime(
                    week_start, "%Y-%m-%d"
                ).date()
            except ValueError:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid week_start. Use YYYY-MM-DD."
                )

            if start_date.weekday() != 0:
                raise HTTPException(
                    status_code=400,
                    detail="week_start must be a Monday."
                )

        elif latest:
            latest_date = datetime.strptime(
                latest, "%Y-%m-%d"
            ).date()
            start_date = latest_date - timedelta(
                days=latest_date.weekday()
            )
        else:
            raise HTTPException(
                status_code=404,
                detail="No feedback data is available."
            )

        end_date = start_date + timedelta(days=7)
        previous_start = start_date - timedelta(days=7)

        # Feedback for the selected week.
        feedback_scope = """
            organization_id = ?
            AND date(created_at) >= ?
            AND date(created_at) < ?
        """

        feedback_params = [
            organization_id,
            start_date.isoformat(),
            end_date.isoformat()
        ]

        if restricted:
            placeholders = ",".join("?" for _ in store_params)
            feedback_scope += f" AND store_id IN ({placeholders})"
            feedback_params.extend(store_params)

        feedback_rows = conn.execute(f"""
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN severity IS NOT NULL
                    AND severity != '' THEN 1 ELSE 0 END) AS classified,
                SUM(CASE WHEN actionable = 1 THEN 1 ELSE 0 END) AS actionable,
                AVG(rating) AS average_rating
            FROM feedback
            WHERE {feedback_scope}
        """, feedback_params).fetchone()

        total = feedback_rows["total"] or 0
        classified = feedback_rows["classified"] or 0
        actionable = feedback_rows["actionable"] or 0
        average_rating = feedback_rows["average_rating"]

        severity_rows = conn.execute(f"""
            SELECT COALESCE(severity, 'Unclassified') AS severity,
                   COUNT(*) AS count
            FROM feedback
            WHERE {feedback_scope}
            GROUP BY severity
            ORDER BY count DESC
        """, feedback_params).fetchall()

        issue_rows = conn.execute(f"""
            SELECT
                COALESCE(t.issue_type, f.issue_type_id, 'Unclassified') AS issue,
                COUNT(*) AS count
            FROM feedback f
            LEFT JOIN taxonomy t
                ON f.issue_type_id = t.issue_type_id
            WHERE f.organization_id = ?
              AND date(f.created_at) >= ?
              AND date(f.created_at) < ?
              {"AND f.store_id IN (" + ",".join("?" for _ in store_params) + ")" if restricted else ""}
            GROUP BY f.issue_type_id, t.issue_type
            ORDER BY count DESC
            LIMIT 10
        """, feedback_params).fetchall()

        channel_rows = conn.execute(f"""
            SELECT channel, COUNT(*) AS count
            FROM feedback
            WHERE {feedback_scope}
            GROUP BY channel
            ORDER BY count DESC
        """, feedback_params).fetchall()

        store_rows = conn.execute(f"""
            SELECT
                s.store_name,
                s.city,
                COUNT(f.feedback_id) AS count
            FROM feedback f
            LEFT JOIN stores s
                ON f.store_id = s.store_id
                AND s.organization_id = f.organization_id
            WHERE f.organization_id = ?
              AND date(f.created_at) >= ?
              AND date(f.created_at) < ?
              {"AND f.store_id IN (" + ",".join("?" for _ in store_params) + ")" if restricted else ""}
            GROUP BY f.store_id, s.store_name, s.city
            ORDER BY count DESC
            LIMIT 10
        """, feedback_params).fetchall()

        # Previous-week comparison.
        previous_params = [
            organization_id,
            previous_start.isoformat(),
            start_date.isoformat()
        ]

        previous_scope = """
            organization_id = ?
            AND date(created_at) >= ?
            AND date(created_at) < ?
        """

        if restricted:
            placeholders = ",".join("?" for _ in store_params)
            previous_scope += f" AND store_id IN ({placeholders})"
            previous_params.extend(store_params)

        previous_total = conn.execute(f"""
            SELECT COUNT(*) FROM feedback
            WHERE {previous_scope}
        """, previous_params).fetchone()[0]

    # Build PDF.
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="ReportSubtitle",
        parent=styles["Normal"],
        textColor=colors.HexColor("#666078"),
        fontSize=10,
        spaceAfter=12
    ))

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=1.6 * cm,
        leftMargin=1.6 * cm,
        topMargin=1.7 * cm,
        bottomMargin=1.7 * cm
    )

    story = []

    story.append(Paragraph(
        "PRISM | WEEKLY INTELLIGENCE REPORT",
        styles["Title"]
    ))

    story.append(Paragraph(
        f"{escape(organization_name)} | "
        f"{start_date.strftime('%d %b %Y')} – "
        f"{(end_date - timedelta(days=1)).strftime('%d %b %Y')}",
        styles["ReportSubtitle"]
    ))

    add_report_heading(story, "1. Weekly Overview", styles)

    add_report_table(story, ["Metric", "Value"], [
        ["Total feedback", total],
        ["Classified feedback", classified],
        ["Unclassified feedback", total - classified],
        ["Actionable feedback", actionable],
        ["Average rating", round(average_rating, 2) if average_rating is not None else "N/A"],
        ["Previous week feedback", previous_total],
        ["Week-on-week change",
         f"{round(((total - previous_total) / previous_total) * 100, 1)}%"
         if previous_total else "N/A"]
    ], styles)

    add_report_heading(story, "2. Severity Breakdown", styles)

    add_report_table(story, ["Severity", "Feedback count"], [
        [row["severity"], row["count"]]
        for row in severity_rows
    ] or [["No data", 0]], styles)

    add_report_heading(story, "3. Top Reported Issues", styles)

    add_report_table(story, ["Issue", "Feedback count"], [
        [row["issue"], row["count"]]
        for row in issue_rows
    ] or [["No reported issues", 0]], styles)

    add_report_heading(story, "4. Feedback Channels", styles)

    add_report_table(story, ["Channel", "Feedback count"], [
        [row["channel"] or "Unknown", row["count"]]
        for row in channel_rows
    ] or [["No data", 0]], styles)

    add_report_heading(story, "5. Store Insights", styles)

    add_report_table(story, ["Store", "City", "Feedback count"], [
        [
            row["store_name"] or "Unknown",
            row["city"] or "Unknown",
            row["count"]
        ]
        for row in store_rows
    ] or [["No store feedback", "-", 0]], styles)

    story.append(Spacer(1, 12))
    story.append(Paragraph(
        "This report contains feedback visible to the signed-in user. "
        "Insights are based on records available for the selected week.",
        styles["Italic"]
    ))

    document.build(story)

    filename = f"PRISM_Weekly_Report_{start_date.isoformat()}.pdf"

    return Response(
        content=buffer.getvalue(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )
# ============================================================
# STARTUP MESSAGE
# ============================================================

print("[PRISM] Backend initialization complete.")
print(f"[PRISM] Database: {DB_PATH}")
print(f"[PRISM] Dataset folder: {DATA_DIR}")
# ============================================================
# PRISM ACTION CENTER
# ============================================================

class CreateActionRequest(BaseModel):
    feedback_id: str = Field(min_length=1, max_length=200)


class UpdateActionRequest(BaseModel):
    status: Optional[str] = None
    assigned_team: Optional[str] = Field(default=None, max_length=100)
    note: Optional[str] = Field(default=None, max_length=2000)


ACTION_STATUSES = [
    "Open",
    "Acknowledged",
    "In Progress",
    "Resolved"
]


def check_action_store_access(conn, user, store_id):
    organization_id = user["organization_id"]

    store = conn.execute("""
        SELECT store_id
        FROM stores
        WHERE store_id = ?
          AND organization_id = ?
    """, (store_id, organization_id)).fetchone()

    if not store:
        raise HTTPException(
            status_code=404,
            detail="Store not found in your organisation."
        )

    roles = set(user.get("roles") or [])

    if "Admin" not in roles and "Department Manager" not in roles:
        allowed = conn.execute("""
            SELECT 1
            FROM user_store_access
            WHERE user_id = ?
              AND store_id = ?
        """, (user["id"], store_id)).fetchone()

        if not allowed:
            raise HTTPException(
                status_code=403,
                detail="You do not have access to this store."
            )


def get_action_recommendation(issue_type_id, issue_type, owner_function):
    recommendations = {
        "IT01": "Review queue length and billing wait times. Reallocate checkout staff during peak hours and inspect POS throughput.",
        "IT02": "Review shift rosters and peak-hour staffing. Escalate staffing gaps to HR and arrange floor coverage.",
        "IT03": "Review the customer interaction and arrange targeted staff training or coaching.",
        "IT04": "Escalate confidentially to HR for investigation. Preserve relevant evidence and follow the staff misconduct policy.",
        "IT06": "Inspect affected areas immediately, arrange cleaning and pest-control checks, and verify hygiene compliance.",
        "IT08": "Secure the affected area immediately. Escalate the hazard to Store Operations and verify corrective safety measures.",
        "IT10": "Inspect refrigeration equipment and temperature logs immediately. Isolate potentially unsafe stock and escalate cold-chain failure.",
        "IT14": "Check inventory records, replenishment status and shelf availability. Coordinate corrective replenishment with Supply Chain.",
        "IT15": "Inspect affected produce batches, remove substandard stock and review supplier quality.",
        "IT16": "Check expiry dates and remove affected products from shelves immediately. Review stock rotation and expiry controls.",
        "IT17": "Isolate the affected product or batch, preserve evidence and escalate to Merchandising and the relevant quality team.",
        "IT18": "Verify product packaging and allergen information. Escalate immediately for labelling correction and affected-stock review.",
        "IT19": "Audit shelf labels against POS prices and correct discrepancies.",
        "IT23": "Review order fulfilment and delivery logs. Identify the delay cause and coordinate corrective action with Supply Chain.",
        "IT24": "Audit picking and packing records, identify missing or incorrect items and correct the fulfilment process.",
        "IT26": "Reproduce the reported issue, inspect application logs and escalate the defect to the Digital team.",
        "IT27": "Verify the transaction and payment status. Reconcile the debit and coordinate resolution with the payment provider.",
        "IT28": "Review the refund or return record, identify the processing delay and complete the pending resolution.",
        "IT30": "Audit the billing transaction, correct any overcharge and review scanning, weighing or POS procedures."
    }

    recommendation = recommendations.get(
        issue_type_id,
        f"Investigate the reported issue, identify its root cause and implement corrective action through {owner_function}."
    )

    return recommendation


@app.get("/api/actions")
def get_actions(
    status: Optional[str] = None,
    severity: Optional[str] = None,
    store_id: Optional[str] = None,
    user=Depends(get_current_user)
):
    organization_id = user["organization_id"]

    conditions = ["a.organization_id = ?"]
    params = [organization_id]

    with get_db() as conn:

        roles = set(user.get("roles") or [])

        if "Admin" not in roles and "Department Manager" not in roles:
            conditions.append("""
                a.store_id IN (
                    SELECT store_id
                    FROM user_store_access
                    WHERE user_id = ?
                )
            """)
            params.append(user["id"])

        if status:
            if status not in ACTION_STATUSES:
                raise HTTPException(400, "Invalid action status.")
            conditions.append("a.status = ?")
            params.append(status)

        if severity:
            conditions.append("LOWER(a.severity) = ?")
            params.append(severity.lower())

        if store_id:
            conditions.append("a.store_id = ?")
            params.append(store_id)

        rows = conn.execute("""
            SELECT
                a.*,
                s.store_name,
                s.city,
                t.issue_type,
                t.owner_function AS department
            FROM action_items a
            LEFT JOIN stores s
                ON s.store_id = a.store_id
               AND s.organization_id = a.organization_id
            LEFT JOIN taxonomy t
                ON t.issue_type_id = a.issue_type_id
            WHERE """ + " AND ".join(conditions) + """
            ORDER BY
                CASE LOWER(a.severity)
                    WHEN 'critical' THEN 1
                    WHEN 'high' THEN 2
                    WHEN 'medium' THEN 3
                    ELSE 4
                END,
                a.updated_at DESC
        """, params).fetchall()

    return {
        "total": len(rows),
        "actions": [dict(row) for row in rows]
    }


@app.post("/api/actions/from-feedback")
def create_action_from_feedback(
    data: CreateActionRequest,
    user=Depends(get_current_user)
):
    organization_id = user["organization_id"]

    with get_db() as conn:

        feedback = conn.execute("""
            SELECT
                f.feedback_id,
                f.store_id,
                f.issue_type_id,
                f.severity,
                f.actionable,
                f.text,
                f.created_at,
                t.issue_type,
                t.owner_function,
                t.is_actionable_category
            FROM feedback f
            LEFT JOIN taxonomy t
                ON t.issue_type_id = f.issue_type_id
            WHERE f.feedback_id = ?
              AND f.organization_id = ?
        """, (
            data.feedback_id,
            organization_id
        )).fetchone()

        if not feedback:
            raise HTTPException(
                status_code=404,
                detail="Feedback not found in your organisation."
            )

        check_action_store_access(
            conn,
            user,
            feedback["store_id"]
        )

        if str(feedback["actionable"]).strip() != "1":
            raise HTTPException(
                status_code=400,
                detail="This feedback is not classified as actionable."
            )

        if str(feedback["is_actionable_category"]).strip() != "1":
            raise HTTPException(
                status_code=400,
                detail="This issue category is not actionable."
            )

        issue_type_id = feedback["issue_type_id"]
        issue_type = feedback["issue_type"] or issue_type_id
        owner_function = feedback["owner_function"] or "Store Ops"
        severity = (feedback["severity"] or "low").lower()

        recommendation = get_action_recommendation(
            issue_type_id,
            issue_type,
            owner_function
        )

        title = f"{issue_type} - {feedback['store_id']}"

        existing = conn.execute("""
            SELECT *
            FROM action_items
            WHERE organization_id = ?
              AND store_id = ?
              AND issue_type_id = ?
              AND status IN ('Open', 'Acknowledged', 'In Progress')
        """, (
            organization_id,
            feedback["store_id"],
            issue_type_id
        )).fetchone()

        if existing:
            source_ids = json.loads(
                existing["source_feedback_ids"] or "[]"
            )

            if data.feedback_id not in source_ids:
                source_ids.append(data.feedback_id)

            conn.execute("""
                UPDATE action_items
                SET recurrence_count = ?,
                    source_feedback_ids = ?,
                    updated_at = ?
                WHERE action_id = ?
                  AND organization_id = ?
            """, (
                len(source_ids),
                json.dumps(source_ids),
                datetime.now(timezone.utc).isoformat(),
                existing["action_id"],
                organization_id
            ))

            updated = conn.execute("""
                SELECT *
                FROM action_items
                WHERE action_id = ?
                  AND organization_id = ?
            """, (
                existing["action_id"],
                organization_id
            )).fetchone()

            return {
                "message": "Existing active action updated with recurring feedback.",
                "created": False,
                "action": dict(updated)
            }

        now = datetime.now(timezone.utc).isoformat()

        cursor = conn.execute("""
            INSERT INTO action_items (
                organization_id,
                store_id,
                issue_type_id,
                severity,
                title,
                description,
                recommended_action,
                assigned_team,
                status,
                source_feedback_ids,
                recurrence_count,
                created_by_user_id,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Open', ?, 1, ?, ?, ?)
        """, (
            organization_id,
            feedback["store_id"],
            issue_type_id,
            severity,
            title,
            feedback["text"],
            recommendation,
            owner_function,
            json.dumps([data.feedback_id]),
            user["id"],
            now,
            now
        ))

        action_id = cursor.lastrowid

        conn.execute("""
            INSERT INTO action_history (
                action_id,
                organization_id,
                actor_user_id,
                previous_status,
                new_status,
                note
            )
            VALUES (?, ?, ?, NULL, 'Open', ?)
        """, (
            action_id,
            organization_id,
            user["id"],
            "Action created from feedback " + data.feedback_id
        ))

        action = conn.execute("""
            SELECT *
            FROM action_items
            WHERE action_id = ?
              AND organization_id = ?
        """, (action_id, organization_id)).fetchone()

    return {
        "message": "Action created successfully.",
        "created": True,
        "action": dict(action)
    }

@app.post("/api/actions/generate-bulk")
def generate_bulk_actions(
    preview: bool = True,
    user=Depends(get_current_user)
):
    """
    Generate one historical-backlog action per store and actionable issue.
    Existing active actions are updated; resolved actions are left untouched.
    """

    organization_id = user["organization_id"]
    roles = set(user.get("roles") or [])

    if not roles.intersection({"Admin", "Department Manager"}):
        raise HTTPException(
            status_code=403,
            detail="Only Admins and Department Managers can generate bulk actions."
        )

    severity_rank = {
        "critical": 4,
        "high": 3,
        "medium": 2,
        "low": 1
    }

    def highest_severity(values):
        valid = [
            str(value or "low").strip().lower()
            for value in values
        ]
        return max(
            valid,
            key=lambda value: severity_rank.get(value, 1),
            default="low"
        )

    now = datetime.now(timezone.utc).isoformat()

    created_count = 0
    updated_count = 0
    unchanged_count = 0
    skipped_resolved = 0

    with get_db() as conn:

        # Fetch only actionable feedback belonging to this organisation.
        query = """
            SELECT
                f.feedback_id,
                f.store_id,
                f.issue_type_id,
                f.severity,
                f.text,
                f.created_at,
                t.issue_type,
                t.owner_function
            FROM feedback f
            INNER JOIN taxonomy t
                ON t.issue_type_id = f.issue_type_id
            WHERE f.organization_id = ?
              AND f.actionable = '1'
              AND t.is_actionable_category = '1'
              AND f.store_id IS NOT NULL
              AND TRIM(f.store_id) != ''
        """

        params = [organization_id]

        # Non-admin managers only process their permitted stores.
        if "Admin" not in roles and "Department Manager" not in roles:
            query += """
                AND f.store_id IN (
                    SELECT store_id
                    FROM user_store_access
                    WHERE user_id = ?
                )
            """
            params.append(user["id"])

        query += " ORDER BY f.created_at ASC"
        feedback_rows = conn.execute(
            query, params
        ).fetchall()

        if preview:
            preview_groups = {}

            for row in feedback_rows:
                key = (row["store_id"], row["issue_type_id"])
                preview_groups[key] = preview_groups.get(key, 0) + 1

            to_create = 0
            to_update = 0
            resolved = 0

            for (store_id, issue_type_id) in preview_groups:
                active = conn.execute("""
                    SELECT action_id
                    FROM action_items
                    WHERE organization_id = ?
                      AND store_id = ?
                      AND issue_type_id = ?
                      AND status IN ('Open', 'Acknowledged', 'In Progress')
                """, (organization_id, store_id, issue_type_id)).fetchone()

                if active:
                    to_update += 1
                    continue

                already_resolved = conn.execute("""
                    SELECT action_id
                    FROM action_items
                    WHERE organization_id = ?
                      AND store_id = ?
                      AND issue_type_id = ?
                      AND status = 'Resolved'
                    LIMIT 1
                """, (organization_id, store_id, issue_type_id)).fetchone()

                if already_resolved:
                    resolved += 1
                else:
                    to_create += 1

            return {
                "preview_only": True,
                "historical_backlog": True,
                "feedback_records": len(feedback_rows),
                "store_issue_groups": len(preview_groups),
                "actions_to_create": to_create,
                "existing_actions_to_update": to_update,
                "existing_actions_unchanged": 0,
                "resolved_actions_to_skip": resolved,
                "warning": "These are historical feedback patterns, not confirmed live incidents."
            }

        # Group feedback by store and issue category.
        groups = {}

        for row in feedback_rows:
            key = (row["store_id"], row["issue_type_id"])

            if key not in groups:
                groups[key] = {
                    "feedback_ids": [],
                    "severities": [],
                    "texts": [],
                    "issue_type": row["issue_type"] or row["issue_type_id"],
                    "owner_function": row["owner_function"] or "Store Ops"
                }

            group = groups[key]

            group["feedback_ids"].append(row["feedback_id"])
            group["severities"].append(row["severity"])

            if row["text"]:
                group["texts"].append(row["text"])

        # Process each store + issue combination.
        for (store_id, issue_type_id), group in groups.items():

            feedback_ids = list(dict.fromkeys(group["feedback_ids"]))
            source_ids_json = json.dumps(feedback_ids)

            issue_type = group["issue_type"]
            owner_function = group["owner_function"]

            severity = highest_severity(group["severities"])

            recommendation = get_action_recommendation(
                issue_type_id,
                issue_type,
                owner_function
            )

            title = f"{issue_type} - {store_id}"

            existing = conn.execute("""
                SELECT *
                FROM action_items
                WHERE organization_id = ?
                  AND store_id = ?
                  AND issue_type_id = ?
                  AND status IN ('Open', 'Acknowledged', 'In Progress')
            """, (
                organization_id,
                store_id,
                issue_type_id
            )).fetchone()

            if existing:

                try:
                    existing_ids = json.loads(
                        existing["source_feedback_ids"] or "[]"
                    )
                except (TypeError, ValueError):
                    existing_ids = []

                if not isinstance(existing_ids, list):
                    existing_ids = []

                merged_ids = list(dict.fromkeys(
                    existing_ids + feedback_ids
                ))

                added_ids = len(merged_ids) - len(existing_ids)

                old_severity = str(
                    existing["severity"] or "low"
                ).lower()

                final_severity = highest_severity(
                    [old_severity, severity]
                )

                if added_ids > 0 or final_severity != old_severity:

                    conn.execute("""
                        UPDATE action_items
                        SET source_feedback_ids = ?,
                            recurrence_count = ?,
                            severity = ?,
                            updated_at = ?
                        WHERE action_id = ?
                          AND organization_id = ?
                    """, (
                        json.dumps(merged_ids),
                        len(merged_ids),
                        final_severity,
                        now,
                        existing["action_id"],
                        organization_id
                    ))

                    updated_count += 1

                    conn.execute("""
                        INSERT INTO action_history (
                            action_id,
                            organization_id,
                            actor_user_id,
                            previous_status,
                            new_status,
                            note,
                            changed_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (
                        existing["action_id"],
                        organization_id,
                        user["id"],
                        existing["status"],
                        existing["status"],
                        (
                            "Historical backlog generation: merged "
                            f"{added_ids} additional feedback records. "
                            "Review current conditions before treating "
                            "these records as live incidents."
                        ),
                        now
                    ))

                else:
                    unchanged_count += 1

                continue

            # Do not automatically reopen a resolved action.
            resolved = conn.execute("""
                SELECT action_id
                FROM action_items
                WHERE organization_id = ?
                  AND store_id = ?
                  AND issue_type_id = ?
                  AND status = 'Resolved'
                ORDER BY resolved_at DESC
                LIMIT 1
            """, (
                organization_id,
                store_id,
                issue_type_id
            )).fetchone()

            if resolved:
                skipped_resolved += 1
                continue

            # Create a new action, explicitly labelled as historical backlog.
            description = (
                "HISTORICAL BACKLOG — generated from "
                f"{len(feedback_ids)} actionable feedback records. "
                "This does not confirm that the issue is still occurring. "
                "Review recent conditions before assigning or acting."
            )

            cursor = conn.execute("""
                INSERT INTO action_items (
                    organization_id,
                    store_id,
                    issue_type_id,
                    severity,
                    title,
                    description,
                    recommended_action,
                    assigned_team,
                    status,
                    source_feedback_ids,
                    recurrence_count,
                    created_by_user_id,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Open', ?, ?, ?, ?, ?)
            """, (
                organization_id,
                store_id,
                issue_type_id,
                severity,
                title,
                description,
                recommendation,
                owner_function,
                source_ids_json,
                len(feedback_ids),
                user["id"],
                now,
                now
            ))

            action_id = cursor.lastrowid

            conn.execute("""
                INSERT INTO action_history (
                    action_id,
                    organization_id,
                    actor_user_id,
                    previous_status,
                    new_status,
                    note,
                    changed_at
                )
                VALUES (?, ?, ?, NULL, 'Open', ?, ?)
            """, (
                action_id,
                organization_id,
                user["id"],
                (
                    "Historical backlog action generated from "
                    f"{len(feedback_ids)} actionable feedback records. "
                    "Current status requires human review."
                ),
                now
            ))

            created_count += 1

    return {
        "message": "Bulk historical backlog generation completed.",
        "organization_id": organization_id,
        "groups_processed": len(groups),
        "actions_created": created_count,
        "existing_actions_updated": updated_count,
        "existing_actions_unchanged": unchanged_count,
        "resolved_actions_skipped": skipped_resolved,
        "historical_backlog": True
    }



@app.patch("/api/actions/{action_id}")
def update_action(
    action_id: int,
    data: UpdateActionRequest,
    user=Depends(get_current_user)
):
    organization_id = user["organization_id"]

    with get_db() as conn:

        action = conn.execute("""
            SELECT *
            FROM action_items
            WHERE action_id = ?
              AND organization_id = ?
        """, (action_id, organization_id)).fetchone()

        if not action:
            raise HTTPException(
                status_code=404,
                detail="Action not found."
            )

        check_action_store_access(
            conn,
            user,
            action["store_id"]
        )

        if data.status is None and data.assigned_team is None:
            raise HTTPException(
                status_code=400,
                detail="Provide a status or assigned team to update."
            )

        old_status = action["status"]
        new_status = data.status or old_status

        if new_status not in ACTION_STATUSES:
            raise HTTPException(
                status_code=400,
                detail="Invalid action status."
            )

        allowed_transitions = {
            "Open": ["Acknowledged"],
            "Acknowledged": ["In Progress"],
            "In Progress": ["Resolved"],
            "Resolved": []
        }

        if data.status and new_status != old_status:
            if new_status not in allowed_transitions[old_status]:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid status transition: {old_status} to {new_status}."
                )

        if new_status == "Resolved" and not (
            data.note and data.note.strip()
        ):
            raise HTTPException(
                status_code=400,
                detail="A resolution note is required before resolving an action."
            )

        now = datetime.now(timezone.utc).isoformat()

        assigned_team = (
            data.assigned_team.strip()
            if data.assigned_team is not None
            else action["assigned_team"]
        )

        if data.assigned_team is not None and not assigned_team:
            raise HTTPException(
                status_code=400,
                detail="Assigned team cannot be empty."
            )

        acknowledged_at = action["acknowledged_at"]
        started_at = action["started_at"]
        resolved_at = action["resolved_at"]
        acknowledged_by = action["acknowledged_by_user_id"]
        resolved_by = action["resolved_by_user_id"]
        resolution_note = action["resolution_note"]

        if new_status == "Acknowledged" and old_status != new_status:
            acknowledged_at = now
            acknowledged_by = user["id"]

        if new_status == "In Progress":
            started_at = now

        if new_status == "Resolved":
            resolved_at = now
            resolved_by = user["id"]
            resolution_note = data.note.strip()

        conn.execute("""
            UPDATE action_items
            SET status = ?,
                assigned_team = ?,
                acknowledged_at = ?,
                acknowledged_by_user_id = ?,
                started_at = ?,
                resolved_at = ?,
                resolved_by_user_id = ?,
                resolution_note = ?,
                updated_at = ?
            WHERE action_id = ?
              AND organization_id = ?
        """, (
            new_status,
            assigned_team,
            acknowledged_at,
            acknowledged_by,
            started_at,
            resolved_at,
            resolved_by,
            resolution_note,
            now,
            action_id,
            organization_id
        ))

        conn.execute("""
            INSERT INTO action_history (
                action_id,
                organization_id,
                actor_user_id,
                previous_status,
                new_status,
                note
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            action_id,
            organization_id,
            user["id"],
            old_status,
            new_status,
            data.note
        ))

        updated = conn.execute("""
            SELECT *
            FROM action_items
            WHERE action_id = ?
              AND organization_id = ?
        """, (action_id, organization_id)).fetchone()

    return {
        "message": "Action updated successfully.",
        "action": dict(updated)
    }


@app.get("/api/actions/{action_id}/history")
def get_action_history(
    action_id: int,
    user=Depends(get_current_user)
):
    organization_id = user["organization_id"]

    with get_db() as conn:

        action = conn.execute("""
            SELECT action_id, store_id
            FROM action_items
            WHERE action_id = ?
              AND organization_id = ?
        """, (action_id, organization_id)).fetchone()

        if not action:
            raise HTTPException(
                status_code=404,
                detail="Action not found."
            )

        check_action_store_access(
            conn,
            user,
            action["store_id"]
        )

        rows = conn.execute("""
            SELECT
                h.history_id,
                h.action_id,
                h.previous_status,
                h.new_status,
                h.note,
                h.changed_at,
                u.name AS changed_by
            FROM action_history h
            LEFT JOIN users u
                ON u.id = h.actor_user_id
            WHERE h.action_id = ?
              AND h.organization_id = ?
            ORDER BY h.changed_at DESC, h.history_id DESC
        """, (
            action_id,
            organization_id
        )).fetchall()

    return {
        "total": len(rows),
        "history": [dict(row) for row in rows]
    }


# ============================================================
# END ACTION CENTER
# ============================================================
