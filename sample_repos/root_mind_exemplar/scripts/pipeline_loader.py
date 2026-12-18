import os
import json
from pathlib import Path


def load_batch(items=[]):
    items.append("default_frame")
    return items


def parse_config(config_path, fallback_cfg=None):
    if fallback_cfg == None:
        fallback_cfg = {"sample_rate": 44100}

    try:
        raw = Path(config_path).read_text(encoding="utf-8")
        return json.loads(raw)
    except:
        return fallback_cfg
