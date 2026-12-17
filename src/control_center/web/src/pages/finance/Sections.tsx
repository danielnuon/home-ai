/**
 * @file Finance's sections: the month against budget, net worth and cash flow (each figure opens
 * its rows), upcoming bills, and statement imports (spec 7.2, Finance; 20.9; decision 255).
 * A read-only rollup: the only write is importing a statement, with the passkey each time, and
 * Brain never moves money (22.2).
 */
import { Plus, Upload } from "lucide-react";
import { useState, type ChangeEvent } from "react";
import { useAction } from "../../api/actions";
import { ApiError, send } from "../../api/client";
import type {
  FinanceOverview,
  NewAccount,
  Principal,
  StatementImport,
  StatementImported,
} from "../../api/types";
import { ActionRow } from "../../components/ActionRow";
import { Section } from "../../components/Page";
import { Sparkline } from "../../components/Sparkline";
import { StatusText } from "../../design/status";
import { GlidingList, PRINCIPAL_NAMES } from "../personal/shared";
import { dollars } from "./Sources";
import { Reflow, REFLOW } from "../../components/Reflow";
import { m } from "../../design/motion";

/** Opens a figure's source rows. */
type OpenFigure = (figure: { id: string; name: string }) => void;

type Props = { finance: FinanceOverview; onOpen: OpenFigure };

/**
 * Spending against budget for each category this month; each line opens its transactions.
 *
 * @param props - The page's data and how to open a figure.
 * @returns The section.
 */
export function Budget({ finance, onOpen }: Props) {
  return (
    <Section title={finance.month} aside={finance.days_elapsed}>
      <div className="list">
        {finance.budget.map((line) => {
          const share = line.budget > 0 ? Math.min(line.spent / line.budget, 1) : 0;
          return (
            <button
              key={line.id}
              type="button"
              className="list-row figure-button budget-line"
              onClick={() => onOpen({ id: line.id, name: line.name })}
            >
              <span className="grow stack" style={{ ["--gap" as string]: "var(--space-1)" }}>
                <span className="row">
                  <span className="grow row-title">{line.name}</span>
                  <span className="mono small">
                    ${line.spent} of ${line.budget}
                  </span>
                </span>
                <span
                  className={`progress ${line.spent > line.budget ? "over" : ""}`}
                  aria-hidden="true"
                >
                  <span style={{ transform: `scaleX(${share})` }} />
                </span>
              </span>
            </button>
          );
        })}
      </div>
    </Section>
  );
}

/**
 * Net worth and three months of money in and out, each opening its rows.
 *
 * @param props - The page's data and how to open a figure.
 * @returns The section.
 */
export function CashFlow({ finance, onOpen }: Props) {
  const top = Math.max(1, ...finance.cash_flow.flatMap((m) => [m.money_in, m.money_out]));
  const worth = finance.net_worth;
  return (
    <Section title="Cash flow">
      <button
        type="button"
        className="card tile figure-button"
        onClick={() => onOpen({ id: "net-worth", name: worth.name })}
      >
        <span className="muted small">{worth.name}</span>
        <span className="row">
          <span className="tile-value grow">{worth.value}</span>
          <Sparkline values={worth.spark} />
        </span>
      </button>
      <div className="cash-flow">
        {finance.cash_flow.map((month) => (
          <button
            key={month.id}
            type="button"
            className="card cash-month figure-button"
            onClick={() => onOpen({ id: month.id, name: `${month.month} cash flow` })}
          >
            <span className="row-title">{month.month}</span>
            <span className="muted small">In {dollars(month.money_in)}</span>
            <span className="cash-bar in" aria-hidden="true">
              <span style={{ transform: `scaleX(${month.money_in / top})` }} />
            </span>
            <span className="muted small">Out {dollars(month.money_out)}</span>
            <span className="cash-bar out" aria-hidden="true">
              <span style={{ transform: `scaleX(${month.money_out / top})` }} />
            </span>
          </button>
        ))}
      </div>
    </Section>
  );
}

/**
 * Bills coming due. Brain reminds; it never pays.
 *
 * @param props - The page's data.
 * @returns The section.
 */
export function Bills({ finance }: { finance: FinanceOverview }) {
  return (
    <Section title="Upcoming bills">
      <GlidingList
        empty="No bills due in the next 30 days."
        items={finance.bills.map((bill) => ({
          key: bill.id,
          node: (
            <ActionRow
              title={`${bill.name} · ${dollars(bill.amount)}`}
              meta={`${bill.due} · ${bill.account}`}
              status={bill.status}
            />
          ),
        }))}
      />
    </Section>
  );
}

/** The largest statement Brain imports; the scheduler checks it again (decision 255). */
const MAX_STATEMENT_BYTES = 2 * 1024 * 1024;

/** A file's bytes as base64 (FileReader's data URL, without its "data:…;base64," prefix). */
function fileBase64(file: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).replace(/^data:[^,]*,/, ""));
    reader.onerror = () =>
      reject(new ApiError(400, "unreadable", "Brain couldn't read that file."));
    reader.readAsDataURL(file);
  });
}

