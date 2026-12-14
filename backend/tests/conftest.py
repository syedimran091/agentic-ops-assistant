import os
import tempfile
from datetime import date

_tmp = tempfile.mkdtemp()
os.environ.update(
    LLM_PROVIDER="fake",
    EMBED_PROVIDER="hash",
    VECTOR_STORE="qdrant",
    DB_PATH=os.path.join(_tmp, "ops.db"),
)

import pytest  # noqa: E402

from app import store  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_store():
    if os.path.exists(os.environ["DB_PATH"]):
        os.remove(os.environ["DB_PATH"])
    store.seed(date.today())
    yield
