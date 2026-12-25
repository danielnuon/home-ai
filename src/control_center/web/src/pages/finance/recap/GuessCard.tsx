/** @file The recap card that asks for a guess before it shows what went out. */
import { useState } from "react";
import { usd } from "./words";

const SCALES = [
  500, 1000, 2000, 5000, 10_000, 20_000, 50_000, 100_000, 200_000, 500_000, 1_000_000,
];

/** The slider's end in dollars: a round number that leaves room above the answer. */
export function guessScale(cents: number): number {
  const needed = (cents / 100) * 1.25;
  return SCALES.find((scale) => scale >= needed) ?? Math.ceil(needed / 1_000_000) * 1_000_000;
}

/** How close the guess came. */
function verdict(guess: number, cents: number): string {
  const off = Math.abs(cents - guess);
  return `You said ${usd(guess)}. ${off <= cents * 0.05 ? "Nearly spot on." : `${usd(off)} away.`}`;
}

interface GuessProps {
  cents: number;
  onGuessed: () => void;
  onNext: () => void;
}

/** The slider, Lock it in, and then the answer. */
export function GuessCard({ cents, onGuessed, onNext }: GuessProps) {
  const scale = guessScale(cents);
  const [guess, setGuess] = useState(scale * 40);
  const [locked, setLocked] = useState(false);
  const lock = () => {
    if (locked) return onNext();
    setLocked(true);
    onGuessed();
  };
  return (
    <>
      <h2 className="recap-in">Before you look, how much went out?</h2>
      <div className="recap-middle">
        <p className="recap-figure" aria-live="polite">
          {usd(locked ? cents : guess)}
        </p>
        <input
          type="range"
          className="recap-range"
          aria-label="Your guess"
          aria-valuetext={usd(guess)}
          min={0}
          max={scale * 100}
          step={scale}
          value={guess}
          disabled={locked}
          onChange={(event) => setGuess(Number(event.target.value))}
        />
        <p aria-live="polite">{locked ? verdict(guess, cents) : "Drag to your best guess."}</p>
        <button type="button" className="recap-btn" onClick={lock}>
          {locked ? "Next" : "Lock it in"}
        </button>
      </div>
    </>
  );
}
