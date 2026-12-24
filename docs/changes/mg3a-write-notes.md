# Writing the moved notes

`write_notes` in `src/aiplatform/vault/migration_write.py` puts the notes made from the personal
database into the vault. It looks at every path first and refuses the whole batch if another file
is in the way, never replaces a file or follows a link, finishes what a killed run left and reads
every note back. Nothing calls it yet; the desk command (mg3b, mg4, mg6) will. No desk step.
