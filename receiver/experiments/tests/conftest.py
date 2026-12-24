import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
T = Path(tempfile.mkdtemp(prefix="sleepradio-experiments-"))
(T / "settings.json").write_text(json.dumps({**json.loads((HERE.parent / "settings.example.json").read_text()),
                                             "background": "http://127.0.0.1:9", "receiver": "http://127.0.0.1:9"}))
(T / "run").mkdir()
os.environ.update(SLEEPRADIO_SETTINGS=str(T / "settings.json"), SLEEPRADIO_DATA=str(T / "data"), SLEEPRADIO_RUN=str(T / "run"))
