/**
 * @file The one place the front end talks HTTP to Brain's server.
 *
 * Adds the session's CSRF token to every state-changing request (spec 7.1, principle 6), passes a
 * step-up proof when one is given, and turns error answers into `ApiError`s carrying the reason the
 * server wrote for the Owner.
 */

/**
 * Where the server's API is mounted. The version is part of every path (spec 17.18, design
 * practice 8); it matches `API_PREFIX` in the server's `contract/version.py`.
 */
export const API_BASE = "/api/v1";

const CSRF_HEADER = "X-CSRF-Token";
const STEP_UP_HEADER = "X-Step-Up";
/** The error code the server's CSRF check answers with (`security.py`). */
const SESSION_EXPIRED = "session_expired";

/** An error answer from the server. `code` is "step_up_required" when a passkey is needed. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly reason: string,
  ) {
    super(reason);
  }
}

let csrfToken: Promise<string> | null = null;

/**
 * Opens the session once and remembers its CSRF token. A failed open is forgotten, so the next
 * write tries again instead of reusing the failure for the life of the page.
 */
function sessionToken(): Promise<string> {
  csrfToken ??= fetch(`${API_BASE}/session`, { credentials: "same-origin" })
    .then(async (response) => {
      if (!response.ok) throw await toApiError(response);
      return ((await response.json()) as { csrf_token: string }).csrf_token;
    })
    .catch((error: unknown) => {
      csrfToken = null;
      throw error;
    });
  return csrfToken;
}

/** Reads the server's error body, which is `{error, reason}` from Brain or `{detail}` from FastAPI. */
async function toApiError(response: Response): Promise<ApiError> {
  const body = (await response.json().catch(() => ({}))) as {
    error?: string;
    reason?: string;
    detail?: unknown;
  };
  const reason =
    body.reason ?? (typeof body.detail === "string" ? body.detail : "Something went wrong.");
  return new ApiError(response.status, body.error ?? "error", reason);
}

/**
 * GETs a JSON resource.
 *
 * @param path - Path under the API base.
 * @param stepUp - A passkey proof, for a restricted view that asks for one (decision 252).
 * @returns The parsed JSON answer.
 */
export async function getJson<T>(path: string, stepUp?: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    credentials: "same-origin",
    headers: stepUp ? { [STEP_UP_HEADER]: stepUp } : undefined,
  });
  if (!response.ok) {
    throw await toApiError(response);
  }
  return (await response.json()) as T;
}

/**
 * Sends a state-changing request.
 *
 * @param method - POST or PUT.
 * @param path - Path under the API base.
 * @param body - JSON body, if any.
 * @param stepUp - A proof from a fresh passkey step-up, for actions the gate gates.
 * @returns The parsed JSON answer, or undefined for 204 No Content.
 */
export async function send<T>(
  method: "POST" | "PUT" | "DELETE",
  path: string,
  body?: unknown,
  stepUp?: string,
): Promise<T> {
  let usedToken: Promise<string> | null = null;
  const post = async () => {
    usedToken = sessionToken();
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      [CSRF_HEADER]: await usedToken,
    };
    if (stepUp) {
      headers[STEP_UP_HEADER] = stepUp;
    }
    return fetch(`${API_BASE}${path}`, {
      method,
      headers,
      credentials: "same-origin",
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  };
  let response = await post();
  if (response.status === 403 && (await isSessionRefusal(response))) {
    // The server forgot the session (a restart clears it): open a new one and try once more.
    // The refusal came before the action ran, so retrying cannot do anything twice. Forget the
    // token only if it is still the one this request used: another write refused at the same
    // moment may already have opened the new session, and that one must be shared, not replaced.
    if (csrfToken === usedToken) {
      csrfToken = null;
    }
    response = await post();
  }
  if (!response.ok) {
    throw await toApiError(response);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

/** Whether a 403 is the CSRF check, not a step-up request or the identity check. */
async function isSessionRefusal(response: Response): Promise<boolean> {
  const body = (await response
    .clone()
    .json()
    .catch(() => ({}))) as { error?: string };
  return body.error === SESSION_EXPIRED;
}
