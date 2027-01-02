# Internal changes

## Public holiday tests on a day that is already a holiday:
- The public holiday tour, and the test of the absence detection job with a holiday entered in advance, failed when the database already had a public holiday on the day they use (e.g. during the Christmas break): two public holidays cannot overlap. Both now free that day first, inside their own rolled-back transaction, with `make_working_day`.
- The second one is one of the failures listed in #1077, with exactly the same cause; the rest of that issue is untouched.
