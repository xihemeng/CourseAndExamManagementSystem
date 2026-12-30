"""Download the two pinned BAAI snapshots outside the repository."""

from app.core.config import ROOT, RagSettings

SNAPSHOTS = {
    "bge-base-zh-v1.5": (
        "f03589ceff5aac7111bd60cfc7d497ca17ecac65",
        "pytorch_model.bin",
    ),
    "bge-reranker-base": (
        "2cfc18c9415c912f9d8155881c133215df768a70",
        "model.safetensors",
    ),
}


def main():
    from huggingface_hub import snapshot_download

    root = ROOT / RagSettings().rag_model_dir
    for name, (revision, weights) in SNAPSHOTS.items():
        print("Downloading", name, revision)
        snapshot_download(
            "BAAI/" + name,
            revision=revision,
            local_dir=root / name,
            allow_patterns=[
                "config.json",
                "tokenizer.json",
                "tokenizer_config.json",
                "special_tokens_map.json",
                "vocab.txt",
                "sentencepiece.bpe.model",
                weights,
            ],
            max_workers=3,
        )


if __name__ == "__main__":
    main()
