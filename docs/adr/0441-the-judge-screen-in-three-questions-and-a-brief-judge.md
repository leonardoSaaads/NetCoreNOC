# 441. The Judge screen in three questions, and a brief judge for the Overview

Release: v0.29.0

- **Context**: *Who decides* was two paragraphs; *Learning and comparison* numbered every title,
  captioned every chart at length, and drew on linear axes curves that only differ on a log one
  (every ROC hugs the corner; search losses and training seconds span decades).
- **Decision**: *Who decides* is the champion, its score and five icons with a line each. The
  comparison is grouped — how good, how honest, what it costs — with short titles, the legend once,
  a log false-positive axis on ROC, log axes for search loss, training time and scoring cost, and a
  score axis that starts above zero and says where. `GET /api/judge?brief=true` serves the Overview
  who decides, each member's ROC thinned to 40 points and the live shadow: a few KiB against ~240.
