import { useEffect, useState } from "react";
import { IS_AWS, setFirstPassword, signIn, signedIn } from "./api.js";

export default function AuthGate({ children }) {
  const [authenticated, setAuthenticated] = useState(signedIn());
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [challenge, setChallenge] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const listener = () => setAuthenticated(false);
    window.addEventListener("carboniq-signout", listener);
    return () => window.removeEventListener("carboniq-signout", listener);
  }, []);
  if (!IS_AWS || authenticated) return children;
  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = challenge
        ? await setFirstPassword(
            challenge.username,
            password,
            challenge.session,
          )
        : await signIn(email, password);
      setPassword("");
      if (response.AuthenticationResult) setAuthenticated(true);
      else if (response.ChallengeName === "NEW_PASSWORD_REQUIRED")
        setChallenge({
          session: response.Session,
          username: response.ChallengeParameters?.USER_ID_FOR_SRP || email,
        });
      else
        throw new Error(
          "This account requires an additional sign-in step. Ask your administrator for help.",
        );
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="auth-page">
      <form className="auth-card" onSubmit={submit}>
        <div className="eyebrow">CARBONIQ · AWS CONNECTION</div>
        <h1>{challenge ? "Choose your password." : "Welcome to CarbonIQ."}</h1>
        <p>
          Sign in with the account your administrator created. AWS access keys
          do not belong here.
        </p>
        {!challenge && (
          <label>
            Email address
            <input
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
        )}
        <label>
          {challenge ? "New password (at least 12 characters)" : "Password"}
          <input
            type="password"
            autoComplete={challenge ? "new-password" : "current-password"}
            minLength={challenge ? 12 : 1}
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {error && (
          <p className="error-banner" role="alert">
            {error}
          </p>
        )}
        <button className="button primary" disabled={busy}>
          {busy
            ? "Signing in…"
            : challenge
              ? "Set password & sign in"
              : "Sign in"}
        </button>
        <small>
          Sign-in tokens stay in browser memory and are cleared when you refresh
          or sign out.
        </small>
      </form>
    </main>
  );
}
