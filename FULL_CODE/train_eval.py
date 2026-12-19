
import os
import re
import warnings
import pandas as pd
import numpy as np

from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.svm import LinearSVC
from sklearn.metrics import f1_score, classification_report

warnings.filterwarnings("ignore")

# ============================================================
# PRISM R5 - BASELINE + CRITICAL RISK EXPERIMENT
# ============================================================

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

FEEDBACK_FILE = os.path.join(DATA, "feedback.csv")
LABELS_FILE = os.path.join(DATA, "feedback_labels_train.csv")
TAXONOMY_FILE = os.path.join(DATA, "issue_taxonomy.csv")

SEVERITY_ORDER = {
    "low": 0,
    "medium": 1,
    "high": 2,
    "critical": 3
}

print("\n" + "=" * 70)
print("PRISM R5 | CRITICAL RISK DETECTION EXPERIMENT")
print("=" * 70)


# ------------------------------------------------------------
# 1. LOAD DATA
# ------------------------------------------------------------

print("\n[1/8] Loading dataset...")

feedback = pd.read_csv(FEEDBACK_FILE)
labels = pd.read_csv(LABELS_FILE)
taxonomy = pd.read_csv(TAXONOMY_FILE)

df = feedback.merge(labels, on="feedback_id", how="inner")

df["created_at"] = pd.to_datetime(
    df["created_at"], errors="coerce"
)

df["text"] = df["text"].fillna("").astype(str)
df["channel"] = df["channel"].fillna("unknown").astype(str)
df["rating"] = pd.to_numeric(df["rating"], errors="coerce")

df = df.dropna(subset=["created_at"]).copy()

print("Feedback records:", len(feedback))
print("Labeled records:", len(labels))
print("Matched records:", len(df))


# ------------------------------------------------------------
# 2. CHRONOLOGICAL SPLIT
# ------------------------------------------------------------

print("\n[2/8] Creating chronological split...")

split_date = pd.Timestamp("2026-06-08")

train = df[df["created_at"] < split_date].copy()
valid = df[df["created_at"] >= split_date].copy()

print("Training records:", len(train))
print("Validation records:", len(valid))

if len(train) == 0 or len(valid) == 0:
    raise ValueError("Training or validation split is empty.")


# ------------------------------------------------------------
# 3. FEATURE ENGINEERING
# ------------------------------------------------------------

print("\n[3/8] Preparing ML features...")


def build_pipeline():

    features = ColumnTransformer(
        transformers=[
            (
                "word_features",
                TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 2),
                    min_df=2,
                    max_features=150000,
                    sublinear_tf=True,
                    strip_accents="unicode"
                ),
                "text"
            ),
            (
                "character_features",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    min_df=2,
                    max_features=180000,
                    sublinear_tf=True
                ),
                "text"
            ),
            (
                "channel_features",
                OneHotEncoder(handle_unknown="ignore"),
                ["channel"]
            ),
            (
                "rating_features",
                SimpleImputer(
                    strategy="constant",
                    fill_value=-1,
                    add_indicator=True
                ),
                ["rating"]
            )
        ],
        remainder="drop"
    )

    return Pipeline([
        ("features", features),
        (
            "classifier",
            LinearSVC(
                C=1.0,
                class_weight="balanced",
                random_state=42,
                max_iter=5000
            )
        )
    ])


# ------------------------------------------------------------
# 4. TRAIN THREE CLASSIFIERS
# ------------------------------------------------------------

print("\n[4/8] Training ML classifiers...")

targets = [
    "issue_type_id",
    "severity",
    "actionable"
]

models = {}
predictions = {}

X_train = train[["text", "channel", "rating"]]
X_valid = valid[["text", "channel", "rating"]]


for target in targets:

    print("\nTraining:", target)

    model = build_pipeline()

    # Test class balancing only for issue and actionability.
    # Severity uses unweighted classes in this experiment.
    if target == "severity":
        model.set_params(
            classifier__class_weight=None
        )

    model.fit(
        X_train,
        train[target].astype(str)
    )

    predictions[target] = model.predict(X_valid)
    models[target] = model

    print("Classes:", train[target].nunique())
    print("Predictions:", len(predictions[target]))



