"""Weather.to_record / from_record: the world clock kept in a journey's save."""

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = REPO_ROOT / "Code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from Weather import Weather  # noqa: E402


def test_clock_and_weather_come_back_as_they_were():
    weather = Weather("snowy_cold")
    weather.update(3.0)
    weather.force_weather("snow", 2, duration_s=12.5)
    record = json.loads(json.dumps(weather.to_record()))
    again = Weather.from_record(record, "snowy_cold")
    assert again.to_record() == weather.to_record()
    assert (again.current_time, again.weather_type, again.weather_intensity) == (weather.current_time, "snow", 2)
