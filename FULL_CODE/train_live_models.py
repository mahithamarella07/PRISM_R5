
import re
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.svm import LinearSVC
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score
from sklearn.metrics.pairwise import cosine_similarity

warnings.filterwarnings("ignore")

# ============================================================
# PATHS
# ============================================================

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

MODEL_DIR = Path(__file__).resolve().parent / "models"
MODEL_DIR.mkdir(parents=True, exist_ok=True)

MODEL_PATH = MODEL_DIR / "prism_live_models.joblib"

SEVERITY_ORDER = ["low", "medium", "high", "critical"]

CRITICAL_PATTERNS = [
    r"\b(hospital|hospitalized|hospitalised|ambulance)\b",
    r"\b(allergic reaction|anaphylaxis|couldn't breathe|cannot breathe)\b",
    r"\b(food poisoning|vomiting after eating|severe illness)\b",
    r"\b(assaulted|physically attacked|sexual harassment)\b",
    r"\b(injured badly|serious injury)\b",
]

RANDOM_STATE = 42
VALIDATION_SIZE = 0.20

# Calibrate rejection thresholds using the lower tail
# of held-out in-domain examples.
REJECTION_QUANTILE = 0.05


# ============================================================
# FEATURE ENGINEERING
# ============================================================

def make_features():

    return ColumnTransformer(
        transformers=[
            (
                "word",
                TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 2),
                    min_df=2,
                    max_features=100000,
                    sublinear_tf=True,
                    strip_accents="unicode",
                ),
                "text",
            ),
            (
                "char",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    min_df=2,
                    max_features=120000,
                    sublinear_tf=True,
                ),
                "text",
            ),
            (
                "channel",
                OneHotEncoder(handle_unknown="ignore"),
                ["channel"],
            ),
            (
                "rating",
                Pipeline([
                    (
                        "imputer",
                        SimpleImputer(
                            strategy="constant",
                            fill_value=-1,
                        ),
                    )
                ]),
                ["rating"],
            ),
        ],
        remainder="drop",
    )


def make_classifier():

    return Pipeline([
        ("features", make_features()),
        (
            "classifier",
            LinearSVC(
                C=1.0,
                class_weight="balanced",
                random_state=RANDOM_STATE,
                max_iter=5000,
            ),
        ),
    ])


# ============================================================
# LOAD TRAINING DATA
# ============================================================

def load_training_data():

    feedback = pd.read_csv(DATA / "feedback.csv")
    labels = pd.read_csv(DATA / "feedback_labels_train.csv")
    taxonomy = pd.read_csv(DATA / "issue_taxonomy.csv")

    feedback["text"] = (
        feedback["text"]
        .fillna("")
        .astype(str)
    )

    feedback["channel"] = (
        feedback["channel"]
        .fillna("unknown")
        .astype(str)
    )

    feedback["rating"] = pd.to_numeric(
        feedback["rating"],
        errors="coerce",
    )

    train = labels.merge(
        feedback[
            ["feedback_id", "text", "channel", "rating"]
        ],
        on="feedback_id",
        how="inner",
        validate="one_to_one",
    )

    if len(train) != len(labels):
        raise ValueError(
            f"Label mismatch: {len(labels)} labels but "
            f"only {len(train)} matched feedback records."
        )

    if len(train) == 0:
        raise ValueError("No training records found.")

    train["text"] = train["text"].fillna("").astype(str)

    train = train[
        train["text"].str.strip().str.len() > 0
    ].copy()

    if train.empty:
        raise ValueError("No non-empty training feedback found.")

    return train, taxonomy


# ============================================================
# TRAIN AND CALIBRATE ISSUE CLASSIFIER
# ============================================================

