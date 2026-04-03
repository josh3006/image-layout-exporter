import io
import math
import os
from functools import wraps

from flask import Flask, flash, redirect, render_template, request, send_file, session, url_for
from PIL import Image, ImageOps, UnidentifiedImageError
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-secret-change-me")

USERNAME = os.environ.get("APP_USERNAME", "admin")
PASSWORD = os.environ.get("APP_PASSWORD", "password123")
MAX_FILES = 40
MIN_IMAGES_PER_PAGE = 1
MAX_IMAGES_PER_PAGE = 12
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}


def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)

    return wrapped


def fit_inside(source_width, source_height, max_width, max_height):
    ratio = min(max_width / source_width, max_height / source_height)
    return source_width * ratio, source_height * ratio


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


def build_pdf(images, per_page):
    page_width, page_height = A4
    margin = 36
    gap = 18
    rows, columns = get_grid_dimensions(per_page)
    usable_width = page_width - (margin * 2) - (gap * (columns - 1))
    usable_height = page_height - (margin * 2) - (gap * (rows - 1))
    slot_width = usable_width / columns
    slot_height = usable_height / rows

    output = io.BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)

    for page_index in range(0, len(images), per_page):
        page_images = images[page_index:page_index + per_page]

        for slot_index in range(per_page):
            col = slot_index % columns
            row = slot_index // columns
            x = margin + col * (slot_width + gap)
            y = page_height - margin - ((row + 1) * slot_height) - (row * gap)

            pdf.setFillColorRGB(0.96, 0.97, 0.99)
            pdf.roundRect(x, y, slot_width, slot_height, 16, fill=1, stroke=0)

            if slot_index >= len(page_images):
                continue

            image = page_images[slot_index]["image"]
            draw_width, draw_height = fit_inside(
                image.size[0],
                image.size[1],
                slot_width - 20,
                slot_height - 20,
            )
            draw_x = x + (slot_width - draw_width) / 2
            draw_y = y + (slot_height - draw_height) / 2

            image_stream = io.BytesIO()
            image.save(image_stream, format="JPEG", quality=90)
            image_stream.seek(0)

            pdf.drawImage(
                ImageReader(image_stream),
                draw_x,
                draw_y,
                width=draw_width,
                height=draw_height,
                preserveAspectRatio=True,
                anchor="c",
            )

        pdf.showPage()

    pdf.save()
    output.seek(0)
    return output


def build_word(images, per_page):
    document = Document()
    section = document.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width = Inches(11.69)
    section.page_height = Inches(8.27)
    section.top_margin = Inches(0.4)
    section.bottom_margin = Inches(0.4)
    section.left_margin = Inches(0.45)
    section.right_margin = Inches(0.45)

    base_style = document.styles["Normal"]
    base_style.font.name = "Calibri"
    base_style.font.size = Pt(10)

    rows, columns = get_grid_dimensions(per_page)
    usable_width_inches = 11.69 - 0.45 - 0.45
    usable_height_inches = 8.27 - 0.4 - 0.4
    gap_inches = 0.18
    cell_width = (usable_width_inches - (gap_inches * (columns - 1))) / columns
    cell_height = (usable_height_inches - (gap_inches * (rows - 1))) / rows
    picture_width = Inches(max(cell_width - 0.28, 0.8))
    total_pages = math.ceil(len(images) / per_page)

    for page_number, page_index in enumerate(range(0, len(images), per_page)):
        page_images = images[page_index:page_index + per_page]
        table = document.add_table(rows=rows, cols=columns)
        table.autofit = False

        for row in table.rows:
            row.height = Inches(cell_height)
            for cell in row.cells:
                cell.width = Inches(cell_width)
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

        for slot_index in range(per_page):
            cell = table.cell(slot_index // columns, slot_index % columns)
            paragraph = cell.paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

            if slot_index >= len(page_images):
                continue

            image_stream = io.BytesIO()
            page_images[slot_index]["image"].save(image_stream, format="JPEG", quality=90)
            image_stream.seek(0)
            paragraph.add_run().add_picture(image_stream, width=picture_width)

        if page_number < total_pages - 1:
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
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))

    if output_format == "pdf":
        output = build_pdf(images, per_page)
        return send_file(
            output,
            as_attachment=True,
            download_name=f"images-{per_page}-per-page.pdf",
            mimetype="application/pdf",
        )

    output = build_word(images, per_page)
    return send_file(
        output,
        as_attachment=True,
        download_name=f"images-{per_page}-per-page.docx",
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8082"))
    app.run(host="0.0.0.0", port=port, debug=False)
