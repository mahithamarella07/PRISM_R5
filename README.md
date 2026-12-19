# PRISM R5 — Voice-of-Store Intelligence Engine

**Team ID:** ZE2K26021  
**Challenge:** RT-05 — Turning Store Chatter Into Action

## 1. Project Overview

PRISM is a retail intelligence platform designed to convert customer and employee feedback into actionable operational insights.

It analyses feedback from multiple channels, identifies retail issue categories, predicts severity and actionability, and detects emerging issue patterns across stores and weeks.

PRISM also provides a web application through which retail organisations can monitor feedback, explore analytics, review emerging issues, and manage operational actions.

## 2. Key Features

### Feedback Classification

- Predicts issue categories using text-based machine learning.
- Classifies severity into Low, Medium, High, and Critical.
- Predicts whether feedback requires operational action.
- Applies severity policy rules and critical-risk keyword overrides.

### Emerging-Issue Detection

- Analyses weekly feedback patterns causally (as-of each week's Sunday `23:59:59`) at store and retail-chain levels.
- Uses up to the 8 preceding calendar weeks as historical baseline — never future weeks' data.
- Identifies unusual increases in issue frequency and ranks candidates using spike strength, volume, and evidence severity.
- Produces evidence-linked flags containing store, issue category, detection week (`as_of_week_start`), confidence, and supporting `evidence_feedback_ids`.
- Respects the weekly flag budget (at most 3 flags per week) and requires at least 2 distinct same-week evidence records per flag.

### Causal (As-Of) Guarantee

All emerging-issue flags in `submission/R5_emerging_flags.csv` are computed **causally**: for any week containing `--as-of`, `FULL_CODE/generate_submission.py` resolves that week's Monday–Sunday window from `week_calendar.csv`, restricts feedback strictly to `created_at <= week_end 23:59:59` (that week's Sunday), and computes baselines exclusively from earlier calendar weeks (`week_start < target_week_start`). No future feedback rows, hard-coded dates, store IDs, or feedback IDs are used.

### Routing & Escalation Rule

- **Owning function routing:** Every operational issue (`IT01–IT30`) maps to its owning function from `issue_taxonomy.csv` (`Store Ops`, `Supply Chain`, `Merchandising`, `Digital`, or `HR`). Non-issue categories (`NI01–NI03`) are assigned `actionable = 0` and not routed.
- **Severity policy floor:** Final severity is `max(predicted_severity, policy_severity_floor)` from `issue_taxonomy.csv`. Safety, hygiene, cold-chain, expiry, foreign-object, allergen, and staff misconduct issues (`IT04, IT06, IT08, IT10, IT16, IT17, IT18`) are floored at `high`; failed payments (`IT27`) are floored at `medium`.
- **Critical escalation override:** Feedback matching explicit severe-harm patterns (e.g., hospitalisation, allergic reaction/anaphylaxis, food poisoning, assault/sexual harassment, serious injury) is escalated to `critical`.
- **Emerging-flag priority:** In the dashboard/API, flag priority is derived from cited evidence severity (`CRITICAL` if any critical record, `HIGH` if any high, `MEDIUM` if any medium, else `MONITOR`).

### PRISM Web Application

- User registration and authentication.
- Organisation-level data separation.
- Feedback dashboard with search and filtering.
- Store and issue-taxonomy views.
- Emerging-issue monitoring.
- Live feedback analysis.
- Operational action management and reporting.

## 3. Technology Stack

**Machine Learning and Data Processing**

- Python
- pandas and NumPy
- scikit-learn
- TF-IDF text feature extraction
- Linear Support Vector Classification (LinearSVC)

**Backend**

- FastAPI
- SQLite
- Python authentication and token handling
- ReportLab for PDF report generation

**Frontend**

- React 19
- Vite
- Leaflet and React Leaflet
- Lucide React

## 4. Project Architecture

```text
ZE2K26021_R5/
├── README.md
├── data/
│   ├── feedback.csv
│   ├── feedback_labels_train.csv
│   ├── issue_taxonomy.csv
│   ├── store_master.csv
│   ├── week_calendar.csv
│   └── emerging_incidents_train.csv
├── submission/
│   ├── R5_predictions.csv
│   ├── R5_emerging_flags.csv
│   └── detector_cmd.txt
└── FULL_CODE/
    ├── generate_submission.py
    ├── train_eval.py
    ├── train_live_models.py
    ├── models/
    │   └── prism_live_models.joblib
    ├── backend/
    │   ├── main.py
    │   └── requirements.txt
    └── frontend/
        ├── package.json
        ├── package-lock.json
        └── src/
```

The `data/` directory contains the input CSV files. The submission generator expects the feedback CSV and its supporting label, taxonomy, store, and calendar files to be in the same directory.

The trained live-prediction model is stored separately in `FULL_CODE/models/`.

## 5. Setup and Execution

### Prerequisites

- Python 3.10 or later
- Node.js and npm

### Backend Setup

From the project root:

```powershell
cd FULL_CODE/backend
pip install -r requirements.txt
```

Configure the required secret key before starting the backend:

