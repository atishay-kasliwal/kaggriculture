import { useEffect, useState } from "react";
import snapshot from "./generated/dashboardSnapshot.json";

const LIVE_SWEEP_URL = `${import.meta.env.BASE_URL}liveSweepStatus.json`;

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

function formatSeconds(value) {
  if (typeof value !== "number" || Number.isNaN(value)) return "—";
  const rounded = Math.max(0, Math.round(value));
  return rounded.toLocaleString();
}

function formatDuration(value) {
  if (typeof value !== "number" || Number.isNaN(value)) return "—";
  const totalSeconds = Math.max(0, Math.round(value));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  if (hours > 0) return `${hours}h ${minutes}m ${seconds}s`;
  if (minutes > 0) return `${minutes}m ${seconds}s`;
  return `${seconds}s`;
}

function formatPercent(value) {
  return typeof value === "number" ? `${(value * 100).toFixed(1)}%` : "—";
}

function compact(text, limit = 120) {
  if (!text) return "—";
  return text.length <= limit ? text : `${text.slice(0, limit - 1).trimEnd()}…`;
}

function outcomeClass(result) {
  if (result === "win") return "win";
  if (result === "loss") return "loss";
  return "tie";
}

function sourceLabel(status) {
  if (status === "replay_backed") return "Replay-backed";
  if (status === "metadata_only") return "Metadata only";
  if (status === "step_data_missing") return "Replay pending";
  return "Stored";
}

function moveSummary(step, prefix) {
  const parts = [];
  if (step[`${prefix}Farmer`]) parts.push(step[`${prefix}Farmer`]);
  if (step[`${prefix}Market`]) parts.push(step[`${prefix}Market`]);
  if (step[`${prefix}Hands`]) parts.push(`Hands: ${step[`${prefix}Hands`]}`);
  return parts.join(" | ") || "PASS";
}

function StatusBadge({ result, children }) {
  return <span className={`status ${outcomeClass(result)}`}>{children}</span>;
}

