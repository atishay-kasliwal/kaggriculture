import { useState } from "react";
import snapshot from "./generated/dashboardSnapshot.json";

const money = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});

function formatMoney(value) {
  return typeof value === "number" ? money.format(value) : "—";
}

function formatDelta(value) {
  return typeof value === "number" ? `${value > 0 ? "+" : ""}${Math.round(value).toLocaleString()}` : "—";
}

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-US", {
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function outcomeClass(result) {
  if (result === "win") return "accepted";
  if (result === "loss") return "rejected";
  return "neutral";
}

function sourceLabel(status) {
  if (status === "replay_backed") return "Replay-backed";
  if (status === "metadata_only") return "Metadata only";
  if (status === "step_data_missing") return "Replay pending";
  return "Stored";
}

function compact(text, limit = 120) {
  if (!text) return "";
  return text.length <= limit ? text : `${text.slice(0, limit - 1).trimEnd()}…`;
}

function moveSummary(step, prefix) {
  const parts = [];
  if (step[`${prefix}Farmer`]) parts.push(step[`${prefix}Farmer`]);
  if (step[`${prefix}Market`]) parts.push(step[`${prefix}Market`]);
  if (step[`${prefix}Hands`]) parts.push(`Hands: ${step[`${prefix}Hands`]}`);
  return parts.join(" · ") || "PASS";
}

function Sparkline({ points, accent = "green" }) {
  const values = Array.isArray(points) ? points.map((point) => point?.gap).filter((value) => typeof value === "number") : [];
  if (values.length < 2) {
    return <div className="spark-empty">Gap curve appears once replay-backed day data is available.</div>;
  }
  const min = Math.min(...values, 0);
  const max = Math.max(...values, 0);
  const span = Math.max(1, max - min);
  const width = 240;
  const height = 72;
  const step = width / Math.max(1, values.length - 1);
  const coords = values
    .map((value, index) => {
      const x = index * step;
      const y = height - ((value - min) / span) * height;
      return `${x},${y}`;
    })
    .join(" ");
  const zeroY = height - ((0 - min) / span) * height;
  return (
    <div className="spark-box">
      <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">
        <line x1="0" y1={zeroY} x2={width} y2={zeroY} className="spark-zero" />
        <polyline className={`spark-line ${accent}`} points={coords} />
      </svg>
      <div className="spark-label">Closing cash gap by day</div>
    </div>
  );
}

function SubmissionCard({ submission }) {
  return (
    <article className="submission-card-react">
      <div className="submission-top">
        <div>
          <span className="eyebrow">{submission.label}</span>
          <h2>#{submission.id}</h2>
          <p>{submission.description}</p>
        </div>
        <div className="pill-stack">
          <span className="pill">{submission.status || "Unknown"}</span>
          <span className="pill">{formatDate(submission.submittedAt)}</span>
        </div>
      </div>
      <div className="metric-grid">
        <div className="metric-card">
          <small>Public Score</small>
          <strong>{submission.publicScore?.toFixed(1) ?? "—"}</strong>
        </div>
        <div className="metric-card">
          <small>Record</small>
          <strong>{`${submission.wins}-${submission.losses}-${submission.ties}`}</strong>
        </div>
        <div className="metric-card">
          <small>Avg Delta</small>
          <strong>{formatDelta(submission.avgDelta)}</strong>
        </div>
      </div>
      <div className="note-panel">
        <div className="note-row">
          <span className="note-label">Opening fingerprint</span>
          <span>{submission.topFarmer || "PASS"}</span>
        </div>
        <div className="note-market">{submission.topMarket || "No market pattern synced yet"}</div>
        <div className="note-divider" />
        <div className="note-row">
          <span className="note-label">Latest stored finding</span>
          <span>{submission.latestFindingTitle || "Awaiting stored analysis"}</span>
        </div>
        <div className="note-market">{compact(submission.latestFindingSummary || "Sync more replay artifacts to deepen the findings ledger.", 140)}</div>
      </div>
      <div className="pill-row">
        <span className="pill">Latest opponent: {submission.latestOpponent || "—"}</span>
        <span className="pill">Episodes synced: {submission.episodes}</span>
        <span className="pill">Replay-backed findings: {submission.replayFindings}</span>
      </div>
    </article>
  );
}

