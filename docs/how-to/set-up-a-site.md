# Set up a site

Give one installation its nodes, transports and services. Concept: {doc}`../concepts/site`, keys: {doc}`../reference/site-yaml`.

1. Install the sub-packages of the node's role ({doc}`../getting-started/installation`).
2. Copy the templates out of the checkout:

   ```bash
   mkdir -p ~/.config/simsuite
   cp site.example.yaml ~/.config/simsuite/site.yaml
   cp .env.example ~/.config/simsuite/.env
   ```

3. In `site.yaml`, enter this node under `node`, its hub under `hub` (omit on the hub itself) and the services. Every `node` key of a service names an entered node.

   ```yaml
   node: {name: compute-1, settings: {device: cuda}}
   hub: {name: data-1, address: data.example.org, transport: {type: ssh, user: simsuite}}
   services:
     repository:
       type: postgres
       node: data-1
       dsn: "dbname=simsuite user=simsuite"
       schema: simsuite
       tables: {cells: cells, blobs: blobs}
       blobs: {type: directory, node: data-1, path: /srv/simsuite/blobs}
   ```

4. Put credentials into `.env` (e.g. `PGPASSWORD=...`), never into `site.yaml`.
5. On the hub, add the new node to `members`. Joining is mutual.
6. Check:

   ```python
   from simsuite.site import Site
   from simsuite.repository import CellRepository
   repo = Site.load().service("repository", CellRepository)
   repo.query([])
   ```

Access itself (ssh keys, database roles and tables, firewall) is set up by the operator of each machine, the site only names it. Table layout: {doc}`../reference/repository`. Another location than `~/.config/simsuite/site.yaml` is set with `SIMSUITE_SITE`.
