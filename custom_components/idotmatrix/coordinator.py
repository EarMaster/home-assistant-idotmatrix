"""Data update coordinator for iDotMatrix integration."""
from __future__ import annotations

import asyncio
import copy
import io
import logging
import math
import os
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_change,
)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
import homeassistant.util.dt as dt_util

from . import animation, preview, text_fonts
from .errors import DisplayError, source_not_found
from .const import (
    CLOCK_STYLES,
    COLOR_PRESETS,
    CONF_MAC_ADDRESS,
    CONF_SCREEN_SIZE,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SCREEN_SIZE,
    DOMAIN,
    EFFECT_TYPES,
    LAMETRIC_ICONS_URL,
    MDI_ICONS_URL,
    SCREEN_SIZES,
)

_LOGGER = logging.getLogger(__name__)

_DEFAULT_CLOCK_STYLE = next(iter(CLOCK_STYLES))
_DEFAULT_EFFECT_MODE = next(iter(EFFECT_TYPES))
_DEFAULT_EFFECT_COLORS = ((255, 0, 0), (0, 255, 0), (0, 0, 255))
_CLOCK_STYLE_BY_ID = {v: k for k, v in CLOCK_STYLES.items()}
_EFFECT_MODE_BY_ID = {v: k for k, v in EFFECT_TYPES.items()}

# State keys persisted to .storage/ so they survive HA restarts.
_PERSIST_KEYS = frozenset({
    "current_mode",
    "brightness", "screen_flipped",
    "clock_style", "clock_show_date", "clock_hour24", "clock_color",
    "effect_mode", "effect_colors",
    "last_message", "text_color", "text_font_size", "text_speed", "text_background_color", "text_font",
    "last_image", "last_image_kind", "background_color",
    "icon_message_icon", "icon_message_text", "icon_message_text_color", "icon_message_icon_color",
    "scoreboard_home", "scoreboard_away",
    "countdown_minutes", "countdown_seconds", "countdown_timer_entity",
})


# Content settings captured before temporary content (restore_after) and put back
# afterwards, so e.g. a text notification doesn't replace the text that returns.
_RESTORE_KEYS = (
    "clock_style", "clock_show_date", "clock_hour24", "clock_color",
    "effect_mode", "effect_colors",
    "last_message", "text_color", "text_font_size", "text_speed", "text_background_color",
    "last_image", "last_image_kind", "background_color",
    "icon_message_icon", "icon_message_text", "icon_message_text_color", "icon_message_icon_color",
    "scoreboard_home", "scoreboard_away", "countdown_minutes", "countdown_seconds",
    # The actions can set the font with temporary content.
    "text_font",
)


def _parse_timer_remaining(timer_state) -> tuple[int, int] | None:
    """Return (minutes, seconds) clamped to 0–59 from an active or paused HA Timer state."""
    attrs = timer_state.attributes
    remaining: float = 0.0

    if timer_state.state == "active":
        finishes_at = attrs.get("finishes_at")
        if not finishes_at:
            return None
        finish_dt = dt_util.parse_datetime(finishes_at)
        if finish_dt is None:
            return None
        remaining = (finish_dt - dt_util.utcnow()).total_seconds()
    elif timer_state.state == "paused":
        remaining_str = attrs.get("remaining") or attrs.get("duration", "0:00:00")
        try:
            parts = remaining_str.split(":")
            if len(parts) == 3:
                remaining = int(parts[0]) * 3600 + int(parts[1]) * 60 + int(float(parts[2]))
            elif len(parts) == 2:
                remaining = int(parts[0]) * 60 + int(float(parts[1]))
            else:
                return None
        except (ValueError, AttributeError):
            return None
    else:
        return None

    total = max(0, min(3599, int(remaining)))  # clamp to 00:00–59:59
    return total // 60, total % 60


_MDI_FONT_URL = "https://cdn.jsdelivr.net/npm/@mdi/font@latest/fonts/materialdesignicons-webfont.ttf"
_MDI_CSS_URL = "https://cdn.jsdelivr.net/npm/@mdi/font@latest/css/materialdesignicons.css"

# Spacing of writes that are downgraded to write-without-response (see _create_transport).
_WRITE_WITHOUT_RESPONSE_DELAY_S = 0.02

# Icon & Message animation: the device handles at most 64 GIF frames.
_GIF_MAX_FRAMES = animation.GIF_MAX_FRAMES
_PING_PONG_PAUSE_FRAMES = 6
_PING_PONG_MS_PER_PX = 70
_PING_PONG_MAX_FRAME_MS = 150
_TEXT_GLYPH_GAP_PX = 1
_TEXT_SPACE_PX = 3
_SCROLL_PADDING_PX = 2

_Box = tuple[int, int, int, int]  # x, y, width, height


def _icon_message_layout(width: int, height: int) -> tuple[_Box, _Box]:
    """Where Icon & Message draws the icon and the text: (icon box, text box).

    The icon takes the top 55 % of the screen and the text the strip below it, both
    the full width of the screen. On the 48x24 display this keeps short texts such as
    a time or a temperature still; with the icon left of the text they would scroll.
    """
    icon_height = max(8, int(height * 0.55))
    return (0, 0, width, icon_height), (0, icon_height, width, height - icon_height)


# The device clock drifts and does not know about DST, so it is re-synced daily
# and whenever Home Assistant's UTC offset changes.
_TIME_RESYNC_INTERVAL = timedelta(hours=24)


