#!/bin/bash
# Fetch the "Standard" tier GGUF set for a ~6 GB-VRAM GPU (RX 6650 XT class).
# Uses plain curl with resume — no `hf` CLI, no Python dependency.
#
# Downloads are pinned to an exact upstream revision with SHA256 checksums
# (the same pins src-tauri/src/models.rs uses). A re-upload upstream must
# never silently change what lands here.
#
#   ./engine/fetch-models.sh              Standard tier (~7.1 GB)
#   ./engine/fetch-models.sh --quality    Quality tier: XL DiT pair (~16 GB,
#                                         needs a 12 GB+ GPU to run)
set -eu

REPO="Serveurperso/ACE-Step-1.5-GGUF"
DIR="$(dirname "$0")/acestep.cpp/models"
REV="666ac70204440867d8c01ba4b119cc79c95b370a"
BASE="https://huggingface.co/${REPO}/resolve/${REV}"

# name size sha256
VAE=("vae-BF16.gguf" 337420928 0599862ac5d15cd308e1d2e368373aea6c02e25ebd1737ad4a4562a0901b0ef8)
ENC=("Qwen3-Embedding-0.6B-Q8_0.gguf" 784144960 972f23255e46adfe744a0eb9a0039f3c63988f65753b0968d776e8b27168c321)
LM17=("acestep-5Hz-lm-1.7B-Q8_0.gguf" 1975837568 726f99a82f050b32ebc5c5e36acaa9d7acd06bfe5e579a62b00e0d0d6d0b7ec6)
LM4B=("acestep-5Hz-lm-4B-Q8_0.gguf" 4457323648 972f91147a167f0c041f1b158d67985a82c0f6a852e68cdf70e46030cf08b1bc)
TURBO=("acestep-v15-turbo-Q8_0.gguf" 2549528000 288f708a61cfc241013a98a62f98ba331f83fe34d0d3559acdd9b0f6a2f7cd6b)
SFT=("acestep-v15-sft-Q8_0.gguf" 2549527936 17f1984e48aaab27b3eb8ccbf0b754a6656e677884c60ea7003845cfc0059b70)
XL_TURBO=("acestep-v15-xl-turbo-Q8_0.gguf" 5305828736 0eed690a5118e0118a86f2c718218f0e2f7f2dfa9e46fdf9e887514bc14d83c7)
XL_SFT=("acestep-v15-xl-sft-Q8_0.gguf" 5305828704 d7b06fadab214375ef5ebcfa44bf4a10489ea364b119f5b9ecbcd870408bdab9)

case "${1:-}" in
    ""|--standard) FILES=("${VAE[@]}" "${ENC[@]}" "${LM17[@]}" "${TURBO[@]}" "${SFT[@]}") ;;
    --quality)     FILES=("${VAE[@]}" "${ENC[@]}" "${LM4B[@]}" "${XL_TURBO[@]}" "${XL_SFT[@]}") ;;
    -h|--help) echo "usage: fetch-models.sh [--standard|--quality]"; exit 0 ;;
    *) echo "unknown tier: $1 (try --standard or --quality)"; exit 1 ;;
esac

verify() {
    local file="$1" want_size="$2" want_sha="$3"
    [ "$(stat -c%s "$file" 2>/dev/null || stat -f%z "$file")" = "$want_size" ] || return 1
    if command -v sha256sum >/dev/null 2>&1; then
        [ "$(sha256sum "$file" | cut -d' ' -f1)" = "$want_sha" ] || return 1
    elif command -v shasum >/dev/null 2>&1; then
        [ "$(shasum -a 256 "$file" | cut -d' ' -f1)" = "$want_sha" ] || return 1
    fi
    return 0
}

mkdir -p "$DIR"
for ((i = 0; i < ${#FILES[@]}; i += 3)); do
    f="${FILES[i]}"; size="${FILES[i+1]}"; sha="${FILES[i+2]}"
    if [ -f "$DIR/$f" ] && verify "$DIR/$f" "$size" "$sha"; then
        echo "[ok] $f"
        continue
    fi
    echo "[get] $f"
    curl -fL -C - --retry 5 --retry-delay 2 \
        -o "$DIR/$f" "${BASE}/${f}"
    if ! verify "$DIR/$f" "$size" "$sha"; then
        echo "[bad] $f failed size/SHA256 verification — delete it and retry" >&2
        exit 1
    fi
done

echo "[done] models in $DIR"
du -sh "$DIR"
