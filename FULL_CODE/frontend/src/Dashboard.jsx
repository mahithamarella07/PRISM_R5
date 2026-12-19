
import { useEffect, useMemo, useState } from "react";
import {
  Activity, AlertTriangle, ArrowUpRight, Building2, CheckCircle2,
  ChevronDown, CircleHelp, Clock3, FileDown, LayoutDashboard, LogOut, Menu,
  MessageSquare, RefreshCw, Search, ShieldAlert, SlidersHorizontal,
  Store, TrendingUp, Users, X, MapPin, CalendarDays, Tag,
  ExternalLink, Eye
} from "lucide-react";
import "./Dashboard.css";
import ActionCenter from "./ActionCenter";
import LiveIntelligence from "./LiveIntelligence";
import { MapContainer, TileLayer, Marker, Popup, useMap } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

const API = "http://127.0.0.1:8000";

function getToken() {
  return localStorage.getItem("prism_token") ||
    sessionStorage.getItem("prism_token");
}

function getUser() {
  try {
    return JSON.parse(localStorage.getItem("prism_user") ||
      sessionStorage.getItem("prism_user") || "{}");
  } catch {
    return {};
  }
}

function formatNumber(value) {
  return Number(value || 0).toLocaleString("en-IN");
}

function formatDate(value) {
  if (!value) return "Date unavailable";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-IN", {
    day: "2-digit", month: "long", year: "numeric",
    hour: "2-digit", minute: "2-digit"
  });
}

function getSeverityClass(severity) {
  const value = String(severity || "").toLowerCase();
  if (value === "critical") return "critical";
  if (value === "high") return "high";
  if (value === "medium") return "medium";
  if (value === "low") return "low";
  return "unclassified";
}

function StatCard({ icon: Icon, label, value, description, accent }) {
  return (
    <article className={`stat-card ${accent || ""}`}>
      <div className="stat-top">
        <span className="stat-label">{label}</span>
        <span className="stat-icon"><Icon size={19} /></span>
      </div>
      <div className="stat-value">{formatNumber(value)}</div>
      <div className="stat-description">{description}</div>
    </article>
  );
}

function SeverityChart({ data }) {
  const order = ["Critical", "High", "Medium", "Low"];
  const values = order.map(severity => ({
    severity,
    count: data.find(item =>
      String(item.severity).toLowerCase() === severity.toLowerCase()
    )?.count || 0
  }));

  const total = values.reduce((sum, item) => sum + item.count, 0);
  const maximum = Math.max(...values.map(item => item.count), 1);

  return (
    <div className="severity-chart">
      {values.map(item => (
        <div className="severity-row" key={item.severity}>
          <div className="severity-row-top">
            <span className={`severity-dot ${getSeverityClass(item.severity)}`} />
            <span className="severity-name">{item.severity}</span>
            <strong>{formatNumber(item.count)}</strong>
            <span className="severity-percent">
              {total ? ((item.count / total) * 100).toFixed(1) : 0}%
            </span>
          </div>
          <div className="severity-track">
            <div className={`severity-fill ${getSeverityClass(item.severity)}`}
              style={{ width: `${(item.count / maximum) * 100}%` }} />
          </div>
        </div>
      ))}
      {!total && <p className="empty-chart">No severity records available.</p>}
    </div>
  );
}

function IssueChart({ data }) {
  const maximum = Math.max(...data.map(item => Number(item.count || 0)), 1);
  if (!data.length) return <div className="empty-chart">No issue categories available.</div>;

  return (
    <div className="issue-chart">
      {data.slice(0, 7).map((item, index) => (
        <div className="issue-row" key={`${item.issue_type}-${index}`}>
          <div className="issue-row-heading">
            <span title={item.issue_type}>{item.issue_type}</span>
            <strong>{formatNumber(item.count)}</strong>
          </div>
          <div className="issue-track">
            <div className="issue-fill"
              style={{ width: `${(Number(item.count || 0) / maximum) * 100}%` }} />
          </div>
        </div>
      ))}
    </div>
  );
}

