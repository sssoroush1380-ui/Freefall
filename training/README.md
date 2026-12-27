# Freefall's own small AI

It turns what you say into a list of steps, in a fraction of a second, on an ordinary processor. It only plans: looking at the
screen and answering questions stay with the large model, and it hands over whenever it is unsure.

It is a modified version of Google's Gemma 3 270M (the instruction-tuned one): its vocabulary was cut from 262,144 to 64,000
pieces (Latin and Arabic script), and it was fine-tuned on requests written by the rules in `make_data.py`. No recordings
and no personal data were used.

| File | What it is |
|---|---|
| `FORMAT.md` | What the model reads and writes |
| `make_data.py` | Writes the training examples |
| `exam.txt` | Requests used to find weak spots. Their wording is kept out of the training data |
| `final_exam.txt` | A second set. It showed that unfamiliar words were copied badly, so it then guided the last round |
| `third_exam.txt` | Written before the last round and used once, after it: 83 of 88 right |
| `words.txt` | Words mixed in so that the model copies instead of guessing |
| `shrink_vocabulary.py`, `train.py`, `export.py` | Trim, train, package |
| `exam_onnx.py` | Takes the exam with the packaged model |

To train it again you need `torch`, `transformers`, `onnx` and `onnxruntime-genai`, and the base model in a folder:

```bash
python training/shrink_vocabulary.py gemma-3-270m-it small
python training/make_data.py data.jsonl 200000
python training/train.py small data.jsonl trained --minutes 120
python training/export.py trained freefall/planner
python training/exam_onnx.py freefall/planner training/third_exam.txt -v
```
