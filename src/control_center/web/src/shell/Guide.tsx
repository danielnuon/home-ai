/**
 * @file Wayfinder on every page: ask about whatever is on screen (spec 7.2, 14.8; decision 189).
 *
 * A floating Wayfinder button rests at the bottom right of every page, above the tab bar and the
 * message box on a phone. Every sheet has its own Wayfinder button beside Close, which asks about
 * that sheet. An open chat on a phone hides the bar's row, so its header has the button (Chat.tsx).
 * The panel opens with what is true about the page now: what it is for, whether it is built, what
 * can be done there and what waits for the Owner. Those facts come from code, not from the model,
 * so they show at once and also when questions can't be answered. The help menu, pulling down from the top on a touch screen (7.14, "Gestures") and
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
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { Link, useLocation } from "react-router-dom";
import { useAction } from "../api/actions";
import { send } from "../api/client";
import { useGuidePage } from "../api/queries";
import type { GuideAnswer, GuidePage } from "../api/types";
import { Markdown } from "../components/Markdown";
import { Sheet } from "../components/Sheet";
import { SheetGuideContext } from "../components/sheetGuide";
import {
  AnimatePresence,
  ARRIVE,
  EASE,
  m,
  SETTLE,
  useMotionValue,
  usePrefersReducedMotion,
  useSpring,
  useTransform,
} from "../design/motion";
import { useLayout } from "../design/useLayout";
import { scroller } from "./scroll";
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

/** Whether the panel is open, for the button that turns into it. */
const GuideOpenContext = createContext(false);

/** The shared `layoutId` of the Wayfinder button and the panel it becomes (decision 204). */
const MORPH_ID = "wayfinder";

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

const SUGGESTIONS = ["How do I use this page?", "Who handles this?", "Is any of this sent out?"];

const STATE: Record<GuidePage["status"], string> = {
  built: "",
  partial: "Partly built",
  not_built: "Not built yet",
};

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
      <Markdown text={answer.answer} />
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

