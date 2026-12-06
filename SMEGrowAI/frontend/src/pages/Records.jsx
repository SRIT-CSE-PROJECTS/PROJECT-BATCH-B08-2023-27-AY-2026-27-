import { useEffect, useState } from "react";
import api, { errorMessage } from "../api";

const EMPTY = { month: "", revenue: "", expenses: "", customers: "" };
const fmt = (n) => Number(n).toLocaleString();
const monthNo = (m) => { const [y, mo] = m.split("-").map(Number); return y * 12 + mo; };

function gapNote(records) {
  for (let i = records.length - 1; i > 0; i--) {
    if (monthNo(records[i].month) - monthNo(records[i - 1].month) !== 1) {
      return `There is a gap before ${records[i].month}. The analysis uses only the months from there onward.`;
    }
  }
  return "";
}

export default function Records() {
  const [records, setRecords] = useState([]);
  const [form, setForm] = useState(EMPTY);
  const [editingId, setEditingId] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function loadRecords() {
    try {
      const res = await api.get("/api/records");
      setRecords(res.data);
    } catch (err) {
      setError(errorMessage(err));
    }
  }
  useEffect(() => { loadRecords(); }, []);

  const update = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    const payload = {
      month: form.month,
      revenue: Number(form.revenue),
      expenses: Number(form.expenses),
      customers: Number(form.customers),
    };
    try {
      if (editingId) await api.put(`/api/records/${editingId}`, payload);
      else await api.post("/api/records", payload);
      setForm(EMPTY);
      setEditingId(null);
      await loadRecords();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function startEdit(r) {
    setEditingId(r.id);
    setForm({ month: r.month, revenue: r.revenue, expenses: r.expenses, customers: r.customers });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function remove(r) {
    if (!window.confirm(`Delete the record for ${r.month}?`)) return;
    try {
      await api.delete(`/api/records/${r.id}`);
      await loadRecords();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  const gap = gapNote(records);
  const thisMonth = new Date().toISOString().slice(0, 7);

  return (
    <>
      <section className="card">
        <h1>{editingId ? "Edit record" : "Add a monthly record"}</h1>
        <p className="muted">
          Enter your figures month by month, with no missing months. Personalised predictions unlock
          once you have 6 months of data.
        </p>
        <progress max="6" value={Math.min(records.length, 6)} />
        <p className="muted">{Math.min(records.length, 6)} of 6 months entered</p>

        <form onSubmit={submit}>
          <div className="row">
            <label>Month
              <input name="month" type="month" max={thisMonth} placeholder="YYYY-MM" pattern="\d{4}-\d{2}"
                     value={form.month} onChange={update} disabled={!!editingId} required />
            </label>
            <label>Revenue
              <input name="revenue" type="number" min="0" step="0.01" value={form.revenue} onChange={update} required />
            </label>
            <label>Total expenses
              <input name="expenses" type="number" min="0" step="0.01" value={form.expenses} onChange={update} required />
            </label>
            <label>Customers
              <input name="customers" type="number" min="0" step="1" value={form.customers} onChange={update} required />
            </label>
          </div>
          <p className="muted">Total expenses should include everything you paid out, including loan repayments.</p>
          {error && <p className="error" role="alert">{error}</p>}
          <button disabled={busy}>{busy ? "Saving…" : editingId ? "Save changes" : "Add record"}</button>
          {editingId && (
            <button type="button" className="secondary" onClick={() => { setEditingId(null); setForm(EMPTY); }}>
              Cancel
            </button>
          )}
        </form>
      </section>

      <section className="card">
        <h1>Your records</h1>
        {gap && <p className="notice">{gap}</p>}
        {records.length === 0 ? (
          <p className="muted">No records yet. Add your first month above.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Month</th><th>Revenue</th><th>Expenses</th><th>Profit</th><th>Customers</th><th></th></tr>
              </thead>
              <tbody>
                {[...records].reverse().map((r) => (
                  <tr key={r.id}>
                    <td>{r.month}</td>
                    <td>{fmt(r.revenue)}</td>
                    <td>{fmt(r.expenses)}</td>
                    <td className={r.profit < 0 ? "neg" : ""}>{fmt(r.profit)}</td>
                    <td>{fmt(r.customers)}</td>
                    <td className="actions">
                      <button className="secondary" onClick={() => startEdit(r)}>Edit</button>
                      <button className="secondary" onClick={() => remove(r)}>Delete</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}