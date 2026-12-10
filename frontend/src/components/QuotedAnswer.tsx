import { useContext, useState } from "react";

import { AppContext } from "../context";
import { openDocument } from "../lib/files";
import type { QuotedLine, QuotedStatement } from "../lib/quotedAnswer";

function Lines({ lines }: { lines: QuotedLine[] }) {
  const blocks: { item: boolean; texts: string[] }[] = [];
  for (const line of lines) {
    const last = blocks.at(-1);
    if (last && last.item === line.item) last.texts.push(line.text);
    else blocks.push({ item: line.item, texts: [line.text] });
  }
  return blocks.map((block, index) =>
    block.item ? (
      <ul key={index}>
        {block.texts.map((text, i) => (
          <li key={i}>{text}</li>
        ))}
      </ul>
    ) : (
      <p key={index}>{block.texts.join(" ")}</p>
    ),
  );
}

/** An answer made of quotes, shown as quotes: each passage with its document and page. */
export function QuotedAnswer({
  statements,
  onCite,
}: {
  statements: QuotedStatement[];
  onCite: (label: string) => void;
}) {
  const app = useContext(AppContext);
  const [error, setError] = useState(false);
  const open = async (statement: QuotedStatement) => {
    if (!app) return;
    setError(false);
    try {
      await openDocument(app.api, statement.source.document_id, statement.page);
    } catch {
      setError(true);
    }
  };
  return (
    <>
      <ol className="quoted-answer">
        {statements.map((statement, index) => (
          <li key={index}>
            <blockquote>
              <Lines lines={statement.lines} />
            </blockquote>
            <p className="quoted-source">
              <button
                type="button"
                className="cite"
                onClick={() => onCite(statement.source.label)}
                aria-label={`Show source ${statement.source.label}`}
              >
                {statement.source.label}
              </button>
              <span>
                {statement.source.document_title}
                {statement.page !== null ? <strong>, p. {statement.page}</strong> : null}
              </span>
              {app?.api.documentFile ? (
                <button type="button" className="btn-link" onClick={() => void open(statement)}>
                  {statement.page !== null ? "Open this page" : "Open the document"}
                </button>
              ) : null}
            </p>
            {statement.lines.some((line) => line.item) ? (
              <p className="quoted-source">From a list: check on the page which heading it stands under.</p>
            ) : null}
          </li>
        ))}
      </ol>
      {error ? (
        <p className="small error-text" role="alert">
          The original file could not be opened.
        </p>
      ) : null}
    </>
  );
}
