"""Dedicated Edge/CDP controller for Google Flow.

Reuses the project's verified Edge session ownership logic via a config
override; the existing WeChat Channels profile is never touched.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from . import channels_uploader as cu

BLOCKED_BROWSER_PROFILE = "BLOCKED_BROWSER_PROFILE"
CONFIG_PATH = "config/micro_visual.json"


def _minimize_process_windows(pid: int) -> int:
    """Minimize visible top-level windows owned by this dedicated Flow Edge PID."""
    if os.name != "nt" or int(pid) <= 0:
        return 0
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    enum_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    minimized: list[int] = []

    @enum_type
    def visit(hwnd: int, _lparam: int) -> bool:
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == int(pid) and user32.IsWindowVisible(hwnd):
            # SW_MINIMIZE affects only windows whose owning PID was verified above.
            user32.ShowWindow(hwnd, 6)
            minimized.append(int(hwnd))
        return True

    user32.EnumWindows(visit, 0)
    return len(minimized)


class MicroVisualBrowserError(RuntimeError):
    def __init__(self, state: str, message: str):
        super().__init__(message)
        self.state = state


def _read_config_file(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise MicroVisualBrowserError(BLOCKED_BROWSER_PROFILE, f"missing {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MicroVisualBrowserError(
            BLOCKED_BROWSER_PROFILE, f"cannot read {path}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise MicroVisualBrowserError(BLOCKED_BROWSER_PROFILE, "config must be an object")
    return value


def load_flow_config(project_root: Path) -> dict[str, Any]:
    root = project_root.resolve()
    config = _read_config_file(root / CONFIG_PATH)
    if config.get("schema_version") != 1:
        raise MicroVisualBrowserError(BLOCKED_BROWSER_PROFILE, "unsupported config schema_version")
    for key in (
        "edge_profile_dir", "session_file", "download_root", "flow_url",
        "model", "duration_seconds", "aspect_ratio",
    ):
        if not str(config.get(key) or "").strip():
            raise MicroVisualBrowserError(BLOCKED_BROWSER_PROFILE, f"missing config key: {key}")

    flow_profile = cu._relative_config_path(root, str(config["edge_profile_dir"])).resolve()
    session_file = cu._relative_config_path(root, str(config["session_file"])).resolve()
    download_root = cu._relative_config_path(root, str(config["download_root"])).resolve()
    reuse_existing_only = config.get("reuse_existing_only") is True
    for label, path in (
        ("edge_profile_dir", flow_profile),
        ("session_file", session_file),
        ("download_root", download_root),
    ):
        if label == "download_root" and not path.is_relative_to(root):
            raise MicroVisualBrowserError(
                BLOCKED_BROWSER_PROFILE, "download_root must stay inside the project root"
            )
        if label != "download_root" and not path.is_relative_to(root):
            if not reuse_existing_only or not Path(str(config[label])).is_absolute():
                raise MicroVisualBrowserError(
                    BLOCKED_BROWSER_PROFILE,
                    f"{label} may be external only when reuse_existing_only=true and an absolute path is configured",
                )

    upload_config, _ = cu._load_config(root)
    upload_profile = cu._relative_config_path(
        root, str(upload_config["edge_profile_dir"])
    ).resolve()
    if flow_profile == upload_profile:
        raise MicroVisualBrowserError(
            BLOCKED_BROWSER_PROFILE,
            "Flow profile must be isolated from the Channels uploader profile",
        )

    input_root_value = str(config.get("article_summary_input_root") or "").strip()
    input_root = None
    if input_root_value:
        input_root = cu._relative_config_path(root, input_root_value).resolve()
        if not input_root.is_dir():
            raise MicroVisualBrowserError(
                "BLOCKED_BROWSER_PROFILE", f"article summary input root is not a directory: {input_root}"
            )

    uploader_profile_value = str(config.get("uploader_edge_profile_dir") or "").strip()
    uploader_session_value = str(config.get("uploader_session_file") or "").strip()
    uploader_override = None
    if uploader_profile_value and uploader_session_value:
        uploader_override = {
            "edge_profile_dir": uploader_profile_value,
            "session_file": uploader_session_value,
            "reuse_existing_only": bool(config.get("uploader_reuse_existing_only", True)),
        }

    return {
        **config,
        "_flow_profile": flow_profile,
        "_flow_session_file": session_file,
        "_download_root": download_root,
        "_article_summary_input_root": input_root,
        "_uploader_config_override": uploader_override,
        "_upload_config": upload_config,
    }


def flow_edge_config(project_root: Path, config: dict[str, Any]) -> dict[str, Any]:
    """Build an ensure_edge_session config isolated to the Flow profile."""
    base = dict(config["_upload_config"])
    base["edge_profile_dir"] = str(config["edge_profile_dir"])
    base["session_file"] = str(config["session_file"])
    base["create_url"] = str(config["flow_url"])
    base["headless"] = bool(config.get("headless", False))
    base["reuse_existing_only"] = bool(config.get("reuse_existing_only", False))
    # This opt-in is passed only to the Flow Edge profile. The shared
    # Channels uploader remains unchanged.
    base["start_minimized"] = bool(
        config.get("minimize_window", True) and not config.get("headless", False)
    )
    return base


def ensure_flow_session(
    project_root: Path, config: dict[str, Any]
) -> tuple[dict[str, Any], str]:
    """Reuse the verified Edge ownership logic on the dedicated Flow profile."""
    try:
        root = project_root.resolve()
        edge_config = flow_edge_config(root, config)
        if bool(config.get("reuse_existing_only", False)):
            profile_dir = config["_flow_profile"]
            session_path = config["_flow_session_file"]
            if not session_path.is_file():
                raise MicroVisualBrowserError(
                    BLOCKED_BROWSER_PROFILE,
                    "the previously authenticated Flow session file is missing; refusing to open a new Edge window",
                )
            recorded = cu._read_json(session_path)
            expected_headless = bool(recorded.get("headless", config.get("headless", False)))
            session, websocket_url = cu._validate_existing_session(
                root,
                edge_config,
                session_path,
                profile_dir,
                expected_headless=expected_headless,
            )
        else:
            session, websocket_url = cu.ensure_edge_session(
                root,
                open_url=str(config["flow_url"]),
                headless=bool(config.get("headless", False)),
                config_override=edge_config,
            )
        # A reuse-only session belongs to the user. Do not minimize, move,
        # resize, close, or otherwise take over its visible window.
        if (
            not bool(config.get("reuse_existing_only", False))
            and not bool(config.get("headless", False))
            and bool(config.get("minimize_window", True))
        ):
            try:
                pid = int(session.get("edge_pid") or session.get("pid") or 0)
                if pid:
                    _minimize_process_windows(pid)
            except Exception:  # noqa: BLE001 - window management must not block browser automation
                pass
        return session, websocket_url
    except cu.UploadBlockedError as exc:
        raise MicroVisualBrowserError(BLOCKED_BROWSER_PROFILE, str(exc)) from exc


def submit_flow_generation(page: Any, config: dict[str, Any], prompt: str) -> dict[str, Any]:
    """Submit exactly one Flow generation request through configured selectors."""
    selectors = config.get("selectors") or {}
    prompt_selector = str(selectors.get("prompt_input") or "")
    generate_selector = str(selectors.get("generate_button") or "")
    if not prompt_selector or not generate_selector:
        raise MicroVisualBrowserError(
            "FAILED", "Flow prompt/generate selectors are not configured"
        )
    page.fill(prompt_selector, prompt)
    page.click(generate_selector)
    return {
        "model": config["model"],
        "duration_seconds": config["duration_seconds"],
        "aspect_ratio": config["aspect_ratio"],
        "submitted_once": True,
    }


class FlowBrowserController:
    """Reuse one dedicated Flow tab and open a project before looking for its prompt."""

    def __init__(self, websocket_url: str, config: dict[str, Any]):
        self.websocket_url = websocket_url
        self.config = config
        self._playwright = None
        self._browser = None
        self._context = None
        self.page = None

    @staticmethod
    def _is_flow_page(page: Any) -> bool:
        url = str(getattr(page, "url", "") or "").lower()
        return "flow.google.com" in url or "labs.google" in url

    @staticmethod
    def _visible(locator: Any) -> list[Any]:
        found: list[Any] = []
        try:
            for index in range(int(locator.count())):
                item = locator.nth(index)
                if item.is_visible():
                    found.append(item)
        except Exception:  # noqa: BLE001 - stale DOMs are handled by the next polling cycle
            return []
        return found

    @classmethod
    def _prompt_page(cls, pages: list[Any], selector: str) -> Any | None:
        for page in pages:
            try:
                matches = cls._visible(page.locator(selector))
                if matches:
                    return page
            except Exception:  # noqa: BLE001
                continue
        return None

    @staticmethod
    def _visible_text_entries(page: Any) -> list[dict[str, Any]]:
        script = """() => [...document.querySelectorAll(
          'textarea,input,[contenteditable="true"],[role="textbox"]'
        )].filter(el => {
          const r = el.getBoundingClientRect();
          const s = getComputedStyle(el);
          return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
        }).slice(0, 20).map(el => ({
          tag: el.tagName.toLowerCase(),
          role: el.getAttribute('role') || '',
          aria_label: el.getAttribute('aria-label') || '',
          placeholder: el.getAttribute('placeholder') || '',
          contenteditable: el.getAttribute('contenteditable') || ''
        }))"""
        try:
            value = page.evaluate(script)
            return value if isinstance(value, list) else []
        except Exception:  # noqa: BLE001
            return []

    @classmethod
    def _new_project_action(cls, page: Any) -> Any:
        pattern = re.compile(r"new project", re.IGNORECASE)
        for role in ("button", "link"):
            try:
                matches = cls._visible(page.get_by_role(role, name=pattern))
            except Exception:  # noqa: BLE001 - role may not be supported by an older DOM
                matches = []
            if len(matches) == 1:
                return matches[0]
            if len(matches) > 1:
                raise MicroVisualBrowserError(
                    "FAILED", f"ambiguous Flow New project controls: {len(matches)} visible {role}s"
                )

        # Some Flow builds expose the action as a card/div rather than a
        # semantic button. Keep the fallback text strictly scoped to its label.
        try:
            matches = cls._visible(page.get_by_text(pattern, exact=True))
        except Exception:  # noqa: BLE001
            matches = []
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise MicroVisualBrowserError(
                "FAILED", f"ambiguous Flow New project text controls: {len(matches)} visible"
            )
        details = cls._visible_text_entries(page)
        raise MicroVisualBrowserError(
            "FAILED",
            "Flow home is open but no unique visible '+ New project' action was found; "
            f"url={getattr(page, 'url', '')}; visible_text_entries={details}",
        )

    @staticmethod
    def _existing_project_hrefs(page: Any) -> list[str]:
        """Return visible project links only after the SPA has rendered them."""
        script = """() => Array.from(document.querySelectorAll('a[href]'))
          .filter(a => (a.getAttribute('href') || '').startsWith('/project/'))
          .filter(a => {
            const rect = a.getBoundingClientRect();
            const style = getComputedStyle(a);
            return rect.width > 0 && rect.height > 0 &&
              style.visibility !== 'hidden' && style.display !== 'none';
          })
          .map(a => a.getAttribute('href'))
          .filter(Boolean)"""
        try:
            value = page.evaluate(script)
        except Exception:  # noqa: BLE001 - stale SPA frames are retried by the caller
            return []
        if not isinstance(value, list):
            return []
        return list(dict.fromkeys(str(item) for item in value if str(item).startswith("/project/")))

    def _wait_for_project_entry(
        self, flow_pages: list[Any], selector: str, timeout_seconds: float
    ) -> tuple[str, Any, Any | None]:
        """Wait for an existing editor, project link, or New project action.

        Flow is a client-rendered SPA. A successful CDP connection and a
        domcontentloaded navigation do not prove that the project-list controls
        have hydrated. Poll the actual controls before deciding to create or
        open a project; never treat an empty first DOM snapshot as absence.
        """
        deadline = time.monotonic() + max(1.0, float(timeout_seconds))
        last_page = flow_pages[-1] if flow_pages else None
        last_new_project_action_error = None

        while time.monotonic() < deadline:
            pages = [
                page for page in list(self._context.pages)
                if self._is_flow_page(page)
            ] or list(flow_pages)
            editor = self._prompt_page(pages, selector)
            if editor is not None:
                return "editor", editor, None

            project_pages = [
                page for page in pages
                if "/project/" in str(getattr(page, "url", "") or "")
            ]
            if len(project_pages) == 1:
                return "project", project_pages[0], None
            if len(project_pages) > 1:
                raise MicroVisualBrowserError(
                    "FAILED",
                    f"multiple Flow project pages are open ({len(project_pages)}); refusing to choose one",
                )

            project_links: list[tuple[Any, str]] = []
            for page in pages:
                for href in self._existing_project_hrefs(page):
                    project_links.append((page, href))
            if len(project_links) == 1:
                page, href = project_links[0]
                return "existing", page, href

            # If several saved projects exist, never choose an arbitrary card.
            # A unique New project action instead gives this job its own project.
            actions: list[tuple[Any, Any]] = []
            for page in pages:
                try:
                    action = self._new_project_action(page)
                except MicroVisualBrowserError as exc:
                    if "ambiguous" in str(exc).casefold():
                        raise
                    last_new_project_action_error = str(exc)
                    last_page = page
                    continue
                actions.append((page, action))
            if len(actions) == 1:
                page, action = actions[0]
                return "new", page, action
            if len(actions) > 1:
                raise MicroVisualBrowserError(
                    "FAILED",
                    f"multiple Flow tabs expose New project ({len(actions)}); refusing to choose a tab",
                )

            if pages:
                last_page = pages[-1]
                for page in pages:
                    try:
                        page.wait_for_timeout(300)
                    except Exception:  # noqa: BLE001
                        time.sleep(0.3)
            else:
                time.sleep(0.3)

        url = str(getattr(last_page, "url", "") or "")
        details = self._visible_text_entries(last_page) if last_page is not None else []
        action_detail = (
            f"; last_new_project_action_error={last_new_project_action_error}"
            if last_new_project_action_error else ""
        )
        raise MicroVisualBrowserError(
            "FAILED",
            "Flow project-list controls did not become ready before timeout; "
            f"url={url}; visible_text_entries={details}{action_detail}",
        )

    def _wait_for_prompt(self, selector: str, timeout_seconds: float) -> Any:
        deadline = time.monotonic() + max(1.0, float(timeout_seconds))
        while time.monotonic() < deadline:
            page = self._prompt_page(list(self._context.pages), selector)
            if page is not None:
                return page
            pages = list(self._context.pages)
            if pages:
                try:
                    pages[-1].wait_for_timeout(300)
                except Exception:  # noqa: BLE001
                    time.sleep(0.3)
            else:
                time.sleep(0.3)
        pages = list(self._context.pages)
        page = pages[-1] if pages else None
        url = str(getattr(page, "url", "") or "")
        details = self._visible_text_entries(page) if page is not None else []
        raise MicroVisualBrowserError(
            "FAILED",
            "Flow project page did not expose the configured prompt input before timeout; "
            f"url={url}; visible_text_entries={details}",
        )

    def _dismiss_overlay(self, page: Any) -> None:
        try:
            backdrop = page.locator(".cdk-overlay-backdrop")
            if backdrop.count() and backdrop.last.is_visible():
                backdrop.last.click(timeout=8000)
                page.wait_for_timeout(300)
        except Exception:  # noqa: BLE001 - dismiss only a visible known overlay
            pass

    def __enter__(self) -> "FlowBrowserController":
        self._playwright, self._browser, self._context = cu._connect_playwright(
            self.websocket_url
        )
        selector = str((self.config.get("selectors") or {}).get("flow_ready") or "")
        if not selector:
            raise MicroVisualBrowserError("FAILED", "Flow flow_ready selector is not configured")

        pages = list(self._context.pages)
        existing_editor = self._prompt_page(pages, selector)
        if existing_editor is not None:
            self._dismiss_overlay(existing_editor)
            self.page = existing_editor
            return self

        flow_pages = [page for page in pages if self._is_flow_page(page)]
        if not flow_pages:
            home = self._context.new_page()
            home.goto(
                str(self.config["flow_url"]),
                wait_until="domcontentloaded",
                timeout=60_000,
            )
            flow_pages = [home]

        # Wait for the real SPA controls to hydrate before deciding whether
        # to reuse a project or create a new one. A one-shot query here caused
        # the fifth production attempt to see an empty DOM and fail too early.
        entry_kind, entry_page, entry_action = self._wait_for_project_entry(
            flow_pages,
            selector,
            float(self.config.get("ui_ready_timeout_seconds", 30)),
        )
        if entry_kind == "editor":
            self.page = entry_page
        elif entry_kind == "project":
            self.page = self._wait_for_prompt(
                selector, float(self.config.get("ui_ready_timeout_seconds", 30))
            )
        elif entry_kind == "existing":
            target_url = urljoin(str(getattr(entry_page, "url", "") or ""), str(entry_action))
            entry_page.goto(target_url, wait_until="domcontentloaded", timeout=60_000)
            self.page = self._wait_for_prompt(
                selector, float(self.config.get("ui_ready_timeout_seconds", 30))
            )
        else:
            entry_action.click(timeout=10_000)
            self.page = self._wait_for_prompt(
                selector, float(self.config.get("ui_ready_timeout_seconds", 30))
            )
        self._dismiss_overlay(self.page)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._playwright is not None:
            self._playwright.stop()
        self._playwright = self._browser = self._context = self.page = None
