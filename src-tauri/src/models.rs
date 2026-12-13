//! First-run model download.
//!
//! The models are 4–16 GB depending on tier, so they can't ship inside a
//! package — every install has to fetch them once. This is the first thing a
//! new user meets, so it says what it's doing in plain terms, resumes rather
//! than restarting after a dropped connection, and verifies what it got.
//!
//! Downloads are pinned to an exact upstream revision with a SHA256 per
//! file: a re-upload upstream must never silently change what an install
//! gets. Sizes and hashes below come from the HF tree API at that revision
//! (LFS oids are the SHA256 of the file contents).
//!
//! Tiers exist because the difference between a 4 GB card and an 8 GB one is
//! the difference between usable and not. Nobody should have to read a table to
//! find that out; we detect VRAM and pick.

use std::io::{Read, Write};
use std::path::Path;

use anyhow::{Context, Result, anyhow};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

/// Pinned upstream revision. Bump deliberately, with the new sizes/hashes.
pub const MODEL_REVISION: &str = "666ac70204440867d8c01ba4b119cc79c95b370a";
const REPO: &str = "https://huggingface.co/Serveurperso/ACE-Step-1.5-GGUF/resolve";

#[derive(Debug, Clone, Serialize)]
pub struct ModelFile {
    pub name: String,
    /// Exact size in bytes at the pinned revision.
    pub bytes: u64,
    /// SHA256 of the file contents at the pinned revision.
    pub sha256: &'static str,
    /// Licence of the weights, shown to the user before any download.
    pub licence: &'static str,
    pub role: &'static str,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Tier {
    /// Runs on ~4 GB of VRAM, or on the CPU. Weakest lyrics.
    Light,
    /// ~6 GB. A good middle.
    Standard,
    /// ~8 GB or more. Measured at 7048 MB peak on an RX 6650 XT.
    Best,
    /// XL DiT pair at Q4_K_M (~3.0 GB each). The engine keeps one module
    /// resident at a time, so this fits an 8 GB card; ACE-Step's own
    /// PyTorch guidance (12 GB+ for XL) assumes everything resident.
    Xl,
    /// XL DiT pair at Q8_0. The XL diffusion model is ~5.3 GB of weights on
    /// its own, so this wants a genuinely large card.
    Quality,
}

