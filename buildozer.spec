[app]
title = Gallery DL
package.name = gallerydl
package.domain = org.souldl
source.dir = .
source.include_exts = py,png,jpg,kv,txt
source.exclude_dirs = .github,bin,.buildozer
version = 0.7
requirements = python3,kivy==2.3.0,pyjnius,android,androidstorage4kivy,certifi,openssl
orientation = portrait
fullscreen = 0
icon.filename = %(source.dir)s/assets/icon.png
presplash.filename = %(source.dir)s/assets/icon.png
android.presplash_color = #0B0B0D
android.permissions = INTERNET
android.api = 33
android.minapi = 29
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
