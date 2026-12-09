"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api, PlanTask, Run, RunEvent, RunStatus, STATUS_LABEL, TERMINAL } from "@/lib/api";

const MAIN_PATH: RunStatus[] = [
  "submitted", "planning", "awaiting_approval", "executing",
  "analysing", "verifying", "generating_report", "completed",
];

export default function RunPage() {
  const { id } = useParams<{ id: string }>();
  const [run, setRun] = useState<Run | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const lastSeq = useRef(0);

  const refresh = useCallback(async () => {
    try {
      const [r, evs] = await Promise.all([api.getRun(id), api.events(id, lastSeq.current)]);
      setRun(r);
      if (evs.length) {
        lastSeq.current = evs[evs.length - 1].seq;
        setEvents((prev) => [...prev, ...evs]);
      }
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id]);

  const finished = run !== null && TERMINAL.includes(run.status);
  useEffect(() => {
    refresh();
    if (finished) return; // stop polling once the run is completed, cancelled or failed
    const t = setInterval(refresh, 2000);
    return () => clearInterval(t);
  }, [refresh, finished]);

  if (!run) return <p className="muted">{error ?? "Loading…"}</p>;
  const active = !TERMINAL.includes(run.status);

  return (
    <>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <span className={`badge ${run.status}`}>{STATUS_LABEL[run.status]}</span>
        {active && (
          <button
            className="secondary"
            disabled={run.cancel_requested}
            onClick={() => api.cancel(run.id).then(refresh).catch((e) => setError(e.message))}
          >
            {run.cancel_requested ? "Cancelling…" : "Cancel run"}
          </button>
        )}
      </div>
      <h1 style={{ marginTop: 12 }}>{run.question}</h1>
      <Steps status={run.status} />
      {error && <p className="error small">{error}</p>}
      {run.status === "failed" && run.error && <div className="card error">Run failed: {run.error}</div>}

      {run.status === "awaiting_approval" && run.plan && (
        <ApprovalPanel run={run} onDone={refresh} onError={setError} />
      )}

      {run.report && (
        <>
          <h2>Report</h2>
          <article className="report">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{run.report}</ReactMarkdown>
          </article>
        </>
      )}

      {run.status !== "awaiting_approval" && run.plan && (
        <details style={{ marginTop: 20 }}>
          <summary>Brief and plan</summary>
          <PlanView brief={run.brief} plan={run.plan} />
        </details>
      )}

      <h2>Activity</h2>
      <div className="card events">
        {events.map((e) => (
          <div key={e.seq} className={e.kind === "error" ? "error" : ""}>
            <span className="muted">{new Date(e.created_at).toLocaleTimeString()}</span> {e.message}
          </div>
        ))}
      </div>
    </>
  );
}

function Steps({ status }: { status: RunStatus }) {
  const idx = MAIN_PATH.indexOf(status);
  return (
    <div className="steps">
      {MAIN_PATH.map((s, i) => (
        <span key={s} className={idx === -1 ? "" : i < idx ? "done" : i === idx ? "current" : ""}>
          {STATUS_LABEL[s]}
        </span>
      ))}
      {idx === -1 && <span className="current">{STATUS_LABEL[status]}</span>}
    </div>
  );
}

function PlanView({ brief, plan }: { brief: string | null; plan: PlanTask[] }) {
  return (
    <>
      {brief && <div className="card"><strong>Brief</strong><p style={{ whiteSpace: "pre-wrap" }}>{brief}</p></div>}
      {plan.map((t, i) => (
        <div className="task" key={i}>
          <div className="kind">{t.kind}</div>
          <strong>{t.title}</strong>
          <div>{t.objective}</div>
        </div>
      ))}
    </>
  );
}

function ApprovalPanel({ run, onDone, onError }: {
  run: Run; onDone: () => void; onError: (m: string) => void;
}) {
  const [plan, setPlan] = useState<PlanTask[]>(run.plan ?? []);
  const [feedback, setFeedback] = useState("");
  const [busy, setBusy] = useState(false);

  async function act(action: "approve" | "edit" | "reject") {
    setBusy(true);
    try {
      if (action === "approve") await api.decide(run.id, "approve", { plan });
      else if (action === "edit") await api.decide(run.id, "edit", { feedback });
      else await api.decide(run.id, "reject");
      onDone();
    } catch (e) {
      onError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const update = (i: number, objective: string) =>
    setPlan((p) => p.map((t, j) => (j === i ? { ...t, objective } : t)));
  const remove = (i: number) => setPlan((p) => p.filter((_, j) => j !== i));

  return (
    <section>
      <h2>Review the plan</h2>
      {run.brief && <div className="card"><strong>Brief</strong><p style={{ whiteSpace: "pre-wrap" }}>{run.brief}</p></div>}
      <p className="muted small">Edit task objectives or remove tasks, then approve. Or ask for a new plan with feedback.</p>
      {plan.map((t, i) => (
        <div className="task" key={i}>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <div><span className="kind">{t.kind}</span> <strong>{t.title}</strong></div>
            <button className="secondary small" onClick={() => remove(i)} disabled={plan.length <= 1}>Remove</button>
          </div>
          <textarea value={t.objective} onChange={(e) => update(i, e.target.value)} style={{ minHeight: 60, marginTop: 6 }} />
        </div>
      ))}
      <div className="row" style={{ marginTop: 8 }}>
        <button className="approve" disabled={busy || plan.length === 0} onClick={() => act("approve")}>Approve and start research</button>
        <button className="danger" disabled={busy} onClick={() => act("reject")}>Reject</button>
      </div>
      <div className="card" style={{ marginTop: 16 }}>
        <strong>Request a new plan</strong>
        <textarea value={feedback} onChange={(e) => setFeedback(e.target.value)} placeholder="e.g. Focus on West Africa and include pricing data" style={{ marginTop: 8 }} />
        <button className="secondary" style={{ marginTop: 8 }} disabled={busy || !feedback.trim()} onClick={() => act("edit")}>Send feedback</button>
      </div>
    </section>
  );
}
