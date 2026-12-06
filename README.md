# Home Assistant iDotMatrix Integration

[![Add to HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=EarMaster&repository=home-assistant-idotmatrix&category=integration)

A custom Home Assistant integration for iDotMatrix LED displays that provides device discovery, connection management, and comprehensive control through the Home Assistant UI.

## Features

- **Automatic Device Discovery**: Scan for iDotMatrix devices via Bluetooth
- **Manual Device Entry**: Add devices by MAC address if auto-discovery fails
- **Display Control**: Turn display on/off and adjust brightness
- **Text Display**: Send custom text messages to the display
- **Clock Modes**: Multiple clock styles (RGB Swipe Outline, Christmas Tree, Checkers, Color, Hourglass, Alarm Clock, Outlines, RGB Corners) with configurable 24h/12h format, date display, and color
- **Visual Effects**: Various effects like Horizontal Rainbow, Random Colored Pixels, Vertical Rainbow, Diagonal Rainbow, and more
- **Stable Connection**: Persistent Bluetooth connection with automatic reconnect — commands work reliably without manual intervention
- **Screen Controls**: Flip/rotate screen orientation
- **Chronograph**: Start, stop, and reset stopwatch functionality
- **Scoreboard**: Display two scores (0–999 each, 0–99 on the 24×48) for home and away teams
- **Countdown**: Display a countdown timer with start, pause, stop, and restart controls; optionally syncs automatically with a Home Assistant Timer entity
- **Time Synchronization**: Sync device time with Home Assistant — automatically on connect, once a day and when the UTC offset changes (daylight saving time)

## Installation

### HACS (Recommended)

1. Open HACS in Home Assistant
2. Go to "Integrations"
3. Click the three dots menu and select "Custom repositories"
4. Add this repository URL: `https://github.com/EarMaster/home-assistant-idotmatrix`
5. Select "Integration" as the category
6. Click "Add"
7. Find "iDotMatrix Display" in HACS and install it
8. Restart Home Assistant

### Manual Installation

1. Download the latest release from GitHub
2. Extract the `idotmatrix` folder into your Home Assistant `config/custom_components/` directory
3. Restart Home Assistant

## Configuration

1. Go to **Settings** → **Devices & Services** → **Add Integration**
2. Search for "iDotMatrix Display"
3. Choose between automatic device discovery or manual entry:
   - **Automatic**: The integration will scan for nearby iDotMatrix devices
   - **Manual**: Enter the device name and MAC address manually
4. Select your display's **screen size** (16×16, 32×32, 64×64, or 24×48, which is 48 pixels wide and 24 high). Most IDM- devices are 32×32 — check the back of the device or its packaging if unsure.

### Device Discovery

iDotMatrix devices (names starting with "IDM-") are discovered automatically by Home Assistant's Bluetooth integration. If HA has already seen the device, it will appear under **Settings → Devices & Services** as a new device ready to add — just click "Configure" to confirm.

If the device has not been auto-discovered, use the manual setup flow inside the integration and choose "Scan for devices" to query HA's Bluetooth cache, or enter the MAC address directly.

### Manual Entry

If automatic discovery doesn't work:
1. Find your device's MAC address (usually available in the device settings)
2. Enter a friendly name for the device
3. Enter the MAC address in the format `XX:XX:XX:XX:XX:XX`

### Options

After setup, the following options can be configured via **Settings → Devices & Services → iDotMatrix → Configure**:

| Option | Default | Description |
|---|---|---|
| Scan interval | 30 s | How often HA checks whether the device is in Bluetooth range |
| Connection timeout | 30 s | Maximum time to wait when connecting to the device |
| Retry attempts | 3 | How many times a failed BLE command is retried before giving up |

## Usage

Once configured, the integration creates several entities:

### Light Entity
- **Display**: Control display on/off state and brightness
- Located in the Light domain

### Switch Entities
- **Screen Flip**: Toggle screen rotation/flip
- **Clock: 24-Hour Format**: Toggle between 24-hour and 12-hour time display
- **Clock: Show Date**: Toggle whether the current date is shown alongside the time

### Text Entities
- **Text: Message**: Send scrolling text messages to the display
- **Image: File**: Send any image (PNG, JPEG, BMP, WebP, or animated GIF) by setting a local file path or http(s) URL. Static images are automatically sharpened before upload to improve legibility at small pixel counts. A [LaMetric icon](https://developer.lametric.com/icons) such as `lam:18391` fills the screen with sharp, enlarged pixels and keeps its animation.
- **Icon & Message: Icon**: Icon shown in the top portion of the screen. One of:
  - An MDI icon name: `mdi:home`, `mdi:thermometer`, `mdi:weather-sunny` — the MDI webfont is downloaded and cached automatically on first use
  - A LaMetric icon: `lam:18391` — use the number shown in the [LaMetric icon gallery](https://developer.lametric.com/icons). The icon is downloaded and cached on first use. Animated icons keep animating: the icon and the scrolling text loop together, so neither jumps when the animation restarts.
  - A local file path: `/config/www/icons/home.png`. Only folders Home Assistant may read are allowed: `/config/www`, the media folders and anything listed in [`allowlist_external_dirs`](https://www.home-assistant.io/integrations/homeassistant/#allowlist_external_dirs)
  - An http(s) URL. If [`allowlist_external_urls`](https://www.home-assistant.io/integrations/homeassistant/#allowlist_external_urls) lists any URLs, only URLs starting with one of them are fetched; that keeps users from loading images from your local network

  Changing it re-sends the message if Icon & Message is currently on screen.
- **Icon & Message: Text**: Text shown below the icon; setting it displays icon + text. Text that fits the screen width is shown centred and still; longer text scrolls ping-pong style (left-aligned → right-aligned and back, with a short pause and a small margin at each end), so it never leaves the screen. Very long texts scroll in bigger steps because the device is limited to 64 animation frames. The text uses the font chosen in **Font**.
- **Countdown: Timer Entity**: Optional — enter a `timer.*` entity ID (e.g. `timer.kitchen`) to sync the iDotMatrix countdown automatically with that HA Timer. When the timer starts, pauses, resumes, or finishes, the display follows. Clear the field to disable the link.

### Select Entities
- **Display Mode**: Shows which content is currently active (`clock`, `text`, `effect`, `image`, `chronograph`, `scoreboard`, `countdown`) and lets you switch between modes. Selecting a mode re-activates the last content sent for that type (e.g. selecting `clock` re-sends the current clock style; selecting `text` re-sends the last scrolling message). The value updates automatically whenever any other entity changes what is shown on the display.
- **Clock: Style**: Choose between different clock display styles
- **Clock: Color**: Choose the clock's display color from the presets. Any other color can be set with the `idotmatrix.show_clock` action; the select then shows `custom`.
- **Effect: Mode**: Select visual effects
- **Font**: The font for all text the integration draws: **Text: Message** (and `idotmatrix.show_text`) and **Icon & Message** (and `idotmatrix.show_icon_message`). Changing it redraws text that is on screen. Each font is drawn at the largest size where every font pixel is a whole number of LEDs, so it stays sharp:

  | Font | Look | Characters | Icon & Message text (16 / 32 / 64 px / 24×48 screen) |
  |---|---|---|---|
  | Press Start 2P (default) | bold, wide, arcade | most European languages (German, French, Spanish, Nordic, Polish, Czech, Hungarian, Turkish, …), € and ° | 8 / 8 / 24 / 8 px |
  | Tiny5 | small, narrow | most European languages | 8 / 8 / 16 / 8 px (accents clipped on 16×16) |
  | Cozette | thin, terminal | most European languages | 7 / 13 / 26 / 13 px (not quite sharp on 16×16, accents clipped on 24×48) |
  | Rain DRM3 | rounded | most European languages except Turkish (ğ, ı, İ) and Esperanto | 6 / 13 / 24 / 9 px |
  | Spleen | thin, terminal | most European languages; ASCII only at 8 px (Icon & Message on 16×16 and 24×48) | 8 / 16 / 24 / 8 px |

  For **Text: Message** the font size is rounded down to the font's nearest sharp size that fits the display's 16×32 character cell (Rain DRM3 uses the exact size). On 16×16 and 24×48 displays the cell is 8×16, so only **Spleen** (at size 16) fills its height; the other fonts stay smaller. Characters a font lacks are left out or shown as a box.
- **Icon & Message: Text Color** / **Icon & Message: Icon Color**: Preset colors used by Icon & Message. The icon color applies to MDI icons only — LaMetric icons and image files keep their own colors. Changing either re-sends the message if it is currently on screen. Any other color can be set with the `idotmatrix.show_icon_message` action; the select then shows `custom`.

### Image Entities
- **Display Preview**: An (animated) picture of what the display is showing, enlarged with sharp pixels. The display can't be read back, so the preview is built from what Home Assistant sends:
  - **Exact** for **Image: File** (static images and GIFs) and **Icon & Message**
  - **Approximate** for scrolling text (same font and glyphs, but the device does the scrolling)
  - **Labelled placeholder** (icon + current value) for modes the display draws itself: clock (Home Assistant's time, updated every minute), scoreboard, countdown (start value), chronograph and effects
  - Black when the display is off. Brightness and screen flip are not reflected.

  Tip: in a Picture Entity card, set `aspect_ratio: 1` (`2` for a 24×48 display, whose preview is twice as wide as high) or `fit_mode: contain` so the preview isn't cropped. Each content change records one state row; exclude the entity from the recorder if you don't want that history.

### Actions
All actions target a display by device, entity or area, and their editor is translated (English, German).

- **`idotmatrix.show_icon_message`**: Show an icon with text below in one step. MDI icon picker, text with templates, optional full-spectrum text and icon colors (omit them to keep the current colors; in YAML also `[r, g, b]` or a preset name like `orange`) and an optional font. Updates the Icon & Message entities and **Font**.
- **`idotmatrix.show_text`**: Show scrolling text with optional color, font, font size (8–32 px) and speed (1–100) in one call. Text supports templates. The settings are kept, so later **Text: Message** updates look the same.
- **`idotmatrix.start_countdown`**: Start the countdown with a duration picker (up to 59:59) instead of setting Minutes and Seconds separately.
- **`idotmatrix.set_scoreboard`**: Set home and/or away score in one display update.
- **`idotmatrix.show_clock`**: Show the clock with optional style, full-spectrum color, date and 12/24-hour format in one call. Omitted settings keep their current value; the settings are kept for the Clock entities.
- **`idotmatrix.show_effect`**: Show an effect in up to four colors of your choice (the effect entity always uses the last colors; before, effects were fixed to red, green and blue).
- **`idotmatrix.show_image`**: Show an image, animated GIF or LaMetric icon (`lam:18391`) full screen, from a local path or URL. Updates **Image: File**.
- **`idotmatrix.start_chronograph`**: Start the stopwatch from zero.

The actions `show_text`, `show_icon_message` and `show_image` take a **`background_color`** (color picker, black by default): behind the text, behind icon and text, or where an image is transparent or doesn't fill the screen. It is kept for re-showing that content (Display Mode, `restore_after`). The clock, effects, scoreboard, countdown and chronograph are drawn by the display itself and have no background color setting.

All actions accept **`restore_after`**: after that time the display returns to what it showed before (e.g. the clock), including that screen's text, colors and scores. For a countdown, the time counts from when the countdown ends. Several notifications in a row all return to the original screen, and anything else you show in the meantime cancels the restore.

### Number Entities
- **Scoreboard: Home**: Home team score (0–999, 0–99 on the 24×48). Setting the value immediately sends both scores to the display.
- **Scoreboard: Away**: Away team score (0–999, 0–99 on the 24×48). Setting the value immediately sends both scores to the display.
- **Countdown: Minutes**: Minutes component of the countdown duration (0–59). Setting the value starts the countdown immediately.
- **Countdown: Seconds**: Seconds component of the countdown duration (0–59). Setting the value starts the countdown immediately.

### Button Entities
- **Reset Device**: Reset the device to default settings
- **Freeze Screen**: Freeze the current display
- **Chronograph: Start / Chronograph: Stop / Chronograph: Reset**: Control stopwatch functionality
- **Countdown: Start**: Start the countdown from the configured Minutes/Seconds values
- **Countdown: Pause**: Pause the running countdown
- **Countdown: Stop**: Stop (disable) the countdown
- **Countdown: Restart**: Restart the countdown from its original duration
- **Sync Time**: Synchronize device time with Home Assistant

## Automations

Here are some example automations using the integration. Replace entity IDs with the ones from your own device.

### Display Weather Information
```yaml
automation:
  - alias: "Display Weather on iDotMatrix"
    trigger:
      - platform: time
        at: "07:00:00"
    action:
      - action: text.set_value
        target:
          entity_id: text.idotmatrix_message
        data:
          value: "{{ states('weather.home') }} {{ state_attr('weather.home', 'temperature') }}°C"
```

### Birthday Reminder
```yaml
automation:
  - alias: "Birthday Effect"
    trigger:
      - platform: calendar
        event: start
        entity_id: calendar.birthdays
    action:
      - action: select.select_option
        target:
          entity_id: select.idotmatrix_effect_mode
        data:
          option: Horizontal Rainbow
      - delay: "00:01:00"
      - action: text.set_value
        target:
          entity_id: text.idotmatrix_message
        data:
          value: "Happy Birthday!"
```

### Door Notification
```yaml
automation:
  - alias: "Front Door Opened"
    trigger:
      - platform: state
        entity_id: binary_sensor.front_door
        to: "on"
    action:
      - action: text.set_value
        target:
          entity_id: text.idotmatrix_message
        data:
          value: "Door Opened"
```

### Display an Image
```yaml
automation:
  - alias: "Show Logo on Startup"
    trigger:
      - platform: homeassistant
        event: start
    action:
      - action: text.set_value
        target:
          entity_id: text.idotmatrix_display_image
        data:
          value: "/config/www/logo.png"
```

### Doorbell Animation, Then Back
```yaml
automation:
  - alias: "Doorbell on the display"
    trigger:
      - platform: state
        entity_id: binary_sensor.doorbell
        to: "on"
    action:
      - action: idotmatrix.show_image
        target:
          entity_id: text.display_display_image
        data:
          image: "lam:52079"
          restore_after: "00:00:20"
```

### Party Effect in Custom Colors
```yaml
action: idotmatrix.show_effect
target:
  entity_id: text.display_display_image
data:
  effect: "Vertical Rainbow"
  color_1: [255, 0, 128]
  color_2: [0, 200, 255]
  color_3: orange
  restore_after: "00:05:00"
```

### Icon & Message — Door Alert
```yaml
automation:
  - alias: "Front Door Icon Alert"
    trigger:
      - platform: state
        entity_id: binary_sensor.front_door
        to: "on"
    action:
      - action: idotmatrix.show_icon_message
        target:
          device_id: <your iDotMatrix device id>
        data:
          icon: mdi:door-open
          text: Front door open
          icon_color: orange
          restore_after: "00:00:30"
```

### Icon & Message — Temperature Display
```yaml
automation:
  - alias: "Show Temperature"
    trigger:
      - platform: state
        entity_id: sensor.living_room_temperature
    action:
      - action: idotmatrix.show_icon_message
        target:
          device_id: <your iDotMatrix device id>
        data:
          icon: mdi:thermometer
          text: "{{ states('sensor.living_room_temperature') }}°C"
```

The Icon & Message entities work too — set the icon first, then the text (setting the text displays it):
```yaml
      - action: text.set_value
        target:
          entity_id: text.idotmatrix_icon_message_icon
        data:
          value: mdi:thermometer
      - action: text.set_value
        target:
          entity_id: text.idotmatrix_icon_message_text
        data:
          value: "{{ states('sensor.living_room_temperature') }}°C"
```

## Troubleshooting

### Device Not Found
- Ensure the device is powered on and in pairing mode
- Check that Bluetooth is enabled on your Home Assistant host
- Try manual entry with the correct MAC address
- Verify the device name starts with "IDM-"

### Connection Issues
- The device may already be connected to another application
- Try restarting the device
- Check Home Assistant logs for error messages
- Ensure the device is within Bluetooth range

### Commands Not Working
- Check that the device entities show as "available" in Home Assistant
- Make sure the device is in Bluetooth range when sending a command
- Try reloading the integration via **Settings → Devices & Services → iDotMatrix → Reload**

### Getting Device MAC Address
1. Use your phone's Bluetooth settings to scan for devices
2. Look for devices starting with "IDM-"
3. Note the MAC address (format: XX:XX:XX:XX:XX:XX)

### Debug logs
When reporting a problem, a debug log helps a lot:
1. Go to **Settings → Devices & services → iDotMatrix Display**, open the **⋮** menu and choose **Enable debug logging**. This covers the integration and the Bluetooth library it uses.
2. Reproduce the problem.
3. Open the same menu and choose **Disable debug logging**. Your browser downloads the log file; attach it to the issue.

## Development

This integration uses the [idotmatrix-api-client](https://github.com/markusressel/idotmatrix-api-client) library for device communication.

### Dependencies
- `idotmatrix-api-client==1.2.1` (imported as `idotmatrix`)
- Home Assistant 2026.5 or later

## Support

For issues and feature requests, please use the [GitHub Issues](https://github.com/EarMaster/home-assistant-idotmatrix/issues) page.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