function IntelCard({ item }) {
  const matchup = item.ourOpeningStyle || item.opponentOpeningStyle
    ? `${item.ourOpeningStyle || "Unknown"} vs ${item.opponentOpeningStyle || "Unknown"}`
    : "Awaiting replay matchup";
  return (
    <article className="panel">
      <div className="panel-head">
        <div>
          <h3>{item.label} Intel</h3>
          <p>{item.description}</p>
        </div>
        <span className="pill">{item.findingsCount} stored findings</span>
      </div>
      <div className="metric-grid">
        <div className="metric-card">
          <small>Replay-backed</small>
          <strong>{item.replayFindings}</strong>
        </div>
        <div className="metric-card">
          <small>Metadata only</small>
          <strong>{item.metadataFindings}</strong>
        </div>
        <div className="metric-card">
          <small>Latest matchup</small>
          <strong>{compact(matchup, 26)}</strong>
        </div>
      </div>
      <div className="finding-title">{item.latestFindingTitle || "Awaiting stored analysis"}</div>
      <p className="finding-summary">{item.latestFindingSummary || "This submission has sync coverage, but its latest replay-backed insight has not landed yet."}</p>
      <div className="pill-row">
        <span className="pill">Recurring threat: {item.recurringThreat || "Not enough loss replays"}</span>
        <span className="pill">Recurring strength: {item.recurringStrength || "No stable win pattern yet"}</span>
        <span className="pill">{sourceLabel(item.findingStatus)}</span>
      </div>
      <Sparkline points={item.dailyGap} accent={item.label === "Previous" ? "clay" : "green"} />
    </article>
  );
}