/* FEEDBACK DETAIL POPUP */
function FeedbackModal({ feedback, onClose }) {
  useEffect(() => {
    if (!feedback) return;

    function handleKeyDown(event) {
      if (event.key === "Escape") onClose();
    }

    document.addEventListener("keydown", handleKeyDown);
    document.body.style.overflow = "hidden";

    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = "";
    };
  }, [feedback, onClose]);

  if (!feedback) return null;

  const severity = getSeverityClass(feedback.severity);

  return (
    <div className="feedback-modal-overlay" onMouseDown={onClose}>
      <section
        className="feedback-modal"
        onMouseDown={event => event.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label="Feedback details"
      >
        <div className="feedback-modal-top">
          <div className="modal-title-icon">
            <MessageSquare size={23} />
          </div>
          <div className="modal-title-text">
            <span className="section-eyebrow">FEEDBACK INTELLIGENCE</span>
            <h2>Feedback details</h2>
            <p>Complete record information</p>
          </div>
          <button className="modal-close" onClick={onClose} aria-label="Close popup">
            <X size={21} />
          </button>
        </div>

        <div className="modal-record-id">
          <span>RECORD IDENTIFIER</span>
          <strong>{feedback.feedback_id || "Unavailable"}</strong>
        </div>

        <div className="modal-severity-section">
          <div>
            <span className="modal-field-label">SEVERITY LEVEL</span>
            <span className={`severity-badge ${severity}`}>
              {feedback.severity || "Unclassified"}
            </span>
          </div>
          <div className="modal-issue">
            <span className="modal-field-label">ISSUE CATEGORY</span>
            <strong>{feedback.issue_type || "Unclassified"}</strong>
          </div>
        </div>

        <div className="modal-feedback-content">
          <div className="modal-section-heading">
            <MessageSquare size={17} />
            <h3>Customer feedback</h3>
          </div>
          <p>{feedback.text || "No feedback text available."}</p>
        </div>

        <div className="modal-details-grid">
          <div className="modal-detail-card">
            <Store size={18} />
            <span>STORE</span>
            <strong>{feedback.store_name || feedback.store_id || "Unavailable"}</strong>
            <small>{feedback.store_id || ""}</small>
          </div>

          <div className="modal-detail-card">
            <MapPin size={18} />
            <span>LOCATION</span>
            <strong>{feedback.city || "Unavailable"}</strong>
          </div>

          <div className="modal-detail-card">
            <ExternalLink size={18} />
            <span>SOURCE CHANNEL</span>
            <strong>{String(feedback.channel || "Unknown").replaceAll("_", " ")}</strong>
          </div>

          <div className="modal-detail-card">
            <CalendarDays size={18} />
            <span>DATE RECEIVED</span>
            <strong>{formatDate(feedback.created_at)}</strong>
          </div>

          <div className="modal-detail-card">
            <Tag size={18} />
            <span>DEPARTMENT</span>
            <strong>{feedback.department || "Not assigned"}</strong>
          </div>

          <div className="modal-detail-card">
            <ShieldAlert size={18} />
            <span>ACTIONABILITY</span>
            <strong>
              {feedback.actionable === true || feedback.actionable === 1
                ? "Actionable"
                : feedback.actionable === false || feedback.actionable === 0
                  ? "Not actionable"
                  : "Unavailable"}
            </strong>
          </div>
        </div>

        <div className="modal-footer">
          <span><Eye size={15} /> Full feedback record</span>
          <button onClick={onClose}>Close details</button>
        </div>
      </section>
    </div>
  );
}

