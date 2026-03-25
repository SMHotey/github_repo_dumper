import os
import shutil
import tempfile
import re
from pathlib import Path
from typing import List, Set, Optional, Callable

import git
from git.exc import GitCommandError

DEFAULT_TEXT_EXTENSIONS = {
    '.py', '.js', '.ts', '.jsx', '.tsx', '.html', '.css', '.scss', '.sass',
    '.json', '.xml', '.yaml', '.yml', '.md', '.txt', '.rst', '.ini', '.cfg',
    '.conf', '.sh', '.bash', '.zsh', '.ps1', '.bat', '.c', '.cpp', '.h', '.hpp',
    '.java', '.kt', '.kts', '.go', '.rs', '.swift', '.php', '.rb', '.pl', '.lua',
    '.sql', '.graphql', '.vue', '.svelte', '.dockerfile', '.makefile', '.cmake',
    '.tf', '.tfvars', '.hcl', '.sol'
}

DEFAULT_IGNORE_DIRS = {
    '.git', '__pycache__', 'node_modules', 'venv', 'env', '.venv', '.env',
    'dist', 'build', 'target', 'out', '.idea', '.vscode', '.vs', 'coverage',
    '.pytest_cache', '.mypy_cache', '.tox', '.eggs', '*.egg-info', 'vendor',
    'bower_components', 'tmp', 'temp', 'logs', 'log'
}

BINARY_EXTENSIONS = {
    '.png', '.jpg', '.jpeg', '.gif', '.ico', '.svg', '.pdf', '.zip', '.tar',
    '.gz', '.bz2', '.7z', '.exe', '.dll', '.so', '.dylib', '.pyc', '.pyo',
    '.class', '.jar', '.war', '.ear', '.db', '.sqlite', '.bin', '.raw', '.ttf',
    '.woff', '.woff2', '.eot', '.otf', '.mp3', '.mp4', '.avi', '.mov', '.mkv',
    '.psd', '.ai', '.eps'
}

MAX_FILE_SIZE_BYTES = 1 * 1024 * 1024  # 1 МБ


