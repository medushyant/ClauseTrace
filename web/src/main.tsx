import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowRight,
  ArrowLeftRight,
  History,
  Plus,
  ChevronDown,
  FileText,
  FilePenLine,
  ShieldCheck,
  LockKeyhole,
  Laptop,
  Sparkles,
  X,
  CircleAlert,
  CornerDownRight,
  Search,
  LoaderCircle,
  Trash2,
  ChevronRight,
} from "lucide-react";
import {
  api,
  type Report,
  type Recent,
  type Example,
  type Health,
  type Drafts,
  date,
  sentence,
  title,
} from "./api";
import { Illustration } from "./Illustration";
import { Results } from "./Results";
import { RequestBuilder } from "./Assistant";
import "./style.css";

const exampleDetails: Record<string, string> = {
  Willow: "A five-day payment gap",
  Cedar: "A renewal in different words",
  Orchid: "Conflicting notice periods",
  Aster: "Business vs. calendar days",
  Juniper: "A deleted clause",
  Cobalt: "Renewal by written agreement",
};

function Upload({
  file,
  label,
  set,
}: {
  file: File | null;
  label: string;
  set: (file: File | null) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [over, drag] = useState(false);
  const Icon = label === "Original" ? FileText : FilePenLine;
  return (
    <div
      className={"drop " + (over ? "over " : "") + (file ? "filled" : "")}
      onDragOver={(e) => {
        e.preventDefault();
        drag(true);
      }}
      onDragLeave={() => drag(false)}
      onDrop={(e) => {
        e.preventDefault();
        drag(false);
        if (e.dataTransfer.files[0]) set(e.dataTransfer.files[0]);
      }}
    >
      <input
        hidden
        aria-label={label + " PDF"}
        type="file"
        ref={input}
        accept=".pdf,application/pdf"
        onChange={(e) => {
          if (e.target.files?.[0]) set(e.target.files[0]);
          e.target.value = "";
        }}
      />
      <button
        type="button"
        className="pick"
        aria-label={(file ? "Replace " : "Browse files for ") + label}
        onClick={() => input.current?.click()}
      >
        <span className="fileicon">
          <Icon size={25} />
        </span>
        <span className="filemeta">
          <strong>{label}</strong>
          {file ? (
            <>
              <span className="filename" title={file.name}>
                {file.name}
              </span>
              <small>
                {Math.ceil(file.size / 1024)} KB · <u>Replace</u>
              </small>
            </>
          ) : (
            <span>
              Drop a PDF here or <u>browse files</u>
            </span>
          )}
        </span>
      </button>
      {file && (
        <button
          type="button"
          className="remove icon"
          aria-label={"Remove " + label}
          onClick={() => set(null)}
        >
          <X size={17} />
        </button>
      )}
    </div>
  );
}

function App() {
  const [page, navigate] = useState(location.hash.slice(1));
  const [samples, setSamples] = useState<Example[]>([]);
  const [health, ready] = useState<Health>();
  const [files, setFiles] = useState<Drafts>([null, null]);
  const [lines, edit] = useState("");
  const [mode, setMode] = useState("local");
  const external = mode === "gemini" || mode === "assisted";
  const [builder, openBuilder] = useState(false);
  const [consent, allow] = useState(false);
  const [report, show] = useState<Report>();
  const [recent, list] = useState<Recent[]>([]);
  const [search, filter] = useState("");
  const [busy, working] = useState("");
  const [error, warn] = useState("");
  const [menu, toggle] = useState(false);
  const [last, track] = useState("");
  const [deleting, confirm] = useState("");
  const popup = useRef<HTMLDivElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const comparing = page.startsWith("report/");
  const history = page === "history";
  const start = !comparing && !history;
  function go(target: string) {
    warn("");
    location.hash = target;
    window.scrollTo(0, 0);
  }
  async function run(message: string, task: () => Promise<void>) {
    if (busy) return;
    working(message);
    warn("");
    try {
      await task();
    } catch (e) {
      warn(
        e instanceof Error
          ? e.message
          : "Unable to load data. Please try again.",
      );
    } finally {
      working("");
    }
  }
  useEffect(() => {
    Promise.all([
      api<Health>("health"),
      api<Example[]>("examples?extended=true"),
    ])
      .then(([h, s]) => {
        ready(h);
        if (h.semantic) setMode("semantic");
        setSamples(s);
      })
      .catch(() =>
        warn("Could not connect to the local server. Start it and refresh."),
      );
    function change() {
      navigate(location.hash.slice(1));
      allow(false);
      openBuilder(false);
      confirm("");
      warn("");
      toggle(false);
      window.scrollTo(0, 0);
    }
    function outside(e: Event) {
      if (!popup.current?.contains(e.target as Node)) toggle(false);
    }
    function escape(e: KeyboardEvent) {
      if (e.key === "Escape") toggle(false);
    }
    window.addEventListener("hashchange", change);
    document.addEventListener("pointerdown", outside);
    window.addEventListener("keydown", escape);
    return () => {
      window.removeEventListener("hashchange", change);
      document.removeEventListener("pointerdown", outside);
      window.removeEventListener("keydown", escape);
    };
  }, []);
  useEffect(() => {
    let active = true;
    if (history)
      api<Recent[]>("comparisons?limit=100")
        .then((rows) => {
          if (active) list(rows);
        })
        .catch((e) => {
          if (active) warn(e.message);
        });
    if (comparing) {
      const id = page.slice(7);
      if (!/^[0-9a-f]{32}$/.test(id)) {
        warn("Invalid report link.");
        return;
      }
      api<Report>("comparisons/" + id)
        .then((r) => {
          if (active) show(r);
        })
        .catch((e) => {
          if (active) warn(e.message);
        });
    }
    return () => {
      active = false;
    };
  }, [page]);
  useEffect(() => {
    if (deleting) dialog.current?.showModal();
    else dialog.current?.close();
  }, [deleting]);
  function load(sample: Example) {
    toggle(false);
    run("Loading example", async () => {
      const pair = await Promise.all(
        ["v1", "v2"].map(async (v) => {
          const res = await fetch("/api/examples/" + sample.id + "/" + v);
          if (!res.ok) throw Error("Example unavailable. Try another pair.");
          return new File([await res.blob()], sample.name + "-" + v + ".pdf", {
            type: "application/pdf",
          });
        }),
      );
      setFiles([pair[0], pair[1]]);
      track("");
      edit(sample.requests_text.trim());
      allow(false);
    });
  }
  function compare() {
    run("Comparing drafts", async () => {
      const form = new FormData();
      files.forEach((file, i) => {
        if (!file)
          throw Error(
            "Choose both an original and a revised PDF, or try the Willow example.",
          );
        if (health && file.size > health.max_bytes)
          throw Error(
            "Choose a smaller " + (i ? "revised" : "original") + " PDF.",
          );
        form.append(i ? "revised" : "original", file);
      });
      form.append("requests_text", lines);
      form.append("mode", mode);
      form.append("allow_external", String(consent && external));
      const r = await api<Report>("comparisons", {
        method: "POST",
        body: form,
      });
      show(r);
      track(r.id);
      go("report/" + r.id);
    }).finally(() => allow(false));
  }
  function remove() {
    const id = deleting;
    confirm("");
    run("Deleting report", async () => {
      await api("comparisons/" + id, { method: "DELETE" });
      if (id === last) {
        setFiles([null, null]);
        edit("");
        track("");
      }
      list(recent.filter((r) => r.id !== id));
      show(undefined);
      go("history");
    });
  }
  function reset() {
    setFiles([null, null]);
    edit("");
    track("");
    allow(false);
    setMode(health?.semantic ? "semantic" : "local");
    go("new");
  }
  const willow = samples.find((s) => s.id === "D");
  const editCount = lines.split(/\r?\n/).filter((line) => line.trim()).length;
  const notice = error && (
    <p className="alert" role="alert">
      <CircleAlert />
      {error}
      <button
        type="button"
        className="icon"
        aria-label="Dismiss"
        onClick={() => warn("")}
      >
        <X />
      </button>
    </p>
  );
  return (
    <>
      <header>
        <nav>
          <a className="brand" href="#new">
            <img src="/mark.svg" alt="" width="36" />
            ClauseTrace
          </a>
          <button
            className={start ? "current" : ""}
            aria-label="New comparison"
            onClick={reset}
            disabled={!!busy}
          >
            <Plus />
            <span>
              New<span className="nav-detail"> comparison</span>
            </span>
          </button>
          <button
            className={history ? "current" : ""}
            onClick={() => {
              filter("");
              go("history");
            }}
            disabled={!!busy}
          >
            <History />
            History
          </button>
        </nav>
      </header>
      <main className={comparing ? "wide" : ""}>
        {!start && notice}
        {start ? (
          <>
            <div className="intro">
              <h1>
                Did the revised draft include
                <br className="break" /> the <em>edits you requested?</em>
              </h1>
              <Illustration />
            </div>
            <form
              className="sheet"
              onSubmit={(e) => {
                e.preventDefault();
                compare();
              }}
            >
              <fieldset disabled={!!busy}>
                <div className="row">
                  <h2>Contract drafts</h2>
                  <div className="split" ref={popup}>
                    <button
                      type="button"
                      onClick={() => willow && load(willow)}
                      disabled={!willow}
                    >
                      <FileText size={16} />
                      Try Willow example
                    </button>
                    <button
                      type="button"
                      aria-label="More examples"
                      title="Browse all six examples, including Cedar"
                      aria-controls={menu ? "examples" : undefined}
                      aria-expanded={menu}
                      onClick={() => toggle(!menu)}
                    >
                      <ChevronDown size={17} />
                    </button>
                    {menu && (
                      <div className="examples" id="examples">
                        <small>Fictional examples</small>
                        {samples
                          .slice()
                          .sort((a, b) => {
                            const order = Object.keys(exampleDetails);
                            return (
                              order.indexOf(a.name) - order.indexOf(b.name)
                            );
                          })
                          .map((s) => (
                            <button
                              type="button"
                              aria-label={s.name}
                              onClick={() => load(s)}
                              key={s.id}
                            >
                              <span>
                                <strong>{s.name}</strong>
                                <span>{exampleDetails[s.name]}</span>
                              </span>
                              <ArrowRight size={16} />
                            </button>
                          ))}
                      </div>
                    )}
                  </div>
                </div>
                <div className="pair">
                  <Upload
                    label="Original"
                    file={files[0]}
                    set={(f) => {
                      warn("");
                      track("");
                      allow(false);
                      setFiles([f, files[1]]);
                    }}
                  />
                  <button
                    type="button"
                    title="Swap drafts"
                    aria-label="Swap drafts"
                    className="swap icon"
                    onClick={() => {
                      track("");
                      allow(false);
                      setFiles([files[1], files[0]]);
                    }}
                  >
                    <ArrowLeftRight size={18} />
                  </button>
                  <Upload
                    label="Revised"
                    file={files[1]}
                    set={(f) => {
                      warn("");
                      track("");
                      allow(false);
                      setFiles([files[0], f]);
                    }}
                  />
                </div>
                <div className="limit">
                  Searchable PDFs · Up to {health?.max_pages ?? 20} pages and{" "}
                  {(health?.max_bytes ?? 10485760) / 1048576} MiB each
                </div>
                <div className="row requests">
                  <h2>
                    <label htmlFor="requests">Requested edits</label>
                  </h2>
                  {health?.gemini ? (
                    <button
                      type="button"
                      className="ai-link"
                      onClick={() => openBuilder(true)}
                    >
                      <Sparkles size={16} /> Draft with Gemini
                    </button>
                  ) : (
                    <small>
                      <CornerDownRight size={15} />
                      One edit per line
                    </small>
                  )}
                </div>
                <textarea
                  id="requests"
                  rows={3}
                  value={lines}
                  onChange={(e) => {
                    warn("");
                    allow(false);
                    edit(e.target.value);
                  }}
                  placeholder={
                    "Reduce termination notice to 30 calendar days.\nExtend the invoice deadline to 30 calendar days after receipt.\nDelete the entire renewal clause."
                  }
                  maxLength={8000}
                />
                <small>
                  {editCount
                    ? editCount +
                      (editCount === 1 ? " edit" : " edits") +
                      " · One per line"
                    : "Leave blank to compare drafts without a checklist."}
                </small>
                {notice}
                <div className="actions">
                  <div className="mode">
                    <div
                      className="segmented"
                      role="group"
                      aria-label="Analysis mode"
                    >
                      <button
                        type="button"
                        aria-pressed={mode === "local"}
                        onClick={() => {
                          setMode("local");
                          allow(false);
                        }}
                      >
                        <Laptop />
                        Local
                      </button>
                      {health?.semantic && (
                        <button
                          type="button"
                          aria-pressed={mode === "semantic"}
                          onClick={() => {
                            setMode("semantic");
                            allow(false);
                          }}
                        >
                          <Search />
                          MiniLM
                        </button>
                      )}
                      <button
                        type="button"
                        aria-pressed={mode === "gemini"}
                        disabled={!health?.gemini}
                        onClick={() => {
                          setMode("gemini");
                          allow(false);
                        }}
                      >
                        <Sparkles />
                        Gemini{!health?.gemini && <LockKeyhole size={13} />}
                      </button>
                      {health?.assisted && (
                        <button
                          type="button"
                          aria-pressed={mode === "assisted"}
                          title={
                            health?.assisted
                              ? "Check deadlines with OpenAI"
                              : "Requires server configuration"
                          }
                          disabled={!health?.assisted}
                          onClick={() => {
                            setMode("assisted");
                            allow(false);
                          }}
                        >
                          <Sparkles />
                          OpenAI
                        </button>
                      )}
                    </div>
                    {!external ? (
                      <small>
                        {mode === "semantic"
                          ? "On-device semantic search for reworded renewals."
                          : health?.gemini
                            ? "Local rules only. Choose Gemini for AI review and a summary."
                            : "Local analysis stays on this device. Gemini needs server setup."}
                      </small>
                    ) : (
                      <label className="consent">
                        <input
                          checked={consent}
                          type="checkbox"
                          onChange={(e) => allow(e.target.checked)}
                        />{" "}
                        {mode === "gemini"
                          ? "Send selected passages and comparison facts to Google Gemini for this review and summary. Use fictional drafts only."
                          : "Send deadline excerpts and IDs to OpenAI for this run."}
                      </label>
                    )}
                  </div>
                  <button
                    className="primary"
                    disabled={external && !consent}
                    type="submit"
                  >
                    {busy ? (
                      <>
                        <LoaderCircle className="spin" />
                        {busy}…
                      </>
                    ) : (
                      <>
                        Compare drafts
                        <ArrowRight size={20} />
                      </>
                    )}
                  </button>
                </div>
              </fieldset>
            </form>
            {builder && (
              <RequestBuilder
                initial={lines}
                close={() => openBuilder(false)}
                apply={(text) => {
                  edit(text);
                  allow(false);
                  openBuilder(false);
                  warn("");
                }}
              />
            )}
          </>
        ) : history ? (
          <>
            <div className="history-head">
              <h1>History</h1>
              <p>Up to 100 recent comparisons saved on this device.</p>
            </div>
            {recent.length > 0 && (
              <label className="search">
                <Search />
                <input
                  type="search"
                  placeholder="Search by file name"
                  value={search}
                  onChange={(e) => filter(e.target.value)}
                />
              </label>
            )}
            <div className="sheet recent">
              {!recent.length ? (
                <div className="empty">
                  <History size={36} />
                  <h2>No saved comparisons yet</h2>
                  <p>Compare two drafts to revisit findings and notes here.</p>
                  <button className="primary" onClick={reset}>
                    New comparison <ArrowRight />
                  </button>
                </div>
              ) : (
                recent
                  .filter((r) =>
                    r.names
                      .join(" ")
                      .toLowerCase()
                      .includes(search.toLowerCase()),
                  )
                  .map((r) => (
                    <div className="history-row" key={r.id}>
                      <button onClick={() => go("report/" + r.id)}>
                        <FileText />
                        <span>
                          <strong>{r.names.join(" → ")}</strong>
                          {sentence(r.summary)}
                          <small>
                            {date(r.created_at)} · {title(r.mode_used)} mode
                          </small>
                        </span>
                        <ChevronRight />
                      </button>
                      <button
                        aria-label="Delete report"
                        className="icon"
                        onClick={() => confirm(r.id)}
                      >
                        <Trash2 />
                      </button>
                    </div>
                  ))
              )}
              {recent.length > 0 &&
                recent.every(
                  (r) =>
                    !r.names
                      .join(" ")
                      .toLowerCase()
                      .includes(search.toLowerCase()),
                ) && <p className="empty">No matching file names.</p>}
            </div>
          </>
        ) : report && page === "report/" + report.id ? (
          <Results
            key={report.id}
            health={health}
            report={report}
            save={show}
            trash={() => confirm(report.id)}
            revise={last === report.id ? () => go("new") : undefined}
          />
        ) : (
          !error && <p role="status">Loading comparison…</p>
        )}
      </main>
      <footer>
        <span>
          <ShieldCheck />
          {external && start
            ? "Excerpts shared only with permission"
            : "Reports stored locally · PDFs discarded after analysis"}
        </span>
        <span>Six supported topics · Human review required</span>
      </footer>
      <dialog ref={dialog} onCancel={() => confirm("")}>
        <h2>Delete this comparison?</h2>
        <p>
          This permanently removes the saved report, evidence and review notes
          from this device.
        </p>
        <div className="right">
          <button className="secondary" onClick={() => confirm("")}>
            Cancel
          </button>
          <button className="danger" onClick={remove}>
            Delete permanently
          </button>
        </div>
      </dialog>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
