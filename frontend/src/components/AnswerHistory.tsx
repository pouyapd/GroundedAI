import type { SavedAnswer } from "../lib/answerHistory";
import { formatDate } from "../lib/format";

const STATUS: Record<string, string> = {
  answered: "Answered",
  insufficient_evidence: "Not answered",
  invalid_output: "No usable answer",
};

/** Questions asked before: reopening one shows the answer as it was given, without asking again. */
export function AnswerHistory({
  answers,
  openId,
  keep,
  onOpen,
  onKeep,
  onClear,
}: {
  answers: SavedAnswer[];
  openId: string | null;
  keep: boolean;
  onOpen: (answer: SavedAnswer) => void;
  onKeep: (keep: boolean) => void;
  onClear: () => void;
}) {
  if (answers.length === 0) return null;
  return (
    <details className="card history" open={openId === null}>
      <summary>
        <h2>Recent questions ({answers.length})</h2>
      </summary>
      <ul className="history-list">
        {answers.map((item) => (
          <li key={item.id}>
            <button
              type="button"
              className="history-item"
              aria-current={item.id === openId ? "true" : undefined}
              onClick={() => onOpen(item)}
            >
              <span>{item.asked.question}</span>
              <span className="small muted">
                {STATUS[item.response.status] ?? item.response.status} · {item.asked.scopeLabel} · {formatDate(item.at)}
                {Object.values(item.reviews).some((review) => review.state !== "not_reviewed") ? " · reviewed" : ""}
              </span>
            </button>
          </li>
        ))}
      </ul>
      <div className="controls-row" style={{ marginTop: 12 }}>
        <label className="checkbox">
          <input type="checkbox" checked={keep} onChange={(event) => onKeep(event.target.checked)} />
          Keep after closing this tab
        </label>
        <button type="button" className="btn btn-small" style={{ marginLeft: "auto" }} onClick={onClear}>
          Clear the list
        </button>
      </div>
      <p className="small muted" style={{ margin: "6px 0 0" }}>
        {keep
          ? "The answers and the passages they quote are stored in this browser. Do not use this on a shared computer."
          : "The answers stay in this browser tab, also after a reload, and are gone when you close it."}
      </p>
    </details>
  );
}
