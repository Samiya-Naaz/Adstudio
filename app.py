"""AdStudio: AI product ad generator (Demo Mode).

Sections: config, image helpers, generation, library storage, UI.
"""
import io
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageStat

# ---------------------------------------------------------------- Config
BASE_DIR = Path(__file__).resolve().parent
ASSETS = {
    "Food": BASE_DIR / "assets" / "food.jpg",
    "Drinks": BASE_DIR / "assets" / "drinks.jpg",
    "Cosmetics": BASE_DIR / "assets" / "cosmetics.jpg",
}
PROVIDERS = ["ChatGPT / OpenAI", "Gemini / Google"]
DEFAULT_TAGLINES = {
    "Food": "Made for your happy bite.",
    "Drinks": "Sip the sunshine.",
    "Cosmetics": "Your everyday glow.",
}
WIDTH = 1080            # width of every finished ad, in pixels
MAX_PIXELS = 25_000_000
MAX_LIBRARY = 30        # keeps one session's memory use small

# Off by default. Set ADSTUDIO_LOCAL_SAVE=1 only on your own computer:
# the local library is one shared folder, so it must not be used on a public app.
LOCAL_SAVE = os.environ.get("ADSTUDIO_LOCAL_SAVE") == "1"
LIBRARY_DIR = BASE_DIR / "library"
METADATA_FILE = LIBRARY_DIR / "metadata.json"


# ---------------------------------------------------------------- Image helpers
def load_upload(uploaded):
    """Return a safe RGBA image from an upload, or raise ValueError."""
    try:
        image = Image.open(io.BytesIO(uploaded.getvalue()))
        if image.format not in ("JPEG", "PNG"):
            raise ValueError("the file is not a real JPG or PNG")
        if image.width * image.height > MAX_PIXELS:
            raise ValueError("the image has too many pixels (limit 25 megapixels)")
        image.load()  # forces a full decode, so truncated files fail here
        return ImageOps.exif_transpose(image).convert("RGBA")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("the file is damaged or is not an image") from exc


def font(size):
    return ImageFont.load_default(size=size)  # ships with Pillow, works on any server


def clean_text(text):
    """Swap curly quotes and long dashes (common on phones) for plain ones."""
    return text.translate(str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"',
                                         "\u201d": '"', "\u2013": "-", "\u2014": "-"}))


def unsupported_characters(text):
    """Characters the built-in font would draw as empty boxes."""
    text_font = font(40)
    shape = lambda c: (text_font.getmask(c).size, bytes(text_font.getmask(c)))
    missing = shape("\U0010FFFF")
    return sorted({c for c in text if not c.isspace() and shape(c) == missing})


def wrap(draw, text, text_font, max_width):
    """Split text into lines that fit max_width, breaking very long words."""
    lines, line = [], ""
    for word in text.split():
        candidate = f"{line} {word}".strip()
        if draw.textlength(candidate, font=text_font) <= max_width:
            line = candidate
            continue
        if line:
            lines.append(line)
        line = ""
        for char in word:
            if draw.textlength(line + char, font=text_font) > max_width:
                lines.append(line)
                line = ""
            line += char
    return lines + [line] if line else lines


def edge_colour(image, top):
    """Average colour of the top or bottom strip, so added bands blend in."""
    box = (0, 0, image.width, 12) if top else (0, image.height - 12, image.width, image.height)
    return tuple(int(v) for v in ImageStat.Stat(image.crop(box)).mean[:3])


def text_colour(background):
    """Dark or light text, whichever contrasts more with the background."""
    def luminance(rgb):
        channels = [c / 255 for c in rgb]
        channels = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

    dark, light = (24, 24, 27), (255, 255, 255)
    bg = luminance(background)
    contrast = lambda c: (max(bg, luminance(c)) + 0.05) / (min(bg, luminance(c)) + 0.05)
    return max((dark, light), key=contrast)


