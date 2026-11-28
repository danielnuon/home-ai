/**
 * @file How a sheet offers "Ask Wayfinder about this" without importing the shell (spec 7.2).
 *
 * The Guide provider puts its `open` here; every sheet reads it and, when it is set, shows a
 * Wayfinder button beside Close that asks about the sheet's own title. Outside the app frame (a
 * test rendering one page) it is null and sheets show no button.
 */
import { createContext, useContext } from "react";

/** Opens the Guide about the named thing, or null where there is no Guide. */
export const SheetGuideContext = createContext<((about: string) => void) | null>(null);

/** The Guide's opener for sheets, or null. */
export const useSheetGuide = () => useContext(SheetGuideContext);
