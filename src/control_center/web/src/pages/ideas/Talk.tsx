/**
 * @file The conversation with Spark: say what you want, answer in a box under each question, then
 * check or change what Spark wrote down.
 */
import { ArrowUp, FileText, Lock } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAction } from "../../api/actions";
import { send } from "../../api/client";
import type { IdeaView } from "../../api/types";
import { Avatar } from "../../components/Avatar";
import { Markdown } from "../../components/Markdown";
import { answerRoom, ideaLink, joinAnswers, MESSAGE_MAX, questionsOf } from "./words";

const MAX_ROUNDS = 3;
const STARTERS = ["Add to Brain: ", "Fix: ", "Automate: "];

/** A change to an idea; Jobs and this page refetch both lists after it. */
const useIdeaAction = () => useAction<IdeaView>({ refresh: ["ideas", "local-queue"] });

/** Spark's face beside a heading and a line under it. */
export function SparkSays({
  title,
  line,
  busy,
}: {
  title: string;
  line: ReactNode;
  busy?: boolean;
}) {
  return (
    <div className="idea-said">
      <Avatar department="ideation" state={busy ? "thinking" : "waiting"} name="Spark" size={36} />
      <div className="grow">
        <h2 className="row-title">{title}</h2>
        <p className="muted small" role={busy ? "status" : undefined}>
          {busy ? "Thinking. This can take a minute." : line}
        </p>
      </div>
    </div>
  );
}

/** A new idea, in the Owner's own loose words. */
export function Start() {
  const [text, setText] = useState("");
  const navigate = useNavigate();
  const start = useIdeaAction();
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const idea = await start.run(() => send("POST", "/idea-chats", { text: text.trim() }));
    if (idea) void navigate(ideaLink(idea.id));
  };
  return (
    <form className="card stack" onSubmit={(event) => void submit(event)}>
      <label htmlFor="idea-text" className="row-title">
        What do you want?
      </label>
      <textarea
        id="idea-text"
        className="field"
        rows={5}
        maxLength={MESSAGE_MAX}
        placeholder="Write it loosely. Spark asks about the rest."
        value={text}
        disabled={start.busy}
        onChange={(event) => setText(event.target.value)}
      />
      {text === "" && (
        <div className="idea-starters">
          {STARTERS.map((words) => (
            <button key={words} type="button" className="btn" onClick={() => setText(words)}>
              {words.replace(": ", "")}
            </button>
          ))}
        </div>
      )}
      <button type="submit" className="btn primary" disabled={start.busy || !text.trim()}>
        {start.busy ? "Spark is thinking…" : "Start"}
      </button>
      <p className="muted small">
        <Lock size={13} aria-hidden="true" /> Stays on this Mac unless you ask Spark to check the
        web. Nothing is built until you say so.
      </p>
    </form>
  );
}

/** The turns before the open question, folded away. */
function Earlier({ idea }: { idea: IdeaView }) {
  const turns = idea.state === "asking" ? idea.turns.slice(0, -1) : idea.turns;
  if (turns.length === 0) return null;
  return (
    <details className="card">
      <summary>Earlier questions and answers</summary>
      <div className="stack idea-earlier">
        {turns.map((turn, i) => (
          <div key={i}>
            <h3 className="muted small">{turn.role === "owner" ? "You" : "Spark"}</h3>
            <p>{turn.text}</p>
          </div>
        ))}
      </div>
    </details>
  );
}

/** Sending the answers, or framing at once. `text` is the joined answers, or "" for none. */
function useAnswer(id: string, text: string) {
  const path = ideaLink(id);
  const refresh = ["ideas", "local-queue"];
  const answering = useAction<IdeaView>({ refresh });
  const skipping = useAction<IdeaView>({
    refresh,
    done: (after) =>
      after.state === "asking" ? "Your answers are saved, but Spark didn't finish. Try again." : "",
  });
  const answer = () => send<IdeaView>("POST", `${path}/answer`, { text });
  const frame = () => send<IdeaView>("POST", `${path}/frame`);
  return {
    busy: answering.busy || skipping.busy,
    submit: (event: FormEvent) => {
      event.preventDefault();
      void answering.run(answer);
    },
    // What was already typed still counts: it goes first, and only then is the idea framed. When
    // framing fails after that, the saved answers must show, or a second press would send them twice.
    skip: () =>
      void skipping.run(async () => {
        if (!text) return frame();
        const after = await answer();
        return after.state === "asking" ? frame().catch(() => after) : after;
      }),
  };
}