# ------------------------------------------------------------
# 5. APPLY EXISTING TAXONOMY FLOORS
# ------------------------------------------------------------

print("\n[5/8] Applying taxonomy severity floors...")

taxonomy["issue_type_id"] = (
    taxonomy["issue_type_id"].astype(str)
)

taxonomy["policy_severity_floor"] = (
    taxonomy["policy_severity_floor"]
    .astype(str)
    .str.lower()
)

severity_floors = dict(
    zip(
        taxonomy["issue_type_id"],
        taxonomy["policy_severity_floor"]
    )
)

issue_pred = predictions["issue_type_id"]
severity_pred_raw = predictions["severity"]

severity_pred_baseline = []

for issue, severity in zip(issue_pred, severity_pred_raw):

    issue = str(issue)
    severity = str(severity).lower()

    floor = severity_floors.get(issue, "low")

    if severity not in SEVERITY_ORDER:
        severity = "low"

    if floor not in SEVERITY_ORDER:
        floor = "low"

    if SEVERITY_ORDER[severity] < SEVERITY_ORDER[floor]:
        severity = floor

    severity_pred_baseline.append(severity)

severity_pred_baseline = np.array(severity_pred_baseline)


# ------------------------------------------------------------
# 6. CRITICAL RISK DETECTION RULES
# ------------------------------------------------------------

print("\n[6/8] Initializing critical risk detection layer...")

# These patterns are deliberately focused on actual harm,
# imminent danger, or explicit serious safety exposure.
# They are an experiment, not a replacement for ML.

ALLERGEN_TERMS = re.compile(
    r"\b("
    r"allerg\w*|allergic|allergy|"
    r"sesame|soy|soya|milk solids|milk|"
    r"peanut|nuts|nut|egg|gluten|"
    r"dairy|wheat"
    r")\b",
    re.IGNORECASE
)

UNDECLARED_PATTERN = re.compile(
    r"("
    r"not declared|undeclared|not listed|"
    r"missing from (the )?label|"
    r"does not declare|doesn't declare|"
    r"not mentioned on (the )?label|"
    r"label.{0,70}(not|no|missing|nahi|nhi|illa|illai)|"
    r"(label|ingredient list).{0,70}"
    r"(nahi|nhi|illa|illai|pannala|"
    r"likha nahi|mention nahi|"
    r"kahin nahi likha)|"
    r"declare.{0,30}(pannala|nahi|nhi)|"
    r"label.{0,50}no gluten.{0,70}"
    r"(contains|present|inside|ula|irundhuchu|irukku)"
    r")",
    re.IGNORECASE
)

ALLERGIC_REACTION_PATTERN = re.compile(
    r"("
    r"allergic reaction|allergy reaction|"
    r"anaphylaxis|anaphylactic|"
    r"broke out in rashes|"
    r"rash(es)? after|"
    r"rashes.{0,50}(after|saapitta|khaya|eating)|"
    r"swelling after|"
    r"allergy.{0,50}(reaction|hua|gaya|vandhuchu)|"
    r"(saapitta|saapittu|khaya|khaane ke baad)"
    r".{0,100}(rash|allergy|swelling)|"
    r"(rash|allergy|swelling)"
    r".{0,100}(saapitta|saapittu|khaya|khaane ke baad)"
    r")",
    re.IGNORECASE
)

FOOD_ILLNESS_PATTERN = re.compile(
    r"("
    r"food poisoning|food poison|"
    r"stomach infection|"
    r"food[- ]borne illness|"
    r"vomiting after|"
    r"diarrh(o)?ea after|"
    r"fell sick after eating|"
    r"got sick after eating|"
    r"got ill after eating|"
    r"family.{0,50}(food poisoning|sick|vomit)|"
    r"(khaya|khane|khaane|khane ke baad|"
    r"khaya to|saapitta|saapittu|khaun|khalla)"
    r".{0,100}(infection|beemar|bimar|"
    r"ulti|ulati|vomit|food poisoning|"
    r"potala infection|pot bighad)|"
    r"(infection|beemar|bimar|ulti|vomit)"
    r".{0,100}(khaya|khane|saapitta|saapittu|khaun)"
    r")",
    re.IGNORECASE
)

