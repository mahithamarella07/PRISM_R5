
import argparse
import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.svm import LinearSVC

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUTPUT = ROOT / "submission"

SEVERITY_ORDER = ["low", "medium", "high", "critical"]
FLAG_LIMIT_PER_WEEK = 3


def load_data(feedback_path):
    folder = Path(feedback_path).resolve().parent

    feedback = pd.read_csv(feedback_path)
    labels = pd.read_csv(folder / "feedback_labels_train.csv")
    taxonomy = pd.read_csv(folder / "issue_taxonomy.csv")
    stores = pd.read_csv(folder / "store_master.csv")
    calendar = pd.read_csv(folder / "week_calendar.csv")

    feedback["created_at"] = pd.to_datetime(
        feedback["created_at"], errors="coerce"
    )
    feedback["text"] = feedback["text"].fillna("").astype(str)
    feedback["channel"] = (
        feedback["channel"].fillna("unknown").astype(str)
    )
    feedback["rating"] = pd.to_numeric(
        feedback["rating"], errors="coerce"
    )

    return folder, feedback, labels, taxonomy, stores, calendar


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


def train_and_predict(feedback, labels, taxonomy):
    train = labels.merge(
        feedback[["feedback_id", "text", "channel", "rating"]],
        on="feedback_id",
        how="inner",
        validate="one_to_one",
    )

    if len(train) == 0:
        raise ValueError(
            "No labelled feedback matched feedback.csv"
        )

    X_train = train[["text", "channel", "rating"]]
    X_all = feedback[["text", "channel", "rating"]]

    predictions = {}

    for target in ["issue_type_id", "severity", "actionable"]:
        print(f"Training {target} model...")

        model = Pipeline([
            ("features", make_features()),
            (
                "classifier",
                LinearSVC(
                    C=1.0,
                    class_weight="balanced",
                    random_state=42,
                    max_iter=5000,
                ),
            ),
        ])
        if target == "severity":
            model.set_params(
                classifier__class_weight=None
            )
        model.fit(X_train, train[target].astype(str))
        predictions[target] = model.predict(X_all)

    result = pd.DataFrame({
        "feedback_id": feedback["feedback_id"].values,
        "issue_type_id": predictions["issue_type_id"],
        "severity": predictions["severity"],
        "actionable": predictions["actionable"],
    })

    result["issue_type_id"] = (
        result["issue_type_id"].astype(str)
    )

    result["severity"] = (
        result["severity"].astype(str).str.lower()
    )

    result["actionable"] = (
        pd.to_numeric(
            result["actionable"],
            errors="coerce",
        )
        .fillna(0)
        .astype(int)
    )

    result.loc[
        result["issue_type_id"].str.startswith("NI"),
        "actionable",
    ] = 0

    # Apply taxonomy severity floors.
    floors = taxonomy.set_index("issue_type_id")[
        "policy_severity_floor"
    ].to_dict()

    severity_rank = {
        name: index
        for index, name in enumerate(SEVERITY_ORDER)
    }

    for index, row in result.iterrows():
        floor = str(
            floors.get(row["issue_type_id"], "low")
        ).lower()

        predicted = str(row["severity"]).lower()

        if (
            floor in severity_rank
            and predicted in severity_rank
            and severity_rank[floor] > severity_rank[predicted]
        ):
            result.at[index, "severity"] = floor

    # Conservative critical-risk checks.
    critical_patterns = [
        r"\b(hospital|hospitalized|hospitalised|ambulance)\b",
        r"\b(allergic reaction|anaphylaxis|couldn't breathe|cannot breathe)\b",
        r"\b(food poisoning|vomiting after eating|severe illness)\b",
        r"\b(assaulted|physically attacked|sexual harassment)\b",
        r"\b(injured badly|serious injury)\b",
    ]

    for pattern in critical_patterns:
        mask = feedback["text"].str.contains(
            pattern,
            case=False,
            regex=True,
            na=False,
        )

        result.loc[mask, "severity"] = "critical"

    return result


