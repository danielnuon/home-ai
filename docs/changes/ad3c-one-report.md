# Atlas and Brain's pages read one queue report

- `build_mock_backends` takes the path of the queue's report (`BRAIN_QUEUE_EXPORT`) and builds each
  reader once, so Atlas's answers about the build and the Jobs and requests pages can't differ
  (ad3c). A test fails when live Brain would show the sample requests.