HOSPITAL_OR_SERIOUS_HARM_PATTERN = re.compile(
    r"\b("
    r"hospital|hospitalised|hospitalized|"
    r"admitted|stitches|emergency room|"
    r"doctor confirmed|doctor said|"
    r"needed medical attention"
    r")\b|"
    r"(hospital le jaana|hospital jana|"
    r"doctor ke paas|doctor kade)",
    re.IGNORECASE
)

NEAR_SWALLOW_PATTERN = re.compile(
    r"("
    r"almost swallowed|nearly swallowed|"
    r"about to swallow|"
    r"nigalne hi wali|nigalne wala|"
    r"nigalne hi tha|"
    r"swallow karne hi|"
    r"gilnara[ch]? hoti|"
    r"mulgi.{0,50}gil|"
    r"majhi mulgi.{0,50}gil"
    r")",
    re.IGNORECASE
)

FOREIGN_OBJECT_PATTERN = re.compile(
    r"\b(pin|needle|metal piece|glass piece|"
    r"sharp metal|blade|stone|wire)\b|"
    r"(metal.{0,20}piece|pin hoti|"
    r"besan.{0,30}pin|atta.{0,30}pin)",
    re.IGNORECASE
)

PHYSICAL_ASSAULT_PATTERN = re.compile(
    r"("
    r"grabbed my hand|grabbed her hand|"
    r"grabbed his hand|"
    r"physical assault|physically assaulted|"
    r"manhandled|slapped me|hit me|"
    r"punched me|pushed me|shoved me|"
    r"haath pakad|haath pakda|"
    r"dhakka diya|dhakka mara|"
    r"maar(peet)? ki|"
    r"security.{0,50}pushed|"
    r"guard.{0,50}pushed"
    r")",
    re.IGNORECASE
)

PEST_EXPOSURE_PATTERN = re.compile(
    r"("
    r"(rat|rats|cockroach|cockroaches|"
    r"mouse|mice|pest|pests)"
    r".{0,100}"
    r"(food|bread|bakery|mithai|sweet|"
    r"display|tray|packing|packed|serving|selling)|"
    r"(food|bread|bakery|mithai|sweet|"
    r"display|tray)"
    r".{0,100}"
    r"(rat|rats|cockroach|cockroaches|"
    r"mouse|mice|pest|pests)"
    r")",
    re.IGNORECASE
)


def critical_risk_check(text):

    text = str(text).lower()

    # Explicit physical harm or assault
    if PHYSICAL_ASSAULT_PATTERN.search(text):
        return "physical_assault_or_aggression"

    # Actual allergic reaction
    if ALLERGIC_REACTION_PATTERN.search(text):
        return "actual_allergic_reaction"

    # Undeclared allergen / dangerous ingredient mismatch
    if (
        ALLERGEN_TERMS.search(text)
        and UNDECLARED_PATTERN.search(text)
    ):
        return "undeclared_allergen_or_label_mismatch"

    # Food poisoning or illness after consumption
    if FOOD_ILLNESS_PATTERN.search(text):
        return "foodborne_illness"

    # Hospitalisation or serious medical harm in a food complaint
    if (
        HOSPITAL_OR_SERIOUS_HARM_PATTERN.search(text)
        and re.search(
            r"(food|ate|eating|eaten|expired|"
            r"khaya|khane|saapitta|saapittu|"
            r"khaun|khalla|product)",
            text
        )
    ):
        return "serious_medical_harm"

    # Foreign object with immediate swallowing danger
    if (
        FOREIGN_OBJECT_PATTERN.search(text)
        and NEAR_SWALLOW_PATTERN.search(text)
    ):
        return "foreign_object_imminent_ingestion"
    # Direct rodent contact with food during handling
    if (
        re.search(r"\b(rat|mouse|rodent)\b", text)
        and re.search(
            r"\b(jumped\w*|ran|crawled|fell|came out)\b",
            text
        )
        and re.search(
            r"\b(food|bread|bakery|display|packing|packed)\b",
            text
        )
    ):
        return "direct_rodent_food_contamination"
    return None


