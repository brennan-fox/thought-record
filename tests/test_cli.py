import re

import thought_record
from thought_record.cli import app


def test_app_imports_and_version() -> None:
    assert app is not None
    assert re.fullmatch(r"\d+\.\d+\.\d+", thought_record.__version__)
