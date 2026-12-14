# site.yaml

Local configuration of one installation. Concept in {doc}`../concepts/site`, setup in {doc}`../how-to/set-up-a-site`.

## Location

`Site.load()` reads, in this order of precedence, the given path, `$SIMSUITE_SITE` or `~/.config/simsuite/site.yaml`. Before that it loads `.env` from the same directory into the environment, without overriding variables already set.

## Keys

| Key | Type | Meaning |
|---|---|---|
| `node` | node | This machine |
| `hub` | node, optional | Central node this machine reports to, omitted on the hub itself |
| `members` | list of nodes | On the hub: the nodes reporting to it |
| `services` | `{name: config}` | Registry configs by service name, every `node` key names an entered node |

A node:

| Key | Default | Meaning |
|---|---|---|
| `name` | `local` | Name used by `node` keys of services and by `meta.run` |
| `address` | `localhost` | Host name or IP, seen from this machine |
| `transport` | `{type: direct}` | `{type: direct}` or `{type: ssh, user: ..., options: [...]}` |
| `settings` | `{}` | Local settings of this node only, e.g. `device`, `models`, `scratch`, referenced as `${node.<setting>}` ({doc}`../concepts/site`) |

## Template

The repository root holds `site.example.yaml` and `.env.example`:

```{literalinclude} ../../site.example.yaml
:language: yaml
```

## Functions

```python
Site.load(path: Path | None = None) -> Site                        # path, $SIMSUITE_SITE or ~/.config/simsuite/site.yaml, loads .env first
Site.find() -> Site | None                                         # site of this installation, None without site.yaml
Site.peer(self, name: str) -> Node                                 # this node, its hub or a member, otherwise KeyError
Site.service(self, name: str, root: type[Registered]) -> Any       # e.g. site.service("repository", CellRepository), same as create
Site.create(self, root: type[Registered], config: dict) -> Any     # references expanded, keys node resolved, local arguments from the node
Site.expand(self, text: str) -> Any                                # "${node.scratch}/run-1" -> "/scratch/simsuite/run-1"
Node.endpoint(self, port: int) -> tuple[str, int]                  # host and port to connect to from here
Node.read(self, path: str) -> bytes
Node.write(self, path: str, data: bytes) -> None                   # complete or not at all, creates directories
Node.execute(self, command: list[str]) -> bytes                    # stdout, CalledProcessError on failure
Transport.endpoint(self, address: str, port: int) -> tuple[str, int]
Transport.read(self, address: str, path: str) -> bytes
Transport.write(self, address: str, path: str, data: bytes) -> None
Transport.execute(self, address: str, command: list[str]) -> bytes
```

## Rules

- No address, host name, user name, path or credential of a real installation in the repository, not in code, tests, examples or docs. Examples use `example.org` and generic names (`compute-1`, `data-1`).
- Credentials only in `.env` or the environment, never in `site.yaml`.
- A service gets its node as a field `node: Node` with the local node as default, so it also works without a site.
- Services connect through `node.endpoint(port)`, access files through `node.read` and `node.write` and run commands through `node.execute`, never through addresses of their own.
- A transport keeps the data format unchanged, it only moves bytes.
- Connectors to specific platforms live in their own package and register through `simsuite.plugins`.
- Recipes never contain values of one machine. They reference node settings with `${node.<setting>}` or leave local arguments to the node.
- Objects that depend on the node are created with `Site.create`, services with `Site.service`.

## Open

1. The `ssh` transport is tested with recorded commands only, not yet against a real ssh server.