# ------------------------------------------------------------
# 7. EVALUATE BASELINE AND EXPERIMENT
# ------------------------------------------------------------

print("\n[7/8] Comparing baseline and critical-risk experiment...")

y_issue = valid["issue_type_id"].astype(str)
y_severity = valid["severity"].astype(str).str.lower()
y_actionable = valid["actionable"].astype(str)

actionable_pred = predictions["actionable"]

# Preserve original baseline.
severity_pred_experiment = severity_pred_baseline.copy()

risk_reasons = []

for i, text in enumerate(valid["text"].tolist()):

    reason = critical_risk_check(text)
    risk_reasons.append(reason)

    if reason is not None:
        severity_pred_experiment[i] = "critical"

# Calculate baseline metrics.
issue_macro = f1_score(
    y_issue,
    issue_pred,
    average="macro",
    zero_division=0
)

severity_baseline_f1 = f1_score(
    y_severity,
    severity_pred_baseline,
    average="weighted",
    zero_division=0
)

actionable_f1 = f1_score(
    y_actionable,
    actionable_pred,
    pos_label="1",
    average="binary",
    zero_division=0
)

baseline_score = (
    0.50 * issue_macro
    + 0.25 * severity_baseline_f1
    + 0.25 * actionable_f1
)

# Calculate experimental metrics.
severity_experiment_f1 = f1_score(
    y_severity,
    severity_pred_experiment,
    average="weighted",
    zero_division=0
)

experiment_score = (
    0.50 * issue_macro
    + 0.25 * severity_experiment_f1
    + 0.25 * actionable_f1
)

baseline_critical_f1 = f1_score(
    y_severity,
    severity_pred_baseline,
    labels=["critical"],
    average="macro",
    zero_division=0
)

experiment_critical_f1 = f1_score(
    y_severity,
    severity_pred_experiment,
    labels=["critical"],
    average="macro",
    zero_division=0
)

print("\n" + "=" * 70)
print("BASELINE VS EXPERIMENTAL RESULTS")
print("=" * 70)

print("\nISSUE TYPE MACRO F1:", round(issue_macro, 4))
print("ACTIONABILITY F1:", round(actionable_f1, 4))

print("\nBASELINE")
print("Severity weighted F1:", round(severity_baseline_f1, 4))
print("Critical F1:", round(baseline_critical_f1, 4))
print("Classification score:", round(baseline_score, 4))

print("\nEXPERIMENTAL CRITICAL RISK LAYER")
print("Severity weighted F1:", round(severity_experiment_f1, 4))
print("Critical F1:", round(experiment_critical_f1, 4))
print("Classification score:", round(experiment_score, 4))

print("\nScore change:", round(experiment_score - baseline_score, 4))
print(
    "Severity weighted F1 change:",
    round(severity_experiment_f1 - severity_baseline_f1, 4)
)

# ------------------------------------------------------------
# 8. DIAGNOSTICS AND FALSE-POSITIVE INSPECTION
# ------------------------------------------------------------

print("\n" + "=" * 70)
print("CRITICAL RISK RULE DIAGNOSTICS")
print("=" * 70)

diagnostics = valid.copy()

diagnostics["actual_severity"] = y_severity.values
diagnostics["baseline_severity"] = severity_pred_baseline
diagnostics["experimental_severity"] = severity_pred_experiment
diagnostics["risk_reason"] = risk_reasons
diagnostics["predicted_issue"] = issue_pred
diagnostics["raw_severity"] = severity_pred_raw

print("\nREMAINING FALSE POSITIVE — RAW MODEL CHECK")

check = diagnostics[
    (diagnostics["experimental_severity"] == "critical")
    & (diagnostics["actual_severity"] != "critical")
]

for _, row in check.iterrows():
    print("Feedback ID:", row["feedback_id"])
    print("Actual:", row["actual_severity"])
    print("Raw ML prediction:", row["raw_severity"])
    print("After taxonomy floor:", row["baseline_severity"])
    print("Final experimental:", row["experimental_severity"])
    print("Predicted issue:", row["predicted_issue"])
    print("Taxonomy floor:", severity_floors.get(
        str(row["predicted_issue"]), "low"
    ))
