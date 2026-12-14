# Write a plugin

A plugin is a separate package that adds specializations (a backend, a connector to a platform, a potential) without touching SimSuite. SimSuite never imports it by name: `Registered.available()` and `create()` load every module of the entry point group `simsuite.plugins` once (`load_plugins`).

```text
simsuite-myplugin/
├── pyproject.toml
└── src/simsuite_myplugin/__init__.py
```

```toml
[project]
name = "simsuite-myplugin"
version = "0.1.0"
dependencies = ["simsuite-core==X.Y.Z", "simsuite-repository==X.Y.Z"]

[project.entry-points."simsuite.plugins"]
myplugin = "simsuite_myplugin"
```

```python
# src/simsuite_myplugin/__init__.py
from dataclasses import dataclass, field

from simsuite.repository import BlobStore
from simsuite.site import Node


@dataclass
class MyBlobStore(BlobStore, name="myblobs"):
    path: str
    node: Node = field(default_factory=Node)

    def upload(self, data: bytes, key: str) -> str: ...
    def download(self, file_id: str) -> bytes: ...
```

```yaml
blobs: {type: myblobs, node: data-1, path: /srv/blobs}
```

Rules:

- Use a package name of your own (here `simsuite_myplugin`), never a module inside the `simsuite` namespace.
- Pin the SimSuite sub-packages to the release you build against.
- Platform specific values (addresses, project IDs, credentials) go into `site.yaml` and `.env`, never into the plugin code.
- Reach other machines only through the `Node` of the service, never through addresses of your own.
