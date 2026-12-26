# 484. Learning: Labelling and Corpus as one screen, around a UML diagram

Release: v0.31.0

- **Decision** (`ui/app/views/learning.js`, `ui/app/views/parts/learnuml.js`): one screen where
  there were two. A class diagram says once how a judgement teaches the models — `Alarm` (2..*)
  aggregates into a `Situation`; a judgement yields `Label`s, each a `PositivePair` (confirm) or a
  `NegativePair` (split); labels are kept in the `Corpus`; the `Model` reads the corpus — with this
  appliance's numbers in the attribute compartments. Each class is a button that says what it is
  and opens where to act. Two tabs follow: **To judge** (proposals and groupings in one list, each
  with its action) and **Corpus** (admins: what capture holds, and the three retention tiers).
  `#/labelling` and `#/corpus` still open the screen on their tab.
- **Reason**: neither screen said much on its own; together they answer one question.
