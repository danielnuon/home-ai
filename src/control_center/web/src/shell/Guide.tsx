/**
 * @file Wayfinder on every page: ask about whatever is on screen (spec 7.2, 14.8; decision 189).
 *
 * A floating Wayfinder button rests at the bottom right of every page, above the tab bar and the
 * message box on a phone. Every sheet has its own Wayfinder button beside Close, which asks about
 * that sheet. The help menu, pulling down from the top on a touch screen (7.14, "Gestures") and
 * the "." key open it too. A page names the object in view with
 * `useGuideContext("INFRASTRUCTURE.md")`, so the question carries it; a sheet's button names the
 * sheet for that one opening. Wayfinder is read-only: it explains and links to where things are,
 * and never changes anything.
 */
import { Compass } from "lucide-react";
import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { Link, useLocation } from "react-router-dom";
import { useAction } from "../api/actions";
import { send } from "../api/client";
import type { GuideAnswer } from "../api/types";
import { Sheet } from "../components/Sheet";
import { SheetGuideContext } from "../components/sheetGuide";
import { AnimatePresence, ARRIVE, m } from "../design/motion";
import { ROUTES } from "../routes";

interface GuideControls {
  /**
   * Opens the panel, about `about` when given (a row's or a sheet's title) for this opening only,
   * or else the page's own object.
   */
  open: (about?: string) => void;
  /** Names the object a page shows, or clears it with null. */
  setContext: (context: string | null) => void;
}

const GuideContext = createContext<GuideControls>({
  open: () => undefined,
  setContext: () => undefined,
});

/** Opens the Guide panel from anywhere in the app. */
export const useGuide = () => useContext(GuideContext);

/** Names what the current page is showing, so Wayfinder answers about it. */
export function useGuideContext(context: string | null) {
  const { setContext } = useGuide();
  useEffect(() => {
    setContext(context);
    return () => setContext(null);
  }, [context, setContext]);
}

const SUGGESTIONS = ["What is this page for?", "What needs me here?", "Who handles this?"];

/** The page's name from its path, as Back names it. */
function pageName(pathname: string): string {
  const match = ROUTES.filter(
    (page) => pathname === page.path || (page.path !== "/" && pathname.startsWith(`${page.path}/`)),
  ).sort((a, b) => b.path.length - a.path.length)[0];
  return match?.label ?? "This page";
}

/** One answer, with the pages it came from as chips. */
function AnswerCard({ answer, onFollow }: { answer: GuideAnswer; onFollow: () => void }) {
  return (
    <m.article className="card stack guide-answer" {...ARRIVE}>
      <p className="muted small">{answer.question}</p>
      <p>{answer.answer}</p>
      {answer.sources.length > 0 && (
        <div className="row wrap" style={{ ["--gap" as string]: "var(--space-2)" }}>
          {answer.sources.map((source) => (
            <Link key={source.href} to={source.href} className="chip link-chip" onClick={onFollow}>
              {source.title}
            </Link>
          ))}
        </div>
      )}
    </m.article>
  );
}

interface PanelProps {
  open: boolean;
  context: string | null;
  onClose: () => void;
}

/** The panel itself: what it is about, suggested questions, the field, and the answers. */
function GuidePanel({ open, context, onClose }: PanelProps) {
  const { pathname } = useLocation();
  const [text, setText] = useState("");
  const [answers, setAnswers] = useState<GuideAnswer[]>([]);
  const { run, busy } = useAction<GuideAnswer>();
  const about = context ?? pageName(pathname);
  const ask = async (question: string) => {
    if (!question.trim()) return;
    const answer = await run(() =>
      send<GuideAnswer>("POST", "/guide/ask", { question, page: pathname, context }),
    );
    if (answer) {
      setAnswers((before) => [answer, ...before]);
      setText("");
    }
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    void ask(text);
  };
  return (
    <Sheet open={open} title="Ask Wayfinder" onClose={onClose} variant="float">
      <div className="stack guide-panel">
        <p className="muted guide-about">
          About {about}. Wayfinder explains; it never changes anything.
        </p>
        <div className="row wrap" style={{ ["--gap" as string]: "var(--space-2)" }}>
          {SUGGESTIONS.map((question) => (
            <button
              key={question}
              type="button"
              className="chip"
              onClick={() => void ask(question)}
            >
              {question}
            </button>
          ))}
        </div>
        <form className="row" onSubmit={submit}>
          <input
            className="field grow"
            aria-label="Your question"
            placeholder="Ask anything about this"
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          <button type="submit" className="btn primary" disabled={busy || !text.trim()}>
            Ask
          </button>
        </form>
        <AnimatePresence initial={false}>
          {answers.map((answer) => (
            <AnswerCard key={answer.id} answer={answer} onFollow={onClose} />
          ))}
        </AnimatePresence>
      </div>
    </Sheet>
  );
}

/** Holds the panel for the whole app, so any page, gesture or key can open it. */
export function GuideProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [pageContext, setContext] = useState<string | null>(null);
  const [about, setAbout] = useState<string | null>(null);
  const controls = useMemo<GuideControls>(
    () => ({
      open: (what) => {
        setAbout(typeof what === "string" ? what : null);
        setOpen(true);
      },
      setContext,
    }),
    [],
  );
  const askAboutSheet = controls.open as (about: string) => void;
  return (
    <GuideContext.Provider value={controls}>
      <SheetGuideContext.Provider value={askAboutSheet}>
        {children}
        <GuidePanel open={open} context={about ?? pageContext} onClose={() => setOpen(false)} />
      </SheetGuideContext.Provider>
    </GuideContext.Provider>
  );
}

/**
 * The floating Wayfinder button at the bottom right of every page. It rises in once with the app
 * and then stays put; an open sheet's backdrop covers it, and that sheet has its own button.
 */
export function WayfinderButton() {
  const { open } = useGuide();
  return (
    <m.button type="button" className="wayfinder-fab" onClick={() => open()} {...ARRIVE}>
      <Compass size={22} aria-hidden="true" />
      <span className="wayfinder-fab-label">Ask Wayfinder</span>
    </m.button>
  );
}