def make_band(colour, text, size, logo=None):
    """A strip holding an optional logo and centred text."""
    text_font = font(size)
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    lines = wrap(measure, text, text_font, WIDTH - 140) if text else []
    line_height = int(size * 1.3)
    logo_height = logo.height + 32 if logo else 0
    gap = 24 if logo and lines else 0
    height = 36 + logo_height + gap + line_height * len(lines) + 36

    band = Image.new("RGB", (WIDTH, height), colour)
    draw = ImageDraw.Draw(band)
    y = 36
    if logo:
        plate_width = logo.width + 48
        x = (WIDTH - plate_width) // 2
        draw.rounded_rectangle((x, y, x + plate_width, y + logo_height), 20, fill="white")
        band.paste(logo, (x + 24, y + 16), logo)
        y += logo_height + gap
    for line in lines:
        draw.text((WIDTH / 2, y), line, font=text_font, fill=text_colour(colour), anchor="ma")
        y += line_height
    return band


def compose_ad(base, tagline="", description="", logo=None):
    """Add logo and tagline above the picture and the description below it.

    Separate bands mean the product in the picture is never covered.
    """
    picture = base.convert("RGB")
    picture = picture.resize((WIDTH, round(picture.height * WIDTH / picture.width)))
    if logo:
        logo = logo.copy()
        logo.thumbnail((300, 120))

    parts = []
    if tagline or logo:
        parts.append(make_band(edge_colour(picture, top=True), tagline, 62, logo))
    parts.append(picture)
    if description:
        parts.append(make_band(edge_colour(picture, top=False), description, 34))

    final = Image.new("RGB", (WIDTH, sum(p.height for p in parts)))
    y = 0
    for part in parts:
        final.paste(part, (0, y))
        y += part.height
    return final


def to_png(image):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


# ---------------------------------------------------------------- Generation
def build_request(category, provider, description, reference, tagline, short_text, logo):
    """The structured brief. A real API integration would receive exactly this."""
    return {
        "category": category,
        "provider": provider,
        "description": description.strip(),
        "reference_image": reference,  # PIL image or None
        "tagline": tagline,
        "short_description": short_text,
        "logo": logo,
    }


def generate_advertisement(request):
    """Return (base_image, generator_name).

    DEMO MODE: loads the pre-made sample for the category. It does not use the
    prompt or reference image and calls no AI service. To add a real API,
    replace the body, read the key from st.secrets and return the real
    generator name.
    """
    path = ASSETS[request["category"]]
    try:
        with Image.open(path) as sample:
            return sample.convert("RGB"), "Demo sample"
    except OSError as exc:
        raise RuntimeError(f"Sample image assets/{path.name} is missing or damaged.") from exc


# ---------------------------------------------------------------- Library storage
def read_local():
    if not METADATA_FILE.exists():
        return []
    try:
        items = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
        return [i for i in items if isinstance(i, dict) and "id" in i and "file" in i]
    except (OSError, ValueError, TypeError):
        try:  # keep the unreadable file for recovery instead of overwriting it
            METADATA_FILE.replace(METADATA_FILE.with_suffix(f".{uuid.uuid4().hex[:6]}.bak"))
        except OSError:
            pass
        st.warning("The library file could not be read. It was set aside as a .bak file.")
        return []


def write_local(items):
    LIBRARY_DIR.mkdir(exist_ok=True)
    temp = METADATA_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(items, indent=2), encoding="utf-8")
    temp.replace(METADATA_FILE)


def list_library():
    return read_local() if LOCAL_SAVE else st.session_state.library


def image_bytes(item):
    if not LOCAL_SAVE:
        return item.get("image")
    try:
        return (LIBRARY_DIR / Path(item["file"]).name).read_bytes()
    except OSError:
        return None


def save_creative(creative, rating):
    """Add the creative, or update its rating if it is already saved."""
    items = list_library()
    existing = next((i for i in items if i["id"] == creative["id"]), None)
    if existing:
        existing["rating"] = rating
    else:
        if len(items) >= MAX_LIBRARY:
            raise RuntimeError(f"The library is full ({MAX_LIBRARY}). Delete a creative first.")
        keys = ("id", "category", "provider", "generator", "description", "created")
        item = {k: creative[k] for k in keys} | {"rating": rating}
        if LOCAL_SAVE:
            item["file"] = f"{creative['id']}.png"
            LIBRARY_DIR.mkdir(exist_ok=True)
            (LIBRARY_DIR / item["file"]).write_bytes(creative["image"])
        else:
            item["image"] = creative["image"]
        items.insert(0, item)
    if LOCAL_SAVE:
        write_local(items)


