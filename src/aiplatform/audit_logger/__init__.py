"""The audit logger: a hash-chained, append-only log (spec 10.10, C11).

Run ``python -m aiplatform.audit_logger serve`` as root, or ``verify <log> [--anchor SEQ:SHA]``
to check a log or a restored copy of one.
"""
