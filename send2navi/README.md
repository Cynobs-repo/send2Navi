# send2Navi 0.1

<img src="packaging/icons/send2navi-128.png" alt="send2Navi application icon" width="80">

**Send files, GPX routes and destinations to your Garmin GPS over Bluetooth from Linux.**

English · [Deutsch](README.de.md)

send2Navi is a lightweight desktop application and command-line tool that connects to compatible Garmin navigation devices via Bluetooth. It was developed for the Garmin DriveSmart 66 using Python, Tk and BlueZ. No smartphone, USB cable or cloud service is required for supported Bluetooth transfers. Compatibility with other devices and firmware versions is not guaranteed.

## Features

- Automatic reconnection to a selected Garmin device.
- Drag-and-drop file transfers, batch queues and optional automatic sending.
- Destination folder presets discovered from GarminDevice.xml, with manual configuration and optional validation against a local backup.
- GPX route imports and direct destination requests using decimal coordinates.
- Transfer progress, speed, estimated time remaining, and file verification.
- Per-device upload history, local backups before overwriting or deleting managed files, and optional device notifications.
- German and English interface, configurable appearance, and a shared per-user background service for GUI and CLI.

## Installation on KDE neon and Ubuntu 24.04

Download the Debian package from the release, open a terminal in the download directory and run:

```sh
sudo apt install --no-install-recommends ./send2navi_0.1_all.deb
send2navi
```

The `--no-install-recommends` option installs required dependencies without optional recommended packages (such as Pure Data if recommended by tkdnd).

**If you already installed an internal 0.2.x development build:** close all send2Navi windows and stop the background service with `send2navi daemon stop` before installing the 0.1 release. Confirm the downgrade when APT asks. Your per-user data is not removed by the package installation; backing it up before switching versions is recommended.

Alternatively, unpack or clone the source and run `sh install.sh` from the project directory as a regular user. The script builds the package, invokes sudo for installation, then launches send2Navi as your user.

The application is listed as **send2Navi** in your desktop application menu. You need the standard Ubuntu package repositories, including Universe; no additional repository is required for the local DEB file. APT installs Python 3, Tk, tkdnd (drag and drop), BlueZ, D-Bus and GLib. No pip installation or virtual environment is needed. Always run the application itself without sudo.

## First connection

1. Enable Bluetooth on your Linux computer and Garmin. An already paired device can be selected directly.
2. To pair a new device, enable smartphone pairing on the Garmin. In send2Navi, choose the Bluetooth adapter and click **Search**.
3. Select the device and click **Use this Garmin**. If pairing is required, compare the PIN on both devices and confirm it. send2Navi remembers your choice and reconnects automatically.

If pairing fails, check whether another application or phone is using the connection. If no PIN dialog appears, pair via the desktop Bluetooth settings, then click **Refresh** in send2Navi. Open **Connection → Connection log** to inspect what happened.

## Sending files

Drop a file onto the window or browse for it, check the destination and file name, then click **Send**. If a target already exists, you can rename the file, cancel, or overwrite after making a local backup. The application checks the size and device-reported MD5 checksum. Transfer speed and remaining time are estimated using confirmed bytes and elapsed time. Preparation and final verification may take additional time.

- **Batch** shows the queue. Use **Add to queue** to add a file. Multiple files can be selected together if their destinations can be determined. Hiding the queue does not clear it.
- **Autosend** automatically sends dropped files. When disconnected, files wait in the open window. Use **Batch** to view the queue and resume manually. Batch and Autosend are mutually exclusive.
- **Options → Destination presets** manages file-extension mappings. During the first GarminDevice.xml retrieval, candidate folders are checked using read-only requests. A readable folder, an explicit directory response, or a known file confirms its path. This does not establish write permissions. Folders explicitly reported as missing are hidden. If only file access fails, the folder remains available and is marked as unverified. Known filenames from the XML and previous uploads are considered. If the device does not support directory access, add an existing path as a manual preset. Manual presets are user-confirmed; they do not create directories. Use **Connection → Reload GarminDevice.xml** to repeat the checks.

### Compare destination folders with device storage

