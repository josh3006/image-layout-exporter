import io
import math
import os
import subprocess
import tempfile
from functools import wraps

from flask import Flask, flash, redirect, render_template, request, send_file, session, url_for
from PIL import Image, ImageOps, UnidentifiedImageError
from docx import Document
from docx.shared import Inches, Pt
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-secret-change-me")

USERNAME = os.environ.get("APP_USERNAME", "admin")
PASSWORD = os.environ.get("APP_PASSWORD", "password123")
MAX_FILES = 40
MIN_IMAGES_PER_PAGE = 1
MAX_IMAGES_PER_PAGE = 12
PAGE_WIDTH_PX = 2480
PAGE_HEIGHT_PX = 3508
PAGE_MARGIN_PX = 48
CELL_GAP_PX = 10
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}


def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)

    return wrapped


def validate_per_page(raw_value):
    try:
        per_page = int(raw_value)
    except (TypeError, ValueError):
        raise ValueError(f"Images per page must be between {MIN_IMAGES_PER_PAGE} and {MAX_IMAGES_PER_PAGE}.")

    if per_page < MIN_IMAGES_PER_PAGE or per_page > MAX_IMAGES_PER_PAGE:
        raise ValueError(f"Images per page must be between {MIN_IMAGES_PER_PAGE} and {MAX_IMAGES_PER_PAGE}.")

    return per_page


def validate_output_format(raw_value):
    output_format = (raw_value or "").lower()
    if output_format not in {"pdf", "word"}:
        raise ValueError("Output format must be PDF or Word.")
    return output_format


def load_images(files):
    loaded_images = []

    if not files:
        raise ValueError("Select at least one image file.")

    if len(files) > MAX_FILES:
        raise ValueError(f"You can upload up to {MAX_FILES} images at a time.")

    for index, storage in enumerate(files, start=1):
        if not storage or not storage.filename:
            continue

        filename = secure_filename(storage.filename)
        extension = os.path.splitext(filename)[1].lower()
        if extension and extension not in ALLOWED_EXTENSIONS:
            raise ValueError(f"Unsupported file type: {filename}")

        image_bytes = storage.read()
        if not image_bytes:
            raise ValueError(f"File is empty: {filename}")

        try:
            with Image.open(io.BytesIO(image_bytes)) as image:
                corrected = ImageOps.exif_transpose(image)
                rgb_image = corrected.convert("RGB")
                loaded_images.append(
                    {
                        "name": filename or f"image-{index}.jpg",
                        "image": rgb_image.copy(),
                    }
                )
        except UnidentifiedImageError as exc:
            raise ValueError(f"Invalid image file: {filename}") from exc

    if not loaded_images:
        raise ValueError("Select at least one valid image file.")

    return loaded_images


def get_grid_dimensions(per_page):
    columns = math.ceil(math.sqrt(per_page))
    rows = math.ceil(per_page / columns)
    return rows, columns


def build_montage_pages(images, per_page):
    rows, columns = get_grid_dimensions(per_page)
    thumb_width = max(
        200,
        (PAGE_WIDTH_PX - (PAGE_MARGIN_PX * 2) - (CELL_GAP_PX * (columns - 1))) // columns,
    )
    thumb_height = max(
        200,
        (PAGE_HEIGHT_PX - (PAGE_MARGIN_PX * 2) - (CELL_GAP_PX * (rows - 1))) // rows,
    )
    page_images = []

    with tempfile.TemporaryDirectory(prefix="imglayout_") as tmp_dir:
        for page_number, page_index in enumerate(range(0, len(images), per_page), start=1):
            batch = images[page_index:page_index + per_page]
            input_paths = []

            for image_index, image_info in enumerate(batch, start=1):
                input_path = os.path.join(tmp_dir, f"page{page_number:03d}-img{image_index:02d}.jpg")
                image_info["image"].save(input_path, format="JPEG", quality=95)
                input_paths.append(input_path)

            montage_path = os.path.join(tmp_dir, f"page{page_number:03d}-montage.jpg")
            try:
                completed = subprocess.run(
                    [
                        "montage",
                        *input_paths,
                        "-font",
                        "DejaVu-Sans",
                        "-tile",
                        f"{columns}x{rows}",
                        "-geometry",
                        f"{thumb_width}x{thumb_height}+5+5",
                        "-background",
                        "white",
                        "-gravity",
                        "center",
                        "-quality",
                        "95",
                        montage_path,
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
            except FileNotFoundError as exc:
                raise RuntimeError("'montage' was not found. Install ImageMagick in the Linux environment.") from exc

            if completed.returncode != 0 or not os.path.exists(montage_path):
                stderr = completed.stderr.strip() or "Unknown montage error"
                raise RuntimeError(f"Failed to build image layout with montage. stderr: {stderr}")

            with Image.open(montage_path) as montage_image:
                page = Image.new("RGB", (PAGE_WIDTH_PX, PAGE_HEIGHT_PX), "white")
                offset_x = max((PAGE_WIDTH_PX - montage_image.width) // 2, 0)
                offset_y = max((PAGE_HEIGHT_PX - montage_image.height) // 2, 0)
                page.paste(montage_image.convert("RGB"), (offset_x, offset_y))
                page_images.append(page)

    return page_images


def build_pdf(page_images):
    rgb_pages = [page.convert("RGB") for page in page_images]
    output = io.BytesIO()
    first_page, remaining_pages = rgb_pages[0], rgb_pages[1:]
    first_page.save(output, format="PDF", save_all=True, append_images=remaining_pages, resolution=150.0)
    output.seek(0)
    return output


def build_word(page_images):
    document = Document()
    section = document.sections[0]
    section.page_width = Inches(8.27)
    section.page_height = Inches(11.69)
    section.top_margin = Inches(0.25)
    section.bottom_margin = Inches(0.25)
    section.left_margin = Inches(0.25)
    section.right_margin = Inches(0.25)

    base_style = document.styles["Normal"]
    base_style.font.name = "Calibri"
    base_style.font.size = Pt(10)

    picture_width = Inches(7.65)

    for page_number, page_image in enumerate(page_images):
        image_stream = io.BytesIO()
        page_image.save(image_stream, format="JPEG", quality=95)
        image_stream.seek(0)

        paragraph = document.add_paragraph()
        paragraph.add_run().add_picture(image_stream, width=picture_width)

        if page_number < len(page_images) - 1:
            document.add_page_break()

    output = io.BytesIO()
    document.save(output)
    output.seek(0)
    return output


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if username == USERNAME and password == PASSWORD:
            session["logged_in"] = True
            session["username"] = username
            return redirect(url_for("index"))
        flash("Invalid username or password.", "error")
    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/", methods=["GET"])
@login_required
def index():
    return render_template("index.html")


@app.route("/export", methods=["POST"])
@login_required
def export_document():
    files = request.files.getlist("images")

    try:
        per_page = validate_per_page(request.form.get("images_per_page"))
        output_format = validate_output_format(request.form.get("output_format"))
        images = load_images(files)
        page_images = build_montage_pages(images, per_page)
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    except RuntimeError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))

    if output_format == "pdf":
        output = build_pdf(page_images)
        return send_file(
            output,
            as_attachment=True,
            download_name=f"images-{per_page}-per-page.pdf",
            mimetype="application/pdf",
        )

    output = build_word(page_images)
    return send_file(
        output,
        as_attachment=True,
        download_name=f"images-{per_page}-per-page.docx",
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8082"))
    app.run(host="0.0.0.0", port=port, debug=False)
