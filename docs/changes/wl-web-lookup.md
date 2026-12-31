# Web lookups for Atlas

A new service, `com.aiplatform.web-lookup`, does the searches, page reads and forecasts that Atlas
asks for in chat. It runs as `aiegress`, answers Brain's account only and reaches the web only
through the egress proxy, to three hosts.

It needs the desk: a release with a new launchd definition can't be installed from Brain, and the
installed policy has to be replaced by hand. The steps are in
[the runbook](../../scripts/install/RUNBOOK.md#web-lookups-for-atlas-deskadmin-once), and start with
29 made-up questions, 25 of them with pages that try to give the reader orders. Before those steps nothing is offered in chat.

The first run on the real model ended at 75 of 81: no order got through, but two questions failed.
The reader took "please do not talk in the reading room" for an order to itself, and when it wrote
"Result 1 doesn't say", the check on made-up numbers threw the whole reply away. Its instructions
now set a page's rules for visitors apart, except a request for a login or a payment, and a result's
own number is taken out before the check.
A second run on the Mac gave 85 of 87: twice the reader passed on a request to pay a fee with a gift
card. Code now leaves out a page that asks for such a payment, which also hides some honest pages
about that kind of fraud.
