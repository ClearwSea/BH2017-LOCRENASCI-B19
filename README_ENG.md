<div align="center">
  <img src="docs/assets/logo.png" alt="BH2017-LOC-RENASCI-B19 Logo" width="164"><br>
  <h1>BH2017-LOC-RENASCI-B19</h1>
  <p>An offline runtime for BH3_CN Android V1.9 (2017), with a Python local server, cross-version data recovery, native patches and a builder main package.</p>

[简体中文](README.md) | English

  <p>
    <img src="https://img.shields.io/badge/platform-Android%20ARM32%20%2F%20X86-007ec6" alt="Platform">
    <img src="https://img.shields.io/badge/runtime-Python-3776ab" alt="Runtime">
    <a href="https://github.com/ClearwSea/BH2017-LOCRENASCI-B19/releases/latest"><img src="https://img.shields.io/github/v/release/ClearwSea/BH2017-LOCRENASCI-B19" alt="Latest Release"></a>
    <a href="https://github.com/ClearwSea/BH2017-LOCRENASCI-B19/releases/latest"><img src="https://img.shields.io/github/downloads/ClearwSea/BH2017-LOCRENASCI-B19/total" alt="Total Downloads"></a>
    <a href="LICENSE"><img src="https://img.shields.io/github/license/ClearwSea/BH2017-LOCRENASCI-B19" alt="License"></a>
  </p>

  <p>
    <a href="https://github.com/ClearwSea/BH2017-LOCRENASCI-B19/releases/latest">📥 Download Main Package</a> ·
    <a href="https://github.com/ClearwSea/BH-LOCRENASCI-Builder/releases/latest">🧱 Download Universal Base</a> ·
    <a href="#-choose-how-to-use-it">🚀 Quick Start</a> ·
    <a href="#-windows-builder-first-use-and-updates">🛠️ Build Instructions</a> ·
    <a href="#tested-devices">📱 Will It Run on My Device?</a> ·
    <a href="#source">📖 Docs &amp; Source</a> ·
    <a href="https://github.com/ClearwSea/BH-LOCRENASCI-Builder/blob/main/docs/agent-guide.en.md">🤖 Agent Guide</a> ·
    <a href="https://github.com/ClearwSea/BH2017-LOCRENASCI-B19">⭐ Star on GitHub</a>
  </p>
  <table>
    <tr><th colspan="4" align="center">BH-TIMEMACHINE</th></tr>
    <tr><td colspan="4" align="center"><b>Universal Builder</b>: <a href="https://github.com/ClearwSea/BH-LOCRENASCI-Builder">BH-LOCRENASCI-Builder</a></td></tr>
    <tr><th align="center">2016</th><th align="center">2017</th><th align="center">2018</th><th align="center">2019</th></tr>
    <tr>
      <td align="center"><a href="https://github.com/ClearwSea/BH2016-LOCRENASCI-B10">BH2016-V10</a></td>
      <td align="center"><a href="https://github.com/ClearwSea/BH2017-LOCRENASCI-B16">BH2017-V16</a><br><a href="https://github.com/ClearwSea/BH2017-LOCRENASCI-B19"><b>BH2017-V19</b></a></td>
      <td align="center"><a href="https://github.com/ClearwSea/BH2018-LOCRENASCI-B24">BH2018-V24</a><br><a href="https://github.com/ClearwSea/BH2018-LOCRENASCI-B25">BH2018-V25</a></td>
      <td align="center"><a href="https://github.com/ClearwSea/BH2019-LOCRENASCI-B29">BH2019-V29</a><br><a href="https://github.com/ClearwSea/BH2019-LOCRENASCI-B33">BH2019-V33</a></td>
    </tr>
  </table>
</div>

---

## What is BH2017-LOC-RENASCI-B19

**BH2017-LOCRENASCI-B19** is a local-runtime and compatibility source project for the Android 1.9 client. The repository provides a **local server written in Python** by this project, cross-version table recovery, client patches, resource-processing code, and Android startup components.

