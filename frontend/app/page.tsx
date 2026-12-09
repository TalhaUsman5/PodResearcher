"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, Run, STATUS_LABEL } from "@/lib/api";

export default function HomePage() {
  const router = useRouter();
  const [question, setQuestion] = useState("");
  const [runs, setRuns] = useState<Run[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listRuns().then(setRuns).catch((e) => setError(`Cannot reach the API: ${e.message}`));
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (question.trim().length < 3) return;
    setBusy(true);
    setError(null);
    try {
      const run = await api.createRun(question.trim());
      router.push(`/runs/${run.id}`);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <>
      <h1>New research run</h1>
      <p className="muted">Ask a question. The agent drafts a brief and plan for you to approve before it researches.</p>
      <form onSubmit={submit} className="card">
        <textarea
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="e.g. What are the main options for commercial solar financing in Lagos, and how do they compare?"
        />
        <div className="row" style={{ marginTop: 10 }}>
          <button type="submit" disabled={busy || question.trim().length < 3}>
            {busy ? "Starting…" : "Start research"}
          </button>
          {error && <span className="error small">{error}</span>}
        </div>
      </form>

      <h2>Recent runs</h2>
      {runs.length === 0 ? (
        <p className="muted">No runs yet.</p>
      ) : (
        <ul className="runlist">
          {runs.map((r) => (
            <li key={r.id}>
              <div>
                <Link href={`/runs/${r.id}`}>{r.question}</Link>
                <div className="muted small">{new Date(r.created_at).toLocaleString()}</div>
              </div>
              <span className={`badge ${r.status}`}>{STATUS_LABEL[r.status]}</span>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
