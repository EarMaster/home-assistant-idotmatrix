# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.10.9] - 2026-12-06

### Added
- Support for the 24x48 display (48 pixels wide, 24 high): choose it as the screen size when adding the display. Text uses 8x16 characters there, the scoreboard goes up to 99 and the Display Preview is twice as wide as high. Thanks to @meeowgler for the implementation and all the testing on the device (#6)

### Changed
- idotmatrix-api-client 1.2.1 (was 0.3.0). Animated GIFs from Image: File keep all their frames and frame times
- "Enable debug logging" also covers the Bluetooth library, so one log has everything needed for a bug report

### Fixed
- Spleen at a font size below 12 left out umlauts and other non-ASCII characters on 16x16 and 24x48 displays; text now uses a Spleen size that has them

## [1.10.8] - 2026-12-02

### Added
- `idotmatrix.show_text` and `idotmatrix.show_icon_message` have an optional `font` field, so the message and the font change in one display update. It also sets the Font entity; with `restore_after` the previous font comes back (#5)

### Fixed
- Text on 16x16 displays: font size 16 and up made the display fail, because the characters were sent in the 16x32 size these displays can't show. Text there now stays within 8x16 characters, and the Display Preview shows it that way. Choose the Spleen font to fill the screen height (#4)

## [1.10.7] - 2026-11-09

### Fixed
- The error for URLs outside `allowlist_external_urls` no longer contains an example URL, which failed Home Assistant's hassfest check in 1.10.6

## [1.10.6] - 2026-11-09

### Security
- Local image files (Image: File, `show_image`, Icon & Message: Icon) are only read from folders Home Assistant allows: `/config/www`, the media folders and `allowlist_external_dirs`
- If `allowlist_external_urls` lists any URLs, images are only downloaded from URLs starting with one of them

### Changed
- Downloads use Home Assistant's shared HTTP session

## [1.10.5] - 2026-11-09

### Added
- Brand icons in the integration (`brand/icon.png`, `brand/icon@2x.png`), as required for the HACS default catalog

## [1.10.4] - 2026-11-07

### Fixed
- manifest.json and hacs.json pass the HACS Marketplace validation and hassfest: unused `icon` key removed, `issue_tracker` and a category added

### Changed
- The device picker of the actions lists devices that have iDotMatrix entities (target filter by entity only, as hassfest requires)

## [1.10.3] - 2026-11-01

### Added
- `background_color` (color picker, black by default) for `show_text`, `show_icon_message` and `show_image`: behind the text, behind icon and text, or where an image is transparent or doesn't fill the screen; kept for Display Mode and `restore_after`

### Changed
- MDI icons in Icon & Message are drawn on a transparent background, so they sit on the chosen background color

## [1.10.2] - 2026-11-01

### Fixed
- Actions and entities report what actually went wrong instead of always "Check that the display is in range and connected": typos in image sources (with a suggestion, e.g. `lma:8196` → `lam:8196`), missing files, `mdi:` used for Image: File, invalid or unknown LaMetric icons, unknown MDI icons, failed downloads, files that aren't images, Icon & Message without icon or text, display not reachable, and errors reported by the display (English and German)

### Changed
- Image: File, Icon & Message and Display Mode show an error in the UI when their content can't be loaded, instead of failing silently

## [1.10.1] - 2026-11-01

### Added
- Font select per device: Press Start 2P, Tiny5, Cozette, Rain DRM3 or Spleen for Text: Message and Icon & Message (including their actions and the Display Preview); changing it redraws text on screen

### Changed
- Text: Message uses the selected font (default Press Start 2P instead of Rain DRM3); its font size is rounded down to the font's nearest sharp size that fits the 16×32 character cell (Rain DRM3 keeps the exact size)

## [1.10.0] - 2026-10-31

### Added
- Actions `show_clock` (style, any color, date, 12/24 h), `show_effect` (effect in up to four colors), `show_image` (file, URL or LaMetric icon) and `start_chronograph`, all with `restore_after`
- `set_scoreboard` accepts `restore_after`

### Changed
- The clock color can be any color (Clock: Color shows "custom" for non-preset colors); effects keep the colors last set instead of always red, green and blue

## [1.9.3] - 2026-10-31

### Fixed
- Icon & Message showed a box for umlauts, accents and €: the text now uses the pixel font Press Start 2P (ships with the library), which covers most European languages; its size snaps to whole LEDs and the baseline no longer shifts with the message

## [1.9.2] - 2026-10-31

### Fixed
- Animated LaMetric/GIF icons stayed still and scrolling text jumped (1.9.1), in Icon & Message and full screen: GIF frames now share one fixed-size color table, as the device drops frames whose color tables differ in size

## [1.9.1] - 2026-10-31

### Added
- LaMetric icons as `lam:<id>` (e.g. `lam:18391`) for Image: File and the Icon & Message icon: downloaded and cached on first use, enlarged with sharp pixels, animations kept
- Animated icons (LaMetric or GIF) keep animating in Icon & Message; icon and scrolling text loop together so neither jumps when the GIF restarts

## [1.9.0] - 2026-10-25

### Changed
- Requires Home Assistant 2026.5 or later
- Uses idotmatrix-api-client 0.3.0 from PyPI through its official connection hook, instead of patching library internals: uploads are flow-controlled by the library, and the text font comes with it (no download)
- The connection is reset and re-established when the Bluetooth link dies without a disconnect notice

## [1.8.4] - 2026-10-25

### Fixed
- No command reached the display after a Home Assistant restart since 2026-10-23 ("'NoneType' object has no attribute 'services'"): the iDotMatrix library is now pinned to a tested version instead of following its main branch
- The device clock is re-synced when Home Assistant's UTC offset changes (daylight saving time) and once a day, not only on connect

## [1.8.3] - 2026-10-08

### Added
- **Display Preview** image entity: an enlarged, sharp (animated) picture of what the display shows. Exact for **Image: File** and **Icon & Message**, approximate for scrolling text, labelled placeholder (icon + current value) for clock, scoreboard, countdown, chronograph and effects; black when the display is off

## [1.8.2] - 2026-10-07

### Added
- Actions `idotmatrix.show_text` (color, font size, speed), `idotmatrix.start_countdown` (duration picker) and `idotmatrix.set_scoreboard` (both scores in one update)
- `restore_after` on `show_icon_message`, `show_text` and `start_countdown`: return to the previous screen and its content afterwards
- German translation; action editor texts are now translatable

### Changed
- Actions use a target (device, entity or area); the display picker shows in the editor again. `device_id` under `data:` keeps working
- Removed legacy `services.yaml` entries that had no implementation
- Requires Home Assistant 2024.11 or later

### Fixed
- Options dialog (gear button) failing with `500 Internal Server Error` on Home Assistant 2025.12+

## [1.8.1] - 2026-10-06

### Added
- `idotmatrix.show_icon_message`: text and icon colors use full-spectrum color pickers; YAML also accepts `[r, g, b]` or a preset name

### Changed
- **Icon & Message: Text Color** / **Icon Color** selects show `custom` when the action set a non-preset color
- Icon & Message colors are stored as RGB; preset names saved by 1.7.5–1.8.0 are migrated on startup

## [1.8.0] - 2026-10-06

### Added
- `idotmatrix.show_icon_message` action: MDI icon picker, text with template support, optional text/icon colors
- **Icon & Message: Icon** and **Icon & Message: Text** entities (setting the text displays it; changing the icon re-sends it if on screen)

### Changed
- Removed the combined **Image: Icon & Message** entity (`icon|message` format). Automations using `text.…_icon_message` must switch to the new entities or the action. Its last value is migrated to the new entities on first start
- Scrolling Icon & Message text keeps a 2 px margin to the screen edges at both turning points

## [1.7.6] - 2026-10-06

### Fixed
- **Image: Icon & Message** now decides between still and scrolling text from the pixels actually drawn. Before, text up to 2 px too wide (e.g. "Homer") was treated as fitting and got cut off, and scrolling stopped 1–2 px short of the last character

### Changed
- **Image: Icon & Message** text uses 1 px letter spacing (was 2 px) and 3 px spaces, so more text fits without scrolling

## [1.7.5] - 2026-10-06

### Added
- **Icon & Message: Text Color** and **Icon & Message: Icon Color** selects (icon color applies to MDI icons; changing either re-sends the message if it is on screen)

### Changed
- **Image: Icon & Message** shows text that fits the screen centred and still; longer text scrolls ping-pong style (left-aligned → right-aligned and back with a pause at each end) so it never leaves the screen
- Icon & Message animations are no longer squeezed into 2 seconds by the library's GIF re-encoding

### Fixed
- **Display Mode** → `image` now re-sends whichever was shown last (icon message or image file) instead of always preferring the image file

## [1.7.4] - 2026-10-06

### Fixed
- Multi-block GIF uploads (**Image: File** with larger GIFs, **Image: Icon & Message**) no longer freeze on the first frame or get ignored. GIFs are now sent one 4 KB block at a time, waiting for the device's acknowledgement before the next block, instead of all at once with no flow control
- **Image: Icon & Message** no longer stretches the icon across the full width; it keeps its aspect ratio and is centred
- **Image: Icon & Message** icons and text are drawn without anti-aliasing, so they're crisper on the matrix and the GIF is about 3× smaller

## [1.7.3] - 2026-08-07

### Fixed
- Integration setup no longer fails with `Requirements for idotmatrix not found`. The manifest declared the requirement as `idotmatrix @ git+...`, but the package's metadata name is `idotmatrix-api-client`; Home Assistant's switch from `pip` to `uv` turned that mismatch into a hard install error (`Package metadata name 'idotmatrix-api-client' does not match given name 'idotmatrix'`). The import name (`idotmatrix`) is unchanged

## [1.7.2] - 2026-06-09

### Fixed
- GIF uploads (**Image: File** with `.gif`, **Image: Icon & Message**) no longer leave the screen black; calling `image.set_mode(EnableDIY)` before a GIF upload was putting the device into static-image mode, causing it to silently ignore the subsequent GIF packets (command byte `1`) and leave a black screen

## [1.7.1] - 2026-06-02

### Fixed
- MDI icon CSS parser now handles both `::before` (CSS3) and `:before` (minified/older) pseudo-element formats, preventing icons from silently failing to load when the cached stylesheet uses the older form
- MDI icon render size increased to match the full screen width (was 55%×55% of screen size, producing a 17×17 px glyph on a 32-px display that could appear nearly invisible)

## [1.7.0] - 2026-06-01

### Added
- **Clock: 24-Hour Format** switch — toggle between 24-hour and 12-hour time display
- **Clock: Show Date** switch — toggle date display alongside the clock
- **Clock: Color** select — choose from 10 preset colors (White, Red, Green, Blue, Yellow, Cyan, Magenta, Orange, Pink, Rainbow)

### Fixed
- Clock style, effect mode, display mode, brightness, and all other coordinator settings now persist across Home Assistant restarts; state is saved to `.storage/` after every command and restored on startup, so selections survive reboots

## [1.6.0] - 2026-06-01

### Added
- **Scoreboard**: new display mode with `Scoreboard: Home` and `Scoreboard: Away` number inputs (0–999 each); setting either score sends both values to the display immediately and switches to scoreboard mode
- **Countdown**: new display mode with `Countdown: Minutes` and `Countdown: Seconds` inputs (0–59), `Countdown: Start / Pause / Stop / Restart` buttons, and optional automatic sync with a Home Assistant Timer entity via the `Countdown: Timer Entity` text field

### Fixed
- **Image: Icon & Message** and animated GIFs now display correctly when the previous mode was clock or any other non-image mode; `image.set_mode` is now called before every image and GIF upload so the device switches out of its current mode first

## [1.5.1] - 2026-06-01

### Fixed
- Display entity no longer shows as off after HA restart or reconnect; state is now set to on whenever a BLE connection is established (the device has no readable on/off characteristic, so connected = on)

## [1.5.0] - 2026-06-01

### Added
- Device page now shows a separate **Configuration** section (alongside Controls) for settings-style entities, using `EntityCategory.CONFIG`

### Changed
- Entity display names follow a consistent `Mode: Detail` pattern so related items sort together: `Clock: Style`, `Effect: Mode`, `Text: Message`, `Image: File`, `Image: Icon & Message`, `Chronograph: Start/Stop/Reset`
- Entity IDs are unchanged — existing automations and scripts continue to work without modification

## [1.4.0] - 2026-05-31

### Added
- **Display Mode select**: replaces the v1.3.0 read-only sensor with an interactive select entity. Shows the active mode (`clock`, `text`, `effect`, `image`, `chronograph`) and lets you switch back to any mode — selecting one re-activates the last content sent for that type. The value updates automatically whenever any other entity changes the display, so no separate "Auto" mode is needed.

### Changed
- Removed the `Current Mode` sensor entity introduced in v1.3.0 (superseded by Display Mode select above). If you were using `sensor.idotmatrix_current_mode` in automations, update the reference to `select.idotmatrix_current_mode`.

## [1.3.1] - 2026-05-31

### Fixed
- All commands broken after the v1.3.0 write-without-response patch: the wrapper function declared its first parameter as `char` but the library passes it as the keyword argument `char_specifier`, causing every write to raise a `TypeError`. Switched the wrapper to `*args` so it is agnostic to parameter names.

## [1.3.0] - 2026-05-31

### Added
- **Current Mode sensor**: new read-only entity showing which content is currently active on the display (`clock`, `text`, `effect`, `image`, or `chronograph`)

### Fixed
- **Image and Icon & Message now work**: all GATT writes are forced to Write Without Response. The device's write characteristic does not support Write with Acknowledgment; the library's GIF and image upload paths were using `response=True`, causing a silent GATT error and leaving the display unchanged.
- **Text inter-character spacing**: default font size raised from 12 to 24. At size 12 the `Rain-DRM3.otf` glyphs rendered as ~8×8 px inside the library's fixed 16×32 px per-character cell, leaving large empty gaps between characters. At size 24 the glyphs fill the full 16 px cell width.

## [1.2.3] - 2026-05-28

### Fixed
- Clock now shows the correct time: replaced `datetime.now()` (system/UTC time) with `dt_util.now()` which respects the timezone configured in Home Assistant.
- Time is automatically synchronized with HA whenever the device connects, so the clock is always correct without needing to press the Sync Time button manually.

## [1.2.2] - 2026-05-28

### Fixed
- Text display now works: the library's font file (`Rain-DRM3.otf`) is not shipped with the pip package, so every `show_text` call raised `OSError: cannot open resource`. The coordinator now downloads and caches the font on first use.
- `OSError` and other non-BLE exceptions in `_async_send_command` no longer trigger a spurious BLE disconnect/reconnect cycle. Only errors where `client.is_connected` is `False` actually mark the device as disconnected.
- Icon & Message entity logs a `WARNING` instead of silently returning when the value is missing the required `|` separator (e.g. `mdi:home|Hello`).

## [1.2.1] - 2026-05-28

### Fixed
- Suppress `read_gatt_char` response reads after every BLE write — the device's write characteristic does not support reads, causing a `Read not permitted` GATT error that dropped the connection before commands could take effect.
- Detect stale BleakClient in `_async_send_command`: if the client's `is_connected` property is False even though `_connected` is True (disconnect callback missed), reconnect before attempting the command instead of failing with `cannot open resource`.

## [1.2.0] - 2026-05-27

### Added
- **Display Image** entity (`text`): send any PNG, JPEG, BMP, WebP, or animated GIF to the display by setting a local file path or http(s) URL. Static images are sharpened with an unsharp mask before upload to improve legibility on the small LED canvas. GIFs pass through to the device's native GIF module.
- **Icon & Message** entity (`text`): display an icon in the top ~55 % of the screen with a scrolling text message in the bottom strip. The composite is uploaded as an animated GIF within the device limits (≤ 64 frames, ≤ 2 000 ms). Icon source accepts:
  - MDI icon names (`mdi:home`, `mdi:thermometer`, `mdi:weather-sunny`, …) — the MDI webfont and CSS codepoint map are downloaded from jsDelivr CDN and cached in `.storage/` on first use
  - Local file paths (`/config/www/icons/home.png`)
  - http(s) URLs
- `async_display_image` in the coordinator is now fully implemented (was previously a no-op stub).

## [1.1.7] - 2026-05-25

### Fixed
- **Device not found in HA Bluetooth scan cache** even though it was visible in HA's Bluetooth device list. `async_ble_device_from_address` with `connectable=True` returns `None` for devices that were only seen by a passive Bluetooth observer (e.g. an ESPHome Bluetooth proxy in passive mode). Both the coordinator and the config flow discovery now fall back to `connectable=False`, which returns the passive-scan entry and lets `bleak_retry_connector` find the best connection path.

## [1.1.6] - 2026-05-25

### Fixed
- **Devices failed to connect on HA 2025.x** with "No backend with an available connection slot that can reach address X was found". HA's Bluetooth subsystem requires a `BLEDevice` object from its scan cache rather than a raw MAC string. The coordinator now uses `bluetooth.async_ble_device_from_address()` and `bleak_retry_connector.establish_connection()`, injecting the resulting authenticated client into the library's `ConnectionManager`, bypassing the library's own broken connection path entirely.
- Shutdown disconnect now operates on the injected `BleakClient` directly rather than calling the library's `disconnect()`.

## [1.1.5] - 2026-05-25

### Fixed
- **Devices never connected** due to a Bleak ≥0.22 incompatibility in the upstream library. `connect_by_address()` tried to mutate `BleakClient._backend.address`, but `_backend` is `None` until after `connect()` completes in newer Bleak versions. Fixed by calling `ConnectionManager.connect()` directly, bypassing the broken `set_address()` path entirely.

## [1.1.4] - 2026-05-25

### Fixed
- Device no longer stays unavailable indefinitely after a BLE drop. The coordinator now actively calls `connect()` on every poll cycle (every 30 s by default) while disconnected, supplementing the library's passive auto-reconnect timer.
- Restored INFO-level log entries for connect/disconnect events and initial connect failures, so connection state changes are visible in HA logs without enabling debug mode.

## [1.1.3] - 2026-05-25

### Fixed
- BLE disconnection no longer generates spurious `ERROR` log entries. The coordinator now returns cached state instead of raising `UpdateFailed` when the device is temporarily out of range; entity availability is tracked via the `connected` property, so entities still go unavailable correctly while auto-reconnect retries in the background.
- Commands issued while disconnected now attempt an explicit reconnect before failing.

## [1.1.2] - 2026-05-25

### Fixed
- BLE command failures now immediately mark the device as disconnected and trigger auto-reconnect, rather than silently staying "available" until the next 30-second poll. Entities switch to unavailable right away when a command cannot be delivered to the device.

## [1.1.1] - 2026-05-13

### Fixed
- Device discovery was broken because `idotmatrix>=0.1.0` does not exist on PyPI (the markusressel library has not been published there yet). The requirement now installs directly from the GitHub repository using a pip URL requirement, which HA supports for custom integrations.

## [1.1.0] - 2026-05-13

### Breaking Changes
- Clock style names have changed to match the new library's `ClockStyle` enum. The previous values (`classic`, `digital`, `analog`, `minimal`, `colorful`) are no longer valid. New values are: `RGB Swipe Outline`, `Christmas Tree`, `Checkers`, `Color`, `Hourglass`, `Alarm Clock`, `Outlines`, `RGB Corners`. Update any automations or scripts that reference clock styles.
- Effect type names have changed. Previous values (`rainbow`, `random_pixels`, etc.) are replaced with: `Horizontal Rainbow`, `Random Colored Pixels`, `White on Changing BG`, `Vertical Rainbow`, `Diagonal Right Rainbow`, `Diagonal Left Rainbow`, `Random Colored`.
- The options flow no longer exposes `connection_timeout` or `retry_attempts` — these are now managed automatically by the library.

### Added
- **Screen size selection** in the configuration flow. When adding a device you are now asked to specify the display resolution (16×16, 32×32, or 64×64 pixels). This is required by the new library. The default is 32×32, which matches most IDM- devices.
- **Persistent Bluetooth connection with automatic reconnect.** The integration now maintains a live BLE connection and lets the library retry every 5 seconds when the device goes out of range, instead of creating a fresh connection for every command.
- Availability updates are now immediate: entities switch to unavailable as soon as the device disconnects and become available again the moment the connection is restored, rather than waiting for the next 30-second poll.

### Changed
- Upgraded from the archived `derkalle4/python3-idotmatrix-library` to `markusressel/idotmatrix-api-client` (≥0.1.0), which is actively maintained and has a cleaner module-based API.
- Chronograph "Stop" button now pauses the chronograph (the new library has `pause()` but no discrete `stop()`).

## [1.0.7] - 2026-05-12

### Fixed
- After a Home Assistant restart, previously configured devices no longer show "Setup error, retrying" while the Bluetooth scanner has not yet seen the device advertisement. The integration now starts up successfully and marks entities as unavailable until the device is detected — no user action required.

## [1.0.6] - 2026-05-12

### Fixed
- All entities were permanently marked unavailable because the `available` property checked a `_connected` attribute that does not exist on the coordinator. Availability is now correctly derived from the Bluetooth advertisement cache check performed by the periodic update.
- Config flow labels and options were displayed as raw translation keys instead of human-readable strings because `translations/en.json` was missing.

## [1.0.5] - 2026-05-12

### Added
- Periodic availability check: the coordinator now polls HA's Bluetooth advertisement cache every 30 seconds (configurable). If the device has not been seen recently, all entities are marked unavailable in Home Assistant and recover automatically when the device comes back in range.

### Fixed
- Bluetooth connections are no longer kept alive between commands. Each command now connects, sends, and disconnects in one atomic operation. This prevents the "dropped connection" errors that occurred when the device closed an idle BLE link.
- The initial config flow dialog no longer shows a pointless "scan for devices" checkbox — it now opens the device list directly.

## [1.0.4] - 2026-05-12

### Fixed
- Bluetooth connection failed with "No backend with an available connection slot" because the `idotmatrix` library was passing a raw MAC address string to `BleakClient`. Home Assistant's `habluetooth` layer requires a `BLEDevice` object to route the connection to the correct adapter. The coordinator now retrieves the `BLEDevice` from HA's Bluetooth registry via `async_ble_device_from_address` before connecting.

## [1.0.3] - 2026-05-12

### Fixed
- Integration failed to load entirely with "No setup or config entry setup function defined" because `__init__.py` was empty. Added `async_setup_entry` and `async_unload_entry`, which are required by Home Assistant to initialise the coordinator, register platforms, and clean up on removal.
- Config flow discovery step threw a 500 Internal Server Error when no devices were found, because the description string referenced a `{devices_found}` placeholder that was not passed in the error path. Removed the placeholder from the description.

## [1.0.2] - 2026-05-12

### Fixed
- All device command methods in the coordinator now call the correct `idotmatrix` library API. Every method name was mismatched (e.g. `turn_on_device` instead of `screenOn`, `set_brightness` instead of `setBrightness`, `Clock().sync_time` instead of `Common().setTime`, `Chronograph().start/.stop/.reset` instead of `Chronograph().setMode(1/2/0)`, etc.) — none of the device commands were functional before this fix.
- `Effect.setMode` is now called with the correct signature (`style`, `rgb_values`) instead of the non-existent `show_effect(effect_type, duration, speed)`.
- Effect type constants and the `display_effect` service definition updated to match the seven styles (0–6) the library actually supports, removing the invalid `breathing`, `wave`, `fire`, `snow`, `matrix`, `stars`, and `plasma` entries.
- Time sync now correctly calls `Common().setTime(year, month, day, hour, minute, second)` instead of the non-existent `Clock().sync_time(datetime)`.

## [1.0.1] - 2026-05-12

### Added
- Native Home Assistant Bluetooth auto-discovery: iDotMatrix devices are now automatically surfaced in the HA "Discovered" flow when the HA Bluetooth integration picks them up, without requiring a manual scan.
- Bluetooth confirm step in the config flow UI so users can approve a discovered device before adding it.

### Fixed
- `async_turn_on` method was accidentally merged into a comment, making the display power-on command unreachable. It is now correctly defined.
- Bluetooth connection now uses `connectByAddress` to match the actual `idotmatrix` library API instead of the non-existent `connect` method.
- All library imports updated to use top-level `idotmatrix` package imports instead of internal submodule paths (`idotmatrix.common`, `idotmatrix.clock`, etc.).
- Device connection state now accurately reflects the underlying BleakClient's `is_connected` flag via a dedicated `_is_connected()` helper, preventing stale connection assumptions.
- Added `bluetooth` as an explicit Home Assistant dependency in `manifest.json` so the Bluetooth integration is guaranteed to load before this integration.

### Changed
- Device discovery during manual setup now uses HA's `async_discovered_service_info()` instead of spawning a competing BleakScanner, preventing Bluetooth connection conflicts.
