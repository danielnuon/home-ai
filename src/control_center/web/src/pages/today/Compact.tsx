/**
 * @file Today's widgets on a phone: short, in the Live widget's manner (decision 206).
 *
 * The Live widget is the model: a heading that leads to the page, a cue with the one count that
 * matters, and a few lines rather than every card. On a phone Needs you counts its items by type,
 * and a type opens to its cards in place; the other widgets show what needs a look and keep the
 * rest one tap away. Tablet and desktop keep the full widgets.
 */
import { ChevronDown, ChevronRight } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useApprovals } from "../../api/queries";
import type { Approval, Metric, StatusLabel, Thread, Tile, TodayOverview } from "../../api/types";
import { ApprovalCard } from "../../components/ApprovalCard";
import { Avatar } from "../../components/Avatar";
import { REFLOW, Reveal } from "../../components/Reflow";
import { ThreadCard } from "../../components/ThreadCard";
import { AnimatePresence, m } from "../../design/motion";
import { useStaleStatus } from "../../design/stale";
import { StatusText } from "../../design/status";

type AgendaItem = TodayOverview["agenda"][number];

/** What kind of answer an item needs from the Owner. */
export type NeedKind = "critical" | "messages" | "releases" | "approvals" | "questions";

const KIND_WORDS: Record<NeedKind, string> = {
  critical: "Critical approvals",
  messages: "Messages to send",
  releases: "Releases",
  approvals: "Other approvals",
  questions: "Questions from threads",
};

const KIND_ORDER: NeedKind[] = ["critical", "messages", "releases", "approvals", "questions"];

/** The type of a pending approval: critical first, then a release, then anything sent out. */
export function kindOf(approval: Approval): NeedKind {
  if (approval.approval_class === "C") return "critical";
  if (approval.release) return "releases";
  if (approval.draft || approval.batch?.length || approval.recipient) return "messages";
  return "approvals";
}

/** One type of item and its cards. */
interface NeedGroup {
  kind: NeedKind;
  approvals: Approval[];
  threads: Thread[];
}

/** Every pending item grouped by type, in a fixed order, leaving out empty types. */
export function groupNeeds(approvals: Approval[], threads: Thread[]): NeedGroup[] {
  return KIND_ORDER.map((kind) => ({
    kind,
    approvals: kind === "questions" ? [] : approvals.filter((a) => kindOf(a) === kind),
    threads: kind === "questions" ? threads : [],
  })).filter((group) => group.approvals.length + group.threads.length > 0);
}

/** A widget's card: a heading that leads to its page with a short cue, then its lines. */
export function CompactCard({
  title,
  to,
  cue,
  children,
}: {
  title: string;
  to: string;
  cue: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="card stack compact-widget" aria-label={title}>
      <Link to={to} className="section-head section-link">
        <h2>{title}</h2>
        <span className="section-cue">
          {cue}
          <ChevronRight size={16} aria-hidden="true" />
        </span>
      </Link>
      {children}
    </section>
  );
}

/** A row that opens and closes what is under it. */
function OpenRow({
  open,
  controls,
  onToggle,
  children,
}: {
  open: boolean;
  controls: string;
  onToggle: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      className="list-row compact-row"
      aria-expanded={open}
      aria-controls={controls}
      onClick={onToggle}
    >
      {children}
      <ChevronDown size={16} className="expand-chevron" aria-hidden="true" />
    </button>
  );
}

/** Needs you on a phone: a count for each type; a type opens to its cards. */
export function CompactNeeds({ today }: { today: TodayOverview }) {
  const all = useApprovals().data;
  const [open, setOpen] = useState<NeedKind | null>(null);
  // Today carries only the first few approvals; the full list fills in the counts.
  const pending = (all ?? today.needs_you).filter((a) => a.state === "pending");
  const groups = groupNeeds(pending, today.needs_you_threads);
  const total = all ? pending.length + today.needs_you_threads.length : today.needs_you_count;
  return (
    <CompactCard title="Needs you" to="/approvals" cue={total ? `${total} waiting` : "All clear"}>
      {groups.length === 0 ? (
        <p className="muted small">Nothing needs you.</p>
      ) : (
        <div className="list compact-list">
          {groups.map((group) => {
            const id = `needs-${group.kind}`;
            const shown = open === group.kind;
            return (
              <div key={group.kind} className="compact-group">
                <OpenRow
                  open={shown}
                  controls={id}
                  onToggle={() => setOpen(shown ? null : group.kind)}
                >
                  <span className="grow">{KIND_WORDS[group.kind]}</span>
                  <span className="mono status-attention">
                    {group.approvals.length + group.threads.length}
                  </span>
                </OpenRow>
                <Reveal when={shown} id={id} className="stack compact-cards">
                  <AnimatePresence initial={false} mode="popLayout">
                    {group.approvals.map((approval) => (
                      <m.div key={approval.id} {...REFLOW}>
                        <ApprovalCard approval={approval} />
                      </m.div>
                    ))}
                    {group.threads.map((thread) => (
                      <m.div key={thread.id} {...REFLOW}>
                        <ThreadCard thread={thread} />
                      </m.div>
                    ))}
                  </AnimatePresence>
                </Reveal>
              </div>
            );
          })}
        </div>
      )}
    </CompactCard>
  );
}

