import os
import requests
from bs4 import BeautifulSoup
import json
import hashlib
import sys
import random
import concurrent.futures

from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QLabel,
    QLineEdit, QPushButton, QMessageBox, QProgressBar
)
from PySide6.QtCore import QThread, Signal, QUrl
from PySide6.QtGui import QDesktopServices


class DownloaderThread(QThread):
    progress = Signal(int)
    status = Signal(str)
    finished = Signal(str)

    def __init__(self, search_term, num_images):
        super().__init__()
        self.search_term = search_term
        self.num_images = num_images

    def run(self):
        folder = os.path.join(os.path.expanduser("~"), "Desktop", "images")
        os.makedirs(folder, exist_ok=True)

        search_term_clean = self.search_term.replace(" ", "+")
        url = f"https://www.bing.com/images/search?q={search_term_clean}&qft=+filterui:imagesize-large"

        headers = {"User-Agent": "Mozilla/5.0"}

        try:
            response = requests.get(url, headers=headers)
            soup = BeautifulSoup(response.text, "html.parser")

            image_elements = soup.find_all("a", class_="iusc")
            random.shuffle(image_elements)

            seen_hashes = set()
            downloaded = 0

            max_attempts = self.num_images * 10
            image_elements = image_elements[:max_attempts]

            def download_single(img):
                for _ in range(2):  # retry
                    try:
                        m = img.get("m")
                        m_json = json.loads(m)
                        img_url = m_json.get("murl")

                        if not img_url:
                            return None

                        img_res = requests.get(img_url, headers=headers, timeout=10)
                        data = img_res.content

                        if len(data) < 1500:
                            continue

                        img_hash = hashlib.md5(data).hexdigest()
                        if img_hash in seen_hashes:
                            return None

                        content_type = img_res.headers.get("Content-Type", "")
                        if "image" not in content_type:
                            continue

                        ext = content_type.split("/")[-1]
                        if ext == "jpeg":
                            ext = "jpg"
                        elif ext not in ["jpg", "png", "webp"]:
                            continue

                        seen_hashes.add(img_hash)
                        return (data, ext)

                    except:
                        continue

                return None

            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
                futures = [executor.submit(download_single, img) for img in image_elements]

                for future in concurrent.futures.as_completed(futures):
                    if downloaded >= self.num_images:
                        break

                    result = future.result()

                    if result:
                        data, ext = result

                        filename = os.path.join(
                            folder,
                            f"{self.search_term}_{downloaded + 1}.{ext}"
                        )

                        with open(filename, "wb") as f:
                            f.write(data)

                        downloaded += 1

                    # ✅ FIXED PROGRESS
                    percent = int((downloaded / self.num_images) * 100)
                    self.progress.emit(percent)
                    self.status.emit(f"Downloaded {downloaded}/{self.num_images}")

            # 🔥 EXTRA LOOP IF NEEDED
            if downloaded < self.num_images:
                self.status.emit("Fetching more images...")

                extra_elements = soup.find_all("a", class_="iusc")
                random.shuffle(extra_elements)

                for img in extra_elements:
                    if downloaded >= self.num_images:
                        break

                    result = download_single(img)

                    if result:
                        data, ext = result

                        filename = os.path.join(
                            folder,
                            f"{self.search_term}_{downloaded + 1}.{ext}"
                        )

                        with open(filename, "wb") as f:
                            f.write(data)

                        downloaded += 1

                        # ✅ PROGRESS UPDATE HERE TOO
                        percent = int((downloaded / self.num_images) * 100)
                        self.progress.emit(percent)
                        self.status.emit(f"Downloaded {downloaded}/{self.num_images}")

            self.finished.emit(f"Done! {downloaded} images saved ✔")

        except Exception as e:
            self.finished.emit(f"Error: {str(e)}")


class App(QWidget):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("🖼️ Advanced Image Scraper")
        self.setGeometry(200, 200, 420, 320)

        layout = QVBoxLayout()

        self.title = QLabel("Image Downloader")
        layout.addWidget(self.title)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Enter search term...")
        layout.addWidget(self.search_input)

        self.count_input = QLineEdit()
        self.count_input.setPlaceholderText("Number of images (default 5)")
        layout.addWidget(self.count_input)

        self.button = QPushButton("Download Images")
        self.button.clicked.connect(self.start_download)
        layout.addWidget(self.button)

        self.progress = QProgressBar()
        layout.addWidget(self.progress)

        self.status = QLabel("Idle")
        layout.addWidget(self.status)

        self.open_btn = QPushButton("Open Images Folder")
        self.open_btn.clicked.connect(self.open_folder)
        layout.addWidget(self.open_btn)

        self.setLayout(layout)

        # 🌙 Dark UI
        self.setStyleSheet("""
            QWidget {
                background-color: #1e1e1e;
                color: white;
                font-size: 14px;
            }
            QLineEdit {
                padding: 6px;
                border-radius: 5px;
                background-color: #2e2e2e;
                color: white;
            }
            QPushButton {
                background-color: #4CAF50;
                padding: 8px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QProgressBar {
                background-color: #2e2e2e;
                border-radius: 5px;
                text-align: center;
            }
            QProgressBar::chunk {
                background-color: #00c853;
            }
        """)

    def start_download(self):
        search = self.search_input.text()
        count = self.count_input.text()

        if not search:
            QMessageBox.warning(self, "Error", "Enter search term")
            return

        try:
            count = int(count)
        except:
            count = 5

        self.thread = DownloaderThread(search, count)
        self.thread.progress.connect(self.progress.setValue)
        self.thread.status.connect(self.status.setText)
        self.thread.finished.connect(self.download_finished)

        self.progress.setValue(0)
        self.status.setText("Starting...")
        self.thread.start()

    def download_finished(self, message):
        self.status.setText(message)
        QMessageBox.information(self, "Done", message)

    def open_folder(self):
        folder = os.path.join(os.path.expanduser("~"), "Desktop", "images")
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = App()
    window.show()
    sys.exit(app.exec())