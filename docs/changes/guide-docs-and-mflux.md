# Two building blocks for the guide and for making images

- `jobs/guide_docs.py` reads the five approved public documents of an installed release and searches
  them. It follows no link, skips anything too large or not plain text, and closes every file. The
  guide's answers come later.
- `inference/mflux_render.py` runs the image program as its own process, offline and without the
  service's environment, and ends it on a timeout, a stop or any error. No page uses it yet.
- One more test for the weekly findings: a decision the Owner makes while the model is being asked
  wins over the model's answer.
