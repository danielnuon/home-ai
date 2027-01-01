/**
 * @file New work and the idea chat (spec v2 §14): a loose idea, Spark's questions, the framed
 * idea, the Owner's approval of what it must do, and the way to the installed feature.
 */
import { Plus } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { useIdea, useRequest, useRequests } from "../api/queries";
import type { IdeaView, RequestRow } from "../api/types";
import { Page } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { useLayout } from "../design/useLayout";
import { Follow, Sent } from "./ideas/Follow";
import { Requests } from "./ideas/Requests";
import { Ask, Framed, Start } from "./ideas/Talk";
import { WebCheck } from "./ideas/WebCheck";
import { shortTitle } from "./ideas/words";

const STEPS = ["Idea", "Questions", "Check it", "Build"];

/** The four steps across the top; `at` is the present one. */
function Steps({ at }: { at: number }) {
  return (
    <ol className="idea-steps" aria-label="Steps">
      {STEPS.map((step, i) => (
        <li
          key={step}
          data-s={i < at ? "done" : i === at ? "now" : "next"}
          aria-current={i === at ? "step" : undefined}
        >
          {step}
        </li>
      ))}
    </ol>
  );
}

/** A request the queue reports, by its row in the list. */
function Reported({ row }: { row: RequestRow }) {
  const request = useRequest(row.id);
  return (
    <>
      <Steps at={row.state === "wait_owner" ? 2 : 3} />
      <QueryState query={request}>{(view) => <Follow key={view.id} request={view} />}</QueryState>
    </>
  );
}

/** An idea before the queue reports it. */
function Talk({ idea }: { idea: IdeaView }) {
  const at = { asking: 1, framed: 2, confirmed: 3 }[idea.state];
  return (
    <>
      <Steps at={at} />
      {idea.state === "asking" && <Ask idea={idea} />}
      {idea.state === "framed" && <Framed idea={idea} webCheck={<WebCheck idea={idea} />} />}
      {idea.state === "confirmed" && <Sent />}
    </>
  );
}

function Frame({ title, id, children }: { title: string; id?: string; children: React.ReactNode }) {
  const wide = useLayout() !== "phone";
  return (
    <Page
      title={title}
      actions={
        id &&
        wide && (
          <Link to="/idea-chats" className="btn">
            <Plus size={16} aria-hidden="true" /> New work
          </Link>
        )
      }
    >
      <div className="idea-page">
        <div className="idea-main">{children}</div>
        {(wide || !id) && <Requests current={id} />}
      </div>
    </Page>
  );
}

/** One idea or request. Findings become requests without an idea, so only the request is read. */
function One({ id }: { id: string }) {
  const isIdea = id.startsWith("idea-");
  const idea = useIdea(id, isIdea);
  const requests = useRequests();
  const row = requests.data?.requests.find((request) => request.id === id);
  const title = idea.data ? shortTitle(idea.data.idea) : row?.title || "Request";
  let body;
  if (row) body = <Reported row={row} />;
  else if (isIdea) body = <QueryState query={idea}>{(view) => <Talk idea={view} />}</QueryState>;
  else {
    body = (
      <QueryState query={requests}>
        {(list) => <p className="card muted">{list.problem || "There is no such request."}</p>}
      </QueryState>
    );
  }
  return (
    <Frame title={title} id={id}>
      {body}
    </Frame>
  );
}

/** New work at `/idea-chats`; one idea or request at `/idea-chats/<id>`. */
export default function IdeaChat() {
  const { id } = useParams();
  if (id) return <One key={id} id={id} />;
  return (
    <Frame title="New work">
      <Steps at={0} />
      <Start />
    </Frame>
  );
}
