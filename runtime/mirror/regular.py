from __future__ import annotations

import asyncio
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Optional

from playwright.async_api import Browser, BrowserContext, CDPSession, Error as PlaywrightError, Page, async_playwright

from runtime.mirror.browser import QUIET_ARGS, VIEW_HEIGHT, VIEW_WIDTH, MirrorBrowser, SpaceError, urlparse

REGULAR_HOSTS = re.compile(r"(^|\.)whatsapp\.com$")
ANCHOR = Path(__file__).with_name("anchor")


class RegularBrowser(MirrorBrowser):
    def __init__(self, home: Path, executable: Optional[str] = None) -> None:
        super().__init__(home, executable)
        self.profile_dir = home / "regular-profile"
        self._process: Optional[subprocess.Popen[bytes]] = None
        self._browser: Optional[Browser] = None
        self._control: Optional[CDPSession] = None
        self._opening = asyncio.Lock()

    async def _launch(self, executable: str) -> BrowserContext:
        port_file = self.profile_dir / "DevToolsActivePort"
        port_file.unlink(missing_ok=True)
        self._process = subprocess.Popen(
            [
                executable,
                f"--user-data-dir={self.profile_dir}",
                "--remote-debugging-port=0",
                "--enable-automation",
                "--no-startup-window",
                f"--load-extension={ANCHOR}",
                "--block-new-web-contents",
                "--deny-permission-prompts",
                "--use-mock-keychain",
                "--password-store=basic",
                *QUIET_ARGS,
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(200):
            if port_file.exists() and len(port_file.read_text().split()) >= 2:
                break
            if self._process.poll() is not None:
                raise SpaceError("the regular browser did not start")
            await asyncio.sleep(0.05)
        port, path = port_file.read_text().split()[:2]
        before = os.environ.get("PW_CHROMIUM_ATTACH_TO_OTHER")
        os.environ["PW_CHROMIUM_ATTACH_TO_OTHER"] = "1"
        try:
            self._playwright = await async_playwright().start()
        finally:
            if before is None:
                del os.environ["PW_CHROMIUM_ATTACH_TO_OTHER"]
        self._browser = await self._playwright.chromium.connect_over_cdp(f"ws://127.0.0.1:{port}{path}")
        self._browser.on("disconnected", lambda _: self._lost())
        self._control = await self._browser.new_browser_cdp_session()
        await self._hold(self._control)
        return self._browser.contexts[0]

    async def _hold(self, control: CDPSession) -> None:
        for _ in range(100):
            targets = (await control.send("Target.getTargets"))["targetInfos"]
            anchor = next((t for t in targets if t["type"] == "service_worker" and t["url"].endswith("/anchor.js")), None)
            if anchor is not None:
                await control.send("Target.attachToTarget", {"targetId": anchor["targetId"], "flatten": True})
                return
            await asyncio.sleep(0.05)
        raise SpaceError("the regular browser has nothing to hold its hidden pages")

    async def nap(self, rest: float) -> bool:
        if self._context is None or time.monotonic() - self._used < rest:
            return False
        await self.stop()
        return True

    async def new_page(self) -> Page:
        await self.awake()
        if self._control is None:
            raise SpaceError("mirror is not running")
        async with self._opening:
            async with self.context.expect_page(timeout=10000) as coming:
                await self._control.send("Target.createTarget", {"url": "about:blank", "hidden": True, "background": True})
            page = await coming.value
        await page.set_viewport_size({"width": VIEW_WIDTH, "height": VIEW_HEIGHT})
        return page

    async def stop(self) -> None:
        for space_id in list(self.spaces):
            await self.release(space_id)
        self._context = None
        if self._control is not None:
            try:
                await self._control.send("Browser.close")
            except PlaywrightError:
                pass
            self._control = None
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None
        if self._process is not None:
            try:
                await asyncio.to_thread(self._process.wait, 5)
            except subprocess.TimeoutExpired:
                self._process.terminate()
            self._process = None


class DualMirror(MirrorBrowser):
    def __init__(self, home: Path, executable: Optional[str] = None) -> None:
        super().__init__(home, executable)
        self.regular = RegularBrowser(home, executable)

    def host_for(self, url: str) -> MirrorBrowser:
        everywhere = os.environ.get("SSME_BROWSER", "").strip().lower() == "regular"
        return self.regular if everywhere or REGULAR_HOSTS.search((urlparse(url).hostname or "").lower()) else self

    def _busy(self) -> bool:
        return any(not space.closed and space.browser is self for space in self.spaces.values())

    async def nap(self, rest: float) -> bool:
        apart = any(not space.closed and space.browser is self.regular for space in self.spaces.values())
        slept = not apart and await self.regular.nap(rest)
        if self._context is None or self._busy() or time.monotonic() - self._used < rest:
            return slept
        context, self._context = self._context, None
        try:
            await context.close()
        except PlaywrightError:
            pass
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None
        return True

    async def stop(self) -> None:
        await super().stop()
        await self.regular.stop()
