/**
 * @file A monthly recap played as a full-screen story: one card at a time, moving on by itself.
 *
 * The cards sit in a sideways scroller that snaps, so a swipe works as in any phone app. A tap on
 * the right moves on and one on the left goes back; buttons and the arrow keys do the same. It
 * covers the app but stays under the sheets, which show the payments behind a card.
 */
import { ChevronLeft, ChevronRight, Pause, Play, X } from "lucide-react";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type MouseEvent,
} from "react";
import type { FinanceRecap } from "../../../api/types";
import { usePrefersReducedMotion } from "../../../design/motion";
import { cardsOf, type Card, type CardActions } from "./cards";
import { OnScreen } from "./onScreen";
import { usePlay } from "./usePlay";
import { monthName } from "./words";

/** The share of the width, from the left, where a tap goes back. */
const BACK_ZONE = 0.3;

interface StoryProps {
  recap: FinanceRecap;
  /** Whether a sheet covers the story, which holds the clock. */
  covered: boolean;
  onRows: CardActions["onRows"];
  onReport: () => void;
  onClose: () => void;
}

/** Which card the scroller shows, and how to go to another. */
function useScroller(count: number) {
  const track = useRef<HTMLDivElement>(null);
  const reduced = usePrefersReducedMotion();
  const [at, setAt] = useState(0);
  const go = useCallback(
    (next: number) => {
      const element = track.current;
      if (!element || next < 0 || next >= count) return;
      element.scrollTo({
        left: next * element.clientWidth,
        behavior: reduced ? "auto" : "smooth",
      });
    },
    [count, reduced],
  );
  const onScroll = () => {
    const element = track.current;
    if (element && element.clientWidth > 0) {
      setAt(Math.round(element.scrollLeft / element.clientWidth));
    }
  };
  return { track, at, go, onScroll, reduced };
}

interface TopProps {
  cards: Card[];
  at: number;
  name: string;
  playing: boolean;
  bar: React.RefObject<HTMLElement | null>;
  onPlay: () => void;
  onClose: () => void;
}

/** The bars that show how far along the story is, with Pause and Close. */
function Top({ cards, at, name, playing, bar, onPlay, onClose }: TopProps) {
  const Icon = playing ? Pause : Play;
  return (
    <div className={`recap-head ${cards[at]?.light ? "on-light" : ""}`}>
      <div className="recap-bars" aria-hidden="true">
        {cards.map((card, n) => (
          // The key changes with the state, so a bar that was filling never keeps its width.
          <i
            key={`${card.id}-${n === at}`}
            ref={n === at ? bar : undefined}
            className={n < at || (n === at && at === cards.length - 1) ? "played" : ""}
          />
        ))}
      </div>
      <div className="recap-controls">
        <span>{name} recap</span>
        <button type="button" aria-label={playing ? "Pause" : "Play"} onClick={onPlay}>
          <Icon size={22} aria-hidden="true" />
        </button>
        <button type="button" aria-label="Close recap" onClick={onClose}>
          <X size={22} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}

/** The arrow keys turn cards, except on the guess's slider, which needs them itself. */
function useKeys(at: number, go: (next: number) => void, onClose: () => void) {
  return (event: KeyboardEvent<HTMLElement>) => {
    if (event.key === "Escape") onClose();
    if ((event.target as HTMLElement).matches("input")) return;
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (step === undefined) return;
    // The browser would scroll the focused cards by one more itself.
    event.preventDefault();
    go(at + step);
  };
}

/** The buttons beside the cards. */
function Turns({ at, last, go }: { at: number; last: number; go: (next: number) => void }) {
  return (
    <>
      <button
        type="button"
        className="recap-turn back"
        aria-label="Previous card"
        disabled={at === 0}
        onClick={() => go(at - 1)}
      >
        <ChevronLeft aria-hidden="true" />
      </button>
      <button
        type="button"
        className="recap-turn on"
        aria-label="Next card"
        disabled={at === last}
        onClick={() => go(at + 1)}
      >
        <ChevronRight aria-hidden="true" />
      </button>
    </>
  );
}

/** One card on the scroller; only the one on screen can be read or used. */
function StoryCard({ card, shown, act }: { card: Card; shown: boolean; act: CardActions }) {
  return (
    <OnScreen value={shown}>
      <section
        className={`recap-card ${shown ? "shown" : ""}`}
        aria-label={card.label}
        inert={!shown}
        style={{ background: card.ground, color: card.ink, ["--ink" as string]: card.ink }}
      >
        {card.render(act)}
      </section>
    </OnScreen>
  );
}

/** The story itself, once the month's figures are there. */
export function Story({ recap, covered, onRows, onReport, onClose }: StoryProps) {
  const [cards] = useState(() => cardsOf(recap));
  const last = cards.length - 1;
  const { track, at, go, onScroll, reduced } = useScroller(cards.length);
  const [paused, setPaused] = useState(reduced);
  const [guessed, setGuessed] = useState(false);
  const bar = useRef<HTMLElement>(null);
  const card = cards[at];
  const waits = at === last || (card?.id === "guess" && !guessed);
  usePlay({ at, bar, playing: !paused && !covered && !waits, onDone: () => go(at + 1) });
  const onKeyDown = useKeys(at, go, onClose);
  useEffect(() => track.current?.focus({ preventScroll: true }), [track]);

  const act: CardActions = {
    onRows,
    onReport,
    onNext: () => go(at + 1),
    onAgain: () => go(0),
    onGuessed: () => setGuessed(true),
  };
  const onTap = (event: MouseEvent<HTMLDivElement>) => {
    if ((event.target as HTMLElement).closest("button, input")) return;
    const box = event.currentTarget.getBoundingClientRect();
    go((event.clientX - box.left) / box.width < BACK_ZONE ? at - 1 : at + 1);
  };
  return (
    <div
      className="recap-story"
      style={{ ["--ground" as string]: card?.ground }}
      onKeyDown={onKeyDown}
    >
      <div className="recap-stage">
        <Top
          cards={cards}
          at={at}
          name={monthName(recap.month)}
          playing={!paused}
          bar={bar}
          onPlay={() => setPaused(!paused)}
          onClose={onClose}
        />
        <div
          ref={track}
          className="recap-track"
          role="group"
          aria-label="Cards"
          tabIndex={0}
          onScroll={onScroll}
          onClick={onTap}
        >
          {cards.map((each, n) => (
            <StoryCard key={each.id} card={each} shown={n === at} act={act} />
          ))}
        </div>
      </div>
      <Turns at={at} last={last} go={go} />
    </div>
  );
}
