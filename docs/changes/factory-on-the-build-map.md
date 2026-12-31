# The build map puts the factory first, and a reader for model tests

- The build page now leads with the local factory: what the mini does itself, what still needs the
  Owner, and the trials that are left. Its factory milestones follow the queue's real tasks; ids of
  cancelled or rejected tasks are left out, because one such id hides a milestone's live state.
- `backends/model_finder.py` reads the last test run of other models for the Models page: the model
  in use beside the one the run would pick, for each kind of work. A report it can't read shows as
  unavailable. Nothing uses it yet.
