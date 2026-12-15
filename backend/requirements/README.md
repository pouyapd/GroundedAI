# Pinned dependency locks

Generated with `uv pip compile --universal` from `backend/pyproject.toml`, so each file
works on Linux, macOS and Windows (platform differences are expressed as markers).

| File | Contents | Used by |
|---|---|---|
| `prod.txt` | runtime + PostgreSQL driver | Docker image (default) |
| `dev.txt` | runtime + PostgreSQL + test/lint tools | CI, local development |
| `ml.txt` | runtime + PostgreSQL + sentence-transformers/transformers with **CPU-only** PyTorch | Docker image with `INSTALL_ML=true`, optional local ML setup |

`ml.txt` needs the PyTorch CPU index:

```bash
pip install --no-deps --extra-index-url https://download.pytorch.org/whl/cpu -r backend/requirements/ml.txt
```

## Regenerating after changing `pyproject.toml`

```bash
pip install uv
lock="--universal --python-version 3.12 --no-header --override backend/requirements/overrides.txt"
uv pip compile backend/pyproject.toml --extra postgres $lock -o backend/requirements/prod.txt
uv pip compile backend/pyproject.toml --extra postgres --extra dev $lock -o backend/requirements/dev.txt
uv pip compile backend/pyproject.toml --extra postgres --extra ml --torch-backend cpu $lock -o backend/requirements/ml.txt
```

The locks are complete and are installed with `--no-deps`, so pip installs exactly what is
listed. `overrides.txt` leaves out `orjson`: only `langsmith` asks for it, 3.13.0 has advisories
without a fixed release, and `langsmith` uses Python's `json` module when it is missing.

Then run the full test suite before committing the new locks.