def train_issue_classifier(train):

    print("\nPreparing stratified issue validation split...")

    X = train[
        ["text", "channel", "rating"]
    ]

    y = train["issue_type_id"].astype(str)

    X_train, X_valid, y_train, y_valid = train_test_split(
        X,
        y,
        test_size=VALIDATION_SIZE,
        random_state=RANDOM_STATE,
        stratify=y,
    )

    print(f"Issue training records: {len(X_train):,}")
    print(f"Issue validation records: {len(X_valid):,}")

    model = make_classifier()

    print("\nTraining issue classifier...")
    model.fit(X_train, y_train)

    predictions = model.predict(X_valid)

    validation_accuracy = accuracy_score(
        y_valid,
        predictions,
    )

    print(
        f"Issue validation accuracy: {validation_accuracy:.4f}"
    )

    # Only correctly classified validation examples are used
    # to calibrate the in-domain rejection thresholds.
    correct_mask = (
        predictions == y_valid.to_numpy()
    )

    if correct_mask.sum() < 30:
        raise ValueError(
            "Too few correctly classified validation records "
            "for reliable threshold calibration."
        )

    X_correct = X_valid.iloc[
        np.where(correct_mask)[0]
    ]

    # --------------------------------------------------------
    # TOP-1 VS TOP-2 DECISION MARGIN
    # --------------------------------------------------------

    print("\nCalibrating decision-margin threshold...")

    decision_scores = model.decision_function(X_correct)

    if decision_scores.ndim == 1:
        margins = 2 * np.abs(decision_scores)
    else:
        sorted_scores = np.sort(
            decision_scores,
            axis=1
        )

        margins = (
            sorted_scores[:, -1]
            - sorted_scores[:, -2]
        )

    margin_threshold = float(
        np.quantile(
            margins,
            REJECTION_QUANTILE
        )
    )

    # --------------------------------------------------------
    # TEXT SIMILARITY CALIBRATION
    # --------------------------------------------------------

    print("Calibrating text-similarity threshold...")

    feature_transformer = model.named_steps["features"]

    training_vectors = feature_transformer.transform(X_train)

    validation_vectors = feature_transformer.transform(
        X_correct
    )

    similarities = cosine_similarity(
        validation_vectors,
        training_vectors,
        dense_output=True
    )

    maximum_similarities = similarities.max(axis=1)

    similarity_threshold = float(
        np.quantile(
            maximum_similarities,
            REJECTION_QUANTILE
        )
    )

    rejection_config = {
        "decision_margin_threshold": margin_threshold,
        "similarity_threshold": similarity_threshold,
        "calibration_quantile": REJECTION_QUANTILE,
        "validation_accuracy": float(validation_accuracy),
        "validation_records": len(X_valid),
        "correct_validation_records": int(correct_mask.sum()),
        "reference_vectors": training_vectors,
    }

    print("\nRejection calibration completed.")

    print(
        "Decision margin threshold:",
        round(margin_threshold, 6)
    )

    print(
        "Similarity threshold:",
        round(similarity_threshold, 6)
    )

    return model, rejection_config, len(X_train)



# ============================================================
# TRAIN SEVERITY AND ACTIONABILITY CLASSIFIERS
# ============================================================

def train_auxiliary_models(train):

    models = {}

    X = train[
        ["text", "channel", "rating"]
    ]

    targets = [
        "severity",
        "actionable",
    ]

    for target in targets:

        print(f"\nTraining {target} classifier...")

        model = make_classifier()

        model.fit(
            X,
            train[target].astype(str),
        )

        models[target] = model

        print("Training completed.")

        print(
            "Classes learned:",
            len(model.named_steps["classifier"].classes_),
        )

    return models


# ============================================================
# SAVE TAXONOMY
# ============================================================

def prepare_taxonomy(taxonomy):

    taxonomy = taxonomy.fillna("")

    result = {}

    for _, row in taxonomy.iterrows():

        issue_id = str(row["issue_type_id"])

        result[issue_id] = {
            "issue_type": str(row["issue_type"]),
            "description": str(row["description"]),
            "owner_function": str(row["owner_function"]),
            "policy_severity_floor": str(
                row["policy_severity_floor"]
            ).lower(),
            "is_actionable_category": int(
                row["is_actionable_category"]
            ),
        }

    return result


# ============================================================
# MAIN
# ============================================================

def main():

    print("=" * 60)
    print("PRISM LIVE MODEL TRAINING")
    print("=" * 60)

    train, taxonomy = load_training_data()

    print(f"\nTotal training records: {len(train):,}")
    print(f"Taxonomy categories: {len(taxonomy)}")

    # Train issue model and calibrate rejection.
    issue_model, rejection_config, issue_train_count = (
        train_issue_classifier(train)
    )

    # Train severity and actionability on all available records.
    auxiliary_models = train_auxiliary_models(train)

    models = {
        "issue_type_id": issue_model,
        "severity": auxiliary_models["severity"],
        "actionable": auxiliary_models["actionable"],
    }

    bundle = {
        "models": models,
        "taxonomy": prepare_taxonomy(taxonomy),
        "severity_order": SEVERITY_ORDER,
        "critical_patterns": CRITICAL_PATTERNS,
        "training_records": len(train),
        "issue_model_training_records": issue_train_count,
        "feature_version": "prism_tfidf_v2",
        "issue_rejection": rejection_config,
    }

    joblib.dump(bundle, MODEL_PATH)

    print("\n" + "=" * 60)
    print("MODEL TRAINING COMPLETED")
    print("=" * 60)

    print(f"\nSaved model bundle:\n{MODEL_PATH}")

    print("\nModels saved:")

    for name in models:
        print(f" - {name}")

    print("\nTaxonomy categories:", len(bundle["taxonomy"]))

    print("\nValidation accuracy:")
    print(
        round(
            rejection_config["validation_accuracy"],
            4,
        )
    )

    print("\nRejection thresholds:")
    print(
        "Decision score:",
        round(
            rejection_config["decision_margin_threshold"],
            6,
        ),
    )
    print(
        "Text similarity:",
        round(
            rejection_config["similarity_threshold"],
            6,
        ),
    )


if __name__ == "__main__":
    main()
