import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { errorMessage } from "../api";

export default function AuthPage({ mode }) {
  const isSignup = mode === "signup";
  const { login, signup } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", password: "", business_name: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const update = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (isSignup) await signup(form.email, form.password, form.business_name);
      else await login(form.email, form.password);
      navigate("/");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-card">
      <h1>{isSignup ? "Create your account" : "Welcome back"}</h1>
      <form onSubmit={submit}>
        {isSignup && (
          <label>
            Business name
            <input name="business_name" value={form.business_name} onChange={update} required />
          </label>
        )}
        <label>
          Email
          <input type="email" name="email" value={form.email} onChange={update} required />
        </label>
        <label>
          Password
          <input type="password" name="password" value={form.password} onChange={update}
                 minLength={8} required />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button disabled={busy}>{busy ? "Please wait…" : isSignup ? "Sign up" : "Log in"}</button>
      </form>
      <p className="muted">
        {isSignup
          ? <>Already have an account? <Link to="/login">Log in</Link></>
          : <>New here? <Link to="/signup">Create an account</Link></>}
      </p>
    </main>
  );
}