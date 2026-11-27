# Mirror a public preview

Run these commands from a checkout of this public repository with Python 3.8+, curl, and the GitHub CLI. Use the exact version from the Cratefold downloads page. The default command downloads the public manifest, Windows installer, macOS ZIP, Android APK and corresponding FFmpeg source archive into a temporary directory. It checks each archive’s SHA-256 and byte count. This verification can run anonymously.

```sh
python3 tools/mirror_preview.py 0.17.1
```

To prepare a GitHub draft using the same verification, run the staging command. Inspect the draft’s release notes and assets on GitHub. The command preserves existing notes and resumes a partial draft when its existing asset sizes and GitHub digests match the public files.

```sh
python3 tools/mirror_preview.py 0.17.1 --stage
```

Publish after reviewing the draft. This publishes an immutable **prerelease** and keeps Cratefold’s per-platform stable update feeds under their existing release process.

```sh
python3 tools/mirror_preview.py 0.17.1 --publish
```

Run one mirror operation for a version at a time. After an interruption, rerun the same command. A completed prerelease verifies successfully on reruns. A conflicting or incomplete upload stops the command and identifies the affected file for review. Every invocation downloads the canonical files again.

Staging and publishing use the GitHub CLI’s credentials for this public repository. A fine-grained token scoped to `Prozqa/cratefold-releases` needs **Contents (write)** and **Administration (read)** to verify the immutable release setting. The repository owner enables immutable releases once in Settings. [GitHub immutability API](https://docs.github.com/en/rest/repos/repos#check-if-immutable-releases-are-enabled-for-a-repository) · [GitHub release assets](https://docs.github.com/en/rest/releases/assets)
