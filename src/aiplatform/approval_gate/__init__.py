"""The approval gate (spec 11, C8): the one place that says yes to anything risky.

- `canonical`: canonical JSON and the action hash that binds an approval to one exact action.
- `store`: `gate.db` (spec 23.2), written only by the gate.
- `approvals`: requests, decisions with the proof each class needs, and single-use tokens.
- `totp`: the authenticator codes for Discord step-ups (spec 7.4).
- `webauthn`: passkey registration and assertion checks, done by the gate itself.
- `step_up`: challenges, the one-time desk code, and the short-lived proofs Brain carries.
- `settings`: the settings store, its tighten-or-loosen rule and its history (spec 7.9).
- `controls`: the kill switch and signed control records for the watchdog (spec 13.6, 12.4).
- `server`: the gate's socket and who may ask it what; `client`: how others ask.
- `cli`: `aigate`, the desk commands.
"""