In **Options → Destination presets → Compare with device storage or backup**, select the root of the locally accessible device storage or a complete backup. The Garmin and GPX directories must be immediately inside that root. The comparison is case-insensitive. Review missing paths carefully, especially with incomplete or older backups. Only after your confirmation are they hidden in the current device profile. No files are modified on the Garmin or in the backup. **XML defaults** also resets manual customizations.

## Routes and destinations

The **Routes & destinations** tab accepts GPX route files up to 512 KiB via drag and drop or file selection. Each file must contain at least one route with two route points. Tracks alone and waypoint-only lists are not routes. The GPX is sent unchanged under a unique import name without a folder path. To copy a GPX file normally instead, use the **Send** tab and choose its device folder.

For a direct destination, enter latitude and longitude in decimal degrees (decimal points or commas are accepted), optionally provide a name, select **Add destination**, and click **Send**. The default method is SPL /new-route; SetDestination is also available if the device does not respond.

Route imports and destination requests can share a batch. Between requests, send2Navi asks if the device is ready. Selecting **No** leaves the remaining jobs queued. On error, the current and subsequent jobs stay in the queue. Check the device before retrying. A successfully transmitted command does not confirm that a route was imported or that navigation has started.

## Transferred files

The **Transferred files** tab lists confirmed file uploads by send2Navi for the selected device. Navigation requests and route imports are managed separately. The tab shows the last complete check and the most recent successful check for each file. Click **Check** to update the list. Files that the device reports as missing or unable to open may disappear from the local list. Before deleting a managed file on the device, send2Navi creates a local backup.

Under **Options → Settings**, choose when to check uploaded files:

- On first contact with each device during a window session (default).
- Whenever the tab is opened; if offline, wait until connected.
- Manually only, using **Check**.

## Language and appearance

The initial UI language follows your system locale, with English as the fallback. German and English can also be selected explicitly. Reopen the main window to apply a language change. Tk theme changes apply immediately. Some technical diagnostics and command-line messages may remain in their original language.

To contribute another language, copy `send2navi/locales/en.json` to a new language code, e.g. `fr.json`. Translate the display name and values in `messages`, keeping the German keys, placeholders and whitespace unchanged. The application loads the catalogs on startup. Rebuild the package and restart the service after adding a catalog. Tk styles are configured in the `theme()` function in `send2navi/desktop.py`; no extra theme library is required.

## Background service and CLI

Closing the main window leaves the per-user Bluetooth service running. **File → Stop service and close** stops both. Queues belong to the window and are not persistent. Device profiles, backups, settings and logs are stored under `$XDG_DATA_HOME/send2navi` (normally `~/.local/share/send2navi`). These files may contain personal information; review them before sharing any logs. Stop the service before upgrading or changing the installed version.

```sh
send2navi --help
send2navi status
send2navi folders list
send2navi send --folder 0:/GPX route.gpx
send2navi list --refresh
send2navi daemon stop
```

## Building and testing

From the project directory:

```sh
sh build-deb.sh
/usr/bin/python3 -m unittest discover -s tests -v
```

The resulting package is `dist/send2navi_0.1_all.deb`. Install the dependencies before running the tests. The GUI test requires a display and tkdnd; without a display it is skipped.

The GitHub Actions workflow builds and installs the package on Ubuntu 24.04, runs tests using Xvfb, and uploads the DEB as a build artifact.

To set your own Debian maintainer contact when building:

```sh
SEND2NAVI_MAINTAINER='Your Name <your-email@example.com>' sh build-deb.sh
```

The default build uses a placeholder maintainer address; replace it with a real contact or your GitHub noreply address for public distribution. A signed repository would be required for automatic APT updates; this project currently distributes local DEB packages.

## Release status and limitations

Version 0.1 is the first public release, based on the internal 0.2.1 development build. Device behavior depends on its model and firmware. Test with your own device, keep backups, and verify any import or destination on the GPS itself. The project is experimental and not an official Garmin product.

## License

MIT — see [LICENSE](LICENSE). Garmin and DriveSmart are trademarks of their respective owner. This independent project is not affiliated with or endorsed by Garmin.
