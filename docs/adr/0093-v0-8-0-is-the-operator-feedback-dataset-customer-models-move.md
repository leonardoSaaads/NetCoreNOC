# 93. v0.8.0 is the operator-feedback dataset; customer models move down the chain

Release: v0.7.4

- **Decision**: v0.8.0 is the dataset; customer models move behind the framework they plug into —
  v0.16.0 after #184 and #202. (v0.7.4)
- **Reason**: the feedback click is the only source of human labels, and every later step consumes
  it. Nothing downstream can be built — or honestly evaluated — before the labels exist and their
  bias is measured. An unnamed *"later"* is not a decision, and the status quo was the defect.
