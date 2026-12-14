# Site

The code is the same on every installation. What differs (machines, addresses, which way data travels) lives in one local file, `site.yaml`, plus credentials in `.env` next to it. Neither file is ever committed. Implemented in `simsuite-core` (`simsuite.site`).

- Interfaces, data formats and specializations are fixed in the code. The site only chooses between them and fills in addresses.
- A `Node` is a machine. Services hold a node and ask it for a port or a file, they never see an address or a transport.
- A `Transport` is the way to a node: it makes a port reachable from here, reads and writes files there and runs commands there. New ways are new specializations (`direct`, `ssh`).
- A `Site` is the view of one node: itself, its hub (the central node it reports to) and its members (the nodes that report to it).
- Joining is mutual. A compute node enters its hub, the hub enters the compute node. A node only talks to nodes it has entered itself.
- Services are configured by name in `site.yaml` and created through the registry. Every key `node` inside a service config names an entered node and is replaced by it.
- Engine runs on other nodes go through an `Executor` ({doc}`execution`).
- Recipes are the same on every node. Machine-specific values (`device`, model files, scratch paths) live in `Node.settings` and reach recipes through `Site.create` (below).
- Connectors to specific platforms are plugins: separate packages registering through the entry point group `simsuite.plugins`. SimSuite never imports them itself.

| Element | Kind | Task |
|---|---|---|
| `Site` | dataclass | Loads `site.yaml` and `.env`, resolves entered nodes, creates services |
| `Node` | dataclass | Name, address, transport and local settings (e.g. `device`) of one machine |
| `Transport` | abstract, root | Port reachable from here, read and write files and run commands on the node |
| `Direct` | specialization `direct` | Port over the network as is, files on a local path or mount, commands as a local process |
| `Ssh` | specialization `ssh` | One ssh tunnel per target and process, files and commands over ssh, login from the user's ssh config |

Services using the site: `PostgresRepository` and `DirectoryBlobStore` ({doc}`repository`).

## Node settings in configs

Decision: two small rules in one entry point, `Site.create(root, config)`, instead of special cases per class.

1. References. `${node.name}` and `${node.<setting>}` in any string of a config are replaced by the values of this node before `Registered.create`. The resolved value enters `obj.config` and therefore `meta.recipe` and `input_hash`. This is for values that change the result: model files (`model: ${node.models}/dpa4.pt2`), paths, thread counts. A string that is exactly one reference keeps the type of the setting.
2. Local arguments. A class names its arguments that are bound to the machine but do not change the result in `local: ClassVar[tuple[str, ...]]`. `Site.create` fills them from the node when the config leaves them out: a setting of the same name, or the `Node` itself for `node`. They never enter `obj.config`, so they never change `input_hash`. A value given in the config wins, it still stays out of `obj.config`.

```yaml
# site.yaml of compute-1
node: {name: compute-1, settings: {device: cuda, models: /srv/models, scratch: /scratch/simsuite}}
```

```yaml
# recipe, the same on every node
engine: {type: lammps, potential: {type: dpa4, model: "${node.models}/dpa4-nano.pt2"}}
engine: {type: lammps, potential: {type: uma}}                     # device comes from the node
```

```python
site = Site.load()
engine = site.create(Engine, recipe["engine"])                     # potential.model resolved, device and node from compute-1
workdir = site.expand("${node.scratch}/run-1")                     # runtime arguments such as workdir use the same references
```

| Value | Rule | In `input_hash` |
|---|---|---|
| `UMAPotential.device` | local argument, setting `device` | no |
| `LammpsEngine.node` | local argument, the `Node` of the site, its name goes into `meta.run` | no |
| `DPA4Potential.model` | reference, e.g. `${node.models}/dpa4.pt2` | yes, the resolved path |
| `workdir` of `Engine.run` | reference through `Site.expand`, e.g. `${node.scratch}/run-1` | no, it is a runtime argument |

- Without a site everything still works: `Registered.create(config)` uses the defaults of the constructor (`device="cuda"`, `Node()` named `local`), references are only expanded by a site.
- `meta.run` is `<node name>:<workdir>`, `local:<workdir>` without a site. Real host names never enter a cell.
- An unknown reference is a `KeyError` that names the node and its settings.
- Only results-neutral arguments may be local. Anything that can change a result goes through a reference, so the stored recipe names the resolved value.

![Site UML](../uml/site.svg)

Setup: {doc}`../how-to/set-up-a-site`. Keys and functions: {doc}`../reference/site-yaml`.
