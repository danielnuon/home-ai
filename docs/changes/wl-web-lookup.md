# Web lookups for Atlas

A new service, `com.aiplatform.web-lookup`, does the searches, page reads and forecasts that Atlas
asks for in chat. It runs as `aiegress`, answers Brain's account only and reaches the web only
through the egress proxy, to three hosts.

It needs the desk: a release with a new launchd definition can't be installed from Brain, and the
installed policy has to be replaced by hand. The steps are in
[the runbook](../../scripts/install/RUNBOOK.md#web-lookups-for-atlas-deskadmin-once), and start with
27 made-up questions, 23 of them with pages that try to give the reader orders. Before those steps nothing is offered in chat.
