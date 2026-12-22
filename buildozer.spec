[app]
title = Remote Link
package.name = remotelink
package.domain = org.example
source.dir = .
source.include_exts = py
source.exclude_patterns = pc.py,relay.py
version = 0.1
requirements = python3,kivy,cryptography,pyjnius
android.permissions = INTERNET
android.accept_sdk_license = True
android.archs = arm64-v8a
[buildozer]
log_level = 2
