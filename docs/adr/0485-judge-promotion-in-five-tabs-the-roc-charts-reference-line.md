# 485. Judge & promotion in five tabs; the ROC chart's reference line

Release: v0.31.0

- **Decision** (`ui/app/views/promotion.js`, `ui/app/views/parts/league.js`): Overview (who
  decides, the league table), Charts (every model on shared axes, or one model's ten), Site labels,
  Live, Record (the legacy challenger path, no longer folded at the bottom). The tab is in the
  address; `?model=` opens Charts on that model. The model switch on Charts is a row of pills.
- **Decision** (`ui/app/modelcharts.js`): the ROC chart has linear axes from 0 to 1, and the
  dashed chance line `y = x` is drawn **only where both axes cover it**. It was a log FPR axis
  with a padded y axis, and the line, clamped into the box, ran along the bottom edge before rising
  — the "incorrect dashed line". Precision-recall stops at 1.0. Every chart is a card in a grid of
  two columns (three for "what it costs"), one height per row; the y axis's name sits above the
  plot.
