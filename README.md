# Universal Converter 3.0.0

V3 extends V2 without removing the original 16 tools. It has 22 pages, including six new pages: Queue & history, PDF tools, Target size, Media preview, Plugins, and Updates. See `README_V2.md` for original formats, conversion settings and capabilities. Conversion happens locally. Only explicit ECB currency-rate refreshes and enabled update checks contact the network; optional installers also require internet access.

## Windows installation

1. Extract the entire project folder. Install 64-bit Python 3.11–3.13 (recommended), including Tk.
2. Double-click `Setup_Windows.bat`. It makes `.venv`, installs Python dependencies, and attempts to install FFmpeg, ImageMagick, LibreOffice, Pandoc, ExifTool, Blender and Tesseract using winget. Individual optional engines may fail or need a PATH refresh. Close/reopen your terminal or restart Windows if necessary.
3. For RAR/7z, install native libarchive as explained below. It is not required for other formats.
4. Double-click `Start_Converter.bat`. Check Engine status for missing engines. Existing V2 libraries are still required for their corresponding tools.

### Native libarchive (7z read/write and RAR read)

V3 uses a small streaming ctypes binding, not unchecked archive extraction. On Linux install your distribution's libarchive runtime (e.g. `sudo apt install libarchive13` or `libarchive13t64`, depending on distribution). On macOS install libarchive with Homebrew and set `LIBARCHIVE` to the actual dylib if discovery fails.

On Windows, one option is to install MSYS2 from https://www.msys2.org/, open the UCRT64 terminal, update with `pacman -Syu` following the terminal's instructions, then install `pacman -S mingw-w64-ucrt-x86_64-libarchive`. V3 checks standard `C:\msys64\ucrt64\bin\libarchive-13.dll` and `mingw64` paths. If installed elsewhere, set `LIBARCHIVE` to the full DLL path (for example via Windows user environment variables) and keep its dependency DLLs next to it. Native library architecture must match Python/the executable. Alternatively supply a trusted libarchive build via your package manager. Restart the app and check Engine status. Only a native libarchive supporting the format can read it. RAR creation is not supported. Encrypted archives, symlinks, hardlinks, device entries, traversal paths, duplicates and archives beyond 4 GiB expanded / 100,000 entries are rejected. Multipart archive support is not promised. The 7z archive may have different compression ratios and metadata than the original.

### Linux / macOS

`python3 -m venv .venv`, activate the environment, `python -m pip install -r requirements.txt`, then `python universal_converter.py`. Install FFmpeg, ImageMagick, LibreOffice, Pandoc, ExifTool, Tesseract, Blender and native libarchive using your package manager as needed. Tk must be installed. For OCR languages, install the matching Tesseract traineddata and use `eng`, `spa`, `fra`, or `eng+spa` as appropriate. For frozen builds and redistribution, review third-party licenses (especially PyMuPDF, FFmpeg and Blender); external engines are not bundled in the source archive.

## Using V3

### Parallel jobs and history

Every V2 batch page now offers 1–8 workers (default 2). Select input files/folder, output and options. **Convert** runs immediately; **Queue only** persists jobs without running. Open Queue & history, select one or several queued jobs and click Run / retry selected jobs. Queued, interrupted, cancelled and failed jobs can be retried; retry disables overwrite so a previously published output is never silently replaced. Jobs are recorded as Queued, Running, Converted, Skipped, Failed, Cancelled, or Interrupted. A new app start marks unfinished Running jobs Interrupted. The history includes the full input/output paths and errors. Clear finished history deletes only records. Use one application instance at a time; it does not coordinate jobs across multiple processes. Only one batch per app instance can run at once; its workers process files concurrently. CPU-heavy codecs can themselves use multiple threads, so start with 1–2 workers for video. Drag and drop works on the batch page and log if the optional TkDnD extension is operational; file pickers remain available if it is not.

Paths are stored in `~/.universal_converter/jobs.sqlite3`; `UNIVERSAL_CONVERTER_DATA` overrides the folder. Settings are in `settings.json`. A planned output colliding with an input or another planned output receives a numeric suffix. Source paths and existing hardlinks are checked before running. Outputs are staged in a temporary directory beside the destination, then published. For no-overwrite publication, a same-filesystem hardlink is used (works on NTFS and common Linux/macOS file systems; FAT/exFAT or some network drives may reject it). This deliberately fails rather than silently overwrite. Explicit overwrite is still available for ordinary batches, never for a source in that batch. Existing files are never deleted on cancellation. Cancellation is cooperative for Python/native operations, and terminates subprocesses when polled; a native call may take time to return. The app is designed for normal local paths and trusted local usage, not hostile concurrent edits to the filesystem. Queues/history are persistent for the batch modules, not single PDF, plugin, preview or target-size operations.