def assign_missing_stores(feedback, stores):
    """Infer missing store IDs only when a locality is named."""

    store_lookup = []

    for _, store in stores.iterrows():
        name = str(store["store_name"])

        locality = re.sub(
            r"^Saffron\s+(Hyper|Market|Express)\s+",
            "",
            name,
            flags=re.IGNORECASE,
        ).strip()

        if locality:
            store_lookup.append(
                (locality.lower(), str(store["store_id"]))
            )

    store_lookup.sort(
        key=lambda item: len(item[0]),
        reverse=True,
    )

    assigned = feedback["store_id"].copy()

    missing = (
        assigned.isna()
        | assigned.astype(str).str.strip().eq("")
    )

    for index in feedback.index[missing]:
        text = str(feedback.at[index, "text"]).lower()

        for locality, store_id in store_lookup:
            if re.search(
                r"(?<!\w)" + re.escape(locality) + r"(?!\w)",
                text,
            ):
                assigned.at[index] = store_id
                break

    return assigned


def generate_flags(
    feedback,
    predictions,
    stores,
    calendar,
    as_of=None,
):
    # Match predictions by feedback ID, not by row position.
    prediction_columns = [
        "feedback_id",
        "issue_type_id",
        "severity",
        "actionable",
    ]

    if predictions["feedback_id"].duplicated().any():
        raise ValueError(
            "Duplicate feedback IDs found in predictions."
        )

    data = feedback.drop(
        columns=["issue_type_id", "actionable"],
        errors="ignore",
    ).merge(
        predictions[prediction_columns],
        on="feedback_id",
        how="inner",
        validate="one_to_one",
    )

    if len(data) != len(feedback):
        raise ValueError(
            "Some feedback records do not have predictions."
        )

    data["assigned_store"] = assign_missing_stores(
        data,
        stores,
    )

    calendar = calendar.copy()

    calendar["week_start"] = pd.to_datetime(
        calendar["week_start"]
    )
    calendar["week_end"] = pd.to_datetime(
        calendar["week_end"]
    )

    data["created_at"] = pd.to_datetime(
        data["created_at"],
        errors="coerce",
    )

    data = data.dropna(subset=["created_at"])

    data["week_start"] = (
        data["created_at"]
        .dt.to_period("W-SUN")
        .dt.start_time
    )

    data = data.merge(
        calendar[["week_start", "week_end"]],
        on="week_start",
        how="inner",
        validate="many_to_one",
    )
    if as_of:
        target_date = pd.to_datetime(as_of).normalize()

        matching = calendar[
            (calendar["week_start"] <= target_date)
            & (calendar["week_end"] >= target_date)
        ]

        if matching.empty:
            raise ValueError(
                "--as-of date is not in week_calendar.csv"
            )

        target_week_start = matching.iloc[0]["week_start"]
        target_week_end = matching.iloc[0]["week_end"]

        # Include feedback causally through Sunday 23:59:59 of the week
        # containing --as-of (never later weeks' data).
        cutoff = (
            pd.Timestamp(target_week_end).normalize()
            + pd.Timedelta(hours=23, minutes=59, seconds=59)
        )

        data = data[
            data["created_at"] <= cutoff
        ].copy()

        weeks_to_process = [target_week_start]
    else:
        weeks_to_process = sorted(
            data["week_start"].unique()
        )

    rows = []

    for week in weeks_to_process:
        current = data[
            data["week_start"] == week
        ]

        previous = data[
            data["week_start"] < week
        ]

        if current.empty or previous.empty:
            continue

        # Use up to eight preceding calendar weeks.
        history_weeks = sorted(
            previous["week_start"].unique()
        )[-8:]

        history = previous[
            previous["week_start"].isin(history_weeks)
            & (previous["actionable"] == 1)
            & previous["assigned_store"].notna()
        ]

        current_actionable = current[
            (current["actionable"] == 1)
            & current["assigned_store"].notna()
        ]

        issue_records = current_actionable[
            current_actionable["issue_type_id"]
            .astype(str)
            .str.startswith("IT")
        ]

        if issue_records.empty:
            continue

        history_counts = (
            history.groupby(
                ["week_start", "issue_type_id"]
            )
            .size()
            .unstack(fill_value=0)
        )

        store_history = history.groupby(
            [
                "week_start",
                "assigned_store",
                "issue_type_id",
            ]
        ).size()

        candidates = []

        for (store_id, issue_type), group in (
            issue_records.groupby(
                ["assigned_store", "issue_type_id"]
            )
        ):
            evidence = (
                group["feedback_id"]
                .astype(str)
                .drop_duplicates()
                .tolist()
            )

            count = len(evidence)

            # At least two distinct same-week records.
            if count < 2:
                continue

            chain_values = (
                history_counts.get(
                    issue_type,
                    pd.Series(dtype=float),
                )
                .reindex(
                    history_weeks,
                    fill_value=0,
                )
                .to_numpy(dtype=float)
            )

            chain_mean = float(np.mean(chain_values))
            chain_std = float(np.std(chain_values))

            chain_threshold = (
                chain_mean
                + 3 * max(
                    chain_std,
                    np.sqrt(chain_mean),
                    1,
                )
            )

            store_values = np.array([
                float(
                    store_history.get(
                        (history_week, store_id, issue_type),
                        0,
                    )
                )
                for history_week in history_weeks
            ])

            store_mean = float(np.mean(store_values))
            store_std = float(np.std(store_values))

            store_threshold = (
                store_mean
                + 2 * max(
                    store_std,
                    np.sqrt(store_mean),
                    0.5,
                )
            )

            chain_count = int(
                (
                    issue_records["issue_type_id"]
                    == issue_type
                ).sum()
            )

            chain_spike = (
                len(chain_values) >= 3
                and chain_count > chain_threshold
            )

            store_spike = count > store_threshold

            if not (chain_spike or store_spike):
                continue

            # Combined score: store spike strength and
            # current evidence volume.
            store_strength = (
                count / max(store_threshold, 1)
            )

            chain_strength = (
                chain_count / max(chain_threshold, 1)
                if chain_spike
                else 0.0
            )
            # Severity-aware ranking using current-week evidence.
            severity_weights = {
                "low": 0.0,
                "medium": 0.0,
                "high": 0.35,
                "critical": 0.70,
            }

            severity_bonus = (
                group.drop_duplicates("feedback_id")["severity"]
                .astype(str)
                .str.lower()
                .map(severity_weights)
                .fillna(0)
                .sum()
            )

            strength = (
                store_strength
                + 0.15 * chain_strength
                + 0.01 * count
                + severity_bonus
            )
            confidence = min(
                0.99,
                max(
                    0.50,
                    0.50
                    + (
                        (count - store_threshold)
                        / max(count, 1)
                    ) * 0.49,
                ),
            )

            candidates.append({
                "as_of_week_start": pd.Timestamp(
                    week
                ).strftime("%Y-%m-%d"),
                "store_id": str(store_id),
                "issue_type_id": str(issue_type),
                "confidence": round(confidence, 4),
                "evidence_feedback_ids": ";".join(evidence),
                "_strength": float(strength),
                "_count": int(count),
            })

        # Highest-confidence, strongest store-level candidates first.
        candidates.sort(
            key=lambda item: (
                item["_strength"],
                item["_count"],
            ),
            reverse=True,
        )

        # Respect the evaluator's weekly flag budget.
        selected = candidates[:FLAG_LIMIT_PER_WEEK]

        for item in selected:
            item.pop("_strength", None)
            item.pop("_count", None)
            rows.append(item)

    columns = [
        "as_of_week_start",
        "store_id",
        "issue_type_id",
        "confidence",
        "evidence_feedback_ids",
    ]

    return pd.DataFrame(rows, columns=columns)


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--feedback",
        default=str(DATA / "feedback.csv"),
    )

    parser.add_argument(
        "--as-of",
        default=None,
    )

    parser.add_argument(
        "--out",
        default=None,
    )

    args = parser.parse_args()

    (
        folder,
        feedback,
        labels,
        taxonomy,
        stores,
        calendar,
    ) = load_data(args.feedback)

    print(f"Feedback records: {len(feedback):,}")
    print(f"Training labels: {len(labels):,}")

    predictions = train_and_predict(
        feedback,
        labels,
        taxonomy,
    )

    if args.as_of:
        flags = generate_flags(
            feedback,
            predictions,
            stores,
            calendar,
            args.as_of,
        )

        output = (
            Path(args.out)
            if args.out
            else OUTPUT / "week_flags.csv"
        )

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        flags.to_csv(output, index=False)

        print(
            f"Flags written: {len(flags)} -> {output}"
        )

        return

    OUTPUT.mkdir(
        parents=True,
        exist_ok=True,
    )

    prediction_path = (
        OUTPUT / "R5_predictions.csv"
    )

    predictions.to_csv(
        prediction_path,
        index=False,
    )

    print(
        f"Predictions written: {len(predictions):,}"
    )
    print(prediction_path)

    flags = generate_flags(
        feedback,
        predictions,
        stores,
        calendar,
    )

    flags_path = (
        OUTPUT / "R5_emerging_flags.csv"
    )

    flags.to_csv(
        flags_path,
        index=False,
    )

    print(
        f"Emerging flags written: {len(flags)}"
    )
    print(flags_path)


if __name__ == "__main__":
    main()