print("\nMISSED ACTUAL CRITICAL RECORDS")

missed_critical = diagnostics[
    (diagnostics["actual_severity"] == "critical")
    & (diagnostics["experimental_severity"] != "critical")
]

if len(missed_critical) == 0:
    print("No missed critical records.")
else:
    for _, row in missed_critical.iterrows():
        print("\n--------------------------------")
        print("Feedback ID:", row["feedback_id"])
        print("Actual severity:", row["actual_severity"])
        print("Baseline severity:", row["baseline_severity"])
        print("Experimental severity:", row["experimental_severity"])
        print("Issue:", row["issue_type_id"])
        print("Predicted issue:", row["predicted_issue"])
        print("Text:", str(row["text"])[:700])
actual_critical = (
    diagnostics["actual_severity"] == "critical"
)

baseline_critical = (
    diagnostics["baseline_severity"] == "critical"
)

experiment_critical = (
    diagnostics["experimental_severity"] == "critical"
)

rule_triggered = diagnostics["risk_reason"].notna()

print("\nActual critical records:", int(actual_critical.sum()))
print("Baseline critical predictions:", int(baseline_critical.sum()))
print("Experimental critical predictions:", int(experiment_critical.sum()))
print("Records triggered by risk rules:", int(rule_triggered.sum()))

print("\nBASELINE CRITICAL RECALL:",
      round(
          (baseline_critical & actual_critical).sum()
          / max(actual_critical.sum(), 1),
          4
      ))

print("EXPERIMENTAL CRITICAL RECALL:",
      round(
          (experiment_critical & actual_critical).sum()
          / max(actual_critical.sum(), 1),
          4
      ))

print("\nRULE TRIGGERS BY REASON")

trigger_counts = (
    diagnostics.loc[rule_triggered, "risk_reason"]
    .value_counts()
)

if len(trigger_counts):
    print(trigger_counts.to_string())
else:
    print("No rules triggered.")

print("\nNEWLY FLAGGED CRITICAL RECORDS")

newly_flagged = diagnostics[
    (diagnostics["experimental_severity"] == "critical")
    & (diagnostics["baseline_severity"] != "critical")
]

if len(newly_flagged) == 0:

    print("No new critical predictions.")

else:

    for _, row in newly_flagged.iterrows():

        print("\n--------------------------------")
        print("Feedback ID:", row["feedback_id"])
        print("Actual severity:", row["actual_severity"])
        print("Baseline severity:", row["baseline_severity"])
        print("Experimental severity:", row["experimental_severity"])
        print("Issue:", row["issue_type_id"])
        print("Predicted issue:", row["predicted_issue"])
        print("Rule reason:", row["risk_reason"])
        print("Text:", str(row["text"])[:500])

print("\nFALSE POSITIVE CRITICAL PREDICTIONS")

false_critical = diagnostics[
    (diagnostics["experimental_severity"] == "critical")
    & (diagnostics["actual_severity"] != "critical")
]

for _, row in false_critical.iterrows():
    print("\n------------------------------")
    print("Feedback ID:", row["feedback_id"])
    print("Actual severity:", row["actual_severity"])
    print("Predicted severity:", row["experimental_severity"])
    print("Rule:", row["risk_reason"])
    print("Text:", str(row["text"])[:700])
print("\n" + "=" * 70)
print("EXPERIMENTAL SEVERITY CLASSIFICATION REPORT")
print("=" * 70)

print(
    classification_report(
        y_severity,
        severity_pred_experiment,
        zero_division=0
    )
)

print("\n" + "=" * 70)
print("EXPERIMENTAL SEVERITY CONFUSION MATRIX")
print("=" * 70)

severity_order = ["critical", "high", "medium", "low"]

confusion = pd.crosstab(
    y_severity,
    severity_pred_experiment,
    rownames=["Actual"],
    colnames=["Predicted"],
    dropna=False
)

confusion = confusion.reindex(
    index=severity_order,
    columns=severity_order,
    fill_value=0
)

print(confusion)

print("\n" + "=" * 70)
print("EXPERIMENT COMPLETE")
print("=" * 70)
