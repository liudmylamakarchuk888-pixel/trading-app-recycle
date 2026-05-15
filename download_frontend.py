#!/usr/bin/env python3
"""
Small local web UI for downloading the downloads directory as a passworded zip.
"""

from __future__ import annotations

import argparse
import html
import shutil
import subprocess
import tempfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent
DOWNLOADS_DIR = ROOT / "downloads"
ZIP_PASSWORD = "123"


INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Download Zip</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f6f7f9;
      --panel: #ffffff;
      --text: #1f2933;
      --muted: #65748b;
      --border: #d8dee7;
      --primary: #0f766e;
      --primary-hover: #0b635d;
      --danger: #b42318;
    }

    * {
      box-sizing: border-box;
    }

    body {
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
      background: var(--bg);
      color: var(--text);
      font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }

    main {
      width: min(92vw, 440px);
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 28px;
      box-shadow: 0 18px 50px rgba(31, 41, 51, 0.08);
    }

    h1 {
      margin: 0 0 8px;
      font-size: 1.45rem;
      font-weight: 700;
      line-height: 1.2;
    }

    p {
      margin: 0;
      color: var(--muted);
      line-height: 1.5;
    }

    dl {
      display: grid;
      grid-template-columns: auto 1fr;
      gap: 8px 14px;
      margin: 24px 0;
      padding: 14px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: #fbfcfd;
    }

    dt {
      color: var(--muted);
      font-size: 0.9rem;
    }

    dd {
      margin: 0;
      min-width: 0;
      overflow-wrap: anywhere;
      font-weight: 600;
    }

    button {
      width: 100%;
      min-height: 46px;
      border: 0;
      border-radius: 8px;
      background: var(--primary);
      color: white;
      font: inherit;
      font-weight: 700;
      cursor: pointer;
    }

    button:hover {
      background: var(--primary-hover);
    }

    button:disabled {
      cursor: wait;
      opacity: 0.72;
    }

    #status {
      min-height: 24px;
      margin-top: 14px;
      font-size: 0.95rem;
    }

    #status.error {
      color: var(--danger);
    }
  </style>
</head>
<body>
  <main>
    <h1>Downloads Zip</h1>
    <p>Create and download a password-protected zip of the downloads folder.</p>

    <button id="downloadButton" type="button">Download ZIP</button>
    <p id="status" role="status" aria-live="polite"></p>
  </main>

  <script>
    const button = document.getElementById("downloadButton");
    const status = document.getElementById("status");

    button.addEventListener("click", () => {
      button.disabled = true;
      status.className = "";
      status.textContent = "Preparing zip...";

      const link = document.createElement("a");
      link.href = "/download.zip";
      link.download = "downloads.zip";
      document.body.appendChild(link);
      link.click();
      link.remove();

      window.setTimeout(() => {
        button.disabled = false;
        status.textContent = "Download started.";
      }, 1800);
    });
  </script>
</body>
</html>
"""


class DownloadZipHandler(BaseHTTPRequestHandler):
    server_version = "DownloadZipServer/1.0"

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            self.write_html(INDEX_HTML)
            return
        if path == "/download.zip":
            self.write_zip()
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def log_message(self, format: str, *args: object) -> None:
        print(f"{self.address_string()} - {format % args}")

    def write_html(self, body: str) -> None:
        payload = body.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def write_zip(self) -> None:
        if not DOWNLOADS_DIR.is_dir():
            self.send_error(
                HTTPStatus.NOT_FOUND,
                f"Folder not found: {html.escape(str(DOWNLOADS_DIR))}",
            )
            return

        if shutil.which("zip") is None:
            self.send_error(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                "The system zip command is required to create password-protected zip files.",
            )
            return

        temp_dir = Path(tempfile.mkdtemp(prefix="downloads-zip-"))
        zip_path = temp_dir / "downloads.zip"

        try:
            result = subprocess.run(
                ["zip", "-r", "-P", ZIP_PASSWORD, str(zip_path), DOWNLOADS_DIR.name],
                cwd=ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            if result.returncode != 0:
                message = result.stderr.strip() or result.stdout.strip() or "zip command failed"
                self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR, html.escape(message))
                return

            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", 'attachment; filename="downloads.zip"')
            self.send_header("Content-Length", str(zip_path.stat().st_size))
            self.end_headers()

            with zip_path.open("rb") as zip_file:
                try:
                    shutil.copyfileobj(zip_file, self.wfile)
                except (BrokenPipeError, ConnectionResetError):
                    print("Client disconnected before the zip download finished.")
        finally:
            zip_path.unlink(missing_ok=True)
            temp_dir.rmdir()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve a simple downloads zip frontend.")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind.")
    parser.add_argument("--port", default=8000, type=int, help="Port to bind.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    server = ThreadingHTTPServer((args.host, args.port), DownloadZipHandler)
    print(f"Serving downloads zip frontend at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
