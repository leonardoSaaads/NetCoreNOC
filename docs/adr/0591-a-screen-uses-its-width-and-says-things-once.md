# 591. A screen uses its width and says things once

Release: v0.34.0

- **Context**: many forms and settings kept to a fixed width on the left and left the rest of a wide window empty; a
  customer's page opened with its name twice, a paragraph and two rows of navigation; a long e-mail broke a contact's card.
- **Decision**: the container decides, not a cap. Fields and cards sit in as many columns as fit
  (`@container`, `auto-fit`), and only running text keeps a measure of about 70 characters.
- **A record is headed by itself**: on a case, a customer or an agent, the screen's own heading is kept for screen
  readers and not drawn above the record's.
- **A customer's parts are one row of tiles**, both the summary and the navigation: each with its mark, its name and
  what it holds now. *Access*, *Communications* and *Routines* are drawn in colour, being what the NOC works by.
- **A contact is a card**: who, then one line for each way to reach them, whole however long, with a button that
  copies it. A plugin is a card too, and email is the first card of Communications.
- **Every capability has words**: twenty had reached the server with none and fell under *Other*. A test compares the
  grid with the server's table.
- **An address that names nothing says so**: an old link to a case, a customer, an agent, a circuit or a broker opens
  one line and the button to its list; one to a situation says it is not here, above the list.
- **Measured**: 63 addresses at 1 440 px in light and at 390 px in dark: the work area is filled on all of them and
  none scrolls sideways (eight did, at 390 px). The API reference fell from 13 160 to 1 884 px, folded by group.
- **Trade-off**: a wide window shows two or three columns where a reader used to go straight down; the order of the
  fields, and of the Tab key, is still the order of the document.
