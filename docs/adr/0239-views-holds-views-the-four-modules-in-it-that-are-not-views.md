# 239. `views/` holds views; the four modules in it that are not views move to `views/parts/`

Release: v0.15.3

- **Decision**: move `facts.js`, `retention.js`, `model.js` and `verdict.js` into
  `ui/app/views/parts/`. **Nothing else moves.** The other fifteen modules under `ui/app/` stay one
  level deep.
- **Reason**: derived from the import graph, not from a preference for folders. `registry.js`
  imports seventeen modules from `views/` and the directory holds twenty-one; the other four are
  imported by *sibling views* (`settings.js` takes `facts` and `retention`, `scorer.js` takes
  `model`, `promotion.js` takes `verdict`) and are components, not screens. That is the one thing
  the directory currently says that is false.
- **Measured**: in-degree over the whole console. The fifteen top-level modules already separate
  cleanly by it — `dom` 27, `widgets` 23, `format` 21, `api` 19, `session` 14 are the foundation;
  `destructive` 8, `store` 6, `parameters` 4 the next tier; `shell`, `sidebar`, `login`,
  `registry`, `router`, `theme`, `vendor` are the frame at 1–3 — and **a directory per tier would
  move 15 files, rename 15 static routes and rewrite 37 import statements to encode a fact the
  graph already states.** Rejected on that measurement (VII, "do not distribute files into pretty
  folders").
