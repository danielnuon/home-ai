/** @file Scheduled work that is running now, from the schedule. */
import { useSchedule } from "../../api/queries";
import { Section } from "../../components/Page";
import { RowList } from "../../components/Rows";
import type { Row } from "../../api/types";

/** Shows scheduled jobs that are currently running. */
export function ScheduledNow() {
  const query = useSchedule();

  if (query.isLoading || query.isError || !query.data) return null;

  const running = query.data.jobs.filter((job) => job.last_run.status === "in_progress");
  if (running.length === 0) return null;

  const rows: Row[] = running.map((job) => ({
    id: job.id,
    title: job.name,
    meta: job.when,
    status: job.last_run,
    href: "/schedule",
  }));

  return (
    <Section title="Scheduled work">
      <RowList rows={rows} />
    </Section>
  );
}
