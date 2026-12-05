[app]

title = Focus and Wellness

package.name = focuswellness
package.domain = org.jon

source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,ttf,otf,json

version = 0.1

requirements = python3,kivy

orientation = portrait
fullscreen = 0

android.archs = arm64-v8a
android.api = 34
android.minapi = 24
android.build_tools_version = 34.0.0
android.accept_sdk_license = True

# Uncomment only if your app needs these permissions:
# android.permissions = INTERNET,VIBRATE,POST_NOTIFICATIONS

[buildozer]

log_level = 2
warn_on_root = 1
