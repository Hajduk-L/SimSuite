# UML

Before implementation every block gets a UML class diagram holding its requirements and features. `overview` aggregates them into one diagram of the whole suite.

- Sources `docs/uml/<block>.puml`, rendered SVGs `docs/uml/<block>.svg`, both committed and embedded in the concept pages.
- Render all with `docs/render.sh`: pinned PlantUML version with checksum, ELK layout (orthogonal lines), needs Java.

| Diagram | Page |
|---|---|
| `overview` | {doc}`../concepts/architecture` |
| `cell` | {doc}`../concepts/cell` |
| `registry` | {doc}`../concepts/registry` |
| `site` | {doc}`../concepts/site` |
| `repository` | {doc}`../concepts/repository` |
| `packrewire` | {doc}`../concepts/pack-and-rewire` |
| `engine` | {doc}`../concepts/engine` |
| `executor` | {doc}`../concepts/execution` |

## Notation

- Areas for core, edges (persistence, tools) and external libraries. Notes are a section inside their class, never free notes.
- Colours: yellow = dataclass or builder, blue = abstract class or interface, green = specialization, white = utility module, grey = port of another block, red = external library.
- Symbols: D = dataclass, B = builder, I = interface, A = abstract, C = specialization, U = utility, L = library.
- `/` marks a derived attribute, `✔` an implemented class, underlined is a class attribute or class method.
- Multiplicities: `1` required, `0..1` optional, `1..*` at least one.