function SweepStatusPanel({ status, error }) {
  if (error) {
    return <div className="empty-state">Live sweep status failed to load: {error}</div>;
  }
  if (!status || !status.available) {
    return <div className="empty-state">Live sweep status is not available yet.</div>;
  }

  const recentGames = status.recentGames || [];
  const topScenarios = status.topScenarios || [];

  return (
    <div className="live-grid">
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Status</th>
              <th>Progress</th>
              <th>ETA</th>
              <th>Avg game</th>
              <th>Updated</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>
                <strong>{status.status}</strong>
                <div className="cell-note">Sweep #{status.sweepId}</div>
              </td>
              <td>
                <strong>{`${status.completedGames} / ${status.matchupCount}`}</strong>
                <div className="cell-note">{formatPercent(status.progress)} complete</div>
              </td>
              <td>
                <strong>{formatSeconds(status.etaSeconds)}</strong>
                <div className="cell-note">{formatDuration(status.etaSeconds)}</div>
              </td>
              <td>
                <strong>{typeof status.avgElapsedMs === "number" ? `${(status.avgElapsedMs / 1000).toFixed(2)}s` : "—"}</strong>
                <div className="cell-note">{formatDate(status.estimatedFinishAt)} est. finish</div>
              </td>
              <td>
                <strong>{formatDate(status.generatedAt)}</strong>
                <div className="cell-note">{status.notes || "No notes"}</div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Top scenarios so far</th>
              <th>Family</th>
              <th>Record</th>
              <th>Avg money</th>
            </tr>
          </thead>
          <tbody>
            {topScenarios.length ? topScenarios.map((row) => (
              <tr key={row.label}>
                <td>{row.label}</td>
                <td>{row.family}</td>
                <td>{`${row.wins}-${row.losses}-${row.ties}`}</td>
                <td>
                  <strong>{formatMoney(row.avgMoney)}</strong>
                  <div className="cell-note">{`land ${row.avgLand?.toFixed?.(2) ?? "—"} · workers ${row.avgWorkers?.toFixed?.(2) ?? "—"}`}</div>
                </td>
              </tr>
            )) : (
              <tr>
                <td colSpan="4" className="cell-note">No completed scenarios yet.</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Recent games</th>
              <th>Seed</th>
              <th>Scoreline</th>
              <th>Runtime</th>
            </tr>
          </thead>
          <tbody>
            {recentGames.length ? recentGames.map((row) => (
              <tr key={row.gameId}>
                <td>
                  <strong>{row.scenario0}</strong>
                  <div className="cell-note">{`vs ${row.scenario1}`}</div>
                </td>
                <td>{row.seed}</td>
                <td>{`${Math.round(row.score0)} - ${Math.round(row.score1)}`}</td>
                <td>{formatDuration((row.elapsedMs || 0) / 1000)}</td>
              </tr>
            )) : (
              <tr>
                <td colSpan="4" className="cell-note">No finished games yet.</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function PastOpponentBenchmark({ benchmark }) {
  const rows = benchmark?.rows || [];
  const historicalCases = benchmark?.historicalCases || [];
  const comparisonRows = benchmark?.comparisonRows || [];

  if (!benchmark?.available && !historicalCases.length) {
    return <div className="empty-state">No replay-backed opponent benchmark cases are stored yet.</div>;
  }

  const comparisonTable = comparisonRows.length ? (
    <div className="table-wrap benchmark-comparison">
      <table>
        <thead>
          <tr>
            <th>Version</th>
            <th>Record</th>
            <th>Avg delta</th>
            <th>Avg reward</th>
            <th>Runtime</th>
            <th>Run</th>
          </tr>
        </thead>
        <tbody>
          {comparisonRows.map((row) => (
            <tr key={`${row.candidateLabel}-${row.runId}`}>
              <td><strong>{row.candidateLabel}</strong></td>
              <td>
                <strong>{`${row.wins}-${row.losses}-${row.ties}`}</strong>
                <div className="cell-note">{row.games} games · {row.caseCount} cases</div>
              </td>
              <td><strong>{formatDelta(row.avgDelta)}</strong></td>
              <td>
                <strong>{formatMoney(row.avgCandidateReward)}</strong>
                <div className="cell-note">opp {formatMoney(row.avgOpponentReward)}</div>
              </td>
              <td>{(row.maxTurnMs || 0).toFixed(1)}ms max turn</td>
              <td>
                #{row.runId}
                <div className="cell-note">{row.seedCount} seeds · {formatDate(row.completedAt)}</div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : null;

  if (!benchmark?.available || !rows.length) {
    return (
      <>
        {comparisonTable}
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Past case</th>
                <th>Historical result</th>
                <th>Opponent style</th>
                <th>Finding</th>
              </tr>
            </thead>
            <tbody>
              {historicalCases.map((row) => (
                <tr key={row.episodeId}>
                  <td>
                    <strong>{row.opponent || "Unknown"}</strong>
                    <div className="cell-note">{row.label} · episode {row.episodeId}</div>
                  </td>
                  <td>
                    <StatusBadge result={row.result}>{row.result} {formatDelta(row.delta)}</StatusBadge>
                  </td>
                  <td>{row.opponentOpeningStyle || "—"}</td>
                  <td>{row.title || "Replay-backed finding"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="cell-note table-footnote">Run the past-opponent benchmark to add local replay results to these cases.</div>
        </div>
      </>
    );
  }

  const run = benchmark.run || {};
  return (
    <>
      {comparisonTable}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Past case</th>
              <th>Historical result</th>
              <th>Local opponent</th>
              <th>Benchmark record</th>
              <th>Avg delta</th>
              <th>Avg reward</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.episodeId}>
                <td>
                  <strong>{row.opponent || "Unknown"}</strong>
                  <div className="cell-note">{row.label} · episode {row.episodeId}</div>
                </td>
                <td>
                  <StatusBadge result={row.historicalResult}>{row.historicalResult} {formatDelta(row.historicalDelta)}</StatusBadge>
                  <div className="cell-note">{row.opponentOpeningStyle || "Unknown style"}</div>
                </td>
                <td>
                  <strong>{row.mappedArchetype}</strong>
                  <div className="cell-note">{compact(row.archetypeDescription, 90)}</div>
                </td>
                <td>
                  <strong>{`${row.wins}-${row.losses}-${row.ties}`}</strong>
                  <div className="cell-note">{row.games} games · max turn {(row.maxTurnMs || 0).toFixed(1)}ms</div>
                </td>
                <td><strong>{formatDelta(row.avgDelta)}</strong></td>
                <td>
                  <strong>{formatMoney(row.avgCandidateReward)}</strong>
                  <div className="cell-note">opp {formatMoney(row.avgOpponentReward)}</div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="cell-note table-footnote">
          Candidate {run.candidateLabel || "—"} · run #{run.id} · {run.seedCount || 0} seeds per case · completed {formatDate(run.completedAt)}
        </div>
      </div>
    </>
  );
}

function SubmissionTable({ rows }) {
  if (!rows.length) {
    return <div className="empty-state">No tracked submissions yet.</div>;
  }

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Submission</th>
            <th>Score</th>
            <th>Record</th>
            <th>Avg delta</th>
            <th>Latest match</th>
            <th>Latest finding</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((submission) => (
            <tr key={submission.id}>
              <td>
                <strong>{submission.label}</strong>
                <div className="cell-note">#{submission.id} · {submission.status || "Unknown"}</div>
              </td>
              <td>
                <strong>{submission.publicScore?.toFixed(1) ?? "—"}</strong>
                <div className="cell-note">{formatDate(submission.submittedAt)}</div>
              </td>
              <td>
                <strong>{`${submission.wins}-${submission.losses}-${submission.ties}`}</strong>
                <div className="cell-note">{submission.episodes} synced episodes</div>
              </td>
              <td>
                <strong>{formatDelta(submission.avgDelta)}</strong>
                <div className="cell-note">{formatMoney(submission.avgReward)} avg reward</div>
              </td>
              <td>
                <strong>{submission.latestOpponent || "—"}</strong>
                <div className="cell-note">{formatDelta(submission.latestDelta)} · {formatDate(submission.latestEpisodeAt)}</div>
              </td>
              <td>
                <strong>{submission.latestFindingTitle || "Awaiting analysis"}</strong>
                <div className="cell-note">{compact(submission.latestFindingSummary, 120)}</div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function LossReviewTable({ rows }) {
  if (!rows.length) {
    return <div className="empty-state">No replay-backed losses are stored for this filter yet.</div>;
  }

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Submission</th>
            <th>Opponent</th>
            <th>Opening matchup</th>
            <th>Failure</th>
            <th>Swing</th>
            <th>Lesson</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((note, index) => (
            <tr key={`${note.label}-${note.createdAt}-${index}`}>
              <td>
                <strong>{note.label}</strong>
                <div className="cell-note">{formatDate(note.createdAt)}</div>
              </td>
              <td>
                <strong>{note.opponent || "Unknown"}</strong>
                <div className="cell-note">
                  <StatusBadge result={note.result}>{note.result || "tie"} {formatDelta(note.delta)}</StatusBadge>
                </div>
              </td>
              <td>{`${note.ourOpeningStyle || "—"} vs ${note.opponentOpeningStyle || "—"}`}</td>
              <td>
                <strong>{note.title || "Stored finding"}</strong>
                <div className="cell-note">{compact(note.summary, 120)}</div>
              </td>
              <td>{note.biggestSwingDay != null && note.biggestSwingValue != null ? `Day ${note.biggestSwingDay} · ${formatDelta(note.biggestSwingValue)}` : "—"}</td>
              <td>{compact((note.lessons || []).join(" "), 120)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function FindingsTable({ rows }) {
  if (!rows.length) {
    return <div className="empty-state">No findings stored for this filter yet.</div>;
  }

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>When</th>
            <th>Submission</th>
            <th>Opponent</th>
            <th>Outcome</th>
            <th>Opening matchup</th>
            <th>Finding</th>
            <th>Source</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={`${row.label}-${row.createdAt}-${index}`}>
              <td>{formatDate(row.createdAt)}</td>
              <td>{row.label}</td>
              <td>{row.opponent || "Unknown"}</td>
              <td>
                <StatusBadge result={row.result}>{row.result || "tie"} {formatDelta(row.delta)}</StatusBadge>
              </td>
              <td>{`${row.ourOpeningStyle || "—"} vs ${row.opponentOpeningStyle || "—"}`}</td>
              <td>
                <strong>{row.title || "Stored finding"}</strong>
                <div className="cell-note">{compact(row.summary, 110)}</div>
              </td>
              <td>{sourceLabel(row.findingStatus)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function OpeningBooks({ books }) {
  if (!books.length) {
    return <div className="empty-state">Opening books will appear here after replay sync.</div>;
  }

  return (
    <div className="details-list">
      {books.map((book) => (
        <details key={`${book.label}-${book.createdAt || "pending"}`} className="details-block">
          <summary>
            <span>{book.label} opening book</span>
            <span className="summary-meta">
              {book.hasReplay ? `${book.opponent || "Unknown"} · ${book.result || "tie"} ${formatDelta(book.delta)}` : "Replay pending"}
            </span>
          </summary>
          {!book.hasReplay ? (
            <div className="details-body empty-state">Sync a replay to materialize this opener trace.</div>
          ) : (
            <div className="details-body table-wrap">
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
        </details>
      ))}
    </div>
  );
}

export default function App() {
  const submissions = snapshot.submissions || [];
  const [selectedLabel, setSelectedLabel] = useState("All");
  const [sweepStatus, setSweepStatus] = useState(null);
  const [sweepError, setSweepError] = useState("");
  const filters = ["All", ...submissions.map((submission) => submission.label)];
  const matches = (item) => selectedLabel === "All" || item.label === selectedLabel;

  const ledger = (snapshot.findingsLedger || []).filter(matches);
  const lossNotes = (snapshot.filmNotes || []).filter((note) => matches(note) && note.result === "loss" && note.findingStatus === "replay_backed");
  const books = (snapshot.openingBooks || []).filter(matches);
  const sync = snapshot.sync || {};
  const pastOpponentBenchmark = snapshot.pastOpponentBenchmark || {};

  useEffect(() => {
    let cancelled = false;

    async function loadSweepStatus() {
      try {
        const response = await fetch(`${LIVE_SWEEP_URL}?t=${Date.now()}`, { cache: "no-store" });
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }
        const payload = await response.json();
        if (!cancelled) {
          setSweepStatus(payload);
          setSweepError("");
        }
      } catch (error) {
        if (!cancelled) {
          setSweepError(error instanceof Error ? error.message : "Unknown error");
        }
      }
    }

    loadSweepStatus();
    const timer = window.setInterval(loadSweepStatus, 5000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, []);

  if (snapshot.mode !== "kaggle") {
    return (
      <main className="app-shell">
        <header className="page-header">
          <h1>Kaggriculture strategy desk</h1>
          <p>Run the Kaggle sync to populate the React snapshot.</p>
        </header>
      </main>
    );
  }

  return (
    <main className="app-shell">
      <header className="page-header">
        <div>
          <h1>Kaggriculture strategy desk</h1>
          <p>Compact review of tracked submissions, replay-backed losses, and stored findings.</p>
        </div>
        <div className="meta-strip">
          <span>Generated {formatDate(snapshot.generatedAt)}</span>
          <span>{sync.syncedSubmissions ?? submissions.length} submissions</span>
          <span>{sync.syncedEpisodes ?? 0} episodes</span>
          <span>{sync.downloadedReplays ?? 0} replays</span>
        </div>
      </header>

      <section className="section-block">
        <div className="section-head">
          <div>
            <h2>Live sweep</h2>
            <p>Running scenario sweep progress from the SQLite database, refreshed every 5 seconds.</p>
          </div>
        </div>
        <SweepStatusPanel status={sweepStatus} error={sweepError} />
      </section>

      <section className="section-block">
        <div className="section-head">
          <div>
            <h2>Past opponent benchmark</h2>
            <p>Benchmark cases come from replay-backed Kaggle opponents, not generic starter bots.</p>
          </div>
        </div>
        <PastOpponentBenchmark benchmark={pastOpponentBenchmark} />
      </section>

      <section className="section-block">
        <div className="section-head">
          <div>
            <h2>Tracked submissions</h2>
            <p>High-level comparison for the builds we are actively watching.</p>
          </div>
          <div className="filter-row">
            {filters.map((filter) => (
              <button
                type="button"
                key={filter}
                className={filter === selectedLabel ? "filter-chip active" : "filter-chip"}
                onClick={() => setSelectedLabel(filter)}
              >
                {filter}
              </button>
            ))}
          </div>
        </div>
        <SubmissionTable rows={submissions.filter(matches)} />
      </section>

      <section className="section-block">
        <div className="section-head">
          <div>
            <h2>Replay-backed losses</h2>
            <p>The fastest way to learn right now is to study the losses with actual opener evidence.</p>
          </div>
        </div>
        <LossReviewTable rows={lossNotes} />
      </section>

      <section className="section-block">
        <div className="section-head">
          <div>
            <h2>All findings</h2>
            <p>Full game ledger for both tracked submissions, including metadata-only rows.</p>
          </div>
        </div>
        <FindingsTable rows={ledger} />
      </section>

      <section className="section-block">
        <div className="section-head">
          <div>
            <h2>Opening books</h2>
            <p>Collapsed by default so the desk stays short.</p>
          </div>
        </div>
        <OpeningBooks books={books} />
      </section>
    </main>
  );
}
