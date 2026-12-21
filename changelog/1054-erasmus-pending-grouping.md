# Fixes:

## Erasmus+ "Pending" scrolls on a computer (issue #1054):

- With a long queue ("See more"), the page grew past the window and there was no way down on a computer: Odoo hides the overflow of every screen but its `.o_content`. The content is now inside one, so it scrolls with its bar as every other Odoo screen; a phone scrolled already.
- `ems_erasmus_pending_scroll` tour: 30 tasks, and the last row is reached by scrolling the page.

# Related with

- Closes #1054
