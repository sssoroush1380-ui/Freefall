"""Fine-tunes a small language model as Freefall's planner, on the processor.
python training/train.py MODEL_DIR DATA.jsonl OUT_DIR --minutes 100 --lr 2e-4"""
from __future__ import annotations

import argparse
import ctypes
import json
import math
import random
import sys
import time
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

sys.path.insert(0, str(Path(__file__).parent))
import exam  # noqa: E402


trim = ctypes.CDLL("libc.so.6").malloc_trim  # give memory back to the system


def prompt(e: dict) -> str:
    return f"{e['front']} | {e['title'][:40]} | {e['said']}\n"


def plans(model, tok, items: list[dict], size: int = 38) -> list[str]:
    model.eval()
    out = [""] * len(items)
    order = sorted(range(len(items)), key=lambda i: len(prompt(items[i])))
    tok.padding_side = "left"
    with torch.no_grad(), torch.autocast("cpu", torch.bfloat16):
        for k in range(0, len(order), size):
            part = order[k:k + size]
            x = tok([prompt(items[i]) for i in part], return_tensors="pt", padding=True, add_special_tokens=False)
            y = model.generate(**x, max_new_tokens=90, do_sample=False, pad_token_id=tok.pad_token_id, eos_token_id=tok.eos_token_id)
            for i, t in zip(part, y[:, x.input_ids.shape[1]:]):
                out[i] = tok.decode(t, skip_special_tokens=True).strip()
    model.train()
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("model"), p.add_argument("data"), p.add_argument("out")
    p.add_argument("--minutes", type=float, default=100)
    p.add_argument("--lr", type=float, default=2e-4)
    p.add_argument("--batch", type=int, default=48)
    p.add_argument("--steps", type=int, default=0, help="length of the learning-rate schedule; 0: one pass over the data")
    a = p.parse_args()
    torch.manual_seed(0)
    random.seed(0)
    tok = AutoTokenizer.from_pretrained(a.model)
    tok.pad_token = tok.pad_token or tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.float32, attn_implementation="sdpa")
    model.config.use_cache = True
    model.get_input_embeddings().weight.requires_grad_(False)  # the vocabulary stays as it is: less to learn, faster
    train = [p for p in model.parameters() if p.requires_grad]
    print(f"{sum(p.numel() for p in model.parameters()) / 1e6:.0f}M parameters, training {sum(p.numel() for p in train) / 1e6:.0f}M", flush=True)
    rows = [json.loads(line) for line in open(a.data, encoding="utf-8")]
    held, rows = rows[:300], rows[300:]
    encode = lambda t: tok(t, add_special_tokens=False).input_ids
    data = [(encode(prompt(e)), encode(e["plan"]) + [tok.eos_token_id]) for e in rows]
    steps = a.steps or len(data) // a.batch
    decay = [p for p in train if p.dim() > 1]
    opt = torch.optim.AdamW([{"params": decay, "weight_decay": 0.01}, {"params": [p for p in train if p.dim() <= 1], "weight_decay": 0}],
                            lr=a.lr, betas=(0.9, 0.98), fused=True)
    questions, start, best, step, mean = exam.load(), time.time(), -1.0, 0, 0.0
    model.train()

    def batches():
        while True:
            random.shuffle(data)
            for k in range(0, len(data) - a.batch * 20, a.batch * 20):  # similar lengths together
                chunk = sorted(data[k:k + a.batch * 20], key=lambda d: len(d[0]) + len(d[1]))
                groups = [chunk[i:i + a.batch] for i in range(0, len(chunk), a.batch)]
                random.shuffle(groups)
                yield from groups

    def check() -> None:
        nonlocal best
        t = time.time()
        score = exam.report(plans(model, tok, questions), questions, show=False)
        own = sum(g.strip() == e["plan"] for g, e in zip(plans(model, tok, held), held)) / len(held)
        print(f"step {step}: held-out exact {100 * own:.1f}%  ({time.time() - t:.0f}s to check, {(time.time() - start) / 60:.0f} min in)", flush=True)
        if own > best:  # chosen by the held-out training data, never by the exam
            best = own
            model.save_pretrained(a.out)
            tok.save_pretrained(a.out)

    for group in batches():
        step += 1
        rate = a.lr * min(1, step / 60) * (0.5 * (1 + math.cos(math.pi * min(1, step / steps))) * 0.97 + 0.03)
        for g in opt.param_groups:
            g["lr"] = rate
        longest = -(-max(len(x) + len(y) for x, y in group) // 8) * 8  # few different shapes: less memory
        ids = torch.full((len(group), longest), tok.pad_token_id)
        mask, labels = torch.zeros_like(ids), torch.full_like(ids, -100)
        for i, (x, y) in enumerate(group):
            ids[i, :len(x) + len(y)] = torch.tensor(x + y)
            mask[i, :len(x) + len(y)] = 1
            labels[i, len(x):len(x) + len(y)] = torch.tensor(y)
        with torch.autocast("cpu", torch.bfloat16):
            hidden = model.model(input_ids=ids, attention_mask=mask, use_cache=False).last_hidden_state[:, :-1]
            wanted = labels[:, 1:]
            keep = wanted != -100  # the large vocabulary only has to be compared where an answer is written
            logits = model.lm_head(hidden[keep])
        loss = torch.nn.functional.cross_entropy(logits.float(), wanted[keep])
        loss.backward()
        torch.nn.utils.clip_grad_norm_(train, 1.0)
        opt.step()
        opt.zero_grad(set_to_none=True)
        mean = loss.item() if step == 1 else 0.98 * mean + 0.02 * loss.item()
        if step % 25 == 0:
            trim(0)
        if step % 50 == 0:
            print(f"step {step}/{steps} loss {mean:.4f} lr {rate:.1e} {(time.time() - start) / step:.2f}s/step", flush=True)
        if step % 400 == 0:
            check()
        if step >= steps or time.time() - start > a.minutes * 60:
            break
    check()


if __name__ == "__main__":
    main()