impl Tier {
    pub fn label(self) -> &'static str {
        match self {
            Tier::Light => "Light",
            Tier::Standard => "Standard",
            Tier::Best => "Best",
            Tier::Xl => "XL",
            Tier::Quality => "Quality",
        }
    }

    /// What a person actually needs to know to choose.
    pub fn description(self) -> &'static str {
        match self {
            Tier::Light => {
                "Works on almost any computer, including without a graphics card. \
                            Songs take longer and the words are simpler."
            }
            Tier::Standard => "A good balance. Needs a graphics card with about 6 GB.",
            Tier::Best => {
                "The best words and the fullest sound. Needs a graphics card with \
                           8 GB or more."
            }
            Tier::Xl => {
                "The large sound model at a smaller quantisation, made for \
                 8 GB graphics cards — fuller mixes than Best, at a similar \
                 size on disk. Very long songs use more memory; if one ever \
                 fails, Best is the safer set."
            }
            Tier::Quality => {
                "The largest sound model Aria offers, for the fullest mixes. \
                 Needs a graphics card with 12 GB or more, and about 16 GB of \
                 disk space."
            }
        }
    }

    pub fn files(self) -> Vec<ModelFile> {
        // Sizes and SHA256s are the LFS-tracked contents at MODEL_REVISION.
        let mk = |name: &str, bytes: u64, sha256: &'static str, role: &'static str| ModelFile {
            name: name.to_string(),
            bytes,
            sha256,
            licence: "MIT",
            role,
        };
        // The VAE is always full precision: it's small and quality-critical.
        let vae = mk(
            "vae-BF16.gguf",
            337_420_928,
            "0599862ac5d15cd308e1d2e368373aea6c02e25ebd1737ad4a4562a0901b0ef8",
            "decoder",
        );
        let enc = mk(
            "Qwen3-Embedding-0.6B-Q8_0.gguf",
            784_144_960,
            "972f23255e46adfe744a0eb9a0039f3c63988f65753b0968d776e8b27168c321",
            "text encoder",
        );
        let lm06 = mk(
            "acestep-5Hz-lm-0.6B-Q8_0.gguf",
            709_846_656,
            "bdaf9e292d4470f31c19cafeaca1b74936a114667e3a85e5d33b65247e9908ec",
            "songwriter",
        );
        let lm17 = mk(
            "acestep-5Hz-lm-1.7B-Q8_0.gguf",
            1_975_837_568,
            "726f99a82f050b32ebc5c5e36acaa9d7acd06bfe5e579a62b00e0d0d6d0b7ec6",
            "songwriter",
        );
        let lm4b = mk(
            "acestep-5Hz-lm-4B-Q8_0.gguf",
            4_457_323_648,
            "972f91147a167f0c041f1b158d67985a82c0f6a852e68cdf70e46030cf08b1bc",
            "songwriter",
        );
        // Q6_K 4B: ~1 GB lighter than Q8_0, which is headroom the XL tier
        // spends on the bigger DiT instead. LM planning quality at Q6_K is
        // effectively indistinguishable for codes/lyrics purposes.
        let lm4b_q6 = mk(
            "acestep-5Hz-lm-4B-Q6_K.gguf",
            3_442_713_504,
            "d39b8b5070fa617a0f57dcc26e710f8096a293c21721c5f714318bab7b40cfdb",
            "songwriter",
        );
        let turbo_q6 = mk(
            "acestep-v15-turbo-Q6_K.gguf",
            1_970_472_064,
            "693fc82977d9af2b5569238e363c11ae9b055d464f036d51127fba4eab016693",
            "sound model",
        );
        let turbo_q8 = mk(
            "acestep-v15-turbo-Q8_0.gguf",
            2_549_528_000,
            "288f708a61cfc241013a98a62f98ba331f83fe34d0d3559acdd9b0f6a2f7cd6b",
            "sound model",
        );
        let sft_q8 = mk(
            "acestep-v15-sft-Q8_0.gguf",
            2_549_527_936,
            "17f1984e48aaab27b3eb8ccbf0b754a6656e677884c60ea7003845cfc0059b70",
            "detailed sound model",
        );
        let xl_turbo_q8 = mk(
            "acestep-v15-xl-turbo-Q8_0.gguf",
            5_305_828_736,
            "0eed690a5118e0118a86f2c718218f0e2f7f2dfa9e46fdf9e887514bc14d83c7",
            "large sound model",
        );
        let xl_sft_q8 = mk(
            "acestep-v15-xl-sft-Q8_0.gguf",
            5_305_828_704,
            "d7b06fadab214375ef5ebcfa44bf4a10489ea364b119f5b9ecbcd870408bdab9",
            "large detailed sound model",
        );
        let xl_turbo_q4 = mk(
            "acestep-v15-xl-turbo-Q4_K_M.gguf",
            2_989_922_688,
            "475e60e8644b1f91eebc0cd25f24c060bed06e64a862b4e60ffafe634c740478",
            "large sound model",
        );
        let xl_sft_q4 = mk(
            "acestep-v15-xl-sft-Q4_K_M.gguf",
            2_989_922_656,
            "fa144d3ea8a892a11a43753070e40bb2105c5bfddb57c99d542fda22297bb1b5",
            "large detailed sound model",
        );
        match self {
            Tier::Light => vec![vae, enc, lm06, turbo_q6],
            Tier::Standard => vec![vae, enc, lm17, turbo_q8, sft_q8],
            Tier::Best => vec![vae, enc, lm4b, turbo_q8, sft_q8],
            Tier::Xl => vec![vae, enc, lm4b_q6, xl_turbo_q4, xl_sft_q4],
            Tier::Quality => vec![vae, enc, lm4b, xl_turbo_q8, xl_sft_q8],
        }
    }

    pub fn total_bytes(self) -> u64 {
        self.files().iter().map(|f| f.bytes).sum()
    }
}

/// Pick a tier from the GPU's memory.
///
/// Reads the amdgpu sysfs node, which is exact where it exists. Everything else
/// falls back to Standard rather than guessing high — a download that turns out
/// not to run is a worse first experience than one that is merely not the best
/// available.
pub fn suggested_tier() -> Tier {
    if let Some(mb) = detect_vram_mb() {
        return match mb {
            m if m >= 11_000 => Tier::Quality,
            m if m >= 7800 => Tier::Xl,
            m if m >= 5600 => Tier::Standard,
            _ => Tier::Light,
        };
    }
    Tier::Standard
}

pub fn detect_vram_mb() -> Option<u64> {
    let entries = std::fs::read_dir("/sys/class/drm").ok()?;
    let mut best = 0u64;
    for e in entries.flatten() {
        let p = e.path().join("device/mem_info_vram_total");
        if let Ok(text) = std::fs::read_to_string(&p) {
            if let Ok(bytes) = text.trim().parse::<u64>() {
                best = best.max(bytes / 1024 / 1024);
            }
        }
    }
    (best > 0).then_some(best)
}

