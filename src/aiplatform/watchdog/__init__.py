"""The watchdog: service checks and the crash-loop breaker (spec 12.4).

Run ``python -m aiplatform.watchdog`` as root. It reads the services to watch from
``/etc/aiplatform/watchdog.json`` and writes ``/var/aiplatform/run/watchdog-status.json``.
"""
