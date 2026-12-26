from datetime import datetime

import pytest
from pydantic_ai import models

from restaurant_agent.storage import CsvStore

models.ALLOW_MODEL_REQUESTS = False  # offline tests never call a real API

NOW = datetime(2030, 6, 5, 13, 0)  # a Wednesday, open


@pytest.fixture
def store(tmp_path):
    return CsvStore(tmp_path)
