# Execution

An `Engine` runs where it is called. An `Executor` runs an engine job on a node of the site, so a hub can dispatch engine runs to its members. Implemented in `simsuite-engine` (`simsuite.engine.executor`, entry point `simsuite.engine.run`).

- An `Engine` runs on the machine where it is called. An `Executor` runs an engine job on a node of the site ({doc}`site`), so a hub can dispatch engine runs to its members.
- A `Job` is the smallest unit that fits the existing code: a cell, a recipe and a job directory. The result is the new cell, exactly what `Engine.run` returns.
- The recipe is plain configuration: `engine` (with its potential) as for `Engine.create` and `protocol` as in a protocol YAML file. Engine and protocol are created from it where the job runs, so a remote run and a local run are built the same way.
- No new data format: the cell crosses the transport as an HDF5 file (`HDF5CellStore`), the recipe as YAML, both through `Node.write` and `Node.read`.
- `local` runs the job in this process, as calling the engine today. `remote` writes the job into its directory on the node, starts the entry point `python -m simsuite.engine.run <job dir>` there through the node's transport and reads the result back. The node uses its own installed `simsuite`.
- `remote` is named after where the job runs, not after the way there: with an `ssh` node it runs on the member, with a `direct` node in a separate process on this machine. Starting a command is part of the transport (`Transport.execute`), like reading and writing files.
- A batch system later is a further specialization of `remote` that only replaces how the command is started (`launch`), staging and collecting stay the same.
- A service gets its executor through `site.service(...)` like the repository. Its key `node` names an entered node, one executor service per member.

## Ownership

The executor lives in `simsuite-engine`:

- A job is an engine run. Creating the engine and the protocol from the recipe needs `Engine` and `Protocol`, and imports only go build → engine → core.
- The entry point runs on the target node, which needs `simsuite-engine` anyway (role compute node).
- `simsuite-core` gets only what is generic: `Transport.execute` and `Node.execute` start a command on a node, `config.dump` writes YAML. Core stays free of engines.
- A hub that dispatches jobs installs `simsuite-engine` too. Its heavy runtime dependencies (lammps, openff, fairchem, deepmd) are imported only when an engine runs, so the hub does not need them.

| Element | Kind | Task |
|---|---|---|
| `Job` | frozen dataclass | Cell, recipe and job directory, runs itself here, files for the transport |
| `Executor` | abstract, root | Runs a job on a node and returns the new cell |
| `LocalExecutor` | specialization `local` | Runs the job in this process |
| `RemoteExecutor` | specialization `remote` | Job files to the node, entry point there, result back |
| `run` | module, entry point | `python -m simsuite.engine.run <job dir>` on the target node |
| `Transport.execute` | core | Runs a command on the node, `direct` here, `ssh` over ssh |

![Executor UML](../uml/executor.svg)

Signatures, job directory and rules: {doc}`../reference/engine`.

## Open

1. Batch system (e.g. Slurm): a specialization of `remote` whose `launch` submits the command and waits for it (`sbatch --wait`), resources from node settings or the executor config.
2. Asynchronous jobs: `submit` and `collect` instead of a blocking `run`, so a hub can run several members at once and survive its own restart.
3. Choosing a member automatically (load, device) instead of one executor service per member.
4. Defaults from node settings for `workdir` (scratch path) and `command`.
5. Copying run data (`<workdir>/run`) back or cleaning it up, today it stays on the node and `meta.run` points to it.
6. The `remote` executor over `ssh` is tested with recorded commands only, not against a real ssh server.
