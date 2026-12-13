# Local model files

Place compatible GGUF model files here. Keep model weights and vision projectors local; they are intentionally excluded from Git because they are large and may have separate distribution terms.

On first launch, `start.bat` downloads the default Qwen3.5 2B Q4_K_M model if it is missing and verifies its SHA-256. The model is about 1.3 GB, so setup requires internet access and sufficient disk space. It is hosted by [gguf/Qwen3.5-2B-GGUF on Hugging Face](https://huggingface.co/gguf/Qwen3.5-2B-GGUF); review the model license before redistribution.

The current VEDA configuration recognizes:

- `qwen3.5-2b-Q4_K_M.gguf` as the chat model.
- `mmproj-qwen3.5-2b-F16.gguf` as its optional vision projector. Vision is off by default to save memory.

The optional projector is not downloaded automatically. Download it only if you plan to use Vision: [mmproj-qwen3.5-2b-F16.gguf](https://huggingface.co/gguf/Qwen3.5-2B-GGUF/resolve/main/mmproj-qwen3.5-2b-F16.gguf).

First-run setup downloads medium-quality Piper voices for English (`en_US-lessac-medium`), Hindi (`hi_IN-pratham-medium`), and Marathi (`mr_IN-google-medium`), plus their JSON configurations, into `models/piper/`. VEDA uses Auto detect by default; choose a voice language in **Settings → General** if needed. English and Hindi are fetched from the v1.0.0 voice snapshot; Marathi is fetched from the current [Piper voices collection](https://huggingface.co/rhasspy/piper-voices/tree/main/mr/mr_IN/google/medium) because it is not present in that older snapshot. Check the model cards and licenses before redistributing voices.

Setup also downloads the multilingual Whisper `tiny` model to `models/whisper-tiny/`. Whisper detects spoken English, Hindi, or Marathi for microphone transcription. The tiny model is selected for quicker local CPU transcription; recognition quality may vary with microphone quality, accent, and background noise.

The model picker lists GGUF chat models and hides `mmproj` files. Choose **Settings → Models** to add a model from another folder. See the root [README](../README.md) for runtime configuration.
