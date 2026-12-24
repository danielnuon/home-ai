/**
 * @file The Back button above a page. The app frame draws it, not the page, so the way back is
 * there while a page loads, when it is locked and when it fails (spec 7.16, rule 9).
 */
import { ChevronLeft } from "lucide-react";
import { useBack } from "./trail";

/** Back to the page this one was opened from, named after it; nothing when there is none. */
export function BackButton() {
  const back = useBack();
  if (!back) return null;
  return (
    <div className="back-row">
      <button
        type="button"
        className="back-button"
        aria-label={`Back to ${back.label}`}
        onClick={back.go}
      >
        <ChevronLeft size={20} aria-hidden="true" />
        <span className="back-label">{back.label}</span>
      </button>
    </div>
  );
}