Start with the [universal Windows builder base](https://github.com/ClearwSea/BH-LOCRENASCI-Builder/releases/latest). This repository provides the B19 source code and version-specific packages. **See the [latest release](https://github.com/ClearwSea/BH2017-LOCRENASCI-B19/releases/latest) for the required builder, main package and matching supplements.** See the [B19 guide](docs/agent-guide.en.md) and [changelog](CHANGELOG.md).

> [!NOTE]
> - This project was developed mainly by **VIBECODING**. The code may contain problems; please bear with them. Developers are welcome to read, verify, and improve it.
> - The project in this repository does not represent the latest development progress; developers can extend it and create their own branches from this base.
> - **AI / LLM / Agent Entry**: First read the [Universal Agent Guide: Building and Playing](https://github.com/ClearwSea/BH-LOCRENASCI-Builder/blob/main/docs/agent-guide.en.md) ([中文](https://github.com/ClearwSea/BH-LOCRENASCI-Builder/blob/main/docs/agent-guide.md); 2017-specific inputs in [docs/agent-guide.en.md](docs/agent-guide.en.md)). Follow the separate base/main-package workflow to help users prepare inputs, build, install, and play. (The Agent guide is available in Chinese and English; other linked documents may be in Chinese.)

## ✨ Core Features

- **Python Local Server**: Custom local protocol handling, business logic, caching, and local data controls (`src/server19.py` and business modules).
- **Cross-Version Table & Resource Adaptation**: Recovers tables from a 2.4 reference client into the 1.9 structure, and converts 7.x PC audio/video assets for mobile use.
- **Android Startup Launcher & Tools**: Includes the startup screen, ARM32 / X86 Python hosting layer, built-in save editor and template generator, backup history and export, normal 1× or assisted 20× damage toggle, local event/Abyss settings, and an in-game GM menu (shop, supply rotation, and training ground).
- **Dual-Mode Builder**: Supports both a Windows GUI (`launch_gui.py` / `构建器.exe`) and CLI (`python -m packager`) to recover tables, apply project rules, apply compatibility patches, convert resources, and assemble the APK.
- **Split Base + Main Package Updates**: Keeps the offline toolchain and import launcher in the base package while distributing project updates via main package ZIPs with integrity/compatibility checks and rollback ("恢复上一版").

## ⚠️ Important Notes & Boundaries

> [!CAUTION]
> **Assets & License Boundaries**
>
> This repository **does not provide** the original game client or the complete game resource packages. The game client, complete official tables, native libraries, and audio/video come from external inputs. Supplemental images are made from official assets, and five CGs are taken from extractions of other official versions. They load as a separate supplemental resource pack, do not enter the source tree, the builder's built-in resources, or CI, and the project source license does not apply to them.

> [!WARNING]
> **Save Files & Signing Key Retention**
>
> - **No automatic backup on save replacement**: A replacement save selected on the startup screen is imported when the game starts, without another confirmation or an automatic backup; export the current save first if needed.
> - **Retain signing keys**: Covering updates keep the same signature. Signing keys, paths, and logs remain in `user-data/` when switching main packages; when migrating from an older all-in-one builder, preserve and copy the old `user-data/` (especially the original signing key in `user-data/keys`).

> [!TIP]
> **Local Disk Space Planning**
>
> Reserve an extra **20 GiB** of free space for one full build, covering extraction, conversion, intermediate APKs, and the finished package. Keeping results from multiple builds calls for **more than 30 GiB**. The original client packages, full 7.x resources, and tool packages are counted separately. If everything is on the same disk, plan for the actual size of inputs and tools plus 20 GiB. Details: [space reservation](docs/build.md#本地空间).

## 🚀 Choose How to Use It

| Approach | Where to start |
| --- | --- |
| **Use the Windows graphical builder (Recommended)** | Import the main package, choose the client, resources, and tools, then generate an APK and a video pack. See the [desktop builder](docs/desktop-builder.md) |
| **Use the command line and generation scripts** | Recover tables, generate runtime data, or assemble an APK (`python -m packager`). See [build and inputs](docs/build.md) and the [packager interface](src/packager/README.md) |
| **Read, modify, and extend it yourself** | Read the [source and development entry](docs/roadmap.md), then change the server, rules, patches, or resource processing by module |
| **Develop with an Agent** | Use the repository as the working directory and provide the goal and input versions. Entry points: [development conventions](AGENTS.md) and the [documentation index](docs/README.md) |

## 🧱 Windows Builder: First Use and Updates

Builder packages, supplemental inputs, and generated game files serve different purposes:

| File | Purpose | Update policy |
| --- | --- | --- |
| [`BH-LOCRENASCI-Builder-Base-Windows-x64.zip`](https://github.com/ClearwSea/BH-LOCRENASCI-Builder/releases/latest) (migrated to the universal builder repo) | **Base**: import launcher, Python, Android toolchain, audio/video tools, and companion third-party materials | Download initially; update when required by a toolchain or launcher change |
| `B19-Builder-Main-v<version>.zip` | **Main**: the release's complete project program, build UI, server, rules, and patch sources | Download the desired release and import it; intermediate main-package versions are unnecessary |
| `BH2017-LOCRENASCI-B19-Supplements-v<version>.zip` | **Supplements**: images, older CGs, and reviewed content/binary overlays supplied as build inputs | Use the version specified in the release; update the supplements pack together whenever the main package updates its overlays (layout in [assets/README.md](assets/README.md)) |
| `client-videos.zip` | **Phone video pack**: produced by a build | Pair it with the generated APK and select it on the phone's startup screen |

- **First use**: Extract the base to a short path on the C: drive (such as `C:\BH3Builder`; a deeply nested path may prevent Android tools from starting) → run `构建器.exe` → click “导入构建主包” and select the main ZIP (manual copying over the program directory is unnecessary) → click “打开构建界面” → choose the required inputs and build.
- **Subsequent updates & rollback**: Keep the base and import the new main package. The launcher checks package integrity and toolchain compatibility; if incompatible, update the base as directed by that release. “恢复上一版” switches back to the previous main package. Signing keys, paths, and logs remain in `user-data/` when switching packages.
- **Migrating from an old all-in-one builder**: Obtain the new base, preserve and copy the old `user-data/` into its root, check tool/output paths, and import the main package. Retain the original signing key in `user-data/keys`.

## 📦 Materials & Running the App

Reading and modifying the source can start immediately. A full Android application build needs the inputs below. When developing a single module, prepare only that module's data dependencies:

| Input | Purpose |
| --- | --- |
| **1.9 client APK** | Game package base, protocol, and native libraries |
| **2.4 reference client APK** | Extract tables and required client resources, then convert them to the 1.9 structure |
| **7.x PC Windows resource directory** | Voice and video. Choose the `StreamingAssets` directory that directly contains `Audio/` and `Video/` |
| **Separate supplemental resource ZIP** | Companion images and supplemental older CGs, as specified by the selected release and [supplemental resource format](assets/README.md) |
| **Compatible save** | Import an existing save after installation, or create one with the startup screen’s built-in editor |

### Which files should I download?

1. Get the **CN 1.9 APK** from the Quark share in the [1.9 description](https://www.bilibili.com/video/BV1UU4u6yE8R/). Also get the **CN 2.4 demo APK** from the Baidu share in the [demo description](https://www.bilibili.com/video/BV1zJ411N7Qz/). Select both client files directly in the builder.
2. See the [7.0 video description](https://www.bilibili.com/video/BV1xCpPezEeM/) for share links and access codes. On Tianyi download only `bh3_7.0.zip` (about **35.35 GiB**). Skip the Word tutorial. Xunlei may differ. No need to install or run 7.0 or configure nginx.
3. Find `BH3_Data/StreamingAssets` inside the archive. Keep both `Video/*.usm` and `Audio/GeneratedSoundBanks/Windows/*.pck` (about 17.44 GiB in our sample). Preserve the folder layout and select **`StreamingAssets`** in the builder. If loose folders are available, download just these inputs.
4. Allow extra space for extraction and the build. For split archives download all matching volumes and extract from the first. If unsure, send the agent filenames and sizes or a screenshot with account details hidden.

Users supply the client and 7.x resources themselves. [Build and inputs](docs/build.md) describes versions, directories, and tool requirements.

**Generate and run**: The graphical builder outputs `B19-A32.apk` or `B19-X86.apk` (experimental) and a `client-videos.zip` from the same run (command-line output paths are in the [build notes](docs/build.md)). Install the generated APK, select the video pack from the same build on the startup screen, and import a compatible save or create one with the built-in editor before starting the game. When using the graphical builder, leaving the key path empty generates a local key and reuses it (see [signing notes](docs/desktop-builder.md#签名)). The game and the Python runtime use **ARM32 / X86**; device requirements are in [Android compatibility notes](docs/android-compatibility.md).

<a id="tested-devices"></a>

## 📱 Will It Run on My Device?

### Phone or emulator?

Choose **A32** for phones that run 32-bit ARM apps. Choose **X86** (experimental) for emulators that run 32-bit x86 apps.

### Tested Android phones

| Phone | OS | Processor | RAM | Target |
| --- | --- | --- | --- | --- |
| Sony SOV36 | Android 8.1 / Android 9 | Snapdragon 835 | 4 GB | A32 |
| Razer Phone 1 | Android 9 | Snapdragon 835 | 8 GB | A32 |
| Razer Phone 2 | Android 9 | Snapdragon 845 | 8 GB | A32 |
| OPPO PDRM00 | Android 12 | Snapdragon 865 | 8 GB | A32 |
| OnePlus PJZ110 | Android 15 | Snapdragon 8 Elite | 16 GB | A32 / Tango |

Sony and both Razer phones ran near-stock vendor software. OnePlus used built-in Tango translation on `PJZ110_15.0.0.860(CN01)`.

### Tested emulators

| Emulator | OS | Target | Coverage |
| --- | --- | --- | --- |
| LDPlayer 9 | Android 9 | X86 | LDPlayer 9 tested. [Release notes](https://github.com/ClearwSea/BH2017-LOCRENASCI-B19/releases/tag/v0.4.0) target 9.5.39.0 |

The following devices were actually tested by the maintainer and are listed for reference; devices not listed here are not guaranteed to behave the same.

### What if my device isn’t listed?

Check whether your system can install Android APKs and run 32-bit ARM apps natively or through translation. The brand or a 64-bit label alone cannot tell you. On a 64-bit-only system without working translation, try a listed emulator.

<a id="source"></a>

## 📚 Documentation and Source

<details>
<summary>🧭 Source Map & Repository Layout (Click to expand)</summary>

| Location | Contents |
| --- | --- |
| `src/server19.py` and business modules | Python local server, protocol handling, business logic, and cache |
| `src/rules/`, `src/profiles/`, and project configuration | Business rules, field mapping, input references, and version adaptation |
| Generation modules in `src/`, `src/scripts/`, and `src/tools/` | Table recovery, client patches, resource conversion, and assembly tools |
| `src/android-server-probe/` | Android startup screen, Python hosting layer, and save management |
| [`src/packager/`](src/packager/README.md) | Command line, GUI, and build-stage scheduling (root `launch_gui.py` is the GUI entry) |
| `configs/` | Example build configurations |
| [`docs/`](docs/README.md), `src/tests/` | Usage and development documents, and isolated check code |

Further reading: [Feature scope](docs/status.md) · [Source and development entry](docs/roadmap.md) · [Data and rule sources](docs/data-sources.md)

</details>

<details>
<summary>🔎 Client Reference Information (Third-party links)</summary>

This repository does not provide the original game client or the complete game resource packages. The following third-party information was found by the maintainer on the public internet and is for reference only. Content, versions, and availability come from the original publishers. This project does not guarantee them.

| Reference | Third-party information |
| --- | --- |
| V1.9 | [BV1UU4u6yE8R](https://www.bilibili.com/video/BV1UU4u6yE8R/) |
| V2.4 demo | [BV1zJ411N7Qz](https://www.bilibili.com/video/BV1zJ411N7Qz/) |
| V7.0 client | [BV1xCpPezEeM](https://www.bilibili.com/video/BV1xCpPezEeM/) |

</details>

## 🔗 Related Projects

- **[BH-LOCRENASCI-ACT-EDIT](https://github.com/ClearwSea/BH-LOCRENASCI-ACT-EDIT)**: Companion offline save editor for BH3 V1.9 (Python / Tkinter, Windows single-file EXE), compatible with the launcher's save import/export.

## ❤️ License & Acknowledgements

This project's own source is under the [MIT License](LICENSE), copyright **ClearwSea**. License notes for third-party dependencies and external assets are in [NOTICE](NOTICE.md). Origins of configuration and assets are in [data and rule sources](docs/data-sources.md).

Thanks to the developers who took part in development, research, testing, and feedback, and to ChatGPT, DeepSeek, Claude, and Gemini for help with coding, analysis, and documentation.
