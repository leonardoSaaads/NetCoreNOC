# 67. The timeline filters on element identity, not on a rendered display string

Release: v0.7.1

- **Decision**: filter on the identity column. (v0.7.1, F35)
- **Reason**: **a display string must never be an authorization key.** Enforcing label uniqueness
  treats a symptom an operator can be talked out of, and the decision would still be keyed on a
  mutable string. One extra column in a query whose result the UI already renders identically is #66
  applied to the second path.
