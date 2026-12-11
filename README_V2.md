# Universal Converter 2.0

Local desktop conversion suite, extending the original V1 image, video and unit tools. Python 3.11+ with Tkinter. Windows is the primary target; Linux/macOS also supported when engines are available. No account or API key. The only intentional online operation in the application is the user-triggered ECB currency refresh. External engines may access resources referenced by input files; use trusted files and keep engines updated.

## Quick start (Windows)

1. Extract the entire ZIP into a folder, not into the V1 folder.
2. Install Python 3.11 or newer from https://www.python.org/downloads/ if necessary. The Python launcher (`py`) must be available.
3. Double-click `Setup_Windows.bat`. It creates a local `.venv`, installs Python dependencies and attempts to install external engines through Windows Package Manager. Internet is required during setup. If winget is absent or a package fails, install that engine manually. The core UI and dependency-free tools work without these optional engines.
4. Close the setup window. Double-click `Start_Converter.bat`. Use **Engine status** to check detection. Reopen Explorer or sign out/in if PATH updates do not appear.

Manual commands if needed:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
winget install --id Gyan.FFmpeg --exact
winget install --id ImageMagick.ImageMagick --exact
winget install --id TheDocumentFoundation.LibreOffice --exact
winget install --id JohnMacFarlane.Pandoc --exact
winget install --id PhilHarvey.ExifTool --exact
.\.venv\Scripts\python.exe universal_converter.py
```

If a package ID is unavailable, use `winget search <engine>` or the official downloads: https://ffmpeg.org/download.html, https://imagemagick.org/download/, https://www.libreoffice.org/download/download-libreoffice/, https://pandoc.org/installing.html, https://exiftool.org/. Place portable executables (and required DLLs/resources) in `bin` next to the script, or add their directories to PATH. For ExifTool use the console executable named `exiftool.exe`.

Linux/macOS: install Tkinter (often `python3-tk` on Linux), FFmpeg, ImageMagick, LibreOffice, Pandoc and ExifTool with your package manager, then `python3 -m venv .venv`, `.venv/bin/python -m pip install -r requirements.txt`, and `.venv/bin/python universal_converter.py`.

## Tools

| Tool | Capabilities | Engine / limitations |
|---|---|---|
| Images | V1 batch images, common raster formats, HEIF, RAW input, animated formats, custom extensions | ImageMagick / Pillow / pillow-heif; exact read/write support depends on delegates. Not genuine vector tracing. |
| Videos | V1 MP4, MOV, MKV, AVI, WebM, WMV, TS, MPEG, GIF, etc. | FFmpeg; first video and optionally first audio stream. |
| Audio | MP3, WAV, FLAC, AAC, M4A, OGG, OPUS, WMA, AIFF, AC3, MKA; extract sound from videos | FFmpeg; first audio stream; quality approximates bitrate for lossy formats. |
| Documents | DOC/DOCX/ODT/RTF/TXT/HTML; PPT/PPTX/ODP; XLS/XLSX/ODS/CSV; PDF export; Markdown and EPUB conversion; PDF text extraction | LibreOffice, Pandoc, pypdf. Only valid family/pair conversions. PDF-to-editable layout and OCR are not included. Formatting, macros, formulae and sheets can be lost. CSV is a single-table format. |
| 3D models | Import common meshes including STL, OBJ, PLY, GLTF/GLB, OFF; export GLB/STL/PLY/OBJ/OFF | trimesh; requires geometry. GLB best for supported scene content; other formats flatten meshes. OBJ omits material/texture sidecars; animation, rigging, CAD solids and FBX/BLEND are not supported. Some inputs need optional trimesh dependencies. |
| Archives | ZIP, TAR, TAR.GZ, TAR.BZ2, TAR.XZ, GZ, BZ2, XZ | Standard library; repackage contents, not merely rename extensions. Single-stream compression requires exactly one file. No RAR/7z conversion, encryption, or multi-volume archives. Rejects path traversal, links, special entries, duplicate paths and >4 GiB expanded data / >100,000 entries. Does not preserve all original metadata. |
| Image compression | JPEG, WebP, AVIF, PNG; quality and optional max width/height | Pillow, first frame only. PNG compression is lossless unless resized; conversion may change color/metadata. |
| Video compression | MP4, MKV, WebM; quality and optional max height | FFmpeg; CPU H.264/VP9 or H.264 GPU encoders for compatible containers. Output size is not guaranteed. |
| Units | 22 built-in categories plus compound units | Fixed unit tables / Pint; temperature and fuel economy handled specially. |
| Number systems | Arbitrary-size signed integers, bases 2 through 36 | Standard Python; no fractional base conversion. |
| Text transformations | Base64, hexadecimal, URL encoding/decoding, SHA-256 | Standard library; SHA-256 is a one-way hash, not reversible. |
| Text file encoding | UTF-8/16, ASCII, Windows-1252, ISO-8859-1, Shift-JIS, GB18030, etc. | Strict decoding/encoding; no silent replacement. Specify the actual source encoding. |
| Currency | Manual rates or dated ECB EUR-based cross rates, cached offline | HTTPS refresh by explicit user action; no API key. ECB reference rates are not live bank/trading quotes, not every currency is covered. https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml |
| Metadata | Edit title, artist, comment, copyright; optional removal; save a copy | ExifTool for supported file types; FFmpeg stream-copy fallback for audio/video. Removal is engine-dependent; inspect outputs before sharing sensitive media. |
| File identification | Magic bytes, image properties, ZIP-based office formats, media stream details | Pillow and FFprobe; unknown formats remain unknown, not guessed from extension. |
| Engine status | Detect installed dependencies and list compiled hardware encoders | A compiled encoder does not prove a usable GPU or driver. |

## Batch workflow and data protection

Select files or a folder, choose the output format and directory, then Convert. Default output is `Converted` inside the input directory. Recursive folder scans retain relative paths and skip the destination subfolder. Existing output is skipped by default; enabling overwrite replaces matching outputs. Avoid running simultaneous jobs into the same output directory, or choosing a destination containing files you want to keep. Direct same-source targets and existing hard links to the current source are skipped. Outputs are staged in a temporary directory on the destination filesystem, validated, then published. Original files are not intentionally edited. Progress is per file; cancellation of a Python library operation may take effect after it returns. Compression reports input/output byte counts and may produce larger files. A successful conversion does not imply fidelity: verify critical outputs.

## GPU encoding

Open Video compression, select an H.264-compatible output (MP4 or MKV), then NVIDIA NVENC, Intel Quick Sync, AMD AMF, or Apple VideoToolbox. FFmpeg and the required driver/hardware must support the encoder. Check Engine status. CPU fallback is enabled by default and the log indicates when it is used. WebM uses CPU VP9. GPU encoding has not been tested on actual devices in the build environment.

## Build a Windows application without Python installed on the end-user PC

Run `Build_Windows.bat` after setup. It installs PyInstaller in the venv and builds `dist\UniversalConverter\UniversalConverter.exe` in one-directory mode. Distribute the **whole** `dist\UniversalConverter` directory, not only the exe. Portable engines placed in the project's `bin` directory are copied into the distribution; other engines must be installed separately, including their required DLLs/configuration. Check third-party redistribution licenses before publishing. The Windows build script is provided but the actual Windows binary was not built or tested here.

## Tests

Run `.venv\Scripts\python.exe -m unittest -v test_converter test_v2` on Windows or `python -m unittest -v test_converter test_v2` elsewhere. `test_results.txt` records the Linux verification. Tests cover real image/video/audio conversions, document/PDF generation and extraction, mesh exports, archives, malicious archive paths, number and text conversion, sample ECB XML and manual currency calculation, media metadata fallback, file identification, source protection and cancellation. The GUI was smoke-tested under Xvfb. The actual Windows setup/build, live ECB refresh, GPU encoding, ExifTool-specific editing, HEIF decoding and custom Pint conversions were not verified in the build environment. Test coverage is representative, not exhaustive.

## Project layout

- `universal_converter.py`: V2 UI and batch orchestration
- `converter_core.py`: retained V1 image/video/unit engines and base UI
- `engines.py`: V2 conversion implementations
- `requirements.txt`: Python dependencies
- `Setup_Windows.bat`, `Start_Converter.bat`, `Build_Windows.bat`: setup, launch, build
- `test_converter.py`, `test_v2.py`, `test_results.txt`: tests and results
