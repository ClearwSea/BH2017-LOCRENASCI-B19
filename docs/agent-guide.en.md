# Agent Guide: BH2017-B19 (V1.9 Quick Reference)

Follow the [latest B19 release](https://github.com/ClearwSea/BH2017-LOCRENASCI-B19/releases/latest) for the builder, main package and supplements. Package versions may differ. Verify both ZIPs against the published checksums and reuse your signing key when updating.

> The universal offline builder base and full Agent workflow have moved to the shared builder repository: **[BH-LOCRENASCI-Builder Universal Agent Guide](https://github.com/ClearwSea/BH-LOCRENASCI-Builder/blob/main/docs/agent-guide.en.md)** ([简体中文](https://github.com/ClearwSea/BH-LOCRENASCI-Builder/blob/main/docs/agent-guide.md)).

## 1. Confirm Target Version First

This repository targets **2017 Edition (Honkai Impact 3rd CN V1.9)**. Before starting, always confirm with the user whether they want **2017 (V1.9)** or **2018 ([BH2018-LOCRENASCI-B24](https://github.com/ClearwSea/BH2018-LOCRENASCI-B24) V2.4)**.

## 2. 2017-Specific Inputs

- **Universal Base**: Download `BH-LOCRENASCI-Builder-Base-Windows-x64.zip` from [BH-LOCRENASCI-Builder Releases](https://github.com/ClearwSea/BH-LOCRENASCI-Builder/releases/latest) (migrate `user-data/` if upgrading from a legacy base).
- **Main & Supplemental Packages**: Download `B19-Builder-Main-v*.zip` and the matching `BH2017-LOCRENASCI-B19-Supplements-v*.zip` from [BH2017-LOCRENASCI-B19 Releases](https://github.com/ClearwSea/BH2017-LOCRENASCI-B19/releases/latest).
- **User-Provided Original Inputs**:
  - **CN 1.9 Client APK** (third-party reference video: [BV1UU4u6yE8R](https://www.bilibili.com/video/BV1UU4u6yE8R/))
  - **CN 2.4 Reference Client APK** (third-party reference video: [BV1zJ411N7Qz](https://www.bilibili.com/video/BV1zJ411N7Qz/))
  - **7.x PC Windows `StreamingAssets`** (directly containing `Audio/` and `Video/`; reference video: [BV1xCpPezEeM](https://www.bilibili.com/video/BV1xCpPezEeM/))
- **Outputs**: `B19-A32.apk` or `B19-X86.apk` (experimental) + same-build `client-videos.zip`.

For network checks, ARM32 / X86 requirements, disk space, signing keys, save backups, and troubleshooting, follow the [Universal Agent Guide](https://github.com/ClearwSea/BH-LOCRENASCI-Builder/blob/main/docs/agent-guide.en.md).
