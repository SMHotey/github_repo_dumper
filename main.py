#!/usr/bin/env python3
"""
GitHub Repo Dumper - Преобразование репозиториев в текстовый дамп для LLM
"""

import sys
from PyQt6.QtWidgets import QApplication
from gui.main_window import MainWindow

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("GitHub Repo Dumper")
    app.setOrganizationName("RepoDumper")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()