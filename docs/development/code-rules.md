# Code rules

The binding rules for humans and agents are in `CLAUDE.md` in the repository root. In short:

- Implement and change only what was asked for. No unrequested features, refactorings or changes elsewhere. Ask when unclear, propose before implementing.
- No ad-hoc solutions: analyse structure, application focus and extensibility first.
- Reusable object oriented code. "N-1 lines of code": reduce written code to the minimum, function over form.
- Abstract classes define the requirements of each block, specializations are instantiated. Tools are exchangeable and extensible ({doc}`../concepts/registry`).
- No fixed entanglement of two functions: classes are connected through connecting functions.
- Fixed interfaces, file formats and connections ({doc}`../concepts/cell`, {doc}`../concepts/units`).
- Every function is documented by its signature: every argument with type, the return type always.

  ```python
  def example(i: int, s: str) -> str: ...
  ```

- Nothing that identifies a real installation (host names, addresses, users, paths, platform names, credentials) in code, tests, examples or docs. Use `example.org` and generic names such as `compute-1` and `data-1` ({doc}`../reference/site-yaml`).
- One commit per feature, the message is a short description in one or two lines.
- Power users are the audience, the terminal is the primary interface.
