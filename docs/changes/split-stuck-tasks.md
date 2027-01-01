# The factory can split a task that failed for good

When a task of a request fails for good, the planner can split its part into two smaller ones, and
the work goes on from there. At most two splits for each planned part; then the request waits for
the Owner, as today. Off until the file `split.enabled` is in the queue folder.
