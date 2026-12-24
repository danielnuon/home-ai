# The command that writes the moved notes

`python -m aiplatform.vault.migration_write` reads the notes from stdin and writes them with
`write_notes`. It refuses to run as root, reads at most 64 MB, refuses anything not in the exact
shape, and answers with counts or one of four fixed sentences, never a title or a path. The desk
command (mg4) will start it as the Owner; nothing does yet. No desk step.
