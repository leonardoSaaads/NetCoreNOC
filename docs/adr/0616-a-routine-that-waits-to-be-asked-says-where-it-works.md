# 616. A routine that waits to be asked says where it works

Release: v0.34.1

- **Context**: a dark fibre was cut in the laboratory and an agent took the case. The customer's instructions said to
  run the OTDR first, and the agent did. The commands went to a router, on the port whose link had gone down with the
  fibre. A `match` meant two things at once: which alarm a routine works on (#600), and that it runs by itself (#533).
  To have it wait for the agent, its interface had to be taken away, and it worked on the probable root.
- **Decision: they are two things.** `match` says which cases a routine is for and the alarm it works on. `on_demand`
  says it waits to be asked. A routine with no `match` waits, as before, and every stored routine keeps its meaning.
- **The form asks it in words**: *By itself, on the cases it is for* or *When asked*.
- **Where, before anything is sent.** The routines that apply to a case come with the element and the interface each
  would work on. The case says it above *Run*, and an agent reads it in the same answer.
- **Trade-off**: a routine with no `match` still works on the probable root. In a case of several devices, that is a
  choice its author made by not saying; now it is shown.
