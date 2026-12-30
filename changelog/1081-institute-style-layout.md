# Fixes

## Lists readable and resizable again with the institute style:
- The style sheet of 18.0.0.60.0 overrode the column widths Odoo works out, so one long text pushed the other columns out of the screen and no column could be resized. Odoo lays them out again.
- Long texts wrap up to three lines, with the whole text on hover, and neither a group's name, a person's name beside the photo nor a badge is cut.
- The "Code" and "Acronym" columns take their width from the view, so they can be resized too, and lists whose buttons carry text no longer spill over the right edge. Two icon buttons in one column stay side by side.
- Headers of the academic history no longer break in the middle of a word, the grade claims' date shows without the time, and the enrollment number fits on one line.

## Contact form of providers, families and companies:
- A rule meant for the student's authorizations squeezed their labels, phone and email. They now have the same cards as the student's file.
- "Address" is translated into Catalan on a company's form.

## More compact cards:
- Teachers' and support staff's cards lose their empty lower half.
- Cards without a photo (invoices, enrollments, departments...) are as tall as their content, instead of as tall as a student's card.

# Internal changes

## Tour for the screens' layout:
- `ems_screen_layout` checks a list with a very long text and a provider's form with the style on; `ems_screen_layout_cards` and `ems_screen_layout_plain_cards` check the cards.

## Manual screenshots:
- The screenshots of the lists and forms that change were taken again.
