import argparse
import json
import re
import subprocess
import tempfile
import unicodedata
from pathlib import Path
from urllib.request import urlopen

DEFAULT_VERSION = "26.4.1"
ICON_CODEPOINT_START = 0xEFA1
ICON_CODEPOINT_END = 0xEFFF

assets = Path(__file__).resolve().parent / "assets" / "minecraft"
lang_path = assets / "lang"
font_path = assets / "font"
textures_path = assets / "textures"


enchantment_key_aliases = {
    "curse_of_binding": "binding_curse",
    "curse_of_vanishing": "vanishing_curse",
}


def is_right_to_left(text):
    for char in text:
        codepoint = ord(char)

        if (
            0x0590 <= codepoint <= 0x08FF
            or 0xFB1D <= codepoint <= 0xFDFF
            or 0xFE70 <= codepoint <= 0xFEFF
            or 0x10E80 <= codepoint <= 0x10EFF
            or 0x1E800 <= codepoint <= 0x1EEFF
        ):
            return True

        if unicodedata.category(char).startswith("L"):
            return False

    return False


def fetch_minecraft_languages(version):
    if version == "latest":
        manifest = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
        with urlopen(manifest, timeout=30) as response:
            version = json.load(response)["latest"]["release"]

    tag = f"{version}-assets-json"
    print(f"Fetching misode/mcmeta tag {tag}", flush=True)
    with tempfile.TemporaryDirectory(prefix="iconic-enchantments-") as tmp_dir:
        subprocess.run(
            [
                "git",
                "-c",
                "advice.detachedHead=false",
                "clone",
                "--depth",
                "1",
                "--filter=blob:none",
                "--sparse",
                "--single-branch",
                "--branch",
                tag,
                "https://github.com/misode/mcmeta.git",
                tmp_dir,
            ],
            check=True,
        )

        subprocess.run(
            [
                "git",
                "-C",
                tmp_dir,
                "sparse-checkout",
                "set",
                "assets/minecraft/lang",
            ],
            check=True,
        )

        lang_dir = Path(tmp_dir) / "assets" / "minecraft" / "lang"

        filenames = sorted(
            file.name
            for file in lang_dir.iterdir()
            if file.is_file()
            and file.suffix == ".json"
            and file.name != "deprecated.json"
        )

        if "en_us.json" not in filenames:
            raise ValueError(f"Missing English translations in {tag}")

        return {
            filename: json.loads((lang_dir / filename).read_text(encoding="utf-8"))
            for filename in filenames
        }


def write_json(path, data):
    content = json.dumps(data, ensure_ascii=False, indent=2).replace("\u200f", "\\u200f")
    path.write_bytes((content + "\n").encode("utf-8"))
    print(f"Generated: {path}")


def generate(version):
    enchantment_textures = sorted(
        file
        for file in (textures_path / "font" / "enchantment").iterdir()
        if file.is_file() and file.suffix.lower() == ".png" and file.stem != "_atlas"
    )

    if not enchantment_textures:
        raise ValueError("No enchantment textures found")
    if len(enchantment_textures) > ICON_CODEPOINT_END - ICON_CODEPOINT_START + 1:
        raise ValueError("Enchantment icon codepoint range exhausted")

    enchantments = [
        {
            "enchantment": texture.stem,
            "key": (
                "enchantment.minecraft."
                + enchantment_key_aliases.get(texture.stem, texture.stem)
            ),
            "character": chr(ICON_CODEPOINT_START + index),
        }
        for index, texture in enumerate(enchantment_textures)
    ]

    languages = fetch_minecraft_languages(version)
    lang_path.mkdir(parents=True, exist_ok=True)
    font_path.mkdir(parents=True, exist_ok=True)

    for filename, translations in languages.items():
        enchantment_translations = {}

        for enchantment in enchantments:
            key = enchantment["key"]
            character = enchantment["character"]

            fallback = languages["en_us.json"].get(
                key, key.rsplit(".", 1)[-1].replace("_", " ").title()
            )
            text = translations.get(key, fallback)

            direction_mark = "\u200f" if is_right_to_left(text) else ""

            enchantment_translations[key] = (
                f"{direction_mark}\u00a7f{character}\u00a7r {text}"
            )

        write_json(lang_path / filename, enchantment_translations)

    # Older versions may have fewer locales. Only prune generated tooltip files.
    generated_keys = {item["key"] for item in enchantments}
    for path in lang_path.glob("*.json"):
        if path.name in languages:
            continue
        entries = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(entries, dict) and entries.keys() == generated_keys and all(
            isinstance(value, str) and re.match(r"^\u200f?§f[\ue000-\uf8ff]§r ", value)
            for value in entries.values()
        ):
            path.unlink()
            print(f"Removed obsolete locale: {path.name}")

    providers = [
        {
            "type": "space",
            "advances": {
                "\u200f": 0,
            },
        }
    ]

    for enchantment in enchantments:
        providers.append(
            {
                "type": "bitmap",
                "file": f"minecraft:font/enchantment/{enchantment['enchantment']}.png",
                "ascent": 8,
                "height": 8,
                "chars": [enchantment["character"]],
            }
        )

    write_json(font_path / "default.json", {"providers": providers})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate Minecraft tooltip translations and the matching bitmap font.",
        epilog="Switching versions removes generated locales absent from the selected version.",
    )
    parser.add_argument(
        "--version",
        default=DEFAULT_VERSION,
        help="Minecraft version matching an mcmeta tag, or latest for the latest "
             "release (default: %(default)s)",
    )
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.version):
        parser.error("Invalid Minecraft version")
    try:
        generate(args.version)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Generation failed for {args.version}: {error}\n")