function LedgerTable({ rows }) {
  if (!rows.length) {
    return <div className="empty-state">No stored findings yet.</div>;
  }
  return (
    <div className="table-shell">
      <table>
        <thead>
          <tr>
            <th>Submission</th>
            <th>Opponent</th>
            <th>Opening matchup</th>
            <th>Finding</th>
            <th>Swing</th>
            <th>Outcome</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={`${row.label}-${row.createdAt}-${index}`}>
              <td>
                <strong>{row.label}</strong>
                <div className="muted">{formatDate(row.createdAt)}</div>
              </td>
              <td>{row.opponent || "Unknown opponent"}</td>
              <td>{`${row.ourOpeningStyle || "—"} vs ${row.opponentOpeningStyle || "—"}`}</td>
              <td>
                <strong>{row.title || "Stored finding"}</strong>
                <div className="muted">{compact(row.summary, 110)}</div>
              </td>
              <td>{row.biggestSwingDay != null && row.biggestSwingValue != null ? `Day ${row.biggestSwingDay} · ${formatDelta(row.biggestSwingValue)}` : "—"}</td>
              <td>
                <span className={`badge ${outcomeClass(row.result)}`}>{row.result || "tie"} {formatDelta(row.delta)}</span>
                <div className="muted">{sourceLabel(row.findingStatus)}</div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function FilmNotes({ notes }) {
  if (!notes.length) {
    return <div className="empty-state">No film notes stored yet.</div>;
  }
  return (
    <div className="film-grid">
      {notes.map((note, index) => (
        <article className="panel" key={`${note.label}-${note.createdAt}-${index}`}>
          <div className="panel-head">
            <div>
              <h3>{note.label} vs {note.opponent || "Unknown opponent"}</h3>
              <p>{note.description} · {formatDate(note.createdAt)}</p>
            </div>
            <span className={`badge ${outcomeClass(note.result)}`}>{note.result || "tie"} {formatDelta(note.delta)}</span>
          </div>
          <div className="finding-title">{note.title || "Stored finding"}</div>
          <p className="finding-summary">{note.summary || "No summary stored."}</p>
          <div className="pill-row">
            <span className="pill">Our opener: {note.ourOpeningStyle || "Unknown"}</span>
            <span className="pill">Their opener: {note.opponentOpeningStyle || "Unknown"}</span>
            <span className="pill">{sourceLabel(note.findingStatus)}</span>
          </div>
          <div className="metric-grid">
            <div className="metric-card">
              <small>Best gap</small>
              <strong>{typeof note.peakGap === "number" ? formatDelta(note.peakGap) : "—"}</strong>
            </div>
            <div className="metric-card">
              <small>Worst gap</small>
              <strong>{typeof note.troughGap === "number" ? formatDelta(note.troughGap) : "—"}</strong>
            </div>
            <div className="metric-card">
              <small>Largest swing</small>
              <strong>{note.biggestSwingDay != null && note.biggestSwingValue != null ? `D${note.biggestSwingDay} ${formatDelta(note.biggestSwingValue)}` : "—"}</strong>
            </div>
          </div>
          <div className="sequence-grid">
            <div>
              <span className="sequence-label">Our early sequence</span>
              <p>{note.ourSignature.length ? note.ourSignature.join(" -> ") : "No stored signature"}</p>
            </div>
            <div>
              <span className="sequence-label">Their early sequence</span>
              <p>{note.opponentSignature.length ? note.opponentSignature.join(" -> ") : "No stored signature"}</p>
            </div>
          </div>
          <Sparkline points={note.dailyGap} accent={index % 2 ? "clay" : "green"} />
          <ul className="lesson-list-react">
            {(note.lessons.length ? note.lessons : ["No extra notes were stored for this game yet."]).map((lesson) => (
              <li key={lesson}>{lesson}</li>
            ))}
          </ul>
        </article>
      ))}
    </div>
  );
}

function OpeningBooks({ books }) {
  if (!books.length) {
    return <div className="empty-state">Opening books appear after replay sync.</div>;
  }
  return (
    <div className="book-grid">
      {books.map((book) => (
        <article className="panel" key={`${book.label}-${book.createdAt || "pending"}`}>
          <div className="panel-head">
            <div>
              <h3>{book.label} Opening Book</h3>
              <p>{book.hasReplay ? `Latest replay vs ${book.opponent || "unknown opponent"} on ${formatDate(book.createdAt)}` : "No replay has been synced for this submission yet."}</p>
            </div>
            {book.hasReplay ? <span className={`badge ${outcomeClass(book.result)}`}>{book.result} {formatDelta(book.delta)}</span> : <span className="pill">Replay pending</span>}
          </div>
          {!book.hasReplay ? (
            <div className="empty-state">Increase replay sync coverage to materialize this opening book.</div>
          ) : (
            <div className="table-shell">
              <table>
                <thead>
                  <tr>
                    <th>Turn</th>
                    <th>Us</th>
                    <th>Them</th>
                  </tr>
                </thead>
                <tbody>
                  {book.steps.map((step) => (
                    <tr key={`${book.label}-${step.step}`}>
                      <td>{`T${step.step}`}</td>
                      <td>{moveSummary(step, "our")}</td>
                      <td>{moveSummary(step, "opponent")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </article>
      ))}
    </div>
  );
}

export default function App() {
  const submissions = snapshot.submissions || [];
  const [selectedLabel, setSelectedLabel] = useState("All");
  const filters = ["All", ...submissions.map((submission) => submission.label)];
  const matches = (item) => selectedLabel === "All" || item.label === selectedLabel;
  const intel = (snapshot.submissionIntel || []).filter(matches);
  const ledger = (snapshot.findingsLedger || []).filter(matches);
  const notes = (snapshot.filmNotes || []).filter(matches);
  const books = (snapshot.openingBooks || []).filter(matches);
  const sync = snapshot.sync || {};

  if (snapshot.mode !== "kaggle") {
    return (
      <main className="app-shell">
        <section className="hero-shell">
          <div>
            <span className="eyebrow">React Match Desk</span>
            <h1>No Kaggle snapshot yet</h1>
            <p>Run the Kaggle sync to populate the React dashboard snapshot.</p>
          </div>
        </section>
      </main>
    );
  }

  return (
    <main className="app-shell">
      <section className="hero-shell">
        <div className="hero-copy">
          <span className="eyebrow">React Match Desk</span>
          <h1>Kaggriculture Strategy Desk</h1>
          <p>{snapshot.hero?.copy || "Tracked Kaggle submissions, stored findings, and replay-backed film notes."}</p>
          <div className="pill-row">
            <span className="pill">Generated: {formatDate(snapshot.generatedAt)}</span>
            <span className="pill">Submissions: {sync.syncedSubmissions ?? submissions.length}</span>
            <span className="pill">Episodes: {sync.syncedEpisodes ?? 0}</span>
            <span className="pill">Replays: {sync.downloadedReplays ?? 0}</span>
          </div>
        </div>
        <div className="hero-aside">
          <div className="hero-stat">
            <small>Current leader</small>
            <strong>{snapshot.hero?.leaderLabel || "—"}</strong>
            <span>{snapshot.hero?.leaderScore != null ? snapshot.hero.leaderScore.toFixed(1) : "No public score yet"}</span>
          </div>
          <div className="hero-stat">
            <small>Newest tracked build</small>
            <strong>{snapshot.hero?.freshestLabel || "—"}</strong>
            <span>{formatDate(snapshot.hero?.freshestSubmittedAt)}</span>
          </div>
        </div>
      </section>

      <section className="submission-grid">
        {submissions.map((submission) => (
          <SubmissionCard key={submission.id} submission={submission} />
        ))}
      </section>

      <section className="filter-bar">
        <div>
          <span className="eyebrow">View Focus</span>
          <h2>Stored Findings By Submission</h2>
        </div>
        <div className="segmented">
          {filters.map((filter) => (
            <button
              type="button"
              key={filter}
              className={filter === selectedLabel ? "segment active" : "segment"}
              onClick={() => setSelectedLabel(filter)}
            >
              {filter}
            </button>
          ))}
        </div>
      </section>

      <section className="panel-section">
        <div className="section-head">
          <h2>Submission Intel</h2>
          <p>Stable summaries for each tracked build, powered by stored per-game findings.</p>
        </div>
        <div className="intel-grid">
          {intel.map((item) => <IntelCard key={item.submissionId} item={item} />)}
        </div>
      </section>

      <section className="panel-section">
        <div className="section-head">
          <h2>Findings Ledger</h2>
          <p>One row per synced game, including metadata-only games that are waiting on replay artifacts.</p>
        </div>
        <LedgerTable rows={ledger} />
      </section>

      <section className="panel-section">
        <div className="section-head">
          <h2>Film Notes</h2>
          <p>Replay-backed game cards with opener matchup, gap curve, and stored lessons.</p>
        </div>
        <FilmNotes notes={notes} />
      </section>

      <section className="panel-section">
        <div className="section-head">
          <h2>Opening Books</h2>
          <p>The first 12 turns from the latest replay for each tracked submission.</p>
        </div>
        <OpeningBooks books={books} />
      </section>
    </main>
  );
}
