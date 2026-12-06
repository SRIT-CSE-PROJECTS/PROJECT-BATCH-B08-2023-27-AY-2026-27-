import { useEffect, useState } from "react";
import api, { errorMessage } from "../api";
import { useAuth } from "../auth";

const FIELDS = [
  ["name", "Business name", "text"],
  ["business_type", "Business type (for example Retail)", "text"],
  ["target_revenue", "Monthly revenue target", "number"],
  ["baseline_revenue", "Baseline monthly revenue", "number"],
  ["baseline_expenses", "Baseline monthly expenses", "number"],
  ["baseline_customers", "Baseline monthly customers", "number"],
];

export default function Settings() {
  const { refresh } = useAuth();
  const [form, setForm] = useState(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    api.get("/api/business")
      .then((res) => {
        const f = {};
        FIELDS.forEach(([key]) => { f[key] = res.data[key] ?? ""; });
        setForm(f);
      })
      .catch((err) => setError(errorMessage(err)));
  }, []);

  const update = (e) => { setSaved(false); setForm({ ...form, [e.target.name]: e.target.value }); };

  async function submit(e) {
    e.preventDefault();
    setError("");
    const payload = {};
    FIELDS.forEach(([key, , type]) => {
      payload[key] = type === "number" ? (form[key] === "" ? null : Number(form[key])) : form[key];
    });
    try {
      await api.put("/api/business", payload);
      await refresh();
      setSaved(true);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  if (!form) return <p className="center">{error || "Loading…"}</p>;

  return (
    <section className="card">
      <h1>Business settings</h1>
      <p className="muted">
        Your baseline values and target are used to compare your actual performance with your own goals.
      </p>
      <form onSubmit={submit}>
        <div className="row">
          {FIELDS.map(([key, label, type]) => (
            <label key={key}>{label}
              <input name={key} type={type} min={type === "number" ? "0" : undefined}
                     step={type === "number" ? "any" : undefined}
                     value={form[key]} onChange={update} required={key === "name"} />
            </label>
          ))}
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        {saved && <p className="muted">Saved.</p>}
        <button>Save settings</button>
      </form>
    </section>
  );
}