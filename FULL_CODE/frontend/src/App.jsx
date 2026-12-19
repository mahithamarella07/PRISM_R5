
import { useEffect, useState } from "react";
import {
  Eye,
  EyeOff,
  Mail,
  LockKeyhole,
  ArrowUpRight,
  ShieldCheck,
  Building2,
  User,
} from "lucide-react";
import "./App.css";
import Dashboard from "./Dashboard";

const API_BASE_URL = "http://127.0.0.1:8000";

function PrismLogo() {
  return (
    <div className="prism-logo">
      <img src="/prism-logo.png" alt="PRISM logo" />
    </div>
  );
}

function CrystalArtwork() {
  return (
    <svg className="crystal-art" viewBox="0 0 650 650" aria-hidden="true">
      <defs>
        <linearGradient id="crystalMain" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#C6FFFF" stopOpacity=".95" />
          <stop offset="45%" stopColor="#42CFFF" stopOpacity=".8" />
          <stop offset="100%" stopColor="#B44DFF" stopOpacity=".85" />
        </linearGradient>
        <linearGradient id="crystalSide" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity=".75" />
          <stop offset="100%" stopColor="#8B55FF" stopOpacity=".12" />
        </linearGradient>
      </defs>

      <g className="crystal crystal-large">
        <polygon points="275,85 390,155 365,330 240,390 175,225" fill="url(#crystalMain)" />
        <polygon points="275,85 315,245 175,225" fill="url(#crystalSide)" />
        <polygon points="275,85 390,155 315,245" fill="#B6A0FF" fillOpacity=".55" />
        <polygon points="390,155 365,330 315,245" fill="#F28BE7" fillOpacity=".5" />
        <polygon points="175,225 315,245 240,390" fill="#49DFFF" fillOpacity=".35" />
        <path d="M275 85 L390 155 L365 330 L240 390 L175 225 Z" fill="none" stroke="#D8FFFF" strokeWidth="2" strokeOpacity=".8" />
      </g>

      <g className="crystal crystal-small crystal-left">
        <polygon points="100,265 155,225 185,305 145,375 80,335" fill="url(#crystalMain)" />
        <path d="M100 265 L155 225 L145 305 L80 335 Z" fill="url(#crystalSide)" />
        <path d="M155 225 L185 305 L145 305 Z" fill="#BDA1FF" fillOpacity=".6" />
        <path d="M100 265 L155 225 L185 305 L145 375 L80 335 Z" fill="none" stroke="#D9FFFF" strokeOpacity=".75" />
      </g>

      <g className="crystal crystal-small crystal-right">
        <polygon points="460,355 520,315 555,390 515,465 445,425" fill="url(#crystalMain)" />
        <path d="M460 355 L520 315 L515 390 L445 425 Z" fill="url(#crystalSide)" />
        <path d="M520 315 L555 390 L515 390 Z" fill="#D19BFF" fillOpacity=".6" />
        <path d="M460 355 L520 315 L555 390 L515 465 L445 425 Z" fill="none" stroke="#D9FFFF" strokeOpacity=".75" />
      </g>

      <g className="crystal crystal-tiny">
        <polygon points="440,115 475,92 495,137 468,177 425,153" fill="url(#crystalMain)" />
        <path d="M440 115 L475 92 L468 137 L425 153 Z" fill="url(#crystalSide)" />
        <path d="M440 115 L475 92 L495 137 L468 177 L425 153 Z" fill="none" stroke="#D9FFFF" strokeOpacity=".7" />
      </g>

      <g className="crystal crystal-tiny crystal-bottom">
        <polygon points="235,470 270,445 295,490 270,535 220,510" fill="url(#crystalMain)" />
        <path d="M235 470 L270 445 L270 490 L220 510 Z" fill="url(#crystalSide)" />
        <path d="M235 470 L270 445 L295 490 L270 535 L220 510 Z" fill="none" stroke="#D9FFFF" strokeOpacity=".7" />
      </g>
    </svg>
  );
}

