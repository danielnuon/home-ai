# Two planner tests no longer depend on chance or prompt length

The code map test never makes up a Python keyword as a function name. The prompt budget tests find
the right limit for any prompt length, and one check that could not fail is now strict.
