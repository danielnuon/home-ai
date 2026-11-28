/**
 * @file The one panel every object opens in (spec 7.16, rule 2).
 *
 * On a phone it rises from the bottom; on a tablet or desktop it slides in from the right, so the
 * list stays visible beside it (7.12, "list beside detail"). It is a modal dialog: focus moves into
 * it, Escape or the backdrop closes it, and focus returns to whatever opened it. It renders into
 * the document's body, so it never inherits spacing or type from what opened it, and a moving
 * ancestor (a card rising in, a widget reflowing) can't carry the fixed panel with it. Inside the
 * app frame its head has a Wayfinder button beside Close that asks about what the sheet shows.
 */
import { AnimatePresence, m, SETTLE } from "../design/motion";
import { Compass, X } from "lucide-react";
import { useEffect, useId, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useLayout } from "../design/useLayout";
import { useSheetGuide } from "./sheetGuide";

interface SheetProps {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  /**
   * "float" is the Guide's own panel: a card above the Wayfinder button on a tablet or desktop
   * (decision 189), and the usual bottom sheet on a phone. It has no Wayfinder button of its own.
   */
  variant?: "float";
}

/** Moves focus into the panel while it is open and puts it back afterwards. */
function useFocusReturn(open: boolean, panel: React.RefObject<HTMLDivElement | null>) {
  useEffect(() => {
    if (!open) return;
    const opener = document.activeElement as HTMLElement | null;
    panel.current?.focus();
    return () => opener?.focus();
  }, [open, panel]);
}

interface HeadProps {
  id: string;
  title: string;
  onClose: () => void;
  /** Whether to offer Ask Wayfinder about this sheet, where the app frame provides it. */
  guide: boolean;
}

/** The title, Ask Wayfinder about it, and Close. */
function SheetHead({ id, title, onClose, guide }: HeadProps) {
  const askGuide = useSheetGuide();
  return (
    <div className="sheet-head">
      <h2 id={id}>{title}</h2>
      <div className="sheet-head-actions">
        {askGuide && guide && (
          <button
            type="button"
            className="btn ghost icon"
            aria-label={`Ask Wayfinder about ${title}`}
            onClick={() => askGuide(title)}
          >
            <Compass size={20} aria-hidden="true" />
          </button>
        )}
        <button type="button" className="btn ghost icon" aria-label="Close" onClick={onClose}>
          <X size={20} />
        </button>
      </div>
    </div>
  );
}

/** A modal sheet with a title and a close button. */
export function Sheet({ open, title, onClose, children, variant }: SheetProps) {
  const layout = useLayout();
  const floating = variant === "float" && layout !== "phone";
  const panel = useRef<HTMLDivElement>(null);
  const titleId = useId();
  useFocusReturn(open, panel);

  const offscreen = floating
    ? { opacity: 0, y: 16, scale: 0.98 }
    : layout === "phone"
      ? { y: "100%" }
      : { x: "100%" };
  const placement = floating ? "float" : layout === "phone" ? "bottom" : "side";
  return createPortal(
    <AnimatePresence>
      {open && (
        <div className="sheet-layer">
          <m.div
            className="sheet-backdrop"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
          />
          <m.div
            ref={panel}
            className={`sheet sheet-${placement}`}
            role="dialog"
            aria-modal="true"
            aria-labelledby={titleId}
            tabIndex={-1}
            initial={offscreen}
            animate={{ x: 0, y: 0, opacity: 1, scale: 1 }}
            exit={offscreen}
            transition={SETTLE}
            onKeyDown={(event) => event.key === "Escape" && onClose()}
          >
            <SheetHead id={titleId} title={title} onClose={onClose} guide={variant !== "float"} />
            <div className="sheet-body">{children}</div>
          </m.div>
        </div>
      )}
    </AnimatePresence>,
    document.body,
  );
}
