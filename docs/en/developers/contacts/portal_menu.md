# Portal: header menu

The header of the student and family portal (issue #1037). It shows the daily entries in the open,
groups the rest by topic, and offers each user only what applies to them and to the child selected
in the header (see [Portal: one child at a time](portal_selected_student.md)).

```
Desktop (≥ 992 px)
[logo] Home  Attendance ▾  Grades  Communications  Paperwork ▾  Erasmus+     [🎓 Child ▾] [User ▾]

Mobile (< 992 px)
[logo]                                                                 [🎓 Child ▾] [👤 ▾] [☰]
```

| Piece | Role |
|---|---|
| `PORTAL_MENU` (`models/contacts/portal.py`) | Every entry in display order: its key, URL, the extra paths that mark it active, and its group (`None` = in the open). |
| `res.partner._ems_portal_menu_keys()` | The keys of the entries this portal user may see, for the child selected now. The one place that decides it: the header, the home cards and the header's `t-cache` key all read it. |
| `res.partner._ems_portal_menu(path)` | The header's menu, built from those keys: a list of links and groups, with the labels translated and the entry for `path` marked active. |
| `views/portal/portal_header.xml` | `ems_portal_custom_header_menu`: the desktop menu, the child selector and the mobile ☰ menu. `ems_portal_user_dropdown_profile`: Profile in the user menu. |
| `views/portal/portal_main.xml` | The home cards, each shown when its key is in `_ems_portal_menu_keys()`. |

## Which entries each user sees

| Entry | Group | Visible when |
|---|---|---|
| Home, Grades, Communications | none | always |
| Schedule | Attendance | always |
| Student walkouts | Attendance | `_ems_walkout_portal_visible()` |
| Enrollment and authorizations, Documentation | Paperwork | the user may act for the selected child (`not _ems_portal_is_view_only()`) |
| Convalidations | Paperwork | `_ems_convalidation_portal_visible()` |
| Certificates | Paperwork | `_ems_certificate_portal_visible()` |
| Erasmus+ | none | `_ems_erasmus_portal_visible()` |
| Profile | user menu | every portal (share) user; it replaces the native "My Account" link, which led to the home page like Home does |

A former student's account (`_ems_is_former_only()`) has a single entry, Grades, which opens
[its own page](former_student_access.md), and no profile.

Every rule reads the selected child (`get_portal_student()`/`get_portal_students()`), so switching
child changes the menu.

## How the menu is built

```mermaid
flowchart TD
    A[_ems_portal_menu path] --> B[_ems_portal_menu_keys]
    B --> C{Entry's group}
    C -- none --> D[Link in the open]
    C -- Attendance / Paperwork --> E{Visible entries in the group}
    E -- none --> F[The group is left out]
    E -- one --> G[That entry, as a plain link where the group would be]
    E -- two or more --> H[Dropdown with the group's label]
    D & G & H --> I[active = path starts with the entry's URL or one of its extra paths; a group is active when one of its entries is]
```

Attendance is the one group that keeps its own name with a single entry: without walkouts (most
students) it is a link called Attendance that opens the schedule, like its home card.

A group takes the place of its first entry in `PORTAL_MENU`, so the order never changes between
users. Home is active only on `/my` and `/my/home`; Enrollment and authorizations is active on the
native quotation and order pages too (`/my/quotes`, `/my/orders`).

The active entry is decided on the server: the request path is already part of the `t-cache` key,
so each page gets its own cached header.

## Desktop and mobile

The same `_ems_portal_menu()` result is rendered twice, in the same cached block:

- **Desktop (`d-lg-flex`):** a horizontal list; groups are Bootstrap dropdowns. The toggles carry
  `data-ems-menu="<group key>"` for tours.
- **Mobile (`d-lg-none`):** a ☰ dropdown at the right of the header (`.ems-portal-menu-mobile`),
  with each group's label as a `dropdown-header` above its entries.

The child selector (`.ems-portal-student-selector`, only with two or more children) and the user
menu sit at the right at every width; below 992 px the user menu shows an icon instead of the name,
and the selector truncates long names.

A ☰ dropdown, not an offcanvas: the native portal navbar is `navbar-expand`, and Bootstrap renders an
offcanvas inside such a navbar inline at every width.

Not `website.menu`: EMS does not install `website`, and every entry depends on the user and the
selected child, which a stored menu tree cannot express.

## The cache key

The header lives in the native `t-cache` block of `portal.frontend_layout`. Its key is extended with
the user, the selected child, the request path, every child the family may see (the selector) and
`_ems_portal_menu_keys()` (the entries): what the menu shows changes without any write when a child
turns 18 or a call is published, so none of it can be left to the cache. The language is part of
every QWeb cache key already.

## Tests

- `tests/test_portal_menu.py`, `TestPortalMenu`: the keys per user (minor, family of a minor, family
  of an adult who shares, adult student), the grouping rule (a group with one entry becomes a link,
  an empty group disappears, Attendance keeps its name), the active entry, every entry opening exactly when it is shown (each
  page refuses on its own whoever it is hidden from), and the rendered header (no Profile in the
  menu, Profile in the user menu, the same entries in the desktop and mobile menus, the cached
  header following the selected child).
- `tests/test_portal_menu_tour.py`: a family switches from a minor to an adult child and Paperwork
  follows (a dropdown, then a single link), then opens Profile from the user menu; the same family on
  a phone (`browser_size`) uses the ☰ menu.
- `ems_student_walkout_portal_ratify` (`tests/test_student_walkout_tour.py`): the Attendance group,
  marked active on the walkouts page, holds the walkouts and the schedule.
- `TestPortalViewOnlyTour` (a minor on his own account, a family looking at its adult child): no
  selector, no group, Convalidations as a plain link, marked active on its page.
- `tests/test_portal_view_only.py` keeps checking that the cached header never leaks one user's
  menu to another.