```powershell
$env:PRISM_SECRET_KEY = "replace-with-a-long-random-secret"
```

Start the backend:

```powershell
uvicorn main:app --reload
```

The API runs at:

`http://127.0.0.1:8000`

API documentation is available at:

`http://127.0.0.1:8000/docs`

The SQLite database is created and maintained in the backend directory. On initialisation, the backend imports available challenge data from the project-level `data/` directory when the database has no existing feedback records.

### Frontend Setup

Open a separate terminal from the project root:

```powershell
cd FULL_CODE/frontend
npm install
npm run dev
```

The Vite development server is available at:

`http://localhost:5173`

For a production build:

```powershell
npm run build
```

## 6. Generate & Reproduce Challenge Submission Files

Place the official pack CSVs in `data/` at the project root: `feedback.csv`, `feedback_labels_train.csv`, `issue_taxonomy.csv`, `store_master.csv`, and `week_calendar.csv`.

Run the full generator from the project root:

```powershell
python FULL_CODE/generate_submission.py
```

By default, it reads `data/feedback.csv` and all supporting CSV files from the same directory, writing:

- `submission/R5_predictions.csv` — predicted issue category, severity, and actionability for every feedback record.
- `submission/R5_emerging_flags.csv` — causal weekly emerging-issue flags with supporting evidence IDs.

### Single-Week Detector Interface (`submission/detector_cmd.txt`)

```text
python FULL_CODE/generate_submission.py --feedback {feedback} --as-of {asof} --out {out}
```

Example run for a single week (Mon `2026-07-13` to Sun `2026-07-19`, using only data up to `2026-07-19 23:59:59`):

```powershell
python FULL_CODE/generate_submission.py --feedback data/feedback.csv --as-of 2026-07-13 --out week.csv
```

All auxiliary CSVs (`feedback_labels_train.csv`, `issue_taxonomy.csv`, `store_master.csv`, `week_calendar.csv`) are read strictly from the folder containing `--feedback`, enabling disguised-copy runs with shifted dates and re-randomized IDs. No internet access is required.

### Regenerating the Live App Model

`FULL_CODE/models/prism_live_models.joblib` is included in this project. To retrain it from `data/`:

```powershell
python FULL_CODE/train_live_models.py
```

## 7. Machine Learning Approach

The classification pipeline uses TF-IDF text representations and LinearSVC-based models to identify patterns in feedback.

The training and evaluation scripts include:

- `train_eval.py` — classification experiments and evaluation.
- `train_live_models.py` — training and saving the live feedback prediction model.
- `generate_submission.py` — challenge prediction and emerging-issue generation.

The live model bundle is saved as:

`FULL_CODE/models/prism_live_models.joblib`

The challenge submission generator trains its prediction pipeline using the labelled training data supplied with the challenge. The live application loads the separately saved model bundle.

## 8. Evaluation, Precision Statement & Validation

Run the official scorer from the project root (with `data/` and `evaluate.py` from the hackathon pack):

```powershell
python evaluate.py --submission submission/R5_predictions.csv --truth data/feedback_labels_train.csv
python -m json.tool score.json
```

Included offline experiment script:

| Script | Purpose |
|---|---|
| `FULL_CODE/train_eval.py` | Chronological train/validation classification and critical-risk rule experiments. |

### Verified Out-of-Sample Validation (`FULL_CODE/train_eval.py`)

Chronological holdout split (`2,266` training records before `2026-06-08` → `734` unseen validation records on/after `2026-06-08`):

| Metric | Weight | Submission Baseline Rules | With Experimental Critical-Risk Layer |
|---|---:|---:|---:|
| Issue type macro-F1 | ×0.50 | `0.9191` | `0.9191` |
| Severity weighted-F1 | ×0.25 | `0.9413` | `0.9548` |
| Actionability F1 | ×0.25 | `0.9093` | `0.9093` |
| **Classification Score** | **1.00** | **`0.9222`** | **`0.9256`** |
| Critical-class F1 *(safety metric)* | — | `0.4000` (recall `0.2727`) | `0.9565` (recall `1.0000`, 11/11) |

