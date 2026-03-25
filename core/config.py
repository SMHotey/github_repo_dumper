import os
from PyQt6.QtCore import QSettings

class AppConfig:
    def __init__(self):
        self.settings = QSettings("GitHubRepoDumper", "RepoDumper")

    def get(self, key, default=None, type=str):
        value = self.settings.value(key, default)
        if type == bool:
            return value == "true" or value is True
        return value

    def set(self, key, value):
        self.settings.setValue(key, value)

    def get_last_repo(self):
        return self.get("last_repo", "")

    def set_last_repo(self, url):
        self.set("last_repo", url)

    def get_github_token(self):
        return self.get("github_token", "")

    def set_github_token(self, token):
        self.set("github_token", token)

    def get_output_dir(self):
        return self.get("output_dir", os.path.expanduser("~"))

    def set_output_dir(self, path):
        self.set("output_dir", path)

    def get_source_type(self):
        return self.get("source_type", "github")

    def set_source_type(self, source_type):
        self.set("source_type", source_type)

    def get_local_path(self):
        return self.get("local_path", "")

    def set_local_path(self, path):
        self.set("local_path", path)

    def get_branch(self):
        return self.get("branch", "")

    def set_branch(self, branch):
        self.set("branch", branch)

    def get_extensions(self):
        return self.get("extensions", "")

    def set_extensions(self, extensions):
        self.set("extensions", extensions)

    def get_ignore_dirs(self):
        return self.get("ignore_dirs", "")

    def set_ignore_dirs(self, ignore_dirs):
        self.set("ignore_dirs", ignore_dirs)

    def get_max_size_mb(self):
        return int(self.get("max_size_mb", 1))

    def set_max_size_mb(self, size):
        self.set("max_size_mb", size)

    def get_compress_code(self):
        return self.get("compress_code", False, bool)

    def set_compress_code(self, compress):
        self.set("compress_code", compress)

    def get_preview_files(self):
        return self.get("preview_files", True, bool)

    def set_preview_files(self, preview):
        self.set("preview_files", preview)

    def get_theme(self):
        return self.get("theme", "dark")

    def set_theme(self, theme):
        self.set("theme", theme)