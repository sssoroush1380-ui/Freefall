"""Turns a trained model into the small files Freefall runs: python training/export.py MODEL_DIR freefall/planner"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import onnx

model, out = Path(sys.argv[1]), Path(sys.argv[2])
with tempfile.TemporaryDirectory() as t:
    short = Path(t) / "model"
    shutil.copytree(model, short)
    c = json.loads((short / "config.json").read_text())
    c["max_position_embeddings"] = 768  # requests are short: no need for tables that reach to 32,768
    c["sliding_window"] = 512
    (short / "config.json").write_text(json.dumps(c))
    subprocess.run([sys.executable, "-m", "onnxruntime_genai.models.builder", "-m", str(short), "-o", f"{t}/onnx", "-p", "int4", "-e", "cpu", "-c", f"{t}/cache",
                    "--extra_options", "int4_accuracy_level=4"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*"):
        old.unlink()
    graph = onnx.load(f"{t}/onnx/model.onnx", load_external_data=False)
    for node in graph.graph.node:  # requests are far shorter than the window, so a sliding memory would only get in the way
        for a in [a for a in node.attribute if a.name in ("local_window_size", "sliding_window_cache")]:
            node.attribute.remove(a)
    onnx.save(graph, f"{t}/onnx/model.onnx")
    for name in ("model.onnx", "model.onnx.data", "tokenizer.json"):
        shutil.copy(f"{t}/onnx/{name}", out / name)
shutil.copy(Path(__file__).with_name("NOTICE.txt"), out / "NOTICE.txt")
print({p.name: round(p.stat().st_size / 1e6, 1) for p in out.iterdir()}, "MB")
