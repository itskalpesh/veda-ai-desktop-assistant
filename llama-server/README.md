# llama.cpp runtime

The Windows llama.cpp runtime is required for local model inference. Runtime binaries are excluded from Git. On first launch, `start.bat` fetches the latest official Windows x64 Vulkan release from [ggml-org/llama.cpp releases](https://github.com/ggml-org/llama.cpp/releases) and extracts it here when `llama-server.exe` is missing.

The setup needs internet access only when the runtime or default model is missing. For offline installation, place a compatible Windows x64 Vulkan llama.cpp release bundle in this folder and add the selected GGUF model under `../models/` before launching VEDA. llama.cpp is distributed under the MIT license; consult the upstream repository and release for applicable notices.
