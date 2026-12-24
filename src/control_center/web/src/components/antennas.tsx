/**
 * @file What stands on top of each face (spec 7.12, "Avatars"): its shape says the department, or
 * which builder it is. Each is drawn in the face's 48-unit grid, above a head whose top is at 13.
 */
import type { ReactNode } from "react";
import type { Department } from "../api/types";

/** A builder's own group: the builders were here before the departments, and each has its own look. */
type BuilderGroup =
  "foundation" | "mantle" | "basalt" | "magma" | "core" | "flint" | "geode" | "quartz" | "builder";
/** A department, or one builder's group. */
export type FaceGroup = Department | BuilderGroup;

const ANTENNAS: Record<FaceGroup, ReactNode> = {
  personal: <circle cx="24" cy="6" r="3" />,
  /** Three flat stones, one on another: what stood here before anyone built on it. */
  foundation: (
    <>
      <rect x="13" y="9.6" width="22" height="4.4" rx="2.2" />
      <rect x="17" y="4.6" width="16" height="4.2" rx="2.1" />
      <rect x="19" y="0.4" width="9" height="3.6" rx="1.8" />
    </>
  ),
  /** Heat rising through a layer: two arches, one inside the other. */
  mantle: (
    <g fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round">
      <path d="M12.5 13a11.5 11.5 0 0 1 23 0" />
      <path d="M19 13a5 5 0 0 1 10 0" />
    </g>
  ),
  /** Rock that cooled into columns, each broken off at its own height. */
  basalt: (
    <>
      <rect x="13" y="6.5" width="6.4" height="9" rx="1.6" />
      <rect x="20.8" y="1" width="6.4" height="14" rx="1.6" />
      <rect x="28.6" y="4" width="6.4" height="11" rx="1.6" />
    </>
  ),
  /** The melt itself, pushing up: a drop about to break the surface. */
  magma: <path d="M24 0.6c2.6 4 5.6 6.2 5.6 9.4a5.6 4.6 0 0 1-11.2 0c0-3.2 3-5.4 5.6-9.4z" />,
  /** The center of the world, half of it risen. */
  core: <path d="M14.2 11.2a9.8 9.8 0 0 1 19.6 0z" />,
  /** A knapped point, with a spark on each side. */
  flint: (
    <>
      <path d="M24 0.4l6 7.6-3.6 6.5h-4.8L18 8z" />
      <g fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
        <path d="M13.4 8.6l-2.6-3.4M34.6 8.6l2.6-3.4" />
      </g>
    </>
  ),
  /** A round stone broken open, with crystal standing in it. */
  geode: (
    <>
      <path
        d="M14.5 2.4a9.5 9.5 0 0 0 19 0"
        fill="none"
        stroke="currentColor"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path d="M19 6.6l2.2-5.2 2 3.4L24.8 0.4l1.8 4.4 1.4-2.4 1.6 4.2z" />
    </>
  ),
  /** Three crystals growing from one root. */
  quartz: (
    <>
      <path d="M21 14V4.4l3-4 3 4V14z" />
      <path d="M20.5 15l-3.8-1.5-4.2-6.8.6-4.2 3.9 1.7 4.5 7z" />
      <path d="M27.5 15l3.8-1.5 4.2-6.8-.6-4.2-3.9 1.7-4.5 7z" />
    </>
  ),
  /** A builder with no name yet: a plain cap, the same for all of them. */
  builder: <rect x="17" y="8" width="14" height="6" rx="2" />,
  engineering: (
    <>
      <rect x="16" y="4" width="2.5" height="9" rx="1.25" />
      <rect x="29.5" y="4" width="2.5" height="9" rx="1.25" />
    </>
  ),
  quality: <circle cx="24" cy="7" r="4" fill="none" strokeWidth="2.5" stroke="currentColor" />,
  ideation: <rect x="20.5" y="3" width="7" height="7" transform="rotate(45 24 6.5)" />,
  governance: <rect x="15" y="5" width="18" height="3" rx="1.5" />,
};

/** The antenna for a department or a builder. */
export function Antenna({ department }: { department: FaceGroup }) {
  return ANTENNAS[department];
}