/** Spark's open questions, each with its own box. Blank ones are sent as skipped. */
function Questions({ idea }: { idea: IdeaView }) {
  const questions = questionsOf(idea);
  const [answers, setAnswers] = useState<string[]>([]);
  const answered = answers.some((answer) => answer.trim());
  const { busy, submit, skip } = useAnswer(
    idea.id,
    answered ? joinAnswers(questions, answers) : "",
  );
  const count =
    questions.length === 1 ? "One quick question" : `${questions.length} quick questions`;
  return (
    <form className="card idea-form" onSubmit={submit} aria-label="Spark's questions">
      <SparkSays
        title={count}
        line={`Round ${MAX_ROUNDS - idea.rounds_left} of ${MAX_ROUNDS}. Skip any you don't mind about.`}
        busy={busy}
      />
      {questions.map((question, i) => (
        <label key={i} className="idea-question">
          <span>{question}</span>
          <input
            className="field"
            placeholder="Your answer"
            maxLength={answerRoom(questions)}
            value={answers[i] ?? ""}
            disabled={busy}
            onChange={(event) => {
              const next = questions.map((_, k) => answers[k] ?? "");
              next[i] = event.target.value;
              setAnswers(next);
            }}
          />
        </label>
      ))}
      <div className="idea-two">
        <button type="button" className="btn" disabled={busy} onClick={skip}>
          Skip the rest
        </button>
        <button type="submit" className="btn primary" disabled={busy || !answered}>
          Send answers
        </button>
      </div>
    </form>
  );
}

/** The conversation while Spark is asking. */
export function Ask({ idea }: { idea: IdeaView }) {
  return (
    <>
      <p className="idea-quote">{idea.idea}</p>
      <Earlier idea={idea} />
      <Questions key={idea.turns.length} idea={idea} />
    </>
  );
}

/** What to change in the idea, or that it looks right. */
function CheckIt({ idea }: { idea: IdeaView }) {
  const [change, setChange] = useState("");
  const action = useIdeaAction();
  const path = ideaLink(idea.id);
  const revise = (event: FormEvent) => {
    event.preventDefault();
    void action.run(() => send("POST", `${path}/revise`, { text: change.trim() }));
  };
  return (
    <form className="card stack" onSubmit={revise}>
      <label htmlFor="idea-change" className="idea-label">
        Something off?
      </label>
      <div className="row">
        <input
          id="idea-change"
          className="field grow"
          placeholder="Say what to change"
          maxLength={MESSAGE_MAX}
          value={change}
          disabled={action.busy}
          onChange={(event) => setChange(event.target.value)}
        />
        <button
          type="submit"
          className="btn icon"
          aria-label="Send the change"
          disabled={action.busy || !change.trim()}
        >
          <ArrowUp size={18} aria-hidden="true" />
        </button>
      </div>
      <button
        type="button"
        className="btn primary"
        disabled={action.busy || change.trim() !== ""}
        onClick={() => void action.run(() => send("POST", `${path}/confirm`))}
      >
        Looks right
      </button>
      <p className="muted small" role={action.busy ? "status" : undefined}>
        {action.busy
          ? "Working on it. This can take a minute."
          : "Next, you approve exactly what it must do. No code before that."}
      </p>
    </form>
  );
}

/** The idea as Spark wrote it down. */
export function Framed({ idea, webCheck }: { idea: IdeaView; webCheck: ReactNode }) {
  return (
    <>
      <article className="card idea-form">
        <SparkSays title="Here's what I understood" line="Change it, or say it looks right" />
        <Markdown text={idea.framed} />
        {idea.note_rel && (
          <Link to={`/notes/internal/${idea.note_rel}`} className="btn">
            <FileText size={16} aria-hidden="true" /> Open the saved note
          </Link>
        )}
      </article>
      {webCheck}
      <CheckIt key={idea.turns.length} idea={idea} />
      <Earlier idea={idea} />
    </>
  );
}