*(Note: `train_eval.py` uses `max_features=(150k, 180k)` and `add_indicator=True` on rating imputation, slightly richer than `generate_submission.py`'s `(100k, 120k)`.)*

### Official Scorer Check (`evaluate.py` on `feedback_labels_train.csv` + Public EX-1)

- **Emerging-issue lead score (EX-1: `IT17 @ ST-D69EG`):** **`0.5000`**
  - Onset week: `2026-04-27` | Naive detect week: `2026-05-18` | First valid flag: **`2026-05-11`** (**lead `+1` week**)
  - Train-half flag budget (W1–W13): `36` flags (`2.77/week`), flood factor **`1.000`**
  - Test-half flag budget (W14–W26): `39` flags (`3.00/week`), flood factor **`1.000`**
  - Evidence validation: **`36` valid, `0` rejected** (`too_few_ids=0, unknown_id=0, other_store=0, other_week=0, other_issue_type_in_your_predictions=0`)
  - Flag precision on EX-1: **`0.0556`** (2 matching flags of 36 in W1–W13)
- **Single-week reproducibility verified (`--as-of 2026-07-13`):** Produces exact 3-row match (`ST-J3CVQ/IT16`, `ST-KXEU6/IT10`, `ST-01XF3/IT24`) against `submission/R5_emerging_flags.csv`.
- **Estimated primary score** *(out-of-sample classification `0.9222` × 0.6 + EX-1 lead `0.5000` × 0.4)*: **`0.7533`** (official hidden-test score will vary with actual lead time on the 3 secret planted incidents).
- **In-sample sanity check (`evaluate.py` against training labels — NOT generalization accuracy):**
  - Because `generate_submission.py` trains on all 3,000 labelled records before predicting on the full stream, `evaluate.py --truth data/feedback_labels_train.csv` reports in-sample scores (`classification = 0.9999`, `primary = 0.8000`; actionable precision: `99.9%` of 1,786 flagged actionable, `100.0%` of 457 actionable high/critical). Always use the chronological holdout metrics above when evaluating generalization.

## 9. Environment Variables and Data Location

| Setting | Description |
|---|---|
| `PRISM_SECRET_KEY` | Required backend secret used for authentication token operations. |
| `data/` | Project-level directory containing challenge input CSV files. |
| `FULL_CODE/models/prism_live_models.joblib` | Saved live-prediction model bundle. |
| `FULL_CODE/backend/prism.db` | SQLite application database, created locally. |

Do not commit real production secrets or credentials.

## 10. AI Tools, Models, APIs, and Development Assistance

### AI-Assisted Development

- ChatGPT was used as an AI coding assistant for implementation guidance, debugging, code explanations, problem-solving, and documentation.
- The project code was reviewed, adapted, integrated, and tested as part of the team's development process.

### Machine Learning Models

- PRISM uses locally trained machine-learning models based on TF-IDF feature extraction and LinearSVC classification.
- The challenge prediction pipeline trains using the labelled challenge dataset.
- A separately trained and saved model bundle powers the application's live feedback analysis feature.

### APIs and Agents

- FastAPI provides the application's backend API.
- The core classification and emerging-issue detection pipelines execute locally.
- No hosted generative-AI inference API or autonomous AI agent is required for the core challenge prediction workflow.

## 11. Third-Party Libraries, Starter Templates, and Licences

PRISM uses open-source libraries and development tools. These are dependencies and do not represent copied application implementations.

| Library / Tool | Purpose | Licence |
|---|---|---|
| React | Frontend user interface | MIT |
| Vite | Frontend build tooling and development server | MIT |
| FastAPI | Backend API framework | MIT |
| pandas | Data processing | BSD 3-Clause |
| NumPy | Numerical operations | BSD 3-Clause |
| scikit-learn | Machine learning | BSD 3-Clause |
| Leaflet | Interactive maps | BSD 2-Clause |
| React Leaflet | React integration for Leaflet | MIT |
| Lucide React | Interface icons | ISC |
| Joblib | Model serialization | BSD 3-Clause |
| ReportLab | PDF report generation | BSD-style licence |

### Starter Templates and Framework Assets

- The frontend project uses the Vite React starter structure and standard framework configuration.
- Standard framework assets and dependencies are retained where applicable.
- Application-specific components, retail workflows, classification integration, and emerging-issue detection logic were developed for PRISM.

### Licence and Dependency Information

- Frontend dependency details and resolved package versions are recorded in `package.json` and `package-lock.json`.
- Backend dependencies are listed in `FULL_CODE/backend/requirements.txt`.
- Third-party packages remain subject to their respective upstream licences and terms.
- No third-party package is claimed as original PRISM intellectual property.

## 12. Limitations and Responsible Use

- Model predictions are dependent on the coverage and quality of the labelled training data.
- Rare or ambiguous issues may be harder to classify reliably.
- Emerging-issue flags are statistical signals and may require human verification.
- The detector does not yet normalize counts by `size_sqft` or `avg_weekly_footfall` beyond each store's own historical baseline, and does not yet implement cross-channel incident deduplication (stretch goal).
- The weekly PDF report is currently organisation-wide (top 10 issues/stores) rather than a one-page brief per region with per-issue trend arrows and evidence quotes.
- The live model and challenge submission model are separate components.
- The local development configuration is intended for demonstration and evaluation, not direct production deployment.
- Automated classifications and flags should support, rather than replace, human operational judgement.

## 13. Originality and Declaration

PRISM was developed specifically for the TalentAP Mega Hackathon 2026, RT-05 challenge.

The team's application-specific implementation, including the retail feedback intelligence workflow, machine-learning integration, emerging-issue detection logic, backend services, and frontend functionality, was developed for this challenge.

- No application code was copied from previous projects or other hackathons.
- No code was copied from another participating team's submission.
- Open-source libraries and permitted starter-template resources were used as dependencies and are disclosed in this README.
- ChatGPT was used as an AI-assisted coding and debugging tool, as disclosed in Section 10.

The team takes responsibility for the submitted implementation, its integration, and its functionality.