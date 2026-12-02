#!/bin/sh
set -eu

TARGET_DIR="${TARGET_DIR:-/target}"
MODEL_DIR="/model"
STAGING_DIR="${TARGET_DIR}/.staging"

extract_json_string() {
  sed -n "s/^[[:space:]]*\"$1\"[[:space:]]*:[[:space:]]*\"\([^\"]*\)\".*/\1/p" "$2" | head -n 1
}

echo "Verifying model bundle checksums..."
(
  cd "${MODEL_DIR}"
  sha256sum -c SHA256SUMS.txt
)

mkdir -p "${TARGET_DIR}"
rm -rf "${STAGING_DIR}"
cp -a "${MODEL_DIR}/bundle" "${STAGING_DIR}"
chmod -R a+rX "${STAGING_DIR}"

rm -rf "${TARGET_DIR}/bundle"
mv "${STAGING_DIR}" "${TARGET_DIR}/bundle"

cp "${MODEL_DIR}/build_metadata.json" "${TARGET_DIR}/build_metadata.json.tmp"
chmod a+r "${TARGET_DIR}/build_metadata.json.tmp"
mv "${TARGET_DIR}/build_metadata.json.tmp" "${TARGET_DIR}/build_metadata.json"

version="$(extract_json_string version "${MODEL_DIR}/build_metadata.json")"
model_version="$(extract_json_string model_version "${MODEL_DIR}/build_metadata.json")"

echo "Installed student_model bundle into ${TARGET_DIR}/bundle (version=${version:-unknown}, model_version=${model_version:-unknown})"
exit 0
