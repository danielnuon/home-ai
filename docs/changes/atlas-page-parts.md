# Parts for the Atlas pages, and a test for the review checkout

- `web/src/pages/atlas/`: the words for a note's lines (`lineWords.ts`), the time of a change
  (`changeTime.ts`) and the styles (`atlas.css`) that "Atlas suggests" and "What Atlas did" will
  use. No page shows them yet.
- `test_df1rt2_checkout_env.py` checks which settings git gets when a review commit is checked out,
  and that the folder for it is made under the queue's own tasks.
