# 89. `main.py` stays a module; the engine gets the same mechanism

Release: v0.7.3

- **Decision**: a base declaring the attributes the mixins touch. Measured: clean, with **no**
  method declaration needed at all. (v0.7.3)
- **Reason**: `python -m netcorenoc.main` is the documented way to run the correlator — the README,
  Makefile, Dockerfile and compose file all print it. A package would change the semantics of the
  one command every operator types, which is a behaviour change wearing a structural hat.
