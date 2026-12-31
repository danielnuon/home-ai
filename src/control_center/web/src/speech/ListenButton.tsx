/** @file Listen under a reply, which is Stop while that reply is being read. */
import { Square, Volume2 } from "lucide-react";
import { useReadAloud } from "./reader";
import { useCanSpeak, useStyle } from "./useSpeech";

/** The button; nothing where reading aloud doesn't work. */
export function ListenButton({ id, text }: { id: string; text: string }) {
  const { reading, toggle } = useReadAloud(id, text, useStyle());
  const ready = useCanSpeak().reading && text.trim() !== "";
  if (!ready && !reading) return null;
  const Icon = reading ? Square : Volume2;
  return (
    <button type="button" className="btn ghost chat-tool" onClick={toggle}>
      <Icon size={reading ? 12 : 14} fill={reading ? "currentColor" : "none"} aria-hidden="true" />
      {reading ? "Stop" : "Listen"}
    </button>
  );
}
