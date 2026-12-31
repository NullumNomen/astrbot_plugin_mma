"""AstrBot entry point: fetch X, Instagram and Xiaohongshu posts on command."""

import asyncio
import shutil
import tempfile
from pathlib import Path

import aiohttp
from aiocqhttp.exceptions import ActionFailed
from astrbot.api import AstrBotConfig, logger
from astrbot.api import message_components as Comp
from astrbot.api.event import AstrMessageEvent, MessageChain, filter
from astrbot.api.star import Context, Star
from astrbot.core.utils.astrbot_path import get_astrbot_temp_path

from .client import AgeRestricted, Backend, BackendError, TooLarge
from .links import INSTAGRAM, X, XIAOHONGSHU, Link, find_links

PLATFORMS = {
    X: ("enable_x", "X"),
    INSTAGRAM: ("enable_instagram", "Instagram"),
    XIAOHONGSHU: ("enable_xiaohongshu", "小红书"),
}
USAGE = "用法：/mma 链接，或回复一条带链接的消息发送 /mma。\n要单张原图和视频请用 /原图。"


class MultiMediaAnalyzer(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        self.in_flight = set()
        # MMS keeps five sessions per client and starts a browser for each request.
        self.slots = asyncio.Semaphore(2)
        self.http = None

    async def initialize(self):
        self.http = aiohttp.ClientSession(trust_env=False)
        self.mms = Backend(self.http, "MMS", self.config["mms_url"])
        self.shotweet = Backend(self.http, "shotweet", self.config["shotweet_url"])

    async def terminate(self):
        if self.http:
            await self.http.close()

    # The priority puts these ahead of plugins that parse every link by themselves.
    @filter.command("mma", alias={"解析"}, priority=100)
    async def parse(self, event: AstrMessageEvent):
        """解析链接：X 推文发长图（带视频时附上视频），Instagram 和小红书发原图与视频。"""
        await self._handle(event, original=False)

    @filter.command("原图", alias={"mmaraw"}, priority=100)
    async def parse_original(self, event: AstrMessageEvent):
        """解析链接，只发单张原图和视频，不生成长图。"""
        await self._handle(event, original=True)

    def _allowed(self, event: AstrMessageEvent) -> bool:
        def listed(key: str, value: str) -> bool:
            return bool(value) and str(value) in {str(item).strip() for item in self.config[key]}

        return listed("user_whitelist", event.get_sender_id()) or listed(
            "group_whitelist", event.get_group_id()
        )

    async def _handle(self, event: AstrMessageEvent, original: bool):
        event.stop_event()
        if not self._allowed(event):
            logger.info(f"MMA：{event.get_sender_id()} 不在白名单，已忽略。")
            return
        links = find_links(self._message_text(event))
        if not links:
            await event.send(event.plain_result(USAGE))
            return
        links = links[: max(1, self.config["parse_limit"])]
        enabled = any(self.config[PLATFORMS[link.platform][0]] for link in links)
        if enabled:
            await self._react(event, "reaction_parsing")
        succeeded = True
        for link in links:
            key = (event.unified_msg_origin, link, original)
            if key in self.in_flight:
                continue
            self.in_flight.add(key)
            try:
                succeeded = await self._process(event, link, original) and succeeded
            finally:
                self.in_flight.discard(key)
        if enabled:
            await self._react_result(event, succeeded)

    async def _react(self, event: AstrMessageEvent, setting: str, add: bool = True):
        """Add or remove the configured reaction. QQ allows reactions in groups only."""
        emoji = str(self.config[setting]).strip()
        if not emoji or event.get_platform_name() != "aiocqhttp" or not event.get_group_id():
            return
        try:
            await event.bot.call_action(
                "set_msg_emoji_like",
                message_id=event.message_obj.message_id,
                emoji_id=emoji,
                set=add,
            )
        except Exception as error:
            logger.warning(f"贴表情失败，不影响解析：{error}")

    async def _react_result(self, event: AstrMessageEvent, succeeded: bool):
        await self._react(event, "reaction_parsing", add=False)
        await self._react(event, "reaction_done" if succeeded else "reaction_failed")

    @staticmethod
    def _message_text(event: AstrMessageEvent) -> str:
        """Text of the command itself, or of the quoted message if the command has no link."""
        text = event.get_message_str()
        if find_links(text):
            return text
        parts = []
        for segment in event.get_messages():
            if isinstance(segment, Comp.Reply):
                parts.append(segment.message_str or "")
                for quoted in segment.chain or []:
                    if isinstance(quoted, Comp.Plain):
                        parts.append(quoted.text)
                    elif isinstance(quoted, Comp.Json):
                        parts.append(str(quoted.data))
        return "\n".join(parts)

    async def _process(self, event: AstrMessageEvent, link: Link, original: bool) -> bool:
        """Parse one link and send the result. Returns whether that worked."""
        setting, name = PLATFORMS[link.platform]
        if not self.config[setting]:
            await event.send(event.plain_result(f"{name} 解析未开启。"))
            return False
        # The QQ bridge can read AstrBot's temp directory, but not a plugin's own directory.
        root = Path(get_astrbot_temp_path())
        root.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="mma_", dir=root))
        folder.chmod(0o755)
        try:
            async with self.slots:
                items = await self._collect(link, original, folder)
            await self._send(event, items)
            return True
        except AgeRestricted as error:
            await event.send(event.plain_result(str(error)))
        except BackendError as error:
            logger.warning(f"MMA 解析失败 {link.url}：{error}")
            await event.send(event.plain_result(f"解析失败。{error}"))
        except Exception:
            # Do not send again: a timeout can follow a message that QQ already accepted.
            logger.exception(f"MMA 发送失败 {link.url}")
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        return False

    async def _collect(self, link: Link, original: bool, folder: Path) -> list:
        if link.platform != X or original:
            return await self._load(self.mms, await self.mms.fetch(link.url), folder)

        try:
            posters = await self.shotweet.fetch(link.url)
            items = await self._load(self.shotweet, posters, folder)
        except BackendError as error:
            logger.warning(f"长图生成失败，改发原图和视频：{error}")
            try:
                return await self._load(self.mms, await self.mms.fetch(link.url), folder)
            except BackendError:
                raise error from None

        if self.config["x_send_video"] and any(poster.get("hasVideo") for poster in posters):
            try:
                assets = await self.mms.fetch(link.url)
                videos = [asset for asset in assets if asset.get("type") == "video"]
                items += await self._load(self.mms, videos, folder)
            except BackendError as error:
                logger.warning(f"视频获取失败：{error}")
                items.append(Comp.Plain(f"视频获取失败。{error}"))
        return items

    async def _load(self, backend: Backend, assets: list[dict], folder: Path) -> list:
        max_bytes = max(1, self.config["max_file_mb"]) * 1024 * 1024
        items = []
        for asset in assets:
            try:
                path = await backend.download(asset, folder, max_bytes)
            except TooLarge as error:
                items.append(Comp.Plain(f"{error}，原始链接：{asset.get('sourceUrl', '')}"))
                continue
            path.chmod(0o644)
            component = Comp.Video if asset.get("type") == "video" else Comp.Image
            items.append(component.fromFileSystem(str(path)))
        return items

    async def _send(self, event: AstrMessageEvent, items: list):
        if self.config["merge_forward"] and event.get_platform_name() == "aiocqhttp":
            nodes = [
                Comp.Node(uin=event.get_self_id(), name="Multi Media Analyzer", content=[item]) for item in items
            ]
            try:
                await event.send(MessageChain([Comp.Nodes(nodes)]))
                return
            except ActionFailed as error:
                logger.warning(f"合并转发失败，改发普通消息：{error}")

        # QQ needs each video in a message of its own; everything else can share one.
        rest = [item for item in items if not isinstance(item, Comp.Video)]
        if rest:
            await event.send(MessageChain(rest))
        for item in items:
            if isinstance(item, Comp.Video):
                await event.send(MessageChain([item]))
