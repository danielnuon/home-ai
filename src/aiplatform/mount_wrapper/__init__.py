"""The mount wrapper: start a drive-dependent service only once the drive is there (spec 5.5).

Usage, as a LaunchDaemon's program::

    python -m aiplatform.mount_wrapper --volume /Volumes/Data -- <service command...>

It waits up to 120 seconds for the volume. If the volume is not there by then it records the
degraded mode and keeps waiting, instead of exiting and letting launchd crash-loop the service
into the watchdog's breaker. When the volume appears it records that and becomes the service.

Kept minimal while the Mac runs without a working drive (decision 210): no service needs
``/Volumes/Data`` yet. Restarting waiting services in dependency order through the watchdog
(spec 5.5) is left until a drive and drive-dependent services exist (27.3, R-26).
"""