def delete_creative(creative_id):
    items = list_library()
    remaining = [i for i in items if i["id"] != creative_id]
    if LOCAL_SAVE:
        try:
            write_local(remaining)
            for item in items:
                if item["id"] == creative_id:
                    (LIBRARY_DIR / Path(item["file"]).name).unlink(missing_ok=True)
        except OSError:
            st.session_state.flash = "Could not delete the creative from disk."
    else:
        st.session_state.library = remaining


# ---------------------------------------------------------------- UI
def stars(rating):
    return "★" * rating + "☆" * (5 - rating) if rating else "Not rated"


def file_name(item):
    return f"adstudio_{item['category'].lower()}_{item['id'][:6]}.png"


def brief_column():
    st.subheader("Creative brief")
    category = st.selectbox("Product category", list(ASSETS))
    provider = st.selectbox(
        "Image generation provider", PROVIDERS,
        help="Recorded as your intended provider. Demo Mode does not contact it.",
    )
    description = st.text_area(
        "Product and advertisement description *", height=130, max_chars=1000,
        placeholder="Frooti mango drink in yellow packaging, bright sunshine, yellow "
                    "background and a golden retriever beside the product.",
    )

    errors = []
    reference = None
    upload = st.file_uploader("Reference image (optional)", type=["jpg", "jpeg", "png"])
    if upload:
        try:
            reference = load_upload(upload)
            st.image(reference, caption="Reference preview (not used by Demo Mode)", width=220)
        except ValueError as exc:
            st.error(f"Reference image rejected: {exc}.")
            errors.append("Replace or remove the reference image.")

    st.markdown("**Customize**")
    use_tagline = st.checkbox("Include a tagline")
    tagline = ""
    if use_tagline:
        typed = st.text_input("Tagline", max_chars=60, placeholder="Leave empty for a ready-made tagline")
        tagline = clean_text(typed).strip() or DEFAULT_TAGLINES[category]

    use_logo = st.checkbox("Include a brand logo")
    logo = None
    if use_logo:
        logo_upload = st.file_uploader("Brand logo", type=["jpg", "jpeg", "png"])
        if not logo_upload:
            errors.append("Upload a logo, or untick the brand logo option.")
        else:
            try:
                logo = load_upload(logo_upload)
                st.image(logo, width=120)
            except ValueError as exc:
                st.error(f"Logo rejected: {exc}.")
                errors.append("Replace the logo.")

    use_text = st.checkbox("Include a short product description")
    short_text = ""
    if use_text:
        short_text = clean_text(st.text_input("Short product description", max_chars=140)).strip()
        if not short_text:
            errors.append("Type a short product description, or untick the option.")

    bad = unsupported_characters(tagline + short_text)
    if bad:
        errors.append(f"The ad font cannot draw: {' '.join(bad)}. Please use other characters.")

    if st.button("Generate Advertisement", type="primary", width="stretch"):
        if not description.strip():
            errors.insert(0, "Describe the product and advertisement first.")
        if errors:
            for message in errors:
                st.error(message)
            return
        request = build_request(category, provider, description, reference, tagline, short_text, logo)
        try:
            with st.spinner("Preparing your advertisement..."):
                base, generator = generate_advertisement(request)
                final = compose_ad(base, tagline, short_text, logo)
        except RuntimeError as exc:
            st.error(str(exc))
            return
        st.session_state.current = {
            "id": uuid.uuid4().hex,
            "image": to_png(final),
            "category": category,
            "provider": provider,
            "generator": generator,
            "description": request["description"],
            "tagline": tagline,
            "short_description": short_text,
            "logo": to_png(logo) if logo else None,
            "created": datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC"),
        }


