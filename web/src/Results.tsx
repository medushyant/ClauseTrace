import { useRef, useState } from "react";
import { Assistant } from "./Assistant";
import { diffWordsWithSpace } from "diff";
import {
  CircleCheck,
  CircleX,
  CircleAlert,
  CircleMinus,
  CirclePlus,
  CircleDashed,
  CircleEqual,
  CircleDot,
  ArrowRight,
  Trash2,
  Download,
  SquarePen,
  ScanText,
  ArrowLeftRight,
  FileCheck2,
  ChevronRight,
  MessageSquareText,
  TriangleAlert,
  Clock3,
} from "lucide-react";
import {
  api,
  type Report,
  type Health,
  type Finding,
  type Edit,
  type Source,
  type Review,
  title,
  date,
  sentence,
} from "./api";

const symbols = {
  implemented: CircleCheck,
  not_implemented: CircleX,
  partial: CircleMinus,
  needs_review: CircleAlert,
  added: CirclePlus,
  removed: CircleMinus,
  absent: CircleDashed,
  unchanged: CircleEqual,
  changed: ArrowLeftRight,
  unexpected: CircleDot,
};
const labels: Record<string, string> = {
  implemented: "Met",
  not_implemented: "Missed",
  partial: "Partial",
  absent: "Not found",
};
function Status({ name }: { name: string }) {
  const Icon = symbols[name as keyof typeof symbols] || CircleDot;
  return (
    <span className={"status " + name}>
      <Icon size={16} />
      {labels[name] || title(name)}
    </span>
  );
}
function loc(s: Source) {
  return (
    "Page " +
    s.page +
    (s.section ? " · § " + s.section : " · Passage " + s.id.split(":").pop())
  );
}
function quote(text: string, other?: string, conflict = false) {
  if (conflict)
    return text
      .split(
        /(\b\d+\s+(?:(?:business|calendar)\s+)?(?:days?|months?|years?)\b)/gi,
      )
      .map((v, i) => (i % 2 ? <mark key={i}>{v}</mark> : v));

  if (!other || text === other) return text;
  const parts = diffWordsWithSpace(other, text, { maxEditLength: 180 });
  if (!parts) return text;
  return parts.map((p, i) =>
    p.removed ? null : p.added ? <mark key={i}>{p.value}</mark> : p.value,
  );
}
function Evidence({ finding, report }: { finding: Finding; report: Report }) {
  return (
    <div className="proof">
      {(["v1", "v2"] as const).map((side, i) => {
        const refs = finding[side],
          doc = report.documents[i],
          opposite = i ? finding.v1 : finding.v2;
        return (
          <div key={side} className={side}>
            <div className="source-label">
              <strong>{i ? "Revised" : "Original"}</strong>
              {!refs.length && <small>{doc.pages} pages checked</small>}
            </div>
            {refs.length ? (
              refs.map((s) => (
                <article key={s.id}>
                  <div className="locator">
                    <span>{loc(s)}</span>
                    {s.heading}
                  </div>
                  {report.discoveries
                    .filter(
                      (d) => d.topic === finding.topic && d.source_id === s.id,
                    )
                    .map((d) => (
                      <div className="candidate" key={d.source_id}>
                        <TriangleAlert size={15} />
                        {d.signal} · Verify meaning
                      </div>
                    ))}
                  <blockquote>
                    {quote(
                      s.quote,
                      opposite[0]?.quote,
                      refs.length > 1 && finding.status === "needs_review",
                    )}
                  </blockquote>
                </article>
              ))
            ) : (
              <div className="missing">
                {doc.reliable
                  ? "Not found in the " +
                    (i ? "revised" : "original") +
                    " draft."
                  : "Could not establish absence. Check the section boundaries."}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
type Row = {
  key: string;
  topic: string;
  status: string;
  reason: string;
  edit?: Edit;
  finding?: Finding;
};
function events(report: Report, row: Row) {
  return report.reviews
    .filter(
      (r) =>
        r.target_kind === (row.edit ? "request" : "finding") &&
        String(r.target_id) === String(row.edit?.id ?? row.topic),
    )
    .reverse();
}
function ReviewBox({
  report,
  row,
  save,
}: {
  report: Report;
  row: Row;
  save: (r: Report) => void;
}) {
  const existing = events(report, row);
  const [note, write] = useState("");
  const [decision, select] = useState("");
  const [error, warn] = useState("");
  const [busy, working] = useState(false);
  async function submit() {
    if (!decision || busy) return;
    working(true);
    try {
      const body = {
        target_kind: row.edit ? "request" : "finding",
        target_id: row.edit?.id ?? row.topic,
        decision,
        note,
      };
      save(
        await api<Report>("comparisons/" + report.id + "/reviews", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }),
      );
      write("");
      select("");
      warn("");
    } catch {
      warn("Could not save the review. Check your connection and try again.");
    } finally {
      working(false);
    }
  }
  const event = (r: Review) => (
    <div className="event" key={r.created_at}>
      <strong>{title(r.decision)}</strong> · Local reviewer ·{" "}
      {date(r.created_at)}
      {r.note && <p>{r.note}</p>}
    </div>
  );
  return (
    <section className="review">
      <h3>
        <MessageSquareText />
        Reviewer decision
      </h3>
      {existing[0] && event(existing[0])}
      {existing.length > 1 && (
        <details>
          <summary>Earlier decisions ({existing.length - 1})</summary>
          {existing.slice(1).map(event)}
        </details>
      )}
      <div className="decisions">
        {["confirmed", "disputed", "deferred"].map((d, i) => (
          <button
            key={d}
            aria-pressed={decision === d}
            onClick={() => select(d)}
          >
            {["Confirm", "Dispute", "Defer"][i]}
          </button>
        ))}
      </div>
      <div className="save">
        <textarea
          rows={1}
          placeholder="Add an optional note"
          aria-label="Reviewer note"
          maxLength={1000}
          value={note}
          onChange={(e) => write(e.target.value)}
        />
        <button
          className="secondary"
          disabled={busy || !decision}
          onClick={submit}
        >
          Save review
        </button>
      </div>
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
export function Results({
  report: r,
  health,
  save,
  trash,
  revise,
}: {
  report: Report;
  health?: Health;
  save: (r: Report) => void;
  trash: () => void;
  revise?: () => void;
}) {
  const requested: Row[] = r.requests.map((e) => ({
    key: "request" + e.id,
    topic: e.topic,
    status: e.outcome,
    reason: e.reason,
    edit: e,
    finding: r.findings.find((f) => f.topic === e.topic),
  }));
  const all: Row[] = r.findings.map((f) => ({
    key: f.topic,
    topic: f.topic,
    status: f.status,
    reason: f.reason,
    finding: f,
  }));
  const extra = all.filter((row) => r.unexpected_topics.includes(row.topic));
  const review = [
    ...requested,
    ...all.filter(
      (f) =>
        !requested.some(
          (q) => q.topic === f.topic && q.status === "needs_review",
        ),
    ),
  ].filter((row) => row.status === "needs_review");
  const groups = [requested, extra, review, all];
  const [tab, filter] = useState(requested.length ? 0 : 3);
  const [key, pick] = useState(
    requested.find((row) => ["partial", "needs_review"].includes(row.status))
      ?.key ||
      requested[0]?.key ||
      all.find((f) => f.status !== "absent")?.key,
  );
  const row = groups[tab].find((item) => item.key === key) ?? groups[tab][0];
  const panel = useRef<HTMLDivElement>(null);
  const [error, warn] = useState("");
  async function download() {
    try {
      const record = await api<Report>("comparisons/" + r.id);
      const anchor = document.createElement("a");
      anchor.href = URL.createObjectURL(
        new Blob([JSON.stringify(record, null, 2)], {
          type: "application/json",
        }),
      );
      anchor.download = "ClauseTrace-" + r.id.slice(0, 8) + ".json";
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(anchor.href), 1500);
    } catch {
      warn("Download failed. Reload this comparison and try again.");
    }
  }
  const other = r.unexpected_changes.filter((x) => x.topic === row?.topic);
  return (
    <>
      <div className="result-top">
        <div className="names">
          <span title={r.names[0]}>{r.names[0]}</span>
          <ArrowRight />
          <span title={r.names[1]}>{r.names[1]}</span>
        </div>
        <div className="right">
          {revise && (
            <button className="secondary" onClick={revise}>
              <SquarePen />
              Edit requests
            </button>
          )}
          <button className="secondary" onClick={download}>
            <Download />
            Export JSON
          </button>
          <button className="icon" aria-label="Delete report" onClick={trash}>
            <Trash2 />
          </button>
        </div>
      </div>
      <h1 className="headline">{sentence(r.summary)}</h1>
      <div className="details">
        <Clock3 size={15} />
        {date(r.created_at)} · {title(r.mode_used)}{" "}
        {r.mode_used !== r.mode_requested ? "fallback" : "mode"} ·{" "}
        {r.elapsed_ms} ms {r.model && " · " + r.model}
        {r.semantic && r.mode_used !== "semantic" && " · MiniLM"}
        {!!r.ai_passages &&
          " · " + r.ai_passages + " passages checked by Gemini"}
        {!!r.ai_readings && " · " + r.ai_readings + " deadline readings checked"}
        {!!r.tokens && " · " + r.tokens + " tokens"}
      </div>
      {error && <p role="alert">{error}</p>}
      {r.warnings.map((w, i) => (
        <div key={i} className="alert">
          <TriangleAlert />
          {w}
        </div>
      ))}
      <Assistant
        report={r}
        health={health}
        inspect={(topic) => {
          filter(3);
          pick(topic);
          requestAnimationFrame(() =>
            panel.current?.scrollIntoView({ block: "start" }),
          );
        }}
      />
      <div className="tabs" role="group" aria-label="Filter findings">
        {["Requested", "Unexpected", "Needs review", "All topics"].map(
          (text, i) => (
            <button
              key={text}
              aria-pressed={tab === i}
              onClick={() => {
                filter(i);
                pick(groups[i][0]?.key);
              }}
            >
              {text}
              <span>{groups[i].length}</span>
            </button>
          ),
        )}
      </div>
      {row ? (
        <div className="workspace">
          <div className="queue sheet">
            {groups[tab].map((item) => (
              <button
                key={item.key}
                aria-pressed={item.key === row.key}
                onClick={() => {
                  pick(item.key);
                  if (window.innerWidth <= 760)
                    requestAnimationFrame(() =>
                      panel.current?.scrollIntoView({ block: "start" }),
                    );
                }}
              >
                <div>
                  <strong>
                    {item.edit && (
                      <small>{String(item.edit.id).padStart(2, "0")}</small>
                    )}
                    {title(item.topic)}
                  </strong>
                  <Status name={item.status} />
                </div>
                {item.edit && <span className="short">{item.edit.text}</span>}
                {events(r, item).length > 0 && (
                  <small className="saved">
                    <FileCheck2 />
                    {title(events(r, item)[0].decision)}
                  </small>
                )}
                <ChevronRight className="point" />
              </button>
            ))}
          </div>
          <div className="sheet inspector" ref={panel}>
            <div className="row">
              <h2>{title(row.topic)}</h2>
              <Status name={row.status} />
            </div>
            {row.edit && <p className="demand">{row.edit.text}</p>}
            <p className="reason">{row.reason}</p>
            {other.length > 0 && (
              <div className="other">
                <strong>
                  Unexpected {other.length > 1 ? "changes" : "change"}
                </strong>
                {other.map((x) => (
                  <p key={x.field}>{x.reason}</p>
                ))}
              </div>
            )}
            {row.finding && (
              <>
                <h3>
                  <ScanText />
                  Source evidence
                  {row.finding.source_matched && (
                    <small>
                      <CircleCheck size={14} />
                      {row.finding.v1.length && row.finding.v2.length
                        ? "Sources matched"
                        : row.finding.v1.length
                          ? "Original matched"
                          : "Revised matched"}
                    </small>
                  )}
                </h3>
                <Evidence finding={row.finding} report={r} />
                {r.model_checks
                  .filter((x) => x.topic === row.topic)
                  .map((c) => (
                    <small key={c.source_id}>
                      Assisted check ·{" "}
                      {loc(
                        [...row.finding!.v1, ...row.finding!.v2].find(
                          (s) => s.id === c.source_id,
                        )!,
                      )}{" "}
                      · {title(c.result)}
                    </small>
                  ))}
              </>
            )}
            <ReviewBox key={row.key} row={row} report={r} save={save} />
          </div>
        </div>
      ) : (
        <div className="sheet empty">
          {!requested.length && tab !== 2
            ? "Comparison only. Open All topics to inspect differences."
            : "No findings in this filter."}
        </div>
      )}
      <details className="coverage">
        <summary>
          Coverage and unmatched passages (
          {r.documents.reduce((n, d) => n + d.unmatched.length, 0)})
        </summary>
        <p>
          The engine checks termination, payment, renewal, confidentiality,
          assignment and liability. Source matched means the text was located.
          Verify the interpretation yourself.
        </p>
        {r.documents.map((d, i) => (
          <div key={i}>
            <strong>{i ? "Revised" : "Original"}</strong> · {d.pages} pages
            checked · {d.candidates} of {d.passages} passages matched a topic
            {d.unmatched.map((s) => (
              <p key={s.id}>
                {loc(s)} {s.heading} — {s.quote}
              </p>
            ))}
          </div>
        ))}
      </details>
    </>
  );
}
