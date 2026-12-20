"""Offline language tools. Only the explicit download command accesses the network."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile

MODEL = Path.home() / ".cache" / "soulware" / "minilm"
REVISION = "2c4055b12046f11709e9df2c122e59ffbdc2f900"
FILES = {
    "tokenizer.json": "b60b6b43406a48bf3638526314f3d232d97058bc93472ff2de930d43686fa441",
    "onnx/model_quantized.onnx": "66fc00f5f29afcaff34092e1bdd20008ca3918265a82fb9695a551e510cc4ebc",
}


def valid(path, digest):
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def download():
    import urllib.request

    MODEL.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        dest = MODEL / Path(name).name
        if valid(dest, digest):
            continue
        if dest.exists():
            raise ValueError(f"Existing model file differs: {dest}")
        url = f"https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/{REVISION}/{name}"
        with tempfile.TemporaryDirectory(dir=MODEL) as tmp:
            part = Path(tmp) / "download"
            with (
                urllib.request.urlopen(url, timeout=120) as source,
                part.open("wb") as out,
            ):
                while block := source.read(1024 * 1024):
                    out.write(block)
                    if out.tell() > 130000000:
                        raise ValueError("Unexpected file size")
            if not valid(part, digest):
                raise ValueError(f"Checksum mismatch: {name}")
            part.rename(dest)


def encode(texts):
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    for name, digest in FILES.items():
        if not valid(MODEL / Path(name).name, digest):
            raise ValueError(f"Missing or invalid model file: {name}")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    session = ort.InferenceSession(
        str(MODEL / "model_quantized.onnx"), opts, providers=["CPUExecutionProvider"]
    )
    tokenizer = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=128)
    tokenizer.enable_padding(pad_id=tokenizer.token_to_id("<pad>"), pad_token="<pad>")
    output = []
    for pos in range(0, len(texts), 16):
        batch = tokenizer.encode_batch(texts[pos : pos + 16])
        if any(x.overflowing for x in batch):
            raise ValueError(
                "Split long input lines into shorter sentences (128 tokens including special tokens)."
            )
        arrays = {
            "input_ids": [x.ids for x in batch],
            "attention_mask": [x.attention_mask for x in batch],
            "token_type_ids": [x.type_ids for x in batch],
        }
        feed = {
            x.name: np.array(arrays[x.name], dtype=np.int64)
            for x in session.get_inputs()
        }
        hidden = session.run(None, feed)[0]
        mask = feed["attention_mask"][:, :, None].astype(np.float32)
        pooled = (hidden * mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1)
        output.append(
            pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-9)
        )
    return np.concatenate(output)


def russian(text):
    from rucheck import agreement, CACHE, SYNTAX, VECTORS
    import importlib.util

    ready = all((CACHE / f).is_file() for f in (SYNTAX, VECTORS)) and all(
        importlib.util.find_spec(m) for m in ("slovnet", "navec", "razdel")
    )
    if not ready:
        print(
            "Syntax model unavailable. Adjacent agreement checks only.", file=sys.stderr
        )
    return agreement(text, syntax=ready)


def proofread(text, lang="ru"):
    from rucheck import language_tool, JAR, clause_checks, LANGUAGES
    import shutil

    if lang not in LANGUAGES:
        raise ValueError(f"Unsupported language: {lang}")
    findings = sorted(russian(text) + list(clause_checks(text))) if lang == "ru" else []
    if not JAR.exists() or not shutil.which("java"):
        if lang != "ru":
            raise RuntimeError("LanguageTool and Java required. No checks performed.")
        print(
            "LanguageTool unavailable. Spelling and punctuation not checked.",
            file=sys.stderr,
        )
        return findings
    return sorted(findings + list(language_tool(text, lang)))


if __name__ == "__main__":
    if sys.argv[1:] == ["download"]:
        download()
    elif sys.argv[1:2] in (["ru"], ["proofread"]):
        import argparse
        import subprocess
        from rucheck import LANGUAGES

        parser = argparse.ArgumentParser(prog="editor.py " + sys.argv[1])
        parser.add_argument("input", type=Path)
        if sys.argv[1] == "proofread":
            parser.add_argument("--lang", choices=LANGUAGES, default="ru")
        args = parser.parse_args(sys.argv[2:])
        try:
            text = args.input.read_text("utf-8-sig")
            result = russian(text) if sys.argv[1] == "ru" else proofread(text, args.lang)
        except (OSError, RuntimeError, ValueError, ImportError, subprocess.SubprocessError) as error:
            sys.exit(f"Check incomplete: {error}")
        print(json.dumps(result, ensure_ascii=False))
    else:
        sys.exit("editor.py download | ru INPUT | proofread INPUT [--lang CODE]")
