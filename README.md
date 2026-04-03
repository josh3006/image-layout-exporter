# Image Layout Exporter

A minimal Flask app that accepts multiple image files and exports them as either:

- `PDF` with 3 or 4 images per page
- `Word (.docx)` with 3 or 4 images per page

The app includes the same simple login flow as the earlier tools, but with an upgraded login page and a more polished UI. Image page layouts are rendered with Linux `montage` from ImageMagick for cleaner sheet-style output.

## Features

- Session-based login
- Supports `jpg`, `jpeg`, `png`, `webp`, `bmp`, `gif`, `tif`, `tiff`
- Keeps the image order from the file picker
- Exports up to 40 images per batch
- Linux-friendly container setup using ImageMagick `montage` for page composition

## Default login

- Username: `admin`
- Password: `password123`

## Quick start with Docker

Build:

```bash
docker build -t image-layout-exporter .
```

Run:

```bash
docker run -d --restart unless-stopped -p 8082:8082 --name image-layout-exporter image-layout-exporter
```

Open:

- http://localhost:8082

## Environment variables

- `APP_USERNAME`: default `admin`
- `APP_PASSWORD`: default `password123`
- `FLASK_SECRET_KEY`: secret for Flask sessions
- `PORT`: default `8082`

## Local development

```powershell
pip install -r requirements.txt
$env:FLASK_SECRET_KEY="dev"
$env:APP_USERNAME="admin"
$env:APP_PASSWORD="password123"
python app.py
```

## Notes

- PDF output is built from montage-composed page images on fixed A4 portrait sheets.
- Word output uses the same montage-composed pages, inserted one page image per document page.
- The container installs ImageMagick, so `montage` is available inside Linux.