class IDotMatrixDataUpdateCoordinator(DataUpdateCoordinator):
    """Manage data updates for an iDotMatrix device."""

    _mdi_codepoints: dict[str, int] = {}

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize."""
        self.entry = entry
        self.mac_address = entry.data[CONF_MAC_ADDRESS]
        self.device_name = entry.data[CONF_NAME]

        self._command_lock = asyncio.Lock()
        self._connected = False
        self._transport = None
        self._countdown_timer_unsub = None
        # Bumped whenever new content is shown; a scheduled restore only runs if
        # nothing else was shown since it was scheduled.
        self._content_generation = 0
        self._pending_restore: dict[str, Any] | None = None
        # Display Preview: exact pixels captured when they are sent (in memory only),
        # and the native-resolution GIF currently previewed.
        self._captured_preview: tuple[int, bytes] | None = None
        self._preview_key: tuple | None = None
        self.preview_native: bytes | None = None
        self.preview_version = dt_util.utcnow()
        self._clock_tick_unsub = None
        # UTC offset and time of the last successful time sync.
        self._time_synced_offset: timedelta | None = None
        self._time_synced_at = None
        self._state_dirty = False
        # Why the last device command failed (None if it succeeded), for error messages.
        self._last_command_error: Exception | None = None
        self._store: Store = Store(hass, 1, f"{DOMAIN}.{self.mac_address}")

        self._state: dict[str, Any] = {
            "is_on": False,
            "brightness": 255,
            "screen_flipped": False,
            "current_mode": "clock",
            "clock_style": _DEFAULT_CLOCK_STYLE,
            "clock_show_date": True,
            "clock_hour24": True,
            "clock_color": [255, 255, 255],
            "effect_mode": _DEFAULT_EFFECT_MODE,
            "effect_colors": [list(c) for c in _DEFAULT_EFFECT_COLORS],
            "last_message": "",
            "text_color": [255, 255, 255],
            "text_font_size": 24,
            "text_speed": 50,
            "text_background_color": [0, 0, 0],
            # Font for everything the integration draws as text (Text and Icon & Message).
            "text_font": text_fonts.DEFAULT_FONT,
            "last_image": "",
            "icon_message_icon": "mdi:information-outline",
            "icon_message_text": "",
            "last_image_kind": "file",
            # Behind Icon & Message and around/behind full-screen images (set by the
            # show_icon_message and show_image actions), [r, g, b].
            "background_color": [0, 0, 0],
            # Stored as [r, g, b] so the action can use any color, not just presets.
            "icon_message_text_color": [255, 255, 255],
            "icon_message_icon_color": [255, 255, 255],
            "scoreboard_home": 0,
            "scoreboard_away": 0,
            "countdown_minutes": 0,
            "countdown_seconds": 0,
            "countdown_timer_entity": "",
        }

        from idotmatrix.client import IDotMatrixClient
        from idotmatrix.connection_manager import ConnectionListener
        from idotmatrix.screensize import ScreenSize

        screen_size = ScreenSize[SCREEN_SIZES[entry.data.get(CONF_SCREEN_SIZE, DEFAULT_SCREEN_SIZE)]]
        # (width, height) in pixels: the 24x48 display is 48 wide and 24 high.
        self.screen_width, self.screen_height = screen_size.value
        self._client = IDotMatrixClient(
            screen_size=screen_size,
            mac_address=self.mac_address,
            transport_factory=self._create_transport,
            # Home Assistant handles SIGINT/SIGTERM itself.
            install_signal_handlers=False,
        )
        self._client.add_connection_listener(
            ConnectionListener(on_connected=None, on_disconnected=self._async_on_disconnected)
        )

        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=entry.options.get("scan_interval", DEFAULT_SCAN_INTERVAL)),
        )

    def _fire_event(self, event_type: str, data: dict[str, Any] | None = None) -> None:
        """Fire a device automation event."""
        event_data = {
            "device_id": self.entry.entry_id,
            "mac_address": self.mac_address,
        }
        if data:
            event_data.update(data)
        self.hass.bus.async_fire(f"{DOMAIN}_{event_type}", event_data)

    async def async_setup_client(self) -> None:
        """Load persisted state then attempt initial BLE connection."""
        stored = await self._store.async_load()
        if stored:
            for key, value in stored.items():
                if key in _PERSIST_KEYS:
                    self._state[key] = value
            # Pre-1.8 stored icon and message combined as "icon|message".
            legacy = stored.get("last_icon_message", "")
            if "|" in legacy and "icon_message_text" not in stored:
                icon_source, _, message = legacy.partition("|")
                self._state["icon_message_icon"] = icon_source.strip()
                self._state["icon_message_text"] = message.strip()
            # 1.7.5–1.8.0 stored Icon & Message colors as preset names, and up to
            # 1.9.3 the clock color too.
            for key in ("icon_message_text_color", "icon_message_icon_color", "clock_color"):
                if isinstance(self._state[key], str):
                    self._state[key] = list(COLOR_PRESETS.get(self._state[key], (255, 255, 255)))
            saved_timer = stored.get("countdown_timer_entity", "")
            if saved_timer:
                # Re-subscribe without triggering an immediate BLE command —
                # the device may not be connected yet at this point.
                self.hass.async_create_task(
                    self.async_set_countdown_timer(saved_timer, sync_now=False)
                )
        # The clock preview shows HA's time, so refresh it every minute in clock mode.
        @callback
        def _clock_tick(_now) -> None:
            if self._state.get("current_mode") == "clock":
                self.hass.async_create_task(self.async_request_refresh())

        self._clock_tick_unsub = async_track_time_change(self.hass, _clock_tick, second=0)
        try:
            await self._ble_connect()
        except Exception as ex:
            _LOGGER.info(
                "Initial connect to %s failed, will retry on next poll: %s",
                self.mac_address, ex,
            )

    def _create_transport(self, address_or_device, on_disconnected):
        """Library transport that connects through HA Bluetooth (local adapters and proxies)."""
        from bleak import BleakClient
        from bleak_retry_connector import establish_connection
        from idotmatrix.const import UUID_CHARACTERISTIC_WRITE_DATA
        from idotmatrix.transport import BleakTransport

        async def _connector(device, disconnected_callback):
            return await establish_connection(
                BleakClient, device, self.mac_address,
                disconnected_callback=disconnected_callback, max_attempts=3,
            )

        class _HaTransport(BleakTransport):
            async def write(self, data, response):
                # The library writes uploads with response, like the official app. If the
                # write characteristic only offers write-without-response (seen through an
                # ESPHome proxy), such writes fail with "Write not permitted" and drop the
                # connection, so downgrade them and space them out instead.
                if response:
                    char = self._client.services.get_characteristic(UUID_CHARACTERISTIC_WRITE_DATA)
                    if char is not None and "write" not in char.properties:
                        await super().write(data, response=False)
                        await asyncio.sleep(_WRITE_WITHOUT_RESPONSE_DELAY_S)
                        return
                await super().write(data, response)

        self._transport = _HaTransport(address_or_device, on_disconnected, connector=_connector)
        return self._transport

    async def _ble_connect(self) -> None:
        """Connect to the device via the BLEDevice that HA Bluetooth currently knows."""
        from homeassistant.components import bluetooth

        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, self.mac_address, connectable=True
        ) or bluetooth.async_ble_device_from_address(
            self.hass, self.mac_address, connectable=False
        )
        if ble_device is None:
            raise ValueError(
                f"Device {self.mac_address} not found in HA Bluetooth scan cache"
            )

        self._client.set_ble_device(ble_device)
        await self._client.connect()
        self._connected = True
        self._state["is_on"] = True
        _LOGGER.info("Device %s connected", self.mac_address)
        self.hass.async_create_task(self.async_request_refresh())
        self.hass.async_create_task(self.async_sync_time())

    async def _async_on_disconnected(self) -> None:
        """Called by the library when the connection to the device is lost."""
        if self._connected:
            self._connected = False
            _LOGGER.info("Device %s disconnected", self.mac_address)
            await self.async_request_refresh()

    def _link_up(self) -> bool:
        """Whether the BLE link is up, according to the Bluetooth stack."""
        return self._transport is not None and self._transport.is_connected

    async def _async_reset_connection(self) -> None:
        """Forget a link that died without a disconnect callback, so the next connect starts fresh."""
        self._connected = False
        try:
            await self._client.disconnect()
        except Exception as ex:
            _LOGGER.debug("Error resetting the connection to %s: %s", self.mac_address, ex)

    @property
    def connected(self) -> bool:
        """Return True if the BLE device is currently connected."""
        return self._connected

    async def _async_update_data(self) -> dict[str, Any]:
        """Return cached state; attempt reconnect each poll cycle if disconnected."""
        if not self._connected:
            _LOGGER.debug("Device %s not connected, attempting reconnect", self.mac_address)
            try:
                await self._ble_connect()
            except Exception as ex:
                _LOGGER.debug("Reconnect attempt failed for %s: %s", self.mac_address, ex)
        elif self._time_synced_at is not None:
            now = dt_util.now()
            if (
                now.utcoffset() != self._time_synced_offset
                or now - self._time_synced_at >= _TIME_RESYNC_INTERVAL
            ):
                _LOGGER.debug("Re-syncing time on %s", self.mac_address)
                await self.async_sync_time()
        if self._state_dirty:
            self._state_dirty = False
            await self._store.async_save(
                {k: self._state[k] for k in _PERSIST_KEYS if k in self._state}
            )
        await self.async_update_preview()
        return self._state.copy()

    async def _async_send_command(self, command_func, *args, **kwargs) -> bool:
        """Execute a device command under the command lock, reconnecting first if needed."""
        if not self._connected or not self._link_up():
            if self._connected:
                # The link went down without firing the disconnect callback
                _LOGGER.debug("Stale BLE client detected for %s, reconnecting", self.mac_address)
                await self._async_reset_connection()
            else:
                _LOGGER.debug("Not connected to %s, attempting reconnect before command", self.mac_address)
            try:
                await self._ble_connect()
            except Exception:
                pass
        async with self._command_lock:
            try:
                await command_func(*args, **kwargs)
                self._state_dirty = True
                self._last_command_error = None
                return True
            except Exception as ex:
                _LOGGER.warning("Command failed for %s: %s", self.mac_address, ex)
                self._last_command_error = ex
                # Only mark as disconnected if the BLE client is actually gone;
                # non-BLE errors (e.g. PIL OSError for a missing font file) must
                # not trigger a spurious disconnect/reconnect cycle.
                if self._connected and not self._link_up():
                    await self._async_reset_connection()
                    self.hass.async_create_task(self.async_request_refresh())
                return False

    # Display control

    def command_error(self) -> DisplayError:
        """Error explaining why the last device command failed."""
        if not self.connected:
            return DisplayError("not_connected", device=self.device_name)
        if self._last_command_error is not None:
            return DisplayError(
                "command_failed", device=self.device_name,
                error=str(self._last_command_error) or type(self._last_command_error).__name__,
            )
        return DisplayError("action_failed", device=self.device_name)

    async def async_turn_on(self) -> bool:
        """Turn on the display."""
        success = await self._async_send_command(self._client.common.turn_on)
        if success:
            self._state["is_on"] = True
            self._fire_event("display_on")
        return success

    async def async_turn_off(self) -> bool:
        """Turn off the display."""
        success = await self._async_send_command(self._client.common.turn_off)
        if success:
            self._state["is_on"] = False
            self._fire_event("display_off")
            self._fire_event("turned_off")
        return success

    async def async_set_brightness(self, brightness: int) -> bool:
        """Set display brightness (HA 0–255 → device 5–100%)."""
        device_brightness = max(5, int((brightness / 255) * 100))
        success = await self._async_send_command(
            self._client.common.set_brightness, device_brightness
        )
        if success:
            self._state["brightness"] = brightness
            self._fire_event("brightness_changed", {"brightness": brightness})
        return success

    async def async_set_screen_flip(self, flipped: bool) -> bool:
        """Set screen rotation."""
        success = await self._async_send_command(
            self._client.common.set_screen_flipped, flipped
        )
        if success:
            self._state["screen_flipped"] = flipped
            self._fire_event("screen_flipped", {"flipped": flipped})
        return success

    # Mode switching and temporary content

    def _set_current_mode(self, mode: str) -> None:
        """Record that new content of the given mode is on screen."""
        self._state["current_mode"] = mode
        self._content_generation += 1

    async def async_activate_mode(self, mode: str) -> bool:
        """Re-show the last content of a mode (what Display Mode does when selected)."""
        state = self._state
        if mode == "clock":
            return await self.async_set_clock_mode(
                CLOCK_STYLES[state.get("clock_style", _DEFAULT_CLOCK_STYLE)]
            )
        if mode == "text":
            return bool(state.get("last_message")) and await self.async_display_text(state["last_message"])
        if mode == "effect":
            return await self.async_display_effect(
                EFFECT_TYPES[state.get("effect_mode", _DEFAULT_EFFECT_MODE)]
            )
        if mode == "image":
            src = state.get("last_image", "")
            has_icon_msg = bool(state.get("icon_message_text"))
            if has_icon_msg and (state.get("last_image_kind") == "icon_message" or not src):
                return await self.async_display_icon_message()
            return bool(src) and await self.async_display_image(src)
        if mode == "chronograph":
            return await self.async_start_chronograph()
        if mode == "scoreboard":
            return await self.async_display_scoreboard(
                state.get("scoreboard_home", 0), state.get("scoreboard_away", 0)
            )
        if mode == "countdown":
            return await self.async_start_countdown(
                state.get("countdown_minutes", 0), state.get("countdown_seconds", 0)
            )
        return False

    def snapshot_for_restore(self) -> dict[str, Any]:
        """Capture what is on screen now, to bring it back after temporary content.

        If temporary content with a pending restore is still showing, its snapshot is
        reused, so back-to-back notifications all return to the original screen.
        """
        pending = self._pending_restore
        if pending and pending["generation"] == self._content_generation:
            return pending["snapshot"]
        return {
            "mode": self._state.get("current_mode", "clock"),
            "state": {k: copy.deepcopy(self._state[k]) for k in _RESTORE_KEYS if k in self._state},
        }

    def schedule_restore(self, snapshot: dict[str, Any], delay: timedelta) -> None:
        """Restore the snapshot after delay, unless other content is shown meanwhile."""
        self.cancel_pending_restore()
        generation = self._content_generation

        @callback
        def _restore(_now) -> None:
            self._pending_restore = None
            if self._content_generation == generation:
                self.hass.async_create_task(self._async_restore(snapshot))

        self._pending_restore = {
            "generation": generation,
            "snapshot": snapshot,
            "unsub": async_call_later(self.hass, delay, _restore),
        }

    def cancel_pending_restore(self) -> None:
        """Drop a scheduled restore (e.g. when a countdown is paused or stopped)."""
        if self._pending_restore is not None:
            self._pending_restore["unsub"]()
            self._pending_restore = None

    async def _async_restore(self, snapshot: dict[str, Any]) -> None:
        _LOGGER.debug("Restoring %s after temporary content", snapshot["mode"])
        self._state.update(copy.deepcopy(snapshot["state"]))
        try:
            await self.async_activate_mode(snapshot["mode"])
        except DisplayError as ex:
            _LOGGER.warning("Could not restore %s: %s", snapshot["mode"], ex)
        await self.async_request_refresh()

    # Text

    async def async_display_text(
        self,
        message: str,
        font_size: int | None = None,
        color: list[int] | None = None,
        speed: int | None = None,
        background_color: list[int] | None = None,
        font: str | None = None,
    ) -> bool:
        """Display a scrolling text message.

        Settings that are not given use the last ones (set via the show_text action),
        so Text: Message and Display Mode re-sends look the same as before.
        """
        if font is not None:
            self._state["text_font"] = font
        if font_size is not None:
            self._state["text_font_size"] = font_size
        if color is not None:
            self._state["text_color"] = list(color)
        if speed is not None:
            self._state["text_speed"] = speed
        if background_color is not None:
            self._state["text_background_color"] = list(background_color)
        text = message.translate(text_fonts.SUBSTITUTES)
        face = await self._async_text_mode_face(text)
        background = tuple(self._state.get("text_background_color", (0, 0, 0)))
        color = tuple(self._state["text_color"])
        speed = self._state["text_speed"]
        success = await self._async_send_command(
            self._client.text.show_text,
            text,
            font_path=face.path,
            font_size=face.size,
            text_color=color,
            speed=speed,
            # None keeps the device's plain black background.
            text_bg_color=None if background == (0, 0, 0) else background,
        )
        if success:
            self._state["last_message"] = message
            self._set_current_mode("text")
            self._fire_event("text_displayed", {"message": message})
        return success

    # Clock

    async def async_show_clock(
        self,
        style: int | None = None,
        show_date: bool | None = None,
        hour24: bool | None = None,
        color: list[int] | None = None,
    ) -> bool:
        """Store the given clock settings, then show the clock with all stored settings."""
        if show_date is not None:
            self._state["clock_show_date"] = show_date
        if hour24 is not None:
            self._state["clock_hour24"] = hour24
        if color is not None:
            self._state["clock_color"] = list(color)
        if style is None:
            style = CLOCK_STYLES[self._state.get("clock_style", _DEFAULT_CLOCK_STYLE)]
        return await self.async_set_clock_mode(style)

    async def async_set_clock_mode(self, style: int) -> bool:
        """Set clock display style, passing the stored show_date/hour24/color settings."""
        show_date = self._state.get("clock_show_date", True)
        hour24 = self._state.get("clock_hour24", True)
        color = tuple(self._state.get("clock_color", (255, 255, 255)))
        success = await self._async_send_command(
            self._client.clock.show, style,
            show_date=show_date,
            hour24=hour24,
            color=color,
        )
        if success:
            self._set_current_mode("clock")
            self._state["clock_style"] = _CLOCK_STYLE_BY_ID.get(style, _DEFAULT_CLOCK_STYLE)
            self._fire_event("clock_mode_set", {"style": style})
        return success

    async def async_set_clock_show_date(self, show_date: bool) -> bool:
        """Toggle date display on the clock and re-send."""
        return await self.async_show_clock(show_date=show_date)

    async def async_set_clock_hour24(self, hour24: bool) -> bool:
        """Toggle 24-hour format on the clock and re-send."""
        return await self.async_show_clock(hour24=hour24)

    async def async_set_clock_color(self, color: list[int]) -> bool:
        """Change the clock color ([r, g, b]) and re-send."""
        return await self.async_show_clock(color=color)

    async def async_sync_time(self) -> bool:
        """Synchronize device time with Home Assistant."""
        now = dt_util.now()
        success = await self._async_send_command(
            self._client.common.set_time, now.replace(tzinfo=None)
        )
        if success:
            self._time_synced_offset = now.utcoffset()
            self._time_synced_at = now
        return success

    # Effects

    async def async_display_effect(self, effect_type: int, colors: list[list[int]] | None = None) -> bool:
        """Display a visual effect in the given colors (2–7 [r, g, b]), else the stored ones."""
        if colors is not None:
            self._state["effect_colors"] = [list(c) for c in colors]
        success = await self._async_send_command(
            self._client.effect.show,
            effect_type,
            [tuple(c) for c in self._state.get("effect_colors", _DEFAULT_EFFECT_COLORS)],
        )
        if success:
            self._set_current_mode("effect")
            self._state["effect_mode"] = _EFFECT_MODE_BY_ID.get(effect_type, _DEFAULT_EFFECT_MODE)
            self._fire_event("effect_displayed", {"effect_type": effect_type})
        return success

    # Image

    async def async_display_image(
        self, image_source: str, sharpen: bool = True, background_color: list[int] | None = None
    ) -> bool:
        """Display an image from a local file path or http(s) URL.

        Raises DisplayError if the image can't be loaded; returns False if the
        device did not accept it.
        """
        from PIL import UnidentifiedImageError

        if background_color is not None:
            self._state["background_color"] = list(background_color)
        try:
            image_data = await self._fetch_image_data(image_source)
            try:
                is_gif, upload_data, native = await self.hass.async_add_executor_job(
                    self._adapt_image, image_data, sharpen, animation.is_lametric(image_source)
                )
            except UnidentifiedImageError as ex:
                raise DisplayError("not_an_image", source=image_source) from ex
            if is_gif:
                # GIF upload uses its own command byte (1) which signals the device
                # to enter animation mode directly. Calling image.set_mode(EnableDIY)
                # first puts the device into static-image mode (command 0), which
                # causes it to ignore the subsequent GIF packets — leaving a black screen.
                success = await self._async_send_command(self._send_gif_blocks, upload_data)
            else:
                success = await self._upload_static_image(upload_data, self._background())
        except DisplayError as ex:
            _LOGGER.warning("Failed to display image %s: %s", image_source, ex)
            raise
        except Exception as ex:
            _LOGGER.warning("Failed to display image %s: %s", image_source, ex)
            raise DisplayError("image_failed", source=image_source, error=ex) from ex
        if success:
            self._set_current_mode("image")
            self._captured_preview = (self._content_generation, native)
            self._state["last_image_kind"] = "file"
            self._state["last_image"] = image_source
            self._fire_event("image_displayed", {"source": image_source})
        return success

    async def async_display_icon_message(self) -> bool:
        """Display the stored icon on the top portion and the stored text below.

        Icon, text and colors come from the Icon & Message entities (or the
        show_icon_message action); the icon color only applies to MDI icons
        (image files keep their own colors).
        """
        from PIL import UnidentifiedImageError

        message = self._state.get("icon_message_text", "").strip()
        icon_source = self._state.get("icon_message_icon", "").strip()
        if not icon_source or not message:
            raise DisplayError("icon_message_incomplete")
        try:
            try:
                gif_data = await self._async_build_icon_message_gif()
            except UnidentifiedImageError as ex:
                raise DisplayError("not_an_image", source=icon_source) from ex
            # The GIF is already canvas-sized with a tiny palette, so it skips the
            # library's normalisation (which would also cap the animation at 2 s).
            success = await self._async_send_command(self._send_gif_blocks, gif_data)
        except DisplayError as ex:
            _LOGGER.warning("Failed to display icon+message: %s", ex)
            raise
        except Exception as ex:
            _LOGGER.warning("Failed to display icon+message: %s", ex)
            raise DisplayError("image_failed", source=icon_source, error=ex) from ex
        if success:
            self._set_current_mode("image")
            self._captured_preview = (self._content_generation, gif_data)
            self._state["last_image_kind"] = "icon_message"
            self._fire_event("image_displayed", {"message": message})
        return success

    async def _async_build_icon_message_gif(self) -> bytes:
        """Render the stored Icon & Message settings into the GIF sent to the device."""
        icon_source = self._state.get("icon_message_icon", "").strip()
        if icon_source.startswith("mdi:"):
            icon_data = await self._get_mdi_icon_bytes(
                icon_source[4:], tuple(self._state["icon_message_icon_color"])
            )
        else:
            icon_data = await self._fetch_image_data(icon_source)
        return await self.hass.async_add_executor_job(
            self._create_icon_message_gif,
            icon_data, self._state.get("icon_message_text", "").strip(), self.screen_width, self.screen_height,
            tuple(self._state["icon_message_text_color"]), self._background(), self._state["text_font"],
        )

    # Display Preview

    async def async_update_preview(self) -> None:
        """Re-render the preview if what is on screen may have changed."""
        mode = self._state.get("current_mode", "clock")
        now = dt_util.now()
        key = (
            self._content_generation,
            self._state.get("is_on", False),
            (now.hour, now.minute) if mode == "clock" else None,
        )
        if key == self._preview_key:
            return
        self._preview_key = key
        try:
            native = await self._async_render_preview(mode, now)
        except Exception as ex:
            _LOGGER.debug("Preview rendering failed for %s: %s", mode, ex)
            native = await self.hass.async_add_executor_job(
                preview.blank_gif, self.screen_width, self.screen_height
            )
        if native != self.preview_native:
            self.preview_native = native
            self.preview_version = dt_util.utcnow()

    async def _async_render_preview(self, mode: str, now) -> bytes:
        """Native-resolution GIF approximating what the display shows right now."""
        width, height = self.screen_width, self.screen_height
        state = self._state
        if not state.get("is_on", False):
            return await self.hass.async_add_executor_job(preview.blank_gif, width, height)
        captured = self._captured_preview
        if captured is not None and captured[0] == self._content_generation:
            return captured[1]
        if mode == "image":
            # Nothing captured yet (e.g. after a restart): rebuild from the stored settings.
            if state.get("last_image_kind") == "icon_message" and state.get("icon_message_text"):
                return await self._async_build_icon_message_gif()
            if state.get("last_image"):
                image_data = await self._fetch_image_data(state["last_image"])
                _, _, native = await self.hass.async_add_executor_job(
                    self._adapt_image, image_data, True, animation.is_lametric(state["last_image"])
                )
                return native
            return await self.hass.async_add_executor_job(preview.blank_gif, width, height)
        if mode == "text" and state.get("last_message"):
            text = state["last_message"].translate(text_fonts.SUBSTITUTES)
            face = await self._async_text_mode_face(text)
            return await self.hass.async_add_executor_job(
                preview.text_preview_gif, text,
                face.path, face.size, tuple(state.get("text_color", (255, 255, 255))), width, height,
                tuple(state.get("text_background_color", (0, 0, 0))),
            )
        icon, label, color = preview.fallback_spec(mode, state, now)
        icon_data = await self._get_mdi_icon_bytes(icon[4:], color)
        return await self.hass.async_add_executor_job(
            self._create_icon_message_gif, icon_data, label, width, height, color, (0, 0, 0), state["text_font"]
        )

    async def async_update_icon_message(
        self,
        display: bool = False,
        background_color: list[int] | None = None,
        font: str | None = None,
        **settings: str,
    ) -> bool:
        """Store Icon & Message settings, then display if asked to or if it is on screen.

        settings keys: icon, text, text_color, icon_color (colors as [r, g, b]).
        font is the shared Font setting, also used by text mode.
        """
        if font is not None:
            self._state["text_font"] = font
        if background_color is not None:
            self._state["background_color"] = list(background_color)
        for key, value in settings.items():
            self._state[f"icon_message_{key}"] = value
        on_screen = (
            self._state.get("current_mode") == "image"
            and self._state.get("last_image_kind") == "icon_message"
        )
        if display or on_screen:
            return await self.async_display_icon_message()
        return True

    async def _get_mdi_icon_bytes(self, icon_name: str, color: tuple) -> bytes:
        """Return PNG bytes for an MDI icon, downloading the font/CSS on first use."""
        font_path = self.hass.config.path(".storage/idotmatrix_mdi_font.ttf")
        css_path = self.hass.config.path(".storage/idotmatrix_mdi_icons.css")

        async def _ensure(path: str, url: str) -> None:
            exists = await self.hass.async_add_executor_job(os.path.exists, path)
            if not exists:
                _LOGGER.info("Downloading MDI asset: %s", url)
                data = await self._download(url)
                def _write(d: bytes) -> None:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "wb") as fh:
                        fh.write(d)
                await self.hass.async_add_executor_job(_write, data)

        await _ensure(font_path, _MDI_FONT_URL)
        await _ensure(css_path, _MDI_CSS_URL)

        # Render at exactly the size of the icon area so the glyph is pixel-exact and
        # needs no rescaling (rescaling a square render into the strip squished it).
        _, _, icon_width, icon_height = _icon_message_layout(self.screen_width, self.screen_height)[0]
        return await self.hass.async_add_executor_job(
            self._render_mdi_icon, icon_name, font_path, css_path, min(icon_width, icon_height), color
        )

    @classmethod
    def _render_mdi_icon(
        cls, icon_name: str, font_path: str, css_path: str, size: int, color: tuple = (255, 255, 255)
    ) -> bytes:
        """Render an MDI icon in the given color to a square RGB PNG on black."""
        import re
        from PIL import Image, ImageDraw, ImageFont

        if not cls._mdi_codepoints:
            with open(css_path, "r", encoding="utf-8") as fh:
                css = fh.read()
            # Support both ::before (CSS3) and :before (older) pseudo-element formats.
            cls._mdi_codepoints = {
                name: int(cp, 16)
                for name, cp in re.findall(
                    r'\.mdi-([\w-]+)::?before\s*\{[^}]*content:\s*"\\([0-9A-Fa-f]+)"', css
                )
            }
            import logging as _logging
            _logging.getLogger(__name__).debug(
                "MDI codepoints loaded: %d icons from CSS", len(cls._mdi_codepoints)
            )

        codepoint = cls._mdi_codepoints.get(icon_name)
        if codepoint is None:
            raise DisplayError("mdi_unknown", name=icon_name, url=MDI_ICONS_URL)

        import logging as _logging
        _log = _logging.getLogger(__name__)

        font = ImageFont.truetype(font_path, size=max(size - 2, 8))
        # Transparent, so the icon sits on whatever background it is shown on.
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        # No anti-aliasing: grey edge pixels look muddy on an LED matrix and bloat the GIF.
        draw.fontmode = "1"
        char = chr(codepoint)
        bbox = draw.textbbox((0, 0), char, font=font)
        _log.debug(
            "MDI icon %r: codepoint U+%05X, font size %d, img %dx%d, bbox %s",
            icon_name, codepoint, max(size - 2, 8), size, size, bbox,
        )
        x = (size - (bbox[2] - bbox[0])) // 2 - bbox[0]
        y = (size - (bbox[3] - bbox[1])) // 2 - bbox[1]
        draw.text((x, y), char, font=font, fill=color)

        pixels = list(img.getdata())
        lit = sum(1 for p in pixels if p[3])
        _log.debug("MDI icon %r rendered: %d/%d lit pixels", icon_name, lit, len(pixels))

        out = io.BytesIO()
        img.save(out, format="PNG")
        return out.getvalue()

    async def _async_text_mode_face(self, message: str) -> text_fonts.Face:
        """The selected font at the size text mode uses for the current font size."""
        # Below 32 rows the library draws every character in the 8x16 cell.
        if self.screen_height < 32:
            cell = text_fonts.SMALL_TEXT_CELL
        else:
            # Only the small cell depends on the message; keep the cache key short.
            cell, message = text_fonts.TEXT_CELL, ""
        return await self.hass.async_add_executor_job(
            text_fonts.text_mode_face, self._state["text_font"], self._state["text_font_size"], cell, message
        )

    def _background(self) -> tuple[int, int, int]:
        return tuple(self._state.get("background_color", (0, 0, 0)))

    async def async_set_text_font(self, font: str) -> bool:
        """Select the font for text, and redraw text that is on screen with it."""
        self._state["text_font"] = font
        self._state_dirty = True
        if self._pending_restore is not None:
            # A font picked while temporary content shows must survive its restore.
            self._pending_restore["snapshot"]["state"]["text_font"] = font
        mode = self._state.get("current_mode")
        if mode == "text" and self._state.get("last_message"):
            return await self.async_display_text(self._state["last_message"])
        if mode == "image" and self._state.get("last_image_kind") == "icon_message":
            return await self.async_display_icon_message()
        return True

    async def _get_lametric_icon_bytes(self, source: str) -> bytes:
        """Return a LaMetric icon (GIF or PNG) for ``lam:<id>``, downloading it on first use."""
        import aiohttp

        try:
            icon_id = animation.lametric_icon_id(source)
        except ValueError:
            raise DisplayError("lametric_invalid", source=source) from None
        path = self.hass.config.path(f".storage/idotmatrix_lametric/{icon_id}")

        def _read() -> bytes | None:
            try:
                with open(path, "rb") as fh:
                    return fh.read()
            except FileNotFoundError:
                return None

        data = await self.hass.async_add_executor_job(_read)
        if data is not None:
            return data
        _LOGGER.info("Downloading LaMetric icon %s", icon_id)
        try:
            data = await self._download(animation.LAMETRIC_ICON_URL.format(icon_id))
        except DisplayError as ex:
            if isinstance(ex.__cause__, aiohttp.ClientResponseError) and ex.__cause__.status == 404:
                raise DisplayError("lametric_unknown", icon_id=icon_id, url=LAMETRIC_ICONS_URL) from ex
            raise

        def _write() -> None:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(data)

        await self.hass.async_add_executor_job(_write)
        return data

    async def _fetch_image_data(self, source: str) -> bytes:
        """Return raw bytes from a ``lam:<id>`` LaMetric icon, local file path or http(s) URL."""
        if animation.is_lametric(source):
            return await self._get_lametric_icon_bytes(source)
        if source.startswith("mdi:"):
            raise DisplayError("mdi_not_supported", source=source)
        if source.startswith(("http://", "https://")):
            # allowlist_external_urls is empty by default; once the admin lists URLs,
            # only those can be fetched (the URL comes from entities and actions any
            # user can use, and could point into the local network).
            urls = self.hass.config.allowlist_external_urls
            if urls and not self.hass.config.is_allowed_external_url(source):
                raise DisplayError("image_url_not_allowed", url=source)
            return await self._download(source)
        def _read() -> bytes | None:
            # Only folders in allowlist_external_dirs (by default /config/www and the
            # media folders): the path comes from entities and actions any user can use.
            if not self.hass.config.is_allowed_path(source):
                return None
            with open(source, "rb") as fh:
                return fh.read()
        try:
            data = await self.hass.async_add_executor_job(_read)
        except PermissionError as ex:
            raise DisplayError("image_failed", source=source, error=ex) from ex
        except OSError:
            raise source_not_found(source) from None
        if data is None:
            raise DisplayError("image_path_not_allowed", source=source)
        return data

    async def _download(self, url: str) -> bytes:
        """Download ``url``; DisplayError (caused by the aiohttp error) if that fails."""
        import aiohttp

        session = async_get_clientsession(self.hass)
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                resp.raise_for_status()
                return await resp.read()
        except aiohttp.ClientResponseError as ex:
            raise DisplayError("download_failed", url=url, error=f"HTTP {ex.status} {ex.message}") from ex
        except asyncio.TimeoutError as ex:
            raise DisplayError("download_failed", url=url, error="no response within 30 s") from ex
        except aiohttp.ClientError as ex:
            raise DisplayError("download_failed", url=url, error=str(ex) or type(ex).__name__) from ex

    def _adapt_image(
        self, image_data: bytes, sharpen: bool, pixel_art: bool = False
    ) -> tuple[bool, bytes, bytes]:
        """Prepare image bytes for upload; also return the exact on-screen pixels.

        Returns (is_gif, upload_data, native_preview_gif). Pixel art (LaMetric icons)
        is enlarged with sharp pixels into a GIF here, keeping its frame timing. Other
        GIFs are normalised by the library (canvas size, palette, frame limit) and
        uploaded as-is; static images are uploaded as processed PNG and the library's
        own canvas adaptation is repeated here so the preview matches what it sends.
        """
        from idotmatrix.modules.image import ImageModule
        from idotmatrix.util.image_utils import ResizeMode

        width, height = self.screen_width, self.screen_height
        bg = self._background()
        if pixel_art:
            gif_data = animation.fullscreen_gif(image_data, width, height, bg)
            return True, gif_data, gif_data
        if self._detect_gif(image_data):
            gif_data = self._client.gif._load_gif_and_adapt_to_canvas(
                io.BytesIO(image_data), (width, height), ResizeMode.FIT, True, bg, None,
            )
            return True, gif_data, gif_data
        processed = self._process_static_image(image_data, sharpen, bg)
        rgb = ImageModule._load_image_and_adapt_to_canvas(
            io.BytesIO(processed), (width, height), ResizeMode.FIT, False, bg
        )
        return False, processed, preview.rgb_to_gif(rgb, width, height)

    async def _upload_static_image(self, image_data: bytes, background_color: tuple) -> bool:
        """Upload static image bytes to the device."""
        ok = await self._async_send_command(self._client.image.set_mode)
        if not ok:
            return False
        return await self._async_send_command(
            self._client.image.upload_image_file, io.BytesIO(image_data),
            background_color=background_color,
        )

    async def _send_gif_blocks(self, gif_data: bytes) -> None:
        """Upload canvas-sized GIF bytes as they are and show them right away.

        Like the library's upload_gif_file(), minus its conversion: the GIF is already
        normalised (or rendered for the canvas), and the preview captures exactly these
        bytes. The device acknowledges every 4 KB block before the next one is sent.
        """
        from idotmatrix.util.device_material import INDEX_SHOW_NOW

        packets = self._client.gif.create_gif_data_packets(gif_data, gif_type=INDEX_SHOW_NOW, time_sign=0)
        _LOGGER.debug(
            "Uploading GIF to %s: %d bytes in %d block(s)", self.mac_address, len(gif_data), len(packets)
        )
        await self._client._connection_manager.send_packets(packets, response=True, wait_for_ack=True)

    @staticmethod
    def _detect_gif(image_data: bytes) -> bool:
        """Return True if the raw bytes start with a GIF header."""
        return image_data[:6] in (b"GIF87a", b"GIF89a")

    @staticmethod
    def _process_static_image(image_data: bytes, sharpen: bool, bg_color: tuple = (0, 0, 0)) -> bytes:
        """Resize and optionally sharpen a static image; return PNG bytes."""
        from PIL import Image, ImageFilter, ImageOps

        img = Image.open(io.BytesIO(image_data))
        if img.mode in ("RGBA", "LA", "P"):
            if img.mode == "P":
                img = img.convert("RGBA")
            bg = Image.new("RGB", img.size, bg_color)
            bg.paste(img, mask=img.split()[-1] if img.mode in ("RGBA", "LA") else None)
            img = bg
        else:
            img = img.convert("RGB")
        try:
            img = ImageOps.exif_transpose(img)
        except Exception:
            pass
        if sharpen:
            img = img.filter(ImageFilter.UnsharpMask(radius=1, percent=150, threshold=3))
        out = io.BytesIO()
        img.save(out, format="PNG")
        return out.getvalue()

    @staticmethod
    def _create_icon_message_gif(
        icon_data: bytes,
        message: str,
        width: int,
        height: int,
        text_color: tuple,
        bg_color: tuple,
        font_name: str = text_fonts.DEFAULT_FONT,
    ) -> bytes:
        """Create an animated GIF of the screen's size: the icon, and scrolling text.

        Animated icons (GIFs, e.g. LaMetric icons) keep animating; the icon and text
        loops are combined so both restart cleanly when the GIF loops.
        """
        from PIL import Image, ImageDraw

        icon_box, text_box = _icon_message_layout(width, height)
        icon_x, icon_y, icon_width, icon_height = icon_box
        text_left, text_top, text_box_width, text_height = text_box

        # Fit into the icon area keeping the aspect ratio, centred.
        icon_frames = [
            (ms, animation.fit_image(img, icon_width, icon_height))
            for ms, img in animation.load_frames(icon_data, bg_color)
        ]

        # The largest size at which every font pixel is a whole number of LEDs and the
        # text fits the strip. Gaps and spaces scale with the font pixel.
        face, text_y = text_fonts.strip_face(font_name, text_height)
        font_px = face.px
        font = text_fonts.load(face)
        message = message.translate(text_fonts.SUBSTITUTES)
        # Render glyph by glyph, trim each to the pixels actually drawn, and join them
        # with a one-font-pixel gap. This is tighter than the font's own spacing, and the
        # width comes from real pixels: mono (fontmode "1") glyphs are 1–2 px wider
        # than textbbox() reports, which broke the fits-or-scrolls decision.
        # The vertical position comes from the font's tallest accented capitals and
        # descenders, not from the message, so the baseline never moves.
        glyphs = []
        for char in message:
            if char.isspace():
                glyphs.append(Image.new("L", (_TEXT_SPACE_PX * font_px, text_height), 0))
                continue
            glyph = Image.new("L", (text_height * 2, text_height), 0)
            glyph_draw = ImageDraw.Draw(glyph)
            glyph_draw.fontmode = "1"
            # Same y for every glyph keeps them on a common baseline.
            glyph_draw.text((text_height // 2, text_y), char, font=font, fill=255)
            ink = glyph.getbbox()
            if ink:
                glyphs.append(glyph.crop((ink[0], 0, ink[2], text_height)))
        gap = _TEXT_GLYPH_GAP_PX * font_px
        text_width = max(1, sum(g.width for g in glyphs) + gap * (len(glyphs) - 1))
        mask = Image.new("L", (text_width, text_height), 0)
        x = 0
        for glyph in glyphs:
            mask.paste(glyph, (x, 0))
            x += glyph.width + gap
        text_surf = Image.new("RGB", mask.size, bg_color)
        text_surf.paste(text_color, mask=mask)

        # Text that fits is shown centred and still. Longer text ping-pongs: it starts
        # left-aligned, scrolls until its right edge meets the screen edge, pauses, and
        # scrolls back, so it never leaves the screen. Frame count stays within the
        # device's 64-frame limit by scrolling more pixels per frame for long text.
        # Scrolling text keeps a small gap to the screen edges at both turning points.
        overflow = text_width + 2 * _SCROLL_PADDING_PX - text_box_width
        if text_width <= text_box_width:
            text_timeline = [(1000, (text_box_width - text_width) // 2)]
            pauses: tuple[int, ...] = ()
        else:
            max_steps = (_GIF_MAX_FRAMES - 2 * _PING_PONG_PAUSE_FRAMES) // 2
            step = math.ceil(overflow / max_steps)
            offsets = list(range(0, overflow, step)) + [overflow]
            frame_ms = min(_PING_PONG_MAX_FRAME_MS, _PING_PONG_MS_PER_PX * step)
            pause_ms = _PING_PONG_PAUSE_FRAMES * frame_ms
            text_timeline = [(ms, _SCROLL_PADDING_PX - o) for ms, o in (
                [(pause_ms, offsets[0])]
                + [(frame_ms, o) for o in offsets[1:-1]]
                + [(pause_ms, offsets[-1])]
                + [(frame_ms, o) for o in offsets[-2:0:-1]]
            )]
            pauses = (0, len(offsets) - 1)

        # Both loops restart together; the text pauses absorb the length difference.
        timeline = animation.combine(
            [(ms, i) for i, (ms, _) in enumerate(icon_frames)], text_timeline, pauses
        )
        frames = []
        for _, (icon_index, x) in timeline:
            icon_img = icon_frames[icon_index][1]
            frame = Image.new("RGB", (width, height), bg_color)
            frame.paste(icon_img, (
                icon_x + (icon_width - icon_img.width) // 2,
                icon_y + (icon_height - icon_img.height) // 2,
            ))
            # Scrolling text stays within its box.
            text_area = Image.new("RGB", (text_box_width, text_height), bg_color)
            text_area.paste(text_surf, (x, 0))
            frame.paste(text_area, (text_left, text_top))
            frames.append(frame)

        import logging as _logging
        _logging.getLogger(__name__).debug(
            "icon+message GIF: screen=%dx%d icon=%s text=%s msg_w=%d "
            "icon_frames=%d frames=%d loop=%dms",
            width, height, icon_box, text_box, text_width, len(icon_frames), len(frames),
            animation.cycle_ms(timeline),
        )

        gif_bytes = animation.save_gif(frames, [int(ms) for ms, _ in timeline])
        _logging.getLogger(__name__).debug(
            "icon+message GIF size: %d bytes", len(gif_bytes)
        )
        return gif_bytes

    # Scoreboard

    @property
    def scoreboard_max(self) -> int:
        """Highest score the display shows on one side (99 on the 24x48, else 999)."""
        return self._client.scoreboard.max_count

    async def async_display_scoreboard(self, home: int, away: int) -> bool:
        """Display a scoreboard with two scores (0 to scoreboard_max each)."""
        home = max(0, min(self.scoreboard_max, home))
        away = max(0, min(self.scoreboard_max, away))
        success = await self._async_send_command(
            self._client.scoreboard.show, home, away
        )
        if success:
            self._set_current_mode("scoreboard")
            self._state["scoreboard_home"] = home
            self._state["scoreboard_away"] = away
            self._fire_event("scoreboard_displayed", {"home": home, "away": away})
        return success

    # Countdown

    async def async_start_countdown(self, minutes: int, seconds: int) -> bool:
        """Start the countdown from the given duration (0–59 min, 0–59 sec)."""
        success = await self._async_send_command(
            self._client.countdown.start, minutes, seconds
        )
        if success:
            self._set_current_mode("countdown")
            self._state["countdown_minutes"] = minutes
            self._state["countdown_seconds"] = seconds
            self._fire_event("countdown_started", {"minutes": minutes, "seconds": seconds})
        return success

    async def async_pause_countdown(self) -> bool:
        """Pause the running countdown."""
        success = await self._async_send_command(self._client.countdown.pause)
        if success:
            self.cancel_pending_restore()
            self._fire_event("countdown_paused")
        return success

    async def async_stop_countdown(self) -> bool:
        """Stop (disable) the countdown."""
        success = await self._async_send_command(self._client.countdown.stop)
        if success:
            self.cancel_pending_restore()
            self._fire_event("countdown_stopped")
        return success

    async def async_restart_countdown(self) -> bool:
        """Restart the countdown from its original duration."""
        success = await self._async_send_command(self._client.countdown.restart)
        if success:
            self._set_current_mode("countdown")
            self._fire_event("countdown_restarted")
        return success

    async def async_set_countdown_timer(self, entity_id: str, *, sync_now: bool = True) -> None:
        """Link to a HA Timer entity; pass empty string to unlink.

        sync_now=False skips the immediate BLE command on load so the device
        is not contacted before the BLE connection is established.
        """
        if self._countdown_timer_unsub is not None:
            self._countdown_timer_unsub()
            self._countdown_timer_unsub = None

        self._state["countdown_timer_entity"] = entity_id
        self._state_dirty = True

        if not entity_id:
            return

        @callback
        def _on_timer_state_change(event) -> None:
            new_state = event.data.get("new_state")
            old_state = event.data.get("old_state")
            if new_state is None:
                return
            old_s = old_state.state if old_state else None
            new_s = new_state.state

            if new_s == "active" and old_s == "paused":
                self.hass.async_create_task(self.async_restart_countdown())
            elif new_s == "active":
                result = _parse_timer_remaining(new_state)
                if result:
                    self.hass.async_create_task(
                        self.async_start_countdown(*result)
                    )
            elif new_s == "paused":
                self.hass.async_create_task(self.async_pause_countdown())
            elif new_s == "idle":
                self.hass.async_create_task(self.async_stop_countdown())
            self.hass.async_create_task(self.async_request_refresh())

        self._countdown_timer_unsub = async_track_state_change_event(
            self.hass, entity_id, _on_timer_state_change
        )

        if not sync_now:
            return

        # Sync with the timer's current state immediately
        timer_state = self.hass.states.get(entity_id)
        if timer_state is None:
            _LOGGER.warning("Countdown timer entity %r not found", entity_id)
            return
        if timer_state.state == "active":
            result = _parse_timer_remaining(timer_state)
            if result:
                await self.async_start_countdown(*result)
        elif timer_state.state == "paused":
            result = _parse_timer_remaining(timer_state)
            if result:
                self._state["countdown_minutes"] = result[0]
                self._state["countdown_seconds"] = result[1]

    # Chronograph

    async def async_start_chronograph(self) -> bool:
        """Start the chronograph from zero."""
        success = await self._async_send_command(self._client.chronograph.start_from_zero)
        if success:
            self._set_current_mode("chronograph")
            self._fire_event("chronograph_started")
        return success

    async def async_stop_chronograph(self) -> bool:
        """Pause the chronograph."""
        success = await self._async_send_command(self._client.chronograph.pause)
        if success:
            self._fire_event("chronograph_stopped")
        return success

    async def async_reset_chronograph(self) -> bool:
        """Reset the chronograph."""
        success = await self._async_send_command(self._client.chronograph.reset)
        if success:
            self._fire_event("chronograph_reset")
        return success

    async def async_freeze_screen(self) -> bool:
        """Freeze the current display."""
        return await self._async_send_command(self._client.common.freeze_screen)

    async def async_reset_device(self) -> bool:
        """Reset the device to default state."""
        success = await self._async_send_command(self._client.common.reset)
        if success:
            self._state.update({
                "is_on": True,
                "brightness": 255,
                "screen_flipped": False,
                "current_mode": "clock",
                "clock_style": _DEFAULT_CLOCK_STYLE,
            })
            self._fire_event("device_reset")
        return success

    @property
    def device_info(self) -> dict[str, Any]:
        """Return device information for the HA device registry."""
        return {
            "identifiers": {(DOMAIN, self.mac_address)},
            "name": self.device_name,
            "manufacturer": "iDotMatrix",
            "model": "LED Display",
            "sw_version": "1.0",
            "connections": {("mac", self.mac_address)},
        }

    async def async_shutdown(self) -> None:
        """Disconnect the BLE client cleanly on HA shutdown."""
        self.cancel_pending_restore()
        if self._clock_tick_unsub is not None:
            self._clock_tick_unsub()
            self._clock_tick_unsub = None
        if self._countdown_timer_unsub is not None:
            self._countdown_timer_unsub()
            self._countdown_timer_unsub = None
        _LOGGER.info("Shutting down iDotMatrix coordinator for %s", self.mac_address)
        self._connected = False
        try:
            await self._client.disconnect()
        except Exception as ex:
            _LOGGER.debug("Error during shutdown disconnect: %s", ex)