#[derive(Debug, Clone, Serialize)]
pub struct DownloadProgress {
    pub file: String,
    pub role: &'static str,
    pub file_index: usize,
    pub file_count: usize,
    pub downloaded: u64,
    pub total: u64,
}

/// Download every file for a tier that isn't already present.
///
/// Resumes with a Range request when a partial file is found: these are
/// multi-gigabyte downloads and starting over because a laptop slept is not
/// acceptable.
pub fn download_tier(
    dir: &Path,
    tier: Tier,
    mut on_progress: impl FnMut(DownloadProgress),
    should_stop: impl Fn() -> bool,
) -> Result<()> {
    std::fs::create_dir_all(dir).with_context(|| format!("creating {}", dir.display()))?;
    let files = tier.files();
    let count = files.len();

    let client = reqwest::blocking::Client::builder().timeout(None).build()?;

    for (index, file) in files.iter().enumerate() {
        let dest = dir.join(&file.name);
        if is_complete(&dest, file)? {
            on_progress(DownloadProgress {
                file: file.name.clone(),
                role: file.role,
                file_index: index,
                file_count: count,
                downloaded: file.bytes,
                total: file.bytes,
            });
            continue;
        }

        let partial = dest.with_extension("part");
        let have = std::fs::metadata(&partial).map(|m| m.len()).unwrap_or(0);

        let mut req = client.get(format!("{REPO}/{MODEL_REVISION}/{}", file.name));
        if have > 0 {
            req = req.header(reqwest::header::RANGE, format!("bytes={have}-"));
        }
        let mut resp = req
            .send()
            .with_context(|| format!("downloading {}", file.name))?;
        if !resp.status().is_success() {
            return Err(anyhow!(
                "could not download {} ({})",
                file.name,
                resp.status()
            ));
        }

        // A server that ignores Range answers 200 with the whole file.
        // Appending that to the partial would corrupt it, so only a 206
        // continues a resume; anything else restarts this file from zero.
        let resumed = have > 0 && resp.status().as_u16() == 206;
        let (mut hasher, start_at) = if resumed {
            (hash_file(&partial)?, have)
        } else {
            (Sha256::new(), 0)
        };

        let total = resp
            .content_length()
            .map(|l| l + start_at)
            .unwrap_or(file.bytes);

        let mut out = std::fs::OpenOptions::new()
            .create(true)
            .truncate(!resumed)
            .append(resumed)
            .write(true)
            .open(&partial)?;

        let mut downloaded = start_at;
        let mut buf = vec![0u8; 1 << 20];
        let mut since_report = 0u64;
        loop {
            if should_stop() {
                return Err(anyhow!("cancelled"));
            }
            let n = resp.read(&mut buf)?;
            if n == 0 {
                break;
            }
            out.write_all(&buf[..n])?;
            hasher.update(&buf[..n]);
            downloaded += n as u64;
            since_report += n as u64;
            // Report every few megabytes rather than every chunk; the UI does
            // not need a thousand events a second.
            if since_report > 4 << 20 {
                since_report = 0;
                on_progress(DownloadProgress {
                    file: file.name.clone(),
                    role: file.role,
                    file_index: index,
                    file_count: count,
                    downloaded,
                    total,
                });
            }
        }
        out.flush()?;
        drop(out);

        let got = hex_digest(hasher.finalize().as_slice());
        if got != file.sha256 {
            // A corrupted partial would poison every resume, so it goes.
            let _ = std::fs::remove_file(&partial);
            return Err(anyhow!(
                "{} failed its checksum (expected {}, got {got}) — please try downloading it again",
                file.name,
                file.sha256
            ));
        }
        verify_gguf(&partial)
            .with_context(|| format!("{} downloaded but looks damaged", file.name))?;
        std::fs::rename(&partial, &dest)?;

        on_progress(DownloadProgress {
            file: file.name.clone(),
            role: file.role,
            file_index: index,
            file_count: count,
            downloaded: total,
            total,
        });
    }
    Ok(())
}

/// A file counts as present only if it's whole. A truncated model produces a
/// baffling failure much later, so the size is checked against the pinned
/// revision's exact byte count — no server round-trip needed, and a file from
/// a different revision doesn't silently count as this tier's model.
fn is_complete(path: &Path, file: &ModelFile) -> Result<bool> {
    let Ok(meta) = std::fs::metadata(path) else {
        return Ok(false);
    };
    if meta.len() != file.bytes {
        return Ok(false);
    }
    Ok(verify_gguf(path).is_ok())
}

