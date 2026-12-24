"""Atlas's web lookups: one search or one forecast for one chat question (spec v2 section 17).

Three rules hold the design together:

- **What goes out** is written by a separate model call that sees only what the Owner typed in
  that chat (`query`), never a note, a tool result or one of Atlas's own replies. Atlas asks for a
  lookup with no arguments, so nothing it has read can end up in a search.
- **What comes back** is read by another model call with no tools (`reading`). Atlas gets checked
  fields, never a page, and never an address.
- **Only `service` reaches the network**, as its own daemon, through the egress proxy, to the
  hosts in the ``lookup`` network profile. Brain's process only talks to its socket.
"""
