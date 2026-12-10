# Pinned dependency locks

Generated with `uv pip compile --universal` from `backend/pyproject.toml`, so each file
works on Linux, macOS and Windows (platform differences are expressed as markers).

| File | Contents | Used by |
|---|---|---|
| `prod.txt` | runtime, OCR and the PostgreSQL driver | Docker image (default) |
| `dev.txt` | the same + test and lint tools | CI, local development |
| `ml.txt` | the same + sentence-transformers/transformers with **CPU-only** PyTorch | Docker image with `INSTALL_ML=true`, optional local ML setup |

`ml.txt` needs the PyTorch CPU index:

```bash
pip install --no-deps --extra-index-url https://download.pytorch.org/whl/cpu -r backend/requirements/ml.txt
```

## Regenerating after changing `pyproject.toml`

```bash
pip install uv
lock="--universal --python-version 3.12 --no-header --override backend/requirements/overrides.txt"
uv pip compile backend/pyproject.toml --extra postgres --extra ocr $lock -o backend/requirements/prod.txt
uv pip compile backend/pyproject.toml --extra postgres --extra ocr --extra dev $lock -o backend/requirements/dev.txt
uv pip compile backend/pyproject.toml --extra postgres --extra ocr --extra ml $lock --torch-backend cpu -o backend/requirements/ml.txt
```

The locks are complete, so they are installed with `--no-deps`: pip then installs exactly what
is listed. This matters for OCR: `rapidocr` asks for `opencv-python`, which needs X11 libraries
that a server does not have; the locks contain `opencv-python-headless` instead
(`overrides.txt`).

Then run the full test suite before committing the new locks.
