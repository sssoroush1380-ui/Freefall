"""Keeps only the word pieces of the languages Freefall is for: python training/shrink_vocabulary.py MODEL_DIR OUT_DIR [SIZE]"""
import json
import shutil
import sys
import unicodedata
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM

source, out, size = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 64000
out.mkdir(parents=True, exist_ok=True)
t = json.loads((source / "tokenizer.json").read_text("utf-8"))
vocab, merges = t["model"]["vocab"], [m if isinstance(m, list) else m.split(" ") for m in t["model"]["merges"]]
special = {a["content"] for a in t["added_tokens"]}


def ours(ch: str) -> bool:
    if ch == "\u2581" or ord(ch) < 0x250 or ch in "\u200c\u200d":
        return True
    name = unicodedata.name(ch, "")
    return name.startswith(("ARABIC", "EXTENDED ARABIC")) or (0x2010 <= ord(ch) <= 0x203A) or ch in "€™°"


wanted_special = {"<pad>", "<eos>", "<bos>", "<unk>", "<start_of_turn>", "<end_of_turn>"}
keep = {w for w in vocab if w in wanted_special or (w.startswith("<0x") and w.endswith(">") and len(w) == 6)}
keep |= {w for w in vocab if len(w) == 1 and ours(w)}
new_merges = []
for a, b in merges:  # in order of usefulness; the parts of a piece always come before the piece
    if len(keep) >= size:
        break
    if a in keep and b in keep and a + b in vocab and a + b not in special and len(a + b) < 24:
        keep.add(a + b)
        new_merges.append([a, b])
old = sorted(keep, key=vocab.get)
new = {w: i for i, w in enumerate(old)}
t["model"]["vocab"], t["model"]["merges"] = new, new_merges
t["added_tokens"] = [{**a, "id": new[a["content"]]} for a in t["added_tokens"] if a["content"] in new]
t["post_processor"] = None
(out / "tokenizer.json").write_text(json.dumps(t, ensure_ascii=False), "utf-8")
model = AutoModelForCausalLM.from_pretrained(source, dtype=torch.float32)
rows = torch.tensor([vocab[w] for w in old])
table = torch.nn.Embedding(len(old), model.config.hidden_size)
table.weight.data = model.get_input_embeddings().weight.data[rows].clone()
model.set_input_embeddings(table)
model.config.vocab_size = len(old)
model.lm_head = torch.nn.Linear(model.config.hidden_size, len(old), bias=False)
model.lm_head.weight = table.weight
model.model.embed_tokens.weight = table.weight
for c in (model.config, model.generation_config):
    c.bos_token_id, c.eos_token_id, c.pad_token_id = new["<bos>"], new["<eos>"], new["<pad>"]
model.save_pretrained(out)
c = json.loads((source / "tokenizer_config.json").read_text("utf-8"))
(out / "tokenizer_config.json").write_text(json.dumps({"tokenizer_class": "PreTrainedTokenizerFast", "eos_token": "<eos>", "bos_token": "<bos>", "pad_token": "<pad>",
                                                       "unk_token": "<unk>", "add_bos_token": False, "clean_up_tokenization_spaces": False}), "utf-8")
print(len(old), "pieces kept of", len(vocab))
