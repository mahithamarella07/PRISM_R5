
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock3,
  Filter,
  History,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  Store,
  X
} from "lucide-react";
import "./ActionCenter.css";

const API = "http://127.0.0.1:8000";

const STATUSES = ["Open", "Acknowledged", "In Progress", "Resolved"];

function getToken() {
  return (
    localStorage.getItem("prism_token") ||
    sessionStorage.getItem("prism_token")
  );
}

async function request(path, options = {}) {
  const token = getToken();

  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
      ...(options.headers || {})
    }
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(data.detail || "Something went wrong.");
  }

  return data;
}

function severityClass(severity) {
  return String(severity || "low").toLowerCase();
}

function statusClass(status) {
  return String(status || "open").toLowerCase().replace(/\s+/g, "-");
}

function formatDate(value) {
  if (!value) return "—";

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;

  return date.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit"
  });
}

export default function ActionCenter() {
  const [actions, setActions] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("All");
  const [severityFilter, setSeverityFilter] = useState("All");

  const [selectedAction, setSelectedAction] = useState(null);
  const [history, setHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);

  const [nextStatus, setNextStatus] = useState("");
  const [assignedTeam, setAssignedTeam] = useState("");
  const [resolutionNote, setResolutionNote] = useState("");
  const [saving, setSaving] = useState(false);

  const [feedbackId, setFeedbackId] = useState("");
  const [creating, setCreating] = useState(false);
  const [showCreate, setShowCreate] = useState(false);

  const loadActions = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const data = await request("/api/actions");
      setActions(data.actions || []);
      setTotal(data.total || 0);

      if (selectedAction) {
        const updated = (data.actions || []).find(
          (item) => item.action_id === selectedAction.action_id
        );
        if (updated) setSelectedAction(updated);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [selectedAction]);

  const loadHistory = useCallback(async (actionId) => {
    setHistoryLoading(true);

    try {
      const data = await request(`/api/actions/${actionId}/history`);
      setHistory(data.history || []);
    } catch (err) {
      setError(err.message);
      setHistory([]);
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    loadActions();
  }, []);

  const openDetails = (action) => {
    setSelectedAction(action);
    setNextStatus(action.status);
    setAssignedTeam(action.assigned_team || "");
    setResolutionNote("");
    setHistory([]);
    loadHistory(action.action_id);
  };

  const filteredActions = useMemo(() => {
    const term = search.trim().toLowerCase();

    return actions.filter((action) => {
      const matchesSearch =
        !term ||
        [
          action.title,
          action.store_name,
          action.store_id,
          action.city,
          action.issue_type_id,
          action.issue_title,
          action.assigned_team
        ]
          .filter(Boolean)
          .some((value) => String(value).toLowerCase().includes(term));

      const matchesStatus =
        statusFilter === "All" || action.status === statusFilter;

      const matchesSeverity =
        severityFilter === "All" ||
        String(action.severity).toLowerCase() === severityFilter.toLowerCase();

      return matchesSearch && matchesStatus && matchesSeverity;
    });
  }, [actions, search, statusFilter, severityFilter]);

 const counts = useMemo(() => {
  const active = actions.filter((a) => a.status !== "Resolved");

  return {
    open: actions.filter((a) => a.status === "Open").length,

    progress: actions.filter(
      (a) =>
        a.status === "In Progress" ||
        a.status === "Acknowledged"
    ).length,

    resolved: actions.filter(
      (a) => a.status === "Resolved"
    ).length,

    critical: active.filter(
      (a) => String(a.severity).toLowerCase() === "critical"
    ).length,

    high: active.filter(
      (a) => String(a.severity).toLowerCase() === "high"
    ).length,

    medium: active.filter(
      (a) => String(a.severity).toLowerCase() === "medium"
    ).length,

    low: active.filter(
      (a) => String(a.severity).toLowerCase() === "low"
    ).length,

    historical: actions.filter(
      (a) =>
        String(a.description || "").includes("HISTORICAL BACKLOG")
    ).length
  };
}, [actions]);

  const createAction = async () => {
    if (!feedbackId.trim()) {
      setError("Enter a feedback ID first.");
      return;
    }

    setCreating(true);
    setError("");
    setSuccess("");

    try {
      const result = await request("/api/actions/from-feedback", {
        method: "POST",
        body: JSON.stringify({ feedback_id: feedbackId.trim() })
      });

      setSuccess(result.message || "Action created successfully.");
      setFeedbackId("");
      setShowCreate(false);
      await loadActions();
    } catch (err) {
      setError(err.message);
    } finally {
      setCreating(false);
    }
  };

  const updateAction = async () => {
    if (!selectedAction) return;

    if (
      nextStatus === "Resolved" &&
      !resolutionNote.trim()
    ) {
      setError("Add a resolution note before resolving this action.");
      return;
    }

    setSaving(true);
    setError("");
    setSuccess("");

    try {
      const result = await request(
        `/api/actions/${selectedAction.action_id}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            status: nextStatus,
            assigned_team: assignedTeam,
            note: resolutionNote.trim()
          })
        }
      );

      setSuccess(result.message || "Action updated.");
      setSelectedAction(result.action);
      setResolutionNote("");

      await loadActions();
      await loadHistory(selectedAction.action_id);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const closeDetails = () => {
    setSelectedAction(null);
    setHistory([]);
    setError("");
  };

  return (
    <div className="action-center">
      <div className="action-page-heading">
        <div>
          <div className="action-eyebrow">
            <Activity size={15} /> OPERATIONS MANAGEMENT
          </div>
          <h1>Action Center</h1>
          <p>
            Turn actionable feedback into trackable operational tasks.
          </p>
        </div>

        <div className="action-heading-buttons">
          <button
            className="action-secondary-btn"
            onClick={loadActions}
            disabled={loading}
          >
            <RefreshCw size={16} />
            Refresh
          </button>

          <button
            className="action-primary-btn"
            onClick={() => {
              setError("");
              setSuccess("");
              setShowCreate(true);
            }}
          >
            <Plus size={17} />
            Create Action
          </button>
        </div>
      </div>

      {error && (
        <div className="action-alert action-alert-error">
          <AlertTriangle size={17} />
          <span>{error}</span>
          <button onClick={() => setError("")}><X size={16} /></button>
        </div>
      )}

      {success && (
        <div className="action-alert action-alert-success">
          <CheckCircle2 size={17} />
          <span>{success}</span>
          <button onClick={() => setSuccess("")}><X size={16} /></button>
        </div>
      )}
{counts.historical > 0 && (
  <div className="action-history-warning">
    <div className="action-warning-icon">
      <ShieldAlert size={21} />
    </div>

    <div>
      <strong>Historical Feedback Backlog</strong>
      <p>
        {counts.historical.toLocaleString("en-IN")} actions were generated
        from historical feedback patterns. These are not confirmed
        ongoing incidents. Review current store conditions before
        assigning or resolving them.
      </p>
    </div>
  </div>
)}
      <div className="action-stats-grid">
        <div className="action-stat-card">
          <div className="action-stat-icon purple"><Activity /></div>
          <div>
            <span>Total Actions</span>
            <strong>{total}</strong>
          </div>
        </div>

        <div className="action-stat-card">
          <div className="action-stat-icon coral"><AlertTriangle /></div>
          <div>
            <span>Open Actions</span>
            <strong>{counts.open}</strong>
          </div>
        </div>

        <div className="action-stat-card">
          <div className="action-stat-icon blue"><Clock3 /></div>
          <div>
            <span>Being Addressed</span>
            <strong>{counts.progress}</strong>
          </div>
        </div>

        <div className="action-stat-card">
          <div className="action-stat-icon green"><CheckCircle2 /></div>
          <div>
            <span>Resolved</span>
            <strong>{counts.resolved}</strong>
          </div>
        </div>
      </div>

      <div className="action-priority-strip">
        <ShieldAlert size={19} />
        <div>
          <strong>{counts.critical} high-priority actions need attention</strong>
          <span>
            Includes unresolved High and Critical severity items.
          </span>
        </div>
      </div>
      <div className="action-severity-overview">
  <div className="action-severity-heading">
    <div>
      <h2>Severity Overview</h2>
      <p>Unresolved actions grouped by priority.</p>
    </div>
  </div>

  <div className="action-severity-grid">
    {[
      { label: "Critical", count: counts.critical, color: "critical" },
      { label: "High", count: counts.high, color: "high" },
      { label: "Medium", count: counts.medium, color: "medium" },
      { label: "Low", count: counts.low, color: "low" }
    ].map((item) => (
      <div className={`action-severity-card ${item.color}`} key={item.label}>
        <span>{item.label}</span>
        <strong>{item.count.toLocaleString("en-IN")}</strong>
      </div>
    ))}
  </div>
</div>

      <div className="action-list-panel">
        <div className="action-list-heading">
          <div>
            <h2>Operational Actions</h2>
            <p>Review ownership, priority and progress.</p>
          </div>
          <span className="action-total-pill">{filteredActions.length} shown</span>
        </div>

        <div className="action-filters">
          <div className="action-search">
            <Search size={17} />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search store, issue or team..."
            />
          </div>

          <div className="action-filter-select">
            <Filter size={15} />
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="All">All statuses</option>
              {STATUSES.map((status) => (
                <option key={status} value={status}>{status}</option>
              ))}
            </select>
          </div>

          <div className="action-filter-select">
            <select
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
            >
              <option value="All">All severity</option>
              <option value="Critical">Critical</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>
          </div>
        </div>

        {loading ? (
          <div className="action-empty-state">
            <Loader2 className="action-spinner" size={25} />
            <p>Loading operational actions...</p>
          </div>
        ) : filteredActions.length === 0 ? (
          <div className="action-empty-state">
            <CheckCircle2 size={30} />
            <strong>No actions found</strong>
            <p>
              Create an action from an actionable feedback record to get started.
            </p>
          </div>
        ) : (
          <div className="action-table-wrap">
            <table className="action-table">
              <thead>
                <tr>
                  <th>Issue</th>
                  <th>Store</th>
                  <th>Severity</th>
                  <th>Assigned Team</th>
                  <th>Status</th>
                  <th>Recurrence</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {filteredActions.map((action) => (
                  <tr key={action.action_id}>
                    <td>
                      <div className="action-issue-cell">
                        <strong>{action.issue_title || action.title}</strong>
                        <span>{action.issue_type_id || "—"} · Action #{action.action_id}</span>
                      </div>
                    </td>
                    <td>
                      <div className="action-store-cell">
                        <Store size={15} />
                        <div>
                          <strong>{action.store_name || action.store_id}</strong>
                          <span>{action.city || action.store_id}</span>
                        </div>
                      </div>
                    </td>
                    <td>
                      <span className={`action-severity ${severityClass(action.severity)}`}>
                        {action.severity}
                      </span>
                    </td>
                    <td>{action.assigned_team || "Unassigned"}</td>
                    <td>
                      <span className={`action-status ${statusClass(action.status)}`}>
                        {action.status}
                      </span>
                    </td>
                    <td>
                      <span className="action-recurrence">
                        {action.recurrence_count || 1} feedback
                      </span>
                    </td>
                    <td>
                      <button
                        className="action-view-btn"
                        onClick={() => openDetails(action)}
                      >
                        View <ArrowRight size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {showCreate && (
        <div className="action-modal-backdrop" onClick={() => setShowCreate(false)}>
          <div className="action-modal" onClick={(e) => e.stopPropagation()}>
            <div className="action-modal-heading">
              <div>
                <span className="action-eyebrow">NEW OPERATIONAL TASK</span>
                <h2>Create an Action</h2>
              </div>
              <button className="action-close-btn" onClick={() => setShowCreate(false)}>
                <X size={19} />
              </button>
            </div>

            <p>
              Enter the ID of an actionable feedback record. PRISM will
              generate the recommended action and assign its suggested team.
            </p>

            <label>Feedback ID</label>
            <input
              value={feedbackId}
              onChange={(e) => setFeedbackId(e.target.value)}
              placeholder="e.g. FB-EWTSRDOR"
            />

            <div className="action-modal-actions">
              <button
                className="action-secondary-btn"
                onClick={() => setShowCreate(false)}
              >
                Cancel
              </button>
              <button
                className="action-primary-btn"
                onClick={createAction}
                disabled={creating}
              >
                {creating ? <Loader2 className="action-spinner" size={16} /> : <Plus size={16} />}
                Create Action
              </button>
            </div>
          </div>
        </div>
      )}

      {selectedAction && (
        <div className="action-modal-backdrop" onClick={closeDetails}>
          <div className="action-detail-modal" onClick={(e) => e.stopPropagation()}>
            <div className="action-modal-heading">
              <div>
                <span className="action-eyebrow">ACTION #{selectedAction.action_id}</span>
                <h2>{selectedAction.issue_title || selectedAction.title}</h2>
              </div>
              <button className="action-close-btn" onClick={closeDetails}>
                <X size={19} />
              </button>
            </div>

            <div className="action-detail-badges">
              <span className={`action-severity ${severityClass(selectedAction.severity)}`}>
                {selectedAction.severity}
              </span>
              <span className={`action-status ${statusClass(selectedAction.status)}`}>
                {selectedAction.status}
              </span>
            </div>

            <div className="action-detail-grid">
              <div>
                <span>Store</span>
                <strong>{selectedAction.store_name || selectedAction.store_id}</strong>
              </div>
              <div>
                <span>Location</span>
                <strong>{selectedAction.city || "—"}</strong>
              </div>
              <div>
                <span>Issue Category</span>
                <strong>{selectedAction.issue_type_id || "—"}</strong>
              </div>
              <div>
                <span>Recurrence Count</span>
                <strong>{selectedAction.recurrence_count || 1}</strong>
              </div>
              <div>
                <span>Created</span>
                <strong>{formatDate(selectedAction.created_at)}</strong>
              </div>
              <div>
                <span>Last Updated</span>
                <strong>{formatDate(selectedAction.updated_at)}</strong>
              </div>
            </div>

            <div className="action-recommendation-box">
              <div className="action-recommendation-title">
                <ShieldAlert size={17} />
                PRISM Recommended Action
              </div>
              <p>{selectedAction.recommended_action || "No recommendation available."}</p>
            </div>

            <div className="action-update-section">
              <h3>Update Action</h3>

              <label>Assigned Team</label>
              <input
                value={assignedTeam}
                onChange={(e) => setAssignedTeam(e.target.value)}
                placeholder="Enter responsible team"
              />

              <label>Status</label>
              <select
                value={nextStatus}
                onChange={(e) => setNextStatus(e.target.value)}
              >
                {STATUSES.map((status) => (
                  <option
                    key={status}
                    value={status}
                    disabled={
                      STATUSES.indexOf(status) <
                      STATUSES.indexOf(selectedAction.status)
                    }
                  >
                    {status}
                  </option>
                ))}
              </select>

              {nextStatus === "Resolved" && (
                <>
                  <label>Resolution Note <span>*Required</span></label>
                  <textarea
                    value={resolutionNote}
                    onChange={(e) => setResolutionNote(e.target.value)}
                    placeholder="Describe the corrective action taken and how the issue was verified..."
                    rows={3}
                  />
                </>
              )}

              <button
                className="action-primary-btn action-save-btn"
                onClick={updateAction}
                disabled={saving}
              >
                {saving ? <Loader2 className="action-spinner" size={16} /> : <CheckCircle2 size={16} />}
                Save Updates
              </button>
            </div>

            <div className="action-history-section">
              <h3><History size={17} /> Activity History</h3>

              {historyLoading ? (
                <p className="action-muted">Loading history...</p>
              ) : history.length === 0 ? (
                <p className="action-muted">No history available.</p>
              ) : (
                <div className="action-timeline">
                  {history.map((item) => (
                    <div className="action-timeline-item" key={item.history_id}>
                      <div className="action-timeline-dot" />
                      <div>
                        <strong>
                          {item.previous_status
                            ? `${item.previous_status} → ${item.new_status}`
                            : `Action ${item.new_status}`}
                        </strong>
                        <span>{item.changed_by || "System"} · {formatDate(item.changed_at)}</span>
                        {item.note && <p>{item.note}</p>}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
