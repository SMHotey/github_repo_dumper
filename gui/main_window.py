import os
import shutil
import subprocess
from pathlib import Path

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFileDialog, QSpinBox, QCheckBox, QGroupBox,
    QMessageBox, QApplication, QRadioButton, QStackedWidget,
    QDialog, QListWidget, QListWidgetItem, QMenuBar, QMenu, QProgressBar
)
from PyQt6.QtCore import Qt, pyqtSlot, QUrl, QTimer
from PyQt6.QtGui import QAction, QDesktopServices

from core.config import AppConfig
from core.repo_processor import (
    RepoProcessor, MAX_FILE_SIZE_BYTES,
    DEFAULT_TEXT_EXTENSIONS, DEFAULT_IGNORE_DIRS
)
from gui.widgets import DropLineEdit, LogWidget, WorkerThread
from utils.helpers import is_github_url, is_gitlab_url, is_bitbucket_url


class FilePreviewDialog(QDialog):
    def __init__(self, files, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Выберите файлы для включения")
        self.setMinimumSize(600, 500)
        self.files = files
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        label = QLabel(f"Найдено {len(self.files)} файлов. Отметьте нужные:")
        layout.addWidget(label)

        self.list_widget = QListWidget()
        for file in sorted(self.files):
            item = QListWidgetItem(str(file))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.list_widget.addItem(item)
        layout.addWidget(self.list_widget)

        btn_layout = QHBoxLayout()
        select_all = QPushButton("Выбрать все")
        select_all.clicked.connect(lambda: self.set_all_checked(True))
        deselect_all = QPushButton("Снять все")
        deselect_all.clicked.connect(lambda: self.set_all_checked(False))
        ok_btn = QPushButton("OK")
        ok_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton("Отмена")
        cancel_btn.clicked.connect(self.reject)

        btn_layout.addWidget(select_all)
        btn_layout.addWidget(deselect_all)
        btn_layout.addStretch()
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

    def set_all_checked(self, checked):
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)

    def get_selected_files(self):
        selected = []
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                selected.append(self.files[i])
        return selected


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.config = AppConfig()
        self.current_dump_file = None
        self.worker = None
        self.clone_worker = None
        self.setWindowTitle("GitHub Repo Dumper")
        self.setMinimumSize(1000, 800)

        self.apply_theme()

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        self.create_menu()
        self.create_input_section(layout)
        self.create_options_section(layout)
        self.create_output_section(layout)
        self.create_log_section(layout)
        self.create_status_bar()

        self.load_settings()
        self.update_preview_checkbox_state()

    def apply_theme(self):
        theme = self.config.get_theme()
        if theme == "dark":
            self.setStyleSheet("""
                QMainWindow { background-color: #1e1e2f; }
                QLabel { color: #cdd6f4; }
                QLineEdit, QTextEdit, QSpinBox, QComboBox { 
                    background-color: #313244; 
                    color: #cdd6f4; 
                    border: 1px solid #45475a; 
                    border-radius: 4px; 
                    padding: 4px;
                }
                QPushButton { 
                    background-color: #89b4fa; 
                    color: #1e1e2f; 
                    border: none; 
                    border-radius: 4px; 
                    padding: 6px 12px;
                }
                QPushButton:hover { background-color: #b4befe; }
                QPushButton:disabled { background-color: #45475a; color: #6c7086; }
                QGroupBox { 
                    color: #cdd6f4; 
                    border: 1px solid #45475a; 
                    border-radius: 4px; 
                    margin-top: 8px; 
                }
                QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; }
                QProgressBar { 
                    background-color: #313244; 
                    border: none; 
                    border-radius: 4px; 
                    text-align: center; 
                }
                QProgressBar::chunk { background-color: #89b4fa; border-radius: 4px; }
                QRadioButton { color: #cdd6f4; }
                QCheckBox { color: #cdd6f4; }
                QMenuBar { background-color: #313244; color: #cdd6f4; }
                QMenuBar::item:selected { background-color: #45475a; }
                QMenu { background-color: #313244; color: #cdd6f4; }
                QMenu::item:selected { background-color: #45475a; }
            """)
        else:
            self.setStyleSheet("")

    def create_menu(self):
        menubar = self.menuBar()
        settings_menu = menubar.addMenu("Настройки")
        theme_menu = settings_menu.addMenu("Тема")
        dark_action = QAction("Темная", self)
        dark_action.triggered.connect(lambda: self.set_theme("dark"))
        light_action = QAction("Светлая", self)
        light_action.triggered.connect(lambda: self.set_theme("light"))
        theme_menu.addAction(dark_action)
        theme_menu.addAction(light_action)
        settings_menu.addSeparator()
        help_menu = menubar.addMenu("Помощь")
        about_action = QAction("О программе", self)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)

    def set_theme(self, theme):
        self.config.set_theme(theme)
        self.apply_theme()

    def show_about(self):
        QMessageBox.about(self, "О программе",
                          "GitHub Repo Dumper\nВерсия 2.0\n\n"
                          "Преобразует репозиторий в текстовый дамп для LLM.\n\n"
                          "Поддерживает:\n"
                          "• GitHub, GitLab, Bitbucket репозитории\n"
                          "• Локальные папки\n"
                          "• Фильтрацию файлов\n"
                          "• Сжатие кода\n"
                          "• Интеграцию с DeepSeek")

    def create_input_section(self, parent_layout):
        source_group = QGroupBox("Источник")
        source_layout = QVBoxLayout(source_group)

        radio_layout = QHBoxLayout()
        self.source_radio_github = QRadioButton("GitHub / GitLab / Bitbucket")
        self.source_radio_local = QRadioButton("Локальная папка")
        self.source_radio_github.setChecked(True)
        self.source_radio_github.toggled.connect(self.on_source_changed)
        self.source_radio_local.toggled.connect(self.on_source_changed)
        radio_layout.addWidget(self.source_radio_github)
        radio_layout.addWidget(self.source_radio_local)
        radio_layout.addStretch()
        source_layout.addLayout(radio_layout)

        self.source_stack = QStackedWidget()

        # Виджет для удаленного репозитория
        remote_widget = QWidget()
        remote_layout = QVBoxLayout(remote_widget)
        url_label = QLabel("URL репозитория:")
        self.url_edit = DropLineEdit()
        self.url_edit.setPlaceholderText("https://github.com/user/repo или перетащите сюда ссылку")
        self.url_edit.textChanged.connect(self.on_url_changed)
        remote_layout.addWidget(url_label)
        remote_layout.addWidget(self.url_edit)

        branch_layout = QHBoxLayout()
        branch_label = QLabel("Ветка (опционально):")
        self.branch_edit = QLineEdit()
        self.branch_edit.setPlaceholderText("main, develop, или оставьте пустым")
        branch_layout.addWidget(branch_label)
        branch_layout.addWidget(self.branch_edit)
        remote_layout.addLayout(branch_layout)

        clone_layout = QHBoxLayout()
        self.clone_btn = QPushButton("Клонировать в локальную папку...")
        self.clone_btn.clicked.connect(self.clone_repo_to_local)
        self.clone_btn.setEnabled(False)
        clone_layout.addStretch()
        clone_layout.addWidget(self.clone_btn)
        remote_layout.addLayout(clone_layout)

        self.source_stack.addWidget(remote_widget)

        # Виджет для локальной папки
        local_widget = QWidget()
        local_layout = QVBoxLayout(local_widget)
        local_path_layout = QHBoxLayout()
        self.local_path_edit = QLineEdit()
        self.local_path_edit.setPlaceholderText("C:/projects/myapp или /home/user/project")
        local_path_layout.addWidget(self.local_path_edit)
        local_browse_btn = QPushButton("Обзор...")
        local_browse_btn.clicked.connect(self.browse_local_folder)
        local_path_layout.addWidget(local_browse_btn)
        local_layout.addLayout(local_path_layout)
        self.source_stack.addWidget(local_widget)

        source_layout.addWidget(self.source_stack)
        parent_layout.addWidget(source_group)

    def on_source_changed(self):
        if self.source_radio_github.isChecked():
            self.source_stack.setCurrentIndex(0)
            self.config.set_source_type("github")
            self.on_url_changed(self.url_edit.text())
        else:
            self.source_stack.setCurrentIndex(1)
            self.config.set_source_type("local")
        self.update_preview_checkbox_state()

    def update_preview_checkbox_state(self):
        is_local = self.source_radio_local.isChecked()
        self.preview_check.setEnabled(is_local)
        if not is_local:
            self.preview_check.setChecked(False)
            self.preview_check.setText("Показывать предпросмотр файлов (только для локальных папок)")
        else:
            self.preview_check.setText("Показывать предпросмотр файлов перед созданием дампа")

    def on_url_changed(self, text):
        self.clone_btn.setEnabled(bool(text.strip()) and self.source_radio_github.isChecked())
        if text and self.source_radio_github.isChecked():
            processor = RepoProcessor()
            repo_name = processor.extract_repo_name(text)
            if repo_name:
                output_dir = self.config.get_output_dir()
                self.output_edit.setText(os.path.join(output_dir, f"{repo_name}_dump.txt"))

    def browse_local_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Выберите папку проекта")
        if folder:
            self.local_path_edit.setText(folder)
            repo_name = Path(folder).name
            output_dir = self.config.get_output_dir()
            self.output_edit.setText(os.path.join(output_dir, f"{repo_name}_dump.txt"))

    def clone_repo_to_local(self):
        url = self.url_edit.text().strip()
        if not url:
            QMessageBox.warning(self, "Ошибка", "Введите URL репозитория")
            return

        target_dir = QFileDialog.getExistingDirectory(
            self, "Выберите папку для клонирования",
            self.config.get_output_dir()
        )
        if not target_dir:
            return

        processor = RepoProcessor()
        repo_name = processor.extract_repo_name(url)
        clone_path = Path(target_dir) / repo_name

        if clone_path.exists():
            reply = QMessageBox.question(
                self, "Папка существует",
                f"Папка {clone_path} уже существует. Перезаписать?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                shutil.rmtree(clone_path, ignore_errors=True)
            else:
                return

        self.log_widget.clear()
        self.log_widget.append_log(f"Клонирование {url} в {clone_path}...")
        self.clone_btn.setEnabled(False)
        self.run_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)

        self.clone_worker = WorkerThread(
            self._clone_repo_worker,
            url, self.branch_edit.text().strip(), self.token_edit.text().strip(), clone_path
        )
        self.clone_worker.log_signal.connect(self.log_widget.append_log)
        self.clone_worker.finished_signal.connect(
            lambda success, msg: self._on_clone_finished(success, msg, clone_path)
        )
        self.clone_worker.start()

    def _clone_repo_worker(self, url, branch, token, target_path):
        if token:
            if url.startswith("https://"):
                url = url.replace("https://", f"https://{token}@")
            elif url.startswith("http://"):
                url = url.replace("http://", f"http://{token}@")

        cmd = ["git", "clone"]
        if branch:
            cmd.extend(["-b", branch])
        cmd.extend(["--depth", "1"])
        cmd.append(url)
        cmd.append(str(target_path))

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            if result.returncode != 0:
                raise Exception(result.stderr or result.stdout)
            self.clone_worker.log_signal.emit(f"Клонирование завершено: {target_path}")
            return True
        except Exception as e:
            self.clone_worker.log_signal.emit(f"Ошибка клонирования: {e}")
            raise

    def _on_clone_finished(self, success, message, clone_path):
        self.clone_btn.setEnabled(True)
        self.run_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        if success:
            self.source_radio_local.setChecked(True)
            self.local_path_edit.setText(str(clone_path))
            self.browse_local_folder()
            QMessageBox.information(
                self, "Клонирование завершено",
                f"Репозиторий склонирован в:\n{clone_path}\n\nТеперь используйте локальный режим."
            )
        else:
            QMessageBox.critical(self, "Ошибка клонирования", message)

    def create_options_section(self, parent_layout):
        group = QGroupBox("Настройки")
        layout = QVBoxLayout(group)

        token_layout = QHBoxLayout()
        token_label = QLabel("GitHub Token (для приватных репозиториев):")
        self.token_edit = QLineEdit()
        self.token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        token_layout.addWidget(token_label)
        token_layout.addWidget(self.token_edit)
        layout.addLayout(token_layout)

        ext_layout = QHBoxLayout()
        ext_label = QLabel("Доп. расширения:")
        self.ext_edit = QLineEdit()
        self.ext_edit.setPlaceholderText(".sol .tf .vue (через пробел)")
        ext_layout.addWidget(ext_label)
        ext_layout.addWidget(self.ext_edit)
        layout.addLayout(ext_layout)

        ignore_layout = QHBoxLayout()
        ignore_label = QLabel("Игнорировать папки:")
        self.ignore_edit = QLineEdit()
        self.ignore_edit.setPlaceholderText("docs scripts (через пробел)")
        ignore_layout.addWidget(ignore_label)
        ignore_layout.addWidget(self.ignore_edit)
        layout.addLayout(ignore_layout)

        size_layout = QHBoxLayout()
        size_label = QLabel("Макс. размер файла (МБ):")
        self.size_spin = QSpinBox()
        self.size_spin.setRange(0, 100)
        self.size_spin.setValue(MAX_FILE_SIZE_BYTES // (1024 * 1024))
        self.size_spin.setSuffix(" МБ")
        size_layout.addWidget(size_label)
        size_layout.addWidget(self.size_spin)
        size_layout.addStretch()
        layout.addLayout(size_layout)

        self.compress_check = QCheckBox("Сжимать код (удалять комментарии и лишние пробелы)")
        layout.addWidget(self.compress_check)

        self.preview_check = QCheckBox("Показывать предпросмотр файлов перед созданием дампа")
        layout.addWidget(self.preview_check)

        parent_layout.addWidget(group)

    def create_output_section(self, parent_layout):
        group = QGroupBox("Выходной файл")
        layout = QVBoxLayout(group)

        path_layout = QHBoxLayout()
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("Путь для сохранения дампа")
        browse_btn = QPushButton("Обзор...")
        browse_btn.clicked.connect(self.browse_output)
        path_layout.addWidget(self.output_edit)
        path_layout.addWidget(browse_btn)
        layout.addLayout(path_layout)

        self.run_btn = QPushButton("Создать дамп")
        self.run_btn.clicked.connect(self.start_processing)
        self.run_btn.setMinimumHeight(40)
        layout.addWidget(self.run_btn)

        self.deepseek_btn = QPushButton("Открыть в DeepSeek (скопировать дамп в буфер)")
        self.deepseek_btn.clicked.connect(self.open_in_deepseek)
        self.deepseek_btn.setEnabled(False)
        layout.addWidget(self.deepseek_btn)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        parent_layout.addWidget(group)

    def create_log_section(self, parent_layout):
        group = QGroupBox("Лог")
        layout = QVBoxLayout(group)
        self.log_widget = LogWidget()
        layout.addWidget(self.log_widget)
        parent_layout.addWidget(group)

    def create_status_bar(self):
        self.status_label = QLabel("Готов")
        self.statusBar().addWidget(self.status_label)

    def load_settings(self):
        source_type = self.config.get_source_type()
        if source_type == "github":
            self.source_radio_github.setChecked(True)
            self.url_edit.setText(self.config.get_last_repo())
            self.branch_edit.setText(self.config.get_branch())
        else:
            self.source_radio_local.setChecked(True)
            self.local_path_edit.setText(self.config.get_local_path())

        self.token_edit.setText(self.config.get_github_token())
        self.ext_edit.setText(self.config.get_extensions())
        self.ignore_edit.setText(self.config.get_ignore_dirs())
        self.size_spin.setValue(self.config.get_max_size_mb())
        self.compress_check.setChecked(self.config.get_compress_code())
        self.preview_check.setChecked(self.config.get_preview_files())

    def save_settings(self):
        if self.source_radio_github.isChecked():
            self.config.set_last_repo(self.url_edit.text())
            self.config.set_branch(self.branch_edit.text())
        else:
            self.config.set_local_path(self.local_path_edit.text())

        self.config.set_github_token(self.token_edit.text())
        self.config.set_extensions(self.ext_edit.text())
        self.config.set_ignore_dirs(self.ignore_edit.text())
        self.config.set_max_size_mb(self.size_spin.value())
        self.config.set_compress_code(self.compress_check.isChecked())
        self.config.set_preview_files(self.preview_check.isChecked())

        if self.output_edit.text():
            self.config.set_output_dir(os.path.dirname(self.output_edit.text()))

    def browse_output(self):
        default_name = "repo_dump.txt"
        if self.source_radio_github.isChecked() and self.url_edit.text():
            processor = RepoProcessor()
            repo_name = processor.extract_repo_name(self.url_edit.text())
            if repo_name:
                default_name = f"{repo_name}_dump.txt"
        elif self.source_radio_local.isChecked() and self.local_path_edit.text():
            repo_name = Path(self.local_path_edit.text()).name
            default_name = f"{repo_name}_dump.txt"

        file_path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить дамп как",
            os.path.join(self.config.get_output_dir(), default_name),
            "Text files (*.txt);;All files (*.*)"
        )
        if file_path:
            self.output_edit.setText(file_path)

    def start_processing(self):
        source_type = "github" if self.source_radio_github.isChecked() else "local"

        if source_type == "github":
            url = self.url_edit.text().strip()
            if not url:
                QMessageBox.warning(self, "Ошибка", "Введите URL репозитория")
                return

            if not (is_github_url(url) or is_gitlab_url(url) or is_bitbucket_url(url)):
                reply = QMessageBox.question(self, "Подтверждение",
                                             "Введенный URL не похож на GitHub/GitLab/Bitbucket репозиторий. Продолжить?",
                                             QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
                if reply != QMessageBox.StandardButton.Yes:
                    return

            branch = self.branch_edit.text().strip()
            token = self.token_edit.text().strip()
            extensions = self.ext_edit.text().split() if self.ext_edit.text() else []
            ignore_dirs = self.ignore_edit.text().split() if self.ignore_edit.text() else []
            max_size_mb = self.size_spin.value()
            max_size_bytes = max_size_mb * 1024 * 1024 if max_size_mb > 0 else 0
            compress = self.compress_check.isChecked()

            output_file = self.output_edit.text().strip()
            if not output_file:
                processor = RepoProcessor()
                repo_name = processor.extract_repo_name(url)
                output_dir = self.config.get_output_dir()
                output_file = os.path.join(output_dir, f"{repo_name}_dump.txt")
                self.output_edit.setText(output_file)

            self.save_settings()
            self.run_btn.setEnabled(False)
            self.deepseek_btn.setEnabled(False)
            self.progress_bar.setVisible(True)
            self.progress_bar.setValue(0)
            self.log_widget.clear()
            self.status_label.setText("Обработка...")
            self.current_dump_file = output_file

            self.worker = WorkerThread(
                self._process_github,
                url, output_file, branch, token,
                extensions, ignore_dirs, max_size_bytes, compress
            )
            self.worker.log_signal.connect(self.log_widget.append_log)
            self.worker.progress_signal.connect(self.update_progress)
            self.worker.finished_signal.connect(self.on_processing_finished)
            self.worker.start()

        else:  # local
            local_path = self.local_path_edit.text().strip()
            if not local_path:
                QMessageBox.warning(self, "Ошибка", "Укажите локальную папку")
                return

            if not Path(local_path).is_dir():
                QMessageBox.warning(self, "Ошибка", "Указанная папка не существует")
                return

            extensions = self.ext_edit.text().split() if self.ext_edit.text() else []
            ignore_dirs = self.ignore_edit.text().split() if self.ignore_edit.text() else []
            max_size_mb = self.size_spin.value()
            max_size_bytes = max_size_mb * 1024 * 1024 if max_size_mb > 0 else 0
            compress = self.compress_check.isChecked()
            preview = self.preview_check.isChecked()

            output_file = self.output_edit.text().strip()
            if not output_file:
                repo_name = Path(local_path).name
                output_dir = self.config.get_output_dir()
                output_file = os.path.join(output_dir, f"{repo_name}_dump.txt")
                self.output_edit.setText(output_file)

            self.save_settings()

            if preview:
                proc = RepoProcessor()
                exts = set(DEFAULT_TEXT_EXTENSIONS)
                if extensions:
                    for ext in extensions:
                        if not ext.startswith('.'):
                            ext = '.' + ext
                        exts.add(ext.lower())
                ignores = set(DEFAULT_IGNORE_DIRS)
                if ignore_dirs:
                    ignores.update(ignore_dirs)

                files = proc.collect_files(Path(local_path), exts, ignores, max_size_bytes)
                if not files:
                    QMessageBox.warning(self, "Нет файлов", "Не найдено текстовых файлов для обработки.")
                    return

                dialog = FilePreviewDialog(files, self)
                if dialog.exec() != QDialog.DialogCode.Accepted:
                    return

                selected_files = dialog.get_selected_files()
                if not selected_files:
                    QMessageBox.warning(self, "Нет файлов", "Вы не выбрали ни одного файла.")
                    return

                self.run_btn.setEnabled(False)
                self.deepseek_btn.setEnabled(False)
                self.progress_bar.setVisible(True)
                self.progress_bar.setValue(0)
                self.log_widget.clear()
                self.status_label.setText("Обработка...")
                self.current_dump_file = output_file

                self.worker = WorkerThread(
                    self._process_local_with_files,
                    selected_files, output_file, Path(local_path), compress
                )
                self.worker.log_signal.connect(self.log_widget.append_log)
                self.worker.progress_signal.connect(self.update_progress)
                self.worker.finished_signal.connect(self.on_processing_finished)
                self.worker.start()
            else:
                self.run_btn.setEnabled(False)
                self.deepseek_btn.setEnabled(False)
                self.progress_bar.setVisible(True)
                self.progress_bar.setValue(0)
                self.log_widget.clear()
                self.status_label.setText("Обработка...")
                self.current_dump_file = output_file

                self.worker = WorkerThread(
                    self._process_local,
                    local_path, output_file,
                    extensions, ignore_dirs, max_size_bytes, compress
                )
                self.worker.log_signal.connect(self.log_widget.append_log)
                self.worker.progress_signal.connect(self.update_progress)
                self.worker.finished_signal.connect(self.on_processing_finished)
                self.worker.start()

    def _process_github(self, url, output_file, branch, token, extensions, ignore_dirs, max_size, compress):
        processor = RepoProcessor(
            status_callback=lambda msg: self.worker.log_signal.emit(msg),
            progress_callback=lambda cur, total: self.worker.progress_signal.emit(cur, total)
        )
        processor.process(
            repo_url=url,
            output_file=output_file,
            branch=branch,
            extensions=extensions,
            ignore_dirs=ignore_dirs,
            max_size=max_size,
            token=token,
            compress=compress
        )

    def _process_local(self, local_path, output_file, extensions, ignore_dirs, max_size, compress):
        processor = RepoProcessor(
            status_callback=lambda msg: self.worker.log_signal.emit(msg),
            progress_callback=lambda cur, total: self.worker.progress_signal.emit(cur, total)
        )
        processor.process_local(
            local_path=local_path,
            output_file=output_file,
            extensions=extensions,
            ignore_dirs=ignore_dirs,
            max_size=max_size,
            compress=compress
        )

    def _process_local_with_files(self, files, output_file, root_dir, compress):
        processor = RepoProcessor(
            status_callback=lambda msg: self.worker.log_signal.emit(msg),
            progress_callback=lambda cur, total: self.worker.progress_signal.emit(cur, total)
        )
        processor.process_with_files(
            files=files,
            output_file=output_file,
            root_dir=root_dir,
            compress=compress
        )

    def update_progress(self, current, total):
        if total > 0:
            percent = int(current / total * 100)
            self.progress_bar.setValue(percent)
        else:
            self.progress_bar.setValue(0)

    @pyqtSlot(bool, str)
    def on_processing_finished(self, success, message):
        self.run_btn.setEnabled(True)
        self.progress_bar.setVisible(False)

        if self.worker:
            old_worker = self.worker
            self.worker = None
            QTimer.singleShot(0, old_worker.deleteLater)

        if success:
            self.status_label.setText("Готово")
            self.deepseek_btn.setEnabled(True)
            QMessageBox.information(self, "Успешно", message)
        else:
            self.status_label.setText("Ошибка")
            self.deepseek_btn.setEnabled(False)
            QMessageBox.critical(self, "Ошибка", message)

    def open_in_deepseek(self):
        if not self.current_dump_file or not Path(self.current_dump_file).exists():
            QMessageBox.warning(self, "Ошибка", "Дамп еще не создан или файл не найден.")
            return

        try:
            with open(self.current_dump_file, 'r', encoding='utf-8') as f:
                content = f.read()
            QApplication.clipboard().setText(content)
            QDesktopServices.openUrl(QUrl("https://chat.deepseek.com/"))
            QMessageBox.information(self, "Готово",
                                    "Содержимое дампа скопировано в буфер обмена.\n\n"
                                    "Перейдите на DeepSeek и вставьте текст (Ctrl+V).\n\n"
                                    f"Размер дампа: {len(content):,} символов")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось открыть файл: {e}")

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.worker.terminate()
        if self.clone_worker and self.clone_worker.isRunning():
            self.clone_worker.terminate()
        self.save_settings()
        event.accept()