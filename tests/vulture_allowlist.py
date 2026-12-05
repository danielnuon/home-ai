"""Names vulture should treat as used although nothing calls them directly.

Every other flagged name so far was genuinely dead and was removed instead.
"""

# Parameters of the MacBridge protocol (aiplatform.personal.bridge): a protocol method's body is
# ``...``, so vulture reports its parameters as unused, but callers pass them by keyword.
event_id  # noqa: B018, F821
list_name  # noqa: B018, F821
reminder  # noqa: B018, F821
reminder_id  # noqa: B018, F821
to  # noqa: B018, F821
calendar_id  # noqa: B018, F821
