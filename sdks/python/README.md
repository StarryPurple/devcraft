# better-env (Python SDK)

Zero-dependency Python 3.11+ implementation of the `better-env` local-resource contract validator and two-phase resolver, distributed from `StarryPurple/better-harness`.

## Install

```bash
pip install "better-env @ git+https://github.com/StarryPurple/better-harness.git@<commit-sha>#subdirectory=sdks/python"
```

## CLI Usage

```bash
python3 -m better_env validate-contract --repo-root .
python3 -m better_env doctor --repo-root .
```

## Library Usage

```python
from better_env import Resolver, optional_path, require_path

dataset_dir = require_path("dataset_root")
cache_dir = optional_path("optional_cache")
```