function App() {
  const [authenticated, setAuthenticated] = useState(false);
  const [authChecking, setAuthChecking] = useState(true);

  const [isSignup, setIsSignup] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [name, setName] = useState("");
  const [organization, setOrganization] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMe] = useState(true);
  const [message, setMessage] = useState("");
  const [isError, setIsError] = useState(false);
  const [loading, setLoading] = useState(false);

  // Verify an existing session whenever the application starts.
  useEffect(() => {
    async function verifySession() {
      const token =
        localStorage.getItem("prism_token") ||
        sessionStorage.getItem("prism_token");

      if (!token) {
        setAuthChecking(false);
        return;
      }

      try {
        const response = await fetch(`${API_BASE_URL}/auth/me`, {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        });

        if (!response.ok) {
          throw new Error("Session expired");
        }

        const data = await response.json();

        if (!data.user) {
          throw new Error("Invalid session");
        }

        const savedUser =
          localStorage.getItem("prism_user") ||
          sessionStorage.getItem("prism_user");

        const user = {
          ...(savedUser ? JSON.parse(savedUser) : {}),
          ...data.user,
        };

        if (localStorage.getItem("prism_token")) {
          localStorage.setItem("prism_user", JSON.stringify(user));
        } else {
          sessionStorage.setItem("prism_user", JSON.stringify(user));
        }

        setAuthenticated(true);
      } catch {
        localStorage.removeItem("prism_token");
        localStorage.removeItem("prism_user");
        sessionStorage.removeItem("prism_token");
        sessionStorage.removeItem("prism_user");
        setAuthenticated(false);
      } finally {
        setAuthChecking(false);
      }
    }

    verifySession();
  }, []);

  function showStatus(text, error = false) {
    setMessage(text);
    setIsError(error);
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setMessage("");

    if (!email.trim() || !password) {
      showStatus("Please enter your email and password.", true);
      return;
    }

    if (isSignup && (!name.trim() || !organization.trim())) {
      showStatus("Please enter your name and organization.", true);
      return;
    }

   if (isSignup && password.length < 12) {
  showStatus("Your password must contain at least 12 characters.", true);
      return;
    }

    setLoading(true);

    try {
      const endpoint = isSignup ? "/auth/register" : "/auth/login";

      const body = isSignup
        ? {
            name: name.trim(),
            organization: organization.trim(),
            email: email.trim(),
            password,
          }
        : {
            email: email.trim(),
            password,
          };

      const response = await fetch(`${API_BASE_URL}${endpoint}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(body),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Authentication failed. Please try again."
        );
      }

      if (!data.token || !data.user) {
        throw new Error("The server did not return valid login information.");
      }

      if (rememberMe) {
        localStorage.setItem("prism_token", data.token);
        localStorage.setItem("prism_user", JSON.stringify(data.user));
        sessionStorage.removeItem("prism_token");
        sessionStorage.removeItem("prism_user");
      } else {
        sessionStorage.setItem("prism_token", data.token);
        sessionStorage.setItem("prism_user", JSON.stringify(data.user));
        localStorage.removeItem("prism_token");
        localStorage.removeItem("prism_user");
      }

      setPassword("");
      setAuthenticated(true);
    } catch (error) {
      showStatus(
        error.message === "Failed to fetch"
          ? "Cannot connect to PRISM. Check that the backend is running."
          : error.message,
        true
      );
    } finally {
      setLoading(false);
    }
  }

  function switchMode() {
    setIsSignup((current) => !current);
    setMessage("");
    setPassword("");
  }

  function handlePointerMove(e) {
    const bounds = e.currentTarget.getBoundingClientRect();
    const x = (e.clientX - bounds.left) / bounds.width - 0.5;
    const y = (e.clientY - bounds.top) / bounds.height - 0.5;

    e.currentTarget.style.setProperty("--pointer-x", `${x * 18}px`);
    e.currentTarget.style.setProperty("--pointer-y", `${y * 18}px`);
  }

  function resetPointer() {
    document.querySelector(".visual-panel")?.style.setProperty("--pointer-x", "0px");
    document.querySelector(".visual-panel")?.style.setProperty("--pointer-y", "0px");
  }

  if (authChecking) {
    return (
      <main className="login-page">
        <div className="form-message">Loading your PRISM workspace...</div>
      </main>
    );
  }

  if (authenticated) {
    return <Dashboard />;
  }

  return (
    <main className="login-page">
      <div className="login-shell">
        <section
          className="visual-panel"
          onPointerMove={handlePointerMove}
          onPointerLeave={resetPointer}
        >
          <div className="visual-overlay" />

          <div className="visual-copy">
            <span className="eyebrow">
              <span className="eyebrow-dot" />
              RETAIL INTELLIGENCE, REIMAGINED
            </span>
            <h1>
              Turn chatter
              <br />
              <span>into action.</span>
            </h1>
            <p>
              Every voice matters. Transform store feedback into
              meaningful insights and faster decisions.
            </p>
          </div>

          <CrystalArtwork />

          <div className="visual-footer">
            <span>LISTEN. UNDERSTAND. ACT.</span>
            <span className="visual-footer-line" />
            <span>01 / 03</span>
          </div>
        </section>

        <section className="form-panel">
          <div className="form-inner">
            <div className="mobile-brand">
              <PrismLogo />
              <span>PRISM</span>
            </div>

            <div className="form-heading">
              <div className="form-logo">
                <PrismLogo />
              </div>
              <h2>{isSignup ? "Create Account" : "Hello Again"}</h2>
              <p>
                {isSignup
                  ? "Create your account to access PRISM"
                  : "Welcome back, please enter your details"}
              </p>
            </div>

            <form className="login-form" onSubmit={handleSubmit}>
              {isSignup && (
                <>
                  <div className="field-group">
                    <label htmlFor="name">Full Name</label>
                    <div className="field">
                      <User size={18} />
                      <input
                        id="name"
                        type="text"
                        placeholder="Your full name"
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        autoComplete="name"
                      />
                    </div>
                  </div>

                  <div className="field-group">
                    <label htmlFor="organization">Organization</label>
                    <div className="field">
                      <Building2 size={18} />
                      <input
                        id="organization"
                        type="text"
                        placeholder="Your company or organization"
                        value={organization}
                        onChange={(e) => setOrganization(e.target.value)}
                      />
                    </div>
                  </div>
                </>
              )}

              <div className="field-group">
                <label htmlFor="email">Email</label>
                <div className="field">
                  <Mail size={18} />
                  <input
                    id="email"
                    type="email"
                    placeholder="name@company.com"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    autoComplete="username"
                  />
                </div>
              </div>

              <div className="field-group">
                <label htmlFor="password">Password</label>
                <div className="field">
                  <LockKeyhole size={18} />
                  <input
                    id="password"
                    type={showPassword ? "text" : "password"}
                    placeholder={isSignup ? "At least 12 characters" : "Your password"}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    autoComplete={isSignup ? "new-password" : "current-password"}
                  />
                  <button
                    type="button"
                    className="eye-button"
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    onClick={() => setShowPassword(!showPassword)}
                  >
                    {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                  </button>
                </div>
              </div>

              <div className="form-options">
                <label className="remember-option">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                  />
                  <span className="custom-checkbox" />
                  Remember me
                </label>

                {!isSignup && (
                  <button
                    type="button"
                    className="forgot-button"
                    onClick={() =>
                      showStatus("Password recovery is not configured yet.", true)
                    }
                  >
                    Forgot password?
                  </button>
                )}
              </div>

              <button
                type="submit"
                className="sign-in-button"
                disabled={loading}
              >
                <span>
                  {loading
                    ? "Please wait..."
                    : isSignup
                      ? "Create Account"
                      : "Sign In"}
                </span>
                <span className="button-arrow">
                  <ArrowUpRight size={21} />
                </span>
              </button>

              {message && (
                <p
                  className="form-message"
                  role="status"
                  style={{
                    color: isError ? "#ff7777" : "#55d6ad",
                  }}
                >
                  {message}
                </p>
              )}
            </form>

            <div className="signup-line">
              <span>
                {isSignup
                  ? "Already have an account?"
                  : "Don't have an account?"}
              </span>
              <button type="button" onClick={switchMode}>
                {isSignup ? "Sign in" : "Sign up"}
              </button>
            </div>

            {!isSignup && (
              <>
                <div className="or-divider">
                  <span />
                  <small>OR</small>
                  <span />
                </div>

                <button
                  type="button"
                  className="google-button"
                  onClick={() =>
                    showStatus("Google authentication is not configured yet.", true)
                  }
                >
                  <span className="google-letter">G</span>
                  <span>Login with Google</span>
                  <span className="google-arrow">
                    <ArrowUpRight size={18} />
                  </span>
                </button>
              </>
            )}

            <div className="form-security">
              <ShieldCheck size={16} />
              <span>Secure access to your PRISM workspace</span>
            </div>
          </div>
        </section>
      </div>

      <p className="page-note">
        PRISM <span>•</span> AI-POWERED RETAIL INTELLIGENCE PLATFORM
      </p>
    </main>
  );
}

export default App;
