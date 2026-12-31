/** @file Whether the recap card around a component is the one on screen. */
import { createContext, useContext } from "react";

/** Set by the story around each card. */
export const OnScreen = createContext(false);

/** Whether this card is the one being shown. */
export const useOnScreen = () => useContext(OnScreen);
