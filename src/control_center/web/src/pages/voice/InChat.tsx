/** @file How Chat uses speech: two choices, and a way to test the microphone. */
import { ChevronRight, Mic } from "lucide-react";
import { Link } from "react-router-dom";
import { Section } from "../../components/Page";
import { SettingRow } from "../../components/SettingControl";
import { SPEECH, useSetting } from "../../speech/useSpeech";

/** The part. */
export function InChat() {
  const settings = [useSetting(SPEECH.aloud), useSetting(SPEECH.unchecked)];
  return (
    <Section title="In Chat">
      <div className="list">
        {settings.map((setting) => setting && <SettingRow key={setting.key} setting={setting} />)}
        <Link to="/voice?try=microphone" className="list-row">
          <Mic size={18} aria-hidden="true" />
          <span className="grow row-title">Test the microphone</span>
          <ChevronRight size={16} className="muted" aria-hidden="true" />
        </Link>
      </div>
      <p className="muted small">
        A spoken “yes” never approves anything. Approvals stay on their cards.
      </p>
    </Section>
  );
}
