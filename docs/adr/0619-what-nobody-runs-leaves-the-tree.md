# 619. What nobody runs leaves the tree

Release: v0.35.0

- **Context**: rounds of work left files behind. An MQTT server nobody asked for (`examples/`), three laboratories run
  once by hand (`tests/lab/`), a simulated network and its ten-increment loop whose verdict v0.14.0 recorded
  (`eval/simulation/`), a census of the corpus, a SQLite fixture whose test had gone, styles and exports no screen used.
  Whoever opens the project reads them to learn that they serve nothing.
- **Decision**: a file stays when the product, a gate, the CI or a guide people follow uses it. What a round builds to
  try something stays out of the repository; what it learnt goes in a decision or a test.
- **Kept**: the guards those files carried. No module on the promotion path may name a scenario's answer
  (`tests/evaluation/test_promotion_path.py`), and two customers' plugin servers still cannot reach each other in the
  CI's cluster, with a stand-in that only listens.
- **Where it is**: everything removed is at `29823cd`.
- **Replaces** the example of #583: [`plugins.md`](../plugins.md) says what such a server needs and gives its Compose file.
