# A command that runs the maintenance scan

`python -m aiplatform.jobs.scan_cli` runs the offline checks on one commit and writes the findings
to a file that Brain can read. Nothing runs it on a schedule yet.
