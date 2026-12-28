/**
 * @file A collapsible group of milestones showing status, evidence and remaining work.
 *
 * Displays a roadmap area as a card with a toggle button, a progress meter, and a reveal
 * panel that lists each visible milestone with its state, detail, activity and evidence.
 */
import { ChevronDown, ChevronRight } from "lucide-react";
import { useState } from "react";
import { Reveal } from "../../components/Reflow";
import type { Milestone } from "./milestones";
import {
  MILESTONE_LABELS,
  milestoneCounts,
  selectMilestones,
} from "./milestones";

interface MilestoneGroupProps {
  title: string;
  items: readonly Milestone[];
  remaining: boolean;
}

/** One milestone row inside the reveal panel. */
function MilestoneRow({ item }: { item: Milestone }) {
  return (
    <div className="map-item">
      <div className="row wrap">
        <strong className="grow">{item.title}</strong>
        <span className="map-key small">
          <span className="map-dot" aria-hidden="true" data-state={item.state} />
          {MILESTONE_LABELS[item.state]}
        </span>
      </div>
      {item.detail && <p className="small">{item.detail}</p>}
      {item.activity && <p className="muted small">{item.activity}</p>}
      {item.evidence && <p className="muted tiny">{item.evidence}</p>}
    </div>
  );
}

/** A collapsible group of milestones with a progress meter. */
export function MilestoneGroup({
  title,
  items,
  remaining,
}: MilestoneGroupProps) {
  const [open, setOpen] = useState(false);
  const { total } = milestoneCounts(items);
  const visible = remaining ? selectMilestones(items, "first") : items;
  const doneVisible = remaining ? visible.filter((i) => i.state === "done") : [];
  const doneCount = doneVisible.length;

  if (visible.length === 0) return null;

  return (
    <article className="card stack">
      <button
        className="map-toggle"
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        <span className="row-title grow">{title}</span>
        <small aria-label={`${doneCount} of ${total} done`}>
          {doneCount}/{total}
        </small>
        {open ? (
          <ChevronDown aria-hidden="true" />
        ) : (
          <ChevronRight aria-hidden="true" />
        )}
      </button>
      <div className="map-meter" aria-hidden="true">
        <span style={{ transform: `scaleX(${total ? doneCount / total : 0})` }} />
      </div>
      <Reveal when={open}>
        {visible.map((item) => (
          <MilestoneRow key={item.id} item={item} />
        ))}
      </Reveal>
    </article>
  );
}
