"""Brain's backends on the pipeline engine (Phase 5): web chat and the Models page.

With ``BRAIN_ENGINE=standin``, Brain runs the engine in-process on the Phase 2 stand-in and calls
its chat endpoints with its own user ID, through the same caller checks the engine's socket
applies (decision 217). Every other backend stays on the mocks until its phase.
"""
