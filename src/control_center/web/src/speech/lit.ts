/**
 * @file Lights up the words being read inside a formatted reply. The words come back without the
 * reply's formatting, so letters and digits are compared and everything else is skipped. Browsers
 * without text highlights simply light nothing.
 */
import { useEffect, type RefObject } from "react";

const NAME = "reading";
const PLAIN = /[\p{L}\p{N}]/u;

/** Where one letter of the element stands. */
interface Spot {
  node: Text;
  at: number;
  end: number;
}

/** The element's letters and digits, lowercase, and where each one stands. */
function letters(element: Element): { text: string; spots: Spot[] } {
  const spots: Spot[] = [];
  let text = "";
  const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode as Text;
    [...node.data].reduce((at, char) => {
      // One letter can turn into two in lowercase; both stand in the same place.
      for (const lower of char.toLowerCase()) {
        if (!PLAIN.test(lower)) continue;
        text += lower;
        const spot = { node, at, end: at + char.length };
        for (let unit = 0; unit < lower.length; unit += 1) spots.push(spot);
      }
      return at + char.length;
    }, 0);
  }
  return { text, spots };
}

/** The range of `words` inside the element, or null when they aren't there as written. */
export function findWords(element: Element, words: string): Range | null {
  const wanted = [...words.toLowerCase()].filter((char) => PLAIN.test(char)).join("");
  if (!wanted) return null;
  const { text, spots } = letters(element);
  const start = text.indexOf(wanted);
  const first = spots[start];
  const last = spots[start + wanted.length - 1];
  if (start < 0 || !first || !last) return null;
  const range = document.createRange();
  range.setStart(first.node, first.at);
  range.setEnd(last.node, last.end);
  return range;
}

/** Lights up `words` in the element while they are being read. */
export function useLit(element: RefObject<Element | null>, words: string | null) {
  useEffect(() => {
    if (!words || !element.current || typeof CSS === "undefined" || !CSS.highlights) return;
    const range = findWords(element.current, words);
    if (!range) return;
    CSS.highlights.set(NAME, new Highlight(range));
    return () => void CSS.highlights.delete(NAME);
  }, [element, words]);
}
