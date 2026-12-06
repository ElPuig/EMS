# Fixes

## Time-dependent tests no longer fail on a public holiday (issue #941):

Tests that move the clock to the next school day could land on a public holiday of the centre's calendar and fail because nothing is expected on such a day. The helper now removes the holidays around that day inside the test's own transaction.
