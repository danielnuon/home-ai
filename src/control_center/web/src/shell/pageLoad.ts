/**
 * @file Loading a page's code, and getting over a failed load.
 *
 * Each page's code is its own file, named after its contents, and an update replaces them all. An
 * app left open across an update therefore asks for files that no longer exist, and a dropped
 * connection fails the same way. Reloading fetches the current version, so that is the way back,
 * within limits: only once Brain answers, once per page, and never over words being typed.
 */
import type { ComponentType } from "react";
import { getJson } from "../api/client";

/** A page's code could not be fetched, as opposed to a page that broke while running. */
export class PageLoadError extends Error {}

/** Why Brain did not reload by itself. */
export type Stuck = "unreachable" | "typed" | "failed";

type PageModule = { default: ComponentType };

/** Holds the address last reloaded for a failed page, so a page that stays broken can't loop. */
const RELOADED_KEY = "brain.reloadedFor";
/** Waits before each try at reaching Brain: a waking phone needs a moment to reconnect. */
const TRIES_MS = [0, 1000, 3000];
const ANSWER_LIMIT_MS = 5000;
/** Inputs that hold a choice, not words. */
const NOT_WORDS = ["checkbox", "radio", "range", "button", "submit", "hidden", "color", "file"];

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/** Wraps a page's import so that a failed load can be told apart from any other error. */
export async function loadPage(page: () => Promise<PageModule>): Promise<PageModule> {
  let loaded: PageModule;
  try {
    loaded = await page();
  } catch (cause) {
    throw new PageLoadError("A page's code did not load.", { cause });
  }
  try {
    sessionStorage.removeItem(RELOADED_KEY);
  } catch {
    // Storage is off, so nothing was kept either.
  }
  return loaded;
}

/** Notes the reload about to happen. False when this page already had one, or it can't be noted. */
function claimReload(): boolean {
  try {
    if (sessionStorage.getItem(RELOADED_KEY) === location.pathname) return false;
    sessionStorage.setItem(RELOADED_KEY, location.pathname);
    return true;
  } catch {
    return false;
  }
}

/** Whether a field on screen holds words a reload would lose; a search in the address is safe. */
function hasTypedWords(): boolean {
  const kept = [...new URLSearchParams(location.search).values()];
  return [...document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>("input, textarea")]
    .filter((field) => !NOT_WORDS.includes(field.type))
    .some((field) => field.value.trim() !== "" && !kept.includes(field.value.trim()));
}

/** Whether Brain's server answers. Asks the API, which the service worker never answers for. */
async function brainAnswers(): Promise<boolean> {
  for (const wait of TRIES_MS) {
    await sleep(wait);
    const answered = await Promise.race([
      getJson("/build").then(
        () => true,
        () => false,
      ),
      sleep(ANSWER_LIMIT_MS).then(() => false),
    ]);
    if (answered) return true;
  }
  return false;
}

/**
 * Reloads the current address, which keeps the way back.
 *
 * @param asked - The Owner pressed the button, so typed words and an earlier reload don't stop it.
 * @returns Why it did not reload, or null when it did.
 */
export async function recover(asked: boolean): Promise<Stuck | null> {
  if (!(await brainAnswers())) return "unreachable";
  if (!asked && hasTypedWords()) return "typed";
  if (!claimReload() && !asked) return "failed";
  location.reload();
  return null;
}
