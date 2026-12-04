"""Brain's view of the operations daemon (Phase 8, spec 12, 13, 8.11; decision 223).

Schedule, Services, System and Backups read the scheduler's socket and the watchdog's status
file instead of the mock world, when Brain runs with ``BRAIN_OPS=socket``.
"""
