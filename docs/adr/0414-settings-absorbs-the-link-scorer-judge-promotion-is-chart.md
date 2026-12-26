# 414. Settings absorbs the Link scorer; Judge & promotion is chart-first

Release: v0.26.0

- **Settings** has four tabs: **Correlation** (what decides, the shipped model's provenance, site
  models, and the additive formula's editor — the old Link scorer screen, whose address still
  lands there), **Autonomy**, **Search**, **System** (v0.25.0's three classes).
- **Judge & promotion** leads with measurements: the shipped model on generated data (four
  headline quantities beside the formula's with intervals and n; precision–recall against its
  baseline rate; ROC; calibration with Murphy's decomposition; confusion at the threshold; the
  search's history, score × hyperparameter, importance, time × performance and train vs
  validation; one shape per feature; the ablation), then this site's labels (sufficiency, latest
  comparison, latest search), then the live monitor. Every chart names its dataset and n in its
  caption and generated, site and live data never share an axis. The v0.11.0 record is folded
  below, unchanged.
- **Hand-written SVG** (`ui/app/modelcharts.js`), as `charts.js`: geometry in a stretched viewBox,
  every label HTML, `Unmeasured` rather than zero. Mobile first: one column at 390 px.
