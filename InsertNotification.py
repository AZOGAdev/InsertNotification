import os
import sys
import datetime
import subprocess
import re
from PySide6 import QtWidgets
from PyPDF2 import PdfReader, PdfWriter


class PDFMergerApp(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("PDF Объединитель ЗЭПБ и уведомлений")
        self.setGeometry(300, 200, 750, 600)

        layout = QtWidgets.QVBoxLayout()

        # --- Кнопки выбора папок ---
        self.btn_main = QtWidgets.QPushButton("📁 Выбрать папку с ЗЭПБ")
        self.btn_insert = QtWidgets.QPushButton("📂 Выбрать папку с уведомлениями")
        self.btn_output = QtWidgets.QPushButton("💾 Выбрать папку для результата")

        self.label_main = QtWidgets.QLabel("Папка ЗЭПБ: не выбрана")
        self.label_insert = QtWidgets.QLabel("Папка уведомлений: не выбрана")
        self.label_output = QtWidgets.QLabel("Папка результата: не выбрана")

        # --- Чекбоксы для рекурсивного поиска ---
        self.checkbox_main_recursive = QtWidgets.QCheckBox("Искать ЗЭПБ в подпапках")
        self.checkbox_main_recursive.setChecked(True)

        self.checkbox_insert_recursive = QtWidgets.QCheckBox("Искать уведомления в подпапках")
        self.checkbox_insert_recursive.setChecked(True)

        # --- Прогресс и лог ---
        self.progress = QtWidgets.QProgressBar()
        self.log = QtWidgets.QTextEdit()
        self.log.setReadOnly(True)

        # --- Кнопки управления ---
        self.btn_run = QtWidgets.QPushButton("▶ Запустить объединение")
        self.btn_run.setEnabled(False)
        self.btn_open_output = QtWidgets.QPushButton("📂 Открыть папку с результатом")
        self.btn_open_output.setEnabled(False)

        # --- Компоновка ---
        layout.addWidget(self.btn_main)
        layout.addWidget(self.label_main)
        layout.addWidget(self.checkbox_main_recursive)
        layout.addSpacing(10)

        layout.addWidget(self.btn_insert)
        layout.addWidget(self.label_insert)
        layout.addWidget(self.checkbox_insert_recursive)
        layout.addSpacing(10)

        layout.addWidget(self.btn_output)
        layout.addWidget(self.label_output)
        layout.addSpacing(15)

        layout.addWidget(self.btn_run)
        layout.addSpacing(10)
        layout.addWidget(QtWidgets.QLabel("Ход выполнения:"))
        layout.addWidget(self.progress)
        layout.addWidget(QtWidgets.QLabel("Журнал обработки:"))
        layout.addWidget(self.log)
        layout.addWidget(self.btn_open_output)

        self.setLayout(layout)

        # --- Сигналы ---
        self.btn_main.clicked.connect(self.select_main_folder)
        self.btn_insert.clicked.connect(self.select_insert_folder)
        self.btn_output.clicked.connect(self.select_output_folder)
        self.btn_run.clicked.connect(self.run_merge)
        self.btn_open_output.clicked.connect(self.open_output_folder)

        # --- Переменные ---
        self.main_folder = ""
        self.insert_folder = ""
        self.output_folder = ""
        self.insert_dict = {}
        self.zepb_dict = {}

    # ----------------- Выбор папок -----------------
    def select_main_folder(self):
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Выберите папку с ЗЭПБ")
        if folder:
            recursive = self.checkbox_main_recursive.isChecked()
            self.main_folder = folder
            self.zepb_dict = self.build_zepb_dict(folder, recursive)
            self.label_main.setText(f"Папка ЗЭПБ: {folder} (найдено {len(self.zepb_dict)} файлов)")
            self.check_ready()

    def select_insert_folder(self):
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Выберите папку с уведомлениями")
        if folder:
            recursive = self.checkbox_insert_recursive.isChecked()
            self.insert_folder = folder
            self.insert_dict = self.build_insert_dict(folder, recursive)
            self.label_insert.setText(f"Папка уведомлений: {folder} (найдено {len(self.insert_dict)} файлов)")
            self.check_ready()

    def select_output_folder(self):
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Выберите папку для результата")
        if folder:
            self.output_folder = folder
            self.label_output.setText(f"Папка результата: {folder}")
            self.check_ready()

    def check_ready(self):
        if self.main_folder and self.insert_folder and self.output_folder:
            self.btn_run.setEnabled(True)

    # ----------------- Лог -----------------
    def log_message(self, text):
        self.log.append(text)
        QtWidgets.QApplication.processEvents()

    # ----------------- Извлечение кодов -----------------
    def extract_notification_code(self, filename):
        """
        Извлекает код из уведомления:
        - Если есть префикс (СК, УА, СПД и т.д.) → возвращает его с номером (СК-3601.25)
        - Если нет префикса → возвращает просто число (2192)
        """
        prefixes = ["СК", "УА", "СППК", "СПД", "РВС", "ПУ", "П", "ГЗУ"]

        # 1️⃣ Сначала ищем по префиксу
        pattern = r"(" + "|".join(prefixes) + r")-\d+(\.\d+)?"
        match = re.search(pattern, filename, re.IGNORECASE)
        if match:
            return match.group(0).upper()

        # 2️⃣ Если не найдено — пробуем просто число (например 2192.pdf)
        match = re.search(r"\b\d{3,}\b", filename)
        if match:
            return match.group(0)

        return None

    def extract_zepb_number(self, filename):
        """
        Извлекает число, идущее сразу после слова 'ЗЭПБ'
        """
        pattern = r"з.?э.?п.?б[^\d]*(\d+)"
        match = re.search(pattern, filename, re.IGNORECASE)
        if match:
            return match.group(1)
        return None

    # ----------------- Построение словарей -----------------
    def build_insert_dict(self, root_folder, recursive=True):
        insert_dict = {}
        walker = os.walk(root_folder) if recursive else [(root_folder, [], os.listdir(root_folder))]
        for root, _, files in walker:
            for f in files:
                if f.lower().endswith(".pdf"):
                    code = self.extract_notification_code(f)
                    if code and code not in insert_dict:
                        insert_dict[code] = os.path.join(root, f)
        return insert_dict

    def build_zepb_dict(self, root_folder, recursive=True):
        zepb_dict = {}
        walker = os.walk(root_folder) if recursive else [(root_folder, [], os.listdir(root_folder))]
        for root, _, files in walker:
            for f in files:
                if "зэпб" in f.lower() and f.lower().endswith(".pdf"):
                    number = self.extract_zepb_number(f)
                    if number and number not in zepb_dict:
                        zepb_dict[number] = os.path.join(root, f)
        return zepb_dict

    # ----------------- Основная обработка -----------------
    def run_merge(self):
        self.progress.setValue(0)
        self.log.clear()
        self.btn_open_output.setEnabled(False)

        total = len(self.insert_dict)
        if total == 0:
            self.log_message("❌ Не найдено ни одного уведомления.")
            return

        log_entries = []
        processed = 0

        for i, (notif_code, notif_path) in enumerate(self.insert_dict.items(), 1):
            QtWidgets.QApplication.processEvents()

            notif_num_match = re.search(r"\d+", notif_code)
            notif_num = notif_num_match.group(0) if notif_num_match else None

            matching_zepb = None

            # --- 1️⃣ Сначала ищем по полному коду (например 'СК-3601.25') ---
            for path in self.zepb_dict.values():
                if notif_code in os.path.basename(path).upper():
                    matching_zepb = path
                    break

            # --- 2️⃣ Если не нашли — ищем по номеру после ЗЭПБ ---
            if not matching_zepb and notif_num and notif_num in self.zepb_dict:
                matching_zepb = self.zepb_dict[notif_num]

            if not matching_zepb:
                msg = f"⚠️ Не найден ЗЭПБ для уведомления: {os.path.basename(notif_path)}"
                self.log_message(msg)
                log_entries.append(msg)
                self.progress.setValue(int(i / total * 100))
                continue

            try:
                notif_reader = PdfReader(notif_path)
                zepb_reader = PdfReader(matching_zepb)
                writer = PdfWriter()

                # Добавляем уведомление первым
                for page in notif_reader.pages:
                    writer.add_page(page)

                # Добавляем ЗЭПБ
                for page in zepb_reader.pages:
                    writer.add_page(page)

                output_filename = os.path.splitext(os.path.basename(matching_zepb))[0] + " (с увед).pdf"
                output_path = os.path.join(self.output_folder, output_filename)

                with open(output_path, "wb") as f_out:
                    writer.write(f_out)

                msg = f"✅ Объединено: {output_filename} ← уведомление {os.path.basename(notif_path)}"
                self.log_message(msg)
                log_entries.append(msg)
                processed += 1

            except Exception as e:
                msg = f"❌ Ошибка при обработке {notif_code}: {e}"
                self.log_message(msg)
                log_entries.append(msg)

            self.progress.setValue(int(i / total * 100))

        done_msg = f"\nГотово! ✅ Успешно объединено: {processed} из {total}"
        self.log_message(done_msg)
        log_entries.append(done_msg)

        timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        log_path = os.path.join(self.output_folder, f"log_{timestamp}.txt")
        with open(log_path, "w", encoding="utf-8") as log_file:
            log_file.write("\n".join(log_entries))

        self.log_message(f"\n🧾 Лог сохранён: {log_path}")
        self.btn_open_output.setEnabled(True)

    # ----------------- Открытие папки -----------------
    def open_output_folder(self):
        if os.path.exists(self.output_folder):
            subprocess.Popen(f'explorer "{self.output_folder}"')
        else:
            self.log_message("❌ Папка результата не найдена.")


if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    window = PDFMergerApp()
    window.show()
    sys.exit(app.exec())