def preview_column():
    st.subheader("Advertisement preview")
    current = st.session_state.current
    if not current:
        with st.container(border=True):
            st.markdown("#### Your ad will appear here")
            st.write("Fill in the brief, then click **Generate Advertisement**.")
        return

    st.warning(
        "**Demo Mode:** this is a pre-made sample for the category. It was not generated "
        f"by {current['provider']} and does not reflect your prompt or reference image."
    )
    st.image(current["image"], width=520)

    with st.container(border=True):
        st.markdown(f"**Intended provider:** {current['provider']}")
        if current["tagline"]:
            st.text(f"Tagline: {current['tagline']}")
        if current["short_description"]:
            st.text(f"Description: {current['short_description']}")
        if current["logo"]:
            st.image(current["logo"], caption="Brand logo", width=100)
        st.caption("To apply changes to the brief, click Generate Advertisement again.")

    st.download_button(
        "Download advertisement", current["image"], file_name(current), "image/png",
        width="stretch", on_click="ignore",
    )

    st.markdown("**Rate this creative**")
    choice = st.feedback("stars", key=f"rating_{current['id']}")
    rating = 0 if choice is None else choice + 1
    saved = next((i for i in list_library() if i["id"] == current["id"]), None)
    unchanged = saved is not None and saved["rating"] == rating
    label = "Saved to Library" if unchanged else "Update rating" if saved else "Save to Library"
    if st.button(label, disabled=unchanged, width="stretch"):
        try:
            save_creative(current, rating)
        except (OSError, RuntimeError) as exc:
            st.error(f"Could not save: {exc}")
        else:
            st.session_state.flash = "Library updated."
            st.rerun()


@st.dialog("Creative details", width="large")
def view_creative(item):
    data = image_bytes(item)
    if data:
        st.image(data, width="stretch")
    else:
        st.error("The image file for this creative is missing.")
    st.markdown(f"**{item['category']}** · {stars(item['rating'])}")
    st.caption(
        f"Intended provider: {item['provider']} · Actual source: {item['generator']} · {item['created']}"
    )
    st.text("Original prompt:")
    st.text(item["description"])


def library_section():
    st.divider()
    st.subheader("Creative library")
    if LOCAL_SAVE:
        st.caption("Local save is on: creatives are stored in the library/ folder on this computer.")
    else:
        st.info(
            "Your library is temporary and private to this browser session. Refreshing, closing "
            "the tab or an app restart clears it. Download anything you want to keep."
        )

    items = list_library()
    if not items:
        st.write("Nothing saved yet. Generate an ad and click **Save to Library**.")
        return

    for start in range(0, len(items), 3):
        for column, item in zip(st.columns(3), items[start:start + 3]):
            with column, st.container(border=True):
                data = image_bytes(item)
                if data:
                    st.image(data, width="stretch")
                else:
                    st.warning("Image file is missing.")
                st.markdown(f"**{item['category']}** · {stars(item['rating'])}")
                st.caption(f"Intended: {item['provider']} · {item['generator']}  \n{item['created']}")
                prompt = item["description"]
                st.text(prompt if len(prompt) <= 90 else prompt[:87] + "...")

                view, download, delete = st.columns(3)
                if view.button("View", key=f"view_{item['id']}", width="stretch"):
                    view_creative(item)
                download.download_button(
                    "Download", data or b"", file_name(item), "image/png",
                    key=f"download_{item['id']}", disabled=not data,
                    on_click="ignore", width="stretch",
                )
                delete.button(
                    "Delete", key=f"delete_{item['id']}", width="stretch",
                    on_click=delete_creative, args=(item["id"],),
                )


def main():
    st.set_page_config(page_title="AdStudio", page_icon="✨", layout="wide")
    st.session_state.setdefault("current", None)
    st.session_state.setdefault("library", [])

    st.title("AdStudio")
    st.caption("AI Product Ad Generator · **Demo Mode**: sample images, no AI model is called.")
    if message := st.session_state.pop("flash", None):
        st.toast(message)

    left, right = st.columns([2, 3], gap="large")
    with left:
        brief_column()
    with right:
        preview_column()
    library_section()


main()
