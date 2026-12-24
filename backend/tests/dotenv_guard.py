"""Before importing server, verify python-dotenv honors the opt-out without opening a file."""
import io
import os

import dotenv


def disable_dotenv():
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    marker = "WRITEWISE_DOTENV_PROBE"
    os.environ.pop(marker, None)
    try:
        loaded = dotenv.load_dotenv(stream=io.StringIO(f"{marker}=synthetic\n"), override=True)
        if loaded is not False or marker in os.environ:
            raise RuntimeError("Refusing to import the backend. This python-dotenv must honor PYTHON_DOTENV_DISABLED.")
    finally:
        os.environ.pop(marker, None)
