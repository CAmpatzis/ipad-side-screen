# iPad Side Screen

Turn an old iPad into a touch screen for your Mac: projects, calendar, music, HomeKit, a Stream Deck style key grid, and controls for volume, brightness and power.

![Now view](docs/now.png)

The Mac runs a small Python server with no dependencies. The iPad opens it in Safari and keeps it on the Home Screen as a full-screen web app. Nothing leaves your network.

## Views

- **Now**: projects, what's next, music, quick Mac controls, HomeKit, batteries and an app dock.
- **Play**: what's playing in Spotify or on YouTube, with seek, volume, what's up next and recently played. **Continue here** moves a YouTube video from the Mac to the iPad at the same second.
- **Make**: each project's open tasks, git repos with their latest commits (local and public GitHub), feeds and what's coming up.
- **Home**: HomeKit scenes and devices, weather by the hour and the week.
- **Deck**: up to 18 keys per page for apps, links, shortcuts, media and power. Short pages get bigger keys.
- **Mac**: volume, brightness, sound output, media, lock, sleep, restart, and the apps that are open.

![Play, Make, Home and Deck views](docs/views.png)

Lit icons mean on. Green, amber and red dots mean fine, waiting and needs you. Tap the clock to pause the moving wallpaper.

## Install

You need macOS with Python 3.9 or newer. The one from Apple's Command Line Tools works (`xcode-select --install`).

```sh
git clone https://github.com/CAmpatzis/ipad-side-screen.git ~/Sites/ipad-side-screen
cd ~/Sites/ipad-side-screen
./install.sh            # or ./install.sh --extras
```

The installer copies `config.example.json` to `config.json`, starts the server in the background (it also starts when you log in) and prints the screen's address and a pairing code.

`--extras` installs three optional Homebrew tools: `libimobiledevice` (iPhone and iPad battery), `m1ddc` (external monitor brightness) and `switchaudio-osx` (sound output).

## Set up the iPad

1. Open the address the installer printed, e.g. `http://your-mac.local:8787`, in Safari.
2. Tap **Share → Add to Home Screen** and open it from there.
3. Enter the pairing code. For a new code, run `./side pair` on the Mac.
4. Optional: **Settings → Display & Brightness → Auto-Lock → Never** while it's charging, and **Guided Access** to keep it on this one app.

The layout is designed for 1024 × 768 (iPad, landscape) and scales to fit any browser on your network, so a spare monitor works too.

## Configure

Everything lives in `config.json`. The server restarts by itself when you save it.

| Key | What it does |
|---|---|
| `vault` | Obsidian vault path and name. Each folder in `projects_folder` becomes a project. |
| `extra_projects` | Projects that aren't in the vault. |
| `repos` | Git repos to show: list them in `paths` or let `scan` find them. |
| `github` | `user`: adds that account's public repos (no token needed). |
| `calendars` | `.ics` addresses, e.g. your calendar's private iCal link. |
| `reminders` | Apple Reminders lists (`enabled`, and `lists` to limit which). |
| `weather` | Latitude and longitude. Weather comes from [Open-Meteo](https://open-meteo.com). |
| `dock`, `links`, `browser` | Apps for the dock, links the deck can open, and the browser to look in for YouTube. |
| `home` | HomeKit scenes and devices. See [docs/homekit.md](docs/homekit.md). |
| `deck` | Pages of keys. Each key has a label, an icon and an action. |
| `power` | Turn restart and shut down on or off. |

Deck actions: `app`, `link`, `url`, `shortcut`, `scene`, `media`, `power`, `mute`, `mic`, `screenshot`, `note`.

Anything the Mac can't see by itself (a to-do app, an AI agent's jobs, another calendar) can be added as a [feed](docs/feeds.md): a JSON file dropped into `data/feeds/`.

## Permissions

The first time each feature runs, macOS asks whether `python3` may use it. Allow what you want to use:

- **Automation** for System Events, Spotify, Reminders and your browser
- **YouTube controls**: in Brave or Chrome, turn on **View → Developer → Allow JavaScript from Apple Events**. Without it the screen shows the video's title but can't control it. With it on, any app you've given Automation access to that browser can run scripts in its tabs, so only allow apps you trust.
- **Accessibility** for the lock button and brightness keys on Apple displays
- **Incoming connections**, if the macOS firewall is on

Folders are different: macOS never asks a background service, it just says no. If your vault or repos live in iCloud Drive, Documents or Desktop, `./side check` prints which Python app to add under **Full Disk Access**, then `./side restart`. That gives every script run with that Python the same access; skip it and keep your folders elsewhere (like `~/Sites`) if you'd rather not.

`./side check` shows which data sources work.

## Security

- A screen has to be paired with a one-time 6-digit code (valid 10 minutes, 5 tries per 15 minutes). It then gets a random token in an HttpOnly cookie. Only a hash of the token is stored on the Mac.
- The screen only sends ids and numbers. Apps, shortcuts, links and commands come from `config.json`, so a request can't run anything you haven't listed.
- The server refuses unknown `Host` headers and cross-site requests, and sends a strict Content Security Policy.
- It's plain HTTP for your home network. Don't forward the port to the internet.
- `./side unpair` forgets every paired screen.

## Try it without a Mac

```sh
./side serve --demo
```

Then open `http://localhost:8787`. The pairing code is in the terminal.

## Uninstall

```sh
./uninstall.sh
```

Then delete the folder.

## License

MIT
