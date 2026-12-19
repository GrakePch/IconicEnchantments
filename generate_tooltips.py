import json
import subprocess
import tempfile
import unicodedata
from pathlib import Path

lang_path = Path("assets/minecraft/lang")
font_path = Path("assets/minecraft/font")
textures_path = Path("assets/minecraft/textures")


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


def fetch_minecraft_languages():
    with tempfile.TemporaryDirectory(prefix="iconic-enchantments-") as tmp_dir:
        subprocess.run(
            [
                "git",
                "clone",
                "--depth",
                "1",
                "--filter=blob:none",
                "--sparse",
                "--single-branch",
                "--branch",
                "assets-json",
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

        return [
            (
                filename,
                json.loads((lang_dir / filename).read_text(encoding="utf-8")),
            )
            for filename in filenames
        ]


enchantment_textures = sorted(
    file
    for file in (textures_path / "font" / "enchantment").iterdir()
    if file.is_file() and file.suffix.lower() == ".png" and file.stem != "_atlas"
)

enchantments = [
    {
        "enchantment": texture.stem,
        "key": (
            "enchantment.minecraft."
            + enchantment_key_aliases.get(texture.stem, texture.stem)
        ),
        "character": chr(0xE000 + index),
    }
    for index, texture in enumerate(enchantment_textures)
]

languages = fetch_minecraft_languages()

for filename, translations in languages:
    enchantment_translations = {}

    for enchantment in enchantments:
        key = enchantment["key"]
        character = enchantment["character"]

        translation = translations.get(key)
        fallback = key.rsplit(".", 1)[-1].capitalize()
        text = translation if translation is not None else fallback

        direction_mark = "\u200f" if is_right_to_left(text) else ""

        enchantment_translations[key] = (
            f"{direction_mark}\u00a7f{character}\u00a7r {text}"
        )

    output_path = lang_path / filename

    content = json.dumps(
        enchantment_translations,
        ensure_ascii=False,
        indent=2,
    ).replace("\u200f", "\\u200f")

    output_path.write_text(
        content + "\n",
        encoding="utf-8",
    )

    print(f"Generated: {output_path}")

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

default_font_path = textures_path / "default.json"

default_font_path.write_text(
    json.dumps(
        {"providers": providers},
        ensure_ascii=False,
        indent=2,
    ).replace("\u200f", "\\u200f"),
    encoding="utf-8",
)

print(f"Generated: {default_font_path}")
