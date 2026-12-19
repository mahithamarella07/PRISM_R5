
import { useState } from "react";
import {
  Activity,
  BrainCircuit,
  CheckCircle2,
  AlertTriangle,
  Sparkles,
  Send,
  RotateCcw,
  Zap,
  ShieldCheck,
  MessageSquare,
  Building2,
  Tag,
  Clock3,
  Info
} from "lucide-react";
import "./LiveIntelligence.css";

const API_URL = "http://127.0.0.1:8000";

export default function LiveIntelligence() {
  const [feedback, setFeedback] = useState("");
  const [channel, setChannel] = useState("in_app");
  const [rating, setRating] = useState("1");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const analyseFeedback = async () => {
    if (feedback.trim().length < 3) {
      setError("Please enter at least 3 characters of feedback.");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);

    try {
      const token = localStorage.getItem("prism_token");

      const response = await fetch(`${API_URL}/api/predict-feedback`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {})
        },
        body: JSON.stringify({
          text: feedback.trim(),
          channel,
          rating: rating === "" ? null : Number(rating)
        })
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Prediction failed.");
      }
console.log("PRISM API RESPONSE:", data);
console.log("PREDICTED ISSUE:", data.prediction?.issue_type_id);
      setResult(data);
    } catch (err) {
      setError(err.message || "Unable to connect to PRISM AI.");
    } finally {
      setLoading(false);
    }
  };

  const resetTest = () => {
    setFeedback("");
    setChannel("in_app");
    setRating("1");
    setResult(null);
    setError("");
  };

  const severityClass = result?.prediction?.severity?.toLowerCase() || "low";

  return (
    <div className="live-lab">
      <div className="lab-header">
        <div>
          <div className="lab-eyebrow">
            <span className="lab-pulse" />
            PRISM AI ENGINE
          </div>
          <h1>Live Intelligence Lab</h1>
          <p>
            Test real customer feedback against PRISM's trained machine
            learning models and observe how the intelligence engine responds.
          </p>
        </div>

        <div className="lab-engine-status">
          <span className="status-dot" />
          ML ENGINE ONLINE
        </div>
      </div>

      <div className="lab-info-strip">
        <div className="lab-info-icon">
          <BrainCircuit size={21} />
        </div>
        <div>
          <strong>Powered by trained LinearSVC models</strong>
          <span>
            Three independent classifiers analyse issue category,
            severity and actionability.
          </span>
        </div>
        <div className="lab-training-count">
          <strong>3,000</strong>
          <span>Labelled training records</span>
        </div>
      </div>

      <div className="lab-main-grid">
        <section className="lab-input-panel">
          <div className="lab-section-heading">
            <div className="lab-heading-icon">
              <MessageSquare size={19} />
            </div>
            <div>
              <h2>Feedback Input</h2>
              <p>Enter a customer complaint, suggestion or review.</p>
            </div>
          </div>

          <label className="lab-label" htmlFor="feedback-input">
            CUSTOMER FEEDBACK
          </label>

          <textarea
            id="feedback-input"
            className="lab-textarea"
            placeholder="Example: The freezer is not working and all frozen food is melting..."
            value={feedback}
            onChange={(e) => {
              setFeedback(e.target.value);
              setError("");
            }}
            maxLength={2000}
          />

          <div className="lab-char-count">
            {feedback.length}/2000 characters
          </div>

          <div className="lab-field-grid">
            <div>
              <label className="lab-label" htmlFor="feedback-channel">
                SOURCE CHANNEL
              </label>
              <select
                id="feedback-channel"
                className="lab-select"
                value={channel}
                onChange={(e) => setChannel(e.target.value)}
              >
                <option value="in_app">In-app feedback</option>
                <option value="online_review">Online review</option>
                <option value="staff_shift_note">Staff shift note</option>
                <option value="call_centre_ticket">Call centre ticket</option>
              </select>
            </div>

            <div>
              <label className="lab-label" htmlFor="feedback-rating">
                CUSTOMER RATING
              </label>
              <select
                id="feedback-rating"
                className="lab-select"
                value={rating}
                onChange={(e) => setRating(e.target.value)}
              >
                <option value="">Not provided</option>
                <option value="1">1 - Very poor</option>
                <option value="2">2 - Poor</option>
                <option value="3">3 - Average</option>
                <option value="4">4 - Good</option>
                <option value="5">5 - Excellent</option>
              </select>
            </div>
          </div>

          {error && (
            <div className="lab-error">
              <AlertTriangle size={17} />
              {error}
            </div>
          )}

          <button
            className="lab-analyse-btn"
            onClick={analyseFeedback}
            disabled={loading || feedback.trim().length < 3}
          >
            {loading ? (
              <>
                <span className="lab-spinner" />
                Analysing feedback...
              </>
            ) : (
              <>
                <Sparkles size={18} />
                Analyse Feedback
                <Send size={16} />
              </>
            )}
          </button>

          <div className="lab-privacy-note">
            <ShieldCheck size={16} />
            Test predictions are not stored and do not create Action Center tasks.
          </div>
        </section>

        <section className="lab-results-panel">
          <div className="lab-section-heading">
            <div className="lab-heading-icon result-heading-icon">
              <Activity size={19} />
            </div>
            <div>
              <h2>Intelligence Output</h2>
              <p>Model-generated classification results.</p>
            </div>
          </div>

          {!result && !loading && (
            <div className="lab-empty-state">
              <div className="lab-empty-icon">
                <BrainCircuit size={38} />
              </div>
              <h3>Awaiting feedback</h3>
              <p>
                Submit feedback to see the AI engine classify the issue,
                assess severity and determine actionability.
              </p>
              <div className="lab-empty-steps">
                <span><span>01</span> Input feedback</span>
                <span><span>02</span> Run ML models</span>
                <span><span>03</span> View predictions</span>
              </div>
            </div>
          )}

          {loading && (
            <div className="lab-loading-state">
              <div className="lab-loading-orbit">
                <BrainCircuit size={34} />
              </div>
              <h3>Processing feedback</h3>
              <p>Running three independent ML classifiers...</p>
              <div className="lab-loading-track">
                <span />
              </div>
            </div>
          )}
{result && (
  <div className="lab-result-content">
    <div className="lab-result-top">
      <div>
        <span className="lab-result-caption">PREDICTED ISSUE</span>
        <h3>{result.prediction.issue_type_id}</h3>
        <p>{result.prediction.issue_type}</p>
      </div>
      <div className="lab-success-icon">
        <CheckCircle2 size={23} />
      </div>
    </div>

              <div className={`lab-severity-card severity-${severityClass}`}>
                <div>
                  <span>SEVERITY ASSESSMENT</span>
                  <strong>{result.prediction.severity.toUpperCase()}</strong>
                </div>
                <AlertTriangle size={25} />
              </div>

              <div className="lab-result-metrics">
                <div className="lab-metric">
                  <div className="lab-metric-icon">
                    <Tag size={17} />
                  </div>
                  <span>Actionability</span>
                  <strong className={result.prediction.actionable ? "metric-yes" : "metric-no"}>
                    {result.prediction.actionable ? "Actionable" : "Non-actionable"}
                  </strong>
                </div>

                <div className="lab-metric">
                  <div className="lab-metric-icon">
                    <Building2 size={17} />
                  </div>
                  <span>Responsible department</span>
                  <strong>{result.prediction.department}</strong>
                </div>
              </div>

              <div className="lab-description">
                <span>ISSUE DESCRIPTION</span>
                <p>{result.prediction.description}</p>
              </div>

              <div className="lab-model-info">
                <div>
                  <Zap size={16} />
                  <span>{result.model.name}</span>
                </div>
                <span>{result.model.training_records.toLocaleString()} training records</span>
              </div>

              <div className="lab-not-stored">
                <ShieldCheck size={17} />
                Prediction completed. No feedback or action was created.
              </div>

              <button className="lab-reset-btn" onClick={resetTest}>
                <RotateCcw size={16} />
                Test Another Feedback
              </button>
            </div>
          )}
        </section>
      </div>

      <div className="lab-footer">
        <Info size={15} />
        Predictions are model outputs and should be reviewed before operational decisions.
      </div>
    </div>
  );
}