/** The day on a phone: what is next, and the rest of the day one tap away. */
export function CompactAgenda({ today }: { today: TodayOverview }) {
  const [open, setOpen] = useState(false);
  const [next, ...rest] = today.agenda;
  const line = (item: AgendaItem) => (
    <>
      <span className="mono small agenda-time">{item.time}</span>
      <span className="grow row-title">{item.title}</span>
    </>
  );
  return (
    <CompactCard
      title="Today"
      to="/personal"
      cue={`${today.agenda.length} ${today.agenda.length === 1 ? "event" : "events"}`}
    >
      {!next ? (
        <p className="muted small">Nothing on the calendar.</p>
      ) : (
        <div className="list compact-list">
          <div className="list-row">
            {line(next)}
            <span className="muted small">Next</span>
          </div>
          {rest.length > 0 && (
            <>
              <OpenRow open={open} controls="agenda-rest" onToggle={() => setOpen(!open)}>
                <span className="grow muted small">{rest.length} more today</span>
              </OpenRow>
              <Reveal when={open} id="agenda-rest">
                {rest.map((item) => (
                  <div key={item.id} className="list-row">
                    {line(item)}
                  </div>
                ))}
              </Reveal>
            </>
          )}
        </div>
      )}
    </CompactCard>
  );
}

/** Work on a phone: four counts in a row, the whole card opening Work. */
export function CompactWork({ today }: { today: TodayOverview }) {
  const running = today.tasks.filter((task) => task.session_state === "running").length;
  const counts = [
    { label: "Needs you", count: today.needs_you_count, tone: "status-attention" },
    { label: "Blocked", count: today.blocked_threads, tone: "status-problem" },
    { label: "Review", count: today.review_ready_threads, tone: "status-healthy" },
    { label: "Working", count: running, tone: "status-in_progress" },
  ];
  const waiting = today.blocked_threads + today.review_ready_threads;
  return (
    <CompactCard title="Work" to="/work" cue={waiting ? `${waiting} to look at` : "Threads"}>
      <div className="compact-counts">
        {counts.map((item) => (
          <span key={item.label} className="compact-count">
            <span className={`tile-value ${item.count ? item.tone : "muted"}`}>{item.count}</span>
            <span className="tiny muted">{item.label}</span>
          </span>
        ))}
      </div>
    </CompactCard>
  );
}

/** The team on a phone: faces and names only. */
export function CompactTeam({ today }: { today: TodayOverview }) {
  const working = today.team.filter((member) => member.state === "generating").length;
  return (
    <CompactCard
      title="Team"
      to="/directory"
      cue={`${working || today.team.length} ${working ? "writing" : "on"}`}
    >
      <div className="compact-faces">
        {today.team.map((member) => (
          <span key={member.id} className="compact-face">
            <Avatar
              department={member.department}
              state={member.state}
              name={member.name}
              size={36}
              rate={member.tokens_per_second}
            />
            <span className="tiny muted">{member.name}</span>
          </span>
        ))}
      </div>
    </CompactCard>
  );
}

/** One reading as a line: its name, its value and its status. */
interface Reading {
  name: string;
  value: string;
  status: StatusLabel | null;
  href?: string;
}

/** A reading's status, greyed with "Stale" once its sample is 3 minutes old (spec 7.3). */
function ReadingRow({ reading, sampledAt }: { reading: Reading; sampledAt?: string | null }) {
  const stale = useStaleStatus(sampledAt ?? null);
  const status = stale ?? reading.status;
  const body = (
    <>
      <span className="grow">{reading.name}</span>
      <span className="mono small">{reading.value}</span>
      {status && <StatusText value={status} className="small" />}
    </>
  );
  return reading.href ? (
    <Link to={reading.href} className="list-row plain-link">
      {body}
      <ChevronRight size={16} className="muted" aria-hidden="true" />
    </Link>
  ) : (
    <div className="list-row">{body}</div>
  );
}

/** Readings on a phone: only those that need a look, and the rest behind one row. */
function CompactReadings({
  id,
  title,
  to,
  readings,
}: {
  id: string;
  title: string;
  to: string;
  readings: { reading: Reading; sampledAt?: string | null }[];
}) {
  const [open, setOpen] = useState(false);
  const calm = (r: Reading) =>
    !r.status || r.status.status === "healthy" || r.status.status === "neutral";
  const flagged = readings.filter((r) => !calm(r.reading));
  const fine = readings.filter((r) => calm(r.reading));
  const cue = flagged.length ? `▲ ${flagged.length} to look at` : "● All normal";
  return (
    <CompactCard title={title} to={to} cue={cue}>
      <div className="list compact-list">
        {flagged.map((r) => (
          <ReadingRow key={r.reading.name} {...r} />
        ))}
        {fine.length > 0 && (
          <>
            <OpenRow open={open} controls={id} onToggle={() => setOpen(!open)}>
              <span className="grow muted small">
                {flagged.length ? `${fine.length} more, all normal` : `Show all ${fine.length}`}
              </span>
            </OpenRow>
            <Reveal when={open} id={id}>
              {fine.map((r) => (
                <ReadingRow key={r.reading.name} {...r} />
              ))}
            </Reveal>
          </>
        )}
      </div>
    </CompactCard>
  );
}

/** How it's running on a phone. */
export function CompactHealth({ metrics }: { metrics: Metric[] }) {
  return (
    <CompactReadings
      id="health-all"
      title="How it's running"
      to="/system"
      readings={metrics.map((metric) => ({
        reading: { name: metric.name, value: metric.value, status: metric.status ?? null },
        sampledAt: metric.sampled_at,
      }))}
    />
  );
}

/** Systems on a phone. */
export function CompactSystems({ tiles }: { tiles: Tile[] }) {
  return (
    <CompactReadings
      id="systems-all"
      title="Systems"
      to="/system"
      readings={tiles.map((tile) => ({
        reading: { name: tile.name, value: tile.value, status: tile.status, href: tile.href },
        sampledAt: tile.sampled_at,
      }))}
    />
  );
}
