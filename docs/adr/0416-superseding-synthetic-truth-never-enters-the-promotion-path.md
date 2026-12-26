# 416. Superseding "synthetic truth never enters the promotion path"

Release: v0.26.0

- **The position**: PREREGISTRATION-0.10.0 and #332 kept generated labels away from anything that
  could change what decides, because the only thing that could was the promotion gate over
  operator labels.
- **Why it ends**: the shipped model is trained on generated truth by design; that is the only way
  a model can act on day 0. The boundary moves to where it still protects something: **generated
  truth never enters a site judgement**. A site model is judged on this site's labels only; the
  generated benchmark is used for one thing — do no harm — and is labelled as generated wherever
  it appears.
- **Still enforced**: the lab cannot carry truth (#329), nothing under `src/` imports the lab or
  the generator (#332's AST guard, extended to `eval/synth`), and the console never puts generated
  and site numbers on one axis (#414).
