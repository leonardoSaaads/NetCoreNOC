# 526. Settings → System reads as Paperclip's settings: cards of rows, one save bar

Release: v0.31.0

- **Context**: System was four long panels of prose, a three-column table per value and one form
  whose save button sat under the text — correct, and hard to use: the classes were a legend to
  learn, the cost of a value was a paragraph, and nothing said a change was not saved yet.
- **Decision**: the sections keep their order and their address (`?tab=system&section=general|
  retention|guarantees|restart`). Each is built from `views/admin/parts/setrows.js`: a card per
  topic, tagged with its class as a verb (*Yours to set*, *Stricter only*, *Always true*, *Needs a
  restart*), rows of name and one line beside the control, a unit inside the number field, a
  *Default* / *Saved here* badge whose title gives the environment's value, and a sticky save bar
  shown only while something differs (Discard / Save). The precedence table stays, folded. Lowering
  history still opens `Destructive` before anything is saved; the corpus tiers are rows with the
  three drawn on one time axis, and their apply sits in a danger zone with its real preview.
  Guarantees are rows and pills, never inputs (draft §6.1), with each reason behind an info button;
  start-up values are named rows with their variable.
- **Consequences**: one new console module (`setrows.js`, served and pinned); no route or rule
  changed. The widths are set through the style property (CSSOM), which the CSP's `style-src
  'self'` allows.
