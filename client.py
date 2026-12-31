"""HTTP client for MultiMediaSaver and shotweet, which share one API format."""

from pathlib import Path
from urllib.parse import urljoin
from uuid import uuid4

import aiohttp

API_TIMEOUT = aiohttp.ClientTimeout(total=150)
DOWNLOAD_TIMEOUT = aiohttp.ClientTimeout(total=120)
CHUNK = 256 * 1024


class BackendError(Exception):
    """The backend could not deliver. The text is safe to show in chat."""


class TooLarge(BackendError):
    pass


class AgeRestricted(BackendError):
    pass


def describe_post(post: object) -> str:
    """Plain-text version of the post data that shotweet returns with a poster."""
    if not isinstance(post, dict):
        return ""
    author = post.get("author") or {}
    text = str(post.get("text") or "（没有文字）")[:4000]
    result = f"{author.get('name', '')}（@{author.get('handle', '')}）：{text}"
    if quoted := describe_post(post.get("quoted")):
        result += f"\n引用了 {quoted}"
    return result


class Backend:
    def __init__(self, session: aiohttp.ClientSession, name: str, base_url: str):
        self.session = session
        self.name = name
        self.base_url = base_url.strip().rstrip("/")

    async def fetch(self, url: str) -> list[dict]:
        try:
            async with self.session.post(
                f"{self.base_url}/api/media", json={"url": url}, timeout=API_TIMEOUT
            ) as response:
                result = await response.json(content_type=None)
        except TimeoutError as error:
            raise BackendError(f"{self.name} 响应超时") from error
        except (aiohttp.ClientError, ValueError) as error:
            raise BackendError(f"无法连接 {self.name}") from error
        if not isinstance(result, dict) or not result.get("ok") or not result.get("assets"):
            message = result.get("message") if isinstance(result, dict) else None
            if "age-restricted" in str(message).lower():
                raise AgeRestricted("该内容有年龄限制，无法解析。")
            first_line = str(message or "没有返回媒体").splitlines()[0]
            raise BackendError(f"{self.name}：{first_line[:150]}")
        return result["assets"]

    async def download(self, asset: dict, folder: Path, max_bytes: int) -> Path:
        default = ".mp4" if asset.get("type") == "video" else ".jpg"
        suffix = Path(str(asset.get("filename") or "")).suffix or default
        path = folder / f"{uuid4().hex}{suffix}"
        try:
            async with self.session.get(
                urljoin(f"{self.base_url}/", asset["downloadUrl"]), timeout=DOWNLOAD_TIMEOUT
            ) as response:
                if response.status != 200:
                    raise BackendError(f"{self.name} 下载失败（HTTP {response.status}）")
                size = response.content_length or 0
                if size > max_bytes:
                    raise TooLarge(f"文件有 {size / 1024 / 1024:.0f} MB，超过发送上限")
                with path.open("wb") as file:
                    size = 0
                    async for chunk in response.content.iter_chunked(CHUNK):
                        size += len(chunk)
                        if size > max_bytes:
                            raise TooLarge("文件超过发送上限")
                        file.write(chunk)
        except TimeoutError as error:
            raise BackendError(f"{self.name} 下载超时") from error
        except aiohttp.ClientError as error:
            raise BackendError(f"{self.name} 下载中断") from error
        return path
