import re

def is_github_url(url: str) -> bool:
    pattern = r'^https?://(www\.)?github\.com/[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+(\.git)?/?$'
    return bool(re.match(pattern, url.strip()))

def is_gitlab_url(url: str) -> bool:
    pattern = r'^https?://(www\.)?gitlab\.com/[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+(\.git)?/?$'
    return bool(re.match(pattern, url.strip()))

def is_bitbucket_url(url: str) -> bool:
    pattern = r'^https?://(www\.)?bitbucket\.org/[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+(\.git)?/?$'
    return bool(re.match(pattern, url.strip()))