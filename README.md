# Image Layout Exporter

A minimal Flask app that accepts multiple image files and exports them as either:

- `PDF` with 3 or 4 images per page
- `Word (.docx)` with 3 or 4 images per page

The app includes the same simple login flow as the earlier tools, but with an upgraded login page and a more polished UI.

## Features

- Session-based login
- Supports `jpg`, `jpeg`, `png`, `webp`, `bmp`, `gif`, `tif`, `tiff`
- Keeps the image order from the file picker
- Exports up to 40 images per batch
- Linux-friendly container setup with no GUI office dependency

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

- PDF output uses a fixed A4 portrait page and a 2 x 2 image grid.
- Word output uses landscape A4 and the same 2 x 2 grid.
- When you choose 3 images per page, one grid slot is intentionally left empty.
