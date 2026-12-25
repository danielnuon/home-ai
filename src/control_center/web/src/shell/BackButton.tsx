/**
 * @file The Back button above a page. The app frame draws it, not the page, so the way back is
 * there while a page loads, when it is locked and when it fails (spec 7.16, rule 9).
 */
import { ChevronLeft } from "lucide-react";
import { useLocation } from "react-router-dom";
import { useLayout } from "../design/useLayout";
import { useBack } from "./trail";

/** Back to the page this one was opened from, named after it; nothing when there is none. */
export function BackButton() {
  const back = useBack();
  const { pathname } = useLocation();
  // Beside its list on a wide screen, an open chat has no need of a way back to that list.
  const beside = useLayout() !== "phone" && pathname === "/chat" && back?.label === "Chat";
  if (!back || beside) return null;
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
