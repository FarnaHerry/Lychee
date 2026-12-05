set -eu

HUXERUI_RESOURCE_SOURCE="$HUXERUI_CORE_BUILD_DIR/huxerui-ios/lychee/resources/package"
HUXERUI_RESOURCE_DESTINATION="$TARGET_BUILD_DIR/$UNLOCALIZED_RESOURCES_FOLDER_PATH/HuxerUI"
if [ ! -f "$HUXERUI_RESOURCE_SOURCE/huxerui/resources.bin" ]; then
  echo "error: HuxerUI resource package is missing: $HUXERUI_RESOURCE_SOURCE" >&2
  exit 1
fi

"${HUXERUI_CMAKE_EXECUTABLE:-cmake}" -E remove_directory "$HUXERUI_RESOURCE_DESTINATION"
"${HUXERUI_CMAKE_EXECUTABLE:-cmake}" -E make_directory "$HUXERUI_RESOURCE_DESTINATION"
"${HUXERUI_CMAKE_EXECUTABLE:-cmake}" -E copy_directory "$HUXERUI_RESOURCE_SOURCE" "$HUXERUI_RESOURCE_DESTINATION"

# Keep application and framework notices in the signed bundle's resources.
HUXERUI_LEGAL_DESTINATION="$TARGET_BUILD_DIR/$UNLOCALIZED_RESOURCES_FOLDER_PATH/Legal"
mkdir -p "$HUXERUI_LEGAL_DESTINATION/licenses"
cp "$HUXERUI_PROJECT_ROOT/LICENSE" "$HUXERUI_LEGAL_DESTINATION/LICENSE"
cp "$HUXERUI_PROJECT_ROOT/NOTICE" "$HUXERUI_LEGAL_DESTINATION/NOTICE"
cp "$HUXERUI_PROJECT_ROOT/licenses/HuxerUI.txt" "$HUXERUI_LEGAL_DESTINATION/licenses/HuxerUI.txt"

if [ -n "${HUXERUI_INTEGRATION_PLAN:-}" ]; then
  mkdir -p "$(dirname "$HUXERUI_INTEGRATION_PLAN")"
  {
    printf '{\n'
    printf '  "schema": 1,\n'
    printf '  "target": "%s",\n' "lychee"
    printf '  "artifact": "%s",\n' "$TARGET_BUILD_DIR/$EXECUTABLE_PATH"
    printf '  "bundle": "%s",\n' "$TARGET_BUILD_DIR/$WRAPPER_NAME"
    printf '  "bundleIdentifier": "%s"\n' "$PRODUCT_BUNDLE_IDENTIFIER"
    printf '}\n'
  } > "$HUXERUI_INTEGRATION_PLAN"
fi
