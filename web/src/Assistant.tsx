import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ChevronDown,
  CornerDownLeft,
  LoaderCircle,
  MessageCircleQuestion,
  Search,
  Sparkles,
  X,
} from "lucide-react";
import { api, title, type Health, type Report, type Source } from "./api";

function send<T>(path: string, data: unknown) {
  return api<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

type Proposal = { edits: string[]; clarifications: string[]; model: string };

export function RequestBuilder({
  initial,
  apply,
  close,
}: {
  initial: string;
  apply: (s: string) => void;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [note, write] = useState(initial);
  const [proposal, set] = useState<Proposal>();
  const [draft, update] = useState("");
  const [busy, working] = useState(false);
  const [error, warn] = useState("");
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  async function generate() {
    if (busy || note.trim().length < 2) return;
    working(true);
    warn("");
    try {
      const result = await send<Proposal>("requests/parse", {
        text: note,
        allow_external: true,
      });
      set(result);
      update(result.edits.join("\n"));
    } catch (e) {
      warn((e as Error).message);
    } finally {
      working(false);
    }
  }
  return (
    <dialog
      className="sheet builder"
      ref={dialog}
      onCancel={close}
      aria-labelledby="builder-title"
    >
      <div className="row">
        <h2 id="builder-title">
          <Sparkles /> Draft a checklist
        </h2>
        <button aria-label="Close checklist" className="icon" onClick={close}>
          <X />
        </button>
      </div>
      <p>
        Describe several edits together. Check the proposed wording before using
        it.
      </p>
      <label htmlFor="note">Negotiation note</label>
      <textarea
        id="note"
        autoFocus
        value={note}
        rows={4}
        disabled={busy}
        maxLength={3000}
        onChange={(e) => {
          write(e.target.value);
          set(undefined);
          warn("");
        }}
        placeholder="Give us 30 calendar days to pay after receipt, shorten termination notice to 45 calendar days and delete the renewal clause."
      />
      {!proposal && (
        <>
          <small>
            Only this note goes to Google Gemini. Use fictional information.
          </small>
          {error && (
            <div role="alert" className="alert">
              {error}
            </div>
          )}
          <div className="right">
            <button
              className="primary"
              onClick={generate}
              disabled={busy || note.trim().length < 2}
            >
              {busy ? (
                <>
                  <LoaderCircle className="spin" />
                  Drafting…
                </>
              ) : (
                <>
                  Send note to Gemini <ArrowRight />
                </>
              )}
            </button>
          </div>
        </>
      )}
      {proposal && (
        <>
          <label htmlFor="draft">Proposed edits · Review each line</label>
          <textarea
            id="draft"
            value={draft}
            rows={4}
            maxLength={8000}
            onChange={(e) => update(e.target.value)}
          />
          {proposal.clarifications.length > 0 && (
            <div className="clarify">
              <strong>Check these details</strong>
              {proposal.clarifications.map((s, i) => (
                <p key={i}>{s}</p>
              ))}
            </div>
          )}
          <small>
            This replaces the current checklist. Check amounts, units and
            exceptions.
          </small>
          <div className="right">
            <button className="secondary" onClick={() => set(undefined)}>
              Back
            </button>
            <button
              className="primary"
              disabled={!draft.trim()}
              onClick={() => apply(draft)}
            >
              Use these edits <ArrowRight />
            </button>
          </div>
        </>
      )}
    </dialog>
  );
}

type Reply = {
  answer: string;
  model: string | null;
  sources: Source[];
  warning: string | null;
  semantic: boolean;
};

function location(s: Source) {
  return (
    (s.version === "v1" ? "Original" : "Revised") +
    " · p. " +
    s.page +
    (s.section ? " · §" + s.section : "")
  );
}

function Questions({ report, health }: { report: Report; health?: Health }) {
  const [text, write] = useState("");
  const [reply, show] = useState<Reply>();
  const [asked, remember] = useState("");
  const [busy, working] = useState(false);
  const [error, warn] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  function changeQuestion(value: string) {
    write(value);
    show(undefined);
    warn("");
  }
  async function ask(external: boolean) {
    if (busy || text.trim().length < 2) return;
    working(true);
    warn("");
    show(undefined);
    remember(text);
    try {
      const answer = await send<Reply>(
        "comparisons/" + report.id + "/questions",
        { text, allow_external: external, use_semantic: !!health?.semantic },
      );
      show(answer);
    } catch (e) {
      warn((e as Error).message);
    } finally {
      working(false);
    }
  }
  const examples = [
    "What changed without my asking?",
    "Is there a renewal provision?",
    "Which clauses conflict?",
  ];
  return (
    <section className="question" aria-label="Ask about this comparison">
      <div className="prompts">
        {examples.map((q) => (
          <button
            disabled={busy}
            key={q}
            onClick={() => {
              changeQuestion(q);
              input.current?.focus();
            }}
          >
            {q}
          </button>
        ))}
      </div>
      <textarea
        aria-label="Question about these drafts"
        ref={input}
        rows={2}
        placeholder="Which payment terms changed?"
        maxLength={500}
        disabled={busy}
        value={text}
        onChange={(e) => changeQuestion(e.target.value)}
      />
      <div className="question-actions">
        <small>
          {health?.gemini
            ? "Ask Gemini sends this question, selected excerpts and comparison facts to Google. Use fictional information."
            : "Search the passages stored with this report. Gemini needs server setup."}
        </small>
        <div className="right">
          <button
            className="secondary"
            onClick={() => ask(false)}
            disabled={busy || text.trim().length < 2}
          >
            <Search />
            Search locally
          </button>
          {health?.gemini && (
            <button
              className="primary"
              onClick={() => ask(true)}
              disabled={busy || text.trim().length < 2}
            >
              <Sparkles />
              Ask Gemini
            </button>
          )}
        </div>
      </div>
      {busy && (
        <p role="status">
          <LoaderCircle className="spin" /> Finding supporting passages…
        </p>
      )}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      {reply && (
        <div className="reply" aria-live="polite">
          <small>
            {reply.model || "Local search"}
            {reply.semantic && " · MiniLM"} · This answer is temporary
          </small>
          <strong>{asked}</strong>
          <p>{reply.answer}</p>
          {reply.warning && <div className="alert">{reply.warning}</div>}
          <div className="references">
            {reply.sources.map((s) => (
              <article key={s.id}>
                <small>
                  {location(s)} · {s.heading}
                </small>
                <blockquote>{s.quote}</blockquote>
              </article>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}

export function Assistant({
  report,
  health,
  inspect,
}: {
  report: Report;
  health?: Health;
  inspect: (topic: string) => void;
}) {
  const [open, expand] = useState(report.insights.length > 0);
  const [questions, ask] = useState(false);
  const sources = new Map(
    report.findings.flatMap((f) => [...f.v1, ...f.v2]).map((s) => [s.id, s]),
  );
  return (
    <div className="assistant sheet">
      <div className="assistant-head">
        {report.insights.length ? (
          <button
            aria-expanded={open}
            className="summary-toggle"
            onClick={() => expand(!open)}
          >
            <Sparkles /> Gemini summary · Local findings <ChevronDown />
          </button>
        ) : (
          <strong>
            <MessageCircleQuestion />
            Explore the evidence
          </strong>
        )}
        <button
          className="secondary"
          aria-expanded={questions}
          onClick={() => ask(!questions)}
        >
          {questions ? <X /> : <CornerDownLeft />}
          {questions ? "Close questions" : "Ask these drafts"}
        </button>
      </div>
      {open && report.insights.length > 0 && (
        <div className="insights">
          {report.insights.map((b) => (
            <button key={b.topic} onClick={() => inspect(b.topic)}>
              <strong>{title(b.topic)}</strong>
              <span>
                {b.text}
                <small>
                  {b.source_ids
                    .map((id) => sources.get(id))
                    .filter((s): s is Source => !!s)
                    .map(location)
                    .join("   /   ")}
                </small>
              </span>
              <ArrowRight />
            </button>
          ))}
          <small>
            AI interpretation · Check the original passages before relying on
            it.
          </small>
        </div>
      )}
      {questions && <Questions report={report} health={health} />}
    </div>
  );
}
