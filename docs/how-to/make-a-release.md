# Make a release

All sub-packages share one version, a release is a git tag `vX.Y.Z` on `main` ({doc}`../concepts/packaging`).

1. Raise `version` and all `simsuite-*==` pins in every `packages/*/pyproject.toml` to the new version.
2. Run the tests, including `packages/core/tests/test_versions.py`, which checks equal versions and matching pins:

   ```bash
   pytest
   sphinx-build -W docs docs/_build
   ```

3. Commit on `main` and tag:

   ```bash
   git commit -am "Release X.Y.Z"
   git tag vX.Y.Z
   git push origin main vX.Y.Z
   ```

4. Nodes update with `git checkout vX.Y.Z` and reinstall their role ({doc}`../getting-started/installation`).

Never publish `simsuite-*` on PyPI.