function FeedbackTable({ rows, onSelect }) {
  if (!rows?.length) {
    return (
      <div className="empty-table">
        <MessageSquare size={25} />
        <p>No feedback records found.</p>
      </div>
    );
  }

  return (
    <div className="table-scroll">
      <table className="feedback-table">
        <thead>
          <tr>
            <th>Feedback</th><th>Store</th><th>Channel</th>
            <th>Issue category</th><th>Severity</th><th>Date</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(row => (
            <tr key={row.feedback_id}
              className="clickable-feedback-row"
              onClick={() => onSelect(row)}
              tabIndex={0}
              onKeyDown={event => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onSelect(row);
                }
              }}
              title="Click to view full feedback details"
            >
              <td>
                <div className="feedback-cell">
                  <strong>{row.feedback_id}</strong>
                  <span title={row.text}>{row.text || "No feedback text"}</span>
                </div>
              </td>
              <td>
                <div className="store-cell">
                  <strong>{row.store_name || row.store_id || "—"}</strong>
                  <span>{row.city || ""}</span>
                </div>
              </td>
              <td>
                <span className="channel-tag">
                  {(row.channel || "Unknown").replaceAll("_", " ")}
                </span>
              </td>
              <td>{row.issue_type || "Unclassified"}</td>
              <td>
                <span className={`severity-badge ${getSeverityClass(row.severity)}`}>
                  {row.severity || "Unclassified"}
                </span>
              </td>
              <td>{formatDate(row.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}


const CITY_COORDS = {
  "Pune|Maharashtra": [18.5204, 73.8567],
  "Indore|Madhya Pradesh": [22.7196, 75.8577],
  "Patna|Bihar": [25.5941, 85.1376],
  "Mumbai|Maharashtra": [19.0760, 72.8777],
  "Salem|Tamil Nadu": [11.6643, 78.1460],
  "Ujjain|Madhya Pradesh": [23.1765, 75.7885],
  "Ranchi|Jharkhand": [23.3441, 85.3096],
  "Delhi|Delhi": [28.6139, 77.2090],
  "Chennai|Tamil Nadu": [13.0827, 80.2707],
  "Jabalpur|Madhya Pradesh": [23.1815, 79.9864],
  "Bhilai|Chhattisgarh": [21.2092, 81.4285],
  "Noida|Uttar Pradesh": [28.5355, 77.3910],
  "Chandigarh|Chandigarh": [30.7333, 76.7794],
  "Siliguri|West Bengal": [26.7271, 88.3953],
  "Howrah|West Bengal": [22.5958, 88.2636],
  "Raipur|Chhattisgarh": [21.2514, 81.6296],
  "Tiruchirappalli|Tamil Nadu": [10.7905, 78.7047],
  "Jaipur|Rajasthan": [26.9124, 75.7873],
  "Navi Mumbai|Maharashtra": [19.0330, 73.0297],
  "Kolkata|West Bengal": [22.5726, 88.3639],
  "Coimbatore|Tamil Nadu": [11.0168, 76.9558],
  "Thane|Maharashtra": [19.2183, 72.9781],
  "Lucknow|Uttar Pradesh": [26.8467, 80.9462],
  "Bhopal|Madhya Pradesh": [23.2599, 77.4126],
  "Ahmedabad|Gujarat": [23.0225, 72.5714],
  "Gurugram|Haryana": [28.4595, 77.0266],
  "Bengaluru|Karnataka": [12.9716, 77.5946],
  "Hyderabad|Telangana": [17.3850, 78.4867],
  "Surat|Gujarat": [21.1702, 72.8311],
  "Gwalior|Madhya Pradesh": [26.2183, 78.1828],
  "Nashik|Maharashtra": [19.9975, 73.7898],
  "Nagpur|Maharashtra": [21.1458, 79.0882],
  "Kochi|Kerala": [9.9312, 76.2673],
  "Guwahati|Assam": [26.1445, 91.7362],
  "Madurai|Tamil Nadu": [9.9252, 78.1198],
  "Dehradun|Uttarakhand": [30.3165, 78.0322],
  "Bhubaneswar|Odisha": [20.2961, 85.8245],
  "Ludhiana|Punjab": [30.9010, 75.8573],
  "Kanpur|Uttar Pradesh": [26.4499, 80.3319]
};
function MapController({ selectedCity }) {
  const map = useMap();

  useEffect(() => {
    if (selectedCity) {
      map.flyTo(selectedCity.coordinates, 8, {
        duration: 1.2
      });
    } else {
      map.flyTo([22.8, 79.0], 4, {
        duration: 1.2
      });
    }
  }, [selectedCity, map]);

  return null;
}

function StoreMap({ stores }) {
  const groupedStores = {};

  stores.forEach(store => {
    const key = `${store.city}|${store.state}`;
    if (!CITY_COORDS[key]) return;

    if (!groupedStores[key]) {
      groupedStores[key] = {
        city: store.city,
        state: store.state,
        coordinates: CITY_COORDS[key],
        stores: []
      };
    }

    groupedStores[key].stores.push(store);
  });
const unmappedStores = stores.filter(
  store => !CITY_COORDS[`${store.city}|${store.state}`]
);

console.log("Stores missing map coordinates:", unmappedStores);
  const cities = Object.values(groupedStores);
const storeIcon = (count) => L.divIcon({
  className: "prism-map-marker",
  html: `
    <div class="prism-map-marker-wrap">
      <span class="prism-map-pin"></span>
      <span class="prism-map-count">${count}</span>
    </div>
  `,
  iconSize: [38, 38],
  iconAnchor: [19, 19]
});
const [selectedCity, setSelectedCity] = useState(null);

  return (
    <section className="dashboard-panel store-map-panel">
      <div className="panel-heading">
        <div>
          <h3>Store Network</h3>
          <p>Geographical distribution across India · Approximate city locations</p>
        </div>
        <MapPin size={20} />
      </div>

      <div className="store-map-layout">
        <div className="store-map">
          <MapContainer
            center={[22.8, 79.0]}
            zoom={4}
            scrollWheelZoom={true}
            minZoom={4}
            maxZoom={12}
          >
            <MapController selectedCity={selectedCity} />
            <button
  className="prism-map-reset"
  onClick={() => setSelectedCity(null)}
  type="button"
>
  <RefreshCw size={13} />
  Reset map
</button>
            <TileLayer
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />

            {cities.map(city => (
              <Marker
                key={`${city.city}-${city.state}`}
                position={city.coordinates}
                icon={storeIcon(city.stores.length)}
              >
                <Popup>
                  <div className="prism-store-popup">
                    <strong>{city.city}</strong>
                    <span>{city.state}</span>
                    <b>{city.stores.length} stores</b>
                    {city.stores.map(store => (
                      <div key={store.store_id}>
                        <strong>{store.store_name}</strong>
                        <small>{store.store_id} · {store.format}</small>
                      </div>
                    ))}
                  </div>
                </Popup>
              </Marker>
            ))}
          </MapContainer>
          <div className="prism-map-legend">
  <span className="prism-map-legend-dot" />
  <span><strong>Store locations</strong> · Approximate city coordinates</span>
</div>
        </div>

        <div className="store-map-sidebar">
          <div className="map-summary">
            <span>STORES MAPPED</span>
            <strong>{cities.reduce((sum, city) => sum + city.stores.length, 0)}</strong>
            <span className="map-city-count">{cities.length} cities across India</span>
          </div>

          <div className="map-store-list">
            {cities
              .sort((a, b) => a.city.localeCompare(b.city))
              .map(city => (
               <div
  className={`map-store-item ${selectedCity?.city === city.city ? "active" : ""}`}
  key={`${city.city}-${city.state}`}
  onClick={() => setSelectedCity(city)}
  role="button"
  tabIndex={0}
 onKeyDown={(e) => {
  if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    setSelectedCity(city);
  }
}}
>
                  <span className="map-store-dot" />
                  <div>
                    <strong>{city.city}</strong>
                    <span>{city.stores.length} stores · {city.state}</span>
                  </div>
                </div>
              ))}
          </div>

          {cities.length === 0 && (
            <p className="map-coordinate-note">
              No recognized city locations were found.
            </p>
          )}
        </div>
      </div>
    </section>
  );
}


function Dashboard() {
  const [activePage, setActivePage] = useState("Overview");
  const [dashboard, setDashboard] = useState(null);
  const [feedback, setFeedback] = useState([]);
  const [feedbackTotal, setFeedbackTotal] = useState(0);
  const [stores, setStores] = useState([]);
const [emerging, setEmerging] = useState([]);
const [detectorFlags, setDetectorFlags] = useState([]);
const [detectorFlagCount, setDetectorFlagCount] = useState(0);
  const [search, setSearch] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [channelFilter, setChannelFilter] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [mobileMenu, setMobileMenu] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [reportDownloading, setReportDownloading] = useState(false);
  const [availableWeeks, setAvailableWeeks] = useState([]);
const [selectedWeek, setSelectedWeek] = useState("");
  const [selectedFeedback, setSelectedFeedback] = useState(null);

  const user = getUser();

const navigation = [
  { name: "Overview", icon: LayoutDashboard },
  { name: "Feedback Analysis", icon: MessageSquare },
  { name: "Live Intelligence Lab", icon: Activity },
  { name: "Emerging Issues", icon: TrendingUp },
  { name: "Action Center", icon: CheckCircle2 },
  { name: "Store Directory", icon: Store }
];
  async function apiRequest(path) {
    const token = getToken();
    if (!token) throw new Error("Your session has expired. Please sign in again.");

    const response = await fetch(`${API}${path}`, {
      headers: { Authorization: `Bearer ${token}` }
    });

    if (response.status === 401) {
      throw new Error("Your session has expired. Please sign in again.");
    }
    if (!response.ok) throw new Error(`Unable to load data (${response.status}).`);
    return response.json();
  }


async function downloadWeeklyReport() {
  const token = getToken();

  if (!token) {
    setError("Your session has expired. Please sign in again.");
    return;
  }

  if (!selectedWeek) {
    setError("Please select a reporting week.");
    return;
  }

  setReportDownloading(true);
  setError("");

  try {
    const response = await fetch(
      `${API}/api/reports/weekly?week_start=${encodeURIComponent(selectedWeek)}`,
      {
        method: "GET",
        headers: {
          Authorization: `Bearer ${token}`
        }
      }
    );

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(
        errorData.detail || "Unable to generate weekly report."
      );
    }

    const blob = await response.blob();

    if (blob.type !== "application/pdf") {
      throw new Error("The server did not return a valid PDF.");
    }

    const url = window.URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = `PRISM_Weekly_Report_${selectedWeek}.pdf`;

    document.body.appendChild(link);
    link.click();
    link.remove();

    window.setTimeout(() => {
      window.URL.revokeObjectURL(url);
    }, 1000);

  } catch (err) {
    setError(err.message || "Report download failed.");
  } finally {
    setReportDownloading(false);
  }
}

async function loadAvailableWeeks() {
  const token = getToken();

  if (!token) return;

  try {
    const response = await fetch(
      `${API}/api/reports/weekly/available-weeks`,
      {
        headers: {
          Authorization: `Bearer ${token}`
        }
      }
    );

    if (!response.ok) {
      throw new Error("Unable to load available reporting weeks.");
    }

    const data = await response.json();
    setAvailableWeeks(data.weeks || []);

    if (data.weeks?.length > 0) {
      setSelectedWeek(data.weeks[0].week_start);
    }

  } catch (err) {
    setError(err.message);
  }
}


  async function loadDashboard() {
    setRefreshing(true);
    setError("");
    try {
      const [dashboardData, feedbackData, storesData, emergingData] =
        await Promise.all([
          apiRequest("/api/dashboard"),
          apiRequest("/api/feedback?page=1&page_size=10"),
          apiRequest("/api/stores"),
          apiRequest("/api/emerging-issues")
        ]);

      setDashboard(dashboardData);
      setFeedback(feedbackData.feedback || []);
      setFeedbackTotal(feedbackData.total || 0);
      setStores(storesData.stores || []);
      setEmerging(emergingData.issues || []);
setDetectorFlags(emergingData.detector_flags || []);
setDetectorFlagCount(emergingData.detector_flag_count || 0);
    } catch (err) {
      setError(err.message || "Something went wrong while loading PRISM.");
      if (err.message?.toLowerCase().includes("session")) handleLogout();
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }

  async function loadFeedback(nextPage = 1) {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams({
        page: String(nextPage),
        page_size: "25"
      });
      if (search.trim()) params.set("search", search.trim());
      if (severityFilter) params.set("severity", severityFilter);
      if (channelFilter) params.set("channel", channelFilter);

      const data = await apiRequest(`/api/feedback?${params.toString()}`);
      setFeedback(data.feedback || []);
      setFeedbackTotal(data.total || 0);
      setPage(nextPage);
    } catch (err) {
      setError(err.message || "Unable to load feedback.");
    } finally {
      setLoading(false);
    }
  }

  async function loadStores() {
    setLoading(true);
    setError("");
    try {
      const data = await apiRequest("/api/stores");
      setStores(data.stores || []);
    } catch (err) {
      setError(err.message || "Unable to load stores.");
    } finally {
      setLoading(false);
    }
  }

 async function loadEmerging() {
  setLoading(true);
  setError("");

  try {
    const data = await apiRequest("/api/emerging-issues");

    setEmerging(data.issues || []);
    setDetectorFlags(data.detector_flags || []);
    setDetectorFlagCount(data.detector_flag_count || 0);
  } catch (err) {
    setError(err.message || "Unable to load emerging issues.");
  } finally {
    setLoading(false);
  }
}

 useEffect(() => {
  loadDashboard();
  loadAvailableWeeks();
}, []);

  useEffect(() => {
    if (activePage === "Feedback Analysis") loadFeedback(1);
    else if (activePage === "Store Directory") loadStores();
    else if (activePage === "Emerging Issues") loadEmerging();
  }, [activePage]);

  function handleLogout() {
    localStorage.removeItem("prism_token");
    localStorage.removeItem("prism_user");
    sessionStorage.removeItem("prism_token");
    sessionStorage.removeItem("prism_user");
    window.location.reload();
  }

  function changePage(name) {
    setActivePage(name);
    setMobileMenu(false);
    setError("");
  }

  function submitSearch(event) {
    event.preventDefault();
    loadFeedback(1);
  }

  const criticalCount = useMemo(() =>
    dashboard?.severity_breakdown?.find(item =>
      String(item.severity).toLowerCase() === "critical"
    )?.count || 0, [dashboard]);

  const highCount = useMemo(() =>
    dashboard?.severity_breakdown?.find(item =>
      String(item.severity).toLowerCase() === "high"
    )?.count || 0, [dashboard]);

  function renderOverview() {
    return (
      <>
        <section className="dashboard-welcome">
          <div>
            <span className="section-eyebrow">INTELLIGENCE OVERVIEW</span>
            <h2>Good to see you, {user.name?.split(" ")[0] || "there"}.</h2>
            <p>Here's what's happening across the feedback dataset.</p>
          </div>
         
<div className="welcome-actions">
   <select
    className="week-select"
    value={selectedWeek}
    onChange={(e) => setSelectedWeek(e.target.value)}
    disabled={availableWeeks.length === 0}
  >
    {availableWeeks.length === 0 ? (
      <option value="">No weeks available</option>
    ) : (
      availableWeeks.map((week) => (
        <option key={week.week_start} value={week.week_start}>
          {week.label}
        </option>
      ))
    )}
  </select>
  <button
    className="report-download-button"
    onClick={downloadWeeklyReport}
    disabled={reportDownloading}
  >
    <FileDown size={16} />
    {reportDownloading ? "Generating PDF..." : "Download Weekly Report"}
  </button>

  <button
    className="refresh-button"
    onClick={loadDashboard}
    disabled={refreshing}
  >
    <RefreshCw size={16} className={refreshing ? "spin-icon" : ""} />
    Refresh data
  </button>
</div>

        </section>

        {dashboard?.dataset_scope === "shared_challenge_dataset" && (
          <div className="dataset-notice">
            <CircleHelp size={17} />
            <span>Demo mode: metrics represent the shared hackathon dataset, not private organization feedback.</span>
          </div>
        )}

        <section className="stats-grid">
          <StatCard icon={MessageSquare} label="Total feedback"
            value={dashboard?.total_feedback} description="Records in the challenge dataset" accent="stat-purple" />
          <StatCard icon={CheckCircle2} label="Classified feedback"
            value={dashboard?.classified_feedback} description="Records with available labels" accent="stat-green" />
          <StatCard icon={AlertTriangle} label="Critical severity"
            value={criticalCount} description="Labelled critical records" accent="stat-red" />
          <StatCard icon={Building2} label="Stores"
            value={dashboard?.total_stores} description="Stores in the dataset" accent="stat-blue" />
        </section>

        <section className="dashboard-content-grid">
          <article className="dashboard-panel">
            <div className="panel-heading">
              <div><h3>Severity distribution</h3><p>Breakdown of labelled feedback</p></div>
              <ShieldAlert size={19} />
            </div>
            <SeverityChart data={dashboard?.severity_breakdown || []} />
            <div className="chart-footnote">{formatNumber(dashboard?.classified_feedback)} classified records</div>
          </article>

          <article className="dashboard-panel">
            <div className="panel-heading">
              <div><h3>Top issue categories</h3><p>Most frequent labelled issues</p></div>
              <Activity size={19} />
            </div>
            <IssueChart data={dashboard?.issue_breakdown || []} />
          </article>
        </section>

        <section className="dashboard-content-grid lower-grid">
          <article className="dashboard-panel">
            <div className="panel-heading">
              <div><h3>Feedback channels</h3><p>Where feedback was collected</p></div>
              <MessageSquare size={19} />
            </div>
            <div className="channel-list">
              {(dashboard?.channel_breakdown || []).map(item => (
                <div className="channel-row" key={item.channel}>
                  <span>{item.channel || "Unknown channel"}</span>
                  <strong>{formatNumber(item.count)}</strong>
                </div>
              ))}
              {!dashboard?.channel_breakdown?.length && <p className="empty-chart">No channel data available.</p>}
            </div>
          </article>

          <article className="dashboard-panel">
            <div className="panel-heading">
              <div><h3>Emerging issues</h3><p>Recent labelled issue activity</p></div>
              <TrendingUp size={19} />
            </div>
            <div className="emerging-mini-list">
              {emerging.slice(0, 5).map((item, index) => (
                <div className="emerging-mini-row" key={item.issue_type}>
                  <span className="emerging-rank">{String(index + 1).padStart(2, "0")}</span>
                  <span className="emerging-title">{item.issue_type}</span>
                  <strong>{formatNumber(item.recent_count)}</strong>
                </div>
              ))}
              {!emerging.length && <p className="empty-chart">No recent labelled issues found.</p>}
            </div>
            <button className="text-link" onClick={() => changePage("Emerging Issues")}>
              View all emerging issues <ArrowUpRight size={15} />
            </button>
          </article>
        </section>

        <section className="dashboard-panel recent-panel">
          <div className="panel-heading">
            <div><h3>Recent feedback</h3><p>Latest records from the dataset</p></div>
            <button className="text-link" onClick={() => changePage("Feedback Analysis")}>
              View all <ArrowUpRight size={15} />
            </button>
          </div>
          <FeedbackTable rows={feedback.slice(0, 8)} onSelect={setSelectedFeedback} />
        </section>
      </>
    );
  }

  function renderFeedback() {
    return (
      <>
        <section className="page-intro">
          <span className="section-eyebrow">FEEDBACK INTELLIGENCE</span>
          <h2>Feedback Analysis</h2>
          <p>Explore and filter individual feedback records. Select any row to see its full details.</p>
        </section>

        <section className="dashboard-panel feedback-panel">
          <form className="feedback-toolbar" onSubmit={submitSearch}>
            <div className="dashboard-search">
              <Search size={17} />
              <input value={search} onChange={event => setSearch(event.target.value)}
                placeholder="Search feedback text or ID..." />
            </div>

            <select value={severityFilter} onChange={event => setSeverityFilter(event.target.value)}
              aria-label="Filter by severity">
              <option value="">All severities</option>
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>

            <select value={channelFilter} onChange={event => setChannelFilter(event.target.value)}
              aria-label="Filter by channel">
              <option value="">All channels</option>
              <option value="online_review">Online Review</option>
              <option value="in_app">In-app Rating</option>
              <option value="call_centre">Call Centre</option>
              <option value="staff_shift_note">Staff Shift Note</option>
            </select>

            <button className="filter-button" type="submit">
              <SlidersHorizontal size={16} /> Apply
            </button>
          </form>

          <div className="results-count">
            Showing {formatNumber(feedback.length)} of {formatNumber(feedbackTotal)} matching records
          </div>

          <FeedbackTable rows={feedback} onSelect={setSelectedFeedback} />

          <div className="pagination">
            <button disabled={page <= 1 || loading} onClick={() => loadFeedback(page - 1)}>Previous</button>
            <span>Page {page}</span>
            <button disabled={page * 25 >= feedbackTotal || loading} onClick={() => loadFeedback(page + 1)}>Next</button>
          </div>
        </section>
      </>
    );
  }
function renderEmerging() {
  return (
    <>
      <section className="page-intro">
        <span className="section-eyebrow">RETAIL INTELLIGENCE</span>
        <h2>Emerging Issues</h2>
        <p>
          Identify rising operational problems and investigate
          the feedback records behind detected patterns.
        </p>
      </section>

      <div className="dataset-notice">
        <CircleHelp size={17} />
        <span>
          Historical challenge dataset analysis. Detector flags
          are not live social-media monitoring alerts.
        </span>
      </div>

      <section className="stats-grid">
        <StatCard
          icon={TrendingUp}
          label="Issue categories"
          value={emerging.length}
          description="Categories in trend analysis"
          accent="stat-purple"
        />
        <StatCard
          icon={AlertTriangle}
          label="Detected patterns"
          value={detectorFlagCount}
          description="Emerging issue flags"
          accent="stat-red"
        />
        <StatCard
          icon={Store}
          label="Stores monitored"
          value={stores.length}
          description="Stores in this organisation"
          accent="stat-blue"
        />
      </section>

      <section className="dashboard-panel emerging-panel">
        <div className="panel-heading">
          <div>
            <h3>Issue activity comparison</h3>
            <p>Recent period versus preceding period in the dataset</p>
          </div>
          <TrendingUp size={20} />
        </div>

        <div className="emerging-table">
          <div className="emerging-table-header">
            <span>Issue category</span>
            <span>Recent</span>
            <span>Previous</span>
            <span>Change</span>
          </div>

          {emerging.map(item => (
            <div className="emerging-table-row" key={item.issue_type}>
              <strong>{item.issue_type}</strong>
              <span>{formatNumber(item.recent_count)}</span>
              <span>{formatNumber(item.previous_count)}</span>
              <span className="change-value">
                {item.change_percent === null
                  ? "No baseline"
                  : `${item.change_percent > 0 ? "+" : ""}${item.change_percent}%`}
              </span>
            </div>
          ))}

          {!emerging.length && (
            <p className="empty-chart">
              No issue activity is available for this organisation.
            </p>
          )}
        </div>
      </section>

      <section className="dashboard-panel emerging-panel">
        <div className="panel-heading">
          <div>
            <h3>Emerging pattern alerts</h3>
            <p>
              Detected store-level issue patterns and their supporting evidence
            </p>
          </div>
          <ShieldAlert size={20} />
        </div>

        <div className="detector-alert-list">
          {detectorFlags.map((flag, index) => {
            const evidence =
              flag.evidence_records ||
              flag.evidence ||
              [];

            const evidenceCount =
              flag.evidence_count ?? evidence.length;

            return (
              <details className="detector-alert-card" key={
                flag.flag_id || `${flag.store_id}-${flag.issue_type}-${index}`
              }>
                <summary className="detector-alert-summary">
                  <div className="detector-alert-main">
                    <span className="detector-alert-number">
                      {String(index + 1).padStart(2, "0")}
                    </span>

                    <div>
                      <strong>
                        {flag.issue_type || flag.issue_label || "Emerging issue"}
                      </strong>

                      <span>
                        {flag.store_name || flag.store_id || "Store unavailable"}
                        {flag.city ? ` · ${flag.city}` : ""}
                      </span>
                    </div>
                  </div>

                  <div className="detector-alert-meta">
                    <span className="severity-badge high">
                      Detected
                    </span>
                    <span>{formatNumber(evidenceCount)} evidence records</span>
                    <ChevronDown size={17} />
                  </div>
                </summary>

                <div className="detector-alert-details">
                  <div className="detector-alert-info">
                    <div>
                      <span>STORE ID</span>
                      <strong>{flag.store_id || "Unavailable"}</strong>
                    </div>

                    <div>
                      <span>REGION</span>
                      <strong>{flag.region || "Unavailable"}</strong>
                    </div>

                    <div>
                      <span>CONFIDENCE</span>
                      <strong>
                        {flag.confidence != null
                          ? `${(Number(flag.confidence) * 100).toFixed(1)}%`
                          : "Unavailable"}
                      </strong>
                    </div>

                    <div>
                      <span>EVIDENCE COUNT</span>
                      <strong>{formatNumber(evidenceCount)}</strong>
                    </div>
                  </div>

                  <h4>Supporting feedback</h4>

                  {evidence.length > 0 ? (
                    <div className="detector-evidence-list">
                      {evidence.map((record, evidenceIndex) => (
                        <div
                          className="detector-evidence-item"
                          key={record.feedback_id || evidenceIndex}
                        >
                          <div>
                            <strong>
                              {record.feedback_id || `Evidence ${evidenceIndex + 1}`}
                            </strong>
                            <span>
                              {formatDate(record.created_at)}
                            </span>
                          </div>

                          <p>
                            {record.text ||
                              record.feedback_text ||
                              "Feedback text unavailable."}
                          </p>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="empty-chart">
                      Evidence details are unavailable for this flag.
                    </p>
                  )}
                </div>
              </details>
            );
          })}

          {!detectorFlags.length && (
            <div className="empty-table">
              <CheckCircle2 size={25} />
              <p>No emerging patterns have been detected for this organisation.</p>
            </div>
          )}
        </div>
      </section>
    </>
  );
}

 
function renderStores() {
  return (
    <>
      <section className="page-intro">
        <span className="section-eyebrow">STORE INTELLIGENCE</span>
        <h2>Store Network</h2>
        <p>Explore the geographical footprint of stores across the dataset.</p>
      </section>

      <section className="stats-grid store-stats">
        <StatCard
          icon={Store}
          label="Total stores"
          value={stores.length}
          description="Imported store records"
          accent="stat-blue"
        />
        <StatCard
          icon={Users}
          label="Feedback records"
          value={dashboard?.total_feedback}
          description="Across the shared dataset"
          accent="stat-purple"
        />
        <StatCard
          icon={AlertTriangle}
          label="High severity"
          value={highCount}
          description="Labelled high severity records"
          accent="stat-red"
        />
      </section>

      <StoreMap stores={stores} />

      <section className="dashboard-panel">
        <div className="panel-heading">
          <div>
            <h3>Registered dataset stores</h3>
            <p>{stores.length} store records available</p>
          </div>
          <Building2 size={20} />
        </div>

        <div className="store-grid">
          {stores.map(store => (
            <article className="store-card" key={store.store_id}>
              <div className="store-card-icon"><Store size={21} /></div>
              <div>
                <h4>{store.store_name || store.store_id}</h4>
                <p>{store.store_id}</p>
                <span>
                  {[store.city, store.state].filter(Boolean).join(", ") ||
                    "Location unavailable"}
                </span>
              </div>
              <span className="store-region">
                {store.region || store.format || "Store"}
              </span>
            </article>
          ))}
        </div>

        {!stores.length && (
          <p className="empty-chart">No stores available.</p>
        )}
      </section>
    </>
  );
}


  if (loading && !dashboard && !error) {
    return (
      <main className="dashboard-loading">
        <div className="loading-logo">P</div>
        <div className="loading-spinner" />
        <h2>Preparing your PRISM workspace</h2>
        <p>Connecting to retail intelligence data...</p>
      </main>
    );
  }

  return (
    <main className="prism-dashboard">
      <aside className={`dashboard-sidebar ${mobileMenu ? "mobile-open" : ""}`}>
        <div className="sidebar-brand">
          <div className="sidebar-logo">P</div>
          <div><strong>PRISM</strong><span>RETAIL INTELLIGENCE</span></div>
          <button className="mobile-close" onClick={() => setMobileMenu(false)} aria-label="Close menu">
            <X size={19} />
          </button>
        </div>

        <div className="sidebar-section-label">WORKSPACE</div>
        <nav className="sidebar-navigation">
          {navigation.map(item => {
            const Icon = item.icon;
            return (
              <button key={item.name}
                className={`nav-item ${activePage === item.name ? "active" : ""}`}
                onClick={() => changePage(item.name)}>
                <Icon size={18} /><span>{item.name}</span>
                {item.name === "Emerging Issues" && emerging.length > 0 &&
                  <span className="nav-count">{emerging.length}</span>}
              </button>
            );
          })}
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-status">
            <span className="status-indicator" />
            <div><strong>API Connected</strong><span>PRISM backend active</span></div>
          </div>
          <button className="logout-button" onClick={handleLogout}>
            <LogOut size={17} /> Sign out
          </button>
          <div className="sidebar-version">PRISM R5 <span>•</span> CHALLENGE EDITION</div>
        </div>
      </aside>

      {mobileMenu && <button className="sidebar-backdrop"
        onClick={() => setMobileMenu(false)} aria-label="Close navigation" />}

      <section className="dashboard-main">
        <header className="dashboard-topbar">
          <div className="topbar-left">
            <button className="menu-toggle" onClick={() => setMobileMenu(true)} aria-label="Open navigation">
              <Menu size={21} />
            </button>
            <div className="breadcrumb">
              <span>PRISM</span><span className="breadcrumb-divider">/</span><strong>{activePage}</strong>
            </div>
          </div>

          <div className="topbar-right">
            <div className="live-indicator"><span /> DATA CONNECTED</div>
            <button className="topbar-icon" title="Refresh current view" onClick={() => {
              if (activePage === "Overview") loadDashboard();
              if (activePage === "Feedback Analysis") loadFeedback(page);
              if (activePage === "Emerging Issues") loadEmerging();
              if (activePage === "Store Directory") loadStores();
            }}>
              <RefreshCw size={17} />
            </button>
            <div className="user-profile">
              <div className="user-avatar">{(user.name || "P").charAt(0).toUpperCase()}</div>
              <div className="user-profile-text">
                <strong>{user.name || "PRISM User"}</strong>
                <span>{user.email || "Workspace account"}</span>
              </div>
              <ChevronDown size={15} />
            </div>
          </div>
        </header>

        <div className="dashboard-page-content">
          {error && <div className="dashboard-error">
            <AlertTriangle size={17} /><span>{error}</span>
            <button onClick={() => setError("")} aria-label="Dismiss error"><X size={16} /></button>
          </div>}

          {activePage === "Overview" && renderOverview()}
{activePage === "Feedback Analysis" && renderFeedback()}
{activePage === "Live Intelligence Lab" && <LiveIntelligence />}
{activePage === "Emerging Issues" && renderEmerging()}
{activePage === "Action Center" && <ActionCenter />}
{activePage === "Store Directory" && renderStores()}

          {loading && dashboard && <div className="inline-loading">
            <RefreshCw size={15} className="spin-icon" /> Updating data...
          </div>}

          <footer className="dashboard-footer">
            <span>PRISM R5</span><span>VOICE OF STORE INTELLIGENCE ENGINE</span>
            <span>DATA FROM CHALLENGE DATASET</span>
          </footer>
        </div>
      </section>

      <FeedbackModal
        feedback={selectedFeedback}
        onClose={() => setSelectedFeedback(null)}
      />
    </main>
  );
}

export default Dashboard;
