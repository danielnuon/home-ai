/**
 * @file Finance's monthly recaps: a cover for each month that is over, which plays it back as a
 * story, with the plain report and the payments one tap away (spec 20.9).
 *
 * The figures are restricted, so each read is behind the same passkey unlock as the page.
 */
import { X } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { createPortal } from "react-dom";
import { useFinanceClose, useFinanceRecap, useFinanceRecaps } from "../../api/queries";
import type { Principal, RecapCover, RecapPayment } from "../../api/types";
import { Markdown } from "../../components/Markdown";
import { Section } from "../../components/Page";
import { QueryState } from "../../components/QueryState";
import { Sheet } from "../../components/Sheet";
import { AnimatePresence, EASE, m } from "../../design/motion";
import { useLast } from "../personal/shared";
import { lookOf, RingsArt } from "./recap/art";
import type { Rows } from "./recap/cards";
import { Story } from "./recap/Story";
import { exact, monthAndYear, monthName, named, TITLES } from "./recap/words";
import "@fontsource/geist-sans/900.css";
import "./recap/recap.css";

/** One month's cover. */
function Cover({ cover, onOpen }: { cover: RecapCover; onOpen: () => void }) {
  const look = lookOf(cover.month);
  return (
    <button
      type="button"
      className="recap-cover"
      style={{ background: look.ground, color: look.ink }}
      onClick={onOpen}
    >
      <RingsArt look={look} />
      <b>{monthName(cover.month)}</b>
      <span className="visually-hidden">{cover.month.slice(0, 4)} recap,</span>
      <span>{cover.title ? TITLES[cover.title] : cover.month.slice(0, 4)}</span>
    </button>
  );
}

/** One payment, as the statement names it. */
function PaymentRow({ payment, month }: { payment: RecapPayment; month: string }) {
  return (
    <li className="list-row source-row">
      <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
        <span className="row-title">{payment.payee}</span>
        <span className="muted small">
          {monthName(month)} {payment.day} · {named(payment.category)}
        </span>
      </span>
      <span className="mono small">{exact(payment.cents)}</span>
    </li>
  );
}

/** The payments behind a card, with their total. */
function RowsSheet({
  rows,
  month,
  onClose,
}: {
  rows: Rows | null;
  month: string;
  onClose: () => void;
}) {
  const { title = "Payments", payments = [], moves = [] } = useLast(rows) ?? {};
  const total = payments.reduce((sum, payment) => sum + payment.cents, 0);
  return (
    <Sheet open={rows !== null} title={title} onClose={onClose}>
      <div className="stack">
        <p className="row">
          <span className="grow">Total</span>
          <span className="mono">{exact(total)}</span>
        </p>
        <ul className="list">
          {payments.map((payment) => (
            <PaymentRow key={payment.id} payment={payment} month={month} />
          ))}
        </ul>
        {moves.length > 0 && (
          <>
            <h3 className="recap-moves">Between your accounts, not counted</h3>
            <ul className="list">
              {moves.map((payment) => (
                <PaymentRow key={payment.id} payment={payment} month={month} />
              ))}
            </ul>
          </>
        )}
      </div>
    </Sheet>
  );
}

/** The filed report, without its first heading: the sheet's title already names the month. */
function Report({ principal, month }: { principal: Principal; month: string }) {
  const query = useFinanceClose(principal, month);
  return (
    <QueryState query={query} unlockPath={`/finance/${principal}/closes/${month}`}>
      {(close) => <Markdown text={close.text.replace(/^# .*\n+/, "")} />}
    </QueryState>
  );
}

/** Keeps the page behind still, and gives the focus back to the cover on the way out. */
function useCoverPage() {
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    const before = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = before;
      opener?.focus();
    };
  }, []);
}

/** The dark screen while the figures load, or while they wait for a passkey. */
function Waiting({
  query,
  path,
  onClose,
}: {
  query: ReturnType<typeof useFinanceRecap>;
  path: string;
  onClose: () => void;
}) {
  const onKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    // The unlock sheet is a child in React but not on the page, and closes itself.
    const own = event.currentTarget.contains(event.target as Node);
    if (own && event.key === "Escape") onClose();
  };
  return (
    <div className="recap-wait" onKeyDown={onKeyDown}>
      <button type="button" className="btn ghost icon" aria-label="Close recap" onClick={onClose}>
        <X size={20} />
      </button>
      <QueryState query={query} unlockPath={path}>
        {() => null}
      </QueryState>
    </div>
  );
}

/** The full screen a month plays on, from loading (or unlocking) to its sheets. */
function Player({
  principal,
  month,
  onClose,
}: {
  principal: Principal;
  month: string;
  onClose: () => void;
}) {
  const query = useFinanceRecap(principal, month);
  const [rows, setRows] = useState<Rows | null>(null);
  const [report, setReport] = useState(false);
  const layer = useRef<HTMLDivElement>(null);
  useCoverPage();
  useEffect(() => layer.current?.focus(), []);
  return (
    <m.div
      ref={layer}
      className="recap-layer"
      role="dialog"
      aria-modal="true"
      aria-label={`${monthAndYear(month)} recap`}
      tabIndex={-1}
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.24, ease: EASE }}
    >
      {query.data ? (
        <Story
          recap={query.data}
          covered={rows !== null || report}
          onRows={setRows}
          onReport={() => setReport(true)}
          onClose={onClose}
        />
      ) : (
        <Waiting query={query} path={`/finance/${principal}/recaps/${month}`} onClose={onClose} />
      )}
      <RowsSheet rows={rows} month={month} onClose={() => setRows(null)} />
      <Sheet open={report} title={`${monthAndYear(month)} recap`} onClose={() => setReport(false)}>
        <Report principal={principal} month={month} />
      </Sheet>
    </m.div>
  );
}

/**
 * The section on the Finance page.
 *
 * @param props - Whose recaps.
 * @returns The covers, and the story while one plays.
 */
export function Recaps({ principal }: { principal: Principal }) {
  const query = useFinanceRecaps(principal);
  const [playing, setPlaying] = useState<string | null>(null);
  return (
    <Section title="Monthly recaps">
      <QueryState query={query} unlockPath={`/finance/${principal}/recaps`}>
        {({ recaps }) =>
          recaps.length === 0 ? (
            <p className="list empty">
              No recaps yet. A month gets one on the 1st of the next, once statements are imported.
            </p>
          ) : (
            <div className="recap-shelf">
              {recaps.map((cover) => (
                <Cover key={cover.month} cover={cover} onOpen={() => setPlaying(cover.month)} />
              ))}
            </div>
          )
        }
      </QueryState>
      {createPortal(
        <AnimatePresence>
          {playing !== null && (
            <Player
              key={playing}
              principal={principal}
              month={playing}
              onClose={() => setPlaying(null)}
            />
          )}
        </AnimatePresence>,
        document.body,
      )}
    </Section>
  );
}
