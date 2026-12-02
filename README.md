# Gallery DL — Soul Reaper Edition (Android, v0.7)

Android version of the app. Scan a series page, load a .txt of chapter links or paste links,
then download. Images are saved into your phone gallery: Pictures/Gallery DL/<Series>/<Chapter>/001.jpg
Needs Android 10 or newer. (Original artwork in Bleach's colours; not official Bleach art.)

## Get the APK (no coding, free) — build it on GitHub
1. Make a free account at github.com and create a new repository (any name).
2. Upload the CONTENTS of this folder to it (the files themselves, not the folder).
   Make sure `buildozer.spec` is at the top level of the repo.
3. The folder `.github/workflows/build-apk.yml` must be uploaded too.
   If your upload skipped the hidden `.github` folder: click Add file > Create new file, type
   `.github/workflows/build-apk.yml` as the name, and paste the text from
   `build-apk.yml.copy_me_if_github_folder_missing.txt`.
4. Open the repo's Actions tab > "Build Android APK" > Run workflow. The first build takes 20-40 minutes.
5. When it turns green, open the run, download the `Gallery-DL-APK` artifact (a zip), unzip it.
6. Send the .apk to your phone, tap it, allow "install unknown apps" when asked.

## Using it
- SCAN: paste the series page URL. Or LOAD .TXT / PASTE LINKS: one chapter link per line
  (see chapters_example.txt). Lists are more reliable than scanning.
- Check the From/To range, optionally set a series name, press RELEASE. SEAL stops it.
- Keep the app open while downloading (the screen stays awake during a download).
- Re-running skips images already saved.

Pages that load images only with JavaScript will report "no images found".
403/429 responses are reported, not bypassed. Use only sites/images you have permission to download.

## Test on a computer
pip install kivy certifi, then python main.py (saves to ~/Pictures/Gallery DL).
