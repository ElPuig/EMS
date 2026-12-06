# Fixes

## ESO "Tecnologia i Digitalització" curriculum attached to its study (issue #893):

The ESO study listed another curriculum twice and never the one for "Tecnologia i Digitalització", so it showed in no study's attached files. The duplicated entry now points to it.

# Internal changes

## Test that every official curriculum belongs to a study:

A new test fails when a curriculum shipped with the module is listed by no study, so a typo like this one cannot go unnoticed again.
