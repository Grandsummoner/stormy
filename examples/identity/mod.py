"""The smallest possible mod: no patches. Use it to check that stormy accepts your original files.

    python -m stormy build --bento1 bento1.bin --bento2 bento2.bin --mod examples/identity/mod.py --out out-identity

The output bento1.bin must be byte-identical to your original (compare the sha256 lines in BUILD.txt)."""
NAME = "identity"
SUPPORTS = ("1.6.1", "1.6.8")


def patches(image, version):
    return []
