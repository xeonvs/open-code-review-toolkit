# Test a development wheel in GitLab

For an optional retest of a merged fix, download the `dev-retest-<commit>-<attempt>` artifact linked by the maintainer while signed in to GitHub. Extract it into an empty directory. In the summary for that same attempt, check the protected dev commit and copy the SHA-256 digest of `SHA256SUMS`. Transfer the files to a temporary GitLab test job through your usual CI artifact or file-transfer mechanism. The runner needs access to PyPI for runtime dependencies.

In a fresh Python virtual environment, from the extracted directory, run the following with the expected digest supplied as `RETEST_SUMS_SHA256` from the workflow summary:

```sh
set -eu
echo "${RETEST_SUMS_SHA256:?set the digest from the workflow summary}  SHA256SUMS" | sha256sum --check --strict -
sha256sum --check --strict SHA256SUMS
python -m pip install --isolated --require-hashes --only-binary=:all: --index-url https://pypi.org/simple -r runtime-requirements.txt
python -m pip install --isolated --no-index --no-deps --require-hashes -r wheel-requirement.txt
python -m pip check
ocr-ci --version
```

Use this environment for the review and posting steps. Keep the OCR binary and review settings from the original report. Report the toolkit version, the exit code and the observed outcome. Keep private repository contents and raw CI logs in your own environment.

## Requesting a bundle

Maintainers can run **Build artifacts** from protected `main` with **dev_retest** selected. The workflow resolves the protected `dev` tip once per attempt, records the commit, builds and smoke-tests the wheel and source distribution, and retains the bundle for two days. The local version suffix identifies the source commit. A fresh request can pick up later merges. This manual mode uses read-only repository access. Registry publication follows the separate release process.