class RepoProcessor:
    def __init__(self, status_callback: Optional[Callable[[str], None]] = None,
                 progress_callback: Optional[Callable[[int, int], None]] = None):
        self.status_callback = status_callback or (lambda msg: None)
        self.progress_callback = progress_callback or (lambda cur, total: None)

    def clone_repo(self, repo_url: str, branch: Optional[str] = None,
                   token: Optional[str] = None) -> Path:
        original_url = repo_url
        if token:
            if repo_url.startswith("https://"):
                repo_url = repo_url.replace("https://", f"https://{token}@")
            elif repo_url.startswith("http://"):
                repo_url = repo_url.replace("http://", f"http://{token}@")

        temp_dir = Path(tempfile.mkdtemp(prefix="repo_dump_"))
        self.status_callback(f"Клонирование {original_url} ...")
        try:
            if branch:
                git.Repo.clone_from(repo_url, temp_dir, branch=branch, depth=1)
            else:
                git.Repo.clone_from(repo_url, temp_dir, depth=1)
            self.status_callback(f"Клонировано в {temp_dir}")
            return temp_dir
        except GitCommandError as e:
            raise Exception(f"Ошибка клонирования: {e.stderr}")

    def extract_repo_name(self, repo_url: str) -> str:
        repo_url = repo_url.rstrip('/')
        if repo_url.endswith('.git'):
            repo_url = repo_url[:-4]
        repo_name = repo_url.split('/')[-1]
        repo_name = re.sub(r'[^\w\-_\.]', '_', repo_name)
        return repo_name

    def collect_files(self, root_dir: Path,
                      extensions: Set[str],
                      ignore_dirs: Set[str],
                      max_size: int) -> List[Path]:
        files = []
        for file_path in root_dir.rglob('*'):
            if file_path.is_dir():
                continue

            should_ignore = False
            for part in file_path.parts:
                if part in ignore_dirs:
                    should_ignore = True
                    break
                for pattern in ignore_dirs:
                    if '*' in pattern and file_path.match(pattern):
                        should_ignore = True
                        break
                if should_ignore:
                    break
            if should_ignore:
                continue

            file_size = file_path.stat().st_size
            if file_size > max_size:
                self.status_callback(f"Пропущен (большой): {file_path}")
                continue

            ext = file_path.suffix.lower()
            if ext in BINARY_EXTENSIONS:
                continue
            if ext in extensions or self._is_text_file(file_path):
                files.append(file_path)

        return files

    def _is_text_file(self, file_path: Path) -> bool:
        try:
            with open(file_path, 'rb') as f:
                chunk = f.read(1024)
                if b'\0' in chunk:
                    return False
                chunk.decode('utf-8')
                return True
        except (UnicodeDecodeError, OSError):
            return False

    def generate_dump(self, files: List[Path], output_path: Path, root_dir: Path, compress: bool = False) -> None:
        self.status_callback(f"Формирование дампа в {output_path}...")
        total = len(files)

        with open(output_path, 'w', encoding='utf-8') as out:
            out.write("# PROJECT STRUCTURE\n\n")
            for i, file_path in enumerate(sorted(files)):
                rel_path = file_path.relative_to(root_dir)
                out.write(f"{rel_path}\n")
                self.progress_callback(i + 1, total * 2)

            out.write("\n# FILES CONTENT\n\n")

            for i, file_path in enumerate(sorted(files)):
                rel_path = file_path.relative_to(root_dir)
                out.write(f"# FILE: {rel_path}\n")
                try:
                    with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
                        content = f.read()
                    if compress:
                        content = self._compress_code(content, file_path.suffix)
                    out.write("```\n")
                    out.write(content)
                    if not content.endswith('\n'):
                        out.write('\n')
                    out.write("```\n\n")
                except Exception as e:
                    out.write(f"[Ошибка чтения файла: {e}]\n\n")
                self.progress_callback(total + i + 1, total * 2)

    def _compress_code(self, content: str, ext: str) -> str:
        lines = content.splitlines()
        new_lines = []
        in_multiline_comment = False

        for line in lines:
            if ext in {'.py', '.js', '.ts', '.java', '.c', '.cpp', '.go', '.rs'}:
                if ext == '.py' and ('"""' in line or "'''" in line):
                    if line.count('"""') % 2 == 1 or line.count("'''") % 2 == 1:
                        in_multiline_comment = not in_multiline_comment
                    continue

                if ext in {'.js', '.ts', '.java', '.c', '.cpp', '.go', '.rs'}:
                    if '/*' in line:
                        in_multiline_comment = True
                    if '*/' in line:
                        in_multiline_comment = False
                        continue
                    if in_multiline_comment:
                        continue

                stripped = line.strip()
                if ext == '.py' and stripped.startswith('#'):
                    continue
                if ext in {'.js', '.ts', '.java', '.c', '.cpp', '.go', '.rs'} and stripped.startswith('//'):
                    continue

                if '#' in line and ext == '.py':
                    line = line.split('#')[0]
                if '//' in line and ext in {'.js', '.ts', '.java', '.c', '.cpp', '.go', '.rs'}:
                    line = line.split('//')[0]

            line = line.rstrip()
            if line:
                new_lines.append(line)

        return '\n'.join(new_lines)

    def process(self, repo_url: str, output_file: str, branch: str = "",
                extensions: List[str] = None, ignore_dirs: List[str] = None,
                max_size: int = MAX_FILE_SIZE_BYTES, token: str = "",
                compress: bool = False) -> None:
        exts = set(DEFAULT_TEXT_EXTENSIONS)
        if extensions:
            for ext in extensions:
                if not ext.startswith('.'):
                    ext = '.' + ext
                exts.add(ext.lower())

        ignores = set(DEFAULT_IGNORE_DIRS)
        if ignore_dirs:
            ignores.update(ignore_dirs)

        temp_dir = None
        try:
            temp_dir = self.clone_repo(repo_url, branch if branch else None, token or None)
            files = self.collect_files(temp_dir, exts, ignores, max_size)
            if not files:
                self.status_callback("Нет текстовых файлов для обработки.")
                return
            output_path = Path(output_file)
            self.generate_dump(files, output_path, temp_dir, compress)
            self.status_callback(f"Готово! Дамп сохранен: {output_path}")
        finally:
            if temp_dir and temp_dir.exists():
                shutil.rmtree(temp_dir, ignore_errors=True)

    def process_local(self, local_path: str, output_file: str,
                      extensions: List[str] = None, ignore_dirs: List[str] = None,
                      max_size: int = MAX_FILE_SIZE_BYTES,
                      compress: bool = False) -> None:
        local_path = Path(local_path).resolve()
        if not local_path.is_dir():
            raise Exception(f"Папка не существует: {local_path}")

        exts = set(DEFAULT_TEXT_EXTENSIONS)
        if extensions:
            for ext in extensions:
                if not ext.startswith('.'):
                    ext = '.' + ext
                exts.add(ext.lower())

        ignores = set(DEFAULT_IGNORE_DIRS)
        if ignore_dirs:
            ignores.update(ignore_dirs)

        self.status_callback("Сканирование локальной папки...")
        files = self.collect_files(local_path, exts, ignores, max_size)
        self.status_callback(f"Найдено {len(files)} текстовых файлов.")
        if not files:
            self.status_callback("Нет текстовых файлов для обработки.")
            return

        output_path = Path(output_file)
        self.generate_dump(files, output_path, local_path, compress)
        self.status_callback(f"Готово! Дамп сохранен: {output_path}")

    def process_with_files(self, files: List[Path], output_file: str,
                           root_dir: Path, compress: bool = False) -> None:
        if not files:
            self.status_callback("Нет файлов для обработки.")
            return
        output_path = Path(output_file)
        self.generate_dump(files, output_path, root_dir, compress)
        self.status_callback(f"Готово! Дамп сохранен: {output_path}")