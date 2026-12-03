# devcraft-env (Python SDK)

Python 3.10+ implementation (zero dependencies on Python 3.11+, `tomli` backport on Python 3.10 for TOML files) of the `devcraft` `[env]` local-resource contract validator and two-phase resolver, distributed from `StarryPurple/devcraft`.

## Install

```bash
pip install "devcraft-env @ git+https://github.com/StarryPurple/devcraft.git@<commit-sha>#subdirectory=sdks/python"
```

## CLI Usage

```bash
python3 -m devcraft_env validate-contract --repo-root .
python3 -m devcraft_env doctor --repo-root .
```

## Library Usage

```python
from devcraft_env import Resolver, optional_path, require_path

dataset_dir = require_path("dataset_root")
cache_dir = optional_path("optional_cache")
```