fn hex_digest(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

/// SHA256 of a file's existing contents, used to seed the hasher when a
/// download resumes from a partial file.
fn hash_file(path: &Path) -> Result<Sha256> {
    let mut hasher = Sha256::new();
    let mut f = std::fs::File::open(path)?;
    let mut buf = vec![0u8; 1 << 20];
    loop {
        let n = f.read(&mut buf)?;
        if n == 0 {
            break;
        }
        hasher.update(&buf[..n]);
    }
    Ok(hasher)
}

/// GGUF files start with the magic "GGUF". Cheap guard against a half-written
/// file or an HTML error page saved under a .gguf name.
fn verify_gguf(path: &Path) -> Result<()> {
    let mut f = std::fs::File::open(path)?;
    let mut magic = [0u8; 4];
    f.read_exact(&mut magic)?;
    if &magic != b"GGUF" {
        return Err(anyhow!("not a model file"));
    }
    Ok(())
}

/// Which files a tier is still missing.
pub fn missing_files(dir: &std::path::Path, tier: Tier) -> Vec<ModelFile> {
    tier.files()
        .into_iter()
        .filter(|f| {
            let p = dir.join(&f.name);
            !p.exists() || verify_gguf(&p).is_err()
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_tier_has_the_four_essential_parts() {
        for tier in [
            Tier::Light,
            Tier::Standard,
            Tier::Best,
            Tier::Xl,
            Tier::Quality,
        ] {
            let files = tier.files();
            assert!(
                files.iter().any(|f| f.role == "decoder"),
                "{} tier is missing its decoder",
                tier.label()
            );
            assert!(
                files.iter().any(|f| f.role == "text encoder"),
                "{} tier is missing its text encoder",
                tier.label()
            );
            assert!(
                files.iter().any(|f| f.role == "songwriter"),
                "{} tier is missing its songwriter",
                tier.label()
            );
            assert!(
                files.iter().any(|f| f.role.contains("sound model")),
                "{} tier is missing its sound model",
                tier.label()
            );
            assert!(tier.total_bytes() > 3_000_000_000);
        }
    }

    #[test]
    fn tiers_grow_with_capability() {
        assert!(Tier::Light.total_bytes() < Tier::Standard.total_bytes());
        assert!(Tier::Standard.total_bytes() < Tier::Best.total_bytes());
        assert!(Tier::Best.total_bytes() < Tier::Quality.total_bytes());
        // XL sits near Best on disk (Q4_K_M XL ≈ Q8_0 2B) but above Standard.
        assert!(Tier::Standard.total_bytes() < Tier::Xl.total_bytes());
        assert!(Tier::Xl.total_bytes() < Tier::Quality.total_bytes());
    }

    #[test]
    fn every_file_is_pinned_with_a_checksum_and_a_licence() {
        // The licence-first rule: nothing downloads before the user has seen
        // its size and licence, and nothing installs unless its SHA256
        // matches the pinned revision.
        for tier in [
            Tier::Light,
            Tier::Standard,
            Tier::Best,
            Tier::Xl,
            Tier::Quality,
        ] {
            for f in tier.files() {
                assert_eq!(f.sha256.len(), 64, "{} checksum malformed", f.name);
                assert!(
                    f.sha256.chars().all(|c| c.is_ascii_hexdigit()),
                    "{} checksum is not hex",
                    f.name
                );
                assert!(!f.licence.is_empty(), "{} has no licence", f.name);
                assert!(f.bytes > 0, "{} has no size", f.name);
            }
        }
        // The Quality tier is the XL pair, not a requantised Best.
        assert!(
            Tier::Quality
                .files()
                .iter()
                .any(|f| f.name.contains("-xl-turbo"))
        );
        assert!(
            Tier::Quality
                .files()
                .iter()
                .any(|f| f.name.contains("-xl-sft"))
        );
    }

    #[test]
    fn stem_work_needs_the_detailed_model() {
        // extract/lego/complete require the SFT model; the Light tier can't do
        // them and the UI must not offer them there.
        assert!(!Tier::Light.files().iter().any(|f| f.name.contains("sft")));
        assert!(
            Tier::Standard
                .files()
                .iter()
                .any(|f| f.name.contains("sft"))
        );
        assert!(Tier::Quality.files().iter().any(|f| f.name.contains("sft")));
    }

    #[test]
    fn hash_file_matches_the_known_sha256_of_abc() {
        let dir = std::env::temp_dir().join(format!("aria-hash-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let p = dir.join("abc.bin");
        std::fs::write(&p, b"abc").unwrap();
        let got = hex_digest(hash_file(&p).unwrap().finalize().as_slice());
        let _ = std::fs::remove_dir_all(&dir);
        assert_eq!(
            got,
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
    }
}