### PDF tools

- Merge selected PDFs in displayed input order (edit the ` | `-separated paths to reorder).
- Extract page ranges e.g. `1-3,5`; blank means all pages.
- Split into numbered individual PDFs in a folder; refuses existing outputs.
- Encrypt with AES-256 or decrypt with the correct input password. An output password is required for encryption. One common input password for encrypted inputs. Passwords are not stored in history or settings. Only decrypt files you are authorized to access.
- OCR creates a searchable PDF from one PDF or a supported image using PyMuPDF and Tesseract. Each selected page is rasterized at 200 DPI and a new text layer is generated. This changes original layout data, vector graphics and possibly color/quality; signatures, annotations, forms, bookmarks and accessibility tags are not guaranteed to survive. OCR accuracy depends on scan and language. This is not editable DOCX reconstruction. PDF operations produce new files and do not overwrite existing outputs.

### Target size and automatic codec selection

Use Target size for JPG/WEBP (quality search and progressive resizing if necessary) or MP4/WEBM (FFmpeg bitrate budget and up to five retries). Enter maximum size in KiB (1 KiB = 1024 bytes). The output is published only if it meets the cap; otherwise the operation reports failure. Animated images become a single frame; videos keep the first video and optional first audio stream, not subtitles or attachments. Target-size video uses CPU encoders, not the existing V2 hardware compression selector. Smart compatibility on the Videos page checks whether the preferred compatible encoder is installed and otherwise delegates to FFmpeg defaults. This is not a guaranteed globally optimal codec selection; hardware encoding remains a separate V2 feature.

### 3D models

FBX and BLEND conversion uses Blender 4.x+ in background with auto-execution of embedded scripts disabled. The bridge handles FBX, BLEND, GLB/GLTF, OBJ, STL and PLY when converting to/from FBX/BLEND (not every V2 mesh format). For other supported combinations, Trimesh is unchanged. Choose GLB for a single-file scene where possible. Materials, animation, textures, rigging, units and topology can change depending on formats and Blender version. No CAD solid conversion.

### Preview and plugins

Media preview displays the first image, video frame or PDF page; animated video preview plays up to eight seconds silently at 6 fps. It is not full media playback, seeking, or audio preview. Plugins are explicit trusted local Python files. Review code before loading: plugins have full process permissions, are **not sandboxed**, and can ignore cancellation or alter files. `plugins/example_uppercase.py` is an example. API v1 requires `API_VERSION = 1`, optional `NAME`, and `convert(source: Path, output: Path, stop: threading.Event)`. Write to the supplied staged output; check `stop.is_set()` during long jobs. No automatic plugin loading or remote marketplace. A frozen app can only import dependencies included in its build or otherwise available.

### Dark mode and updates

Use the Dark mode checkbox to switch themes; preferences persist. Updates page accepts a trusted GitHub `owner/repository` whose releases use stable tags e.g. `v3.1.0`. Check manually or opt into checks at app start. No official repository is preconfigured. It queries GitHub's latest release endpoint and compares numeric versions, displaying the release URL. It never downloads or executes updates automatically. Rate limiting, unavailable repositories or non-semantic tags produce errors.

## Windows distribution

1. Run `Build_Windows.bat` after setup. PyInstaller produces `dist/UniversalConverter/UniversalConverter.exe` plus dependencies; keep the whole folder. TkDnD data and Blender bridge are collected; third-party external engines remain external (or can be copied into an optional `bin/` before building if permitted by their licenses). Native libarchive should be installed separately as above; its runtime dependencies must be available.
2. Install Inno Setup 6 from https://jrsoftware.org/isinfo.php.
3. Run `Build_Installer.bat`. `Installer.iss` creates a per-user installer with a Start menu shortcut, optional desktop shortcut, uninstaller and `installer_output/UniversalConverter-3.0.0-Setup.exe`. The installer packages the PyInstaller app, **not all external engines**. Data in the user's home directory is intentionally retained when uninstalling.

Neither the Windows executable nor the installer is prebuilt or code-signed. Test them on Windows before redistribution. The source zip is not a standalone executable.

## Verification

`python -m unittest test_converter test_v2 test_v3 -v`. See `test_results.txt` for the actual test run. Original V2 tests are kept. Real OCR, 7z round trip, PDF encryption, target compression, preview, job persistence, cancellation and source protection are covered; missing optional engines are not claimed verified. Blender, RAR input, actual TkDnD OS drag and drop, live GitHub/ECB requests, GPU encoding, Windows packaging, native libarchive on Windows, HEIC and compound Pint expressions need target-system verification. Update version comparison is tested with a mocked response. Additional formats depend on installed codec versions. Keep engines patched and avoid untrusted files/plugins: native parsers are not sandboxed.
