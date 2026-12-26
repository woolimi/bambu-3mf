"""Where Bambu Studio is on this machine."""
from __future__ import annotations

import sys
from pathlib import Path

import bambu3mf as b

# where Bambu Studio is installed to, by sys.platform
PLACES = {
    "darwin": [Path("/Applications/BambuStudio.app"), Path.home() / "Applications" / "BambuStudio.app"],
    "win32": [Path("C:/Program Files/Bambu Studio")],
    "linux": [Path.home() / "apps" / "BambuStudio", Path.home() / "squashfs-root", Path("/opt/BambuStudio"), Path("/usr")],
}
# the command line and the profiles inside an installation: a macOS app, a Windows folder, an extracted AppImage, a
# Linux package
LAYOUTS = [("Contents/MacOS/BambuStudio", "Contents/Resources/profiles/BBL"),
           ("bambu-studio.exe", "resources/profiles/BBL"),
           ("AppRun", "resources/profiles/BBL"),
           ("bin/bambu-studio", "resources/profiles/BBL"),
           ("bin/bambu-studio", "share/BambuStudio/profiles/BBL")]
INSTALL = {
    "darwin": "Install Bambu Studio (Bambu Lab's download page, or `brew install --cask bambu-studio`) into /Applications",
    "win32": "Install Bambu Studio (Bambu Lab's download page, or `winget install Bambulab.Bambustudio`)",
    "linux": "Download the Bambu Studio AppImage (Bambu Lab's download page) and unpack it, as its profiles are read too:\n"
             "  chmod +x Bambu*.AppImage && ./Bambu*.AppImage --appimage-extract\n"
             "  mkdir -p ~/apps && mv squashfs-root ~/apps/BambuStudio\n",
}


def studio_in(root: Path) -> b.Studio | None:
    """The studio of an installation: its folder, its .app, or the program in it."""
    for folder in [root, *list(root.parents)[:3]] if root.is_file() else [root]:
        for app, profiles in LAYOUTS:
            if (folder / app).is_file() and (folder / profiles / "machine").is_dir():
                return b.Studio(folder / app, folder / profiles)
    return None


def find_studio(given: Path | None) -> b.Studio:
    """The studio at the path given, or in its usual place."""
    platform = sys.platform if sys.platform in PLACES else "linux"
    if given is not None and given.suffix.lower() == ".appimage":
        raise SystemExit(f"{given} is packed, and the profiles inside it are needed. Unpack it and give the folder:\n"
                         f"  \"{given}\" --appimage-extract\n  --studio squashfs-root")
    places = [given.expanduser().resolve()] if given is not None else PLACES[platform]
    for place in places:
        found = studio_in(place)
        if found:
            return found
    raise SystemExit(f"Bambu Studio not found in {', '.join(map(str, places))}.\n{INSTALL[platform]}, or give the place "
                     "it is in: --studio PATH (the .app, the folder or the program)")