/** What is true about the page now: its purpose, build state, what to do there and what waits. */
function PageFacts({ facts }: { facts: GuidePage }) {
  return (
    <section className="stack guide-facts" aria-label={`About ${facts.name}`}>
      {STATE[facts.status] && <span className="tag tiny">{STATE[facts.status]}</span>}
      <p>{facts.about}</p>
      {facts.waits && <p className="guide-waits">{facts.waits}</p>}
      {facts.can.length > 0 && (
        <ul className="guide-can">
          {facts.can.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      )}
      {facts.missing && <p className="muted small">{facts.missing}</p>}
    </section>
  );
}

interface PanelProps {
  open: boolean;
  context: string | null;
  onClose: () => void;
}

interface AskFormProps {
  busy: boolean;
  text: string;
  onText: (text: string) => void;
  onAsk: (question: string) => void;
}

/** Questions to press, and the field for one's own. */
function AskForm({ busy, text, onText, onAsk }: AskFormProps) {
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onAsk(text);
  };
  return (
    <>
      <div className="row wrap" style={{ ["--gap" as string]: "var(--space-2)" }}>
        {SUGGESTIONS.map((question) => (
          <button
            key={question}
            type="button"
            className="chip"
            disabled={busy}
            onClick={() => onAsk(question)}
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
          onChange={(event) => onText(event.target.value)}
        />
        <button type="submit" className="btn primary" disabled={busy || !text.trim()}>
          Ask
        </button>
      </form>
    </>
  );
}

/** The panel itself: what it is about, the page's facts, the questions and the answers. */
function GuidePanel({ open, context, onClose }: PanelProps) {
  const { pathname } = useLocation();
  const [text, setText] = useState("");
  const [answers, setAnswers] = useState<GuideAnswer[]>([]);
  const { run, busy } = useAction<GuideAnswer>();
  const about = context ?? pageName(pathname);
  const { data: facts, isError } = useGuidePage(pathname, open);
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
  return (
    <Sheet open={open} title="Ask Wayfinder" onClose={onClose} variant="float" morphFrom={MORPH_ID}>
      <div className="stack guide-panel">
        <p className="muted guide-about">
          About {about}. Wayfinder explains; it never changes anything.
        </p>
        {facts && <PageFacts facts={facts} />}
        {isError && !facts && (
          <p className="muted small">
            Brain couldn&apos;t look this page up. Try again in a moment.
          </p>
        )}
        {facts && !facts.can_ask && (
          <p className="muted small">Questions open once Wayfinder&apos;s model is connected.</p>
        )}
        {facts?.can_ask && (
          <AskForm
            busy={busy}
            text={text}
            onText={setText}
            onAsk={(question) => void ask(question)}
          />
        )}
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
      <GuideOpenContext.Provider value={open}>
        <SheetGuideContext.Provider value={askAboutSheet}>
          {children}
          <GuidePanel open={open} context={about ?? pageContext} onClose={() => setOpen(false)} />
        </SheetGuideContext.Provider>
      </GuideOpenContext.Provider>
    </GuideContext.Provider>
  );
}

/**
 * Wayfinder in an open chat's header on a phone, where the message box takes the place of the
 * bar's row and its button (decision 270), so every page has a way to ask.
 */
export function ChatWayfinder() {
  const { open } = useGuide();
  return (
    <button
      type="button"
      className="btn ghost icon"
      aria-label="Ask Wayfinder"
      onClick={() => open()}
    >
      <Compass size={20} aria-hidden="true" />
    </button>
  );
}

/** How far the button squashes at most, as a fraction of its size. */
const MAX_SQUASH = 0.14;

/** How far down the page reading has to go before the button steps aside. */
const TUCK_AFTER_PX = 80;

/**
 * How the button follows the page's scrolling. While the page scrolls it squashes and stretches
 * softly, stretching along the scroll and narrowing across it by how fast the page moves, then
 * springs back to round (scale only, off with Reduce Motion). Scrolling down to read tucks it
 * away so it never sits over the text; scrolling back up, or reaching the top or the end of the
 * page, brings it back (decision 204).
 */
function useScrollFollow() {
  const still = usePrefersReducedMotion();
  const stretch = useMotionValue(0);
  const soft = useSpring(stretch, { stiffness: 260, damping: 18, mass: 0.6 });
  const [tucked, setTucked] = useState(false);
  useEffect(() => {
    let last = { at: performance.now(), top: scroller().scrollTop };
    let rest: ReturnType<typeof setTimeout> | undefined;
    const onScroll = () => {
      const page = scroller();
      const now = { at: performance.now(), top: page.scrollTop };
      const moved = now.top - last.top;
      const atEnd = now.top + page.clientHeight >= page.scrollHeight - 8;
      if (now.top < TUCK_AFTER_PX || atEnd || moved < -4) setTucked(false);
      else if (moved > 4) setTucked(true);
      if (!still) {
        // The first event after a pause has no useful interval; count it as one frame.
        const elapsed = now.at - last.at > 100 ? 16 : Math.max(now.at - last.at, 8);
        stretch.set(Math.max(-MAX_SQUASH, Math.min(MAX_SQUASH, (moved / elapsed) * 0.05)));
        clearTimeout(rest);
        rest = setTimeout(() => stretch.set(0), 90);
      }
      last = now;
    };
    document.addEventListener("scroll", onScroll, { capture: true, passive: true });
    return () => {
      document.removeEventListener("scroll", onScroll, { capture: true });
      clearTimeout(rest);
    };
  }, [still, stretch]);
  const scaleY = useTransform(soft, (value) => 1 + Math.abs(value));
  const scaleX = useTransform(soft, (value) => 1 - Math.abs(value) * 0.6);
  const y = useTransform(soft, (value) => value * -40);
  return { squash: { scaleX, scaleY, y }, tucked, show: () => setTucked(false) };
}

/**
 * The floating Wayfinder button at the bottom right of every page. It rises in once with the app;
 * pressing it grows it into the panel, and closing the panel shrinks the panel back into it
 * (decision 204). While the page scrolls it squashes and stretches softly, like a drop of water.
 */
export function WayfinderButton() {
  const { open } = useGuide();
  const isOpen = useContext(GuideOpenContext);
  const { squash, tucked: reading, show } = useScrollFollow();
  // On a phone the button sits in the bar's row, clear of the text, and stays while the bar
  // steps back (decision 205); it tucks away only where it floats over the page.
  const layout = useLayout();
  const phone = layout === "phone";
  const tucked = reading && !phone;
  const button = useRef<HTMLButtonElement>(null);
  // Closing is not a shared layout move: the panel shrinks and fades toward the button's corner
  // while the button grows back in its own place, and only once it has settled does it take the
  // shared id again for the next opening (decision 205). Following the panel's box back down had
  // the button arrive oversized, square-cornered and ringed by its focus outline.
  const [wasOpen, setWasOpen] = useState(isOpen);
  const [settled, setSettled] = useState(true);
  if (wasOpen !== isOpen) {
    setWasOpen(isOpen);
    if (!isOpen) setSettled(false);
  }
  const refocus = useRef(false);
  useEffect(() => {
    if (!isOpen) return;
    refocus.current = true;
  }, [isOpen]);
  const arrived = () => {
    if (settled) return;
    setSettled(true);
    // Give back the focus the panel had, once the button is in place.
    const focus = document.activeElement;
    if (refocus.current && (!focus || focus === document.body || focus.closest(".sheet-layer")))
      button.current?.focus();
    refocus.current = false;
  };
  return (
    <AnimatePresence initial={false}>
      {!isOpen && (
        <m.button
          ref={button}
          key="wayfinder"
          layoutId={settled ? MORPH_ID : undefined}
          type="button"
          className="wayfinder-fab"
          style={{ borderRadius: FAB_RADIUS[layout], ...squash }}
          onClick={() => open()}
          onFocus={show}
          aria-hidden={tucked || undefined}
          tabIndex={tucked ? -1 : undefined}
          data-tucked={tucked || undefined}
          initial={{ opacity: 0, scale: 0.6 }}
          animate={tucked ? TUCKED : SHOWN}
          onAnimationComplete={arrived}
          exit={{ opacity: 0, transition: { duration: 0.12 } }}
          // The panel's spring, so the opening grows out of the button as one shape.
          transition={{ layout: SETTLE }}
        >
          <Compass size={22} aria-hidden="true" />
          <span className="wayfinder-fab-label">Ask Wayfinder</span>
        </m.button>
      )}
    </AnimatePresence>
  );
}

const SHOWN = { opacity: 1, scale: 1, transition: { duration: 0.24, ease: EASE } };
const TUCKED = { opacity: 0, scale: 0.6, transition: { duration: 0.2, ease: EASE } };

/**
 * Half of --fab-size: round on a phone, where it matches iOS 26's 62px tab bar (decision 254),
 * and a pill beside its name, 56px tall, on a tablet or desktop.
 */
const FAB_RADIUS = { phone: 31, tablet: 28, desktop: 28 } as const;
