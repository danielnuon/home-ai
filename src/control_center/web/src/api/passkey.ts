/**
 * @file Passkeys (spec 7.4): the step-up that proves the Owner is present, and registering one.
 *
 * Step-up: the server issues a one-time challenge, the authenticator signs it, and the server
 * answers with a short-lived, single-use proof that rides along on the gated request in
 * `X-Step-Up`.
 *
 * With the real gate (`BRAIN_BACKENDS=gate`) the challenge carries WebAuthn options and the
 * browser's own passkey signs it; the gate checks the signature itself. With the mock backend, in
 * development, tests and the preview, there are no options and a virtual authenticator answers
 * instead. Nothing that calls these functions needs to know which.
 */
import { send } from "./client";
import type { Passkey, StepUpProof, UpdateChallenge, UpdatesOverview } from "./types";

/** Matches `MOCK_ASSERTION_PREFIX` in the server's mock gate. */
const VIRTUAL_AUTHENTICATOR_PREFIX = "virtual:";

type Json = Record<string, unknown>;

const fromB64url = (text: string): ArrayBuffer => {
  const padded = text.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((text.length + 3) % 4);
  const bytes = Uint8Array.from(atob(padded), (c) => c.charCodeAt(0));
  return bytes.buffer;
};

const toB64url = (buffer: ArrayBuffer): string =>
  btoa(String.fromCharCode(...new Uint8Array(buffer)))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");

/** The gate's JSON options with their base64url fields turned into bytes, as WebAuthn wants. */
function decodeOptions(options: Json): Json {
  const credentials = (list: unknown) =>
    ((list as { id: string; type: string }[] | undefined) ?? []).map((c) => ({
      ...c,
      id: fromB64url(c.id),
    }));
  const decoded: Json = { ...options, challenge: fromB64url(String(options.challenge)) };
  if (options.user) {
    const user = options.user as Json;
    decoded.user = { ...user, id: fromB64url(String(user.id)) };
  }
  if (options.allowCredentials) decoded.allowCredentials = credentials(options.allowCredentials);
  if (options.excludeCredentials) {
    decoded.excludeCredentials = credentials(options.excludeCredentials);
  }
  return decoded;
}

/** A WebAuthn answer as the JSON string the gate reads: its id and its `response` fields. */
function encodeCredential(credential: PublicKeyCredential): string {
  const response = credential.response as AuthenticatorResponse & Record<string, unknown>;
  const fields: Record<string, string> = {};
  for (const name of ["clientDataJSON", "authenticatorData", "signature", "attestationObject"]) {
    const value = response[name];
    if (value instanceof ArrayBuffer) fields[name] = toB64url(value);
  }
  return JSON.stringify({ id: credential.id, response: fields });
}

/** Signs a challenge with the browser's passkey, or with the virtual one when there are no options. */
async function signChallenge(challenge: string, publicKey: Json | null): Promise<string> {
  if (!publicKey) return VIRTUAL_AUTHENTICATOR_PREFIX + challenge;
  const credential = await navigator.credentials.get({
    publicKey: decodeOptions(publicKey) as unknown as PublicKeyCredentialRequestOptions,
  });
  if (!credential) throw new Error("No passkey was used.");
  return encodeCredential(credential as PublicKeyCredential);
}

/**
 * Approves installing one platform update (decision 225). The gate's challenge is the hash of the
 * release, so the passkey's answer can only install that commit; the gate and the config applier
 * each check it.
 */
export async function approveUpdate(commit: string): Promise<UpdatesOverview> {
  const { challenge, public_key } = await send<UpdateChallenge>("POST", "/updates/challenge", {
    commit,
  });
  const assertion = await signChallenge(challenge, public_key ?? null);
  return send<UpdatesOverview>("POST", "/updates/install", { commit, assertion });
}

/** Runs one challenge-and-verify round and returns the proof for the next gated request. */
export async function stepUp(): Promise<string> {
  const { challenge, public_key } = await send<{ challenge: string; public_key: Json | null }>(
    "POST",
    "/step-up/challenge",
  );
  const assertion = await signChallenge(challenge, public_key);
  const proof = await send<StepUpProof>("POST", "/step-up/verify", { challenge, assertion });
  return proof.proof;
}

/** What registering needs: WebAuthn options (none for the virtual one) and the desk code rule. */
interface PasskeyOptions {
  public_key: Json | null;
  needs_desk_code: boolean;
}

/** Fetches the registration options. */
export const passkeyOptions = () => send<PasskeyOptions>("POST", "/security/passkeys/options");

/**
 * Registers a passkey named `name`. The browser creates it when the gate sent options; the first
 * one carries the one-time desk code, later ones the step-up `proof`.
 */
export async function registerPasskey(
  name: string,
  proof?: string,
  deskCode?: string,
): Promise<Passkey> {
  const options = await passkeyOptions();
  // Ask for the code before the browser makes a key the gate would then refuse.
  if (options.needs_desk_code && !deskCode)
    throw new Error(
      "Your first passkey needs the desk code: run sudo aigate desk-code at the Mac.",
    );
  let credential: string | undefined;
  if (options.public_key) {
    // Step up before the browser creates the key, so a refusal never leaves an orphan passkey.
    if (!options.needs_desk_code && !proof) proof = await stepUp();
    const created = await navigator.credentials.create({
      publicKey: decodeOptions(options.public_key) as unknown as PublicKeyCredentialCreationOptions,
    });
    if (!created) throw new Error("No passkey was created.");
    credential = encodeCredential(created as PublicKeyCredential);
  }
  const body = credential ? { name, credential, desk_code: deskCode || null } : { name };
  return send<Passkey>("POST", "/security/passkeys", body, proof);
}