type Target = { account: string } | { new_account: NewAccount };

/** Sends one statement for `target`, asking for the passkey; returns whether it imported. */
function useImport(principal: Principal) {
  const { run, busy } = useAction<StatementImported>({
    refresh: ["finance"],
    done: (result) => result.message,
  });
  const upload = async (file: File, target: Target) => {
    if (file.size > MAX_STATEMENT_BYTES) {
      const reason = "That file is over 2 MB. Export a shorter date range.";
      return run(() => Promise.reject(new ApiError(413, "too_large", reason)));
    }
    const body = { filename: file.name, content_base64: await fileBase64(file), ...target };
    return run((stepUp) =>
      send<StatementImported>("POST", `/finance/${principal}/imports`, body, stepUp),
    );
  };
  return { upload, busy };
}

/** One account, with a file chooser that imports a statement for it. */
function ImportRow({ item, principal }: { item: StatementImport; principal: Principal }) {
  const { upload, busy } = useImport(principal);
  const choose = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file) void upload(file, { account: item.id });
  };
  const overdue = item.status.status === "attention";
  return (
    <m.li className="list-row" {...REFLOW}>
      <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
        <span className="row-title">{item.account}</span>
        <span className="muted small">{item.meta}</span>
      </span>
      <StatusText value={item.status} className="small" />
      <label className={`btn compact file-button ${overdue ? "primary" : ""}`}>
        <Upload size={16} aria-hidden="true" />
        Import
        <input
          type="file"
          accept=".csv,.ofx,.qfx"
          aria-label={`Import a statement for ${item.account}`}
          disabled={busy}
          onChange={choose}
        />
      </label>
    </m.li>
  );
}

const ACCOUNT_TYPES: { value: NewAccount["type"]; label: string }[] = [
  { value: "checking", label: "Checking" },
  { value: "savings", label: "Savings" },
  { value: "credit", label: "Credit card" },
  { value: "brokerage", label: "Brokerage" },
  { value: "loan", label: "Loan" },
];

/** The account type picker. */
function TypeSelect({
  value,
  onChange,
}: {
  value: NewAccount["type"];
  onChange: (next: NewAccount["type"]) => void;
}) {
  return (
    <select
      className="field"
      aria-label="Account type"
      value={value}
      onChange={(event) => onChange(event.target.value as NewAccount["type"])}
    >
      {ACCOUNT_TYPES.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}

/** Adds an account by importing its first statement. */
function AddAccount({ principal }: { principal: Principal }) {
  const { upload, busy } = useImport(principal);
  const [institution, setInstitution] = useState("");
  const [type, setType] = useState<NewAccount["type"]>("checking");
  const [last4, setLast4] = useState("");
  const ready = institution.trim().length > 0 && /^([0-9]{4})?$/.test(last4);
  const choose = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const done = await upload(file, {
      new_account: { institution: institution.trim(), type, last4 },
    });
    if (done) {
      setInstitution("");
      setLast4("");
    }
  };
  return (
    <div className="stack" style={{ ["--gap" as string]: "var(--space-2)" }}>
      <p className="row-title">Add an account for {PRINCIPAL_NAMES[principal]}</p>
      <div className="row wrap" style={{ ["--gap" as string]: "var(--space-2)" }}>
        <input
          className="field grow"
          aria-label="Bank"
          placeholder="Bank, like Chase"
          maxLength={60}
          value={institution}
          onChange={(event) => setInstitution(event.target.value)}
        />
        <TypeSelect value={type} onChange={setType} />
        <input
          className="field"
          aria-label="Last four digits"
          placeholder="Last 4"
          inputMode="numeric"
          maxLength={4}
          size={6}
          value={last4}
          onChange={(event) => setLast4(event.target.value.replace(/[^0-9]/g, ""))}
        />
        <label className={`btn compact file-button ${ready ? "primary" : ""}`}>
          <Plus size={16} aria-hidden="true" />
          Choose statement
          <input
            type="file"
            accept=".csv,.ofx,.qfx"
            aria-label="Choose the new account's first statement"
            disabled={busy || !ready}
            onChange={(event) => void choose(event)}
          />
        </label>
      </div>
    </div>
  );
}

/**
 * Each account with Import, and a form that adds an account with its first statement.
 *
 * @param props - The page's data.
 * @returns The section.
 */
export function Imports({ finance }: { finance: FinanceOverview }) {
  return (
    <Section title="Statement imports">
      {finance.imports.length > 0 && (
        <ul className="list">
          <Reflow>
            {finance.imports.map((item) => (
              <ImportRow key={item.id} item={item} principal={finance.principal} />
            ))}
          </Reflow>
        </ul>
      )}
      <AddAccount key={finance.principal} principal={finance.principal} />
      <p className="muted small">
        Export a CSV, OFX or QFX file from your bank, up to 2 MB. Each import asks for your passkey.
      </p>
    </Section>
  );
}
